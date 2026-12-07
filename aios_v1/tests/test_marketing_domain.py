"""Integration tests for marketing desktop domain and poster gallery projection (Task 7)."""

import os
import uuid
from io import BytesIO

import frappe
from PIL import Image

from aios_v1.api import desktop as desktop_api
from aios_v1.lib import branch_activation
from aios_v1.lib.desktop_domains import get_domain_catalog, get_domain_keys
from aios_v1.lib.workspace import attach_private_files_to_message, list_my_files, save_private_file

try:
	from frappe.tests import IntegrationTestCase
except ImportError:
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


def _png_bytes() -> bytes:
	buf = BytesIO()
	Image.new("RGB", (8, 8), color=(40, 90, 180)).save(buf, format="PNG")
	return buf.getvalue()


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


class TestMarketingDomain(IntegrationTestCase):
	USER_A = "_test.mkt.domain.a@example.com"
	USER_B = "_test.mkt.domain.b@example.com"

	def setUp(self):
		super().setUp()
		self._orig_commit = frappe.db.commit
		frappe.db.commit = lambda *a, **k: None
		self._original_branches = set(branch_activation.get_active_branches())
		self._physical_files: list[str] = []
		self._cleaned_up = False
		self.addCleanup(self._restore_and_rollback)

		frappe.set_user("Administrator")
		_make_user(self.USER_A, "_Test Mkt Dom A")
		_make_user(self.USER_B, "_Test Mkt Dom B")
		self._set_active_branches(self._original_branches | {"marketing"})
		frappe.set_user(self.USER_A)
		frappe.local.session_obj = object()

	def _set_active_branches(self, keys):
		prev = frappe.session.user
		frappe.set_user("Administrator")
		try:
			doc = frappe.get_single(branch_activation.DOCTYPE)
			doc.set("branches", [])
			for key in sorted(keys):
				doc.append("branches", {"branch_key": key, "enabled": 1})
			doc.seeded = 1
			doc.save(ignore_permissions=True)
			branch_activation.clear_cache()
		finally:
			frappe.set_user(prev)

	def _restore_and_rollback(self):
		if getattr(self, "_cleaned_up", False):
			return
		self._cleaned_up = True
		frappe.set_user("Administrator")
		self._set_active_branches(self._original_branches)
		for email in (self.USER_A, self.USER_B):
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

	def _track(self, saved: dict):
		directory = frappe.get_site_path("private", "files")
		self._physical_files.append(os.path.join(directory, saved["file_name"]))
		if saved.get("file_url"):
			self._physical_files.append(os.path.join(directory, os.path.basename(saved["file_url"])))

	def test_marketing_domain_visibility_and_api_gating(self):
		self.assertIn("marketing", get_domain_keys())
		mkt_meta = next((d for d in get_domain_catalog() if d["key"] == "marketing"), None)
		self.assertIsNotNone(mkt_meta)
		self.assertEqual(mkt_meta["color_token"], "domain-marketing")

		frappe.set_user(self.USER_A)
		payload = frappe.call(desktop_api.domain, domain="marketing")
		self.assertEqual(payload["domain"]["key"], "marketing")
		self.assertEqual(payload["cards"], [])
		self.assertEqual(payload["modules"], [])

		self._set_active_branches({"sales", "finance", "accounting", "purchasing"})
		self.assertNotIn("marketing", get_domain_keys())
		frappe.set_user(self.USER_A)
		with self.assertRaises(frappe.ValidationError):
			frappe.call(desktop_api.domain, domain="marketing")

	def test_list_my_files_exposes_message_role_and_isolates_marketing_gallery(self):
		conv_mkt_a = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.USER_A, "branch": "marketing", "title": "Mkt A"}
		).insert(ignore_permissions=True)
		conv_sales_a = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.USER_A, "branch": "sales", "title": "Sales A"}
		).insert(ignore_permissions=True)
		conv_mkt_b = frappe.get_doc(
			{"doctype": "AIOS Conversation", "user": self.USER_B, "branch": "marketing", "title": "Mkt B"}
		).insert(ignore_permissions=True)

		msg_user_a = frappe.get_doc(
			{"doctype": "AIOS Message", "conversation": str(conv_mkt_a.name), "role": "user", "content": "Foto produk"}
		).insert(ignore_permissions=True)
		msg_worker_a = frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": str(conv_mkt_a.name),
				"role": "worker",
				"worker_key": "poster-designer",
				"content": "Poster selesai",
			}
		).insert(ignore_permissions=True)
		msg_sales_a = frappe.get_doc(
			{"doctype": "AIOS Message", "conversation": str(conv_sales_a.name), "role": "manager", "content": "Laporan"}
		).insert(ignore_permissions=True)
		msg_worker_b = frappe.get_doc(
			{"doctype": "AIOS Message", "conversation": str(conv_mkt_b.name), "role": "worker", "content": "Poster B"}
		).insert(ignore_permissions=True)

		frappe.set_user(self.USER_A)
		up_a = save_private_file(f"upload_{uuid.uuid4().hex[:6]}.png", _png_bytes(), conv_mkt_a.name, self.USER_A)
		gen_a = save_private_file(f"poster_{uuid.uuid4().hex[:6]}.png", _png_bytes(), conv_mkt_a.name, self.USER_A)
		sales_a = save_private_file(f"sales_{uuid.uuid4().hex[:6]}.png", _png_bytes(), conv_sales_a.name, self.USER_A)
		self._track(up_a)
		self._track(gen_a)
		self._track(sales_a)
		attach_private_files_to_message([up_a["file_id"]], msg_user_a.name, conv_mkt_a.name, self.USER_A)
		attach_private_files_to_message([gen_a["file_id"]], msg_worker_a.name, conv_mkt_a.name, self.USER_A)
		attach_private_files_to_message([sales_a["file_id"]], msg_sales_a.name, conv_sales_a.name, self.USER_A)

		frappe.set_user(self.USER_B)
		gen_b = save_private_file(f"poster_b_{uuid.uuid4().hex[:6]}.png", _png_bytes(), conv_mkt_b.name, self.USER_B)
		self._track(gen_b)
		attach_private_files_to_message([gen_b["file_id"]], msg_worker_b.name, conv_mkt_b.name, self.USER_B)

		frappe.set_user(self.USER_A)
		rows = list_my_files()
		by_id = {row["file_id"]: row for row in rows}
		self.assertNotIn(gen_b["file_id"], by_id)
		self.assertEqual(by_id[up_a["file_id"]]["message_role"], "user")
		self.assertEqual(by_id[gen_a["file_id"]]["message_role"], "worker")

		posters = [
			row
			for row in rows
			if row["branch"] == "marketing"
			and row["format"] in {"png", "jpg", "jpeg", "webp"}
			and row.get("message_role") not in {"", "user"}
		]
		self.assertEqual([p["file_id"] for p in posters], [gen_a["file_id"]])

		# D6: when marketing branch is disabled, marketing files disappear
		self._set_active_branches({"sales", "finance", "accounting", "purchasing"})
		frappe.set_user(self.USER_A)
		rows_off = list_my_files()
		self.assertNotIn(gen_a["file_id"], {r["file_id"] for r in rows_off})
		self.assertIn(sales_a["file_id"], {r["file_id"] for r in rows_off})
