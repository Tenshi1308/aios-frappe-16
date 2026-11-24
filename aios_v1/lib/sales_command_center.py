"""Domain logic for Sales Command Center KPIs, 12-month sales series, briefing, and actions."""

from __future__ import annotations

import calendar
import copy
from datetime import date, datetime, timedelta

SUPPORTED_CARD_PERIODS = frozenset(
    {"current_month", "previous_month", "rolling_90d", "prev_rolling_90d"}
)
SUPPORTED_CARD_CALCULATORS = frozenset({"quotation_conversion_90d"})
COMMAND_CENTER_CACHE_TTL_SECONDS = 180
DAILY_RULE_KEYS = frozenset({"quotation_followup", "so_fulfillment", "delivered_unbilled"})
ALLOWED_ACTION_GROUPS = frozenset({"all", "daily", "analytic"})
DEFAULT_ACTIONS_GROUP = "all"
DEFAULT_ACTIONS_PAGE = 1
DEFAULT_ACTIONS_PAGE_SIZE = 20
MAX_ACTIONS_PAGE_SIZE = 100

_MONTH_ABBR = ("", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
_TRANSACTION_DOCTYPE_TO_MODULE = {
    "Quotation": "quotation",
    "Sales Order": "sales_order",
    "Sales Invoice": "sales_invoice",
}
_REF_DOCTYPE_TO_MODULE = {
    **_TRANSACTION_DOCTYPE_TO_MODULE,
    "Delivery Note": "delivery_note",
    "Customer": "customer",
}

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


def _command_center_cache_key(company_id: str, currency: str, ref_today: date) -> str:
    return f"aios:sales_command_center:{company_id}:{currency.strip().upper()}:{ref_today.isoformat()}"


def _finding_amount(finding: dict) -> float:
    raw = finding.get("base_grand_total")
    if raw is None:
        raw = finding.get("amount")
    return round(float(raw or 0.0), 2)


def build_monthly_sales_series(
    company_id: str,
    months: int = 12,
    today: date | None = None,
) -> list[dict]:
    """Return chronological 12-month net Sales Invoice totals (including returns) with zero-fill."""
    if not isinstance(company_id, str) or not company_id.strip():
        raise ValueError("company_id wajib diisi.")
    month_count = int(months)
    if month_count < 1:
        raise ValueError("months harus >= 1.")

    import frappe

    ref_today = _coerce_date(today)
    end_index = ref_today.year * 12 + (ref_today.month - 1)
    slots: list[tuple[int, int, str]] = []
    for offset in range(month_count - 1, -1, -1):
        yr, mo0 = divmod(end_index - offset, 12)
        mo = mo0 + 1
        slots.append((yr, mo, f"{yr:04d}-{mo:02d}"))

    start_yr, start_mo, _ = slots[0]
    start_dt = date(start_yr, start_mo, 1)
    end_dt = date(ref_today.year, ref_today.month, calendar.monthrange(ref_today.year, ref_today.month)[1])

    rows = frappe.get_list(
        "Sales Invoice",
        fields=["posting_date", "base_grand_total"],
        filters={
            "docstatus": 1,
            "company": company_id,
            "posting_date": ["between", [str(start_dt), str(end_dt)]],
        },
        limit=0,
    )

    totals_by_month: dict[str, float] = {}
    for row in rows:
        posting_raw = row.get("posting_date")
        if not posting_raw:
            continue
        posting_dt = _coerce_date(posting_raw)
        key = f"{posting_dt.year:04d}-{posting_dt.month:02d}"
        totals_by_month[key] = totals_by_month.get(key, 0.0) + float(row.get("base_grand_total") or 0.0)

    return [
        {
            "month": month_key,
            "label": f"{_MONTH_ABBR[mo]} {yr % 100:02d}",
            "total": round(totals_by_month.get(month_key, 0.0), 2),
        }
        for yr, mo, month_key in slots
    ]


def _resolve_action_target(finding: dict) -> dict:
    """Resolve a proactive finding to a document or module-filter navigation target."""
    rule_key = str(finding.get("rule_key") or "").strip()
    ref_doctype = str(finding.get("reference_doctype") or "").strip()
    ref_name = str(finding.get("reference_name") or finding.get("name") or "").strip()

    if "::" in ref_name:
        left, _right = ref_name.split("::", 1)
        left = left.strip()
        if not left:
            raise ValueError(f"Composite reference_name tidak valid: {ref_name!r}")
        if rule_key == "pricing_discount_anomaly" and ref_doctype in _TRANSACTION_DOCTYPE_TO_MODULE:
            return {
                "kind": "document",
                "module": _TRANSACTION_DOCTYPE_TO_MODULE[ref_doctype],
                "name": left,
            }
        return {
            "kind": "module_filter",
            "module": "sales_invoice",
            "filters": {"party": left},
        }

    if (
        rule_key == "transaction_anomaly"
        and str(finding.get("anomaly_kind") or "").strip() == "disabled_customer"
        and ref_doctype == "Customer"
        and ref_name
    ):
        return {
            "kind": "module_filter",
            "module": "sales_invoice",
            "filters": {"party": ref_name},
        }

    module_key = _REF_DOCTYPE_TO_MODULE.get(ref_doctype)
    if not module_key or not ref_name:
        raise ValueError(
            f"Target tindakan tidak dapat dipetakan: doctype={ref_doctype!r}, name={ref_name!r}"
        )
    return {
        "kind": "document",
        "module": module_key,
        "name": ref_name,
    }


def _build_action_items(findings: list[dict]) -> list[dict]:
    from aios_v1.lib import sales_proactive

    label_map = dict(sales_proactive._DETECTOR_LABELS)
    items: list[dict] = []
    for finding in findings:
        rule_key = str(finding.get("rule_key") or "").strip()
        ref_doctype = str(finding.get("reference_doctype") or "").strip()
        ref_name = str(finding.get("reference_name") or finding.get("name") or "").strip()
        priority_group = "daily" if rule_key in DAILY_RULE_KEYS else "analytic"
        formatted_timing = sales_proactive._format_finding_timing(finding)
        timing = formatted_timing if formatted_timing != "-" else str(finding.get("timing") or "-")

        items.append(
            {
                "id": f"{rule_key}:{ref_doctype}:{ref_name}",
                "rule_key": rule_key,
                "rule_label": label_map.get(rule_key, rule_key),
                "priority_group": priority_group,
                "reference_doctype": ref_doctype,
                "reference_name": ref_name,
                "customer_name": str(finding.get("customer_name") or "-"),
                "amount": _finding_amount(finding),
                "timing": timing,
                "summary": str(finding.get("summary") or ""),
                "is_demo": bool(finding.get("is_demo") or sales_proactive._is_demo_row(finding)),
                "target": _resolve_action_target(finding),
            }
        )

    items.sort(
        key=lambda item: (
            0 if item["priority_group"] == "daily" else 1,
            -item["amount"],
            item["rule_key"],
            item["reference_name"],
        )
    )
    seen_ids: dict[str, int] = {}
    for item in items:
        base_id = item["id"]
        count = seen_ids.get(base_id, 0)
        seen_ids[base_id] = count + 1
        if count > 0:
            item["id"] = f"{base_id}:{count}"
    return items


def _build_deterministic_briefing(
    findings: list[dict],
    monthly_sales: list[dict],
    currency: str = "IDR",
) -> dict:
    """Summarize 8-detector findings and monthly sales deterministically (zero LLM)."""
    from aios_v1.lib import sales_proactive
    from aios_v1.lib.draft_manager import _format_currency_amount

    label_map = dict(sales_proactive._DETECTOR_LABELS)
    detector_counts: list[dict] = []
    for rule_key, label in sales_proactive._DETECTOR_LABELS:
        group = [f for f in findings if str(f.get("rule_key") or "") == rule_key]
        if not group:
            continue
        detector_counts.append(
            {
                "rule_key": rule_key,
                "label": label,
                "count": len(group),
                "total_value": round(sum(_finding_amount(f) for f in group), 2),
            }
        )

    detector_counts.sort(
        key=lambda row: (
            0 if row["rule_key"] in DAILY_RULE_KEYS else 1,
            -row["total_value"],
            -row["count"],
            row["rule_key"],
        )
    )

    daily_findings = [f for f in findings if str(f.get("rule_key") or "") in DAILY_RULE_KEYS]
    analytic_findings = [f for f in findings if str(f.get("rule_key") or "") not in DAILY_RULE_KEYS]

    if findings:
        headline = (
            f"{len(findings)} temuan Sales perlu perhatian "
            f"({len(daily_findings)} tindakan harian, {len(analytic_findings)} sinyal analitik)."
        )
    else:
        headline = "Operasional Sales terkendali — belum ada temuan mendesak saat ini."

    highlights: list[str] = []
    if monthly_sales:
        latest = monthly_sales[-1]
        latest_text = _format_currency_amount(latest["total"], currency)
        if len(monthly_sales) >= 2:
            prev = monthly_sales[-2]
            delta = compute_delta_percent(latest["total"], prev["total"])
            if delta is not None:
                direction = "naik" if delta >= 0 else "turun"
                highlights.append(
                    f"Penjualan {latest['label']}: {latest_text} ({direction} {abs(delta):.2f}% dibanding {prev['label']})."
                )
            else:
                highlights.append(f"Penjualan {latest['label']}: {latest_text}.")
        else:
            highlights.append(f"Penjualan {latest['label']}: {latest_text}.")

    if daily_findings:
        daily_total = sum(_finding_amount(f) for f in daily_findings)
        highlights.append(
            f"Prioritas harian: {len(daily_findings)} dokumen senilai {_format_currency_amount(daily_total, currency)}."
        )
    if analytic_findings:
        analytic_total = sum(_finding_amount(f) for f in analytic_findings)
        highlights.append(
            f"Sinyal analitik: {len(analytic_findings)} temuan senilai {_format_currency_amount(analytic_total, currency)}."
        )

    ranked_findings = sorted(
        findings,
        key=lambda f: (
            0 if str(f.get("rule_key") or "") in DAILY_RULE_KEYS else 1,
            -_finding_amount(f),
            str(f.get("name") or ""),
        ),
    )
    for finding in ranked_findings[:3]:
        rule_key = str(finding.get("rule_key") or "")
        label = label_map.get(rule_key, rule_key)
        customer_name = str(finding.get("customer_name") or "-")
        amount_text = _format_currency_amount(_finding_amount(finding), currency)
        highlights.append(f"Sorotan {label}: {customer_name} ({amount_text}).")

    return {
        "headline": headline,
        "highlights": highlights,
        "detector_counts": detector_counts,
        "note": "Pemberitahuan proaktif saja; tidak ada draf yang dibuat otomatis.",
    }


def _latest_proactive_scan_at() -> str | None:
    import frappe

    from aios_v1.lib.sales_proactive import INSIGHT_LOG_DOCTYPE

    if not frappe.db.exists("DocType", INSIGHT_LOG_DOCTYPE):
        return None
    rows = frappe.get_list(
        INSIGHT_LOG_DOCTYPE,
        fields=["creation"],
        filters={"status": ["in", ["SENT_DESK", "SENT_TELEGRAM"]]},
        order_by="creation desc",
        limit=1,
    )
    if not rows or not rows[0].get("creation"):
        return None
    creation = rows[0]["creation"]
    return creation.isoformat() if hasattr(creation, "isoformat") else str(creation)


def normalize_action_group(group: str | None = DEFAULT_ACTIONS_GROUP) -> str:
    """Validate and normalize action group filter ('all', 'daily', 'analytic')."""
    if group is None:
        return DEFAULT_ACTIONS_GROUP
    if not isinstance(group, str):
        raise ValueError("Parameter group tidak valid.")
    normalized = group.strip().lower() or DEFAULT_ACTIONS_GROUP
    if normalized not in ALLOWED_ACTION_GROUPS:
        raise ValueError("Parameter group tidak valid.")
    return normalized


def normalize_action_pagination(
    page=DEFAULT_ACTIONS_PAGE,
    page_size=DEFAULT_ACTIONS_PAGE_SIZE,
) -> tuple[int, int]:
    """Parse and clamp 1-based action pagination parameters matching desktop list caps."""
    if isinstance(page, bool) or isinstance(page_size, bool):
        raise ValueError("Nomor halaman tidak valid.")
    try:
        page_value = int(page)
        page_size_value = int(page_size)
    except (TypeError, ValueError) as exc:
        raise ValueError("Nomor halaman tidak valid.") from exc
    return max(1, page_value), min(MAX_ACTIONS_PAGE_SIZE, max(1, page_size_value))


def paginate_command_actions(
    actions: list[dict],
    *,
    group: str | None = DEFAULT_ACTIONS_GROUP,
    page=DEFAULT_ACTIONS_PAGE,
    page_size=DEFAULT_ACTIONS_PAGE_SIZE,
) -> dict:
    """Filter cached sorted action items by priority group and slice the requested page."""
    group_norm = normalize_action_group(group)
    page_value, page_size_value = normalize_action_pagination(page, page_size)

    daily_actions = [item for item in actions if item.get("priority_group") == "daily"]
    analytic_actions = [item for item in actions if item.get("priority_group") != "daily"]
    actions_counts = {
        "all": len(actions),
        "daily": len(daily_actions),
        "analytic": len(analytic_actions),
    }
    if group_norm == "daily":
        filtered = daily_actions
    elif group_norm == "analytic":
        filtered = analytic_actions
    else:
        filtered = actions

    total = len(filtered)
    start = (page_value - 1) * page_size_value
    total_pages = (total + page_size_value - 1) // page_size_value if total > 0 else 0
    return {
        "actions": copy.deepcopy(filtered[start : start + page_size_value]),
        "actions_group": group_norm,
        "actions_total": total,
        "actions_page": page_value,
        "actions_page_size": page_size_value,
        "actions_total_pages": total_pages,
        "actions_counts": actions_counts,
    }


def get_sales_command_center_payload(
    company_id: str,
    currency: str,
    force_refresh: bool = False,
    today: date | None = None,
    company_name: str | None = None,
    group: str | None = DEFAULT_ACTIONS_GROUP,
    page=DEFAULT_ACTIONS_PAGE,
    page_size=DEFAULT_ACTIONS_PAGE_SIZE,
) -> dict:
    """Build or serve cached (180s) read-only Sales Command Center payload with action pagination."""
    if not isinstance(company_id, str) or not company_id.strip():
        raise ValueError("company_id wajib diisi.")
    if not isinstance(currency, str) or not currency.strip():
        raise ValueError("currency wajib diisi.")

    group_norm = normalize_action_group(group)
    page_value, page_size_value = normalize_action_pagination(page, page_size)

    import frappe
    from frappe.utils import now_datetime

    from aios_v1.lib import sales_proactive

    currency_norm = currency.strip().upper()
    ref_today = _coerce_date(today)
    use_cache = today is None
    cache_key = _command_center_cache_key(company_id, currency_norm, ref_today)
    if use_cache and not force_refresh:
        cached = frappe.cache.get_value(cache_key)
        if isinstance(cached, dict) and cached.get("company", {}).get("currency") == currency_norm:
            result = copy.deepcopy(cached)
            result["cached"] = True
            if company_name:
                result.setdefault("company", {})["name"] = company_name
            result.update(
                paginate_command_actions(
                    result.get("actions") or [],
                    group=group_norm,
                    page=page_value,
                    page_size=page_size_value,
                )
            )
            return result

    monthly_sales = build_monthly_sales_series(company_id, months=12, today=ref_today)
    findings = sales_proactive.scan_all_sales_detectors(company=company_id, today=ref_today)
    actions = _build_action_items(findings)
    briefing = _build_deterministic_briefing(findings, monthly_sales, currency=currency_norm)
    resolved_name = (
        company_name
        or frappe.db.get_value("Company", company_id, "company_name")
        or company_id
    )

    payload = {
        "company": {"id": company_id, "name": resolved_name, "currency": currency_norm},
        "generated_at": now_datetime().isoformat(),
        "cached": False,
        "last_proactive_scan_at": _latest_proactive_scan_at(),
        "monthly_sales": monthly_sales,
        "briefing": briefing,
        "actions": actions,
    }
    if use_cache:
        frappe.cache.set_value(
            cache_key,
            copy.deepcopy(payload),
            expires_in_sec=COMMAND_CENTER_CACHE_TTL_SECONDS,
        )
    payload.update(
        paginate_command_actions(
            actions,
            group=group_norm,
            page=page_value,
            page_size=page_size_value,
        )
    )
    return payload
