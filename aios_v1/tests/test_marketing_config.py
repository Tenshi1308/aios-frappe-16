"""Unit tests for AIOS Setting sections and marketing config loaders (Task 1)."""

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe

AIOS_SETTING_JSON = (
	Path(__file__).resolve().parents[1] / "aios_v1" / "doctype" / "aios_setting" / "aios_setting.json"
)


def _fake_setting(**values):
	data = {
		"api_key": "llm-secret-1234",
		"base_url": "https://example.invalid/v1",
		"model_name": "gemini-3.5-flash-lite",
		"temperature": 0.2,
		"default_max_tokens": 8192,
		"image_provider": "",
		"image_base_url": "",
		"image_model": "",
		"image_api_key": "",
		"image_account_id": "",
		"image_timeout_seconds": 90,
		"search_provider": "",
		"search_api_key": "",
	}
	data.update(values)

	doc = MagicMock()
	doc.get.side_effect = lambda key, default=None: data.get(key, default)

	def _get_password(fieldname, raise_exception=True):
		val = data.get(fieldname)
		if not val and raise_exception:
			raise frappe.AuthenticationError(f"Missing {fieldname}")
		return val

	doc.get_password.side_effect = _get_password
	for k, v in data.items():
		setattr(doc, k, v)
	return doc


class TestAiosSettingSchema(unittest.TestCase):
	def test_aios_setting_has_four_sections_and_password_keys(self):
		raw = json.loads(AIOS_SETTING_JSON.read_text(encoding="utf-8"))
		fields = raw.get("fields") or []
		field_order = raw.get("field_order") or []

		sections = [f for f in fields if f.get("fieldtype") == "Section Break"]
		self.assertEqual(len(sections), 4)
		self.assertEqual(
			[s.get("label") for s in sections],
			["Company & Quota", "Text LLM Configuration", "Image Generation", "Web Search"],
		)

		by_name = {f["fieldname"]: f for f in fields}
		for key_field in ("api_key", "image_api_key", "search_api_key"):
			self.assertIn(key_field, by_name)
			self.assertEqual(by_name[key_field].get("fieldtype"), "Password")

		for existing_field in (
			"default_company",
			"company_context_persona",
			"site_token_limit",
			"site_tokens_used",
			"max_users",
			"system_ethos",
			"api_key",
			"base_url",
			"model_name",
			"temperature",
			"default_max_tokens",
			"context_window_limit",
			"compact_threshold_percent",
		):
			self.assertIn(existing_field, by_name)
			self.assertIn(existing_field, field_order)

		self.assertIn("agnes_ai", by_name["image_provider"].get("options", ""))
		self.assertIn("cloudflare_workers_ai", by_name["image_provider"].get("options", ""))
		self.assertIn("openai_compatible", by_name["image_provider"].get("options", ""))
		self.assertIn("tavily", by_name["search_provider"].get("options", ""))
		self.assertIn("serper", by_name["search_provider"].get("options", ""))
		self.assertIn("brave", by_name["search_provider"].get("options", ""))


class TestMarketingConfigLoaders(unittest.TestCase):
	def test_get_image_config_requires_provider_url_model_key(self):
		from aios_v1.lib.image_client import get_image_config

		cases = [
			{},
			{"image_provider": "agnes_ai"},
			{"image_provider": "agnes_ai", "image_base_url": "https://img.example.invalid"},
			{
				"image_provider": "agnes_ai",
				"image_base_url": "https://img.example.invalid",
				"image_model": "agnes-image-2.5-flash",
			},
			{
				"image_provider": "cloudflare_workers_ai",
				"image_base_url": "https://api.cloudflare.com/client/v4",
				"image_model": "@cf/black-forest-labs/flux-2-klein-4b",
				"image_api_key": "cf-secret",
				"image_account_id": "",
			},
			{
				"image_provider": "unknown_vendor",
				"image_base_url": "https://img.example.invalid",
				"image_model": "m1",
				"image_api_key": "k1",
			},
		]
		for overrides in cases:
			with (
				self.subTest(overrides=overrides),
				patch("aios_v1.lib.image_client.frappe.get_single", return_value=_fake_setting(**overrides)),
			):
				with self.assertRaises(frappe.ValidationError):
					get_image_config()

	def test_get_image_config_returns_clean_dict_when_configured(self):
		from aios_v1.lib.image_client import get_image_config

		setting = _fake_setting(
			image_provider="agnes_ai",
			image_base_url="https://img.example.invalid/",
			image_model="agnes-image-2.5-flash",
			image_api_key="img-secret-999",
			image_timeout_seconds=120,
		)
		with patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting):
			cfg = get_image_config()
		self.assertEqual(
			cfg,
			{
				"provider": "agnes_ai",
				"base_url": "https://img.example.invalid",
				"model": "agnes-image-2.5-flash",
				"api_key": "img-secret-999",
				"account_id": "",
				"timeout": 120.0,
			},
		)

	def test_get_search_config_returns_none_gracefully_when_unconfigured(self):
		from aios_v1.lib.web_market_research import get_search_config

		for overrides in (
			{},
			{"search_provider": "tavily", "search_api_key": ""},
			{"search_provider": "", "search_api_key": "secret"},
		):
			with (
				self.subTest(overrides=overrides),
				patch(
					"aios_v1.lib.web_market_research.frappe.get_single",
					return_value=_fake_setting(**overrides),
				),
			):
				self.assertIsNone(get_search_config())

	def test_get_search_config_returns_provider_and_key_when_configured(self):
		from aios_v1.lib.web_market_research import get_search_config

		setting = _fake_setting(search_provider="tavily", search_api_key="tvly-secret-123")
		with patch("aios_v1.lib.web_market_research.frappe.get_single", return_value=setting):
			cfg = get_search_config()
		self.assertEqual(cfg, {"provider": "tavily", "api_key": "tvly-secret-123"})
