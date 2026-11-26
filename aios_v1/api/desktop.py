"""Read-only whitelisted API for Ekasa Desk modules."""

import builtins
import json
from copy import deepcopy
from datetime import date, datetime
from functools import wraps

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.sessions import get_csrf_token
from frappe.utils import format_datetime, now_datetime
from frappe.utils.scheduler import is_scheduler_inactive

from aios_v1.lib.branch_activation import get_proactive_branches
from aios_v1.lib.desktop_domains import (
    get_domain_catalog,
    get_domain_definition,
    get_domain_keys,
)
from aios_v1.lib.desktop_modules import (
    get_module_branch,
    get_module_catalog,
    get_module_definition,
    get_module_detail_spec,
    get_module_presets,
    resolve_preset_to_module_filters,
)
from aios_v1.lib.error_utils import log_exception, sanitize_text
from aios_v1.lib.sales_command_center import (
    compute_delta_percent,
    compute_quotation_conversion,
    get_sales_command_center_payload,
    normalize_action_group,
    resolve_period_bounds,
)
from aios_v1.lib.tool_registry import _resolve_allowed_company
from aios_v1.permissions import ERP_CLIENT_DOCTYPES
from aios_v1.plugin_manager.registry import get_public_branches

DEFAULT_PAGE_SIZE = 20
DEFAULT_COMMAND_ACTIONS_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
DEFAULT_SEARCH_LIMIT = 20
MAX_SEARCH_LIMIT = 100
RESET_JOB_METHOD = "aios_v1.services.usage.reset_daily_counters"
_ALLOWED_FILTER_KEYS = frozenset({"date_from", "date_to", "status", "party", "name", "q", "preset"})
_THEME_OPTIONS = ("Automatic", "Light", "Dark")
_ALLOWED_THEMES = frozenset(_THEME_OPTIONS)
HANDOFF_MODE_DEFAULT = "confirm"
_HANDOFF_MODE_OPTIONS = ("confirm", "auto")
_HANDOFF_MODE_ALLOWED = frozenset(_HANDOFF_MODE_OPTIONS)
_HANDOFF_DEFAULT_KEY = "aios_handoff_mode"
BRAND_DEFAULT = "finto"
_BRAND_OPTIONS = ("finto", "ekasa")
_BRAND_ALLOWED = frozenset(_BRAND_OPTIONS)
_BRAND_DEFAULT_KEY = "aios_desk_brand"
MAX_COMPANY_PERSONA_LENGTH = 2000


def get_user_handoff_mode(user: str | None = None) -> str:
    """Read per-user handoff mode preference via Frappe Defaults; defaults to 'confirm'."""
    target = (user or getattr(frappe.session, "user", None) or "").strip()
    if not target or target == "Guest":
        return HANDOFF_MODE_DEFAULT
    raw = frappe.defaults.get_user_default(_HANDOFF_DEFAULT_KEY, user=target)
    return raw if raw in _HANDOFF_MODE_ALLOWED else HANDOFF_MODE_DEFAULT


def get_user_brand(user: str | None = None) -> str:
    """Read per-user desk brand preference via Frappe Defaults; defaults to 'finto'."""
    target = (user or getattr(frappe.session, "user", None) or "").strip()
    if not target or target == "Guest":
        return BRAND_DEFAULT
    raw = frappe.defaults.get_user_default(_BRAND_DEFAULT_KEY, user=target)
    return raw if raw in _BRAND_ALLOWED else BRAND_DEFAULT


