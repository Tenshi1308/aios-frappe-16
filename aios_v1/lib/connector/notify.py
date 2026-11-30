"""In-app notification for channel flags (docs/02 §2.4).

Reuses Frappe's own notification pipeline instead of inventing one:
`enqueue_create_notification` writes a `Notification Log` row (scoped to
`for_user` by Frappe's permission hooks) and `NotificationLog.after_insert`
publishes the realtime event and sends the email when the type allows it.

The bell is the contract; email is opportunistic (a client site may have no
outgoing Email Account, and `send_notification_email` then only logs).
"""

from __future__ import annotations

import json

import frappe

from aios_v1.lib.connector import linking, telegram_client
from aios_v1.lib.error_utils import log_exception

# A dedicated type keeps channel alerts separable from Desk mentions and lets
# users mute them through Notification Settings.
NOTIFICATION_TYPE = "AIOS Channel Alert"
ORDER_NOTIFY_COALESCE_WINDOW_SECONDS = 300


def ensure_notification_type() -> str | None:
    """Create the notification type and seed per-user preferences (idempotent)."""
    if not frappe.db.exists("DocType", "Notification Type"):
        log_exception("AIOS Connector Notification", context="DocType Notification Type tidak ada")
        return None
    try:
        if not frappe.db.exists("Notification Type", NOTIFICATION_TYPE):
            doc = frappe.new_doc("Notification Type")
            doc.type_name = NOTIFICATION_TYPE
            doc.enabled = 1
            doc.insert(ignore_permissions=True)
        elif not frappe.db.get_value("Notification Type", NOTIFICATION_TYPE, "enabled"):
            frappe.db.set_value("Notification Type", NOTIFICATION_TYPE, "enabled", 1)
    except Exception as exc:
        log_exception("AIOS Connector Notification Type", exc=exc)
        return None

    # Email is opt-in per type through the user's `email_notification_types`
    # table; without a row the type never emails. Seed it for every user.
    try:
        from frappe.desk.doctype.notification_type.notification_type import (
            seed_type_into_settings,
        )

        seed_type_into_settings(NOTIFICATION_TYPE)
    except Exception as exc:
        log_exception("AIOS Connector Notification Seed", exc=exc)
    return NOTIFICATION_TYPE


RECEIVER_ROLE = "AIOS Channel Receiver"
OWNER_ROLE = "AIOS Client Owner"
CLIENT_ROLE = "AIOS Client"


def _query_active_clients_with_role(role: str) -> list[str]:
    rows = frappe.db.sql(
        """
        SELECT DISTINCT u.name
        FROM `tabUser` u
        INNER JOIN `tabHas Role` r_target
            ON r_target.parent = u.name
           AND r_target.parenttype = 'User'
           AND r_target.role = %(role)s
        INNER JOIN `tabHas Role` r_client
            ON r_client.parent = u.name
           AND r_client.parenttype = 'User'
           AND r_client.role = %(client_role)s
        WHERE u.enabled = 1
          AND u.aios_status = 'Active'
          AND u.name NOT IN ('Administrator', 'Guest')
        ORDER BY u.creation ASC, u.name ASC
        """,
        {"role": role, "client_role": CLIENT_ROLE},
        as_dict=True,
    )
    return [r.name for r in rows]


def get_channel_recipients() -> list[str]:
    """Return active AIOS Client users with AIOS Channel Receiver role.

    Fallback (Keputusan #6): if none exist, return active AIOS Client users
    with AIOS Client Owner role. If still empty, return [].
    """
    receivers = _query_active_clients_with_role(RECEIVER_ROLE)
    if receivers:
        return receivers
    return _query_active_clients_with_role(OWNER_ROLE)


def _get_linked_telegram_targets(recipients: list[str]) -> list[tuple[str, str]]:
    """Filter channel recipients to non-system users with an active Telegram link."""
    targets: list[tuple[str, str]] = []
    seen_users: set[str] = set()
    seen_chats: set[str] = set()

    for user in recipients:
        if not user or user in ("Guest", "Administrator") or user in seen_users:
            continue
        seen_users.add(user)
        try:
            status = linking.get_link_status(user)
        except Exception as exc:
            log_exception("AIOS Connector Employee Link Lookup", exc=exc, context=f"user={user}")
            continue
        if not status or not status.get("linked"):
            continue
        chat_id = str(status.get("external_thread_id") or "").strip()
        if not chat_id or chat_id in seen_chats:
            continue
        seen_chats.add(chat_id)
        targets.append((user, chat_id))
    return targets


