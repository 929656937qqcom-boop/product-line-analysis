import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_color_gel_standardized import UNMAPPED, color_count_bucket, gel_type, s04_segment


def config():
    return {
        "s05_cross_dimensions": {
            "color_gel": {
                "dimensions": [
                    {
                        "key": "color_count",
                        "exact_values": [
                            "20色",
                            "24色",
                            "25色",
                            "32色",
                            "36色",
                            "39色",
                            "55色",
                            "60色",
                            "100色",
                        ],
                        "range_buckets": [
                            {"min": 11, "max": 19, "label": "11-19色"},
                            {"min": 21, "max": 29, "label": "21-29色"},
                            {"min": 30, "max": 39, "label": "30-39色"},
                            {"min": 40, "max": 54, "label": "40-54色"},
                            {"min": 56, "max": 59, "label": "56-59色"},
                            {"min": 61, "max": 99, "label": "61-99色"},
                            {"min": 101, "max": None, "label": "101色以上"},
                        ],
                    }
                ]
            }
        }
    }


class ColorCountBucketTests(unittest.TestCase):
    def test_exact_one_color_keeps_single_bucket(self):
        self.assertEqual(color_count_bucket("1色", config()), "1色")

    def test_under_ten_values_are_enumerated(self):
        self.assertEqual(color_count_bucket("6色", config()), "6色")
        self.assertEqual(color_count_bucket("10色", config()), "10色")

    def test_previous_business_values_above_ten_are_enumerated(self):
        self.assertEqual(color_count_bucket("20色", config()), "20色")
        self.assertEqual(color_count_bucket("32色", config()), "32色")
        self.assertEqual(color_count_bucket("55色", config()), "55色")
        self.assertEqual(color_count_bucket("60色", config()), "60色")
        self.assertEqual(color_count_bucket("100色", config()), "100色")

    def test_non_business_values_above_ten_are_bucketed(self):
        self.assertEqual(color_count_bucket("12色", config()), "11-19色")
        self.assertEqual(color_count_bucket("22色", config()), "21-29色")
        self.assertEqual(color_count_bucket("45色", config()), "40-54色")
        self.assertEqual(color_count_bucket("92色", config()), "61-99色")
        self.assertEqual(color_count_bucket("108色", config()), "101色以上")

    def test_missing_or_pending_values_remain_unmapped(self):
        self.assertEqual(color_count_bucket("待定", config()), UNMAPPED)
        self.assertEqual(color_count_bucket(None, config()), UNMAPPED)


class GelSegmentFallbackTests(unittest.TestCase):
    def test_direct_subtype_solid_color_maps_without_old_category(self):
        row = {"color_gel_category_old": None, "color_gel_category_class": "纯色"}
        segment_config = {
            "s04_product_line_segments": {
                "color_gel": {
                    "segments": [
                        {"code": "s04-0", "name": "胶体市场总览", "match": {}},
                    ]
                }
            },
            "s05_cross_dimensions": {
                "color_gel": {
                    "dimensions": [
                        {
                            "key": "gel_type",
                            "raw_value_map": {"纯色": "纯色"},
                        }
                    ]
                }
            },
        }

        self.assertEqual(s04_segment(row, segment_config), ("s04-1", "纯色"))
        self.assertEqual(gel_type(row, segment_config), "纯色")

    def test_generic_special_gel_does_not_guess_detailed_segment(self):
        row = {"color_gel_category_old": None, "color_gel_category_class": "特色胶"}
        segment_config = {
            "s04_product_line_segments": {
                "color_gel": {
                    "segments": [
                        {"code": "s04-0", "name": "胶体市场总览", "match": {}},
                    ]
                }
            },
            "s05_cross_dimensions": {
                "color_gel": {
                    "dimensions": [
                        {
                            "key": "gel_type",
                            "raw_value_map": {"特色胶": "混合套组"},
                        }
                    ]
                }
            },
        }

        self.assertEqual(s04_segment(row, segment_config), ("s04-unmapped", UNMAPPED))
        self.assertEqual(gel_type(row, segment_config), "混合套组")


if __name__ == "__main__":
    unittest.main()
