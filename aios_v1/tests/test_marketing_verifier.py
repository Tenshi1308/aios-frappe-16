"""Unit tests for multimodal Vision Verifier (Task 4)."""

import json
import unittest
from unittest.mock import patch

import frappe


class TestMarketingVerifier(unittest.TestCase):
	def test_verify_poster_passed_sends_two_image_urls_and_records_usage(self):
		from aios_v1.lib.marketing_verifier import VERIFIER_JSON_SCHEMA, verify_poster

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
						"prompt_tokens": 520,
						"completion_tokens": 45,
						"total_tokens": 565,
					}
				)
			return json.dumps(
				{
					"passed": True,
					"product_match": True,
					"label_readable": True,
					"no_garbled_text": True,
					"issues": [],
				}
			)

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_verifier.record_token_usage") as mock_usage,
		):
			result = verify_poster(
				reference_bytes=b"ref-bytes",
				reference_mime="image/png",
				generated_bytes=b"gen-bytes",
				generated_mime="image/jpeg",
				design_plan="Tema promo Ramadan warna hijau emas",
				user="client@example.com",
				branch="marketing",
			)

		self.assertTrue(result["passed"])
		self.assertTrue(result["product_match"])
		self.assertTrue(result["label_readable"])
		self.assertTrue(result["no_garbled_text"])
		self.assertEqual(result["issues"], [])
		self.assertEqual(captured["temperature"], 0.0)
		self.assertEqual(captured["response_format"], VERIFIER_JSON_SCHEMA)

		user_content = captured["messages"][1]["content"]
		image_blocks = [item for item in user_content if isinstance(item, dict) and item.get("type") == "image_url"]
		self.assertEqual(len(image_blocks), 2)
		self.assertTrue(image_blocks[0]["image_url"]["url"].startswith("data:image/png;base64,"))
		self.assertTrue(image_blocks[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))

		mock_usage.assert_called_once_with(
			user="client@example.com",
			provider="generativelanguage.googleapis.com",
			model="gemini-3.5-flash-lite",
			branch="marketing",
			agent="marketing-verifier",
			input_tokens=520,
			output_tokens=45,
			total_tokens=565,
		)

	def test_verify_poster_failed_returns_issues(self):
		from aios_v1.lib.marketing_verifier import verify_poster

		def fake_completion(messages, **kwargs):
			usage = kwargs.get("usage")
			if usage is not None:
				usage.update({"provider": "p", "model": "m", "prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120})
			return json.dumps(
				{
					"passed": False,
					"product_match": True,
					"label_readable": False,
					"no_garbled_text": False,
					"issues": ["Teks nama merek pada kemasan buram", "Teks promo bawah terpotong"],
				}
			)

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			result = verify_poster(
				b"ref",
				"image/png",
				b"gen",
				"image/png",
				"Design plan",
				user="client@example.com",
			)

		self.assertFalse(result["passed"])
		self.assertEqual(len(result["issues"]), 2)
		self.assertIn("Teks nama merek pada kemasan buram", result["issues"])

	def test_verify_poster_invalid_json_or_api_failure_is_failsafe(self):
		from aios_v1.lib.marketing_verifier import verify_poster

		def fake_bad_json(messages, **kwargs):
			return "bukan json sama sekali"

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_bad_json),
			patch("aios_v1.lib.marketing_verifier.log_exception") as mock_log,
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			result = verify_poster(b"ref", "image/png", b"gen", "image/png", "Plan", user="u@example.com")

		self.assertFalse(result["passed"])
		self.assertTrue(result["issues"])
		mock_log.assert_called()

		def fake_failed_call(messages, **kwargs):
			usage = kwargs.get("usage")
			if usage is not None:
				usage["failed"] = True
			return ""

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_failed_call),
			patch("aios_v1.lib.marketing_verifier.log_exception") as mock_log2,
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			result2 = verify_poster(b"ref", "image/png", b"gen", "image/png", "Plan", user="u@example.com")

		self.assertFalse(result2["passed"])
		self.assertTrue(result2["issues"])
		mock_log2.assert_called()

	def test_chat_completion_forwards_multimodal_image_url_messages(self):
		from aios_v1.lib.llm_client import chat_completion

		mock_res = unittest.mock.MagicMock()
		mock_res.ok = True
		mock_res.json.return_value = {
			"choices": [{"message": {"content": '{"passed": true}'}}],
			"usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
		}
		multimodal_messages = [
			{
				"role": "user",
				"content": [
					{"type": "text", "text": "Cek gambar"},
					{"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
				],
			}
		]
		with (
			patch(
				"aios_v1.lib.llm_client.get_llm_config",
				return_value={
					"base_url": "https://llm.example.invalid/v1",
					"api_key": "llm-key",
					"model": "gemini-3.5-flash-lite",
					"temperature": 0.2,
					"default_max_tokens": 1024,
					"timeout": 30.0,
				},
			),
			patch("aios_v1.lib.llm_client.requests.post", return_value=mock_res) as mock_post,
		):
			out = chat_completion(multimodal_messages, temperature=0.0)

		self.assertEqual(out, '{"passed": true}')
		sent_msgs = mock_post.call_args.kwargs["json"]["messages"]
		self.assertEqual(sent_msgs[0]["content"][1]["type"], "image_url")

	def test_verify_poster_no_text_mode_adds_qa_guidance_and_passes_clean_photo(self):
		from aios_v1.lib.marketing_verifier import verify_poster

		captured = {}

		def fake_completion(messages, **kwargs):
			captured["messages"] = messages
			return json.dumps(
				{
					"passed": True,
					"product_match": True,
					"label_readable": True,
					"no_garbled_text": True,
					"issues": [],
				}
			)

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			result = verify_poster(
				b"ref",
				"image/png",
				b"gen",
				"image/png",
				"Tema: Minimalis Studio\nHeadline Utama: Tanpa teks\nRasio Aspek: 4:5",
				user="client@example.com",
			)

		self.assertTrue(result["passed"])
		self.assertEqual(result["issues"], [])
		self.assertIn("TANPA teks poster", captured["messages"][0]["content"])
		self.assertIn("TANPA TEKS POSTER", captured["messages"][1]["content"][0]["text"])

	def test_verify_poster_checks_objective_design_plan_directives_and_reports_mismatch(self):
		from aios_v1.lib.marketing_verifier import verify_poster

		captured = {}

		def fake_completion(messages, **kwargs):
			captured["messages"] = messages
			return json.dumps(
				{
					"passed": False,
					"product_match": True,
					"label_readable": True,
					"no_garbled_text": True,
					"issues": ["Arah cahaya tidak datang dari kanan sesuai permintaan; badge promo belum tampak"],
				}
			)

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			result = verify_poster(
				b"ref",
				"image/png",
				b"gen",
				"image/png",
				"Tema 12.12\nSubteks/Badge: Diskon 90%\nPencahayaan: satu arah dari kanan",
				user="client@example.com",
			)

		sys_prompt = captured["messages"][0]["content"]
		self.assertIn("kesesuaian arahan spesifik Design Plan", sys_prompt)
		self.assertIn("toleransi variasi artistik minor", sys_prompt)
		self.assertFalse(result["passed"])
		self.assertTrue(result["product_match"])
		self.assertEqual(len(result["issues"]), 1)
		self.assertIn("kanan", result["issues"][0])

	def test_verifier_prompt_strictly_fails_prominent_headline_typo(self):
		from aios_v1.lib.marketing_verifier import _VERIFIER_SYSTEM_PROMPT, _parse_verifier_response

		lowered = _VERIFIER_SYSTEM_PROMPT.lower()
		self.assertIn("headline utama", lowered)
		self.assertIn("no_garbled_text=false", lowered)
		self.assertIn("passed=false", lowered)

		parsed = _parse_verifier_response(
			json.dumps(
				{
					"passed": True,
					"product_match": True,
					"label_readable": True,
					"no_garbled_text": False,
					"issues": ["Typo mencolok pada headline utama"],
				}
			)
		)
		self.assertIsNotNone(parsed)
		self.assertFalse(parsed["passed"])
		self.assertFalse(parsed["no_garbled_text"])

	def test_verifier_prompt_checks_explicit_product_orientation_direction(self):
		from aios_v1.lib.marketing_verifier import _VERIFIER_SYSTEM_PROMPT, verify_poster

		lowered = _VERIFIER_SYSTEM_PROMPT.lower()
		self.assertIn("orientasi", lowered)
		self.assertIn("arah hadap", lowered)

		with (
			patch(
				"aios_v1.lib.marketing_verifier.chat_completion",
				return_value=json.dumps(
					{
						"passed": False,
						"product_match": True,
						"label_readable": True,
						"no_garbled_text": True,
						"issues": ["Laptop masih menghadap kiri, belum menghadap kanan sesuai Design Plan"],
					}
				),
			),
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			result = verify_poster(
				b"ref",
				"image/png",
				b"gen",
				"image/png",
				"Penyesuaian: laptop menghadap ke kanan",
				user="client@example.com",
			)

		self.assertFalse(result["passed"])
		self.assertIn("kanan", result["issues"][0])

	def test_verifier_schema_requires_spatial_observation_before_passed_and_distinguishes_side_vs_facing(self):
		from aios_v1.lib.marketing_verifier import (
			_VERIFIER_SYSTEM_PROMPT,
			VERIFIER_JSON_SCHEMA,
			verify_poster,
		)

		schema = VERIFIER_JSON_SCHEMA["json_schema"]["schema"]
		required_fields = schema["required"]
		self.assertIn("spatial_observation", required_fields)
		self.assertLess(
			required_fields.index("spatial_observation"),
			required_fields.index("passed"),
		)
		self.assertEqual(schema["properties"]["spatial_observation"], {"type": "string"})
		self.assertIn("spatial_observation", _VERIFIER_SYSTEM_PROMPT)
		self.assertIn("berada di sisi", _VERIFIER_SYSTEM_PROMPT.lower())

		obs_text = "Laptop berada di sisi kanan kanvas namun layar menghadap kiri, berlawanan dengan permintaan Design Plan."
		with (
			patch(
				"aios_v1.lib.marketing_verifier.chat_completion",
				return_value=json.dumps(
					{
						"spatial_observation": obs_text,
						"passed": False,
						"product_match": True,
						"label_readable": True,
						"no_garbled_text": True,
						"issues": ["Layar laptop masih menghadap kiri"],
					}
				),
			),
			patch("aios_v1.lib.marketing_verifier.record_token_usage"),
		):
			res = verify_poster(
				b"ref",
				"image/png",
				b"gen",
				"image/png",
				"Tema 12.12\nKonsep: laptop menghadap ke kanan",
				user="client@example.com",
			)
		self.assertFalse(res["passed"])
		self.assertEqual(res.get("spatial_observation"), obs_text)

	def test_verify_poster_environment_checks_backdrop_pairwise_and_records_usage(self):
		from aios_v1.lib.marketing_verifier import ENV_VERIFIER_JSON_SCHEMA, verify_poster_environment

		schema = ENV_VERIFIER_JSON_SCHEMA["json_schema"]["schema"]
		req = schema["required"]
		self.assertIn("env_observation", req)
		self.assertLess(req.index("env_observation"), req.index("env_match"))
		self.assertIn("issues", req)

		captured = {}

		def fake_completion(messages, **kwargs):
			captured["messages"] = messages
			captured["response_format"] = kwargs.get("response_format")
			usage = kwargs.get("usage")
			if usage is not None:
				usage.update({"provider": "p", "model": "m-lite", "prompt_tokens": 300, "completion_tokens": 35, "total_tokens": 335})
			return json.dumps(
				{
					"env_observation": "Foto 1 berlatar studio biru tua sedangkan Foto 2 berubah menjadi kantor putih terang.",
					"env_match": False,
					"issues": ["Latar berubah menjadi kantor putih terang, tidak sesuai environment studio biru gelap"],
				}
			)

		with (
			patch("aios_v1.lib.marketing_verifier.chat_completion", side_effect=fake_completion),
			patch("aios_v1.lib.marketing_verifier.record_token_usage") as mock_usage,
		):
			out = verify_poster_environment(
				environment_bytes=b"env-blue",
				environment_mime="image/png",
				generated_bytes=b"gen-white",
				generated_mime="image/png",
				design_plan="Tema 12.12\nKonsep: pertahankan environment studio biru gelap seperti hasil #1",
				user="client@example.com",
				branch="marketing",
			)

		self.assertFalse(out["env_match"])
		self.assertIn("kantor putih terang", out["issues"][0])
		self.assertIn("studio biru tua", out["env_observation"])
		self.assertEqual(captured["response_format"], ENV_VERIFIER_JSON_SCHEMA)
		image_blocks = [
			item for item in captured["messages"][1]["content"] if isinstance(item, dict) and item.get("type") == "image_url"
		]
		self.assertEqual(len(image_blocks), 2)
		mock_usage.assert_called_once()
