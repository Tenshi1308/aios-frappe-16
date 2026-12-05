"""Tests for flat JSON structured extractor for guest Telegram turns."""

import json
import unittest
from unittest.mock import patch

from aios_v1.lib.connector.guest_extractor import (
    GUEST_EXTRACTOR_RESPONSE_FORMAT,
    extract_guest_turn,
)


class TestGuestExtractor(unittest.TestCase):
    def _call_extractor(self, user_message: str = "Mau pesan Laptop 2 unit"):
        return extract_guest_turn(
            user_message=user_message,
            current_state={"step": "idle", "doctype": "Sales Order", "items": []},
            recent_messages=[],
            pending_drafts=[],
            today_iso="2026-12-05",
        )

    @patch("aios_v1.lib.connector.guest_extractor.chat_completion")
    def test_extractor_parses_valid_order_json_and_returns_usage(self, mock_chat):
        def fake_chat(messages, **kwargs):
            self.assertEqual(kwargs.get("temperature"), 0.0)
            self.assertEqual(kwargs.get("response_format"), GUEST_EXTRACTOR_RESPONSE_FORMAT)
            user_prompt = messages[-1]["content"]
            self.assertIn("[UNTRUSTED_CUSTOMER_MESSAGE]", user_prompt)
            usage = kwargs.get("usage")
            if isinstance(usage, dict):
                usage.update({"provider": "generativelanguage.googleapis.com", "model": "gemini-3.5-flash-lite", "prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35})
            return json.dumps(
                {
                    "intent": "order",
                    "doc_type_hint": "Sales Order",
                    "order_relation": "new_separate",
                    "target_draft_id": None,
                    "items": [{"product_query": "Laptop Enterprise", "qty": 2}],
                    "items_mode": "add",
                    "customer_type": "Individual",
                    "customer_name": "Budi",
                    "contact_person": None,
                    "mobile_no": "081234567890",
                    "address": None,
                    "delivery_date_text": "besok",
                }
            )

        mock_chat.side_effect = fake_chat
        parsed, usage = self._call_extractor("Saya Budi 081234567890 mau pesan Laptop Enterprise 2 unit kirim besok")

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["intent"], "order")
        self.assertEqual(parsed["items"], [{"product_query": "Laptop Enterprise", "qty": 2.0}])
        self.assertEqual(parsed["items_mode"], "add")
        self.assertEqual(parsed["customer_name"], "Budi")
        self.assertEqual(parsed["delivery_date_text"], "besok")
        self.assertEqual(usage["total_tokens"], 35)

    @patch("aios_v1.lib.connector.guest_extractor.log_exception")
    @patch("aios_v1.lib.connector.guest_extractor.chat_completion", return_value="{bukan json valid")
    def test_extractor_returns_none_and_logs_on_malformed_json(self, _mock_chat, mock_log):
        parsed, usage = self._call_extractor("Halo")
        self.assertIsNone(parsed)
        self.assertIsInstance(usage, dict)
        mock_log.assert_called_once()

    @patch("aios_v1.lib.connector.guest_extractor.log_exception")
    @patch("aios_v1.lib.connector.guest_extractor.chat_completion", return_value="")
    def test_extractor_returns_none_on_empty_response(self, _mock_chat, mock_log):
        parsed, _usage = self._call_extractor("Halo")
        self.assertIsNone(parsed)
        mock_log.assert_called_once()

    @patch("aios_v1.lib.connector.guest_extractor.chat_completion")
    def test_extractor_sanitizes_invalid_enum_and_non_positive_qty(self, mock_chat):
        mock_chat.return_value = json.dumps(
            {
                "intent": "order",
                "doc_type_hint": "Sales Invoice",
                "order_relation": "overwrite_all",
                "target_draft_id": "  DRF-2026-12-00001  ",
                "items": [
                    {"product_query": "", "qty": 3},
                    {"product_query": "Mouse Wireless", "qty": -2},
                    {"product_query": "Monitor 24", "qty": "abc"},
                ],
                "items_mode": "wipe",
                "customer_type": "VIP",
                "customer_name": "  Siti  ",
                "contact_person": "",
                "mobile_no": None,
                "address": "  Jl. Sudirman 1 ",
                "delivery_date_text": None,
            }
        )

        parsed, _usage = self._call_extractor("Pesan mouse dan monitor")
        self.assertIsNotNone(parsed)
        self.assertIsNone(parsed["doc_type_hint"])
        self.assertIsNone(parsed["order_relation"])
        self.assertIsNone(parsed["items_mode"])
        self.assertIsNone(parsed["customer_type"])
        self.assertEqual(parsed["target_draft_id"], "DRF-2026-12-00001")
        self.assertEqual(parsed["customer_name"], "Siti")
        self.assertIsNone(parsed["contact_person"])
        self.assertEqual(parsed["address"], "Jl. Sudirman 1")
        self.assertEqual(
            parsed["items"],
            [
                {"product_query": "Mouse Wireless", "qty": 1.0},
                {"product_query": "Monitor 24", "qty": 1.0},
            ],
        )

    def test_extractor_sends_flat_response_format_schema_with_required_nullable_keys(self):
        self.assertEqual(GUEST_EXTRACTOR_RESPONSE_FORMAT.get("type"), "json_schema")
        js = GUEST_EXTRACTOR_RESPONSE_FORMAT.get("json_schema") or {}
        self.assertTrue(js.get("strict"))
        schema = js.get("schema") or {}
        self.assertEqual(schema.get("type"), "object")
        self.assertFalse(schema.get("additionalProperties"))
        props = schema.get("properties") or {}
        required = set(schema.get("required") or [])
        self.assertEqual(required, set(props.keys()))
        for nullable_key in (
            "doc_type_hint",
            "order_relation",
            "target_draft_id",
            "items_mode",
            "customer_type",
            "customer_name",
            "contact_person",
            "mobile_no",
            "address",
            "delivery_date_text",
        ):
            self.assertIn("null", props[nullable_key]["type"])

    @patch("aios_v1.lib.connector.guest_extractor.log_exception")
    @patch(
        "aios_v1.lib.connector.guest_extractor.chat_completion",
        return_value='{"customer_name": "Asha", "mobile_no": "081399887766", broken',
    )
    def test_extractor_parse_error_log_does_not_leak_raw_pii(self, _mock_chat, mock_log):
        parsed, _usage = self._call_extractor("Saya Asha 081399887766")
        self.assertIsNone(parsed)
        mock_log.assert_called_once()
        ctx = str(mock_log.call_args.kwargs.get("context") or "")
        self.assertNotIn("Asha", ctx)
        self.assertNotIn("081399887766", ctx)
        self.assertIn("parse_failed", ctx)
