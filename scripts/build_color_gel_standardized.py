from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from build_bt_analysis_v1_config_driven import load_config_without_pyyaml


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
STANDARD_CONFIG_PATH = ROOT / "product_dimension_standard.yaml"
FALLBACK_MAPPING_PATH = ROOT / "data" / "manual" / "color_gel_attribute_fallback_mapping.csv"
OUTPUT_TABLE = "mid_color_gel_standardized_asin_monthly"
SOURCE_KEY = "color_gel"
UNMAPPED = "未映射/待确认"
MIN_MARKET_AMOUNT = 50

SEGMENT_BY_NAME = {
    "纯色": ("s04-1", "纯色"),
    "猫眼": ("s04-2", "猫眼"),
    "闪粉": ("s04-3", "闪粉"),
    "螺纹": ("s04-4", "螺纹"),
    "夜光": ("s04-5", "夜光"),
    "温变": ("s04-6", "温变"),
    "透色": ("s04-7", "透色"),
    "混合套组": ("s04-8", "混合套组"),
}


def load_standard_config() -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        return yaml.safe_load(STANDARD_CONFIG_PATH.read_text(encoding="utf-8"))
    except ModuleNotFoundError:
        return load_config_without_pyyaml(STANDARD_CONFIG_PATH)


def as_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def load_fallback_mapping(path: Path = FALLBACK_MAPPING_PATH) -> dict[str, dict[str, str | None]]:
    if not path.exists():
        return {}
    rows: dict[str, dict[str, str | None]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            asin = as_text(row.get("asin"))
            if not asin:
                continue
            rows[asin.upper()] = {key: as_text(value) for key, value in row.items()}
    return rows


def fallback_segment(fallback: dict[str, str | None]) -> tuple[str, str]:
    primary = as_text(fallback.get("primary_category"))
    secondary = as_text(fallback.get("secondary_category"))
    feature_subtype = as_text(fallback.get("feature_subtype"))

    if primary in {"纯色", "透色", "混合套组"}:
        return SEGMENT_BY_NAME[primary]
    if primary == "混合":
        return SEGMENT_BY_NAME["混合套组"]
    if primary == "特色胶":
        subtype = secondary or feature_subtype
        if subtype and "猫眼" in subtype:
            return SEGMENT_BY_NAME["猫眼"]
        if subtype in {"闪", "闪-大闪片", "闪-碎钻", "闪-爆闪"}:
            return SEGMENT_BY_NAME["闪粉"]
        if subtype in {"螺纹", "螺纹-珠光"}:
            return SEGMENT_BY_NAME["螺纹"]
        if subtype == "夜光":
            return SEGMENT_BY_NAME["夜光"]
        if subtype == "温变":
            return SEGMENT_BY_NAME["温变"]
        return SEGMENT_BY_NAME["混合套组"]
    return "s04-unmapped", UNMAPPED


def fallback_gel_type(fallback: dict[str, str | None]) -> str:
    code, name = fallback_segment(fallback)
    if code == "s04-unmapped":
        return UNMAPPED
    if name in {"纯色", "猫眼", "螺纹", "透色"}:
        return name
    return "混合套组"


def normalize_fallback_color_family(value: Any) -> str | None:
    text = as_text(value)
    typo_map = {
        "Bule蓝色": "Blue蓝色",
        "Sliver银色": "Silver银色",
        "Yellow 黄色": "Yellow黄色",
    }
    return typo_map.get(text, text)


def price_band_from_price(price: Any, clean_value: Any, config: dict[str, Any]) -> str:
    labels = [item["label"] for item in config["global"]["price_ranges"]]
    try:
        price_value = float(price)
    except (TypeError, ValueError):
        price_value = 0.0

    if price_value > 0:
        for idx, label in enumerate(labels[:-1]):
            low = idx * 5
            high = low + 5
            if low <= price_value < high:
                return label
        return labels[-1]

    clean_map = {item["clean_value"]: item["label"] for item in config["global"]["price_ranges"]}
    return clean_map.get(as_text(clean_value), UNMAPPED)


def matches(row: dict[str, Any], match: dict[str, Any] | None) -> bool:
    if not match:
        return False
    for field, values in match.items():
        value_list = values if isinstance(values, list) else [values]
        if row.get(field) not in value_list:
            return False
    return True


def s04_segment(row: dict[str, Any], config: dict[str, Any]) -> tuple[str, str]:
    for segment in config["s04_product_line_segments"][SOURCE_KEY]["segments"]:
        if segment["code"] == "s04-0":
            continue
        if matches(row, segment.get("match")):
            return segment["code"], segment["name"]

    old_category = as_text(row.get("color_gel_category_old"))
    subtype = as_text(row.get("color_gel_category_class"))
    direct_subtype_map = {
        "纯色": ("s04-1", "纯色"),
        "猫眼": ("s04-2", "猫眼"),
        "闪": ("s04-3", "闪粉"),
        "闪-大闪片": ("s04-3", "闪粉"),
        "闪-碎钻": ("s04-3", "闪粉"),
        "闪-爆闪": ("s04-3", "闪粉"),
        "螺纹": ("s04-4", "螺纹"),
        "螺纹-珠光": ("s04-4", "螺纹"),
        "夜光": ("s04-5", "夜光"),
        "温变": ("s04-6", "温变"),
        "透色": ("s04-7", "透色"),
        "混合套组": ("s04-8", "混合套组"),
    }
    if subtype in direct_subtype_map:
        return direct_subtype_map[subtype]
    direct_old_map = {
        "纯色": ("s04-1", "纯色"),
        "纯色胶": ("s04-1", "纯色"),
        "透色": ("s04-7", "透色"),
        "透色胶": ("s04-7", "透色"),
        "混合": ("s04-8", "混合套组"),
        "混合套组": ("s04-8", "混合套组"),
    }
    if old_category in direct_old_map:
        return direct_old_map[old_category]
    # 结构外的特色胶细分不强行扩枚举，统一收敛到混合套组。
    if old_category in {"特色胶", "其他特色胶"}:
        return "s04-8", "混合套组"
    return "s04-unmapped", UNMAPPED


def cross_dimension(config: dict[str, Any], key: str) -> dict[str, Any]:
    for dimension in config["s05_cross_dimensions"][SOURCE_KEY]["dimensions"]:
        if dimension.get("key") == key:
            return dimension
    raise KeyError(key)


def value_from_standard_list(value: Any, standard_values: list[str]) -> str:
    text = as_text(value)
    return text if text in set(standard_values) else UNMAPPED


def color_count_bucket(value: Any, config: dict[str, Any]) -> str:
    text = as_text(value)
    if not text:
        return UNMAPPED
    match = re.search(r"\d+", text)
    if not match:
        return UNMAPPED
    count = int(match.group(0))
    dimension = cross_dimension(config, "color_count")
    label = f"{count}色"
    if label in set(dimension.get("exact_values") or []):
        return label
    for bucket in dimension.get("range_buckets") or []:
        low = bucket.get("min")
        high = bucket.get("max")
        if low is not None and count < int(low):
            continue
        if high is not None and count > int(high):
            continue
        return bucket.get("label") or UNMAPPED
    if count <= 10:
        return label
    return UNMAPPED


def bottle_craft(value: Any, config: dict[str, Any]) -> str:
    mapping = cross_dimension(config, "bottle_craft").get("raw_value_map") or {}
    return mapping.get(as_text(value), UNMAPPED)


def gel_type(row: dict[str, Any], config: dict[str, Any]) -> str:
    mapping = cross_dimension(config, "gel_type").get("raw_value_map") or {}
    old = as_text(row.get("color_gel_category_old"))
    subtype = as_text(row.get("color_gel_category_class"))
    if old in mapping:
        return mapping[old]
    if subtype in mapping:
        return mapping[subtype]
    if old == "特色胶" and subtype:
        return "混合套组"
    return UNMAPPED


def compliance(value: Any) -> tuple[str, str]:
    text = as_text(value)
    if text == "是":
        return "无HEMA / TPO缺失", "partial_source_missing"
    if text == "否":
        return "含HEMA / TPO缺失", "partial_source_missing"
    return UNMAPPED, "source_missing"


def create_table(conn: sqlite3.Connection) -> None:
    conn.execute(f"DROP TABLE IF EXISTS {OUTPUT_TABLE}")
    conn.execute(
        f"""
        CREATE TABLE {OUTPUT_TABLE} (
            s_date TEXT,
            asin TEXT,
            source_date TEXT,
            country_code TEXT,
            brand_raw TEXT,
            brand TEXT,
            title TEXT,
            image_url TEXT,
            product_url TEXT,
            is_bt INTEGER,
            amount REAL,
            sales REAL,
            asp REAL,
            price REAL,
            price_range_raw TEXT,
            price_range_clean TEXT,
            color_gel_category_old TEXT,
            color_gel_category_class TEXT,
            color_gel_color TEXT,
            color_gel_quantity TEXT,
            color_gel_is_hema_free TEXT,
            color_gel_one_color_one_impression TEXT,
            s04_segment_code TEXT,
            s04_segment_name TEXT,
            s05_price_band_standard TEXT,
            s05_color_family_standard TEXT,
            s05_compliance_standard TEXT,
            s05_compliance_status TEXT,
            s05_bottle_craft_standard TEXT,
            s05_color_count_standard TEXT,
            s05_gel_type_standard TEXT,
            standard_missing_fields TEXT
        )
        """
    )


def source_rows(conn: sqlite3.Connection, source_filter: str) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        """
        SELECT
            ms.s_date,
            ms.asin,
            ms.source_date,
            ms.country_code,
            ms.brand_raw,
            ms.brand,
            COALESCE(NULLIF(pm.title,''), NULLIF(ms.title,'')) AS title,
            COALESCE(NULLIF(pm.image_url,''), NULLIF(ms.image_url,'')) AS image_url,
            COALESCE(NULLIF(pm.product_url,''), 'https://www.amazon.com/dp/' || ms.asin) AS product_url,
            ms.is_bt,
            ms.amount,
            ms.sales,
            ms.asp,
            ms.price,
            ms.price_range_raw,
            ms.price_range_clean,
            pm.color_gel_category_old,
            pm.color_gel_category_class,
            pm.color_gel_color,
            pm.color_gel_quantity,
            pm.color_gel_is_hema_free,
            pm.color_gel_one_color_one_impression
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE ms.source_date = ?
          AND CAST(COALESCE(ms.amount, 0) AS REAL) >= ?
        """,
        (source_filter, MIN_MARKET_AMOUNT),
    ).fetchall()


