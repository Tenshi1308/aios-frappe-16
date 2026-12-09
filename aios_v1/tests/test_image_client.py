"""Unit tests for image_client adapters, resize guard, and API key masking (Task 3)."""

import base64
import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

from PIL import Image

from aios_v1.tests.test_marketing_config import _fake_setting


def _png_bytes(width: int = 8, height: int = 8) -> bytes:
	buf = BytesIO()
	Image.new("RGB", (width, height), color=(20, 120, 200)).save(buf, format="PNG")
	return buf.getvalue()


class TestImageClientAdapters(unittest.TestCase):
	def test_agnes_ai_sends_top_level_image_data_uri_and_extra_body(self):
		from aios_v1.lib.image_client import generate_image

		ref_bytes = _png_bytes(16, 16)
		out_bytes = _png_bytes(32, 32)
		out_b64 = base64.b64encode(out_bytes).decode("ascii")

		mock_res = MagicMock()
		mock_res.ok = True
		mock_res.headers = {"Content-Type": "application/json"}
		mock_res.json.return_value = {"data": [{"b64_json": out_b64}]}

		setting = _fake_setting(
			image_provider="agnes_ai",
			image_base_url="https://img.example.invalid",
			image_model="agnes-image-2.5-flash",
			image_api_key="agnes-secret-key-001",
			image_timeout_seconds=45,
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_res) as mock_post,
		):
			result = generate_image(
				prompt="Poster promo keripik",
				reference_images=[{"bytes": ref_bytes, "mime": "image/png", "file_name": "ref.png"}],
				aspect_ratio="4:5",
				size="1024x1280",
			)

		self.assertEqual(result["bytes"], out_bytes)
		self.assertEqual(result["mime"], "image/png")
		self.assertEqual(result["provider"], "agnes_ai")
		self.assertEqual(mock_post.call_args.args[0], "https://img.example.invalid/v1/images/generations")
		sent_json = mock_post.call_args.kwargs["json"]
		self.assertEqual(sent_json["model"], "agnes-image-2.5-flash")
		self.assertIn("image", sent_json)
		self.assertTrue(sent_json["image"][0].startswith("data:image/png;base64,"))
		self.assertNotIn("response_format", sent_json)
		self.assertEqual(sent_json["extra_body"], {"response_format": "b64_json"})

	def test_cloudflare_workers_ai_sends_multipart_and_downscales_large_reference(self):
		from aios_v1.lib.image_client import generate_image

		large_ref = _png_bytes(900, 600)
		out_bytes = _png_bytes(64, 64)

		mock_res = MagicMock()
		mock_res.ok = True
		mock_res.headers = {"Content-Type": "image/png"}
		mock_res.content = out_bytes

		setting = _fake_setting(
			image_provider="cloudflare_workers_ai",
			image_base_url="https://api.cloudflare.com/client/v4",
			image_model="@cf/black-forest-labs/flux-2-klein-4b",
			image_api_key="cf-secret-token-xyz",
			image_account_id="acct-12345",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_res) as mock_post,
		):
			result = generate_image(
				prompt="Poster minuman kopi",
				reference_images=[{"bytes": large_ref, "mime": "image/png", "file_name": "kopi.png"}],
			)

		self.assertEqual(result["bytes"], out_bytes)
		self.assertEqual(
			mock_post.call_args.args[0],
			"https://api.cloudflare.com/client/v4/accounts/acct-12345/ai/run/@cf/black-forest-labs/flux-2-klein-4b",
		)
		files_sent = mock_post.call_args.kwargs["files"]
		self.assertIn("input_image_0", files_sent)
		_, sent_img_bytes, _ = files_sent["input_image_0"]
		with Image.open(BytesIO(sent_img_bytes)) as img:
			self.assertLess(img.width, 512)
			self.assertLess(img.height, 512)

	def test_cloudflare_handles_decompression_bomb_safely(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		ref_bytes = _png_bytes(64, 64)
		setting = _fake_setting(
			image_provider="cloudflare_workers_ai",
			image_base_url="https://api.cloudflare.com/client/v4",
			image_model="@cf/black-forest-labs/flux-2-klein-4b",
			image_api_key="cf-secret-token-xyz",
			image_account_id="acct-12345",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.Image.open", side_effect=Image.DecompressionBombError("too big")),
			patch("aios_v1.lib.image_client.log_exception") as mock_log,
		):
			with self.assertRaises(ImageGenerationError) as ctx:
				generate_image(
					prompt="Poster",
					reference_images=[{"bytes": ref_bytes, "mime": "image/png", "file_name": "bomb.png"}],
				)
		self.assertEqual(ctx.exception.code, "IMAGE_TOO_LARGE_PIXELS")
		mock_log.assert_called()

	def test_openai_compatible_masks_api_key_on_http_error(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		ref_bytes = _png_bytes(32, 32)
		secret_key = "custom-very-secret-key-98765"
		mock_res = MagicMock()
		mock_res.ok = False
		mock_res.status_code = 502
		mock_res.text = f"Upstream error with key={secret_key}"

		setting = _fake_setting(
			image_provider="openai_compatible",
			image_base_url="https://oai.example.invalid/v1",
			image_model="gpt-image-1",
			image_api_key=secret_key,
		)
		logged_messages = []

		def capture_log(title, exc=None, context=None, **kwargs):
			logged_messages.append(f"{title} {context} {exc}")

		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_res),
			patch("aios_v1.lib.image_client.log_exception", side_effect=capture_log),
		):
			with self.assertRaises(ImageGenerationError) as ctx:
				generate_image(
					prompt="Poster promo",
					reference_images=[{"bytes": ref_bytes, "mime": "image/png", "file_name": "ref.png"}],
				)

		self.assertNotIn(secret_key, str(ctx.exception))
		self.assertNotIn(secret_key, " ".join(logged_messages))

	def test_cloudflare_preserves_jpeg_mime_when_already_within_edge_limit(self):
		from aios_v1.lib.image_client import generate_image

		buf = BytesIO()
		Image.new("RGB", (128, 128), color=(180, 90, 40)).save(buf, format="JPEG")
		jpeg_ref = buf.getvalue()
		out_bytes = _png_bytes(64, 64)

		mock_res = MagicMock()
		mock_res.ok = True
		mock_res.headers = {"Content-Type": "image/png"}
		mock_res.content = out_bytes

		setting = _fake_setting(
			image_provider="cloudflare_workers_ai",
			image_base_url="https://api.cloudflare.com/client/v4",
			image_model="@cf/black-forest-labs/flux-2-klein-4b",
			image_api_key="cf-secret-token-xyz",
			image_account_id="acct-12345",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_res) as mock_post,
		):
			generate_image(
				prompt="Poster makanan",
				reference_images=[{"bytes": jpeg_ref, "mime": "image/jpeg", "file_name": "produk.jpg"}],
			)

		files_sent = mock_post.call_args.kwargs["files"]
		self.assertEqual(files_sent["input_image_0"][2], "image/jpeg")

	def test_download_image_url_uses_ip_pinned_fetch_and_closes_resources(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		out_bytes = _png_bytes(24, 24)
		mock_post_res = MagicMock()
		mock_post_res.ok = True
		mock_post_res.json.return_value = {
			"data": [{"url": "https://cdn.example.invalid/poster.png?sig=abc123"}]
		}

		mock_pool = MagicMock()
		mock_resp = MagicMock()
		mock_resp.status = 200
		mock_resp.headers = {"Content-Length": str(len(out_bytes))}
		mock_resp.stream.return_value = iter([out_bytes])

		setting = _fake_setting(
			image_provider="openai_compatible",
			image_base_url="https://oai.example.invalid/v1",
			image_model="gpt-image-1",
			image_api_key="oai-key-001",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_post_res),
			patch("aios_v1.lib.web_market_research._resolve_public_addresses") as mock_dns,
			patch("aios_v1.lib.web_market_research._request_once", return_value=(mock_pool, mock_resp)) as mock_req,
		):
			import ipaddress

			mock_dns.return_value = [ipaddress.ip_address("93.184.216.34")]
			result = generate_image(prompt="Poster promo")

		self.assertEqual(result["bytes"], out_bytes)
		mock_req.assert_called_once()
		self.assertTrue(mock_req.call_args.kwargs.get("include_query"))
		mock_resp.close.assert_called_once()
		mock_pool.close.assert_called_once()

		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch(
				"aios_v1.lib.image_client.requests.post",
				return_value=MagicMock(
					ok=True,
					json=MagicMock(return_value={"data": [{"url": "http://127.0.0.1/secret.png"}]}),
				),
			),
		):
			with self.assertRaises(ImageGenerationError) as err_ctx:
				generate_image(prompt="Poster promo")
			self.assertEqual(err_ctx.exception.code, "IMAGE_DOWNLOAD_DENIED")

	def test_cloudflare_always_sends_multipart_with_width_and_height_even_without_refs(self):
		from aios_v1.lib.image_client import generate_image

		out_bytes = _png_bytes(64, 64)
		mock_res = MagicMock()
		mock_res.ok = True
		mock_res.headers = {"Content-Type": "image/png"}
		mock_res.content = out_bytes

		setting = _fake_setting(
			image_provider="cloudflare_workers_ai",
			image_base_url="https://api.cloudflare.com/client/v4",
			image_model="@cf/black-forest-labs/flux-2-klein-4b",
			image_api_key="cf-secret-token-xyz",
			image_account_id="acct-12345",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_res) as mock_post,
		):
			result = generate_image(prompt="Clean studio stage", reference_images=[], aspect_ratio="4:5")

		self.assertEqual(result["bytes"], out_bytes)
		self.assertIsNone(mock_post.call_args.kwargs.get("data"))
		files_sent = mock_post.call_args.kwargs["files"]
		self.assertEqual(files_sent["prompt"], (None, "Clean studio stage"))
		self.assertEqual(files_sent["width"], (None, "1024"))
		self.assertEqual(files_sent["height"], (None, "1280"))

	def test_cloudflare_rejects_invalid_dimensions(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		setting = _fake_setting(
			image_provider="cloudflare_workers_ai",
			image_base_url="https://api.cloudflare.com/client/v4",
			image_model="@cf/black-forest-labs/flux-2-klein-4b",
			image_api_key="cf-secret-token-xyz",
			image_account_id="acct-12345",
		)
		for bad_size in ("1000x1000", "128x1024", "2048x1024", "abc"):
			with patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting):
				with self.assertRaises(ImageGenerationError) as err_ctx:
					generate_image(prompt="Poster", size=bad_size)
				self.assertEqual(err_ctx.exception.code, "INVALID_IMAGE_SIZE")

	def test_universal_ratio_mathematical_calculation_and_invalid_ratio_rejected(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		out_bytes = _png_bytes(64, 64)
		mock_res = MagicMock()
		mock_res.ok = True
		mock_res.headers = {"Content-Type": "image/png"}
		mock_res.content = out_bytes

		setting = _fake_setting(
			image_provider="cloudflare_workers_ai",
			image_base_url="https://api.cloudflare.com/client/v4",
			image_model="@cf/black-forest-labs/flux-2-klein-4b",
			image_api_key="cf-secret-token-xyz",
			image_account_id="acct-12345",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.requests.post", return_value=mock_res) as mock_post,
		):
			result = generate_image(prompt="Clean ultrawide banner", reference_images=[], aspect_ratio="21:9")

		files_sent = mock_post.call_args.kwargs["files"]
		width_sent = int(files_sent["width"][1])
		height_sent = int(files_sent["height"][1])
		self.assertEqual(width_sent % 16, 0)
		self.assertEqual(height_sent % 16, 0)
		self.assertAlmostEqual(width_sent / height_sent, 21 / 9, delta=0.15)
		self.assertEqual(result.get("aspect_ratio"), "21:9")

		with patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting):
			with self.assertRaises(ImageGenerationError) as bad_ctx:
				generate_image(prompt="Poster", aspect_ratio="portrait-besar")
		self.assertEqual(bad_ctx.exception.code, "INVALID_ASPECT_RATIO")

	def test_agnes_http_400_self_discovers_ratios_caches_and_retries_nearest(self):
		from aios_v1.lib.image_client import generate_image

		cache_store: dict[str, str] = {}
		fake_cache = MagicMock()
		fake_cache.get_value.side_effect = lambda key: cache_store.get(key)
		fake_cache.set_value.side_effect = lambda key, val, expires_in_sec=None: cache_store.__setitem__(key, val)

		out_bytes = _png_bytes(48, 64)
		out_b64 = base64.b64encode(out_bytes).decode("ascii")

		err_res = MagicMock()
		err_res.ok = False
		err_res.status_code = 400
		err_res.text = (
			'{"error":{"message":"Invalid aspect_ratio \'4:5\': must be one of: '
			'1:1, 3:4, 4:3, 16:9, 9:16, 2:3, 3:2, 21:9"}}'
		)
		ok_res = MagicMock()
		ok_res.ok = True
		ok_res.headers = {"Content-Type": "application/json"}
		ok_res.json.return_value = {"data": [{"b64_json": out_b64}]}

		setting = _fake_setting(
			image_provider="agnes_ai",
			image_base_url="https://img.example.invalid",
			image_model="agnes-image-2.5-flash",
			image_api_key="agnes-secret-key-001",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.frappe.cache", return_value=fake_cache),
			patch("aios_v1.lib.image_client.log_exception"),
			patch("aios_v1.lib.image_client.requests.post", side_effect=[err_res, ok_res]) as mock_post,
		):
			first_result = generate_image(prompt="Poster Natal", aspect_ratio="4:5")

		self.assertEqual(mock_post.call_count, 2)
		self.assertEqual(mock_post.call_args_list[0].kwargs["json"]["aspect_ratio"], "4:5")
		self.assertEqual(mock_post.call_args_list[1].kwargs["json"]["aspect_ratio"], "3:4")
		self.assertEqual(first_result.get("aspect_ratio"), "3:4")
		self.assertEqual(first_result.get("requested_aspect_ratio"), "4:5")
		self.assertEqual(len(cache_store), 1)

		# Next call uses discovered Redis cache up front without hitting HTTP 400 first
		ok_res_cached = MagicMock()
		ok_res_cached.ok = True
		ok_res_cached.headers = {"Content-Type": "application/json"}
		ok_res_cached.json.return_value = {"data": [{"b64_json": out_b64}]}
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.frappe.cache", return_value=fake_cache),
			patch("aios_v1.lib.image_client.requests.post", return_value=ok_res_cached) as mock_post_2,
		):
			second_result = generate_image(prompt="Poster Natal 2", aspect_ratio="4:5")

		self.assertEqual(mock_post_2.call_count, 1)
		self.assertEqual(mock_post_2.call_args.kwargs["json"]["aspect_ratio"], "3:4")
		self.assertEqual(second_result.get("aspect_ratio"), "3:4")

	def test_http_errors_are_classified_actionably_for_ai_without_leaking_secrets(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		secret_key = "agnes-secret-key-xyz-999"
		setting = _fake_setting(
			image_provider="agnes_ai",
			image_base_url="https://img.example.invalid",
			image_model="agnes-image-2.5-flash",
			image_api_key=secret_key,
		)
		cases = [
			(401, f"Unauthorized token {secret_key}", "IMAGE_PROVIDER_AUTH_OR_CONFIG_ERROR", "AIOS Setting"),
			(400, "Blocked by content safety policy filter", "CONTENT_POLICY_REJECTED", "keamanan"),
			(429, "Rate limit exceeded, retry after 5s", "RATE_LIMITED", "rate limit"),
			(503, "Upstream overloaded", "IMAGE_PROVIDER_UNAVAILABLE", "sementara"),
		]
		for status_code, body_text, expected_code, expected_hint in cases:
			res = MagicMock(ok=False, status_code=status_code, text=body_text)
			with (
				patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
				patch("aios_v1.lib.image_client.requests.post", return_value=res),
				patch("aios_v1.lib.image_client.log_exception"),
			):
				with self.assertRaises(ImageGenerationError) as err_ctx:
					generate_image(prompt="Poster promo", aspect_ratio="1:1")
			self.assertEqual(err_ctx.exception.code, expected_code)
			self.assertIn(expected_hint.lower(), err_ctx.exception.message.lower())
			self.assertNotIn(secret_key, err_ctx.exception.message)
			self.assertNotIn("img.example.invalid", err_ctx.exception.message)

	def test_openai_compatible_http_400_discovers_sizes_and_sanitizes_rejected_detail(self):
		from aios_v1.lib.image_client import ImageGenerationError, generate_image

		cache_store: dict[str, str] = {}
		fake_cache = MagicMock()
		fake_cache.get_value.side_effect = lambda key: cache_store.get(key)
		fake_cache.set_value.side_effect = lambda key, val, expires_in_sec=None: cache_store.__setitem__(key, val)

		out_bytes = _png_bytes(48, 64)
		out_b64 = base64.b64encode(out_bytes).decode("ascii")
		err_res = MagicMock(
			ok=False,
			status_code=400,
			text='{"error":{"message":"Invalid size \'1024x1280\'. Supported values are: 1024x1024, 1024x1536, 1536x1024"}}',
		)
		ok_res = MagicMock(
			ok=True,
			headers={"Content-Type": "application/json"},
			json=MagicMock(return_value={"data": [{"b64_json": out_b64}]}),
		)
		setting = _fake_setting(
			image_provider="openai_compatible",
			image_base_url="https://oai.example.invalid/v1",
			image_model="gpt-image-1",
			image_api_key="oai-key-002",
		)
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.frappe.cache", return_value=fake_cache),
			patch("aios_v1.lib.image_client.requests.post", side_effect=[err_res, ok_res]) as mock_post,
		):
			res_ok = generate_image(prompt="Poster vertikal", aspect_ratio="4:5")

		self.assertEqual(mock_post.call_count, 2)
		self.assertEqual(mock_post.call_args_list[1].kwargs["json"]["size"], "1024x1536")
		self.assertEqual(res_ok["aspect_ratio"], "2:3")
		self.assertEqual(res_ok["requested_aspect_ratio"], "4:5")
		self.assertEqual(res_ok["size"], "1024x1536")

		# Uncategorized 400 preserves safe detail for AI while suppressing internal URLs
		bad_res = MagicMock(
			ok=False,
			status_code=400,
			text='{"error":{"message":"Prompt length exceeds 4000 characters"}}',
		)
		bad_res.json.return_value = {"error": {"message": "Prompt length exceeds 4000 characters"}}
		with (
			patch("aios_v1.lib.image_client.frappe.get_single", return_value=setting),
			patch("aios_v1.lib.image_client.frappe.cache", return_value=fake_cache),
			patch("aios_v1.lib.image_client.requests.post", return_value=bad_res),
			patch("aios_v1.lib.image_client.log_exception"),
		):
			with self.assertRaises(ImageGenerationError) as rej_ctx:
				generate_image(prompt="Poster", aspect_ratio="1:1")
		self.assertEqual(rej_ctx.exception.code, "IMAGE_PROVIDER_REJECTED")
		self.assertIn("Prompt length exceeds 4000 characters", rej_ctx.exception.message)
