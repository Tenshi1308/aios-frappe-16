"""Structured Output deterministic workflow for `marketing` `poster-designer` sub-agent."""

from __future__ import annotations

import json
import re
import time

import frappe

from aios_v1.lib.error_utils import log_exception, safe_error
from aios_v1.lib.llm_client import chat_completion
from aios_v1.lib.marketing_poster_tool import _has_prior_assistant_reply
from aios_v1.lib.marketing_styles import (
	OVERRIDABLE_STYLE_FIELDS,
	is_empty_override_value,
	list_poster_style_keys,
)
from aios_v1.lib.tool_registry import MAX_DELEGATION_DEPTH, execute_tool
from aios_v1.lib.workspace import WorkspaceError, index_generated_poster_files, list_conversation_image_files
from aios_v1.shared.trace_events import trace_subagent_result, trace_subagent_tool

_ASPECT_RATIO_EXTRACT_RE = re.compile(r"([1-9]\d*)\s*:\s*([1-9]\d*)")
_VALID_REVISION_MODES = frozenset({"initial", "in_place_edit", "new_variation"})
_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)

POSTER_BRIEF_SYSTEM_NOTE = (
	"Susun satu JSON terstruktur sesuai skema untuk mengeksekusi `generate_marketing_poster`:\n"
	"- `revision_mode`: pilih 'in_place_edit' bila client merevisi elemen spesifik atas poster sebelumnya "
	"(seperti teks, warna, pencahayaan, maupun posisi/sudut/orientasi produk atas poster terakhir), "
	"'new_variation' bila client minta ganti gaya/suasana/konsep baru, atau 'initial' untuk pembuatan pertama.\n"
	"- `spatial_recompose`: set true bila permintaan client (pada pembuatan awal maupun revisi) meminta "
	"memindahkan letak produk (kiri/tengah/kanan), membalik/mengubah arah hadap/orientasi produk, merotasi 3D, "
	"mengubah skala/framing, atau mengganti sudut kamera (top-down, low-angle, tiga perempat); set false bila "
	"letak dan arah hadap produk dipertahankan (mis. hanya revisi teks, warna, atau pencahayaan).\n"
	"- `environment_poster_index`: isi dengan angka nomor urut `Hasil #` dari daftar `generated_posters` (mis. `1` untuk "
	"hasil pertama, `2` untuk hasil kedua, dst.) HANYA bila `spatial_recompose` true dan client meminta "
	"mempertahankan environment/suasana/latar dari poster tersebut; isi null bila tanpa acuan environment poster tertentu "
	"atau bila `spatial_recompose` false.\n"
	"- `approved_by_user`: true hanya bila brief delegasi mengonfirmasi client sudah menyetujui Design Plan; "
	"bila belum atau syarat wajib kurang, isi `missing_requirement` secara singkat dalam Bahasa Indonesia.\n"
	"- `design_plan_summary`: ringkasan utuh 6 poin Design Plan yang disetujui.\n"
	"- `prompt`: prompt visual Bahasa Inggris bergaya Commercial Art Director dalam kalimat positif murni "
	"(kutip headline 2-4 kata dalam tanda petik atau nyatakan komposisi bersih tanpa teks).\n"
	"- `aspect_ratio`: format `W:H` sesuai permintaan client atau kecocokan media (mis. 1:1, 3:4, 4:5, 9:16, 16:9; default 1:1).\n"
	"- `style_key`: kunci gaya dari katalog resmi (atau null bila memakai foto inspirasi gaya).\n"
	"- `file_name`: nama berkas keluaran opsional tanpa path, atau null.\n"
	"- `scene_overrides`: isi hanya slot yang benar-benar diminta berubah dari bawaan gaya "
	"(pastikan `camera_angle`, `product_placement`, dan `layout_pattern` mendeskripsikan arah dan posisi TARGET "
	"yang diinginkan secara konsisten dengan `prompt`, dan hindari menyalin arah lama foto input yang berlawanan), "
	"serta biarkan null pada semua slot lain yang tidak diminta berubah "
	"(tulis null asli JSON, bukan string seperti 'None', 'N/A', atau '-')."
)