def standardize_row(
    row: sqlite3.Row,
    config: dict[str, Any],
    fallback_mapping: dict[str, dict[str, str | None]] | None = None,
) -> tuple[Any, ...]:
    item = dict(row)
    fallback = (fallback_mapping or {}).get(str(item.get("asin") or "").upper(), {})
    code, name = s04_segment(item, config)
    color_family_values = cross_dimension(config, "color_family")["standard_values"]
    compliance_value, compliance_status = compliance(item.get("color_gel_is_hema_free"))
    price_standard = price_band_from_price(item.get("price"), item.get("price_range_clean"), config)
    color_family_standard = value_from_standard_list(item.get("color_gel_color"), color_family_values)
    color_count_standard = color_count_bucket(item.get("color_gel_quantity"), config)
    bottle_standard = bottle_craft(item.get("color_gel_one_color_one_impression"), config)
    gel_type_standard = gel_type(item, config)

    if fallback:
        if name == UNMAPPED:
            fb_code, fb_name = fallback_segment(fallback)
            if fb_name != UNMAPPED:
                code, name = fb_code, fb_name
        if color_family_standard == UNMAPPED:
            fb_color = normalize_fallback_color_family(fallback.get("color_family_raw"))
            color_family_standard = value_from_standard_list(fb_color, color_family_values)
        if color_count_standard == UNMAPPED:
            color_count_standard = color_count_bucket(fallback.get("color_count_raw"), config)
        if bottle_standard == UNMAPPED:
            bottle_standard = bottle_craft(fallback.get("one_color_print_raw"), config)
        if compliance_value == UNMAPPED:
            compliance_value, compliance_status = compliance(fallback.get("hema_free_raw"))
        if gel_type_standard == UNMAPPED:
            gel_type_standard = fallback_gel_type(fallback)

    missing = []
    checks = {
        "s04": name,
        "price_range": price_standard,
        "color_family": color_family_standard,
        "compliance_safety": compliance_value,
        "bottle_craft": bottle_standard,
        "color_count": color_count_standard,
        "gel_type": gel_type_standard,
    }
    for key, value in checks.items():
        if value == UNMAPPED:
            missing.append(key)

    return (
        item.get("s_date"),
        item.get("asin"),
        item.get("source_date"),
        item.get("country_code"),
        item.get("brand_raw"),
        item.get("brand"),
        item.get("title"),
        item.get("image_url"),
        item.get("product_url"),
        int(item.get("is_bt") or 0),
        float(item.get("amount") or 0),
        float(item.get("sales") or 0),
        float(item.get("asp") or 0),
        float(item.get("price") or 0),
        item.get("price_range_raw"),
        item.get("price_range_clean"),
        item.get("color_gel_category_old"),
        item.get("color_gel_category_class"),
        item.get("color_gel_color"),
        item.get("color_gel_quantity"),
        item.get("color_gel_is_hema_free"),
        item.get("color_gel_one_color_one_impression"),
        code,
        name,
        price_standard,
        color_family_standard,
        compliance_value,
        compliance_status,
        bottle_standard,
        color_count_standard,
        gel_type_standard,
        ",".join(missing),
    )


