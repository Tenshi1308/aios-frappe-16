"""Image generation client config and provider adapters (Agnes AI, Cloudflare Workers AI, OpenAI-compatible)."""

from __future__ import annotations

import base64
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

_ASPECT_RATIO_TO_SIZE = {
	"1:1": "1024x1024",
	"4:5": "1024x1280",
	"9:16": "1024x1792",
	"16:9": "1792x1024",
}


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


def _call_agnes_ai(cfg: dict, prompt: str, refs: list[dict], aspect_ratio: str, size: str) -> tuple[bytes, str]:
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
		res = requests.post(endpoint, headers=headers, json=body, timeout=cfg["timeout"])
	except Exception as exc:
		_log_image_error("AIOS Image Agnes Request", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("IMAGE_PROVIDER_ERROR", "Layanan pembuatan gambar gagal dihubungi.") from exc

	if not res.ok:
		_log_image_error(
			"AIOS Image Agnes HTTP",
			context=f"status={res.status_code}; body={res.text[:200]}",
			api_key=cfg["api_key"],
		)
		raise ImageGenerationError("IMAGE_PROVIDER_ERROR", "Layanan pembuatan gambar mengembalikan kesalahan.")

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


def _call_cloudflare(cfg: dict, prompt: str, refs: list[dict], size: str = "1024x1024") -> tuple[bytes, str]:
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
		res = requests.post(
			endpoint,
			headers=headers,
			files=files_payload,
			timeout=cfg["timeout"],
		)
	except Exception as exc:
		_log_image_error("AIOS Image Cloudflare Request", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("IMAGE_PROVIDER_ERROR", "Layanan pembuatan gambar gagal dihubungi.") from exc

	if not res.ok:
		_log_image_error(
			"AIOS Image Cloudflare HTTP",
			context=f"status={res.status_code}; body={res.text[:200]}",
			api_key=cfg["api_key"],
		)
		raise ImageGenerationError("IMAGE_PROVIDER_ERROR", "Layanan pembuatan gambar mengembalikan kesalahan.")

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


def _call_openai_compatible(cfg: dict, prompt: str, refs: list[dict], size: str) -> tuple[bytes, str]:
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
			res = requests.post(
				endpoint,
				headers=headers,
				data={"model": cfg["model"], "prompt": prompt, "size": size},
				files=files_list,
				timeout=cfg["timeout"],
			)
		else:
			endpoint = f"{prefix}/images/generations"
			res = requests.post(
				endpoint,
				headers={**headers, "Content-Type": "application/json"},
				json={"model": cfg["model"], "prompt": prompt, "size": size, "response_format": "b64_json"},
				timeout=cfg["timeout"],
			)
	except Exception as exc:
		_log_image_error("AIOS Image OpenAI-Compat Request", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("IMAGE_PROVIDER_ERROR", "Layanan pembuatan gambar gagal dihubungi.") from exc

	if not res.ok:
		_log_image_error(
			"AIOS Image OpenAI-Compat HTTP",
			context=f"status={res.status_code}; body={res.text[:200]}",
			api_key=cfg["api_key"],
		)
		raise ImageGenerationError("IMAGE_PROVIDER_ERROR", "Layanan pembuatan gambar mengembalikan kesalahan.")

	try:
		payload = res.json()
	except Exception as exc:
		_log_image_error("AIOS Image OpenAI-Compat JSON", exc=exc, api_key=cfg["api_key"])
		raise ImageGenerationError("INVALID_IMAGE_OUTPUT", "Respons layanan gambar tidak valid.") from exc

	return _extract_openai_image_bytes(payload, cfg["timeout"], cfg["api_key"])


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

	cfg = get_image_config()
	refs = list(reference_images or [])
	resolved_ratio = str(aspect_ratio or "1:1").strip()
	resolved_size = str(size or _ASPECT_RATIO_TO_SIZE.get(resolved_ratio, "1024x1024")).strip()
	provider = cfg["provider"]

	if provider == "agnes_ai":
		img_bytes, mime = _call_agnes_ai(cfg, clean_prompt, refs, resolved_ratio, resolved_size)
	elif provider == "cloudflare_workers_ai":
		img_bytes, mime = _call_cloudflare(cfg, clean_prompt, refs, resolved_size)
	elif provider == "openai_compatible":
		img_bytes, mime = _call_openai_compatible(cfg, clean_prompt, refs, resolved_size)
	else:
		raise ImageGenerationError("UNSUPPORTED_PROVIDER", f"Image Provider tidak didukung: {provider}.")

	return {
		"bytes": img_bytes,
		"mime": mime,
		"provider": provider,
		"model": cfg["model"],
	}
