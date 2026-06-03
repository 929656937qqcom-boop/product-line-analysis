from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_bt_analysis_v1_config_driven import active_analysis_line, load_config, quote_sqlite


DB_PATH = ROOT / "bt_analysis_v1.db"
RESULT_PATH = ROOT / "m3_m5_results.json"
REPORT_PATH = ROOT / "m3_m5_analysis_report.md"


def round_json(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2)
    return value


def rows_as_dicts(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    previous = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, args).fetchall()
        return [{key: round_json(row[key]) for key in row.keys()} for row in rows]
    finally:
        conn.row_factory = previous


def scalar(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def require_tables(conn: sqlite3.Connection, tables: list[str]) -> None:
    existing = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    missing = [table for table in tables if table not in existing]
    if missing:
        raise SystemExit(f"Missing required SQLite tables: {', '.join(missing)}")


def parse_month(month: str) -> tuple[int, int]:
    year, month_num = month.split("-")
    return int(year), int(month_num)


def shift_month(month: str, months: int) -> str:
    year, month_num = parse_month(month)
    idx = year * 12 + month_num - 1 + months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def color_count_number(value: Any) -> int | None:
    if value is None:
        return None
    match = re.search(r"\d+", str(value))
    return int(match.group(0)) if match else None


def color_count_band(value: Any) -> str:
    count = color_count_number(value)
    if count is None:
        return "未知"
    if count == 1:
        return "1色"
    if count <= 5:
        return "2-5色"
    if count == 6:
        return "6色"
    if count <= 12:
        return "7-12色"
    if count <= 24:
        return "13-24色"
    if count <= 36:
        return "25-36色"
    if count <= 60:
        return "37-60色"
    return "61色以上"


def color_count_band_order(band: Any) -> int:
    order = {
        "1色": 1,
        "2-5色": 2,
        "6色": 3,
        "7-12色": 4,
        "13-24色": 5,
        "25-36色": 6,
        "37-60色": 7,
        "61色以上": 8,
        "未知": 99,
    }
    return order.get(str(band), 99)


def price_range_low(value: Any) -> float:
    if value is None:
        return 999999.0
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group(0)) if match else 999999.0


def pct(part: float | int | None, whole: float | int | None) -> float | None:
    if whole in (None, 0):
        return None
    return round(float(part or 0) * 100.0 / float(whole), 2)


def get_context(conn: sqlite3.Connection, config: dict[str, Any]) -> dict[str, Any]:
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    pl = active_analysis_line(config)

    latest = scalar(
        conn,
        f"""
        SELECT MAX({quote_sqlite(core["s_date"])})
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND dimension_name = ?
          AND dimension_value = ?
        """,
        (pl["name"], labels["total_dimension"], labels["total_value"]),
    )
    if latest is None:
        raise SystemExit(f"No summary rows found for product line {pl['name']}")

    months = [
        row[0]
        for row in conn.execute(
            f"""
            SELECT {quote_sqlite(core["s_date"])}
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND dimension_value = ?
            ORDER BY {quote_sqlite(core["s_date"])}
            """,
            (pl["name"], labels["total_dimension"], labels["total_value"]),
        ).fetchall()
    ]
    latest_idx = months.index(latest)
    prev = months[latest_idx - 1] if latest_idx > 0 else None
    yoy = shift_month(latest, -12)
    yoy = yoy if yoy in months else None
    recent_13 = months[-13:]

    total_latest = rows_as_dicts(
        conn,
        f"""
        SELECT total_sales, bt_sales, total_amount, bt_amount, asin_count, bt_asin_count,
               avg_asp, bt_avg_asp,
               ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_sales_share_pct,
               ROUND(bt_amount * 100.0 / NULLIF(total_amount, 0), 2) AS bt_amount_share_pct
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND dimension_name = ?
          AND dimension_value = ?
          AND {quote_sqlite(core["s_date"])} = ?
        """,
        (pl["name"], labels["total_dimension"], labels["total_value"], latest),
    )[0]

    return {
        "product_line_name": pl["name"],
        "product_line_display": pl.get("display_name", pl["name"]),
        "source_filter": pl["source_date_filter"],
        "latest_month": latest,
        "previous_month": prev,
        "yoy_month": yoy,
        "recent_13_months": recent_13,
        "total_latest": total_latest,
    }