def insert_rows(conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> None:
    placeholders = ",".join("?" for _ in range(32))
    conn.executemany(
        f"INSERT INTO {OUTPUT_TABLE} VALUES ({placeholders})",
        rows,
    )
    conn.execute(f"CREATE INDEX idx_cg_std_month_segment ON {OUTPUT_TABLE}(s_date, s04_segment_code)")
    conn.execute(f"CREATE INDEX idx_cg_std_month_brand ON {OUTPUT_TABLE}(s_date, brand)")
    conn.execute(f"CREATE INDEX idx_cg_std_asin ON {OUTPUT_TABLE}(asin)")
    conn.execute(f"CREATE INDEX idx_cg_std_price ON {OUTPUT_TABLE}(s_date, s05_price_band_standard)")


def latest_complete_month(conn: sqlite3.Connection, source_filter: str, default_month: str | None) -> str:
    if default_month:
        return default_month
    rows = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT s_date FROM mid_monthly_sales WHERE source_date=? ORDER BY s_date",
            (source_filter,),
        ).fetchall()
    ]
    if not rows:
        raise RuntimeError(f"No rows for source_date={source_filter}")
    return rows[-2] if rows[-1].endswith("-05") and len(rows) >= 2 else rows[-1]


def coverage(conn: sqlite3.Connection, month: str, field: str) -> dict[str, Any]:
    total = float(
        conn.execute(
            f"SELECT SUM(sales) FROM {OUTPUT_TABLE} WHERE s_date=?",
            (month,),
        ).fetchone()[0]
        or 0
    )
    mapped = float(
        conn.execute(
            f"SELECT SUM(sales) FROM {OUTPUT_TABLE} WHERE s_date=? AND {field} IS NOT NULL AND {field} != ?",
            (month, UNMAPPED),
        ).fetchone()[0]
        or 0
    )
    return {
        "field": field,
        "mapped_sales": round(mapped, 2),
        "unmapped_sales": round(total - mapped, 2),
        "coverage_pct": round(mapped * 100 / total, 2) if total else None,
    }


