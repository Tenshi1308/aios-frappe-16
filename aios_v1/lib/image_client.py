"""Image generation client config and provider adapters (Agnes AI, Cloudflare Workers AI, OpenAI-compatible)."""

from __future__ import annotations

import frappe

from aios_v1.lib.error_utils import log_exception

SUPPORTED_IMAGE_PROVIDERS = frozenset({"agnes_ai", "cloudflare_workers_ai", "openai_compatible"})
DEFAULT_IMAGE_TIMEOUT_SECONDS = 90.0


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
