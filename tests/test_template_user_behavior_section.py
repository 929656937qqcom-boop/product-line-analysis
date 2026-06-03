import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.modules.setdefault("pymysql", types.ModuleType("pymysql"))

import generate_template_v8_aligned_report as report  # noqa: E402


class TemplateUserBehaviorSectionTests(unittest.TestCase):
    def test_nav_keeps_s03_ads_search_and_adds_s04_user_behavior(self):
        nav = report.nav_html()

        self.assertIn('data-target="s03"', nav)
        self.assertIn("广告&amp;搜索", nav)
        self.assertIn('data-target="s04-user"', nav)
        self.assertIn("用户行为", nav)

    def test_user_behavior_output_path_uses_file_extension(self):
        path = report.user_behavior_output_path(
            Path("outputs"),
            "order_repurchase_analysis",
            "2026-04",
            "json",
        )

        self.assertEqual(path, Path("outputs") / "order_repurchase_analysis_2026-04.json")

    def test_user_behavior_interval_foldouts_render_product_line_breakdown(self):
        html = report.user_behavior_interval_foldouts(
            [
                {
                    "product_line": "\u529f\u80fd\u80f6",
                    "buyers": 210498,
                    "historical_repeat_buyer_rate_pct": 41.81132,
                    "repurchase_interval_buckets": [
                        {"bucket": "0-30\u5929", "buyer_pairs": 22398, "share_pct": 21.67912}
                    ],
                }
            ]
        )

        self.assertIn("<details", html)
        self.assertIn("\u529f\u80fd\u80f6", html)
        self.assertIn("210,498", html)
        self.assertIn("41.81%", html)
        self.assertIn("0-30\u5929", html)
        self.assertIn("22,398", html)
        self.assertIn("interval-drill-table", html)

    def test_user_behavior_body_places_repurchase_interval_as_full_width_panel(self):
        data = {
            "repurchase": {
                "overview": {"email_coverage_pct": 99.1},
                "month_cohort": {"buyers": 100, "sales": 1000, "orders": 110},
                "monthly_trend": [],
                "repurchase_interval_buckets": [
                    {"bucket": "0-30\u5929", "buyer_pairs": 32, "share_pct": 25.5},
                ],
            },
            "product_line_summary": [
                {"product_line": "\u5f69\u80f6", "buyers": 80, "sales": 800}
            ],
            "product_line_interval_breakdown": [
                {
                    "product_line": "\u5f69\u80f6",
                    "buyers": 80,
                    "historical_repeat_buyer_rate_pct": 48.7,
                    "repurchase_pairs": 40,
                    "repurchase_interval_buckets": [
                        {"bucket": "0-30\u5929", "buyer_pairs": 12, "share_pct": 30.0}
                    ],
                }
            ],
            "flow": {"overview": {}},
            "frm_segments": [],
            "retention_cohort": [],
            "notes": [],
        }

        html = report.user_behavior_page_body(data, "2026-04")

        self.assertIn('class="sub-card repurchase-interval-panel"', html)
        self.assertLess(html.index("product-line-panel"), html.index("repurchase-interval-panel"))
        self.assertIn('class="interval-breakdown-fold"', html)
        self.assertLess(html.index("复购间隔分布"), html.index("按品类拆分"))
        self.assertIn("interval-drill-table", html)

    def test_user_behavior_product_line_rows_supports_second_detail_drilldown(self):
        html = report.user_behavior_product_line_rows(
            [
                {
                    "product_line": "\u5f69\u80f6",
                    "buyers": 212461,
                    "sales": 3476080.17,
                    "historical_repeat_buyer_rate_pct": 48.78071,
                    "same_month_multi_order_buyer_rate_pct": 8.45896,
                    "repeat_sales_share_pct": 47.7595,
                }
            ],
            {
                "\u5f69\u80f6": [
                    {
                        "second_type": "\u5f69\u80f6",
                        "detail_type": "\u7eaf\u8272",
                        "buyers": 1000,
                        "sales": 12345.6,
                        "historical_repeat_buyer_rate_pct": 40.2,
                        "same_month_multi_order_buyer_rate_pct": 7.3,
                        "repeat_sales_share_pct": 33.4,
                    }
                ]
            },
        )

        self.assertIn("<details", html)
        self.assertIn("\u5c55\u5f00\u4e8c\u7ea7/\u7ec6\u5206\u54c1\u7ebf", html)
        self.assertIn("\u4e8c\u7ea7\u54c1\u7ebf", html)
        self.assertIn("\u7ec6\u5206\u54c1\u7ebf", html)
        self.assertIn("\u7eaf\u8272", html)
        self.assertIn("$12.3K", html)

    def test_user_behavior_body_renders_long_term_history_when_buyer_level_files_are_missing(self):
        self.assertTrue(
            hasattr(report, "user_behavior_page_body"),
            "expected a dedicated user behavior page renderer",
        )

        data = {
            "repurchase": {
                "overview": {"email_coverage_pct": 99.1},
                "month_cohort": {
                    "buyers": 212461,
                    "orders": 234551,
                    "sales": 3476080.17,
                    "historical_repeat_buyers": 103640,
                    "same_month_multi_order_buyers": 17972,
                    "repeat_sales": 1660158.66,
                    "historical_repeat_buyer_rate_pct": 48.78071,
                    "same_month_multi_order_buyer_rate_pct": 8.45896,
                    "repeat_sales_share_pct": 47.759504349,
                    "orders_per_buyer": 1.103972,
                },
                "monthly_trend": [
                    {
                        "month": "2026-03",
                        "buyers": 231858,
                        "orders": 257224,
                        "sales": 3957562.28,
                        "historical_repeat_buyers": 113261,
                        "same_month_multi_order_buyers": 20445,
                        "repeat_sales": 1880383.45,
                        "avg_recency_days": 12.4,
                        "historical_repeat_buyer_rate_pct": 48.84929,
                        "same_month_multi_order_buyer_rate_pct": 8.81789,
                        "repeat_sales_share_pct": 47.513679304,
                    },
                    {
                        "month": "2026-04",
                        "buyers": 212461,
                        "orders": 234551,
                        "sales": 3476080.17,
                        "historical_repeat_buyers": 103640,
                        "same_month_multi_order_buyers": 17972,
                        "repeat_sales": 1660158.66,
                        "avg_recency_days": 10.2,
                        "historical_repeat_buyer_rate_pct": 48.78071,
                        "same_month_multi_order_buyer_rate_pct": 8.45896,
                        "repeat_sales_share_pct": 47.759504349,
                    },
                ],
                "repurchase_interval_buckets": [
                    {"bucket": "0-30天", "buyer_pairs": 32149, "share_pct": 25.56987},
                ],
                "top_repeat_products": [
                    {
                        "asin": "B08HYW1Q9N",
                        "msku": "CL219",
                        "repeat_buyers": 8174,
                        "repeat_orders": 8241,
                        "repeat_sales": 51786.5,
                    }
                ],
            },
            "product_line_summary": [
                {
                    "product_line": "彩胶",
                    "buyers": 212461,
                    "sales": 3476080.17,
                    "historical_repeat_buyer_rate_pct": 48.78071,
                    "repeat_sales_share_pct": 47.759504349,
                }
            ],
            "flow": {
                "overview": {"cross_line_buyer_rate_pct": 21.58804},
                "line_source_flows": [
                    {
                        "prev_firstType": "新客/首购",
                        "curr_firstType": "彩胶",
                        "buyers": 74959,
                        "buyer_share_pct": 13.32152,
                    }
                ],
            },
            "frm_segments": [
                {
                    "segment": "高频高额活跃",
                    "buyers": 1200,
                    "buyer_share_pct": 5.5,
                    "avg_orders": 3.2,
                    "avg_sales": 88.7,
                }
            ],
            "retention_cohort": [
                {
                    "cohort_month": "2026-01",
                    "cohort_buyers": 1000,
                    "m0_paid_buyers": 1000,
                    "m1_paid_buyers": 220,
                    "m1_retention_pct": 22.0,
                    "m2_paid_buyers": 160,
                    "m2_retention_pct": 16.0,
                    "m24_paid_buyers": 24,
                    "m24_retention_pct": 2.4,
                },
                {
                    "cohort_month": "2026-02",
                    "cohort_buyers": 900,
                    "m0_paid_buyers": 900,
                    "m1_paid_buyers": 180,
                    "m1_retention_pct": 20.0,
                }
            ],
            "notes": [],
        }

        html = report.user_behavior_page_body(data, "2026-04")

        self.assertIn("4.A 复购概览", html)
        self.assertIn("4.B RFM 长期观测", html)
        self.assertIn("4.C 月留存 cohort（留存=支付）", html)
        self.assertLess(html.index("Recency"), html.index("Frequency"))
        self.assertLess(html.index("Frequency"), html.index("Monetary"))
        self.assertNotIn("4.B FRM 长期观测", html)
        self.assertNotIn("<th class=\"num-head\">Repeat</th>", html)
        self.assertIn("48.78%", html)
        self.assertIn("2026-03", html)
        self.assertIn("2026-04", html)
        self.assertIn("1.10", html)
        self.assertIn("10.2", html)
        self.assertNotIn("暂无 FRM 分层明细", html)
        self.assertNotIn("月留存长期观测", html)
        self.assertIn("2026-01", html)
        self.assertIn("2026-02", html)
        self.assertIn("24个月后", html)
        self.assertNotIn("25个月后", html)
        self.assertIn("22.00%", html)
        self.assertIn("2.40%", html)
        self.assertNotIn("首购当月", html)
        self.assertNotIn("100.00%", html)

    def test_retention_heatmap_uses_visible_retention_range(self):
        rows = [
            {
                "cohort_month": "2024-01",
                "cohort_buyers": 1000,
                "m1_paid_buyers": 15,
                "m1_retention_pct": 1.5,
            },
            {
                "cohort_month": "2024-02",
                "cohort_buyers": 1000,
                "m1_paid_buyers": 70,
                "m1_retention_pct": 7.0,
            },
        ]

        html = report.user_behavior_retention_rows(rows, max_offset=1)

        self.assertIn("rgba(69,145,220,0.12)", html)
        self.assertIn("rgba(69,145,220,0.68)", html)

    def test_retention_curve_uses_weighted_average_and_marks_plateau(self):
        rows = [
            {
                "cohort_month": "2024-01",
                "cohort_buyers": 1000,
                "m1_paid_buyers": 100,
                "m1_retention_pct": 10.0,
                "m2_paid_buyers": 50,
                "m2_retention_pct": 5.0,
            },
            {
                "cohort_month": "2024-02",
                "cohort_buyers": 2000,
                "m1_paid_buyers": 100,
                "m1_retention_pct": 5.0,
                "m2_paid_buyers": 100,
                "m2_retention_pct": 5.0,
            },
        ]

        points = report.retention_curve_points(rows, max_offset=2)
        html = report.retention_curve_svg(rows, max_offset=2)

        self.assertEqual(points[0]["offset"], 1)
        self.assertAlmostEqual(points[0]["retention_pct"], 6.6666666667)
        self.assertEqual(points[0]["cohorts"], 2)
        self.assertIn("留存曲线", html)
        self.assertIn("加权平均", html)
        self.assertIn("M+2", html)


if __name__ == "__main__":
    unittest.main()
