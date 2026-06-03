from __future__ import annotations

import argparse
import colorsys
import csv
import html
import re
import sqlite3
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

try:
    from PIL import Image
    from PIL import ImageDraw
except Exception:  # pragma: no cover - checked at runtime
    Image = None
    ImageDraw = None


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
OUT_DIR = ROOT / "outputs" / "bottle_craft_ai_review"
TABLE_NAME = "mid_color_gel_standardized_asin_monthly"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

UNKNOWN = "未知"
UNMAPPED = "未映射/待确认"


TITLE_COLOR_KEYWORDS: list[tuple[str, str]] = [
    ("milky white", "white"),
    ("snow white", "white"),
    ("white", "white"),
    ("black", "black"),
    ("pink", "pink"),
    ("nude", "nude"),
    ("red", "red"),
    ("blue", "blue"),
    ("green", "green"),
    ("yellow", "yellow"),
    ("orange", "orange"),
    ("purple", "purple"),
    ("violet", "purple"),
    ("lavender", "purple"),
    ("brown", "brown"),
    ("coffee", "brown"),
    ("grey", "gray"),
    ("gray", "gray"),
    ("silver", "silver"),
    ("gold", "gold"),
    ("pastel", "pastel"),
    ("neon", "neon"),
    ("jelly", "translucent"),
    ("sheer", "translucent"),
    ("transparent", "translucent"),
    ("clear", "translucent"),
]


STANDARD_COLOR_MAP: list[tuple[str, str]] = [
    ("Pink", "pink"),
    ("粉红", "pink"),
    ("Nude/Pink", "nude,pink"),
    ("裸粉", "nude,pink"),
    ("Nude", "nude"),
    ("裸色", "nude"),
    ("White", "white"),
    ("白色", "white"),
    ("Black", "black"),
    ("黑色", "black"),
    ("Blue", "blue"),
    ("蓝色", "blue"),
    ("Red", "red"),
    ("红色", "red"),
    ("Green", "green"),
    ("绿色", "green"),
    ("Yellow", "yellow"),
    ("黄色", "yellow"),
    ("Orange", "orange"),
    ("橙色", "orange"),
    ("Purple", "purple"),
    ("紫色", "purple"),
    ("Brown", "brown"),
    ("褐色", "brown"),
    ("Grey", "gray"),
    ("灰色", "gray"),
    ("Silver", "silver"),
    ("银色", "silver"),
    ("Gold", "gold"),
    ("金色", "gold"),
    ("Pastel", "pastel"),
    ("粉彩", "pastel"),
    ("Neon", "neon"),
    ("霓虹", "neon"),
    ("透色", "translucent"),
    ("混合", "mixed"),
]


HUE_BUCKETS = [
    (15, "red"),
    (38, "orange"),
    (62, "yellow"),
    (155, "green"),
    (205, "blue"),
    (278, "purple"),
    (330, "pink"),
    (360, "red"),
]


@dataclass
class ImageSignal:
    image_status: str
    bottle_color_class: str
    dominant_color: str
    dark_ratio: float
    light_neutral_ratio: float
    colored_ratio: float
    subject_pixel_count: int
    cached_src: str | None = None
    debug_src: str | None = None
    detected_bbox: tuple[int, int, int, int] | None = None
    dark_component_ratio: float = 0.0
    bottle_shape_score: float = 0.0
    bottle_shape_kind: str = ""


@dataclass
class BottleCandidate:
    bbox: tuple[int, int, int, int]
    score: float
    kind: str
    component_ratio: float


def previous_complete_month() -> str:
    today = date.today()
    if today.month == 1:
        return f"{today.year - 1}-12"
    return f"{today.year}-{today.month - 1:02d}"


def pick_report_month(conn: sqlite3.Connection, requested: str | None) -> str:
    if requested:
        return requested
    prev_month = previous_complete_month()
    row = conn.execute(
        f"""
        SELECT MAX(s_date)
        FROM {TABLE_NAME}
        WHERE s_date <= ?
        """,
        (prev_month,),
    ).fetchone()
    if row and row[0]:
        return str(row[0])
    row = conn.execute(f"SELECT MAX(s_date) FROM {TABLE_NAME}").fetchone()
    return str(row[0])


def money(value: Any) -> str:
    try:
        num = float(value or 0)
    except Exception:
        num = 0.0
    if abs(num) >= 1_000_000:
        return f"${num / 1_000_000:.2f}M"
    if abs(num) >= 1_000:
        return f"${num / 1_000:.1f}K"
    return f"${num:,.0f}"


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def clean_title(title: str | None) -> str:
    return re.sub(r"\s+", " ", (title or "").strip())


