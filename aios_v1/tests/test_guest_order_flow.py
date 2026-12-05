"""End-to-end tests for server-owned guest Telegram order state machine."""

from __future__ import annotations

import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # frappe < 15 fallback
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore

from aios_v1.lib.connector.dispatch import (
    GUEST_DRAFT_LIMIT_DAY,
    _guest_draft_day_key,
    _read_guest_draft_count,
    clear_guest_draft_limit,
)
from aios_v1.lib.connector.guest_order_flow import handle_guest_message
from aios_v1.lib.connector.guest_state import get_guest_flow_trace, get_guest_state, reset_guest_state
from aios_v1.lib.draft_manager import STANDARD_SELLING_PRICE_LIST


def _ensure_test_item(item_code: str, item_name: str, rate: float, *, is_stock: int = 1) -> None:
    if not frappe.db.exists("Price List", STANDARD_SELLING_PRICE_LIST):
        frappe.get_doc(
            {
                "doctype": "Price List",
                "price_list_name": STANDARD_SELLING_PRICE_LIST,
                "enabled": 1,
                "selling": 1,
                "buying": 0,
            }
        ).insert(ignore_permissions=True)

    if not frappe.db.exists("Item", item_code):
        item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
        frappe.get_doc(
            {
                "doctype": "Item",
                "item_code": item_code,
                "item_name": item_name,
                "item_group": item_group,
                "stock_uom": "Nos",
                "is_stock_item": is_stock,
                "is_sales_item": 1,
                "disabled": 0,
                "standard_rate": rate,
            }
        ).insert(ignore_permissions=True)

    if not frappe.db.exists(
        "Item Price",
        {"item_code": item_code, "price_list": STANDARD_SELLING_PRICE_LIST, "selling": 1},
    ):
        frappe.get_doc(
            {
                "doctype": "Item Price",
                "item_code": item_code,
                "price_list": STANDARD_SELLING_PRICE_LIST,
                "price_list_rate": rate,
                "selling": 1,
            }
        ).insert(ignore_permissions=True)


