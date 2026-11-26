"""Whitelisted API endpoints for Stage 1 Sales proactive insights & Desk heartbeat."""

from __future__ import annotations

import frappe
from frappe.utils import getdate, nowdate

from aios_v1.lib.error_utils import log_exception
from aios_v1.lib.sales_proactive import (
    DETECTOR_KEYS,
    INSIGHT_LOG_DOCTYPE,
    SALES_BRANCH,
    default_detector_settings,
    get_detector_settings,
    is_sales_branch_active,
    record_desk_heartbeat,
    run_daily_sales_proactive_scan,
    run_detector_scheduler_dispatch,
)


def _require_authenticated_user() -> str:
    user = getattr(frappe.session, "user", None)
    if not user or user == "Guest":
        frappe.throw("Autentikasi diperlukan.", frappe.PermissionError)
    return str(user)


def _assert_sales_active() -> None:
    """Pertahanan berlapis: menyembunyikan tab bukan pengaman (D7/D11).

    Jadwal detektor Sales tidak bisa dibaca atau ditulis saat cabang Sales
    dimatikan untuk site ini.
    """
    if not is_sales_branch_active():
        frappe.throw(
            "Cabang Sales tidak aktif untuk client ini.",
            frappe.PermissionError,
        )


def _assert_admin_or_owner(user: str) -> None:
    if user == "Administrator":
        return
    roles = set(frappe.get_roles(user))
    if not (roles & {"System Manager", "AIOS Admin", "AIOS Client Owner"}):
        frappe.throw("Hanya admin atau owner yang dapat memicu pemindaian proaktif manual.", frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def trigger_sales_proactive_scan() -> dict:
    """Manual trigger (Admin/Owner) equivalent to Get Alerts for Today for live verification."""
    user = _require_authenticated_user()
    _assert_admin_or_owner(user)
    try:
        return run_daily_sales_proactive_scan()
    except Exception as exc:
        log_exception("AIOS Sales Proactive Manual Trigger", exc=exc, context=f"user={user}")
        frappe.throw("Pemindaian proaktif Sales gagal dijalankan. Silakan periksa Error Log.")


@frappe.whitelist(methods=["POST"])
def heartbeat() -> dict:
    """Lightweight Desk presence ping (no LLM, no AI token cost)."""
    user = _require_authenticated_user()
    ts = record_desk_heartbeat(user)
    return {"status": "ok", "timestamp": ts}


@frappe.whitelist()
def get_unread_sales_insights() -> dict:
    """Return unread Desk proactive insight count and latest sales conversation id for current user."""
    user = _require_authenticated_user()
    # D6/D7: cabang Sales mati -> badge dan riwayat Sales tidak ditampilkan.
    if not is_sales_branch_active():
        return {"unread_count": 0, "conversation_id": None}
    unread_count = frappe.db.count(
        INSIGHT_LOG_DOCTYPE,
        {
            "recipient_user": user,
            "status": "SENT_DESK",
            "is_read": 0,
        },
    )
    latest_conv = frappe.db.get_value(
        "AIOS Conversation",
        {"user": user, "branch": SALES_BRANCH, "is_archived": 0},
        "name",
        order_by="modified desc",
    )
    return {
        "unread_count": int(unread_count or 0),
        "conversation_id": str(latest_conv) if latest_conv else None,
    }


@frappe.whitelist(methods=["POST"])
def mark_sales_insights_read() -> dict:
    """Clear unread badge after user opens the Sales branch conversation."""
    user = _require_authenticated_user()
    unread_names = frappe.get_all(
        INSIGHT_LOG_DOCTYPE,
        filters={"recipient_user": user, "status": "SENT_DESK", "is_read": 0},
        pluck="name",
    )
    for name in unread_names:
        frappe.db.set_value(INSIGHT_LOG_DOCTYPE, name, "is_read", 1)
    if unread_names and not frappe.flags.in_test:
        frappe.db.commit()
    return {"status": "ok", "marked": len(unread_names)}


@frappe.whitelist()
def get_detector_schedules() -> dict:
    """Return per-detector schedules for the Insight Proaktif settings tab (K9)."""
    _require_authenticated_user()
    _assert_sales_active()
    rows = get_detector_settings()
    if not rows:
        rows = default_detector_settings()
    return {
        "detectors": [
            {
                "detector_key": str(row.get("detector_key") or ""),
                "label": str(row.get("label") or ""),
                "enabled": int(row.get("enabled") or 0),
                "frequency": str(row.get("frequency") or "daily"),
                "run_hour": int(row.get("run_hour") or 0),
                "day_of_week": str(row.get("day_of_week") or ""),
            }
            for row in rows
        ],
        "frequencies": ["daily", "weekly", "monthly"],
        "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    }


@frappe.whitelist(methods=["POST"])
def save_detector_schedules(detectors=None) -> dict:
    """Persist per-detector schedules so Desk can change them without deploy (K9)."""
    user = _require_authenticated_user()
    _assert_sales_active()
    _assert_admin_or_owner(user)
    try:
        payload = frappe.parse_json(detectors) if isinstance(detectors, str) else detectors
        if not isinstance(payload, list) or not payload:
            frappe.throw("Daftar detektor wajib diisi.", frappe.ValidationError)

        doc = frappe.get_single("AIOS Proactive Detector Setting")
        doc.set("detectors", [])
        for row in payload:
            if not isinstance(row, dict):
                frappe.throw("Setiap baris detektor harus berupa object.", frappe.ValidationError)
            key = str(row.get("detector_key") or "").strip()
            if key not in DETECTOR_KEYS:
                frappe.throw(f"Detektor tidak dikenal: {key}", frappe.ValidationError)
            doc.append(
                "detectors",
                {
                    "detector_key": key,
                    "label": str(row.get("label") or key),
                    "enabled": 1 if int(row.get("enabled") or 0) else 0,
                    "frequency": str(row.get("frequency") or "daily"),
                    "run_hour": int(row.get("run_hour") or 0),
                    "day_of_week": str(row.get("day_of_week") or ""),
                },
            )
        doc.flags.ignore_permissions = True
        doc.save(ignore_permissions=True)
        return {"status": "ok", "saved": len(payload)}
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception("AIOS Detector Schedule Save", exc=exc, context=f"user={user}")
        frappe.throw("Jadwal detektor gagal disimpan. Silakan periksa Error Log.")


@frappe.whitelist()
def list_insight_log_entries(insight_date=None, rule_key=None) -> dict:
    """Daftar Insight Log untuk tautan "Lihat semua temuan" di ringkasan
    (Ten 22 Nov 16:22): terfilter insight_date + rule_key (opsional) +
    recipient_user = sesi yang sedang login."""
    user = _require_authenticated_user()
    try:
        # D7: cabang Sales mati -> daftar riwayat proaktif Sales tidak ditampilkan.
        if not is_sales_branch_active():
            return {"entries": [], "total": 0}
        raw_date = str(insight_date or "").strip() or nowdate()
        target_date = str(getdate(raw_date))
        filters = {
            "recipient_user": user,
            "insight_date": target_date,
        }
        if rule_key and str(rule_key).strip():
            filters["rule_key"] = str(rule_key).strip()
        rows = frappe.get_all(
            INSIGHT_LOG_DOCTYPE,
            filters=filters,
            fields=[
                "name",
                "rule_key",
                "reference_doctype",
                "reference_name",
                "insight_date",
                "status",
                "channel",
                "conversation",
                "reason",
                "creation",
            ],
            order_by="creation desc",
            limit_page_length=200,
        )
        return {"entries": rows, "total": len(rows)}
    except frappe.AuthenticationError:
        raise
    except Exception as exc:
        log_exception(
            "AIOS Insight Log List", exc=exc, context=f"user={user}; date={insight_date}"
        )
        frappe.throw("Daftar insight proaktif gagal dimuat. Silakan periksa Error Log.")


@frappe.whitelist(methods=["POST"])
def run_detector_dispatch_now() -> dict:
    """Manual 'jalankan sekarang' for the scheduler dispatcher (admin/owner only)."""
    user = _require_authenticated_user()
    _assert_admin_or_owner(user)
    try:
        return run_detector_scheduler_dispatch()
    except Exception as exc:
        log_exception("AIOS Detector Dispatch Manual", exc=exc, context=f"user={user}")
        frappe.throw("Dispatcher detektor gagal dijalankan. Silakan periksa Error Log.")
