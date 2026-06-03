from __future__ import annotations

import argparse
import csv
import html
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "outputs" / "bottle_craft_ai_review"
CSV_PATH = REVIEW_DIR / "bottle_craft_ai_review_2026_04.csv"
IMAGE_CACHE = REVIEW_DIR / "image_cache"
SAMPLE_DIR = REVIEW_DIR / "bottle_reference_samples"


def parse_bbox(value: str) -> tuple[int, int, int, int] | None:
    if not value:
        return None
    parts = [p.strip() for p in value.split(",")]
    if len(parts) != 4:
        return None
    try:
        x1, y1, x2, y2 = [int(p) for p in parts]
    except ValueError:
        return None
    return x1, y1, x2, y2


def scale_bbox_to_original(img: Image.Image, bbox: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    original_w, original_h = img.size
    thumb = img.copy()
    thumb.thumbnail((180, 180))
    thumb_w, thumb_h = thumb.size
    scale_x = original_w / thumb_w
    scale_y = original_h / thumb_h
    x1, y1, x2, y2 = bbox
    return (
        int(x1 * scale_x),
        int(y1 * scale_y),
        int((x2 + 1) * scale_x),
        int((y2 + 1) * scale_y),
    )


def pad_bbox(bbox: tuple[int, int, int, int], img_size: tuple[int, int], pct: float = 0.18) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = bbox
    width, height = img_size
    pad_x = int((x2 - x1) * pct)
    pad_y = int((y2 - y1) * pct)
    return (
        max(0, x1 - pad_x),
        max(0, y1 - pad_y),
        min(width, x2 + pad_x),
        min(height, y2 + pad_y),
    )


def read_candidates(limit: int, asins: list[str] | None = None) -> list[dict[str, Any]]:
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    asin_order = {asin: idx for idx, asin in enumerate(asins or [])}
    candidates: list[dict[str, Any]] = []
    for row in rows:
        if asin_order and row["asin"] not in asin_order:
            continue
        bbox = parse_bbox(row.get("detected_bbox", ""))
        if not bbox:
            continue
        x1, y1, x2, y2 = bbox
        box_w = x2 - x1 + 1
        box_h = y2 - y1 + 1
        width_ratio = box_w / 180
        height_ratio = box_h / 180
        aspect = box_h / max(1, box_w)
        touches_whole_image = x1 <= 10 and y1 <= 10 and x2 >= 170 and y2 >= 170
        # Reference samples must be bottle-like localized regions. Reject
        # screenshots where the dark connected component is the whole image,
        # a large hand/background block, or a very wide nail/color-card area.
        if touches_whole_image:
            continue
        if width_ratio > 0.72 or height_ratio > 0.82:
            continue
        if aspect < 0.85:
            continue
        if row.get("suggested_label") not in {"黑色", "彩色", "白色"}:
            continue
        img_path = IMAGE_CACHE / f"{row['asin']}.jpg"
        if not img_path.exists():
            continue
        try:
            score = float(row.get("bottle_shape_score") or row.get("dark_component_ratio") or 0)
            sales = float(row.get("sales") or 0)
        except ValueError:
            score = 0
            sales = 0
        row["_bbox"] = bbox
        row["_score"] = score
        row["_sales"] = sales
        row["_img_path"] = img_path
        candidates.append(row)
    if asin_order:
        candidates.sort(key=lambda r: asin_order.get(r["asin"], 999))
    else:
        # Prioritize large, clear bottle blocks, then sales. This is a reference
        # sample set, not the final model training set.
        candidates.sort(key=lambda r: (r["_score"], r["_sales"]), reverse=True)
    return candidates[:limit]


def make_sample_assets(rows: list[dict[str, Any]]) -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    for idx, row in enumerate(rows, start=1):
        asin = row["asin"]
        img_path: Path = row["_img_path"]
        bbox_thumb = row["_bbox"]
        with Image.open(img_path) as img:
            img = img.convert("RGB")
            bbox_original = scale_bbox_to_original(img, bbox_thumb)
            crop_box = pad_bbox(bbox_original, img.size)
            crop = img.crop(crop_box)
            crop.thumbnail((260, 260))
            crop.save(SAMPLE_DIR / f"{idx:02d}_{asin}_bottle_crop.jpg", quality=92)

            marked = img.copy()
            draw = ImageDraw.Draw(marked)
            for pad in range(6):
                draw.rectangle(
                    (
                        bbox_original[0] - pad,
                        bbox_original[1] - pad,
                        bbox_original[2] + pad,
                        bbox_original[3] + pad,
                    ),
                    outline=(220, 42, 72),
                )
            marked.thumbnail((260, 260))
            marked.save(SAMPLE_DIR / f"{idx:02d}_{asin}_marked.jpg", quality=92)
        row["_crop"] = f"bottle_reference_samples/{idx:02d}_{asin}_bottle_crop.jpg"
        row["_marked"] = f"bottle_reference_samples/{idx:02d}_{asin}_marked.jpg"


def make_contact_sheet(rows: list[dict[str, Any]]) -> Path:
    card_w = 420
    card_h = 250
    cols = 2
    rows_count = (len(rows) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * card_w, rows_count * card_h), "white")
    draw = ImageDraw.Draw(sheet)
    for idx, row in enumerate(rows):
        col = idx % cols
        line = idx // cols
        x = col * card_w
        y = line * card_h
        draw.rectangle((x, y, x + card_w - 1, y + card_h - 1), outline=(234, 210, 220), width=2)
        draw.text((x + 14, y + 12), f"{idx + 1}. {row['asin']}  {row['suggested_label']}", fill=(35, 42, 54))
        draw.text((x + 14, y + 34), f"sales ${float(row.get('sales') or 0):,.0f}  shape {float(row.get('bottle_shape_score') or 0):.2f}", fill=(96, 104, 115))
        for image_name, ox in ((row["_marked"], 14), (row["_crop"], 218)):
            with Image.open(REVIEW_DIR / image_name) as im:
                im = im.convert("RGB")
                im.thumbnail((180, 180))
                px = x + ox
                py = y + 58
                sheet.paste(im, (px, py))
                draw.rectangle((px, py, px + im.width, py + im.height), outline=(234, 210, 220), width=1)
    path = REVIEW_DIR / "bottle_reference_samples_2026_04.jpg"
    sheet.save(path, quality=92)
    return path


