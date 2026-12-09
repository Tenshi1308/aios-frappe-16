"""Marketing poster generation tool with approval gate and automatic Vision Verifier retry."""

from __future__ import annotations

import uuid

import frappe

from aios_v1.lib.branch_activation import is_branch_active
from aios_v1.lib.error_utils import log_exception, safe_error
from aios_v1.lib.image_client import ImageGenerationError, generate_image, get_image_config
from aios_v1.lib.marketing_styles import (
	OVERRIDABLE_STYLE_FIELDS,
	format_style_blueprint_prompt,
	get_poster_style,
	is_empty_override_value,
	list_poster_style_keys,
	merge_style_blueprint,
)
from aios_v1.lib.marketing_verifier import _is_no_text_design_plan, verify_poster, verify_poster_environment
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

_REVISION_MODES = ("initial", "in_place_edit", "new_variation")
_SPATIAL_OVERRIDE_FIELDS = ("camera_angle", "product_placement", "layout_pattern")

_SCENE_OVERRIDE_DESCRIPTIONS = {
	"camera_angle": "Sudut kamera, perspektif, rotasi hadap, atau panjang lensa (mis. low-angle 35mm facing right)",
	"lighting": "Arah dan karakter pencahayaan studio atau cahaya alami (mis. dramatic warm sunset rim light)",
	"layout_pattern": "Struktur komposisi latar dan panggung visual",
	"product_placement": "Posisi, orientasi, atau penempatan produk di panggung adegan",
	"typography_zone": "Area ruang negatif dan perlakuan tipografi headline",
	"badge_placement": "Penempatan dan gaya aksen subteks atau info promo datar",
	"prompt_guidance": "Arahan gaya eksekusi tambahan yang menggantikan default gaya",
}


def _build_spatial_direction_block(scene_overrides: dict | None) -> str:
	"""Extract concrete target spatial/camera lines from non-empty `scene_overrides`."""
	if not isinstance(scene_overrides, dict):
		return ""
	lines: list[str] = []
	for field in _SPATIAL_OVERRIDE_FIELDS:
		val = scene_overrides.get(field)
		if isinstance(val, str) and not is_empty_override_value(val):
			lines.append(f"- {field.replace('_', ' ').title()}: {val.strip()}")
	return "\n".join(lines)


def _product_preservation_clause(source_label: str, *, spatial_active: bool = False) -> str:
	"""Build shared product preservation phrasing with optional spatial re-orientation priority."""
	if spatial_active:
		return (
			f"Keep only the physical product identity, proportions, materials, packaging colors, and brand markings "
			f"faithful to {source_label} as the hero subject"
		)
	return (
		f"Preserve the exact product identity, form factor, packaging colors, and brand label from {source_label} "
		"as the hero subject, adapting camera angle and 3D product orientation only when explicitly requested in the scene direction"
	)


def _prepend_spatial_header(opening_block: str, spatial_block: str, spatial_active: bool) -> str:
	"""Place target camera/spatial transform FIRST when spatial re-composition is requested."""
	if not spatial_active:
		return opening_block
	header = (
		"REQUIRED CAMERA & SPATIAL DIRECTION (render the scene strictly with this target framing and 3D object "
		"orientation, re-orienting or repositioning the product cleanly regardless of its original angle in the photo):"
	)
	detail = spatial_block or "- Follow the explicit target object placement, facing direction, and camera angle below."
	return f"{header}\n{detail}\n\n{opening_block}"


