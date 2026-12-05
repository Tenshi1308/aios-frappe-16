"""Tes regresi perbaikan dua lubang live B2: penempatan delivery_date & penjaga doctype tamu."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

try:
	from frappe.tests import IntegrationTestCase
except ImportError:  # frappe < 15 fallback
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore

from aios_v1.lib.connector import dispatch
from aios_v1.lib.draft_manager import ALLOWED_DRAFT_DOCTYPES
from aios_v1.lib.tool_registry import execute_tool, get_tools_schema_for_worker

CHAT_ID = "880020262"
STAFF_EMAIL = "_test.gdd.staff@example.com"


def _ensure_staff(email: str) -> str:
	roles = [{"role": "AIOS Client"}, {"role": "AIOS Channel Receiver"}]
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "_Test Staff GDD",
				"enabled": 1,
				"send_welcome_email": 0,
				"user_type": "Website User",
				"aios_status": "Active",
				"roles": roles,
			}
		).insert(ignore_permissions=True)
	else:
		frappe.db.set_value("User", email, {"enabled": 1, "aios_status": "Active"}, update_modified=False)
	frappe.clear_cache(user=email)
	return email


def _ensure_company_tax_template() -> None:
	company = (
		frappe.db.get_single_value("AIOS Setting", "default_company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
		or "Test Company"
	)
	existing = frappe.get_all(
		"Sales Taxes and Charges Template",
		filters={"company": company, "disabled": 0},
		pluck="name",
		limit=1,
	)
	if existing:
		return
	income_account = frappe.db.get_value(
		"Account", {"company": company, "is_group": 0, "account_type": "Tax"}, "name"
	) or frappe.db.get_value("Account", {"company": company, "is_group": 0}, "name")
	if income_account:
		frappe.get_doc(
			{
				"doctype": "Sales Taxes and Charges Template",
				"title": "PPN 11% Uji GDD",
				"company": company,
				"is_default": 1,
				"taxes": [
					{
						"charge_type": "On Net Total",
						"account_head": income_account,
						"rate": 11,
						"description": "PPN 11%",
					}
				],
			}
		).insert(ignore_permissions=True)


class TestGuestDoctypeAndDeliveryDateFixes(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.in_test = True
		frappe.flags.in_test = True
		self._orig_commit = frappe.db.commit
		frappe.db.commit = lambda *a, **k: None
		self.addCleanup(self._restore_and_rollback)

		frappe.set_user("Administrator")
		frappe.db.set_single_value("AIOS Setting", "max_users", 20)
		frappe.db.delete(
			"Has Role",
			{"parenttype": "User", "role": ("in", ["AIOS Channel Receiver", "AIOS Client Owner"])},
		)
		self.staff = _ensure_staff(STAFF_EMAIL)
		_ensure_company_tax_template()

		item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
		pl = frappe.get_all("Price List", filters={"selling": 1, "enabled": 1}, pluck="name", limit=1)

		self.item_code = self._ensure_test_item("_TEST-GDD-SVC-1", "Monitor Uji GDD 1", 8200000, item_group, pl)
		self.item_code_2 = self._ensure_test_item("_TEST-GDD-SVC-2", "Monitor Uji GDD 2", 4500000, item_group, pl)

		self.tomorrow = add_days(nowdate(), 1)
		self.day_after = add_days(nowdate(), 2)
		self.used_msg_ids: list[str] = []
		self.convs: list[str] = []
		dispatch.clear_guest_draft_limit(CHAT_ID)
		dispatch.clear_rate_limit(CHAT_ID)

		self.conv_id = self._new_conv()
		frappe.local.aios_channel = "telegram"
		frappe.local.aios_channel_thread = {
			"name": "THR-GDD-TEST",
			"external_thread_id": CHAT_ID,
			"channel": "telegram",
			"conversation": self.conv_id,
		}
		frappe.set_user("Guest")

	def _ensure_test_item(self, code: str, name: str, rate: float, item_group: str, pl: list[str]) -> str:
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": name,
					"item_group": item_group,
					"stock_uom": "Nos",
					"is_stock_item": 0,
					"is_sales_item": 1,
					"standard_rate": rate,
				}
			).insert(ignore_permissions=True)
		else:
			frappe.db.set_value("Item", code, {"disabled": 0, "is_sales_item": 1}, update_modified=False)

		if pl and not frappe.db.exists("Item Price", {"item_code": code, "price_list": pl[0], "selling": 1}):
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": code,
					"price_list": pl[0],
					"selling": 1,
					"price_list_rate": rate,
				}
			).insert(ignore_permissions=True)
		return code

	def _new_conv(self) -> str:
		conv = frappe.get_doc(
			{
				"doctype": "AIOS Conversation",
				"user": "Guest",
				"branch": "sales",
				"title": f"GDD-{uuid.uuid4().hex[:8]}",
			}
		).insert(ignore_permissions=True)
		cid = str(conv.name)
		self.convs.append(cid)
		return cid

	def _switch_new_conv(self) -> str:
		cid = self._new_conv()
		self.conv_id = cid
		frappe.local.aios_channel_thread = {
			"name": f"THR-GDD-{cid[-4:]}",
			"external_thread_id": CHAT_ID,
			"channel": "telegram",
			"conversation": cid,
		}
		return cid

	def _restore_and_rollback(self):
		frappe.db.commit = self._orig_commit
		for attr in ("aios_channel", "aios_channel_thread", "aios_hold_draft_creation"):
			if hasattr(frappe.local, attr):
				delattr(frappe.local, attr)
		dispatch.clear_guest_draft_limit(CHAT_ID)
		dispatch.clear_rate_limit(CHAT_ID)
		frappe.db.rollback()
		frappe.set_user("Administrator")

	def _add_msg(self, role: str, content: str, conv_id: str | None = None) -> str:
		target_conv = conv_id or self.conv_id
		doc = frappe.get_doc(
			{
				"doctype": "AIOS Message",
				"conversation": target_conv,
				"role": role,
				"worker_key": "customer-service",
				"content": content,
			}
		).insert(ignore_permissions=True)
		mid = str(doc.name)
		if role == "user":
			self.used_msg_ids.append(mid)
		return mid

	def _guest_ctx(self, conv_id: str | None = None) -> dict:
		return {
			"user_id": "Guest",
			"branch": "sales",
			"worker_key": "customer-service",
			"is_guest": True,
			"conversation_id": self.conv_id if conv_id is None else conv_id,
		}

	def _exec_guest(self, args: dict, *, conv_id: str | None = None) -> dict:
		with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
			raw = execute_tool(
				"erpnext_action_draft_create",
				json.dumps(args),
				context=self._guest_ctx(conv_id=conv_id),
			)
		return json.loads(raw) if isinstance(raw, str) else raw

	def _exec_staff(self, args: dict) -> dict:
		ctx = {
			"user_id": self.staff,
			"branch": "sales",
			"worker_key": "manager",
			"conversation_id": self.conv_id,
		}
		orig_channel = getattr(frappe.local, "aios_channel", None)
		orig_user = getattr(frappe.session, "user", "Guest")
		if hasattr(frappe.local, "aios_channel"):
			delattr(frappe.local, "aios_channel")
		frappe.set_user(self.staff)
		try:
			with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
				raw = execute_tool("erpnext_action_draft_create", json.dumps(args), context=ctx)
		finally:
			frappe.set_user(orig_user)
			if orig_channel is not None:
				frappe.local.aios_channel = orig_channel
		return json.loads(raw) if isinstance(raw, str) else raw

	def _guest_cinfo(
		self,
		*,
		customer_type: str = "Individual",
		customer_name: str = "Tenten",
		mobile_no: str = "08987654321",
		address: str = "Jl. Sukaduku No 25, Solo",
		contact_person: str = "",
		payment_method: str | None = "Cash",
	) -> dict:
		cinfo: dict = {
			"customer_type": customer_type,
			"customer_name": customer_name,
			"mobile_no": mobile_no,
			"address": address,
		}
		if contact_person:
			cinfo["contact_person"] = contact_person
		if payment_method is not None:
			cinfo["payment_method"] = payment_method
		return cinfo

	def test_draft_create_schema_exposes_root_and_item_delivery_date(self):
		schemas = get_tools_schema_for_worker("sales", "customer-service", user="Guest")
		draft_tool = next(
			(s for s in schemas if (s.get("function") or {}).get("name") == "erpnext_action_draft_create"),
			None,
		)
		self.assertIsNotNone(draft_tool)
		data_props = draft_tool["function"]["parameters"]["properties"]["data"]["properties"]
		self.assertIn("delivery_date", data_props)
		self.assertEqual(data_props["delivery_date"].get("type"), "string")
		self.assertIn("Quotation", data_props["delivery_date"].get("description", ""))

		item_props = data_props["items"]["items"]["properties"]
		self.assertIn("delivery_date", item_props)
		self.assertEqual(item_props["delivery_date"].get("type"), "string")

	def test_delivery_date_required_and_guest_fail_closed_on_draft_create(self):
		staff_res = self._exec_staff(
			{
				"action_type": "CREATE",
				"doctype": "Sales Order",
				"data": {
					"customer": "Tenten",
					"items": [{"item_code": self.item_code, "qty": 1}],
				},
				"reason": "Uji pesan DELIVERY_DATE_REQUIRED staf",
			}
		)
		self.assertEqual(staff_res.get("code"), "VALIDATION_FAILED")
		self.assertIn("data.delivery_date", staff_res.get("error", ""))

		guest_res = self._exec_guest(
			{
				"action_type": "CREATE",
				"doctype": "Sales Order",
				"data": {
					"customer": "Tenten",
					"items": [{"item_code": self.item_code, "qty": 1}],
				},
				"customer_info": self._guest_cinfo(),
			}
		)
		self.assertEqual(guest_res.get("code"), "GUEST_TOOL_FORBIDDEN")

	def test_guest_schema_restricts_doctype_enum_to_sales_order_and_quotation(self):
		guest_schemas = get_tools_schema_for_worker("sales", "customer-service", user="Guest")
		guest_draft = next(
			(s for s in guest_schemas if (s.get("function") or {}).get("name") == "erpnext_action_draft_create"),
			None,
		)
		self.assertIsNotNone(guest_draft)
		doctype_prop = guest_draft["function"]["parameters"]["properties"]["doctype"]
		self.assertEqual(doctype_prop.get("enum"), ["Sales Order", "Quotation"])

		staff_schemas = get_tools_schema_for_worker("sales", "manager", user=self.staff)
		staff_draft = next(
			(s for s in staff_schemas if (s.get("function") or {}).get("name") == "erpnext_action_draft_create"),
			None,
		)
		self.assertIsNotNone(staff_draft)
		self.assertEqual(
			staff_draft["function"]["parameters"]["properties"]["doctype"].get("enum"),
			sorted(ALLOWED_DRAFT_DOCTYPES),
		)
