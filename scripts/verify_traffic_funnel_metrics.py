from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "bt_color_gel_template_v8_aligned.html"


def main() -> int:
    html = HTML_PATH.read_text(encoding="utf-8")
    required = [
        "Session",
        "全站 CVR",
        "非广告归因销售额",
        "自然 Session 暂无原生字段",
        "3,150,844",
        "8.41%",
        "$1.76M",
    ]
    missing = [item for item in required if item not in html]
    if missing:
        print("Missing traffic funnel metrics:", ", ".join(missing))
        return 1
    print("Traffic funnel metric checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
