"""Separate scenario seed & cleanup for Stage 1 Sales proactive verification."""

from __future__ import annotations

import calendar
from datetime import date

import frappe
from frappe.utils import add_days, getdate, nowdate

from aios_v1.lib.error_utils import log_exception
from aios_v1.lib.sales_proactive import _resolve_company
from aios_v1.lib.tool_registry import _resolve_allowed_company

DEMO_CUSTOMER_NAME = "DEMO - PT Skenario Proaktif Sales"
DEMO_TAG = "DEMO"


def _ensure_demo_customer(company: str) -> str:
    if frappe.db.exists("Customer", DEMO_CUSTOMER_NAME):
        return DEMO_CUSTOMER_NAME
    cust_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
    territory = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
    doc = frappe.get_doc(
        {
            "doctype": "Customer",
            "customer_name": DEMO_CUSTOMER_NAME,
            "customer_type": "Company",
            "customer_group": cust_group,
            "territory": territory,
        }
    ).insert(ignore_permissions=True)
    return str(doc.name)


def _resolve_demo_item_and_warehouse(company: str) -> tuple[str, str]:
    warehouses = frappe.get_all(
        "Warehouse",
        filters={"company": company, "is_group": 0, "disabled": 0},
        pluck="name",
    )
    if warehouses:
        bins = frappe.get_all(
            "Bin",
            filters={"warehouse": ["in", warehouses], "actual_qty": [">=", 5]},
            fields=["item_code", "warehouse"],
            limit=1,
        )
        if bins and frappe.db.get_value("Item", bins[0].item_code, "disabled") == 0:
            return str(bins[0].item_code), str(bins[0].warehouse)

    warehouse = warehouses[0] if warehouses else None
    if not warehouse:
        frappe.throw(f"Tidak ada Warehouse aktif untuk company {company}.")

    non_stock_item = frappe.db.get_value("Item", {"is_stock_item": 0, "disabled": 0}, "name")
    if non_stock_item:
        return str(non_stock_item), str(warehouse)

    item_code = frappe.db.get_value("Item", {"disabled": 0}, "name")
    if not item_code:
        frappe.throw("Tidak ada Item aktif untuk membuat skenario DEMO.")
    return str(item_code), str(warehouse)


def seed_demo_scenarios(company: str | None = None) -> dict:
    """Create relative-dated DEMO documents for all 3 Stage 1 Sales detectors."""
    comp = _resolve_company(company)
    customer = _ensure_demo_customer(comp)
    item_code, warehouse = _resolve_demo_item_and_warehouse(comp)
    item_doc = frappe.get_doc("Item", item_code)
    currency = frappe.get_cached_value("Company", comp, "default_currency") or "IDR"
    price_list = (
        frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
        or "Standard Selling"
    )
    today_dt = getdate(nowdate())
    created = {"quotations": [], "sales_orders": [], "delivery_notes": []}

    # 1. Quotation Open: valid_till besok (H-1) dan lusa (H-2), tanpa Sales Order
    for offset in (1, 2):
        qtn = frappe.get_doc(
            {
                "doctype": "Quotation",
                "quotation_to": "Customer",
                "party_name": customer,
                "customer_name": DEMO_CUSTOMER_NAME,
                "company": comp,
                "transaction_date": str(add_days(today_dt, -5)),
                "valid_till": str(add_days(today_dt, offset)),
                "currency": currency,
                "selling_price_list": price_list,
                "price_list_currency": currency,
                "plc_conversion_rate": 1.0,
                "items": [
                    {
                        "item_code": item_code,
                        "item_name": f"{DEMO_TAG} {item_doc.item_name}",
                        "qty": 2,
                        "rate": float(item_doc.standard_rate or 1500000.0),
                    }
                ],
            }
        )
        qtn.insert(ignore_permissions=True)
        qtn.submit()
        created["quotations"].append(qtn.name)

    # 2a. Sales Order terlambat 3 hari, per_delivered = 0
    so_unshipped = frappe.get_doc(
        {
            "doctype": "Sales Order",
            "customer": customer,
            "customer_name": DEMO_CUSTOMER_NAME,
            "company": comp,
            "transaction_date": str(add_days(today_dt, -10)),
            "delivery_date": str(add_days(today_dt, -3)),
            "currency": currency,
            "selling_price_list": price_list,
            "price_list_currency": currency,
            "plc_conversion_rate": 1.0,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": f"{DEMO_TAG} {item_doc.item_name}",
                    "qty": 3,
                    "rate": float(item_doc.standard_rate or 2000000.0),
                    "warehouse": warehouse,
                }
            ],
        }
    )
    so_unshipped.insert(ignore_permissions=True)
    so_unshipped.submit()
    created["sales_orders"].append(so_unshipped.name)

    # 2b. Sales Order terlambat 3 hari, terkirim sebagian (qty 4, kirim 2 -> per_delivered = 50%)
    so_partial = frappe.get_doc(
        {
            "doctype": "Sales Order",
            "customer": customer,
            "customer_name": DEMO_CUSTOMER_NAME,
            "company": comp,
            "transaction_date": str(add_days(today_dt, -10)),
            "delivery_date": str(add_days(today_dt, -3)),
            "currency": currency,
            "selling_price_list": price_list,
            "price_list_currency": currency,
            "plc_conversion_rate": 1.0,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": f"{DEMO_TAG} {item_doc.item_name}",
                    "qty": 4,
                    "rate": float(item_doc.standard_rate or 2000000.0),
                    "warehouse": warehouse,
                }
            ],
        }
    )
    so_partial.insert(ignore_permissions=True)
    so_partial.submit()
    created["sales_orders"].append(so_partial.name)

    # 3. Delivery Note tanpa Sales Invoice (dari so_partial, 2 unit)
    # Buat berumur 3 hari agar memenuhi ambang >= 3 hari detektor Delivered-but-Unbilled
    from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

    dn = make_delivery_note(so_partial.name)
    dn.set_posting_time = 1
    dn.posting_date = str(add_days(today_dt, -3))
    for d_item in dn.items:
        d_item.qty = 2
        if not d_item.warehouse:
            d_item.warehouse = warehouse
    dn.insert(ignore_permissions=True)
    dn.submit()
    created["delivery_notes"].append(dn.name)

    frappe.db.commit()
    return {"status": "success", "company": comp, "customer": customer, "created": created}


