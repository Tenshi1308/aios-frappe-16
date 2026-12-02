"""Tes pembuktian perbaikan Temuan 21-26 dan routing Jalur 2 (customer-service terpisah)."""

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
from aios_v1.lib.draft_manager import get_draft
from aios_v1.lib.erpnext_core_data import _GUEST_DRAFT_CREATE_DESCRIPTION
from aios_v1.lib.tool_registry import GUEST_ALLOWED_TOOLS, execute_tool, get_tools_schema_for_worker
from aios_v1.managers import get_manager
from aios_v1.managers.base_manager import BaseManager
from aios_v1.plugin_manager.registry import get_branch
from aios_v1.shared.aios_ethos import AIOS_ETHOS
from aios_v1.shared.guest_persona import GUEST_ACTIVE_DIRECTIVE, GUEST_CS_PERSONA

STAFF_EMAIL = "_test.t21.staff@example.com"
CHAT_ID = "880021001"


def _ensure_user(email: str, first_name: str, extra_roles: list[str] | None = None) -> str:
    roles = ["AIOS Client", *(extra_roles or [])]
    if frappe.db.exists("User", email):
        doc = frappe.get_doc("User", email)
        doc.enabled = 1
        doc.user_type = "Website User"
        doc.aios_status = "Active"
        doc.first_name = first_name
        doc.set("roles", [{"role": r} for r in roles])
        doc.flags.ignore_permissions = True
        doc.flags.ignore_password_policy = True
        doc.save(ignore_permissions=True)
    else:
        doc = frappe.get_doc(
            {
                "doctype": "User",
                "email": email,
                "first_name": first_name,
                "enabled": 1,
                "send_welcome_email": 0,
                "user_type": "Website User",
                "aios_status": "Active",
                "roles": [{"role": r} for r in roles],
            }
        )
        doc.insert(ignore_permissions=True)
    frappe.clear_cache(user=email)
    return email