def dimension_latest(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension_name: str,
    limit: int = 20,
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    latest = ctx["latest_month"]
    prev = ctx["previous_month"]
    yoy = ctx["yoy_month"]

    return rows_as_dicts(
        conn,
        f"""
        WITH cur AS (
            SELECT *
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
              AND dimension_value IS NOT NULL
              AND dimension_value != ''
              AND total_sales > 0
        ),
        total AS (
            SELECT total_sales
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND dimension_value = ?
              AND {quote_sqlite(core["s_date"])} = ?
        ),
        prev AS (
            SELECT dimension_value, total_sales, bt_sales
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
        ),
        yoy AS (
            SELECT dimension_value, total_sales, bt_sales
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
        )
        SELECT
            cur.dimension_value,
            cur.total_sales,
            cur.bt_sales,
            cur.total_amount,
            cur.bt_amount,
            cur.asin_count,
            cur.bt_asin_count,
            ROUND(cur.total_sales / NULLIF(cur.total_amount, 0), 2) AS realized_asp,
            cur.avg_asp,
            cur.bt_avg_asp,
            ROUND(cur.total_sales * 100.0 / NULLIF(total.total_sales, 0), 2) AS market_share_pct,
            ROUND(cur.bt_sales * 100.0 / NULLIF(cur.total_sales, 0), 2) AS bt_sales_share_pct,
            ROUND(cur.bt_amount * 100.0 / NULLIF(cur.total_amount, 0), 2) AS bt_amount_share_pct,
            ROUND(cur.total_sales - COALESCE(prev.total_sales, 0), 2) AS mom_sales_delta,
            ROUND((cur.total_sales - prev.total_sales) * 100.0 / NULLIF(prev.total_sales, 0), 2) AS mom_sales_pct,
            ROUND(cur.total_sales - COALESCE(yoy.total_sales, 0), 2) AS yoy_sales_delta,
            ROUND((cur.total_sales - yoy.total_sales) * 100.0 / NULLIF(yoy.total_sales, 0), 2) AS yoy_sales_pct,
            ROUND(cur.bt_sales - COALESCE(yoy.bt_sales, 0), 2) AS yoy_bt_sales_delta,
            ROUND(cur.total_sales / NULLIF(cur.asin_count, 0), 2) AS sales_per_asin
        FROM cur
        CROSS JOIN total
        LEFT JOIN prev ON cur.dimension_value = prev.dimension_value
        LEFT JOIN yoy ON cur.dimension_value = yoy.dimension_value
        ORDER BY cur.total_sales DESC
        LIMIT ?
        """,
        (
            ctx["product_line_name"],
            dimension_name,
            latest,
            ctx["product_line_name"],
            labels["total_dimension"],
            labels["total_value"],
            latest,
            ctx["product_line_name"],
            dimension_name,
            prev or "__none__",
            ctx["product_line_name"],
            dimension_name,
            yoy or "__none__",
            limit,
        ),
    )


def dimension_trend(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension_name: str,
    values: list[str],
) -> list[dict[str, Any]]:
    if not values:
        return []
    g = config["global"]
    core = g["core_fields"]
    tables = g["middle_tables"]
    placeholders = ",".join("?" for _ in values)
    month_placeholders = ",".join("?" for _ in ctx["recent_13_months"])
    return rows_as_dicts(
        conn,
        f"""
        SELECT
            {quote_sqlite(core["s_date"])} AS s_date,
            dimension_value,
            total_sales,
            bt_sales,
            total_amount,
            bt_amount,
            ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_sales_share_pct
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND dimension_name = ?
          AND dimension_value IN ({placeholders})
          AND {quote_sqlite(core["s_date"])} IN ({month_placeholders})
        ORDER BY dimension_value, {quote_sqlite(core["s_date"])}
        """,
        (ctx["product_line_name"], dimension_name, *values, *ctx["recent_13_months"]),
    )


def dimension_top_asins(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension: dict[str, Any],
    values: list[str],
    limit_per_value: int = 5,
) -> list[dict[str, Any]]:
    if not values:
        return []
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    source_field = dimension["source_field"]
    if dimension["source_table"] == "info":
        value_expr = f"pm.{quote_sqlite(source_field)}"
    else:
        value_expr = f"ms.{quote_sqlite(source_field)}"

    results: list[dict[str, Any]] = []
    for value in values:
        rows = rows_as_dicts(
            conn,
            f"""
            SELECT
                ? AS dimension_name,
                ? AS dimension_value,
                ms.{quote_sqlite(core["asin"])} AS asin,
                ms.{quote_sqlite(core["brand"])} AS brand,
                ms.{quote_sqlite(core["title"])} AS title,
                ms.{quote_sqlite(derived["sales"])} AS sales,
                ms.{quote_sqlite(derived["amount"])} AS amount,
                ms.{quote_sqlite(derived["asp"])} AS asp,
                ms.{quote_sqlite(derived["is_bt"])} AS is_bt,
                COALESCE(pm.{quote_sqlite(core["image_url"])}, ms.{quote_sqlite(core["image_url"])}) AS image_url,
                COALESCE(pm.{quote_sqlite(derived["product_url"])}, 'https://www.amazon.com/dp/' || ms.{quote_sqlite(core["asin"])}) AS product_url
            FROM {quote_sqlite(tables["monthly_sales"])} ms
            LEFT JOIN {quote_sqlite(tables["product_master"])} pm
              ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
            WHERE ms.{quote_sqlite(core["source_date"])} = ?
              AND ms.{quote_sqlite(core["s_date"])} = ?
              AND {value_expr} = ?
            ORDER BY ms.{quote_sqlite(derived["sales"])} DESC
            LIMIT ?
            """,
            (dimension["name"], value, ctx["source_filter"], ctx["latest_month"], value, limit_per_value),
        )
        results.extend(rows)
    return results


def dimension_coverage(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension_names: list[str],
) -> list[dict[str, Any]]:
    if not dimension_names:
        return []
    g = config["global"]
    core = g["core_fields"]
    tables = g["middle_tables"]
    placeholders = ",".join("?" for _ in dimension_names)
    total_sales = ctx["total_latest"]["total_sales"]
    rows = rows_as_dicts(
        conn,
        f"""
        SELECT
            dimension_name,
            SUM(total_sales) AS covered_sales,
            COUNT(DISTINCT dimension_value) AS value_count
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND {quote_sqlite(core["s_date"])} = ?
          AND dimension_name IN ({placeholders})
          AND dimension_value IS NOT NULL
          AND dimension_value != ''
          AND total_sales > 0
        GROUP BY dimension_name
        ORDER BY dimension_name
        """,
        (ctx["product_line_name"], ctx["latest_month"], *dimension_names),
    )
    by_name = {row["dimension_name"]: row for row in rows}
    output = []
    for name in dimension_names:
        row = by_name.get(name, {"covered_sales": 0, "value_count": 0})
        covered = float(row.get("covered_sales") or 0)
        output.append(
            {
                "dimension_name": name,
                "covered_sales": round(covered, 2),
                "coverage_pct": pct(covered, total_sales),
                "unmapped_sales": round(float(total_sales or 0) - covered, 2),
                "value_count": row.get("value_count") or 0,
            }
        )
    return output


def growth_decomposition(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension_name: str,
    base_month: str | None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    if base_month is None:
        return []
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    latest = ctx["latest_month"]
    return rows_as_dicts(
        conn,
        f"""
        WITH cur AS (
            SELECT dimension_value, total_sales, bt_sales, total_amount, bt_amount
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
              AND dimension_value IS NOT NULL
              AND dimension_value != ''
              AND total_sales > 0
        ),
        base AS (
            SELECT dimension_value, total_sales, bt_sales, total_amount, bt_amount
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
        ),
        totals AS (
            SELECT
                cur_total.total_sales AS cur_total_sales,
                base_total.total_sales AS base_total_sales,
                cur_total.bt_sales AS cur_bt_sales,
                base_total.bt_sales AS base_bt_sales
            FROM {quote_sqlite(tables["monthly_summary"])} cur_total
            JOIN {quote_sqlite(tables["monthly_summary"])} base_total
              ON base_total.product_line_name = cur_total.product_line_name
             AND base_total.dimension_name = cur_total.dimension_name
             AND base_total.dimension_value = cur_total.dimension_value
            WHERE cur_total.product_line_name = ?
              AND cur_total.dimension_name = ?
              AND cur_total.dimension_value = ?
              AND cur_total.{quote_sqlite(core["s_date"])} = ?
              AND base_total.{quote_sqlite(core["s_date"])} = ?
        )
        SELECT
            cur.dimension_value,
            cur.total_sales AS current_sales,
            base.total_sales AS base_sales,
            ROUND(cur.total_sales - COALESCE(base.total_sales, 0), 2) AS sales_delta,
            ROUND((cur.total_sales - base.total_sales) * 100.0 / NULLIF(base.total_sales, 0), 2) AS sales_growth_pct,
            ROUND((cur.total_sales - COALESCE(base.total_sales, 0)) * 100.0 /
                  NULLIF(totals.cur_total_sales - totals.base_total_sales, 0), 2) AS delta_contribution_pct,
            ROUND(cur.total_sales * 100.0 / NULLIF(totals.cur_total_sales, 0), 2) AS current_share_pct,
            ROUND(base.total_sales * 100.0 / NULLIF(totals.base_total_sales, 0), 2) AS base_share_pct,
            ROUND(cur.total_sales * 100.0 / NULLIF(totals.cur_total_sales, 0) -
                  base.total_sales * 100.0 / NULLIF(totals.base_total_sales, 0), 2) AS share_change_pp,
            ROUND(cur.bt_sales - COALESCE(base.bt_sales, 0), 2) AS bt_sales_delta,
            ROUND((cur.bt_sales - base.bt_sales) * 100.0 / NULLIF(base.bt_sales, 0), 2) AS bt_sales_growth_pct
        FROM cur
        LEFT JOIN base ON cur.dimension_value = base.dimension_value
        CROSS JOIN totals
        ORDER BY ABS(cur.total_sales - COALESCE(base.total_sales, 0)) DESC
        LIMIT ?
        """,
        (
            ctx["product_line_name"],
            dimension_name,
            latest,
            ctx["product_line_name"],
            dimension_name,
            base_month,
            ctx["product_line_name"],
            labels["total_dimension"],
            labels["total_value"],
            latest,
            base_month,
            limit,
        ),
    )


def color_count_band_latest(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    source_filter = ctx["source_filter"]
    latest = ctx["latest_month"]
    prev = ctx["previous_month"] or "__none__"
    yoy = ctx["yoy_month"] or "__none__"
    return rows_as_dicts(
        conn,
        f"""
        WITH base_rows AS (
            SELECT
                ms.{quote_sqlite(core["s_date"])} AS s_date,
                color_count_band(pm.color_gel_quantity) AS color_count_band,
                ms.{quote_sqlite(core["asin"])} AS asin,
                ms.{quote_sqlite(derived["is_bt"])} AS is_bt,
                ms.{quote_sqlite(derived["sales"])} AS sales,
                ms.{quote_sqlite(derived["amount"])} AS amount
            FROM {quote_sqlite(tables["monthly_sales"])} ms
            LEFT JOIN {quote_sqlite(tables["product_master"])} pm
              ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
            WHERE ms.{quote_sqlite(core["source_date"])} = ?
        ),
        agg AS (
            SELECT
                s_date,
                color_count_band,
                SUM(sales) AS total_sales,
                SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
                SUM(amount) AS total_amount,
                SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END) AS bt_amount,
                COUNT(DISTINCT asin) AS asin_count,
                COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END) AS bt_asin_count
            FROM base_rows
            GROUP BY s_date, color_count_band
        ),
        cur AS (SELECT * FROM agg WHERE s_date = ?),
        prev AS (SELECT * FROM agg WHERE s_date = ?),
        yoy AS (SELECT * FROM agg WHERE s_date = ?),
        total AS (SELECT SUM(total_sales) AS total_sales FROM cur)
        SELECT
            cur.color_count_band,
            cur.total_sales,
            cur.bt_sales,
            cur.total_amount,
            cur.bt_amount,
            cur.asin_count,
            cur.bt_asin_count,
            ROUND(cur.total_sales / NULLIF(cur.total_amount, 0), 2) AS realized_asp,
            ROUND(cur.total_sales * 100.0 / NULLIF(total.total_sales, 0), 2) AS market_share_pct,
            ROUND(cur.bt_sales * 100.0 / NULLIF(cur.total_sales, 0), 2) AS bt_sales_share_pct,
            ROUND(cur.total_sales - COALESCE(prev.total_sales, 0), 2) AS mom_sales_delta,
            ROUND((cur.total_sales - prev.total_sales) * 100.0 / NULLIF(prev.total_sales, 0), 2) AS mom_sales_pct,
            ROUND(cur.total_sales - COALESCE(yoy.total_sales, 0), 2) AS yoy_sales_delta,
            ROUND((cur.total_sales - yoy.total_sales) * 100.0 / NULLIF(yoy.total_sales, 0), 2) AS yoy_sales_pct
        FROM cur
        CROSS JOIN total
        LEFT JOIN prev ON cur.color_count_band = prev.color_count_band
        LEFT JOIN yoy ON cur.color_count_band = yoy.color_count_band
        ORDER BY color_count_band_order(cur.color_count_band)
        """,
        (source_filter, latest, prev, yoy),
    )


def color_count_band_trend(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    placeholders = ",".join("?" for _ in ctx["recent_13_months"])
    return rows_as_dicts(
        conn,
        f"""
        SELECT
            ms.{quote_sqlite(core["s_date"])} AS s_date,
            color_count_band(pm.color_gel_quantity) AS color_count_band,
            SUM(ms.{quote_sqlite(derived["sales"])}) AS total_sales,
            SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["sales"])} ELSE 0 END) AS bt_sales,
            SUM(ms.{quote_sqlite(derived["amount"])}) AS total_amount,
            SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["amount"])} ELSE 0 END) AS bt_amount,
            ROUND(SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["sales"])} ELSE 0 END) * 100.0 /
                  NULLIF(SUM(ms.{quote_sqlite(derived["sales"])}), 0), 2) AS bt_sales_share_pct
        FROM {quote_sqlite(tables["monthly_sales"])} ms
        LEFT JOIN {quote_sqlite(tables["product_master"])} pm
          ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
        WHERE ms.{quote_sqlite(core["source_date"])} = ?
          AND ms.{quote_sqlite(core["s_date"])} IN ({placeholders})
        GROUP BY ms.{quote_sqlite(core["s_date"])}, color_count_band
        ORDER BY ms.{quote_sqlite(core["s_date"])}, color_count_band_order(color_count_band)
        """,
        (ctx["source_filter"], *ctx["recent_13_months"]),
    )


def top_asins_by_color_counts(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    values: list[str],
    limit_per_value: int = 8,
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    results: list[dict[str, Any]] = []
    for value in values:
        rows = rows_as_dicts(
            conn,
            f"""
            SELECT
                pm.color_gel_quantity AS color_count,
                ms.{quote_sqlite(core["asin"])} AS asin,
                ms.{quote_sqlite(core["brand"])} AS brand,
                ms.{quote_sqlite(core["title"])} AS title,
                ms.{quote_sqlite(derived["sales"])} AS sales,
                ms.{quote_sqlite(derived["amount"])} AS amount,
                ms.{quote_sqlite(derived["asp"])} AS asp,
                ms.{quote_sqlite(derived["is_bt"])} AS is_bt,
                COALESCE(pm.{quote_sqlite(core["image_url"])}, ms.{quote_sqlite(core["image_url"])}) AS image_url,
                COALESCE(pm.{quote_sqlite(derived["product_url"])}, 'https://www.amazon.com/dp/' || ms.{quote_sqlite(core["asin"])}) AS product_url
            FROM {quote_sqlite(tables["monthly_sales"])} ms
            LEFT JOIN {quote_sqlite(tables["product_master"])} pm
              ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
            WHERE ms.{quote_sqlite(core["source_date"])} = ?
              AND ms.{quote_sqlite(core["s_date"])} = ?
              AND pm.color_gel_quantity = ?
            ORDER BY ms.{quote_sqlite(derived["sales"])} DESC
            LIMIT ?
            """,
            (ctx["source_filter"], ctx["latest_month"], value, limit_per_value),
        )
        results.extend(rows)
    return results


def price_gel_type_matrix(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    return rows_as_dicts(
        conn,
        f"""
        SELECT
            ms.{quote_sqlite(derived["price_range_clean"])} AS price_range,
            pm.color_gel_category_old AS gel_type,
            SUM(ms.{quote_sqlite(derived["sales"])}) AS total_sales,
            SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["sales"])} ELSE 0 END) AS bt_sales,
            SUM(ms.{quote_sqlite(derived["amount"])}) AS total_amount,
            COUNT(DISTINCT ms.{quote_sqlite(core["asin"])}) AS asin_count,
            ROUND(SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["sales"])} ELSE 0 END) * 100.0 /
                  NULLIF(SUM(ms.{quote_sqlite(derived["sales"])}), 0), 2) AS bt_sales_share_pct
        FROM {quote_sqlite(tables["monthly_sales"])} ms
        LEFT JOIN {quote_sqlite(tables["product_master"])} pm
          ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
        WHERE ms.{quote_sqlite(core["source_date"])} = ?
          AND ms.{quote_sqlite(core["s_date"])} = ?
          AND ms.{quote_sqlite(derived["price_range_clean"])} IS NOT NULL
          AND ms.{quote_sqlite(derived["price_range_clean"])} != ''
          AND pm.color_gel_category_old IS NOT NULL
          AND pm.color_gel_category_old != ''
        GROUP BY price_range, gel_type
        ORDER BY price_range_low(price_range), total_sales DESC
        """,
        (ctx["source_filter"], ctx["latest_month"]),
    )


def build_m3(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
) -> dict[str, Any]:
    pl = active_analysis_line(config)
    dimensions = pl.get("dimensions", [])
    latest_by_dimension: dict[str, list[dict[str, Any]]] = {}
    trends: dict[str, list[dict[str, Any]]] = {}
    top_asins: dict[str, list[dict[str, Any]]] = {}
    gap_segments: list[dict[str, Any]] = []
    market_bt_share = ctx["total_latest"].get("bt_sales_share_pct") or 0
    dimension_names = [dim["name"] for dim in dimensions]

    for dim in dimensions:
        latest_rows = dimension_latest(conn, config, ctx, dim["name"], limit=20)
        latest_by_dimension[dim["name"]] = latest_rows
        trend_values = [str(row["dimension_value"]) for row in latest_rows[:8]]
        trends[dim["name"]] = dimension_trend(conn, config, ctx, dim["name"], trend_values)

        top_values = [str(row["dimension_value"]) for row in latest_rows[:3]]
        if dim["source_table"] in {"info", "sales"}:
            top_asins[dim["name"]] = dimension_top_asins(conn, config, ctx, dim, top_values)

        for row in latest_rows:
            share = row.get("market_share_pct") or 0
            bt_share = row.get("bt_sales_share_pct") or 0
            gap = max(market_bt_share - bt_share, 0)
            if share >= 1 and gap > 0:
                item = {
                    "dimension_name": dim["name"],
                    "dimension_value": row["dimension_value"],
                    "total_sales": row["total_sales"],
                    "market_share_pct": share,
                    "bt_sales_share_pct": bt_share,
                    "bt_share_gap_pp": round(gap, 2),
                    "yoy_sales_pct": row.get("yoy_sales_pct"),
                    "gap_sales_at_market_share": round((row.get("total_sales") or 0) * gap / 100.0, 2),
                }
                gap_segments.append(item)

    gap_segments.sort(key=lambda item: item["gap_sales_at_market_share"], reverse=True)
    return {
        "M3_0_dimension_coverage_latest": dimension_coverage(conn, config, ctx, dimension_names),
        "M3_1_latest_by_dimension": latest_by_dimension,
        "M3_2_trend_13m_by_dimension": trends,
        "M3_3_bt_gap_segments": gap_segments[:25],
        "M3_4_top_asins_by_dimension": top_asins,
    }


def build_m4(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
) -> dict[str, Any]:
    latest_exact = dimension_latest(conn, config, ctx, "color_count", limit=30)
    top_counts = [str(row["dimension_value"]) for row in latest_exact[:8]]
    return {
        "M4_1_color_count_latest": latest_exact,
        "M4_2_color_count_band_latest": color_count_band_latest(conn, config, ctx),
        "M4_3_color_count_band_trend_13m": color_count_band_trend(conn, config, ctx),
        "M4_4_top_asins_by_key_color_count": top_asins_by_color_counts(conn, config, ctx, top_counts),
    }


def build_m5(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
) -> dict[str, Any]:
    price_latest = dimension_latest(conn, config, ctx, "price_range", limit=20)
    price_values = [str(row["dimension_value"]) for row in sorted(price_latest, key=lambda row: price_range_low(row["dimension_value"]))]
    return {
        "M5_1_price_range_latest": price_latest,
        "M5_2_price_range_trend_13m": dimension_trend(conn, config, ctx, "price_range", price_values),
        "M5_3_price_range_yoy_growth_decomposition": growth_decomposition(
            conn, config, ctx, "price_range", ctx["yoy_month"], limit=20
        ),
        "M5_4_price_range_mom_growth_decomposition": growth_decomposition(
            conn, config, ctx, "price_range", ctx["previous_month"], limit=20
        ),
        "M5_5_price_x_gel_type_latest": price_gel_type_matrix(conn, config, ctx),
    }


def fmt_num(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.0f}"


def fmt_pct(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):.2f}%"


def markdown_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]], limit: int = 10) -> list[str]:
    lines = []
    lines.append("| " + " | ".join(title for title, _ in columns) + " |")
    lines.append("|" + "|".join("---" for _ in columns) + "|")
    for row in rows[:limit]:
        values = []
        for _, key in columns:
            value = row.get(key)
            if key.endswith("_pct") or key.endswith("_pp"):
                values.append(fmt_pct(value))
            elif key.endswith("_sales") or key.endswith("_delta") or key in {"total_sales", "bt_sales", "current_sales", "base_sales"}:
                values.append(fmt_num(value))
            else:
                values.append(str(value) if value is not None else "-")
        lines.append("| " + " | ".join(values) + " |")
    return lines


def write_report(results: dict[str, Any]) -> None:
    ctx = results["context"]
    lines = [
        "# 彩胶竞品分析 Step 2：M3/M4/M5",
        "",
        f"- 最新数据月：{ctx['latest_month']}（当前日期为 2026-05-14，若源表按自然月结算，2026-05 可能仍是月中数据）",
        f"- 对比月：环比 {ctx['previous_month'] or '-'}；同比 {ctx['yoy_month'] or '-'}",
        f"- 最新月彩胶销额：{fmt_num(ctx['total_latest']['total_sales'])}",
        f"- 最新月 BT 销额占比：{fmt_pct(ctx['total_latest']['bt_sales_share_pct'])}",
        "",
        "## M3 维度细分",
        "",
        "### 最新月维度覆盖率",
    ]
    lines.extend(
        markdown_table(
            results["M3"]["M3_0_dimension_coverage_latest"],
            [
                ("维度", "dimension_name"),
                ("已映射销额", "covered_sales"),
                ("覆盖率", "coverage_pct"),
                ("未映射销额", "unmapped_sales"),
                ("值数量", "value_count"),
            ],
            limit=20,
        )
    )
    lines.append("")

    for dim_name in ["gel_type", "color_family", "color_count", "price_range", "hema_free", "one_color_print"]:
        rows = results["M3"]["M3_1_latest_by_dimension"].get(dim_name, [])
        if not rows:
            continue
        lines.append(f"### {dim_name}")
        lines.extend(
            markdown_table(
                rows,
                [
                    ("维度值", "dimension_value"),
                    ("销额", "total_sales"),
                    ("市场占比", "market_share_pct"),
                    ("BT占比", "bt_sales_share_pct"),
                    ("同比", "yoy_sales_pct"),
                    ("环比", "mom_sales_pct"),
                    ("ASIN数", "asin_count"),
                ],
                limit=8,
            )
        )
        lines.append("")

    lines.extend(
        [
            "## M4 颜色支数专项",
            "",
            "### 精确支数 Top",
        ]
    )
    lines.extend(
        markdown_table(
            results["M4"]["M4_1_color_count_latest"],
            [
                ("支数", "dimension_value"),
                ("销额", "total_sales"),
                ("市场占比", "market_share_pct"),
                ("BT占比", "bt_sales_share_pct"),
                ("同比", "yoy_sales_pct"),
                ("环比", "mom_sales_pct"),
            ],
            limit=12,
        )
    )
    lines.extend(["", "### 支数带", ""])
    lines.extend(
        markdown_table(
            results["M4"]["M4_2_color_count_band_latest"],
            [
                ("支数带", "color_count_band"),
                ("销额", "total_sales"),
                ("市场占比", "market_share_pct"),
                ("BT占比", "bt_sales_share_pct"),
                ("同比", "yoy_sales_pct"),
                ("环比", "mom_sales_pct"),
            ],
            limit=20,
        )
    )

    lines.extend(["", "## M5 价格分析", "", "### 价格段现状", ""])
    lines.extend(
        markdown_table(
            results["M5"]["M5_1_price_range_latest"],
            [
                ("价格段", "dimension_value"),
                ("销额", "total_sales"),
                ("市场占比", "market_share_pct"),
                ("BT占比", "bt_sales_share_pct"),
                ("同比", "yoy_sales_pct"),
                ("环比", "mom_sales_pct"),
            ],
            limit=12,
        )
    )
    lines.extend(["", "### 价格段同比增长拆解", ""])
    lines.extend(
        markdown_table(
            results["M5"]["M5_3_price_range_yoy_growth_decomposition"],
            [
                ("价格段", "dimension_value"),
                ("当前销额", "current_sales"),
                ("基期销额", "base_sales"),
                ("增量", "sales_delta"),
                ("增量贡献", "delta_contribution_pct"),
                ("份额变化", "share_change_pp"),
                ("BT增量", "bt_sales_delta"),
            ],
            limit=12,
        )
    )
    lines.extend(["", "## BT 缺口段", ""])
    lines.extend(
        markdown_table(
            results["M3"]["M3_3_bt_gap_segments"],
            [
                ("维度", "dimension_name"),
                ("维度值", "dimension_value"),
                ("销额", "total_sales"),
                ("市场占比", "market_share_pct"),
                ("BT占比", "bt_sales_share_pct"),
                ("BT差距pp", "bt_share_gap_pp"),
                ("差距销额", "gap_sales_at_market_share"),
            ],
            limit=15,
        )
    )
    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    config = load_config()
    g = config["global"]
    tables = g["middle_tables"]
    conn = sqlite3.connect(DB_PATH)
    conn.create_function("color_count_band", 1, color_count_band)
    conn.create_function("color_count_band_order", 1, color_count_band_order)
    conn.create_function("price_range_low", 1, price_range_low)
    require_tables(conn, [tables["product_master"], tables["monthly_sales"], tables["monthly_summary"]])

    ctx = get_context(conn, config)
    results = {
        "context": ctx,
        "M3": build_m3(conn, config, ctx),
        "M4": build_m4(conn, config, ctx),
        "M5": build_m5(conn, config, ctx),
    }

    RESULT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(results)
    conn.close()

    print(f"Step 2 complete for {ctx['product_line_name']} / {ctx['latest_month']}")
    print(f"wrote {RESULT_PATH}")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
