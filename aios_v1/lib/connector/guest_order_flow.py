"""Server-owned slot-filling state machine for guest Telegram orders & quotations."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime

import frappe
from frappe.utils import add_days, get_datetime, now_datetime, nowdate

from aios_v1.lib.connector.dispatch import (
    GUEST_DRAFT_LIMIT_DAY,
    increment_guest_draft_count,
    is_guest_draft_limit_reached,
)
from aios_v1.lib.connector.guest_catalog import (
    format_guest_catalog_block,
    list_guest_catalog_items,
    resolve_guest_product_query,
)
from aios_v1.lib.connector.guest_draft_helpers import (
    _extract_guest_customer_identity,
    _get_guest_order_counts,
    _is_pure_guest_confirmation,
    _list_guest_scope_drafts,
    _supersede_specific_guest_draft,
    _validate_guest_customer_info_values,
)
from aios_v1.lib.connector.guest_extractor import extract_guest_turn
from aios_v1.lib.connector.guest_narrator import (
    compose_guest_reply,
    render_official_status_block,
    render_official_summary_block,
)
from aios_v1.lib.connector.guest_state import (
    _atomic_claim_once,
    default_guest_state,
    get_guest_state,
    record_guest_flow_trace,
    reset_guest_state,
    save_guest_state,
)
from aios_v1.lib.draft_manager import (
    STANDARD_SELLING_PRICE_LIST,
    DraftExecutionError,
    _build_draft_summary,
    _resolve_sales_tax_template,
    _site_company,
    assert_draft_target_branch_active,
    create_draft,
    validate_and_lock_sales_create_data,
)
from aios_v1.lib.error_utils import log_exception
from aios_v1.services.usage import record_token_usage_batch

MESSAGE_DOCTYPE = "AIOS Message"
FLAG_DOCTYPE = "AIOS Conversation Flag"

_DISAMBIG_REPLACE_RE = re.compile(r"\b(ganti|ubah|revisi|timpa|perbarui|replace)\b", re.IGNORECASE)
_DISAMBIG_SEPARATE_RE = re.compile(r"\b(pisah|terpisah|baru|sendiri|separate)\b", re.IGNORECASE)
_DISAMBIG_CANCEL_RE = re.compile(r"\b(batal|batalkan|cancel|tidak\s+jadi|ga\s+jadi|gak\s+jadi)\b", re.IGNORECASE)
_DRAFT_ID_RE = re.compile(r"\bDRF-\d{4}-\d{2}-\d+\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DMY_DATE_RE = re.compile(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$")


def _load_recent_messages(conversation_id: str, limit: int = 8) -> list[dict]:
    rows = frappe.get_all(
        MESSAGE_DOCTYPE,
        filters={"conversation": conversation_id},
        fields=["role", "content"],
        order_by="creation desc, name desc",
        limit_page_length=limit,
    )
    return list(reversed(rows or []))


def _save_message(conversation_id: str, role: str, content: str) -> None:
    doc = frappe.new_doc(MESSAGE_DOCTYPE)
    doc.conversation = conversation_id
    doc.role = role
    doc.worker_key = "customer-service"
    doc.content = content
    doc.insert(ignore_permissions=True)


def _append_usage_record(usage_records: list[dict], usage: dict | None) -> None:
    if not isinstance(usage, dict) or not usage:
        return
    in_tok = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    out_tok = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    tot_tok = int(usage.get("total_tokens") or (in_tok + out_tok))
    if tot_tok <= 0 and in_tok <= 0 and out_tok <= 0:
        return
    usage_records.append(
        {
            "branch": "sales",
            "agent": "customer-service",
            "provider": str(usage.get("provider") or ""),
            "model": str(usage.get("model") or ""),
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "total_tokens": tot_tok,
        }
    )


def _has_high_injection_hold(conversation_id: str) -> bool:
    if bool(getattr(frappe.local, "aios_hold_draft_creation", False)):
        return True
    return bool(
        frappe.db.exists(
            FLAG_DOCTYPE,
            {
                "conversation": conversation_id,
                "rule_key": "prompt_injection",
                "severity": "high",
                "status": "Open",
            },
        )
    )


def _get_company_persona() -> str:
    try:
        return str(frappe.db.get_single_value("AIOS Setting", "company_context_persona") or "").strip()
    except Exception as exc:
        log_exception("AIOS Guest Persona Lookup", exc=exc)
        return ""


def _load_guest_drafts_with_expiry(conversation_id: str, chat_id: str | int) -> tuple[list[dict], list[dict]]:
    """Return (all_scope_drafts_enriched, active_non_expired_pending_drafts)."""
    raw_drafts = _list_guest_scope_drafts(conversation_id, str(chat_id or ""))
    if not raw_drafts:
        return [], []
    names = [str(d["row"].name) for d in raw_drafts if d.get("row")]
    exp_rows = frappe.get_all(
        "Pending Action Draft",
        filters={"name": ["in", names]},
        fields=["name", "expires_at"],
        limit_page_length=len(names),
    )
    exp_map = {str(r.name): r.get("expires_at") for r in (exp_rows or [])}
    now_dt = now_datetime()

    enriched: list[dict] = []
    active_pending: list[dict] = []
    for item in raw_drafts:
        row = item["row"]
        parsed = item["payload"]
        raw_exp = exp_map.get(str(row.name))
        exp_dt = get_datetime(raw_exp) if raw_exp else None
        expired = bool(exp_dt and exp_dt < now_dt)
        cinfo = parsed.get("customer_info") if isinstance(parsed.get("customer_info"), dict) else {}
        pdata = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
        snap = parsed.get("approved_snapshot") if isinstance(parsed.get("approved_snapshot"), dict) else {}
        entry = {
            "name": str(row.name),
            "draft_id": str(row.name),
            "status": str(row.status),
            "expired": expired,
            "doctype": str(parsed.get("doctype") or "Sales Order"),
            "customer": str(cinfo.get("customer_name") or pdata.get("customer") or pdata.get("party_name") or "-"),
            "mobile_no": str(cinfo.get("mobile_no") or pdata.get("contact_mobile") or "-"),
            "delivery_date": str(pdata.get("delivery_date") or "-"),
            "formatted_total": str(snap.get("formatted_total") or "-"),
            "payload": parsed,
        }
        enriched.append(entry)
        if row.status == "PENDING_APPROVAL" and not expired:
            active_pending.append(entry)
    return enriched, active_pending


def _normalize_delivery_date(raw_text: str | None, today_iso: str, tomorrow_iso: str) -> tuple[str | None, str | None]:
    """Normalize explicit or relative Indonesian date phrases into YYYY-MM-DD."""
    text = " ".join(str(raw_text or "").strip().lower().split())
    if not text:
        return None, None

    if text in {"hari ini", "today", "sekarang"}:
        return today_iso, None
    if text in {"besok", "tomorrow", "secepatnya", "asap", "segera"}:
        return tomorrow_iso, None
    if text in {"lusa"}:
        return str(add_days(today_iso, 2)), None

    iso_match = _ISO_DATE_RE.match(text)
    if iso_match:
        candidate = text
    else:
        dmy_match = _DMY_DATE_RE.match(text)
        if not dmy_match:
            return None, "Format tanggal pengiriman belum dikenali. Gunakan tanggal seperti besok atau DD-MM-YYYY."
        day, month, year = int(dmy_match.group(1)), int(dmy_match.group(2)), int(dmy_match.group(3))
        try:
            candidate = datetime(year, month, day).strftime("%Y-%m-%d")
        except ValueError as exc:
            log_exception("AIOS Guest Delivery Date Parse", exc=exc, context=f"len={len(text)}")
            return None, "Tanggal pengiriman tidak valid di kalender."

    try:
        datetime.strptime(candidate, "%Y-%m-%d")
    except ValueError as exc:
        log_exception("AIOS Guest Delivery Date Format", exc=exc, context=f"len={len(candidate)}")
        return None, "Tanggal pengiriman tidak valid."

    if candidate < today_iso:
        return None, "Tanggal pengiriman tidak boleh lebih awal dari hari ini."
    return candidate, None


def _extract_draft_id_from_text(text: str | None) -> str | None:
    match = _DRAFT_ID_RE.search(str(text or ""))
    return match.group(0).upper() if match else None


def _active_customer_label(state: dict | None) -> str:
    if not isinstance(state, dict):
        return ""
    return str(state.get("contact_person") or state.get("customer_name") or "").strip()


def _validate_partial_customer_fields(
    *,
    customer_name: str | None,
    contact_person: str | None,
    mobile_no: str | None,
    address: str | None,
) -> list[str]:
    """Validate provided customer fields using official guest validation rules."""
    errors: list[str] = []
    valid_probe_mobile = mobile_no or "081399887766"
    for field_key, val in (
        ("customer_name", customer_name),
        ("contact_person", contact_person),
        ("address", address),
    ):
        if not val:
            continue
        err = _validate_guest_customer_info_values(
            {
                field_key: val,
                "mobile_no": valid_probe_mobile,
            }
        )
        if err:
            msg = str(err.get("error") or "Data pemesan belum valid.")
            if msg not in errors:
                errors.append(msg)
    if mobile_no:
        err = _validate_guest_customer_info_values({"mobile_no": mobile_no})
        if err:
            msg = str(err.get("error") or "Nomor HP belum valid.")
            if msg not in errors:
                errors.append(msg)
    return errors


def _hydrate_state_from_draft(draft_entry: dict) -> dict:
    """Copy canonical fields from an existing PENDING_APPROVAL draft into state (closes Lapis 2 replace bug)."""
    parsed = draft_entry.get("payload") or {}
    cinfo = parsed.get("customer_info") if isinstance(parsed.get("customer_info"), dict) else {}
    pdata = parsed.get("data") if isinstance(parsed.get("data"), dict) else {}
    doctype = str(parsed.get("doctype") or "Sales Order")
    if doctype not in {"Sales Order", "Quotation"}:
        doctype = "Sales Order"

    hydrated = default_guest_state()
    hydrated["step"] = "collecting"
    hydrated["mode"] = "revise"
    hydrated["target_draft_id"] = str(draft_entry["name"])
    hydrated["doctype"] = doctype
    hydrated["payment_method"] = "Cash" if doctype == "Sales Order" else None
    hydrated["customer_type"] = cinfo.get("customer_type")
    hydrated["customer_name"] = cinfo.get("customer_name") or pdata.get("customer") or pdata.get("party_name")
    hydrated["contact_person"] = cinfo.get("contact_person") or pdata.get("contact_display")
    hydrated["mobile_no"] = cinfo.get("mobile_no") or pdata.get("contact_mobile")
    hydrated["address"] = cinfo.get("address") or pdata.get("address_display")
    hydrated["delivery_date"] = pdata.get("delivery_date") if doctype == "Sales Order" else None

    items: list[dict] = []
    for it in pdata.get("items") or []:
        if not isinstance(it, dict) or not it.get("item_code"):
            continue
        items.append(
            {
                "item_code": str(it["item_code"]),
                "item_name": str(it.get("item_name") or it["item_code"]),
                "qty": float(it.get("qty") or 1),
                "uom": str(it.get("uom") or "Unit"),
                "rate": float(it.get("rate") or 0),
            }
        )
    hydrated["items"] = items
    return hydrated


def _merge_cart_items(existing: list[dict], resolved_items: list[dict], items_mode: str | None) -> list[dict]:
    if not resolved_items:
        return list(existing or [])
    if items_mode == "replace":
        merged: list[dict] = []
        by_code: dict[str, dict] = {}
        for item in resolved_items:
            code = item["item_code"]
            if code in by_code:
                by_code[code]["qty"] = item["qty"]
            else:
                copy_item = deepcopy(item)
                by_code[code] = copy_item
                merged.append(copy_item)
        return merged

    merged = [deepcopy(it) for it in (existing or []) if isinstance(it, dict) and it.get("item_code")]
    index_by_code = {it["item_code"]: idx for idx, it in enumerate(merged)}
    for item in resolved_items:
        code = item["item_code"]
        if code in index_by_code:
            merged[index_by_code[code]]["qty"] = item["qty"]
        else:
            index_by_code[code] = len(merged)
            merged.append(deepcopy(item))
    return merged


def _apply_patch_to_state(state: dict, patch: dict) -> dict:
    updated = deepcopy(state)
    doc_hint = patch.get("doc_type_hint")
    if doc_hint in {"Sales Order", "Quotation"}:
        updated["doctype"] = doc_hint
        updated["payment_method"] = "Cash" if doc_hint == "Sales Order" else None
        if doc_hint == "Quotation":
            updated["delivery_date"] = None

    if patch.get("resolved_items"):
        updated["items"] = _merge_cart_items(
            updated.get("items") or [],
            patch["resolved_items"],
            patch.get("items_mode"),
        )
    for key in ("customer_type", "customer_name", "contact_person", "mobile_no", "address"):
        if patch.get(key):
            updated[key] = patch[key]
    if updated["doctype"] == "Sales Order" and patch.get("delivery_date"):
        updated["delivery_date"] = patch["delivery_date"]
    return updated


def _compute_missing_fields(state: dict) -> list[str]:
    missing: list[str] = []
    if not state.get("items"):
        missing.append("produk dan jumlah")
    if state.get("customer_type") not in {"Individual", "Company"}:
        missing.append("tipe pemesan (Perorangan atau Perusahaan)")
    if not state.get("customer_name"):
        missing.append("nama lengkap/perusahaan")
    if not state.get("mobile_no"):
        missing.append("nomor HP aktif")
    if not state.get("address"):
        missing.append("alamat lengkap")
    if state.get("doctype") == "Sales Order" and not state.get("delivery_date"):
        missing.append("tanggal pengiriman")
    return missing


def _build_and_validate_guest_payload(
    state: dict,
    chat_id: str | int,
    conversation_id: str,
    company: str,
) -> tuple[dict, dict]:
    doctype = str(state.get("doctype") or "Sales Order")
    assert_draft_target_branch_active(doctype)
    if not company:
        raise DraftExecutionError("COMPANY_NOT_CONFIGURED", "Company default belum dikonfigurasi.")

    customer_info: dict = {
        "customer_type": state["customer_type"],
        "customer_name": state["customer_name"],
        "mobile_no": state["mobile_no"],
        "address": state["address"],
    }
    if state.get("contact_person"):
        customer_info["contact_person"] = state["contact_person"]
    if doctype == "Sales Order":
        customer_info["payment_method"] = "Cash"

    err = _validate_guest_customer_info_values(customer_info)
    if err:
        raise DraftExecutionError(str(err.get("code") or "INVALID_CUSTOMER_INFO"), str(err.get("error") or ""))

    tax_template = _resolve_sales_tax_template(company)
    draft_items: list[dict] = []
    for it in state.get("items") or []:
        row = {
            "item_code": it["item_code"],
            "item_name": it.get("item_name") or it["item_code"],
            "qty": float(it.get("qty") or 1),
            "uom": it.get("uom") or "Unit",
        }
        if it.get("rate") is not None:
            row["rate"] = float(it["rate"])
        if doctype == "Sales Order" and state.get("delivery_date"):
            row["delivery_date"] = state["delivery_date"]
        draft_items.append(row)

    draft_data: dict = {
        "company": company,
        "selling_price_list": STANDARD_SELLING_PRICE_LIST,
        "taxes_and_charges": tax_template,
        "items": draft_items,
        "contact_display": state.get("contact_person") or state["customer_name"],
        "contact_mobile": state["mobile_no"],
        "address_display": state["address"],
    }
    if doctype == "Sales Order":
        draft_data["customer"] = state["customer_name"]
        draft_data["delivery_date"] = state["delivery_date"]
    else:
        draft_data["quotation_to"] = "Customer"
        draft_data["party_name"] = state["customer_name"]

    validate_and_lock_sales_create_data(doctype, draft_data, is_guest=True, company=company)

    payload: dict = {
        "doctype": doctype,
        "created_by_guest": True,
        "source_telegram_chat_id": str(chat_id),
        "source_conversation_id": str(conversation_id),
        "customer_info": customer_info,
        "data": draft_data,
    }
    snap_summary = _build_draft_summary(None, payload, action="approve")
    payload["approved_snapshot"] = {
        "requested_customer": snap_summary.get("requested_customer", ""),
        "resolved_customer": snap_summary.get("resolved_customer", ""),
        "resolved_customer_name": snap_summary.get("resolved_customer_name", ""),
        "matched_existing_customer": bool(snap_summary.get("matched_existing_customer")),
        "customer_redirected": bool(snap_summary.get("customer_redirected")),
        "gross_total": snap_summary.get("gross_total"),
        "discount_amount": snap_summary.get("discount_amount"),
        "additional_discount_percentage": snap_summary.get("additional_discount_percentage"),
        "base_total": snap_summary.get("base_total"),
        "formatted_base_total": snap_summary.get("formatted_base_total"),
        "tax_amount": snap_summary.get("tax_amount"),
        "formatted_tax_amount": snap_summary.get("formatted_tax_amount"),
        "grand_total": snap_summary.get("total"),
        "total": snap_summary.get("total"),
        "formatted_total": snap_summary.get("formatted_total"),
        "currency": snap_summary.get("currency"),
        "taxes_and_charges": snap_summary.get("taxes_and_charges", ""),
    }
    snap_summary["customer_type"] = state["customer_type"]
    snap_summary["mobile_no"] = state["mobile_no"]
    snap_summary["address"] = state["address"]
    snap_summary["contact_person"] = state.get("contact_person")
    snap_summary["delivery_date"] = state.get("delivery_date")
    snap_summary["payment_method"] = state.get("payment_method")
    return payload, snap_summary


def _has_different_identity_from_all(active_pending: list[dict], name: str | None, mobile: str | None) -> bool:
    if not active_pending or not name or not mobile:
        return False
    new_name, new_mobile = _extract_guest_customer_identity(None, {"customer_name": name, "mobile_no": mobile})
    if not new_name or not new_mobile:
        return False
    for draft in active_pending:
        parsed = draft.get("payload") or {}
        cand_name, cand_mobile = _extract_guest_customer_identity(parsed.get("data"), parsed.get("customer_info"))
        if (cand_name, cand_mobile) == (new_name, new_mobile):
            return False
    return True


def _resolve_disambiguation_choice(user_message: str) -> str | None:
    text = str(user_message or "").strip()
    if _DISAMBIG_CANCEL_RE.search(text):
        return "cancel"
    has_replace = bool(_DISAMBIG_REPLACE_RE.search(text))
    has_separate = bool(_DISAMBIG_SEPARATE_RE.search(text))
    if has_replace and not has_separate:
        return "revise_existing"
    if has_separate and not has_replace:
        return "new_separate"
    return None


def _finalize_slot_evaluation(
    *,
    state: dict,
    chat_id: str | int,
    conversation_id: str,
    company: str,
    company_persona: str,
    recent_messages: list[dict],
    usage_records: list[dict],
    trace_info: dict,
) -> str:
    missing = _compute_missing_fields(state)
    trace_info["missing_fields"] = missing

    if missing:
        state["step"] = "collecting"
        state["canonical_payload"] = None
        state["preview_summary"] = None
        save_guest_state(chat_id, conversation_id, state)
        trace_info["step_after"] = "collecting"
        trace_info["decision"] = "SLOTS_MISSING"
        missing_str = ", ".join(missing)
        reply, n_usage = compose_guest_reply(
            directive=f"Minta pelanggan melengkapi data berikut secara ramah: {missing_str}.",
            official_block="",
            fallback_text=f"Baik, untuk melanjutkan silakan lengkapi: {missing_str}.",
            recent_messages=recent_messages,
            company_name=company,
            company_persona=company_persona,
            customer_label=_active_customer_label(state),
        )
        _append_usage_record(usage_records, n_usage)
        return reply

    try:
        payload, summary = _build_and_validate_guest_payload(state, chat_id, conversation_id, company)
    except DraftExecutionError as exc:
        log_exception("AIOS Guest Preview Validation", exc=exc, context=f"conv={conversation_id}; code={exc.code}")
        state["step"] = "collecting"
        state["canonical_payload"] = None
        state["preview_summary"] = None
        save_guest_state(chat_id, conversation_id, state)
        trace_info["step_after"] = "collecting"
        trace_info["decision"] = "PREVIEW_VALIDATION_FAILED"
        trace_info["error_code"] = exc.code
        reply, n_usage = compose_guest_reply(
            directive=f"Jelaskan kendala validasi secara sopan dan minta pelanggan memperbaikinya: {exc}",
            official_block="",
            fallback_text=str(exc),
            recent_messages=recent_messages,
            company_name=company,
            company_persona=company_persona,
            customer_label=_active_customer_label(state),
        )
        _append_usage_record(usage_records, n_usage)
        return reply

    state["step"] = "awaiting_confirmation"
    state["canonical_payload"] = payload
    state["preview_summary"] = summary
    save_guest_state(chat_id, conversation_id, state)

    replaces_id = state.get("target_draft_id") if state.get("mode") == "revise" else None
    official_block = render_official_summary_block(
        summary,
        doctype=state["doctype"],
        replaces_draft_id=replaces_id,
    )
    trace_info["step_after"] = "awaiting_confirmation"
    trace_info["decision"] = "PREVIEW_READY"
    reply, n_usage = compose_guest_reply(
        directive="Minta pelanggan mengecek ringkasan resmi dan membalas 'Setuju' atau 'Ya' untuk mencatat draf.",
        official_block=official_block,
        fallback_text="Berikut ringkasan pesanan Anda. Silakan balas 'Setuju' atau 'Ya' untuk melanjutkan.",
        recent_messages=recent_messages,
        company_name=company,
        company_persona=company_persona,
        customer_label=_active_customer_label(state),
    )
    _append_usage_record(usage_records, n_usage)
    return reply


def _handle_fast_path_confirmation(
    *,
    state: dict,
    chat_id: str | int,
    conversation_id: str,
    company: str,
    company_persona: str,
    recent_messages: list[dict],
    usage_records: list[dict],
    trace_info: dict,
) -> str:
    active_label = _active_customer_label(state)
    if _has_high_injection_hold(conversation_id):
        log_exception("AIOS Guest Hold Blocked", context=f"conv={conversation_id}")
        trace_info["step_after"] = state["step"]
        trace_info["decision"] = "HOLD_BLOCKED"
        trace_info["error_code"] = "PROMPT_INJECTION_HOLD"
        hold_msg = (
            "Mohon maaf, permintaan ini belum dapat diproses otomatis saat ini. "
            "Silakan hubungi tim kami langsung untuk bantuan lebih lanjut."
        )
        reply, n_usage = compose_guest_reply(
            directive=(
                "Sampaikan dengan sopan bahwa permintaan ini belum dapat diproses otomatis saat ini "
                "dan arahkan pelanggan untuk menghubungi tim kami langsung guna bantuan lebih lanjut."
            ),
            official_block="",
            fallback_text=hold_msg,
            recent_messages=recent_messages,
            company_name=company,
            company_persona=company_persona,
            customer_label=active_label,
        )
        _append_usage_record(usage_records, n_usage)
        if any(word in reply.lower() for word in ("ditinjau", "peninjauan", "manual")):
            reply = hold_msg
        return reply

    if is_guest_draft_limit_reached(chat_id):
        log_exception("AIOS Guest Quota Exceeded", context=f"chat={chat_id}")
        trace_info["step_after"] = state["step"]
        trace_info["decision"] = "QUOTA_EXCEEDED"
        trace_info["error_code"] = "GUEST_DRAFT_LIMIT_EXCEEDED"
        quota_msg = (
            f"Mohon maaf, batas maksimal {GUEST_DRAFT_LIMIT_DAY} draf pesanan per hari untuk chat ini "
            "telah tercapai. Silakan lanjutkan besok atau hubungi tim kami."
        )
        reply, n_usage = compose_guest_reply(
            directive=f"Sampaikan batas harian {GUEST_DRAFT_LIMIT_DAY} draf sudah tercapai dan minta lanjutkan besok.",
            official_block="",
            fallback_text=quota_msg,
            recent_messages=recent_messages,
            company_name=company,
            company_persona=company_persona,
            customer_label=active_label,
        )
        _append_usage_record(usage_records, n_usage)
        if str(GUEST_DRAFT_LIMIT_DAY) not in reply or "besok" not in reply.lower():
            reply = quota_msg
        return reply

    lock_key = f"aios_guest_confirm_lock:{chat_id}:{conversation_id}"
    if not _atomic_claim_once(lock_key, ttl_seconds=30):
        trace_info["step_after"] = state["step"]
        trace_info["decision"] = "CONFIRMATION_IN_PROGRESS"
        trace_info["error_code"] = "CONFIRMATION_IN_PROGRESS"
        reply, n_usage = compose_guest_reply(
            directive="Sampaikan singkat bahwa konfirmasi pesanan sedang diproses dan minta pelanggan menunggu sebentar.",
            official_block="",
            fallback_text="Konfirmasi pesanan Anda sedang kami proses, mohon tunggu sebentar ya.",
            recent_messages=recent_messages,
            company_name=company,
            company_persona=company_persona,
            customer_label=active_label,
        )
        _append_usage_record(usage_records, n_usage)
        return reply

    try:
        payload, summary = _build_and_validate_guest_payload(state, chat_id, conversation_id, company)
        doc = create_draft(
            task_id=f"tg_guest:{chat_id}:{conversation_id}",
            action_type="CREATE",
            payload=payload,
            branch="sales",
            created_by_agent="customer-service",
            reason=f"Telegram guest {payload['doctype']}",
            user="Guest",
        )
    except Exception as exc:
        log_exception("AIOS Guest Draft Create Failed", exc=exc, context=f"conv={conversation_id}")
        trace_info["step_after"] = "collecting"
        trace_info["decision"] = "DRAFT_CREATE_FAILED"
        trace_info["error_code"] = getattr(exc, "code", "DRAFT_CREATE_FAILED")
        state["step"] = "collecting"
        save_guest_state(chat_id, conversation_id, state)
        safe_msg = (
            str(exc)
            if isinstance(exc, DraftExecutionError)
            else "Pencatatan draf pesanan belum berhasil saat ini. Mohon coba kembali beberapa saat lagi atau hubungi tim kami."
        )
        reply, n_usage = compose_guest_reply(
            directive=f"Jelaskan bahwa pencatatan draf belum berhasil dan sarankan periksa kembali: {safe_msg}",
            official_block="",
            fallback_text=f"Mohon maaf, draf belum dapat dicatat: {safe_msg}",
            recent_messages=recent_messages,
            company_name=company,
            company_persona=company_persona,
            customer_label=active_label,
        )
        _append_usage_record(usage_records, n_usage)
        return reply

    replaces_id = None
    if state.get("mode") == "revise" and state.get("target_draft_id"):
        superseded = _supersede_specific_guest_draft(
            target_draft_id=str(state["target_draft_id"]),
            new_draft_name=str(doc.name),
            guest_chat_id=str(chat_id),
            conversation_id=conversation_id,
            target_doctype=str(payload["doctype"]),
        )
        if superseded:
            replaces_id = superseded[0]

    increment_guest_draft_count(chat_id)
    reset_guest_state(chat_id, conversation_id)

    official_block = render_official_summary_block(
        summary,
        doctype=str(payload["doctype"]),
        draft_id=str(doc.name),
        replaces_draft_id=replaces_id,
    )
    trace_info["step_after"] = "idle"
    trace_info["decision"] = "FAST_PATH_CREATED"
    trace_info["draft_id"] = str(doc.name)

    reply, n_usage = compose_guest_reply(
        directive="Sampaikan terima kasih dan informasikan bahwa draf telah resmi dicatat menunggu persetujuan tim.",
        official_block=official_block,
        fallback_text="Terima kasih! Draf Anda sudah kami catat dan sedang menunggu persetujuan tim kami.",
        recent_messages=recent_messages,
        company_name=company,
        company_persona=company_persona,
        customer_label=active_label,
    )
    _append_usage_record(usage_records, n_usage)
    return reply


def handle_guest_message(
    *,
    chat_id: str | int,
    conversation_id: str,
    user_message: str,
    channel_thread: dict | None = None,
) -> str:
    """Handle one inbound guest Telegram message via deterministic server-owned state machine."""
    had_prev_thread = hasattr(frappe.local, "aios_channel_thread")
    prev_thread = getattr(frappe.local, "aios_channel_thread", None)
    if channel_thread and not prev_thread:
        frappe.local.aios_channel_thread = channel_thread

    usage_records: list[dict] = []
    trace_info: dict = {}
    reply = ""
    try:
        company = _site_company()
        company_persona = _get_company_persona()
        today_iso = str(nowdate())
        tomorrow_iso = str(add_days(today_iso, 1))

        recent_messages = _load_recent_messages(conversation_id, limit=8)
        _save_message(conversation_id, "user", user_message)

        state = get_guest_state(chat_id, conversation_id)
        trace_info = {
            "step_before": state["step"],
            "step_after": state["step"],
            "intent": None,
            "order_relation": None,
            "resolved_item_codes": [it.get("item_code") for it in (state.get("items") or []) if it.get("item_code")],
            "unmatched_queries": [],
            "missing_fields": [],
            "decision": "NONE",
            "draft_id": None,
            "error_code": None,
            "has_name": bool(state.get("customer_name")),
            "has_mobile": bool(state.get("mobile_no")),
            "has_address": bool(state.get("address")),
        }

        # 3A. Fast-path konfirmasi murni
        if state["step"] == "awaiting_confirmation":
            is_pure, confirm_reason = _is_pure_guest_confirmation(user_message)
            if is_pure:
                reply = _handle_fast_path_confirmation(
                    state=state,
                    chat_id=chat_id,
                    conversation_id=conversation_id,
                    company=company,
                    company_persona=company_persona,
                    recent_messages=recent_messages,
                    usage_records=usage_records,
                    trace_info=trace_info,
                )
                return reply
            trace_info["error_code"] = confirm_reason

        all_drafts, active_pending = _load_guest_drafts_with_expiry(conversation_id, chat_id)

        # 3B. Fast-path disambiguasi
        if state["step"] == "awaiting_disambiguation":
            choice = _resolve_disambiguation_choice(user_message)
            explicit_draft_id = _extract_draft_id_from_text(user_message)
            if choice is None or (choice == "revise_existing" and len(active_pending) > 1 and not explicit_draft_id):
                extracted = None
                if choice is None:
                    extracted, e_usage = extract_guest_turn(
                        user_message=user_message,
                        current_state=state,
                        recent_messages=recent_messages,
                        pending_drafts=active_pending,
                        today_iso=today_iso,
                    )
                    _append_usage_record(usage_records, e_usage)
                if extracted:
                    if extracted["intent"] == "cancel":
                        choice = "cancel"
                    elif extracted.get("order_relation") in {"revise_existing", "new_separate"}:
                        choice = extracted["order_relation"]
                    if not explicit_draft_id and extracted.get("target_draft_id"):
                        explicit_draft_id = str(extracted["target_draft_id"]).strip().upper()

            if choice == "cancel":
                reset_guest_state(chat_id, conversation_id)
                trace_info["step_after"] = "idle"
                trace_info["decision"] = "DISAMBIGUATION_CANCELLED"
                reply, n_usage = compose_guest_reply(
                    directive="Konfirmasi bahwa perubahan/pesanan baru dibatalkan dan draf lama di database tidak berubah.",
                    official_block="",
                    fallback_text="Baik, permintaan barunya dibatalkan. Draf sebelumnya tetap tersimpan aman.",
                    recent_messages=recent_messages,
                    company_name=company,
                    company_persona=company_persona,
                    customer_label="",
                )
                _append_usage_record(usage_records, n_usage)
                return reply

            pending_patch = state.get("pending_patch") if isinstance(state.get("pending_patch"), dict) else {}
            if choice == "revise_existing":
                target = None
                if explicit_draft_id:
                    target = next((d for d in active_pending if d["name"] == explicit_draft_id), None)
                elif state.get("target_draft_id"):
                    target = next((d for d in active_pending if d["name"] == state.get("target_draft_id")), None)
                elif len(active_pending) == 1:
                    target = active_pending[0]

                if target is None and len(active_pending) > 1:
                    draft_labels = ", ".join(d["name"] for d in active_pending)
                    trace_info["step_after"] = "awaiting_disambiguation"
                    trace_info["decision"] = "DISAMBIGUATION_TARGET_NEEDED"
                    fallback_msg = (
                        f"Saat ini ada beberapa draf menunggu persetujuan ({draft_labels}). "
                        "Mohon sebutkan nomor draf (mis. ganti DRF-...) yang ingin Anda ubah."
                    )
                    reply, n_usage = compose_guest_reply(
                        directive=(
                            f"Ada lebih dari satu draf aktif ({draft_labels}). "
                            "Minta pelanggan menyebutkan nomor DRF-... mana yang ingin diganti."
                        ),
                        official_block="",
                        fallback_text=fallback_msg,
                        recent_messages=recent_messages,
                        company_name=company,
                        company_persona=company_persona,
                        customer_label=_active_customer_label(state),
                    )
                    _append_usage_record(usage_records, n_usage)
                    for d in active_pending:
                        if d["name"] not in reply:
                            reply = fallback_msg
                            break
                    return reply

                base_state = _hydrate_state_from_draft(target) if target else default_guest_state()
                merged_state = _apply_patch_to_state(base_state, pending_patch)
                merged_state["pending_patch"] = None
                reply = _finalize_slot_evaluation(
                    state=merged_state,
                    chat_id=chat_id,
                    conversation_id=conversation_id,
                    company=company,
                    company_persona=company_persona,
                    recent_messages=recent_messages,
                    usage_records=usage_records,
                    trace_info=trace_info,
                )
                return reply

            if choice == "new_separate":
                fresh = default_guest_state()
                fresh["mode"] = "new"
                merged_state = _apply_patch_to_state(fresh, pending_patch)
                merged_state["pending_patch"] = None
                reply = _finalize_slot_evaluation(
                    state=merged_state,
                    chat_id=chat_id,
                    conversation_id=conversation_id,
                    company=company,
                    company_persona=company_persona,
                    recent_messages=recent_messages,
                    usage_records=usage_records,
                    trace_info=trace_info,
                )
                return reply

            trace_info["step_after"] = "awaiting_disambiguation"
            trace_info["decision"] = "DISAMBIGUATION_REASKED"
            reply, n_usage = compose_guest_reply(
                directive="Tanyakan dengan jelas sekali lagi: apakah ingin mengganti draf sebelumnya atau membuat pesanan baru terpisah?",
                official_block="",
                fallback_text="Mohon konfirmasinya ya: apakah Anda ingin 'ganti' draf sebelumnya atau membuat pesanan 'baru' yang terpisah?",
                recent_messages=recent_messages,
                company_name=company,
                company_persona=company_persona,
                customer_label=_active_customer_label(state),
            )
            _append_usage_record(usage_records, n_usage)
            return reply

        # 3C. Jalur umum: Pass 1 Structured Extractor
        extracted, e_usage = extract_guest_turn(
            user_message=user_message,
            current_state=state,
            recent_messages=recent_messages,
            pending_drafts=active_pending,
            today_iso=today_iso,
        )
        _append_usage_record(usage_records, e_usage)

        if extracted is None:
            trace_info["decision"] = "EXTRACTOR_PARSE_FAILED"
            trace_info["error_code"] = "EXTRACTOR_PARSE_FAILED"
            reply, n_usage = compose_guest_reply(
                directive="Minta pelanggan mengulang pesan singkat karena sistem belum dapat menangkap maksud pesan dengan jelas.",
                official_block="",
                fallback_text="Mohon maaf, pesan Anda belum terbaca jelas oleh sistem. Boleh ulangi singkat maksud Anda?",
                recent_messages=recent_messages,
                company_name=company,
                company_persona=company_persona,
                customer_label=_active_customer_label(state),
            )
            _append_usage_record(usage_records, n_usage)
            return reply

        intent = extracted["intent"]
        trace_info["intent"] = intent
        trace_info["order_relation"] = extracted.get("order_relation")

        if intent == "catalog":
            catalog = list_guest_catalog_items(company)
            catalog_block = format_guest_catalog_block(catalog)
            trace_info["decision"] = "CATALOG_SHOWN"
            reply, n_usage = compose_guest_reply(
                directive="Sampaikan daftar katalog resmi produk kami kepada pelanggan.",
                official_block=catalog_block,
                fallback_text="Berikut daftar produk resmi kami yang tersedia:",
                recent_messages=recent_messages,
                company_name=company,
                company_persona=company_persona,
                customer_label=_active_customer_label(state),
            )
            _append_usage_record(usage_records, n_usage)
            return reply

        if intent == "status":
            _unused_active, remaining_quota = _get_guest_order_counts(conversation_id, str(chat_id))
            status_block = render_official_status_block(
                all_drafts,
                active_pending_count=len(active_pending),
                remaining_quota=remaining_quota,
                max_quota=GUEST_DRAFT_LIMIT_DAY,
            )
            trace_info["decision"] = "STATUS_SHOWN"
            reply, n_usage = compose_guest_reply(
                directive="Sampaikan status daftar draf pada percakapan ini dan sisa kuota harian chat ini.",
                official_block=status_block,
                fallback_text="Berikut informasi status draf pesanan dan kuota harian Anda:",
                recent_messages=recent_messages,
                company_name=company,
                company_persona=company_persona,
                customer_label=_active_customer_label(state),
            )
            _append_usage_record(usage_records, n_usage)
            return reply

        if intent == "cancel":
            reset_guest_state(chat_id, conversation_id)
            trace_info["step_after"] = "idle"
            trace_info["decision"] = "CART_CANCELLED"
            reply, n_usage = compose_guest_reply(
                directive="Sampaikan bahwa draf keranjang sementara telah dibatalkan (draf yang sudah tercatat sebelumnya di database tidak ikut terhapus).",
                official_block="",
                fallback_text="Baik, pengisian pesanan saat ini sudah dibatalkan. Anda bisa mulai pesan baru kapan saja.",
                recent_messages=recent_messages,
                company_name=company,
                company_persona=company_persona,
                customer_label="",
            )
            _append_usage_record(usage_records, n_usage)
            return reply

        has_any_slot = bool(
            extracted.get("items")
            or extracted.get("customer_type")
            or extracted.get("customer_name")
            or extracted.get("contact_person")
            or extracted.get("mobile_no")
            or extracted.get("address")
            or extracted.get("delivery_date_text")
            or extracted.get("doc_type_hint")
        )

        if intent == "chitchat" or (state["step"] == "awaiting_confirmation" and not has_any_slot):
            if state["step"] == "awaiting_confirmation":
                trace_info["step_after"] = "awaiting_confirmation"
                trace_info["decision"] = "CONFIRMATION_NOT_EXPLICIT"
                explicit_hint = 'Silakan balas eksplisit "Setuju" atau "Ya" untuk mencatat draf, atau beri tahu bagian yang ingin diubah.'
                reply, n_usage = compose_guest_reply(
                    directive="Jelaskan bahwa draf belum dicatat dan minta pelanggan membalas eksplisit 'Setuju' atau 'Ya' (atau sebutkan bagian yang ingin diubah).",
                    official_block="",
                    fallback_text=f"Draf belum kami catat ya. {explicit_hint}",
                    recent_messages=recent_messages,
                    company_name=company,
                    company_persona=company_persona,
                    customer_label=_active_customer_label(state),
                )
                if "setuju" not in reply.lower():
                    reply = f"{reply}\n\n{explicit_hint}" if reply else explicit_hint
            else:
                trace_info["decision"] = "CHITCHAT_REPLY"
                reply, n_usage = compose_guest_reply(
                    directive="Sapa pelanggan dengan ramah dan tawarkan bantuan melihat katalog atau membuat pesanan/penawaran.",
                    official_block="",
                    fallback_text="Halo! Ada produk yang ingin Anda tanyakan atau pesan hari ini?",
                    recent_messages=recent_messages,
                    company_name=company,
                    company_persona=company_persona,
                    customer_label=_active_customer_label(state),
                )
            _append_usage_record(usage_records, n_usage)
            return reply

        # 4. Deterministic processing for order / quotation / provide_info / revise
        catalog = list_guest_catalog_items(company) if extracted.get("items") else []
        resolved_items: list[dict] = []
        ambiguous_groups: list[tuple[str, list[dict]]] = []
        unmatched_queries: list[str] = []

        for req_item in extracted.get("items") or []:
            res = resolve_guest_product_query(req_item["product_query"], catalog=catalog)
            if res["status"] == "matched" and res["item"]:
                matched = deepcopy(res["item"])
                matched["qty"] = float(req_item["qty"])
                resolved_items.append(matched)
            elif res["status"] == "ambiguous":
                ambiguous_groups.append((req_item["product_query"], res["candidates"]))
            else:
                unmatched_queries.append(req_item["product_query"])

        trace_info["resolved_item_codes"] = [it["item_code"] for it in resolved_items]
        trace_info["unmatched_queries"] = unmatched_queries

        norm_dd, dd_err = _normalize_delivery_date(
            extracted.get("delivery_date_text"),
            today_iso=today_iso,
            tomorrow_iso=tomorrow_iso,
        )
        cust_errs = _validate_partial_customer_fields(
            customer_name=extracted.get("customer_name"),
            contact_person=extracted.get("contact_person"),
            mobile_no=extracted.get("mobile_no"),
            address=extracted.get("address"),
        )
        validation_errors = [e for e in ([dd_err] if dd_err else []) + cust_errs if e]

        doc_hint = extracted.get("doc_type_hint")
        if intent == "quotation" and not doc_hint:
            doc_hint = "Quotation"

        patch = {
            "doc_type_hint": doc_hint,
            "resolved_items": resolved_items,
            "items_mode": extracted.get("items_mode"),
            "customer_type": extracted.get("customer_type"),
            "customer_name": extracted.get("customer_name"),
            "contact_person": extracted.get("contact_person"),
            "mobile_no": extracted.get("mobile_no"),
            "address": extracted.get("address"),
            "delivery_date": norm_dd,
        }

        # Determine relation to existing pending drafts when starting a new flow or revising.
        if active_pending and state["mode"] != "revise" and state["step"] == "idle":
            eff_name = patch.get("customer_name") or state.get("customer_name")
            eff_mobile = patch.get("mobile_no") or state.get("mobile_no")
            is_pure_self_correction = (
                not (extracted.get("items") or [])
                and any(
                    patch.get(k)
                    for k in ("customer_type", "customer_name", "contact_person", "mobile_no", "address", "delivery_date")
                )
            )
            rel = extracted.get("order_relation")
            target_id = extracted.get("target_draft_id") or _extract_draft_id_from_text(user_message)
            matched_target = next((d for d in active_pending if d["name"] == target_id), None)

            if _has_different_identity_from_all(active_pending, eff_name, eff_mobile):
                state["mode"] = "new"
                state["target_draft_id"] = None
            elif is_pure_self_correction and len(active_pending) == 1:
                state = _hydrate_state_from_draft(active_pending[0])
            elif (rel == "revise_existing" or intent == "revise") and (matched_target or len(active_pending) == 1):
                state = _hydrate_state_from_draft(matched_target or active_pending[0])
            elif rel == "new_separate":
                state["mode"] = "new"
                state["target_draft_id"] = None
            else:
                # Ambiguous or >1 pending drafts without clear target -> store pending_patch & ask once.
                if not unmatched_queries and not ambiguous_groups and not validation_errors:
                    state["pending_patch"] = patch
                    state["step"] = "awaiting_disambiguation"
                    state["target_draft_id"] = active_pending[-1]["name"] if len(active_pending) == 1 else None
                    save_guest_state(chat_id, conversation_id, state)
                    trace_info["step_after"] = "awaiting_disambiguation"
                    trace_info["decision"] = "DISAMBIGUATION_REQUESTED"
                    draft_labels = ", ".join(d["name"] for d in active_pending[-3:])
                    reply, n_usage = compose_guest_reply(
                        directive=(
                            f"Ada draf menunggu persetujuan ({draft_labels}). "
                            "Tanyakan dengan ramah sekali saja apakah pelanggan ingin 'ganti' draf sebelumnya atau membuat pesanan 'baru' terpisah."
                        ),
                        official_block="",
                        fallback_text=(
                            f"Saat ini ada draf yang masih menunggu persetujuan ({draft_labels}). "
                            "Apakah Anda ingin mengganti draf tersebut atau membuat pesanan baru yang terpisah?"
                        ),
                        recent_messages=recent_messages,
                        company_name=company,
                        company_persona=company_persona,
                        customer_label=str(patch.get("contact_person") or patch.get("customer_name") or _active_customer_label(state)),
                    )
                    _append_usage_record(usage_records, n_usage)
                    return reply

        # Apply valid portions of patch to state before checking product/validation clarifications.
        safe_patch = deepcopy(patch)
        if dd_err:
            safe_patch["delivery_date"] = None
        if cust_errs:
            if extracted.get("mobile_no") and any("HP" in e for e in cust_errs):
                safe_patch["mobile_no"] = None
            if any("nama" in e.lower() for e in cust_errs):
                safe_patch["customer_name"] = None
                safe_patch["contact_person"] = None
            if any("alamat" in e.lower() for e in cust_errs):
                safe_patch["address"] = None

        state = _apply_patch_to_state(state, safe_patch)
        trace_info["has_name"] = bool(state.get("customer_name"))
        trace_info["has_mobile"] = bool(state.get("mobile_no"))
        trace_info["has_address"] = bool(state.get("address"))

        if ambiguous_groups or unmatched_queries or validation_errors:
            state["step"] = "collecting"
            state["canonical_payload"] = None
            state["preview_summary"] = None
            save_guest_state(chat_id, conversation_id, state)
            trace_info["step_after"] = "collecting"
            trace_info["decision"] = "CLARIFICATION_REQUIRED"

            issues: list[str] = []
            for q_text, candidates in ambiguous_groups:
                cand_names = ", ".join(str(c.get("item_name") or "") for c in candidates[:5])
                issues.append(f"Produk '{q_text}' cocok dengan beberapa pilihan: {cand_names}. Mohon pilih yang spesifik.")
            for q_text in unmatched_queries:
                issues.append(f"Produk '{q_text}' belum ditemukan di katalog resmi kami.")
            issues.extend(validation_errors)

            issue_summary = " ".join(issues)
            reply, n_usage = compose_guest_reply(
                directive=f"Minta pelanggan mengklarifikasi atau memperbaiki hal berikut dengan ramah: {issue_summary}",
                official_block="",
                fallback_text=issue_summary,
                recent_messages=recent_messages,
                company_name=company,
                company_persona=company_persona,
                customer_label=_active_customer_label(state),
            )
            _append_usage_record(usage_records, n_usage)
            return reply

        reply = _finalize_slot_evaluation(
            state=state,
            chat_id=chat_id,
            conversation_id=conversation_id,
            company=company,
            company_persona=company_persona,
            recent_messages=recent_messages,
            usage_records=usage_records,
            trace_info=trace_info,
        )
        return reply
    finally:
        try:
            if trace_info:
                record_guest_flow_trace(conversation_id, trace_info)
            if reply:
                _save_message(conversation_id, "worker", reply)
            if usage_records:
                record_token_usage_batch("Guest", usage_records)
        except Exception as exc:
            log_exception("AIOS Guest Flow Finalize", exc=exc, context=f"conv={conversation_id}")
        if not had_prev_thread:
            if hasattr(frappe.local, "aios_channel_thread"):
                delattr(frappe.local, "aios_channel_thread")
        elif prev_thread is not None:
            frappe.local.aios_channel_thread = prev_thread
