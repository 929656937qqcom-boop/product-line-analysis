from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "bt_color_gel_template_v8_aligned.html"


def main() -> int:
    html = HTML_PATH.read_text(encoding="utf-8")
    required = [
        "正向卖点：用户为什么喜欢",
        "负向风险：阻碍复购的问题",
        "胶体承接：卖点与风险一起看",
        "positive_review_level_latest.csv",
        "positive_selling_point_latest.csv",
        "正向卖点 Top",
        "好评 ASIN Top",
        "好评评论",
        "正向卖点",
    ]
    missing = [item for item in required if item not in html]
    if missing:
        print("Missing positive VOC sections:", ", ".join(missing))
        return 1
    print("Positive VOC section checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
