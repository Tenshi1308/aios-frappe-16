"""Marketing poster generation tool with approval gate and automatic Vision Verifier retry."""

from __future__ import annotations

import uuid

import frappe

from aios_v1.lib.branch_activation import is_branch_active
from aios_v1.lib.error_utils import log_exception, safe_error
from aios_v1.lib.image_client import ImageGenerationError, generate_image
from aios_v1.lib.marketing_verifier import verify_poster
from aios_v1.lib.tool_registry import ai_tool, get_tool_context
from aios_v1.lib.workspace import (
	IMAGE_EXTENSIONS,
	WorkspaceError,
	read_private_file_bytes,
	sanitize_filename,
	save_private_file,
)

MAX_VERIFIER_RETRIES = 2
_MIME_TO_EXT = {
	"image/png": "png",
	"image/jpeg": "jpg",
	"image/webp": "webp",
}


def _has_prior_assistant_reply(conversation_id: str) -> bool:
	"""Ensure the agent already presented at least one response (Design Plan) before generating."""
	return bool(
		frappe.db.exists(
			"AIOS Message",
			{
				"conversation": str(conversation_id),
				"role": ["in", ["manager", "worker", "assistant"]],
			},
		)
	)


def _safe_poster_filename(file_name: str | None, ext: str) -> str:
	clean_ext = ext if ext in IMAGE_EXTENSIONS else "png"
	raw = str(file_name or "").strip()
	if raw:
		stem = raw.rsplit(".", 1)[0] if "." in raw else raw
		candidate = f"{stem}.{clean_ext}"
		try:
			return sanitize_filename(candidate, IMAGE_EXTENSIONS)
		except WorkspaceError as exc:
			log_exception("AIOS Marketing Poster Filename", exc=exc, context=exc.code)
	return f"poster-{uuid.uuid4().hex[:8]}.{clean_ext}"


