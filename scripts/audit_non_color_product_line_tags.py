from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path
from typing import Any

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
CONFIG_PATH = ROOT / "product_line_config.yaml"
OUT_DIR = ROOT / "outputs" / "product_line_tag_audit"

BASE_PM_FIELDS = {
    "s_date",
    "asin",
    "source_date",
    "country_code",
    "first_type",
    "second_type",
    "detail_type",
    "first_category",
    "second_category",
    "third_category",
    "image_url",
    "title",
    "brand",
    "brand_raw",
    "etl_time",
    "is_bt",
    "product_url",
    "price_range_clean",
}

LINE_PREFIXES = {
    "穿戴甲": ("press_on_nails_",),
    "假睫毛": ("eyelashes_",),
    "指甲油": ("nail_polish_",),
    "功能胶": ("utility_",),
    "假指甲": ("false_nail_",),
    "美甲灯": ("nail_lamp_",),
    "美甲笔": ("nail_brush_",),
    "构建胶": ("builder_gel_",),
    "魔镜粉": ("mirror_powder_",),
    "拉线胶": ("line_drawing_gel_",),
    "彩胶初学者套装": ("st_",),
}

CORE_FIELDS = {
    "穿戴甲": [
        "press_on_nails_product_tier",
        "press_on_nails_nail_length",
        "press_on_nails_nail_shape",
        "press_on_nails_design_theme",
        "press_on_nails_target_age_group",
    ],
    "假睫毛": [
        "eyelashes_style",
        "eyelashes_sub_category",
        "eyelashes_lash_length",
        "eyelashes_curl_degree",
    ],
    "指甲油": [
        "nail_polish_main_line",
        "nail_polish_sub_line",
        "nail_polish_formula_type",
        "nail_polish_color_collection",
    ],
    "功能胶": [
        "utility_gel_consistency",
        "utility_is_hema_free",
    ],
    "假指甲": [
        "false_nail_application_type",
        "false_nail_pieces",
        "false_nail_form",
        "false_nail_process",
    ],
    "构建胶": [
        "builder_gel_sub_category",
        "builder_gel_size_and_form",
        "builder_gel_color_options",
    ],
    "美甲灯": [
        "nail_lamp_type",
    ],
    "美甲笔": [
        "nail_brush_piece_count",
    ],
    "魔镜粉": [
        "mirror_powder_color",
        "mirror_powder_texture",
    ],
    "拉线胶": [
        "line_drawing_gel_product_form",
    ],
    "彩胶初学者套装": [
        "st_morphology",
        "st_color_gel_count",
        "st_color",
        "st_gel_type1",
        "st_lamp_subcategory",
    ],
}