def _multi_ref_labels_or_error() -> tuple[tuple[str, str] | None, dict | None]:
	"""Resolve provider-specific 2-image labels with fail-closed image config handling."""
	try:
		provider = str(get_image_config().get("provider") or "").strip().lower()
	except Exception as exc:
		log_exception("AIOS Marketing Image Config", exc=exc)
		return None, safe_error("Konfigurasi layanan gambar belum lengkap.", "IMAGE_CONFIG_INVALID")
	if provider == "cloudflare_workers_ai":
		return ("image 0", "image 1"), None
	return ("first image", "second image"), None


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
			"description": "Rasio aspek poster format W:H (mis. 1:1, 3:4, 4:5, 9:16, 16:9; default: 1:1)",
			"required": False,
		},
		"style_key": {
			"type": "string",
			"description": "Kunci gaya poster dari katalog referensi resmi (opsional)",
			"required": False,
		},
		"style_reference_file_id": {
			"type": "string",
			"description": "ID Private File foto inspirasi gaya unggahan client (prioritas di atas style_key, opsional)",
			"required": False,
		},
		"environment_reference_file_id": {
			"type": "string",
			"description": "ID Private File poster sebelumnya yang environment latar/pencahayaannya dipertahankan saat rekomposisi spasial (opsional)",
			"required": False,
		},
		"file_name": {
			"type": "string",
			"description": "Nama file poster keluaran opsional tanpa path",
			"required": False,
		},
		"revision_mode": {
			"type": "string",
			"enum": list(_REVISION_MODES),
			"description": "Mode pembuatan: 'initial' (awal), 'in_place_edit' (edit terarah pada poster terakhir), atau 'new_variation' (variasi/gaya baru)",
			"required": False,
		},
		"base_poster_file_id": {
			"type": "string",
			"description": "ID Private File poster terakhir sebagai dasar edit untuk mode 'in_place_edit' (opsional)",
			"required": False,
		},
		"spatial_recompose": {
			"type": "boolean",
			"description": "True bila meminta ubah posisi produk, balik arah hadap/orientasi, rotasi, atau sudut kamera baru (default: false)",
			"required": False,
		},
		"scene_overrides": {
			"type": "object",
			"description": (
				"Penyesuaian opsional atas slot blueprint gaya default saat client meminta perubahan sudut kamera/rotasi, "
				"pencahayaan, latar/layout, posisi produk, atau tipografi."
			),
			"required": False,
			"properties": {
				field: {"type": ["string", "null"], "description": _SCENE_OVERRIDE_DESCRIPTIONS[field]}
				for field in OVERRIDABLE_STYLE_FIELDS
			},
		},
	},
)
def generate_marketing_poster(
	reference_file_id: str,
	design_plan_summary: str,
	prompt: str,
	approved_by_user: bool,
	aspect_ratio: str = "1:1",
	style_key: str | None = None,
	style_reference_file_id: str | None = None,
	environment_reference_file_id: str | None = None,
	file_name: str | None = None,
	scene_overrides: dict | None = None,
	revision_mode: str = "initial",
	base_poster_file_id: str | None = None,
	spatial_recompose: bool = False,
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

	clean_ref_id = str(reference_file_id or "").strip()
	clean_style_ref_id = str(style_reference_file_id or "").strip()
	clean_env_ref_id = str(environment_reference_file_id or "").strip()
	clean_style_key = str(style_key or "").strip()
	clean_mode = str(revision_mode or "initial").strip().lower() or "initial"
	if clean_mode not in _REVISION_MODES:
		clean_mode = "initial"
	clean_base_poster_id = str(base_poster_file_id or "").strip()
	spatial_block = _build_spatial_direction_block(scene_overrides)
	spatial_active = bool(spatial_recompose) or bool(spatial_block)
	in_place_active = (
		clean_mode == "in_place_edit"
		and bool(clean_base_poster_id)
		and not bool(spatial_recompose)
		and not clean_env_ref_id
	)

	if in_place_active:
		if clean_base_poster_id == clean_ref_id:
			return safe_error(
				"Poster dasar revisi dan foto referensi produk tidak boleh menggunakan file yang sama.",
				"DUPLICATE_REFERENCE_IMAGE",
			)
		clean_style_ref_id = ""
		clean_env_ref_id = ""
	elif clean_env_ref_id and clean_env_ref_id == clean_ref_id:
		return safe_error(
			"Foto referensi produk dan poster acuan environment tidak boleh menggunakan file yang sama.",
			"DUPLICATE_REFERENCE_IMAGE",
		)
	elif clean_style_ref_id and clean_style_ref_id == clean_ref_id:
		return safe_error(
			"Foto referensi produk dan foto referensi gaya tidak boleh menggunakan file yang sama.",
			"DUPLICATE_REFERENCE_IMAGE",
		)

	try:
		ref = read_private_file_bytes(clean_ref_id, conversation_id, user_id)
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Reference Read", exc=exc, context=exc.code)
		return safe_error(exc.message, exc.code)

	base_poster: dict | None = None
	env_poster: dict | None = None
	style_ref: dict | None = None
	selected_style: dict | None = None
	if in_place_active:
		try:
			base_poster = read_private_file_bytes(clean_base_poster_id, conversation_id, user_id)
		except WorkspaceError as exc:
			log_exception("AIOS Marketing Base Poster Read", exc=exc, context=exc.code)
			return safe_error(exc.message, exc.code)
	elif clean_env_ref_id:
		try:
			env_poster = read_private_file_bytes(clean_env_ref_id, conversation_id, user_id)
		except WorkspaceError as exc:
			log_exception("AIOS Marketing Environment Reference Read", exc=exc, context=exc.code)
			return safe_error(exc.message, exc.code)
	elif clean_style_ref_id:
		try:
			style_ref = read_private_file_bytes(clean_style_ref_id, conversation_id, user_id)
		except WorkspaceError as exc:
			log_exception("AIOS Marketing Style Reference Read", exc=exc, context=exc.code)
			return safe_error(exc.message, exc.code)
	elif clean_style_key:
		try:
			selected_style = get_poster_style(clean_style_key)
		except WorkspaceError as exc:
			log_exception("AIOS Marketing Style Catalog Load", exc=exc, context=exc.code)
			return safe_error(exc.message, exc.code)
		if selected_style is None:
			available = ", ".join(list_poster_style_keys())
			log_exception("AIOS Marketing Style Not Found", context=f"style_key={clean_style_key}")
			return safe_error(
				f"Gaya poster '{clean_style_key}' tidak ditemukan. Pilihan tersedia: {available}.",
				"STYLE_NOT_FOUND",
			)

	resolved_ratio = str(aspect_ratio or "1:1").strip() or "1:1"
	ref_images = [{"bytes": ref["bytes"], "mime": ref["mime"], "file_name": ref["file_name"]}]
	base_prompt = clean_prompt
	include_text_zones = not _is_no_text_design_plan(clean_plan)
	if base_poster is not None:
		labels, cfg_err = _multi_ref_labels_or_error()
		if cfg_err is not None or labels is None:
			return cfg_err or safe_error("Konfigurasi layanan gambar belum lengkap.", "IMAGE_CONFIG_INVALID")
		base_label, prod_label = labels
		ref_images = [
			{"bytes": base_poster["bytes"], "mime": base_poster["mime"], "file_name": base_poster["file_name"]},
			{"bytes": ref["bytes"], "mime": ref["mime"], "file_name": ref["file_name"]},
		]
		opening_block = _prepend_spatial_header(
			f"Edit the {base_label}: preserve the existing background environment, studio lighting, layout composition, "
			f"and typography style from {base_label}, keeping the product identity, color, and brand label consistent with {prod_label} "
			"(adapting camera angle and 3D product orientation only when explicitly requested in the scene direction), "
			f"while keeping all requested text crisp and accurately spelled, cleanly adapted to {resolved_ratio} framing.",
			spatial_block,
			spatial_active,
		)
		prompt_sections = [opening_block, clean_prompt]
		override_blueprint = format_style_blueprint_prompt(
			merge_style_blueprint({}, scene_overrides),
			include_text_zones=include_text_zones,
		)
		if override_blueprint:
			prompt_sections.append(override_blueprint)
		base_prompt = "\n\n".join(prompt_sections)
	elif env_poster is not None:
		ref_images.append(
			{
				"bytes": env_poster["bytes"],
				"mime": env_poster["mime"],
				"file_name": env_poster["file_name"],
			}
		)
		labels, cfg_err = _multi_ref_labels_or_error()
		if cfg_err is not None or labels is None:
			return cfg_err or safe_error("Konfigurasi layanan gambar belum lengkap.", "IMAGE_CONFIG_INVALID")
		prod_label, env_label = labels
		opening_block = _prepend_spatial_header(
			f"{_product_preservation_clause(prod_label, spatial_active=True)}. "
			f"Place the re-oriented product seamlessly into the exact background environment, surface stage, "
			f"studio lighting atmosphere, color palette mood, and typography aesthetic of {env_label} — preserve "
			f"the backdrop environment and lighting of {env_label} while ignoring the old product angle or position "
			f"inside {env_label}, cleanly adapted to {resolved_ratio} framing.",
			spatial_block,
			True,
		)
		prompt_sections = [opening_block, clean_prompt]
		override_blueprint = format_style_blueprint_prompt(
			merge_style_blueprint({}, scene_overrides),
			include_text_zones=include_text_zones,
		)
		if override_blueprint:
			prompt_sections.append(override_blueprint)
		base_prompt = "\n\n".join(prompt_sections)
	elif style_ref is not None:
		ref_images.append(
			{
				"bytes": style_ref["bytes"],
				"mime": style_ref["mime"],
				"file_name": style_ref["file_name"],
			}
		)
		labels, cfg_err = _multi_ref_labels_or_error()
		if cfg_err is not None or labels is None:
			return cfg_err or safe_error("Konfigurasi layanan gambar belum lengkap.", "IMAGE_CONFIG_INVALID")
		prod_label, style_label = labels
		opening_block = _prepend_spatial_header(
			f"{_product_preservation_clause(prod_label, spatial_active=spatial_active)}. "
			f"Adopt the lighting mood, studio atmosphere, and composition structure from {style_label}, "
			f"naturally adapted to {resolved_ratio} framing.",
			spatial_block,
			spatial_active,
		)
		prompt_sections = [opening_block, clean_prompt]
		override_blueprint = format_style_blueprint_prompt(
			merge_style_blueprint({}, scene_overrides),
			include_text_zones=include_text_zones,
		)
		if override_blueprint:
			prompt_sections.append(override_blueprint)
		base_prompt = "\n\n".join(prompt_sections)
	elif selected_style is not None:
		opening_block = _prepend_spatial_header(
			f"{_product_preservation_clause('the reference image', spatial_active=spatial_active)}, "
			f"naturally composed into a fresh {resolved_ratio} commercial scene.",
			spatial_block,
			spatial_active,
		)
		prompt_sections = [opening_block, clean_prompt]
		merged_style = merge_style_blueprint(selected_style, scene_overrides)
		blueprint_block = format_style_blueprint_prompt(
			merged_style,
			include_text_zones=include_text_zones,
		)
		if blueprint_block:
			prompt_sections.append(blueprint_block)
		base_prompt = "\n\n".join(prompt_sections)
	else:
		opening_block = _prepend_spatial_header(
			f"{_product_preservation_clause('the reference image', spatial_active=spatial_active)}, "
			f"naturally composed into a fresh {resolved_ratio} commercial scene.",
			spatial_block,
			spatial_active,
		)
		prompt_sections = [opening_block, clean_prompt] if spatial_active else [clean_prompt]
		override_blueprint = format_style_blueprint_prompt(
			merge_style_blueprint({}, scene_overrides),
			include_text_zones=include_text_zones,
		)
		if override_blueprint:
			prompt_sections.append(override_blueprint)
		base_prompt = "\n\n".join(prompt_sections)

	best_candidate: dict | None = None
	best_verification: dict | None = None
	best_score = -1
	correction_notes: list[str] = []
	attempts = 0

	for attempt_idx in range(MAX_VERIFIER_RETRIES + 1):
		attempts = attempt_idx + 1
		attempt_prompt = base_prompt
		if correction_notes:
			attempt_prompt = (
				f"{base_prompt}\n\nMandatory visual corrections from previous QA check: "
				+ "; ".join(correction_notes[:5])
			)

		try:
			generated = generate_image(
				prompt=attempt_prompt,
				reference_images=ref_images,
				aspect_ratio=resolved_ratio,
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
		if env_poster is not None and verification.get("passed"):
			env_check = verify_poster_environment(
				environment_bytes=env_poster["bytes"],
				environment_mime=env_poster["mime"],
				generated_bytes=generated["bytes"],
				generated_mime=generated["mime"],
				design_plan=clean_plan,
				user=user_id,
				branch="marketing",
			)
			if not env_check.get("env_match"):
				verification = dict(verification)
				verification["passed"] = False
				combined_issues = list(verification.get("issues") or [])
				for env_issue in env_check.get("issues") or []:
					if env_issue not in combined_issues:
						combined_issues.append(env_issue)
				if not combined_issues:
					combined_issues.append("Environment latar dan pencahayaan belum selaras dengan poster acuan.")
				verification["issues"] = combined_issues[:10]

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
	actual_ratio = str(best_candidate.get("aspect_ratio") or resolved_ratio).strip() or resolved_ratio
	requested_ratio = str(best_candidate.get("requested_aspect_ratio") or resolved_ratio).strip() or resolved_ratio
	return {
		"status": "created",
		"file_id": saved["file_id"],
		"file_name": saved["file_name"],
		"format": saved["format"],
		"provider": best_candidate.get("provider", ""),
		"model": best_candidate.get("model", ""),
		"aspect_ratio": actual_ratio,
		"requested_aspect_ratio": requested_ratio,
		"attempts": attempts,
		"verification_passed": bool(best_verification.get("passed")),
		"verification_issues": list(best_verification.get("issues") or []),
		"artifact": artifact,
	}
