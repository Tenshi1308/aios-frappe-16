"""Integration tests for Sales Command Center domain cards, KPIs, chart, briefing, and API."""

from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, nowdate

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # pragma: no cover
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


class _SalesCommandCenterTestBase(IntegrationTestCase):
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

        frappe.cache.delete_keys(f"aios:sales_command_center:{self.company}*")
        frappe.set_user(self.user.name)
        frappe.local.session_obj = object()

    def _command_center_cache_key(
        self, currency: str | None = None, today: date | None = None
    ) -> str:
        curr = (currency or self.currency).strip().upper()
        ref_today = getdate(today or nowdate())
        return f"aios:sales_command_center:{self.company}:{curr}:{ref_today.isoformat()}"

    def _set_active_branches(self, keys: set[str]):
        from aios_v1.lib import branch_activation

        prev_user = frappe.session.user
        frappe.set_user("Administrator")
        try:
            doc = frappe.get_single(branch_activation.DOCTYPE)
            doc.set("branches", [])
            for key in sorted(keys):
                doc.append("branches", {"branch_key": key, "enabled": 1})
            doc.seeded = 1
            doc.save(ignore_permissions=True)
            branch_activation.clear_cache()
        finally:
            frappe.set_user(prev_user)

    def _restore_and_rollback(self):
        frappe.set_user("Administrator")
        if hasattr(self, "_orig_aios_company"):
            frappe.db.set_single_value("AIOS Setting", "default_company", self._orig_aios_company)
        if hasattr(self, "company"):
            frappe.cache.delete_keys(f"aios:sales_command_center:{self.company}*")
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


class TestSalesCards(_SalesCommandCenterTestBase):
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
        from aios_v1.lib.desktop_modules import resolve_preset_to_module_filters

        self.assertEqual(rev["value"], 800_000.0)
        self.assertEqual(rev["previous_value"], 500_000.0)
        self.assertEqual(rev["delta_percent"], 60.0)
        self.assertEqual(
            rev["action"],
            {
                "module": "sales_invoice",
                "preset": "current_month",
                "filters": resolve_preset_to_module_filters("sales_invoice", "current_month"),
            },
        )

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
        from aios_v1.lib.desktop_modules import resolve_preset_to_module_filters

        self.assertEqual(conv_card["previous_value"], 100.0)
        self.assertEqual(conv_card["delta_percent"], -60.0)
        self.assertEqual(conv_card["breakdown"], res["breakdown"])
        self.assertEqual(
            conv_card["action"],
            {
                "module": "quotation",
                "preset": "converted_90d",
                "filters": resolve_preset_to_module_filters("quotation", "converted_90d"),
            },
        )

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

        from aios_v1.lib.desktop_modules import resolve_preset_to_module_filters

        self.assertEqual(cards["open_orders"]["value"], 1)
        self.assertEqual(
            cards["open_orders"]["action"],
            {
                "module": "sales_order",
                "preset": "open_orders",
                "filters": resolve_preset_to_module_filters("sales_order", "open_orders"),
            },
        )
        self.assertEqual(cards["pending_delivery"]["value"], 1)
        self.assertEqual(cards["pending_delivery"]["format"], "number")
        self.assertEqual(
            cards["pending_delivery"]["action"],
            {
                "module": "sales_order",
                "preset": "pending_delivery",
                "filters": resolve_preset_to_module_filters("sales_order", "pending_delivery"),
            },
        )
        self.assertEqual(cards["pending_billing"]["value"], 1)
        self.assertEqual(cards["pending_billing"]["format"], "number")
        self.assertEqual(
            cards["pending_billing"]["action"],
            {
                "module": "delivery_note",
                "preset": "pending_billing",
                "filters": resolve_preset_to_module_filters("delivery_note", "pending_billing"),
            },
        )
        self.assertEqual(cards["receivable"]["value"], 200_000.0)
        self.assertEqual(
            cards["receivable"]["action"],
            {
                "module": "sales_invoice",
                "preset": "unpaid",
                "filters": resolve_preset_to_module_filters("sales_invoice", "unpaid"),
            },
        )


