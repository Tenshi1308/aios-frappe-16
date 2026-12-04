"""Tes regresi perbaikan konfirmasi Langkah 2 tamu: Server-First Challenge Replay (Opsi B2)."""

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
from aios_v1.lib.draft_manager import create_draft
from aios_v1.lib.erpnext_action_drafts import (
    _guest_confirm_used_msg_key,
    _guest_create_confirm_cache_key,
    clear_guest_confirm_gate_trace,
    get_guest_confirm_gate_trace,
)
from aios_v1.lib.tool_registry import execute_tool, get_tools_schema_for_worker

CHAT_ID = "880020261"
STAFF_EMAIL = "_test.step2replay.staff@example.com"


def _ensure_staff(email: str) -> str:
    roles = [{"role": "AIOS Client"}, {"role": "AIOS Channel Receiver"}]
    if not frappe.db.exists("User", email):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": email,
                "first_name": "_Test Staff Replay",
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
                "title": "PPN 11% Uji Replay",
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


class TestGuestStep2ReplayFixes(IntegrationTestCase):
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

        code = "_TEST-S2R-SVC"
        if not frappe.db.exists("Item", code):
            item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
            frappe.get_doc(
                {
                    "doctype": "Item",
                    "item_code": code,
                    "item_name": "Monitor Uji Replay 34",
                    "item_group": item_group,
                    "stock_uom": "Nos",
                    "is_stock_item": 0,
                    "is_sales_item": 1,
                    "standard_rate": 8200000,
                }
            ).insert(ignore_permissions=True)
        else:
            frappe.db.set_value("Item", code, {"disabled": 0, "is_sales_item": 1}, update_modified=False)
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
                    "price_list_rate": 8200000,
                }
            ).insert(ignore_permissions=True)

        self.tomorrow = add_days(nowdate(), 1)
        self.used_msg_ids: list[str] = []
        self.convs: list[str] = []
        dispatch.clear_guest_draft_limit(CHAT_ID)
        dispatch.clear_rate_limit(CHAT_ID)

        self.conv_id = self._new_conv()
        frappe.local.aios_channel = "telegram"
        frappe.local.aios_channel_thread = {
            "name": "THR-S2R-TEST",
            "external_thread_id": CHAT_ID,
            "channel": "telegram",
            "conversation": self.conv_id,
        }
        frappe.set_user("Guest")

    def _new_conv(self) -> str:
        conv = frappe.get_doc(
            {
                "doctype": "AIOS Conversation",
                "user": "Guest",
                "branch": "sales",
                "title": f"S2R-{uuid.uuid4().hex[:8]}",
            }
        ).insert(ignore_permissions=True)
        cid = str(conv.name)
        self.convs.append(cid)
        return cid

    def _switch_new_conv(self) -> str:
        cid = self._new_conv()
        self.conv_id = cid
        frappe.local.aios_channel_thread = {
            "name": f"THR-S2R-{cid[-4:]}",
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
        for conv_id in self.convs:
            clear_guest_confirm_gate_trace(conv_id)
            frappe.cache().delete_value(_guest_create_confirm_cache_key(CHAT_ID, conv_id))
            for mid in self.used_msg_ids:
                frappe.cache().delete_value(_guest_confirm_used_msg_key(CHAT_ID, conv_id, mid))
        frappe.set_user("Administrator")
        frappe.db.rollback()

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

    def _guest_ctx(self) -> dict:
        return {
            "user_id": "Guest",
            "branch": "sales",
            "worker_key": "customer-service",
            "is_guest": True,
            "conversation_id": self.conv_id,
        }

    def _exec_guest(self, args: dict) -> dict:
        with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
            raw = execute_tool("erpnext_action_draft_create", json.dumps(args), context=self._guest_ctx())
        return json.loads(raw) if isinstance(raw, str) else raw

    def _exec_staff(self, args: dict) -> dict:
        ctx = {
            "user_id": self.staff,
            "branch": "sales",
            "worker_key": "manager",
            "conversation_id": self.conv_id,
        }
        with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
            raw = execute_tool("erpnext_action_draft_create", json.dumps(args), context=ctx)
        return json.loads(raw) if isinstance(raw, str) else raw

    def _step1_args(
        self,
        *,
        customer_name: str = "Tenten",
        mobile_no: str = "08987654321",
        address: str = "Jl. Sukaduku No 25, Solo",
        delivery_date: str | None = None,
        qty: int = 1,
        doctype: str = "Sales Order",
        include_customer_info: bool = True,
        **extra,
    ) -> dict:
        data: dict = {
            "customer": customer_name,
            "items": [{"item_code": self.item_code, "qty": qty}],
        }
        if doctype == "Sales Order" and (delivery_date or delivery_date is None):
            data["delivery_date"] = delivery_date if delivery_date is not None else self.tomorrow
        args: dict = {
            "action_type": "CREATE",
            "doctype": doctype,
            "data": data,
            "reason": "Uji Konfirmasi Langkah 2",
        }
        if include_customer_info:
            cinfo = {
                "customer_type": "Individual",
                "customer_name": customer_name,
                "mobile_no": mobile_no,
                "address": address,
            }
            if doctype == "Sales Order":
                cinfo["payment_method"] = "Cash"
            args["customer_info"] = cinfo
        args.update(extra)
        return args

    def _prepare_step1(
        self,
        *,
        customer_name: str = "Tenten",
        mobile_no: str = "08987654321",
        address: str = "Jl. Sukaduku No 25, Solo",
        qty: int = 1,
    ) -> dict:
        self._add_msg(
            "user",
            f"Saya mau pesan {qty} pcs Monitor Uji, perorangan, nama {customer_name}, HP {mobile_no}, alamat {address}, kirim besok",
        )
        s1 = self._exec_guest(
            self._step1_args(customer_name=customer_name, mobile_no=mobile_no, address=address, qty=qty)
        )
        self.assertEqual(s1.get("status"), "CONFIRMATION_REQUIRED")
        return s1

    # --- (a) Langkah 2 argumen minim sesudah Langkah 1 berhasil menerbitkan draf dari data simpanan ---

    def test_step2_minimal_args_after_step1_creates_draft_from_stored_action(self):
        # Varian 1: hanya confirmed=True + confirmation_token (tanpa action_type, doctype, data, customer_info)
        s1_a = self._prepare_step1(customer_name="Tenten", mobile_no="08987654321", qty=1)
        self._add_msg("user", "Setuju")
        d1 = self._exec_guest({"confirmed": True, "confirmation_token": s1_a["confirmation_token"]})
        self.assertEqual(d1.get("status"), "PENDING_APPROVAL", f"Harusnya terbit dari stored_action: {d1}")
        self.assertTrue(str(d1.get("draft_id") or "").startswith("DRF-"))
        payload1 = json.loads(frappe.db.get_value("Pending Action Draft", d1["draft_id"], "payload"))
        self.assertEqual(payload1["data"]["delivery_date"], self.tomorrow)
        self.assertEqual(payload1["data"]["items"][0]["item_code"], self.item_code)
        self.assertEqual(payload1["customer_info"]["customer_name"], "Tenten")
        self.assertEqual(payload1["customer_info"]["mobile_no"], "08987654321")
        trace1 = get_guest_confirm_gate_trace(self.conv_id)
        self.assertEqual(trace1[-1]["outcome_code"], "CONFIRMED_OK")

        # Varian 2: argumen seperti live test 15:36/15:42 (action_type, doctype, data={} tanpa delivery_date/customer_info)
        self._switch_new_conv()
        s1_b = self._prepare_step1(customer_name="Bima Pratama", mobile_no="082133334444", qty=2)
        self._add_msg("user", "Setuju")
        d2 = self._exec_guest(
            {
                "action_type": "CREATE",
                "doctype": "Sales Order",
                "data": {},
                "confirmed": True,
                "confirmation_token": s1_b["confirmation_token"],
            }
        )
        self.assertEqual(d2.get("status"), "PENDING_APPROVAL", f"Harusnya terbit saat data={{}}: {d2}")
        payload2 = json.loads(frappe.db.get_value("Pending Action Draft", d2["draft_id"], "payload"))
        self.assertEqual(payload2["data"]["items"][0]["qty"], 2)
        self.assertEqual(payload2["customer_info"]["customer_name"], "Bima Pratama")

        # Varian 3: hanya {"confirmed": True} tanpa token di AIOS Conversation sama
        self._switch_new_conv()
        self._prepare_step1(customer_name="Citra Ayu", mobile_no="082155556666", qty=1)
        self._add_msg("user", "Ya")
        d3 = self._exec_guest({"confirmed": True})
        self.assertEqual(d3.get("status"), "PENDING_APPROVAL", f"Harusnya terbit tanpa token di conv sama: {d3}")
        self.assertEqual(d3.get("daily_quota_remaining"), 2)

    # --- (b) Langkah 2 argumen minim tanpa challenge atau challenge kedaluwarsa gagal aman ---

    def test_step2_minimal_args_without_or_expired_challenge_fails_safely(self):
        cache_key = _guest_create_confirm_cache_key(CHAT_ID, self.conv_id)

        # 1. Belum pernah ada Langkah 1
        self._add_msg("user", "Setuju")
        no_step1_a = self._exec_guest({"confirmed": True})
        self.assertNotEqual(no_step1_a.get("status"), "PENDING_APPROVAL")
        self.assertIsNone(frappe.cache().get_value(cache_key))

        no_step1_b = self._exec_guest(
            {"action_type": "CREATE", "doctype": "Sales Order", "data": {}, "confirmed": True}
        )
        self.assertNotEqual(no_step1_b.get("status"), "PENDING_APPROVAL")
        self.assertIsNone(frappe.cache().get_value(cache_key))

        # 2. Langkah 1 gagal (tanpa data diri), user balas Setuju, model kirim argumen minim -> tetap gagal aman
        self._switch_new_conv()
        self._add_msg("user", "Saya mau pesan 1 pcs perorangan kirim besok")
        bad_s1 = self._exec_guest(self._step1_args(include_customer_info=False))
        self.assertEqual(bad_s1.get("code"), "CUSTOMER_INFO_REQUIRED")
        self._add_msg("user", "Setuju")
        after_bad_s1 = self._exec_guest({"confirmed": True})
        self.assertNotEqual(after_bad_s1.get("status"), "PENDING_APPROVAL")
        self.assertIsNone(frappe.cache().get_value(_guest_create_confirm_cache_key(CHAT_ID, self.conv_id)))

        # 3. Challenge kedaluwarsa meski ada ringkasan asisten -> argumen minim DILARANG lolos recovery kosong
        self._switch_new_conv()
        s1 = self._prepare_step1(customer_name="Damar", mobile_no="082177778888", qty=1)
        frappe.cache().delete_value(_guest_create_confirm_cache_key(CHAT_ID, self.conv_id))
        self._add_msg(
            "worker",
            "Ringkasan Pemesanan: Monitor Uji Replay 34 x 1, Harga Dasar Rp 8.200.000, PPN 11% Rp 902.000, Total Rp 9.102.000, "
            f"Damar 082177778888, Jl. Sukaduku No 25 Solo, kirim {self.tomorrow}, Cash.",
        )
        self._add_msg("user", "Setuju")
        expired_min = self._exec_guest({"confirmed": True, "confirmation_token": s1["confirmation_token"]})
        self.assertNotEqual(expired_min.get("status"), "PENDING_APPROVAL")
        self.assertIsNone(frappe.cache().get_value(_guest_create_confirm_cache_key(CHAT_ID, self.conv_id)))

        # 4. Catatan presisi Muse (2): Challenge expired + ringkasan asisten + argumen LENGKAP tetap pulih (fallback sah)
        expired_full = self._exec_guest(
            self._step1_args(
                customer_name="Damar",
                mobile_no="082177778888",
                confirmed=True,
                confirmation_token=s1["confirmation_token"],
            )
        )
        self.assertEqual(expired_full.get("status"), "PENDING_APPROVAL")

    # --- (c) Langkah 2 argumen minim tetap menegakkan validasi bisnis atas data simpanan ---

    def test_step2_minimal_args_enforces_stored_payload_business_guards(self):
        # 1. Item menjadi tidak aktif antara Langkah 1 dan Langkah 2
        s1_a = self._prepare_step1(customer_name="Eka Putra", mobile_no="082188889999", qty=1)
        frappe.db.set_value("Item", self.item_code, "disabled", 1, update_modified=False)
        self._add_msg("user", "Setuju")
        res_disabled = self._exec_guest({"confirmed": True, "confirmation_token": s1_a["confirmation_token"]})
        self.assertNotEqual(res_disabled.get("status"), "PENDING_APPROVAL")
        self.assertEqual(res_disabled.get("code"), "ITEM_NOT_FOUND")
        frappe.db.set_value("Item", self.item_code, "disabled", 0, update_modified=False)

        # 2. Duplikat draf identik terbit sesudah "Setuju" (race/duplikat sebelum Langkah 2 selesai)
        self._switch_new_conv()
        s1_b = self._prepare_step1(customer_name="Fajar Sidik", mobile_no="082199990000", qty=1)
        self._add_msg("user", "Setuju")
        create_draft(
            task_id=f"AIOS-{uuid.uuid4()}",
            action_type="CREATE",
            payload={
                "doctype": "Sales Order",
                "created_by_guest": True,
                "source_telegram_chat_id": CHAT_ID,
                "source_conversation_id": self.conv_id,
                "customer_info": {
                    "customer_type": "Individual",
                    "customer_name": "Fajar Sidik",
                    "mobile_no": "082199990000",
                    "address": "Jl. Sukaduku No 25, Solo",
                    "payment_method": "Cash",
                },
                "data": {
                    "delivery_date": self.tomorrow,
                    "items": [{"item_code": self.item_code, "qty": 1}],
                },
            },
            branch="sales",
            created_by_agent="customer-service",
            reason="Duplikat",
        )
        res_dup = self._exec_guest({"confirmed": True, "confirmation_token": s1_b["confirmation_token"]})
        self.assertEqual(res_dup.get("status"), "ALREADY_PENDING")

        # 3. Kuota 5/hari penuh saat Langkah 2 dipanggil
        self._switch_new_conv()
        s1_c = self._prepare_step1(customer_name="Gita Laras", mobile_no="082200001111", qty=1)
        for _ in range(dispatch.GUEST_DRAFT_LIMIT_DAY):
            dispatch.increment_guest_draft_count(CHAT_ID)
        self._add_msg("user", "Setuju")
        res_quota = self._exec_guest({"confirmed": True, "confirmation_token": s1_c["confirmation_token"]})
        self.assertEqual(res_quota.get("code"), "GUEST_DRAFT_LIMIT_EXCEEDED")
        dispatch.clear_guest_draft_limit(CHAT_ID)

        # 4. Revisi user "Setuju, ubah jadi 2 pcs" saat model kirim argumen minim -> tidak terbit & tidak simpan challenge kosong
        self._switch_new_conv()
        s1_d = self._prepare_step1(customer_name="Hana Sari", mobile_no="082211112222", qty=1)
        self._add_msg("user", "Setuju, ubah jadi 2 pcs")
        res_rev = self._exec_guest({"confirmed": True, "confirmation_token": s1_d["confirmation_token"]})
        self.assertNotEqual(res_rev.get("status"), "PENDING_APPROVAL")
        self.assertIsNone(frappe.cache().get_value(_guest_create_confirm_cache_key(CHAT_ID, self.conv_id)))

    # --- (d) & (e) Regresi Langkah 1 dan Temuan 18 (grounding, Cara 5C, HP) ---

    def test_step1_and_temuan18_regressions_with_minimal_step2_cara_5c(self):
        # Langkah 1 tetap menolak data tidak lengkap / dummy / tanpa delivery_date / grounding gagal
        self._add_msg("user", "Pesan 1 pcs perorangan Tenten, HP 08987654321, Jl. Sukaduku No 25 Solo, kirim besok")

        bad_no_dd = self._step1_args()
        bad_no_dd["data"].pop("delivery_date", None)
        self.assertEqual(self._exec_guest(bad_no_dd).get("code"), "DELIVERY_DATE_REQUIRED")

        self.assertEqual(self._exec_guest(self._step1_args(include_customer_info=False)).get("code"), "CUSTOMER_INFO_REQUIRED")
        self.assertEqual(self._exec_guest(self._step1_args(customer_name="Pelanggan Umum")).get("code"), "PLACEHOLDER_CUSTOMER_INFO")
        self.assertEqual(self._exec_guest(self._step1_args(mobile_no="081234567890")).get("code"), "PLACEHOLDER_CUSTOMER_INFO")
        self.assertEqual(self._exec_guest(self._step1_args(mobile_no="082299887766")).get("code"), "CUSTOMER_DATA_MISMATCH")

        # HP 08987654321 tetap lolos dan diterbitkan lewat Cara 5C Langkah 2 minim
        s1 = self._exec_guest(self._step1_args(customer_name="Tenten", mobile_no="08987654321"))
        self.assertEqual(s1.get("status"), "CONFIRMATION_REQUIRED")
        self._add_msg("user", "Setuju")
        d1 = self._exec_guest({"confirmed": True, "confirmation_token": s1["confirmation_token"]})
        self.assertEqual(d1.get("status"), "PENDING_APPROVAL")
        d1_id = d1["draft_id"]

        # Cara 5C dengan revisi identitas + Langkah 2 hanya confirmed=True + token
        self._add_msg(
            "user",
            f"Ganti data jadi perorangan Tenten Wijaya, HP 082133334444, Jl. Sukaduku No 25 Solo, ganti draf {d1_id}, kirim besok",
        )
        rev_s1 = self._exec_guest(
            self._step1_args(
                customer_name="Tenten Wijaya",
                mobile_no="082133334444",
                replace_pending_order=True,
                replace_draft_id=d1_id,
            )
        )
        self.assertEqual(rev_s1.get("status"), "CONFIRMATION_REQUIRED")
        self.assertIn(d1_id, rev_s1.get("message") or "")

        self._add_msg("user", "Setuju")
        rev_d2 = self._exec_guest({"confirmed": True, "confirmation_token": rev_s1["confirmation_token"]})
        self.assertEqual(rev_d2.get("status"), "PENDING_APPROVAL")
        self.assertIn(d1_id, rev_d2.get("superseded_drafts") or [])
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d1_id, "status"), "REJECTED")

    # --- (f) Regresi non-tamu & Langkah 1 tetap wajib action_type, doctype, data ---

    def test_non_guest_and_step1_require_core_args_while_guest_schema_allows_minimal(self):
        # Skema tamu melonggarkan required action_type/doctype/data agar {confirmed: true} lolos schema tool_registry
        schemas = get_tools_schema_for_worker("sales", "customer-service", user="Guest")
        draft_tool = next(s["function"] for s in schemas if s["function"]["name"] == "erpnext_action_draft_create")
        req = set(draft_tool["parameters"].get("required") or [])
        self.assertEqual(req & {"action_type", "doctype", "data"}, set())

        # Langkah 1 tamu (confirmed=False) tanpa action_type/doctype/data -> VALIDATION_FAILED
        step1_missing = self._exec_guest({"confirmed": False})
        self.assertEqual(step1_missing.get("code"), "VALIDATION_FAILED")

        # Non-tamu (karyawan) tanpa action_type / doctype / data (meski confirmed=True) -> VALIDATION_FAILED
        for bad_args in (
            {"confirmed": True},
            {"doctype": "Quotation", "data": {}, "confirmed": True},
            {"action_type": "CREATE", "data": {}, "confirmed": True},
            {"action_type": "CREATE", "doctype": "Quotation", "confirmed": False},
        ):
            res = self._exec_staff(bad_args)
            self.assertEqual(res.get("code"), "VALIDATION_FAILED", f"Harusnya ditolak non-guest: {bad_args} -> {res}")
