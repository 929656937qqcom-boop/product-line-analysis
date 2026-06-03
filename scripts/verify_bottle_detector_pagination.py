from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "outputs" / "bottle_craft_ai_review" / "bottle_detector_review_2026_04.html"


def main() -> None:
    html = HTML_PATH.read_text(encoding="utf-8")
    required_markers = [
        'id="pager"',
        'id="pageSize"',
        'id="pageInfo"',
        "state.page",
        "state.pageSize",
        "renderPager",
        "rows.slice(start, end)",
    ]
    missing = [marker for marker in required_markers if marker not in html]
    if missing:
        raise SystemExit(f"Missing pagination markers: {missing}")

    forbidden = "$('tbody').innerHTML = rows.map(rowHtml).join('');"
    if forbidden in html:
        raise SystemExit("Page still renders all filtered rows into tbody at once")

    print("bottle detector pagination verified")


if __name__ == "__main__":
    main()