def color_groups_from_standard(value: str | None) -> list[str]:
    text = value or ""
    lower = text.lower()
    if not text or text == UNMAPPED:
        return []
    if "nude/pink" in lower or "裸粉" in text:
        return ["nude", "pink"]
    if "pink" in lower or "粉红" in text:
        return ["pink"]
    if "nude" in lower or "裸色" in text:
        return ["nude"]
    if "white" in lower or "白色" in text:
        return ["white"]
    if "black" in lower or "黑色" in text:
        return ["black"]
    if "blue" in lower or "蓝色" in text:
        return ["blue"]
    if "red" in lower or ("红色" in text and "粉红" not in text):
        return ["red"]
    if "green" in lower or "绿色" in text:
        return ["green"]
    if "yellow" in lower or "黄色" in text:
        return ["yellow"]
    if "orange" in lower or "橙色" in text:
        return ["orange"]
    if "purple" in lower or "紫色" in text:
        return ["purple"]
    if "brown" in lower or "褐色" in text:
        return ["brown"]
    if "grey" in lower or "gray" in lower or "灰色" in text:
        return ["gray"]
    if "silver" in lower or "银色" in text:
        return ["silver"]
    if "gold" in lower or "金色" in text:
        return ["gold"]
    if "pastel" in lower or "粉彩" in text:
        return ["pastel"]
    if "neon" in lower or "霓虹" in text:
        return ["neon"]
    if "透色" in text:
        return ["translucent"]
    if "混合" in text:
        return ["mixed"]
    return []


def title_color_groups(title: str | None) -> list[str]:
    text = f" {clean_title(title).lower()} "
    groups: list[str] = []
    for key, group in TITLE_COLOR_KEYWORDS:
        if re.search(rf"(?<![a-z]){re.escape(key)}(?![a-z])", text):
            groups.append(group)
    return sorted(set(groups))


def is_ambiguous_color(groups: list[str]) -> bool:
    if not groups:
        return True
    if "mixed" in groups:
        return True
    return len(set(groups)) > 2


def hue_to_group(hue: float) -> str:
    for threshold, name in HUE_BUCKETS:
        if hue <= threshold:
            return name
    return "red"