def grouped_top(conn: sqlite3.Connection, month: str, field: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT {field}, COUNT(DISTINCT asin), SUM(sales)
        FROM {OUTPUT_TABLE}
        WHERE s_date=?
        GROUP BY {field}
        ORDER BY SUM(sales) DESC
        """,
        (month,),
    ).fetchall()
    return [
        {
            "value": row[0],
            "asin_count": int(row[1] or 0),
            "sales": round(float(row[2] or 0), 2),
        }
        for row in rows
    ]


def write_unmapped_csv(conn: sqlite3.Connection, month: str, path: Path) -> int:
    rows = conn.execute(
        f"""
        SELECT
            asin, brand, sales, amount, asp, price, s04_segment_name,
            color_gel_category_old, color_gel_category_class, color_gel_color,
            color_gel_quantity, color_gel_is_hema_free, color_gel_one_color_one_impression,
            s05_price_band_standard, s05_color_family_standard, s05_compliance_standard,
            s05_bottle_craft_standard, s05_color_count_standard, s05_gel_type_standard,
            standard_missing_fields, title, product_url
        FROM {OUTPUT_TABLE}
        WHERE s_date=?
          AND standard_missing_fields IS NOT NULL
          AND standard_missing_fields != ''
        ORDER BY sales DESC
        LIMIT 500
        """,
        (month,),
    ).fetchall()
    headers = [
        "asin",
        "brand",
        "sales",
        "amount",
        "asp",
        "price",
        "s04_segment_name",
        "color_gel_category_old",
        "color_gel_category_class",
        "color_gel_color",
        "color_gel_quantity",
        "color_gel_is_hema_free",
        "color_gel_one_color_one_impression",
        "s05_price_band_standard",
        "s05_color_family_standard",
        "s05_compliance_standard",
        "s05_bottle_craft_standard",
        "s05_color_count_standard",
        "s05_gel_type_standard",
        "standard_missing_fields",
        "title",
        "product_url",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    return len(rows)


def write_audit(conn: sqlite3.Connection, month: str, csv_rows: int, fallback_count: int) -> None:
    total_rows = int(conn.execute(f"SELECT COUNT(*) FROM {OUTPUT_TABLE}").fetchone()[0] or 0)
    month_rows = int(conn.execute(f"SELECT COUNT(*) FROM {OUTPUT_TABLE} WHERE s_date=?", (month,)).fetchone()[0] or 0)
    total_sales = float(conn.execute(f"SELECT SUM(sales) FROM {OUTPUT_TABLE} WHERE s_date=?", (month,)).fetchone()[0] or 0)
    audit = {
        "context": {
            "source_date": "彩胶",
            "as_of_month": month,
            "table": OUTPUT_TABLE,
            "total_rows": total_rows,
            "month_rows": month_rows,
            "month_sales": round(total_sales, 2),
            "standard_config": STANDARD_CONFIG_PATH.name,
            "fallback_mapping": str(FALLBACK_MAPPING_PATH.relative_to(ROOT)) if FALLBACK_MAPPING_PATH.exists() else None,
            "fallback_mapping_rows": fallback_count,
            "unmapped_csv_rows": csv_rows,
            "market_amount_filter": f"amount >= {MIN_MARKET_AMOUNT}",
        },
        "coverage": [
            coverage(conn, month, "s04_segment_name"),
            coverage(conn, month, "s05_price_band_standard"),
            coverage(conn, month, "s05_color_family_standard"),
            coverage(conn, month, "s05_bottle_craft_standard"),
            coverage(conn, month, "s05_color_count_standard"),
            coverage(conn, month, "s05_gel_type_standard"),
        ],
        "note": "合规&安全标准当前只有 HEMA Free，缺 TPO；标准表保留 partial_source_missing 状态，不做完整四象限结论。",
        "top_values": {
            "s04": grouped_top(conn, month, "s04_segment_name"),
            "price_range": grouped_top(conn, month, "s05_price_band_standard"),
            "color_count": grouped_top(conn, month, "s05_color_count_standard"),
        },
    }
    json_path = ROOT / f"color_gel_standardized_audit_{month.replace('-', '_')}.json"
    md_path = ROOT / f"color_gel_standardized_audit_{month.replace('-', '_')}.md"
    json_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 彩胶标准化底表审计",
        "",
        f"- 口径月份：{month}",
        f"- 标准底表：`{OUTPUT_TABLE}`",
        f"- 全量行数：{total_rows:,}",
        f"- 当月行数：{month_rows:,}",
        f"- 当月销售额：${total_sales:,.2f}",
        "",
        "## 覆盖率",
        "",
        "| 字段 | 覆盖率 | 已映射销售额 | 未映射销售额 |",
        "|---|---:|---:|---:|",
    ]
    for row in audit["coverage"]:
        lines.append(
            f"| {row['field']} | {row['coverage_pct']:.2f}% | ${row['mapped_sales']:,.2f} | ${row['unmapped_sales']:,.2f} |"
        )
    lines.extend(
        [
            "",
            "## 说明",
            "",
            "- 价格段优先用实际价格拆为 AMZ 标准段，避免 `[45,+∞)` 无法细分。",
            "- 合规&安全标准缺 TPO 字段，目前只输出 HEMA-only 状态。",
            f"- 未映射明细已输出 {audit['context']['unmapped_csv_rows']:,} 行。",
        ]
    )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {json_path.name}")
    print(f"wrote {md_path.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standardized color-gel monthly ASIN table.")
    parser.add_argument("--db", default=str(DB_PATH))
    parser.add_argument("--as-of", default="2026-04")
    args = parser.parse_args()

    config = load_standard_config()
    fallback_mapping = load_fallback_mapping()
    source_filter = config["s04_product_line_segments"][SOURCE_KEY]["source_date_filter"]
    conn = sqlite3.connect(args.db)
    month = latest_complete_month(conn, source_filter, args.as_of)
    rows = source_rows(conn, source_filter)
    create_table(conn)
    standardized_rows = [standardize_row(row, config, fallback_mapping) for row in rows]
    insert_rows(conn, standardized_rows)
    conn.commit()

    csv_path = ROOT / f"color_gel_standardized_unmapped_asins_{month.replace('-', '_')}.csv"
    csv_rows = write_unmapped_csv(conn, month, csv_path)
    write_audit(conn, month, csv_rows, len(fallback_mapping))
    print(f"built {OUTPUT_TABLE}: {len(standardized_rows):,} rows")
    print(f"fallback mapping rows: {len(fallback_mapping):,}")
    print(f"wrote {csv_path.name}")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
