from __future__ import annotations

import json
import re
import sqlite3
from html import escape
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
RESULTS_PATH = ROOT / "m1_m2_results_color_gel_asof_2026_04.json"
AUDIT_PATH = ROOT / "color_gel_standardized_audit_2026_04.json"
OUTPUT_PATH = ROOT / "bt_color_gel_business_slim_db_enum.html"
DEPLOY_OUTPUT_PATH = ROOT / "deploy" / "bt-color-gel-report" / "business_slim_db_enum.html"
STD_TABLE = "mid_color_gel_standardized_asin_monthly"
UNMAPPED = "未映射/待确认"

DIMENSIONS = [
    ("s05_price_band_standard", "价格段", "price"),
    ("s05_color_family_standard", "颜色族", "color"),
    ("s05_compliance_standard", "HEMA 状态", "hema"),
    ("s05_bottle_craft_standard", "瓶身工艺", "craft"),
    ("s05_color_count_standard", "颜色支数", "count"),
]


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def money(value: Any) -> str:
    if value is None:
        return "-"
    return f"${float(value or 0):,.2f}"


def money_short(value: Any) -> str:
    if value is None:
        return "-"
    value = float(value or 0)
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return money(value)


def num(value: Any, digits: int = 0) -> str:
    if value is None:
        return "-"
    return f"{float(value or 0):,.{digits}f}"


def pct(value: Any, signed: bool = False) -> str:
    if value is None:
        return "-"
    sign = "+" if signed and float(value) > 0 else ""
    return f"{sign}{float(value):.2f}%"


def pp(value: Any) -> str:
    if value is None:
        return "-"
    sign = "+" if float(value) > 0 else ""
    return f"{sign}{float(value):.2f}pp"


def ratio(numerator: Any, denominator: Any, multiplier: float = 1.0) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return float(numerator) * multiplier / float(denominator)


def delta(new: Any, old: Any) -> float | None:
    if new is None or old in (None, 0):
        return None
    return (float(new) - float(old)) * 100 / float(old)


