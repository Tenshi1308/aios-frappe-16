"""Tests for Stage 3 Sales proactive detector (transaction_anomaly).

Ten-locked decisions (22 Nov 2026): TN1 O1 duplicate = identical content+total
(Sales Invoice only in v1), mitigations (first idle, same creator <1h), TN2/TN3
P-A reference = newest document, TN4 one detector with severity sub-kinds,
TN7 window 1 day, TN8 round(total) exact, TN9 value > median x3 min 3 history,
TN10 date anomalies (future posting / far-future delivery / invoice before
linked DN), TN11 customer anomalies (new <30 days > 3x site median min 3
site invoices; disabled with new invoice), TN12 windowed dedup 7 days,
TN13 two old tests may go 7 -> 8, TN14 rule_key transaction_anomaly.
"""

import unittest
from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, nowdate

try:
    from frappe.tests import IntegrationTestCase
except ImportError:  # pragma: no cover
    from frappe.tests.utils import FrappeTestCase as IntegrationTestCase  # type: ignore


TODAY = getdate("2026-11-22")


def _dup_si_row(
    name,
    total,
    creation,
    owner="seller-a",
    customer="CUST-DUP",
    customer_name="PT Duplikat",
    outstanding=5_000_000.0,
    has_delivery=False,
    docstatus=1,
    is_return=0,
    composition=(("ITEM-A", 2.0),),
):
    return {
        "name": name,
        "customer": customer,
        "customer_name": customer_name,
        "docstatus": docstatus,
        "is_return": is_return,
        "base_grand_total": total,
        "creation": creation,
        "owner": owner,
        "outstanding_amount": outstanding,
        "has_delivery": has_delivery,
        "composition": composition,
    }