def cleanup_demo_scenarios() -> dict:
    """Cancel and delete all DEMO scenario documents safely."""
    deleted = {"Delivery Note": 0, "Sales Order": 0, "Quotation": 0, "AIOS Proactive Insight Log": 0}

    for dt in ("Delivery Note", "Sales Order", "Quotation"):
        filter_field = "party_name" if dt == "Quotation" else "customer"
        names = frappe.get_all(dt, filters={filter_field: DEMO_CUSTOMER_NAME}, pluck="name")
        for name in names:
            try:
                doc = frappe.get_doc(dt, name)
                if doc.docstatus == 1:
                    doc.flags.ignore_permissions = True
                    doc.cancel()
                frappe.delete_doc(dt, name, ignore_permissions=True, force=True, delete_permanently=True)
                deleted[dt] += 1
            except Exception as exc:
                log_exception("AIOS Sales Proactive Demo Cleanup", exc=exc, context=f"{dt}/{name}")
                raise

    log_names = frappe.get_all(
        "AIOS Proactive Insight Log",
        filters={"reference_name": ["in", [n for dt_list in deleted for n in []]]},
        pluck="name",
    ) if False else []
    # Also clean any insight logs created for DEMO documents
    for row in frappe.get_all("AIOS Proactive Insight Log", fields=["name", "reference_doctype", "reference_name"]):
        if not frappe.db.exists(row.reference_doctype, row.reference_name):
            frappe.delete_doc("AIOS Proactive Insight Log", row.name, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["AIOS Proactive Insight Log"] += 1

    if frappe.db.exists("Customer", DEMO_CUSTOMER_NAME):
        frappe.delete_doc("Customer", DEMO_CUSTOMER_NAME, ignore_permissions=True, force=True, delete_permanently=True)

    frappe.db.commit()
    return {"status": "success", "deleted": deleted}


# --- Tahap 2 scenarios (Churn, Purchase Pattern, Pricing Anomaly, Drafting) ---
DEMO_T2_CUSTOMER_CHURN = "DEMO - PT Churn Sales Tahap 2"
DEMO_T2_CUSTOMER_PATTERN = "DEMO - PT Pola Pembelian Tahap 2"


def _ensure_customer(name: str) -> str:
    if frappe.db.exists("Customer", name):
        return name
    cust_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
    territory = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
    frappe.get_doc(
        {
            "doctype": "Customer",
            "customer_name": name,
            "customer_type": "Company",
            "customer_group": cust_group,
            "territory": territory,
        }
    ).insert(ignore_permissions=True)
    return name


def _demo_sales_invoice(company, customer, posting_date, currency, price_list, warehouse, item_code, item_name, qty, rate, update_stock=1):
    si = frappe.get_doc(
        {
            "doctype": "Sales Invoice",
            "customer": customer,
            "company": company,
            "posting_date": str(posting_date),
            "set_posting_time": 1,
            "currency": currency,
            "selling_price_list": price_list,
            "price_list_currency": currency,
            "plc_conversion_rate": 1.0,
            "update_stock": update_stock,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": item_name,
                    "qty": qty,
                    "rate": rate,
                    "warehouse": warehouse,
                }
            ],
        }
    )
    si.insert(ignore_permissions=True)
    si.submit()
    return si.name


