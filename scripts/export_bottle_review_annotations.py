from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "bottle_craft_ai_review"
ERROR_LABELS = {"有瓶但漏检", "无瓶但误识别", "瓶身框错", "不确定"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export bottle detector review annotations.")
    parser.add_argument("--month", default="2026-04", help="Report month, e.g. 2026-04")
    parser.add_argument("--api-base", default=os.environ.get("BOTTLE_REVIEW_API_BASE", ""), help="Netlify site base URL")
    parser.add_argument("--input-json", default="", help="Read annotations from local JSON instead of API")
    return parser.parse_args()


def read_source(month: str) -> dict[str, dict[str, str]]:
    path = OUTPUT_DIR / f"bottle_craft_ai_review_{month.replace('-', '_')}.csv"
    if not path.exists():
        return {}
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            with path.open("r", encoding=enc, newline="") as f:
                return {row.get("asin", "").upper(): row for row in csv.DictReader(f) if row.get("asin")}
        except UnicodeDecodeError:
            continue
    return {}


def load_annotations(args: argparse.Namespace) -> dict:
    if args.input_json:
        with Path(args.input_json).open("r", encoding="utf-8") as f:
            return json.load(f)

    if not args.api_base:
        raise SystemExit("Missing --api-base or BOTTLE_REVIEW_API_BASE")

    url = args.api_base.rstrip("/") + "/api/bottle-review-annotations?" + urlencode({"month": args.month})
    with urlopen(url, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    raw = load_annotations(args)
    annotations = raw.get("annotations", raw if isinstance(raw, dict) else {})
    if not isinstance(annotations, dict):
        raise SystemExit("Invalid annotation payload")

    source = read_source(args.month)
    rows: list[dict[str, object]] = []
    for asin, ann in annotations.items():
        if not isinstance(ann, dict):
            continue
        src = source.get(str(asin).upper(), {})
        row = {
            "report_month": args.month,
            "asin": str(asin).upper(),
            "review_label": ann.get("review_label", ""),
            "corrected_bbox": ann.get("corrected_bbox", ""),
            "predicted_label": ann.get("predicted_label", src.get("suggested_label", "")),
            "predicted_bbox": ann.get("predicted_bbox", src.get("detected_bbox", "")),
            "reviewer": ann.get("reviewer", ""),
            "updated_at": ann.get("updated_at", ann.get("updated_at_local", "")),
            "revision": ann.get("revision", ""),
            "review_note": ann.get("review_note", ""),
            "brand": ann.get("brand", src.get("brand", "")),
            "sales": ann.get("sales", src.get("sales", "")),
            "segment": src.get("segment", ""),
            "price_band": src.get("price_band", ""),
            "color_family": src.get("color_family", ""),
            "color_count": src.get("color_count", ""),
            "current_bottle_craft": src.get("current_bottle_craft", ""),
            "raw_one_color": src.get("raw_one_color", ""),
            "image_url": ann.get("image_url", src.get("image_url", "")),
            "product_url": src.get("product_url", f"https://www.amazon.com/dp/{str(asin).upper()}"),
            "title": ann.get("title", src.get("title", "")),
        }
        rows.append(row)

    rows.sort(key=lambda r: (str(r.get("review_label") or ""), -float(r.get("sales") or 0)))
    error_rows = [r for r in rows if r.get("review_label") in ERROR_LABELS]

    token = args.month.replace("-", "_")
    json_path = OUTPUT_DIR / f"bottle_review_annotations_{token}.json"
    error_path = OUTPUT_DIR / f"bottle_review_error_list_{token}.csv"
    all_path = OUTPUT_DIR / f"bottle_review_annotations_flat_{token}.csv"
    summary_path = OUTPUT_DIR / f"bottle_review_summary_{token}.md"

    json_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = [
        "report_month",
        "asin",
        "review_label",
        "corrected_bbox",
        "predicted_label",
        "predicted_bbox",
        "reviewer",
        "updated_at",
        "revision",
        "review_note",
        "brand",
        "sales",
        "segment",
        "price_band",
        "color_family",
        "color_count",
        "current_bottle_craft",
        "raw_one_color",
        "image_url",
        "product_url",
        "title",
    ]
    write_csv(all_path, rows, fields)
    write_csv(error_path, error_rows, fields)

    counter = Counter(str(r.get("review_label") or "未标注") for r in rows)
    lines = [
        f"# 瓶身识别人工标注汇总 {args.month}",
        "",
        f"- 标注总数：{len(rows)}",
        f"- 误判/待确认数：{len(error_rows)}",
        "",
        "## 标注类型分布",
        "",
    ]
    for label, count in counter.most_common():
        lines.append(f"- {label}: {count}")
    lines.extend(
        [
            "",
            "## 输出文件",
            "",
            f"- 全量标注：{all_path.name}",
            f"- 误判清单：{error_path.name}",
            f"- 原始 JSON：{json_path.name}",
        ]
    )
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {json_path}")
    print(f"wrote {all_path}")
    print(f"wrote {error_path}")
    print(f"wrote {summary_path}")


if __name__ == "__main__":
    main()