def _format_flag_telegram_message(flag) -> str:
    """Format concise plain-text Telegram alert for a conversation flag."""
    label = (
        getattr(flag, "label", None) or getattr(flag, "rule_key", None) or "Percakapan perlu dicek"
    ).strip()
    severity = (getattr(flag, "severity", None) or "").strip()
    excerpt = (getattr(flag, "excerpt", None) or "").strip()
    if len(excerpt) > 160:
        excerpt = excerpt[:157].rstrip() + "..."

    lines = [f"Flag Percakapan Baru: {label}"]
    if severity:
        lines.append(f"Tingkat: {severity}")
    if excerpt:
        lines.append(f"Ringkasan: {excerpt}")
    lines.append("Silakan buka Peringatan Kanal di Ekasa Desk untuk meninjau.")
    return "\n".join(lines)


def _format_order_draft_telegram_message(draft, target_doctype: str, customer_label: str) -> str:
    """Format concise plain-text Telegram alert for a new order draft."""
    draft_ref = (getattr(draft, "name", None) or "-").strip()
    lines = [
        f"Draf Pesanan Baru ({target_doctype})",
        f"No. Draf: {draft_ref}",
        f"Pemesan: {customer_label}",
        "Silakan buka Peringatan Kanal di Ekasa Desk untuk meninjau.",
    ]
    return "\n".join(lines)


def _format_order_draft_batch_telegram_message(customer_label: str, draft_ids: list[str]) -> str:
    """Format aggregated plain-text Telegram summary for multiple drafts from one chat."""
    draft_list = ", ".join(draft_ids)
    lines = [
        f"Beberapa Draf Pesanan Baru ({len(draft_ids)} draf dalam 5 menit terakhir)",
        f"Pemesan: {customer_label}",
        f"No. Draf: {draft_list}",
        "Draf berikutnya dari chat ini dalam jendela 5 menit tetap tercatat di Ekasa Desk tanpa push tambahan.",
        "Silakan buka Peringatan Kanal di Ekasa Desk untuk meninjau semua draf.",
    ]
    return "\n".join(lines)


def _order_notify_coalesce_key(chat_id: str | int) -> str:
    return f"aios_tg_order_notify_agg:{chat_id}"


def clear_order_notify_coalesce(chat_id: str | int) -> None:
    """Clear per-chat order draft Telegram notification coalescing state."""
    chat_str = str(chat_id or "").strip()
    if not chat_str:
        return
    frappe.cache().delete_value(_order_notify_coalesce_key(chat_str))


def _read_coalesce_state(key: str) -> dict | None:
    raw = frappe.cache().get_value(key)
    if not raw:
        return None
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return dict(parsed) if isinstance(parsed, dict) else None
        except (TypeError, ValueError) as exc:
            log_exception("AIOS Order Notify Coalesce Parse", exc=exc)
            return None
    return None


def _send_order_draft_telegram_notifications(
    recipients: list[str],
    draft,
    target_doctype: str,
    customer_label: str,
    thread: dict | None,
) -> None:
    """Send Telegram push per-chat using Opsi 2A (1st normal, 2nd summary, 3rd+ suppressed in 5 min)."""
    if not _get_linked_telegram_targets(recipients):
        return

    chat_id = str((thread or {}).get("external_thread_id") or "").strip()
    draft_ref = str(getattr(draft, "name", None) or "-").strip()
    if not chat_id:
        _send_telegram_to_linked_employees(
            recipients,
            _format_order_draft_telegram_message(draft, target_doctype, customer_label),
        )
        return

    cache = frappe.cache()
    key = _order_notify_coalesce_key(chat_id)
    state = _read_coalesce_state(key)
    if state is None:
        _send_telegram_to_linked_employees(
            recipients,
            _format_order_draft_telegram_message(draft, target_doctype, customer_label),
        )
        cache.set_value(
            key,
            json.dumps({"draft_ids": [draft_ref], "summary_sent": False}),
            expires_in_sec=ORDER_NOTIFY_COALESCE_WINDOW_SECONDS,
        )
        return

    draft_ids = [str(item) for item in (state.get("draft_ids") or []) if item]
    if draft_ref and draft_ref not in draft_ids:
        draft_ids.append(draft_ref)

    if not state.get("summary_sent"):
        _send_telegram_to_linked_employees(
            recipients,
            _format_order_draft_batch_telegram_message(customer_label, draft_ids),
        )
        cache.set_value(
            key,
            json.dumps({"draft_ids": draft_ids, "summary_sent": True}),
            expires_in_sec=ORDER_NOTIFY_COALESCE_WINDOW_SECONDS,
        )
        return

    cache.set_value(
        key,
        json.dumps({"draft_ids": draft_ids, "summary_sent": True}),
        expires_in_sec=ORDER_NOTIFY_COALESCE_WINDOW_SECONDS,
    )