def seed_tahap2_scenarios(company: str | None = None) -> dict:
    """DEMO data for Tahap 2 detectors: churn, purchase pattern, pricing anomaly."""
    comp = _resolve_company(company)
    item_code, warehouse = _resolve_demo_item_and_warehouse(comp)
    item_doc = frappe.get_doc("Item", item_code)
    currency = frappe.get_cached_value("Company", comp, "default_currency") or "IDR"
    price_list = (
        frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
        or "Standard Selling"
    )
    today_dt = getdate(nowdate())
    item_name = f"{DEMO_TAG} {item_doc.item_name}"
    standard_rate = float(item_doc.standard_rate or 1500000.0)
    created = {"invoices": [], "customers": []}

    # Churn: pembelian terakhir 90 hari lalu (> ambang 75 hari)
    churn_cust = _ensure_customer(DEMO_T2_CUSTOMER_CHURN)
    created["customers"].append(churn_cust)
    created["invoices"].append(
        _demo_sales_invoice(
            comp, churn_cust, add_days(today_dt, -90), currency, price_list,
            warehouse, item_code, item_name, 2, standard_rate,
        )
    )

    # Purchase Pattern: 3 pembelian berjarak 10 hari, terakhir 40 hari lalu -> jauh lewat jatuh tempo
    pattern_cust = _ensure_customer(DEMO_T2_CUSTOMER_PATTERN)
    created["customers"].append(pattern_cust)
    for offset in (60, 50, 40):
        created["invoices"].append(
            _demo_sales_invoice(
                comp, pattern_cust, add_days(today_dt, -offset), currency, price_list,
                warehouse, item_code, item_name, 1, standard_rate,
            )
        )

    # Pricing anomaly: Quotation dengan diskon 35% (di atas ambang 20%, tanpa pricing_rules)
    qtn = frappe.get_doc(
        {
            "doctype": "Quotation",
            "quotation_to": "Customer",
            "party_name": pattern_cust,
            "customer_name": DEMO_T2_CUSTOMER_PATTERN,
            "company": comp,
            "transaction_date": str(add_days(today_dt, -2)),
            "valid_till": str(add_days(today_dt, 12)),
            "currency": currency,
            "selling_price_list": price_list,
            "price_list_currency": currency,
            "plc_conversion_rate": 1.0,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": item_name,
                    "qty": 5,
                    "rate": round(standard_rate * 0.65, 2),
                    "price_list_rate": standard_rate,
                    "discount_percentage": 35.0,
                }
            ],
        }
    )
    qtn.insert(ignore_permissions=True)
    qtn.submit()
    created["quotation"] = qtn.name

    frappe.db.commit()
    return {"status": "success", "company": comp, "created": created}