class TestGuestOrderFlow(IntegrationTestCase):
    CHAT_ID = "880055001"

    def setUp(self):
        super().setUp()
        frappe.in_test = True
        frappe.flags.in_test = True
        self._orig_commit = frappe.db.commit
        frappe.db.commit = lambda *a, **k: None
        self.addCleanup(self._restore_and_rollback)

        frappe.set_user("Administrator")
        frappe.db.set_single_value("AIOS Setting", "max_users", 20)
        clear_guest_draft_limit(self.CHAT_ID)

        _ensure_test_item("_TEST-LAP-14", "Laptop Uji Enterprise 14", 15000000.0, is_stock=1)
        _ensure_test_item("_TEST-MON-24", "Monitor Uji 24 Inch", 2200000.0, is_stock=1)
        _ensure_test_item("_TEST-MON-27", "Monitor Uji 27 Inch", 4500000.0, is_stock=1)
        _ensure_test_item("SRV-TRN-USR", "Pelatihan Pengguna Akhir", 2500000.0, is_stock=0)

        conv = frappe.new_doc("AIOS Conversation")
        conv.user = "Guest"
        conv.branch = "sales"
        conv.title = "Test Guest Order Flow"
        conv.insert(ignore_permissions=True)
        self.conversation_id = str(conv.name)

        thread_doc = frappe.get_doc(
            {
                "doctype": "AIOS Channel Thread",
                "channel": "telegram",
                "external_thread_id": self.CHAT_ID,
                "conversation": self.conversation_id,
                "status": "Open",
            }
        ).insert(ignore_permissions=True)
        self.thread_doc = thread_doc.as_dict()
        reset_guest_state(self.CHAT_ID, self.conversation_id)
        frappe.cache().delete_value(f"aios_guest_flow_trace:{self.conversation_id}")
        frappe.cache().delete_value(f"aios_guest_confirm_lock:{self.CHAT_ID}:{self.conversation_id}")

        frappe.local.aios_channel = "telegram"
        frappe.local.aios_channel_thread = self.thread_doc
        frappe.local.aios_hold_draft_creation = False
        frappe.set_user("Guest")

    def _restore_and_rollback(self):
        frappe.set_user("Administrator")
        frappe.db.commit = self._orig_commit
        for attr in ("aios_channel", "aios_channel_thread", "aios_hold_draft_creation"):
            if hasattr(frappe.local, attr):
                delattr(frappe.local, attr)
        clear_guest_draft_limit(self.CHAT_ID)
        reset_guest_state(self.CHAT_ID, self.conversation_id)
        frappe.cache().delete_value(f"aios_guest_flow_trace:{self.conversation_id}")
        frappe.cache().delete_value(f"aios_guest_confirm_lock:{self.CHAT_ID}:{self.conversation_id}")
        frappe.db.rollback()

    def _conv_drafts(self) -> list[dict]:
        rows = frappe.get_all(
            "Pending Action Draft",
            fields=["name", "status", "payload"],
            order_by="creation asc, name asc",
        )
        matched = []
        for row in rows:
            parsed = json.loads(row.payload or "{}")
            if str(parsed.get("source_telegram_chat_id") or "") == self.CHAT_ID:
                matched.append({"name": row.name, "status": row.status, "payload": parsed})
        return matched

    @staticmethod
    def _mock_llm_sequence(extractor_outputs: list[dict], narrator_reply: str = "Baik kak, siap dibantu!"):
        queue = list(extractor_outputs)
        calls: list[dict] = []

        def fake_chat(messages, **kwargs):
            rf = kwargs.get("response_format")
            usage = kwargs.get("usage")
            if isinstance(usage, dict):
                usage.update(
                    {
                        "provider": "generativelanguage.googleapis.com",
                        "model": "gemini-3.5-flash-lite",
                        "prompt_tokens": 25,
                        "completion_tokens": 12,
                        "total_tokens": 37,
                    }
                )
            calls.append({"is_extractor": bool(rf), "messages": messages})
            if rf:
                if not queue:
                    raise AssertionError("Extractor called unexpectedly when queue is empty")
                return json.dumps(queue.pop(0))
            return narrator_reply

        return fake_chat, calls

    def test_collecting_to_confirmation_to_draft_created_with_zero_extractor_on_confirm(self):
        ext1 = {
            "intent": "order",
            "doc_type_hint": "Sales Order",
            "order_relation": "new_separate",
            "target_draft_id": None,
            "items": [{"product_query": "Laptop Uji Enterprise 14", "qty": 1}],
            "items_mode": "add",
            "customer_type": None,
            "customer_name": None,
            "contact_person": None,
            "mobile_no": None,
            "address": None,
            "delivery_date_text": None,
        }
        ext2 = {
            "intent": "provide_info",
            "doc_type_hint": None,
            "order_relation": None,
            "target_draft_id": None,
            "items": [],
            "items_mode": None,
            "customer_type": "Individual",
            "customer_name": "Budi Santoso",
            "contact_person": None,
            "mobile_no": "081355667788",
            "address": "Jl. Merdeka No. 10 Bandung",
            "delivery_date_text": "besok",
        }
        fake_chat, calls = self._mock_llm_sequence([ext1, ext2])

        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat
        ):
            r1 = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Mau pesan Laptop Uji Enterprise 14 satu unit",
                channel_thread=self.thread_doc,
            )
            self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "collecting")
            self.assertTrue(r1)

            r2 = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Atas nama Budi Santoso, perorangan, HP 081355667788, Jl. Merdeka No. 10 Bandung, kirim besok",
                channel_thread=self.thread_doc,
            )
            self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_confirmation")
            self.assertIn("Ringkasan Pemesanan", r2)
            self.assertIn("Harga Dasar:", r2)
            self.assertIn("PPN 11%:", r2)
            self.assertIn("Total:", r2)
            self.assertNotIn("_TEST-LAP-14", r2)

            ext_count_before_confirm = sum(1 for c in calls if c["is_extractor"])
            r3 = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )
            ext_count_after_confirm = sum(1 for c in calls if c["is_extractor"])

        self.assertEqual(ext_count_before_confirm, ext_count_after_confirm)
        self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "idle")
        drafts = self._conv_drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["status"], "PENDING_APPROVAL")
        self.assertIn(drafts[0]["name"], r3)
        self.assertNotIn("_TEST-LAP-14", r3)
        trace = get_guest_flow_trace(self.conversation_id)
        self.assertEqual(trace[-1]["decision"], "FAST_PATH_CREATED")

    def test_non_explicit_reply_like_hooh_rejected_without_creating_draft(self):
        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Asha Putri",
                "mobile_no": "081355667788",
                "address": "Jl. Dago No. 5 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        from aios_v1.lib.connector.guest_state import save_guest_state

        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        chitchat_ext = {
            "intent": "chitchat",
            "doc_type_hint": None,
            "order_relation": None,
            "target_draft_id": None,
            "items": [],
            "items_mode": None,
            "customer_type": None,
            "customer_name": None,
            "contact_person": None,
            "mobile_no": None,
            "address": None,
            "delivery_date_text": None,
        }
        fake_chat, _ = self._mock_llm_sequence([chitchat_ext, chitchat_ext])
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat
        ):
            r_hooh = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Ho'oh",
                channel_thread=self.thread_doc,
            )
            r_mangga = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Mangga",
                channel_thread=self.thread_doc,
            )

        self.assertEqual(len(self._conv_drafts()), 0)
        self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_confirmation")
        self.assertIn("Setuju", r_hooh)
        self.assertIn("Setuju", r_mangga)

    def test_hold_security_flag_blocks_fast_path_confirmation(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        frappe.set_user("Administrator")
        frappe.get_doc(
            {
                "doctype": "AIOS Conversation Flag",
                "thread": self.thread_doc["name"],
                "conversation": self.conversation_id,
                "rule_key": "prompt_injection",
                "severity": "high",
                "status": "Open",
                "summary": "Test injection hold",
            }
        ).insert(ignore_permissions=True)
        frappe.set_user("Guest")

        fake_chat, _ = self._mock_llm_sequence([], narrator_reply="Mohon maaf, pesanan perlu ditinjau tim kami dulu.")
        with patch("aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_order_flow.log_exception"
        ) as mock_log:
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        self.assertEqual(len(self._conv_drafts()), 0)
        self.assertEqual(_read_guest_draft_count(frappe.cache(), _guest_draft_day_key(self.CHAT_ID)), 0)
        self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_confirmation")
        self.assertTrue(reply)
        mock_log.assert_called()
        self.assertEqual(get_guest_flow_trace(self.conversation_id)[-1]["decision"], "HOLD_BLOCKED")

    def test_daily_quota_limit_blocks_fast_path_and_mentions_5_and_tomorrow(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)
        frappe.cache().set_value(_guest_draft_day_key(self.CHAT_ID), str(GUEST_DRAFT_LIMIT_DAY), expires_in_sec=3600)

        fake_chat, _ = self._mock_llm_sequence([], narrator_reply="Batas harian 5 draf sudah tercapai, coba lagi besok ya.")
        with patch("aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_order_flow.log_exception"
        ):
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Ya",
                channel_thread=self.thread_doc,
            )

        self.assertEqual(len(self._conv_drafts()), 0)
        self.assertIn("5", reply)
        self.assertIn("besok", reply.lower())
        self.assertEqual(get_guest_flow_trace(self.conversation_id)[-1]["decision"], "QUOTA_EXCEEDED")

    def test_revise_mobile_no_inherits_customer_type_and_items_from_existing_draft(self):
        from aios_v1.lib.draft_manager import create_draft

        frappe.set_user("Administrator")
        old_payload = {
            "doctype": "Sales Order",
            "created_by_guest": True,
            "source_telegram_chat_id": self.CHAT_ID,
            "customer_info": {
                "customer_type": "Company",
                "customer_name": "PT Maju Jaya",
                "contact_person": "Rina",
                "mobile_no": "081355667788",
                "address": "Jl. Asia Afrika No. 8 Bandung",
                "payment_method": "Cash",
            },
            "data": {
                "customer": "PT Maju Jaya",
                "delivery_date": str(add_days(nowdate(), 2)),
                "items": [
                    {
                        "item_code": "_TEST-LAP-14",
                        "item_name": "Laptop Uji Enterprise 14",
                        "qty": 2,
                        "rate": 15000000.0,
                        "uom": "Nos",
                    }
                ],
            },
        }
        old_doc = create_draft(
            task_id="test_old_draft",
            action_type="CREATE",
            payload=old_payload,
            branch="sales",
            created_by_agent="customer-service",
            reason="Initial draft",
            user="Guest",
        )
        frappe.set_user("Guest")

        ext_revise = {
            "intent": "revise",
            "doc_type_hint": None,
            "order_relation": "revise_existing",
            "target_draft_id": None,
            "items": [],
            "items_mode": None,
            "customer_type": None,
            "customer_name": None,
            "contact_person": None,
            "mobile_no": "081999888777",
            "address": None,
            "delivery_date_text": None,
        }
        fake_chat, _ = self._mock_llm_sequence([ext_revise])
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat
        ):
            r_preview = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Maaf nomor HP tolong ganti jadi 081999888777",
                channel_thread=self.thread_doc,
            )
            state_mid = get_guest_state(self.CHAT_ID, self.conversation_id)
            self.assertEqual(state_mid["step"], "awaiting_confirmation")
            self.assertEqual(state_mid["mode"], "revise")
            self.assertEqual(state_mid["target_draft_id"], old_doc.name)
            self.assertEqual(state_mid["customer_type"], "Company")
            self.assertEqual(state_mid["items"][0]["item_code"], "_TEST-LAP-14")
            self.assertIn(old_doc.name, r_preview)

            r_confirm = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        old_status = frappe.db.get_value("Pending Action Draft", old_doc.name, "status")
        self.assertEqual(old_status, "REJECTED")
        drafts = self._conv_drafts()
        pending = [d for d in drafts if d["status"] == "PENDING_APPROVAL"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["payload"]["customer_info"]["mobile_no"], "081999888777")
        self.assertEqual(pending[0]["payload"]["customer_info"]["customer_type"], "Company")
        self.assertIn(pending[0]["name"], r_confirm)

    def test_ambiguous_item_addition_enters_awaiting_disambiguation_and_applies_pending_patch(self):
        from aios_v1.lib.draft_manager import create_draft

        frappe.set_user("Administrator")
        old_doc = create_draft(
            task_id="test_ambig_old",
            action_type="CREATE",
            payload={
                "doctype": "Sales Order",
                "created_by_guest": True,
                "source_telegram_chat_id": self.CHAT_ID,
                "customer_info": {
                    "customer_type": "Individual",
                    "customer_name": "Budi Santoso",
                    "mobile_no": "081355667788",
                    "address": "Jl. Merdeka No. 10 Bandung",
                    "payment_method": "Cash",
                },
                "data": {
                    "customer": "Budi Santoso",
                    "delivery_date": str(add_days(nowdate(), 2)),
                    "items": [
                        {
                            "item_code": "_TEST-LAP-14",
                            "item_name": "Laptop Uji Enterprise 14",
                            "qty": 1,
                            "rate": 15000000.0,
                            "uom": "Nos",
                        }
                    ],
                },
            },
            branch="sales",
            created_by_agent="customer-service",
            reason="Existing",
            user="Guest",
        )
        frappe.set_user("Guest")

        ext_ambig = {
            "intent": "order",
            "doc_type_hint": None,
            "order_relation": "ambiguous",
            "target_draft_id": None,
            "items": [{"product_query": "Monitor Uji 24 Inch", "qty": 1}],
            "items_mode": "add",
            "customer_type": None,
            "customer_name": None,
            "contact_person": None,
            "mobile_no": None,
            "address": None,
            "delivery_date_text": None,
        }
        fake_chat, _ = self._mock_llm_sequence([ext_ambig])
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat
        ):
            r_ask = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Mau tambah Monitor Uji 24 Inch 1 unit",
                channel_thread=self.thread_doc,
            )
            state_dis = get_guest_state(self.CHAT_ID, self.conversation_id)
            self.assertEqual(state_dis["step"], "awaiting_disambiguation")
            self.assertIsNotNone(state_dis["pending_patch"])
            self.assertTrue(r_ask)

            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="ganti",
                channel_thread=self.thread_doc,
            )
            state_after = get_guest_state(self.CHAT_ID, self.conversation_id)
            self.assertEqual(state_after["step"], "awaiting_confirmation")
            self.assertEqual(state_after["mode"], "revise")
            self.assertEqual(state_after["target_draft_id"], old_doc.name)
            codes = {it["item_code"] for it in state_after["items"]}
            self.assertEqual(codes, {"_TEST-LAP-14", "_TEST-MON-24"})

    def test_different_identity_creates_separate_order_without_supersede(self):
        from aios_v1.lib.draft_manager import create_draft

        frappe.set_user("Administrator")
        old_doc = create_draft(
            task_id="test_e2_old",
            action_type="CREATE",
            payload={
                "doctype": "Sales Order",
                "created_by_guest": True,
                "source_telegram_chat_id": self.CHAT_ID,
                "customer_info": {
                    "customer_type": "Individual",
                    "customer_name": "Shishi Wijaya",
                    "mobile_no": "081311223344",
                    "address": "Jl. Braga No. 1 Bandung",
                    "payment_method": "Cash",
                },
                "data": {
                    "customer": "Shishi Wijaya",
                    "delivery_date": str(add_days(nowdate(), 2)),
                    "items": [
                        {
                            "item_code": "_TEST-LAP-14",
                            "item_name": "Laptop Uji Enterprise 14",
                            "qty": 1,
                            "rate": 15000000.0,
                            "uom": "Nos",
                        }
                    ],
                },
            },
            branch="sales",
            created_by_agent="customer-service",
            reason="Shishi order",
            user="Guest",
        )
        frappe.set_user("Guest")

        ext_new = {
            "intent": "order",
            "doc_type_hint": "Sales Order",
            "order_relation": None,
            "target_draft_id": None,
            "items": [{"product_query": "Monitor Uji 24 Inch", "qty": 1}],
            "items_mode": "add",
            "customer_type": "Individual",
            "customer_name": "Tenten Pratama",
            "contact_person": None,
            "mobile_no": "081777889900",
            "address": "Jl. Riau No. 20 Bandung",
            "delivery_date_text": "besok",
        }
        fake_chat, _ = self._mock_llm_sequence([ext_new])
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat
        ):
            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Untuk Tenten Pratama 081777889900 Jl. Riau No. 20 Bandung pesan Monitor Uji 24 Inch besok",
                channel_thread=self.thread_doc,
            )
            self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_confirmation")
            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        self.assertEqual(frappe.db.get_value("Pending Action Draft", old_doc.name, "status"), "PENDING_APPROVAL")
        pending = [d for d in self._conv_drafts() if d["status"] == "PENDING_APPROVAL"]
        self.assertEqual(len(pending), 2)

    def test_service_item_code_creates_valid_draft_temuan_19(self):
        ext_srv = {
            "intent": "order",
            "doc_type_hint": "Sales Order",
            "order_relation": "new_separate",
            "target_draft_id": None,
            "items": [{"product_query": "SRV-TRN-USR", "qty": 1}],
            "items_mode": "add",
            "customer_type": "Individual",
            "customer_name": "Dewi Lestari",
            "contact_person": None,
            "mobile_no": "081355667799",
            "address": "Jl. Cihampelas No. 12 Bandung",
            "delivery_date_text": "besok",
        }
        fake_chat, _ = self._mock_llm_sequence([ext_srv])
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", side_effect=fake_chat
        ):
            r1 = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Pesan SRV-TRN-USR untuk Dewi Lestari 081355667799 Jl. Cihampelas No. 12 Bandung besok",
                channel_thread=self.thread_doc,
            )
            self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_confirmation")
            self.assertNotIn("SRV-TRN-USR", r1)

            r2 = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Ya",
                channel_thread=self.thread_doc,
            )

        drafts = self._conv_drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["payload"]["data"]["items"][0]["item_code"], "SRV-TRN-USR")
        self.assertIn(drafts[0]["name"], r2)
        self.assertNotIn("SRV-TRN-USR", r2)

    def test_narrator_failure_after_draft_created_still_returns_official_receipt_no_duplicate(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        with patch("aios_v1.lib.connector.guest_narrator.chat_completion", return_value=""), patch(
            "aios_v1.lib.connector.guest_narrator.log_exception"
        ):
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        drafts = self._conv_drafts()
        self.assertEqual(len(drafts), 1)
        self.assertIn(drafts[0]["name"], reply)
        self.assertIn("Harga Dasar:", reply)
        self.assertIn("PPN 11%:", reply)
        self.assertIn("Total:", reply)
        self.assertNotIn("_TEST-LAP-14", reply)

    def test_placeholder_name_and_address_cleared_from_redis_state_with_specific_error(self):
        ext_placeholder = {
            "intent": "order",
            "doc_type_hint": "Sales Order",
            "order_relation": "new_separate",
            "target_draft_id": None,
            "items": [{"product_query": "Laptop Uji Enterprise 14", "qty": 1}],
            "items_mode": "add",
            "customer_type": "Individual",
            "customer_name": "Pelanggan Umum",
            "contact_person": None,
            "mobile_no": "081355667788",
            "address": "Alamat Pelanggan",
            "delivery_date_text": "besok",
        }
        fake_chat, _ = self._mock_llm_sequence([ext_placeholder], narrator_reply="")
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", return_value=""
        ), patch("aios_v1.lib.connector.guest_narrator.log_exception"):
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Pesan laptop atas nama Pelanggan Umum alamat Alamat Pelanggan HP 081355667788 besok",
                channel_thread=self.thread_doc,
            )

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        self.assertEqual(state["step"], "collecting")
        self.assertIsNone(state["customer_name"])
        self.assertIsNone(state["address"])
        self.assertIn("placeholder", reply.lower())
        self.assertIn("nama pelanggan", reply.lower())
        self.assertIn("alamat pengiriman", reply.lower())

    def test_parallel_double_confirm_blocked_by_atomic_lock_no_duplicate_or_quota_burn(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        with patch("aios_v1.lib.connector.guest_order_flow._atomic_claim_once", return_value=False), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion",
            return_value="Konfirmasi Anda sedang diproses, mohon tunggu sebentar.",
        ):
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        self.assertEqual(len(self._conv_drafts()), 0)
        self.assertEqual(_read_guest_draft_count(frappe.cache(), _guest_draft_day_key(self.CHAT_ID)), 0)
        self.assertTrue(reply)
        self.assertEqual(get_guest_flow_trace(self.conversation_id)[-1]["decision"], "CONFIRMATION_IN_PROGRESS")

    def test_created_draft_payload_contains_source_conversation_id(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        with patch("aios_v1.lib.connector.guest_narrator.chat_completion", return_value="Siap tercatat!"):
            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        drafts = self._conv_drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["payload"].get("source_conversation_id"), self.conversation_id)

    def test_disambiguation_with_multiple_pending_drafts_requires_explicit_or_matches_drf_id(self):
        from aios_v1.lib.draft_manager import create_draft

        frappe.set_user("Administrator")
        base_payload = {
            "doctype": "Sales Order",
            "created_by_guest": True,
            "source_telegram_chat_id": self.CHAT_ID,
            "source_conversation_id": self.conversation_id,
            "customer_info": {
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "payment_method": "Cash",
            },
            "data": {
                "customer": "Budi Santoso",
                "delivery_date": str(add_days(nowdate(), 2)),
                "items": [
                    {
                        "item_code": "_TEST-LAP-14",
                        "item_name": "Laptop Uji Enterprise 14",
                        "qty": 1,
                        "rate": 15000000.0,
                        "uom": "Nos",
                    }
                ],
            },
        }
        d1 = create_draft(
            task_id="test_multi_1",
            action_type="CREATE",
            payload=json.loads(json.dumps(base_payload)),
            branch="sales",
            created_by_agent="customer-service",
            reason="Draft A",
            user="Guest",
        )
        d2_payload = json.loads(json.dumps(base_payload))
        d2_payload["data"]["items"][0]["qty"] = 2
        d2 = create_draft(
            task_id="test_multi_2",
            action_type="CREATE",
            payload=d2_payload,
            branch="sales",
            created_by_agent="customer-service",
            reason="Draft B",
            user="Guest",
        )
        frappe.set_user("Guest")

        ext_ambig = {
            "intent": "order",
            "doc_type_hint": None,
            "order_relation": "ambiguous",
            "target_draft_id": None,
            "items": [{"product_query": "Monitor Uji 24 Inch", "qty": 1}],
            "items_mode": "add",
            "customer_type": None,
            "customer_name": None,
            "contact_person": None,
            "mobile_no": None,
            "address": None,
            "delivery_date_text": None,
        }
        fake_chat, _ = self._mock_llm_sequence([ext_ambig], narrator_reply="")
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_chat), patch(
            "aios_v1.lib.connector.guest_narrator.chat_completion", return_value=""
        ), patch("aios_v1.lib.connector.guest_narrator.log_exception"):
            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Tambah Monitor Uji 24 Inch 1 unit",
                channel_thread=self.thread_doc,
            )
            self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_disambiguation")

            r_ambig = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="ganti",
                channel_thread=self.thread_doc,
            )
            self.assertEqual(get_guest_state(self.CHAT_ID, self.conversation_id)["step"], "awaiting_disambiguation")
            self.assertIn(d1.name, r_ambig)
            self.assertIn(d2.name, r_ambig)

            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message=f"ganti {d1.name}",
                channel_thread=self.thread_doc,
            )
            st_chosen = get_guest_state(self.CHAT_ID, self.conversation_id)
            self.assertEqual(st_chosen["step"], "awaiting_confirmation")
            self.assertEqual(st_chosen["mode"], "revise")
            self.assertEqual(st_chosen["target_draft_id"], d1.name)

    def test_non_draft_execution_error_never_leaks_kendala_teknis(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        with patch("aios_v1.lib.connector.guest_order_flow.create_draft", side_effect=RuntimeError("DB timeout")), patch(
            "aios_v1.lib.connector.guest_order_flow.log_exception"
        ), patch("aios_v1.lib.connector.guest_narrator.chat_completion", return_value=""), patch(
            "aios_v1.lib.connector.guest_narrator.log_exception"
        ):
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        self.assertNotIn("kendala teknis", reply.lower())
        self.assertTrue(reply)

    def test_hold_blocked_reply_avoids_manual_review_wording(self):
        from aios_v1.lib.connector.guest_state import save_guest_state

        state = get_guest_state(self.CHAT_ID, self.conversation_id)
        state.update(
            {
                "step": "awaiting_confirmation",
                "doctype": "Sales Order",
                "items": [{"item_code": "_TEST-LAP-14", "item_name": "Laptop Uji Enterprise 14", "qty": 1}],
                "customer_type": "Individual",
                "customer_name": "Budi Santoso",
                "mobile_no": "081355667788",
                "address": "Jl. Merdeka No. 10 Bandung",
                "delivery_date": str(add_days(nowdate(), 1)),
            }
        )
        save_guest_state(self.CHAT_ID, self.conversation_id, state)

        frappe.local.aios_hold_draft_creation = True
        with patch("aios_v1.lib.connector.guest_narrator.chat_completion", return_value=""), patch(
            "aios_v1.lib.connector.guest_narrator.log_exception"
        ), patch("aios_v1.lib.connector.guest_order_flow.log_exception"):
            reply = handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Setuju",
                channel_thread=self.thread_doc,
            )

        self.assertNotIn("ditinjau", reply.lower())
        self.assertNotIn("peninjauan", reply.lower())
        self.assertNotIn("manual", reply.lower())
        self.assertIn("hubungi tim kami", reply.lower())

    def test_active_customer_label_passed_to_narrator_prevents_stale_greeting(self):
        ext_company = {
            "intent": "order",
            "doc_type_hint": "Sales Order",
            "order_relation": "new_separate",
            "target_draft_id": None,
            "items": [{"product_query": "Laptop Uji Enterprise 14", "qty": 1}],
            "items_mode": "add",
            "customer_type": "Company",
            "customer_name": "PT Maju Jaya",
            "contact_person": "Budi",
            "mobile_no": None,
            "address": None,
            "delivery_date_text": None,
        }
        ext_chitchat = {
            "intent": "chitchat",
            "doc_type_hint": None,
            "order_relation": None,
            "target_draft_id": None,
            "items": [],
            "items_mode": None,
            "customer_type": None,
            "customer_name": None,
            "contact_person": None,
            "mobile_no": None,
            "address": None,
            "delivery_date_text": None,
        }
        seen_labels: list[str] = []

        def fake_narrator(**kwargs):
            seen_labels.append(str(kwargs.get("customer_label", "<MISSING>")))
            return "Baik kak", {"total_tokens": 5}

        fake_ext, _ = self._mock_llm_sequence([ext_chitchat, ext_company])
        with patch("aios_v1.lib.connector.guest_extractor.chat_completion", side_effect=fake_ext), patch(
            "aios_v1.lib.connector.guest_order_flow.compose_guest_reply", side_effect=fake_narrator
        ):
            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Halo",
                channel_thread=self.thread_doc,
            )
            handle_guest_message(
                chat_id=self.CHAT_ID,
                conversation_id=self.conversation_id,
                user_message="Atas nama PT Maju Jaya PIC Budi pesan Laptop Uji Enterprise 14",
                channel_thread=self.thread_doc,
            )

        self.assertEqual(seen_labels, ["", "Budi"])