class TestSalesCommandCenterPayload(_SalesCommandCenterTestBase):
    def test_monthly_sales_returns_12_months_with_zero_fill_and_net_returns(self):
        import aios_v1.api.desktop as desktop_api

        today_dt = getdate(nowdate())
        cur_month_start = today_dt.replace(day=1)

        def _shift_month(anchor: date, delta_months: int) -> date:
            idx = anchor.year * 12 + (anchor.month - 1) + delta_months
            yr, mo0 = divmod(idx, 12)
            return date(yr, mo0 + 1, 1)

        two_months_ago = _shift_month(cur_month_start, -2)
        fourteen_months_ago = _shift_month(cur_month_start, -14)

        si_cur = self._make_sales_invoice(cur_month_start, qty=5, rate=200_000.0)  # 1.000.000
        self._make_sales_invoice(
            cur_month_start,
            qty=-1,
            rate=250_000.0,
            is_return=1,
            return_against=si_cur.name,
        )  # -250.000
        self._make_sales_invoice(two_months_ago, qty=2, rate=200_000.0)  # 400.000
        self._make_sales_invoice(fourteen_months_ago, qty=1, rate=999_000.0)  # outside 12m window

        payload = frappe.call(desktop_api.sales_command_center)
        monthly = payload["monthly_sales"]
        self.assertEqual(len(monthly), 12)

        expected_months = [_shift_month(cur_month_start, offset).strftime("%Y-%m") for offset in range(-11, 1)]
        self.assertEqual([item["month"] for item in monthly], expected_months)

        by_month = {item["month"]: item for item in monthly}
        for item in monthly:
            self.assertTrue(isinstance(item["label"], str) and item["label"].strip())
            self.assertIsInstance(item["total"], float)

        self.assertEqual(by_month[cur_month_start.strftime("%Y-%m")]["total"], 750_000.0)
        self.assertEqual(by_month[two_months_ago.strftime("%Y-%m")]["total"], 400_000.0)
        self.assertNotIn(fourteen_months_ago.strftime("%Y-%m"), by_month)

        zero_months = [
            item["total"]
            for item in monthly
            if item["month"] not in {cur_month_start.strftime("%Y-%m"), two_months_ago.strftime("%Y-%m")}
        ]
        self.assertEqual(len(zero_months), 10)
        self.assertTrue(all(val == 0.0 for val in zero_months))

    def test_briefing_and_actions_are_read_only_zero_llm_and_map_composite_keys(self):
        import aios_v1.api.desktop as desktop_api
        from aios_v1.lib.sales_command_center import _resolve_action_target

        si_real = self._make_sales_invoice(getdate(nowdate()), qty=1, rate=150_000.0)

        insight_before = frappe.db.count("AIOS Proactive Insight Log")
        conv_before = frappe.db.count("AIOS Conversation")
        msg_before = frappe.db.count("AIOS Message")
        draft_before = frappe.db.count("Pending Action Draft")

        mock_findings = [
            {
                "rule_key": "pricing_discount_anomaly",
                "reference_doctype": "Quotation",
                "name": "SAL-QTN-001::ITEM-001",
                "parent": "SAL-QTN-001",
                "customer_name": "PT Diskon Besar",
                "deviation_percent": -35.0,
                "base_grand_total": 2_000_000.0,
                "severity": "discount",
                "is_demo": True,
                "summary": "[DEMO] Anomali Harga SAL-QTN-001::ITEM-001",
            },
            {
                "rule_key": "pricing_discount_anomaly",
                "reference_doctype": "Sales Invoice",
                "name": f"{si_real.name}::ITEM-001",
                "parent": si_real.name,
                "customer_name": self.CUSTOMER,
                "deviation_percent": 40.0,
                "base_grand_total": 2_500_000.0,
                "severity": "overprice",
                "is_demo": False,
                "summary": f"Anomali Harga {si_real.name}::ITEM-001",
            },
            {
                "rule_key": "purchase_pattern_reorder",
                "reference_doctype": "Customer",
                "name": f"{self.CUSTOMER}::ITEM-002",
                "customer_name": self.CUSTOMER,
                "median_interval_days": 14,
                "base_grand_total": 3_000_000.0,
                "severity": "reorder_due",
                "is_demo": False,
                "summary": f"Pola Pembelian {self.CUSTOMER}",
            },
            {
                "rule_key": "quotation_followup",
                "reference_doctype": "Quotation",
                "name": "SAL-QTN-002",
                "customer_name": "PT Penawaran Aktif",
                "days_delta": 2,
                "base_grand_total": 1_500_000.0,
                "severity": "expiring_soon",
                "is_demo": False,
                "summary": "Follow-up Penawaran SAL-QTN-002",
            },
        ]

        with (
            patch("aios_v1.lib.sales_proactive.scan_all_sales_detectors", return_value=mock_findings),
            patch("aios_v1.lib.llm_client.chat_completion") as llm_mock,
            patch("aios_v1.lib.llm_client.chat_stream") as llm_stream_mock,
        ):
            payload = frappe.call(desktop_api.sales_command_center)

        llm_mock.assert_not_called()
        llm_stream_mock.assert_not_called()
        self.assertEqual(frappe.db.count("AIOS Proactive Insight Log"), insight_before)
        self.assertEqual(frappe.db.count("AIOS Conversation"), conv_before)
        self.assertEqual(frappe.db.count("AIOS Message"), msg_before)
        self.assertEqual(frappe.db.count("Pending Action Draft"), draft_before)

        self.assertEqual(payload["company"]["id"], self.company)
        self.assertEqual(payload["company"]["currency"], self.currency)
        self.assertFalse(payload["cached"])
        self.assertIn("generated_at", payload)
        self.assertTrue(
            payload["last_proactive_scan_at"] is None
            or isinstance(payload["last_proactive_scan_at"], str)
        )

        briefing = payload["briefing"]
        self.assertTrue(isinstance(briefing["headline"], str) and briefing["headline"])
        self.assertIsInstance(briefing["highlights"], list)
        self.assertGreaterEqual(len(briefing["highlights"]), 1)
        self.assertIn("draf", briefing["note"].lower())
        self.assertIn("otomatis", briefing["note"].lower())
        counts_by_rule = {c["rule_key"]: c for c in briefing["detector_counts"]}
        self.assertEqual(counts_by_rule["pricing_discount_anomaly"]["count"], 2)
        self.assertEqual(counts_by_rule["pricing_discount_anomaly"]["total_value"], 4_500_000.0)

        actions = payload["actions"]
        self.assertEqual(len(actions), 4)
        # Daily group first, then analytic sorted descending by amount
        self.assertEqual(
            [a["rule_key"] for a in actions],
            [
                "quotation_followup",
                "purchase_pattern_reorder",
                "pricing_discount_anomaly",
                "pricing_discount_anomaly",
            ],
        )
        self.assertEqual(actions[0]["priority_group"], "daily")
        self.assertEqual(
            actions[0]["target"],
            {"kind": "document", "module": "quotation", "name": "SAL-QTN-002"},
        )
        self.assertEqual(actions[1]["priority_group"], "analytic")
        self.assertEqual(
            actions[1]["target"],
            {
                "kind": "module_filter",
                "module": "sales_invoice",
                "filters": {"party": self.CUSTOMER},
            },
        )
        self.assertEqual(actions[2]["priority_group"], "analytic")
        self.assertEqual(
            actions[2]["target"],
            {"kind": "document", "module": "sales_invoice", "name": si_real.name},
        )
        self.assertEqual(actions[3]["priority_group"], "analytic")
        self.assertEqual(
            actions[3]["target"],
            {"kind": "document", "module": "quotation", "name": "SAL-QTN-001"},
        )
        self.assertTrue(actions[3]["is_demo"])

        # Fallback composite key with non-transaction doctype maps to sales_invoice party filter
        self.assertEqual(
            _resolve_action_target(
                {
                    "rule_key": "pricing_discount_anomaly",
                    "reference_doctype": "Customer",
                    "name": "CUST-001::ITEM-001",
                }
            ),
            {"kind": "module_filter", "module": "sales_invoice", "filters": {"party": "CUST-001"}},
        )

        # Actually invoke desktop.module with the emitted module_filter target to verify no ValidationError
        reorder_target = actions[1]["target"]
        mod_res = frappe.call(
            desktop_api.module,
            module=reorder_target["module"],
            filters=reorder_target["filters"],
        )
        self.assertIn(si_real.name, [row["name"] for row in mod_res["rows"]])

    def test_disabled_customer_transaction_anomaly_maps_to_sales_invoice_filter(self):
        import aios_v1.api.desktop as desktop_api
        from aios_v1.lib.sales_command_center import _resolve_action_target

        disabled_cust = "_Test Disabled Anomaly Customer"
        if not frappe.db.exists("Customer", disabled_cust):
            cust_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
            territory = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
            frappe.set_user("Administrator")
            frappe.get_doc(
                {
                    "doctype": "Customer",
                    "customer_name": disabled_cust,
                    "customer_type": "Company",
                    "customer_group": cust_group,
                    "territory": territory,
                    "disabled": 0,
                }
            ).insert(ignore_permissions=True)

        frappe.set_user("Administrator")
        si_disabled = frappe.get_doc(
            {
                "doctype": "Sales Invoice",
                "customer": disabled_cust,
                "company": self.company,
                "posting_date": str(getdate(nowdate())),
                "due_date": str(getdate(nowdate())),
                "set_posting_time": 1,
                "currency": self.currency,
                "selling_price_list": self.price_list,
                "price_list_currency": self.currency,
                "plc_conversion_rate": 1.0,
                "update_stock": 0,
                "debit_to": self.receivable_account,
                "items": [
                    {
                        "item_code": self.ITEM_CODE,
                        "qty": 1,
                        "rate": 120_000.0,
                        "income_account": self.income_account,
                        "cost_center": self.cost_center,
                    }
                ],
            }
        )
        si_disabled.insert(ignore_permissions=True)
        si_disabled.submit()
        frappe.db.set_value("Customer", disabled_cust, "disabled", 1)
        frappe.set_user(self.user.name)

        self.assertEqual(
            _resolve_action_target(
                {
                    "rule_key": "transaction_anomaly",
                    "anomaly_kind": "disabled_customer",
                    "reference_doctype": "Customer",
                    "name": disabled_cust,
                }
            ),
            {
                "kind": "module_filter",
                "module": "sales_invoice",
                "filters": {"party": disabled_cust},
            },
        )
        self.assertEqual(
            _resolve_action_target(
                {
                    "rule_key": "transaction_anomaly",
                    "anomaly_kind": "new_customer",
                    "reference_doctype": "Customer",
                    "name": self.CUSTOMER,
                }
            ),
            {"kind": "document", "module": "customer", "name": self.CUSTOMER},
        )

        mock_findings = [
            {
                "rule_key": "transaction_anomaly",
                "anomaly_kind": "disabled_customer",
                "reference_doctype": "Customer",
                "name": disabled_cust,
                "customer_name": disabled_cust,
                "base_grand_total": 120_000.0,
                "severity": "customer_anomaly",
                "is_demo": False,
                "summary": f"Customer Tidak Biasa {disabled_cust} — customer dinonaktifkan.",
            }
        ]
        with patch("aios_v1.lib.sales_proactive.scan_all_sales_detectors", return_value=mock_findings):
            payload = frappe.call(desktop_api.sales_command_center, force_refresh=1)

        self.assertEqual(len(payload["actions"]), 1)
        action_target = payload["actions"][0]["target"]
        self.assertEqual(
            action_target,
            {
                "kind": "module_filter",
                "module": "sales_invoice",
                "filters": {"party": disabled_cust},
            },
        )
        mod_res = frappe.call(
            desktop_api.module,
            module=action_target["module"],
            filters=action_target["filters"],
        )
        self.assertIn(si_disabled.name, [row["name"] for row in mod_res["rows"]])

    def test_branch_gate_blocks_before_reading_warm_redis_cache(self):
        import aios_v1.api.desktop as desktop_api
        from aios_v1.lib import branch_activation

        with patch("aios_v1.lib.sales_proactive.scan_all_sales_detectors", return_value=[]):
            warmed = frappe.call(desktop_api.sales_command_center)
        self.assertFalse(warmed["cached"])
        self.assertIsNotNone(frappe.cache.get_value(self._command_center_cache_key()))

        original = set(branch_activation.get_active_branches())
        self.addCleanup(self._set_active_branches, original)
        self._set_active_branches({"finance", "accounting", "purchasing"})

        orig_get_value = frappe.cache.get_value
        checked_keys = []

        def tracked_get_value(key, *args, **kwargs):
            checked_keys.append(key)
            return orig_get_value(key, *args, **kwargs)

        with patch.object(frappe.cache, "get_value", side_effect=tracked_get_value):
            with self.assertRaises(frappe.ValidationError) as raised:
                frappe.call(desktop_api.sales_command_center)

        self.assertIn("tidak aktif", str(raised.exception).lower())
        self.assertFalse(any(str(k).startswith("aios:sales_command_center:") for k in checked_keys))

    def test_force_refresh_bypasses_cache(self):
        import aios_v1.api.desktop as desktop_api

        with patch("aios_v1.lib.sales_proactive.scan_all_sales_detectors", return_value=[]) as scan_mock:
            first = frappe.call(desktop_api.sales_command_center)
            second = frappe.call(desktop_api.sales_command_center)
            third = frappe.call(desktop_api.sales_command_center, force_refresh=1)

        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertFalse(third["cached"])
        self.assertEqual(scan_mock.call_count, 2)

    def test_currency_change_and_custom_today_bypass_stale_cache(self):
        from aios_v1.lib.sales_command_center import (
            _command_center_cache_key,
            get_sales_command_center_payload,
        )

        today_dt = getdate(nowdate())
        tomorrow_dt = add_days(today_dt, 1)
        self.assertEqual(
            _command_center_cache_key(self.company, self.currency, today_dt),
            self._command_center_cache_key(self.currency, today_dt),
        )
        self.assertNotEqual(
            _command_center_cache_key(self.company, self.currency, today_dt),
            _command_center_cache_key(self.company, self.currency, tomorrow_dt),
        )

        with patch("aios_v1.lib.sales_proactive.scan_all_sales_detectors", return_value=[]) as scan_mock:
            first_base = get_sales_command_center_payload(self.company, self.currency)
            hit_base = get_sales_command_center_payload(self.company, self.currency)
            other_curr = get_sales_command_center_payload(self.company, "USD")
            custom_today = get_sales_command_center_payload(
                self.company,
                self.currency,
                today=date(2025, 6, 15),
            )
            after_custom = get_sales_command_center_payload(self.company, self.currency)
            with patch("frappe.utils.nowdate", return_value=str(tomorrow_dt)):
                next_day = get_sales_command_center_payload(self.company, self.currency)

        self.assertFalse(first_base["cached"])
        self.assertEqual(first_base["company"]["currency"], self.currency)
        self.assertTrue(hit_base["cached"])
        self.assertFalse(other_curr["cached"])
        self.assertEqual(other_curr["company"]["currency"], "USD")
        self.assertFalse(custom_today["cached"])
        self.assertEqual(custom_today["monthly_sales"][-1]["month"], "2025-06")
        self.assertTrue(after_custom["cached"])
        self.assertEqual(after_custom["monthly_sales"][-1]["month"], today_dt.strftime("%Y-%m"))
        self.assertFalse(next_day["cached"])
        self.assertEqual(scan_mock.call_count, 4)

    def test_actions_pagination_group_filtering_boundaries_and_cache_reuse(self):
        import aios_v1.api.desktop as desktop_api

        mock_findings = []
        # 15 daily findings with ascending base_grand_total so descending sort checks order
        for i in range(1, 16):
            mock_findings.append(
                {
                    "rule_key": "quotation_followup",
                    "reference_doctype": "Quotation",
                    "name": f"SAL-QTN-D{i:03d}",
                    "customer_name": f"Pelanggan Harian {i:02d}",
                    "days_delta": 1,
                    "base_grand_total": float(i * 100_000),
                    "severity": "expiring_soon",
                    "is_demo": False,
                    "summary": f"Follow-up {i}",
                }
            )
        # 13 analytic findings
        for i in range(1, 14):
            mock_findings.append(
                {
                    "rule_key": "churn_reactivation",
                    "reference_doctype": "Customer",
                    "name": f"CUST-A{i:03d}",
                    "customer_name": f"Pelanggan Analitik {i:02d}",
                    "base_grand_total": float(i * 500_000),
                    "severity": "dormant",
                    "is_demo": False,
                    "summary": f"Reaktivasi {i}",
                }
            )

        with patch(
            "aios_v1.lib.sales_proactive.scan_all_sales_detectors",
            return_value=mock_findings,
        ) as scan_mock:
            summary = frappe.call(
                desktop_api.sales_command_center,
                group="daily",
                page=1,
                page_size=5,
            )
            all_p1 = frappe.call(desktop_api.sales_command_center)
            all_p2 = frappe.call(desktop_api.sales_command_center, group="all", page=2, page_size=20)
            analytic_p1 = frappe.call(
                desktop_api.sales_command_center,
                group="analytic",
                page=1,
                page_size=20,
            )
            daily_p3 = frappe.call(
                desktop_api.sales_command_center,
                group="daily",
                page=3,
                page_size=5,
            )
            clamped_low = frappe.call(
                desktop_api.sales_command_center,
                group="all",
                page=0,
                page_size=0,
            )
            clamped_neg = frappe.call(
                desktop_api.sales_command_center,
                group="all",
                page=-4,
                page_size=250,
            )
            beyond_total = frappe.call(
                desktop_api.sales_command_center,
                group="all",
                page=99,
                page_size=20,
            )

        # Single detector scan shared across all paginated/filtered calls via Redis cache
        self.assertEqual(scan_mock.call_count, 1)

        # Summary call: top 5 daily items descending
        self.assertFalse(summary["cached"])
        self.assertEqual(summary["actions_group"], "daily")
        self.assertEqual(summary["actions_page"], 1)
        self.assertEqual(summary["actions_page_size"], 5)
        self.assertEqual(summary["actions_total"], 15)
        self.assertEqual(summary["actions_total_pages"], 3)
        self.assertEqual(summary["actions_counts"], {"all": 28, "daily": 15, "analytic": 13})
        self.assertEqual(
            [a["reference_name"] for a in summary["actions"]],
            [f"SAL-QTN-D{i:03d}" for i in (15, 14, 13, 12, 11)],
        )

        # Default all p1 (20 items: 15 daily desc then top 5 analytic desc) & p2 (remaining 8 analytic)
        self.assertTrue(all_p1["cached"])
        self.assertEqual(all_p1["actions_group"], "all")
        self.assertEqual(all_p1["actions_page"], 1)
        self.assertEqual(all_p1["actions_page_size"], 20)
        self.assertEqual(all_p1["actions_total"], 28)
        self.assertEqual(all_p1["actions_total_pages"], 2)
        self.assertEqual(len(all_p1["actions"]), 20)
        self.assertEqual(
            [a["reference_name"] for a in all_p1["actions"][:3]],
            ["SAL-QTN-D015", "SAL-QTN-D014", "SAL-QTN-D013"],
        )
        self.assertEqual(
            [a["reference_name"] for a in all_p1["actions"][15:20]],
            [f"CUST-A{i:03d}" for i in (13, 12, 11, 10, 9)],
        )

        self.assertTrue(all_p2["cached"])
        self.assertEqual(all_p2["actions_page"], 2)
        self.assertEqual(len(all_p2["actions"]), 8)
        self.assertEqual(
            [a["reference_name"] for a in all_p2["actions"]],
            [f"CUST-A{i:03d}" for i in range(8, 0, -1)],
        )

        # Analytic filter & daily p3
        self.assertTrue(analytic_p1["cached"])
        self.assertEqual(analytic_p1["actions_group"], "analytic")
        self.assertEqual(analytic_p1["actions_total"], 13)
        self.assertEqual(analytic_p1["actions_total_pages"], 1)
        self.assertTrue(all(a["priority_group"] == "analytic" for a in analytic_p1["actions"]))
        self.assertEqual(analytic_p1["actions"][0]["reference_name"], "CUST-A013")

        self.assertEqual(
            [a["reference_name"] for a in daily_p3["actions"]],
            [f"SAL-QTN-D{i:03d}" for i in (5, 4, 3, 2, 1)],
        )

        # Clamping & beyond-total behavior
        self.assertEqual(clamped_low["actions_page"], 1)
        self.assertEqual(clamped_low["actions_page_size"], 1)
        self.assertEqual(len(clamped_low["actions"]), 1)

        self.assertEqual(clamped_neg["actions_page"], 1)
        self.assertEqual(clamped_neg["actions_page_size"], 100)
        self.assertEqual(len(clamped_neg["actions"]), 28)

        self.assertEqual(beyond_total["actions"], [])
        self.assertEqual(beyond_total["actions_page"], 99)
        self.assertEqual(beyond_total["actions_total"], 28)
        self.assertEqual(beyond_total["actions_total_pages"], 2)

        # Invalid group & invalid page raise ValidationError
        with self.assertRaises(frappe.ValidationError):
            frappe.call(desktop_api.sales_command_center, group="unknown")
        with self.assertRaises(frappe.ValidationError):
            frappe.call(desktop_api.sales_command_center, page="abc")

        # Empty findings returns zero totals & zero pages
        with patch("aios_v1.lib.sales_proactive.scan_all_sales_detectors", return_value=[]):
            empty = frappe.call(desktop_api.sales_command_center, force_refresh=1)
        self.assertEqual(empty["actions"], [])
        self.assertEqual(empty["actions_total"], 0)
        self.assertEqual(empty["actions_total_pages"], 0)
        self.assertEqual(empty["actions_counts"], {"all": 0, "daily": 0, "analytic": 0})