def make_html(rows: list[dict[str, Any]], contact_sheet: Path) -> Path:
    cards = []
    for idx, row in enumerate(rows, start=1):
        cards.append(
            f"""
            <article class="card">
              <div class="rank">#{idx}</div>
              <h3><a href="{html.escape(row.get('product_url') or '')}" target="_blank" rel="noopener">{html.escape(row['asin'])}</a> · {html.escape(row['suggested_label'])}</h3>
              <div class="imgs">
                <figure><img src="{html.escape(row['_marked'])}" alt="{html.escape(row['asin'])} marked"><figcaption>原图定位</figcaption></figure>
                <figure><img src="{html.escape(row['_crop'])}" alt="{html.escape(row['asin'])} crop"><figcaption>瓶身裁剪</figcaption></figure>
              </div>
              <p>{html.escape(row.get('title') or '')}</p>
              <div class="meta">销售额 ${float(row.get('sales') or 0):,.0f} / 销量 {float(row.get('amount') or 0):,.0f} / shape {float(row.get('bottle_shape_score') or 0):.2f} / bbox {html.escape(row.get('detected_bbox') or '')}</div>
            </article>
            """
        )
    path = REVIEW_DIR / "bottle_reference_samples_2026_04.html"
    path.write_text(
        f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>瓶身识别参考样本 · 2026-04</title>
  <style>
    body {{ margin:0; font-family: Arial, "Microsoft YaHei", sans-serif; color:#1b2330; background:#fdebf3; }}
    main {{ max-width:1500px; margin:0 auto; padding:32px; }}
    h1 {{ font-size:34px; margin:0 0 10px; }}
    p {{ color:#626c77; line-height:1.7; }}
    .hero, .card {{ background:white; border:1px solid #ead2dc; border-radius:12px; padding:22px; }}
    .hero {{ margin-bottom:18px; }}
    .sheet {{ max-width:100%; border:1px solid #ead2dc; border-radius:10px; margin-top:12px; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(520px,1fr)); gap:16px; }}
    .rank {{ color:#c74372; font-weight:900; }}
    h3 {{ margin:6px 0 12px; }}
    a {{ color:#075bb5; }}
    .imgs {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
    figure {{ margin:0; }}
    img {{ width:100%; max-height:260px; object-fit:contain; background:#fff; border:1px solid #ead2dc; border-radius:8px; }}
    figcaption, .meta {{ color:#8b95a1; font-size:13px; margin-top:6px; }}
  </style>
</head>
<body>
  <main>
    <section class="hero">
      <h1>瓶身识别参考样本</h1>
      <p>这 10 个样本来自当前已缓存图片里“瓶身定位较清晰”的候选。左图是原图红框定位，右图是裁剪出的瓶身。请先确认这些红框是否确实框住瓶子；确认后再把这些样本作为后续瓶身特征正样本。</p>
      <img class="sheet" src="{html.escape(contact_sheet.name)}" alt="bottle reference sample sheet">
    </section>
    <section class="grid">
      {''.join(cards)}
    </section>
  </main>
</body>
</html>""",
        encoding="utf-8",
    )
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--asins", default="", help="Comma-separated ASINs for curated reference samples.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    asins = [x.strip() for x in args.asins.split(",") if x.strip()]
    rows = read_candidates(args.limit, asins or None)
    make_sample_assets(rows)
    contact_sheet = make_contact_sheet(rows)
    html_path = make_html(rows, contact_sheet)
    print(f"samples={len(rows)}")
    print(f"sheet={contact_sheet}")
    print(f"html={html_path}")
    for row in rows:
        print(row["asin"], row["suggested_label"], row["detected_bbox"], row["title"][:80])


if __name__ == "__main__":
    main()
