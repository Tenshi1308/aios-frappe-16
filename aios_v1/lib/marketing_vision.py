"""Multimodal product photo analysis helper with Redis cache for marketing branch."""

from __future__ import annotations

import base64
import json

import frappe

from aios_v1.lib.error_utils import log_exception
from aios_v1.lib.llm_client import chat_completion
from aios_v1.lib.marketing_styles import list_poster_style_keys, list_poster_styles
from aios_v1.lib.workspace import WorkspaceError, read_private_file_bytes
from aios_v1.services.usage import record_token_usage

VISION_AGENT_KEY = "marketing-vision"
VISION_CACHE_TTL_SECONDS = 86400
MAX_AUTO_ANALYZE_IMAGES = 2


def _build_product_vision_schema() -> dict:
	try:
		style_keys = list_poster_style_keys()
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Vision Schema Styles", exc=exc, context=exc.code)
		style_keys = []
	style_item_schema: dict = {"type": "string"}
	if style_keys:
		style_item_schema["enum"] = style_keys
	return {
		"type": "json_schema",
		"json_schema": {
			"name": "marketing_product_vision",
			"strict": True,
			"schema": {
				"type": "object",
				"additionalProperties": False,
				"required": [
					"product_type",
					"dominant_colors",
					"brand_or_text",
					"recommended_palette",
					"recommended_styles",
					"visual_summary",
				],
				"properties": {
					"product_type": {"type": "string"},
					"dominant_colors": {"type": "array", "items": {"type": "string"}},
					"brand_or_text": {"type": "string"},
					"recommended_palette": {"type": "array", "items": {"type": "string"}},
					"recommended_styles": {"type": "array", "items": style_item_schema},
					"visual_summary": {"type": "string"},
				},
			},
		},
	}


PRODUCT_VISION_JSON_SCHEMA = _build_product_vision_schema()

_VISION_SYSTEM_PROMPT = (
	"Anda adalah Art Director visual produk komersial. Analisis foto produk yang diberikan secara ringkas dan akurat "
	"untuk membantu penyusunan konsep poster iklan.\n"
	"Isi seluruh field JSON:\n"
	"- product_type: jenis produk dan bentuk kemasannya.\n"
	"- dominant_colors: 2-4 warna dominan kemasan/produk.\n"
	"- brand_or_text: merek atau teks utama yang terbaca pada kemasan (isi 'Tidak terbaca jelas' bila tidak ada).\n"
	"- recommended_palette: 2-4 warna latar/aksen yang serasi dan kontras dengan kemasan agar produk tetap menonjol.\n"
	"- recommended_styles: 2-3 kunci gaya poster yang paling serasi dengan karakter visual kemasan dan jenis produk.\n"
	"- visual_summary: ringkasan singkat (1-2 kalimat) tentang karakter visual produk dan ide suasana foto yang cocok."
)


def _build_vision_system_prompt() -> str:
	try:
		styles = list_poster_styles()
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Vision Styles", exc=exc, context=exc.code)
		return _VISION_SYSTEM_PROMPT
	catalog_lines = [f"- {s['key']}: {s['goal']} (cocok: {s['best_for']})" for s in styles]
	return f"{_VISION_SYSTEM_PROMPT}\nPilihan gaya tersedia:\n" + "\n".join(catalog_lines)


def record_marketing_llm_usage(
	user: str,
	branch: str,
	agent: str,
	usage: dict,
	record_fn=None,
) -> None:
	"""Record token usage for marketing multimodal helpers without raising on accounting errors."""
	if not user or user == "Guest":
		return
	input_tokens = int(usage.get("prompt_tokens") or 0)
	output_tokens = int(usage.get("completion_tokens") or 0)
	total_tokens = int(usage.get("total_tokens") or (input_tokens + output_tokens))
	if total_tokens <= 0 and input_tokens <= 0 and output_tokens <= 0:
		return
	writer = record_fn or record_token_usage
	try:
		writer(
			user=user,
			provider=str(usage.get("provider") or ""),
			model=str(usage.get("model") or ""),
			branch=branch or "marketing",
			agent=agent,
			input_tokens=input_tokens,
			output_tokens=output_tokens,
			total_tokens=total_tokens,
		)
	except Exception as exc:
		log_exception("AIOS Marketing Vision Usage", exc=exc)


def _clean_text(value: object, limit: int = 240) -> str:
	return " ".join(str(value or "").split())[:limit]


def _clean_str_list(value: object, max_items: int = 5) -> list[str]:
	if not isinstance(value, list):
		return []
	items = [_clean_text(item, 60) for item in value]
	return [item for item in items if item][:max_items]


