from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "bt_color_gel_template_v8_aligned.html"


def main() -> None:
    html = HTML_PATH.read_text(encoding="utf-8-sig")
    page_ids = re.findall(r'<div id="([^"]+)" class="page">', html)
    module_ids = re.findall(r'class="manual-conclusion" data-section="([^"]+)"', html)
    editable_ids = re.findall(r'class="manual-conclusion-editor"[^>]+data-manual-key="([^"]+)"', html)

    missing = sorted(set(page_ids) - set(module_ids))
    duplicated = sorted({item for item in module_ids if module_ids.count(item) > 1})
    if missing:
        raise AssertionError(f"missing manual conclusion modules: {missing}")
    if duplicated:
        raise AssertionError(f"duplicated manual conclusion modules: {duplicated}")
    if len(module_ids) != len(page_ids):
        raise AssertionError(f"page/module count mismatch: {len(page_ids)} pages vs {len(module_ids)} modules")
    if len(editable_ids) != len(page_ids):
        raise AssertionError(f"editable count mismatch: {len(page_ids)} pages vs {len(editable_ids)} editors")
    if "localStorage.setItem(key, editor.innerHTML)" not in html:
        raise AssertionError("manual conclusion localStorage save hook missing")
    if "人工结论汇报" not in html:
        raise AssertionError("manual conclusion title missing")

    print(f"Manual conclusion modules verified: {len(page_ids)} pages")


if __name__ == "__main__":
    main()