class TestDuplicateDetector(IntegrationTestCase):
    """TN1 O1 + tiga mitigasi Ten: isi+total sama, jendela, first idle, pembuat<1 jam."""

    def test_identical_pair_same_creator_under_one_hour_flags_once(self):
        from aios_v1.lib.sales_proactive import evaluate_duplicate_rows

        rows = [
            _dup_si_row("SAL-INV-DUP-OLD", 10_000_000.0, "2026-11-22 09:00:00"),
            _dup_si_row("SAL-INV-DUP-NEW", 10_000_000.0, "2026-11-22 09:20:00"),
        ]
        findings = evaluate_duplicate_rows(rows, today=TODAY)
        self.assertEqual(len(findings), 1)
        finding = findings[0]
        self.assertEqual(finding["rule_key"], "transaction_anomaly")
        self.assertEqual(finding["severity"], "duplicate_exact")
        # TN2/TN3 P-A: acuan dokumen terbaru, bukan komposit
        self.assertEqual(finding["name"], "SAL-INV-DUP-NEW")
        self.assertEqual(finding["reference_doctype"], "Sales Invoice")
        self.assertIn("SAL-INV-DUP-NEW", finding["summary"])
        self.assertIn("SAL-INV-DUP-OLD", finding["summary"])
        # wording "tidak biasa", bukan "salah"
        self.assertIn("tidak biasa", finding["summary"])

    def test_over_one_hour_gap_or_different_creator_not_flagged(self):
        from aios_v1.lib.sales_proactive import evaluate_duplicate_rows

        # selang di atas 1 jam -> dianggap sengaja
        rows = [
            _dup_si_row("SAL-INV-GAP-OLD", 10_000_000.0, "2026-11-22 09:00:00"),
            _dup_si_row("SAL-INV-GAP-NEW", 10_000_000.0, "2026-11-22 10:01:00"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

        # pembuat beda -> dianggap sengaja
        rows = [
            _dup_si_row("SAL-INV-OW1", 10_000_000.0, "2026-11-22 09:00:00", owner="seller-a"),
            _dup_si_row("SAL-INV-OW2", 10_000_000.0, "2026-11-22 09:10:00", owner="seller-b"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

    def test_first_shipped_or_settled_pair_not_flagged(self):
        from aios_v1.lib.sales_proactive import evaluate_duplicate_rows

        # pertama sudah "dikirim" (punya pengiriman)
        rows = [
            _dup_si_row("SAL-INV-SHIP-OLD", 10_000_000.0, "2026-11-22 09:00:00", has_delivery=True),
            _dup_si_row("SAL-INV-SHIP-NEW", 10_000_000.0, "2026-11-22 09:20:00"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

        # pertama sudah "ditagih" (lunas: outstanding 0)
        rows = [
            _dup_si_row("SAL-INV-PAID-OLD", 10_000_000.0, "2026-11-22 09:00:00", outstanding=0.0),
            _dup_si_row("SAL-INV-PAID-NEW", 10_000_000.0, "2026-11-22 09:20:00"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

    def test_different_customer_items_or_total_not_flagged(self):
        from aios_v1.lib.sales_proactive import evaluate_duplicate_rows

        # customer beda
        rows = [
            _dup_si_row("SAL-INV-C1", 10_000_000.0, "2026-11-22 09:00:00", customer="CUST-1"),
            _dup_si_row("SAL-INV-C2", 10_000_000.0, "2026-11-22 09:10:00", customer="CUST-2"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

        # komposisi baris beda
        rows = [
            _dup_si_row("SAL-INV-K1", 10_000_000.0, "2026-11-22 09:00:00"),
            _dup_si_row("SAL-INV-K2", 10_000_000.0, "2026-11-22 09:10:00", composition=(("ITEM-A", 3.0),)),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

        # total beda
        rows = [
            _dup_si_row("SAL-INV-T1", 10_000_000.0, "2026-11-22 09:00:00"),
            _dup_si_row("SAL-INV-T2", 10_500_000.0, "2026-11-22 09:10:00"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

        # draft (docstatus 0) dan retur tidak dinilai
        rows = [
            _dup_si_row("SAL-INV-D0", 10_000_000.0, "2026-11-22 09:00:00", docstatus=0),
            _dup_si_row("SAL-INV-D1", 10_000_000.0, "2026-11-22 09:10:00"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])
        rows = [
            _dup_si_row("SAL-INV-R1", 10_000_000.0, "2026-11-22 09:00:00", is_return=1),
            _dup_si_row("SAL-INV-R2", 10_000_000.0, "2026-11-22 09:10:00", is_return=1),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])

    def test_routine_identical_invoices_one_day_apart_not_flagged(self):
        """Langganan rutin identik (selang ~23 jam) tidak ditandai di jendela 1 hari."""
        from aios_v1.lib.sales_proactive import evaluate_duplicate_rows

        rows = [
            _dup_si_row("SAL-INV-RT-OLD", 10_000_000.0, "2026-11-21 09:00:00"),
            _dup_si_row("SAL-INV-RT-NEW", 10_000_000.0, "2026-11-22 08:00:00"),
        ]
        self.assertEqual(evaluate_duplicate_rows(rows, today=TODAY), [])


class TestTransactionAnomalyDetector(IntegrationTestCase):
    """TN9 nilai (median x3, min 3 riwayat), TN10 tanggal, TN11 customer."""

    def test_value_anomaly_needs_min_history_and_strict_threshold(self):
        from aios_v1.lib.sales_proactive import evaluate_value_anomaly_rows

        # riwayat kurang dari 3 -> tidak dinilai
        rows = [
            {
                "customer": "CUST-V1",
                "customer_name": "PT Riwayat Kurang",
                "history_totals": [10_000_000.0, 12_000_000.0],
                "candidates": [{"name": "SAL-INV-V1", "total": 90_000_000.0, "posting_date": "2026-11-22"}],
            }
        ]
        self.assertEqual(evaluate_value_anomaly_rows(rows, today=TODAY), [])

        # 4 riwayat, median 10jt, kandidat 100jt > 3x median -> temuan
        rows = [
            {
                "customer": "CUST-V2",
                "customer_name": "PT Lonjakan",
                "history_totals": [10_000_000.0, 10_000_000.0, 10_000_000.0, 100_000_000.0],
                "candidates": [{"name": "SAL-INV-V2", "total": 100_000_000.0, "posting_date": "2026-11-22"}],
            }
        ]
        findings = evaluate_value_anomaly_rows(rows, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["SAL-INV-V2"])
        self.assertEqual(findings[0]["severity"], "value_anomaly")
        self.assertEqual(findings[0]["reference_doctype"], "Sales Invoice")

        # tepat di ambang (3x median) -> bukan "lebih dari" -> tidak ditandai
        rows = [
            {
                "customer": "CUST-V3",
                "customer_name": "PT Di Ambang",
                "history_totals": [10_000_000.0, 10_000_000.0, 30_000_000.0],
                "candidates": [{"name": "SAL-INV-V3", "total": 30_000_000.0, "posting_date": "2026-11-22"}],
            }
        ]
        self.assertEqual(evaluate_value_anomaly_rows(rows, today=TODAY), [])

        # median nol -> tidak ada pembanding
        rows = [
            {
                "customer": "CUST-V4",
                "customer_name": "PT Median Nol",
                "history_totals": [0.0, 0.0, 0.0, 50_000_000.0],
                "candidates": [{"name": "SAL-INV-V4", "total": 50_000_000.0, "posting_date": "2026-11-22"}],
            }
        ]
        self.assertEqual(evaluate_value_anomaly_rows(rows, today=TODAY), [])

    def test_future_posting_date_flagged_at_k_zero(self):
        from aios_v1.lib.sales_proactive import evaluate_future_posting_rows

        rows = [
            {"name": "SAL-INV-F1", "customer_name": "PT Depan", "posting_date": "2026-11-23", "base_grand_total": 5_000_000.0},
            {"name": "SAL-INV-F2", "customer_name": "PT Hari Ini", "posting_date": "2026-11-22", "base_grand_total": 5_000_000.0},
            {"name": "SAL-INV-F3", "customer_name": "PT Lampau", "posting_date": "2026-11-21", "base_grand_total": 5_000_000.0},
        ]
        findings = evaluate_future_posting_rows(rows, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["SAL-INV-F1"])
        self.assertEqual(findings[0]["severity"], "date_anomaly")

    def test_far_future_delivery_date_flagged_beyond_365(self):
        from aios_v1.lib.sales_proactive import evaluate_far_future_delivery_rows

        rows = [
            {"name": "SAL-ORD-F1", "customer_name": "PT Jauh", "delivery_date": "2027-11-23", "base_grand_total": 8_000_000.0},
            {"name": "SAL-ORD-F2", "customer_name": "PT Tepat Setahun", "delivery_date": "2027-11-22", "base_grand_total": 8_000_000.0},
        ]
        findings = evaluate_far_future_delivery_rows(rows, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["SAL-ORD-F1"])
        self.assertEqual(findings[0]["reference_doctype"], "Sales Order")

    def test_invoice_before_linked_delivery_note_flagged(self):
        from aios_v1.lib.sales_proactive import evaluate_backdated_invoice_rows

        rows = [
            {
                "name": "SAL-INV-B1",
                "customer_name": "PT Mundur",
                "posting_date": "2026-11-20",
                "dn_posting_date": "2026-11-25",
                "base_grand_total": 6_000_000.0,
            },
            {
                "name": "SAL-INV-B2",
                "customer_name": "PT Normal",
                "posting_date": "2026-11-26",
                "dn_posting_date": "2026-11-25",
                "base_grand_total": 6_000_000.0,
            },
        ]
        findings = evaluate_backdated_invoice_rows(rows, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["SAL-INV-B1"])

    def test_new_customer_large_first_invoice_flagged(self):
        from aios_v1.lib.sales_proactive import evaluate_customer_anomaly_rows

        site_median = 5_000_000.0
        rows = [
            {
                "customer": "CUST-NEW1",
                "customer_name": "DEMO - PT Baru Besar",
                "anomaly_kind": "new_customer",
                "creation_days": 5,
                "invoice_total": 20_000_000.0,
            },
            {
                "customer": "CUST-NEW2",
                "customer_name": "PT Baru Kecil",
                "anomaly_kind": "new_customer",
                "creation_days": 5,
                "invoice_total": 10_000_000.0,
            },
            {
                "customer": "CUST-NEW3",
                "customer_name": "PT Baru Tua",
                "anomaly_kind": "new_customer",
                "creation_days": 40,
                "invoice_total": 20_000_000.0,
            },
            {
                "customer": "CUST-NEW4",
                "customer_name": "PT Baru Di Ambang",
                "anomaly_kind": "new_customer",
                "creation_days": 5,
                "invoice_total": 15_000_000.0,
            },
        ]
        findings = evaluate_customer_anomaly_rows(rows, site_median=site_median, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["CUST-NEW1"])
        self.assertEqual(findings[0]["reference_doctype"], "Customer")
        self.assertEqual(findings[0]["severity"], "customer_anomaly")

    def test_new_customer_skipped_without_site_median(self):
        from aios_v1.lib.sales_proactive import evaluate_customer_anomaly_rows

        rows = [
            {
                "customer": "CUST-NEW5",
                "customer_name": "PT Tanpa Pembanding",
                "anomaly_kind": "new_customer",
                "creation_days": 5,
                "invoice_total": 90_000_000.0,
            }
        ]
        self.assertEqual(evaluate_customer_anomaly_rows(rows, site_median=None, today=TODAY), [])

    def test_disabled_customer_with_new_invoice_flagged(self):
        from aios_v1.lib.sales_proactive import evaluate_customer_anomaly_rows

        rows = [
            {
                "customer": "CUST-DIS1",
                "customer_name": "PT Nonaktif Jalan Lagi",
                "anomaly_kind": "disabled_customer",
                "has_recent_invoice": True,
                "invoice_total": 3_000_000.0,
            },
            {
                "customer": "CUST-DIS2",
                "customer_name": "PT Nonaktif Diam",
                "anomaly_kind": "disabled_customer",
                "has_recent_invoice": False,
                "invoice_total": 0.0,
            },
        ]
        findings = evaluate_customer_anomaly_rows(rows, site_median=5_000_000.0, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["CUST-DIS1"])


class TestAnomalyPricingSeparation(IntegrationTestCase):
    """TN6: tidak ada penekanan — invoice yang kena Pricing tetap dapat temuan Transaction."""

    def test_pricing_flagged_invoice_still_gets_transaction_finding(self):
        from aios_v1.lib.sales_proactive import evaluate_value_anomaly_rows

        rows = [
            {
                "customer": "CUST-PR",
                "customer_name": "PT Diskon Besar",
                "history_totals": [10_000_000.0, 10_000_000.0, 10_000_000.0, 90_000_000.0],
                "candidates": [
                    {"name": "SAL-INV-PR", "total": 90_000_000.0, "posting_date": "2026-11-22", "pricing_flagged": True}
                ],
            }
        ]
        findings = evaluate_value_anomaly_rows(rows, today=TODAY)
        self.assertEqual([f["name"] for f in findings], ["SAL-INV-PR"])


class TestTahap3Dedup(IntegrationTestCase):
    """TN12: dedup berjendela 7 hari pola is_churn_deduped; TN3 P-A kunci acuan."""

    REF_DT = "Sales Invoice"
    REF_NAME = "SAL-INV-DEDUP-T3"

    def _clean(self):
        for name in frappe.get_all(
            "AIOS Proactive Insight Log",
            filters={"rule_key": "transaction_anomaly", "reference_name": self.REF_NAME},
            pluck="name",
        ):
            frappe.delete_doc("AIOS Proactive Insight Log", name, ignore_permissions=True, force=True)

    def test_windowed_dedup_seven_days_per_reference(self):
        from aios_v1.lib.sales_proactive import is_transaction_anomaly_deduped

        self._clean()

        def _log(insight_date, ref_dt=self.REF_DT, ref_name=self.REF_NAME):
            frappe.get_doc(
                {
                    "doctype": "AIOS Proactive Insight Log",
                    "rule_key": "transaction_anomaly",
                    "reference_doctype": ref_dt,
                    "reference_name": ref_name,
                    "insight_date": insight_date,
                    "recipient_user": "Administrator",
                    "status": "SENT_DESK",
                }
            ).insert(ignore_permissions=True)

        try:
            _log("2026-11-18")  # 4 hari lalu -> masih dalam jendela 7 hari
            self.assertTrue(is_transaction_anomaly_deduped(self.REF_DT, self.REF_NAME, "Administrator", "2026-11-22"))
            # tepat 7 hari kemudian -> boleh kirim lagi
            self.assertFalse(is_transaction_anomaly_deduped(self.REF_DT, self.REF_NAME, "Administrator", "2026-11-25"))
            # referensi lain tidak terpengaruh
            self.assertFalse(is_transaction_anomaly_deduped(self.REF_DT, "SAL-INV-LAIN", "Administrator", "2026-11-22"))
            # doctype lain tidak terpengaruh
            self.assertFalse(is_transaction_anomaly_deduped("Customer", self.REF_NAME, "Administrator", "2026-11-22"))
        finally:
            self._clean()


class TestTahap3ScanIntegration(IntegrationTestCase):
    """TN4 satu detektor terdaftar; TN13 angka 8; ringkasan top-10 + overflow + tautan."""

    def test_transaction_anomaly_registered_as_eighth_detector(self):
        from aios_v1.lib.sales_proactive import DETECTOR_KEYS, _DETECTOR_LABELS

        self.assertIn("transaction_anomaly", DETECTOR_KEYS)
        self.assertEqual(len(DETECTOR_KEYS), 8)
        keys = [key for key, _label in _DETECTOR_LABELS]
        self.assertEqual(len(keys), 8)
        self.assertIn("transaction_anomaly", keys)

    def test_scan_all_runs_transaction_anomaly_and_creates_zero_drafts(self):
        from aios_v1.lib.sales_proactive import scan_all_sales_detectors

        drafts_before = frappe.db.count("Pending Action Draft")
        scan_all_sales_detectors(today=getdate(nowdate()))
        self.assertEqual(frappe.db.count("Pending Action Draft"), drafts_before)

    def test_summary_caps_at_top_10_with_overflow_directing_to_app(self):
        """Ten 22 Nov 19:31 / Task 8 Command Center: tautan dihapus — baris overflow
        mengarahkan ke beranda "Sales" di Desk, tanpa URL apa pun."""
        from aios_v1.lib.sales_proactive import build_proactive_summary

        findings = [
            {
                "rule_key": "transaction_anomaly",
                "reference_doctype": "Sales Invoice",
                "name": f"SAL-INV-SUM-{i:02d}",
                "customer_name": f"PT Ringkasan {i}",
                "base_grand_total": float((i + 1) * 1_000_000),
                "severity": "value_anomaly",
                "is_demo": False,
            }
            for i in range(12)
        ]
        summary = build_proactive_summary(findings, insight_date="2026-11-22")
        self.assertIn("10 Temuan Teratas (nilai terbesar)", summary)
        # urut nilai terbesar: 12jt .. 3jt masuk top-10; 2jt dan 1jt tinggal overflow
        self.assertIn("SAL-INV-SUM-11", summary)
        self.assertIn("SAL-INV-SUM-02", summary)
        self.assertNotIn("SAL-INV-SUM-01", summary)
        self.assertNotIn("SAL-INV-SUM-00", summary)
        self.assertIn("dan 2 lagi", summary)
        self.assertIn('beranda "Sales" di Desk', summary)
        self.assertNotIn('aplikasi "Insight Proaktif"', summary)
        # tautan dihapus: tidak ada URL / query produsen lama
        self.assertNotIn("Lihat semua temuan", summary)
        self.assertNotIn("http", summary)
        self.assertNotIn("insights=1", summary)
        # jalur Telegram: ringkasan tetap di bawah 4096 karakter
        self.assertLess(len(summary), 4096)

    def test_summary_timing_not_dash_for_new_rule_key(self):
        from aios_v1.lib.sales_proactive import _format_finding_timing

        finding = {
            "rule_key": "transaction_anomaly",
            "severity": "duplicate_exact",
            "pair_older": "SAL-INV-LAMA",
        }
        timing = _format_finding_timing(finding)
        self.assertNotEqual(timing, "-")
        self.assertIn("SAL-INV-LAMA", timing)
        for kind, needle in (
            ({"severity": "value_anomaly"}, "tidak biasa"),
            ({"severity": "date_anomaly", "anomaly_kind": "future_posting"}, "masa depan"),
            ({"severity": "customer_anomaly", "anomaly_kind": "new_customer"}, "customer"),
            ({"severity": "customer_anomaly", "anomaly_kind": "disabled_customer"}, "customer"),
        ):
            item = {"rule_key": "transaction_anomaly", **kind}
            self.assertNotEqual(_format_finding_timing(item), "-")

    def test_summary_still_uses_default_dash_for_unknown_rule(self):
        from aios_v1.lib.sales_proactive import _format_finding_timing

        self.assertEqual(_format_finding_timing({"rule_key": "tidak_ada"}), "-")

    def test_summary_without_overflow_has_no_link_or_direction(self):
        """Pengganti setara tes URL lama: ringkasan tanpa overflow tidak memuat
        tautan maupun baris arahan; get_insights_summary_url sudah tidak ada."""
        from aios_v1.lib.sales_proactive import build_proactive_summary

        findings = [
            {
                "rule_key": "transaction_anomaly",
                "reference_doctype": "Sales Invoice",
                "name": "SAL-INV-ONE",
                "customer_name": "PT Satu",
                "base_grand_total": 5_000_000.0,
                "severity": "value_anomaly",
                "is_demo": False,
            }
        ]
        summary = build_proactive_summary(findings, insight_date="2026-11-22")
        self.assertNotIn("http", summary)
        # judul memang menyebut "Insight Proaktif"; yang ditolak adalah baris arahan
        self.assertNotIn("buka aplikasi", summary)
        self.assertNotIn("buka beranda", summary)
        self.assertNotIn("lagi — buka", summary)
        with self.assertRaises(ImportError):
            from aios_v1.lib.sales_proactive import get_insights_summary_url  # noqa: F401


class TestDetectorSettingsBackfill(IntegrationTestCase):
    """Site yang sudah menyimpan 7 baris jadwal tetap harus menampilkan kartu
    detektor ke-8 (backfill default untuk key yang belum ada)."""

    def test_saved_legacy_schedule_gets_new_detector_backfilled(self):
        from aios_v1.lib.sales_proactive import get_detector_settings

        legacy_keys = [
            "quotation_followup", "so_fulfillment", "delivered_unbilled",
            "churn_reactivation", "purchase_pattern_reorder",
            "pricing_discount_anomaly", "intelligent_drafting",
        ]
        doc = frappe.get_single("AIOS Proactive Detector Setting")
        doc.set(
            "detectors",
            [
                {"detector_key": key, "label": key, "enabled": 1, "frequency": "daily", "run_hour": 6, "day_of_week": ""}
                for key in legacy_keys
            ],
        )
        doc.save(ignore_permissions=True)
        try:
            rows = get_detector_settings()
            keys = [str(r.get("detector_key")) for r in rows]
            self.assertEqual(len(keys), 8)
            self.assertIn("transaction_anomaly", keys)
            added = next(r for r in rows if r.get("detector_key") == "transaction_anomaly")
            self.assertEqual(int(added.get("enabled") or 0), 1)
            self.assertEqual(int(added.get("run_hour") or 0), 6)
        finally:
            doc.set("detectors", [
                {"detector_key": key, "label": key, "enabled": 1, "frequency": "daily", "run_hour": 6, "day_of_week": ""}
                for key in legacy_keys
            ])
            doc.save(ignore_permissions=True)


class TestTahap3ScenarioSeed(IntegrationTestCase):
    """Seed DEMO Tahap 3: 5 skenario Tugas 7 + cleanup bersih (commit di-patch no-op)."""

    def test_seed_creates_demo_scenarios_and_cleanup_clears_them(self):
        from aios_v1.setup_poc.seed_sales_proactive_demo import (
            cleanup_tahap3_scenarios,
            seed_tahap3_scenarios,
        )

        with patch.object(frappe.db, "commit"):
            result = seed_tahap3_scenarios()
            try:
                self.assertEqual(result["status"], "success")
                created = result["created"]
                # (a) 2 SI duplikat identik + (b) 3 SI kecil + 1 SI besar
                # + (c) SI future + SO jauh + (d) SI customer baru + (e) SI customer disabled
                self.assertGreaterEqual(len(created["duplicate_invoices"]), 2)
                self.assertGreaterEqual(len(created["value_invoices"]), 4)
                self.assertTrue(created["future_invoice"])
                self.assertTrue(created["far_future_so"])
                self.assertTrue(created["new_customer_invoice"])
                self.assertTrue(created["disabled_customer_invoice"])

                # evaluators see the seeded rows: scan_transaction_anomaly runs clean
                from aios_v1.lib.sales_proactive import scan_transaction_anomaly

                findings = scan_transaction_anomaly()
                severities = {f["severity"] for f in findings}
                self.assertIn("duplicate_exact", severities)
                self.assertIn("value_anomaly", severities)
                self.assertIn("date_anomaly", severities)
                self.assertIn("customer_anomaly", severities)
            finally:
                cleanup = cleanup_tahap3_scenarios()

        self.assertEqual(cleanup["status"], "success")
        self.assertEqual(frappe.db.count("Customer", {"name": ["like", "DEMO - %Tahap 3%"]}), 0)
        for dt, field in (("Sales Invoice", "customer"), ("Sales Order", "customer")):
            leftover = frappe.get_all(dt, filters={field: ["like", "DEMO - %Tahap 3%"]}, pluck="name")
            self.assertEqual(leftover, [], f"sisa {dt}: {leftover}")
