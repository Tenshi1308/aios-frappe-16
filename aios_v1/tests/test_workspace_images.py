"""Tests for safe image upload, magic-bytes validation, and isolation (Task 2)."""

import os
import uuid
from io import BytesIO
from unittest.mock import patch

import frappe
from PIL import Image
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from aios_v1.api import chat
from aios_v1.lib.workspace import WorkspaceError, build_attachment_context, save_private_file

try:
	from frappe.tests import IntegrationTestCase
except ImportError:
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


def _make_image_bytes(fmt: str) -> bytes:
	buf = BytesIO()
	Image.new("RGB", (4, 4), color=(180, 90, 40)).save(buf, format=fmt)
	return buf.getvalue()


VALID_PNG_BYTES = _make_image_bytes("PNG")
VALID_JPEG_BYTES = _make_image_bytes("JPEG")
VALID_WEBP_BYTES = _make_image_bytes("WEBP")


def _make_user(email: str, first_name: str):
	if frappe.db.exists("User", email):
		return frappe.get_doc("User", email)
	return frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": first_name,
			"enabled": 1,
			"send_welcome_email": 0,
			"user_type": "Website User",
			"aios_status": "Active",
			"roles": [{"role": "AIOS Client"}],
		}
	).insert(ignore_permissions=True)


