import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.modules.setdefault("pymysql", types.ModuleType("pymysql"))

import analyze_order_repurchase as repurchase  # noqa: E402


class OrderRepurchaseRetentionTests(unittest.TestCase):
    def test_month_diff_counts_calendar_month_offsets(self):
        self.assertEqual(repurchase.month_diff("2026-01", "2026-01"), 0)
        self.assertEqual(repurchase.month_diff("2026-01", "2026-04"), 3)
        self.assertEqual(repurchase.month_diff("2025-12", "2026-02"), 2)

    def test_build_retention_cohort_from_pay_month_activity(self):
        rows = repurchase.build_retention_cohort(
            [
                {"cohort_month": "2026-01", "pay_month": "2026-01", "paid_buyers": 1000},
                {"cohort_month": "2026-01", "pay_month": "2026-02", "paid_buyers": 220},
                {"cohort_month": "2026-01", "pay_month": "2026-03", "paid_buyers": 160},
                {"cohort_month": "2026-01", "pay_month": "2026-12", "paid_buyers": 999},
            ],
            "2026-04",
            max_offset=4,
        )

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["cohort_month"], "2026-01")
        self.assertEqual(row["cohort_buyers"], 1000)
        self.assertEqual(row["m0_retention_pct"], 100.0)
        self.assertEqual(row["m1_paid_buyers"], 220)
        self.assertEqual(row["m1_retention_pct"], 22.0)
        self.assertEqual(row["m2_retention_pct"], 16.0)
        self.assertEqual(row["m3_paid_buyers"], 0)
        self.assertEqual(row["m4_paid_buyers"], "")

    def test_build_retention_cohort_keeps_twenty_four_month_offsets(self):
        rows = repurchase.build_retention_cohort(
            [
                {"cohort_month": "2024-01", "pay_month": "2024-01", "paid_buyers": 1000},
                {"cohort_month": "2024-01", "pay_month": "2026-01", "paid_buyers": 24},
            ],
            "2026-04",
        )

        self.assertEqual(rows[0]["m24_paid_buyers"], 24)
        self.assertEqual(rows[0]["m24_retention_pct"], 2.4)


if __name__ == "__main__":
    unittest.main()
