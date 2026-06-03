import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from generate_template_v8_aligned_report import (  # noqa: E402
    ads_asin_rows,
    change_html,
    distribution_table,
    gel_overview_rows,
    user_behavior_flow_rows,
)


class TemplateIterationMicroUpdateTests(unittest.TestCase):
    def test_change_html_uses_metric_direction(self):
        self.assertIn("change-bad", change_html("\u9500\u552e\u989d", -12.3, "benefit"))
        self.assertIn("change-good", change_html("\u9500\u552e\u989d", 12.3, "benefit"))
        self.assertIn("change-bad", change_html("\u9000\u8d27\u7387", 4.2, "risk"))
        self.assertIn("change-good", change_html("\u9000\u8d27\u7387", -4.2, "risk"))

    def test_distribution_table_exposes_new_business_columns(self):
        html = distribution_table(
            "\u4ef7\u683c\u6bb5",
            [
                {
                    "bucket": "5-9.99",
                    "total_sales": 1000,
                    "share_pct": 20,
                    "sales_yoy": 5,
                    "sales_mom": -2,
                    "bt_sales": 300,
                    "bt_amount": 30,
                    "bt_share_pct": 30,
                    "bt_profit_rate_pct": 18,
                    "conclusion_tags": ["\u5927\u76d8\u4e3b\u6218\u573a", "BT\u4f18\u52bf\u6bb5"],
                    "bt_sku": {"asin": "B000000001", "sales": 300},
                    "competitor": {"asin": "B000000002", "brand": "Gaoy", "sales": 200},
                }
            ],
            "\u4ef7\u683c\u6bb5",
            None,
        )

        for expected in [
            "MoM",
            "BT \u9500\u552e\u989d",
            "BT \u9500\u91cf",
            "BT \u5229\u6da6\u7387",
            "\u7ed3\u8bba\u6807\u7b7e",
            "\u5927\u76d8\u4e3b\u6218\u573a",
            "BT\u4f18\u52bf\u6bb5",
        ]:
            self.assertIn(expected, html)

    def test_gel_overview_rows_exposes_bt_and_mom_metrics(self):
        html = gel_overview_rows(
            [
                {
                    "code": "4.2",
                    "dimension_value": "\u732b\u773c",
                    "total_sales": 1200,
                    "total_amount": 100,
                    "market_share_pct": 15,
                    "sales_yoy": 4,
                    "sales_mom": -3,
                    "bt_sales": 400,
                    "bt_amount": 35,
                    "bt_share_pct": 33.3,
                    "bt_share_mom_pp": -1.2,
                    "bt_profit_rate_pct": 16.5,
                    "top_brands": [{"brand": "Gaoy", "segment_share_pct": 20}],
                }
            ]
        )

        for expected in ["$400.00", "35", "-3.00%", "-1.20pp", "16.50%"]:
            self.assertIn(expected, html)

    def test_user_behavior_flow_rows_includes_buyer_type(self):
        html = user_behavior_flow_rows(
            [
                {
                    "prev_firstType": "\u5f69\u80f6",
                    "curr_firstType": "\u5f69\u80f6",
                    "buyer_type": "\u8001\u5ba2\u590d\u8d2d",
                    "buyers": 10,
                    "buyer_share_pct": 2.5,
                }
            ]
        )

        self.assertIn("\u8001\u5ba2\u590d\u8d2d", html)

    def test_ads_asin_rows_include_product_line(self):
        html = ads_asin_rows(
            [
                {
                    "asin": "B000000001",
                    "product_line": "\u5f69\u80f6 / \u7eaf\u8272",
                    "title": "sample title",
                    "ad_spend": 100,
                    "ad_sales": 500,
                    "acos_pct": 20,
                    "clicks": 123,
                    "ctr_pct": 1.2,
                    "cpc": 0.81,
                }
            ]
        )

        self.assertIn("\u5f69\u80f6 / \u7eaf\u8272", html)
        self.assertIn("B000000001", html)


if __name__ == "__main__":
    unittest.main()
