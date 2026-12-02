"""Tes regresi perbaikan Temuan 28: supersede hanya untuk pelanggan yang sama."""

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

from aios_v1.lib.erpnext_action_drafts import _supersede_guest_pending_drafts
from aios_v1.lib.tool_registry import execute_tool

CHAT_ID = "880028001"


class TestTemuan28Fixes(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        frappe.in_test = True
        frappe.flags.in_test = True
        self._orig_commit = frappe.db.commit
        frappe.db.commit = lambda *a, **k: None
        self.addCleanup(self._restore_and_rollback)

        frappe.set_user("Administrator")
        frappe.db.set_single_value("AIOS Setting", "max_users", 20)
        non_stock = frappe.get_all(
            "Item",
            filters={"disabled": 0, "is_sales_item": 1, "is_stock_item": 0},
            fields=["name"],
            limit=1,
        )
        if non_stock:
            self.item_code = non_stock[0].name
        else:
            code = "_TEST-T28-SVC"
            if not frappe.db.exists("Item", code):
                item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
                frappe.get_doc(
                    {
                        "doctype": "Item",
                        "item_code": code,
                        "item_name": "Layanan Uji T28",
                        "item_group": item_group,
                        "stock_uom": "Nos",
                        "is_stock_item": 0,
                        "is_sales_item": 1,
                        "standard_rate": 1000000,
                    }
                ).insert(ignore_permissions=True)
            self.item_code = code

        pl = frappe.get_all("Price List", filters={"selling": 1, "enabled": 1}, pluck="name", limit=1)
        if pl and not frappe.db.exists(
            "Item Price",
            {"item_code": self.item_code, "price_list": pl[0], "selling": 1},
        ):
            frappe.get_doc(
                {
                    "doctype": "Item Price",
                    "item_code": self.item_code,
                    "price_list": pl[0],
                    "selling": 1,
                    "price_list_rate": 1000000,
                }
            ).insert(ignore_permissions=True)
        self.delivery_date = add_days(nowdate(), 2)
        self.chat_id = f"880028-{uuid.uuid4().hex[:8]}"

    def _restore_and_rollback(self):
        if hasattr(frappe.local, "aios_channel_thread"):
            delattr(frappe.local, "aios_channel_thread")
        frappe.db.rollback()
        frappe.db.commit = self._orig_commit
        frappe.set_user("Administrator")

    def _create_guest_draft(
        self,
        customer_name: str,
        mobile_no: str,
        qty: int = 1,
        doctype: str = "Sales Order",
        replace_pending_order: bool = False,
        chat_id: str | None = None,
    ) -> dict:
        target_chat = chat_id or self.chat_id
        frappe.set_user("Guest")
        frappe.local.aios_channel_thread = {"external_thread_id": target_chat, "channel": "telegram"}
        data = {
            "customer": customer_name,
            "items": [{"item_code": self.item_code, "qty": qty}],
        }
        if doctype == "Sales Order":
            data["delivery_date"] = self.delivery_date
        args = {
            "action_type": "CREATE",
            "doctype": doctype,
            "data": data,
            "customer_info": {
                "customer_type": "Individual",
                "customer_name": customer_name,
                "mobile_no": mobile_no,
                "address": "Jl. Sukaduku No 25, Solo",
                "payment_method": "Cash",
            },
            "replace_pending_order": replace_pending_order,
        }
        ctx = {"user_id": "Guest", "branch": "sales", "worker_key": "customer-service", "is_guest": True}
        with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
            step1 = json.loads(execute_tool("erpnext_action_draft_create", json.dumps(args), context=ctx))
            if step1.get("status") != "CONFIRMATION_REQUIRED":
                return step1
            args["confirmed"] = True
            args["confirmation_token"] = step1["confirmation_token"]
            raw = execute_tool("erpnext_action_draft_create", json.dumps(args), context=ctx)
        return json.loads(raw)

    def _insert_channel_notification(self, draft_name: str) -> str | None:
        if not frappe.db.exists("DocType", "Notification Log"):
            return None
        doc = frappe.get_doc(
            {
                "doctype": "Notification Log",
                "for_user": "Administrator",
                "type": "AIOS Channel Alert",
                "document_type": "Pending Action Draft",
                "document_name": draft_name,
                "subject": f"Draf baru {draft_name}",
                "read": 0,
            }
        ).insert(ignore_permissions=True)
        return doc.name

    def test_different_customer_same_chat_not_superseded_and_notification_stays_unread(self):
        first = self._create_guest_draft("Tenten", "08987654321", qty=1, replace_pending_order=False)
        draft1 = first["draft_id"]
        notif1 = self._insert_channel_notification(draft1)

        second = self._create_guest_draft("Shishi", "081324658709", qty=2, replace_pending_order=True)
        self.assertEqual(second["status"], "PENDING_APPROVAL")
        self.assertNotIn(draft1, second.get("superseded_drafts") or [])

        status1 = frappe.db.get_value("Pending Action Draft", draft1, "status")
        self.assertEqual(status1, "PENDING_APPROVAL")
        if notif1:
            self.assertEqual(int(frappe.db.get_value("Notification Log", notif1, "read") or 0), 0)

    def test_same_customer_same_chat_superseded_with_normalized_name_and_mobile(self):
        first = self._create_guest_draft("Tenten", "08987654321", qty=1, replace_pending_order=False)
        draft1 = first["draft_id"]
        notif1 = self._insert_channel_notification(draft1)

        second = self._create_guest_draft("  TENTEN  ", "+62 898-7654-321", qty=2, replace_pending_order=True)
        draft2 = second["draft_id"]
        self.assertIn(draft1, second.get("superseded_drafts") or [])

        row1 = frappe.db.get_value("Pending Action Draft", draft1, ["status", "rejection_reason"], as_dict=True)
        self.assertEqual(row1["status"], "REJECTED")
        self.assertEqual(
            row1["rejection_reason"],
            f"Digantikan otomatis oleh draf baru {draft2} atas revisi pelanggan",
        )
        if notif1:
            self.assertEqual(int(frappe.db.get_value("Notification Log", notif1, "read") or 0), 1)

    def test_empty_customer_identity_on_either_side_holds_old_draft(self):
        first = self._create_guest_draft("Tenten", "08987654321", qty=1, replace_pending_order=False)
        draft1 = first["draft_id"]

        # 1. Identitas draf baru kosong -> tahan
        res_empty_new = _supersede_guest_pending_drafts(self.chat_id, "DRF-NEW-EMPTY", "Sales Order", ("", ""))
        self.assertEqual(res_empty_new, [])
        self.assertEqual(frappe.db.get_value("Pending Action Draft", draft1, "status"), "PENDING_APPROVAL")

        # 2. Kandidat tidak punya mobile_no -> tahan
        legacy_payload = json.dumps(
            {
                "doctype": "Sales Order",
                "created_by_guest": True,
                "source_telegram_chat_id": self.chat_id,
                "customer_info": {"customer_name": "Tenten", "mobile_no": ""},
                "data": {"items": [{"item_code": self.item_code, "qty": 1}]},
            }
        )
        frappe.db.set_value("Pending Action Draft", draft1, "payload", legacy_payload, update_modified=False)
        res_empty_cand = _supersede_guest_pending_drafts(
            self.chat_id, "DRF-NEW-VALID", "Sales Order", ("tenten", "628987654321")
        )
        self.assertEqual(res_empty_cand, [])
        self.assertEqual(frappe.db.get_value("Pending Action Draft", draft1, "status"), "PENDING_APPROVAL")

    def test_different_doctype_same_customer_not_superseded(self):
        first = self._create_guest_draft(
            "Tenten", "08987654321", qty=1, doctype="Sales Order", replace_pending_order=False
        )
        draft1 = first["draft_id"]

        second = self._create_guest_draft(
            "Tenten", "08987654321", qty=1, doctype="Quotation", replace_pending_order=True
        )
        self.assertEqual(second["status"], "PENDING_APPROVAL")
        self.assertNotIn(draft1, second.get("superseded_drafts") or [])
        self.assertEqual(frappe.db.get_value("Pending Action Draft", draft1, "status"), "PENDING_APPROVAL")
