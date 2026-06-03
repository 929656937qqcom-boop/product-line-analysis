from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "bt_color_gel_template_v8_aligned.html"


def main() -> None:
    text = HTML_PATH.read_text(encoding="utf-8")
    required = [
        "★ 横切组合 × BT 优劣分析",
        "汇总（不拆价格段）",
        "市场总额",
        "BT总额",
        "BT市占",
        "BT利润额",
        "BT利润率",
        "总计",
    ]
    missing = [item for item in required if item not in text]
    if missing:
        raise SystemExit("missing segment count summary markers: " + ", ".join(missing))
    removed = "★ 胶体 × 颜色支数汇总（不拆价格段）"
    if removed in text:
        raise SystemExit("old standalone segment count summary block still exists")
    print("segment count summary is merged into matrix")


if __name__ == "__main__":
    main()