def build_poster_brief_response_format() -> dict:
	"""Build `strict: True` JSON Schema for extracting `generate_marketing_poster` arguments."""
	try:
		style_keys = list_poster_style_keys()
	except WorkspaceError as exc:
		log_exception("AIOS Poster Workflow Styles", exc=exc, context=exc.code)
		style_keys = []

	style_schema: dict = {"type": ["string", "null"]}
	if style_keys:
		style_schema["enum"] = [*style_keys, None]

	return {
		"type": "json_schema",
		"json_schema": {
			"name": "marketing_poster_execution_brief",
			"strict": True,
			"schema": {
				"type": "object",
				"additionalProperties": False,
				"required": [
					"revision_mode",
					"spatial_recompose",
					"environment_poster_index",
					"approved_by_user",
					"missing_requirement",
					"design_plan_summary",
					"prompt",
					"aspect_ratio",
					"style_key",
					"file_name",
					"scene_overrides",
				],
				"properties": {
					"revision_mode": {"type": "string", "enum": ["initial", "in_place_edit", "new_variation"]},
					"spatial_recompose": {"type": "boolean"},
					"environment_poster_index": {"type": ["integer", "null"]},
					"approved_by_user": {"type": "boolean"},
					"missing_requirement": {"type": ["string", "null"]},
					"design_plan_summary": {"type": "string"},
					"prompt": {"type": "string"},
					"aspect_ratio": {"type": "string"},
					"style_key": style_schema,
					"file_name": {"type": ["string", "null"]},
					"scene_overrides": {
						"type": "object",
						"additionalProperties": False,
						"required": list(OVERRIDABLE_STYLE_FIELDS),
						"properties": {
							field: {"type": ["string", "null"]}
							for field in OVERRIDABLE_STYLE_FIELDS
						},
					},
				},
			},
		},
	}


def _resolve_poster_preconditions(
	conversation_id,
	user: str,
	task_instruction: str,
	context_data: dict | None,
) -> tuple[dict | None, dict | None]:
	"""Validate deterministic pre-conditions before invoking the poster-designer LLM."""
	conv_id = str(conversation_id or "").strip()
	if not conv_id:
		return None, safe_error("Poster hanya dapat dibuat dari percakapan Marketing yang aktif.", "CONVERSATION_REQUIRED")

	conv_branch = frappe.db.get_value("AIOS Conversation", conv_id, "branch")
	if str(conv_branch or "").strip().lower() != "marketing":
		return None, safe_error("Percakapan ini bukan milik cabang Marketing.", "CONVERSATION_BRANCH_MISMATCH")

	if not _has_prior_assistant_reply(conv_id):
		return None, safe_error(
			"Tampilkan Design Plan kepada client terlebih dahulu dan tunggu persetujuan sebelum membuat poster.",
			"DESIGN_PLAN_APPROVAL_REQUIRED",
		)

	clean_instruction = str(task_instruction or "").strip()
	if not clean_instruction:
		return None, safe_error("Brief tugas pembuatan poster wajib diisi.", "BRIEF_REQUIRED")

	ctx = context_data if isinstance(context_data, dict) else {}
	ref_id = str(ctx.get("reference_file_id") or "").strip()
	style_ref_id = str(ctx.get("style_reference_file_id") or "").strip()
	base_poster_id = str(ctx.get("base_poster_file_id") or "").strip()

	try:
		conv_images = list_conversation_image_files(conv_id, user, limit=20)
	except WorkspaceError as exc:
		log_exception("AIOS Poster Workflow Image List", exc=exc, context=exc.code)
		return None, safe_error(exc.message, exc.code)

	if not ref_id:
		uploads = [img for img in conv_images if img.get("source", "upload") == "upload" and img.get("file_id")]
		if len(uploads) == 1:
			ref_id = str(uploads[0]["file_id"]).strip()
		else:
			return None, safe_error(
				"Foto produk referensi belum ditentukan atau terdapat beberapa foto unggahan; sertakan `reference_file_id` produk utama pada `context_data`.",
				"REFERENCE_REQUIRED",
			)

	indexed_posters = index_generated_poster_files(conv_images)
	if not base_poster_id and indexed_posters:
		base_poster_id = indexed_posters[-1]["file_id"]

	if style_ref_id and style_ref_id == ref_id:
		return None, safe_error(
			"Foto referensi produk dan foto referensi gaya tidak boleh menggunakan file yang sama.",
			"DUPLICATE_REFERENCE_IMAGE",
		)

	return {
		"conversation_id": conv_id,
		"task_instruction": clean_instruction,
		"context_data": ctx,
		"reference_file_id": ref_id,
		"style_reference_file_id": style_ref_id,
		"latest_generated_poster_id": base_poster_id,
		"generated_posters": [
			{"index": item["index"], "file_id": item["file_id"], "file_name": item["file_name"]}
			for item in indexed_posters
		],
	}, None


