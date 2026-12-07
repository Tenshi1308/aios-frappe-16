"""Server-owned, read-only catalog for Ekasa Desk ERP domains (active and planned)."""

from copy import deepcopy

from aios_v1.lib.desktop_modules import MODULE_BRANCH_MAP, get_module_keys
from aios_v1.lib.sales_command_center import SUPPORTED_CARD_CALCULATORS, SUPPORTED_CARD_PERIODS
from aios_v1.permissions import ERP_CLIENT_DOCTYPES

_ALLOWED_CARD_FORMATS = frozenset({"number", "currency", "percent"})
_ALLOWED_CARD_AGGREGATES = frozenset({"sum", "count"})

_DOMAINS = (
    {
        "key": "sales",
        "label": "Sales",
        "icon": "tag",
        "color_token": "domain-sales",
        "status": "active",
        "modules": ("sales_invoice", "sales_order", "quotation", "delivery_note", "customer", "item", "item_price"),
        "cards": (
            {
                "key": "revenue_month",
                "label": "Invoice bulan ini",
                "aggregate": "sum",
                "doctype": "Sales Invoice",
                "field": "base_grand_total",
                "format": "currency",
                "filters": {"docstatus": 1},
                "date_field": "posting_date",
                "period": "current_month",
                "compare_period": "previous_month",
                "action": {"module": "sales_invoice", "preset": "current_month"},
            },
            {
                "key": "quotation_conversion",
                "label": "Konversi penawaran",
                "calculator": "quotation_conversion_90d",
                "doctype": "Quotation",
                "field": "name",
                "format": "percent",
                "filters": {"docstatus": 1},
                "action": {"module": "quotation", "preset": "converted_90d"},
            },
            {
                "key": "open_orders",
                "label": "Order terbuka",
                "aggregate": "count",
                "doctype": "Sales Order",
                "field": "name",
                "format": "number",
                "filters": {
                    "docstatus": 1,
                    "status": ["not in", ["Closed", "Completed"]],
                },
                "action": {"module": "sales_order", "preset": "open_orders"},
            },
            {
                "key": "pending_delivery",
                "label": "Pending kirim",
                "aggregate": "count",
                "doctype": "Sales Order",
                "field": "name",
                "format": "number",
                "filters": {
                    "docstatus": 1,
                    "per_delivered": ["<", 100],
                    "status": ["in", ["To Deliver and Bill", "To Deliver"]],
                },
                "action": {"module": "sales_order", "preset": "pending_delivery"},
            },
            {
                "key": "pending_billing",
                "label": "Pending tagih",
                "aggregate": "count",
                "doctype": "Delivery Note",
                "field": "name",
                "format": "number",
                "filters": {
                    "docstatus": 1,
                    "is_return": 0,
                    "per_billed": ["<", 100],
                    "status": ["not in", ["Closed", "Completed", "Return", "Return Issued"]],
                },
                "action": {"module": "delivery_note", "preset": "pending_billing"},
            },
            {
                "key": "receivable",
                "label": "Piutang outstanding",
                "aggregate": "sum",
                "doctype": "Sales Invoice",
                "field": "outstanding_amount",
                "format": "currency",
                "filters": {"docstatus": 1, "outstanding_amount": [">", 0]},
                "action": {"module": "sales_invoice", "preset": "unpaid"},
            },
        ),
    },
    {
        "key": "finance",
        "label": "Finance",
        "icon": "calc",
        "color_token": "domain-finance",
        "status": "active",
        "modules": ("purchase_invoice", "payment_entry", "supplier"),
        "cards": (
            {
                "key": "payable",
                "label": "Hutang outstanding",
                "aggregate": "sum",
                "doctype": "Purchase Invoice",
                "field": "outstanding_amount",
                "format": "currency",
                "filters": {"docstatus": 1, "outstanding_amount": [">", 0]},
            },
            {
                "key": "payments",
                "label": "Total pembayaran",
                "aggregate": "sum",
                "doctype": "Payment Entry",
                "field": "base_paid_amount",
                "format": "currency",
                "filters": {"docstatus": 1, "payment_type": ["in", ["Receive", "Pay"]]},
            },
            {
                "key": "journals",
                "label": "Jurnal tercatat",
                "aggregate": "count",
                "doctype": "Journal Entry",
                "field": "name",
                "format": "number",
                "filters": {"docstatus": 1},
            },
            {
                "key": "suppliers",
                "label": "Supplier aktif",
                "aggregate": "count",
                "doctype": "Supplier",
                "field": "name",
                "format": "number",
                "filters": {"disabled": 0},
            },
        ),
    },
    {
        "key": "inventory",
        "label": "Inventory",
        "icon": "box",
        "color_token": "domain-inventory",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "manufacturing",
        "label": "Manufacturing",
        "icon": "factory",
        "color_token": "domain-manufacturing",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "projects",
        "label": "Projects",
        "icon": "kanban",
        "color_token": "domain-projects",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "crm",
        "label": "CRM",
        "icon": "target",
        "color_token": "domain-crm",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "assets",
        "label": "Assets",
        "icon": "building",
        "color_token": "domain-assets",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "support",
        "label": "Support",
        "icon": "headset",
        "color_token": "domain-support",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "quality",
        "label": "Quality",
        "icon": "shield",
        "color_token": "domain-quality",
        "status": "planned",
        "modules": (),
        "cards": (),
    },
    {
        "key": "accounting",
        "label": "Accounting",
        "icon": "wallet",
        "color_token": "domain-accounting",
        "status": "active",
        "modules": ("journal_entry", "gl_entry", "account", "company"),
        "cards": (
            {
                "key": "journal_debit",
                "label": "Total debit jurnal",
                "aggregate": "sum",
                "doctype": "Journal Entry",
                "field": "total_debit",
                "format": "currency",
                "filters": {"docstatus": 1},
            },
            {
                "key": "gl_count",
                "label": "Entri GL tercatat",
                "aggregate": "count",
                "doctype": "GL Entry",
                "field": "name",
                "format": "number",
                "filters": {"is_cancelled": 0},
            },
            {
                "key": "gl_debit",
                "label": "Total debit",
                "aggregate": "sum",
                "doctype": "GL Entry",
                "field": "debit",
                "format": "currency",
                "filters": {"is_cancelled": 0},
            },
            {
                "key": "gl_credit",
                "label": "Total kredit",
                "aggregate": "sum",
                "doctype": "GL Entry",
                "field": "credit",
                "format": "currency",
                "filters": {"is_cancelled": 0},
            },
        ),
    },
    {
        "key": "purchasing",
        "label": "Purchasing",
        "icon": "cart",
        "color_token": "domain-purchasing",
        "status": "active",
        "modules": ("purchase_order", "purchase_receipt", "supplier_quotation"),
        "cards": (
            {
                "key": "po_count",
                "label": "Order pembelian terbit",
                "aggregate": "count",
                "doctype": "Purchase Order",
                "field": "name",
                "format": "number",
                "filters": {"docstatus": 1},
            },
            {
                "key": "po_total",
                "label": "Total order pembelian",
                "aggregate": "sum",
                "doctype": "Purchase Order",
                "field": "base_grand_total",
                "format": "currency",
                "filters": {"docstatus": 1},
            },
            {
                "key": "pr_count",
                "label": "Tanda terima terbit",
                "aggregate": "count",
                "doctype": "Purchase Receipt",
                "field": "name",
                "format": "number",
                "filters": {"docstatus": 1},
            },
            {
                "key": "pr_total",
                "label": "Total tanda terima",
                "aggregate": "sum",
                "doctype": "Purchase Receipt",
                "field": "base_grand_total",
                "format": "currency",
                "filters": {"docstatus": 1},
            },
            {
                "key": "sq_count",
                "label": "Penawaran supplier terbit",
                "aggregate": "count",
                "doctype": "Supplier Quotation",
                "field": "name",
                "format": "number",
                "filters": {"docstatus": 1},
            },
            {
                "key": "sq_total",
                "label": "Total penawaran supplier",
                "aggregate": "sum",
                "doctype": "Supplier Quotation",
                "field": "base_grand_total",
                "format": "currency",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "marketing",
        "label": "Marketing",
        "icon": "sparkle",
        "color_token": "domain-marketing",
        "status": "active",
        "modules": (),
        "cards": (),
    },
)


# D8: pemetaan eksplisit 1:1 untuk kunci yang beririsan antara katalog cabang
# (registry.BRANCHES) dan katalog domain. Domain ikut cabangnya. Domain tanpa
# padanan cabang (inventory, projects, crm, assets, support) tetap statis, dan
# cabang tanpa padanan domain (planning, hr, logistics, maintenance, material)
# tidak memengaruhi katalog ini.
DOMAIN_BRANCH_MAP = {
    "sales": "sales",
    "finance": "finance",
    "accounting": "accounting",
    "purchasing": "purchasing",
    "marketing": "marketing",
    "quality": "quality",
    "manufacturing": "manufacturing",
}


def _validate_domain_catalog(domains: tuple[dict, ...]) -> dict[str, dict]:
    known_modules = set(get_module_keys())
    seen_keys: set[str] = set()
    seen_tokens: set[str] = set()
    by_key: dict[str, dict] = {}

    for domain in domains:
        key = domain.get("key")
        color_token = domain.get("color_token")
        status = domain.get("status")
        if not key or key in seen_keys:
            raise RuntimeError(f"Desktop domain catalog has duplicate or empty key: {key!r}")
        if not color_token or color_token in seen_tokens:
            raise RuntimeError(f"Desktop domain catalog has duplicate or empty color_token: {color_token!r}")
        if status not in {"active", "planned"}:
            raise RuntimeError(f"Desktop domain {key!r} has invalid status: {status!r}")
        # Batch B: modul di domain berpasangan cabang wajib memetakan cabang
        # yang sama di `desktop_modules.MODULE_BRANCH_MAP`, agar gerbang katalog
        # modul dan gerbang domain tidak pernah berbeda keputusan (D8).
        expected_branch = DOMAIN_BRANCH_MAP.get(key)
        for module_key in domain.get("modules", ()):
            if module_key not in known_modules:
                raise RuntimeError(
                    f"Desktop domain {key!r} references unknown module {module_key!r}"
                )
            if expected_branch and MODULE_BRANCH_MAP.get(module_key) != expected_branch:
                raise RuntimeError(
                    f"Desktop domain {key!r} module {module_key!r} maps to branch "
                    f"{MODULE_BRANCH_MAP.get(module_key)!r}, expected {expected_branch!r}"
                )
        for card in domain.get("cards", ()):
            doctype = card.get("doctype")
            if doctype not in ERP_CLIENT_DOCTYPES:
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} uses DocType "
                    f"{doctype!r} outside ERP_CLIENT_DOCTYPES"
                )
            card_format = card.get("format")
            if card_format not in _ALLOWED_CARD_FORMATS:
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} has invalid format {card_format!r}"
                )
            calculator = card.get("calculator")
            if calculator is not None:
                if calculator not in SUPPORTED_CARD_CALCULATORS:
                    raise RuntimeError(
                        f"Desktop domain {key!r} card {card.get('key')!r} uses unknown calculator {calculator!r}"
                    )
            elif card.get("aggregate") not in _ALLOWED_CARD_AGGREGATES:
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} has invalid aggregate {card.get('aggregate')!r}"
                )
            date_field = card.get("date_field")
            if "date_field" in card and (not isinstance(date_field, str) or not date_field.strip()):
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} has invalid date_field {date_field!r}"
                )
            period = card.get("period")
            if period is not None and (period not in SUPPORTED_CARD_PERIODS or not date_field):
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} has invalid period config {period!r}"
                )
            compare_period = card.get("compare_period")
            if compare_period is not None and (
                compare_period not in SUPPORTED_CARD_PERIODS or not date_field or not period
            ):
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} has invalid compare_period config {compare_period!r}"
                )
            action = card.get("action")
            if action is not None and (
                not isinstance(action, dict) or action.get("module") not in known_modules
            ):
                raise RuntimeError(
                    f"Desktop domain {key!r} card {card.get('key')!r} has invalid action {action!r}"
                )
        seen_keys.add(key)
        seen_tokens.add(color_token)
        by_key[key] = domain

    return by_key


