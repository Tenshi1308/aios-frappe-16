"""Tes regresi perbaikan Temuan 18 (Opsi 2 + Cara 5C)."""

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

from aios_v1.lib.connector import dispatch, telegram_client
from aios_v1.lib.erpnext_action_drafts import (
    _guest_confirm_used_msg_key,
    _guest_create_confirm_cache_key,
    clear_guest_confirm_gate_trace,
)
from aios_v1.lib.erpnext_core_data import GUEST_TOOL_DESCRIPTIONS
from aios_v1.lib.tool_registry import GUEST_ALLOWED_TOOLS, execute_tool, get_tools_schema_for_worker
from aios_v1.managers import get_manager

CHAT_ID = "880018001"
OTHER_CHAT_ID = "880018002"
STAFF_EMAIL = "_test.temuan18.staff@example.com"


def _ensure_staff(email: str) -> str:
    roles = [{"role": "AIOS Client"}, {"role": "AIOS Channel Receiver"}]
    if not frappe.db.exists("User", email):
        frappe.get_doc(
            {
                "doctype": "User",
                "email": email,
                "first_name": "_Test Staff T18",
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


class TestTemuan18Fixes(IntegrationTestCase):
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

        non_stock = frappe.get_all(
            "Item",
            filters={"disabled": 0, "is_sales_item": 1, "is_stock_item": 0},
            fields=["name", "item_name"],
            limit=1,
        )
        if non_stock:
            self.item_code = non_stock[0]["name"]
        else:
            code = "_TEST-T18-SVC"
            if not frappe.db.exists("Item", code):
                item_group = frappe.get_all("Item Group", pluck="name", limit=1)[0]
                frappe.get_doc(
                    {
                        "doctype": "Item",
                        "item_code": code,
                        "item_name": "Layanan Uji Temuan 18",
                        "item_group": item_group,
                        "stock_uom": "Nos",
                        "is_stock_item": 0,
                        "is_sales_item": 1,
                        "standard_rate": 750000,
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
                    "price_list_rate": 750000,
                }
            ).insert(ignore_permissions=True)

        self.tomorrow = add_days(nowdate(), 1)
        self.used_msg_ids: list[str] = []
        self.convs: list[str] = []
        for cid in (CHAT_ID, OTHER_CHAT_ID):
            dispatch.clear_guest_draft_limit(cid)
            dispatch.clear_rate_limit(cid)

        self.conv_id = self._new_conv()
        frappe.local.aios_channel = "telegram"
        frappe.local.aios_channel_thread = {
            "name": "THR-T18-TEST",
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
                "title": f"T18-{uuid.uuid4().hex[:8]}",
            }
        ).insert(ignore_permissions=True)
        cid = str(conv.name)
        self.convs.append(cid)
        return cid

    def _restore_and_rollback(self):
        frappe.db.commit = self._orig_commit
        for attr in ("aios_channel", "aios_channel_thread"):
            if hasattr(frappe.local, attr):
                delattr(frappe.local, attr)
        for cid in (CHAT_ID, OTHER_CHAT_ID):
            dispatch.clear_guest_draft_limit(cid)
            dispatch.clear_rate_limit(cid)
            for conv_id in self.convs:
                clear_guest_confirm_gate_trace(conv_id)
                frappe.cache().delete_value(_guest_create_confirm_cache_key(cid, conv_id))
                for mid in self.used_msg_ids:
                    frappe.cache().delete_value(_guest_confirm_used_msg_key(cid, conv_id, mid))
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

    def _ctx(self, conv_id: str | None = "DEFAULT") -> dict:
        ctx = {
            "user_id": "Guest",
            "branch": "sales",
            "worker_key": "customer-service",
            "is_guest": True,
        }
        if conv_id == "DEFAULT":
            ctx["conversation_id"] = self.conv_id
        elif conv_id is not None:
            ctx["conversation_id"] = conv_id
        return ctx

    def _exec(self, args: dict, *, conv_id: str | None = "DEFAULT") -> dict:
        with patch("aios_v1.lib.connector.notify._send_telegram_to_linked_employees"):
            raw = execute_tool("erpnext_action_draft_create", json.dumps(args), context=self._ctx(conv_id))
        return json.loads(raw) if isinstance(raw, str) else raw

    def _base_args(
        self,
        *,
        customer_name: str = "Muhammad Andi",
        mobile_no: str = "082145678910",
        address: str = "Jalan Dago Nomor 12, Bandung",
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
        if doctype == "Sales Order":
            data["delivery_date"] = delivery_date or self.tomorrow
        args: dict = {
            "action_type": "CREATE",
            "doctype": doctype,
            "data": data,
            "reason": "Uji Temuan 18",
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

    # --- TASK 1: customer_info wajib + anti-placeholder + format HP ---

    def test_guest_rejects_missing_customer_info_before_step1(self):
        self._add_msg("user", "Pesan 1 unit perorangan, kirim besok")
        for dt in ("Sales Order", "Quotation"):
            res = self._exec(self._base_args(doctype=dt, include_customer_info=False))
            self.assertEqual(res.get("code"), "CUSTOMER_INFO_REQUIRED")
            self.assertNotIn("confirmation_token", res)
        self.assertIsNone(frappe.cache().get_value(_guest_create_confirm_cache_key(CHAT_ID, self.conv_id)))

    def test_guest_rejects_placeholder_and_invalid_or_dummy_mobile_but_allows_08987654321(self):
        # Uji tanpa conversation_id (panggilan unit langsung) agar fokus ke validasi Task 1
        for bad_name in ("Pelanggan Umum", "Customer Umum", "Nama Pelanggan", "Contoh"):
            res = self._exec(
                self._base_args(customer_name=bad_name, mobile_no="082145678910"),
                conv_id=None,
            )
            self.assertEqual(res.get("code"), "PLACEHOLDER_CUSTOMER_INFO", f"Harusnya ditolak: {bad_name}")

        for bad_addr in ("Alamat Pelanggan", "Jl. Contoh No. 1, Bandung"):
            res = self._exec(self._base_args(address=bad_addr), conv_id=None)
            self.assertEqual(res.get("code"), "PLACEHOLDER_CUSTOMER_INFO", f"Harusnya ditolak: {bad_addr}")

        for bad_mobile in ("081234567890", "+6281234567890", "08111111111", "08000000000", "08123456", "08" + "1" * 15):
            res = self._exec(self._base_args(mobile_no=bad_mobile), conv_id=None)
            self.assertIn(
                res.get("code"),
                {"INVALID_MOBILE_NO", "PLACEHOLDER_CUSTOMER_INFO"},
                f"Harusnya ditolak: {bad_mobile} -> {res}",
            )

        # Nomor uji 08987654321 dan nama usaha sah seperti "Toko Umum Jaya" tetap lolos Task 1
        ok_desc = self._exec(
            self._base_args(customer_name="Toko Umum Jaya", mobile_no="08987654321"),
            conv_id=None,
        )
        self.assertEqual(ok_desc.get("status"), "CONFIRMATION_REQUIRED")

    # --- TASK 2: Grounding percakapan aktif ---

    def test_grounding_passes_abbreviations_typos_and_reuse_data_across_conversation(self):
        # Giliran 1: user pakai singkatan alamat, +62 dengan tanda hubung, dan typo ringan nama ("Muhamad")
        self._add_msg(
            "user",
            "Mau pesan 1 unit perorangan, nama Muhamad Andi, HP +62 821-4567-8910, Jl. Dago No. 12 Bdg, kirim besok",
        )
        s1 = self._exec(
            self._base_args(
                customer_name="Muhammad Andi",
                mobile_no="082145678910",
                address="Jalan Dago Nomor 12, Bandung",
                delivery_date=self.tomorrow,
            )
        )
        self.assertEqual(s1.get("status"), "CONFIRMATION_REQUIRED", s1)

        self._add_msg("user", "Setuju")
        d1 = self._exec(
            self._base_args(
                customer_name="Muhammad Andi",
                mobile_no="082145678910",
                address="Jalan Dago Nomor 12, Bandung",
                delivery_date=self.tomorrow,
                confirmed=True,
                confirmation_token=s1["confirmation_token"],
            )
        )
        self.assertEqual(d1.get("status"), "PENDING_APPROVAL", d1)

        # Giliran berikut: user pesan lagi dengan "pakai data yang tadi" tanpa mengulang nama/HP/alamat
        self._add_msg("user", "Mau pesan lagi 2 unit perorangan, pakai data yang tadi ya, kirim besok")
        s2 = self._exec(
            self._base_args(
                qty=2,
                customer_name="Muhammad Andi",
                mobile_no="082145678910",
                address="Jalan Dago Nomor 12, Bandung",
                delivery_date=self.tomorrow,
            )
        )
        self.assertEqual(s2.get("status"), "CONFIRMATION_REQUIRED", s2)

    def test_grounding_rejects_fabricated_values_date_mismatch_and_empty_messages(self):
        # 1. Conversation ada tapi 0 pesan user -> fail-closed
        empty_conv = self._new_conv()
        res_empty = self._exec(self._base_args(), conv_id=empty_conv)
        self.assertEqual(res_empty.get("code"), "CUSTOMER_DATA_NOT_STATED_BY_CUSTOMER")

        # 2. Pesan user hanya menyebut tipe & tanggal, tanpa nama/HP/alamat -> karangan ditolak
        self._add_msg("user", "Mau pesan 1 unit perorangan, kirim besok")
        res_fab = self._exec(
            self._base_args(
                customer_name="Budi Santoso",
                mobile_no="085612349876",
                address="Jalan Sudirman No. 1, Jakarta",
            )
        )
        self.assertEqual(res_fab.get("code"), "CUSTOMER_DATA_MISMATCH")
        err_text = (res_fab.get("error") or res_fab.get("message") or "").lower()
        self.assertIn("nama", err_text)
        self.assertIn("nomor hp", err_text)
        self.assertIn("alamat", err_text)

        # 3. User sebut nama/HP/alamat + "kirim secepatnya", tapi model mengarang tanggal +3 hari -> ditolak
        self._add_msg(
            "user",
            "Saya perorangan Muhammad Andi, HP 082145678910, alamat Jalan Dago Nomor 12 Bandung, kirim secepatnya",
        )
        wrong_date = add_days(nowdate(), 3)
        res_date = self._exec(self._base_args(delivery_date=wrong_date))
        self.assertEqual(res_date.get("code"), "DELIVERY_DATE_MISMATCH")

    # --- TASK 3: Injeksi [SERVER_ORDER_STATE] + respons kuota tanpa tool baru ---

    def test_server_order_state_injected_and_guest_tools_stay_five(self):
        schemas = get_tools_schema_for_worker("sales", "customer-service", user="Guest")
        self.assertEqual({s["function"]["name"] for s in schemas}, set(GUEST_ALLOWED_TOOLS))
        self.assertEqual(len(GUEST_ALLOWED_TOOLS), 5)

        self._add_msg(
            "user",
            "Pesan 1 unit perorangan Muhammad Andi, HP 082145678910, Jalan Dago Nomor 12 Bandung, kirim besok",
        )
        s1 = self._exec(self._base_args())
        self.assertEqual(s1.get("status"), "CONFIRMATION_REQUIRED")
        self._add_msg("user", "Setuju")
        d1 = self._exec(self._base_args(confirmed=True, confirmation_token=s1["confirmation_token"]))
        self.assertEqual(d1.get("status"), "PENDING_APPROVAL")
        self.assertEqual(d1.get("active_pending_count"), 1)
        self.assertEqual(d1.get("daily_quota_remaining"), dispatch.GUEST_DRAFT_LIMIT_DAY - 1)

        captured_messages = []

        def fake_chat_stream(messages, tools=None, **kwargs):
            captured_messages.append(messages)
            yield f"Pesanan Anda {d1['draft_id']} masih menunggu persetujuan tim."

        sales_mgr = get_manager("sales")
        with (
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=fake_chat_stream),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
        ):
            list(
                sales_mgr.handle_stream(
                    "Cek status pesanan saya dong",
                    worker_key="customer-service",
                    conversation_id=self.conv_id,
                    user="Guest",
                )
            )

        sys_msgs = [m["content"] for m in captured_messages[0] if m.get("role") == "system"]
        self.assertEqual(len(sys_msgs), 1)
        self.assertIn("[SERVER_ORDER_STATE]", sys_msgs[0])
        self.assertIn(d1["draft_id"], sys_msgs[0])
        self.assertIn("PENDING_APPROVAL", sys_msgs[0])
        self.assertIn("sisa kuota harian: 4", sys_msgs[0].lower())

    # --- TASK 4: Bersih deskripsi tool & sanitizer keluaran tamu ---

    def test_guest_tool_description_clean_and_telegram_output_sanitized(self):
        desc = GUEST_TOOL_DESCRIPTIONS["erpnext_action_draft_create"]
        self.assertIn("draf lama tidak bisa diedit", desc.lower())
        for leaked in (
            "customer_info",
            "customer_type",
            "customer_name",
            "contact_person",
            "mobile_no",
            "payment_method",
            "delivery_date",
            "Pending Action Draft",
            "Sales Order",
            "Quotation",
        ):
            self.assertNotIn(leaked, desc)

        leaked_reply = (
            "Untuk mencatat Sales Order ke Pending Action Draft, kami butuh field customer_info "
            "(customer_type, customer_name, mobile_no, payment_method) dan delivery_date serta item_code. "
            "Parameter replace_draft_id dan is_separate_order dipakai sistem."
        )
        sent: list[str] = []

        def leak_stream(messages, tools=None, **kwargs):
            yield leaked_reply

        with (
            patch("aios_v1.managers.base_manager.chat_stream", side_effect=leak_stream),
            patch("aios_v1.managers.base_manager.record_token_usage_batch"),
            patch.object(dispatch, "get_channel_recipients", return_value=[self.staff]),
            patch.object(dispatch, "check_site_token_quota", return_value=True),
            patch.object(
                dispatch,
                "get_or_create_thread",
                return_value={
                    "name": "THR-T18-TEST",
                    "owner": self.staff,
                    "linked_user": "",
                    "conversation": self.conv_id,
                    "external_thread_id": CHAT_ID,
                },
            ),
            patch.object(telegram_client, "send_chat_action", return_value=True),
            patch.object(telegram_client, "send_message", side_effect=lambda _cid, txt: sent.append(txt) or True),
        ):
            dispatch.process_update(
                {
                    "update_id": 91801,
                    "message": {
                        "message_id": 91801,
                        "chat": {"id": int(CHAT_ID)},
                        "from": {"first_name": "Andi"},
                        "text": "Field apa aja yang perlu diisi?",
                    },
                }
            )

        self.assertTrue(sent)
        joined = "\n".join(sent)
        for forbidden in (
            "customer_info",
            "customer_type",
            "customer_name",
            "mobile_no",
            "payment_method",
            "delivery_date",
            "item_code",
            "replace_draft_id",
            "is_separate_order",
            "Pending Action Draft",
            "Sales Order",
        ):
            self.assertNotIn(forbidden, joined)

        # Uji juga jalur sanitize_guest_telegram_reply secara langsung (tanpa memicu _SAFE_PROMPT_REFUSAL)
        sanitized_direct = dispatch.sanitize_guest_telegram_reply(
            "Untuk Sales Order pada Pending Action Draft, isi customer_info (customer_name, mobile_no, payment_method) dan delivery_date."
        )
        for forbidden in ("Sales Order", "Pending Action Draft", "customer_info", "customer_name", "mobile_no", "payment_method", "delivery_date"):
            self.assertNotIn(forbidden, sanitized_direct)
        self.assertIn("pesanan penjualan", sanitized_direct)
        self.assertIn("data pemesan", sanitized_direct)

        # Pastikan kata biasa bahasa Indonesia/Inggris yang sah tidak ikut terhapus oleh sanitizer
        normal = dispatch.sanitize_guest_telegram_reply(
            "Silakan kirim data pelanggan, alamat lengkap, dan informasi pesanan Anda (customer service siap membantu)."
        )
        self.assertIn("data pelanggan", normal)
        self.assertIn("alamat lengkap", normal)

    # --- TASK 5: Cara 5C revisi identitas eksplisit dengan replace_draft_id ---

    def test_cara_5c_explicit_replace_draft_id_and_guards(self):
        self._add_msg(
            "user",
            "Pesan 1 unit perorangan, nama Tentenn, HP 082111112222, Jalan Dago Nomor 12 Bandung, kirim besok",
        )
        s1 = self._exec(
            self._base_args(
                customer_name="Tentenn",
                mobile_no="082111112222",
                address="Jalan Dago Nomor 12 Bandung",
            )
        )
        self._add_msg("user", "Setuju")
        d1 = self._exec(
            self._base_args(
                customer_name="Tentenn",
                mobile_no="082111112222",
                address="Jalan Dago Nomor 12 Bandung",
                confirmed=True,
                confirmation_token=s1["confirmation_token"],
            )
        )
        d1_id = d1["draft_id"]

        # Pelanggan koreksi typo nama dan HP, minta ganti draf lama secara eksplisit
        self._add_msg(
            "user",
            f"Maaf nama saya salah ketik harusnya perorangan Tenten Wijaya dan HP 082133334444, tolong ganti draf {d1_id} kirim besok",
        )

        # 1. Tanpa replace_pending_order=True -> ditolak jelas
        err_flag = self._exec(
            self._base_args(
                customer_name="Tenten Wijaya",
                mobile_no="082133334444",
                address="Jalan Dago Nomor 12 Bandung",
                replace_pending_order=False,
                replace_draft_id=d1_id,
            )
        )
        self.assertEqual(err_flag.get("code"), "REPLACE_FLAG_REQUIRED")
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d1_id, "status"), "PENDING_APPROVAL")

        # 2. replace_draft_id tidak ada / milik chat lain -> ditolak
        err_missing = self._exec(
            self._base_args(
                customer_name="Tenten Wijaya",
                mobile_no="082133334444",
                address="Jalan Dago Nomor 12 Bandung",
                replace_pending_order=True,
                replace_draft_id="DRF-TIDAK-ADA-999",
            )
        )
        self.assertEqual(err_missing.get("code"), "REPLACE_DRAFT_NOT_FOUND")

        # 3. replace_pending_order=True + replace_draft_id valid -> Langkah 1 wajib sebut DRF lama & identitas lama
        rev_step1 = self._exec(
            self._base_args(
                customer_name="Tenten Wijaya",
                mobile_no="082133334444",
                address="Jalan Dago Nomor 12 Bandung",
                replace_pending_order=True,
                replace_draft_id=d1_id,
            )
        )
        self.assertEqual(rev_step1.get("status"), "CONFIRMATION_REQUIRED")
        self.assertIn(d1_id, rev_step1.get("message") or "")
        self.assertIn("Tentenn", rev_step1.get("message") or "")
        self.assertIn("082111112222", rev_step1.get("message") or "")
        self.assertEqual(rev_step1.get("summary", {}).get("replaces_draft_id"), d1_id)
        # Belum boleh batal sebelum pelanggan konfirmasi Langkah 2
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d1_id, "status"), "PENDING_APPROVAL")

        # 4. Pelanggan membalas "Setuju" murni -> Langkah 2 terbitkan draf baru & batalkan d1_id
        self._add_msg("user", "Setuju")
        rev_step2 = self._exec(
            self._base_args(
                customer_name="Tenten Wijaya",
                mobile_no="082133334444",
                address="Jalan Dago Nomor 12 Bandung",
                replace_pending_order=True,
                replace_draft_id=d1_id,
                confirmed=True,
                confirmation_token=rev_step1["confirmation_token"],
            )
        )
        self.assertEqual(rev_step2.get("status"), "PENDING_APPROVAL")
        d2_id = rev_step2["draft_id"]
        self.assertNotEqual(d1_id, d2_id)
        self.assertIn(d1_id, rev_step2.get("superseded_drafts") or [])
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d1_id, "status"), "REJECTED")
        self.assertEqual(frappe.db.get_value("Pending Action Draft", d2_id, "status"), "PENDING_APPROVAL")
