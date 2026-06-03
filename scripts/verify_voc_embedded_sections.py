from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "bt_color_gel_template_v8_aligned.html"


def section_html(html: str, section_id: str, next_id: str | None) -> str:
    start = html.index(f'id="{section_id}"')
    end = html.index(f'id="{next_id}"', start) if next_id else len(html)
    return html[start:end]


def main() -> int:
    html = HTML_PATH.read_text(encoding="utf-8")
    checks = []

    segment_ids = [f"s04-{idx}" for idx in range(1, 9)]
    for idx, section_id in enumerate(segment_ids):
        next_id = segment_ids[idx + 1] if idx + 1 < len(segment_ids) else "s05-1"
        chunk = section_html(html, section_id, next_id)
        checks.append((section_id, "胶体 VOC 摘要" in chunk and "问题点数" in chunk))

    dimension_next = {
        "s05-1": "s05-2",
        "s05-2": "s05-3",
        "s05-3": "s05-4",
        "s05-4": "s05-5",
        "s05-5": "s06",
    }
    for section_id, next_id in dimension_next.items():
        chunk = section_html(html, section_id, next_id)
        checks.append((section_id, "VOC 分布" in chunk and "差评率" in chunk))

    missing = [name for name, ok in checks if not ok]
    if missing:
        print("Missing VOC embedded sections:", ", ".join(missing))
        return 1

    if not re.search(r'VOC 与质量风险', html):
        print("Missing main VOC page")
        return 1

    print("VOC embedded section checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
