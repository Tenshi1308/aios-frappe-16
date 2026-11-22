"""Separate scenario seed & cleanup for Stage 1 Sales proactive verification."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, getdate, nowdate

from aios_v1.lib.error_utils import log_exception
from aios_v1.lib.sales_proactive import _resolve_company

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
