"""Integration tests for Sales Command Center domain cards and quotation conversion."""

from __future__ import annotations

from datetime import date, timedelta

import frappe
from frappe.utils import add_days, getdate, nowdate

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # pragma: no cover
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


class TestSalesCards(IntegrationTestCase):
    USER = "_test.sales.cc@example.com"
    COMPANY = "_Test Sales Command Center Co"
    ABBR = "_TSCC"
    CUSTOMER = "DEMO - PT Sales Command Center"
    ITEM_CODE = "_TEST-SCC-SERVICE-ITEM"

    def setUp(self):
        super().setUp()
        self._orig_commit = frappe.db.commit
        frappe.db.commit = lambda *a, **k: None
        self.addCleanup(self._restore_and_rollback)

        frappe.set_user("Administrator")
        self._orig_aios_company = frappe.db.get_single_value("AIOS Setting", "default_company")

        base_company = self._orig_aios_company or frappe.db.get_single_value(
            "Global Defaults", "default_company"
        )
        base_meta = frappe.db.get_value(
            "Company", base_company, ["country", "default_currency"], as_dict=True
        )
        self.currency = (base_meta and base_meta.default_currency) or "IDR"
        country = (base_meta and base_meta.country) or "Indonesia"

        if not frappe.db.exists("Company", self.COMPANY):
            frappe.get_doc(
                {
                    "doctype": "Company",
                    "company_name": self.COMPANY,
                    "abbr": self.ABBR,
                    "default_currency": self.currency,
                    "country": country,
                    "create_chart_of_accounts_based_on": "Existing Company",
                    "existing_company": base_company,
                }
            ).insert(ignore_permissions=True)

        frappe.db.set_single_value("AIOS Setting", "default_company", self.COMPANY)
        self.company = self.COMPANY

        if frappe.db.exists("User", self.USER):
            self.user = frappe.get_doc("User", self.USER)
        else:
            self.user = frappe.get_doc(
                {
                    "doctype": "User",
                    "email": self.USER,
                    "first_name": "_Test Sales CC",
                    "enabled": 1,
                    "send_welcome_email": 0,
                    "user_type": "Website User",
                    "aios_status": "Active",
                    "roles": [{"role": "AIOS Client"}],
                }
            ).insert(ignore_permissions=True)

        self._ensure_customer()
        self._ensure_item()
        self.price_list = (
            frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
            or "Standard Selling"
        )
        self.income_account = frappe.db.get_value(
            "Account",
            {"company": self.company, "account_type": "Income Account", "is_group": 0},
            "name",
        ) or frappe.db.get_value(
            "Account",
            {"company": self.company, "root_type": "Income", "is_group": 0},
            "name",
        )
        self.receivable_account = frappe.db.get_value(
            "Account",
            {"company": self.company, "account_type": "Receivable", "is_group": 0},
            "name",
        )
        self.cost_center = frappe.db.get_value(
            "Cost Center", {"company": self.company, "is_group": 0}, "name"
        )
        self.warehouse = frappe.db.get_value(
            "Warehouse", {"company": self.company, "is_group": 0, "disabled": 0}, "name"
        )

        frappe.set_user(self.user.name)
        frappe.local.session_obj = object()

    def _restore_and_rollback(self):
        frappe.set_user("Administrator")
        if hasattr(self, "_orig_aios_company"):
            frappe.db.set_single_value("AIOS Setting", "default_company", self._orig_aios_company)
        frappe.db.commit = self._orig_commit
        frappe.db.rollback()
        frappe.db.value_cache.clear()

    def tearDown(self):
        self._restore_and_rollback()
        super().tearDown()

    def _ensure_customer(self):
        if frappe.db.exists("Customer", self.CUSTOMER):
            return
        cust_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
        territory = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
        frappe.get_doc(
            {
                "doctype": "Customer",
                "customer_name": self.CUSTOMER,
                "customer_type": "Company",
                "customer_group": cust_group,
                "territory": territory,
            }
        ).insert(ignore_permissions=True)

    def _ensure_item(self):
        if frappe.db.exists("Item", self.ITEM_CODE):
            return
        item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
        uom = frappe.db.get_value("UOM", {"enabled": 1}, "name") or "Unit"
        frappe.get_doc(
            {
                "doctype": "Item",
                "item_code": self.ITEM_CODE,
                "item_name": "DEMO Jasa Konsultasi SCC",
                "item_group": item_group,
                "stock_uom": uom,
                "is_stock_item": 0,
                "is_sales_item": 1,
                "standard_rate": 200_000.0,
            }
        ).insert(ignore_permissions=True)

    def _make_sales_invoice(
        self,
        posting_date: date | str,
        qty: float,
        rate: float,
        *,
        is_return: int = 0,
        return_against: str | None = None,
    ):
        frappe.set_user("Administrator")
        payload = {
            "doctype": "Sales Invoice",
            "customer": self.CUSTOMER,
            "company": self.company,
            "posting_date": str(posting_date),
            "due_date": str(posting_date),
            "set_posting_time": 1,
            "currency": self.currency,
            "selling_price_list": self.price_list,
            "price_list_currency": self.currency,
            "plc_conversion_rate": 1.0,
            "update_stock": 0,
            "is_return": is_return,
            "debit_to": self.receivable_account,
            "items": [
                {
                    "item_code": self.ITEM_CODE,
                    "qty": qty,
                    "rate": rate,
                    "income_account": self.income_account,
                    "cost_center": self.cost_center,
                }
            ],
        }
        if return_against:
            payload["return_against"] = return_against
        doc = frappe.get_doc(payload)
        doc.insert(ignore_permissions=True)
        doc.submit()
        frappe.set_user(self.user.name)
        return doc

    def _make_quotation(
        self,
        transaction_date: date | str,
        valid_till: date | str,
        qty: float = 2.0,
        rate: float = 200_000.0,
    ):
        frappe.set_user("Administrator")
        doc = frappe.get_doc(
            {
                "doctype": "Quotation",
                "quotation_to": "Customer",
                "party_name": self.CUSTOMER,
                "company": self.company,
                "transaction_date": str(transaction_date),
                "valid_till": str(valid_till),
                "currency": self.currency,
                "selling_price_list": self.price_list,
                "price_list_currency": self.currency,
                "plc_conversion_rate": 1.0,
                "items": [
                    {
                        "item_code": self.ITEM_CODE,
                        "qty": qty,
                        "rate": rate,
                    }
                ],
            }
        )
        doc.insert(ignore_permissions=True)
        doc.submit()
        frappe.set_user(self.user.name)
        return doc

    def _make_so_from_quotation(
        self,
        quotation_name: str,
        qty: float,
        transaction_date: date | str,
        delivery_date: date | str,
    ):
        from erpnext.selling.doctype.quotation.quotation import make_sales_order

        frappe.set_user("Administrator")
        so = make_sales_order(quotation_name)
        so.transaction_date = str(transaction_date)
        so.delivery_date = str(delivery_date)
        for item in so.items:
            item.qty = qty
            if self.warehouse and not item.warehouse:
                item.warehouse = self.warehouse
        so.insert(ignore_permissions=True)
        so.submit()
        frappe.set_user(self.user.name)
        return so

    def _make_standalone_so(
        self,
        transaction_date: date | str,
        delivery_date: date | str,
        qty: float = 2.0,
        rate: float = 250_000.0,
    ):
        frappe.set_user("Administrator")
        so = frappe.get_doc(
            {
                "doctype": "Sales Order",
                "customer": self.CUSTOMER,
                "company": self.company,
                "transaction_date": str(transaction_date),
                "delivery_date": str(delivery_date),
                "currency": self.currency,
                "selling_price_list": self.price_list,
                "price_list_currency": self.currency,
                "plc_conversion_rate": 1.0,
                "items": [
                    {
                        "item_code": self.ITEM_CODE,
                        "qty": qty,
                        "rate": rate,
                        "warehouse": self.warehouse,
                    }
                ],
            }
        )
        so.insert(ignore_permissions=True)
        so.submit()
        frappe.set_user(self.user.name)
        return so

    def test_resolve_period_bounds_handles_month_rollover_and_90d_windows(self):
        from aios_v1.lib.sales_command_center import resolve_period_bounds

        self.assertEqual(
            resolve_period_bounds("current_month", today=date(2026, 1, 15)),
            (date(2026, 1, 1), date(2026, 1, 31)),
        )
        self.assertEqual(
            resolve_period_bounds("previous_month", today=date(2026, 1, 15)),
            (date(2025, 12, 1), date(2025, 12, 31)),
        )
        self.assertEqual(
            resolve_period_bounds("previous_month", today=date(2024, 3, 10)),
            (date(2024, 2, 1), date(2024, 2, 29)),
        )
        self.assertEqual(
            resolve_period_bounds("rolling_90d", today=date(2026, 11, 24)),
            (date(2026, 8, 27), date(2026, 11, 24)),
        )
        self.assertEqual(
            resolve_period_bounds("prev_rolling_90d", today=date(2026, 11, 24)),
            (date(2026, 5, 29), date(2026, 8, 26)),
        )
        with self.assertRaises(ValueError):
            resolve_period_bounds("last_year", today=date(2026, 11, 24))

    def test_revenue_month_excludes_previous_month_and_handles_zero_prev(self):
        import aios_v1.api.desktop as desktop_api

        today_dt = getdate(nowdate())
        cur_month_date = today_dt.replace(day=1)
        prev_month_date = cur_month_date - timedelta(days=1)

        si_cur = self._make_sales_invoice(cur_month_date, qty=5, rate=200_000.0)  # 1.000.000
        self._make_sales_invoice(
            cur_month_date,
            qty=-1,
            rate=200_000.0,
            is_return=1,
            return_against=si_cur.name,
        )  # -200.000
        si_prev = self._make_sales_invoice(prev_month_date, qty=5, rate=100_000.0)  # 500.000

        payload = frappe.call(desktop_api.domain, domain="sales")
        cards_by_key = {c["key"]: c for c in payload["cards"]}
        self.assertEqual(
            list(cards_by_key.keys()),
            [
                "revenue_month",
                "quotation_conversion",
                "open_orders",
                "pending_delivery",
                "pending_billing",
                "receivable",
            ],
        )
        rev = cards_by_key["revenue_month"]
        self.assertEqual(rev["format"], "currency")
        self.assertEqual(rev["currency"], self.currency)
        self.assertEqual(rev["value"], 800_000.0)
        self.assertEqual(rev["previous_value"], 500_000.0)
        self.assertEqual(rev["delta_percent"], 60.0)
        self.assertEqual(rev["action"], {"module": "sales_invoice", "preset": "current_month"})

        # Cancel previous month invoice -> previous_value = 0.0 -> delta_percent is None (no ZeroDivisionError)
        frappe.set_user("Administrator")
        frappe.get_doc("Sales Invoice", si_prev.name).cancel()
        frappe.set_user(self.user.name)

        payload_zero_prev = frappe.call(desktop_api.domain, domain="sales")
        rev_zero = {c["key"]: c for c in payload_zero_prev["cards"]}["revenue_month"]
        self.assertEqual(rev_zero["value"], 800_000.0)
        self.assertEqual(rev_zero["previous_value"], 0.0)
        self.assertIsNone(rev_zero["delta_percent"])

    def test_quotation_conversion_90d_classifies_three_statuses_excludes_active_open_and_fallbacks(self):
        import aios_v1.api.desktop as desktop_api
        from aios_v1.lib.sales_command_center import compute_quotation_conversion

        today_dt = getdate(nowdate())
        valid_future = add_days(today_dt, 14)

        # Empty company returns safe zeros and None ratios
        empty_res = compute_quotation_conversion(self.company, today=today_dt)
        self.assertEqual(
            empty_res,
            {
                "value": 0.0,
                "delta_percent": None,
                "previous_value": 0.0,
                "breakdown": {
                    "full_success": 0,
                    "partial_success": 0,
                    "no_conversion": 0,
                    "pending_count": 0,
                    "qty_conversion_percent": None,
                    "qty_source": "status_fallback",
                },
            },
        )

        # 1. Ordered -> full_success (qty 4 -> SO qty 4)
        q_ord = self._make_quotation(add_days(today_dt, -5), valid_future, qty=4)
        self._make_so_from_quotation(
            q_ord.name,
            qty=4,
            transaction_date=add_days(today_dt, -4),
            delivery_date=add_days(today_dt, 5),
        )

        # 2. Partially Ordered -> partial_success (qty 4 -> SO qty 1)
        q_part = self._make_quotation(add_days(today_dt, -5), valid_future, qty=4)
        self._make_so_from_quotation(
            q_part.name,
            qty=1,
            transaction_date=add_days(today_dt, -4),
            delivery_date=add_days(today_dt, 5),
        )

        # 3. Lost -> no_conversion (qty 2)
        q_lost = self._make_quotation(add_days(today_dt, -5), valid_future, qty=2)
        frappe.set_user("Administrator")
        frappe.db.set_value("Quotation", q_lost.name, "status", "Lost")

        # 4. Expired -> no_conversion (qty 2)
        q_exp = self._make_quotation(add_days(today_dt, -10), add_days(today_dt, -2), qty=2)
        frappe.db.set_value("Quotation", q_exp.name, "status", "Expired")

        # 5. Open past valid_till (status still Open) -> no_conversion (qty 2)
        self._make_quotation(add_days(today_dt, -10), add_days(today_dt, -1), qty=2)

        # 6. Open & Replied active (valid_till >= today) -> pending_count (excluded from denominator)
        self._make_quotation(add_days(today_dt, -2), valid_future, qty=10)
        q_replied = self._make_quotation(add_days(today_dt, -2), today_dt, qty=5)
        frappe.set_user("Administrator")
        frappe.db.set_value("Quotation", q_replied.name, "status", "Replied")

        # 7. Previous 90d window [D-179..D-90]: 1 Ordered quotation -> previous_value = 100.0
        q_prev = self._make_quotation(add_days(today_dt, -100), valid_future, qty=2)
        self._make_so_from_quotation(
            q_prev.name,
            qty=2,
            transaction_date=add_days(today_dt, -99),
            delivery_date=add_days(today_dt, -90),
        )

        frappe.set_user(self.user.name)
        res = compute_quotation_conversion(self.company, today=today_dt)
        # decided = 1 full + 1 partial + 3 no_conversion = 5 -> 2/5 = 40.0%
        # prev = 100.0% -> delta_percent = (40 - 100) / 100 * 100 = -60.0%
        # ordered_qty = 4 + 1 = 5; decided quoted_qty = 4 + 4 + 2 + 2 + 2 = 14 -> 5/14 = 35.71%
        self.assertEqual(res["value"], 40.0)
        self.assertEqual(res["previous_value"], 100.0)
        self.assertEqual(res["delta_percent"], -60.0)
        self.assertEqual(
            res["breakdown"],
            {
                "full_success": 1,
                "partial_success": 1,
                "no_conversion": 3,
                "pending_count": 2,
                "qty_conversion_percent": 35.71,
                "qty_source": "sales_order_item",
            },
        )

        domain_res = frappe.call(desktop_api.domain, domain="sales")
        conv_card = {c["key"]: c for c in domain_res["cards"]}["quotation_conversion"]
        self.assertEqual(conv_card["format"], "percent")
        self.assertEqual(conv_card["value"], 40.0)
        self.assertEqual(conv_card["previous_value"], 100.0)
        self.assertEqual(conv_card["delta_percent"], -60.0)
        self.assertEqual(conv_card["breakdown"], res["breakdown"])
        self.assertEqual(conv_card["action"], {"module": "quotation", "preset": "converted_90d"})

        # 8. Fallback branch: empty Sales Order Item.prevdoc_docname -> status_fallback (Ordered=100%, Partially Ordered=50%, others=0%)
        frappe.set_user("Administrator")
        for soi_name in frappe.get_all(
            "Sales Order Item",
            filters={"prevdoc_docname": ["in", [q_ord.name, q_part.name]]},
            pluck="name",
        ):
            frappe.db.set_value("Sales Order Item", soi_name, "prevdoc_docname", None)
            frappe.db.set_value("Sales Order Item", soi_name, "quotation_item", None)
        frappe.set_user(self.user.name)

        fallback_res = compute_quotation_conversion(self.company, today=today_dt)
        # Weighted qty fallback: (4*1.0 + 4*0.5 + 0 + 0 + 0) / 14 * 100 = 6/14 * 100 = 42.86
        self.assertEqual(fallback_res["breakdown"]["qty_source"], "status_fallback")
        self.assertEqual(fallback_res["breakdown"]["qty_conversion_percent"], 42.86)

    def test_pending_delivery_and_pending_billing_cards(self):
        from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note
        from erpnext.selling.doctype.sales_order.sales_order import (
            make_sales_invoice as so_make_sales_invoice,
        )
        from erpnext.stock.doctype.delivery_note.delivery_note import (
            make_sales_invoice as dn_make_sales_invoice,
        )

        import aios_v1.api.desktop as desktop_api

        today_dt = getdate(nowdate())

        # SO 1: pending delivery (docstatus=1, per_delivered=0, To Deliver and Bill), qty=4
        so_pending = self._make_standalone_so(today_dt, add_days(today_dt, 5), qty=4, rate=100_000.0)

        # SO 2: completed SO (delivered + billed 100%) -> excluded from open_orders & pending_delivery
        so_done = self._make_standalone_so(today_dt, add_days(today_dt, 5), qty=2, rate=100_000.0)
        frappe.set_user("Administrator")
        dn_done = make_delivery_note(so_done.name)
        dn_done.insert(ignore_permissions=True)
        dn_done.submit()
        si_from_dn = dn_make_sales_invoice(dn_done.name)
        si_from_dn.insert(ignore_permissions=True)
        si_from_dn.submit()

        # Delivery Note pending billing (from so_pending, partial qty=2 so SO stays pending delivery 50% < 100)
        dn_unbilled = make_delivery_note(so_pending.name)
        dn_unbilled.items[0].qty = 2
        dn_unbilled.insert(ignore_permissions=True)
        dn_unbilled.submit()

        # Return Delivery Note (is_return=1) -> must be excluded from pending_billing
        dn_return = make_delivery_note(so_pending.name)
        dn_return.is_return = 1
        dn_return.return_against = dn_unbilled.name
        dn_return.items[0].qty = -1
        dn_return.insert(ignore_permissions=True)
        dn_return.submit()

        self.assertTrue(callable(so_make_sales_invoice))

        frappe.set_user(self.user.name)
        payload = frappe.call(desktop_api.domain, domain="sales")
        cards = {c["key"]: c for c in payload["cards"]}

        self.assertEqual(cards["open_orders"]["value"], 1)
        self.assertEqual(cards["open_orders"]["action"], {"module": "sales_order", "preset": "open_orders"})
        self.assertEqual(cards["pending_delivery"]["value"], 1)
        self.assertEqual(cards["pending_delivery"]["format"], "number")
        self.assertEqual(
            cards["pending_delivery"]["action"],
            {"module": "sales_order", "preset": "pending_delivery"},
        )
        self.assertEqual(cards["pending_billing"]["value"], 1)
        self.assertEqual(cards["pending_billing"]["format"], "number")
        self.assertEqual(
            cards["pending_billing"]["action"],
            {"module": "delivery_note", "preset": "pending_billing"},
        )
        self.assertEqual(cards["receivable"]["value"], 200_000.0)
        self.assertEqual(cards["receivable"]["action"], {"module": "sales_invoice", "preset": "unpaid"})