def _parse_product_vision_response(raw_text: str) -> dict | None:
	cleaned = str(raw_text or "").strip()
	if not cleaned:
		return None
	try:
		parsed = json.loads(cleaned)
	except (TypeError, ValueError) as exc:
		log_exception("AIOS Marketing Vision Parse", exc=exc)
		return None
	if not isinstance(parsed, dict):
		log_exception("AIOS Marketing Vision Parse", context="respons analisis visual bukan JSON object")
		return None

	product_type = _clean_text(parsed.get("product_type"), 140)
	brand_or_text = _clean_text(parsed.get("brand_or_text"), 140)
	visual_summary = _clean_text(parsed.get("visual_summary"), 280)
	dominant_colors = _clean_str_list(parsed.get("dominant_colors"))
	recommended_palette = _clean_str_list(parsed.get("recommended_palette"))
	try:
		valid_style_keys = set(list_poster_style_keys())
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Vision Style Keys", exc=exc, context=exc.code)
		valid_style_keys = set()
	raw_styles = _clean_str_list(parsed.get("recommended_styles"), max_items=6)
	recommended_styles: list[str] = []
	for item in raw_styles:
		normalized_item = item.lower()
		if normalized_item in valid_style_keys and normalized_item not in recommended_styles:
			recommended_styles.append(normalized_item)
		if len(recommended_styles) >= 3:
			break
	if not product_type and not visual_summary:
		log_exception("AIOS Marketing Vision Parse", context="hasil analisis visual kosong")
		return None
	return {
		"product_type": product_type,
		"dominant_colors": dominant_colors,
		"brand_or_text": brand_or_text or "Tidak terbaca jelas",
		"recommended_palette": recommended_palette,
		"recommended_styles": recommended_styles,
		"visual_summary": visual_summary,
	}


def analyze_product_image(
	image_bytes: bytes,
	image_mime: str,
	user: str,
	branch: str = "marketing",
) -> dict | None:
	"""Analyze a single product photo via multimodal chat_completion; fail-soft on errors."""
	if not image_bytes:
		log_exception("AIOS Marketing Vision Input", context="bytes foto produk kosong")
		return None

	img_b64 = base64.b64encode(bytes(image_bytes)).decode("ascii")
	messages = [
		{"role": "system", "content": _build_vision_system_prompt()},
		{
			"role": "user",
			"content": [
				{
					"type": "text",
					"text": "Identifikasi jenis produk, warna dominan kemasan, merek/teks utama, palet warna serasi, dan 2-3 gaya poster paling pas.",
				},
				{
					"type": "image_url",
					"image_url": {"url": f"data:{image_mime};base64,{img_b64}"},
				},
			],
		},
	]
	usage: dict = {}
	try:
		raw_reply = chat_completion(
			messages=messages,
			max_tokens=448,
			temperature=0.0,
			response_format=_build_product_vision_schema(),
			usage=usage,
		)
	except Exception as exc:
		log_exception("AIOS Marketing Vision Call", exc=exc)
		record_marketing_llm_usage(user, branch, VISION_AGENT_KEY, usage)
		return None

	record_marketing_llm_usage(user, branch, VISION_AGENT_KEY, usage)
	if usage.get("failed"):
		log_exception("AIOS Marketing Vision Failed", context="chat_completion menandai usage.failed=True")
		return None

	return _parse_product_vision_response(raw_reply)


def _vision_cache_key(user: str, file_id: str) -> str:
	return f"aios:marketing:vision:v2:{user}:{file_id}"


def get_or_analyze_product_image(
	file_id: str,
	conversation_id: str,
	user: str,
	branch: str = "marketing",
) -> dict | None:
	"""Validate file ownership first, then return cached or fresh visual analysis (fail-soft)."""
	try:
		ref = read_private_file_bytes(file_id, conversation_id, user)
	except WorkspaceError as exc:
		log_exception("AIOS Marketing Vision File Read", exc=exc, context=exc.code)
		return None
	except Exception as exc:
		log_exception("AIOS Marketing Vision File Read", exc=exc)
		return None

	cache_key = _vision_cache_key(user, ref["file_id"])
	try:
		cached_raw = frappe.cache().get_value(cache_key)
		if isinstance(cached_raw, bytes):
			cached_raw = cached_raw.decode("utf-8", errors="replace")
		if isinstance(cached_raw, str) and cached_raw.strip():
			parsed_cached = _parse_product_vision_response(cached_raw)
			if parsed_cached is not None:
				return parsed_cached
	except Exception as exc:
		log_exception("AIOS Marketing Vision Cache Read", exc=exc)

	result = analyze_product_image(
		image_bytes=ref["bytes"],
		image_mime=ref["mime"],
		user=user,
		branch=branch,
	)
	if result is None:
		return None

	try:
		frappe.cache().set_value(
			cache_key,
			json.dumps(result, ensure_ascii=False),
			expires_in_sec=VISION_CACHE_TTL_SECONDS,
		)
	except Exception as exc:
		log_exception("AIOS Marketing Vision Cache Write", exc=exc)
	return result


def format_product_vision_summary(vision: dict) -> str:
	"""Format a concise product visual analysis line for manager system context."""
	if not isinstance(vision, dict):
		return ""
	parts = []
	if vision.get("product_type"):
		parts.append(f"jenis: {vision['product_type']}")
	if vision.get("dominant_colors"):
		parts.append(f"warna kemasan: {', '.join(vision['dominant_colors'])}")
	if vision.get("brand_or_text"):
		parts.append(f"merek/teks: {vision['brand_or_text']}")
	if vision.get("recommended_palette"):
		parts.append(f"palet serasi: {', '.join(vision['recommended_palette'])}")
	if vision.get("recommended_styles"):
		parts.append(f"gaya disarankan: {', '.join(vision['recommended_styles'])}")
	if vision.get("visual_summary"):
		parts.append(f"catatan: {vision['visual_summary']}")
	return " | ".join(parts)