def _parse_poster_brief_json(raw_text: str) -> dict | None:
	cleaned = _CODE_FENCE_RE.sub("", str(raw_text or "").strip()).strip()
	if not cleaned:
		return None
	try:
		parsed = json.loads(cleaned)
	except (TypeError, ValueError) as exc:
		log_exception("AIOS Poster Workflow Parse", exc=exc)
		return None
	return parsed if isinstance(parsed, dict) else None


def _build_factual_poster_summary(tool_res: dict, applied_style_label: str) -> str:
	file_name = str(tool_res.get("file_name") or "").strip() or "poster"
	attempts = int(tool_res.get("attempts") or 1)
	passed = bool(tool_res.get("verification_passed"))
	issues = [str(item).strip() for item in (tool_res.get("verification_issues") or []) if str(item or "").strip()]
	style_note = f" dengan gaya {applied_style_label}" if applied_style_label else ""
	actual_ratio = str(tool_res.get("aspect_ratio") or "").strip()
	requested_ratio = str(tool_res.get("requested_aspect_ratio") or "").strip()
	if actual_ratio and requested_ratio and actual_ratio != requested_ratio:
		ratio_note = f" berasio {actual_ratio} (dipetakan dari {requested_ratio} sesuai dukungan model)"
	elif actual_ratio:
		ratio_note = f" berasio {actual_ratio}"
	else:
		ratio_note = ""
	if passed:
		return (
			f"Poster produk ({file_name}){style_note}{ratio_note} selesai dibuat dalam {attempts} kali percobaan "
			"dan lolos pemeriksaan kualitas visual."
		)
	issue_note = "; ".join(issues[:3]) if issues else "detail visual masih perlu penyempurnaan"
	return (
		f"Pratinjau poster ({file_name}){style_note}{ratio_note} sudah dibuat dalam {attempts} kali percobaan, "
		f"namun pemeriksaan kualitas visual masih mencatat: {issue_note}."
	)