class TestTemuan21To26Fixes(IntegrationTestCase):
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
        self.staff = _ensure_user(STAFF_EMAIL, "Tenshi", ["AIOS Channel Receiver", "AIOS Client Owner"])
        self.company = (
            frappe.db.get_single_value("AIOS Setting", "default_company")
            or frappe.db.get_single_value("Global Defaults", "default_company")
        )
        non_stock = frappe.get_all(
            "Item",
            filters={"disabled": 0, "is_sales_item": 1, "is_stock_item": 0},
            fields=["name"],
            limit=1,
        )
        if non_stock:
            self.item_code = non_stock[0].name
        else:
            code = "_TEST-T21-SVC"
            if not frappe.db.exists("Item", code):
                item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
                frappe.get_doc(
                    {
                        "doctype": "Item",
                        "item_code": code,
                        "item_name": "Monitor Uji T21",
                        "item_group": item_group,
                        "stock_uom": "Nos",
                        "is_stock_item": 0,
                        "is_sales_item": 1,
                        "standard_rate": 1000000,
                    }
                ).insert(ignore_permissions=True)
            self.item_code = code

        pl = frappe.get_all("Price List", filters={"selling": 1, "enabled": 1}, pluck="name", limit=1)
        self.price_list = pl[0] if pl else None
        if self.price_list and not frappe.db.exists(
            "Item Price",
            {"item_code": self.item_code, "price_list": self.price_list, "selling": 1},
        ):
            frappe.get_doc(
                {
                    "doctype": "Item Price",
                    "item_code": self.item_code,
                    "price_list": self.price_list,
                    "selling": 1,
                    "price_list_rate": 1000000,
                }
            ).insert(ignore_permissions=True)

        self.delivery_date = add_days(nowdate(), 2)
        dispatch.clear_guest_draft_limit(CHAT_ID)

    def _restore_and_rollback(self):
        dispatch.clear_guest_draft_limit(CHAT_ID)
        frappe.local.aios_hold_draft_creation = False
        frappe.local.aios_channel_thread = None
        frappe.db.commit = self._orig_commit
        frappe.db.rollback()
        frappe.set_user("Administrator")

    def _exec(self, tool_name: str, args: dict, context: dict) -> dict:
        raw = execute_tool(tool_name, json.dumps(args), context=context)
        return json.loads(raw) if isinstance(raw, str) else raw

    def _create_conversation(self, user: str) -> str:
        conv = frappe.get_doc(
            {
                "doctype": "AIOS Conversation",
                "user": user,
                "branch": "sales",
                "title": f"Test T21 {uuid.uuid4().hex[:8]}",
            }
        ).insert(ignore_permissions=True)
        return conv.name

    def _add_user_msg(self, conv_id: str, text: str, worker_key: str = "customer-service") -> None:
        frappe.get_doc(
            {
                "doctype": "AIOS Message",
                "conversation": str(conv_id),
                "role": "user",
                "worker_key": worker_key,
                "content": text,
            }
        ).insert(ignore_permissions=True)

    def _guest_quota(self) -> int:
        return dispatch._read_guest_draft_count(frappe.cache(), dispatch._guest_draft_day_key(CHAT_ID))

    def _call_guest_create(
        self,
        conv_id: str,
        qty: int = 1,
        replace_pending_order: bool = False,
        is_separate_order: bool = False,
        worker_key: str = "customer-service",
    ) -> dict:
        frappe.set_user("Guest")
        frappe.local.aios_channel_thread = {
            "external_thread_id": CHAT_ID,
            "channel": "telegram",
            "conversation": conv_id,
        }
        args = {
            "action_type": "CREATE",
            "doctype": "Sales Order",
            "data": {
                "customer": "Tenten",
                "delivery_date": self.delivery_date,
                "items": [{"item_code": self.item_code, "qty": qty}],
            },
            "customer_info": {
                "customer_type": "Individual",
                "customer_name": "Tenten",
                "mobile_no": "08987654321",
                "address": "Jl. Sukaduku No 25, Solo",
                "payment_method": "Cash",
            },
            "replace_pending_order": replace_pending_order,
            "is_separate_order": is_separate_order,
        }
        ctx = {"user_id": "Guest", "branch": "sales", "worker_key": worker_key, "is_guest": True}
        with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
            step1 = self._exec("erpnext_action_draft_create", args, context=ctx)
            if step1.get("status") != "CONFIRMATION_REQUIRED":
                return step1
            return self._exec(
                "erpnext_action_draft_create",
                {**args, "confirmed": True, "confirmation_token": step1["confirmation_token"]},
                context=ctx,
            )

    # --- TEMUAN 21: IDEMPOTENCY & PESANAN TERPISAH ---

    def test_setuju_after_draft_blocks_duplicate_and_preserves_quota(self):
        conv_id = self._create_conversation("Guest")
        self._add_user_msg(conv_id, "Gabung aja")
        first = self._call_guest_create(conv_id, qty=1)
        self.assertEqual(first.get("status"), "PENDING_APPROVAL")
        draft1_id = first["draft_id"]
        self.assertEqual(self._guest_quota(), 1)

        # Pelanggan hanya membalas "Setuju" tanpa minta revisi atau pesanan terpisah.
        self._add_user_msg(conv_id, "Setuju")
        for replace_flag in (False, True):
            dup = self._call_guest_create(
                conv_id,
                qty=1,
                replace_pending_order=replace_flag,
                is_separate_order=True,  # walau LLM salah menyetel flag, pesan user terakhir hanya "Setuju"
            )
            self.assertEqual(dup.get("status"), "ALREADY_PENDING")
            self.assertIs(dup.get("duplicate_prevented"), True)
            self.assertEqual(dup.get("draft_id"), draft1_id)
            self.assertEqual(self._guest_quota(), 1)
            self.assertEqual(frappe.db.get_value("Pending Action Draft", draft1_id, "status"), "PENDING_APPROVAL")

        # Bila isi pesanan benar-benar berubah (qty=2) + replace_pending_order=True -> tetap supersede & kuota +1.
        self._add_user_msg(conv_id, "sekalian tambahin 1 unit lagi")
        second = self._call_guest_create(conv_id, qty=2, replace_pending_order=True)
        self.assertEqual(second.get("status"), "PENDING_APPROVAL")
        self.assertIn(draft1_id, second.get("superseded_drafts") or [])
        self.assertEqual(frappe.db.get_value("Pending Action Draft", draft1_id, "status"), "REJECTED")
        self.assertEqual(self._guest_quota(), 2)

    def test_explicit_separate_order_allows_identical_payload_across_multi_turn(self):
        conv_id = self._create_conversation("Guest")
        self._add_user_msg(conv_id, "Pesan 1 unit dulu")
        d1 = self._call_guest_create(conv_id, qty=1)["draft_id"]
        self.assertEqual(self._guest_quota(), 1)

        # Alur 2 giliran: giliran N bilang "buat pesanan baru yang terpisah", giliran N+1 bilang "Setuju".
        self._add_user_msg(conv_id, "Buat pesanan baru yang terpisah aja untuk adikku")
        self._add_user_msg(conv_id, "Setuju")
        d2_res = self._call_guest_create(
            conv_id,
            qty=1,
            replace_pending_order=False,
            is_separate_order=True,
        )
        self.assertEqual(d2_res.get("status"), "PENDING_APPROVAL")
        d2 = d2_res["draft_id"]
        self.assertNotEqual(d1, d2)
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d1, "status"), "PENDING_APPROVAL")
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d2, "status"), "PENDING_APPROVAL")
        self.assertEqual(self._guest_quota(), 2)

    # --- TEMUAN 21 LANJUTAN: PESAN JUJUR SAAT GAGAL ---

    def test_guest_validation_error_hint_and_no_manual_promise_rules(self):
        self.assertIn("DILARANG KERAS mengatakan \"sistem mengalami kendala teknis\"", GUEST_CS_PERSONA)
        self.assertIn("memproses pesanan secara manual", GUEST_CS_PERSONA)
        self.assertIn("DILARANG mengatakan 'sistem mengalami kendala teknis'", GUEST_ACTIVE_DIRECTIVE)
        self.assertIn("menunggu persetujuan tim", GUEST_CS_PERSONA)

        frappe.set_user("Guest")
        frappe.local.aios_channel_thread = {"external_thread_id": CHAT_ID, "channel": "telegram"}
        err = self._exec(
            "erpnext_action_draft_create",
            {
                "action_type": "CREATE",
                "doctype": "Sales Order",
                "data": {
                    "customer": "Tenten",
                    "delivery_date": self.delivery_date,
                    "items": [{"item_code": "_TIDAK_ADA_ITEM_", "qty": 1}],
                },
                "customer_info": {
                    "customer_type": "Individual",
                    "customer_name": "Tenten",
                    "mobile_no": "08987654321",
                    "address": "Solo",
                    "payment_method": "Cash",
                },
            },
            context={"user_id": "Guest", "branch": "sales", "worker_key": "customer-service", "is_guest": True},
        )
        err_msg = err.get("error") or err.get("message") or ""
        self.assertIn("Draf BELUM dibuat", err_msg)
        self.assertIn("proses manual", err_msg)

    # --- TEMUAN 22: ANTI-BOCOR PARAMETER INTERNAL & KALIMAT BAKU ---

    def test_no_internal_param_string_leaked_in_guest_prompts_or_description(self):
        for text in (GUEST_CS_PERSONA, GUEST_ACTIVE_DIRECTIVE, _GUEST_DRAFT_CREATE_DESCRIPTION):
            self.assertNotIn("replace_pending_order=true", text)
            self.assertNotIn("replace_pending_order=false", text)
            self.assertNotIn("action_type='CREATE'", text)
        self.assertIn("Bisa. Karena pesanan sebelumnya sudah tercatat untuk ditinjau tim", GUEST_CS_PERSONA)
        self.assertIn("Produk apa yang ingin ditambahkan?", GUEST_CS_PERSONA)
        self.assertIn("DILARANG KERAS menyebut nama fungsi, nama parameter teknis", GUEST_CS_PERSONA)

    # --- TEMUAN 23 & 24: IDENTITAS OPERATOR & ANTI-BOCOR NAMA TOOL ---

    def test_manager_prompt_identity_behavior_and_anti_tool_leak(self):
        sales_mgr = get_manager("sales")
        prompt = sales_mgr.build_system_prompt(None, user=self.staff)
        self.assertIn("Pengguna sesi (lawan bicara Anda): Tenshi", prompt)
        self.assertIn(self.staff, prompt)
        self.assertIn("DILARANG menjawab 'tidak memiliki akses ke nama pribadi Anda'", prompt)
        self.assertIn("DILARANG mengarang gelar jabatan", prompt)
        self.assertIn("DILARANG menulis nama fungsi/tool internal", prompt)

        # Pastikan PROTOKOL AKSI DRAF & AIOS_ETHOS tidak menuliskan backtick nama tool siap salin ke staf.
        for leaked_backtick in ("`approve_draft`", "`reject_draft`", "`list_pending_drafts`", "`confirm_cash_payment`", "`confirmed=true`"):
            self.assertNotIn(leaked_backtick, prompt)
            self.assertNotIn(leaked_backtick, AIOS_ETHOS)

        # Pastikan pertanyaan identitas murni memakai fast-path server (0 panggilan LLM)
        # dan [DIREKTIF PERAN AKTIF] pada pertanyaan non-identitas tidak memuat frasa pemancing kutipan balik.
        conv_id = self._create_conversation(self.staff)
        captured_messages = []

        def fake_chat_stream(messages, tools=None, **kwargs):
            captured_messages.append(messages)
            yield "Ringkasan operasional siap."

        frappe.set_user(self.staff)
        with (
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_chat_stream),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
        ):
            list(sales_mgr.handle_stream("Aku siapa?", conversation_id=conv_id, user=self.staff))
            self.assertEqual(len(captured_messages), 0)
            list(sales_mgr.handle_stream("Cek ringkasan penjualan", conversation_id=conv_id, user=self.staff))

        directive_msgs = [m["content"] for m in captured_messages[0] if m["role"] == "system" and "[DIREKTIF PERAN AKTIF]" in m["content"]]
        self.assertEqual(len(directive_msgs), 1)
        self.assertNotIn("jangan pernah mengaku tidak memiliki akses ke nama pribadi", directive_msgs[0])

    # --- TEMUAN 25 & 26: ROSTER RESMI, ANTI-SIMULASI, & KETEGUHAN FAKTUAL ---

    def test_manager_prompt_injects_official_sales_roster_and_anti_simulation(self):
        sales_mgr = get_manager("sales")
        prompt = sales_mgr.build_system_prompt(None, user=self.staff)
        self.assertIn("DAFTAR SUB-AGENT / WORKER RESMI CABANG INI:", prompt)
        for key in ("customer-service", "marketing-specialist", "sales-data-analyst", "sales-representative"):
            self.assertIn(f"(kunci: {key})", prompt)
        self.assertIn("DILARANG KERAS mensimulasikan, menulis dialog fiktif", prompt)
        self.assertIn("Keteguhan faktual", prompt)

        # Pastikan DELEGATION_INVALID tetap menolak worker_key salah dan mengembalikan daftar valid.
        conv_id = self._create_conversation(self.staff)
        round_counter = {"n": 0}
        tool_results_seen = []

        def fake_stream_invalid_worker(messages, tools=None, tool_calls=None, **kwargs):
            round_counter["n"] += 1
            if round_counter["n"] == 1 and tool_calls is not None:
                tool_calls.append({
                    "id": "call_1",
                    "function": {
                        "name": "orchestrator_delegate_to_subagent",
                        "arguments": json.dumps({"branch": "sales", "worker_key": "sales-analyst", "task_instruction": "cek"}),
                    },
                })
                return
            tool_results_seen.extend([m for m in messages if m.get("role") == "tool"])
            yield "Maaf, worker yang tersedia adalah sales-representative, customer-service, sales-data-analyst, marketing-specialist."

        frappe.set_user(self.staff)
        with (
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_stream_invalid_worker),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
        ):
            list(sales_mgr.handle_stream("Panggil Sales Analyst", conversation_id=conv_id, user=self.staff))

        self.assertTrue(any("DELEGATION_INVALID" in str(m.get("content") or "") for m in tool_results_seen))

    # --- JALUR 2: ROUTING TAMU TELEGRAM KE CUSTOMER-SERVICE ---

    def test_jalur2_guest_telegram_routes_to_customer_service_with_guest_guardrails(self):
        conv_id = self._create_conversation("Guest")
        sales_mgr = BaseManager(get_branch("sales"))
        captured_tools = []
        captured_prompts = []

        def fake_chat_stream(messages, tools=None, **kwargs):
            captured_prompts.append(messages[0]["content"])
            captured_tools.append([t["function"]["name"] for t in (tools or [])])
            yield "Halo, saya Asisten Layanan Pelanggan."

        with (
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_chat_stream),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
        ):
            reply = dispatch._collect_reply(sales_mgr, conv_id, "Guest", "Haloo", worker_key="customer-service")

        self.assertIn("Asisten Layanan Pelanggan", reply)
        self.assertIn("Asisten Layanan Pelanggan resmi perusahaan kami.", captured_prompts[0])
        self.assertEqual(set(captured_tools[0]), set(GUEST_ALLOWED_TOOLS) & set(captured_tools[0]))
        self.assertNotIn("orchestrator_delegate_to_subagent", captured_tools[0])

        saved_roles = frappe.get_all(
            "AIOS Message",
            filters={"conversation": str(conv_id)},
            fields=["role", "worker_key"],
            order_by="creation asc, name asc",
        )
        self.assertTrue(saved_roles)
        self.assertTrue(all(r["worker_key"] == "customer-service" for r in saved_roles))

        # Verifikasi process_update routing: Guest -> customer-service, non-Guest -> None (default manager).
        with (
            patch("aios_v1.lib.connector.dispatch._resolve_effective_thread_user", return_value="Guest"),
            patch("aios_v1.lib.connector.dispatch.get_or_create_thread", return_value={"name": "THR-TEST", "conversation": conv_id, "external_thread_id": CHAT_ID}),
            patch("aios_v1.managers.base_manager.BaseManager.handle_stream", return_value=iter([])) as mock_stream_guest,
            patch("aios_v1.lib.connector.dispatch.telegram_client.send_chat_action"),
            patch("aios_v1.lib.connector.dispatch.telegram_client.send_message"),
            patch("aios_v1.lib.connector.dispatch._raise_flags", return_value=[]),
            patch("aios_v1.lib.connector.dispatch.rules.evaluate", return_value=[]),
            patch("aios_v1.lib.connector.dispatch.rules.load_config", return_value={}),
            patch("aios_v1.lib.connector.dispatch.frappe.db.set_value"),
        ):
            dispatch.process_update({"update_id": 1, "message": {"chat": {"id": CHAT_ID}, "from": {"id": 1}, "text": "Hai"}})
            self.assertEqual(mock_stream_guest.call_args.kwargs.get("worker_key"), "customer-service")

        with (
            patch("aios_v1.lib.connector.dispatch._resolve_effective_thread_user", return_value=self.staff),
            patch("aios_v1.lib.connector.dispatch.get_or_create_thread", return_value={"name": "THR-TEST", "conversation": conv_id, "external_thread_id": CHAT_ID}),
            patch("aios_v1.managers.base_manager.BaseManager.handle_stream", return_value=iter([])) as mock_stream_staff,
            patch("aios_v1.lib.connector.dispatch.telegram_client.send_chat_action"),
            patch("aios_v1.lib.connector.dispatch.telegram_client.send_message"),
            patch("aios_v1.lib.connector.dispatch._raise_flags", return_value=[]),
            patch("aios_v1.lib.connector.dispatch.rules.evaluate", return_value=[]),
            patch("aios_v1.lib.connector.dispatch.rules.load_config", return_value={}),
            patch("aios_v1.lib.connector.dispatch.frappe.db.set_value"),
        ):
            dispatch.process_update({"update_id": 2, "message": {"chat": {"id": CHAT_ID}, "from": {"id": 1}, "text": "Cek draf"}})
            self.assertIsNone(mock_stream_staff.call_args.kwargs.get("worker_key"))

    # --- TUGAS 9: PEMETAAN NAMA TAMPIL CREATED_BY_AGENT ---

    def test_created_by_agent_label_mapped_on_read_while_db_keeps_raw_key(self):
        conv_id = self._create_conversation("Guest")
        cs_draft = self._call_guest_create(conv_id, qty=1, worker_key="customer-service")["draft_id"]

        # Draf lama / draf manager tetap punya created_by_agent="manager" di DB.
        self._add_user_msg(conv_id, "Buat pesanan terpisah", worker_key="manager")
        mgr_draft = self._call_guest_create(
            conv_id,
            qty=1,
            is_separate_order=True,
            worker_key="manager",
        )["draft_id"]

        self.assertEqual(frappe.db.get_value("Pending Action Draft", cs_draft, "created_by_agent"), "customer-service")
        self.assertEqual(frappe.db.get_value("Pending Action Draft", mgr_draft, "created_by_agent"), "manager")

        frappe.set_user(self.staff)
        listed = self._exec(
            "list_pending_drafts",
            {"limit": 20},
            context={"user_id": self.staff, "branch": "sales", "worker_key": "manager"},
        )
        by_id = {d["draft_id"]: d for d in listed["drafts"]}
        self.assertEqual(by_id[cs_draft]["created_by_agent"], "customer-service")
        self.assertEqual(by_id[cs_draft]["created_by_agent_label"], "Asisten Layanan Pelanggan")
        self.assertEqual(by_id[mgr_draft]["created_by_agent"], "manager")
        self.assertEqual(by_id[mgr_draft]["created_by_agent_label"], "Manajer AI Sales")

        g_cs = get_draft(cs_draft)
        g_mgr = get_draft(mgr_draft)
        self.assertEqual(g_cs["created_by_agent_label"], "Asisten Layanan Pelanggan")
        self.assertEqual(g_mgr["created_by_agent_label"], "Manajer AI Sales")
