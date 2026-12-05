"""Redis-backed guest order state and sanitized 7-day flow trace (no DB migrations)."""

from __future__ import annotations

import json
from copy import deepcopy

import frappe
from frappe.utils import now_datetime

from aios_v1.lib.error_utils import log_exception

GUEST_STATE_TTL_SECONDS = 3600
GUEST_TRACE_TTL_SECONDS = 7 * 86400
GUEST_TRACE_MAX_ENTRIES = 80

_PII_FIELDS = ("customer_name", "mobile_no", "address", "contact_person", "user_message", "raw_text")

_DEFAULT_GUEST_STATE: dict = {
    "version": 1,
    "step": "idle",
    "mode": "new",
    "target_draft_id": None,
    "doctype": "Sales Order",
    "items": [],
    "customer_type": None,
    "customer_name": None,
    "contact_person": None,
    "mobile_no": None,
    "address": None,
    "delivery_date": None,
    "payment_method": "Cash",
    "pending_patch": None,
    "canonical_payload": None,
    "preview_summary": None,
    "updated_at": None,
}


def default_guest_state() -> dict:
    """Return a fresh copy of the default guest order state."""
    return deepcopy(_DEFAULT_GUEST_STATE)


def _state_cache_key(chat_id: str | int, conversation_id: str | int) -> str:
    return f"aios_guest_state:{str(chat_id or '').strip()}:{str(conversation_id or '').strip()}"


def _trace_cache_key(conversation_id: str | int) -> str:
    return f"aios_guest_flow_trace:{str(conversation_id or '').strip()}"


def get_guest_state(chat_id: str | int, conversation_id: str | int) -> dict:
    """Load guest order state from Redis, falling back safely on missing or corrupt JSON."""
    if not str(chat_id or "").strip() or not str(conversation_id or "").strip():
        return default_guest_state()

    key = _state_cache_key(chat_id, conversation_id)
    raw = frappe.cache().get_value(key)
    if not raw:
        return default_guest_state()

    parsed = raw
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="replace")
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError) as exc:
            log_exception("AIOS Guest State Parse", exc=exc, context=key)
            frappe.cache().delete_value(key)
            return default_guest_state()

    if not isinstance(parsed, dict):
        log_exception("AIOS Guest State Invalid Type", context=f"{key}: {type(parsed).__name__}")
        frappe.cache().delete_value(key)
        return default_guest_state()

    merged = default_guest_state()
    for field_key in merged:
        if field_key in parsed:
            merged[field_key] = deepcopy(parsed[field_key])
    if not isinstance(merged.get("items"), list):
        merged["items"] = []
    if merged.get("doctype") not in {"Sales Order", "Quotation"}:
        merged["doctype"] = "Sales Order"
    if merged.get("step") not in {"idle", "collecting", "awaiting_disambiguation", "awaiting_confirmation"}:
        merged["step"] = "idle"
    if merged.get("mode") not in {"new", "revise"}:
        merged["mode"] = "new"
    merged["payment_method"] = "Cash" if merged["doctype"] == "Sales Order" else None
    return merged


def save_guest_state(chat_id: str | int, conversation_id: str | int, state: dict) -> None:
    """Persist guest order state in Redis with 1-hour sliding TTL."""
    if not str(chat_id or "").strip() or not str(conversation_id or "").strip():
        return
    key = _state_cache_key(chat_id, conversation_id)
    payload = default_guest_state()
    for field_key in payload:
        if field_key in state:
            payload[field_key] = deepcopy(state[field_key])
    payload["updated_at"] = now_datetime().isoformat()
    frappe.cache().set_value(
        key,
        json.dumps(payload, default=str),
        expires_in_sec=GUEST_STATE_TTL_SECONDS,
    )


def reset_guest_state(chat_id: str | int, conversation_id: str | int) -> None:
    """Clear guest order state for (chat_id, conversation_id) on /start or /clear."""
    if not str(chat_id or "").strip() or not str(conversation_id or "").strip():
        return
    frappe.cache().delete_value(_state_cache_key(chat_id, conversation_id))


def _sanitize_trace_entry(entry: dict) -> dict:
    """Strip raw customer PII from trace entry and replace with boolean presence flags."""
    clean = deepcopy(entry) if isinstance(entry, dict) else {}
    if "has_name" not in clean:
        clean["has_name"] = bool(str(clean.get("customer_name") or "").strip())
    if "has_mobile" not in clean:
        clean["has_mobile"] = bool(str(clean.get("mobile_no") or "").strip())
    if "has_address" not in clean:
        clean["has_address"] = bool(str(clean.get("address") or "").strip())
    for pii_key in _PII_FIELDS:
        clean.pop(pii_key, None)
    clean.setdefault("timestamp", now_datetime().isoformat())
    return clean


def get_guest_flow_trace(conversation_id: str | int) -> list[dict]:
    """Read sanitized guest state machine trace entries from Redis."""
    if not str(conversation_id or "").strip():
        return []
    key = _trace_cache_key(conversation_id)
    raw = frappe.cache().get_value(key)
    if not raw:
        return []
    parsed = raw
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="replace")
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError) as exc:
            log_exception("AIOS Guest Trace Parse", exc=exc, context=key)
            frappe.cache().delete_value(key)
            return []
    if not isinstance(parsed, list):
        log_exception("AIOS Guest Trace Invalid Type", context=f"{key}: {type(parsed).__name__}")
        frappe.cache().delete_value(key)
        return []
    return [row for row in parsed if isinstance(row, dict)]


def record_guest_flow_trace(conversation_id: str | int, entry: dict) -> None:
    """Append a sanitized trace entry into the 7-day capped ring buffer."""
    if not str(conversation_id or "").strip():
        return
    key = _trace_cache_key(conversation_id)
    entries = get_guest_flow_trace(conversation_id)
    entries.append(_sanitize_trace_entry(entry))
    if len(entries) > GUEST_TRACE_MAX_ENTRIES:
        entries = entries[-GUEST_TRACE_MAX_ENTRIES:]
    frappe.cache().set_value(
        key,
        json.dumps(entries, default=str),
        expires_in_sec=GUEST_TRACE_TTL_SECONDS,
    )


def _atomic_claim_once(key: str, ttl_seconds: int) -> bool:
    """Klaim kunci sekali-pakai secara atomik (SET NX EX) untuk mencegah race TOCTOU."""
    cache = frappe.cache()
    return bool(cache.set(cache.make_key(key), "1", nx=True, ex=ttl_seconds))
