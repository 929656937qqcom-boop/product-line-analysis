import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from generate_template_v8_aligned_report import fetch_inventory_turnover  # noqa: E402


class TemplateInventoryTurnoverTests(unittest.TestCase):
    def test_fetch_inventory_turnover_exposes_fba_stale_inventory_metrics(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(
            """
            CREATE TABLE mid_bt_inventory_turnover_monthly (
                report_month TEXT PRIMARY KEY,
                inventory_scope TEXT,
                profit_snapshot_etl TEXT,
                inventory_days INTEGER,
                inventory_snapshot_start TEXT,
                inventory_snapshot_end TEXT,
                net_sales_out_cost REAL,
                avg_inventory_cost REAL,
                cost_qty_coverage_pct REAL,
                monthly_turnover REAL,
                annual_inventory_turnover REAL,
                annual_turnover_days REAL,
                monthly_turnover_days REAL,
                avg_inventory_qty REAL,
                note TEXT,
                avg_fba_stale_90_plus_qty REAL,
                avg_fba_stale_180_plus_qty REAL,
                avg_fba_stale_270_plus_qty REAL,
                avg_fba_stale_365_plus_qty REAL,
                fba_stale_90_plus_rate_pct REAL,
                fba_stale_180_plus_rate_pct REAL,
                fba_stale_270_plus_rate_pct REAL,
                fba_stale_365_plus_rate_pct REAL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO mid_bt_inventory_turnover_monthly VALUES (
                '2026-04',
                'US_ALL_CHANNELS',
                '2026-05-22 17:10:01',
                30,
                '2026-04-01 23:28:23',
                '2026-04-30 23:28:55',
                896639.3,
                5852722.7,
                92.49,
                0.1532,
                1.8384,
                198.54,
                198.56,
                1683295.17,
                'test note',
                184236.17,
                58627.0,
                13946.83,
                134.53,
                25.57,
                8.14,
                1.94,
                0.02
            )
            """
        )

        result = fetch_inventory_turnover(conn, "2026-04")

        self.assertEqual(result["avg_fba_stale_90_plus_qty"], 184236.17)
        self.assertEqual(result["fba_stale_90_plus_rate_pct"], 25.57)
        self.assertEqual(result["avg_fba_stale_365_plus_qty"], 134.53)
        self.assertEqual(result["fba_stale_365_plus_rate_pct"], 0.02)


if __name__ == "__main__":
    unittest.main()