def _safe_api_errors(method_name: str):
    """Whitelist the final wrapper and keep internal errors in Error Log."""

    def decorate(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
                raise
            except Exception as exc:
                log_exception(
                    "AIOS Desktop API",
                    exc=exc,
                    context=method_name,
                    defer_insert=True,
                )
                frappe.throw("Data modul tidak dapat dimuat. Coba lagi nanti.", frappe.ValidationError)

        # Frappe records callable objects in its whitelist registry. Register
        # the safe wrapper itself so the HTTP route cannot reference an
        # unregistered outer callable.
        return frappe.whitelist(methods=["GET"])(wrapped)

    return decorate


def _require_active_client() -> tuple[str, dict]:
    user = getattr(frappe.session, "user", None)
    if not user or user == "Guest":
        frappe.throw("Belum login.", frappe.AuthenticationError)
    try:
        session_obj = frappe.local.session_obj
    except AttributeError as exc:
        log_exception(
            "AIOS Desktop Session",
            exc=exc,
            context="desktop API memerlukan sesi HTTP Frappe",
            defer_insert=True,
        )
        frappe.throw("Sesi tidak valid. Silakan login kembali.", frappe.AuthenticationError)
    if session_obj is None:
        try:
            raise AttributeError("session_obj")
        except AttributeError as exc:
            log_exception(
                "AIOS Desktop Session",
                exc=exc,
                context="desktop API memerlukan sesi HTTP Frappe",
                defer_insert=True,
            )
        frappe.throw("Sesi tidak valid. Silakan login kembali.", frappe.AuthenticationError)
    if user == "Administrator":
        frappe.throw("Akses ditolak.", frappe.PermissionError)

    roles = set(frappe.get_roles(user))
    if "AIOS Client" not in roles:
        frappe.throw("Akses ditolak.", frappe.PermissionError)

    user_state = frappe.db.get_value("User", user, ["full_name", "aios_status", "enabled"], as_dict=True)
    if not user_state or user_state.aios_status != "Active" or not user_state.enabled:
        frappe.throw("Akun belum aktif.", frappe.AuthenticationError)
    return user, user_state


def _company_context() -> dict:
    company_id = _resolve_allowed_company()
    if not company_id:
        log_exception("AIOS Desktop Company", context="Company aktif tidak terkonfigurasi.")
        frappe.throw("Company aktif belum dikonfigurasi.", frappe.ValidationError)

    company = frappe.db.get_value(
        "Company", company_id, ["company_name", "default_currency"], as_dict=True
    )
    if not company:
        log_exception("AIOS Desktop Company", context="Company aktif tidak ditemukan.")
        frappe.throw("Company aktif belum dikonfigurasi.", frappe.ValidationError)
    if not company.default_currency:
        log_exception("AIOS Desktop Currency", context="Company aktif tidak memiliki default_currency.")
        frappe.throw("Mata uang company aktif belum dikonfigurasi.", frappe.ValidationError)

    return {
        "id": company_id,
        "name": company.company_name or company_id,
        "currency": company.default_currency,
    }


def _definition(module_key: str, doctype: str | None = None) -> dict:
    module = get_module_definition(module_key)
    if not module:
        if get_module_branch(module_key):
            # Gap 2 (Batch B): modul ada di katalog tetapi cabangnya tidak
            # aktif untuk site ini — tolak dengan pesan yang jelas, bukan
            # "tidak ditemukan", sebelum _public_module dipanggil.
            frappe.throw("Modul ini tidak aktif untuk client ini.", frappe.ValidationError)
        frappe.throw("Modul tidak ditemukan.", frappe.ValidationError)
    if doctype is not None and doctype != module["doctype"]:
        frappe.throw("DocType tidak tersedia pada modul ini.", frappe.ValidationError)
    if module["doctype"] not in ERP_CLIENT_DOCTYPES:
        log_exception("AIOS Desktop Catalog", context="DocType modul di luar allowlist.")
        frappe.throw("Modul tidak dapat dimuat.", frappe.ValidationError)

    meta = frappe.get_meta(module["doctype"])
    allowed_fields = set(meta.get_valid_columns())
    declared_fields = {column["field"] for column in module["columns"]}
    declared_fields.update(module["search_fields"])
    declared_fields.add(module["order_field"])
    for filter_definition in module["filter_fields"].values():
        declared_fields.add(filter_definition["field"])
    for card in module["cards"]:
        declared_fields.add(card["field"])
        declared_fields.update(card["filters"])
    declared_fields.update(module["base_filters"])
    for preset_spec in get_module_presets(module["key"]).values():
        if preset_spec.get("date_field"):
            declared_fields.add(preset_spec["date_field"])
        declared_fields.update(preset_spec.get("filters") or {})
    detail_spec = get_module_detail_spec(module["key"])
    if detail_spec:
        declared_fields.update(item["field"] for item in detail_spec["fields"])
        if detail_spec.get("items_doctype"):
            item_columns = set(frappe.get_meta(detail_spec["items_doctype"]).get_valid_columns())
            declared_item_fields = {col["field"] for col in detail_spec["items_columns"]}
            if not declared_item_fields.issubset(item_columns):
                log_exception(
                    "AIOS Desktop Catalog",
                    context=f"Field detail item tidak valid untuk {detail_spec['items_doctype']}.",
                )
                frappe.throw("Modul tidak dapat dimuat.", frappe.ValidationError)
    if not declared_fields.issubset(allowed_fields):
        log_exception(
            "AIOS Desktop Catalog",
            context=f"Field katalog tidak valid untuk {module['doctype']}.",
        )
        frappe.throw("Modul tidak dapat dimuat.", frappe.ValidationError)
    return module


def _escape_like(value: str) -> str:
    """Escape backslash dan wildcard SQL LIKE (`%`, `_`) agar diperlakukan literal."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _read_filter_query(module: dict, value) -> tuple[dict, list[list]]:
    if value in (None, ""):
        supplied = {}
    elif isinstance(value, str):
        try:
            supplied = json.loads(value)
        except (TypeError, ValueError) as exc:
            log_exception("AIOS Desktop Filters", exc=exc)
            frappe.throw("Filter tidak valid.", frappe.ValidationError)
    else:
        supplied = value

    if not isinstance(supplied, dict):
        frappe.throw("Filter harus berupa object.", frappe.ValidationError)
    if any(key not in _ALLOWED_FILTER_KEYS for key in supplied):
        frappe.throw("Filter tidak diizinkan.", frappe.ValidationError)

    filters = {}
    or_filters: list[list] = []
    if "preset" in supplied and supplied["preset"] not in (None, ""):
        raw_preset = supplied["preset"]
        if not isinstance(raw_preset, str):
            frappe.throw("Nilai filter tidak valid.", frappe.ValidationError)
        preset_key = raw_preset.strip()
        if preset_key:
            presets = get_module_presets(module["key"])
            preset_spec = presets.get(preset_key)
            if not preset_spec:
                frappe.throw("Preset filter tidak tersedia pada modul ini.", frappe.ValidationError)
            filters.update(deepcopy(preset_spec.get("filters") or {}))
            if preset_spec.get("period") and preset_spec.get("date_field"):
                start_dt, end_dt = resolve_period_bounds(preset_spec["period"])
                filters[preset_spec["date_field"]] = ["between", [str(start_dt), str(end_dt)]]

    if "q" in supplied and supplied["q"] not in (None, ""):
        raw_q = supplied["q"]
        if not isinstance(raw_q, str):
            frappe.throw("Nilai filter tidak valid.", frappe.ValidationError)
        q_text = raw_q.strip()
        if q_text:
            search_fields = module.get("search_fields") or ()
            if not search_fields:
                frappe.throw("Filter pencarian tidak tersedia pada modul ini.", frappe.ValidationError)
            escaped_q = _escape_like(q_text)
            or_filters = [[field, "like", f"%{escaped_q}%"] for field in search_fields]

    preset_fields = frozenset(filters)
    allowed = module["filter_fields"]
    date_values = {}

    for key, raw in supplied.items():
        if key in {"preset", "q"}:
            continue
        if key not in allowed:
            frappe.throw("Filter tidak tersedia pada modul ini.", frappe.ValidationError)
        if raw in (None, ""):
            continue
        if not isinstance(raw, str):
            frappe.throw("Nilai filter tidak valid.", frappe.ValidationError)

        definition = allowed[key]
        if definition["field"] in preset_fields:
            frappe.throw("Filter tidak dapat digabung dengan preset aktif.", frappe.ValidationError)
        if key in {"date_from", "date_to"}:
            try:
                parsed = date.fromisoformat(raw)
            except ValueError as exc:
                log_exception("AIOS Desktop Date Filter", exc=exc)
                frappe.throw("Format tanggal filter tidak valid.", frappe.ValidationError)
            date_values[key] = (definition["field"], parsed.isoformat())
        elif definition["operator"] == "like":
            filters[definition["field"]] = ["like", f"%{_escape_like(raw)}%"]
        elif key == "status" and definition["operator"] == "=" and "," in raw:
            parts = [part.strip() for part in raw.split(",") if part.strip()]
            if len(parts) > 1:
                filters[definition["field"]] = ["in", parts]
            elif len(parts) == 1:
                filters[definition["field"]] = [definition["operator"], parts[0]]
        else:
            filters[definition["field"]] = [definition["operator"], raw]

    if "date_from" in date_values and "date_to" in date_values:
        field_from, val_from = date_values["date_from"]
        field_to, val_to = date_values["date_to"]
        if val_from > val_to:
            frappe.throw(
                "Rentang tanggal tidak valid. Tanggal mulai tidak boleh melebihi tanggal akhir.",
                frappe.ValidationError,
            )
        if field_from == field_to:
            filters[field_from] = ["between", [val_from, val_to]]
        else:
            filters[field_from] = [allowed["date_from"]["operator"], val_from]
            filters[field_to] = [allowed["date_to"]["operator"], val_to]
    elif "date_from" in date_values:
        field, val = date_values["date_from"]
        filters[field] = [allowed["date_from"]["operator"], val]
    elif "date_to" in date_values:
        field, val = date_values["date_to"]
        filters[field] = [allowed["date_to"]["operator"], val]

    return filters, or_filters


def _read_filters(module: dict, value) -> dict:
    return _read_filter_query(module, value)[0]


def _server_filters(module: dict, company_id: str, client_filters: dict | None = None) -> dict:
    filters = dict(module["base_filters"])
    meta = frappe.get_meta(module["doctype"])
    if meta.has_field("company"):
        filters["company"] = company_id
    elif module["group"] in {"Sales", "Finance"} and module["doctype"] not in {"Customer", "Supplier", "Item", "Item Price"}:
        log_exception("AIOS Desktop Company", context=f"DocType {module['doctype']} tanpa field company.")
        frappe.throw("Cakupan company tidak dapat dipastikan.", frappe.ValidationError)
    if client_filters:
        filters.update(client_filters)
    return filters


def _page_values(page, page_size) -> tuple[int, int]:
    try:
        page_value = int(page)
        page_size_value = int(page_size)
    except (TypeError, ValueError) as exc:
        log_exception("AIOS Desktop Pagination", exc=exc)
        frappe.throw("Nomor halaman tidak valid.", frappe.ValidationError)
    return max(1, page_value), min(MAX_PAGE_SIZE, max(1, page_size_value))


def _pagination_total(doctype: str, filters: dict, or_filters: list | None = None) -> int:
    kwargs: dict = {
        "fields": [{"COUNT": "*", "as": "total"}],
        "filters": filters,
        "limit_page_length": 1,
    }
    if or_filters:
        kwargs["or_filters"] = or_filters
    result = frappe.get_list(doctype, **kwargs)
    return int((result[0].get("total") if result else 0) or 0)


def _list_rows(module: dict, company_id: str, page, page_size, filters_value=None) -> tuple[list[dict], dict]:
    page_value, page_size_value = _page_values(page, page_size)
    user_filters, or_filters = _read_filter_query(module, filters_value)
    filters = _server_filters(module, company_id, user_filters)
    total = _pagination_total(module["doctype"], filters, or_filters=or_filters)
    list_kwargs: dict = {
        "fields": [column["field"] for column in module["columns"]],
        "filters": filters,
        "order_by": f"{module['order_field']} desc, name desc",
        "limit_start": (page_value - 1) * page_size_value,
        "limit_page_length": page_size_value,
    }
    if or_filters:
        list_kwargs["or_filters"] = or_filters
    rows = frappe.get_list(module["doctype"], **list_kwargs)
    pages = (total + page_size_value - 1) // page_size_value
    return [dict(row) for row in rows], {
        "page": page_value,
        "page_size": page_size_value,
        "total": total,
        "total_pages": pages,
    }


def _card_value(
    module: dict,
    card: dict,
    company_id: str,
    client_filters: dict | None = None,
    or_filters: list | None = None,
):
    filters = _server_filters(module, company_id, card["filters"])
    if client_filters and card.get("scope") != "site":
        filters.update(client_filters)
    aggregate = card["aggregate"].upper()
    field = card["field"]
    card_kwargs: dict = {
        "fields": [{aggregate: field, "as": "value"}],
        "filters": filters,
        "limit_page_length": 1,
    }
    if or_filters and card.get("scope") != "site":
        card_kwargs["or_filters"] = or_filters
    rows = frappe.get_list(module["doctype"], **card_kwargs)
    value = (rows[0].get("value") if rows else 0) or 0
    return {
        "key": card["key"],
        "label": card["label"],
        "value": value,
        "format": card["format"],
        "scope": card["scope"],
    }


def _cards(
    module: dict,
    company_id: str,
    currency: str,
    client_filters: dict | None = None,
    or_filters: list | None = None,
) -> list[dict]:
    cards = []
    for definition in module["cards"]:
        card = _card_value(module, definition, company_id, client_filters, or_filters=or_filters)
        if card["format"] == "currency":
            card["currency"] = currency
        cards.append(card)
    return cards


def _public_module(module: dict) -> dict:
    return next(item for item in get_module_catalog() if item["key"] == module["key"])


def _domain_definition(domain_key: str) -> dict:
    if not isinstance(domain_key, str) or not domain_key:
        frappe.throw("Bidang tidak tersedia.", frappe.ValidationError)
    definition = get_domain_definition(domain_key)
    if not definition or definition.get("status") != "active":
        frappe.throw("Bidang tidak tersedia.", frappe.ValidationError)
    # D8: domain yang cabangnya dimatikan tidak boleh dibuka lewat API langsung,
    # walau ikonnya sudah hilang dari desktop.
    if domain_key not in get_domain_keys():
        frappe.throw("Bidang ini tidak aktif untuk client ini.", frappe.ValidationError)
    for card in definition["cards"]:
        doctype = card["doctype"]
        if doctype not in ERP_CLIENT_DOCTYPES:
            log_exception("AIOS Desktop Catalog", context="DocType kartu bidang di luar allowlist.")
            frappe.throw("Bidang tidak tersedia.", frappe.ValidationError)
        meta = frappe.get_meta(doctype)
        allowed_fields = set(meta.get_valid_columns())
        card_fields = {card["field"], *card["filters"]}
        if card.get("date_field"):
            card_fields.add(card["date_field"])
        if not card_fields.issubset(allowed_fields):
            log_exception(
                "AIOS Desktop Catalog",
                context=f"Field kartu bidang tidak valid untuk {doctype}.",
            )
            frappe.throw("Bidang tidak tersedia.", frappe.ValidationError)
    return definition


def _query_domain_card_aggregate(doctype: str, aggregate: str, field: str, filters: dict):
    rows = frappe.get_list(
        doctype,
        fields=[{aggregate: field, "as": "value"}],
        filters=filters,
        limit=1,
    )
    return (rows[0].get("value") if rows else 0) or 0


def _build_domain_card_action(action_spec: dict | None) -> dict | None:
    if not action_spec:
        return None
    action = dict(action_spec)
    preset_key = action.get("preset")
    module_key = action.get("module")
    if isinstance(module_key, str) and isinstance(preset_key, str) and preset_key.strip():
        action["filters"] = resolve_preset_to_module_filters(module_key, preset_key.strip())
    return action


def _domain_card_value(card: dict, company_id: str, currency: str) -> dict:
    doctype = card["doctype"]
    base_filters = dict(card["filters"])
    meta = frappe.get_meta(doctype)
    if meta.has_field("company"):
        base_filters["company"] = company_id
    elif doctype not in {"Customer", "Supplier", "Item", "Item Price"}:
        log_exception("AIOS Desktop Company", context=f"DocType {doctype} tanpa field company.")
        frappe.throw("Cakupan company tidak dapat dipastikan.", frappe.ValidationError)

    calculator = card.get("calculator")
    if calculator == "quotation_conversion_90d":
        conv = compute_quotation_conversion(company_id)
        item = {
            "key": card["key"],
            "label": card["label"],
            "value": conv["value"],
            "format": card["format"],
            "delta_percent": conv["delta_percent"],
            "previous_value": conv["previous_value"],
            "breakdown": conv["breakdown"],
        }
        action = _build_domain_card_action(card.get("action"))
        if action:
            item["action"] = action
        return item
    if calculator:
        log_exception("AIOS Desktop Catalog", context=f"Calculator kartu tidak dikenal: {calculator}.")
        frappe.throw("Bidang tidak tersedia.", frappe.ValidationError)

    filters = dict(base_filters)
    date_field = card.get("date_field")
    period = card.get("period")
    if period and date_field:
        start_dt, end_dt = resolve_period_bounds(period)
        filters[date_field] = ["between", [str(start_dt), str(end_dt)]]

    aggregate = card["aggregate"].upper()
    field = card["field"]
    value = _query_domain_card_aggregate(doctype, aggregate, field, filters)
    item = {
        "key": card["key"],
        "label": card["label"],
        "value": value,
        "format": card["format"],
    }
    compare_period = card.get("compare_period")
    if compare_period and date_field:
        prev_start, prev_end = resolve_period_bounds(compare_period)
        prev_filters = dict(base_filters)
        prev_filters[date_field] = ["between", [str(prev_start), str(prev_end)]]
        previous_value = float(_query_domain_card_aggregate(doctype, aggregate, field, prev_filters))
        item["previous_value"] = previous_value
        item["delta_percent"] = compute_delta_percent(float(value), previous_value)
    if card["format"] == "currency":
        item["currency"] = currency
    action = _build_domain_card_action(card.get("action"))
    if action:
        item["action"] = action
    return item


def _domain_module_summaries(module_keys: tuple[str, ...], company_id: str) -> list[dict]:
    summaries = []
    for mod_key in module_keys:
        mod_def = _definition(mod_key)
        mod_filters = _server_filters(mod_def, company_id)
        row_count = _pagination_total(mod_def["doctype"], mod_filters)
        summaries.append(
            {
                "key": mod_def["key"],
                "label": mod_def["label"],
                "icon": mod_def["icon"],
                "row_count": row_count,
            }
        )
    return summaries


def _module_response(module: dict, company: dict, page, page_size, filters=None) -> dict:
    rows, pagination = _list_rows(module, company["id"], page, page_size, filters)
    doctype = {
        "doctype": module["doctype"],
        "label": module["label"],
        "columns": _public_module(module)["columns"],
    }
    user_filters, or_filters = _read_filter_query(module, filters)
    return {
        "module": _public_module(module),
        "cards": _cards(module, company["id"], company["currency"], user_filters, or_filters=or_filters),
        "doctypes": [doctype],
        "rows": rows,
        "pagination": pagination,
    }


@_safe_api_errors("desktop.bootstrap")
def bootstrap():
    user, user_state = _require_active_client()
    company = _company_context()
    return {
        "user": {"id": user, "name": user_state.full_name or user},
        "company": company,
        "agents": get_public_branches(),
        "domains": get_domain_catalog(),
        "modules": get_module_catalog(),
        "csrf_token": get_csrf_token(),
    }


def _parse_bool_flag(value, param_name: str = "force_refresh") -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes"}:
            return True
        if normalized in {"", "0", "false", "no"}:
            return False
    frappe.throw(f"Parameter {param_name} tidak valid.", frappe.ValidationError)


@_safe_api_errors("desktop.domain")
def domain(domain: str):
    _require_active_client()
    definition = _domain_definition(domain)
    company = _company_context()
    return {
        "domain": {
            "key": definition["key"],
            "label": definition["label"],
            "icon": definition["icon"],
            "color_token": definition["color_token"],
        },
        "company": company,
        "cards": [
            _domain_card_value(card, company["id"], company["currency"])
            for card in definition["cards"]
        ],
        "modules": _domain_module_summaries(definition["modules"], company["id"]),
    }


def _parse_action_group(value) -> str:
    if value is None:
        return "all"
    if not isinstance(value, str):
        frappe.throw("Parameter group tidak valid.", frappe.ValidationError)
    try:
        return normalize_action_group(value)
    except ValueError as exc:
        log_exception("AIOS Desktop Command Center", exc=exc, defer_insert=True)
        frappe.throw("Parameter group tidak valid.", frappe.ValidationError)


@_safe_api_errors("desktop.sales_command_center")
def sales_command_center(
    force_refresh=0,
    group="all",
    page=1,
    page_size=DEFAULT_COMMAND_ACTIONS_PAGE_SIZE,
):
    """Read-only cached Sales Command Center payload gated by active client & Sales branch."""
    _require_active_client()
    # Branch gate MUST run before reading company context or Redis cache.
    _domain_definition("sales")
    refresh = _parse_bool_flag(force_refresh, "force_refresh")
    group_norm = _parse_action_group(group)
    page_value, page_size_value = _page_values(page, page_size)
    company = _company_context()
    return get_sales_command_center_payload(
        company["id"],
        company["currency"],
        force_refresh=refresh,
        company_name=company["name"],
        group=group_norm,
        page=page_value,
        page_size=page_size_value,
    )


@_safe_api_errors("desktop.module")
def module(module: str, page=1, page_size=DEFAULT_PAGE_SIZE, filters=None):
    _require_active_client()
    definition = _definition(module)
    company = _company_context()
    return _module_response(definition, company, page, page_size, filters)


@_safe_api_errors("desktop.list")
def list(module: str, doctype: str, page=1, page_size=DEFAULT_PAGE_SIZE, filters=None):
    _require_active_client()
    definition = _definition(module, doctype)
    company = _company_context()
    rows, pagination = _list_rows(definition, company["id"], page, page_size, filters)
    user_filters, or_filters = _read_filter_query(definition, filters)
    return {
        "module": _public_module(definition),
        "doctype": definition["doctype"],
        "rows": rows,
        "pagination": pagination,
        "cards": _cards(definition, company["id"], company["currency"], user_filters, or_filters=or_filters),
    }


def _doc_matches_filter_condition(actual, expected) -> bool:
    if isinstance(expected, (builtins.list, tuple)) and len(expected) == 2:
        op, target = expected
        op_norm = str(op).strip().lower()
        if op_norm == "=":
            return actual == target
        if op_norm == "!=":
            return actual != target
        if op_norm == "in":
            return actual in target
        if op_norm == "not in":
            return actual not in target
        return False
    return actual == expected


def _doc_matches_base_filters(doc, base_filters: dict) -> bool:
    return all(_doc_matches_filter_condition(doc.get(field), expected) for field, expected in base_filters.items())


def _serialize_detail_value(value, field_format: str):
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if field_format == "boolean":
        if isinstance(value, str) and value.isdigit():
            return bool(int(value))
        return bool(value)
    if field_format in {"currency", "number", "percent"}:
        if value == "":
            return None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            log_exception("AIOS Desktop Document Value", exc=exc)
            return value
    return value


@_safe_api_errors("desktop.document")
def document(module: str, name: str):
    """Read-only whitelisted detail view for one document gated by branch, company, base_filters, and read permission."""
    _require_active_client()
    definition = _definition(module)
    doc_name = name.strip() if isinstance(name, str) else ""
    if not doc_name:
        frappe.throw("Nama dokumen wajib diisi.", frappe.ValidationError)

    detail_spec = get_module_detail_spec(definition["key"])
    if not detail_spec:
        frappe.throw("Rincian dokumen tidak tersedia pada modul ini.", frappe.ValidationError)

    company = _company_context()
    doctype = definition["doctype"]
    scoped_filters = _server_filters(definition, company["id"], {"name": doc_name})
    matched = frappe.get_list(
        doctype,
        fields=["name"],
        filters=scoped_filters,
        limit_page_length=1,
    )
    if not matched:
        frappe.throw("Dokumen tidak ditemukan atau tidak tersedia.", frappe.DoesNotExistError)

    doc = frappe.get_doc(doctype, doc_name)
    meta = frappe.get_meta(doctype)
    if meta.has_field("company") and (doc.get("company") or "") != company["id"]:
        frappe.throw("Dokumen tidak termasuk company aktif.", frappe.PermissionError)

    if not _doc_matches_base_filters(doc, definition["base_filters"]):
        frappe.throw("Dokumen tidak memenuhi syarat modul ini.", frappe.ValidationError)

    if not frappe.has_permission(doc, ptype="read"):
        frappe.throw("Akses dokumen ditolak.", frappe.PermissionError)

    fields_out = [
        {
            "key": spec["key"],
            "label": spec["label"],
            "value": _serialize_detail_value(doc.get(spec["field"]), spec["format"]),
            "format": spec["format"],
        }
        for spec in detail_spec["fields"]
    ]
    items_columns_out = [
        {k: col[k] for k in ("key", "label", "field", "format")}
        for col in detail_spec["items_columns"]
    ]
    items_out = []
    items_field = detail_spec.get("items_field")
    if items_field and items_columns_out:
        for row in doc.get(items_field) or []:
            items_out.append(
                {
                    col["field"]: _serialize_detail_value(row.get(col["field"]), col["format"])
                    for col in items_columns_out
                }
            )

    return {
        "module": _public_module(definition),
        "doctype": doctype,
        "name": doc.name,
        "company": company,
        "fields": fields_out,
        "items_columns": items_columns_out,
        "items": items_out,
    }


@_safe_api_errors("desktop.search")
def search(q: str, limit=DEFAULT_SEARCH_LIMIT):
    _require_active_client()
    company = _company_context()
    if not isinstance(q, str):
        frappe.throw("Kata pencarian tidak valid.", frappe.ValidationError)
    query = q.strip()
    if not query:
        return {"results": []}
    try:
        result_limit = min(MAX_SEARCH_LIMIT, max(1, int(limit)))
    except (TypeError, ValueError) as exc:
        log_exception("AIOS Desktop Search", exc=exc)
        frappe.throw("Batas pencarian tidak valid.", frappe.ValidationError)

    catalog = get_module_catalog()
    results = [
        {"type": "module", "module": item}
        for item in catalog
        if query.casefold() in item["label"].casefold() or query.casefold() in item["group"].casefold()
    ][:result_limit]

    for module_definition in map(lambda item: get_module_definition(item["key"]), catalog):
        remaining = result_limit - len(results)
        if remaining <= 0:
            break
        base_filters = _server_filters(module_definition, company["id"])
        pattern = f"%{_escape_like(query)}%"
        or_filters = [[field, "like", pattern] for field in module_definition["search_fields"]]
        rows = frappe.get_list(
            module_definition["doctype"],
            fields=[column["field"] for column in module_definition["columns"]],
            filters=base_filters,
            or_filters=or_filters,
            order_by=f"{module_definition['order_field']} desc, name desc",
            limit_page_length=remaining,
        )
        public_module = _public_module(module_definition)
        for row in rows:
            results.append(
                {
                    "type": "document",
                    "module": public_module,
                    "doctype": module_definition["doctype"],
                    "name": row.get("name"),
                    "row": dict(row),
                }
            )
    return {"results": results[:result_limit]}


def _site_quota() -> dict:
    raw_limit = frappe.db.get_single_value("AIOS Setting", "site_token_limit")
    raw_used = frappe.db.get_single_value("AIOS Setting", "site_tokens_used")
    limit = max(0, int(raw_limit or 0))
    used = max(0, int(raw_used or 0))
    if limit <= 0:
        return {
            "limit": limit,
            "used": used,
            "remaining": None,
            "percent_used": None,
        }
    return {
        "limit": limit,
        "used": used,
        "remaining": max(0, limit - used),
        "percent_used": round(used / limit * 100, 2),
    }


def _reset_status() -> dict:
    scheduler_active = not bool(is_scheduler_inactive(verbose=False))
    if not scheduler_active:
        return {
            "at": None,
            "at_label": None,
            "seconds_remaining": None,
            "source": "unknown",
            "scheduler_active": False,
        }

    job_name = frappe.db.get_value(
        "Scheduled Job Type",
        {"method": RESET_JOB_METHOD, "stopped": 0},
        "name",
    )
    if not job_name:
        return {
            "at": None,
            "at_label": None,
            "seconds_remaining": None,
            "source": "unknown",
            "scheduler_active": True,
        }

    job = frappe.get_doc("Scheduled Job Type", job_name)
    at = job.get_next_execution()
    if not at:
        return {
            "at": None,
            "at_label": None,
            "seconds_remaining": None,
            "source": "unknown",
            "scheduler_active": True,
        }

    seconds_remaining = max(0, int((at - now_datetime()).total_seconds()))
    return {
        "at": at.isoformat(),
        "at_label": format_datetime(at, "HH:mm"),
        "seconds_remaining": seconds_remaining,
        "source": "scheduled",
        "scheduler_active": True,
    }


@_safe_api_errors("desktop.settings")
def settings():
    user, user_state = _require_active_client()
    company = _company_context()
    persona = frappe.db.get_value("User", user, "aios_persona")
    raw_theme = frappe.db.get_value("User", user, "desk_theme")
    theme_value = raw_theme if raw_theme in _ALLOWED_THEMES else "Automatic"
    raw_persona = frappe.db.get_single_value("AIOS Setting", "company_context_persona")
    company_persona = (raw_persona or "").strip() if isinstance(raw_persona, str) else ""
    return {
        "profile": {
            "name": user_state.full_name or user,
            "persona": persona or None,
            "status": user_state.aios_status,
        },
        "company": company,
        "quota": _site_quota(),
        "reset": _reset_status(),
        "theme": {
            "value": theme_value,
            "options": [*_THEME_OPTIONS],
        },
        "company_context_persona": company_persona,
        # D11: bidang aktif yang punya proaktif; tab Insight Proaktif muncul
        # hanya selama daftar ini tidak kosong.
        "proactive_branches": get_proactive_branches(),
    }


@frappe.whitelist(methods=["POST"])
def save_company_persona(company_context_persona: str = ""):
    """Simpan konteks profil perusahaan ke AIOS Setting untuk AI Manager/Sub-Agents."""
    _require_active_client_owner()
    try:
        if not isinstance(company_context_persona, str):
            frappe.throw("Konteks perusahaan harus berupa teks.", frappe.ValidationError)

        cleaned = company_context_persona.strip()
        if len(cleaned) > MAX_COMPANY_PERSONA_LENGTH:
            frappe.throw("Konteks perusahaan maksimal 2.000 karakter.", frappe.ValidationError)

        frappe.db.set_single_value("AIOS Setting", "company_context_persona", cleaned)
        return {"company_context_persona": cleaned}
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception(
            "AIOS Desktop API",
            exc=exc,
            context="desktop.save_company_persona",
            defer_insert=True,
        )
        frappe.throw("Gagal menyimpan konteks perusahaan. Coba lagi nanti.", frappe.ValidationError)


@_safe_api_errors("desktop.conversation_settings")
def conversation_settings():
    """Get per-user conversation preferences (branch hand-off trigger mode)."""
    user, _ = _require_active_client()
    return {
        "handoff_mode": {
            "value": get_user_handoff_mode(user),
            "options": [*_HANDOFF_MODE_OPTIONS],
        }
    }


@frappe.whitelist(methods=["POST"])
def save_conversation_settings(handoff_mode: str = HANDOFF_MODE_DEFAULT):
    """Save per-user conversation preferences via official Frappe Defaults."""
    user, _ = _require_active_client()
    try:
        if not isinstance(handoff_mode, str) or handoff_mode.strip() not in _HANDOFF_MODE_ALLOWED:
            frappe.throw("Mode pindah cabang tidak valid.", frappe.ValidationError)
        cleaned = handoff_mode.strip()
        frappe.defaults.set_user_default(_HANDOFF_DEFAULT_KEY, cleaned, user=user)
        return {"handoff_mode": cleaned}
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception(
            "AIOS Desktop API",
            exc=exc,
            context="desktop.save_conversation_settings",
            defer_insert=True,
        )
        frappe.throw("Gagal menyimpan pengaturan percakapan. Coba lagi nanti.", frappe.ValidationError)


@_safe_api_errors("desktop.brand_settings")
def brand_settings():
    """Get per-user desk brand preferences ('finto' or 'ekasa')."""
    user, _ = _require_active_client()
    return {
        "brand": {
            "value": get_user_brand(user),
            "options": [*_BRAND_OPTIONS],
        }
    }


@frappe.whitelist(methods=["POST"])
def save_brand_settings(brand: str = BRAND_DEFAULT):
    """Save per-user desk brand preference via official Frappe Defaults."""
    user, _ = _require_active_client()
    try:
        if not isinstance(brand, str) or brand.strip() not in _BRAND_ALLOWED:
            frappe.throw("Pilihan desain tampilan tidak valid.", frappe.ValidationError)
        cleaned = brand.strip()
        frappe.defaults.set_user_default(_BRAND_DEFAULT_KEY, cleaned, user=user)
        return {"brand": cleaned}
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception(
            "AIOS Desktop API",
            exc=exc,
            context="desktop.save_brand_settings",
            defer_insert=True,
        )
        frappe.throw("Gagal menyimpan pengaturan desain tampilan. Coba lagi nanti.", frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=60, methods=["POST"], ip_based=True)
def log_client_error(message: str, context: str = "", stack: str = ""):
    """Catat error kritis klien ke DocType Error Log dengan laju dibatasi."""
    try:
        user = frappe.session.user if hasattr(frappe, "session") else None
        if not user or user == "Guest":
            frappe.throw(_("Masuk terlebih dahulu."), frappe.AuthenticationError)

        msg = (message or "").strip()
        if not msg:
            frappe.throw(_("Pesan error wajib diisi."), frappe.ValidationError)

        clean_message = msg[:500]
        clean_context = (context or "").strip()[:200]
        clean_stack = (stack or "").strip()[:4000]

        detail_parts = [clean_message]
        if clean_stack:
            detail_parts.append(clean_stack)
        detail_text = "\n\n".join(detail_parts)

        log_exception(
            title="AIOS Desk Client Error",
            context=clean_context or None,
            detail=detail_text,
        )
        return {"ok": True}
    except (frappe.AuthenticationError, frappe.RateLimitExceededError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception("AIOS Desk Client Error", exc=exc, context="log_client_error")
        frappe.throw(_("Permintaan gagal."), frappe.ValidationError)


_ALLOWED_STAFF_PERSONAS = frozenset({"executive", "finance", "sales", "accounting", "purchasing", "operations", "system"})


def _require_active_client_owner() -> tuple[str, dict]:
    user, user_state = _require_active_client()
    roles = set(frappe.get_roles(user))
    if "AIOS Client Owner" not in roles:
        frappe.throw("Hanya pemilik klien yang dapat mengelola penerima dan staf.", frappe.PermissionError)
    return user, user_state


def _record_owner_activity(subject: str) -> None:
    try:
        frappe.get_doc(
            {
                "doctype": "Activity Log",
                "user": frappe.session.user,
                "status": "Success",
                "subject": sanitize_text(subject)[:140],
            }
        ).insert(ignore_permissions=True, ignore_links=True)
    except Exception as exc:
        log_exception("AIOS Desktop Owner Activity", exc=exc, context="activity_log")


def _build_staff_and_recipients_payload() -> dict:
    from aios_v1.lib.connector.notify import get_channel_recipients
    from aios_v1.setup import count_active_client_users

    rows = frappe.db.sql(
        """
        SELECT DISTINCT u.name, u.full_name, u.aios_persona, u.aios_status, u.enabled, u.last_login, u.creation
        FROM `tabUser` u
        INNER JOIN `tabHas Role` r
            ON r.parent = u.name AND r.parenttype = 'User' AND r.role = 'AIOS Client'
        WHERE u.name NOT IN ('Administrator', 'Guest')
        ORDER BY u.creation ASC, u.name ASC
        """,
        as_dict=True,
    )

    users_payload = []
    has_explicit_receiver = False
    for r in rows:
        u_roles = set(frappe.get_roles(r.name))
        is_active = bool(r.enabled) and r.aios_status == "Active"
        is_receiver = ("AIOS Channel Receiver" in u_roles) and is_active
        is_owner = "AIOS Client Owner" in u_roles
        if is_receiver:
            has_explicit_receiver = True
        users_payload.append(
            {
                "user": r.name,
                "full_name": r.full_name or r.name,
                "persona": r.aios_persona or "executive",
                "status": r.aios_status or ("Active" if r.enabled else "Suspended"),
                "enabled": bool(r.enabled),
                "is_channel_receiver": is_receiver,
                "is_client_owner": is_owner,
                "has_logged_in": bool(r.last_login),
            }
        )

    effective_recipients = get_channel_recipients()
    max_users = int(frappe.db.get_single_value("AIOS Setting", "max_users") or 0)
    active_count = count_active_client_users()
    remaining_slots = max(0, max_users - active_count) if max_users > 0 else 0

    return {
        "users": users_payload,
        "effective_recipients": effective_recipients,
        "using_owner_fallback": bool(effective_recipients) and not has_explicit_receiver,
        "quota": {
            "active_users": active_count,
            "max_users": max_users,
            "remaining_slots": remaining_slots,
        },
    }


@_safe_api_errors("desktop.client_staff_and_recipients")
def client_staff_and_recipients():
    _require_active_client_owner()
    return _build_staff_and_recipients_payload()


@frappe.whitelist(methods=["POST"])
def set_channel_receiver(target_user: str, enabled: bool | int = True):
    _require_active_client_owner()
    try:
        target = (target_user or "").strip()
        if not target or target in ("Administrator", "Guest") or not frappe.db.exists("User", target):
            frappe.throw("Pengguna tidak ditemukan.", frappe.ValidationError)

        user_doc = frappe.get_doc("User", target)
        roles = {r.role for r in (user_doc.get("roles") or [])}
        if (
            "AIOS Client" not in roles
            or user_doc.get("aios_status") != "Active"
            or int(user_doc.get("enabled") or 0) != 1
        ):
            frappe.throw(
                "Hanya pengguna AIOS Client aktif yang dapat diatur sebagai penerima notifikasi.",
                frappe.ValidationError,
            )

        enable_flag = bool(int(enabled)) if isinstance(enabled, (int, str)) and str(enabled).isdigit() else bool(enabled)
        profiles = [r.role_profile for r in (user_doc.get("role_profiles") or [])]
        if "AIOS Client Profile" not in profiles:
            user_doc.append("role_profiles", {"role_profile": "AIOS Client Profile"})

        if enable_flag:
            if "AIOS Channel Receiver Profile" not in profiles:
                user_doc.append("role_profiles", {"role_profile": "AIOS Channel Receiver Profile"})
        else:
            user_doc.role_profiles = [
                r for r in (user_doc.get("role_profiles") or []) if r.role_profile != "AIOS Channel Receiver Profile"
            ]
            user_doc.roles = [
                r for r in (user_doc.get("roles") or []) if r.role != "AIOS Channel Receiver"
            ]

        user_doc.flags.ignore_permissions = True
        user_doc.flags.ignore_password_policy = True
        user_doc.save(ignore_permissions=True)

        action_label = "ditambahkan ke" if enable_flag else "dihapus dari"
        _record_owner_activity(f"AIOS Channel Receiver: {target} {action_label} penerima notifikasi")
        return _build_staff_and_recipients_payload()
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception("AIOS Desktop API", exc=exc, context="desktop.set_channel_receiver", defer_insert=True)
        frappe.throw("Gagal memperbarui penerima notifikasi. Coba lagi nanti.", frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def create_client_staff(email: str, full_name: str, persona: str = "sales"):
    _require_active_client_owner()
    try:
        from frappe.utils import validate_email_address

        from aios_v1.setup import _normalize_invitation_url, assert_within_max_users

        clean_email = validate_email_address((email or "").strip(), throw=True).lower()
        clean_name = (full_name or "").strip()
        clean_persona = (persona or "").strip().lower()

        if not clean_name or len(clean_name) > 140:
            frappe.throw("Nama lengkap staf wajib diisi (maksimal 140 karakter).", frappe.ValidationError)
        if clean_persona not in _ALLOWED_STAFF_PERSONAS:
            frappe.throw("Persona staf tidak valid.", frappe.ValidationError)
        if clean_email in ("administrator", "guest") or frappe.db.exists("User", clean_email):
            frappe.throw("Email sudah terdaftar di sistem.", frappe.ValidationError)

        assert_within_max_users()

        company_name = _company_context().get("name") or ""
        user_doc = frappe.get_doc(
            {
                "doctype": "User",
                "email": clean_email,
                "first_name": clean_name,
                "full_name": clean_name,
                "user_type": "Website User",
                "send_welcome_email": 0,
                "aios_persona": clean_persona,
                "aios_status": "Active",
                "aios_company_name": company_name,
                "enabled": 1,
                "roles": [{"role": "AIOS Client"}],
                "role_profiles": [{"role_profile": "AIOS Client Profile"}],
            }
        )
        user_doc.flags.ignore_permissions = True
        user_doc.flags.ignore_password_policy = True
        user_doc.insert(ignore_permissions=True)

        invitation_url = _normalize_invitation_url(user_doc._reset_password(send_email=False))
        _record_owner_activity(f"AIOS Staff Created: {clean_email} ({clean_persona})")

        payload = _build_staff_and_recipients_payload()
        return {
            "ok": True,
            "user": clean_email,
            "full_name": clean_name,
            "persona": clean_persona,
            "invitation_url": invitation_url,
            "quota": payload["quota"],
            "users": payload["users"],
        }
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception("AIOS Desktop API", exc=exc, context="desktop.create_client_staff", defer_insert=True)
        frappe.throw("Gagal menambahkan staf baru. Coba lagi nanti.", frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def set_client_staff_status(target_user: str, status: str):
    caller, _ = _require_active_client_owner()
    try:
        from aios_v1.setup import _normalize_invitation_url, assert_within_max_users

        target = (target_user or "").strip()
        if status not in ("Active", "Suspended"):
            frappe.throw("Status harus Active atau Suspended.", frappe.ValidationError)
        if not target or target in ("Administrator", "Guest") or not frappe.db.exists("User", target):
            frappe.throw("Pengguna tidak ditemukan.", frappe.ValidationError)
        if target == caller:
            frappe.throw("Pemilik klien tidak dapat menonaktifkan akunnya sendiri.", frappe.ValidationError)

        target_roles = set(frappe.get_roles(target))
        if "AIOS Client" not in target_roles:
            frappe.throw("Pengguna bukan anggota staf klien.", frappe.ValidationError)
        if "AIOS Client Owner" in target_roles:
            frappe.throw("Status akun pemilik klien tidak dapat diubah dari menu ini.", frappe.ValidationError)

        if status == "Active":
            assert_within_max_users(exclude_user=target)

        user_doc = frappe.get_doc("User", target)
        user_doc.aios_status = status
        user_doc.enabled = 1 if status == "Active" else 0
        if status == "Suspended":
            user_doc.role_profiles = [
                r for r in (user_doc.get("role_profiles") or []) if r.role_profile != "AIOS Channel Receiver Profile"
            ]
            user_doc.roles = [
                r for r in (user_doc.get("roles") or []) if r.role != "AIOS Channel Receiver"
            ]

        user_doc.flags.ignore_permissions = True
        user_doc.flags.ignore_password_policy = True
        user_doc.save(ignore_permissions=True)

        _record_owner_activity(f"AIOS Staff Status: {target} → {status}")
        return _build_staff_and_recipients_payload()
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception("AIOS Desktop API", exc=exc, context="desktop.set_client_staff_status", defer_insert=True)
        frappe.throw("Gagal mengubah status staf. Coba lagi nanti.", frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def regenerate_client_staff_invite(target_user: str):
    _require_active_client_owner()
    try:
        target = (target_user or "").strip()
        if not target or target in ("Administrator", "Guest") or not frappe.db.exists("User", target):
            frappe.throw("Pengguna tidak ditemukan.", frappe.ValidationError)

        target_roles = set(frappe.get_roles(target))
        if "AIOS Client" not in target_roles:
            frappe.throw("Pengguna bukan anggota staf klien.", frappe.ValidationError)

        user_doc = frappe.get_doc("User", target)
        if user_doc.get("aios_status") != "Active" or int(user_doc.get("enabled") or 0) != 1:
            frappe.throw(
                "Hanya staf berstatus Active yang dapat dibuatkan tautan undangan.",
                frappe.ValidationError,
            )
        if user_doc.get("last_login"):
            frappe.throw(
                "Staf ini sudah pernah masuk dan menyetel kata sandi.",
                frappe.ValidationError,
            )

        from aios_v1.setup import _normalize_invitation_url

        invitation_url = _normalize_invitation_url(user_doc._reset_password(send_email=False))
        _record_owner_activity(f"AIOS Staff Invite Regenerated: {target}")
        return {
            "ok": True,
            "user": target,
            "invitation_url": invitation_url,
        }
    except (frappe.AuthenticationError, frappe.PermissionError, frappe.ValidationError):
        raise
    except Exception as exc:
        log_exception("AIOS Desktop API", exc=exc, context="desktop.regenerate_client_staff_invite", defer_insert=True)
        frappe.throw("Gagal membuat ulang tautan undangan. Coba lagi nanti.", frappe.ValidationError)