@ai_tool(
	name="generate_marketing_poster",
	description=(
		"Membuat poster produk berdasarkan foto produk referensi dan Design Plan yang telah disetujui client, "
		"menjalankan Vision Verifier otomatis (maks 2x retry), lalu menyimpan hasil sebagai Private File."
	),
	branch="marketing",
	roles=["poster-designer"],
	parameters={
		"reference_file_id": {
			"type": "string",
			"description": "ID Private File foto produk referensi milik user dari percakapan aktif",
		},
		"design_plan_summary": {
			"type": "string",
			"description": "Ringkasan Design Plan yang telah disetujui client (tema, komposisi, gaya, teks, rasio)",
		},
		"prompt": {
			"type": "string",
			"description": "Prompt visual lengkap dan ketat untuk model generator gambar",
		},
		"approved_by_user": {
			"type": "boolean",
			"description": "Harus true hanya setelah client secara eksplisit menyetujui Design Plan",
		},
		"aspect_ratio": {
			"type": "string",
			"enum": ["1:1", "4:5", "9:16", "16:9"],
			"description": "Rasio aspek poster (default: 1:1)",
			"required": False,
		},
		"file_name": {
			"type": "string",
			"description": "Nama file poster keluaran opsional tanpa path",
			"required": False,
		},
	},
)
def generate_marketing_poster(
	reference_file_id: str,
	design_plan_summary: str,
	prompt: str,
	approved_by_user: bool,
	aspect_ratio: str = "1:1",
	file_name: str | None = None,
) -> dict:
	if not is_branch_active("marketing"):
		return safe_error("Cabang Marketing belum diaktifkan untuk client ini.", "BRANCH_DISABLED")

	ctx = get_tool_context()
	user_id = str(ctx.get("user_id") or "").strip()
	conversation_id = str(ctx.get("conversation_id") or "").strip()
	if not user_id or user_id == "Guest":
		return safe_error("Sesi pengguna tidak valid.", "USER_REQUIRED")
	if not conversation_id:
		return safe_error("Poster hanya dapat dibuat dari percakapan Marketing yang aktif.", "CONVERSATION_REQUIRED")

	if approved_by_user is not True:
		return safe_error(
			"Design Plan wajib disetujui client secara eksplisit sebelum generate poster.",
			"APPROVAL_REQUIRED",
		)

	clean_plan = str(design_plan_summary or "").strip()
	if not clean_plan:
		return safe_error("Ringkasan Design Plan wajib diisi sebelum generate poster.", "DESIGN_PLAN_REQUIRED")

	clean_prompt = str(prompt or "").strip()
	if not clean_prompt:
		return safe_error("Prompt pembuatan poster wajib diisi.", "PROMPT_REQUIRED")

	conv_branch = frappe.db.get_value("AIOS Conversation", conversation_id, "branch")
	if str(conv_branch or "").strip().lower() != "marketing":
		return safe_error("Percakapan ini bukan milik cabang Marketing.", "CONVERSATION_BRANCH_MISMATCH")

	if not _has_prior_assistant_reply(conversation_id):
		return safe_error(
			"Tampilkan Design Plan kepada client terlebih dahulu dan tunggu balasan persetujuan sebelum generate poster.",
			"DESIGN_PLAN_APPROVAL_REQUIRED",
		)

	try:
		ref = read_private_file_bytes(reference_file_id, conversation_id, user_id)
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Reference Read", exc=exc, context=exc.code)
		return safe_error(exc.message, exc.code)

	best_candidate: dict | None = None
	best_verification: dict | None = None
	best_score = -1
	correction_notes: list[str] = []
	attempts = 0

	for attempt_idx in range(MAX_VERIFIER_RETRIES + 1):
		attempts = attempt_idx + 1
		attempt_prompt = clean_prompt
		if correction_notes:
			attempt_prompt = (
				f"{clean_prompt}\n\nMandatory visual corrections from previous QA check: "
				+ "; ".join(correction_notes[:5])
			)

		try:
			generated = generate_image(
				prompt=attempt_prompt,
				reference_images=[{"bytes": ref["bytes"], "mime": ref["mime"], "file_name": ref["file_name"]}],
				aspect_ratio=aspect_ratio or "1:1",
			)
		except ImageGenerationError as exc:
			log_exception("AIOS Marketing Poster Generate", exc=exc, context=exc.code)
			if best_candidate is None:
				return safe_error(exc.message, exc.code)
			break
		except Exception as exc:
			log_exception("AIOS Marketing Poster Generate", exc=exc)
			if best_candidate is None:
				return safe_error("Pembuatan gambar gagal dijalankan.", "IMAGE_GENERATION_FAILED")
			break

		verification = verify_poster(
			reference_bytes=ref["bytes"],
			reference_mime=ref["mime"],
			generated_bytes=generated["bytes"],
			generated_mime=generated["mime"],
			design_plan=clean_plan,
			user=user_id,
			branch="marketing",
		)

		score = (
			(4 if verification.get("passed") else 0)
			+ (2 if verification.get("product_match") else 0)
			+ (1 if verification.get("label_readable") else 0)
			+ (1 if verification.get("no_garbled_text") else 0)
		)
		if score >= best_score:
			best_score = score
			best_candidate = generated
			best_verification = verification

		if verification.get("passed"):
			break
		correction_notes = list(verification.get("issues") or [])

	if best_candidate is None or best_verification is None:
		return safe_error("Poster gagal dibuat.", "IMAGE_GENERATION_FAILED")

	ext = _MIME_TO_EXT.get(best_candidate.get("mime", ""), "png")
	out_name = _safe_poster_filename(file_name, ext)
	try:
		saved = save_private_file(out_name, best_candidate["bytes"], conversation_id, user_id)
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Poster Save", exc=exc, context=exc.code)
		return safe_error(exc.message, exc.code)

	created_file_ids = ctx.get("_created_file_ids")
	if isinstance(created_file_ids, list) and saved.get("file_id"):
		created_file_ids.append(saved["file_id"])

	artifact = {
		"type": "FILE",
		"file_id": saved["file_id"],
		"file_name": saved["file_name"],
		"file_url": saved["file_url"],
		"format": saved["format"],
		"size": saved["file_size"],
		"conversation_id": str(conversation_id),
	}
	return {
		"status": "created",
		"file_id": saved["file_id"],
		"file_name": saved["file_name"],
		"format": saved["format"],
		"provider": best_candidate.get("provider", ""),
		"model": best_candidate.get("model", ""),
		"attempts": attempts,
		"verification_passed": bool(best_verification.get("passed")),
		"verification_issues": list(best_verification.get("issues") or []),
		"artifact": artifact,
	}