def run_poster_designer_workflow(
	*,
	worker_system_prompt: str,
	task_instruction: str,
	context_data: dict | None,
	user: str,
	usage_records: list,
	result_holder: list | None = None,
	conversation_id=None,
	created_file_ids: list | None = None,
	started_monotonic: float | None = None,
	artifact_event_fn=None,
):
	"""Execute deterministic Structured-Output workflow for `poster-designer` and emit traces/artifacts."""
	branch = "marketing"
	worker_key = "poster-designer"
	started = started_monotonic if started_monotonic is not None else time.monotonic()
	usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "provider": "", "model": ""}

	def _elapsed_ms() -> int:
		return int((time.monotonic() - started) * 1000)

	def _record_usage() -> None:
		total = int(usage.get("total_tokens") or 0) or (
			int(usage.get("prompt_tokens") or 0) + int(usage.get("completion_tokens") or 0)
		)
		usage_records.append(
			{
				"provider": usage.get("provider", ""),
				"model": usage.get("model", ""),
				"branch": branch,
				"agent": worker_key,
				"input_tokens": int(usage.get("prompt_tokens") or 0),
				"output_tokens": int(usage.get("completion_tokens") or 0),
				"total_tokens": total,
			}
		)

	pre, pre_err = _resolve_poster_preconditions(conversation_id, user, task_instruction, context_data)
	if pre_err is not None or pre is None:
		err_payload = pre_err or safe_error("Prasyarat pembuatan poster belum lengkap.", "PRECONDITION_FAILED")
		yield trace_subagent_result(branch, worker_key, "failed", err_payload["error"], usage, _elapsed_ms())
		if result_holder is not None:
			result_holder.append(json.dumps(err_payload, ensure_ascii=False))
		return

	enriched_ctx = dict(pre["context_data"])
	enriched_ctx["reference_file_id"] = pre["reference_file_id"]
	if pre["style_reference_file_id"]:
		enriched_ctx["style_reference_file_id"] = pre["style_reference_file_id"]
	if pre.get("generated_posters"):
		enriched_ctx["generated_posters"] = pre["generated_posters"]

	messages = [
		{"role": "system", "content": f"{worker_system_prompt}\n\n{POSTER_BRIEF_SYSTEM_NOTE}"},
		{
			"role": "user",
			"content": (
				"[DELEGASI INTERNAL DARI AI MANAGER — bukan percakapan langsung dengan pengguna akhir.]\n\n"
				f"Tugas: {pre['task_instruction']}\n\n"
				f"Konteks tugas: {json.dumps(enriched_ctx, ensure_ascii=False)}"
			),
		},
	]

	turn_usage: dict = {}
	try:
		raw_json = chat_completion(
			messages=messages,
			max_tokens=1536,
			temperature=0.2,
			response_format=build_poster_brief_response_format(),
			usage=turn_usage,
		)
	except Exception as exc:
		log_exception("AIOS Poster Workflow LLM", exc=exc)
		turn_usage["failed"] = True
		raw_json = ""

	for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
		usage[key] = int(turn_usage.get(key) or 0)
	usage["provider"] = str(turn_usage.get("provider") or "")
	usage["model"] = str(turn_usage.get("model") or "")
	_record_usage()

	if turn_usage.get("failed"):
		err_payload = safe_error("Layanan AI gagal menyusun brief poster.", "SUBAGENT_FAILED")
		yield trace_subagent_result(branch, worker_key, "failed", err_payload["error"], usage, _elapsed_ms())
		if result_holder is not None:
			result_holder.append(json.dumps(err_payload, ensure_ascii=False))
		return

	parsed_brief = _parse_poster_brief_json(raw_json)
	if parsed_brief is None:
		err_payload = safe_error("Format brief pembuatan poster dari AI tidak valid.", "BRIEF_INVALID")
		yield trace_subagent_result(branch, worker_key, "failed", err_payload["error"], usage, _elapsed_ms())
		if result_holder is not None:
			result_holder.append(json.dumps(err_payload, ensure_ascii=False))
		return

	missing_req = str(parsed_brief.get("missing_requirement") or "").strip()
	clean_plan = str(parsed_brief.get("design_plan_summary") or "").strip()
	clean_prompt = str(parsed_brief.get("prompt") or "").strip()
	if parsed_brief.get("approved_by_user") is not True or missing_req or not clean_plan or not clean_prompt:
		msg = missing_req or "Persetujuan eksplisit client dan ringkasan Design Plan wajib lengkap sebelum membuat poster."
		err_payload = safe_error(msg, "BRIEF_INCOMPLETE")
		yield trace_subagent_result(branch, worker_key, "failed", msg, usage, _elapsed_ms())
		if result_holder is not None:
			result_holder.append(json.dumps(err_payload, ensure_ascii=False))
		return

	raw_ratio = str(parsed_brief.get("aspect_ratio") or "1:1").strip()
	ratio_match = _ASPECT_RATIO_EXTRACT_RE.search(raw_ratio)
	ratio = f"{int(ratio_match.group(1))}:{int(ratio_match.group(2))}" if ratio_match else "1:1"

	revision_mode = str(parsed_brief.get("revision_mode") or "initial").strip().lower()
	if revision_mode not in _VALID_REVISION_MODES:
		revision_mode = "initial"

	latest_poster_id = str(pre.get("latest_generated_poster_id") or "").strip()
	if revision_mode == "in_place_edit" and (not latest_poster_id or latest_poster_id == pre["reference_file_id"]):
		revision_mode = "initial"

	spatial_recompose = bool(parsed_brief.get("spatial_recompose"))
	tool_args: dict = {
		"reference_file_id": pre["reference_file_id"],
		"design_plan_summary": clean_plan,
		"prompt": clean_prompt,
		"approved_by_user": True,
		"aspect_ratio": ratio,
		"revision_mode": revision_mode,
		"spatial_recompose": spatial_recompose,
	}
	generated_posters = list(pre.get("generated_posters") or [])
	generated_by_index = {int(item["index"]): item for item in generated_posters}
	generated_by_id = {item["file_id"]: item for item in generated_posters}

	applied_style_label = ""
	if revision_mode == "in_place_edit" and latest_poster_id and not spatial_recompose:
		tool_args["base_poster_file_id"] = latest_poster_id
		applied_style_label = "revisi terarah poster sebelumnya"
	elif spatial_recompose and generated_posters:
		raw_env_idx = parsed_brief.get("environment_poster_index")
		env_item = None
		if isinstance(raw_env_idx, int) and not isinstance(raw_env_idx, bool) and raw_env_idx in generated_by_index:
			env_item = generated_by_index[raw_env_idx]
		elif pre["style_reference_file_id"] in generated_by_id:
			env_item = generated_by_id[pre["style_reference_file_id"]]

		if env_item and env_item["file_id"] != pre["reference_file_id"]:
			tool_args["environment_reference_file_id"] = env_item["file_id"]
			applied_style_label = f"rekomposisi dengan environment Hasil #{env_item['index']}"
		elif pre["style_reference_file_id"]:
			tool_args["style_reference_file_id"] = pre["style_reference_file_id"]
			applied_style_label = "foto inspirasi client"
		else:
			chosen_style = str(parsed_brief.get("style_key") or "").strip()
			if chosen_style:
				tool_args["style_key"] = chosen_style
				applied_style_label = chosen_style
	elif pre["style_reference_file_id"]:
		tool_args["style_reference_file_id"] = pre["style_reference_file_id"]
		applied_style_label = "foto inspirasi client"
	else:
		chosen_style = str(parsed_brief.get("style_key") or "").strip()
		if chosen_style:
			tool_args["style_key"] = chosen_style
			applied_style_label = chosen_style

	raw_file_name = str(parsed_brief.get("file_name") or "").strip()
	if raw_file_name:
		tool_args["file_name"] = raw_file_name

	raw_overrides = parsed_brief.get("scene_overrides")
	if isinstance(raw_overrides, dict):
		clean_overrides = {
			field: val.strip()
			for field, val in raw_overrides.items()
			if field in OVERRIDABLE_STYLE_FIELDS and not is_empty_override_value(val)
		}
		if clean_overrides:
			tool_args["scene_overrides"] = clean_overrides

	yield trace_subagent_tool(branch, worker_key, "generate_marketing_poster", tool_args)

	before_files = len(created_file_ids) if isinstance(created_file_ids, list) else 0
	subagent_tool_context = {
		"user": user,
		"branch": branch,
		"worker_key": worker_key,
		"delegation_depth": MAX_DELEGATION_DEPTH - 1,
		"conversation_id": pre["conversation_id"],
		"_created_file_ids": created_file_ids,
	}

	previous_user = getattr(frappe.session, "user", None)
	switched_user = bool(user and user != previous_user)
	if switched_user:
		frappe.set_user(user)
	try:
		raw_tool_result = execute_tool(
			"generate_marketing_poster",
			json.dumps(tool_args, ensure_ascii=False),
			context=subagent_tool_context,
		)
	finally:
		if switched_user and previous_user:
			frappe.set_user(previous_user)

	if callable(artifact_event_fn):
		artifact_event = artifact_event_fn("generate_marketing_poster", raw_tool_result)
		if artifact_event is not None:
			frappe.db.commit()
			yield artifact_event

	try:
		parsed_tool = json.loads(raw_tool_result)
	except (TypeError, ValueError) as exc:
		log_exception("AIOS Poster Workflow Tool Result", exc=exc)
		parsed_tool = None

	file_created = (
		(len(created_file_ids) > before_files)
		if isinstance(created_file_ids, list)
		else bool(isinstance(parsed_tool, dict) and (parsed_tool.get("artifact") or {}).get("file_id"))
	)
	if not isinstance(parsed_tool, dict) or parsed_tool.get("status") != "created" or not file_created:
		err_msg = (
			str(parsed_tool.get("error") or "").strip()
			if isinstance(parsed_tool, dict)
			else ""
		) or "Pembuatan poster belum menghasilkan berkas gambar."
		err_code = (
			str(parsed_tool.get("code") or "").strip()
			if isinstance(parsed_tool, dict)
			else ""
		) or "POSTER_NOT_CREATED"
		err_payload = safe_error(err_msg, err_code)
		yield trace_subagent_result(branch, worker_key, "failed", err_msg, usage, _elapsed_ms())
		if result_holder is not None:
			result_holder.append(json.dumps(err_payload, ensure_ascii=False))
		return

	summary = _build_factual_poster_summary(parsed_tool, applied_style_label)
	yield trace_subagent_result(branch, worker_key, "success", summary[:500], usage, _elapsed_ms())
	if result_holder is not None:
		result_holder.append(
			json.dumps(
				{
					"status": "success",
					"artifact_created": True,
					"file_name": str(parsed_tool.get("file_name") or ""),
					"verification_passed": bool(parsed_tool.get("verification_passed")),
					"verification_issues": list(parsed_tool.get("verification_issues") or []),
					"summary": summary,
					"usage": usage,
				},
				ensure_ascii=False,
			)
		)
