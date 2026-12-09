"""Image generation client config and provider adapters (Agnes AI, Cloudflare Workers AI, OpenAI-compatible)."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import warnings
from io import BytesIO

import frappe
import requests
from PIL import Image

from aios_v1.lib.error_utils import REDACTED, log_exception, sanitize_text
from aios_v1.lib.workspace import IMAGE_MIME_BY_EXTENSION, WorkspaceError, validate_image_magic_bytes

SUPPORTED_IMAGE_PROVIDERS = frozenset({"agnes_ai", "cloudflare_workers_ai", "openai_compatible"})
DEFAULT_IMAGE_TIMEOUT_SECONDS = 90.0
CLOUDFLARE_MAX_EDGE = 511
CLOUDFLARE_MIN_DIM = 256
CLOUDFLARE_MAX_DIM = 1920
CLOUDFLARE_DIM_STEP = 16
MAX_DOWNSCALE_PIXELS = 25_000_000
MAX_DOWNLOAD_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_CAPS_CACHE_TTL_SECONDS = 86400

_ASPECT_RATIO_RE = re.compile(r"^\s*([1-9]\d*)\s*:\s*([1-9]\d*)\s*$")
_RATIO_TOKEN_RE = re.compile(r"(?<![:\d])([1-9]\d{0,2})\s*:\s*([1-9]\d{0,2})(?![:\d])")
_SIZE_TOKEN_RE = re.compile(r"(?<!\d)([1-9]\d{2,3})\s*[xX]\s*([1-9]\d{2,3})(?!\d)")
_CAPS_LIST_DELIM_RE = re.compile(
	r"(?is)^.*(?:must\s+be\s+one\s+of|one\s+of|supported(?:\s+(?:values|ratios|sizes|aspect[_\s-]?ratios))?|"
	r"allowed(?:\s+(?:values|ratios|sizes|aspect[_\s-]?ratios))?|valid(?:\s+(?:values|options))?|choices)\s*[:\-]?\s*"
)
_CAPS_HINT_KEYWORDS = (
	"aspect",
	"ratio",
	"size",
	"dimension",
	"resolution",
	"must be one of",
	"supported",
	"allowed",
	"valid options",
	"invalid_size",
)
_POLICY_HINT_KEYWORDS = (
	"policy",
	"safety",
	"nsfw",
	"moderation",
	"prohibited",
	"inappropriate",
	"content_filter",
	"blocked",
	"violat",
)
_IMAGE_INPUT_HINT_KEYWORDS = (
	"image",
	"decode",
	"corrupt",
	"format",
	"mime",
	"too large",
	"payload",
	"file size",
)


def _parse_aspect_ratio(aspect_ratio: str | None) -> tuple[int, int, str]:
	raw = str(aspect_ratio or "1:1").strip() or "1:1"
	match = _ASPECT_RATIO_RE.match(raw)
	if not match:
		raise ImageGenerationError(
			"INVALID_ASPECT_RATIO",
			"Format rasio aspek harus W:H positif (mis. 1:1, 3:4, 4:5, 16:9).",
		)
	w, h = int(match.group(1)), int(match.group(2))
	return w, h, f"{w}:{h}"


def _round_dim_step(value: float, step: int, min_dim: int, max_dim: int) -> int:
	rounded = round(value / step) * step if step > 1 else round(value)
	return max(min_dim, min(max_dim, rounded))


def _compute_size_for_ratio(
	w: int,
	h: int,
	*,
	base: int = 1024,
	step: int = CLOUDFLARE_DIM_STEP,
	min_dim: int = CLOUDFLARE_MIN_DIM,
	max_dim: int = CLOUDFLARE_MAX_DIM,
) -> str:
	if w == h:
		side = _round_dim_step(base, step, min_dim, max_dim)
		return f"{side}x{side}"
	if w < h:
		raw_w = float(base)
		raw_h = float(base) * (h / w)
		if raw_h > max_dim:
			scale = max_dim / raw_h
			raw_w *= scale
			raw_h = float(max_dim)
	else:
		raw_h = float(base)
		raw_w = float(base) * (w / h)
		if raw_w > max_dim:
			scale = max_dim / raw_w
			raw_h *= scale
			raw_w = float(max_dim)
	out_w = _round_dim_step(raw_w, step, min_dim, max_dim)
	out_h = _round_dim_step(raw_h, step, min_dim, max_dim)
	return f"{out_w}x{out_h}"


def _capability_cache_key(cfg: dict) -> str:
	identity = f"{cfg.get('provider', '')}\n{cfg.get('base_url', '')}\n{cfg.get('model', '')}"
	digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
	return f"aios:image_caps:{digest}"


def _load_cached_capabilities(cfg: dict) -> dict:
	try:
		raw = frappe.cache().get_value(_capability_cache_key(cfg))
	except Exception as exc:
		log_exception("AIOS Image Capability Cache Read", exc=exc)
		return {}
	if not isinstance(raw, str) or not raw.strip():
		return {}
	try:
		parsed = json.loads(raw)
	except (TypeError, ValueError) as exc:
		log_exception("AIOS Image Capability Cache Parse", exc=exc)
		return {}
	return parsed if isinstance(parsed, dict) else {}


def _save_cached_capabilities(cfg: dict, caps: dict) -> None:
	ratios = [str(item) for item in (caps.get("ratios") or []) if _ASPECT_RATIO_RE.match(str(item))]
	sizes = [str(item).lower() for item in (caps.get("sizes") or []) if _SIZE_TOKEN_RE.fullmatch(str(item))]
	if not ratios and not sizes:
		return
	existing = _load_cached_capabilities(cfg)
	merged = {
		"ratios": ratios or list(existing.get("ratios") or []),
		"sizes": sizes or list(existing.get("sizes") or []),
	}
	try:
		frappe.cache().set_value(
			_capability_cache_key(cfg),
			json.dumps(merged, ensure_ascii=False),
			expires_in_sec=IMAGE_CAPS_CACHE_TTL_SECONDS,
		)
	except Exception as exc:
		log_exception("AIOS Image Capability Cache Write", exc=exc)


def _extract_supported_capabilities(body_text: str) -> dict:
	text = str(body_text or "")
	lowered = text.lower()
	if not any(kw in lowered for kw in _CAPS_HINT_KEYWORDS):
		return {}

	delim_match = _CAPS_LIST_DELIM_RE.match(text)
	search_region = text[delim_match.end() :] if delim_match else text

	ratios: list[str] = []
	for w_str, h_str in _RATIO_TOKEN_RE.findall(search_region):
		w_val, h_val = int(w_str), int(h_str)
		if w_val <= 0 or h_val <= 0:
			continue
		token = f"{w_val}:{h_val}"
		if token not in ratios:
			ratios.append(token)

	sizes: list[str] = []
	for w_str, h_str in _SIZE_TOKEN_RE.findall(search_region):
		w_val, h_val = int(w_str), int(h_str)
		if w_val < 64 or h_val < 64 or w_val > 8192 or h_val > 8192:
			continue
		token = f"{w_val}x{h_val}"
		if token not in sizes:
			sizes.append(token)

	out: dict = {}
	if len(ratios) >= 2:
		out["ratios"] = ratios
	if len(sizes) >= 2:
		out["sizes"] = sizes
	return out


def _select_nearest_ratio(target_w: int, target_h: int, candidates: list[str]) -> str | None:
	target_val = target_w / target_h
	target_landscape = target_w >= target_h
	best: tuple[float, int, str] | None = None
	for raw in candidates:
		match = _ASPECT_RATIO_RE.match(str(raw or ""))
		if not match:
			continue
		cw, ch = int(match.group(1)), int(match.group(2))
		diff = abs((cw / ch) - target_val)
		orient_penalty = 0 if (cw >= ch) == target_landscape else 1
		if best is None or (diff, orient_penalty) < (best[0], best[1]):
			best = (diff, orient_penalty, f"{cw}:{ch}")
	return best[2] if best is not None else None


def _select_nearest_size(target_w: int, target_h: int, target_size_str: str, candidates: list[str]) -> tuple[str, str] | None:
	target_val = target_w / target_h
	parsed_target = _SIZE_TOKEN_RE.fullmatch(str(target_size_str or ""))
	target_area = (int(parsed_target.group(1)) * int(parsed_target.group(2))) if parsed_target else (1024 * 1024)
	best: tuple[float, int, str, str] | None = None
	for raw in candidates:
		match = _SIZE_TOKEN_RE.fullmatch(str(raw or "").lower())
		if not match:
			continue
		sw, sh = int(match.group(1)), int(match.group(2))
		diff = abs((sw / sh) - target_val)
		area_diff = abs((sw * sh) - target_area)
		if best is None or (diff, area_diff) < (best[0], best[1]):
			div = math.gcd(sw, sh)
			best = (diff, area_diff, f"{sw}x{sh}", f"{sw // div}:{sh // div}")
	return (best[2], best[3]) if best is not None else None


def _extract_safe_http_detail(res, api_key: str) -> str:
	raw_text = str(getattr(res, "text", "") or "").strip()
	if not raw_text:
		return ""
	candidate = ""
	try:
		parsed = res.json()
	except Exception as exc:
		log_exception("AIOS Image HTTP Detail JSON", exc=exc)
		parsed = None
	if isinstance(parsed, dict):
		err_obj = parsed.get("error")
		if isinstance(err_obj, dict) and err_obj.get("message"):
			candidate = str(err_obj["message"])
		elif parsed.get("message"):
			candidate = str(parsed["message"])
	if not candidate:
		candidate = raw_text
	safe_detail = _mask_secret(candidate, api_key).strip()
	if "http://" in safe_detail.lower() or "https://" in safe_detail.lower():
		return ""
	return " ".join(safe_detail.split())[:160]


def _raise_classified_http_error(
	provider_label: str,
	res,
	api_key: str,
	*,
	requested_ratio: str = "",
	requested_size: str = "",
	discovered: dict | None = None,
):
	status_code = int(getattr(res, "status_code", 0) or 0)
	raw_body = str(getattr(res, "text", "") or "")
	_log_image_error(
		f"AIOS Image {provider_label} HTTP",
		context=f"status={status_code}; body={raw_body[:400]}",
		api_key=api_key,
	)
	lowered = raw_body.lower()
	caps = discovered if isinstance(discovered, dict) else _extract_supported_capabilities(raw_body)
	ratios = list(caps.get("ratios") or [])
	sizes = list(caps.get("sizes") or [])

	if ratios:
		raise ImageGenerationError(
			"UNSUPPORTED_ASPECT_RATIO",
			f"Rasio aspek '{requested_ratio}' tidak didukung oleh model ini. "
			f"Pilihan rasio resmi dari provider: {', '.join(ratios)}. Tawarkan rasio terdekat tersebut ke client.",
		)
	if sizes:
		raise ImageGenerationError(
			"INVALID_IMAGE_SIZE",
			f"Ukuran gambar '{requested_size}' tidak didukung oleh model ini. "
			f"Ukuran resmi dari provider: {', '.join(sizes)}. Sesuaikan rasio ke salah satu ukuran tersebut.",
		)
	if status_code in (400, 422) and any(kw in lowered for kw in ("aspect", "ratio", "dimension", "size")):
		raise ImageGenerationError(
			"UNSUPPORTED_ASPECT_RATIO",
			f"Rasio aspek '{requested_ratio}' atau ukuran '{requested_size}' ditolak layanan gambar. "
			"Sarankan rasio standar seperti 1:1, 3:4, 4:3, atau 16:9.",
		)
	if status_code in (400, 403, 422, 451) and any(kw in lowered for kw in _POLICY_HINT_KEYWORDS):
		raise ImageGenerationError(
			"CONTENT_POLICY_REJECTED",
			"Prompt atau gambar referensi ditolak filter keamanan konten layanan gambar. "
			"Sarankan client mengubah deskripsi visual atau elemen teks agar lebih netral.",
		)
	if status_code == 413 or (status_code in (400, 422) and any(kw in lowered for kw in _IMAGE_INPUT_HINT_KEYWORDS)):
		code = "IMAGE_PAYLOAD_TOO_LARGE" if status_code == 413 or "too large" in lowered else "INVALID_REFERENCE_IMAGE"
		raise ImageGenerationError(
			code,
			"Foto referensi tidak dapat diproses atau ukurannya terlalu besar bagi layanan gambar. "
			"Minta client mengunggah ulang foto produk berformat PNG/JPG dengan ukuran lebih ringkas.",
		)
	if status_code == 429:
		raise ImageGenerationError(
			"RATE_LIMITED",
			"Layanan pembuatan gambar sedang mencapai batas permintaan (rate limit). "
			"Sarankan client menunggu sejenak lalu mencoba kembali.",
		)
	if status_code >= 500:
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar eksternal sedang mengalami gangguan sementara di sisi server provider. "
			"Sarankan client mencoba kembali beberapa saat lagi.",
		)
	if status_code in (401, 402, 403, 404):
		if status_code == 402 or "quota" in lowered or "credit" in lowered or "billing" in lowered:
			raise ImageGenerationError(
				"IMAGE_PROVIDER_AUTH_OR_CONFIG_ERROR",
				"Kuota atau saldo layanan pembuatan gambar pada konfigurasi AIOS Setting habis. "
				"Informasikan client agar menghubungi admin workspace untuk memperbarui kuota.",
			)
		if status_code == 404:
			raise ImageGenerationError(
				"IMAGE_PROVIDER_AUTH_OR_CONFIG_ERROR",
				"Model atau endpoint layanan pembuatan gambar pada konfigurasi AIOS Setting tidak ditemukan. "
				"Informasikan client agar menghubungi admin workspace untuk memeriksa pengaturan Image Generation.",
			)
		raise ImageGenerationError(
			"IMAGE_PROVIDER_AUTH_OR_CONFIG_ERROR",
			"Autentikasi atau izin layanan pembuatan gambar di konfigurasi AIOS Setting ditolak. "
			"Informasikan client agar menghubungi admin workspace tanpa mengajak coba ulang percuma.",
		)

	safe_detail = _extract_safe_http_detail(res, api_key)
	detail_suffix = f": {safe_detail}" if safe_detail else "."
	raise ImageGenerationError(
		"IMAGE_PROVIDER_REJECTED",
		f"Permintaan ditolak layanan pembuatan gambar (HTTP {status_code}){detail_suffix}",
	)


class ImageGenerationError(Exception):
	"""Controlled image generation failure with safe message and code."""

	def __init__(self, code: str, message: str):
		super().__init__(message)
		self.code = code
		self.message = message


def _mask_secret(text: str, api_key: str = "") -> str:
	raw = str(text or "")
	if api_key:
		raw = raw.replace(api_key, REDACTED)
	return sanitize_text(raw)


def _log_image_error(title: str, exc: BaseException | None = None, *, context: str = "", api_key: str = "") -> None:
	safe_ctx = _mask_secret(context, api_key)
	safe_exc = Exception(_mask_secret(str(exc), api_key)) if exc is not None else None
	log_exception(title, exc=safe_exc, context=safe_ctx)


def get_image_config() -> dict:
	"""Read Image Generation config from AIOS Setting; fail explicitly when incomplete."""
	setting = frappe.get_single("AIOS Setting")
	provider = str(setting.get("image_provider") or "").strip().lower()
	base_url = str(setting.get("image_base_url") or "").strip().rstrip("/")
	model = str(setting.get("image_model") or "").strip()
	api_key = str(setting.get_password("image_api_key", raise_exception=False) or "").strip()
	account_id = str(setting.get("image_account_id") or "").strip()

	if not provider:
		frappe.throw("Image Provider belum diisi di AIOS Setting.", frappe.ValidationError)
	if provider not in SUPPORTED_IMAGE_PROVIDERS:
		frappe.throw(f"Image Provider tidak didukung: {provider}.", frappe.ValidationError)
	if not base_url:
		frappe.throw("Image Base URL belum diisi di AIOS Setting.", frappe.ValidationError)
	if not model:
		frappe.throw("Image Model belum diisi di AIOS Setting.", frappe.ValidationError)
	if not api_key:
		frappe.throw("Image API Key belum diisi di AIOS Setting.", frappe.ValidationError)
	if provider == "cloudflare_workers_ai" and not account_id:
		frappe.throw(
			"Image Account ID wajib diisi di AIOS Setting untuk Cloudflare Workers AI.",
			frappe.ValidationError,
		)

	raw_timeout = setting.get("image_timeout_seconds")
	timeout = DEFAULT_IMAGE_TIMEOUT_SECONDS
	if raw_timeout not in (None, ""):
		try:
			parsed_timeout = float(raw_timeout)
			if parsed_timeout > 0:
				timeout = parsed_timeout
		except (TypeError, ValueError) as exc:
			log_exception("AIOS Image Config Timeout", exc=exc)

	return {
		"provider": provider,
		"base_url": base_url,
		"model": model,
		"api_key": api_key,
		"account_id": account_id,
		"timeout": timeout,
	}


def _detect_image_mime(raw: bytes) -> str:
	for ext, mime in (
		("png", IMAGE_MIME_BY_EXTENSION["png"]),
		("jpg", IMAGE_MIME_BY_EXTENSION["jpg"]),
		("webp", IMAGE_MIME_BY_EXTENSION["webp"]),
	):
		try:
			validate_image_magic_bytes(raw, ext)
			return mime
		except WorkspaceError as exc:
			# Check next candidate image format signature.
			if exc.code != "INVALID_IMAGE_CONTENT":
				raise
	raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Hasil gambar dari provider tidak valid.")


def _decode_data_uri(uri: str) -> bytes:
	if "," not in uri:
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Format data URI gambar tidak valid.")
	_, b64_part = uri.split(",", 1)
	try:
		return base64.b64decode(b64_part, validate=True)
	except Exception as exc:
		log_exception("AIOS Image Decode URI", exc=exc)
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Data gambar base64 tidak valid.") from exc


def _download_image_url(url: str, timeout: float, api_key: str) -> bytes:
	from aios_v1.lib.web_market_research import _FetchFailure, fetch_public_bytes

	try:
		return fetch_public_bytes(
			url,
			allow_query=True,
			max_bytes=MAX_DOWNLOAD_IMAGE_BYTES,
			read_timeout=timeout,
		)
	except _FetchFailure as exc:
		_log_image_error("AIOS Image Download SSRF", exc=exc, context=exc.code, api_key=api_key)
		if exc.code == "RESPONSE_TOO_LARGE":
			raise ImageGenerationError("IMAGE_OUTPUT_TOO_LARGE", "Ukuran gambar hasil melebihi batas.") from exc
		if exc.code in {
			"PRIVATE_ADDRESS_DENIED",
			"DNS_RESOLUTION_FAILED",
			"URL_INVALID",
			"URL_SCHEME_DENIED",
			"URL_USERINFO_DENIED",
			"URL_PORT_DENIED",
			"URL_QUERY_DENIED",
			"REDIRECT_DENIED",
			"REDIRECT_LIMIT",
		}:
			raise ImageGenerationError("IMAGE_DOWNLOAD_DENIED", "URL hasil gambar tidak diizinkan.") from exc
		raise ImageGenerationError("IMAGE_DOWNLOAD_FAILED", "Gagal mengunduh hasil gambar.") from exc
	except Exception as exc:
		_log_image_error("AIOS Image Download", exc=exc, api_key=api_key)
		raise ImageGenerationError("IMAGE_DOWNLOAD_FAILED", "Gagal mengunduh hasil gambar.") from exc


def _extract_openai_image_bytes(payload: dict, timeout: float, api_key: str) -> tuple[bytes, str]:
	data_list = payload.get("data") if isinstance(payload, dict) else None
	if not isinstance(data_list, list) or not data_list or not isinstance(data_list[0], dict):
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons provider gambar tidak berisi data gambar.")
	first = data_list[0]
	b64_val = first.get("b64_json")
	if isinstance(b64_val, str) and b64_val.strip():
		try:
			raw = base64.b64decode(b64_val.strip(), validate=False)
		except Exception as exc:
			_log_image_error("AIOS Image Decode B64", exc=exc, api_key=api_key)
			raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Data base64 gambar tidak valid.") from exc
		return raw, _detect_image_mime(raw)

	url_val = first.get("url")
	if isinstance(url_val, str) and url_val.strip():
		cleaned = url_val.strip()
		raw = _decode_data_uri(cleaned) if cleaned.startswith("data:") else _download_image_url(cleaned, timeout, api_key)
		return raw, _detect_image_mime(raw)

	raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons provider gambar kosong.")


def _downscale_for_cloudflare(raw_bytes: bytes) -> tuple[bytes, str]:
	"""Ensure reference image is < 512x512 while guarding against decompression bombs."""
	prev_max_pixels = Image.MAX_IMAGE_PIXELS
	Image.MAX_IMAGE_PIXELS = MAX_DOWNSCALE_PIXELS
	try:
		with warnings.catch_warnings():
			warnings.simplefilter("error", Image.DecompressionBombWarning)
			with Image.open(BytesIO(raw_bytes)) as img:
				if img.width * img.height > MAX_DOWNSCALE_PIXELS:
					raise ImageGenerationError(
						"IMAGE_TOO_LARGE_PIXELS",
						"Resolusi gambar referensi terlalu besar untuk diproses.",
					)
				if img.width <= CLOUDFLARE_MAX_EDGE and img.height <= CLOUDFLARE_MAX_EDGE:
					return raw_bytes, _detect_image_mime(raw_bytes)
				img_converted = img.convert("RGBA") if img.mode not in ("RGB", "RGBA") else img.copy()
				img_converted.thumbnail((CLOUDFLARE_MAX_EDGE, CLOUDFLARE_MAX_EDGE), Image.Resampling.LANCZOS)
				buf = BytesIO()
				img_converted.save(buf, format="PNG")
				return buf.getvalue(), "image/png"
	except ImageGenerationError:
		raise
	except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
		log_exception("AIOS Image Decompression Bomb", exc=exc)
		raise ImageGenerationError(
			"IMAGE_TOO_LARGE_PIXELS",
			"Resolusi gambar referensi melebihi batas aman piksel.",
		) from exc
	except Exception as exc:
		log_exception("AIOS Image Downscale", exc=exc)
		raise ImageGenerationError(
			"INVALID_REFERENCE_IMAGE",
			"Gambar referensi tidak dapat dibaca atau rusak.",
		) from exc
	finally:
		Image.MAX_IMAGE_PIXELS = prev_max_pixels


def _post_agnes_ai(cfg: dict, prompt: str, refs: list[dict], aspect_ratio: str, size: str):
	base_url = cfg["base_url"]
	endpoint = f"{base_url}/images/generations" if base_url.endswith("/v1") else f"{base_url}/v1/images/generations"
	ref_uris = [
		f"data:{item.get('mime') or 'image/png'};base64,{base64.b64encode(item['bytes']).decode('ascii')}"
		for item in refs[:3]
		if isinstance(item, dict) and item.get("bytes")
	]
	body: dict = {
		"model": cfg["model"],
		"prompt": prompt,
		"size": size,
		"aspect_ratio": aspect_ratio,
		"extra_body": {"response_format": "b64_json"},
	}
	if ref_uris:
		body["image"] = ref_uris

	headers = {"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"}
	try:
		return requests.post(endpoint, headers=headers, json=body, timeout=cfg["timeout"])
	except requests.exceptions.Timeout as exc:
		_log_image_error("AIOS Image Agnes Timeout", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar gagal dihubungi (batas waktu habis). Sarankan client mencoba lagi beberapa saat lagi.",
		) from exc
	except Exception as exc:
		_log_image_error("AIOS Image Agnes Request", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar gagal dihubungi. Pastikan koneksi atau endpoint layanan gambar valid.",
		) from exc


def _parse_agnes_response(cfg: dict, res) -> tuple[bytes, str]:
	try:
		payload = res.json()
	except Exception as exc:
		_log_image_error("AIOS Image Agnes JSON", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons layanan gambar tidak valid.") from exc

	return _extract_openai_image_bytes(payload, cfg["timeout"], cfg["api_key"])


def _parse_cloudflare_dimensions(size: str) -> tuple[int, int]:
	raw = str(size or "").strip().lower()
	parts = raw.split("x")
	if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
		raise ImageGenerationError(
			"INVALID_IMAGE_SIZE",
			"Ukuran gambar Cloudflare harus berformat WxH yang valid (256-1920, kelipatan 16).",
		)
	width, height = int(parts[0]), int(parts[1])
	for dim in (width, height):
		if dim < CLOUDFLARE_MIN_DIM or dim > CLOUDFLARE_MAX_DIM or dim % CLOUDFLARE_DIM_STEP != 0:
			raise ImageGenerationError(
				"INVALID_IMAGE_SIZE",
				"Dimensi gambar Cloudflare harus antara 256-1920 piksel dan kelipatan 16.",
			)
	return width, height


def _post_cloudflare(cfg: dict, prompt: str, refs: list[dict], size: str = "1024x1024"):
	width, height = _parse_cloudflare_dimensions(size)
	endpoint = f"{cfg['base_url']}/accounts/{cfg['account_id']}/ai/run/{cfg['model']}"
	# Always use multipart/form-data even when refs is empty (FLUX.2 klein 4B requirement).
	files_payload: dict = {
		"prompt": (None, prompt),
		"width": (None, str(width)),
		"height": (None, str(height)),
	}
	for idx, item in enumerate(refs[:4]):
		if not isinstance(item, dict) or not item.get("bytes"):
			continue
		resized_bytes, mime = _downscale_for_cloudflare(item["bytes"])
		fname = item.get("file_name") or f"ref_{idx}.png"
		files_payload[f"input_image_{idx}"] = (fname, resized_bytes, mime)

	headers = {"Authorization": f"Bearer {cfg['api_key']}"}
	try:
		return requests.post(
			endpoint,
			headers=headers,
			files=files_payload,
			timeout=cfg["timeout"],
		)
	except requests.exceptions.Timeout as exc:
		_log_image_error("AIOS Image Cloudflare Timeout", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar gagal dihubungi (batas waktu habis). Sarankan client mencoba lagi beberapa saat lagi.",
		) from exc
	except Exception as exc:
		_log_image_error("AIOS Image Cloudflare Request", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar gagal dihubungi. Pastikan koneksi atau endpoint layanan gambar valid.",
		) from exc


def _parse_cloudflare_response(cfg: dict, res) -> tuple[bytes, str]:
	content_type = str(res.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
	if content_type.startswith("image/"):
		raw = bytes(res.content or b"")
		return raw, _detect_image_mime(raw)

	try:
		payload = res.json()
	except Exception as exc:
		_log_image_error("AIOS Image Cloudflare JSON", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons layanan gambar tidak valid.") from exc

	b64_img = ((payload.get("result") or {}) if isinstance(payload, dict) else {}).get("image")
	if isinstance(b64_img, str) and b64_img.strip():
		try:
			raw = base64.b64decode(b64_img.strip(), validate=False)
		except Exception as exc:
			_log_image_error("AIOS Image Cloudflare Decode", exc=exc, api_key=cfg["api_key"])
			raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Data gambar Cloudflare tidak valid.") from exc
		return raw, _detect_image_mime(raw)

	raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons layanan gambar Cloudflare kosong.")


def _post_openai_compatible(cfg: dict, prompt: str, refs: list[dict], size: str):
	base_url = cfg["base_url"]
	prefix = base_url if base_url.endswith("/v1") else f"{base_url}/v1"
	headers = {"Authorization": f"Bearer {cfg['api_key']}"}
	valid_refs = [item for item in refs[:4] if isinstance(item, dict) and item.get("bytes")]

	try:
		if valid_refs:
			endpoint = f"{prefix}/images/edits"
			files_list = [
				(
					"image",
					(
						item.get("file_name") or f"ref_{idx}.png",
						item["bytes"],
						item.get("mime") or "image/png",
					),
				)
				for idx, item in enumerate(valid_refs)
			]
			return requests.post(
				endpoint,
				headers=headers,
				data={"model": cfg["model"], "prompt": prompt, "size": size},
				files=files_list,
				timeout=cfg["timeout"],
			)
		endpoint = f"{prefix}/images/generations"
		return requests.post(
			endpoint,
			headers={**headers, "Content-Type": "application/json"},
			json={"model": cfg["model"], "prompt": prompt, "size": size, "response_format": "b64_json"},
			timeout=cfg["timeout"],
		)
	except requests.exceptions.Timeout as exc:
		_log_image_error("AIOS Image OpenAI-Compat Timeout", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar gagal dihubungi (batas waktu habis). Sarankan client mencoba lagi beberapa saat lagi.",
		) from exc
	except Exception as exc:
		_log_image_error("AIOS Image OpenAI-Compat Request", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError(
			"IMAGE_PROVIDER_UNAVAILABLE",
			"Layanan pembuatan gambar gagal dihubungi. Pastikan koneksi atau endpoint layanan gambar valid.",
		) from exc


def _parse_openai_compatible_response(cfg: dict, res) -> tuple[bytes, str]:
	try:
		payload = res.json()
	except Exception as exc:
		_log_image_error("AIOS Image OpenAI-Compat JSON", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons layanan gambar tidak valid.") from exc

	return _extract_openai_image_bytes(payload, cfg["timeout"], cfg["api_key"])


def _remap_from_capabilities(
	ratio: str,
	size: str,
	caps: dict,
	*,
	provider: str,
	explicit_size: bool,
) -> tuple[str, str]:
	if not isinstance(caps, dict) or not caps:
		return ratio, size

	rw, rh, norm_ratio = _parse_aspect_ratio(ratio)
	next_ratio = norm_ratio
	next_size = size

	allowed_ratios = list(caps.get("ratios") or [])
	if provider == "agnes_ai" and allowed_ratios and norm_ratio not in allowed_ratios:
		nearest = _select_nearest_ratio(rw, rh, allowed_ratios)
		if nearest:
			next_ratio = nearest
			if not explicit_size:
				nw, nh, _ = _parse_aspect_ratio(nearest)
				next_size = _compute_size_for_ratio(nw, nh)

	allowed_sizes = [str(s).lower() for s in (caps.get("sizes") or [])]
	if allowed_sizes and not explicit_size and next_size.lower() not in allowed_sizes:
		nw, nh, _ = _parse_aspect_ratio(next_ratio)
		selected = _select_nearest_size(nw, nh, next_size, allowed_sizes)
		if selected:
			next_size, mapped_ratio = selected
			if not allowed_ratios:
				next_ratio = mapped_ratio

	return next_ratio, next_size


def _invoke_with_discovery(
	cfg: dict,
	provider_label: str,
	post_fn,
	parse_fn,
	*,
	requested_ratio: str,
	effective_ratio: str,
	effective_size: str,
	explicit_size: bool,
) -> tuple[bytes, str, str, str]:
	res = post_fn(effective_ratio, effective_size)
	if res.ok:
		img_bytes, mime = parse_fn(res)
		return img_bytes, mime, effective_ratio, effective_size

	status_code = int(getattr(res, "status_code", 0) or 0)
	discovered = _extract_supported_capabilities(getattr(res, "text", "")) if status_code in (400, 422) else {}
	if discovered:
		_save_cached_capabilities(cfg, discovered)
		next_ratio, next_size = _remap_from_capabilities(
			effective_ratio,
			effective_size,
			discovered,
			provider=cfg["provider"],
			explicit_size=explicit_size,
		)
		if (next_ratio, next_size) != (effective_ratio, effective_size):
			retry_res = post_fn(next_ratio, next_size)
			if retry_res.ok:
				img_bytes, mime = parse_fn(retry_res)
				return img_bytes, mime, next_ratio, next_size
			_raise_classified_http_error(
				provider_label,
				retry_res,
				cfg["api_key"],
				requested_ratio=next_ratio,
				requested_size=next_size,
				discovered=discovered,
			)

	_raise_classified_http_error(
		provider_label,
		res,
		cfg["api_key"],
		requested_ratio=requested_ratio,
		requested_size=effective_size,
		discovered=discovered,
	)


def generate_image(
	prompt: str,
	reference_images: list[dict] | None = None,
	aspect_ratio: str = "1:1",
	size: str | None = None,
) -> dict:
	"""Generate an image via the configured provider in AIOS Setting."""
	clean_prompt = str(prompt or "").strip()
	if not clean_prompt:
		raise ImageGenerationError("PROMPT_REQUIRED", "Prompt gambar wajib diisi.")

	rw, rh, requested_ratio = _parse_aspect_ratio(aspect_ratio)
	cfg = get_image_config()
	refs = list(reference_images or [])
	explicit_size = bool(size is not None and str(size).strip())
	resolved_size = str(size).strip() if explicit_size else _compute_size_for_ratio(rw, rh)
	provider = cfg["provider"]

	cached_caps = _load_cached_capabilities(cfg)
	effective_ratio, effective_size = _remap_from_capabilities(
		requested_ratio,
		resolved_size,
		cached_caps,
		provider=provider,
		explicit_size=explicit_size,
	)

	if provider == "agnes_ai":
		img_bytes, mime, actual_ratio, actual_size = _invoke_with_discovery(
			cfg,
			"Agnes",
			lambda r, s: _post_agnes_ai(cfg, clean_prompt, refs, r, s),
			lambda res: _parse_agnes_response(cfg, res),
			requested_ratio=requested_ratio,
			effective_ratio=effective_ratio,
			effective_size=effective_size,
			explicit_size=explicit_size,
		)
	elif provider == "cloudflare_workers_ai":
		img_bytes, mime, actual_ratio, actual_size = _invoke_with_discovery(
			cfg,
			"Cloudflare",
			lambda _r, s: _post_cloudflare(cfg, clean_prompt, refs, s),
			lambda res: _parse_cloudflare_response(cfg, res),
			requested_ratio=requested_ratio,
			effective_ratio=effective_ratio,
			effective_size=effective_size,
			explicit_size=explicit_size,
		)
	elif provider == "openai_compatible":
		img_bytes, mime, actual_ratio, actual_size = _invoke_with_discovery(
			cfg,
			"OpenAI-Compat",
			lambda _r, s: _post_openai_compatible(cfg, clean_prompt, refs, s),
			lambda res: _parse_openai_compatible_response(cfg, res),
			requested_ratio=requested_ratio,
			effective_ratio=effective_ratio,
			effective_size=effective_size,
			explicit_size=explicit_size,
		)
	else:
		raise ImageGenerationError("UNSUPPORTED_PROVIDER", f"Image Provider tidak didukung: {provider}.")

	return {
		"bytes": img_bytes,
		"mime": mime,
		"provider": provider,
		"model": cfg["model"],
		"aspect_ratio": actual_ratio,
		"requested_aspect_ratio": requested_ratio,
		"size": actual_size,
	}
