import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from apply_bt_inventory_turnover import (  # noqa: E402
    FBA_STALE_INVENTORY_BUCKETS,
    stale_inventory_select_sql,
)


class FbaStaleInventoryBucketTests(unittest.TestCase):
    def test_90_plus_excludes_61_to_90_and_includes_all_older_buckets(self):
        self.assertEqual(
            FBA_STALE_INVENTORY_BUCKETS["fba_stale_90_plus_qty"],
            (
                "fba_age_91_180_days",
                "fba_age_181_270_days",
                "fba_age_271_330_days",
                "fba_age_331_365_days",
                "fba_age_over_365_days",
            ),
        )

    def test_generated_selects_match_expected_bucket_rollups(self):
        selects = stale_inventory_select_sql("i")

        self.assertIn(
            "SUM(COALESCE(i.fba_age_91_180_days, 0) + COALESCE(i.fba_age_181_270_days, 0) + "
            "COALESCE(i.fba_age_271_330_days, 0) + COALESCE(i.fba_age_331_365_days, 0) + "
            "COALESCE(i.fba_age_over_365_days, 0)) AS fba_stale_90_plus_qty",
            selects,
        )
        self.assertIn(
            "SUM(COALESCE(i.fba_age_over_365_days, 0)) AS fba_stale_365_plus_qty",
            selects,
        )
        self.assertNotIn("fba_age_61_90_days", selects)


if __name__ == "__main__":
    unittest.main()
