"""Guest-specific draft validation, scoping, confirmation, and supersede helpers."""

from __future__ import annotations

import json
import re

import frappe
from frappe.utils import get_datetime, now_datetime

from aios_v1.lib.draft_manager import (
    _AFFIRM_WORDS_RE,
    _DECLINE_WORDS_APPROVE_EXTRA_RE,
    _DECLINE_WORDS_COMMON_RE,
    _QUESTION_PREFIX_RE,
)
from aios_v1.lib.error_utils import log_exception, safe_error

_GUEST_PLACEHOLDER_PHRASES = (
    "pelanggan umum",
    "alamat pelanggan",
    "customer umum",
    "nama pelanggan",
)
_GUEST_PLACEHOLDER_EXACT = frozenset(
    {
        *_GUEST_PLACEHOLDER_PHRASES,
        "contoh",
        "nama lengkap",
        "alamat lengkap",
    }
)
_GUEST_DUMMY_MOBILE_CANONICAL = frozenset({"081234567890"})

_GUEST_CREATE_AFFIRM_PHRASES_RE = re.compile(r"\b(?:go ahead)\b")
_PURE_CONFIRM_POLITE_PHRASES_RE = re.compile(r"\b(?:terima\s+kasih|thank\s+you)\b")
_PURE_CONFIRM_POLITE_WORD_RE = re.compile(
    r"^(?:kak|kakak|mas|mbak|mba|pak|bu|min|admin|bos|bro|sis|dong|deh|nih|"
    r"yaa+|makasih|thanks|thx|tolong|mohon|please|pls|sudah|udah|pas)$"
)
_PURE_CONFIRM_PUNCT_RE = re.compile(r"[.,!;:\-/\"'()👍👌🙏✅😊😁🤝✨]+")


