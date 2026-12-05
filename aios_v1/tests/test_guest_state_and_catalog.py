"""Tests for Redis guest order state, sanitized flow trace, and official catalog resolver."""

from unittest.mock import patch

import frappe

from aios_v1.lib.connector.guest_catalog import (
    format_guest_catalog_block,
    list_guest_catalog_items,
    resolve_guest_product_query,
)
from aios_v1.lib.connector.guest_state import (
    GUEST_STATE_TTL_SECONDS,
    GUEST_TRACE_MAX_ENTRIES,
    GUEST_TRACE_TTL_SECONDS,
    default_guest_state,
    get_guest_flow_trace,
    get_guest_state,
    record_guest_flow_trace,
    reset_guest_state,
    save_guest_state,
)

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # frappe < 15 fallback
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


class TestGuestStateAndCatalog(IntegrationTestCase):
    CHAT_ID = "9988776611"
    CONV_ID = "TEST-GUEST-CONV-001"

    def setUp(self):
        super().setUp()
        self._orig_commit = frappe.db.commit
        frappe.db.commit = lambda *a, **k: None
        self.addCleanup(self._restore_and_rollback)
        reset_guest_state(self.CHAT_ID, self.CONV_ID)
        frappe.cache().delete_value(f"aios_guest_flow_trace:{self.CONV_ID}")

    def _restore_and_rollback(self):
        frappe.set_user("Administrator")
        frappe.db.commit = self._orig_commit
        frappe.db.rollback()
        reset_guest_state(self.CHAT_ID, self.CONV_ID)
        frappe.cache().delete_value(f"aios_guest_flow_trace:{self.CONV_ID}")

    def test_guest_state_roundtrip_and_reset(self):
        self.assertEqual(GUEST_STATE_TTL_SECONDS, 3600)
        self.assertEqual(GUEST_TRACE_TTL_SECONDS, 7 * 86400)

        initial = get_guest_state(self.CHAT_ID, self.CONV_ID)
        self.assertEqual(initial["step"], "idle")
        self.assertEqual(initial["doctype"], "Sales Order")
        self.assertEqual(initial["payment_method"], "Cash")

        initial["step"] = "collecting"
        initial["items"] = [{"item_code": "LAP-ENT-14", "item_name": "Laptop Enterprise", "qty": 2}]
        initial["customer_name"] = "Budi Santoso"
        save_guest_state(self.CHAT_ID, self.CONV_ID, initial)

        loaded = get_guest_state(self.CHAT_ID, self.CONV_ID)
        self.assertEqual(loaded["step"], "collecting")
        self.assertEqual(loaded["items"][0]["qty"], 2)
        self.assertEqual(loaded["customer_name"], "Budi Santoso")

        reset_guest_state(self.CHAT_ID, self.CONV_ID)
        after_reset = get_guest_state(self.CHAT_ID, self.CONV_ID)
        self.assertEqual(after_reset["step"], "idle")
        self.assertEqual(after_reset["items"], [])
        self.assertIsNone(after_reset["customer_name"])

        # Modifying returned dict must not mutate default template.
        after_reset["items"].append({"item_code": "X"})
        self.assertEqual(default_guest_state()["items"], [])

    def test_guest_state_corrupted_json_falls_back_and_logs(self):
        frappe.cache().set_value(f"aios_guest_state:{self.CHAT_ID}:{self.CONV_ID}", "{broken-json", expires_in_sec=60)
        with patch("aios_v1.lib.connector.guest_state.log_exception") as mock_log:
            state = get_guest_state(self.CHAT_ID, self.CONV_ID)

        self.assertEqual(state["step"], "idle")
        self.assertEqual(state["items"], [])
        mock_log.assert_called_once()

    def test_guest_flow_trace_strips_raw_pii_and_caps_max_entries(self):
        for idx in range(GUEST_TRACE_MAX_ENTRIES + 10):
            record_guest_flow_trace(
                self.CONV_ID,
                {
                    "turn": idx,
                    "step_before": "collecting",
                    "step_after": "awaiting_confirmation",
                    "intent": "order",
                    "customer_name": "Rahasia Budi",
                    "mobile_no": "081234567890",
                    "address": "Jl. Merdeka No. 99 Jakarta",
                    "contact_person": "Andi Rahasia",
                    "decision": "PREVIEW_READY",
                },
            )

        trace = get_guest_flow_trace(self.CONV_ID)
        self.assertEqual(len(trace), GUEST_TRACE_MAX_ENTRIES)
        self.assertEqual(trace[0]["turn"], 10)
        self.assertEqual(trace[-1]["turn"], GUEST_TRACE_MAX_ENTRIES + 9)
        for entry in trace:
            for pii_key in ("customer_name", "mobile_no", "address", "contact_person"):
                self.assertNotIn(pii_key, entry)
        self.assertTrue(trace[-1]["has_name"])
        self.assertTrue(trace[-1]["has_mobile"])
        self.assertTrue(trace[-1]["has_address"])

    def test_resolve_product_matches_exact_service_item_code_temuan_19(self):
        catalog = [
            {"item_code": "LAP-ENT-14", "item_name": "Laptop Enterprise 14 Inch", "rate": 15000000.0, "uom": "Unit"},
            {"item_code": "SRV-TRN-USR", "item_name": "Pelatihan Pengguna Akhir", "rate": 2500000.0, "uom": "Sesi"},
        ]
        res = resolve_guest_product_query("srv-trn-usr", catalog=catalog)
        self.assertEqual(res["status"], "matched")
        self.assertEqual(res["item"]["item_code"], "SRV-TRN-USR")
        self.assertEqual(res["candidates"], [])

    def test_resolve_product_matches_unique_name_phrase(self):
        catalog = [
            {"item_code": "LAP-ENT-14", "item_name": "Laptop Enterprise 14 Inch", "rate": 15000000.0, "uom": "Unit"},
            {"item_code": "MOU-WLS-01", "item_name": "Mouse Wireless Ergonomic", "rate": 350000.0, "uom": "Pcs"},
        ]
        res = resolve_guest_product_query("laptop enterprise", catalog=catalog)
        self.assertEqual(res["status"], "matched")
        self.assertEqual(res["item"]["item_code"], "LAP-ENT-14")

        missing = resolve_guest_product_query("Kulkas Dua Pintu", catalog=catalog)
        self.assertEqual(missing["status"], "not_found")
        self.assertIsNone(missing["item"])

    def test_resolve_product_returns_ambiguous_when_multiple_candidates(self):
        catalog = [
            {"item_code": "MON-24-FHD", "item_name": "Monitor 24 Inch Full HD", "rate": 2200000.0, "uom": "Unit"},
            {"item_code": "MON-27-4K", "item_name": "Monitor 27 Inch 4K", "rate": 4500000.0, "uom": "Unit"},
            {"item_code": "MOU-WLS-01", "item_name": "Mouse Wireless", "rate": 350000.0, "uom": "Pcs"},
        ]
        res = resolve_guest_product_query("monitor", catalog=catalog)
        self.assertEqual(res["status"], "ambiguous")
        self.assertIsNone(res["item"])
        self.assertEqual(len(res["candidates"]), 2)
        self.assertEqual({c["item_code"] for c in res["candidates"]}, {"MON-24-FHD", "MON-27-4K"})

    def test_format_catalog_block_never_contains_item_code(self):
        catalog = [
            {"item_code": "LAP-ENT-14", "item_name": "Laptop Enterprise 14 Inch", "rate": 15000000.0, "uom": "Unit"},
            {"item_code": "SRV-TRN-USR", "item_name": "Pelatihan Pengguna Akhir", "rate": 2500000.0, "uom": "Sesi"},
        ]
        block = format_guest_catalog_block(catalog)
        self.assertIn("Laptop Enterprise 14 Inch", block)
        self.assertIn("Pelatihan Pengguna Akhir", block)
        self.assertIn("Rp", block)
        self.assertNotIn("LAP-ENT-14", block)
        self.assertNotIn("SRV-TRN-USR", block)

    def test_list_guest_catalog_items_filters_active_sales_items_with_standard_selling_price(self):
        items = list_guest_catalog_items()
        self.assertIsInstance(items, list)
        for row in items:
            self.assertIn("item_code", row)
            self.assertIn("item_name", row)
            self.assertGreater(float(row["rate"]), 0)