def largest_component(mask: list[list[bool]]) -> tuple[int, tuple[int, int, int, int] | None]:
    if not mask or not mask[0]:
        return 0, None
    height = len(mask)
    width = len(mask[0])
    seen = [[False] * width for _ in range(height)]
    best_count = 0
    best_bbox: tuple[int, int, int, int] | None = None
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            stack = [(x, y)]
            seen[y][x] = True
            count = 0
            min_x = max_x = x
            min_y = max_y = y
            while stack:
                cx, cy = stack.pop()
                count += 1
                min_x = min(min_x, cx)
                max_x = max(max_x, cx)
                min_y = min(min_y, cy)
                max_y = max(max_y, cy)
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < width and 0 <= ny < height and mask[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if count > best_count:
                best_count = count
                best_bbox = (min_x, min_y, max_x, max_y)
    return best_count, best_bbox


def looks_like_bottle_component(
    bbox: tuple[int, int, int, int] | None,
    component_ratio: float,
    width: int,
    height: int,
) -> bool:
    if not bbox:
        return False
    x1, y1, x2, y2 = bbox
    box_w = max(1, x2 - x1 + 1)
    box_h = max(1, y2 - y1 + 1)
    width_ratio = box_w / width
    height_ratio = box_h / height
    center_y = (y1 + y2) / 2 / height
    # A real bottle body usually forms a contiguous vertical block. Text/logo
    # and small black accessories are much thinner and fail these constraints.
    return (
        component_ratio >= 0.035
        or (
            component_ratio >= 0.018
            and width_ratio >= 0.07
            and height_ratio >= 0.18
            and center_y >= 0.40
        )
    )


def background_color(pixels: list[tuple[int, int, int]], width: int, height: int) -> tuple[float, float, float]:
    corner_pixels: list[tuple[int, int, int]] = []
    corner_size = max(4, min(width, height) // 14)
    for y0, y1 in ((0, corner_size), (height - corner_size, height)):
        for x0, x1 in ((0, corner_size), (width - corner_size, width)):
            for y in range(y0, y1):
                for x in range(x0, x1):
                    corner_pixels.append(pixels[y * width + x])
    if not corner_pixels:
        return 255.0, 255.0, 255.0
    return (
        sum(p[0] for p in corner_pixels) / len(corner_pixels),
        sum(p[1] for p in corner_pixels) / len(corner_pixels),
        sum(p[2] for p in corner_pixels) / len(corner_pixels),
    )


def foreground_mask_from_shape(
    pixels: list[tuple[int, int, int]],
    width: int,
    height: int,
    bg_threshold: float = 24.0,
    max_threshold: int = 238,
    saturation_threshold: float = 0.09,
    channel_diff_threshold: int = 16,
) -> list[list[bool]]:
    bg_r, bg_g, bg_b = background_color(pixels, width, height)
    mask = [[False] * width for _ in range(height)]
    for idx, (r, g, b) in enumerate(pixels):
        x = idx % width
        y = idx // width
        if x < width * 0.03 or x > width * 0.97 or y < height * 0.03 or y > height * 0.97:
            continue
        max_c = max(r, g, b)
        min_c = min(r, g, b)
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        bg_dist = ((r - bg_r) ** 2 + (g - bg_g) ** 2 + (b - bg_b) ** 2) ** 0.5
        # This mask is intentionally color-agnostic: keep dark, colored,
        # shadowed, or background-different pixels. Color classification happens
        # only after a bottle-shaped region is selected.
        if (
            max_c < max_threshold
            or s > saturation_threshold
            or bg_dist > bg_threshold
            or (max_c - min_c) > channel_diff_threshold
        ):
            mask[y][x] = True
    return mask


def dilate_mask(mask: list[list[bool]], radius: int = 1) -> list[list[bool]]:
    if not mask or not mask[0] or radius <= 0:
        return mask
    height = len(mask)
    width = len(mask[0])
    out = [[False] * width for _ in range(height)]
    for y in range(height):
        for x in range(width):
            if not mask[y][x]:
                continue
            for yy in range(max(0, y - radius), min(height, y + radius + 1)):
                for xx in range(max(0, x - radius), min(width, x + radius + 1)):
                    out[yy][xx] = True
    return out


def component_candidates(mask: list[list[bool]], min_pixels: int = 35) -> list[tuple[int, tuple[int, int, int, int]]]:
    if not mask or not mask[0]:
        return []
    height = len(mask)
    width = len(mask[0])
    seen = [[False] * width for _ in range(height)]
    comps: list[tuple[int, tuple[int, int, int, int]]] = []
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            stack = [(x, y)]
            seen[y][x] = True
            count = 0
            min_x = max_x = x
            min_y = max_y = y
            while stack:
                cx, cy = stack.pop()
                count += 1
                min_x = min(min_x, cx)
                max_x = max(max_x, cx)
                min_y = min(min_y, cy)
                max_y = max(max_y, cy)
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < width and 0 <= ny < height and mask[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if count >= min_pixels:
                comps.append((count, (min_x, min_y, max_x, max_y)))
    return comps


def band_width(mask: list[list[bool]], bbox: tuple[int, int, int, int], y_start: float, y_end: float) -> float:
    x1, y1, x2, y2 = bbox
    h = max(1, y2 - y1 + 1)
    ys = range(y1 + int(h * y_start), min(y2 + 1, y1 + int(h * y_end)))
    widths: list[int] = []
    for y in ys:
        xs = [x for x in range(x1, x2 + 1) if mask[y][x]]
        if xs:
            widths.append(max(xs) - min(xs) + 1)
    if not widths:
        return 0.0
    widths.sort()
    return float(widths[len(widths) // 2])


def bottle_shape_score(
    mask: list[list[bool]],
    bbox: tuple[int, int, int, int],
    component_count: int,
    width: int,
    height: int,
) -> float:
    x1, y1, x2, y2 = bbox
    box_w = max(1, x2 - x1 + 1)
    box_h = max(1, y2 - y1 + 1)
    width_ratio = box_w / width
    height_ratio = box_h / height
    area_ratio = (box_w * box_h) / (width * height)
    comp_ratio = component_count / (width * height)
    aspect = box_h / box_w
    center_y = (y1 + y2) / 2 / height

    if width_ratio > 0.88 and height_ratio > 0.80:
        return 0.0
    if box_h < height * 0.16 or box_w < width * 0.035:
        return 0.0
    if area_ratio > 0.65:
        return 0.0
    # Reject broad hand/nail-card regions. A bottle group can be wide, but it
    # still tends to sit in the lower product area and occupy a clear product
    # block; very broad squat regions are usually hands, nail tips, or packs.
    if width_ratio > 0.62 and aspect < 1.15:
        return 0.0
    # Tall nail swatches are also bottle-shaped at first glance. They are often
    # placed high in the composition; real bottles usually sit lower, or at
    # least near the vertical center.
    if aspect >= 1.35 and center_y < 0.48:
        return 0.0
    # Single nail/color swatches can look square-ish and tapered. Keep squat
    # candidates only when they are large enough to represent a bottle group.
    if aspect < 1.20 and (height_ratio < 0.50 or width_ratio < 0.45 or center_y < 0.56):
        return 0.0

    top_w = band_width(mask, bbox, 0.04, 0.25)
    mid_w = band_width(mask, bbox, 0.35, 0.62)
    low_w = band_width(mask, bbox, 0.68, 0.94)
    body_w = max(mid_w, low_w)
    if body_w <= 0:
        return 0.0

    vertical_score = 1.0 if 0.85 <= aspect <= 4.6 else 0.55 if 0.45 <= aspect <= 6.2 else 0.0
    size_score = min(1.0, height_ratio / 0.38) * min(1.0, max(width_ratio, 0.08) / 0.20)
    density = component_count / (box_w * box_h)
    density_score = 1.0 if 0.10 <= density <= 0.82 else 0.45

    taper_ratio = body_w / max(top_w, 1.0)
    if taper_ratio >= 1.18:
        bottle_profile_score = 1.0
    elif taper_ratio >= 0.92 and aspect >= 1.15:
        bottle_profile_score = 0.72
    elif aspect >= 2.1 and width_ratio <= 0.28:
        bottle_profile_score = 0.62
    else:
        bottle_profile_score = 0.25

    position_score = 1.0 if center_y >= 0.42 else 0.72
    comp_size_score = min(1.0, comp_ratio / 0.055)
    score = (
        0.30 * bottle_profile_score
        + 0.22 * vertical_score
        + 0.18 * size_score
        + 0.12 * density_score
        + 0.10 * comp_size_score
        + 0.08 * position_score
    )

    # Rows of bottles are valid bottle groups, but broad nail sheets/hand photos
    # often score as wide components. Keep them only when they occupy a lower
    # product strip rather than the full image.
    if aspect < 0.75 and not (height_ratio >= 0.20 and center_y >= 0.58):
        score *= 0.42
    return score


def find_bottle_candidate(pixels: list[tuple[int, int, int]], width: int, height: int) -> BottleCandidate | None:
    candidates: list[BottleCandidate] = []
    mask_configs = [
        ("shape-strong", 45.0, 210, 0.18, 28, 1, 45),
        ("shape-medium", 60.0, 225, 0.22, 36, 1, 45),
        ("shape-base", 24.0, 238, 0.09, 16, 1, 60),
    ]
    for kind, bg_thr, max_thr, sat_thr, diff_thr, radius, min_pixels in mask_configs:
        base_mask = foreground_mask_from_shape(
            pixels,
            width,
            height,
            bg_threshold=bg_thr,
            max_threshold=max_thr,
            saturation_threshold=sat_thr,
            channel_diff_threshold=diff_thr,
        )
        shape_mask = dilate_mask(base_mask, radius=radius)
        for count, bbox in component_candidates(shape_mask, min_pixels=min_pixels):
            score = bottle_shape_score(shape_mask, bbox, count, width, height)
            if score >= 0.48:
                candidates.append(BottleCandidate(bbox, score, kind, count / (width * height)))

    if not candidates:
        return None
    candidates.sort(key=lambda c: (c.score, c.component_ratio), reverse=True)
    return candidates[0]


def save_debug_image(
    path: Path,
    bbox: tuple[int, int, int, int] | None,
    out_path: Path,
) -> str | None:
    if Image is None or ImageDraw is None or bbox is None:
        return None
    try:
        with Image.open(path) as img:
            img = img.convert("RGB")
            original_w, original_h = img.size
            thumb = img.copy()
            thumb.thumbnail((180, 180))
            thumb_w, thumb_h = thumb.size
            scale_x = original_w / thumb_w
            scale_y = original_h / thumb_h
            draw = ImageDraw.Draw(img)
            x1, y1, x2, y2 = bbox
            scaled = (
                int(x1 * scale_x),
                int(y1 * scale_y),
                int((x2 + 1) * scale_x),
                int((y2 + 1) * scale_y),
            )
            for pad in range(5):
                draw.rectangle(
                    (scaled[0] - pad, scaled[1] - pad, scaled[2] + pad, scaled[3] + pad),
                    outline=(220, 42, 72),
                )
            out_path.parent.mkdir(parents=True, exist_ok=True)
            img.thumbnail((240, 240))
            img.save(out_path, quality=90)
        return out_path.as_posix()
    except Exception:
        return None


def related_color_groups(group: str) -> set[str]:
    related = {
        "pink": {"pink", "nude", "red", "pastel"},
        "nude": {"nude", "pink", "brown", "pastel"},
        "red": {"red", "pink", "orange"},
        "orange": {"orange", "red", "yellow", "brown"},
        "yellow": {"yellow", "gold", "orange", "neon"},
        "gold": {"gold", "yellow", "orange"},
        "green": {"green", "neon"},
        "blue": {"blue", "purple"},
        "purple": {"purple", "pink", "blue"},
        "brown": {"brown", "nude", "orange"},
        "silver": {"silver", "gray"},
        "gray": {"gray", "silver"},
        "black": {"black"},
        "white": {"white", "translucent"},
        "translucent": {"translucent", "white", "nude", "pink"},
        "pastel": {"pastel", "pink", "nude", "yellow", "purple", "blue", "green"},
        "neon": {"neon", "yellow", "green", "orange", "pink"},
    }
    return related.get(group, {group})


def groups_match(gel_groups: list[str], bottle_group: str) -> bool | None:
    if not gel_groups or bottle_group in {UNKNOWN, "neutral"}:
        return None
    if is_ambiguous_color(gel_groups):
        return None
    bottle_related = related_color_groups(bottle_group)
    for gel_group in gel_groups:
        if gel_group in bottle_related or bottle_group in related_color_groups(gel_group):
            return True
    return False


def download_image(url: str | None, asin: str, cache_dir: Path, sleep_s: float = 0.0) -> tuple[Path | None, str]:
    if not url:
        return None, "无图片URL"
    cache_dir.mkdir(parents=True, exist_ok=True)
    suffix = ".jpg"
    cached = cache_dir / f"{asin}{suffix}"
    if cached.exists() and cached.stat().st_size > 0:
        return cached, "已缓存"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            content = resp.read(2_000_000)
        cached.write_bytes(content)
        if sleep_s:
            time.sleep(sleep_s)
        return cached, "下载成功"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, f"下载失败: {type(exc).__name__}"


def analyze_image(path: Path | None, status: str, asin: str | None = None, debug_dir: Path | None = None) -> ImageSignal:
    if Image is None:
        return ImageSignal("PIL不可用", UNKNOWN, UNKNOWN, 0.0, 0.0, 0.0, 0)
    if path is None:
        return ImageSignal(status, UNKNOWN, UNKNOWN, 0.0, 0.0, 0.0, 0)
    try:
        with Image.open(path) as img:
            img = img.convert("RGB")
            img.thumbnail((180, 180))
            width, height = img.size
            pixels = list(img.getdata())
    except Exception as exc:
        return ImageSignal(f"图片解析失败: {type(exc).__name__}", UNKNOWN, UNKNOWN, 0.0, 0.0, 0.0, 0)

    bottle_candidate = find_bottle_candidate(pixels, width, height)
    if bottle_candidate is None:
        return ImageSignal(status, "无瓶身/仅甲片", "no_bottle", 0.0, 0.0, 0.0, 0, path.as_posix(), None, None, 0.0, 0.0, "no-bottle")

    bx1, by1, bx2, by2 = bottle_candidate.bbox
    bottle_pixels: list[tuple[int, int, int]] = []
    for y in range(by1, by2 + 1):
        for x in range(bx1, bx2 + 1):
            r, g, b = pixels[y * width + x]
            max_c = max(r, g, b)
            min_c = min(r, g, b)
            if r > 248 and g > 248 and b > 248 and (max_c - min_c) < 8:
                continue
            bottle_pixels.append((r, g, b))

    if len(bottle_pixels) < 40:
        return ImageSignal(status, "无瓶身/仅甲片", "no_bottle", 0.0, 0.0, 0.0, len(bottle_pixels), path.as_posix(), None, bottle_candidate.bbox, bottle_candidate.component_ratio, bottle_candidate.score, bottle_candidate.kind)

    dark = 0
    light_neutral = 0
    colored = 0
    hue_counter: Counter[str] = Counter()
    for r, g, b in bottle_pixels:
        max_c = max(r, g, b)
        min_c = min(r, g, b)
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if max_c < 90:
            dark += 1
        if min_c > 190 and (max_c - min_c) < 42:
            light_neutral += 1
        if s > 0.20 and v > 0.22:
            colored += 1
            hue_counter[hue_to_group(h * 360)] += 1

    total_bottle = len(bottle_pixels)
    dark_ratio = dark / total_bottle
    light_ratio = light_neutral / total_bottle
    colored_ratio = colored / total_bottle
    dominant = hue_counter.most_common(1)[0][0] if hue_counter else UNKNOWN
    debug_src = save_debug_image(path, bottle_candidate.bbox, debug_dir / f"{asin}.jpg") if debug_dir and asin else None

    if dark_ratio >= 0.24:
        color_class = "黑色"
        dominant = "black"
    elif light_ratio >= 0.43 and colored_ratio < 0.16:
        color_class = "白色"
        dominant = "white"
    elif colored_ratio >= 0.11:
        color_class = "彩色"
    else:
        color_class = "白色" if light_ratio >= dark_ratio and light_ratio >= colored_ratio else "彩色"
        if dominant == UNKNOWN and color_class == "白色":
            dominant = "white"

    return ImageSignal(
        status,
        color_class,
        dominant,
        dark_ratio,
        light_ratio,
        colored_ratio,
        total_bottle,
        path.as_posix(),
        debug_src,
        bottle_candidate.bbox,
        bottle_candidate.component_ratio,
        bottle_candidate.score,
        bottle_candidate.kind,
    )


def suggest_label(row: sqlite3.Row, image_signal: ImageSignal) -> tuple[str, str, str]:
    raw_one_color = (row["color_gel_one_color_one_impression"] or "").strip()
    current_craft = (row["s05_bottle_craft_standard"] or "").strip()
    if raw_one_color == "是" or current_craft == "一色一印":
        return "一色一印", "高", "现有字段已标记一色一印，不再二次识别瓶身颜色"

    bottle_class = image_signal.bottle_color_class
    if bottle_class == "黑色":
        return "黑色", "中", "普通瓶身中，主图识别为黑色瓶身"
    if bottle_class == "白色":
        return "白色", "中低", "普通瓶身中，主图识别为白色瓶身；白瓶和白底容易混淆，需复核"
    if bottle_class == "彩色":
        return "彩色", "中", "普通瓶身中，主图识别为非黑非白瓶身"
    if bottle_class == "无瓶身/仅甲片":
        return "无瓶身/仅甲片", "低", "主图未找到瓶型候选框，可能只有指甲/甲片或瓶身过小"
    return "待人工确认", "低", image_signal.image_status


def fetch_candidates(conn: sqlite3.Connection, month: str) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"""
        SELECT
            asin,
            brand,
            brand_raw,
            title,
            image_url,
            product_url,
            is_bt,
            amount,
            sales,
            asp,
            color_gel_color,
            color_gel_one_color_one_impression,
            s04_segment_name,
            s05_price_band_standard,
            s05_color_family_standard,
            s05_compliance_standard,
            s05_bottle_craft_standard,
            s05_color_count_standard
        FROM {TABLE_NAME}
        WHERE s_date = ?
          AND source_date = '彩胶'
          AND COALESCE(amount, 0) >= 50
        ORDER BY sales DESC
        """,
        (month,),
    ).fetchall()
    return list(rows)


def build_records(rows: list[sqlite3.Row], cache_dir: Path, enable_download: bool, limit_downloads: int | None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    download_attempts = 0
    debug_dir = cache_dir.parent / "image_debug_cache"
    for idx, row in enumerate(rows, start=1):
        image_path: Path | None = None
        raw_one_color = (row["color_gel_one_color_one_impression"] or "").strip()
        current_craft = (row["s05_bottle_craft_standard"] or "").strip()
        is_existing_one_color = raw_one_color == "是" or current_craft == "一色一印"
        image_status = "跳过: 已有一色一印标签" if is_existing_one_color else "未下载"
        if enable_download and not is_existing_one_color and (limit_downloads is None or download_attempts < limit_downloads):
            download_attempts += 1
            image_path, image_status = download_image(row["image_url"], row["asin"], cache_dir)
        image_signal = analyze_image(image_path, image_status, row["asin"], debug_dir)
        label, confidence, reason = suggest_label(row, image_signal)
        standard_groups = color_groups_from_standard(row["s05_color_family_standard"])
        title_groups = title_color_groups(row["title"])
        image_src = image_signal.cached_src
        debug_src = image_signal.debug_src
        if image_src:
            try:
                image_src = Path(image_src).relative_to(OUT_DIR).as_posix()
            except ValueError:
                image_src = Path(image_src).as_posix()
        else:
            image_src = row["image_url"]
        if debug_src:
            try:
                debug_src = Path(debug_src).relative_to(OUT_DIR).as_posix()
            except ValueError:
                debug_src = Path(debug_src).as_posix()
        records.append(
            {
                "rank": idx,
                "asin": row["asin"],
                "brand": row["brand"] or row["brand_raw"] or "",
                "title": clean_title(row["title"]),
                "image_url": row["image_url"] or "",
                "image_src": image_src or "",
                "debug_src": debug_src or "",
                "product_url": row["product_url"] or f"https://www.amazon.com/dp/{row['asin']}",
                "is_bt": int(row["is_bt"] or 0),
                "sales": float(row["sales"] or 0),
                "amount": float(row["amount"] or 0),
                "asp": float(row["asp"] or 0),
                "segment": row["s04_segment_name"] or "",
                "price_band": row["s05_price_band_standard"] or "",
                "color_family": row["s05_color_family_standard"] or "",
                "raw_color_family": row["color_gel_color"] or "",
                "color_count": row["s05_color_count_standard"] or "",
                "current_bottle_craft": row["s05_bottle_craft_standard"] or "",
                "raw_one_color": row["color_gel_one_color_one_impression"] or "",
                "standard_color_signal": ", ".join(standard_groups) or "-",
                "title_color_signal": ", ".join(title_groups) or "-",
                "image_status": image_signal.image_status,
                "bottle_color_class": image_signal.bottle_color_class,
                "dominant_color": image_signal.dominant_color,
                "dark_ratio": image_signal.dark_ratio,
                "light_neutral_ratio": image_signal.light_neutral_ratio,
                "colored_ratio": image_signal.colored_ratio,
                "subject_pixel_count": image_signal.subject_pixel_count,
                "detected_bbox": ",".join(map(str, image_signal.detected_bbox)) if image_signal.detected_bbox else "",
                "dark_component_ratio": image_signal.dark_component_ratio,
                "bottle_shape_area_ratio": image_signal.dark_component_ratio,
                "bottle_shape_score": image_signal.bottle_shape_score,
                "bottle_shape_kind": image_signal.bottle_shape_kind,
                "suggested_label": label,
                "confidence": confidence,
                "reason": reason,
            }
        )
    return records


def write_csv(records: list[dict[str, Any]], path: Path) -> None:
    if not records:
        path.write_text("", encoding="utf-8-sig")
        return
    fields = [
        "rank",
        "asin",
        "brand",
        "is_bt",
        "sales",
        "amount",
        "asp",
        "segment",
        "price_band",
        "color_family",
        "raw_color_family",
        "color_count",
        "current_bottle_craft",
        "raw_one_color",
        "standard_color_signal",
        "title_color_signal",
        "image_status",
        "bottle_color_class",
        "dominant_color",
        "dark_ratio",
        "light_neutral_ratio",
        "colored_ratio",
        "subject_pixel_count",
        "detected_bbox",
        "dark_component_ratio",
        "bottle_shape_area_ratio",
        "bottle_shape_score",
        "bottle_shape_kind",
        "suggested_label",
        "confidence",
        "reason",
        "image_url",
        "product_url",
        "title",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def render_summary_cards(records: list[dict[str, Any]]) -> str:
    total_sales = sum(r["sales"] for r in records)
    analyzed = sum(1 for r in records if r["image_status"] in {"已缓存", "下载成功"})
    low_conf = sum(1 for r in records if r["confidence"] == "低")
    dist = Counter(r["suggested_label"] for r in records)
    cards = [
        ("候选 ASIN", f"{len(records):,}", f"非一色一印且销量>=50；销售额 {money(total_sales)}"),
        ("图片已分析", f"{analyzed:,}", "下载/缓存成功后才参与图像颜色判断"),
        ("低置信度", f"{low_conf:,}", "图片不可用或颜色无法判断，需要人工复核"),
    ]
    for label, count in dist.most_common():
        cards.append((label, f"{count:,}", f"占候选 {pct(count / len(records)) if records else '0.0%'}"))
    return "\n".join(
        f"""
        <div class="kpi">
          <div class="kpi-label">{html.escape(name)}</div>
          <div class="kpi-value">{html.escape(value)}</div>
          <div class="kpi-note">{html.escape(note)}</div>
        </div>
        """
        for name, value, note in cards
    )


def render_table(records: list[dict[str, Any]]) -> str:
    rows = []
    for r in records:
        confidence_class = {
            "高": "high",
            "中": "mid",
            "中低": "lowmid",
            "低": "low",
        }.get(r["confidence"], "low")
        rows.append(
            f"""
            <tr data-label="{html.escape(r['suggested_label'])}">
              <td>{r['rank']}</td>
              <td><a href="{html.escape(r['product_url'])}" target="_blank" rel="noopener">{html.escape(r['asin'])}</a><div class="muted">{html.escape(r['brand'])}</div></td>
              <td><img class="product-img" src="{html.escape(r['debug_src'] or r['image_src'])}" loading="lazy" alt="{html.escape(r['asin'])}"><div class="muted">{'红框=锁定瓶身' if r['debug_src'] else '未定位红框'}</div></td>
              <td class="title-cell">{html.escape(r['title'])}</td>
              <td>{money(r['sales'])}<div class="muted">销量 {r['amount']:,.0f} / ASP ${r['asp']:.2f}</div></td>
              <td>{html.escape(r['segment'])}<div class="muted">{html.escape(r['price_band'])} / {html.escape(r['color_count'])}</div></td>
              <td>{html.escape(r['color_family'])}<div class="muted">原始: {html.escape(r['raw_color_family'])}</div></td>
              <td>{html.escape(r['current_bottle_craft'])}<div class="muted">原始一色一印: {html.escape(r['raw_one_color'] or '-')}</div></td>
              <td>{html.escape(r['bottle_color_class'])}<div class="muted">主色 {html.escape(r['dominant_color'])}</div></td>
              <td>{html.escape(r['standard_color_signal'])}<div class="muted">标题: {html.escape(r['title_color_signal'])}</div></td>
              <td><span class="pill {confidence_class}">{html.escape(r['suggested_label'])}</span><div class="muted">{html.escape(r['confidence'])} · {html.escape(r['reason'])}</div></td>
              <td class="metric-mini">
                dark {r['dark_ratio']:.1%}<br>
                light {r['light_neutral_ratio']:.1%}<br>
                color {r['colored_ratio']:.1%}<br>
                shape area {r['bottle_shape_area_ratio']:.1%}<br>
                shape {r['bottle_shape_score']:.2f}<br>
                kind {html.escape(r['bottle_shape_kind'] or '-')}<br>
                px {r['subject_pixel_count']:,}<br>
                bbox {html.escape(r['detected_bbox'] or '-')}<br>
                {html.escape(r['image_status'])}
              </td>
            </tr>
            """
        )
    return "\n".join(rows)


def render_html(records: list[dict[str, Any]], month: str, csv_name: str) -> str:
    label_buttons = ["全部"] + [label for label, _ in Counter(r["suggested_label"] for r in records).most_common()]
    buttons = "\n".join(
        f'<button class="filter-btn{" active" if i == 0 else ""}" data-filter="{html.escape(label)}">{html.escape(label)}</button>'
        for i, label in enumerate(label_buttons)
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>彩胶瓶身工艺 AI 预打标复核 · {html.escape(month)}</title>
  <style>
    :root {{
      --ink:#1b2330; --muted:#6a7480; --line:#ead2dc; --pink:#c74372;
      --rose:#fff4f8; --soft:#fff8fb; --green:#2f9b72; --yellow:#a66b00; --red:#a83434;
    }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family: Arial, "Microsoft YaHei", sans-serif; color:var(--ink); background:#fdebf3; }}
    .wrap {{ max-width: 1880px; margin:0 auto; padding:32px 36px 56px; }}
    .hero {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:28px 32px; }}
    .eyebrow {{ color:var(--pink); font-weight:800; letter-spacing:.08em; font-size:14px; }}
    h1 {{ margin:10px 0 10px; font-size:34px; }}
    p {{ color:#5e6873; line-height:1.75; font-size:16px; }}
    .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:14px; margin:20px 0; }}
    .kpi {{ border:1px solid var(--line); border-radius:10px; background:var(--soft); padding:16px 18px; min-height:116px; }}
    .kpi-label {{ color:#667386; font-weight:800; }}
    .kpi-value {{ font-size:30px; font-weight:900; margin:10px 0 6px; }}
    .kpi-note {{ color:#9199a3; font-size:13px; line-height:1.5; }}
    .toolbar {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:20px 0; }}
    .filter-btn, .download {{ border:1px solid var(--line); background:white; border-radius:999px; padding:9px 14px; font-weight:800; color:#74304b; cursor:pointer; text-decoration:none; }}
    .filter-btn.active {{ background:var(--pink); color:white; border-color:var(--pink); }}
    .download {{ margin-left:auto; color:var(--green); border-color:#76d2aa; }}
    .panel {{ background:#fff; border:1px solid var(--line); border-radius:12px; overflow:hidden; }}
    .table-wrap {{ max-height:72vh; overflow:auto; }}
    table {{ width:100%; border-collapse:separate; border-spacing:0; min-width:1700px; }}
    thead th {{ position:sticky; top:0; z-index:2; background:#fff3f7; border-bottom:3px solid var(--pink); color:#465a73; text-align:left; font-weight:900; padding:12px 14px; }}
    tbody td {{ border-bottom:1px solid var(--line); padding:12px 14px; vertical-align:top; }}
    tbody tr:hover {{ background:#fff8fb; }}
    a {{ color:#075bb5; font-weight:800; }}
    .product-img {{ width:86px; height:86px; object-fit:contain; background:#fff; border:1px solid var(--line); border-radius:8px; }}
    .title-cell {{ max-width:360px; min-width:280px; line-height:1.45; }}
    .muted {{ color:#8f98a3; font-size:12px; line-height:1.45; margin-top:4px; }}
    .pill {{ display:inline-block; padding:5px 9px; border-radius:999px; font-weight:900; white-space:nowrap; }}
    .pill.high {{ background:#e5f7ee; color:#19724f; }}
    .pill.mid {{ background:#fff4d8; color:#8a5a00; }}
    .pill.lowmid {{ background:#f3edf8; color:#76519b; }}
    .pill.low {{ background:#f7e6e6; color:#963434; }}
    .metric-mini {{ color:#6b7480; font-size:12px; line-height:1.55; white-space:nowrap; }}
    .rules {{ margin:22px 0; padding:18px 20px; border-radius:10px; background:#fff9e9; border:1px solid #efd89a; color:#634c14; }}
    .rules strong {{ color:#1b2330; }}
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <div class="eyebrow">BOTTLE CRAFT AI REVIEW · {html.escape(month)}</div>
      <h1>彩胶瓶身工艺 AI/规则预打标复核</h1>
      <p>本页只做预打标复核，不写回主看板。候选范围为 {html.escape(month)} 彩胶、月销量 >= 50 的 ASIN。现有“一色一印”直接保留；其余普通瓶身只用主图识别瓶身主色，归为黑色、白色或彩色。</p>
      <div class="rules">
        <strong>建议标签口径：</strong>
        一色一印=沿用现有一色一印标签；黑色=黑色瓶身，不管胶体颜色；白色=白色瓶身，不管胶体颜色；彩色=除黑色、白色瓶身外的普通瓶身。待人工确认仅表示图片未能识别，不作为正式分类。
      </div>
      <div class="kpis">{render_summary_cards(records)}</div>
      <div class="toolbar">
        {buttons}
        <a class="download" href="{html.escape(csv_name)}" download>下载复核 CSV</a>
      </div>
    </section>
    <section class="panel" style="margin-top:18px;">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>ASIN / 品牌</th>
              <th>图片/瓶身定位</th>
              <th>标题</th>
              <th>销售</th>
              <th>胶体/价格/支数</th>
              <th>胶体颜色</th>
              <th>当前瓶身字段</th>
              <th>图像瓶身颜色</th>
              <th>颜色信号</th>
              <th>建议标签</th>
              <th>图像指标</th>
            </tr>
          </thead>
          <tbody>
            {render_table(records)}
          </tbody>
        </table>
      </div>
    </section>
  </main>
  <script>
    const buttons = document.querySelectorAll('.filter-btn');
    const rows = document.querySelectorAll('tbody tr');
    buttons.forEach(btn => btn.addEventListener('click', () => {{
      buttons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const filter = btn.dataset.filter;
      rows.forEach(row => {{
        row.style.display = (filter === '全部' || row.dataset.label === filter) ? '' : 'none';
      }});
    }}));
  </script>
</body>
</html>
"""


def run_self_test() -> None:
    assert color_groups_from_standard("Pink粉红色") == ["pink"]
    assert color_groups_from_standard("Nude/Pink裸粉组合") == ["nude", "pink"]
    assert title_color_groups("Milky White Nude Pink Gel") == ["nude", "pink", "white"]
    assert groups_match(["red"], "red") is True
    assert groups_match(["red"], "blue") is False
    assert groups_match(["mixed"], "blue") is None

    fake = {
        "s05_color_family_standard": "Red红色",
        "title": "red gel polish",
        "color_gel_one_color_one_impression": "否",
    }
    row = fake_row(fake)
    label, _, _ = suggest_label(row, ImageSignal("ok", "彩色", "red", 0, 0, 0.5, 100))
    assert label == "彩色"
    label, _, _ = suggest_label(row, ImageSignal("ok", "彩色", "blue", 0, 0, 0.5, 100))
    assert label == "彩色"
    label, _, _ = suggest_label(row, ImageSignal("ok", "黑色", "black", 0.5, 0, 0, 100))
    assert label == "黑色"
    row = fake_row({**fake, "color_gel_one_color_one_impression": "是", "s05_bottle_craft_standard": "一色一印"})
    label, _, _ = suggest_label(row, ImageSignal("ok", "黑色", "black", 0.5, 0, 0, 100))
    assert label == "一色一印"


class fake_row(dict):
    def __getitem__(self, key: str) -> Any:
        return dict.get(self, key)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate bottle craft AI review HTML for color gel.")
    parser.add_argument("--month", help="Report month, e.g. 2026-04. Default: previous complete month.")
    parser.add_argument("--download-images", action="store_true", help="Download Amazon images and run image color heuristic.")
    parser.add_argument("--limit-downloads", type=int, default=None, help="Limit image downloads for quick review.")
    parser.add_argument("--self-test", action="store_true", help="Run helper self tests.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.self_test:
        run_self_test()
        print("self-test ok")
        return

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / "image_cache"
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    month = pick_report_month(conn, args.month)
    rows = fetch_candidates(conn, month)
    records = build_records(rows, cache_dir, args.download_images, args.limit_downloads)

    csv_path = OUT_DIR / f"bottle_craft_ai_review_{month.replace('-', '_')}.csv"
    html_path = OUT_DIR / f"bottle_craft_ai_review_{month.replace('-', '_')}.html"
    write_csv(records, csv_path)
    html_path.write_text(render_html(records, month, csv_path.name), encoding="utf-8")

    dist = Counter(r["suggested_label"] for r in records)
    analyzed = sum(1 for r in records if r["image_status"] in {"已缓存", "下载成功"})
    print(f"month={month}")
    print(f"candidate_rows={len(records)}")
    print(f"image_analyzed={analyzed}")
    print("label_distribution=" + ", ".join(f"{k}:{v}" for k, v in dist.most_common()))
    print(f"csv={csv_path}")
    print(f"html={html_path}")


if __name__ == "__main__":
    main()