def _normalize_alpha_text(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", str(value or "").lower())
    return " ".join(cleaned.split())


def _is_placeholder_text(value: str) -> bool:
    norm = _normalize_alpha_text(value)
    if not norm:
        return True
    if norm in _GUEST_PLACEHOLDER_EXACT:
        return True
    if any(phrase in norm for phrase in _GUEST_PLACEHOLDER_PHRASES):
        return True
    return bool(re.search(r"\bcontoh\b", norm))


def _canonical_id_mobile(raw_mobile: str) -> str:
    digits = re.sub(r"\D+", "", str(raw_mobile or ""))
    if not digits:
        return ""
    if digits.startswith("62") and len(digits) >= 10:
        return "0" + digits[2:]
    if digits.startswith("8") and len(digits) >= 9:
        return "0" + digits
    return digits


def _validate_guest_customer_info_values(customer_info: dict) -> dict | None:
    """Tolak frasa placeholder eksplisit dan format/dummy nomor HP tanpa deret berurutan."""
    for label, field_key in (
        ("nama pelanggan", "customer_name"),
        ("nama kontak", "contact_person"),
        ("alamat pengiriman", "address"),
    ):
        val = str(customer_info.get(field_key) or "").strip()
        if val and _is_placeholder_text(val):
            return safe_error(
                f"STATUS: BELUM TERCATAT (BELUM ADA NOMOR DRAF). Nilai {label} tidak valid atau masih berupa contoh/placeholder. "
                f"Tanyakan {label} yang sebenarnya kepada pelanggan.",
                "PLACEHOLDER_CUSTOMER_INFO",
            )

    raw_mobile = str(customer_info.get("mobile_no") or "").strip()
    digits = re.sub(r"\D+", "", raw_mobile)
    if not (9 <= len(digits) <= 15):
        return safe_error(
            "STATUS: BELUM TERCATAT (BELUM ADA NOMOR DRAF). Nomor HP pelanggan harus terdiri dari 9 hingga 15 digit angka yang valid. "
            "Minta pelanggan menyebutkan ulang nomor HP yang benar.",
            "INVALID_MOBILE_NO",
        )

    canonical = _canonical_id_mobile(raw_mobile)
    if len(set(digits)) == 1 or (
        canonical.startswith("08") and len(canonical) > 2 and len(set(canonical[2:])) == 1
    ) or (
        canonical.startswith("0") and len(canonical) > 1 and len(set(canonical[1:])) == 1
    ):
        return safe_error(
            "STATUS: BELUM TERCATAT (BELUM ADA NOMOR DRAF). Nomor HP tidak valid karena seluruh digit sama. "
            "Minta pelanggan menyebutkan nomor HP aktif yang benar.",
            "INVALID_MOBILE_NO",
        )

    if canonical in _GUEST_DUMMY_MOBILE_CANONICAL:
        return safe_error(
            "STATUS: BELUM TERCATAT (BELUM ADA NOMOR DRAF). Nomor HP masih berupa nomor contoh/placeholder. "
            "Minta pelanggan menyebutkan nomor HP aktif yang sebenarnya.",
            "PLACEHOLDER_CUSTOMER_INFO",
        )
    return None


def _resolve_conv_creation_dt(conversation_id: str | None):
    if not conversation_id or not frappe.db.exists("AIOS Conversation", str(conversation_id)):
        return None
    val = frappe.db.get_value("AIOS Conversation", str(conversation_id), "creation")
    return get_datetime(val) if val else None


def _draft_belongs_to_guest_scope(
    *,
    doc_creation,
    parsed_payload: dict,
    guest_chat_id: str,
    conversation_id: str | None,
    conv_creation_dt=None,
) -> bool:
    if not isinstance(parsed_payload, dict) or not parsed_payload.get("created_by_guest"):
        return False
    chat_str = str(guest_chat_id or "").strip()
    payload_chat = str(parsed_payload.get("source_telegram_chat_id") or "").strip()
    if chat_str and payload_chat != chat_str:
        return False
    if not chat_str and payload_chat:
        return False
    if conversation_id:
        payload_conv = str(parsed_payload.get("source_conversation_id") or "").strip()
        if payload_conv:
            return payload_conv == str(conversation_id)
        if conv_creation_dt and doc_creation:
            return get_datetime(doc_creation) >= conv_creation_dt
    return True


def _resolve_guest_chat_id_for_context(conversation_id: str | None, guest_chat_id: str | None = None) -> str:
    chat_str = str(guest_chat_id or "").strip()
    if chat_str:
        return chat_str
    channel_thread = getattr(frappe.local, "aios_channel_thread", None)
    if channel_thread:
        raw_cid = (
            getattr(channel_thread, "external_thread_id", None)
            or (channel_thread.get("external_thread_id") if isinstance(channel_thread, dict) else None)
        )
        if raw_cid:
            return str(raw_cid).strip()
    if conversation_id and frappe.db.exists("DocType", "AIOS Channel Thread"):
        found = frappe.db.get_value(
            "AIOS Channel Thread",
            {"channel": "telegram", "conversation": str(conversation_id)},
            "external_thread_id",
        )
        if found:
            return str(found).strip()
    return ""


def _supersede_specific_guest_draft(
    *,
    target_draft_id: str,
    new_draft_name: str,
    guest_chat_id: str,
    conversation_id: str | None,
    target_doctype: str,
) -> list[str]:
    """Cara 5C: batalkan tepat 1 draf target setelah konfirmasi baru terbit."""
    clean_id = str(target_draft_id or "").strip()
    if not clean_id or clean_id == new_draft_name or not frappe.db.exists("Pending Action Draft", clean_id):
        return []
    doc = frappe.get_doc("Pending Action Draft", clean_id)
    if doc.status != "PENDING_APPROVAL":
        return []
    try:
        parsed = json.loads(doc.payload or "{}")
    except (TypeError, ValueError) as exc:
        log_exception("erpnext_action_draft_create.supersede_specific_parse", exc=exc, context=f"draft={clean_id}")
        return []
    conv_creation_dt = _resolve_conv_creation_dt(conversation_id)
    if not _draft_belongs_to_guest_scope(
        doc_creation=getattr(doc, "creation", None),
        parsed_payload=parsed,
        guest_chat_id=guest_chat_id,
        conversation_id=conversation_id,
        conv_creation_dt=conv_creation_dt,
    ):
        return []
    if target_doctype and parsed.get("doctype") != target_doctype:
        return []

    reason_text = f"Digantikan otomatis oleh draf baru {new_draft_name} atas revisi pelanggan"
    now_dt = now_datetime()
    frappe.db.sql(
        """
        update `tabPending Action Draft`
        set status = 'REJECTED', rejection_reason = %s, modified = %s
        where name = %s and status = 'PENDING_APPROVAL'
        """,
        (reason_text, now_dt, clean_id),
    )
    if frappe.db.exists("DocType", "Notification Log"):
        frappe.db.sql(
            """
            update `tabNotification Log`
            set `read` = 1
            where type = 'AIOS Channel Alert'
              and document_type = 'Pending Action Draft'
              and document_name = %s
              and `read` = 0
            """,
            (clean_id,),
        )
    return [clean_id]


def _list_guest_scope_drafts(conversation_id: str | None, guest_chat_id: str = "") -> list[dict]:
    """List Pending Action Draft rows belonging to the active guest Telegram scope."""
    if not frappe.db.exists("DocType", "Pending Action Draft"):
        return []
    eff_chat = _resolve_guest_chat_id_for_context(conversation_id, guest_chat_id)
    conv_creation_dt = _resolve_conv_creation_dt(conversation_id)
    rows = frappe.get_all(
        "Pending Action Draft",
        fields=["name", "status", "type", "payload", "creation"],
        order_by="creation asc, name asc",
        limit_page_length=100,
    )
    matched: list[dict] = []
    for row in rows or []:
        raw_payload = getattr(row, "payload", None)
        if not raw_payload:
            continue
        try:
            parsed = json.loads(raw_payload) if isinstance(raw_payload, str) else raw_payload
        except (TypeError, ValueError) as exc:
            log_exception("erpnext_action_drafts.state_parse", exc=exc, context=f"draft={row.name}")
            continue
        if not _draft_belongs_to_guest_scope(
            doc_creation=getattr(row, "creation", None),
            parsed_payload=parsed,
            guest_chat_id=eff_chat,
            conversation_id=conversation_id,
            conv_creation_dt=conv_creation_dt,
        ):
            continue
        matched.append({"row": row, "payload": parsed})
    return matched


def _get_guest_order_counts(conversation_id: str | None, guest_chat_id: str = "") -> tuple[int, int]:
    """Return (active_pending_count, daily_quota_remaining) for the guest scope."""
    from aios_v1.lib.connector.dispatch import (
        GUEST_DRAFT_LIMIT_DAY,
        _guest_draft_day_key,
        _read_guest_draft_count,
    )

    eff_chat = _resolve_guest_chat_id_for_context(conversation_id, guest_chat_id)
    drafts = _list_guest_scope_drafts(conversation_id, eff_chat)
    active_pending = sum(1 for d in drafts if getattr(d["row"], "status", "") == "PENDING_APPROVAL")
    used_today = _read_guest_draft_count(frappe.cache(), _guest_draft_day_key(eff_chat)) if eff_chat else 0
    remaining = max(0, GUEST_DRAFT_LIMIT_DAY - used_today)
    return active_pending, remaining


def _normalize_guest_mobile(value) -> str:
    digits = re.sub(r"\D+", "", str(value or ""))
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return digits


def _extract_guest_customer_identity(data: dict | None, customer_info: dict | None) -> tuple[str, str]:
    """Ekstrak (customer_name ternormalisasi, mobile_no ternormalisasi) untuk pencocokan pelanggan tamu."""
    safe_data = data if isinstance(data, dict) else {}
    safe_info = customer_info if isinstance(customer_info, dict) else {}
    customer_name = str(
        safe_info.get("customer_name") or safe_data.get("customer") or safe_data.get("party_name") or ""
    ).strip().lower()
    mobile = _normalize_guest_mobile(safe_info.get("mobile_no") or safe_data.get("contact_mobile") or "")
    return customer_name, mobile


def _is_pure_guest_confirmation(text: str) -> tuple[bool, str]:
    """Pastikan pesan konfirmasi tamu hanya berisi afirmasi murni (+ kata sopan/emoji) tanpa konten revisi/tambahan."""
    normalized_raw = " ".join(str(text or "").strip().lower().split())
    if not normalized_raw:
        return False, "EMPTY"
    if "?" in normalized_raw or _QUESTION_PREFIX_RE.search(normalized_raw):
        return False, "QUESTION"
    if _DECLINE_WORDS_COMMON_RE.search(normalized_raw) or _DECLINE_WORDS_APPROVE_EXTRA_RE.search(normalized_raw):
        return False, "DECLINED"
    if not (_AFFIRM_WORDS_RE.search(normalized_raw) or _GUEST_CREATE_AFFIRM_PHRASES_RE.search(normalized_raw)):
        return False, "NOT_EXPLICIT"

    cleaned = " ".join(_PURE_CONFIRM_PUNCT_RE.sub(" ", normalized_raw).split())
    if not cleaned:
        return False, "EMPTY"

    rem = _PURE_CONFIRM_POLITE_PHRASES_RE.sub(" ", _GUEST_CREATE_AFFIRM_PHRASES_RE.sub(" ", cleaned))
    for tok in rem.split():
        if any(c.isdigit() for c in tok):
            return False, "NOT_PURE_CONFIRMATION"
        if not (_AFFIRM_WORDS_RE.fullmatch(tok) or _PURE_CONFIRM_POLITE_WORD_RE.fullmatch(tok)):
            return False, "NOT_PURE_CONFIRMATION"

    return True, "PURE_CONFIRMED"