def quote_identifier(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe SQL identifier: {identifier}")
    return '"' + identifier + '"'


def is_unmapped(value: Any) -> bool:
    return value is None or str(value).strip() == "" or str(value).strip() == UNMAPPED or str(value).strip() == "s04-unmapped"


def price_sort_key(value: str) -> tuple[float, str]:
    if value == "60+":
        return (60, value)
    match = re.search(r"\d+(?:\.\d+)?", value or "")
    return (float(match.group(0)) if match else 9999, value)


def product_href(asin: str, product_url: str | None = None) -> str:
    return product_url or f"https://www.amazon.com/dp/{asin}"


def get_yoy_month(s_date: str) -> str:
    year, month = s_date.split("-")
    return f"{int(year) - 1}-{month}"


def fetch_bt_profitability(conn: sqlite3.Connection, latest_month: str, yoy_month: str | None = None) -> dict[str, Any]:
    months = [latest_month, *( [yoy_month] if yoy_month else [] )]
    placeholders = ",".join("?" for _ in months)
    rows = conn.execute(
        f"""
        SELECT
            s_date,
            bt_gross_profit,
            bt_gross_margin_pct,
            bt_operation_profit,
            bt_operation_bonus_rate_pct,
            bt_ad_total_fee,
            bt_logistics_fba_fee,
            bt_logistics_inbound_fee,
            bt_purchase_cost,
            bt_return_count,
            bt_ad_spend,
            bt_promo_fee
        FROM mid_color_gel_bt_correction_factors
        WHERE s_date IN ({placeholders})
        """,
        months,
    ).fetchall()
    by_month = {row[0]: row for row in rows}
    cur = by_month.get(latest_month)
    yoy = by_month.get(yoy_month) if yoy_month else None
    if not cur:
        return {}
    return {
        "gross_profit": float(cur[1] or 0),
        "gross_margin_pct": float(cur[2]) if cur[2] is not None else None,
        "operation_profit": float(cur[3] or 0),
        "profit_rate_pct": float(cur[4]) if cur[4] is not None else None,
        "ad_total_fee": float(cur[5] or 0),
        "logistics_fba_fee": float(cur[6] or 0),
        "logistics_inbound_fee": float(cur[7] or 0),
        "purchase_cost": float(cur[8] or 0),
        "return_count": float(cur[9] or 0),
        "ad_spend": float(cur[10] or 0),
        "promo_fee": float(cur[11] or 0),
        "gross_profit_yoy": delta(cur[1], yoy[1]) if yoy else None,
        "gross_margin_yoy_pp": (float(cur[2]) - float(yoy[2])) if yoy and cur[2] is not None and yoy[2] is not None else None,
        "operation_profit_yoy": delta(cur[3], yoy[3]) if yoy else None,
        "profit_rate_yoy_pp": (float(cur[4]) - float(yoy[4])) if yoy and cur[4] is not None and yoy[4] is not None else None,
    }


def cost_rate(value: Any, sales: Any) -> float | None:
    if value is None or sales in (None, 0):
        return None
    return abs(float(value)) * 100 / float(sales)


def horizontal_operating_metrics_block(bt_profit: dict[str, Any], latest: dict[str, Any]) -> str:
    bt_sales = latest.get("bt_sales")
    bt_amount = latest.get("bt_amount")
    return f"""
        <div class="section-card">
          <h3>横向经营指标</h3>
          <div class="kpi-grid ops-grid">
            {kpi("退货率", pct(ratio(bt_profit.get("return_count"), bt_amount, 100)), f"售后数 {num(bt_profit.get('return_count'))} / BT销量")}
            {kpi("广告费比 TACoS", pct(cost_rate(bt_profit.get("ad_total_fee"), bt_sales)), f"推广费合计 {money_short(bt_profit.get('ad_total_fee'))}")}
            {kpi("FBA物流费比", pct(cost_rate(bt_profit.get("logistics_fba_fee"), bt_sales)), f"尾程 {money_short(bt_profit.get('logistics_fba_fee'))}")}
            {kpi("头程物流费比", pct(cost_rate(bt_profit.get("logistics_inbound_fee"), bt_sales)), f"头程 {money_short(bt_profit.get('logistics_inbound_fee'))}")}
            {kpi("采购费比", pct(cost_rate(bt_profit.get("purchase_cost"), bt_sales)), "仅产品成本，不含头程")}
            {kpi("运营渠道利润率", pct(bt_profit.get("profit_rate_pct")), f"利润额 {money_short(bt_profit.get('operation_profit'))}")}
            {kpi("库存周转/年", "-", "待接库存数据")}
            {kpi("断货率", "-", "待接库存数据")}
          </div>
        </div>
        """


def fetch_scalar(conn: sqlite3.Connection, sql: str, params: list[Any]) -> Any:
    row = conn.execute(sql, params).fetchone()
    return row[0] if row else None


def fetch_products(
    conn: sqlite3.Connection,
    latest_month: str,
    where_sql: str,
    params: list[Any],
    is_bt: int | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    bt_filter = "" if is_bt is None else "AND is_bt = ?"
    final_params = [latest_month, *params]
    if is_bt is not None:
        final_params.append(is_bt)
    rows = conn.execute(
        f"""
        SELECT
            asin,
            COALESCE(MAX(NULLIF(brand,'')), {'"BT"' if is_bt == 1 else "'品牌未识别'"}) AS brand,
            MAX(NULLIF(title,'')) AS title,
            MAX(NULLIF(image_url,'')) AS image_url,
            MAX(NULLIF(product_url,'')) AS product_url,
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            AVG(CASE WHEN asp > 0 THEN asp END) AS asp
        FROM {STD_TABLE}
        WHERE s_date = ?
          AND ({where_sql})
          {bt_filter}
        GROUP BY asin
        HAVING SUM(sales) > 0
        ORDER BY sales DESC
        LIMIT {int(limit)}
        """,
        final_params,
    ).fetchall()
    return [
        {
            "asin": row[0],
            "brand": row[1],
            "title": row[2],
            "image_url": row[3],
            "product_url": row[4],
            "sales": float(row[5] or 0),
            "amount": float(row[6] or 0),
            "asp": float(row[7]) if row[7] is not None else None,
        }
        for row in rows
    ]


def fetch_actual_dimension_values(conn: sqlite3.Connection, field: str, latest_month: str, include_unmapped: bool = False) -> list[dict[str, Any]]:
    qfield = quote_identifier(field)
    rows = conn.execute(
        f"""
        SELECT
            {qfield} AS value,
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            COUNT(DISTINCT asin) AS asin_count
        FROM {STD_TABLE}
        WHERE s_date = ?
        GROUP BY {qfield}
        ORDER BY sales DESC
        """,
        [latest_month],
    ).fetchall()
    values = []
    for value, sales, amount, bt_sales, asin_count in rows:
        if not include_unmapped and is_unmapped(value):
            continue
        if float(sales or 0) <= 0 and not include_unmapped:
            continue
        values.append(
            {
                "value": value if value is not None and str(value) != "" else UNMAPPED,
                "sales": float(sales or 0),
                "amount": float(amount or 0),
                "bt_sales": float(bt_sales or 0),
                "asin_count": int(asin_count or 0),
            }
        )
    if field == "s05_price_band_standard":
        values.sort(key=lambda row: price_sort_key(str(row["value"])))
    return values


def fetch_dimension_summary(
    conn: sqlite3.Connection,
    field: str,
    label: str,
    latest_month: str,
    yoy_month: str,
    total_sales: float,
    top_limit: int | None = None,
) -> list[dict[str, Any]]:
    current = fetch_actual_dimension_values(conn, field, latest_month, include_unmapped=False)
    qfield = quote_identifier(field)
    yoy = {
        row[0]: float(row[1] or 0)
        for row in conn.execute(
            f"""
            SELECT {qfield}, SUM(sales)
            FROM {STD_TABLE}
            WHERE s_date = ?
            GROUP BY {qfield}
            """,
            [yoy_month],
        ).fetchall()
    }
    rows = []
    for row in current:
        value = row["value"]
        where_sql = f"{qfield} = ?"
        params = [value]
        rows.append(
            {
                "dimension": label,
                "field": field,
                "value": value,
                "sales": row["sales"],
                "amount": row["amount"],
                "market_share_pct": ratio(row["sales"], total_sales, 100),
                "sales_yoy": delta(row["sales"], yoy.get(value)),
                "bt_share_pct": ratio(row["bt_sales"], row["sales"], 100),
                "asin_count": row["asin_count"],
                "bt_products": fetch_products(conn, latest_month, where_sql, params, 1, 1),
                "comp_products": fetch_products(conn, latest_month, where_sql, params, 0, 1),
            }
        )
    rows.sort(key=lambda item: item["sales"], reverse=True)
    return rows[:top_limit] if top_limit else rows


def fetch_segment_summaries(conn: sqlite3.Connection, latest_month: str, yoy_month: str, total_sales: float) -> list[dict[str, Any]]:
    current = conn.execute(
        f"""
        SELECT
            s04_segment_code,
            s04_segment_name,
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END) AS bt_amount,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(gross_profit, 0) ELSE 0 END) AS bt_gross_profit,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(operation_bonus_profit, 0) ELSE 0 END) AS bt_operation_profit,
            COUNT(DISTINCT asin) AS asin_count
        FROM {STD_TABLE}
        WHERE s_date = ?
        GROUP BY s04_segment_code, s04_segment_name
        ORDER BY sales DESC
        """,
        [latest_month],
    ).fetchall()
    yoy = {
        row[0]: {
            "sales": float(row[1] or 0),
            "bt_sales": float(row[2] or 0),
            "bt_gross_profit": float(row[3] or 0),
            "bt_operation_profit": float(row[4] or 0),
        }
        for row in conn.execute(
            f"""
            SELECT
                s04_segment_code,
                SUM(sales),
                SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END),
                SUM(CASE WHEN is_bt = 1 THEN COALESCE(gross_profit, 0) ELSE 0 END),
                SUM(CASE WHEN is_bt = 1 THEN COALESCE(operation_bonus_profit, 0) ELSE 0 END)
            FROM {STD_TABLE}
            WHERE s_date = ?
            GROUP BY s04_segment_code
            """,
            [yoy_month],
        ).fetchall()
    }
    output = []
    for code, name, sales, amount, bt_sales, bt_amount, bt_gross_profit, bt_operation_profit, asin_count in current:
        if is_unmapped(code) or is_unmapped(name):
            continue
        sales_f = float(sales or 0)
        bt_sales_f = float(bt_sales or 0)
        output.append(
            {
                "code": code,
                "name": name,
                "sales": sales_f,
                "amount": float(amount or 0),
                "avg_asp": ratio(sales, amount),
                "bt_sales": bt_sales_f,
                "bt_amount": float(bt_amount or 0),
                "bt_avg_asp": ratio(bt_sales, bt_amount),
                "bt_gross_profit": float(bt_gross_profit or 0),
                "bt_gross_margin_pct": ratio(bt_gross_profit, bt_sales, 100),
                "bt_operation_profit": float(bt_operation_profit or 0),
                "bt_profit_rate_pct": ratio(bt_operation_profit, bt_sales, 100),
                "market_share_pct": ratio(sales_f, total_sales, 100),
                "bt_share_pct": ratio(bt_sales_f, sales_f, 100),
                "sales_yoy": delta(sales_f, yoy.get(code, {}).get("sales")),
                "bt_sales_yoy": delta(bt_sales_f, yoy.get(code, {}).get("bt_sales")),
                "bt_gross_margin_yoy_pp": (
                    ratio(bt_gross_profit, bt_sales, 100) - ratio(yoy.get(code, {}).get("bt_gross_profit"), yoy.get(code, {}).get("bt_sales"), 100)
                    if ratio(bt_gross_profit, bt_sales, 100) is not None
                    and ratio(yoy.get(code, {}).get("bt_gross_profit"), yoy.get(code, {}).get("bt_sales"), 100) is not None
                    else None
                ),
                "bt_profit_rate_yoy_pp": (
                    ratio(bt_operation_profit, bt_sales, 100) - ratio(yoy.get(code, {}).get("bt_operation_profit"), yoy.get(code, {}).get("bt_sales"), 100)
                    if ratio(bt_operation_profit, bt_sales, 100) is not None
                    and ratio(yoy.get(code, {}).get("bt_operation_profit"), yoy.get(code, {}).get("bt_sales"), 100) is not None
                    else None
                ),
                "asin_count": int(asin_count or 0),
            }
        )
    return output


def fetch_lifecycle(conn: sqlite3.Connection, latest_month: str, segment_code: str) -> dict[str, Any]:
    month_start = f"{latest_month}-01"
    rows = conn.execute(
        f"""
        WITH first_order AS (
            SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
            FROM bt_product_dimension
            WHERE asin IS NOT NULL AND asin != ''
            GROUP BY asin
        ),
        bt_sales AS (
            SELECT
                std.asin,
                MAX(NULLIF(std.title,'')) AS title,
                MAX(NULLIF(std.product_url,'')) AS product_url,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                SUM(COALESCE(std.gross_profit, 0)) AS gross_profit,
                SUM(COALESCE(std.operation_bonus_profit, 0)) AS operation_bonus_profit,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
                fo.first_order_date,
                CASE
                    WHEN fo.first_order_date IS NULL OR fo.first_order_date = '' THEN 'unknown'
                    WHEN date(fo.first_order_date) >= date(?, '-11 months')
                     AND date(fo.first_order_date) < date(?, '+1 month') THEN 'new'
                    ELSE 'old'
                END AS lifecycle
            FROM {STD_TABLE} std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.s_date = ?
              AND std.is_bt = 1
              AND std.s04_segment_code = ?
            GROUP BY std.asin, fo.first_order_date
        )
        SELECT
            lifecycle,
            SUM(sales),
            SUM(amount),
            SUM(gross_profit),
            SUM(operation_bonus_profit),
            COUNT(DISTINCT asin),
            SUM(sales) * 1.0 / NULLIF(SUM(amount), 0),
            SUM(gross_profit) * 100.0 / NULLIF(SUM(sales), 0),
            SUM(operation_bonus_profit) * 100.0 / NULLIF(SUM(sales), 0)
        FROM bt_sales
        GROUP BY lifecycle
        """,
        [month_start, month_start, latest_month, segment_code],
    ).fetchall()
    output = {
        "new": {"sales": 0, "amount": 0, "gross_profit": 0, "operation_bonus_profit": 0, "gross_margin_pct": None, "profit_rate_pct": None, "sku_count": 0, "avg_asp": None, "top": []},
        "old": {"sales": 0, "amount": 0, "gross_profit": 0, "operation_bonus_profit": 0, "gross_margin_pct": None, "profit_rate_pct": None, "sku_count": 0, "avg_asp": None, "top": []},
        "unknown": {"sales": 0, "amount": 0, "gross_profit": 0, "operation_bonus_profit": 0, "gross_margin_pct": None, "profit_rate_pct": None, "sku_count": 0, "avg_asp": None, "top": []},
    }
    for lifecycle, sales, amount, gross_profit, operation_bonus_profit, sku_count, avg_asp, gross_margin_pct, profit_rate_pct in rows:
        output[lifecycle] = {
            "sales": float(sales or 0),
            "amount": float(amount or 0),
            "gross_profit": float(gross_profit or 0),
            "operation_bonus_profit": float(operation_bonus_profit or 0),
            "sku_count": int(sku_count or 0),
            "avg_asp": float(avg_asp) if avg_asp is not None else None,
            "gross_margin_pct": float(gross_margin_pct) if gross_margin_pct is not None else None,
            "profit_rate_pct": float(profit_rate_pct) if profit_rate_pct is not None else None,
            "top": [],
        }
    total_bt = sum(output[key]["sales"] for key in output)
    for lifecycle in output:
        output[lifecycle]["share_pct"] = ratio(output[lifecycle]["sales"], total_bt, 100)
        output[lifecycle]["top"] = fetch_lifecycle_products(conn, latest_month, segment_code, lifecycle)
    return output


def fetch_lifecycle_products(conn: sqlite3.Connection, latest_month: str, segment_code: str, lifecycle: str) -> list[dict[str, Any]]:
    month_start = f"{latest_month}-01"
    if lifecycle == "new":
        lifecycle_sql = "fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND date(fo.first_order_date) >= date(?, '-11 months') AND date(fo.first_order_date) < date(?, '+1 month')"
        lifecycle_params = [month_start, month_start]
    elif lifecycle == "old":
        lifecycle_sql = "fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND NOT (date(fo.first_order_date) >= date(?, '-11 months') AND date(fo.first_order_date) < date(?, '+1 month'))"
        lifecycle_params = [month_start, month_start]
    else:
        lifecycle_sql = "fo.first_order_date IS NULL OR fo.first_order_date = ''"
        lifecycle_params = []
    rows = conn.execute(
        f"""
        WITH first_order AS (
            SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
            FROM bt_product_dimension
            WHERE asin IS NOT NULL AND asin != ''
            GROUP BY asin
        )
        SELECT
            std.asin,
            MAX(NULLIF(std.title,'')) AS title,
            MAX(NULLIF(std.product_url,'')) AS product_url,
            SUM(std.sales) AS sales,
            SUM(std.amount) AS amount,
            AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
            MAX(fo.first_order_date) AS first_order_date
        FROM {STD_TABLE} std
        LEFT JOIN first_order fo ON std.asin = fo.asin
        WHERE std.s_date = ?
          AND std.is_bt = 1
          AND std.s04_segment_code = ?
          AND ({lifecycle_sql})
        GROUP BY std.asin
        HAVING SUM(std.sales) > 0
        ORDER BY sales DESC
        LIMIT 3
        """,
        [latest_month, segment_code, *lifecycle_params],
    ).fetchall()
    return [
        {
            "asin": row[0],
            "title": row[1],
            "product_url": row[2],
            "sales": float(row[3] or 0),
            "amount": float(row[4] or 0),
            "asp": float(row[5]) if row[5] is not None else None,
            "first_order_date": row[6],
        }
        for row in rows
    ]


def fetch_matrix(conn: sqlite3.Connection, latest_month: str, segment_code: str, row_field: str, price_field: str, baseline_bt_share: float | None) -> dict[str, Any]:
    row_values = fetch_actual_values_for_segment(conn, latest_month, segment_code, row_field)
    price_values = fetch_actual_values_for_segment(conn, latest_month, segment_code, price_field)
    if price_field == "s05_price_band_standard":
        price_values.sort(key=price_sort_key)
    rows = []
    for row_value in row_values:
        cells = []
        for price_value in price_values:
            where = f"s04_segment_code = ? AND {quote_identifier(row_field)} = ? AND {quote_identifier(price_field)} = ?"
            params = [segment_code, row_value, price_value]
            agg = conn.execute(
                f"""
                SELECT SUM(sales), SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END)
                FROM {STD_TABLE}
                WHERE s_date = ? AND ({where})
                """,
                [latest_month, *params],
            ).fetchone()
            total_sales = float(agg[0] or 0) if agg else 0
            bt_sales = float(agg[1] or 0) if agg else 0
            bt_share = ratio(bt_sales, total_sales, 100)
            if total_sales <= 0 or bt_share is None or baseline_bt_share is None:
                status = "na"
            else:
                gap = bt_share - baseline_bt_share
                status = "adv" if gap >= 10 else "weak" if gap <= -10 else "flat"
            cells.append(
                {
                    "price": price_value,
                    "total_sales": total_sales,
                    "bt_share_pct": bt_share,
                    "status": status,
                    "bt": fetch_products(conn, latest_month, where, params, 1, 1),
                    "comp": fetch_products(conn, latest_month, where, params, 0, 1),
                }
            )
        rows.append({"value": row_value, "cells": cells})
    return {"row_field": row_field, "price_field": price_field, "rows": rows, "columns": price_values}


def fetch_actual_values_for_segment(conn: sqlite3.Connection, latest_month: str, segment_code: str, field: str) -> list[str]:
    qfield = quote_identifier(field)
    rows = conn.execute(
        f"""
        SELECT {qfield}, SUM(sales) AS sales
        FROM {STD_TABLE}
        WHERE s_date = ?
          AND s04_segment_code = ?
          AND {qfield} IS NOT NULL
          AND {qfield} != ''
          AND {qfield} != ?
        GROUP BY {qfield}
        HAVING SUM(sales) > 0
        ORDER BY sales DESC
        """,
        [latest_month, segment_code, UNMAPPED],
    ).fetchall()
    values = [row[0] for row in rows if not is_unmapped(row[0])]
    if field == "s05_price_band_standard":
        values.sort(key=price_sort_key)
    return values


def fetch_unmapped_summary(conn: sqlite3.Connection, latest_month: str, total_sales: float) -> list[dict[str, Any]]:
    fields = [
        ("s04_segment_name", "胶体细分"),
        ("s05_price_band_standard", "价格段"),
        ("s05_color_family_standard", "颜色族"),
        ("s05_compliance_standard", "HEMA 状态"),
        ("s05_bottle_craft_standard", "瓶身工艺"),
        ("s05_color_count_standard", "颜色支数"),
    ]
    output = []
    for field, label in fields:
        qfield = quote_identifier(field)
        sales = fetch_scalar(
            conn,
            f"""
            SELECT SUM(sales)
            FROM {STD_TABLE}
            WHERE s_date = ?
              AND ({qfield} IS NULL OR {qfield} = '' OR {qfield} = ?)
            """,
            [latest_month, UNMAPPED],
        )
        where = f"{qfield} IS NULL OR {qfield} = '' OR {qfield} = ?"
        output.append(
            {
                "field": field,
                "label": label,
                "sales": float(sales or 0),
                "share_pct": ratio(sales or 0, total_sales, 100),
                "top": fetch_products(conn, latest_month, where, [UNMAPPED], None, 3),
            }
        )
    return output


def fetch_bt_new_asins(conn: sqlite3.Connection, latest_month: str, limit: int = 20) -> list[dict[str, Any]]:
    month_start = f"{latest_month}-01"
    rows = conn.execute(
        """
        WITH product_dim AS (
            SELECT
                asin,
                MIN(first_order_date) AS first_order_date,
                MAX(NULLIF(brand_name, '')) AS brand_name,
                MAX(NULLIF(onepage_name, '')) AS onepage_name,
                MAX(NULLIF(material_name, '')) AS material_name,
                MAX(NULLIF(main_image_url, '')) AS image_url,
                MAX(NULLIF(onepage_url, '')) AS onepage_url,
                MAX(NULLIF(new_product_tag, '')) AS new_product_tag,
                MAX(NULLIF(product_status, '')) AS product_status
            FROM bt_product_dimension
            WHERE first_type = '彩胶'
              AND asin IS NOT NULL
              AND asin != ''
              AND first_order_date IS NOT NULL
              AND first_order_date != ''
            GROUP BY asin
        )
        SELECT
            pd.asin,
            COALESCE(ms.brand, pd.brand_name, 'BT') AS brand,
            COALESCE(ms.title, pd.onepage_name, pd.material_name, pd.asin) AS title,
            COALESCE(ms.sales, 0) AS sales,
            COALESCE(ms.amount, 0) AS amount,
            COALESCE(ms.asp, 0) AS asp,
            COALESCE(ms.image_url, pd.image_url) AS image_url,
            'https://www.amazon.com/dp/' || pd.asin AS product_url,
            pd.first_order_date,
            pd.new_product_tag,
            pd.product_status,
            CASE WHEN ms.asin IS NULL THEN 0 ELSE 1 END AS has_sales_row
        FROM product_dim pd
        LEFT JOIN mid_color_gel_standardized_asin_monthly ms
          ON ms.asin = pd.asin
         AND ms.s_date = ?
         AND ms.is_bt = 1
        WHERE date(pd.first_order_date) >= date(?)
          AND date(pd.first_order_date) < date(?, '+1 month')
        ORDER BY COALESCE(ms.sales, 0) DESC, pd.first_order_date DESC, pd.asin
        LIMIT ?
        """,
        [latest_month, month_start, month_start, limit],
    ).fetchall()
    return [
        {
            "asin": row[0],
            "brand": row[1],
            "title": row[2],
            "sales": float(row[3] or 0),
            "amount": float(row[4] or 0),
            "asp": float(row[5] or 0),
            "image_url": row[6],
            "product_url": row[7],
            "first_order_date": row[8],
            "new_product_tag": row[9],
            "product_status": row[10],
            "has_sales_row": bool(row[11]),
        }
        for row in rows
    ]


def kpi(label: str, value: str, note: str = "") -> str:
    return f'<div class="kpi"><div class="k-label">{esc(label)}</div><div class="k-value">{value}</div><div class="k-note">{esc(note)}</div></div>'


def asin_link(item: dict[str, Any]) -> str:
    asin = item.get("asin") or ""
    return f'<a class="lnk" href="{esc(product_href(asin, item.get("product_url")))}" target="_blank" rel="noreferrer">{esc(asin)}</a>'


def product_card(item: dict[str, Any], rank: int, tag: str = "") -> str:
    image = item.get("image_url")
    image_html = f'<img src="{esc(image)}" alt="{esc(item.get("asin"))}" loading="lazy" onerror="this.parentElement.classList.add(\'image-failed\');this.remove();">' if image else '<span>无图</span>'
    return f"""
    <article class="product-card">
      <div class="prod-rank">#{rank}</div>
      <div class="prod-img">{image_html}</div>
      <div class="prod-copy">
        <strong>{esc(item.get("brand") or tag or "BT")}</strong>
        <p>{esc((item.get("title") or "")[:92])}</p>
        <div>{asin_link(item)} · {money_short(item.get("sales"))} · ASP {money(item.get("asp"))}</div>
      </div>
    </article>
    """


def product_grid(title: str, products: list[dict[str, Any]], tag: str = "") -> str:
    cards = "".join(product_card(item, idx, tag) for idx, item in enumerate(products[:3], 1))
    return f"""
    <div class="mini-head">{esc(title)}</div>
    <div class="product-grid">{cards or '<p class="muted">暂无产品</p>'}</div>
    """


def dimension_dictionary_html(dimension_summaries: dict[str, list[dict[str, Any]]]) -> str:
    cards = []
    for _field, label, anchor in DIMENSIONS:
        rows = dimension_summaries[label]
        chips = "".join(
            f'<a href="#attr-{anchor}" class="chip"><span>{esc(row["value"])}</span><b>{money_short(row["sales"])}</b></a>'
            for row in rows
        )
        cards.append(f'<div class="dict-card"><h3>{esc(label)}</h3><div class="chip-list">{chips or "<span class=\"muted\">暂无有效枚举</span>"}</div></div>')
    return '<section class="panel" id="dimension-index"><div class="section-tag">Dimension Index</div><h2>维度字典与跳转索引</h2><p class="section-intro">本页只列数据库实际出现的有效枚举；未映射值集中放到数据口径页。</p><div class="dict-grid">' + "".join(cards) + "</div></section>"


def dimension_table(rows: list[dict[str, Any]], label: str, anchor: str, limit: int = 12) -> str:
    body = []
    for row in rows[:limit]:
        bt = row["bt_products"][0] if row["bt_products"] else None
        comp = row["comp_products"][0] if row["comp_products"] else None
        body.append(
            f"""
            <tr>
              <td><strong>{esc(row["value"])}</strong></td>
              <td class="num">{money_short(row["sales"])}</td>
              <td class="num">{pct(row["market_share_pct"])}</td>
              <td class="num">{pct(row["sales_yoy"], True)}</td>
              <td class="num">{pct(row["bt_share_pct"])}</td>
              <td>{asin_link(bt) if bt else "-"}</td>
              <td>{(esc(comp.get("brand")) + " / " + asin_link(comp)) if comp else "-"}</td>
            </tr>
            """
        )
    detail = ""
    if len(rows) > limit:
        detail_rows = "".join(
            f'<tr><td>{esc(row["value"])}</td><td class="num">{money_short(row["sales"])}</td><td class="num">{pct(row["market_share_pct"])}</td><td class="num">{pct(row["bt_share_pct"])}</td></tr>'
            for row in rows[limit:]
        )
        detail = f'<details><summary>展开其余 {len(rows) - limit} 个枚举值</summary><table><thead><tr><th>维度值</th><th>销售额</th><th>占大盘</th><th>BT占比</th></tr></thead><tbody>{detail_rows}</tbody></table></details>'
    return f"""
    <section class="subsection" id="attr-{anchor}">
      <h3>{esc(label)}</h3>
      <table><thead><tr><th>维度值</th><th>销售额</th><th>占大盘</th><th>YoY</th><th>BT占比</th><th>BT代表ASIN</th><th>竞品代表ASIN</th></tr></thead><tbody>{''.join(body)}</tbody></table>
      {detail}
    </section>
    """


def trend_svg(rows: list[dict[str, Any]]) -> str:
    visible = rows[-18:]
    if not visible:
        return ""
    width, height = 900, 260
    pad_l, pad_r, pad_t, pad_b = 54, 42, 24, 40
    sales_max = max(float(row["total_sales"]) for row in visible) or 1
    share_max = max(float(row["bt_share_pct"]) for row in visible) or 1
    step = (width - pad_l - pad_r) / max(len(visible) - 1, 1)

    def x(i: int) -> float:
        return pad_l + i * step

    def y_sales(value: Any) -> float:
        return pad_t + (sales_max - float(value or 0)) / sales_max * (height - pad_t - pad_b)

    def y_share(value: Any) -> float:
        return pad_t + (share_max - float(value or 0)) / share_max * (height - pad_t - pad_b)

    sales_path = " ".join(("M" if i == 0 else "L") + f"{x(i):.1f},{y_sales(row['total_sales']):.1f}" for i, row in enumerate(visible))
    bt_path = " ".join(("M" if i == 0 else "L") + f"{x(i):.1f},{y_sales(row['bt_sales']):.1f}" for i, row in enumerate(visible))
    share_path = " ".join(("M" if i == 0 else "L") + f"{x(i):.1f},{y_share(row['bt_share_pct']):.1f}" for i, row in enumerate(visible))
    labels = "".join(
        f'<text x="{x(i):.1f}" y="{height - 12}" text-anchor="middle">{esc(row["s_date"])}</text>'
        for i, row in enumerate(visible)
        if i in {0, len(visible) - 1} or i % 4 == 0
    )
    grid = "".join(
        f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{pad_t + j * (height - pad_t - pad_b) / 4:.1f}" y2="{pad_t + j * (height - pad_t - pad_b) / 4:.1f}" />'
        for j in range(5)
    )
    return f"""
    <svg class="trend-svg" viewBox="0 0 {width} {height}" role="img" aria-label="销售额与BT市占趋势">
      <g class="grid">{grid}</g>
      <path class="sales-line" d="{sales_path}" />
      <path class="bt-line" d="{bt_path}" />
      <path class="share-line" d="{share_path}" />
      <g class="axis-labels">{labels}</g>
      <g class="legend">
        <circle cx="620" cy="22" r="5" class="sales-dot"/><text x="632" y="26">大盘销售额</text>
        <circle cx="720" cy="22" r="5" class="bt-dot"/><text x="732" y="26">BT销售额</text>
        <circle cx="805" cy="22" r="5" class="share-dot"/><text x="817" y="26">BT市占</text>
      </g>
    </svg>
    """


def segment_overview_table(segments: list[dict[str, Any]]) -> str:
    rows = "".join(
        f"""
        <tr>
          <td><a class="lnk" href="#segment-{esc(row["code"])}"><strong>{esc(row["name"])}</strong></a></td>
          <td class="num">{money_short(row["sales"])}</td>
          <td class="num">{pct(row["market_share_pct"])}</td>
          <td class="num">{pct(row["sales_yoy"], True)}</td>
          <td class="num">{pct(row["bt_share_pct"])}</td>
          <td class="num">{money_short(row["bt_sales"])}</td>
          <td>{segment_signal(row)}</td>
        </tr>
        """
        for row in segments
    )
    return f'<table><thead><tr><th>胶体</th><th>销售额</th><th>占大盘</th><th>YoY</th><th>BT占比</th><th>BT销售额</th><th>判断</th></tr></thead><tbody>{rows}</tbody></table>'


def segment_signal(row: dict[str, Any]) -> str:
    share = row.get("market_share_pct") or 0
    bt = row.get("bt_share_pct") or 0
    yoy = row.get("sales_yoy")
    if bt >= 50:
        return "BT优势，优先防守"
    if share >= 5 and bt <= 20:
        return "BT低配，拆竞品学习"
    if yoy is not None and yoy >= 30:
        return "增长板块，关注新品"
    return "结构板块，结合价格/属性看机会"


def lifecycle_html(lifecycle: dict[str, Any]) -> str:
    def card(key: str, title: str) -> str:
        bucket = lifecycle.get(key, {})
        products = "<br>".join(
            f'{asin_link(item)} <span class="muted">{money_short(item.get("sales"))} / ASP {money(item.get("asp"))}</span>'
            for item in bucket.get("top", [])
        ) or '<span class="muted">暂无在售 ASIN</span>'
        return f"""
        <div class="life-card {'life-new' if key == 'new' else 'life-old'}">
          <div class="life-head"><strong>{esc(title)}</strong><span>{pct(bucket.get("share_pct"))}</span></div>
          <div class="life-metrics">销额 {money_short(bucket.get("sales"))} / SKU {int(bucket.get("sku_count") or 0)} / ASP {money(bucket.get("avg_asp"))} / 利润率 {pct(bucket.get("profit_rate_pct"))} / 利润额 {money_short(bucket.get("operation_bonus_profit"))}</div>
          <div class="life-products">{products}</div>
        </div>
        """

    unknown = lifecycle.get("unknown", {})
    note = ""
    if float(unknown.get("sales") or 0) > 0:
        note = f'<p class="muted">首单日期待补：{money_short(unknown.get("sales"))} / SKU {int(unknown.get("sku_count") or 0)}，未并入新老品判断。</p>'
    return f'<div class="life-grid">{card("new", "新品（T-12M 内上架）")}{card("old", "老品（> T-12M）")}</div>{note}'


def matrix_cell(cell: dict[str, Any]) -> str:
    if cell["status"] == "na":
        return '<td class="matrix-na">-</td>'
    label = {"adv": "优势", "flat": "持平", "weak": "劣势"}[cell["status"]]
    bt = cell["bt"][0] if cell["bt"] else None
    comp = cell["comp"][0] if cell["comp"] else None
    return f"""
    <td class="matrix-cell matrix-{cell["status"]}">
      <strong>{pct(cell["bt_share_pct"])}</strong>
      <span>{label} / {money_short(cell["total_sales"])}</span>
      <em>BT {asin_link(bt) if bt else "-"}</em>
      <em>学 {(esc(comp.get("brand")) + " " + asin_link(comp)) if comp else "-"}</em>
    </td>
    """


def matrix_html(matrix: dict[str, Any], row_label: str) -> str:
    if not matrix["rows"] or not matrix["columns"]:
        return '<p class="muted">该维度暂无有效组合。</p>'
    header = "".join(f"<th>{esc(col)}</th>" for col in matrix["columns"])
    body = []
    for row in matrix["rows"]:
        body.append(f'<tr><th class="matrix-row-label">{esc(row["value"])}</th>{"".join(matrix_cell(cell) for cell in row["cells"])}</tr>')
    return f"""
    <div class="matrix-wrap">
      <table class="matrix"><thead><tr><th>{esc(row_label)} / 价格段</th>{header}</tr></thead><tbody>{''.join(body)}</tbody></table>
    </div>
    """


def segment_detail_html(conn: sqlite3.Connection, latest_month: str, segment: dict[str, Any]) -> str:
    code = segment["code"]
    where = "s04_segment_code = ?"
    params = [code]
    bt_products = fetch_products(conn, latest_month, where, params, 1, 3)
    comp_products = fetch_products(conn, latest_month, where, params, 0, 3)
    lifecycle = fetch_lifecycle(conn, latest_month, code)
    color_count_matrix = fetch_matrix(conn, latest_month, code, "s05_color_count_standard", "s05_price_band_standard", segment.get("bt_share_pct"))
    color_matrix = fetch_matrix(conn, latest_month, code, "s05_color_family_standard", "s05_price_band_standard", segment.get("bt_share_pct"))
    hema_matrix = fetch_matrix(conn, latest_month, code, "s05_compliance_standard", "s05_price_band_standard", segment.get("bt_share_pct"))
    craft_matrix = fetch_matrix(conn, latest_month, code, "s05_bottle_craft_standard", "s05_price_band_standard", segment.get("bt_share_pct"))
    return f"""
    <section class="segment-block" id="segment-{esc(code)}">
      <div class="segment-head"><h3>{esc(segment["name"])}</h3><span>占大盘 {pct(segment.get("market_share_pct"))} · BT占比 {pct(segment.get("bt_share_pct"))}</span></div>
      <div class="kpi-grid compact">
        {kpi("大盘销售额", money_short(segment.get("sales")), f"YoY {pct(segment.get('sales_yoy'), True)}")}
        {kpi("大盘 ASP", money(segment.get("avg_asp")), "按销额/销量")}
        {kpi("BT 销售额", money_short(segment.get("bt_sales")), f"YoY {pct(segment.get('bt_sales_yoy'), True)}")}
        {kpi("BT ASP", money(segment.get("bt_avg_asp")), f"利润额 {money_short(segment.get('bt_operation_profit'))}")}
        {kpi("BT 利润率", pct(segment.get("bt_profit_rate_pct")), f"YoY {pp(segment.get('bt_profit_rate_yoy_pp'))}")}
      </div>
      <div class="mini-head">BT 新品 VS 老品</div>
      {lifecycle_html(lifecycle)}
      <div class="split">
        <div>{product_grid("BT Top 3", bt_products, "BT")}</div>
        <div>{product_grid("竞品 Top 3", comp_products, "竞品")}</div>
      </div>
      <div class="mini-head">关键机会矩阵：颜色支数 × 价格段</div>
      <p class="muted">绿=BT优势 / 黄=持平 / 红=BT劣势；行列均来自数据库实际枚举。</p>
      {matrix_html(color_count_matrix, "颜色支数")}
      <details><summary>展开颜色族 / HEMA 状态 / 瓶身工艺矩阵</summary>
        <h4>颜色族 × 价格段</h4>{matrix_html(color_matrix, "颜色族")}
        <h4>HEMA 状态 × 价格段</h4>{matrix_html(hema_matrix, "HEMA 状态")}
        <h4>瓶身工艺 × 价格段</h4>{matrix_html(craft_matrix, "瓶身工艺")}
      </details>
    </section>
    """


def unmapped_html(unmapped: list[dict[str, Any]]) -> str:
    rows = []
    for row in unmapped:
        top = "<br>".join(asin_link(item) + f' <span class="muted">{money_short(item.get("sales"))}</span>' for item in row["top"]) or "-"
        rows.append(
            f"""
            <tr>
              <td>{esc(row["label"])}</td>
              <td class="num">{money_short(row["sales"])}</td>
              <td class="num">{pct(row["share_pct"])}</td>
              <td>{top}</td>
            </tr>
            """
        )
    return f'<table><thead><tr><th>字段</th><th>未映射销售额</th><th>占大盘</th><th>优先回填 ASIN</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'


def new_asin_html(rows: list[dict[str, Any]]) -> str:
    body = "".join(
        f"""
        <tr>
          <td>{esc(row.get("first_order_date"))}</td>
          <td>{asin_link(row)}</td>
          <td>{esc(row.get("brand"))}</td>
          <td class="num">{money_short(row.get("sales")) if row.get("has_sales_row") else "-"}</td>
          <td>{'已入月销表' if row.get("has_sales_row") else '未入月销表'}</td>
          <td>{esc(row.get("new_product_tag") or row.get("product_status") or "-")}</td>
          <td>{esc((row.get("title") or "")[:90])}</td>
        </tr>
        """
        for row in rows
    )
    return f'<table><thead><tr><th>首单日期</th><th>ASIN</th><th>品牌</th><th>销售额</th><th>销售状态</th><th>新品标识</th><th>标题</th></tr></thead><tbody>{body}</tbody></table>'


def nav_html(items: list[tuple[str, str]]) -> str:
    return "".join(f'<a class="nav-item" data-target="{esc(target)}">{esc(label)}</a>' for target, label in items)


def build_html() -> str:
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    latest_month = results["M2_1_month"]
    yoy_month = get_yoy_month(latest_month)
    bt_rows = results["M1_2_bt_share"]
    asp_rows = results["M1_3_asp_comparison"]
    latest = bt_rows[-1]
    previous = bt_rows[-2]
    yoy = next((row for row in bt_rows if row["s_date"] == yoy_month), None)
    asp_latest = asp_rows[-1]
    asp_yoy = next((row for row in asp_rows if row["s_date"] == yoy_month), None)
    total_sales = float(latest["total_sales"])

    conn = sqlite3.connect(DB_PATH)
    bt_profit = fetch_bt_profitability(conn, latest_month, yoy_month)
    segments = fetch_segment_summaries(conn, latest_month, yoy_month, total_sales)
    dimension_summaries = {
        label: fetch_dimension_summary(conn, field, label, latest_month, yoy_month, total_sales)
        for field, label, _anchor in DIMENSIONS
    }
    unmapped = fetch_unmapped_summary(conn, latest_month, total_sales)
    new_asins = fetch_bt_new_asins(conn, latest_month)
    segment_details = "".join(segment_detail_html(conn, latest_month, segment) for segment in segments)
    conn.close()

    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8")) if AUDIT_PATH.exists() else {"coverage": []}

    top_brands_rows = "".join(
        f"""
        <tr>
          <td class="num">{idx}</td>
          <td><strong>{esc(row["brand"])}</strong></td>
          <td class="num">{money_short(row["total_sales"])}</td>
          <td class="num">{pct(row["market_share_pct"])}</td>
          <td class="num">{num(row["total_amount"])}</td>
          <td class="num">{money(row["avg_asp"])}</td>
          <td>{'BT自身' if row.get('is_bt') else '主要竞品'}</td>
        </tr>
        """
        for idx, row in enumerate(results["M2_1_top10_brands"], 1)
    )
    top_asin_cards = "".join(product_card(item, idx, "Top ASIN") for idx, item in enumerate(results["M2_2_top10_asins"][:8], 1))
    attr_sections = "".join(dimension_table(dimension_summaries[label], label, anchor) for _field, label, anchor in DIMENSIONS)
    coverage_rows = "".join(
        f'<tr><td>{esc(row["field"])}</td><td class="num">{pct(row["coverage_pct"])}</td><td class="num">{money_short(row["mapped_sales"])}</td><td class="num">{money_short(row["unmapped_sales"])}</td></tr>'
        for row in audit.get("coverage", [])
    )

    nav_items = [
        ("overview", "大盘&BT"),
        ("competitors", "竞品&产品"),
        ("segments", "胶体细分"),
        ("attributes", "属性机会"),
        ("data-quality", "新品&数据口径"),
    ]

    css = CSS
    body = f"""
    <aside class="sidebar">
      <div class="brand"><strong>彩胶经营报告</strong><span>Business Slim · DB Enum</span></div>
      <nav>{nav_html(nav_items)}</nav>
    </aside>
    <main class="main">
      <header class="topbar"><span id="crumb-current">大盘&BT</span><b>{esc(latest_month)}</b></header>
      <section class="page hero" id="overview">
        <div class="section-tag">M1 Overview</div>
        <h1>彩胶大盘与 BT 定位</h1>
        <p>本版按数据库实际枚举生成，减少模板占位和重复表格。2026-04 彩胶销售额 {money_short(latest["total_sales"])}，BT 销额市占 {pct(latest["bt_share_pct"])}。</p>
        <div class="kpi-grid">
          {kpi("市场销售额", money_short(latest["total_sales"]), f"MoM {pct(delta(latest['total_sales'], previous['total_sales']), True)} / YoY {pct(delta(latest['total_sales'], yoy['total_sales'] if yoy else None), True)}")}
          {kpi("BT 销售额", money_short(latest["bt_sales"]), f"MoM {pct(delta(latest['bt_sales'], previous['bt_sales']), True)} / YoY {pct(delta(latest['bt_sales'], yoy['bt_sales'] if yoy else None), True)}")}
          {kpi("BT 销额市占", pct(latest["bt_share_pct"]), f"YoY {pp(latest['bt_share_pct'] - yoy['bt_share_pct'] if yoy else None)}")}
          {kpi("BT ASP", money(asp_latest["bt_avg_asp"]), f"较大盘 {pct(asp_latest['asp_premium_pct'])} / YoY {pct(delta(asp_latest['bt_avg_asp'], asp_yoy['bt_avg_asp'] if asp_yoy else None), True)}")}
          {kpi("BT 利润额", money_short(bt_profit.get("operation_profit")), f"运营渠道利润 / YoY {pct(bt_profit.get('operation_profit_yoy'), True)}")}
          {kpi("BT 利润率", pct(bt_profit.get("profit_rate_pct")), f"运营渠道利润率 / YoY {pp(bt_profit.get('profit_rate_yoy_pp'))}")}
        </div>
        {horizontal_operating_metrics_block(bt_profit, latest)}
        {trend_svg(bt_rows)}
        {dimension_dictionary_html(dimension_summaries)}
      </section>
      <section class="page" id="competitors">
        <div class="section-tag">M2 Competitors</div>
        <h2>竞品与产品榜单</h2>
        <p class="section-intro">保留品牌格局和可点击 ASIN，品牌修复等数据处理不再单独展开。</p>
        <table><thead><tr><th>排名</th><th>品牌</th><th>销售额</th><th>市占</th><th>销量</th><th>ASP</th><th>判断</th></tr></thead><tbody>{top_brands_rows}</tbody></table>
        <div class="mini-head">Top ASIN</div>
        <div class="product-grid wide">{top_asin_cards}</div>
      </section>
      <section class="page" id="segments">
        <div class="section-tag">M3 Segments</div>
        <h2>胶体细分</h2>
        <p class="section-intro">胶体值来自数据库实际 `s04_segment_code / s04_segment_name`，未映射不进入主分析。</p>
        {segment_overview_table(segments)}
        {segment_details}
      </section>
      <section class="page" id="attributes">
        <div class="section-tag">M4 Attributes</div>
        <h2>属性机会</h2>
        <p class="section-intro">价格、颜色族、HEMA 状态、瓶身工艺和颜色支数合并在一页，避免拆页重复。所有枚举均来自当前数据库实际值。</p>
        {attr_sections}
      </section>
      <section class="page" id="data-quality">
        <div class="section-tag">Data Quality</div>
        <h2>新品与数据口径</h2>
        <p class="section-intro">数据异常、未映射、缺失字段集中在这里，不干扰主分析结论。</p>
        <h3>BT 新 ASIN（按首单日期）</h3>
        {new_asin_html(new_asins)}
        <h3>未映射影响</h3>
        {unmapped_html(unmapped)}
        <h3>字段覆盖率</h3>
        <table><thead><tr><th>字段</th><th>覆盖率</th><th>已映射销售额</th><th>未映射销售额</th></tr></thead><tbody>{coverage_rows}</tbody></table>
        <div class="note"><strong>字段缺口</strong><p>当前没有 TPO、瓶身材质、广告、利润、库存、VOC 数据源；因此主分析只使用 HEMA 状态和一色一印/普通瓶身，不生成 TPO 四象限、材质矩阵或利润结论。</p></div>
      </section>
    </main>
    """
    return f"<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>彩胶经营报告 · 精简版</title><style>{css}</style></head><body><div class=\"app\">{body}</div>{SCRIPT}</body></html>"


CSS = """
:root{--bg:#f9eaf1;--surface:#fff;--sidebar:#f2dce6;--accent:#c44569;--accent-dark:#7a3550;--text:#1f2937;--muted:#68768a;--border:#e8d0d9;--green:#2f7a4f;--yellow:#9a741e;--red:#a13535}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--text);font-family:ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif;line-height:1.55}
.app{display:flex;min-height:100vh}.sidebar{position:sticky;top:0;width:230px;height:100vh;overflow:auto;background:var(--sidebar);border-right:1px solid var(--border);flex-shrink:0}.brand{padding:18px 20px;background:var(--accent);color:white}.brand strong{display:block;font-size:17px}.brand span{display:block;font-size:11px;opacity:.8;margin-top:4px}
nav{padding:12px 0}.nav-item{display:block;padding:11px 22px;color:#4b3540;text-decoration:none;font-weight:800;border-left:4px solid transparent;cursor:pointer}.nav-item:hover,.nav-item.active{background:#fff3f7;color:var(--accent-dark);border-left-color:#5fc98a}
.main{flex:1;min-width:0}.topbar{position:sticky;top:0;z-index:10;display:flex;justify-content:space-between;align-items:center;background:rgba(249,234,241,.94);backdrop-filter:blur(8px);border-bottom:1px solid var(--border);padding:12px 28px;color:var(--accent-dark);font-weight:900}
.page{max-width:1500px;margin:26px auto;padding:28px;background:var(--surface);border:1px solid var(--border);border-radius:10px;box-shadow:0 10px 28px rgba(122,53,80,.05)}.hero h1{font-size:36px;margin:0 0 10px}h2{font-size:28px;margin:0 0 10px;padding-bottom:10px;border-bottom:2px solid var(--accent)}h3{font-size:20px;margin:22px 0 10px}h4{margin:18px 0 8px}.section-tag{font-size:11px;text-transform:uppercase;letter-spacing:.12em;color:var(--accent);font-weight:900}.section-intro{color:var(--muted)}
.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:18px 0}.kpi-grid.compact{grid-template-columns:repeat(4,minmax(0,1fr))}.kpi{border:1px solid var(--border);border-radius:8px;background:#fffafc;padding:14px;min-height:94px}.k-label{color:var(--muted);font-weight:800;font-size:12px}.k-value{font-size:26px;font-weight:950;margin:8px 0 2px}.k-note{font-size:12px;color:var(--muted)}
table{width:100%;border-collapse:collapse;margin:12px 0 18px;font-size:13px}th{text-align:left;background:#fff4f8;color:#4b6078;border-bottom:2px solid var(--accent);padding:10px;white-space:nowrap}td{border-bottom:1px solid var(--border);padding:10px;vertical-align:top}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.lnk{color:#1456a6;text-decoration:none}.muted{color:var(--muted);font-size:12px}.mini-head{font-weight:950;margin:24px 0 10px;border-left:4px solid var(--accent);padding-left:10px}
.trend-svg{width:100%;height:auto;margin:12px 0 20px}.trend-svg .grid line{stroke:#ead5df}.trend-svg path{fill:none;stroke-width:4}.sales-line{stroke:#3a9b74}.bt-line{stroke:#c66b91}.share-line{stroke:#d7a77d;stroke-width:3!important}.axis-labels text,.legend text{font-size:12px;fill:#617089}.sales-dot{fill:#3a9b74}.bt-dot{fill:#c66b91}.share-dot{fill:#d7a77d}
.dict-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.dict-card{border:1px solid var(--border);border-radius:8px;padding:14px;background:#fffafc}.chip-list{display:flex;flex-wrap:wrap;gap:8px}.chip{display:inline-flex;gap:8px;align-items:center;padding:6px 9px;border:1px solid var(--border);border-radius:999px;background:white;color:var(--text);text-decoration:none}.chip b{color:var(--accent-dark);font-size:12px}
.product-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.product-grid.wide{grid-template-columns:repeat(4,minmax(0,1fr))}.product-card{position:relative;display:grid;grid-template-columns:78px minmax(0,1fr);gap:10px;border:1px solid var(--border);border-radius:8px;background:#fffafc;padding:10px}.prod-rank{position:absolute;top:8px;left:8px;color:var(--accent);font-weight:900}.prod-img{width:78px;aspect-ratio:1;border:1px dashed var(--border);border-radius:6px;background:white;display:grid;place-items:center;overflow:hidden}.prod-img img{width:100%;height:100%;object-fit:contain}.prod-img.image-failed:after{content:"无图";color:var(--muted)}.prod-copy strong{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.prod-copy p{font-size:12px;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.segment-block{margin-top:24px;border-top:3px solid var(--accent);padding-top:18px}.segment-head{display:flex;justify-content:space-between;gap:18px;align-items:center}.segment-head h3{margin:0}.segment-head span{color:var(--muted);font-weight:800}.split{display:grid;grid-template-columns:1fr 1fr;gap:16px}.life-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.life-card{border:1px solid var(--border);border-radius:8px;background:white;border-top:6px solid #777;padding:14px}.life-new{border-top-color:var(--accent)}.life-head{display:flex;justify-content:space-between;font-size:15px}.life-metrics{color:var(--muted);margin:10px 0}.life-products{border:1px dashed var(--border);background:#fff7fa;border-radius:7px;padding:10px;line-height:1.8}
.matrix-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:8px;background:white;margin:10px 0}.matrix{min-width:1100px;margin:0;table-layout:fixed}.matrix th,.matrix td{border:1px solid var(--border)}.matrix-row-label{width:180px;background:#fff4f8}.matrix-cell strong{display:block;font-size:15px}.matrix-cell span,.matrix-cell em{display:block;font-size:11px;color:#5f6570;font-style:normal}.matrix-adv{background:#edf7f0}.matrix-adv strong{color:var(--green)}.matrix-flat{background:#fff8df}.matrix-flat strong{color:var(--yellow)}.matrix-weak{background:#fff0f0}.matrix-weak strong{color:var(--red)}.matrix-na{background:#f4f1f3;color:#b7a9b0;text-align:center}
details{border:1px solid var(--border);border-radius:8px;padding:12px;margin:12px 0;background:#fffafc}summary{cursor:pointer;font-weight:900;color:var(--accent-dark)}.note{border:1px solid #e9bf5b;background:#fff8e6;border-radius:8px;padding:14px;margin-top:12px}
@media(max-width:1100px){.app{display:block}.sidebar{position:relative;width:auto;height:auto}.kpi-grid,.kpi-grid.compact,.dict-grid,.product-grid,.product-grid.wide,.split,.life-grid{grid-template-columns:1fr 1fr}}@media(max-width:720px){.page{margin:14px;padding:18px}.kpi-grid,.kpi-grid.compact,.dict-grid,.product-grid,.product-grid.wide,.split,.life-grid{grid-template-columns:1fr}}
"""


SCRIPT = """
<script>
const items = Array.from(document.querySelectorAll('.nav-item'));
const pages = Array.from(document.querySelectorAll('.page'));
const crumb = document.getElementById('crumb-current');
function setActive(id){
  let active=null;
  items.forEach(item=>{const on=item.dataset.target===id; item.classList.toggle('active',on); if(on) active=item;});
  if(active&&crumb) crumb.textContent=active.textContent.trim();
}
function currentSectionId(){
  const offset=80;
  const probe=window.scrollY+offset;
  let current=pages[0]?pages[0].id:null;
  for(const page of pages){
    const top=page.getBoundingClientRect().top+window.scrollY;
    if(top<=probe) current=page.id; else break;
  }
  return current;
}
let ticking=false;
function sync(){
  if(ticking) return;
  ticking=true;
  requestAnimationFrame(()=>{const id=currentSectionId(); if(id) setActive(id); ticking=false;});
}
items.forEach(item=>item.addEventListener('click',()=>{
  const target=document.getElementById(item.dataset.target);
  if(target){setActive(item.dataset.target); target.scrollIntoView({behavior:'smooth',block:'start'}); history.replaceState(null,'',`#${item.dataset.target}`);}
}));
window.addEventListener('scroll',sync,{passive:true});
window.addEventListener('resize',sync);
sync();
</script>
"""


def main() -> int:
    html = build_html()
    OUTPUT_PATH.write_text(html, encoding="utf-8")
    DEPLOY_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEPLOY_OUTPUT_PATH.write_text(html, encoding="utf-8")
    print(f"wrote {OUTPUT_PATH}")
    print(f"wrote {DEPLOY_OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