def cleanup_tahap2_scenarios() -> dict:
    """Hapus data DEMO Tahap 2 dengan aman (cancel lalu delete)."""
    deleted = {"Sales Invoice": 0, "Quotation": 0, "Customer": 0}
    for cust in (DEMO_T2_CUSTOMER_CHURN, DEMO_T2_CUSTOMER_PATTERN):
        for name in frappe.get_all("Sales Invoice", filters={"customer": cust}, pluck="name"):
            doc = frappe.get_doc("Sales Invoice", name)
            if doc.docstatus == 1:
                doc.flags.ignore_permissions = True
                doc.cancel()
            frappe.delete_doc("Sales Invoice", name, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Sales Invoice"] += 1
        for name in frappe.get_all("Quotation", filters={"party_name": cust}, pluck="name"):
            doc = frappe.get_doc("Quotation", name)
            if doc.docstatus == 1:
                doc.flags.ignore_permissions = True
                doc.cancel()
            frappe.delete_doc("Quotation", name, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Quotation"] += 1
        if frappe.db.exists("Customer", cust):
            frappe.delete_doc("Customer", cust, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Customer"] += 1

    # Bersihkan log insight yang menunjuk dokumen yang sudah tidak ada
    for row in frappe.get_all(
        "AIOS Proactive Insight Log", fields=["name", "reference_doctype", "reference_name"]
    ):
        ref_dt, ref_name = row.reference_doctype, row.reference_name
        if ref_dt == "Customer" and "::" in str(ref_name):
            continue
        if not frappe.db.exists(ref_dt, ref_name):
            frappe.delete_doc(
                "AIOS Proactive Insight Log", row.name,
                ignore_permissions=True, force=True, delete_permanently=True,
            )

    frappe.db.commit()
    return {"status": "success", "deleted": deleted}


# --- Tahap 3 scenarios (Transaction Anomaly & Duplicate Detector, TN1-TN12) ---
DEMO_T3_DUPLICATE = "DEMO - PT Duplikat Tahap 3"
DEMO_T3_VALUE = "DEMO - PT Lonjakan Tahap 3"
DEMO_T3_DATE = "DEMO - PT Tanggal Tahap 3"
DEMO_T3_NEW = "DEMO - PT Baru Tahap 3"
DEMO_T3_DISABLED = "DEMO - PT Nonaktif Tahap 3"
DEMO_T3_CUSTOMERS = (DEMO_T3_DUPLICATE, DEMO_T3_VALUE, DEMO_T3_DATE, DEMO_T3_NEW, DEMO_T3_DISABLED)


def _backdate_customer_creation(customer: str, days: int) -> None:
    """Umur customer DEMO disetel ke belakang supaya hanya skenario yang dimaksud
    yang menyala (A3a khusus customer baru). Data demo dibersihkan penuh oleh cleanup."""
    frappe.db.set_value(
        "Customer", customer, "creation", f"{add_days(getdate(nowdate()), -days)} 00:00:00"
    )


def seed_tahap3_scenarios(company: str | None = None) -> dict:
    """DEMO data Tahap 3: duplikat persis, nilai janggal, tanggal janggal,
    customer baru, customer disabled (5 skenario Tugas 7)."""
    comp = _resolve_company(company)
    item_code, warehouse = _resolve_demo_item_and_warehouse(comp)
    item_doc = frappe.get_doc("Item", item_code)
    currency = frappe.get_cached_value("Company", comp, "default_currency") or "IDR"
    price_list = (
        frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
        or "Standard Selling"
    )
    today_dt = getdate(nowdate())
    item_name = f"{DEMO_TAG} {item_doc.item_name}"
    rate = float(item_doc.standard_rate or 1500000.0)
    created: dict = {"customers": [], "duplicate_invoices": [], "value_invoices": [], "invoices": []}

    def _mk(customer: str, posting_date, qty: float, rate_: float) -> str:
        name = _demo_sales_invoice(
            comp, customer, posting_date, currency, price_list,
            warehouse, item_code, item_name, qty, rate_, update_stock=0,
        )
        created["invoices"].append(name)
        return name

    # (a) Duplikat persis: 2 SI identik, pembuat sama, selang < 1 jam (dibuat
    # berurutan di sini), pertama masih diam (tanpa pengiriman, belum lunas).
    dup_cust = _ensure_customer(DEMO_T3_DUPLICATE)
    created["customers"].append(dup_cust)
    _backdate_customer_creation(dup_cust, 40)
    created["duplicate_invoices"].append(_mk(dup_cust, today_dt, 2, rate))
    created["duplicate_invoices"].append(_mk(dup_cust, today_dt, 2, rate))

    # (b) Nilai janggal: 3 SI kecil (qty 1/2/3, 30/20/10 hari lalu) + 1 SI besar
    # hari ini (~4x median riwayat); riwayat 4 invoice memenuhi minimum 3.
    value_cust = _ensure_customer(DEMO_T3_VALUE)
    created["customers"].append(value_cust)
    _backdate_customer_creation(value_cust, 40)
    for offset, qty in ((30, 1), (20, 2), (10, 3)):
        created["value_invoices"].append(_mk(value_cust, add_days(today_dt, -offset), qty, rate))
    created["value_invoices"].append(_mk(value_cust, today_dt, 12, rate))

    # (c) Tanggal janggal: SI posting_date masa depan (A2a K=0) + SO target kirim
    # jauh di masa depan (A2b today+400).
    date_cust = _ensure_customer(DEMO_T3_DATE)
    created["customers"].append(date_cust)
    _backdate_customer_creation(date_cust, 40)
    created["future_invoice"] = _mk(date_cust, add_days(today_dt, 2), 11, rate)
    so = frappe.get_doc(
        {
            "doctype": "Sales Order",
            "customer": date_cust,
            "customer_name": DEMO_T3_DATE,
            "company": comp,
            "transaction_date": str(today_dt),
            "delivery_date": str(add_days(today_dt, 400)),
            "currency": currency,
            "selling_price_list": price_list,
            "price_list_currency": currency,
            "plc_conversion_rate": 1.0,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": item_name,
                    "qty": 5,
                    "rate": rate,
                    "warehouse": warehouse,
                }
            ],
        }
    )
    so.insert(ignore_permissions=True)
    so.submit()
    created["invoices"].append(so.name)
    created["far_future_so"] = so.name

    # (d) Customer baru: dibuat hari ini (creation asli) + SI pertama jauh di atas
    # 3x median site (membutuhkan minimum 3 invoice site sebagai pembanding).
    new_cust = _ensure_customer(DEMO_T3_NEW)
    created["customers"].append(new_cust)
    created["new_customer_invoice"] = _mk(new_cust, today_dt, 50, rate)

    # (e) Customer disabled: SI submitted baru, lalu customer dinonaktifkan.
    dis_cust = _ensure_customer(DEMO_T3_DISABLED)
    created["customers"].append(dis_cust)
    _backdate_customer_creation(dis_cust, 40)
    created["disabled_customer_invoice"] = _mk(dis_cust, today_dt, 7, rate)
    frappe.db.set_value("Customer", dis_cust, "disabled", 1)

    frappe.db.commit()
    return {"status": "success", "company": comp, "created": created}


def cleanup_tahap3_scenarios() -> dict:
    """Hapus data DEMO Tahap 3 dengan aman (cancel lalu delete).

    Customer disabled diaktifkan ulang dulu: ERPNext menolak save apa pun
    (termasuk cancel invoice) untuk dokumen milik party disabled (PartyDisabled).
    """
    deleted = {"Sales Invoice": 0, "Sales Order": 0, "Customer": 0}
    for cust in DEMO_T3_CUSTOMERS:
        if frappe.db.exists("Customer", cust):
            frappe.db.set_value("Customer", cust, "disabled", 0)
        for name in frappe.get_all("Sales Invoice", filters={"customer": cust}, pluck="name"):
            doc = frappe.get_doc("Sales Invoice", name)
            if doc.docstatus == 1:
                doc.flags.ignore_permissions = True
                doc.cancel()
            frappe.delete_doc("Sales Invoice", name, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Sales Invoice"] += 1
        for name in frappe.get_all("Sales Order", filters={"customer": cust}, pluck="name"):
            doc = frappe.get_doc("Sales Order", name)
            if doc.docstatus == 1:
                doc.flags.ignore_permissions = True
                doc.cancel()
            frappe.delete_doc("Sales Order", name, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Sales Order"] += 1
        if frappe.db.exists("Customer", cust):
            frappe.delete_doc("Customer", cust, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Customer"] += 1

    # Bersihkan log insight yang menunjuk dokumen yang sudah tidak ada
    # (kunci komposit Customer::Item dari pola pembelian tetap dilewati).
    for row in frappe.get_all(
        "AIOS Proactive Insight Log", fields=["name", "reference_doctype", "reference_name"]
    ):
        ref_dt, ref_name = row.reference_doctype, row.reference_name
        if ref_dt == "Customer" and "::" in str(ref_name):
            continue
        if not frappe.db.exists(ref_dt, ref_name):
            frappe.delete_doc(
                "AIOS Proactive Insight Log", row.name,
                ignore_permissions=True, force=True, delete_permanently=True,
            )

    frappe.db.commit()
    return {"status": "success", "deleted": deleted}


# --- Sales Command Center DEMO scenarios (Task 9) ---
DEMO_CC_CUSTOMER = "DEMO - PT Komando Sales"
DEMO_CC_CUSTOMER_ALT = "DEMO - CV Mitra Komando"
DEMO_CC_CUSTOMERS = (DEMO_CC_CUSTOMER, DEMO_CC_CUSTOMER_ALT)
DEMO_CC_ITEM_CODE = "DEMO-SCC-ITEM"
DEMO_CC_ITEM_NAME = "DEMO - Paket Layanan Komando Sales"


def _shift_month_day(anchor: date, delta_months: int, day: int = 1) -> date:
    idx = anchor.year * 12 + (anchor.month - 1) + delta_months
    yr, mo0 = divmod(idx, 12)
    mo = mo0 + 1
    max_day = calendar.monthrange(yr, mo)[1]
    return date(yr, mo, min(day, max_day))


def _resolve_cc_company(company: str | None = None) -> str:
    if company and company.strip():
        return company.strip()
    allowed = _resolve_allowed_company()
    if allowed:
        return allowed
    return _resolve_company(company)


def _ensure_cc_demo_item() -> str:
    if frappe.db.exists("Item", DEMO_CC_ITEM_CODE):
        return DEMO_CC_ITEM_CODE
    item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
    uom = frappe.db.get_value("UOM", {"enabled": 1}, "name") or "Unit"
    doc = frappe.get_doc(
        {
            "doctype": "Item",
            "item_code": DEMO_CC_ITEM_CODE,
            "item_name": DEMO_CC_ITEM_NAME,
            "item_group": item_group,
            "stock_uom": uom,
            "is_stock_item": 0,
            "is_sales_item": 1,
            "standard_rate": 1_500_000.0,
        }
    )
    doc.flags.ignore_permissions = True
    doc.insert(ignore_permissions=True)
    return str(doc.name)


def _resolve_cc_accounting(company: str) -> dict:
    currency = frappe.get_cached_value("Company", company, "default_currency")
    if not currency:
        frappe.throw(f"Mata uang default untuk company {company} belum dikonfigurasi.")
    price_list = (
        frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
        or "Standard Selling"
    )
    income_account = (
        frappe.db.get_value("Company", company, "default_income_account")
        or frappe.db.get_value(
            "Account", {"company": company, "account_type": "Income Account", "is_group": 0}, "name"
        )
        or frappe.db.get_value(
            "Account", {"company": company, "root_type": "Income", "is_group": 0}, "name"
        )
    )
    receivable_account = (
        frappe.db.get_value("Company", company, "default_receivable_account")
        or frappe.db.get_value(
            "Account", {"company": company, "account_type": "Receivable", "is_group": 0}, "name"
        )
    )
    cost_center = (
        frappe.db.get_value("Company", company, "cost_center")
        or frappe.db.get_value("Cost Center", {"company": company, "is_group": 0}, "name")
    )
    warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0, "disabled": 0}, "name")
    return {
        "currency": str(currency),
        "price_list": str(price_list),
        "income_account": income_account,
        "receivable_account": receivable_account,
        "cost_center": cost_center,
        "warehouse": warehouse,
    }


def _insert_cc_sales_invoice(
    company: str,
    customer: str,
    posting_date: date,
    qty: float,
    rate: float,
    acct: dict,
) -> str:
    item_row: dict = {
        "item_code": DEMO_CC_ITEM_CODE,
        "item_name": DEMO_CC_ITEM_NAME,
        "qty": qty,
        "rate": rate,
    }
    if acct.get("income_account"):
        item_row["income_account"] = acct["income_account"]
    if acct.get("cost_center"):
        item_row["cost_center"] = acct["cost_center"]

    payload: dict = {
        "doctype": "Sales Invoice",
        "customer": customer,
        "customer_name": customer,
        "company": company,
        "posting_date": str(posting_date),
        "due_date": str(posting_date),
        "set_posting_time": 1,
        "currency": acct["currency"],
        "selling_price_list": acct["price_list"],
        "price_list_currency": acct["currency"],
        "plc_conversion_rate": 1.0,
        "update_stock": 0,
        "items": [item_row],
    }
    if acct.get("receivable_account"):
        payload["debit_to"] = acct["receivable_account"]

    si = frappe.get_doc(payload)
    si.flags.ignore_permissions = True
    si.insert(ignore_permissions=True)
    si.submit()
    return str(si.name)


def _insert_cc_quotation(
    company: str,
    customer: str,
    transaction_date: date,
    valid_till: date,
    qty: float,
    rate: float,
    acct: dict,
) -> str:
    qtn = frappe.get_doc(
        {
            "doctype": "Quotation",
            "quotation_to": "Customer",
            "party_name": customer,
            "customer_name": customer,
            "company": company,
            "transaction_date": str(transaction_date),
            "valid_till": str(valid_till),
            "currency": acct["currency"],
            "selling_price_list": acct["price_list"],
            "price_list_currency": acct["currency"],
            "plc_conversion_rate": 1.0,
            "items": [
                {
                    "item_code": DEMO_CC_ITEM_CODE,
                    "item_name": DEMO_CC_ITEM_NAME,
                    "qty": qty,
                    "rate": rate,
                }
            ],
        }
    )
    qtn.flags.ignore_permissions = True
    qtn.insert(ignore_permissions=True)
    qtn.submit()
    return str(qtn.name)


def _cancel_and_delete(doctype: str, name: str) -> None:
    try:
        doc = frappe.get_doc(doctype, name)
        if doc.docstatus == 1:
            doc.flags.ignore_permissions = True
            doc.cancel()
        frappe.delete_doc(doctype, name, ignore_permissions=True, force=True, delete_permanently=True)
    except Exception as exc:
        log_exception("AIOS Command Center Demo Cleanup", exc=exc, context=f"{doctype}/{name}")
        raise


def seed_command_center_demo(company: str | None = None, today: date | None = None) -> dict:
    """Create relative-dated DEMO records covering all 6 Sales Command Center cards, 12m chart, and daily actions."""
    from erpnext.selling.doctype.quotation.quotation import make_sales_order
    from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

    cleanup_command_center_demo()

    comp = _resolve_cc_company(company)
    ref_today = getdate(today or nowdate())
    acct = _resolve_cc_accounting(comp)

    customers = [_ensure_customer(name) for name in DEMO_CC_CUSTOMERS]
    item_code = _ensure_cc_demo_item()

    created: dict = {
        "customers": customers,
        "item": item_code,
        "quotations": [],
        "sales_orders": [],
        "delivery_notes": [],
        "sales_invoices": [],
    }

    # 1. Unpaid Sales Invoices across current month, previous month, and 5 earlier months in 12m window
    invoice_specs = (
        (DEMO_CC_CUSTOMER, ref_today, 3, 2_000_000.0),
        (DEMO_CC_CUSTOMER, _shift_month_day(ref_today, -1, 15), 2, 2_000_000.0),
        (DEMO_CC_CUSTOMER, _shift_month_day(ref_today, -2, 15), 2, 1_500_000.0),
        (DEMO_CC_CUSTOMER_ALT, _shift_month_day(ref_today, -4, 15), 3, 1_500_000.0),
        (DEMO_CC_CUSTOMER, _shift_month_day(ref_today, -6, 15), 2, 1_750_000.0),
        (DEMO_CC_CUSTOMER, _shift_month_day(ref_today, -9, 15), 4, 1_250_000.0),
        (DEMO_CC_CUSTOMER, _shift_month_day(ref_today, -11, 15), 2, 1_250_000.0),
    )
    for cust, post_dt, qty, rate in invoice_specs:
        created["sales_invoices"].append(
            _insert_cc_sales_invoice(comp, cust, post_dt, qty, rate, acct)
        )

    # 2. 90-day Quotations: Ordered, Partially Ordered, Lost, and active Open
    wall_today = getdate(nowdate())
    q_ordered = _insert_cc_quotation(
        comp,
        DEMO_CC_CUSTOMER,
        add_days(ref_today, -14),
        max(add_days(ref_today, 16), add_days(wall_today, 16)),
        4,
        1_500_000.0,
        acct,
    )
    q_partial = _insert_cc_quotation(
        comp,
        DEMO_CC_CUSTOMER,
        add_days(ref_today, -10),
        max(add_days(ref_today, 20), add_days(wall_today, 20)),
        4,
        1_500_000.0,
        acct,
    )
    q_lost = _insert_cc_quotation(
        comp, DEMO_CC_CUSTOMER_ALT, add_days(ref_today, -20), add_days(ref_today, 5), 2, 1_500_000.0, acct
    )
    frappe.db.set_value("Quotation", q_lost, "status", "Lost")
    q_open = _insert_cc_quotation(
        comp, DEMO_CC_CUSTOMER, add_days(ref_today, -5), add_days(ref_today, 2), 3, 1_500_000.0, acct
    )
    created["quotations"].extend([q_ordered, q_partial, q_lost, q_open])

    # 3. Sales Orders pending delivery (warning + overdue) from Ordered and Partially Ordered Quotations
    so_specs = (
        (q_ordered, 4, add_days(ref_today, -12), add_days(ref_today, 1)),
        (q_partial, 2, add_days(ref_today, -8), add_days(ref_today, -2)),
    )
    so_partial_name = ""
    for qtn_name, qty, tx_dt, del_dt in so_specs:
        so = make_sales_order(qtn_name)
        so.transaction_date = str(tx_dt)
        so.delivery_date = str(del_dt)
        for item in so.items:
            item.qty = qty
            if acct.get("warehouse") and not item.warehouse:
                item.warehouse = acct["warehouse"]
        so.flags.ignore_permissions = True
        so.insert(ignore_permissions=True)
        so.submit()
        created["sales_orders"].append(str(so.name))
        if qtn_name == q_partial:
            so_partial_name = str(so.name)

    # 4. Delivery Note pending billing (age >= 3 days, partial qty=1 so SO remains pending delivery)
    dn = make_delivery_note(so_partial_name)
    dn.set_posting_time = 1
    dn.posting_date = str(add_days(ref_today, -4))
    for item in dn.items:
        item.qty = 1
        if acct.get("warehouse") and not item.warehouse:
            item.warehouse = acct["warehouse"]
    dn.flags.ignore_permissions = True
    dn.insert(ignore_permissions=True)
    dn.submit()
    created["delivery_notes"].append(str(dn.name))

    frappe.cache.delete_keys("aios:sales_command_center:*")
    if not getattr(frappe.flags, "in_test", False):
        frappe.db.commit()

    return {
        "status": "success",
        "company": comp,
        "today": str(ref_today),
        "created": created,
    }


def _is_command_center_demo_ref(ref_name: str, demo_refs: set[str]) -> bool:
    """Return True only when an insight log reference matches Command Center DEMO records."""
    cleaned = ref_name.strip()
    if not cleaned:
        return False
    if cleaned in demo_refs or cleaned.startswith(DEMO_CC_ITEM_CODE):
        return True
    if "::" in cleaned:
        left, right = (part.strip() for part in cleaned.split("::", 1))
        return (
            left in demo_refs
            or right == DEMO_CC_ITEM_CODE
            or left.startswith(DEMO_CC_ITEM_CODE)
            or right.startswith(DEMO_CC_ITEM_CODE)
        )
    return False


def cleanup_command_center_demo() -> dict:
    """Idempotently cancel and permanently delete all Command Center DEMO records."""
    deleted = {
        "Sales Invoice": 0,
        "Delivery Note": 0,
        "Sales Order": 0,
        "Quotation": 0,
        "Customer": 0,
        "Item": 0,
        "AIOS Proactive Insight Log": 0,
    }
    demo_refs: set[str] = set(DEMO_CC_CUSTOMERS) | {DEMO_CC_ITEM_CODE}

    for dt, party_field in (
        ("Sales Invoice", "customer"),
        ("Delivery Note", "customer"),
        ("Sales Order", "customer"),
        ("Quotation", "party_name"),
    ):
        names = frappe.get_all(dt, filters={party_field: ["in", list(DEMO_CC_CUSTOMERS)]}, pluck="name")
        for name in names:
            demo_refs.add(str(name))
            _cancel_and_delete(dt, name)
            deleted[dt] += 1

    for cust in DEMO_CC_CUSTOMERS:
        if frappe.db.exists("Customer", cust):
            try:
                frappe.delete_doc("Customer", cust, ignore_permissions=True, force=True, delete_permanently=True)
                deleted["Customer"] += 1
            except Exception as exc:
                log_exception("AIOS Command Center Demo Cleanup", exc=exc, context=f"Customer/{cust}")
                raise

    if frappe.db.exists("Item", DEMO_CC_ITEM_CODE):
        try:
            frappe.delete_doc("Item", DEMO_CC_ITEM_CODE, ignore_permissions=True, force=True, delete_permanently=True)
            deleted["Item"] += 1
        except Exception as exc:
            log_exception("AIOS Command Center Demo Cleanup", exc=exc, context=f"Item/{DEMO_CC_ITEM_CODE}")
            raise

    if frappe.db.exists("DocType", "AIOS Proactive Insight Log"):
        for row in frappe.get_all(
            "AIOS Proactive Insight Log", fields=["name", "reference_doctype", "reference_name"]
        ):
            if not _is_command_center_demo_ref(str(row.reference_name or ""), demo_refs):
                continue
            frappe.delete_doc(
                "AIOS Proactive Insight Log",
                row.name,
                ignore_permissions=True,
                force=True,
                delete_permanently=True,
            )
            deleted["AIOS Proactive Insight Log"] += 1

    frappe.cache.delete_keys("aios:sales_command_center:*")
    if not getattr(frappe.flags, "in_test", False):
        frappe.db.commit()

    return {"status": "success", "deleted": deleted}
