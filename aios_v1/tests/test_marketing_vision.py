"""Unit tests for automatic product photo visual analysis and Redis cache (Opsi D)."""

import json
import unittest
from unittest.mock import MagicMock, patch

import frappe


class TestMarketingVision(unittest.TestCase):
	def test_analyze_product_image_returns_structured_summary_and_records_usage(self):
		from aios_v1.lib.marketing_vision import (
			PRODUCT_VISION_JSON_SCHEMA,
			VISION_AGENT_KEY,
			analyze_product_image,
		)

		captured = {}

		def fake_completion(messages, max_tokens=None, temperature=None, timeout=None, response_format=None, usage=None):
			captured["messages"] = messages
			captured["temperature"] = temperature
			captured["response_format"] = response_format
			if usage is not None:
				usage.update(
					{
						"provider": "generativelanguage.googleapis.com",
						"model": "gemini-3.5-flash-lite",
						"prompt_tokens": 310,
						"completion_tokens": 60,
						"total_tokens": 370,
					}
				)
			return json.dumps(
				{
					"product_type": "Pouch kopi bubuk 250g",
					"dominant_colors": ["cokelat tua", "krem", "emas"],
					"brand_or_text": "Kopi Nusantara",
					"recommended_palette": ["krem hangat", "terakota lembut", "hijau zaitun"],
					"recommended_styles": ["luxury-premium", "minimalist-clean"],
					"visual_summary": "Kemasan pouch berdiri berwarna cokelat tua dengan aksen emas.",
				}
			)

		with (
			patch("aios_v1.lib.marketing_vision.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_vision.record_token_usage") as mock_usage,
		):
			out = analyze_product_image(b"img-bytes", "image/png", user="client@example.com", branch="marketing")

		self.assertIsNotNone(out)
		self.assertEqual(out["product_type"], "Pouch kopi bubuk 250g")
		self.assertEqual(out["brand_or_text"], "Kopi Nusantara")
		self.assertEqual(out["dominant_colors"], ["cokelat tua", "krem", "emas"])
		self.assertEqual(out["recommended_styles"], ["luxury-premium", "minimalist-clean"])
		self.assertEqual(captured["temperature"], 0.0)
		self.assertEqual(captured["response_format"], PRODUCT_VISION_JSON_SCHEMA)
		self.assertEqual(captured["messages"][1]["content"][1]["type"], "image_url")
		mock_usage.assert_called_once_with(
			user="client@example.com",
			provider="generativelanguage.googleapis.com",
			model="gemini-3.5-flash-lite",
			branch="marketing",
			agent=VISION_AGENT_KEY,
			input_tokens=310,
			output_tokens=60,
			total_tokens=370,
		)

	def test_analyze_product_image_fails_soft_on_api_error_or_bad_json(self):
		from aios_v1.lib.marketing_vision import analyze_product_image

		with (
			patch("aios_v1.lib.marketing_vision.chat_completion", side_effect=RuntimeError("timeout")),
			patch("aios_v1.lib.marketing_vision.log_exception") as mock_log,
			patch("aios_v1.lib.marketing_vision.record_token_usage"),
		):
			out = analyze_product_image(b"img-bytes", "image/png", user="u@example.com")

		self.assertIsNone(out)
		mock_log.assert_called()

		with (
			patch("aios_v1.lib.marketing_vision.chat_completion", return_value="not-json"),
			patch("aios_v1.lib.marketing_vision.log_exception") as mock_log2,
			patch("aios_v1.lib.marketing_vision.record_token_usage"),
		):
			out2 = analyze_product_image(b"img-bytes", "image/png", user="u@example.com")

		self.assertIsNone(out2)
		mock_log2.assert_called()

	def test_get_or_analyze_product_image_validates_ownership_and_caches_per_user_and_file(self):
		from aios_v1.lib.marketing_vision import get_or_analyze_product_image
		from aios_v1.lib.workspace import WorkspaceError

		cache_store = {}
		fake_cache = MagicMock()
		fake_cache.get_value.side_effect = lambda key: cache_store.get(key)
		fake_cache.set_value.side_effect = lambda key, val, expires_in_sec=None: cache_store.__setitem__(key, val)

		sample_ref = {"file_id": "file-123", "bytes": b"png-data", "mime": "image/png", "file_name": "kopi.png"}
		sample_analysis = {
			"product_type": "Botol sirup",
			"dominant_colors": ["merah", "putih"],
			"brand_or_text": "Sirup Segar",
			"recommended_palette": ["putih gading", "hijau mint"],
			"recommended_styles": ["promotional-pop", "lifestyle-ambient"],
			"visual_summary": "Botol kaca bening berisi sirup merah.",
		}

		with (
			patch("aios_v1.lib.marketing_vision.read_private_file_bytes", return_value=sample_ref) as mock_read,
			patch("aios_v1.lib.marketing_vision.analyze_product_image", return_value=sample_analysis) as mock_analyze,
			patch("aios_v1.lib.marketing_vision.frappe.cache", return_value=fake_cache),
		):
			first = get_or_analyze_product_image("file-123", "501", "owner@example.com")
			second = get_or_analyze_product_image("file-123", "501", "owner@example.com")

		self.assertEqual(first, sample_analysis)
		self.assertEqual(second, sample_analysis)
		self.assertEqual(mock_read.call_count, 2)
		mock_analyze.assert_called_once()
		self.assertIn("aios:marketing:vision:v2:owner@example.com:file-123", cache_store)

		# Ownership failure must deny before reading cache even if cache is populated.
		with (
			patch(
				"aios_v1.lib.marketing_vision.read_private_file_bytes",
				side_effect=WorkspaceError(403, "FILE_FORBIDDEN", "Ditolak"),
			),
			patch("aios_v1.lib.marketing_vision.log_exception"),
			patch("aios_v1.lib.marketing_vision.frappe.cache", return_value=fake_cache),
		):
			denied = get_or_analyze_product_image("file-123", "501", "other@example.com")
		self.assertIsNone(denied)

	def test_product_vision_schema_uses_dynamic_enum_and_filters_invalid_styles(self):
		from aios_v1.lib.marketing_vision import (
			_build_product_vision_schema,
			_parse_product_vision_response,
			format_product_vision_summary,
		)

		schema = _build_product_vision_schema()
		items_schema = schema["json_schema"]["schema"]["properties"]["recommended_styles"]["items"]
		self.assertEqual(len(items_schema["enum"]), 7)
		self.assertIn("minimalist-clean", items_schema["enum"])

		with patch("aios_v1.lib.marketing_vision.list_poster_style_keys", return_value=[]):
			no_enum_schema = _build_product_vision_schema()
		self.assertNotIn("enum", no_enum_schema["json_schema"]["schema"]["properties"]["recommended_styles"]["items"])

		from aios_v1.lib.workspace import WorkspaceError

		with (
			patch(
				"aios_v1.lib.marketing_vision.list_poster_style_keys",
				side_effect=WorkspaceError(500, "STYLES_CATALOG_UNAVAILABLE", "Rusak"),
			),
			patch("aios_v1.lib.marketing_vision.log_exception") as mock_log_schema,
		):
			fallback_schema = _build_product_vision_schema()
		self.assertNotIn("enum", fallback_schema["json_schema"]["schema"]["properties"]["recommended_styles"]["items"])
		mock_log_schema.assert_called_once()

		parsed = _parse_product_vision_response(
			json.dumps(
				{
					"product_type": "Botol serum",
					"dominant_colors": ["amber"],
					"brand_or_text": "Glow",
					"recommended_palette": ["krem"],
					"recommended_styles": ["luxury-premium", "gaya-ngasal", "minimalist-clean", "vintage-retro", "futuristic-tech"],
					"visual_summary": "Botol kaca amber.",
				}
			)
		)
		self.assertEqual(parsed["recommended_styles"], ["luxury-premium", "minimalist-clean", "vintage-retro"])
		summary = format_product_vision_summary(parsed)
		self.assertIn("luxury-premium", summary)
		self.assertIn("minimalist-clean", summary)
