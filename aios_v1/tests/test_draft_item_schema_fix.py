"""Tes regresi skema item_code & delivery_date pada erpnext_action_draft_create."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, nowdate

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # frappe < 15 fallback
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore

from aios_v1.lib.draft_manager import DraftExecutionError, validate_and_lock_sales_create_data
from aios_v1.lib.tool_registry import get_tools_schema_for_worker


class TestDraftItemSchemaFix(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        frappe.in_test = True
        frappe.flags.in_test = True
        self._orig_commit = frappe.db.commit
        frappe.db.commit = lambda *a, **k: None
        self.addCleanup(self._restore_and_rollback)

    def _restore_and_rollback(self):
        frappe.db.commit = self._orig_commit
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_draft_create_schema_exposes_item_code_and_delivery_date(self):
        schemas = get_tools_schema_for_worker("sales", "customer-service", user="Guest")
        draft_tool = next(
            (s for s in schemas if (s.get("function") or {}).get("name") == "erpnext_action_draft_create"),
            None,
        )
        self.assertIsNotNone(draft_tool)
        item_props = (
            draft_tool["function"]["parameters"]["properties"]["data"]["properties"]["items"]["items"]["properties"]
        )
        self.assertIn("item_code", item_props)
        self.assertEqual(item_props["item_code"].get("type"), "string")
        self.assertIn("qty", item_props)
        self.assertIn("rate", item_props)
        self.assertIn("delivery_date", item_props)
        self.assertEqual(item_props["delivery_date"].get("type"), "string")

    def test_validate_and_lock_rejects_empty_item_code_with_clear_message(self):
        company = (
            frappe.db.get_single_value("AIOS Setting", "default_company")
            or frappe.db.get_single_value("Global Defaults", "default_company")
            or "Test Company"
        )
        with self.assertRaises(DraftExecutionError) as ctx:
            validate_and_lock_sales_create_data(
                "Sales Order",
                {
                    "delivery_date": add_days(nowdate(), 1),
                    "items": [{"qty": 1, "rate": 4800000}],
                },
                is_guest=True,
                company=company,
            )
        self.assertEqual(ctx.exception.code, "ITEM_CODE_REQUIRED")
        self.assertIn("item_code", str(ctx.exception))