def _send_telegram_to_linked_employees(recipients: list[str], message: str) -> None:
    """Best-effort Telegram push to linked channel recipients; never raises."""
    for user, chat_id in _get_linked_telegram_targets(recipients):
        try:
            sent = telegram_client.send_message(chat_id, message)
            if not sent:
                log_exception(
                    "AIOS Connector Employee Telegram Notify",
                    context=f"gagal kirim ke user={user}; chat_id={chat_id}",
                )
        except Exception as exc:
            log_exception(
                "AIOS Connector Employee Telegram Notify",
                exc=exc,
                context=f"user={user}; chat_id={chat_id}",
            )


def notify_flag(flag) -> bool:
    """Send in-app notifications (plus Telegram push to linked staff). Never raises."""
    try:
        from frappe.desk.doctype.notification_log.notification_log import (
            enqueue_create_notification,
        )

        recipients = get_channel_recipients()
        if not recipients:
            log_exception(
                "AIOS Connector Notification",
                context=f"flag={getattr(flag, 'name', None)}: tidak ada penerima aktif (AIOS Channel Receiver / AIOS Client Owner)",
            )
            return False

        enqueue_create_notification(
            recipients,
            {
                "type": NOTIFICATION_TYPE,
                "title": f"Percakapan perlu dicek: {flag.label or flag.rule_key}",
                "description": (
                    f"<p>{frappe.utils.escape_html(flag.excerpt or '')}</p>"
                    f"<p>Tingkat: {flag.severity}. Buka jendela percakapan untuk meninjau.</p>"
                ),
                "document_type": "AIOS Conversation Flag",
                "document_name": flag.name,
                "link": f"/flags/{flag.name}",
            },
            dedupe_on=["document_name"],
        )
        _send_telegram_to_linked_employees(recipients, _format_flag_telegram_message(flag))
        return True
    except Exception as exc:
        log_exception("AIOS Connector Notification", exc=exc, context=f"flag={flag.name}")
        return False


def notify_order_draft(draft, thread: dict | None = None) -> bool:
    """Send in-app notifications (plus Telegram push to linked staff) for an order draft. Never raises."""
    try:
        from frappe.desk.doctype.notification_log.notification_log import (
            enqueue_create_notification,
        )

        recipients = get_channel_recipients()
        if not recipients:
            log_exception(
                "AIOS Connector Order Notification",
                context="tidak ada penerima aktif (AIOS Channel Receiver / AIOS Client Owner)",
            )
            return False

        target_doctype = "Pesanan"
        if hasattr(draft, "payload") and draft.payload:
            try:
                parsed_payload = json.loads(draft.payload) if isinstance(draft.payload, str) else draft.payload
                target_doctype = parsed_payload.get("doctype") or "Pesanan"
            except (TypeError, ValueError) as exc:
                log_exception("AIOS Order Draft Payload Parse", exc=exc, context=str(getattr(draft, "name", "")))

        customer_label = ""
        if thread:
            customer_label = (thread.get("display_name") or "").strip()
            if not customer_label and thread.get("username"):
                customer_label = f"@{thread.get('username')}"
            if not customer_label and thread.get("external_thread_id"):
                customer_label = f"Chat ID {thread.get('external_thread_id')}"
        if not customer_label:
            customer_label = "Customer Telegram"

        creation_dt = getattr(draft, "creation", None) or frappe.utils.now_datetime()
        creation_str = frappe.utils.format_datetime(creation_dt)

        title = f"Draf Pesanan Baru: {target_doctype} - {customer_label}"
        description = (
            f"<p>Draf <b>{target_doctype}</b> baru dibuat oleh customer <b>{frappe.utils.escape_html(customer_label)}</b>.</p>"
            f"<p>Waktu dibuat: {creation_str}</p>"
            f"<p>Catatan customer mau beli yang menunggu tindak lanjut staf.</p>"
        )

        enqueue_create_notification(
            recipients,
            {
                "type": NOTIFICATION_TYPE,
                "title": title,
                "description": description,
                "document_type": "Pending Action Draft",
                "document_name": draft.name,
                "link": f"/desk#Form/Pending Action Draft/{draft.name}",
            },
            dedupe_on=["document_name"],
        )
        _send_order_draft_telegram_notifications(
            recipients,
            draft,
            target_doctype,
            customer_label,
            thread,
        )
        return True
    except Exception as exc:
        log_exception("AIOS Connector Order Notification", exc=exc, context=f"draft={getattr(draft, 'name', None)}")
        return False
