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
