"""Tes regresi perbaikan Temuan 31: gembok 2-langkah tamu, Lapis 2 sinyal tanggal/tipe, tanggal server, E2."""

from __future__ import annotations

import json
import uuid

import frappe
from frappe.utils import add_days, nowdate

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # frappe < 15 fallback
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore

from aios_v1.lib.connector.dispatch import (
    _guest_draft_day_key,
    _read_guest_draft_count,
    clear_guest_draft_limit,
)
from aios_v1.lib.erpnext_action_drafts import (
    _AFFIRM_WORDS_RE,
    _CONFIRM_TTL_SECONDS,
    _is_explicit_user_confirmation,
)
from aios_v1.lib.tool_registry import execute_tool, get_tools_schema_for_worker
from aios_v1.managers import get_manager

CHAT_ID = "880031001"


def _current_guest_draft_count(chat_id: str) -> int:
    return _read_guest_draft_count(frappe.cache(), _guest_draft_day_key(chat_id))


class TestTemuan31Fixes(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        frappe.in_test = True
        frappe.flags.in_test = True
        self._orig_commit = frappe.db.commit
        frappe.db.commit = lambda *a, **k: None
        self.addCleanup(self._restore_and_rollback)

        frappe.set_user("Administrator")
        frappe.db.set_single_value("AIOS Setting", "max_users", 20)
        clear_guest_draft_limit(CHAT_ID)

        non_stock = frappe.get_all(
            "Item",
            filters={"disabled": 0, "is_sales_item": 1, "is_stock_item": 0},
            fields=["name"],
            limit=1,
        )
        if non_stock:
            self.item_code = non_stock[0].name
        else:
            code = "_TEST-T31-SVC"
            if not frappe.db.exists("Item", code):
                item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
                frappe.get_doc(
                    {
                        "doctype": "Item",
                        "item_code": code,
                        "item_name": "Layanan Uji T31",
                        "item_group": item_group,
                        "stock_uom": "Nos",
                        "is_stock_item": 0,
                        "is_sales_item": 1,
                        "standard_rate": 1000000,
                    }
                ).insert(ignore_permissions=True)
            self.item_code = code

        pl = frappe.get_all("Price List", filters={"selling": 1, "enabled": 1}, pluck="name", limit=1)
        self.price_list = pl[0] if pl else "Standard Selling"
        if not frappe.db.exists("Item Price", {"item_code": self.item_code, "price_list": self.price_list}):
            frappe.get_doc(
                {
                    "doctype": "Item Price",
                    "item_code": self.item_code,
                    "price_list": self.price_list,
                    "price_list_rate": 1000000,
                    "selling": 1,
                }
            ).insert(ignore_permissions=True)

        conv = frappe.new_doc("AIOS Conversation")
        conv.user = "Guest"
        conv.branch = "sales"
        conv.title = "Test T31 Guest"
        conv.insert(ignore_permissions=True)
        self.conversation_id = str(conv.name)

        self.thread_doc = frappe._dict(
            {
                "name": "THREAD-T31",
                "channel": "telegram",
                "external_thread_id": CHAT_ID,
                "conversation": self.conversation_id,
                "linked_user": None,
            }
        )
        frappe.local.aios_channel = "telegram"
        frappe.local.aios_channel_thread = self.thread_doc
        frappe.set_user("Guest")

    def _restore_and_rollback(self):
        frappe.db.commit = self._orig_commit
        for attr in ("aios_channel", "aios_channel_thread"):
            if hasattr(frappe.local, attr):
                delattr(frappe.local, attr)
        clear_guest_draft_limit(CHAT_ID)
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _add_user_msg(self, content: str) -> str:
        msg = frappe.new_doc("AIOS Message")
        msg.conversation = self.conversation_id
        msg.role = "user"
        msg.worker_key = "customer-service"
        msg.content = content
        msg.insert(ignore_permissions=True)
        return str(msg.name)

    def _guest_ctx(self) -> dict:
        return {
            "user_id": "Guest",
            "branch": "sales",
            "worker_key": "customer-service",
            "conversation_id": self.conversation_id,
            "is_guest": True,
        }

    def _exec_guest(self, args: dict) -> dict:
        raw = execute_tool("erpnext_action_draft_create", json.dumps(args), context=self._guest_ctx())
        return json.loads(raw) if isinstance(raw, str) else raw

    def _base_create_args(self, customer_name: str = "Tenten", mobile_no: str = "08987654321", **extra) -> dict:
        args = {
            "action_type": "CREATE",
            "doctype": "Sales Order",
            "data": {
                "delivery_date": add_days(nowdate(), 1),
                "items": [{"item_code": self.item_code, "qty": 1}],
            },
            "customer_info": {
                "customer_type": "Individual",
                "customer_name": customer_name,
                "mobile_no": mobile_no,
                "address": "Jl. Sukaduku No 25, Solo",
                "payment_method": "Cash",
            },
            "reason": f"Pesanan uji T31 {customer_name}",
        }
        args.update(extra)
        return args

    # --- C1: Panggilan pertama / confirmed=True di giliran sama tidak membuat draf & tidak tambah kuota ---

    def test_c1_first_call_and_same_turn_confirmed_never_create_draft_or_increment_quota(self):
        self._add_user_msg("Pesan 1 pcs layanan atas nama perorangan Tenten, HP 08987654321, besok")

        res1 = self._exec_guest(self._base_create_args())
        self.assertEqual(res1.get("status"), "CONFIRMATION_REQUIRED")
        self.assertEqual(res1.get("code"), "CONFIRMATION_REQUIRED")
        self.assertFalse(res1.get("executed"))
        self.assertTrue(res1.get("requires_confirmation"))
        self.assertTrue(res1.get("confirmation_token"))
        summary = res1.get("summary") or {}
        self.assertIn("formatted_base_total", summary)
        self.assertIn("formatted_tax_amount", summary)
        self.assertIn("formatted_total", summary)
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

        # Model mencoba jalan pintas confirmed=True di giliran yang sama tanpa balasan user baru
        res_bypass = self._exec_guest(
            self._base_create_args(confirmed=True, confirmation_token=res1["confirmation_token"])
        )
        self.assertEqual(res_bypass.get("code"), "CONFIRMATION_PENDING_USER_REPLY")
        self.assertFalse(res_bypass.get("executed"))
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

    # --- C2: Balasan eksplisit di giliran baru membuat tepat 1 draf & menghapus tantangan ---

    def test_c2_explicit_reply_next_turn_creates_draft_and_consumes_challenge(self):
        self._add_user_msg("Pesan 1 pcs atas nama perorangan Tenten, HP 08987654321, kirim besok")

        step1 = self._exec_guest(self._base_create_args())
        self.assertEqual(step1.get("status"), "CONFIRMATION_REQUIRED")
        token = step1["confirmation_token"]

        # Pelanggan membalas eksplisit di giliran berikutnya
        self._add_user_msg("Setuju")
        step2 = self._exec_guest(self._base_create_args(confirmed=True, confirmation_token=token))
        self.assertEqual(step2.get("status"), "PENDING_APPROVAL")
        self.assertTrue(step2.get("draft_id"))
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 1)

        # Pastikan tantangan sekali-pakai sudah dihapus dari cache setelah eksekusi
        from aios_v1.lib.erpnext_action_drafts import _guest_create_confirm_cache_key

        self.assertIsNone(
            frappe.cache().get_value(_guest_create_confirm_cache_key(CHAT_ID, self.conversation_id))
        )

        # Replay token yang sama ditolak (ALREADY_PENDING atau CONFIRMATION_REQUIRED; tidak bikin draf kedua)
        replay = self._exec_guest(self._base_create_args(confirmed=True, confirmation_token=token))
        self.assertIn(replay.get("status"), {"ALREADY_PENDING", "CONFIRMATION_REQUIRED"})
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 1)

    def test_c2_expired_challenge_issues_new_challenge_without_creating_draft(self):
        self._add_user_msg("Pesan 1 pcs perorangan Tenten, kirim besok")
        step1 = self._exec_guest(self._base_create_args())
        self.assertEqual(step1.get("status"), "CONFIRMATION_REQUIRED")

        # Simulasikan TTL habis dengan menghapus cache tantangan
        from aios_v1.lib.erpnext_action_drafts import _guest_create_confirm_cache_key

        cache_key = _guest_create_confirm_cache_key(CHAT_ID, self.conversation_id)
        frappe.cache().delete_value(cache_key)
        self.assertEqual(_CONFIRM_TTL_SECONDS, 300)

        self._add_user_msg("Setuju")
        step2 = self._exec_guest(self._base_create_args(confirmed=True, confirmation_token=step1["confirmation_token"]))
        self.assertEqual(step2.get("status"), "CONFIRMATION_REQUIRED")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

    # --- C3: Anti-dobel, sebelum ringkasan, penolakan, pertanyaan, dan allowlist ketat ("Hoohh") ---

    def test_c3_second_agree_decline_question_and_hoohh_do_not_create_draft(self):
        # 1) "Setuju" sebelum ada ringkasan sama sekali -> tidak bikin draf
        self._add_user_msg("Setuju")
        no_summary = self._exec_guest(self._base_create_args(confirmed=True))
        # Ditolak Lapis 2 (belum ada sinyal tanggal/tipe) atau CONFIRMATION_REQUIRED; yang pasti bukan PENDING_APPROVAL
        self.assertNotEqual(no_summary.get("status"), "PENDING_APPROVAL")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

        # 2) Buat ringkasan valid, lalu uji balasan non-eksplisit ("Hoohh"), pertanyaan, dan penolakan
        self._add_user_msg("Pesan 1 pcs perorangan Tenten, kirim besok")
        step1 = self._exec_guest(self._base_create_args())
        self.assertEqual(step1.get("status"), "CONFIRMATION_REQUIRED")

        self._add_user_msg("Hoohh")
        res_hooh = self._exec_guest(self._base_create_args(confirmed=True))
        self.assertEqual(res_hooh.get("code"), "CONFIRMATION_REPLY_NOT_EXPLICIT")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

        self._add_user_msg("Apakah sudah termasuk ongkir?")
        res_q = self._exec_guest(self._base_create_args(confirmed=True))
        self.assertEqual(res_q.get("code"), "CONFIRMATION_REPLY_NOT_EXPLICIT")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

        self._add_user_msg("Tidak jadi dulu")
        res_no = self._exec_guest(self._base_create_args(confirmed=True))
        self.assertEqual(res_no.get("code"), "CONFIRMATION_DECLINED")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

    def test_strict_allowlist_never_accepts_hooh(self):
        self.assertNotIn("hooh", _AFFIRM_WORDS_RE.pattern.lower())
        self.assertEqual(_is_explicit_user_confirmation("Hoohh", "create"), (False, "NOT_EXPLICIT"))
        self.assertEqual(_is_explicit_user_confirmation("hooh", "create"), (False, "NOT_EXPLICIT"))

    # --- C4: Lapis 2 sinyal tanggal & tipe pelanggan sejak pesanan dimulai ---

    def test_c4_lapis2_rejects_missing_date_or_type_and_allows_multiturn(self):
        # Tanpa sinyal tanggal & tipe
        self._add_user_msg("Haloo, mau beli 1. Nama: Tenten, HP: 08987654321, alamat: Jl. Sukaduku No 25, Solo")
        res_missing_date = self._exec_guest(self._base_create_args())
        self.assertEqual(res_missing_date.get("code"), "DELIVERY_DATE_NOT_STATED_BY_CUSTOMER")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

        # Giliran 2: user hanya sebut tanggal, tapi belum sebut tipe pelanggan
        self._add_user_msg("Kirim besok ya")
        res_missing_type = self._exec_guest(self._base_create_args())
        self.assertEqual(res_missing_type.get("code"), "CUSTOMER_TYPE_NOT_STATED_BY_CUSTOMER")
        self.assertEqual(_current_guest_draft_count(CHAT_ID), 0)

        # Giliran 3: user sebut tipe perorangan -> akumulasi multi-giliran LOLOS ke Langkah 1
        self._add_user_msg("Atas nama perorangan")
        res_ok = self._exec_guest(self._base_create_args())
        self.assertEqual(res_ok.get("status"), "CONFIRMATION_REQUIRED")

    # --- C5: Suntik tanggal server today_iso & tomorrow_iso + skema tool tamu ---

    def test_c5_guest_prompt_injects_server_dates_and_schema_exposes_confirmed(self):
        mgr = get_manager("sales")
        prompt = mgr.build_system_prompt(None, user="Guest")
        self.assertIn(nowdate(), prompt)
        self.assertIn(add_days(nowdate(), 1), prompt)

        schemas = get_tools_schema_for_worker("sales", "customer-service", user="Guest")
        draft_tool = next(
            (s for s in schemas if (s.get("function") or {}).get("name") == "erpnext_action_draft_create"),
            None,
        )
        self.assertIsNotNone(draft_tool)
        props = draft_tool["function"]["parameters"]["properties"]
        self.assertIn("confirmed", props)
        self.assertIn("confirmation_token", props)

    # --- C6: Pilihan A (E2) beda nama & HP langsung terpisah, tetap wajib 2 langkah ---

    def test_c6_different_customer_auto_separate_but_still_requires_two_step_confirmation(self):
        # Buat draf pertama untuk Tenten (2 langkah)
        self._add_user_msg("Pesan 1 pcs perorangan Tenten, kirim besok")
        s1 = self._exec_guest(self._base_create_args("Tenten", "08987654321"))
        self.assertEqual(s1.get("status"), "CONFIRMATION_REQUIRED")
        self._add_user_msg("Setuju")
        d1 = self._exec_guest(self._base_create_args("Tenten", "08987654321", confirmed=True))
        self.assertEqual(d1.get("status"), "PENDING_APPROVAL")

        # Pesanan baru untuk Shishi tanpa sinyal tanggal/tipe -> Lapis 2 HARUS menolak (tidak bocor dari Tenten!)
        self._add_user_msg("Pesan 1 pcs. Nama: Shishi, HP: 081324658709, alamat: Jl. Srikandi No 22, Surabaya")
        blocked_shishi = self._exec_guest(self._base_create_args("Shishi", "081324658709"))
        self.assertEqual(blocked_shishi.get("code"), "DELIVERY_DATE_NOT_STATED_BY_CUSTOMER")

        # Setelah Shishi sebut tanggal & tipe, tetap wajib Langkah 1 dulu sebelum draf tercipta
        self._add_user_msg("Perorangan, kirim besok")
        shishi_s1 = self._exec_guest(self._base_create_args("Shishi", "081324658709"))
        self.assertEqual(shishi_s1.get("status"), "CONFIRMATION_REQUIRED")

        self._add_user_msg("Ya")
        shishi_d2 = self._exec_guest(self._base_create_args("Shishi", "081324658709", confirmed=True))
        self.assertEqual(shishi_d2.get("status"), "PENDING_APPROVAL")
        self.assertNotEqual(shishi_d2["draft_id"], d1["draft_id"])
        # Draf Tenten tetap PENDING_APPROVAL (tidak di-supersede)
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d1["draft_id"], "status"), "PENDING_APPROVAL")
