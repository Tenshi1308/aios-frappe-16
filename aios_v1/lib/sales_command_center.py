"""Domain logic for Sales Command Center KPIs (period resolution & quotation conversion)."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta

SUPPORTED_CARD_PERIODS = frozenset(
    {"current_month", "previous_month", "rolling_90d", "prev_rolling_90d"}
)
SUPPORTED_CARD_CALCULATORS = frozenset({"quotation_conversion_90d"})

_STATUS_FALLBACK_WEIGHT = {
    "Ordered": 1.0,
    "Partially Ordered": 0.5,
}


def _coerce_date(value: date | datetime | str | None) -> date:
    if value is None:
        import frappe
        from frappe.utils import getdate, nowdate

        return getdate(nowdate())
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value.strip())
    raise ValueError(f"Tanggal tidak valid: {value!r}")


def resolve_period_bounds(period: str, today: date | None = None) -> tuple[date, date]:
    """Return inclusive (start_date, end_date) bounds for a supported period key."""
    ref_today = _coerce_date(today)

    if period == "current_month":
        last_day = calendar.monthrange(ref_today.year, ref_today.month)[1]
        return (ref_today.replace(day=1), ref_today.replace(day=last_day))

    if period == "previous_month":
        prev_end = ref_today.replace(day=1) - timedelta(days=1)
        return (prev_end.replace(day=1), prev_end)

    if period == "rolling_90d":
        return (ref_today - timedelta(days=89), ref_today)

    if period == "prev_rolling_90d":
        return (ref_today - timedelta(days=179), ref_today - timedelta(days=90))

    raise ValueError(f"Periode kartu tidak dikenal: {period!r}")


def compute_delta_percent(current_value: float, previous_value: float) -> float | None:
    """Return percentage change vs previous_value, or None when previous_value is zero."""
    prev = float(previous_value)
    if prev == 0.0:
        return None
    return round(((float(current_value) - prev) / abs(prev)) * 100.0, 2)


def _classify_quotation_window(
    company_id: str,
    start_dt: date,
    end_dt: date,
    ref_today: date,
) -> dict:
    import frappe

    rows = frappe.get_list(
        "Quotation",
        fields=["name", "status", "valid_till", "transaction_date"],
        filters={
            "docstatus": 1,
            "company": company_id,
            "transaction_date": ["between", [str(start_dt), str(end_dt)]],
        },
        limit=0,
    )

    full_success = 0
    partial_success = 0
    no_conversion = 0
    pending_count = 0
    decided_rows: list[dict] = []

    for row in rows:
        status = str(row.get("status") or "")
        if status == "Ordered":
            full_success += 1
            decided_rows.append(row)
        elif status == "Partially Ordered":
            partial_success += 1
            decided_rows.append(row)
        elif status in {"Open", "Replied"}:
            valid_till_raw = row.get("valid_till")
            if valid_till_raw and _coerce_date(valid_till_raw) < ref_today:
                no_conversion += 1
                decided_rows.append(row)
            else:
                pending_count += 1
        else:
            no_conversion += 1
            decided_rows.append(row)

    decided_count = full_success + partial_success + no_conversion
    value = round(((full_success + partial_success) / decided_count) * 100.0, 2) if decided_count > 0 else 0.0
    return {
        "value": value,
        "full_success": full_success,
        "partial_success": partial_success,
        "no_conversion": no_conversion,
        "pending_count": pending_count,
        "decided_rows": decided_rows,
    }


def _compute_qty_conversion(company_id: str, window: dict) -> tuple[float | None, str]:
    import frappe

    decided_rows = window["decided_rows"]
    if not decided_rows:
        return None, "status_fallback"

    decided_names = [row["name"] for row in decided_rows]
    decided_name_set = set(decided_names)

    q_items = frappe.get_list(
        "Quotation Item",
        parent_doctype="Quotation",
        fields=["name", "parent", "qty"],
        filters={"parent": ["in", decided_names]},
        limit=0,
    )
    quoted_qty_by_qtn: dict[str, float] = {}
    q_item_ids_by_qtn: dict[str, set[str]] = {}
    for row in q_items:
        parent = row.get("parent")
        if not parent:
            continue
        quoted_qty_by_qtn[parent] = quoted_qty_by_qtn.get(parent, 0.0) + float(row.get("qty") or 0.0)
        if row.get("name"):
            q_item_ids_by_qtn.setdefault(parent, set()).add(row["name"])

    total_quoted_qty = sum(quoted_qty_by_qtn.values())

    so_items = frappe.get_list(
        "Sales Order Item",
        parent_doctype="Sales Order",
        fields=["parent", "prevdoc_docname", "quotation_item", "qty"],
        filters={"docstatus": 1, "prevdoc_docname": ["in", decided_names]},
        limit=0,
    )
    so_parents = sorted({row["parent"] for row in so_items if row.get("parent")})
    valid_so_parents = (
        set(
            frappe.get_list(
                "Sales Order",
                filters={"docstatus": 1, "company": company_id, "name": ["in", so_parents]},
                pluck="name",
                limit=0,
            )
        )
        if so_parents
        else set()
    )

    total_ordered_qty = 0.0
    for row in so_items:
        if row.get("parent") not in valid_so_parents:
            continue
        qtn_name = row.get("prevdoc_docname")
        if qtn_name not in decided_name_set:
            continue
        q_item_id = row.get("quotation_item")
        valid_ids = q_item_ids_by_qtn.get(qtn_name)
        if q_item_id and valid_ids and q_item_id not in valid_ids:
            continue
        total_ordered_qty += float(row.get("qty") or 0.0)

    if total_ordered_qty > 0.0:
        if total_quoted_qty <= 0.0:
            return None, "sales_order_item"
        return round((total_ordered_qty / total_quoted_qty) * 100.0, 2), "sales_order_item"

    if (window["full_success"] + window["partial_success"]) == 0:
        return 0.0, "status_fallback"

    if total_quoted_qty > 0.0:
        fallback_qty = sum(
            quoted_qty_by_qtn.get(row["name"], 0.0)
            * _STATUS_FALLBACK_WEIGHT.get(str(row.get("status") or ""), 0.0)
            for row in decided_rows
        )
        return round((fallback_qty / total_quoted_qty) * 100.0, 2), "status_fallback"

    fallback_sum = sum(
        100.0 * _STATUS_FALLBACK_WEIGHT.get(str(row.get("status") or ""), 0.0)
        for row in decided_rows
    )
    return round(fallback_sum / len(decided_rows), 2), "status_fallback"


def compute_quotation_conversion(company_id: str, today: date | None = None) -> dict:
    """Compute 90-day quotation conversion rate, 3-status breakdown, and qty conversion."""
    if not isinstance(company_id, str) or not company_id.strip():
        raise ValueError("company_id wajib diisi.")

    ref_today = _coerce_date(today)
    cur_start, cur_end = resolve_period_bounds("rolling_90d", ref_today)
    prev_start, prev_end = resolve_period_bounds("prev_rolling_90d", ref_today)

    cur_window = _classify_quotation_window(company_id, cur_start, cur_end, ref_today)
    prev_window = _classify_quotation_window(company_id, prev_start, prev_end, ref_today)
    qty_conversion_percent, qty_source = _compute_qty_conversion(company_id, cur_window)

    return {
        "value": cur_window["value"],
        "delta_percent": compute_delta_percent(cur_window["value"], prev_window["value"]),
        "previous_value": prev_window["value"],
        "breakdown": {
            "full_success": cur_window["full_success"],
            "partial_success": cur_window["partial_success"],
            "no_conversion": cur_window["no_conversion"],
            "pending_count": cur_window["pending_count"],
            "qty_conversion_percent": qty_conversion_percent,
            "qty_source": qty_source,
        },
    }
