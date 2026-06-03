from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo


DESKTOP = Path.home() / "Desktop"
SOURCE_FILE = DESKTOP / "亚马逊类目大盘分析报告.xlsx"
DIMENSION_FILE = DESKTOP / "产品维度表.xlsx"
OUTPUT_FILE = DESKTOP / "亚马逊ASIN品线打标结果_一级二级版.xlsx"
VALIDATION_FILE = Path("outputs") / "amazon_asin_tagging_validation.json"

SOURCE_SHEET = "数据源"
SOURCE_HEADER_ROW = 2

TAG_COLUMNS = ["一级品线", "二级品线", "品线细分", "打标置信度", "打标依据", "复核备注"]
NO_DETAIL = "不细分"
MAPPING_COLUMNS = [
    "子ASIN",
    "商品标题",
    "品牌",
    "类目名称",
    "类目路径",
    *TAG_COLUMNS,
]


@dataclass(frozen=True)
class Tag:
    first: str
    second: str
    detail: str
    confidence: float
    reason: str
    review_note: str = ""
    priority: int = 0

    def as_tuple(self) -> tuple[str, str, str]:
        return self.first, self.second, self.detail


def no_detail(tag: Tag) -> Tag:
    return Tag(tag.first, tag.second, NO_DETAIL, tag.confidence, tag.reason, tag.review_note, tag.priority)


def norm(value: Any) -> str:
    return "" if value is None else str(value).strip()


def lower_text(*parts: Any) -> str:
    return " ".join(norm(part).lower() for part in parts if norm(part))