class TestCommandCenterDemoSeed(_SalesCommandCenterTestBase):
    def test_demo_seed_creates_relative_dated_data_for_6_cards_and_cleanup_removes_all(self):
        import aios_v1.api.desktop as desktop_api
        from aios_v1.lib.sales_command_center import (
            build_monthly_sales_series,
            compute_quotation_conversion,
            get_sales_command_center_payload,
        )
        from aios_v1.setup_poc.seed_sales_proactive_demo import (
            DEMO_CC_CUSTOMERS,
            DEMO_CC_ITEM_CODE,
            cleanup_command_center_demo,
            seed_command_center_demo,
        )

        today_dt = getdate(nowdate())
        # Non-DEMO real client record must survive cleanup untouched
        real_cust = "_Test Real Client Keep"
        if not frappe.db.exists("Customer", real_cust):
            cust_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
            territory = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
            frappe.set_user("Administrator")
            frappe.get_doc(
                {
                    "doctype": "Customer",
                    "customer_name": real_cust,
                    "customer_type": "Company",
                    "customer_group": cust_group,
                    "territory": territory,
                }
            ).insert(ignore_permissions=True)
            frappe.set_user(self.user.name)

        frappe.set_user("Administrator")
        seeded = seed_command_center_demo(company=self.company, today=today_dt)
        frappe.set_user(self.user.name)

        self.assertEqual(seeded["status"], "success")
        self.assertEqual(seeded["company"], self.company)
        self.assertGreaterEqual(len(seeded["created"]["quotations"]), 4)
        self.assertGreaterEqual(len(seeded["created"]["sales_orders"]), 2)
        self.assertGreaterEqual(len(seeded["created"]["delivery_notes"]), 1)
        self.assertGreaterEqual(len(seeded["created"]["sales_invoices"]), 6)

        domain_payload = frappe.call(desktop_api.domain, domain="sales")
        cards = {card["key"]: card for card in domain_payload["cards"]}
        self.assertEqual(
            list(cards.keys()),
            [
                "revenue_month",
                "quotation_conversion",
                "open_orders",
                "pending_delivery",
                "pending_billing",
                "receivable",
            ],
        )
        self.assertGreater(cards["revenue_month"]["value"], 0.0)
        self.assertGreater(cards["revenue_month"]["previous_value"], 0.0)
        self.assertIsNotNone(cards["revenue_month"]["delta_percent"])

        conv_bd = cards["quotation_conversion"]["breakdown"]
        self.assertGreaterEqual(conv_bd["full_success"], 1)
        self.assertGreaterEqual(conv_bd["partial_success"], 1)
        self.assertGreaterEqual(conv_bd["no_conversion"], 1)
        self.assertGreaterEqual(conv_bd["pending_count"], 1)
        self.assertGreater(cards["quotation_conversion"]["value"], 0.0)

        self.assertGreaterEqual(cards["open_orders"]["value"], 2)
        self.assertGreaterEqual(cards["pending_delivery"]["value"], 2)
        self.assertGreaterEqual(cards["pending_billing"]["value"], 1)
        self.assertGreater(cards["receivable"]["value"], 0.0)

        cc_payload = frappe.call(desktop_api.sales_command_center, force_refresh=1)
        monthly = cc_payload["monthly_sales"]
        self.assertEqual(len(monthly), 12)
        nonzero_months = [pt for pt in monthly if pt["total"] > 0]
        self.assertGreaterEqual(len(nonzero_months), 5)
        self.assertGreater(monthly[-1]["total"], 0.0)
        self.assertGreater(monthly[-2]["total"], 0.0)

        daily_actions = [a for a in cc_payload["actions"] if a["priority_group"] == "daily"]
        daily_rules = {a["rule_key"] for a in daily_actions}
        self.assertEqual(daily_rules, {"quotation_followup", "so_fulfillment", "delivered_unbilled"})
        self.assertTrue(all(a["is_demo"] for a in daily_actions))
        self.assertTrue(all("DEMO" in a["customer_name"] for a in daily_actions))

        # Re-seed with a custom relative anchor `today` (proves relative date logic & idempotency)
        custom_today = date(2025, 6, 15)
        frappe.set_user("Administrator")
        reseeded = seed_command_center_demo(company=self.company, today=custom_today)
        frappe.set_user(self.user.name)
        self.assertEqual(reseeded["status"], "success")

        custom_series = build_monthly_sales_series(self.company, months=12, today=custom_today)
        self.assertEqual(custom_series[-1]["month"], "2025-06")
        self.assertGreater(custom_series[-1]["total"], 0.0)
        self.assertGreater(custom_series[-2]["total"], 0.0)
        custom_conv = compute_quotation_conversion(self.company, today=custom_today)
        self.assertGreaterEqual(custom_conv["breakdown"]["full_success"], 1)
        self.assertGreaterEqual(custom_conv["breakdown"]["partial_success"], 1)
        self.assertGreaterEqual(custom_conv["breakdown"]["no_conversion"], 1)
        self.assertGreaterEqual(custom_conv["breakdown"]["pending_count"], 1)
        custom_cc = get_sales_command_center_payload(self.company, self.currency, today=custom_today)
        self.assertEqual(
            {a["rule_key"] for a in custom_cc["actions"] if a["priority_group"] == "daily"},
            {"quotation_followup", "so_fulfillment", "delivered_unbilled"},
        )

        # Insert non-DEMO pricing_discount_anomaly composite-key log + unrelated orphan log (must survive cleanup)
        # alongside Command Center DEMO insight logs (must be deleted by cleanup).
        real_si = self._make_sales_invoice(today_dt, qty=1, rate=100_000.0)
        frappe.set_user("Administrator")

        def _insert_insight_log(rule_key: str, ref_doctype: str, ref_name: str) -> str:
            doc = frappe.get_doc(
                {
                    "doctype": "AIOS Proactive Insight Log",
                    "rule_key": rule_key,
                    "reference_doctype": ref_doctype,
                    "reference_name": ref_name,
                    "insight_date": str(today_dt),
                    "recipient_user": self.user.name,
                    "status": "SENT_DESK",
                }
            ).insert(ignore_permissions=True)
            return str(doc.name)

        live_pricing_log = _insert_insight_log(
            "pricing_discount_anomaly", "Sales Invoice", f"{real_si.name}::NON-DEMO-ITEM"
        )
        unrelated_orphan_log = _insert_insight_log(
            "pricing_discount_anomaly", "Sales Invoice", "NON-DEMO-INVOICE-999::NON-DEMO-ITEM"
        )
        demo_si_log = _insert_insight_log(
            "pricing_discount_anomaly",
            "Sales Invoice",
            f"{reseeded['created']['sales_invoices'][0]}::{DEMO_CC_ITEM_CODE}",
        )
        demo_qtn_log = _insert_insight_log(
            "quotation_followup", "Quotation", reseeded["created"]["quotations"][0]
        )
        demo_cust_log = _insert_insight_log(
            "churn_reactivation", "Customer", DEMO_CC_CUSTOMERS[0]
        )

        # Cleanup removes all Command Center DEMO records & leaves real client data intact
        cleanup = cleanup_command_center_demo()
        cleanup_again = cleanup_command_center_demo()
        frappe.set_user(self.user.name)

        self.assertEqual(cleanup["status"], "success")
        self.assertGreaterEqual(cleanup["deleted"]["Sales Invoice"], 6)
        self.assertGreaterEqual(cleanup["deleted"]["Delivery Note"], 1)
        self.assertGreaterEqual(cleanup["deleted"]["Sales Order"], 2)
        self.assertGreaterEqual(cleanup["deleted"]["Quotation"], 4)
        self.assertGreaterEqual(cleanup["deleted"]["Customer"], 1)
        self.assertEqual(cleanup["deleted"]["Item"], 1)
        self.assertGreaterEqual(cleanup["deleted"]["AIOS Proactive Insight Log"], 3)

        self.assertEqual(cleanup_again["status"], "success")
        self.assertTrue(all(v == 0 for v in cleanup_again["deleted"].values()))

        self.assertTrue(frappe.db.exists("AIOS Proactive Insight Log", live_pricing_log))
        self.assertTrue(frappe.db.exists("AIOS Proactive Insight Log", unrelated_orphan_log))
        self.assertFalse(frappe.db.exists("AIOS Proactive Insight Log", demo_si_log))
        self.assertFalse(frappe.db.exists("AIOS Proactive Insight Log", demo_qtn_log))
        self.assertFalse(frappe.db.exists("AIOS Proactive Insight Log", demo_cust_log))

        for cust in DEMO_CC_CUSTOMERS:
            self.assertFalse(frappe.db.exists("Customer", cust))
            for dt, field in (
                ("Sales Invoice", "customer"),
                ("Delivery Note", "customer"),
                ("Sales Order", "customer"),
                ("Quotation", "party_name"),
            ):
                self.assertEqual(frappe.get_all(dt, filters={field: cust}, pluck="name"), [])
        self.assertFalse(frappe.db.exists("Item", DEMO_CC_ITEM_CODE))
        self.assertTrue(frappe.db.exists("Customer", real_cust))

