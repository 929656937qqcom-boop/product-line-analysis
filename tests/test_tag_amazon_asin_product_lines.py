import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from tag_amazon_asin_product_lines import classify_row


def classify(title, category, path=None):
    row = {
        "子ASIN": "TESTASIN",
        "商品标题": title,
        "品牌": "",
        "类目名称": category,
        "类目路径": path or f"Nail Art & Polish > False Nails & Accessories > {category}",
    }
    return classify_row(row, {})


class ProductLineSemanticClassificationTests(unittest.TestCase):
    def test_acrylic_liquid_parent_path_does_not_force_false_nails(self):
        tag = classify(
            "Ezflow Q Monomer Acrylic Nail Liquid - Acrylic Liquid Monomer for Strong Nails Extensions",
            "Acrylic Powders & Liquids",
        )

        self.assertEqual(tag.first, "亚克力/D粉美甲")
        self.assertEqual(tag.second, "亚克力液")
        self.assertEqual(tag.detail, "不细分")

    def test_full_cover_soft_nails_in_acrylic_kit_category_are_false_nails(self):
        tag = classify(
            "72pcs Acrylic Nail Kits, Yellow French Tip Full Cover Soft Nails, 3D Water Ripple Design Artificial Nails",
            "Acrylic Nail Kits",
        )

        self.assertEqual(tag.first, "假指甲")
        self.assertIn(tag.second, {"甲片", "甲片延长套组"})
        self.assertEqual(tag.detail, "不细分")

    def test_base_top_category_wins_over_gel_polish_words(self):
        tag = classify(
            "No Wipe Gel Top Coat and Base Coat Set for Gel Nail Polish - 2Pcs 15ml",
            "Top Coat",
            "Nail Art & Polish > Base & Top Coats > Top Coat",
        )

        self.assertEqual(tag.first, "功能胶")
        self.assertEqual(tag.second, "功能胶套组")
        self.assertEqual(tag.detail, "不细分")

    def test_generic_tools_without_nail_semantics_are_review(self):
        tag = classify(
            "CARTMAN 39 Piece Tool Set General Household Hand Kit with Plastic Toolbox Storage Case Orange",
            "Tools & Accessories",
            "Tools & Accessories",
        )

        self.assertEqual(tag.first, "待复核")
        self.assertIn("非美甲", tag.review_note)


if __name__ == "__main__":
    unittest.main()