SKIP_VALUES = {"", "none", "null", "nan", "-", "未映射/待确认", "未映射", "待确认"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit non-color-gel product line tag coverage.")
    parser.add_argument("--month", default="2026-04", help="Report month, e.g. 2026-04")
    parser.add_argument("--min-amount", type=float, default=50, help="Minimum monthly amount included")
    parser.add_argument("--include-pending", action="store_true", help="Include 待定分类-产品部")
    parser.add_argument("--latest-per-line", action="store_true", help="Use each source_date's latest available month")
    return parser.parse_args()


def clean(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    if s.lower() in SKIP_VALUES:
        return ""
    return s


def to_float(value: Any) -> float:
    try:
        return float(value or 0)
    except Exception:
        return 0.0


def pct(numerator: float, denominator: float) -> float:
    if not denominator:
        return 0.0
    return round(numerator * 100.0 / denominator, 2)


def load_config_fields(pm_columns: set[str]) -> dict[str, list[str]]:
    fallback = {
        source_date: [field for field in fields if field in pm_columns]
        for source_date, fields in CORE_FIELDS.items()
    }
    if yaml is None or not CONFIG_PATH.exists():
        return fallback
    try:
        config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return fallback
    result: dict[str, list[str]] = {}
    for product_line in config.get("product_lines", []):
        source_date = product_line.get("source_date_filter")
        if not source_date or source_date == "彩胶":
            continue
        fields: list[str] = []
        for dimension in product_line.get("dimensions", []):
            if dimension.get("source_table") != "info":
                continue
            field = dimension.get("source_field")
            if field in pm_columns:
                fields.append(field)
        result[source_date] = sorted(dict.fromkeys(fields))
    return result or fallback


def load_raw_fields(pm_columns: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for source_date, prefixes in LINE_PREFIXES.items():
        fields = [
            col
            for col in pm_columns
            if col not in BASE_PM_FIELDS and any(col.startswith(prefix) for prefix in prefixes)
        ]
        result[source_date] = fields
    return result


def fetch_rows(
    conn: sqlite3.Connection,
    month: str,
    min_amount: float,
    include_pending: bool,
    latest_per_line: bool,
) -> list[sqlite3.Row]:
    where_pending = "" if include_pending else "AND ms.source_date != '待定分类-产品部'"
    conn.row_factory = sqlite3.Row
    if latest_per_line:
        latest_pending = "" if include_pending else "AND source_date != '待定分类-产品部'"
        return conn.execute(
            f"""
            WITH latest_month AS (
                SELECT source_date, MAX(s_date) AS data_month
                FROM mid_monthly_sales
                WHERE source_date != '彩胶'
                  {latest_pending}
                  AND s_date <= ?
                GROUP BY source_date
            )
            SELECT
                ms.s_date AS data_month,
                ms.source_date,
                ms.asin,
                ms.brand,
                ms.title,
                CAST(COALESCE(ms.sales, 0) AS REAL) AS sales,
                CAST(COALESCE(ms.amount, 0) AS REAL) AS amount,
                pm.*
            FROM mid_monthly_sales ms
            JOIN latest_month lm
              ON ms.source_date = lm.source_date AND ms.s_date = lm.data_month
            LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
            WHERE CAST(COALESCE(ms.amount, 0) AS REAL) >= ?
            """,
            (month, min_amount),
        ).fetchall()
    return conn.execute(
        f"""
        SELECT
            ms.s_date AS data_month,
            ms.source_date,
            ms.asin,
            ms.brand,
            ms.title,
            CAST(COALESCE(ms.sales, 0) AS REAL) AS sales,
            CAST(COALESCE(ms.amount, 0) AS REAL) AS amount,
            pm.*
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE ms.s_date = ?
          AND ms.source_date != '彩胶'
          {where_pending}
          AND CAST(COALESCE(ms.amount, 0) AS REAL) >= ?
        """,
        (month, min_amount),
    ).fetchall()


def field_stats(rows: list[sqlite3.Row], fields: list[str]) -> dict[str, dict[str, Any]]:
    total_asins = len(rows)
    total_sales = sum(to_float(row["sales"]) for row in rows)
    stats: dict[str, dict[str, Any]] = {}
    for field in fields:
        filled_rows = [row for row in rows if clean(row[field])]
        values: dict[str, float] = {}
        for row in filled_rows:
            value = clean(row[field])
            values[value] = values.get(value, 0) + to_float(row["sales"])
        top_values = sorted(values.items(), key=lambda item: item[1], reverse=True)[:6]
        stats[field] = {
            "field_name": field,
            "total_asins": total_asins,
            "filled_asins": len(filled_rows),
            "filled_asin_pct": pct(len(filled_rows), total_asins),
            "sales_covered": round(sum(to_float(row["sales"]) for row in filled_rows), 2),
            "sales_covered_pct": pct(sum(to_float(row["sales"]) for row in filled_rows), total_sales),
            "top_values": "；".join(f"{value}:{sales:.0f}" for value, sales in top_values),
        }
    return stats


def coverage_for_rows(rows: list[sqlite3.Row], fields: list[str]) -> dict[str, Any]:
    if not fields:
        return {
            "field_count": 0,
            "avg_cell_coverage_pct": 0.0,
            "full_asin_coverage_pct": 0.0,
            "any_asin_coverage_pct": 0.0,
            "worst_fields": "",
        }
    cells = len(rows) * len(fields)
    filled_cells = 0
    full_rows = 0
    any_rows = 0
    for row in rows:
        filled = sum(1 for field in fields if clean(row[field]))
        filled_cells += filled
        if filled == len(fields):
            full_rows += 1
        if filled:
            any_rows += 1
    stats = field_stats(rows, fields)
    worst = sorted(stats.values(), key=lambda item: item["filled_asin_pct"])[:5]
    return {
        "field_count": len(fields),
        "avg_cell_coverage_pct": pct(filled_cells, cells),
        "full_asin_coverage_pct": pct(full_rows, len(rows)),
        "any_asin_coverage_pct": pct(any_rows, len(rows)),
        "worst_fields": "；".join(f"{item['field_name']} {item['filled_asin_pct']}%" for item in worst),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    pm_columns = [row[1] for row in conn.execute("PRAGMA table_info(mid_product_master)").fetchall()]
    pm_column_set = set(pm_columns)
    config_fields_by_line = load_config_fields(pm_column_set)
    raw_fields_by_line = load_raw_fields(pm_columns)
    data_rows = fetch_rows(conn, args.month, args.min_amount, args.include_pending, args.latest_per_line)

    rows_by_line: dict[str, list[sqlite3.Row]] = {}
    for row in data_rows:
        rows_by_line.setdefault(row["source_date"], []).append(row)

    summary_rows: list[dict[str, Any]] = []
    field_rows: list[dict[str, Any]] = []
    missing_rows: list[dict[str, Any]] = []

    for source_date, rows in sorted(rows_by_line.items(), key=lambda item: sum(to_float(r["sales"]) for r in item[1]), reverse=True):
        config_fields = config_fields_by_line.get(source_date, [])
        raw_fields = raw_fields_by_line.get(source_date, [])
        config_cov = coverage_for_rows(rows, config_fields)
        raw_cov = coverage_for_rows(rows, raw_fields)
        total_sales = sum(to_float(row["sales"]) for row in rows)
        total_amount = sum(to_float(row["amount"]) for row in rows)
        summary_rows.append(
            {
                "report_month": args.month,
                "data_month": rows[0]["data_month"] if rows else "",
                "min_amount_filter": args.min_amount,
                "latest_per_line": args.latest_per_line,
                "source_date": source_date,
                "active_asin_count": len(rows),
                "active_sales": round(total_sales, 2),
                "active_amount": round(total_amount, 2),
                "config_field_count": config_cov["field_count"],
                "config_avg_cell_coverage_pct": config_cov["avg_cell_coverage_pct"],
                "config_full_asin_coverage_pct": config_cov["full_asin_coverage_pct"],
                "config_any_asin_coverage_pct": config_cov["any_asin_coverage_pct"],
                "raw_field_count": raw_cov["field_count"],
                "raw_avg_cell_coverage_pct": raw_cov["avg_cell_coverage_pct"],
                "raw_full_asin_coverage_pct": raw_cov["full_asin_coverage_pct"],
                "raw_any_asin_coverage_pct": raw_cov["any_asin_coverage_pct"],
                "worst_config_fields": config_cov["worst_fields"],
                "worst_raw_fields": raw_cov["worst_fields"],
            }
        )
        for group, fields in [("config_dimensions", config_fields), ("raw_line_fields", raw_fields)]:
            for stat in field_stats(rows, fields).values():
                field_rows.append({"source_date": source_date, "field_group": group, **stat})

        fields_for_missing = config_fields or raw_fields
        for row in rows:
            missing_config = [field for field in config_fields if not clean(row[field])]
            missing_raw = [field for field in raw_fields if not clean(row[field])]
            if missing_config or (not config_fields and missing_raw):
                missing_rows.append(
                    {
                        "report_month": args.month,
                        "data_month": row["data_month"],
                        "source_date": source_date,
                        "asin": row["asin"],
                        "brand": row["brand"] or "",
                        "sales": round(to_float(row["sales"]), 2),
                        "amount": round(to_float(row["amount"]), 2),
                        "missing_config_fields": "、".join(missing_config),
                        "missing_raw_fields": "、".join(missing_raw),
                        "missing_field_count": len(missing_config or missing_raw),
                        "title": row["title"] or "",
                    }
                )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    month_token = args.month.replace("-", "_")
    amount_token = str(args.min_amount).replace(".", "_")
    scope_token = "latest_by_line" if args.latest_per_line else month_token
    summary_path = OUT_DIR / f"non_color_product_line_tag_summary_{scope_token}_amount_ge_{amount_token}.csv"
    field_path = OUT_DIR / f"non_color_product_line_tag_field_coverage_{scope_token}_amount_ge_{amount_token}.csv"
    missing_path = OUT_DIR / f"non_color_product_line_tag_missing_asins_{scope_token}_amount_ge_{amount_token}.csv"
    manifest_path = OUT_DIR / f"non_color_product_line_tag_audit_manifest_{scope_token}_amount_ge_{amount_token}.json"
    write_csv(summary_path, summary_rows)
    write_csv(field_path, field_rows)
    write_csv(missing_path, missing_rows)
    manifest_path.write_text(
        json.dumps(
            {
                "report_month": args.month,
                "min_amount_filter": args.min_amount,
                "include_pending": args.include_pending,
                "latest_per_line": args.latest_per_line,
                "source_table": "mid_monthly_sales LEFT JOIN mid_product_master",
                "summary_rows": len(summary_rows),
                "field_rows": len(field_rows),
                "missing_rows": len(missing_rows),
                "outputs": {
                    "summary": str(summary_path),
                    "field_coverage": str(field_path),
                    "missing_asins": str(missing_path),
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"summary: {summary_path}")
    print(f"field coverage: {field_path}")
    print(f"missing asins: {missing_path}")
    print(f"manifest: {manifest_path}")
    for row in summary_rows:
        print(
            f"{row['source_date']}: ASIN {row['active_asin_count']}, "
            f"config字段覆盖 {row['config_avg_cell_coverage_pct']}%, "
            f"raw字段覆盖 {row['raw_avg_cell_coverage_pct']}%, "
            f"销售额 ${row['active_sales']:,.0f}"
        )


if __name__ == "__main__":
    main()
