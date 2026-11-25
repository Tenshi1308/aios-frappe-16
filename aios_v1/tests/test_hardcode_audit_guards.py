import re
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
SALES_PROACTIVE_PY = APP_ROOT / "lib" / "sales_proactive.py"
DESKTOP_MODULES_PY = APP_ROOT / "lib" / "desktop_modules.py"
DRAFT_MANAGER_PY = APP_ROOT / "lib" / "draft_manager.py"
DESKTOP_API_PY = APP_ROOT / "api" / "desktop.py"

EXPECTED_THRESHOLD_KEYS = (
    "HEARTBEAT_TIMEOUT_SECONDS",
    "QUOTATION_SOON_DAYS",
    "QUOTATION_EXPIRED_GRACE_DAYS",
    "SO_WARNING_DAYS",
    "SO_OVERDUE_MIN_DAYS",
    "DN_UNBILLED_MIN_AGE_DAYS",
    "CHURN_DAYS",
    "CHURN_DEDUP_DAYS",
    "PATTERN_MIN_PURCHASES",
    "PATTERN_WINDOW_DAYS",
    "PRICING_DISCOUNT_THRESHOLD",
    "DRAFTING_VALID_DAYS",
    "DRAFTING_LOOKBACK_DAYS",
    "CHURN_LOOKBACK_DAYS",
    "DUP_WINDOW_DAYS",
    "DUP_SAME_CREATOR_GAP_SECONDS",
    "VALUE_ANOMALY_MULTIPLIER",
    "VALUE_ANOMALY_MIN_HISTORY",
    "NEW_CUSTOMER_AGE_DAYS",
    "SITE_MEDIAN_MIN_INVOICES",
    "SO_FAR_FUTURE_DAYS",
    "TRANSACTION_DEDUP_DAYS",
    "ANOMALY_RECENT_DAYS",
    "SUMMARY_TOP_N",
)


class TestHardcodeAuditBackendGuards(unittest.TestCase):
    def test_sales_proactive_reads_all_thresholds_via_accessor_with_default_map(self) -> None:
        src = SALES_PROACTIVE_PY.read_text(encoding="utf-8")
        self.assertIn("_DEFAULT_THRESHOLDS", src)
        self.assertIn("def get_detector_threshold(", src)
        _, runtime_body = src.split("def _resolve_company(", 1)
        for key in EXPECTED_THRESHOLD_KEYS:
            self.assertIn(f'"{key}"', src, f"Missing {key} in _DEFAULT_THRESHOLDS")
            bare_usages = re.findall(rf'(?<!["\'])\b{key}\b(?!["\'])', runtime_body)
            self.assertEqual(
                bare_usages,
                [],
                f"Bare constant {key} still used in sales_proactive.py runtime logic: {bare_usages}",
            )

    def test_desktop_modules_has_no_manual_ui_status(self) -> None:
        src = DESKTOP_MODULES_PY.read_text(encoding="utf-8")
        self.assertNotIn("ui_status", src)

    def test_draft_manager_has_no_ppn_rate_constant(self) -> None:
        src = DRAFT_MANAGER_PY.read_text(encoding="utf-8")
        self.assertNotIn("_PPN_RATE", src)

    def test_desktop_api_default_page_size_is_20(self) -> None:
        src = DESKTOP_API_PY.read_text(encoding="utf-8")
        self.assertIn("DEFAULT_PAGE_SIZE = 20", src)
        self.assertNotIn("DEFAULT_PAGE_SIZE = 25", src)


if __name__ == "__main__":
    unittest.main()