_DOMAINS_BY_KEY = _validate_domain_catalog(_DOMAINS)


def _branch_active(branch_key: str) -> bool:
    from aios_v1.lib.branch_activation import is_branch_active

    return is_branch_active(branch_key)


def _domain_is_available(domain: dict) -> bool:
    """Domain aktif secara katalog dan cabangnya (bila berpasangan) ikut aktif."""
    if domain["status"] != "active":
        return False
    branch_key = DOMAIN_BRANCH_MAP.get(domain["key"])
    if not branch_key:
        return True
    return _branch_active(branch_key)


def get_domain_keys() -> list[str]:
    """Return active domain keys used to validate API and agent requests."""
    return [domain["key"] for domain in _DOMAINS if _domain_is_available(domain)]


def get_domain_definition(domain_key: str) -> dict | None:
    """Return a copy of one server-owned domain definition (active or planned)."""
    if not isinstance(domain_key, str):
        return None
    domain = _DOMAINS_BY_KEY.get(domain_key)
    return deepcopy(domain) if domain else None


def get_domain_catalog() -> list[dict]:
    """Return metadata for active domains only; omit KPI query internals and planned domains."""
    return [
        {
            "key": domain["key"],
            "label": domain["label"],
            "icon": domain["icon"],
            "color_token": domain["color_token"],
            "module_count": len(domain["modules"]),
        }
        for domain in _DOMAINS
        if _domain_is_available(domain)
    ]


def get_planned_domain_count() -> int:
    """Return the number of planned domains in the server catalog."""
    return sum(1 for domain in _DOMAINS if domain["status"] == "planned")