def has_any(text: str, keywords: Iterable[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def regex_any(text: str, patterns: Iterable[str]) -> bool:
    return any(re.search(pattern, text, re.I) for pattern in patterns)


DOMAIN_SEMANTIC_KEYWORDS = [
    "nail",
    "manicure",
    "pedicure",
    "cuticle",
    "acrylic powder",
    "acrylic liquid",
    "monomer",
    "dip powder",
    "gel polish",
    "press on",
    "press-on",
    "false nail",
    "fake nail",
    "foot cream",
    "foot mask",
    "hand cream",
    "hand mask",
    "callus",
    "paraffin",
    "eyelash",
    "lash",
]


def has_domain_semantics(title: str, category: str = "") -> bool:
    text = lower_text(title, category)
    return has_any(text, DOMAIN_SEMANTIC_KEYWORDS)


def count_detail(text: str) -> str | None:
    patterns = [
        r"\b(\d{1,3})\s*(?:colors?|colour|pcs|pieces|piece|count|ct|bottles?|pack|set)\b",
        r"\b(\d{1,3})\s*-\s*(?:color|piece|pcs)",
        r"\bset\s+of\s+(\d{1,3})\b",
        r"\b(\d{1,3})\s*色\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            value = int(match.group(1))
            if 1 <= value <= 300:
                suffix = "色" if re.search(r"color|colour|色", match.group(0), re.I) else "件/支"
                return f"{value}{suffix}"
    return None


def nail_shape_detail(text: str) -> str | None:
    shape_map = [
        ("almond", "杏仁形"),
        ("coffin", "棺材形"),
        ("ballerina", "棺材形"),
        ("square", "方形"),
        ("oval", "椭圆形"),
        ("round", "圆形"),
        ("stiletto", "尖形"),
        ("duck", "鸭嘴形"),
        ("french", "法式"),
    ]
    for keyword, label in shape_map:
        if keyword in text:
            return label
    return None


def color_gel_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    if category.lower() in {
        "base coat",
        "top coat",
        "base & top coats",
        "combination base & top coats",
        "ridge filler",
        "nail glue",
        "nail art glue",
        "nail polish remover",
        "nail drill bits",
        "nail drills",
    }:
        return None
    if not (
        has_any(text, ["gel polish", "soak off", "soak-off", "uv gel", "led gel", "solid gel polish"])
        or (" gel " in f" {text} " and has_any(text, ["nail", "polish", "painting", "drawing", "cat eye"]))
        or category.lower() == "gel polish"
    ):
        return None

    detail = count_detail(text) or "未识别规格"
    if has_any(text, ["cat eye", "magnetic"]):
        second = "特色胶"
        detail = "猫眼" if detail == "未识别规格" else f"猫眼/{detail}"
    elif has_any(text, ["glitter", "sparkle", "shimmer", "chrome", "mirror", "holographic", "thermal", "glow"]):
        second = "特色胶"
        effect = "闪粉/特殊效果"
        if "thermal" in text:
            effect = "温变"
        elif "glow" in text:
            effect = "夜光"
        detail = effect if detail == "未识别规格" else f"{effect}/{detail}"
    elif has_any(text, ["jelly", "sheer", "translucent", "transparent", "milky"]):
        second = "透色"
    elif regex_any(text, [r"\bset\b", r"\bkit\b", r"\b\d{2,3}\s*colors?\b"]):
        second = "混合套组"
    else:
        second = "纯色"
    return Tag("彩胶", second, detail, 0.88, "标题关键词识别: gel polish/UV LED gel", priority=80)


def nail_polish_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    if category.lower() != "nail polish" and not has_any(
        text,
        ["nail polish", "nail lacquer", "water-based nail", "water based nail", "quick dry polish", "peel off nail"],
    ):
        return None
    if "gel polish" in text:
        return None
    detail = count_detail(text) or "未识别规格"
    if has_any(text, ["kids", "girl", "children", "child", "disney"]):
        second = "儿童指甲油"
    elif has_any(text, ["strengthen", "hardener", "growth", "repair", "ridge filler", "whitening"]):
        second = "功能性指甲油"
    elif has_any(text, ["set", "kit"]) or (detail != "未识别规格" and not detail.startswith("1")):
        second = "指甲油套组"
    else:
        second = "油性指甲油"
    return Tag("指甲油", second, detail, 0.86, "标题/类目关键词识别: nail polish/lacquer", priority=79)


def function_gel_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    if not (
        has_any(
            text,
            [
                "base coat",
                "top coat",
                "rubber base",
                "no wipe top",
                "ridge filling base",
                "matte top",
                "glossy top",
                "builder base",
            ],
        )
        or category.lower() in {"base coat", "top coat", "base & top coats", "combination base & top coats", "ridge filler"}
    ):
        return None
    if has_any(text, ["base and top", "base & top", "combination"]):
        second = "功能胶套组"
    elif "rubber base" in text:
        second = "橡胶底胶"
    elif "base coat" in text:
        second = "底胶"
    elif "ridge" in text:
        second = "特色封层"
    else:
        second = "封层"
    priority = 92 if category.lower() in {"base coat", "top coat", "base & top coats", "combination base & top coats", "ridge filler"} else 78
    confidence = 0.90 if priority == 92 else 0.85
    return Tag("功能胶", second, count_detail(text) or "单支/未识别规格", confidence, "标题/类目关键词识别: base/top coat", priority=priority)


def glue_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    if category.lower() not in {"nail glue", "nail art glue"} and not has_any(text, ["nail glue", "tip glue", "brush on glue", "solid nail glue", "uv nail glue"]):
        return None
    if has_any(text, ["uv", "gel glue"]):
        second = "UV胶水"
    elif has_any(text, ["solid", "jelly"]):
        second = "固态快干胶"
    elif has_any(text, ["brush", "tube", "soft tube"]):
        second = "软管免手扶胶水"
    else:
        second = "快干胶"
    priority = 91 if category.lower() in {"nail glue", "nail art glue"} else 77
    confidence = 0.90 if priority == 91 else 0.86
    return Tag("胶水", second, count_detail(text) or "单支/未识别规格", confidence, "标题/类目关键词识别: nail glue", priority=priority)


def starter_kit_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    if not (has_any(text, ["starter kit", "gel nail kit", "manicure kit"]) and has_any(text, ["gel polish", "uv lamp", "led lamp", "nail lamp"])):
        return None
    if has_any(text, ["lamp", "uv", "led"]):
        second = "灯套装"
    else:
        second = "基础套装"
    return Tag("彩胶初学者套装", second, count_detail(text) or "套装", 0.83, "标题关键词识别: starter/manicure kit with gel/lamp", priority=76)


def builder_gel_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    if not has_any(text, ["builder gel", "biab", "hard gel", "extension gel", "sculpting gel", "poly gel", "polygel"]):
        return None
    if has_any(text, ["polygel", "poly gel", "extension gel"]):
        second = "延长胶"
        first = "延长胶美甲"
    elif has_any(text, ["hard gel", "sculpting"]):
        second = "硬构建胶"
        first = "构建美甲"
    else:
        second = "构建胶"
        first = "构建美甲"
    return Tag(first, second, count_detail(text) or "未识别规格", 0.84, "标题关键词识别: builder/hard/poly gel", priority=75)


def false_or_press_on_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    match_text = lower_text(title, category)
    cat = category.lower()
    if cat in {
        "nail glue",
        "nail art glue",
        "base coat",
        "top coat",
        "base & top coats",
        "combination base & top coats",
        "nail forms",
        "acrylic nail tools",
    }:
        return None
    if cat == "press on nails" or has_any(match_text, ["press on nails", "press-on nails", "glue on nails", "glue-on nails", "wearing armor"]):
        if has_any(text, ["uv", "lamp-curable", "lamp curable"]):
            second = "UV穿戴甲"
        elif has_any(text, ["jelly", "adhesive tabs", "sticky tabs"]):
            second = "成品果冻贴"
        else:
            second = "穿戴甲款式"
        return Tag("穿戴甲", second, nail_shape_detail(text) or count_detail(text) or "款式未细分", 0.88, "标题/类目关键词识别: press-on/glue-on nails", priority=82)

    if cat in {"nail tips", "false nails & accessories"} or has_any(
        match_text,
        [
            "nail tips",
            "false nails",
            "fake nails",
            "full cover tips",
            "half cover tips",
            "acrylic tips",
            "gel tips",
            "full cover soft nails",
            "artificial nails",
        ],
    ):
        if has_any(text, ["pre-buffed", "pre buffed", "pre-shaped", "pre shaped"]):
            second = "预构建甲片"
        elif has_any(text, ["kit", "set", "glue", "lamp"]):
            second = "甲片延长套组"
        else:
            second = "甲片"
        return Tag("假指甲", second, nail_shape_detail(text) or count_detail(text) or "甲片规格未识别", 0.87, "标题/类目关键词识别: nail tips/false nails", priority=81)
    return None


def acrylic_dip_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    match_text = lower_text(title, category)
    cat = category.lower()
    if has_any(text, ["acrylic paint marker", "acrylic paint pen", "acrylic marker", "acrylic paint markers"]):
        return None
    if has_any(
        match_text,
        [
            "press on nails",
            "press-on nails",
            "fake nails",
            "false nails",
            "nail tips",
            "gel tips",
            "full cover tips",
            "half cover tips",
            "full cover soft nails",
            "artificial nails",
        ],
    ):
        return None
    strong_acrylic_category = cat in {"acrylic powders", "acrylic liquids", "acrylic powders & liquids"}
    acrylic_kit_match = cat == "acrylic nail kits" and has_any(
        text,
        ["acrylic powder", "acrylic liquid", "monomer", "acrylic nail kit", "acrylic kit"],
    )
    if strong_acrylic_category or acrylic_kit_match or has_any(
        text,
        ["acrylic powder", "acrylic liquid", "monomer", "acrylic nail kit"],
    ):
        if "kit" in text:
            second = "亚克力套组"
        elif "liquid" in text or "monomer" in text:
            second = "亚克力液"
        else:
            second = "亚克力粉"
        priority = 90 if strong_acrylic_category or acrylic_kit_match else 74
        confidence = 0.90 if priority == 90 else 0.86
        return Tag("亚克力/D粉美甲", second, count_detail(text) or "未识别规格", confidence, "标题/类目关键词识别: acrylic powder/liquid", priority=priority)
    if cat == "dip manicure" or has_any(text, ["dip powder", "dipping powder", "dip manicure"]):
        second = "D粉"
        detail = count_detail(text) or "未识别规格"
        priority = 90 if cat == "dip manicure" else 74
        confidence = 0.90 if priority == 90 else 0.86
        return Tag("D粉美甲", second, detail, confidence, "标题/类目关键词识别: dip powder", priority=priority)
    return None


def nail_art_creation_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    cat = category.lower()
    if cat in {"gel", "striping tape lines"} or has_any(text, ["drawing gel", "painting gel", "stamping gel", "spider gel", "liner gel", "striping tape"]):
        if has_any(text, ["stamping"]):
            second = "印章胶"
        elif has_any(text, ["striping tape", "liner", "line", "spider"]):
            second = "拉线胶"
        else:
            second = "款式胶"
        return Tag("款式创作", second, count_detail(text) or "未识别规格", 0.79, "标题/类目关键词识别: drawing/stamping/striping", priority=68)
    return None


def nail_tool_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    cat = category.lower()
    tool_categories = {
        "nail tools",
        "tools",
        "sets & kits",
        "nail files & buffers",
        "cuticle pushers",
        "cuticle nippers",
        "cuticle scissors",
        "cuticle tool sets",
        "cuticle tools",
        "nail drill bits",
        "nail drills",
        "nail forms",
        "nail cleaning brushes",
        "nail art tools",
        "acrylic nail tools",
        "nail clippers",
        "callus trimmers",
        "foot files",
        "foot pumices",
        "ingrown toenail tools",
        "foot baths & spas",
        "paraffin baths",
    }
    if cat not in tool_categories and not has_any(
        text,
        [
            "nail drill",
            "drill bit",
            "nail file",
            "buffer",
            "clipper",
            "cuticle pusher",
            "cuticle nipper",
            "cuticle scissors",
            "nail brush",
            "dotting tool",
            "manicure tool",
            "pedicure tool",
            "nail form",
            "nail art pen",
            "paint marker",
            "pumice",
            "callus trimmer",
            "foot file",
            "paraffin bath",
            "foot spa",
        ],
    ):
        return None

    if has_any(text, ["sterilizer", "cleaning box", "cleaning machine", "organizer", "container", "storage"]) and cat not in {"nail drills", "nail drill bits"}:
        first, second = "美甲工具", "清洁/收纳工具"
    elif has_any(text, ["nail drill", "electric nail file", "e-file"]) or cat in {"nail drills", "nail drill bits"}:
        first, second = "打磨机", "打磨头" if "bit" in text or cat == "nail drill bits" else "打磨机"
    elif has_any(text, ["brush", "dotting", "nail art pen", "paint marker"]) or cat in {"nail cleaning brushes", "nail art tools"}:
        first, second = "配件", "美甲笔"
    elif has_any(text, ["lamp", "uv light", "led light"]):
        first, second = "配件", "美甲灯"
    elif has_any(text, ["file", "buffer", "clipper", "pusher", "nipper", "scissor", "cuticle", "form", "tool", "manicure set", "pedicure set"]):
        first, second = "美甲工具", "基础工具"
    elif has_any(text, ["foot", "callus", "pumice", "paraffin"]):
        first, second = "足手护理", "足部工具"
    else:
        first, second = "美甲工具", "工具套组"
    priority = 88 if cat in tool_categories else 60
    confidence = 0.82 if priority == 88 else 0.74
    return Tag(first, second, "工具/配件", confidence, "标题/类目关键词识别: nail tool/accessory", priority=priority)


def decoration_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    cat = category.lower()
    decoration_categories = {
        "nail art accessories",
        "decoration kits",
        "pearls",
        "studs",
        "glitters",
        "rhinestones",
        "stickers & decals",
        "fimo",
        "wraps",
    }
    if cat not in decoration_categories and not has_any(
        text,
        ["rhinestone", "pearl", "stud", "glitter", "sticker", "decal", "fimo", "striping tape", "nail charm", "nail wrap", "foil"],
    ):
        return None
    if has_any(text, ["rhinestone", "gem", "crystal"]):
        second = "钻饰"
    elif has_any(text, ["pearl"]):
        second = "珍珠"
    elif has_any(text, ["stud", "spike", "chain", "charm"]):
        second = "金属饰品"
    elif has_any(text, ["glitter"]):
        second = "闪粉"
    elif has_any(text, ["sticker", "decal", "wrap", "foil"]):
        second = "贴纸/贴片"
    else:
        second = "装饰套组"
    return Tag("美甲装饰", second, count_detail(text) or "装饰规格未识别", 0.78, "标题/类目关键词识别: nail decoration", priority=62)


def foot_hand_care_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    cat = category.lower()
    care_categories = {
        "foot & hand care",
        "foot creams & lotions",
        "foot masks",
        "hand creams & lotions",
        "hand masks",
        "moisturizing gloves",
        "moisturizing socks",
        "salts & soaks",
        "scrubs",
        "foot baths & spas",
        "paraffin baths",
    }
    if cat not in care_categories and not has_any(
        text,
        ["foot cream", "hand cream", "foot mask", "hand mask", "moisturizing glove", "moisturizing sock", "salt soak", "scrub", "paraffin", "callus", "urea foot"],
    ):
        return None
    if has_any(text, ["mask"]):
        second = "手足膜"
    elif has_any(text, ["cream", "lotion", "balm", "urea"]):
        second = "手足霜/乳"
    elif has_any(text, ["glove", "sock"]):
        second = "保湿手套/袜"
    elif has_any(text, ["salt", "soak", "scrub"]):
        second = "泡脚盐/磨砂"
    elif has_any(text, ["paraffin", "spa", "bath"]):
        second = "护理设备"
    else:
        second = "手足护理"
    return Tag("足手护理", second, count_detail(text) or "护理规格未识别", 0.80, "标题/类目关键词识别: foot/hand care", priority=65)


def nail_care_tag(title: str, category: str, path: str) -> Tag | None:
    text = lower_text(title, category, path)
    cat = category.lower()
    care_categories = {
        "nail repair",
        "nail whitening",
        "nail care",
        "cuticle oils",
        "cuticle care",
        "cuticle removing fluids",
        "nail thickening solution",
        "nail strengthening",
        "cuticle repair creams",
        "cuticle protectors",
        "growth formula",
    }
    if cat not in care_categories and not has_any(
        text,
        ["nail repair", "nail strength", "nail strengthening", "cuticle oil", "cuticle remover", "nail whitening", "growth formula", "nail treatment"],
    ):
        return None
    if has_any(text, ["cuticle oil", "cuticle cream"]):
        second = "指缘护理"
    elif has_any(text, ["repair", "treatment"]):
        second = "甲面修护"
    elif has_any(text, ["strength", "hardener", "thickening"]):
        second = "强韧/增厚"
    elif has_any(text, ["whitening"]):
        second = "美白"
    elif has_any(text, ["growth"]):
        second = "生长护理"
    else:
        second = "甲面护理"
    return Tag("甲面护理", second, count_detail(text) or "护理规格未识别", 0.77, "标题/类目关键词识别: nail/cuticle care", priority=61)


TAGGERS = [
    function_gel_tag,
    glue_tag,
    acrylic_dip_tag,
    nail_tool_tag,
    false_or_press_on_tag,
    color_gel_tag,
    nail_polish_tag,
    starter_kit_tag,
    builder_gel_tag,
    nail_art_creation_tag,
    foot_hand_care_tag,
    nail_care_tag,
    decoration_tag,
]


CATEGORY_FALLBACK: dict[str, Tag] = {
    "Gel Polish": Tag("彩胶", "未细分", "类目兜底", 0.63, "Amazon类目兜底: Gel Polish", priority=20),
    "Nail Polish": Tag("指甲油", "未细分", "类目兜底", 0.63, "Amazon类目兜底: Nail Polish", priority=20),
    "Top Coat": Tag("功能胶", "封层", "类目兜底", 0.61, "Amazon类目兜底: Top Coat", priority=20),
    "Base Coat": Tag("功能胶", "底胶", "类目兜底", 0.61, "Amazon类目兜底: Base Coat", priority=20),
    "Base & Top Coats": Tag("功能胶", "功能胶套组", "类目兜底", 0.61, "Amazon类目兜底: Base & Top Coats", priority=20),
    "Combination Base & Top Coats": Tag("功能胶", "功能胶套组", "类目兜底", 0.61, "Amazon类目兜底", priority=20),
    "Nail Glue": Tag("胶水", "快干胶", "类目兜底", 0.63, "Amazon类目兜底: Nail Glue", priority=20),
    "Press On Nails": Tag("穿戴甲", "穿戴甲款式", "类目兜底", 0.65, "Amazon类目兜底: Press On Nails", priority=20),
    "Nail Tips": Tag("假指甲", "甲片", "类目兜底", 0.65, "Amazon类目兜底: Nail Tips", priority=20),
    "False Nails & Accessories": Tag("假指甲", "甲片/配件", "类目兜底", 0.58, "Amazon类目兜底", priority=20),
    "Acrylic Powders": Tag("亚克力/D粉美甲", "亚克力粉", "类目兜底", 0.63, "Amazon类目兜底", priority=20),
    "Acrylic Liquids": Tag("亚克力/D粉美甲", "亚克力液", "类目兜底", 0.63, "Amazon类目兜底", priority=20),
    "Acrylic Powders & Liquids": Tag("亚克力/D粉美甲", "亚克力粉/液", "类目兜底", 0.61, "Amazon类目兜底", priority=20),
    "Acrylic Nail Kits": Tag("亚克力/D粉美甲", "亚克力套组", "类目兜底", 0.63, "Amazon类目兜底", priority=20),
    "Dip Manicure": Tag("D粉美甲", "D粉", "类目兜底", 0.63, "Amazon类目兜底", priority=20),
    "Gel": Tag("款式创作", "款式胶", "类目兜底", 0.52, "Amazon类目兜底: Gel", "类目较泛，建议抽查", priority=20),
}


def classify_row(row: dict[str, Any], exact_map: dict[str, Tag]) -> Tag:
    asin = norm(row.get("子ASIN"))
    if asin in exact_map:
        tag = exact_map[asin]
        return Tag(tag.first, tag.second, NO_DETAIL, 1.0, "产品维度表ASIN精确回填", priority=100)

    title = norm(row.get("商品标题"))
    category = norm(row.get("类目名称"))
    path = norm(row.get("类目路径"))

    candidates = [tagger(title, category, path) for tagger in TAGGERS]
    candidates = [no_detail(candidate) for candidate in candidates if candidate is not None]
    if candidates:
        candidates.sort(key=lambda item: (item.priority, item.confidence), reverse=True)
        best = candidates[0]
        if len({candidate.as_tuple() for candidate in candidates}) > 1:
            note = "多规则命中: " + " | ".join(
                f"{candidate.first}/{candidate.second}/{candidate.detail}" for candidate in candidates[:3]
            )
            return Tag(best.first, best.second, NO_DETAIL, best.confidence - 0.03, best.reason, note, best.priority)
        return best

    if category in CATEGORY_FALLBACK:
        return no_detail(CATEGORY_FALLBACK[category])

    if not has_domain_semantics(title, category) and (
        path.startswith("Tools & Accessories")
        or path.startswith("Nail Art & Polish")
        or category in {"Tools", "Tools & Accessories", "Sets & Kits", "Nail Art & Polish"}
    ):
        return Tag("待复核", "待复核", NO_DETAIL, 0.0, "类目泛且标题缺少美甲语义", "疑似非美甲/非目标品类，建议人工判断", priority=0)

    if path.startswith("Foot & Hand Care"):
        return Tag("足手护理", "未细分", NO_DETAIL, 0.55, "Amazon父类目兜底: Foot & Hand Care", "类目泛，建议抽查", priority=10)
    if path.startswith("Nail Care"):
        return Tag("甲面护理", "未细分", NO_DETAIL, 0.55, "Amazon父类目兜底: Nail Care", "类目泛，建议抽查", priority=10)
    if path.startswith("Tools & Accessories"):
        return Tag("美甲工具", "未细分", NO_DETAIL, 0.53, "Amazon父类目兜底: Tools & Accessories", "类目泛，建议抽查", priority=10)
    if path.startswith("Nail Art & Polish"):
        return Tag("美甲装饰", "未细分", NO_DETAIL, 0.50, "Amazon父类目兜底: Nail Art & Polish", "类目泛，建议抽查", priority=10)

    return Tag("待复核", "待复核", NO_DETAIL, 0.0, "未命中可靠规则", "需要人工判断", priority=0)


def load_exact_map() -> dict[str, Tag]:
    if not DIMENSION_FILE.exists():
        return {}
    wb = load_workbook(DIMENSION_FILE, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    headers = [norm(value) for value in next(rows)]
    index = {name: i for i, name in enumerate(headers)}
    required = ["asin", "一级品线", "二级品线", "三级品线"]
    missing = [name for name in required if name not in index]
    if missing:
        raise ValueError(f"产品维度表缺少字段: {missing}")

    exact_map: dict[str, Tag] = {}
    for row in rows:
        asin = norm(row[index["asin"]])
        first = norm(row[index["一级品线"]])
        second = norm(row[index["二级品线"]])
        detail = norm(row[index["三级品线"]])
        if asin and first:
            exact_map[asin] = Tag(first, second or "未细分", detail or "未细分", 1.0, "产品维度表ASIN精确回填", priority=100)
    return exact_map


def source_rows() -> tuple[list[str], list[dict[str, Any]]]:
    wb = load_workbook(SOURCE_FILE, read_only=True, data_only=True)
    if SOURCE_SHEET not in wb.sheetnames:
        raise ValueError(f"源文件缺少工作表: {SOURCE_SHEET}")
    ws = wb[SOURCE_SHEET]
    header_values = next(ws.iter_rows(min_row=SOURCE_HEADER_ROW, max_row=SOURCE_HEADER_ROW, values_only=True))
    headers = [norm(value) for value in header_values]
    rows: list[dict[str, Any]] = []
    for values in ws.iter_rows(min_row=SOURCE_HEADER_ROW + 1, values_only=True):
        if not any(value is not None for value in values):
            continue
        item = {headers[i]: values[i] if i < len(values) else None for i in range(len(headers))}
        rows.append(item)
    return headers, rows


def merge_asin_tags(tagged_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in tagged_rows:
        grouped[norm(row["子ASIN"])].append(row)

    merged: dict[str, dict[str, Any]] = {}
    for asin, items in grouped.items():
        items_sorted = sorted(
            items,
            key=lambda row: (float(row["打标置信度"]), int(row["_priority"])),
            reverse=True,
        )
        best = items_sorted[0]
        distinct_tags = {(row["一级品线"], row["二级品线"], row["品线细分"]) for row in items}
        review_notes = [norm(row["复核备注"]) for row in items if norm(row["复核备注"])]
        if len(distinct_tags) > 1:
            review_notes.append(
                "同ASIN多行标签冲突: "
                + " | ".join("/".join(tag) for tag in sorted(distinct_tags)[:5])
            )
        merged[asin] = {
            "子ASIN": asin,
            "商品标题": best["商品标题"],
            "品牌": best["品牌"],
            "类目名称": best["类目名称"],
            "类目路径": best["类目路径"],
            "一级品线": best["一级品线"],
            "二级品线": best["二级品线"],
            "品线细分": best["品线细分"],
            "打标置信度": best["打标置信度"],
            "打标依据": best["打标依据"],
            "复核备注": "；".join(dict.fromkeys(note for note in review_notes if note)),
            "_row_count": len(items),
        }
    return merged


def add_table(ws, name: str) -> None:
    if ws.max_row < 2 or ws.max_column < 1:
        return
    ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
    table = Table(displayName=name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(table)


def style_sheet(ws, freeze_cell: str = "A2") -> None:
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = freeze_cell
    ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
    for row in ws.iter_rows(min_row=2, max_row=min(ws.max_row, 200), max_col=ws.max_column):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=False)


def set_widths(ws, widths: dict[str, int], default: int = 14) -> None:
    for idx in range(1, ws.max_column + 1):
        letter = get_column_letter(idx)
        ws.column_dimensions[letter].width = widths.get(letter, default)


def build_review_summary(asin_mapping: dict[str, dict[str, Any]], tagged_rows: list[dict[str, Any]]) -> list[list[Any]]:
    counter: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(
        lambda: {"asin_count": 0, "row_count": 0, "low_confidence": 0, "review_count": 0, "conf_sum": 0.0}
    )
    row_counter = Counter((row["一级品线"], row["二级品线"], row["品线细分"]) for row in tagged_rows)
    for item in asin_mapping.values():
        key = (item["一级品线"], item["二级品线"], item["品线细分"])
        bucket = counter[key]
        bucket["asin_count"] += 1
        bucket["row_count"] += row_counter[key]
        confidence = float(item["打标置信度"])
        bucket["conf_sum"] += confidence
        if confidence < 0.70:
            bucket["low_confidence"] += 1
        if item["一级品线"] == "待复核" or norm(item["复核备注"]):
            bucket["review_count"] += 1

    rows = [["一级品线", "二级品线", "品线细分", "ASIN数", "源数据行数", "低置信度ASIN数", "待复核/冲突ASIN数", "平均置信度"]]
    for (first, second, detail), bucket in sorted(counter.items(), key=lambda pair: (-pair[1]["asin_count"], pair[0])):
        rows.append(
            [
                first,
                second,
                detail,
                bucket["asin_count"],
                bucket["row_count"],
                bucket["low_confidence"],
                bucket["review_count"],
                round(bucket["conf_sum"] / bucket["asin_count"], 4),
            ]
        )
    return rows


def build_rule_rows(exact_overlap: int, source_count: int, unique_count: int) -> list[list[Any]]:
    return [
        ["项目", "说明"],
        ["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["源文件", str(SOURCE_FILE)],
        ["产品维度表", str(DIMENSION_FILE)],
        ["源数据行数", source_count],
        ["唯一子ASIN数", unique_count],
        ["产品维度表精确回填ASIN数", exact_overlap],
        ["优先级1", "产品维度表.xlsx 中已有ASIN的 一级品线/二级品线/三级品线 精确回填，置信度=1.00"],
        ["优先级2", "叶子类目 + 标题语义识别一级/二级：gel polish、nail polish、base/top coat、nail glue、press-on、nail tips、acrylic/dip、tools、decorations、foot/hand care 等"],
        ["优先级3", "父类目只作弱兜底；泛类目且标题缺少美甲语义时进入待复核，避免类目树污染"],
        ["细分口径", "品线细分统一写为“不细分”，本版只控制一级品线和二级品线，避免过细规格/色数/形状打散汇总"],
        ["冲突处理", "同一ASIN多行先逐行打标，再取置信度/优先级最高标签；一级/二级不同写入复核备注"],
        ["新增业务品线", "足手护理、甲面护理、美甲工具、美甲装饰、亚克力/D粉美甲、D粉美甲"],
        ["待复核规则", "未命中可靠规则、类目过泛、同ASIN多标签冲突、置信度低于0.70 的记录建议人工复核"],
    ]


def write_workbook(source_headers: list[str], tagged_rows: list[dict[str, Any]], asin_mapping: dict[str, dict[str, Any]], exact_overlap: int) -> None:
    wb = Workbook()
    default = wb.active
    wb.remove(default)

    ws_map = wb.create_sheet("ASIN打标映射")
    ws_map.append(MAPPING_COLUMNS)
    for asin in sorted(asin_mapping):
        item = asin_mapping[asin]
        ws_map.append([item.get(column) for column in MAPPING_COLUMNS])
    style_sheet(ws_map)
    set_widths(
        ws_map,
        {"A": 14, "B": 70, "C": 20, "D": 24, "E": 32, "F": 16, "G": 20, "H": 24, "I": 12, "J": 36, "K": 50},
    )
    add_table(ws_map, "AsinTagMapping")

    ws_source = wb.create_sheet("数据源_打标")
    source_tag_headers = [*source_headers, *TAG_COLUMNS]
    ws_source.append(source_tag_headers)
    for row in tagged_rows:
        ws_source.append([row.get(header) for header in source_headers] + [row.get(column) for column in TAG_COLUMNS])
    style_sheet(ws_source)
    set_widths(
        ws_source,
        {
            "A": 12,
            "B": 22,
            "C": 28,
            "D": 14,
            "E": 18,
            "F": 22,
            "G": 10,
            "H": 70,
            "I": 14,
            "J": 20,
            "K": 10,
            "L": 14,
            "M": 16,
            "N": 20,
            "O": 22,
            "P": 16,
            "Q": 20,
            "R": 24,
            "S": 12,
            "T": 36,
            "U": 50,
        },
    )
    add_table(ws_source, "TaggedSourceData")

    ws_review = wb.create_sheet("复核汇总")
    for row in build_review_summary(asin_mapping, tagged_rows):
        ws_review.append(row)
    style_sheet(ws_review)
    set_widths(ws_review, {"A": 16, "B": 24, "C": 28, "D": 12, "E": 12, "F": 16, "G": 18, "H": 12})
    add_table(ws_review, "ReviewSummary")

    ws_rules = wb.create_sheet("规则说明")
    for row in build_rule_rows(exact_overlap, len(tagged_rows), len(asin_mapping)):
        ws_rules.append(row)
    style_sheet(ws_rules)
    set_widths(ws_rules, {"A": 24, "B": 100})
    ws_rules.column_dimensions["B"].width = 110
    for row in ws_rules.iter_rows(min_row=2, max_row=ws_rules.max_row, min_col=2, max_col=2):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(OUTPUT_FILE)


def validate_output(
    source_count: int,
    unique_count: int,
    exact_overlap: int,
    asin_mapping: dict[str, dict[str, Any]],
    tagged_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    wb = load_workbook(OUTPUT_FILE, read_only=True, data_only=True)
    mapping_ws = wb["ASIN打标映射"]
    source_ws = wb["数据源_打标"]
    review_ws = wb["复核汇总"]
    exact_rows = sum(1 for item in asin_mapping.values() if item["打标依据"] == "产品维度表ASIN精确回填")
    missing_required = [
        item["子ASIN"]
        for item in asin_mapping.values()
        if not item["一级品线"] or not item["二级品线"] or not item["品线细分"]
    ]
    low_confidence = sum(1 for item in asin_mapping.values() if float(item["打标置信度"]) < 0.70)
    conflict_count = sum(1 for item in asin_mapping.values() if "同ASIN多行标签冲突" in norm(item["复核备注"]))
    first_line_counts = Counter(item["一级品线"] for item in asin_mapping.values())
    sample_by_first: dict[str, list[dict[str, Any]]] = {}
    for first in sorted(first_line_counts):
        candidates = [item for item in asin_mapping.values() if item["一级品线"] == first]
        candidates.sort(key=lambda item: (float(item["打标置信度"]), norm(item["复核备注"]) == ""), reverse=True)
        sample_by_first[first] = [
            {
                "子ASIN": item["子ASIN"],
                "标题": norm(item["商品标题"])[:120],
                "标签": f"{item['一级品线']}/{item['二级品线']}/{item['品线细分']}",
                "置信度": item["打标置信度"],
            }
            for item in candidates[:3]
        ]
    validation = {
        "output_file": str(OUTPUT_FILE),
        "expected_source_rows": source_count,
        "actual_source_rows": source_ws.max_row - 1,
        "expected_unique_asins": unique_count,
        "actual_mapping_rows": mapping_ws.max_row - 1,
        "review_summary_rows": review_ws.max_row - 1,
        "exact_overlap_asins": exact_overlap,
        "exact_rows_in_output": exact_rows,
        "missing_required_tag_count": len(missing_required),
        "low_confidence_asin_count": low_confidence,
        "conflict_asin_count": conflict_count,
        "first_line_counts": dict(first_line_counts.most_common()),
        "sample_by_first_line": sample_by_first,
        "checks": {
            "source_row_count_ok": source_ws.max_row - 1 == source_count,
            "mapping_row_count_ok": mapping_ws.max_row - 1 == unique_count,
            "exact_mapping_ok": exact_rows == exact_overlap,
            "required_tags_ok": len(missing_required) == 0,
            "workbook_sheets_ok": set(wb.sheetnames) >= {"ASIN打标映射", "数据源_打标", "复核汇总", "规则说明"},
        },
    }
    VALIDATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    VALIDATION_FILE.write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
    return validation


def main() -> None:
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(SOURCE_FILE)
    source_headers, rows = source_rows()
    exact_map = load_exact_map()
    exact_overlap_asins = {norm(row.get("子ASIN")) for row in rows if norm(row.get("子ASIN")) in exact_map}

    tagged_rows: list[dict[str, Any]] = []
    for row in rows:
        tag = classify_row(row, exact_map)
        tagged = dict(row)
        tagged.update(
            {
                "一级品线": tag.first,
                "二级品线": tag.second,
                "品线细分": tag.detail,
                "打标置信度": round(tag.confidence, 2),
                "打标依据": tag.reason,
                "复核备注": tag.review_note,
                "_priority": tag.priority,
            }
        )
        tagged_rows.append(tagged)

    asin_mapping = merge_asin_tags(tagged_rows)
    write_workbook(source_headers, tagged_rows, asin_mapping, len(exact_overlap_asins))
    validation = validate_output(len(tagged_rows), len(asin_mapping), len(exact_overlap_asins), asin_mapping, tagged_rows)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