class TestWorkspaceImages(IntegrationTestCase):
	ALPHA = "_test.ws.img.alpha@example.com"
	BETA = "_test.ws.img.beta@example.com"

	def setUp(self):
		super().setUp()
		self._orig_commit = frappe.db.commit
		frappe.db.commit = lambda *a, **k: None
		self._physical_files: list[str] = []
		self._cleaned_up = False
		self.addCleanup(self._restore_and_rollback)
		frappe.set_user("Administrator")
		_make_user(self.ALPHA, "_Test Img Alpha")
		_make_user(self.BETA, "_Test Img Beta")
		self.conv_a = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.ALPHA, "branch": "sales", "title": "_Test Img A"}
		).insert(ignore_permissions=True)
		self.conv_b = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.BETA, "branch": "sales", "title": "_Test Img B"}
		).insert(ignore_permissions=True)

	def _restore_and_rollback(self):
		if getattr(self, "_cleaned_up", False):
			return
		self._cleaned_up = True
		frappe.local.request = None
		frappe.set_user("Administrator")
		for email in (self.ALPHA, self.BETA):
			for conv_name in frappe.get_all("AIOS Conversation", filters={"user": email}, pluck="name"):
				for msg_name in frappe.get_all("AIOS Message", filters={"conversation": conv_name}, pluck="name"):
					frappe.delete_doc("AIOS Message", msg_name, ignore_permissions=True, force=True, delete_permanently=True)
				frappe.delete_doc("AIOS Conversation", conv_name, ignore_permissions=True, force=True, delete_permanently=True)
			for cname in frappe.get_all("Contact", filters={"user": email}, pluck="name"):
				frappe.delete_doc("Contact", cname, ignore_permissions=True, force=True, delete_permanently=True)
			if frappe.db.exists("Notification Settings", email):
				frappe.delete_doc("Notification Settings", email, ignore_permissions=True, force=True, delete_permanently=True)
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, ignore_permissions=True, force=False, delete_permanently=True)
		frappe.db.commit = self._orig_commit
		frappe.db.rollback()
		for path in self._physical_files:
			try:
				os.remove(path)
			except FileNotFoundError:
				pass

	def tearDown(self):
		self._restore_and_rollback()
		super().tearDown()

	def _track_url(self, file_url: str, file_name: str):
		directory = frappe.get_site_path("private", "files")
		self._physical_files.append(os.path.join(directory, file_name))
		if file_url:
			self._physical_files.append(os.path.join(directory, os.path.basename(file_url)))

	def _upload(self, file_name: str, payload: bytes, conversation_id: str):
		builder = EnvironBuilder(
			path="/api/method/aios_v1.api.chat.upload_file",
			method="POST",
			data={
				"conversationId": str(conversation_id),
				"file": (BytesIO(payload), file_name),
			},
		)
		frappe.local.request = Request(builder.get_environ())
		frappe.local.form_dict = frappe._dict()
		return chat.upload_file()

	def test_upload_valid_png_jpeg_webp_succeeds(self):
		frappe.set_user(self.ALPHA)
		cases = [
			(f"produk_{uuid.uuid4().hex[:6]}.png", VALID_PNG_BYTES, "png"),
			(f"produk_{uuid.uuid4().hex[:6]}.jpg", VALID_JPEG_BYTES, "jpg"),
			(f"produk_{uuid.uuid4().hex[:6]}.jpeg", VALID_JPEG_BYTES, "jpeg"),
			(f"produk_{uuid.uuid4().hex[:6]}.webp", VALID_WEBP_BYTES, "webp"),
		]
		for fname, content, expected_fmt in cases:
			with self.subTest(fmt=expected_fmt):
				res = self._upload(fname, content, self.conv_a.name)
				att = res["attachment"]
				self._track_url(att["file_url"], att["file_name"])
				self.assertEqual(att["format"], expected_fmt)
				self.assertTrue(att["file_url"].startswith("/private/files/"))

	def test_upload_svg_is_rejected(self):
		frappe.set_user(self.ALPHA)
		svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
		captured = []
		orig_raise = chat._raise_safe

		def spy_raise(status, code, msg):
			captured.append(code)
			return orig_raise(status, code, msg)

		with (
			patch("aios_v1.api.chat._raise_safe", side_effect=spy_raise),
			patch("frappe.log_error"),
			self.assertRaises(frappe.ValidationError),
		):
			self._upload("evil.svg", svg_bytes, self.conv_a.name)
		self.assertEqual(captured, ["FORMAT_UNSUPPORTED"])

	def test_upload_spoofed_png_with_html_is_rejected(self):
		frappe.set_user(self.ALPHA)
		spoofed = b"<html><script>alert('xss')</script></html>"
		captured = []
		orig_raise = chat._raise_safe

		def spy_raise(status, code, msg):
			captured.append(code)
			return orig_raise(status, code, msg)

		with (
			patch("aios_v1.api.chat._raise_safe", side_effect=spy_raise),
			patch("frappe.log_error"),
			self.assertRaises(frappe.ValidationError),
		):
			self._upload("fake.png", spoofed, self.conv_a.name)
		self.assertEqual(captured, ["INVALID_IMAGE_CONTENT"])

	def test_save_private_file_rejects_spoofed_image_bytes(self):
		frappe.set_user(self.ALPHA)
		with self.assertRaises(WorkspaceError) as ctx:
			save_private_file("spoof.webp", b"not-a-webp-file", self.conv_a.name, self.ALPHA)
		self.assertEqual(ctx.exception.code, "INVALID_IMAGE_CONTENT")

	def test_read_private_file_bytes_enforces_ownership(self):
		from aios_v1.lib.workspace import read_private_file_bytes

		frappe.set_user(self.ALPHA)
		fname = f"ref_{uuid.uuid4().hex[:6]}.png"
		saved = save_private_file(fname, VALID_PNG_BYTES, self.conv_a.name, self.ALPHA)
		self._track_url(saved["file_url"], saved["file_name"])

		loaded = read_private_file_bytes(saved["file_id"], self.conv_a.name, self.ALPHA)
		self.assertEqual(loaded["bytes"], VALID_PNG_BYTES)
		self.assertEqual(loaded["mime"], "image/png")

		frappe.set_user(self.BETA)
		with self.assertRaises(WorkspaceError):
			read_private_file_bytes(saved["file_id"], self.conv_a.name, self.BETA)

	def test_build_attachment_context_separates_images_from_documents(self):
		ctx_text = build_attachment_context(
			[
				{"file_id": "f_img_1", "file_name": "produk.png", "file_size": 1024, "format": "png"},
				{"file_id": "f_doc_1", "file_name": "harga.xlsx", "file_size": 2048, "format": "xlsx"},
			]
		)
		self.assertIn("f_img_1", ctx_text)
		self.assertIn("f_doc_1", ctx_text)
		self.assertIn("document_extract", ctx_text)

		img_only_ctx = build_attachment_context(
			[{"file_id": "f_img_1", "file_name": "produk.png", "file_size": 1024, "format": "png"}]
		)
		self.assertIn("f_img_1", img_only_ctx)
		self.assertNotIn("document_extract", img_only_ctx)

	def test_list_conversation_image_files_caps_at_limit(self):
		from aios_v1.lib.workspace import list_conversation_image_files

		frappe.set_user(self.ALPHA)
		for idx in range(12):
			fname = f"img_{idx}_{uuid.uuid4().hex[:4]}.png"
			saved = save_private_file(fname, VALID_PNG_BYTES, self.conv_a.name, self.ALPHA)
			self._track_url(saved["file_url"], saved["file_name"])

		items = list_conversation_image_files(self.conv_a.name, self.ALPHA, limit=10)
		self.assertEqual(len(items), 10)
		for item in items:
			self.assertIn(item["format"], {"png", "jpg", "jpeg", "webp"})
			self.assertTrue(item["file_id"])
