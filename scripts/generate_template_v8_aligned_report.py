from __future__ import annotations

import json
import re
import sqlite3
import sys
import csv
from datetime import date, timedelta
from html import escape
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_bt_html_report import (  # noqa: E402
    fetch_attribute_combo_opportunities,
    fetch_attribute_dimension_summary,
    fetch_gel_hierarchy_color_count_distribution,
    fetch_gel_hierarchy_competition,
    fetch_gel_hierarchy_price_distribution,
    fetch_gel_hierarchy_product_benchmarks,
    sales_share_combo_chart,
)


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
RESULTS_PATH = ROOT / "m1_m2_results_color_gel_asof_2026_04.json"
OUTPUT_PATH = ROOT / "bt_color_gel_template_v8_aligned.html"
DEPLOY_OUTPUT_PATH = ROOT / "deploy" / "bt-color-gel-report" / "template_v8_aligned.html"
DEPLOY_INDEX_PATH = ROOT / "deploy" / "bt-color-gel-report" / "index.html"
METRIC_DEFINITIONS_PATH = ROOT / "bt_metric_definitions.json"
ORDER_REPURCHASE_DIR = ROOT / "outputs" / "order_repurchase"
COMBO_CSV_NAME = "color_gel_6d_combinations_2026_04.csv"
KEYWORD_CATEGORY_CSV_NAME = "keyword_category_rules.csv"
REDUNDANT_SKU_TABLE = "mid_bt_inventory_redundant_sku_30d"
COLOR_GEL_STD_TABLE = "mid_color_gel_standardized_asin_monthly"
REVIEW_EXPORT_DIR = (
    Path("C:/Users/it/PycharmProjects/PythonProject1") / "周度报告_精简候选" / "data" / "export"
)
REVIEW_MANIFEST_PATH = REVIEW_EXPORT_DIR / "review_tagged_manifest.json"
REVIEW_LEVEL_PATH = REVIEW_EXPORT_DIR / "review_level_latest.csv"
PROBLEM_POINT_PATH = REVIEW_EXPORT_DIR / "problem_point_latest.csv"
REVIEW_SCHEMA_VERSION = "review_tagged_export_v2"
POSITIVE_MANIFEST_PATH = REVIEW_EXPORT_DIR / "positive_review_tagged_manifest.json"
POSITIVE_REVIEW_LEVEL_PATH = REVIEW_EXPORT_DIR / "positive_review_level_latest.csv"
POSITIVE_SELLING_POINT_PATH = REVIEW_EXPORT_DIR / "positive_selling_point_latest.csv"
POSITIVE_SCHEMA_VERSION = "positive_review_tagged_export_v1"
SEGMENT_ORDER = ["纯色", "猫眼", "闪粉", "螺纹", "夜光", "温变", "透色", "混合套组", "未映射/待确认"]
VALID_ATTR_ROW_FILTER = """
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
"""


def load_kpi_tooltips() -> dict[str, str]:
    if not METRIC_DEFINITIONS_PATH.exists():
        return {}
    try:
        data = json.loads(METRIC_DEFINITIONS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return {str(k): str(v) for k, v in data.get("html_kpi_tooltips", {}).items()}


KPI_TOOLTIPS = load_kpi_tooltips()


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def money(value: Any) -> str:
    return f"${float(value or 0):,.2f}"


def money_short(value: Any) -> str:
    value = float(value or 0)
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return money(value)


def num(value: Any, digits: int = 0) -> str:
    return f"{float(value or 0):,.{digits}f}"


def as_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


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


def get_yoy(rows: list[dict[str, Any]], s_date: str) -> dict[str, Any] | None:
    year, month = s_date.split("-")
    target = f"{int(year) - 1}-{month}"
    return next((row for row in rows if row["s_date"] == target), None)


def table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND name=? LIMIT 1",
            (table_name,),
        ).fetchone()
        is not None
    )


def temp_table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_temp_master WHERE type IN ('table', 'view') AND name=? LIMIT 1",
            (table_name,),
        ).fetchone()
        is not None
    )


def table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    if not table_exists(conn, table_name):
        return set()
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def fetch_inventory_turnover(conn: sqlite3.Connection, latest_month: str) -> dict[str, Any]:
    if not table_exists(conn, "mid_bt_inventory_turnover_monthly"):
        return {
            "inventory_turnover": None,
            "inventory_note": "待接库存数据",
            "inventory_gap": "库存",
        }
    columns = {
        row[1]
        for row in conn.execute("PRAGMA table_info(mid_bt_inventory_turnover_monthly)").fetchall()
    }
    if "annual_inventory_turnover" in columns:
        stale_selects = ",\n                ".join(
            name if name in columns else f"NULL AS {name}"
            for name in [
                "avg_fba_stale_90_plus_qty",
                "avg_fba_stale_180_plus_qty",
                "avg_fba_stale_270_plus_qty",
                "avg_fba_stale_365_plus_qty",
                "fba_stale_90_plus_rate_pct",
                "fba_stale_180_plus_rate_pct",
                "fba_stale_270_plus_rate_pct",
                "fba_stale_365_plus_rate_pct",
            ]
        )
        row = conn.execute(
            f"""
            SELECT
                inventory_scope,
                profit_snapshot_etl,
                inventory_days,
                inventory_snapshot_start,
                inventory_snapshot_end,
                net_sales_out_cost,
                avg_inventory_cost,
                cost_qty_coverage_pct,
                monthly_turnover,
                annual_inventory_turnover,
                annual_turnover_days,
                monthly_turnover_days,
                avg_inventory_qty,
                note,
                {stale_selects}
            FROM mid_bt_inventory_turnover_monthly
            WHERE report_month = ?
            LIMIT 1
            """,
            (latest_month,),
        ).fetchone()
        if not row:
            return {
                "inventory_turnover": None,
                "inventory_note": "待接库存数据",
                "inventory_gap": "库存",
            }
        note = f"日均库存成本 {money_short(row[6])} / 出库成本 {money_short(row[5])}"
        return {
            "inventory_turnover": float(row[9]) if row[9] is not None else None,
            "inventory_note": note,
            "inventory_gap": "无",
            "inventory_advice": f"库存快照 {str(row[3])[:10]}~{str(row[4])[:10]}，成本覆盖 {pct(row[7])}",
            "inventory_scope": row[0],
            "inventory_profit_snapshot_etl": row[1],
            "inventory_days": int(row[2] or 0),
            "net_sales_out_cost": float(row[5] or 0),
            "avg_inventory_cost": float(row[6] or 0),
            "cost_qty_coverage_pct": float(row[7]) if row[7] is not None else None,
            "monthly_turnover": float(row[8]) if row[8] is not None else None,
            "annual_inventory_turnover": float(row[9]) if row[9] is not None else None,
            "annual_turnover_days": float(row[10]) if row[10] is not None else None,
            "monthly_turnover_days": float(row[11]) if row[11] is not None else None,
            "avg_inventory_qty": float(row[12] or 0),
            "inventory_definition_note": row[13],
            "avg_fba_stale_90_plus_qty": float(row[14]) if row[14] is not None else None,
            "avg_fba_stale_180_plus_qty": float(row[15]) if row[15] is not None else None,
            "avg_fba_stale_270_plus_qty": float(row[16]) if row[16] is not None else None,
            "avg_fba_stale_365_plus_qty": float(row[17]) if row[17] is not None else None,
            "fba_stale_90_plus_rate_pct": float(row[18]) if row[18] is not None else None,
            "fba_stale_180_plus_rate_pct": float(row[19]) if row[19] is not None else None,
            "fba_stale_270_plus_rate_pct": float(row[20]) if row[20] is not None else None,
            "fba_stale_365_plus_rate_pct": float(row[21]) if row[21] is not None else None,
        }
    row = conn.execute(
        """
        SELECT
            plan_window_start,
            plan_window_end,
            plan_snapshot_etl,
            inventory_snapshot_etl,
            latest_available_inventory_etl,
            inventory_snapshot_available,
            plan_asin_count,
            inventory_asin_count,
            matched_asin_count,
            plan_qty_6m,
            annual_inventory_qty,
            sales_inventory_qty,
            inventory_turnover
        FROM mid_bt_inventory_turnover_monthly
        WHERE report_month = ?
        LIMIT 1
        """,
        (latest_month,),
    ).fetchone()
    if not row:
        return {
            "inventory_turnover": None,
            "inventory_note": "待接库存数据",
            "inventory_gap": "库存",
        }
    available = bool(row[5])
    if available:
        note = f"年库存 {num(row[10])} / 销售库存 {num(row[11])}"
        gap = "无"
        advice = f"库存快照 {str(row[3])[:10]}"
    else:
        note = f"{latest_month} 无库存快照"
        gap = "目标月库存快照"
        latest_available = str(row[4])[:10] if row[4] else "-"
        advice = f"库存表最新可见快照 {latest_available}，不代替目标月"
    return {
        "inventory_turnover": float(row[12]) if row[12] is not None else None,
        "inventory_note": note,
        "inventory_gap": gap,
        "inventory_advice": advice,
        "inventory_plan_window": f"{row[0]}~{row[1]}",
        "inventory_plan_snapshot_etl": row[2],
        "inventory_snapshot_etl": row[3],
        "latest_available_inventory_etl": row[4],
        "inventory_snapshot_available": available,
        "inventory_plan_asin_count": int(row[6] or 0),
        "inventory_asin_count": int(row[7] or 0),
        "inventory_matched_asin_count": int(row[8] or 0),
        "inventory_plan_qty_6m": float(row[9] or 0),
        "annual_inventory_qty": float(row[10] or 0),
        "sales_inventory_qty": float(row[11]) if row[11] is not None else None,
    }


def fetch_bt_profitability(
    conn: sqlite3.Connection,
    latest_month: str,
    previous_month: str | None = None,
    yoy_month: str | None = None,
) -> dict[str, Any]:
    months = list(dict.fromkeys([m for m in [latest_month, previous_month, yoy_month] if m]))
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
    prev = by_month.get(previous_month) if previous_month else None
    yoy = by_month.get(yoy_month) if yoy_month else None
    if not cur:
        return {}

    def row_metrics(row: sqlite3.Row | tuple[Any, ...]) -> dict[str, Any]:
        return {
            "gross_profit": float(row[1] or 0),
            "gross_margin_pct": float(row[2]) if row[2] is not None else None,
            "operation_profit": float(row[3] or 0),
            "profit_rate_pct": float(row[4]) if row[4] is not None else None,
            "ad_total_fee": float(row[5] or 0),
            "logistics_fba_fee": float(row[6] or 0),
            "logistics_inbound_fee": float(row[7] or 0),
            "purchase_cost": float(row[8] or 0),
            "return_count": float(row[9] or 0),
            "ad_spend": float(row[10] or 0),
            "promo_fee": float(row[11] or 0),
        }

    result = {
        **row_metrics(cur),
        "gross_profit_yoy": delta(cur[1], yoy[1]) if yoy else None,
        "gross_margin_yoy_pp": (float(cur[2]) - float(yoy[2])) if yoy and cur[2] is not None and yoy[2] is not None else None,
        "operation_profit_yoy": delta(cur[3], yoy[3]) if yoy else None,
        "profit_rate_yoy_pp": (float(cur[4]) - float(yoy[4])) if yoy and cur[4] is not None and yoy[4] is not None else None,
    }
    if prev:
        result["previous"] = row_metrics(prev)
    inventory = fetch_inventory_turnover(conn, latest_month)
    result.update(inventory)
    if previous_month:
        prev_inventory = fetch_inventory_turnover(conn, previous_month)
        result["previous_inventory"] = prev_inventory
        result["inventory_turnover_mom"] = delta(inventory.get("inventory_turnover"), prev_inventory.get("inventory_turnover"))
    return result


def cost_rate(value: Any, sales: Any) -> float | None:
    if value is None or sales in (None, 0):
        return None
    return abs(float(value)) * 100 / float(sales)


def roic_pct(bt_profit: dict[str, Any] | None) -> float | None:
    if not bt_profit:
        return None
    profit_rate = bt_profit.get("profit_rate_pct")
    turnover = bt_profit.get("inventory_turnover")
    if profit_rate is None or turnover is None:
        return None
    return float(profit_rate) * float(turnover)


def stale_inventory_lines(bt_profit: dict[str, Any]) -> str:
    rows = [
        ("90+", "avg_fba_stale_90_plus_qty", "fba_stale_90_plus_rate_pct"),
        ("180+", "avg_fba_stale_180_plus_qty", "fba_stale_180_plus_rate_pct"),
        ("270+", "avg_fba_stale_270_plus_qty", "fba_stale_270_plus_rate_pct"),
        ("365+", "avg_fba_stale_365_plus_qty", "fba_stale_365_plus_rate_pct"),
    ]
    lines = []
    for label, qty_key, rate_key in rows:
        qty = bt_profit.get(qty_key)
        rate = bt_profit.get(rate_key)
        if qty is not None:
            lines.append(f"{label} {num(qty)} ({pct(rate)})")
    return "<br>".join(lines) if lines else "-"


def horizontal_operating_metrics_block(
    bt_profit: dict[str, Any],
    latest: dict[str, Any],
    ads_keyword: dict[str, Any],
) -> str:
    bt_sales = latest.get("bt_sales")
    bt_amount = latest.get("bt_amount")
    ads = (ads_keyword or {}).get("ads") or {}
    inventory_turnover = bt_profit.get("inventory_turnover")
    roic = roic_pct(bt_profit)
    return f"""
            <h3>横向经营指标</h3>
            <div class="kpi-grid ops-grid">
              {kpi("退货率", pct(ratio(bt_profit.get("return_count"), bt_amount, 100)), f"售后数 {num(bt_profit.get('return_count'))} / BT 销量")}
              {kpi("站内广告 TACoS", pct(cost_rate(ads.get("ad_spend"), ads.get("total_sales"))), f"广告月表销售额 {money_short(ads.get('total_sales'))}")}
              {kpi("FBA尾程费比", pct(cost_rate(bt_profit.get("logistics_fba_fee"), bt_sales)), f"尾程 {money_short(bt_profit.get('logistics_fba_fee'))}")}
              {kpi("头程物流费比", pct(cost_rate(bt_profit.get("logistics_inbound_fee"), bt_sales)), f"头程 {money_short(bt_profit.get('logistics_inbound_fee'))}")}
              {kpi("采购费比", pct(cost_rate(bt_profit.get("purchase_cost"), bt_sales)), "仅产品成本，不含头程")}
              {kpi("运营渠道利润率", pct(bt_profit.get("profit_rate_pct")), f"运营渠道利润额 {money_short(bt_profit.get('operation_profit'))}")}
              {kpi("库存周转/年", num(inventory_turnover, 2) if inventory_turnover is not None else "-", bt_profit.get("inventory_note", "待接库存数据"))}
              {kpi("冗余库存", num(bt_profit.get("avg_fba_stale_90_plus_qty")) if bt_profit.get("avg_fba_stale_90_plus_qty") is not None else "-", f"FBA90+合计，占FBA可用 {pct(bt_profit.get('fba_stale_90_plus_rate_pct'))}")}
              {kpi("FBA 180+库龄", num(bt_profit.get("avg_fba_stale_180_plus_qty")) if bt_profit.get("avg_fba_stale_180_plus_qty") is not None else "-", f"占FBA可用 {pct(bt_profit.get('fba_stale_180_plus_rate_pct'))}")}
              {kpi("FBA 270+库龄", num(bt_profit.get("avg_fba_stale_270_plus_qty")) if bt_profit.get("avg_fba_stale_270_plus_qty") is not None else "-", f"占FBA可用 {pct(bt_profit.get('fba_stale_270_plus_rate_pct'))}")}
              {kpi("FBA 365+库龄", num(bt_profit.get("avg_fba_stale_365_plus_qty")) if bt_profit.get("avg_fba_stale_365_plus_qty") is not None else "-", f"占FBA可用 {pct(bt_profit.get('fba_stale_365_plus_rate_pct'))}")}
              {kpi("ROIC", pct(roic), f"运营渠道利润率 {pct(bt_profit.get('profit_rate_pct'))} × 周转 {num(inventory_turnover, 2) if inventory_turnover is not None else '-'}")}
            </div>
            """


def redundant_sku_csv_name(latest_month: str) -> str:
    return f"inventory_redundant_sku_{latest_month.replace('-', '_')}.csv"


def month_start_date(month: str) -> date:
    year, month_num = month.split("-")
    return date(int(year), int(month_num), 1)


def add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    return date(value.year + month_index // 12, month_index % 12 + 1, 1)


def redundant_order_window_note(latest_month: str, days: int = 30) -> str:
    month_start = month_start_date(latest_month)
    month_end = add_months(month_start, 1)
    start_date = max(month_start, month_end - timedelta(days=days))
    end_inclusive = month_end - timedelta(days=1)
    return (
        f"近{days}日订单窗口：{start_date.isoformat()} 至 {end_inclusive.isoformat()}；"
        f"SQL 口径为 purchaseDateLocal >= {start_date.isoformat()} 且 < {month_end.isoformat()}，"
        "仅保留 US 彩胶有效订单状态 Shipped/Pending/Unshipped/PendingAvailability/PartiallyShipped，"
        "剔除取消、退货、换货订单。"
    )


def normalize_inventory_season(value: Any) -> str:
    raw = "" if value is None else str(value).strip()
    if not raw or raw.lower() in {"none", "nan", "null"}:
        return "未映射/待确认"
    return raw


def fetch_inventory_season_map(rows: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    valid_asins = sorted({str(row.get("ASIN") or "").strip() for row in rows if str(row.get("ASIN") or "").strip()})
    if not valid_asins or not DB_PATH.exists():
        return {}
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        season_map: dict[tuple[str, str], str] = {}
        asin_fallback: dict[str, str] = {}
        season_dim_cols = table_columns(conn, "bt_product_dimension_season")
        if "sales_season" in season_dim_cols:
            key_cols = [
                "asin",
                "msku" if "msku" in season_dim_cols else "NULL AS msku",
                "warehouse_sku" if "warehouse_sku" in season_dim_cols else "NULL AS warehouse_sku",
                "sales_season",
                "refreshed_at" if "refreshed_at" in season_dim_cols else "NULL AS refreshed_at",
            ]
            for idx in range(0, len(valid_asins), 800):
                chunk = valid_asins[idx : idx + 800]
                placeholders = ",".join("?" for _ in chunk)
                dim_rows = conn.execute(
                    f"""
                    SELECT {", ".join(key_cols)}
                    FROM bt_product_dimension_season
                    WHERE asin IN ({placeholders})
                      AND sales_season IS NOT NULL
                      AND TRIM(sales_season) != ''
                    ORDER BY refreshed_at DESC
                    """,
                    chunk,
                ).fetchall()
                for dim_row in dim_rows:
                    asin = str(dim_row["asin"] or "").strip()
                    season = normalize_inventory_season(dim_row["sales_season"])
                    if not asin or season == "未映射/待确认":
                        continue
                    for sku_col in ("msku", "warehouse_sku"):
                        sku = str(dim_row[sku_col] or "").strip() if sku_col in dim_row.keys() else ""
                        if sku:
                            season_map.setdefault((asin, sku), season)
                    asin_fallback.setdefault(asin, season)

        product_dim_cols = table_columns(conn, "bt_product_dimension")
        if not asin_fallback and "sales_season" in product_dim_cols:
            key_cols = [
                "asin",
                "msku" if "msku" in product_dim_cols else "NULL AS msku",
                "country_sku" if "country_sku" in product_dim_cols else "NULL AS country_sku",
                "sales_season",
                "etl_time" if "etl_time" in product_dim_cols else "NULL AS etl_time",
            ]
            for idx in range(0, len(valid_asins), 800):
                chunk = valid_asins[idx : idx + 800]
                placeholders = ",".join("?" for _ in chunk)
                dim_rows = conn.execute(
                    f"""
                    SELECT {", ".join(key_cols)}
                    FROM bt_product_dimension
                    WHERE asin IN ({placeholders})
                      AND sales_season IS NOT NULL
                      AND TRIM(sales_season) != ''
                    ORDER BY etl_time DESC
                    """,
                    chunk,
                ).fetchall()
                for dim_row in dim_rows:
                    asin = str(dim_row["asin"] or "").strip()
                    season = normalize_inventory_season(dim_row["sales_season"])
                    if not asin or season == "未映射/待确认":
                        continue
                    for sku_col in ("msku", "country_sku"):
                        sku = str(dim_row[sku_col] or "").strip() if sku_col in dim_row.keys() else ""
                        if sku:
                            season_map.setdefault((asin, sku), season)
                    asin_fallback.setdefault(asin, season)

        if not asin_fallback and table_exists(conn, "mid_product_master"):
            for idx in range(0, len(valid_asins), 800):
                chunk = valid_asins[idx : idx + 800]
                placeholders = ",".join("?" for _ in chunk)
                master_rows = conn.execute(
                    f"""
                    SELECT asin, color_gel_seasonal_collection
                    FROM mid_product_master
                    WHERE asin IN ({placeholders})
                    """,
                    chunk,
                ).fetchall()
                for master_row in master_rows:
                    asin = str(master_row["asin"] or "").strip()
                    if asin:
                        asin_fallback[asin] = normalize_inventory_season(master_row["color_gel_seasonal_collection"])

        for row in rows:
            asin = str(row.get("ASIN") or "").strip()
            sku = str(row.get("SKU") or "").strip()
            if not asin:
                continue
            season_map.setdefault((asin, sku), asin_fallback.get(asin, "未映射/待确认"))
        return season_map
    finally:
        conn.close()


def normalize_redundant_sku_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for row in rows:
        if "周转分组" not in row:
            row["周转分组"] = row.pop("冗余原因", "") or "未分组"
        if "人工冗余原因" not in row:
            row["人工冗余原因"] = ""
    return rows


def enrich_redundant_sku_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        return rows
    rows = normalize_redundant_sku_rows(rows)
    season_map = fetch_inventory_season_map(rows)
    for row in rows:
        asin = str(row.get("ASIN") or "").strip()
        sku = str(row.get("SKU") or "").strip()
        mapped = season_map.get((asin, sku)) or season_map.get((asin, "")) if asin else None
        row["季节性"] = normalize_inventory_season(mapped or row.get("季节性"))
    return rows


def load_redundant_sku_rows(latest_month: str) -> list[dict[str, Any]]:
    csv_path = ROOT / redundant_sku_csv_name(latest_month)
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            return enrich_redundant_sku_rows(list(csv.DictReader(f)))
    if not DB_PATH.exists():
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        if not table_exists(conn, REDUNDANT_SKU_TABLE):
            return []
        rows = conn.execute(
            f"""
            SELECT
                inv.report_month AS 报告月份,
                inv.sku AS SKU,
                inv.asin AS ASIN,
                inv.product_name AS 产品名,
                inv.first_type AS 一级品线,
                inv.second_type AS 二级品线,
                inv.detail_type AS 细分品线,
                inv.listing_status AS 在售状态,
                COALESCE(NULLIF(TRIM(pm.color_gel_seasonal_collection), ''), '未映射/待确认') AS 季节性,
                inv.fba_available_inventory AS FBA可用库存,
                inv.awd_available_qty AS AWD可用量,
                inv.awd_to_fba_onway_qty AS AWD补货至FBA在途,
                inv.inventory_qty AS 库存量,
                inv.units_30d AS 近30日销量,
                inv.sales_30d AS 近30日订单金额,
                inv.avg_daily_units_30d AS 近30日日均销量,
                inv.days_to_clear AS 预计消耗天数,
                inv.redundancy_reason AS 周转分组,
                '' AS 人工冗余原因,
                inv.clearance_action AS 清库措施
            FROM {REDUNDANT_SKU_TABLE} inv
            LEFT JOIN mid_product_master pm ON inv.asin = pm.asin
            WHERE inv.report_month = ?
            ORDER BY
                CASE WHEN inv.redundancy_reason = '周转正常' THEN 1 ELSE 0 END,
                COALESCE(inv.days_to_clear, 99999) DESC,
                inv.inventory_qty DESC
            """,
            (latest_month,),
        ).fetchall()
        return enrich_redundant_sku_rows([dict(row) for row in rows])
    finally:
        conn.close()


def write_redundant_sku_csv_copy(latest_month: str, target_dir: Path) -> None:
    rows = load_redundant_sku_rows(latest_month)
    if not rows:
        return
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / redundant_sku_csv_name(latest_month)
    fieldnames = list(rows[0].keys())
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def redundant_days_label(value: Any) -> str:
    if value in (None, ""):
        return "无销量"
    days = as_float(value)
    if days >= 365:
        return ">365"
    return num(days)


def redundant_sort_days(value: Any) -> float:
    if value in (None, ""):
        return 99999.0
    return as_float(value)


def redundant_sku_table(rows: list[dict[str, Any]], latest_month: str) -> str:
    csv_file = redundant_sku_csv_name(latest_month)
    order_window_note = redundant_order_window_note(latest_month)
    if not rows:
        return f"""
        <div class="sub-card redundant-sku-card">
          <div class="sub-card-title-row">
            <h4>冗余 SKU 表</h4>
          </div>
          <table><thead><tr><th>SKU</th><th>ASIN</th><th class="num-head">库存量</th><th class="num-head">近30日日均销量</th><th class="num-head">预计消耗天数</th><th>周转分组</th><th>冗余原因</th><th>清库措施</th></tr></thead>
          <tbody><tr><td colspan="8" class="empty-note">数据缺口：尚未生成 SKU 级库存 × 近30日订单销量冗余清单。</td></tr></tbody></table>
        </div>
        """
    group_order = ["近30日无销量", "预计消耗超过365天", "预计消耗超过180天", "预计消耗超过90天", "周转正常"]

    def clean_dim_value(value: Any, fallback: str) -> str:
        text = str(value or "").strip()
        return text if text and text not in {"-", "None", "nan"} else fallback

    def product_line_label(row: dict[str, Any]) -> str:
        first = clean_dim_value(row.get("一级品线"), "")
        second = clean_dim_value(row.get("二级品线"), "")
        detail = clean_dim_value(row.get("细分品线"), "")
        parts = [part for part in [first, second, detail] if part]
        if first == "彩胶" and (second or detail):
            parts = [part for part in [second, detail] if part]
        return " / ".join(dict.fromkeys(parts)) if parts else "未识别品线"

    sorted_rows = sorted(
        rows,
        key=lambda row: (
            group_order.index(str(row.get("周转分组") or "未分组"))
            if str(row.get("周转分组") or "未分组") in group_order
            else 99,
            -redundant_sort_days(row.get("预计消耗天数")),
            -as_float(row.get("库存量")),
            -as_float(row.get("近30日订单金额")),
        ),
    )

    client_rows: list[dict[str, Any]] = []
    for row in sorted_rows:
        asin = str(row.get("ASIN") or "").strip()
        sku = str(row.get("SKU") or "").strip()
        line = product_line_label(row)
        line_major = clean_dim_value(row.get("二级品线"), clean_dim_value(row.get("一级品线"), "未识别品线"))
        line_detail = clean_dim_value(row.get("细分品线"), "未识别细分")
        client_rows.append(
            {
                "sku": sku,
                "asin": asin,
                "asinUrl": product_link(asin) if asin else "",
                "line": line,
                "lineMajor": line_major,
                "lineDetail": line_detail,
                "season": normalize_inventory_season(row.get("季节性")),
                "inventory": as_float(row.get("库存量")),
                "units30": as_float(row.get("近30日销量")),
                "sales30": as_float(row.get("近30日订单金额")),
                "avgDailyUnits30": as_float(row.get("近30日日均销量")),
                "daysLabel": redundant_days_label(row.get("预计消耗天数")),
                "daysSort": redundant_sort_days(row.get("预计消耗天数")),
                "reason": str(row.get("周转分组") or "未分组"),
                "redundancyReason": str(row.get("人工冗余原因") or ""),
                "action": str(row.get("清库措施") or "待运营填写"),
            }
        )

    inventory_json = json.dumps(client_rows, ensure_ascii=False).replace("</", r"<\/")
    season_order = ["全年", "春", "春夏", "夏", "秋", "秋冬", "冬", "情人节", "万圣节", "圣诞节", "未映射/待确认"]
    season_values = [row["season"] for row in client_rows]
    extra_seasons = sorted({season for season in season_values if season not in season_order})
    display_seasons = ["全部"] + [season for season in season_order if season in season_values] + extra_seasons
    season_options = []
    for season in display_seasons:
        selected = " selected" if season == "全部" else ""
        season_count = len(client_rows) if season == "全部" else sum(1 for item in season_values if item == season)
        season_options.append(
            f'<option value="{esc(season)}"{selected}>{esc(season)}（{num(season_count)}）</option>'
        )
    line_major_values = [row["lineMajor"] for row in client_rows]
    line_major_options = [f'<option value="全部" selected>全部（{num(len(client_rows))}）</option>']
    for line_major in sorted(set(line_major_values)):
        line_count = sum(1 for item in line_major_values if item == line_major)
        line_major_options.append(f'<option value="{esc(line_major)}">{esc(line_major)}（{num(line_count)}）</option>')

    line_detail_values = [row["lineDetail"] for row in client_rows]
    line_detail_options = [f'<option value="全部" selected>全部（{num(len(client_rows))}）</option>']
    for line_detail in sorted(set(line_detail_values)):
        line_count = sum(1 for item in line_detail_values if item == line_detail)
        line_detail_options.append(f'<option value="{esc(line_detail)}">{esc(line_detail)}（{num(line_count)}）</option>')
    return f"""
    <div class="sub-card redundant-sku-card" data-inventory-month="{esc(latest_month)}">
      <script type="application/json" data-inventory-rows>{inventory_json}</script>
      <div class="sub-card-title-row">
        <div>
          <h4>库存周转分组分布</h4>
          <p>库存量 = FBA可用库存 + AWD可用量 + AWD补货至FBA在途；销量使用订单表近30日有效订单口径。{esc(order_window_note)}下方按周转分组、季节性、胶体类型和颜色支数筛选查看，当前页每次只渲染 10 条。</p>
        </div>
        <a class="download-btn" href="{csv_file}" download>下载全量 SKU CSV</a>
      </div>
      <div class="inventory-dist" data-inventory-dist></div>
      <div class="inventory-filter-row">
        <label>季节性
          <select data-inventory-season-filter>
            {''.join(season_options)}
          </select>
        </label>
        <label>胶体类型
          <select data-inventory-line-major-filter>
            {''.join(line_major_options)}
          </select>
        </label>
        <label>颜色支数
          <select data-inventory-line-detail-filter>
            {''.join(line_detail_options)}
          </select>
        </label>
        <label>人工冗余原因
          <select data-inventory-redundancy-reason-filter>
            <option value="全部" selected>全部</option>
          </select>
        </label>
        <span>季节性优先读取产品维表 <code>sales_season</code>；筛选后分组数量、分布条和分页表同步更新。人工冗余原因是独立字段，可多选，和下方周转分组 tab 不共用口径。</span>
      </div>
      <div class="redundancy-reason-tools">
        <label>原因字典
          <input type="text" data-redundancy-reason-new placeholder="新增可选原因，例如：季节性滞销">
        </label>
        <button type="button" data-redundancy-reason-add>添加原因</button>
        <span data-redundancy-reason-add-status>新增后可在明细行选择。</span>
      </div>
      <div class="redundancy-reason-list" data-redundancy-reason-list></div>
      <div class="inventory-reason-tabs" role="tablist" aria-label="库存周转分组" data-inventory-reason-tabs></div>
      <div class="inventory-table-toolbar">
        <span data-inventory-summary></span>
        <span data-inventory-page-info></span>
      </div>
      <div class="wide-table-wrap inventory-reason-table">
        <table>
          <thead><tr><th>#</th><th>ASIN</th><th>品线</th><th>季节性</th><th class="num-head">库存量</th><th class="num-head">近30日销量</th><th class="num-head">近30日订单金额</th><th class="num-head">近30日日均销量</th><th class="num-head">预计消耗天数</th><th>冗余原因</th><th>清库措施</th></tr></thead>
          <tbody data-inventory-table-body></tbody>
        </table>
      </div>
      <div class="inventory-pagination" data-inventory-pagination></div>
    </div>
    """


def inventory_health_block(bt_profit: dict[str, Any], latest_month: str) -> str:
    previous_inventory = bt_profit.get("previous_inventory") or {}
    prev_profit = bt_profit.get("previous") or {}
    current_roic = roic_pct(bt_profit)
    previous_roic = roic_pct({**prev_profit, "inventory_turnover": previous_inventory.get("inventory_turnover")})
    redundant_rows = load_redundant_sku_rows(latest_month)

    def stale_kpi(label: str, qty_key: str, rate_key: str) -> str:
        cur_qty = bt_profit.get(qty_key)
        cur_rate = bt_profit.get(rate_key)
        prev_qty = previous_inventory.get(qty_key)
        prev_rate = previous_inventory.get(rate_key)
        delta_text = join_change_text(
            change_pct_text("数量MoM", cur_qty, prev_qty, "risk"),
            change_pp_text("占比MoM", cur_rate, prev_rate, "risk"),
        )
        note = join_change_text(delta_text, f"占FBA可用 {pct(cur_rate)}")
        return kpi(
            label,
            num(cur_qty) if cur_qty is not None else "-",
            note,
            note_html=True,
        )

    return f"""
    <h3>库存动销健康</h3>
    <p class="block-note">库存周转使用已接入库存月度中间表；冗余库存按 FBA90+ 库龄合计值展示；冗余 SKU 使用全球库存快照库存量，并按订单宽表近30日有效订单销量计算预计消耗天数。{esc(redundant_order_window_note(latest_month))}</p>
    <div class="kpi-grid inventory-kpi-grid">
      {kpi("库存周转/年", num(bt_profit.get("inventory_turnover"), 2) if bt_profit.get("inventory_turnover") is not None else "-", join_change_text(change_pct_text("MoM", bt_profit.get("inventory_turnover"), previous_inventory.get("inventory_turnover")), bt_profit.get("inventory_note")), note_html=True)}
      {kpi("ROIC", pct(current_roic), join_change_text(change_html("MoM", (current_roic - previous_roic) if current_roic is not None and previous_roic is not None else None, unit="pp"), f"运营渠道利润率 {pct(bt_profit.get('profit_rate_pct'))} × 周转"), note_html=True)}
      {stale_kpi("冗余库存", "avg_fba_stale_90_plus_qty", "fba_stale_90_plus_rate_pct")}
      {stale_kpi("FBA 180+库龄", "avg_fba_stale_180_plus_qty", "fba_stale_180_plus_rate_pct")}
      {stale_kpi("FBA 270+库龄", "avg_fba_stale_270_plus_qty", "fba_stale_270_plus_rate_pct")}
      {stale_kpi("FBA 365+库龄", "avg_fba_stale_365_plus_qty", "fba_stale_365_plus_rate_pct")}
    </div>
    {redundant_sku_table(redundant_rows, latest_month)}
    """


def change_class(value: Any, direction: str = "benefit") -> str:
    if value is None:
        return "change-neutral"
    numeric = float(value)
    if numeric == 0:
        return "change-neutral"
    if direction == "risk":
        return "change-bad" if numeric > 0 else "change-good"
    if direction == "neutral":
        return "change-neutral"
    return "change-good" if numeric > 0 else "change-bad"


def change_html(label: str, value: Any, direction: str = "benefit", unit: str = "pct") -> str:
    if value is None:
        return f'<span class="change-neutral">{esc(label)} -</span>'
    text = pp(value) if unit == "pp" else pct(value, True)
    return f'<span class="{change_class(value, direction)}">{esc(label)} {text}</span>'


def change_pct_text(label: str, current: Any, previous: Any, direction: str = "benefit") -> str | None:
    value = delta(current, previous)
    if value is None:
        return None
    return change_html(label, value, direction, "pct")


def change_pp_text(label: str, current: Any, previous: Any, direction: str = "benefit") -> str | None:
    if current is None or previous is None:
        return None
    return change_html(label, float(current) - float(previous), direction, "pp")


def join_change_text(*parts: str | None) -> str:
    visible = [part for part in parts if part]
    return "<br>".join(visible) if visible else "-"


def operating_funnel_mom_map(
    latest: dict[str, Any],
    previous: dict[str, Any],
    asp_latest: dict[str, Any],
    asp_prev: dict[str, Any],
    bt_profit: dict[str, Any],
    ads_keyword: dict[str, Any],
) -> dict[str, str]:
    prev_profit = bt_profit.get("previous") or {}
    ads = (ads_keyword or {}).get("ads") or {}
    ads_prev = (ads_keyword or {}).get("ads_prev") or {}
    search = (ads_keyword or {}).get("search") or {}
    search_prev = (ads_keyword or {}).get("search_prev") or {}
    bt_sales = latest.get("bt_sales")
    prev_bt_sales = previous.get("bt_sales")
    bt_amount = latest.get("bt_amount")
    prev_bt_amount = previous.get("bt_amount")
    current_fba_rate = cost_rate(bt_profit.get("logistics_fba_fee"), bt_sales)
    previous_fba_rate = cost_rate(prev_profit.get("logistics_fba_fee"), prev_bt_sales)
    current_inbound_rate = cost_rate(bt_profit.get("logistics_inbound_fee"), bt_sales)
    previous_inbound_rate = cost_rate(prev_profit.get("logistics_inbound_fee"), prev_bt_sales)
    current_purchase_rate = cost_rate(bt_profit.get("purchase_cost"), bt_sales)
    previous_purchase_rate = cost_rate(prev_profit.get("purchase_cost"), prev_bt_sales)
    current_return_rate = ratio(bt_profit.get("return_count"), bt_amount, 100)
    previous_return_rate = ratio(prev_profit.get("return_count"), prev_bt_amount, 100)
    previous_inventory = bt_profit.get("previous_inventory") or {}
    current_roic = roic_pct(bt_profit)
    previous_roic = roic_pct({**prev_profit, "inventory_turnover": previous_inventory.get("inventory_turnover")})
    return {
        "traffic": join_change_text(
            change_pct_text("Session", ads.get("sessions"), ads_prev.get("sessions")),
            change_pct_text("广告点击", ads.get("clicks"), ads_prev.get("clicks")),
            change_pp_text("全站CVR", ads.get("total_cvr_pct"), ads_prev.get("total_cvr_pct")),
            change_pp_text("搜索购买份额", search.get("purchase_share_pct"), search_prev.get("purchase_share_pct")),
        ),
        "sales": join_change_text(
            change_pct_text("销售额", latest.get("total_sales"), previous.get("total_sales")),
            change_pct_text("销量", latest.get("total_amount"), previous.get("total_amount")),
        ),
        "price": join_change_text(
            change_pct_text("大盘ASP", asp_latest.get("avg_asp"), asp_prev.get("avg_asp")),
            change_pct_text("BT ASP", asp_latest.get("bt_avg_asp"), asp_prev.get("bt_avg_asp")),
        ),
        "profit": join_change_text(
            change_pct_text("运营渠道利润额", bt_profit.get("operation_profit"), prev_profit.get("operation_profit")),
            change_pp_text("运营渠道利润率", bt_profit.get("profit_rate_pct"), prev_profit.get("profit_rate_pct")),
        ),
        "ads": join_change_text(
            change_pct_text("站内广告花费", ads.get("ad_spend"), ads_prev.get("ad_spend"), "risk"),
            change_pp_text("站内广告 TACoS", cost_rate(ads.get("ad_spend"), ads.get("total_sales")), cost_rate(ads_prev.get("ad_spend"), ads_prev.get("total_sales")), "risk"),
            change_pct_text("推广费合计", bt_profit.get("ad_total_fee"), prev_profit.get("ad_total_fee"), "risk"),
        ),
        "logistics": join_change_text(
            change_pp_text("FBA尾程费比", current_fba_rate, previous_fba_rate, "risk"),
            change_pp_text("头程物流费比", current_inbound_rate, previous_inbound_rate, "risk"),
        ),
        "purchase": join_change_text(
            change_pct_text("产品成本", bt_profit.get("purchase_cost"), prev_profit.get("purchase_cost"), "risk"),
            change_pp_text("采购费比", current_purchase_rate, previous_purchase_rate, "risk"),
        ),
        "returns": join_change_text(
            change_pct_text("退货数", bt_profit.get("return_count"), prev_profit.get("return_count"), "risk"),
            change_pp_text("退货率", current_return_rate, previous_return_rate, "risk"),
        ),
        "inventory": join_change_text(
            change_pct_text("库存周转", bt_profit.get("inventory_turnover"), previous_inventory.get("inventory_turnover")),
            change_pp_text("ROIC", current_roic, previous_roic),
        ),
    }


def operating_funnel_cards(rows: list[dict[str, str]]) -> str:
    cards = []
    for row in rows:
        gap = row.get("gap", "-")
        gap_class = " is-clear" if gap == "无" else ""
        cards.append(
            f"""
            <article class="funnel-card">
              <div class="funnel-card-head">
                <span class="funnel-level">{esc(row.get("level", "-"))}</span>
                <span class="funnel-gap{gap_class}">缺口：{esc(gap)}</span>
              </div>
              <div class="funnel-metrics">{esc(row.get("metrics", "-"))}</div>
              <div class="funnel-values">
                <div>
                  <div class="funnel-label">本月结果</div>
                  <div class="funnel-current">{row.get("current", "-")}</div>
                </div>
                <div>
                  <div class="funnel-label">环比</div>
                  <div class="funnel-mom">{row.get("mom", "-")}</div>
                </div>
              </div>
              <div class="funnel-advice"><strong>备注</strong>{esc(row.get("advice", "-"))}</div>
            </article>
            """
        )
    return f'<div class="funnel-grid">{"".join(cards)}</div>'


def operating_funnel_visual(ads_keyword: dict[str, Any], bt_profit: dict[str, Any]) -> str:
    ads = (ads_keyword or {}).get("ads") or {}
    if not ads:
        return '<div class="empty-note">暂无可追溯的 BT 经营漏斗数据</div>'
    sessions = ads.get("sessions")
    clicks = ads.get("clicks")
    orders = ads.get("total_orders")
    units = ads.get("total_units")
    sales = ads.get("total_sales")
    profit = bt_profit.get("operation_profit")
    stages = [
        {"label": "流量", "value": num(sessions), "note": "Session"},
        {"label": "广告点击", "value": num(clicks), "note": f"广告CTR {pct(ads.get('ctr_pct'))}"},
        {"label": "订单", "value": num(orders), "note": f"全站CVR {pct(ads.get('total_cvr_pct'))}"},
        {"label": "销量", "value": num(units), "note": f"件/单 {num(ratio(units, orders, 1), 2) if ratio(units, orders, 1) is not None else '-'}"},
        {"label": "销售额", "value": money_short(sales), "note": f"ASP {money(ratio(sales, units, 1)) if ratio(sales, units, 1) is not None else '-'}"},
        {"label": "运营渠道利润", "value": money_short(profit), "note": f"运营渠道利润率 {pct(bt_profit.get('profit_rate_pct'))}"},
    ]
    stage_html = []
    for idx, stage in enumerate(stages):
        stage_html.append(
            f"""
            <div class="op-funnel-step">
              <div class="op-funnel-label">{esc(stage["label"])}</div>
              <div class="op-funnel-value">{stage["value"]}</div>
              <div class="op-funnel-note">{stage["note"]}</div>
            </div>
            """
        )
        if idx < len(stages) - 1:
            stage_html.append('<div class="op-funnel-arrow">→</div>')
    return f"""
    <div class="op-funnel">
      <div class="op-funnel-head">
        <div>
          <h4>BT 自有经营漏斗</h4>
          <p>用广告月表呈现 Session → 广告点击 → 订单 → 销量 → 销售额，用利润表接运营渠道利润。</p>
        </div>
      </div>
      <div class="op-funnel-flow">{''.join(stage_html)}</div>
      <p class="block-note">该漏斗只代表 BT 自有 ASIN 链路；全市场大盘没有 Session/订单字段，不能反推出全市场漏斗。</p>
    </div>
    """


def product_link(asin: str) -> str:
    return f"https://www.amazon.com/dp/{esc(asin)}"


def product_card(item: dict[str, Any] | None, label: str = "") -> str:
    if not item:
        return '<div class="empty-note">暂无产品</div>'
    image = item.get("image_url") or ""
    asin = item.get("asin") or ""
    return f"""
    <div class="prod-card">
      <a class="prod-img" href="{esc(item.get("product_url") or product_link(asin))}" target="_blank" rel="noreferrer">
        <img src="{esc(image)}" alt="{esc(asin)}" loading="lazy" onerror="this.closest('.prod-img').classList.add('image-failed'); this.remove();" />
      </a>
      <div class="prod-copy">
        <div class="prod-kicker">{esc(label)} <a href="{esc(item.get("product_url") or product_link(asin))}" target="_blank" rel="noreferrer">{esc(asin)}</a></div>
        <strong>{esc(item.get("brand") or "BT")}</strong>
        <p>{esc((item.get("title") or "")[:86])}</p>
        <span>{money_short(item.get("sales"))} · ASP {money(item.get("asp")) if item.get("asp") is not None else "-"}</span>
      </div>
    </div>
    """


def mini_sku(item: dict[str, Any] | None) -> str:
    if not item:
        return "-"
    asin = item.get("asin") or ""
    return f'<a class="lnk" href="{product_link(asin)}" target="_blank" rel="noreferrer">{esc(asin)}</a><br><span class="muted">{money_short(item.get("sales"))}</span>'


def competitor_cell(item: dict[str, Any] | None) -> str:
    if not item:
        return "-"
    asin = item.get("asin") or ""
    return f'{esc(item.get("brand") or "-")} / <a class="lnk" href="{product_link(asin)}" target="_blank" rel="noreferrer">{esc(asin)}</a> / {money_short(item.get("sales"))}'


def inline_asin_list(items: list[dict[str, Any]] | None, include_brand: bool = False, limit: int = 5) -> str:
    if not items:
        return "-"
    lines = []
    for item in items[:limit]:
        asin = str(item.get("asin") or "")
        prefix = f'{esc(item.get("brand"))} / ' if include_brand and item.get("brand") else ""
        lines.append(
            f'{prefix}<a class="lnk" href="{product_link(asin)}" target="_blank" rel="noreferrer">{esc(asin)}</a> '
            f'<span class="muted">{money_short(item.get("sales"))}</span>'
        )
    return "<br>".join(lines)


COLOR_COUNT_BUCKETS = [
    "1色",
    "2色",
    "3-5色",
    "6色",
    "7-10色",
    "11-19色",
    "20色",
    "21-23色",
    "24色",
    "25色",
    "26-31色",
    "32色",
    "33-35色",
    "36色",
    "37-38色",
    "39色",
    "40-54色",
    "55色",
    "56-99色",
    "100色+",
]


DIM_INDEX_GROUPS: list[dict[str, Any]] = [
    {
        "key": "gel_segment",
        "label": "胶体细分",
        "class": "seg-a",
        "anchor": "s04-0",
        "values": [
            {"label": "纯色 Solid Color", "ref": "纯色", "condition": ("s04_segment_code", "=", "s04-1"), "anchor": "s04-1"},
            {"label": "猫眼 Cat Eye", "ref": "猫眼", "condition": ("s04_segment_code", "=", "s04-2"), "anchor": "s04-2"},
            {"label": "闪粉 Glitter", "ref": "闪粉", "condition": ("s04_segment_code", "=", "s04-3"), "anchor": "s04-3"},
            {"label": "螺纹 Thread", "ref": "螺纹", "condition": ("s04_segment_code", "=", "s04-4"), "anchor": "s04-4"},
            {"label": "夜光 Glow", "ref": "夜光", "condition": ("s04_segment_code", "=", "s04-5"), "anchor": "s04-5"},
            {"label": "温变 Thermal", "ref": "温变", "condition": ("s04_segment_code", "=", "s04-6"), "anchor": "s04-6"},
            {"label": "透色 Translucent", "ref": "透色", "condition": ("s04_segment_code", "=", "s04-7"), "anchor": "s04-7"},
            {"label": "混合套组 Mixed Set", "ref": "混合套组", "condition": ("s04_segment_code", "=", "s04-8"), "anchor": "s04-8"},
        ],
    },
    {
        "key": "price_band",
        "label": "价格段",
        "class": "seg-b",
        "anchor": "s05-1",
        "values": [
            {"label": "0-4.99 USD", "ref": "0-4.99", "condition": ("s05_price_band_standard", "=", "0-4.99")},
            {"label": "5-9.99 USD", "ref": "5-9.99", "condition": ("s05_price_band_standard", "=", "5-9.99")},
            {"label": "10-14.99 USD", "ref": "10-14.99", "condition": ("s05_price_band_standard", "=", "10-14.99")},
            {"label": "15-19.99 USD", "ref": "15-19.99", "condition": ("s05_price_band_standard", "=", "15-19.99")},
            {"label": "20-24.99 USD", "ref": "20-24.99", "condition": ("s05_price_band_standard", "=", "20-24.99")},
            {"label": "25-29.99 USD", "ref": "25-29.99", "condition": ("s05_price_band_standard", "=", "25-29.99")},
            {"label": "30+ USD", "ref": "30+", "condition": ("s05_price_band_standard", "IN", ["30-34.99", "35-39.99", "40-44.99", "45-49.99", "50-54.99", "55-59.99", "60+"])},
        ],
    },
    {
        "key": "color_family",
        "label": "颜色族",
        "class": "seg-c",
        "anchor": "s05-2",
        "values": [
            {"label": "混合色系", "ref": "混合色系", "condition": ("s05_color_family_standard", "=", "混合色系")},
            {"label": "Pink粉红色", "ref": "Pink粉红色", "condition": ("s05_color_family_standard", "=", "Pink粉红色")},
            {"label": "Nude裸色", "ref": "Nude裸色", "condition": ("s05_color_family_standard", "=", "Nude裸色")},
            {"label": "White白色", "ref": "White白色", "condition": ("s05_color_family_standard", "=", "White白色")},
            {"label": "Blue蓝色", "ref": "Blue蓝色", "condition": ("s05_color_family_standard", "=", "Blue蓝色")},
            {"label": "Red红色", "ref": "Red红色", "condition": ("s05_color_family_standard", "=", "Red红色")},
            {"label": "Purple紫色", "ref": "Purple紫色", "condition": ("s05_color_family_standard", "=", "Purple紫色")},
            {"label": "Silver银色", "ref": "Silver银色", "condition": ("s05_color_family_standard", "=", "Silver银色")},
            {"label": "Green绿色", "ref": "Green绿色", "condition": ("s05_color_family_standard", "=", "Green绿色")},
            {"label": "Pastel粉彩", "ref": "Pastel粉彩", "condition": ("s05_color_family_standard", "=", "Pastel粉彩")},
            {"label": "Black黑色", "ref": "Black黑色", "condition": ("s05_color_family_standard", "=", "Black黑色")},
            {"label": "Yellow黄色", "ref": "Yellow黄色", "condition": ("s05_color_family_standard", "=", "Yellow黄色")},
            {"label": "Brown褐色", "ref": "Brown褐色", "condition": ("s05_color_family_standard", "=", "Brown褐色")},
            {"label": "Neon霓虹", "ref": "Neon霓虹", "condition": ("s05_color_family_standard", "=", "Neon霓虹")},
            {"label": "Orange橙色", "ref": "Orange橙色", "condition": ("s05_color_family_standard", "=", "Orange橙色")},
            {"label": "Gold金色", "ref": "Gold金色", "condition": ("s05_color_family_standard", "=", "Gold金色")},
            {"label": "Grey灰色", "ref": "Grey灰色", "condition": ("s05_color_family_standard", "=", "Grey灰色")},
        ],
    },
    {
        "key": "compliance",
        "label": "HEMA 状态",
        "class": "seg-d",
        "anchor": "s05-3",
        "values": [
            {"label": "含 HEMA", "ref": "含HEMA", "condition": ("s05_compliance_standard", "=", "含HEMA / TPO缺失")},
            {"label": "无 HEMA", "ref": "无HEMA", "condition": ("s05_compliance_standard", "=", "无HEMA / TPO缺失")},
        ],
    },
    {
        "key": "bottle_craft",
        "label": "瓶身工艺",
        "class": "seg-e",
        "anchor": "s05-4",
        "values": [
            {"label": "一色一印", "ref": "一色一印", "condition": ("s05_bottle_craft_standard", "=", "一色一印")},
            {"label": "普通瓶身", "ref": "普通瓶身", "condition": ("s05_bottle_craft_standard", "=", "普通瓶身")},
        ],
    },
    {
        "key": "color_count",
        "label": "颜色支数",
        "class": "seg-f",
        "anchor": "s05-5",
        "values": [{"label": value, "ref": value, "condition": ("s05_color_count_standard", "=", value)} for value in COLOR_COUNT_BUCKETS],
    },
]


MATRIX_PRICE_BANDS: list[dict[str, Any]] = [
    {"label": "0-4.99", "condition": ("s05_price_band_standard", "=", "0-4.99")},
    {"label": "5-9.99", "condition": ("s05_price_band_standard", "=", "5-9.99")},
    {"label": "10-14.99", "condition": ("s05_price_band_standard", "=", "10-14.99")},
    {"label": "15-19.99", "condition": ("s05_price_band_standard", "=", "15-19.99")},
    {"label": "20-24.99", "condition": ("s05_price_band_standard", "=", "20-24.99")},
    {"label": "25-29.99", "condition": ("s05_price_band_standard", "=", "25-29.99")},
    {"label": "30+", "condition": ("s05_price_band_standard", "IN", ["30-34.99", "35-39.99", "40-44.99", "45-49.99", "50-54.99", "55-59.99", "60+"])},
]


MATRIX_ROW_GROUPS: list[dict[str, Any]] = [
    {
        "label": "颜色支数",
        "rows": [{"label": value, "condition": ("s05_color_count_standard", "=", value)} for value in COLOR_COUNT_BUCKETS],
    },
    {
        "label": "颜色族",
        "rows": [],
    },
    {
        "label": "HEMA状态",
        "rows": [
            {"label": "含 HEMA", "condition": ("s05_compliance_standard", "=", "含HEMA / TPO缺失")},
            {"label": "无 HEMA", "condition": ("s05_compliance_standard", "=", "无HEMA / TPO缺失")},
        ],
    },
    {
        "label": "瓶身工艺",
        "rows": [
            {"label": "一色一印", "condition": ("s05_bottle_craft_standard", "=", "一色一印")},
            {"label": "普通瓶身", "condition": ("s05_bottle_craft_standard", "=", "普通瓶身")},
        ],
    },
]


def dimension_condition_sql(condition: tuple[str, str, Any] | None) -> tuple[str, list[Any]]:
    if condition is None:
        return "1=0", []
    field, operator, value = condition
    if operator == "=":
        return f"{field} = ?", [value]
    if operator == "IN":
        values = list(value)
        return f"{field} IN ({','.join('?' for _ in values)})", values
    raise ValueError(f"Unsupported dimension condition: {condition}")


def fetch_dimension_products(
    conn: sqlite3.Connection,
    latest_month: str,
    condition: tuple[str, str, Any] | None,
    is_bt: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    where_sql, params = dimension_condition_sql(condition)
    sql = f"""
        SELECT asin, brand, title, image_url, product_url, sales, amount, asp, is_bt
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date = ?
          AND sales > 0
          AND is_bt = ?
          AND {where_sql}
        ORDER BY sales DESC
        LIMIT {int(limit)}
    """
    cur = conn.execute(sql, [latest_month, is_bt, *params])
    columns = [desc[0] for desc in cur.description]
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def dimension_index_data(conn: sqlite3.Connection, latest_month: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group in DIM_INDEX_GROUPS:
        for value in group["values"]:
            rows.append(
                {
                    "group": group,
                    "value": value,
                    "bt": fetch_dimension_products(conn, latest_month, value.get("condition"), 1),
                    "comp": fetch_dimension_products(conn, latest_month, value.get("condition"), 0),
                }
            )
    return rows


def dim_product_cells(products: list[dict[str, Any]], is_comp: bool = False) -> str:
    cells = []
    for item in [*products[:3], *([None] * (3 - len(products[:3])))]:
        if not item:
            cells.append('<td class="dim-img-cell">-</td><td>-</td><td>-</td><td class="num">-</td>')
            continue
        asin = item.get("asin") or ""
        image = item.get("image_url")
        img_html = (
            f'<img class="dim-thumb" src="{esc(image)}" alt="{esc(asin)}" loading="lazy" onerror="this.parentElement.classList.add(\'image-failed\');this.remove();">'
            if image
            else '<span class="muted">无图</span>'
        )
        raw_title = item.get("title") or ""
        title = esc(raw_title[:58 if is_comp else 64])
        brand = esc(item.get("brand") or "")
        title_html = f'<span class="muted">{brand}</span><br>{title}' if is_comp else title
        cells.append(
            f"""
            <td class="dim-img-cell">{img_html}</td>
            <td><a class="lnk" href="{product_link(asin)}" target="_blank" rel="noreferrer">{esc(asin)}</a></td>
            <td class="dim-title">{title_html}</td>
            <td class="num">{money(item.get("asp"))}</td>
            """
        )
    return "".join(cells)


def dimension_index_table(rows: list[dict[str, Any]], latest_month: str) -> str:
    reference_lists = [group["values"] for group in DIM_INDEX_GROUPS]
    total_rows = len(rows)
    group_counts = ", ".join(f'{group["label"]} {len(group["values"])}' for group in DIM_INDEX_GROUPS)
    body = []
    row_index = 0
    for group in DIM_INDEX_GROUPS:
        group_rows = [row for row in rows if row["group"]["key"] == group["key"]]
        for local_index, row in enumerate(group_rows):
            dim_cell = ""
            if local_index == 0:
                dim_cell = (
                    f'<td class="enum-dim-cell {group["class"]}" rowspan="{len(group_rows)}">'
                    f'<strong>{esc(group["label"])}</strong><br><span>{len(group_rows)} 项</span></td>'
                )
            ref_cells = []
            for ref_idx, values in enumerate(reference_lists):
                ref_group = DIM_INDEX_GROUPS[ref_idx]
                ref_value = values[row_index]["label"] if row_index < len(values) else ""
                active = " enum-list-active" if ref_group["key"] == group["key"] and row_index < len(values) and values[row_index]["label"] == row["value"]["label"] else ""
                empty = " enum-list-empty" if not ref_value else ""
                ref_cells.append(f'<td class="enum-list-cell {ref_group["class"]}{active}{empty}">{esc(ref_value)}</td>')
            target = row["value"].get("anchor") or group.get("anchor") or "s01b"
            value_cell = f'<a class="lnk" href="#{esc(target)}"><strong>{esc(row["value"]["label"])}</strong></a>'
            body.append(
                f"""
                <tr class="enum-row {group["class"]}">
                  {dim_cell}
                  <td class="enum-val-cell {group["class"]}">{value_cell}</td>
                  {''.join(ref_cells)}
                  {dim_product_cells(row["bt"], False)}
                  {dim_product_cells(row["comp"], True)}
                </tr>
                """
            )
            row_index += 1
    return f"""
    <div class="dim-scroll-hint">横向滚动查看完整产品列。当前穷举表共 {total_rows} 行：{esc(group_counts)}。BT Top 3 + 竞品 Top 3 共 24 个产品字段，ASIN 自带 Amazon 超链接，产品按 {esc(latest_month)} 销售额降序取数。</div>
    <div class="dim-grid-wrap">
      <table class="dim-list-table dim-list-enum">
        <thead>
          <tr>
            <th rowspan="3" class="enum-dim-h">主属维度</th>
            <th rowspan="3" class="enum-val-h">该行 Top 对应值</th>
            <th colspan="6" class="enum-list-h">6 维度清单参考</th>
            <th colspan="12" class="bt-head">BT · Top 3</th>
            <th colspan="12" class="comp-head">主要竞品 · Top 3</th>
          </tr>
          <tr>
            {''.join(f'<th class="dim-h {group["class"]}">{esc(group["label"])}<br><span>{len(group["values"])} 项</span></th>' for group in DIM_INDEX_GROUPS)}
            <th colspan="4" class="bt-head">Top 1</th><th colspan="4" class="bt-head">Top 2</th><th colspan="4" class="bt-head">Top 3</th>
            <th colspan="4" class="comp-head">Top 1</th><th colspan="4" class="comp-head">Top 2</th><th colspan="4" class="comp-head">Top 3</th>
          </tr>
          <tr class="enum-subhead">
            <th></th><th></th><th></th><th></th><th></th><th></th>
            <th>图</th><th>ASIN</th><th>产品名</th><th>ASP</th>
            <th>图</th><th>ASIN</th><th>产品名</th><th>ASP</th>
            <th>图</th><th>ASIN</th><th>产品名</th><th>ASP</th>
            <th>图</th><th>ASIN</th><th>产品名</th><th>ASP</th>
            <th>图</th><th>ASIN</th><th>产品名</th><th>ASP</th>
            <th>图</th><th>ASIN</th><th>产品名</th><th>ASP</th>
          </tr>
        </thead>
        <tbody>{''.join(body)}</tbody>
      </table>
    </div>
    """


def fetch_combo_product_links(
    conn: sqlite3.Connection,
    latest_month: str,
    segment: str,
    combo: dict[str, Any],
    is_bt: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT asin, brand, sales, asp
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND s04_segment_name = ?
          AND s05_price_band_standard = ?
          AND s05_color_family_standard = ?
          AND s05_compliance_standard = ?
          AND s05_bottle_craft_standard = ?
          AND s05_color_count_standard = ?
          AND is_bt = ?
          {VALID_ATTR_ROW_FILTER}
        ORDER BY sales DESC, amount DESC, asin
        LIMIT ?
        """,
        [
            latest_month,
            segment,
            combo["price"],
            combo["color"],
            combo["hema"],
            combo["craft"],
            combo["count"],
            is_bt,
            limit,
        ],
    ).fetchall()
    return [
        {"asin": row[0], "brand": row[1] or ("BT" if is_bt else "竞品"), "sales": row[2], "asp": row[3]}
        for row in rows
    ]


def combo_product_links_html(products: list[dict[str, Any]]) -> str:
    if not products:
        return '<span class="empty-note">无销售产品</span>'
    return (
        '<div class="combo-products">'
        + "".join(
            f'<span><strong>{esc(item.get("brand"))}</strong> <a class="lnk" href="{product_link(item.get("asin") or "")}" target="_blank" rel="noreferrer">{esc(item.get("asin"))}</a> · {money_short(item.get("sales"))} · ASP {money(item.get("asp"))}</span>'
            for item in products
        )
        + "</div>"
    )


def color_gel_combo_top10_table(conn: sqlite3.Connection, latest_month: str) -> str:
    total_combos = conn.execute(
        f"""
        SELECT COUNT(*) FROM (
            SELECT s04_segment_name, s05_price_band_standard, s05_color_family_standard,
                   s05_compliance_standard, s05_bottle_craft_standard, s05_color_count_standard
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          {VALID_ATTR_ROW_FILTER}
        GROUP BY s04_segment_name, s05_price_band_standard, s05_color_family_standard,
                 s05_compliance_standard, s05_bottle_craft_standard, s05_color_count_standard
        )
        """,
        [latest_month],
    ).fetchone()[0]
    segments = conn.execute(
        f"""
        SELECT s04_segment_name, SUM(sales) AS sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND s04_segment_name IS NOT NULL
          AND s04_segment_name != ''
          {VALID_ATTR_ROW_FILTER}
        GROUP BY s04_segment_name
        """,
        [latest_month],
    ).fetchall()
    ordered_segments = sorted(
        [{"name": row[0], "sales": row[1]} for row in segments],
        key=lambda row: (SEGMENT_ORDER.index(row["name"]) if row["name"] in SEGMENT_ORDER else 99, row["name"]),
    )
    tabs = []
    cards = []
    for seg_idx, segment in enumerate(ordered_segments):
        panel_id = f"combo-seg-{seg_idx + 1}"
        active_class = " active" if seg_idx == 0 else ""
        all_combos = conn.execute(
            f"""
            SELECT
                s05_price_band_standard,
                s05_color_family_standard,
                s05_compliance_standard,
                s05_bottle_craft_standard,
                s05_color_count_standard,
                SUM(sales) AS sales,
                SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
                COUNT(DISTINCT asin) AS asin_count,
                COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END) AS bt_asin_count
            FROM {COLOR_GEL_STD_TABLE}
            WHERE s_date = ?
              AND s04_segment_name = ?
              {VALID_ATTR_ROW_FILTER}
            GROUP BY s05_price_band_standard, s05_color_family_standard, s05_compliance_standard,
                     s05_bottle_craft_standard, s05_color_count_standard
            ORDER BY sales DESC, asin_count DESC
            """,
            [latest_month, segment["name"]],
        ).fetchall()
        top_combos = list(all_combos[:10])
        represented_price_bands = {row[0] for row in top_combos if row[0]}
        supplemental_combos: list[tuple[int, sqlite3.Row]] = []
        seen_supplemental_price_bands: set[str] = set()
        for rank, row in enumerate(all_combos, 1):
            price_band = row[0]
            if not price_band or price_band in represented_price_bands or price_band in seen_supplemental_price_bands:
                continue
            supplemental_combos.append((rank, row))
            seen_supplemental_price_bands.add(price_band)
        render_combos: list[tuple[str, sqlite3.Row, bool]] = [
            (str(idx), row, False) for idx, row in enumerate(top_combos, 1)
        ] + [(f"补{rank}", row, True) for rank, row in supplemental_combos]
        tabs.append(
            f"""
            <button class="combo-tab{active_class}" type="button" data-combo-tab="{panel_id}">
              <span>{esc(segment["name"])}</span>
              <small>{money_short(segment["sales"])}</small>
            </button>
            """
        )
        rows_html = []
        for rank_label, row, is_supplemental in render_combos:
            combo = {
                "price": row[0] or "",
                "color": row[1] or "",
                "hema": row[2] or "",
                "craft": row[3] or "",
                "count": row[4] or "",
                "sales": float(row[5] or 0),
                "bt_sales": float(row[6] or 0),
                "asin_count": row[7] or 0,
                "bt_asin_count": row[8] or 0,
            }
            bt_share = ratio(combo["bt_sales"], combo["sales"], 100)
            bt_products = fetch_combo_product_links(conn, latest_month, segment["name"], combo, 1)
            comp_products = fetch_combo_product_links(conn, latest_month, segment["name"], combo, 0)
            row_class = ' class="supplemental-row"' if is_supplemental else ""
            rank_note = '<span class="muted">价格带补充</span>' if is_supplemental else ""
            rows_html.append(
                f"""
                <tr{row_class}>
                  <td class="num">{esc(rank_label)}<br>{rank_note}</td>
                  <td>{esc(combo["price"])}</td>
                  <td>{esc(combo["color"])}</td>
                  <td>{esc(combo["hema"])}</td>
                  <td>{esc(combo["craft"])}</td>
                  <td>{esc(combo["count"])}</td>
                  <td class="num">{money_short(combo["sales"])}</td>
                  <td class="num">{money_short(combo["bt_sales"])}</td>
                  <td class="num">{pct(bt_share)}</td>
                  <td class="num">{combo["asin_count"]}<br><span class="muted">BT {combo["bt_asin_count"]}</span></td>
                  <td>{combo_product_links_html(bt_products)}</td>
                  <td>{combo_product_links_html(comp_products)}</td>
                </tr>
                """
            )
        cards.append(
            f"""
            <div class="combo-segment-block combo-tab-panel{active_class}" id="{panel_id}" data-combo-panel="{panel_id}">
              <div class="combo-seg-head"><h3>{esc(segment["name"])}</h3><span>Top {len(top_combos)} + 价格带补充 {len(supplemental_combos)} · 胶体销售额 {money_short(segment["sales"])}</span></div>
              <div class="combo-top-wrap">
                <table class="combo-top-table">
                  <thead><tr><th>#</th><th>价格段</th><th>颜色族</th><th>HEMA状态</th><th>瓶身工艺</th><th>颜色支数</th><th>组合销售额</th><th>BT 销售额</th><th>BT 占比</th><th>ASIN数</th><th>BT Top3</th><th>竞品 Top3</th></tr></thead>
                  <tbody>{''.join(rows_html)}</tbody>
                </table>
              </div>
            </div>
            """
        )
    return f"""
    <div class="combo-top-panel">
      <div class="combo-top-actions">
        <div>
          <h3>胶体 Top10 · 6维组合</h3>
          <p>按胶体切换查看 6维组合 Top10；若某个实际有销售的价格带未进入 Top10，会补充该价格带销售额最高的代表组合。完整底表共 {total_combos} 行，可下载 CSV。</p>
        </div>
        <a class="download-btn" href="{COMBO_CSV_NAME}" download>下载完整底表 CSV</a>
      </div>
      <div class="combo-tabs" role="tablist" aria-label="胶体 Top10 组合切换">
        {''.join(tabs)}
      </div>
      {''.join(cards)}
    </div>
    """


def fetch_price_signal_rows(conn: sqlite3.Connection, latest_month: str, market_bt_share: float) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT
            s05_price_band_standard,
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND s05_price_band_standard IS NOT NULL
          AND s05_price_band_standard != ''
          AND s05_price_band_standard != '未映射/待确认'
        GROUP BY s05_price_band_standard
        HAVING total_sales > 0
        """,
        [latest_month],
    ).fetchall()
    output = []
    for row in rows:
        total_sales = float(row[1] or 0)
        bt_sales = float(row[2] or 0)
        bt_share = ratio(bt_sales, total_sales, 100)
        gap_pp = float(market_bt_share or 0) - float(bt_share or 0)
        output.append(
            {
                "price_band": row[0],
                "total_sales": total_sales,
                "bt_sales": bt_sales,
                "bt_share_pct": bt_share,
                "gap_pp": gap_pp,
                "gap_sales": total_sales * max(gap_pp, 0) / 100,
            }
        )
    return output


def overview_signal_panel(
    conn: sqlite3.Connection,
    bt_rows: list[dict[str, Any]],
    latest: dict[str, Any],
    latest_month: str,
    yoy_month: str | None,
    share_yoy: float | None,
    source_filter: str,
) -> str:
    price_rows = fetch_price_signal_rows(conn, latest_month, float(latest.get("bt_share_pct") or 0))
    gap = max(price_rows, key=lambda row: row["gap_sales"], default=None)
    strong_candidates = [row for row in price_rows if row["total_sales"] >= 700_000 and row.get("bt_share_pct") is not None]
    if not strong_candidates:
        strong_candidates = [row for row in price_rows if row["total_sales"] >= 100_000 and row.get("bt_share_pct") is not None]
    strong = max(strong_candidates, key=lambda row: row["bt_share_pct"], default=None)
    peak = max(bt_rows, key=lambda row: float(row.get("total_sales") or 0))
    yoy_label = yoy_month or "去年同期"
    return f"""
    <div class="overview-signal">
      <div class="note-grid">
        <div class="note good"><strong>BT 仍是头部品牌</strong><p>{esc(latest_month)} BT 销售额市占率 {pct(latest.get("bt_share_pct"))}，较 {esc(yoy_label)} 变化 {pp(share_yoy)}；当前更像份额防守期，而不是纯增长期。</p></div>
        <div class="note risk"><strong>最大补位价格带</strong><p>{esc(gap["price_band"]) if gap else "-"} 销售额 {money_short(gap["total_sales"]) if gap else "-"}，BT 占比 {pct(gap.get("bt_share_pct")) if gap else "-"}，缺口约 {money_short(gap.get("gap_sales")) if gap else "-"}。</p></div>
        <div class="note"><strong>BT 强势价格带</strong><p>{esc(strong["price_band"]) if strong else "-"} BT 占比 {pct(strong.get("bt_share_pct")) if strong else "-"}；优先防守主力 SKU、利润和供给稳定性。</p></div>
      </div>
      <div class="trend-panel">
        <div class="trend-head">
          <div><div class="section-tag">M1 Trend / Share</div><h3>销售额、BT 与 Top5 品牌结构</h3><p>{esc(source_filter)}大盘在 {esc(peak["s_date"])} 达到区间峰值后回落，{esc(latest_month)} BT 销售额市占率 {pct(latest.get("bt_share_pct"))}，较 {esc(yoy_label)} 变化 {pp(share_yoy)}。</p></div>
          <span>{esc(bt_rows[0]["s_date"])} 至 {esc(latest_month)}</span>
        </div>
        {sales_share_combo_chart(bt_rows, source_filter)}
      </div>
    </div>
    """


def enrich_trend_rows_with_brand_stack(
    conn: sqlite3.Connection,
    rows: list[dict[str, Any]],
    latest_month: str,
    top_n: int = 5,
) -> list[dict[str, Any]]:
    dates = [str(row.get("s_date") or "") for row in rows if row.get("s_date")]
    if not dates:
        return rows
    bt_brand_keys = {"beetles gel polish", "btartbox", "btartboxnails"}
    competitor_n = max(top_n - 1, 1)
    top_rows = conn.execute(
        f"""
        SELECT COALESCE(NULLIF(TRIM(brand), ''), '未识别') AS brand,
               SUM(COALESCE(sales, 0)) AS sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND LOWER(COALESCE(TRIM(brand), '')) NOT IN ({",".join("?" for _ in bt_brand_keys)})
        GROUP BY brand
        HAVING sales > 0
        ORDER BY sales DESC
        LIMIT ?
        """,
        [latest_month, *sorted(bt_brand_keys), competitor_n],
    ).fetchall()
    top_brands = [str(row[0]) for row in top_rows if row[0]][:competitor_n]
    date_placeholders = ",".join("?" for _ in dates)
    by_month: dict[str, list[dict[str, Any]]] = {date: [] for date in dates}
    if top_brands:
        brand_placeholders = ",".join("?" for _ in top_brands)
        stack_rows = conn.execute(
            f"""
            SELECT s_date,
                   COALESCE(NULLIF(TRIM(brand), ''), '未识别') AS stack_brand,
                   SUM(COALESCE(sales, 0)) AS sales
            FROM {COLOR_GEL_STD_TABLE}
            WHERE s_date IN ({date_placeholders})
              AND CAST(COALESCE(amount, 0) AS REAL) >= 50
              AND COALESCE(NULLIF(TRIM(brand), ''), '未识别') IN ({brand_placeholders})
            GROUP BY s_date, stack_brand
            """,
            [*dates, *top_brands],
        ).fetchall()
        for s_date, brand, sales in stack_rows:
            by_month.setdefault(str(s_date), []).append({"brand": str(brand), "sales": float(sales or 0)})
    brand_order = {brand: idx for idx, brand in enumerate(["BT官方", *top_brands, "其他"])}
    output = []
    for row in rows:
        copied = dict(row)
        month = str(row.get("s_date") or "")
        competitor_stack = by_month.get(month, [])
        competitor_total = sum(float(item.get("sales") or 0) for item in competitor_stack)
        bt_sales = float(row.get("bt_sales") or 0)
        total_sales = float(row.get("total_sales") or 0)
        other_sales = max(total_sales - bt_sales - competitor_total, 0)
        stack = [{"brand": "BT官方", "sales": bt_sales}, *competitor_stack]
        if other_sales > 0:
            stack.append({"brand": "其他", "sales": other_sales})
        stack.sort(key=lambda item: brand_order.get(str(item.get("brand")), 999))
        copied["brand_stack"] = stack
        output.append(copied)
    return output


def fetch_segment_market_bt_kpis(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    previous_month: str | None,
    yoy_month: str | None,
    denominator_sales: float,
) -> dict[str, dict[str, Any]]:
    codes = [f"s04-{idx}" for idx in range(1, 9)]
    months = [latest_month]
    for month in [previous_month, yoy_month]:
        if month and month not in months:
            months.append(month)
    code_placeholders = ",".join("?" for _ in codes)
    month_placeholders = ",".join("?" for _ in months)
    rows = conn.execute(
        f"""
        SELECT
            s04_segment_code,
            s_date,
            SUM(sales) AS total_sales,
            SUM(amount) AS total_amount,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END) AS bt_amount,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(gross_profit, 0) ELSE 0 END) AS bt_gross_profit,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(operation_bonus_profit, 0) ELSE 0 END) AS bt_operation_profit
        FROM mid_color_gel_standardized_asin_monthly
        WHERE source_date = ?
          AND s_date IN ({month_placeholders})
          AND s04_segment_code IN ({code_placeholders})
        GROUP BY s04_segment_code, s_date
        """,
        [source_filter, *months, *codes],
    ).fetchall()
    by_code_month: dict[str, dict[str, dict[str, float]]] = {}
    for code, s_date, total_sales, total_amount, bt_sales, bt_amount, bt_gross_profit, bt_operation_profit in rows:
        by_code_month.setdefault(code, {})[s_date] = {
            "total_sales": float(total_sales or 0),
            "total_amount": float(total_amount or 0),
            "bt_sales": float(bt_sales or 0),
            "bt_amount": float(bt_amount or 0),
            "bt_gross_profit": float(bt_gross_profit or 0),
            "bt_operation_profit": float(bt_operation_profit or 0),
        }

    brand_rows = conn.execute(
        f"""
        SELECT s04_segment_code, COALESCE(NULLIF(brand,''), '品牌未识别') AS brand, SUM(sales) AS brand_sales
        FROM mid_color_gel_standardized_asin_monthly
        WHERE source_date = ?
          AND s_date = ?
          AND s04_segment_code IN ({code_placeholders})
        GROUP BY s04_segment_code, brand
        """,
        [source_filter, latest_month, *codes],
    ).fetchall()
    brand_by_code: dict[str, list[float]] = {}
    for code, _brand, brand_sales in brand_rows:
        brand_by_code.setdefault(code, []).append(float(brand_sales or 0))

    output: dict[str, dict[str, Any]] = {}
    for code in codes:
        current = by_code_month.get(code, {}).get(latest_month, {})
        previous = by_code_month.get(code, {}).get(previous_month, {}) if previous_month else {}
        yoy = by_code_month.get(code, {}).get(yoy_month, {}) if yoy_month else {}
        total_sales = current.get("total_sales", 0)
        total_amount = current.get("total_amount", 0)
        bt_sales = current.get("bt_sales", 0)
        bt_amount = current.get("bt_amount", 0)
        bt_gross_profit = current.get("bt_gross_profit", 0)
        bt_operation_profit = current.get("bt_operation_profit", 0)
        current_asp = ratio(total_sales, total_amount)
        yoy_asp = ratio(yoy.get("total_sales"), yoy.get("total_amount")) if yoy else None
        current_bt_asp = ratio(bt_sales, bt_amount)
        yoy_bt_asp = ratio(yoy.get("bt_sales"), yoy.get("bt_amount")) if yoy else None
        current_bt_gross_margin = ratio(bt_gross_profit, bt_sales, 100)
        yoy_bt_gross_margin = ratio(yoy.get("bt_gross_profit"), yoy.get("bt_sales"), 100) if yoy else None
        current_bt_profit_rate = ratio(bt_operation_profit, bt_sales, 100)
        previous_bt_share = ratio(previous.get("bt_sales"), previous.get("total_sales"), 100) if previous else None
        current_bt_share = ratio(bt_sales, total_sales, 100)
        previous_bt_profit_rate = ratio(previous.get("bt_operation_profit"), previous.get("bt_sales"), 100) if previous else None
        yoy_bt_profit_rate = ratio(yoy.get("bt_operation_profit"), yoy.get("bt_sales"), 100) if yoy else None
        brand_sales = sorted(brand_by_code.get(code, []), reverse=True)
        output[code] = {
            "total_sales": total_sales,
            "total_amount": total_amount,
            "avg_asp": current_asp,
            "market_share_pct": ratio(total_sales, denominator_sales, 100),
            "sales_yoy": delta(total_sales, yoy.get("total_sales") if yoy else None),
            "sales_mom": delta(total_sales, previous.get("total_sales") if previous else None),
            "amount_yoy": delta(total_amount, yoy.get("total_amount") if yoy else None),
            "amount_mom": delta(total_amount, previous.get("total_amount") if previous else None),
            "asp_yoy": delta(current_asp, yoy_asp),
            "top5_concentration_pct": ratio(sum(brand_sales[:5]), total_sales, 100),
            "bt_sales": bt_sales,
            "bt_amount": bt_amount,
            "bt_share_pct": current_bt_share,
            "bt_avg_asp": current_bt_asp,
            "bt_gross_profit": bt_gross_profit,
            "bt_gross_margin_pct": current_bt_gross_margin,
            "bt_operation_profit": bt_operation_profit,
            "bt_profit_rate_pct": current_bt_profit_rate,
            "bt_sales_yoy": delta(bt_sales, yoy.get("bt_sales") if yoy else None),
            "bt_sales_mom": delta(bt_sales, previous.get("bt_sales") if previous else None),
            "bt_amount_yoy": delta(bt_amount, yoy.get("bt_amount") if yoy else None),
            "bt_amount_mom": delta(bt_amount, previous.get("bt_amount") if previous else None),
            "bt_asp_yoy": delta(current_bt_asp, yoy_bt_asp),
            "bt_gross_profit_yoy": delta(bt_gross_profit, yoy.get("bt_gross_profit") if yoy else None),
            "bt_gross_margin_yoy_pp": (
                current_bt_gross_margin - yoy_bt_gross_margin
                if current_bt_gross_margin is not None and yoy_bt_gross_margin is not None
                else None
            ),
            "bt_operation_profit_yoy": delta(bt_operation_profit, yoy.get("bt_operation_profit") if yoy else None),
            "bt_operation_profit_mom": delta(bt_operation_profit, previous.get("bt_operation_profit") if previous else None),
            "bt_share_mom_pp": (
                current_bt_share - previous_bt_share
                if current_bt_share is not None and previous_bt_share is not None
                else None
            ),
            "bt_profit_rate_yoy_pp": (
                current_bt_profit_rate - yoy_bt_profit_rate
                if current_bt_profit_rate is not None and yoy_bt_profit_rate is not None
                else None
            ),
            "bt_profit_rate_mom_pp": (
                current_bt_profit_rate - previous_bt_profit_rate
                if current_bt_profit_rate is not None and previous_bt_profit_rate is not None
                else None
            ),
        }
    return output


def segment_market_bt_blocks(title: str, data: dict[str, Any]) -> str:
    return f"""
    <div class="segment-kpi-pair">
      <section class="subpanel">
        <div class="subpanel-title">★ 市场大盘 · {esc(title)}</div>
        <div class="kpi-grid compact">
          {kpi("大盘销售额", money_short(data.get("total_sales")), join_change_text(change_html("MoM", data.get("sales_mom")), change_html("YoY", data.get("sales_yoy"))), note_html=True)}
          {kpi("大盘销量", num(data.get("total_amount")), join_change_text(change_html("MoM", data.get("amount_mom")), change_html("YoY", data.get("amount_yoy"))), note_html=True)}
          {kpi("大盘 ASP", money(data.get("avg_asp")), f"YoY {pct(data.get('asp_yoy'), True)}")}
          {kpi("占大盘", pct(data.get("market_share_pct")), "销售额占比")}
          {kpi("Top 5 集中度", pct(data.get("top5_concentration_pct")), "CR5")}
        </div>
      </section>
      <section class="subpanel">
        <div class="subpanel-title">★ BT · {esc(title)}</div>
        <div class="kpi-grid compact">
          {kpi("BT 销售额", money_short(data.get("bt_sales")), join_change_text(change_html("MoM", data.get("bt_sales_mom")), change_html("YoY", data.get("bt_sales_yoy"))), note_html=True)}
          {kpi("BT 销量", num(data.get("bt_amount")), join_change_text(change_html("MoM", data.get("bt_amount_mom")), change_html("YoY", data.get("bt_amount_yoy"))), note_html=True)}
          {kpi("BT 销售额市占率", pct(data.get("bt_share_pct")), join_change_text(change_html("环比", data.get("bt_share_mom_pp"), "benefit", "pp")), note_html=True)}
          {kpi("BT ASP", money(data.get("bt_avg_asp")), f"YoY {pct(data.get('bt_asp_yoy'), True)}")}
          {kpi("BT 运营渠道利润率", pct(data.get("bt_profit_rate_pct")), f"运营渠道利润额 {money_short(data.get('bt_operation_profit'))} / YoY {pp(data.get('bt_profit_rate_yoy_pp'))}")}
        </div>
      </section>
    </div>
    """


def fetch_segment_new_old_kpis(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
) -> dict[str, dict[str, Any]]:
    codes = [f"s04-{idx}" for idx in range(1, 9)]
    code_placeholders = ",".join("?" for _ in codes)
    month_start = f"{latest_month}-01"
    new_start_expr = "date(?, '-11 months')"
    rows = conn.execute(
        f"""
        WITH first_order AS (
            SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
            FROM bt_product_dimension
            WHERE asin IS NOT NULL AND asin != ''
            GROUP BY asin
        ),
        current_bt AS (
            SELECT
                std.s04_segment_code,
                std.asin,
                MAX(NULLIF(std.title, '')) AS title,
                MAX(NULLIF(std.image_url, '')) AS image_url,
                MAX(NULLIF(std.product_url, '')) AS product_url,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                SUM(COALESCE(std.gross_profit, 0)) AS gross_profit,
                SUM(COALESCE(std.operation_bonus_profit, 0)) AS operation_bonus_profit,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
                fo.first_order_date,
                CASE
                    WHEN fo.first_order_date IS NULL OR fo.first_order_date = '' THEN 'unknown'
                    WHEN date(fo.first_order_date) >= {new_start_expr}
                     AND date(fo.first_order_date) < date(?, '+1 month') THEN 'new'
                    ELSE 'old'
                END AS lifecycle
            FROM mid_color_gel_standardized_asin_monthly std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND std.is_bt = 1
              AND std.s04_segment_code IN ({code_placeholders})
            GROUP BY std.s04_segment_code, std.asin, fo.first_order_date
        )
        SELECT
            s04_segment_code,
            lifecycle,
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            SUM(gross_profit) AS gross_profit,
            SUM(operation_bonus_profit) AS operation_bonus_profit,
            COUNT(DISTINCT asin) AS sku_count,
            SUM(sales) * 1.0 / NULLIF(SUM(amount), 0) AS avg_asp,
            SUM(gross_profit) * 100.0 / NULLIF(SUM(sales), 0) AS gross_margin_pct,
            SUM(operation_bonus_profit) * 100.0 / NULLIF(SUM(sales), 0) AS profit_rate_pct
        FROM current_bt
        GROUP BY s04_segment_code, lifecycle
        """,
        [month_start, month_start, source_filter, latest_month, *codes],
    ).fetchall()
    output: dict[str, dict[str, Any]] = {
        code: {
            "new": {"sales": 0, "amount": 0, "gross_profit": 0, "operation_bonus_profit": 0, "gross_margin_pct": None, "profit_rate_pct": None, "sku_count": 0, "avg_asp": None, "top": []},
            "old": {"sales": 0, "amount": 0, "gross_profit": 0, "operation_bonus_profit": 0, "gross_margin_pct": None, "profit_rate_pct": None, "sku_count": 0, "avg_asp": None, "top": []},
            "unknown": {"sales": 0, "amount": 0, "gross_profit": 0, "operation_bonus_profit": 0, "gross_margin_pct": None, "profit_rate_pct": None, "sku_count": 0, "avg_asp": None, "top": []},
        }
        for code in codes
    }
    for code, lifecycle, sales, amount, gross_profit, operation_bonus_profit, sku_count, avg_asp, gross_margin_pct, profit_rate_pct in rows:
        bucket = output.setdefault(code, {}).setdefault(lifecycle, {})
        bucket.update(
            {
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
        )

    def top_products(code: str, lifecycle: str) -> list[dict[str, Any]]:
        lifecycle_condition = {
            "new": f"fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND date(fo.first_order_date) >= {new_start_expr} AND date(fo.first_order_date) < date(?, '+1 month')",
            "old": f"fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND NOT (date(fo.first_order_date) >= {new_start_expr} AND date(fo.first_order_date) < date(?, '+1 month'))",
            "unknown": "fo.first_order_date IS NULL OR fo.first_order_date = ''",
        }[lifecycle]
        params = [month_start, month_start] if lifecycle in {"new", "old"} else []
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
                MAX(NULLIF(std.title, '')) AS title,
                MAX(NULLIF(std.image_url, '')) AS image_url,
                MAX(NULLIF(std.product_url, '')) AS product_url,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
                MAX(fo.first_order_date) AS first_order_date
            FROM mid_color_gel_standardized_asin_monthly std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND std.is_bt = 1
              AND std.s04_segment_code = ?
              AND ({lifecycle_condition})
            GROUP BY std.asin
            ORDER BY sales DESC
            LIMIT 3
            """,
            [source_filter, latest_month, code, *params],
        ).fetchall()
        return [
            {
                "asin": row[0],
                "title": row[1],
                "image_url": row[2],
                "product_url": row[3],
                "sales": row[4],
                "amount": row[5],
                "asp": row[6],
                "first_order_date": row[7],
            }
            for row in rows
        ]

    for code in codes:
        for lifecycle in ("new", "old", "unknown"):
            output[code][lifecycle]["top"] = top_products(code, lifecycle)
        total_bt_sales = sum(output[code][bucket]["sales"] for bucket in ("new", "old", "unknown"))
        for lifecycle in ("new", "old", "unknown"):
            output[code][lifecycle]["share_pct"] = ratio(output[code][lifecycle]["sales"], total_bt_sales, 100)
    return output


def lifecycle_product_links(products: list[dict[str, Any]]) -> str:
    if not products:
        return '<span class="muted">暂无在售 ASIN</span>'
    return "<br>".join(
        f'<a class="lnk" href="{esc(item.get("product_url") or product_link(item.get("asin") or ""))}" target="_blank" rel="noreferrer">{esc(item.get("asin"))}</a>'
        f' <span class="muted">{money_short(item.get("sales"))} / ASP {money(item.get("asp"))}</span>'
        for item in products
    )


def segment_lifecycle_block(title: str, data: dict[str, Any]) -> str:
    new = data.get("new", {})
    old = data.get("old", {})
    unknown = data.get("unknown", {})
    unknown_note = ""
    if float(unknown.get("sales") or 0) > 0 or int(unknown.get("sku_count") or 0) > 0:
        unknown_note = f'<p class="life-note">另有首单日期待补：{money_short(unknown.get("sales"))} / {int(unknown.get("sku_count") or 0)} 个 SKU，未并入新老品判断。</p>'
    return f"""
    <div class="mini-head">★ 新品 VS 老品（BT · {esc(title)}）</div>
    <div class="life-grid">
      <div class="life-card life-new">
        <div class="life-head"><strong>新品（T-12M 内上架）</strong><span>销售额占比 {pct(new.get("share_pct"))}</span></div>
        <div class="life-metrics">销售额 {money_short(new.get("sales"))} / SKU 数 {int(new.get("sku_count") or 0)} / 平均 ASP {money(new.get("avg_asp"))} / 运营渠道利润率 {pct(new.get("profit_rate_pct"))} / 运营渠道利润额 {money_short(new.get("operation_bonus_profit"))}</div>
        <div class="life-products">{lifecycle_product_links(new.get("top", []))}</div>
      </div>
      <div class="life-card life-old">
        <div class="life-head"><strong>老品（> T-12M）</strong><span>销售额占比 {pct(old.get("share_pct"))}</span></div>
        <div class="life-metrics">销售额 {money_short(old.get("sales"))} / SKU 数 {int(old.get("sku_count") or 0)} / 平均 ASP {money(old.get("avg_asp"))} / 运营渠道利润率 {pct(old.get("profit_rate_pct"))} / 运营渠道利润额 {money_short(old.get("operation_bonus_profit"))}</div>
        <div class="life-products">{lifecycle_product_links(old.get("top", []))}</div>
      </div>
    </div>
    {unknown_note}
    """


def price_band_sort_key(value: str | None) -> tuple[int, float, str]:
    label = value or ""
    if label == "未映射/待确认":
        return (2, 9999, label)
    match = re.search(r"\d+(?:\.\d+)?", label)
    if match:
        return (0, float(match.group(0)), label)
    return (1, 9999, label)


STANDARD_DIM_FIELDS = {
    "s05_price_band_standard",
    "s05_color_family_standard",
    "s05_compliance_standard",
    "s05_bottle_craft_standard",
    "s05_color_count_standard",
}


def ensure_standard_dim_field(field: str) -> str:
    if field not in STANDARD_DIM_FIELDS:
        raise ValueError(f"Unsupported dimension field: {field}")
    return field


def standard_dim_sort_key(field: str, value: str | None) -> tuple[int, float, str]:
    label = value or ""
    if label == "未映射/待确认":
        return (2, 9999, label)
    if field == "s05_price_band_standard":
        return price_band_sort_key(label)
    if field == "s05_color_count_standard":
        match = re.search(r"\d+(?:\.\d+)?", label)
        if match:
            return (0, float(match.group(0)), label)
    return (0, 9999, label)


def fetch_dimension_lifecycle_summary(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    field: str,
) -> list[dict[str, Any]]:
    field = ensure_standard_dim_field(field)
    month_start = f"{latest_month}-01"
    new_start_expr = "date(?, '-11 months')"
    rows = conn.execute(
        f"""
        WITH first_order AS (
            SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
            FROM bt_product_dimension
            WHERE asin IS NOT NULL AND asin != ''
            GROUP BY asin
        ),
        current_bt AS (
            SELECT
                std.{field} AS dimension_value,
                std.asin,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                SUM(COALESCE(std.operation_bonus_profit, 0)) AS operation_profit,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
                CASE
                    WHEN fo.first_order_date IS NULL OR fo.first_order_date = '' THEN 'unknown'
                    WHEN date(fo.first_order_date) >= {new_start_expr}
                     AND date(fo.first_order_date) < date(?, '+1 month') THEN 'new'
                    ELSE 'old'
                END AS lifecycle
            FROM {COLOR_GEL_STD_TABLE} std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND std.is_bt = 1
              AND std.{field} IS NOT NULL
              AND std.{field} != ''
              AND std.{field} != '未映射/待确认'
            GROUP BY std.{field}, std.asin, fo.first_order_date
        )
        SELECT
            dimension_value,
            lifecycle,
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            COUNT(DISTINCT asin) AS sku_count,
            SUM(sales) * 1.0 / NULLIF(SUM(amount), 0) AS avg_asp,
            SUM(operation_profit) AS operation_profit,
            SUM(operation_profit) * 100.0 / NULLIF(SUM(sales), 0) AS profit_rate_pct
        FROM current_bt
        GROUP BY dimension_value, lifecycle
        """,
        [month_start, month_start, source_filter, latest_month],
    ).fetchall()

    output: dict[str, dict[str, Any]] = {}
    for value, lifecycle, sales, amount, sku_count, avg_asp, operation_profit, profit_rate_pct in rows:
        bucket = output.setdefault(
            value,
            {
                "dimension_value": value,
                "new": {"sales": 0, "amount": 0, "sku_count": 0, "avg_asp": None, "operation_profit": 0, "profit_rate_pct": None, "top": []},
                "old": {"sales": 0, "amount": 0, "sku_count": 0, "avg_asp": None, "operation_profit": 0, "profit_rate_pct": None, "top": []},
                "unknown": {"sales": 0, "amount": 0, "sku_count": 0, "avg_asp": None, "operation_profit": 0, "profit_rate_pct": None, "top": []},
            },
        )
        bucket[lifecycle].update(
            {
                "sales": float(sales or 0),
                "amount": float(amount or 0),
                "sku_count": int(sku_count or 0),
                "avg_asp": float(avg_asp) if avg_asp is not None else None,
                "operation_profit": float(operation_profit or 0),
                "profit_rate_pct": float(profit_rate_pct) if profit_rate_pct is not None else None,
                "top": [],
            }
        )

    def top_products(value: str, lifecycle: str) -> list[dict[str, Any]]:
        lifecycle_condition = {
            "new": f"fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND date(fo.first_order_date) >= {new_start_expr} AND date(fo.first_order_date) < date(?, '+1 month')",
            "old": f"fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND NOT (date(fo.first_order_date) >= {new_start_expr} AND date(fo.first_order_date) < date(?, '+1 month'))",
            "unknown": "fo.first_order_date IS NULL OR fo.first_order_date = ''",
        }[lifecycle]
        params = [month_start, month_start] if lifecycle in {"new", "old"} else []
        product_rows = conn.execute(
            f"""
            WITH first_order AS (
                SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
                FROM bt_product_dimension
                WHERE asin IS NOT NULL AND asin != ''
                GROUP BY asin
            )
            SELECT
                std.asin,
                MAX(NULLIF(std.brand, '')) AS brand,
                MAX(NULLIF(std.title, '')) AS title,
                MAX(NULLIF(std.image_url, '')) AS image_url,
                MAX(NULLIF(std.product_url, '')) AS product_url,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp
            FROM {COLOR_GEL_STD_TABLE} std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND std.is_bt = 1
              AND std.{field} = ?
              AND ({lifecycle_condition})
            GROUP BY std.asin
            ORDER BY sales DESC
            LIMIT 3
            """,
            [source_filter, latest_month, value, *params],
        ).fetchall()
        return [
            {"asin": row[0], "brand": row[1] or "BT", "title": row[2], "image_url": row[3], "product_url": row[4], "sales": row[5], "amount": row[6], "asp": row[7]}
            for row in product_rows
        ]

    for value, data in output.items():
        total_sales = sum(data[bucket]["sales"] for bucket in ("new", "old", "unknown"))
        for lifecycle in ("new", "old", "unknown"):
            data[lifecycle]["share_pct"] = ratio(data[lifecycle]["sales"], total_sales, 100)
            data[lifecycle]["top"] = top_products(value, lifecycle)

    return sorted(output.values(), key=lambda row: standard_dim_sort_key(field, row["dimension_value"]))


def dimension_lifecycle_signal(row: dict[str, Any]) -> str:
    new = row.get("new", {})
    old = row.get("old", {})
    if float(new.get("sales") or 0) <= 0 and float(old.get("sales") or 0) <= 0:
        return "BT 暂无有效销售"
    if float(new.get("share_pct") or 0) >= 35:
        return "新品贡献高，适合看推新方向和定价是否有效"
    if float(old.get("share_pct") or 0) >= 80:
        return "老品主导，重点看是否进入衰退或需要翻新"
    if old.get("profit_rate_pct") is not None and float(old.get("profit_rate_pct") or 0) < 10:
        return "老品利润承压，先查促销/广告/物流"
    return "新老品结构相对均衡"


def dimension_lifecycle_block(rows: list[dict[str, Any]], dim_label: str) -> str:
    if not rows:
        return f'<div class="empty-note">暂无{esc(dim_label)}新老品数据</div>'
    body = []
    for row in rows:
        new = row.get("new", {})
        old = row.get("old", {})
        unknown = row.get("unknown", {})
        unknown_note = ""
        if float(unknown.get("sales") or 0) > 0:
            unknown_note = f'<br><span class="muted">首单待补 {money_short(unknown.get("sales"))}</span>'
        body.append(
            f"""
            <tr>
              <td><strong>{esc(row["dimension_value"])}</strong></td>
              <td>{money_short(new.get("sales"))}<br><span class="muted">占 {pct(new.get("share_pct"))} / SKU {int(new.get("sku_count") or 0)}</span>{unknown_note}</td>
              <td>{money(new.get("avg_asp"))}<br><span class="muted">运营渠道利润率 {pct(new.get("profit_rate_pct"))}</span></td>
              <td>{lifecycle_product_links(new.get("top", []))}</td>
              <td>{money_short(old.get("sales"))}<br><span class="muted">占 {pct(old.get("share_pct"))} / SKU {int(old.get("sku_count") or 0)}</span></td>
              <td>{money(old.get("avg_asp"))}<br><span class="muted">运营渠道利润率 {pct(old.get("profit_rate_pct"))}</span></td>
              <td>{lifecycle_product_links(old.get("top", []))}</td>
              <td>{esc(dimension_lifecycle_signal(row))}</td>
            </tr>
            """
        )
    return f"""
    <div class="mini-head">★ BT {esc(dim_label)} · 新品 VS 老品</div>
    <div class="wide-table-wrap">
      <table class="price-life-table">
        <thead><tr><th>{esc(dim_label)}</th><th>新品销售额</th><th>新品 ASP / 运营渠道利润率</th><th>新品 Top ASIN</th><th>老品销售额</th><th>老品 ASP / 运营渠道利润率</th><th>老品 Top ASIN</th><th>判断</th></tr></thead>
        <tbody>{''.join(body)}</tbody>
      </table>
    </div>
    """


def fetch_dimension_product_groups(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    field: str,
) -> list[dict[str, Any]]:
    field = ensure_standard_dim_field(field)
    summary_rows = conn.execute(
        f"""
        SELECT
            {field} AS dimension_value,
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE source_date = ?
          AND s_date = ?
          AND {field} IS NOT NULL
          AND {field} != ''
          AND {field} != '未映射/待确认'
        GROUP BY {field}
        HAVING total_sales > 0
        """,
        [source_filter, latest_month],
    ).fetchall()

    def top_products(value: str, is_bt: int) -> list[dict[str, Any]]:
        rows = conn.execute(
            f"""
            SELECT
                asin,
                COALESCE(MAX(NULLIF(brand,'')), {'"BT"' if is_bt else "'品牌未识别'"}) AS brand,
                MAX(NULLIF(title,'')) AS title,
                MAX(NULLIF(image_url,'')) AS image_url,
                MAX(NULLIF(product_url,'')) AS product_url,
                SUM(sales) AS sales,
                SUM(amount) AS amount,
                AVG(CASE WHEN asp > 0 THEN asp END) AS asp
            FROM {COLOR_GEL_STD_TABLE}
            WHERE source_date = ?
              AND s_date = ?
              AND is_bt = ?
              AND {field} = ?
            GROUP BY asin
            HAVING SUM(sales) > 0
            ORDER BY sales DESC
            LIMIT 3
            """,
            [source_filter, latest_month, is_bt, value],
        ).fetchall()
        return [
            {"asin": row[0], "brand": row[1], "title": row[2], "image_url": row[3], "product_url": row[4], "sales": row[5], "amount": row[6], "asp": row[7]}
            for row in rows
        ]

    output = []
    for value, total_sales, bt_sales in summary_rows:
        output.append(
            {
                "dimension_value": value,
                "total_sales": float(total_sales or 0),
                "bt_sales": float(bt_sales or 0),
                "bt_share_pct": ratio(bt_sales, total_sales, 100),
                "bt_products": top_products(value, 1),
                "competitor_products": top_products(value, 0),
            }
        )
    return sorted(output, key=lambda row: standard_dim_sort_key(field, row["dimension_value"]))


def dimension_product_comparison_block(groups: list[dict[str, Any]], dim_label: str) -> str:
    if not groups:
        return f'<div class="empty-note">暂无{esc(dim_label)}产品对标数据</div>'
    blocks = []
    for idx, group in enumerate(groups):
        open_attr = " open" if idx < 3 else ""
        blocks.append(
            f"""
            <details class="price-compare-block"{open_attr}>
              <summary>
                <strong>{esc(group["dimension_value"])}</strong>
                <span>大盘 {money_short(group.get("total_sales"))} · BT 占比 {pct(group.get("bt_share_pct"))}</span>
              </summary>
              <div class="price-compare-grid">
                <section>
                  <h4>BT · TOP 3</h4>
                  <div class="price-prod-grid">{product_cards_inline(group.get("bt_products", []), "BT")}</div>
                </section>
                <section>
                  <h4>竞品 · TOP 3</h4>
                  <div class="price-prod-grid">{product_cards_inline(group.get("competitor_products", []), "竞品")}</div>
                </section>
              </div>
            </details>
            """
        )
    return f"""
    <div class="mini-head">★ BT VS 竞品 · 各{esc(dim_label)} TOP 3 产品</div>
    <p class="block-note">每个{esc(dim_label)}同时呈现 BT 与主要竞品的销售额 Top 3 产品；ASIN 可直接跳转 Amazon。</p>
    <div class="price-products-list">{''.join(blocks)}</div>
    """


def fetch_dimension_cost_rows(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    field: str,
) -> list[dict[str, Any]]:
    field = ensure_standard_dim_field(field)
    has_ads = table_exists(conn, "mid_bt_ads_monthly_asin")
    ads_join = """
        LEFT JOIN (
            SELECT
                s_date,
                asin,
                SUM(COALESCE(ad_spend, 0)) AS station_ad_spend,
                SUM(COALESCE(total_sales, 0)) AS station_total_sales
            FROM mid_bt_ads_monthly_asin
            GROUP BY s_date, asin
        ) ads ON ads.s_date = cg.s_date AND ads.asin = cg.asin
    """ if has_ads else ""
    ads_expr = "SUM(COALESCE(ads.station_ad_spend, 0))" if has_ads else "0"
    ads_sales_expr = "SUM(COALESCE(ads.station_total_sales, 0))" if has_ads else "0"
    rows = conn.execute(
        f"""
        SELECT
            cg.{field} AS dimension_value,
            SUM(cg.sales) AS sales,
            SUM(cg.amount) AS amount,
            SUM(COALESCE(cg.gross_profit, 0)) AS gross_profit,
            SUM(COALESCE(cg.operation_bonus_profit, 0)) AS operation_profit,
            {ads_expr} AS station_ad_spend,
            {ads_sales_expr} AS station_total_sales,
            SUM(COALESCE(cg.logistics_fba_fee, 0)) AS logistics_fba_fee,
            SUM(COALESCE(cg.logistics_inbound_fee, 0)) AS logistics_inbound_fee,
            SUM(COALESCE(cg.purchase_cost, 0)) AS purchase_cost,
            SUM(COALESCE(cg.return_count, 0)) AS return_count,
            COUNT(DISTINCT cg.asin) AS asin_count
        FROM {COLOR_GEL_STD_TABLE} cg
        {ads_join}
        WHERE cg.source_date = ?
          AND cg.s_date = ?
          AND cg.is_bt = 1
          AND cg.{field} IS NOT NULL
          AND cg.{field} != ''
          AND cg.{field} != '未映射/待确认'
        GROUP BY cg.{field}
        HAVING sales > 0
        """,
        [source_filter, latest_month],
    ).fetchall()
    output = []
    for row in rows:
        sales = float(row[1] or 0)
        amount = float(row[2] or 0)
        output.append(
            {
                "dimension_value": row[0],
                "sales": sales,
                "amount": amount,
                "gross_profit": float(row[3] or 0),
                "operation_profit": float(row[4] or 0),
                "station_ad_spend": float(row[5] or 0),
                "station_total_sales": float(row[6] or 0),
                "logistics_fba_fee": float(row[7] or 0),
                "logistics_inbound_fee": float(row[8] or 0),
                "purchase_cost": float(row[9] or 0),
                "return_count": float(row[10] or 0),
                "asin_count": int(row[11] or 0),
                "gross_margin_pct": ratio(row[3], sales, 100),
                "profit_rate_pct": ratio(row[4], sales, 100),
                "station_ads_tacos_pct": cost_rate(row[5], row[6]),
                "fba_rate_pct": cost_rate(row[7], sales),
                "inbound_rate_pct": cost_rate(row[8], sales),
                "purchase_rate_pct": cost_rate(row[9], sales),
                "return_rate_pct": ratio(row[10], amount, 100),
            }
        )
    return sorted(output, key=lambda item: standard_dim_sort_key(field, item["dimension_value"]))


def dimension_cost_block(rows: list[dict[str, Any]], dim_label: str) -> str:
    if not rows:
        return f'<div class="empty-note">暂无{esc(dim_label)}成本利润数据</div>'
    body = []
    for row in rows:
        body.append(
            f"""
            <tr>
              <td><strong>{esc(row["dimension_value"])}</strong><br><span class="muted">BT {money_short(row.get("sales"))} / SKU {row.get("asin_count")}</span></td>
              <td class="num">{pct(row.get("station_ads_tacos_pct"))}<br><span class="muted">{money_short(row.get("station_ad_spend"))} / {money_short(row.get("station_total_sales"))}</span></td>
              <td class="num">{pct(row.get("fba_rate_pct"))}<br><span class="muted">{money_short(row.get("logistics_fba_fee"))}</span></td>
              <td class="num">{pct(row.get("inbound_rate_pct"))}<br><span class="muted">{money_short(row.get("logistics_inbound_fee"))}</span></td>
              <td class="num">{pct(row.get("purchase_rate_pct"))}<br><span class="muted">{money_short(row.get("purchase_cost"))}</span></td>
              <td class="num">{pct(row.get("return_rate_pct"))}<br><span class="muted">{num(row.get("return_count"))}</span></td>
              <td class="num">{pct(row.get("profit_rate_pct"))}<br><span class="muted">{money_short(row.get("operation_profit"))}</span></td>
              <td>{esc(price_cost_signal(row))}</td>
            </tr>
            """
        )
    return f"""
    <div class="mini-head">★ BT {esc(dim_label)} · 成本结构与利润表现</div>
    <p class="block-note">站内广告 TACoS = 广告月表 ad_spend / 广告月表 SalesAmount；采购费仅产品成本；物流费拆成 FBA尾程与头程，不与采购费交叉。</p>
    <table class="price-cost-table">
      <thead><tr><th>{esc(dim_label)}</th><th>站内广告 TACoS</th><th>FBA尾程费比</th><th>头程物流费比</th><th>采购费比</th><th>退货率</th><th>运营渠道利润率</th><th>判断</th></tr></thead>
      <tbody>{''.join(body)}</tbody>
    </table>
    """


def fetch_price_lifecycle_summary(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
) -> list[dict[str, Any]]:
    month_start = f"{latest_month}-01"
    new_start_expr = "date(?, '-11 months')"
    rows = conn.execute(
        f"""
        WITH first_order AS (
            SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
            FROM bt_product_dimension
            WHERE asin IS NOT NULL AND asin != ''
            GROUP BY asin
        ),
        current_bt AS (
            SELECT
                std.s05_price_band_standard AS price_band,
                std.asin,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                SUM(COALESCE(std.operation_bonus_profit, 0)) AS operation_profit,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
                CASE
                    WHEN fo.first_order_date IS NULL OR fo.first_order_date = '' THEN 'unknown'
                    WHEN date(fo.first_order_date) >= {new_start_expr}
                     AND date(fo.first_order_date) < date(?, '+1 month') THEN 'new'
                    ELSE 'old'
                END AS lifecycle
            FROM {COLOR_GEL_STD_TABLE} std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND std.is_bt = 1
              AND std.s05_price_band_standard IS NOT NULL
              AND std.s05_price_band_standard != ''
              AND std.s05_price_band_standard != '未映射/待确认'
            GROUP BY std.s05_price_band_standard, std.asin, fo.first_order_date
        )
        SELECT
            price_band,
            lifecycle,
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            COUNT(DISTINCT asin) AS sku_count,
            SUM(sales) * 1.0 / NULLIF(SUM(amount), 0) AS avg_asp,
            SUM(operation_profit) AS operation_profit,
            SUM(operation_profit) * 100.0 / NULLIF(SUM(sales), 0) AS profit_rate_pct
        FROM current_bt
        GROUP BY price_band, lifecycle
        """,
        [month_start, month_start, source_filter, latest_month],
    ).fetchall()

    output: dict[str, dict[str, Any]] = {}
    for price_band, lifecycle, sales, amount, sku_count, avg_asp, operation_profit, profit_rate_pct in rows:
        bucket = output.setdefault(
            price_band,
            {
                "price_band": price_band,
                "new": {"sales": 0, "amount": 0, "sku_count": 0, "avg_asp": None, "operation_profit": 0, "profit_rate_pct": None, "top": []},
                "old": {"sales": 0, "amount": 0, "sku_count": 0, "avg_asp": None, "operation_profit": 0, "profit_rate_pct": None, "top": []},
                "unknown": {"sales": 0, "amount": 0, "sku_count": 0, "avg_asp": None, "operation_profit": 0, "profit_rate_pct": None, "top": []},
            },
        )
        bucket[lifecycle].update(
            {
                "sales": float(sales or 0),
                "amount": float(amount or 0),
                "sku_count": int(sku_count or 0),
                "avg_asp": float(avg_asp) if avg_asp is not None else None,
                "operation_profit": float(operation_profit or 0),
                "profit_rate_pct": float(profit_rate_pct) if profit_rate_pct is not None else None,
                "top": [],
            }
        )

    def top_products(price_band: str, lifecycle: str) -> list[dict[str, Any]]:
        lifecycle_condition = {
            "new": f"fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND date(fo.first_order_date) >= {new_start_expr} AND date(fo.first_order_date) < date(?, '+1 month')",
            "old": f"fo.first_order_date IS NOT NULL AND fo.first_order_date != '' AND NOT (date(fo.first_order_date) >= {new_start_expr} AND date(fo.first_order_date) < date(?, '+1 month'))",
            "unknown": "fo.first_order_date IS NULL OR fo.first_order_date = ''",
        }[lifecycle]
        params = [month_start, month_start] if lifecycle in {"new", "old"} else []
        product_rows = conn.execute(
            f"""
            WITH first_order AS (
                SELECT asin, MIN(NULLIF(first_order_date, '')) AS first_order_date
                FROM bt_product_dimension
                WHERE asin IS NOT NULL AND asin != ''
                GROUP BY asin
            )
            SELECT
                std.asin,
                MAX(NULLIF(std.brand, '')) AS brand,
                MAX(NULLIF(std.title, '')) AS title,
                MAX(NULLIF(std.image_url, '')) AS image_url,
                MAX(NULLIF(std.product_url, '')) AS product_url,
                SUM(std.sales) AS sales,
                SUM(std.amount) AS amount,
                AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp
            FROM {COLOR_GEL_STD_TABLE} std
            LEFT JOIN first_order fo ON std.asin = fo.asin
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND std.is_bt = 1
              AND std.s05_price_band_standard = ?
              AND ({lifecycle_condition})
            GROUP BY std.asin
            ORDER BY sales DESC
            LIMIT 3
            """,
            [source_filter, latest_month, price_band, *params],
        ).fetchall()
        return [
            {"asin": row[0], "brand": row[1] or "BT", "title": row[2], "image_url": row[3], "product_url": row[4], "sales": row[5], "amount": row[6], "asp": row[7]}
            for row in product_rows
        ]

    for price_band, data in output.items():
        total_sales = sum(data[bucket]["sales"] for bucket in ("new", "old", "unknown"))
        for lifecycle in ("new", "old", "unknown"):
            data[lifecycle]["share_pct"] = ratio(data[lifecycle]["sales"], total_sales, 100)
            data[lifecycle]["top"] = top_products(price_band, lifecycle)

    return sorted(output.values(), key=lambda row: price_band_sort_key(row["price_band"]))


def price_lifecycle_signal(row: dict[str, Any]) -> str:
    new = row.get("new", {})
    old = row.get("old", {})
    if float(new.get("sales") or 0) <= 0 and float(old.get("sales") or 0) <= 0:
        return "BT 暂无有效销售"
    if float(new.get("share_pct") or 0) >= 35:
        return "新品拉动明显，适合看推新定价和ASP升级"
    if float(old.get("share_pct") or 0) >= 80:
        return "老品主导，重点看价格带是否被下移侵蚀"
    if old.get("profit_rate_pct") is not None and float(old.get("profit_rate_pct") or 0) < 10:
        return "老品利润承压，先查促销/广告/物流"
    return "新老品结构相对均衡"


def price_lifecycle_block(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<div class="empty-note">暂无价格段新老品数据</div>'
    body = []
    for row in rows:
        new = row.get("new", {})
        old = row.get("old", {})
        unknown = row.get("unknown", {})
        unknown_note = ""
        if float(unknown.get("sales") or 0) > 0:
            unknown_note = f'<br><span class="muted">首单待补 {money_short(unknown.get("sales"))}</span>'
        body.append(
            f"""
            <tr>
              <td><strong>{esc(row["price_band"])}</strong></td>
              <td>{money_short(new.get("sales"))}<br><span class="muted">占 {pct(new.get("share_pct"))} / SKU {int(new.get("sku_count") or 0)}</span>{unknown_note}</td>
              <td>{money(new.get("avg_asp"))}<br><span class="muted">运营渠道利润率 {pct(new.get("profit_rate_pct"))}</span></td>
              <td>{lifecycle_product_links(new.get("top", []))}</td>
              <td>{money_short(old.get("sales"))}<br><span class="muted">占 {pct(old.get("share_pct"))} / SKU {int(old.get("sku_count") or 0)}</span></td>
              <td>{money(old.get("avg_asp"))}<br><span class="muted">运营渠道利润率 {pct(old.get("profit_rate_pct"))}</span></td>
              <td>{lifecycle_product_links(old.get("top", []))}</td>
              <td>{esc(price_lifecycle_signal(row))}</td>
            </tr>
            """
        )
    return f"""
    <div class="mini-head">★ BT 价格段 · 新品 VS 老品</div>
    <div class="wide-table-wrap">
      <table class="price-life-table">
        <thead><tr><th>价格段</th><th>新品销售额</th><th>新品 ASP / 运营渠道利润率</th><th>新品 Top ASIN</th><th>老品销售额</th><th>老品 ASP / 运营渠道利润率</th><th>老品 Top ASIN</th><th>判断</th></tr></thead>
        <tbody>{''.join(body)}</tbody>
      </table>
    </div>
    """


def fetch_price_product_groups(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
) -> list[dict[str, Any]]:
    summary_rows = conn.execute(
        f"""
        SELECT
            s05_price_band_standard,
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE source_date = ?
          AND s_date = ?
          AND s05_price_band_standard IS NOT NULL
          AND s05_price_band_standard != ''
          AND s05_price_band_standard != '未映射/待确认'
        GROUP BY s05_price_band_standard
        HAVING total_sales > 0
        """,
        [source_filter, latest_month],
    ).fetchall()

    def top_products(price_band: str, is_bt: int) -> list[dict[str, Any]]:
        rows = conn.execute(
            f"""
            SELECT
                asin,
                COALESCE(MAX(NULLIF(brand,'')), {'"BT"' if is_bt else "'品牌未识别'"}) AS brand,
                MAX(NULLIF(title,'')) AS title,
                MAX(NULLIF(image_url,'')) AS image_url,
                MAX(NULLIF(product_url,'')) AS product_url,
                SUM(sales) AS sales,
                SUM(amount) AS amount,
                AVG(CASE WHEN asp > 0 THEN asp END) AS asp
            FROM {COLOR_GEL_STD_TABLE}
            WHERE source_date = ?
              AND s_date = ?
              AND is_bt = ?
              AND s05_price_band_standard = ?
            GROUP BY asin
            HAVING SUM(sales) > 0
            ORDER BY sales DESC
            LIMIT 3
            """,
            [source_filter, latest_month, is_bt, price_band],
        ).fetchall()
        return [
            {"asin": row[0], "brand": row[1], "title": row[2], "image_url": row[3], "product_url": row[4], "sales": row[5], "amount": row[6], "asp": row[7]}
            for row in rows
        ]

    output = []
    for price_band, total_sales, bt_sales in summary_rows:
        output.append(
            {
                "price_band": price_band,
                "total_sales": float(total_sales or 0),
                "bt_sales": float(bt_sales or 0),
                "bt_share_pct": ratio(bt_sales, total_sales, 100),
                "bt_products": top_products(price_band, 1),
                "competitor_products": top_products(price_band, 0),
            }
        )
    return sorted(output, key=lambda row: price_band_sort_key(row["price_band"]))


def product_cards_inline(products: list[dict[str, Any]], label: str) -> str:
    return "".join(product_card(item, f"{label} #{idx}") for idx, item in enumerate(products[:3], 1)) or '<div class="empty-note">暂无产品</div>'


def price_product_comparison_block(groups: list[dict[str, Any]]) -> str:
    if not groups:
        return '<div class="empty-note">暂无价格段产品对标数据</div>'
    blocks = []
    for idx, group in enumerate(groups):
        open_attr = " open" if idx < 3 else ""
        blocks.append(
            f"""
            <details class="price-compare-block"{open_attr}>
              <summary>
                <strong>{esc(group["price_band"])}</strong>
                <span>大盘 {money_short(group.get("total_sales"))} · BT 占比 {pct(group.get("bt_share_pct"))}</span>
              </summary>
              <div class="price-compare-grid">
                <section>
                  <h4>BT · TOP 3</h4>
                  <div class="price-prod-grid">{product_cards_inline(group.get("bt_products", []), "BT")}</div>
                </section>
                <section>
                  <h4>竞品 · TOP 3</h4>
                  <div class="price-prod-grid">{product_cards_inline(group.get("competitor_products", []), "竞品")}</div>
                </section>
              </div>
            </details>
            """
        )
    return f"""
    <div class="mini-head">★ BT VS 竞品 · 各价格段 TOP 3 产品</div>
    <p class="block-note">每个价格段同时呈现 BT 与主要竞品的销售额 Top 3 产品；ASIN 可直接跳转 Amazon。</p>
    <div class="price-products-list">{''.join(blocks)}</div>
    """


def fetch_price_cost_rows(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
) -> list[dict[str, Any]]:
    has_ads = table_exists(conn, "mid_bt_ads_monthly_asin")
    ads_join = """
        LEFT JOIN (
            SELECT
                s_date,
                asin,
                SUM(COALESCE(ad_spend, 0)) AS station_ad_spend,
                SUM(COALESCE(total_sales, 0)) AS station_total_sales
            FROM mid_bt_ads_monthly_asin
            GROUP BY s_date, asin
        ) ads ON ads.s_date = cg.s_date AND ads.asin = cg.asin
    """ if has_ads else ""
    ads_expr = "SUM(COALESCE(ads.station_ad_spend, 0))" if has_ads else "0"
    ads_sales_expr = "SUM(COALESCE(ads.station_total_sales, 0))" if has_ads else "0"
    rows = conn.execute(
        f"""
        SELECT
            cg.s05_price_band_standard,
            SUM(cg.sales) AS sales,
            SUM(cg.amount) AS amount,
            SUM(COALESCE(cg.gross_profit, 0)) AS gross_profit,
            SUM(COALESCE(cg.operation_bonus_profit, 0)) AS operation_profit,
            {ads_expr} AS station_ad_spend,
            {ads_sales_expr} AS station_total_sales,
            SUM(COALESCE(cg.logistics_fba_fee, 0)) AS logistics_fba_fee,
            SUM(COALESCE(cg.logistics_inbound_fee, 0)) AS logistics_inbound_fee,
            SUM(COALESCE(cg.purchase_cost, 0)) AS purchase_cost,
            SUM(COALESCE(cg.return_count, 0)) AS return_count,
            COUNT(DISTINCT cg.asin) AS asin_count
        FROM {COLOR_GEL_STD_TABLE} cg
        {ads_join}
        WHERE cg.source_date = ?
          AND cg.s_date = ?
          AND cg.is_bt = 1
          AND cg.s05_price_band_standard IS NOT NULL
          AND cg.s05_price_band_standard != ''
          AND cg.s05_price_band_standard != '未映射/待确认'
        GROUP BY cg.s05_price_band_standard
        HAVING sales > 0
        """,
        [source_filter, latest_month],
    ).fetchall()
    output = []
    for row in rows:
        sales = float(row[1] or 0)
        amount = float(row[2] or 0)
        output.append(
            {
                "price_band": row[0],
                "sales": sales,
                "amount": amount,
                "gross_profit": float(row[3] or 0),
                "operation_profit": float(row[4] or 0),
                "station_ad_spend": float(row[5] or 0),
                "station_total_sales": float(row[6] or 0),
                "logistics_fba_fee": float(row[7] or 0),
                "logistics_inbound_fee": float(row[8] or 0),
                "purchase_cost": float(row[9] or 0),
                "return_count": float(row[10] or 0),
                "asin_count": int(row[11] or 0),
                "gross_margin_pct": ratio(row[3], sales, 100),
                "profit_rate_pct": ratio(row[4], sales, 100),
                "station_ads_tacos_pct": cost_rate(row[5], row[6]),
                "fba_rate_pct": cost_rate(row[7], sales),
                "inbound_rate_pct": cost_rate(row[8], sales),
                "purchase_rate_pct": cost_rate(row[9], sales),
                "return_rate_pct": ratio(row[10], amount, 100),
            }
        )
    return sorted(output, key=lambda item: price_band_sort_key(item["price_band"]))


def price_cost_signal(row: dict[str, Any]) -> str:
    profit = row.get("profit_rate_pct")
    ad = row.get("station_ads_tacos_pct") or 0
    fba = row.get("fba_rate_pct") or 0
    purchase = row.get("purchase_rate_pct") or 0
    returns = row.get("return_rate_pct") or 0
    if profit is not None and profit < 8:
        return "运营利润偏低，先查广告/物流/采购"
    if ad >= 12:
        return "广告费偏重，需看投放效率"
    if fba >= 35:
        return "FBA尾程压力高"
    if purchase >= 35:
        return "产品成本压力高"
    if returns >= 5:
        return "退货率偏高，需接VOC看原因"
    if profit is not None and profit >= 20:
        return "利润健康，可防守主力SKU"
    return "结构中性，结合产品对标判断"


def price_cost_block(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<div class="empty-note">暂无价格段成本利润数据</div>'
    body = []
    for row in rows:
        body.append(
            f"""
            <tr>
              <td><strong>{esc(row["price_band"])}</strong><br><span class="muted">BT {money_short(row.get("sales"))} / SKU {row.get("asin_count")}</span></td>
              <td class="num">{pct(row.get("station_ads_tacos_pct"))}<br><span class="muted">{money_short(row.get("station_ad_spend"))} / {money_short(row.get("station_total_sales"))}</span></td>
              <td class="num">{pct(row.get("fba_rate_pct"))}<br><span class="muted">{money_short(row.get("logistics_fba_fee"))}</span></td>
              <td class="num">{pct(row.get("inbound_rate_pct"))}<br><span class="muted">{money_short(row.get("logistics_inbound_fee"))}</span></td>
              <td class="num">{pct(row.get("purchase_rate_pct"))}<br><span class="muted">{money_short(row.get("purchase_cost"))}</span></td>
              <td class="num">{pct(row.get("return_rate_pct"))}<br><span class="muted">{num(row.get("return_count"))}</span></td>
              <td class="num">{pct(row.get("profit_rate_pct"))}<br><span class="muted">{money_short(row.get("operation_profit"))}</span></td>
              <td>{esc(price_cost_signal(row))}</td>
            </tr>
            """
        )
    return f"""
    <div class="mini-head">★ BT 价格段 · 成本结构与利润表现</div>
    <p class="block-note">站内广告 TACoS = 广告月表 ad_spend / 广告月表 SalesAmount；采购费仅产品成本；物流费拆成 FBA尾程与头程，不与采购费交叉。</p>
    <table class="price-cost-table">
      <thead><tr><th>价格段</th><th>站内广告 TACoS</th><th>FBA尾程费比</th><th>头程物流费比</th><th>采购费比</th><th>退货率</th><th>运营渠道利润率</th><th>判断</th></tr></thead>
      <tbody>{''.join(body)}</tbody>
    </table>
    """


def combine_conditions(*conditions: tuple[str, str, Any] | None) -> tuple[str, list[Any]]:
    clauses = []
    params: list[Any] = []
    for condition in conditions:
        clause, clause_params = dimension_condition_sql(condition)
        clauses.append(f"({clause})")
        params.extend(clause_params)
    return " AND ".join(clauses), params


def fetch_matrix_row_groups(conn: sqlite3.Connection, latest_month: str) -> list[dict[str, Any]]:
    def actual_defs(field: str) -> list[dict[str, Any]]:
        rows = conn.execute(
            f"""
            SELECT {field}, SUM(sales) AS total_sales
            FROM {COLOR_GEL_STD_TABLE}
            WHERE s_date = ?
              AND CAST(COALESCE(amount, 0) AS REAL) >= 50
              AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
              AND {field} IS NOT NULL
              AND {field} != ''
              AND {field} NOT LIKE '%未映射%'
              AND {field} NOT LIKE '%待确认%'
            GROUP BY {field}
            HAVING total_sales > 0
            ORDER BY total_sales DESC, {field}
            """,
            [latest_month],
        ).fetchall()
        if field == "s05_color_count_standard":
            rows = sorted(rows, key=lambda row: standard_dim_sort_key(field, row[0]))
        return [
            {"label": row[0], "condition": (field, "=", row[0])}
            for row in rows
        ]

    return [
        {"label": "颜色支数", "field": "s05_color_count_standard", "rows": actual_defs("s05_color_count_standard")},
        {"label": "颜色族", "field": "s05_color_family_standard", "rows": actual_defs("s05_color_family_standard")},
        {"label": "HEMA状态", "field": "s05_compliance_standard", "rows": actual_defs("s05_compliance_standard")},
        {"label": "瓶身工艺", "field": "s05_bottle_craft_standard", "rows": actual_defs("s05_bottle_craft_standard")},
    ]


def fetch_matrix_top_products(
    conn: sqlite3.Connection,
    latest_month: str,
    segment_code: str,
    condition_sql: str,
    params: list[Any],
    is_bt: int,
    limit: int = 3,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT
            asin,
            COALESCE(MAX(NULLIF(brand,'')), {'"BT"' if is_bt else "'品牌未识别'"}) AS brand,
            SUM(sales) AS sales,
            AVG(CASE WHEN asp > 0 THEN asp END) AS asp,
            MAX(NULLIF(product_url,'')) AS product_url
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date = ?
          AND s04_segment_code = ?
          AND CAST(COALESCE(is_bt, 0) AS INTEGER) = ?
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
          AND ({condition_sql})
        GROUP BY asin
        HAVING SUM(sales) > 0
        ORDER BY sales DESC
        LIMIT ?
        """,
        [latest_month, segment_code, is_bt, *params, limit],
    ).fetchall()
    return [
        {"asin": row[0], "brand": row[1], "sales": row[2], "asp": row[3], "product_url": row[4]}
        for row in rows
    ]


def condition_matches_row(row: dict[str, Any], condition: tuple[str, str, Any] | None) -> bool:
    if condition is None:
        return True
    field, operator, value = condition
    raw = row.get(field)
    if operator == "=":
        return str(raw or "") == str(value)
    if operator == "IN":
        return str(raw or "") in {str(item) for item in value}
    return False


def matrix_voc_top_terms(
    rows: list[dict[str, Any]],
    segment_code: str,
    conditions: list[tuple[str, str, Any] | None],
    term_field: str,
    *,
    exclude_low_info: bool = False,
    limit: int = 3,
) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for row in rows:
        if str(row.get("segment_code") or "") != segment_code:
            continue
        if not all(condition_matches_row(row, condition) for condition in conditions):
            continue
        if exclude_low_info and str(row.get("标签类型") or "").strip() == "低信息兜底":
            continue
        term = str(row.get(term_field) or "").strip()
        if not term or term in {"-", "未填"}:
            continue
        counts[term] = counts.get(term, 0) + 1
    return [
        {"name": name, "count": count}
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    ]


def fetch_matrix_cell(
    conn: sqlite3.Connection,
    latest_month: str,
    previous_month: str | None,
    segment_code: str,
    condition_sql: str,
    params: list[Any],
) -> dict[str, Any]:
    months = [latest_month, *( [previous_month] if previous_month else [] )]
    placeholders = ",".join("?" for _ in months)
    rows = conn.execute(
        f"""
        SELECT
            s_date,
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(operation_bonus_profit, 0) ELSE 0 END) AS bt_profit
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date IN ({placeholders})
          AND s04_segment_code = ?
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
          AND ({condition_sql})
        GROUP BY s_date
        """,
        [*months, segment_code, *params],
    ).fetchall()
    by_month = {
        row[0]: {
            "total_sales": float(row[1] or 0),
            "bt_sales": float(row[2] or 0),
            "bt_profit": float(row[3] or 0),
        }
        for row in rows
    }
    current = by_month.get(latest_month, {"total_sales": 0.0, "bt_sales": 0.0, "bt_profit": 0.0})
    previous = by_month.get(previous_month, {}) if previous_month else {}
    total_sales = current.get("total_sales", 0.0)
    bt_sales = current.get("bt_sales", 0.0)
    bt_profit = current.get("bt_profit", 0.0)
    bt_share_pct = ratio(bt_sales, total_sales, 100)
    bt_profit_rate_pct = ratio(bt_profit, bt_sales, 100)
    prev_bt_share_pct = ratio(previous.get("bt_sales"), previous.get("total_sales"), 100) if previous else None
    prev_profit_rate_pct = ratio(previous.get("bt_profit"), previous.get("bt_sales"), 100) if previous else None
    return {
        "total_sales": total_sales,
        "bt_sales": bt_sales,
        "bt_share_pct": bt_share_pct,
        "bt_profit": bt_profit,
        "bt_profit_rate_pct": bt_profit_rate_pct,
        "market_sales_mom_pct": delta(total_sales, previous.get("total_sales") if previous else None),
        "bt_sales_mom_pct": delta(bt_sales, previous.get("bt_sales") if previous else None),
        "bt_share_mom_pp": (
            bt_share_pct - prev_bt_share_pct
            if bt_share_pct is not None and prev_bt_share_pct is not None
            else None
        ),
        "bt_profit_mom_pct": delta(bt_profit, previous.get("bt_profit") if previous else None),
        "bt_profit_rate_mom_pp": (
            bt_profit_rate_pct - prev_profit_rate_pct
            if bt_profit_rate_pct is not None and prev_profit_rate_pct is not None
            else None
        ),
        "status": "empty" if total_sales <= 0 else "pending",
    }


def fetch_segment_dimension_summary(
    conn: sqlite3.Connection,
    latest_month: str,
    previous_month: str | None,
    segment_code: str,
    field: str,
) -> list[dict[str, Any]]:
    allowed_fields = {
        "s05_color_count_standard",
        "s05_color_family_standard",
        "s05_compliance_standard",
        "s05_bottle_craft_standard",
    }
    if field not in allowed_fields:
        raise ValueError(f"Unsupported matrix summary field: {field}")
    months = [latest_month, *( [previous_month] if previous_month else [] )]
    placeholders = ",".join("?" for _ in months)
    rows = conn.execute(
        f"""
        SELECT
            s_date,
            {field},
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(operation_bonus_profit, 0) ELSE 0 END) AS bt_profit
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date IN ({placeholders})
          AND s04_segment_code = ?
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
          AND {field} IS NOT NULL
          AND {field} != ''
          AND {field} NOT LIKE '%未映射%'
          AND {field} NOT LIKE '%待确认%'
        GROUP BY s_date, {field}
        """,
        [*months, segment_code],
    ).fetchall()
    by_value: dict[str, dict[str, dict[str, float]]] = {}
    for row in rows:
        value = row[1]
        by_value.setdefault(value, {})[row[0]] = {
            "total_sales": float(row[2] or 0),
            "bt_sales": float(row[3] or 0),
            "bt_profit": float(row[4] or 0),
        }

    def build(label: str, current: dict[str, float], previous: dict[str, float] | None = None) -> dict[str, Any]:
        previous = previous or {}
        bt_share_pct = ratio(current.get("bt_sales"), current.get("total_sales"), 100)
        profit_rate_pct = ratio(current.get("bt_profit"), current.get("bt_sales"), 100)
        prev_bt_share_pct = ratio(previous.get("bt_sales"), previous.get("total_sales"), 100) if previous else None
        prev_profit_rate_pct = ratio(previous.get("bt_profit"), previous.get("bt_sales"), 100) if previous else None
        return {
            "label": label,
            "market_sales": current.get("total_sales", 0.0),
            "bt_sales": current.get("bt_sales", 0.0),
            "bt_share_pct": bt_share_pct,
            "bt_profit": current.get("bt_profit", 0.0),
            "bt_profit_rate_pct": profit_rate_pct,
            "market_sales_mom_pct": delta(current.get("total_sales"), previous.get("total_sales") if previous else None),
            "bt_sales_mom_pct": delta(current.get("bt_sales"), previous.get("bt_sales") if previous else None),
            "bt_share_mom_pp": (
                bt_share_pct - prev_bt_share_pct
                if bt_share_pct is not None and prev_bt_share_pct is not None
                else None
            ),
            "bt_profit_mom_pct": delta(current.get("bt_profit"), previous.get("bt_profit") if previous else None),
            "bt_profit_rate_mom_pp": (
                profit_rate_pct - prev_profit_rate_pct
                if profit_rate_pct is not None and prev_profit_rate_pct is not None
                else None
            ),
        }

    output: list[dict[str, Any]] = []
    for value in sorted(by_value, key=lambda item: standard_dim_sort_key(field, item)):
        current = by_value[value].get(latest_month, {})
        if float(current.get("total_sales") or 0) <= 0:
            continue
        output.append(build(value, current, by_value[value].get(previous_month or "")))

    if output:
        current_total = {
            "total_sales": sum(float(row.get("market_sales") or 0) for row in output),
            "bt_sales": sum(float(row.get("bt_sales") or 0) for row in output),
            "bt_profit": sum(float(row.get("bt_profit") or 0) for row in output),
        }
        previous_total = {"total_sales": 0.0, "bt_sales": 0.0, "bt_profit": 0.0}
        for value in {row["label"] for row in output}:
            prev = by_value.get(value, {}).get(previous_month or "")
            if not prev:
                continue
            previous_total["total_sales"] += float(prev.get("total_sales") or 0)
            previous_total["bt_sales"] += float(prev.get("bt_sales") or 0)
            previous_total["bt_profit"] += float(prev.get("bt_profit") or 0)
        total_row = build("总计", current_total, previous_total if previous_month else None)
        total_row["is_total"] = True
        output.append(total_row)
    return output


def fetch_segment_count_summary(
    conn: sqlite3.Connection,
    latest_month: str,
    previous_month: str | None,
    segment_code: str,
) -> list[dict[str, Any]]:
    return fetch_segment_dimension_summary(conn, latest_month, previous_month, segment_code, "s05_color_count_standard")


def fetch_segment_bt_matrix(
    conn: sqlite3.Connection,
    latest_month: str,
    previous_month: str | None,
    segment_code: str,
    segment_bt_share_pct: float | None,
    voc_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    positive = (voc_data or {}).get("positive") or {}
    positive_rows = positive.get("point_rows", []) if positive.get("available") else []
    problem_rows = (voc_data or {}).get("problem_rows", [])
    segment_row = conn.execute(
        """
        SELECT
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date = ?
          AND s04_segment_code = ?
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
        """,
        [latest_month, segment_code],
    ).fetchone()
    segment_total_sales = float(segment_row[0] or 0) if segment_row else 0.0
    baseline_bt_share_pct = ratio(segment_row[1] if segment_row else None, segment_total_sales, 100)
    if baseline_bt_share_pct is None:
        baseline_bt_share_pct = segment_bt_share_pct

    def build_cell(row_condition: tuple[str, str, Any] | None, price_condition: tuple[str, str, Any]) -> dict[str, Any]:
        condition_sql, params = combine_conditions(row_condition, price_condition) if row_condition else combine_conditions(price_condition)
        cell = fetch_matrix_cell(
            conn,
            latest_month,
            previous_month,
            segment_code,
            condition_sql,
            params,
        )
        if cell["total_sales"] > 0:
            cell["bt_products"] = fetch_matrix_top_products(conn, latest_month, segment_code, condition_sql, params, 1, 3)
            cell["comp_products"] = fetch_matrix_top_products(conn, latest_month, segment_code, condition_sql, params, 0, 3)
            conditions = [condition for condition in [row_condition, price_condition] if condition]
            cell["positive_terms"] = matrix_voc_top_terms(
                positive_rows,
                segment_code,
                conditions,
                "二级卖点",
                exclude_low_info=True,
                limit=3,
            )
            cell["negative_terms"] = matrix_voc_top_terms(
                problem_rows,
                segment_code,
                conditions,
                "二级标签",
                limit=3,
            )
        else:
            cell["bt_products"] = []
            cell["comp_products"] = []
            cell["positive_terms"] = []
            cell["negative_terms"] = []
        return cell

    def apply_status(cells: list[dict[str, Any]]) -> None:
        if not cells:
            return
        avg_cell_sales = sum(float(cell.get("total_sales") or 0) for cell in cells) / len(cells)
        scale_threshold = max(segment_total_sales * 0.01, avg_cell_sales * 1.5)
        baseline = float(baseline_bt_share_pct or 0)
        for cell in cells:
            total_sales = float(cell.get("total_sales") or 0)
            bt_share = cell.get("bt_share_pct")
            cell["scale_threshold"] = scale_threshold
            cell["baseline_bt_share_pct"] = baseline_bt_share_pct
            if total_sales <= 0:
                cell["status"] = "empty"
            elif total_sales < scale_threshold or bt_share is None:
                cell["status"] = "low"
            elif baseline <= 0:
                cell["status"] = "adv" if float(bt_share or 0) > 0 else "weak"
            elif float(bt_share) < baseline:
                cell["status"] = "weak"
            elif float(bt_share) < baseline * 1.5:
                cell["status"] = "flat"
            else:
                cell["status"] = "adv"

    groups: list[dict[str, Any]] = []
    summary_by_group: dict[str, list[dict[str, Any]]] = {}
    for group in fetch_matrix_row_groups(conn, latest_month):
        summary_by_group[group["label"]] = fetch_segment_dimension_summary(
            conn,
            latest_month,
            previous_month,
            segment_code,
            group["field"],
        )
        group_rows = []
        group_cells: list[dict[str, Any]] = []
        for row_def in group["rows"]:
            cells = []
            for price_def in MATRIX_PRICE_BANDS:
                cells.append(build_cell(row_def.get("condition"), price_def.get("condition")))
            group_cells.extend(cells)
            group_rows.append({"label": row_def["label"], "cells": cells})
        apply_status(group_cells)
        groups.append({"label": group["label"], "rows": group_rows})
    total_cells = [build_cell(None, price_def.get("condition")) for price_def in MATRIX_PRICE_BANDS]
    apply_status(total_cells)
    return {
        "count_summary": fetch_segment_count_summary(conn, latest_month, previous_month, segment_code),
        "summary_by_group": summary_by_group,
        "price_bands": [item["label"] for item in MATRIX_PRICE_BANDS],
        "groups": groups,
        "total_row": {"label": "价格段总计", "cells": total_cells},
    }


def matrix_product_lines(label: str, items: list[dict[str, Any]] | None) -> str:
    if not items:
        return f'<div class="matrix-products"><b>{esc(label)} Top3</b><span class="matrix-product muted">-</span></div>'
    lines = []
    for item in items[:3]:
        asin = item.get("asin") or ""
        href = item.get("product_url") or product_link(asin)
        prefix = esc(item.get("brand") or label)
        lines.append(
            f'<span class="matrix-product">'
            f'<a class="lnk" href="{esc(href)}" target="_blank" rel="noreferrer">{esc(asin)}</a>'
            f'<em>{prefix} · {money_short(item.get("sales"))} / ASP {money(item.get("asp"))}</em></span>'
        )
    return f'<div class="matrix-products"><b>{esc(label)} Top3</b>{"".join(lines)}</div>'


def matrix_terms_line(label: str, terms: list[dict[str, Any]] | None, cls: str) -> str:
    if not terms:
        return f'<span class="matrix-voc {cls}">{esc(label)} -</span>'
    text = " / ".join(f'{item["name"]}({num(item["count"])})' for item in terms[:3])
    return f'<span class="matrix-voc {cls}">{esc(label)} {esc(text)}</span>'


def mom_metric_text(label: str, value: Any, *, is_pp: bool = False) -> str:
    if value is None:
        return f"{label} -"
    return f"{label} {pp(value) if is_pp else pct(value, True)}"


def matrix_cell(cell: dict[str, Any]) -> str:
    status = cell.get("status", "na")
    if status == "empty":
        return '<td class="matrix-cell matrix-na">-</td>'
    label = {"adv": "优势", "flat": "持平", "weak": "劣势", "low": "低量"}.get(status, "-")
    css_status = "low" if status == "low" else status
    mom_text = "；".join(
        [
            mom_metric_text("市场", cell.get("market_sales_mom_pct")),
            mom_metric_text("BT", cell.get("bt_sales_mom_pct")),
            mom_metric_text("市占", cell.get("bt_share_mom_pp"), is_pp=True),
            mom_metric_text("利润", cell.get("bt_profit_mom_pct")),
            mom_metric_text("利率", cell.get("bt_profit_rate_mom_pp"), is_pp=True),
        ]
    )
    return f"""
    <td class="matrix-cell matrix-{css_status}">
      <strong>{label} / BT市占 {pct(cell.get("bt_share_pct"))}</strong>
      <span>市场 {money_short(cell.get("total_sales"))} · BT {money_short(cell.get("bt_sales"))}</span>
      <span>判定均值 {pct(cell.get("baseline_bt_share_pct"))} · 规模门槛 {money_short(cell.get("scale_threshold"))}</span>
      <span>BT利润 {money_short(cell.get("bt_profit"))} · 利润率 {pct(cell.get("bt_profit_rate_pct"))}</span>
      <span class="matrix-mom">环比：{esc(mom_text)}</span>
      {matrix_product_lines("BT", cell.get("bt_products"))}
      {matrix_terms_line("BT好评", cell.get("positive_terms"), "positive")}
      {matrix_terms_line("BT差评", cell.get("negative_terms"), "negative")}
      {matrix_product_lines("竞品", cell.get("comp_products"))}
    </td>
    """


def count_summary_metric(value: Any, mom: Any, *, is_pp: bool = False) -> str:
    main = pp(value) if is_pp else money_short(value)
    if is_pp:
        main = pct(value)
    mom_text = pp(mom) if is_pp else pct(mom, True)
    return f'<strong>{main}</strong><br><span class="muted">环比 {mom_text}</span>'


def matrix_count_summary_cell(row: dict[str, Any] | None) -> str:
    if not row:
        return '<td class="matrix-summary-cell matrix-na">-</td>'
    return f"""
    <td class="matrix-summary-cell">
      <span>市场总额 {count_summary_metric(row.get("market_sales"), row.get("market_sales_mom_pct"))}</span>
      <span>BT总额 {count_summary_metric(row.get("bt_sales"), row.get("bt_sales_mom_pct"))}</span>
      <span>BT市占 {count_summary_metric(row.get("bt_share_pct"), row.get("bt_share_mom_pp"), is_pp=True)}</span>
      <span>BT利润额 {count_summary_metric(row.get("bt_profit"), row.get("bt_profit_mom_pct"))}</span>
      <span>BT利润率 {count_summary_metric(row.get("bt_profit_rate_pct"), row.get("bt_profit_rate_mom_pp"), is_pp=True)}</span>
    </td>
    """


def segment_bt_matrix_block(title: str, matrix: dict[str, Any]) -> str:
    header = "".join(f"<th>{esc(price)}</th>" for price in matrix["price_bands"])
    summary_by_group = matrix.get("summary_by_group") or {}

    def group_panel(group: dict[str, Any], idx: int) -> str:
        summary_rows = summary_by_group.get(group["label"], [])
        summary_map = {
            str(row.get("label")): row
            for row in summary_rows
            if row and not row.get("is_total")
        }
        summary_total = next((row for row in summary_rows if row.get("is_total")), None)
        body = []
        for row in group["rows"]:
            summary_cell = matrix_count_summary_cell(summary_map.get(str(row["label"])))
            body.append(
                f"""
                <tr>
                  <th class="matrix-row-label">{esc(row["label"])}</th>
                  {summary_cell}
                  {''.join(matrix_cell(cell) for cell in row["cells"])}
                </tr>
                """
            )
        total_row = matrix.get("total_row") or {"label": "价格段总计", "cells": []}
        if total_row.get("cells"):
            body.append(
                f"""
                <tr class="matrix-total-row">
                  <th class="matrix-row-label">{esc(total_row.get("label"))}</th>
                  {matrix_count_summary_cell(summary_total)}
                  {''.join(matrix_cell(cell) for cell in total_row.get("cells", []))}
                </tr>
                """
            )
        active = " active" if idx == 0 else ""
        return f"""
        <div class="matrix-tab-panel{active}" data-matrix-panel="{esc(group["label"])}">
          <div class="bt-matrix-wrap">
            <table class="bt-matrix">
              <thead><tr><th>维度 / 值</th><th>汇总（不拆价格段）</th>{header}</tr></thead>
              <tbody>{''.join(body)}</tbody>
            </table>
          </div>
        </div>
        """

    groups = matrix.get("groups", [])
    tabs = "".join(
        f'<button type="button" class="matrix-tab{" active" if idx == 0 else ""}" data-matrix-tab="{esc(group["label"])}">{esc(group["label"])}</button>'
        for idx, group in enumerate(groups)
    )
    panels = "".join(group_panel(group, idx) for idx, group in enumerate(groups))
    return f"""
    <div class="mini-head">★ 横切组合 × BT 优劣分析（{esc(title)} × 价格段）</div>
    <p class="matrix-note">色块规则：灰=组合销售额低于规模门槛；红=高于规模门槛且 BT 市占低于该胶体 BT 平均市占；黄=BT 市占为均值的 100%-150%；绿=BT 市占达到均值的 150%+。规模门槛取“该胶体销售额 1%”与“当前矩阵格子均值×1.5”的较高值。</p>
    <div class="matrix-tab-block">
      <div class="matrix-tabs" role="tablist">{tabs}</div>
      {panels or '<div class="empty-note">暂无横切组合数据</div>'}
    </div>
    """


def table_rows(rows: list[dict[str, Any]], columns: list[tuple[str, str]], limit: int | None = None) -> str:
    selected = rows[:limit] if limit else rows
    if not selected:
        return f'<tr><td colspan="{len(columns)}" class="empty-note">暂无数据</td></tr>'
    output = []
    for row in selected:
        cells = []
        for _, key in columns:
            value = row.get(key)
            if key.endswith("_sales"):
                cells.append(f'<td class="num">{money_short(value)}</td>')
            elif key.endswith("_pct") or key.endswith("_yoy") or key.endswith("_mom"):
                cells.append(f'<td class="num">{pct(value, key.endswith("_yoy") or key.endswith("_mom"))}</td>')
            else:
                cells.append(f"<td>{esc(value)}</td>")
        output.append("<tr>" + "".join(cells) + "</tr>")
    return "".join(output)


def fetch_ads_keyword_snapshot(
    conn: sqlite3.Connection,
    latest_month: str,
    official_bt_sales: float | None,
    previous_month: str | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "ads": None,
        "ads_prev": None,
        "ads_top_asins": [],
        "ads_trend": [],
        "search": None,
        "search_prev": None,
        "search_top_queries": [],
        "search_rows_by_label": {},
    }
    if table_exists(conn, "mid_bt_ads_monthly_summary"):
        def load_ads_summary(month: str) -> dict[str, Any] | None:
            row = conn.execute(
                """
                SELECT
                    s_date, asin_count, impressions, clicks, ad_spend, ad_orders, ad_sales,
                    total_orders, total_units, total_sales, sessions, ctr_pct, ad_cvr_pct,
                    total_cvr_pct, cpc, acos_pct, roas, ads_tacos_pct
                FROM mid_bt_ads_monthly_summary
                WHERE s_date = ?
                LIMIT 1
                """,
                (month,),
            ).fetchone()
            if not row:
                return None
            keys = [
                "s_date", "asin_count", "impressions", "clicks", "ad_spend", "ad_orders", "ad_sales",
                "total_orders", "total_units", "total_sales", "sessions", "ctr_pct", "ad_cvr_pct",
                "total_cvr_pct", "cpc", "acos_pct", "roas", "ads_tacos_pct",
            ]
            ads = dict(zip(keys, row))
            ads["station_ads_tacos_pct"] = cost_rate(ads.get("ad_spend"), ads.get("total_sales"))
            total_sales = float(ads.get("total_sales") or 0)
            ad_sales = float(ads.get("ad_sales") or 0)
            ads["non_ad_sales"] = max(total_sales - ad_sales, 0)
            ads["ad_sales_share_pct"] = ratio(ad_sales, total_sales, 100)
            ads["non_ad_sales_share_pct"] = ratio(ads["non_ad_sales"], total_sales, 100)
            return ads

        ads = load_ads_summary(latest_month)
        if ads:
            data["ads"] = ads
        if previous_month:
            data["ads_prev"] = load_ads_summary(previous_month)
        data["ads_trend"] = [
            {
                "s_date": r[0],
                "ad_spend": float(r[1] or 0),
                "ad_sales": float(r[2] or 0),
                "acos_pct": float(r[3]) if r[3] is not None else None,
                "ctr_pct": float(r[4]) if r[4] is not None else None,
            }
            for r in conn.execute(
            """
                SELECT s_date, ad_spend, ad_sales, acos_pct, ctr_pct
                FROM mid_bt_ads_monthly_summary
                WHERE s_date <= ?
                ORDER BY s_date DESC
                LIMIT 13
            """,
            (latest_month,),
            ).fetchall()
        ][::-1]
    if table_exists(conn, "mid_bt_ads_monthly_asin"):
        segment_join = ""
        segment_select = "NULL AS segment_name"
        query_params: tuple[Any, ...] = (latest_month,)
        if table_exists(conn, COLOR_GEL_STD_TABLE):
            segment_join = f"""
                LEFT JOIN (
                    SELECT asin, MAX(NULLIF(s04_segment_name, '')) AS segment_name
                    FROM {COLOR_GEL_STD_TABLE}
                    WHERE s_date = ?
                    GROUP BY asin
                ) cg ON a.asin = cg.asin
            """
            segment_select = "cg.segment_name"
            query_params = (latest_month, latest_month)
        data["ads_top_asins"] = [
            {
                "asin": r[0],
                "brand": r[1] or "BT",
                "title": r[2] or "",
                "image_url": r[3],
                "product_url": product_link(r[0]),
                "product_line": product_line_label(r[12], r[13], r[14], r[15]),
                "ad_spend": float(r[4] or 0),
                "ad_sales": float(r[5] or 0),
                "clicks": float(r[6] or 0),
                "impressions": float(r[7] or 0),
                "ctr_pct": float(r[8]) if r[8] is not None else None,
                "acos_pct": float(r[9]) if r[9] is not None else None,
                "cpc": float(r[10]) if r[10] is not None else None,
                "roas": float(r[11]) if r[11] is not None else None,
            }
            for r in conn.execute(
                f"""
                SELECT
                    a.asin,
                    COALESCE(pm.brand, 'BT') AS brand,
                    COALESCE(pm.title, '') AS title,
                    pm.image_url,
                    a.ad_spend,
                    a.ad_sales,
                    a.clicks,
                    a.impressions,
                    a.ctr_pct,
                    a.acos_pct,
                    a.cpc,
                    a.roas,
                    a.firstType,
                    a.secondType,
                    a.detailType,
                    {segment_select}
                FROM mid_bt_ads_monthly_asin a
                LEFT JOIN mid_product_master pm ON a.asin = pm.asin
                {segment_join}
                WHERE a.s_date = ?
                ORDER BY a.ad_spend DESC
                LIMIT 10
                """,
                query_params,
            ).fetchall()
        ]
    if table_exists(conn, "mid_bt_search_query_4w_summary"):
        year, month = latest_month.split("-")
        search_labels = [latest_month, f"{latest_month}_prev", f"{int(year) - 1}-{month}"]
        for label in search_labels:
            data["search_rows_by_label"][label] = [
                {
                    "search_query": r[0] or "",
                    "query_qty": float(r[1] or 0),
                    "exposure_total": float(r[2] or 0),
                    "exposure_asin": float(r[3] or 0),
                    "hits_total": float(r[4] or 0),
                    "hits_asin": float(r[5] or 0),
                    "purchase_total": float(r[6] or 0),
                    "purchase_asin": float(r[7] or 0),
                    "click_share_pct": float(r[8]) if r[8] is not None else None,
                    "purchase_share_pct": float(r[9]) if r[9] is not None else None,
                    "asin_ctr_pct": float(r[10]) if r[10] is not None else None,
                }
                for r in conn.execute(
                    """
                    SELECT
                        search_query,
                        query_qty,
                        exposure_total,
                        exposure_asin,
                        hits_total,
                        hits_asin,
                        purchase_total,
                        purchase_asin,
                        click_share_pct,
                        purchase_share_pct,
                        asin_ctr_pct
                    FROM mid_bt_search_query_4w_summary
                    WHERE report_month = ?
                    """,
                    (label,),
                ).fetchall()
            ]
        def load_search_summary(label: str) -> dict[str, Any] | None:
            row = conn.execute(
                """
                SELECT
                    MIN(window_start),
                    MAX(window_end),
                    COUNT(*) AS query_count,
                    SUM(query_qty),
                    SUM(exposure_total),
                    SUM(exposure_asin),
                    SUM(hits_total),
                    SUM(hits_asin),
                    SUM(cart_total),
                    SUM(cart_asin),
                    SUM(purchase_total),
                    SUM(purchase_asin),
                    SUM(exposure_asin) * 100.0 / NULLIF(SUM(exposure_total), 0),
                    SUM(hits_asin) * 100.0 / NULLIF(SUM(hits_total), 0),
                    SUM(cart_asin) * 100.0 / NULLIF(SUM(cart_total), 0),
                    SUM(purchase_asin) * 100.0 / NULLIF(SUM(purchase_total), 0)
                FROM mid_bt_search_query_4w_summary
                WHERE report_month = ?
                """,
                (label,),
            ).fetchone()
            if not row or not row[2]:
                return None
            keys = [
                "window_start", "window_end", "query_count", "query_qty",
                "exposure_total", "exposure_asin", "hits_total", "hits_asin",
                "cart_total", "cart_asin", "purchase_total", "purchase_asin",
                "exposure_share_pct", "click_share_pct", "cart_share_pct", "purchase_share_pct",
            ]
            return dict(zip(keys, row))
        data["search"] = load_search_summary(latest_month)
        data["search_prev"] = load_search_summary(f"{latest_month}_prev")
        data["search_top_queries"] = [
            {
                "search_query": r[0],
                "asin_count": int(r[1] or 0),
                "query_qty": float(r[2] or 0),
                "hits_asin": float(r[3] or 0),
                "purchase_asin": float(r[4] or 0),
                "click_share_pct": float(r[5]) if r[5] is not None else None,
                "purchase_share_pct": float(r[6]) if r[6] is not None else None,
                "asin_ctr_pct": float(r[7]) if r[7] is not None else None,
            }
            for r in conn.execute(
                """
                SELECT
                    search_query,
                    asin_count,
                    query_qty,
                    hits_asin,
                    purchase_asin,
                    click_share_pct,
                    purchase_share_pct,
                    asin_ctr_pct
                FROM mid_bt_search_query_4w_summary
                WHERE report_month = ?
                ORDER BY purchase_asin DESC
                LIMIT 20
                """,
                (latest_month,),
            ).fetchall()
        ]
    return data


def product_line_label(first_type: Any, second_type: Any = None, detail_type: Any = None, segment_name: Any = None) -> str:
    first = str(first_type or "").strip()
    detail = str(segment_name or detail_type or second_type or "").strip()
    parts: list[str] = []
    for value in [first, detail]:
        if value and value not in parts:
            parts.append(value)
    return " / ".join(parts) if parts else "-"


def ads_asin_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="9" class="empty-note">暂无广告 ASIN 明细</td></tr>'
    return "".join(
        f"""
        <tr>
          <td><a class="lnk" href="{product_link(row["asin"])}" target="_blank" rel="noreferrer">{esc(row["asin"])}</a></td>
          <td>{esc(row.get("product_line") or "-")}</td>
          <td>{esc((row.get("title") or "")[:76])}</td>
          <td class="num">{money_short(row.get("ad_spend"))}</td>
          <td class="num">{money_short(row.get("ad_sales"))}</td>
          <td class="num">{pct(row.get("acos_pct"))}</td>
          <td class="num">{num(row.get("clicks"))}</td>
          <td class="num">{pct(row.get("ctr_pct"))}</td>
          <td class="num">{money(row.get("cpc"))}</td>
        </tr>
        """
        for row in rows
    )


def search_query_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="7" class="empty-note">暂无搜索词明细</td></tr>'
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row.get("search_query"))}</strong></td>
          <td class="num">{num(row.get("query_qty"))}</td>
          <td class="num">{num(row.get("hits_asin"))}</td>
          <td class="num">{num(row.get("purchase_asin"))}</td>
          <td class="num">{pct(row.get("click_share_pct"))}</td>
          <td class="num">{pct(row.get("purchase_share_pct"))}</td>
          <td class="num">{pct(row.get("asin_ctr_pct"))}</td>
        </tr>
        """
        for row in rows
    )


def read_json_file(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def user_behavior_output_path(base_dir: Path, stem: str, latest_month: str, suffix: str) -> Path:
    candidates = [
        base_dir / f"{stem}_{latest_month}.{suffix}",
        base_dir / f"{stem}_{latest_month.replace('-', '_')}.{suffix}",
    ]
    return next((path for path in candidates if path.exists()), candidates[0])


def load_user_behavior_snapshot(latest_month: str, base_dir: Path = ORDER_REPURCHASE_DIR) -> dict[str, Any]:
    notes: list[str] = []
    repurchase_path = user_behavior_output_path(base_dir, "order_repurchase_analysis", latest_month, "json")
    flow_path = user_behavior_output_path(base_dir, "order_flow_analysis", latest_month, "json")
    summary_path = user_behavior_output_path(base_dir, "order_repurchase_product_line_summary", latest_month, "csv")
    drilldown_path = user_behavior_output_path(base_dir, "order_repurchase_product_line_drilldown", latest_month, "csv")
    frm_path = user_behavior_output_path(base_dir, "order_repurchase_frm_segments", latest_month, "csv")
    retention_path = user_behavior_output_path(base_dir, "order_repurchase_retention_cohort", latest_month, "csv")

    repurchase = read_json_file(repurchase_path) or {}
    flow = read_json_file(flow_path) or {}
    product_line_summary, _ = read_csv_dicts(summary_path)
    product_line_drilldown = load_product_line_drilldown(drilldown_path)
    frm_segments, _ = read_csv_dicts(frm_path)
    retention_cohort, _ = read_csv_dicts(retention_path)
    product_line_interval_breakdown = load_product_line_interval_breakdown(latest_month, base_dir, product_line_summary)

    if not repurchase:
        notes.append(f"未找到复购汇总文件：{repurchase_path.name}")
    if not flow:
        notes.append(f"未找到订单流动文件：{flow_path.name}")

    return {
        "repurchase": repurchase,
        "flow": flow,
        "product_line_summary": product_line_summary,
        "product_line_drilldown": product_line_drilldown,
        "product_line_interval_breakdown": product_line_interval_breakdown,
        "frm_segments": frm_segments,
        "retention_cohort": retention_cohort,
        "notes": notes,
        "paths": {
            "repurchase": str(repurchase_path),
            "flow": str(flow_path),
            "product_line_summary": str(summary_path),
            "product_line_drilldown": str(drilldown_path),
            "frm_segments": str(frm_path),
            "retention_cohort": str(retention_path),
        },
    }


def product_line_repurchase_json_path(base_dir: Path, latest_month: str, summary_row: dict[str, Any]) -> Path | None:
    product_line = str(summary_row.get("product_line") or "").strip()
    html_name = str(summary_row.get("html") or "").strip()
    candidates: list[Path] = []
    if html_name:
        candidates.append(base_dir / Path(html_name).with_suffix(".json").name)
    if product_line:
        candidates.extend(
            [
                base_dir / f"order_repurchase_analysis_{latest_month}_{product_line}.json",
                base_dir / f"order_repurchase_analysis_{latest_month.replace('-', '_')}_{product_line}.json",
            ]
        )
    return next((path for path in candidates if path.exists()), None)


def load_product_line_interval_breakdown(
    latest_month: str,
    base_dir: Path,
    product_line_summary: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for summary_row in product_line_summary:
        product_line = str(summary_row.get("product_line") or "").strip()
        if not product_line or product_line in seen:
            continue
        seen.add(product_line)
        path = product_line_repurchase_json_path(base_dir, latest_month, summary_row)
        payload = read_json_file(path) if path else None
        if not payload:
            continue
        buckets = payload.get("repurchase_interval_buckets") or []
        cohort = payload.get("month_cohort") or {}
        buyer_pairs = sum(float(row.get("buyer_pairs") or 0) for row in buckets)
        rows.append(
            {
                "product_line": product_line,
                "buyers": summary_row.get("buyers") or cohort.get("buyers"),
                "historical_repeat_buyer_rate_pct": summary_row.get("historical_repeat_buyer_rate_pct")
                or cohort.get("historical_repeat_buyer_rate_pct"),
                "same_month_multi_order_buyer_rate_pct": summary_row.get("same_month_multi_order_buyer_rate_pct")
                or cohort.get("same_month_multi_order_buyer_rate_pct"),
                "repeat_sales_share_pct": summary_row.get("repeat_sales_share_pct") or cohort.get("repeat_sales_share_pct"),
                "repurchase_pairs": buyer_pairs,
                "repurchase_interval_buckets": buckets,
            }
        )
    return rows


def load_product_line_drilldown(path: Path) -> dict[str, list[dict[str, Any]]]:
    def sort_value(item: dict[str, Any]) -> float:
        raw = item.get("sales") or item.get("订单金额") or 0
        try:
            return float(str(raw).replace(",", "").replace("$", ""))
        except ValueError:
            return 0.0

    rows, _ = read_csv_dicts(path)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        product_line = (
            str(row.get("product_line") or row.get("first_type") or row.get("一级品线") or row.get("品线") or "").strip()
        )
        if not product_line:
            continue
        grouped.setdefault(product_line, []).append(row)
    for product_line, items in grouped.items():
        grouped[product_line] = sorted(items, key=sort_value, reverse=True)
    return grouped


def enrich_user_behavior_paths(conn: sqlite3.Connection, data: dict[str, Any], latest_month: str) -> None:
    flow = data.get("flow") or {}
    line_rows = flow.get("line_source_flows") or []
    for row in line_rows:
        prev_line = str(row.get("prev_firstType") or "")
        row["buyer_type"] = "新客首购" if prev_line == "新客/首购" else "老客复购"

    product_paths = flow.get("product_paths") or []
    if not product_paths or not table_exists(conn, COLOR_GEL_STD_TABLE):
        flow["segment_source_flows"] = []
        return

    asin_rows = conn.execute(
        f"""
        SELECT asin, MAX(NULLIF(s04_segment_name, '')) AS segment_name
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND source_date = '彩胶'
          AND asin IS NOT NULL
          AND asin != ''
        GROUP BY asin
        """,
        (latest_month,),
    ).fetchall()
    asin_to_segment = {row[0]: row[1] for row in asin_rows if row[0] and row[1]}
    buckets: dict[tuple[str, str, str], dict[str, Any]] = {}
    for path in product_paths:
        prev_seg = asin_to_segment.get(path.get("prev_asin"))
        curr_seg = asin_to_segment.get(path.get("curr_asin"))
        if not prev_seg and not curr_seg:
            continue
        prev_label = prev_seg or str(path.get("prev_firstType") or "非彩胶/未知")
        curr_label = curr_seg or str(path.get("curr_firstType") or "非彩胶/未知")
        buyer_type = "老客复购"
        key = (prev_label, curr_label, buyer_type)
        item = buckets.setdefault(
            key,
            {"prev_firstType": prev_label, "curr_firstType": curr_label, "buyer_type": buyer_type, "buyers": 0.0, "orders": 0.0, "sales": 0.0},
        )
        item["buyers"] += float(path.get("buyers") or 0)
        item["orders"] += float(path.get("orders") or 0)
        item["sales"] += float(path.get("curr_sales") or 0)

    total_buyers = sum(float(item.get("buyers") or 0) for item in buckets.values())
    segment_rows = sorted(buckets.values(), key=lambda row: float(row.get("buyers") or 0), reverse=True)
    for row in segment_rows:
        row["buyer_share_pct"] = float(row.get("buyers") or 0) * 100 / total_buyers if total_buyers else None
    flow["segment_source_flows"] = segment_rows


def user_behavior_note_rows(notes: list[str]) -> str:
    if not notes:
        return ""
    return (
        '<div class="note risk"><strong>数据缺口</strong>'
        f'<p>{"<br>".join(esc(note) for note in notes)}</p></div>'
    )


def user_behavior_product_line_drilldown_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="6" class="empty-note">暂无二级/细分品线拆分</td></tr>'
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row.get("second_type") or row.get("二级品线") or row.get("secondType") or "未识别")}</strong></td>
          <td>{esc(row.get("detail_type") or row.get("细分品线") or row.get("detailType") or "未识别")}</td>
          <td class="num">{num(row.get("buyers"))}</td>
          <td class="num">{money_short(row.get("sales"))}</td>
          <td class="num">{pct(row.get("historical_repeat_buyer_rate_pct"))}</td>
          <td class="num">{pct(row.get("same_month_multi_order_buyer_rate_pct"))}</td>
          <td class="num">{pct(row.get("repeat_sales_share_pct"))}</td>
        </tr>
        """
        for row in rows[:24]
    )


def user_behavior_product_line_rows(
    rows: list[dict[str, Any]],
    drilldown_by_line: dict[str, list[dict[str, Any]]] | None = None,
) -> str:
    if not rows:
        return '<tr><td colspan="6" class="empty-note">暂无大品线复购汇总</td></tr>'
    drilldown_by_line = drilldown_by_line or {}
    output: list[str] = []
    for row in rows[:14]:
        product_line = str(row.get("product_line") or "")
        drill_rows = drilldown_by_line.get(product_line) or []
        output.append(
            f"""
        <tr>
          <td><strong>{esc(row.get("product_line"))}</strong></td>
          <td class="num">{num(row.get("buyers"))}</td>
          <td class="num">{money_short(row.get("sales"))}</td>
          <td class="num">{pct(row.get("historical_repeat_buyer_rate_pct"))}</td>
          <td class="num">{pct(row.get("same_month_multi_order_buyer_rate_pct"))}</td>
          <td class="num">{pct(row.get("repeat_sales_share_pct"))}</td>
        </tr>
        """
        )
        if drill_rows:
            output.append(
                f"""
        <tr class="product-line-drill-row">
          <td colspan="6">
            <details class="product-line-drill">
              <summary>展开二级/细分品线（{len(drill_rows)}项）</summary>
              <div class="wide-table-wrap compact-drill-table">
                <table>
                  <thead><tr><th>二级品线</th><th>细分品线</th><th class="num-head">买家</th><th class="num-head">订单金额</th><th class="num-head">历史复购率</th><th class="num-head">当月多次</th><th class="num-head">复购销售占比</th></tr></thead>
                  <tbody>{user_behavior_product_line_drilldown_rows(drill_rows)}</tbody>
                </table>
              </div>
            </details>
          </td>
        </tr>
        """
            )
    return "".join(output)


def user_behavior_product_line_drilldown_note(data: dict[str, Any]) -> str:
    drilldown = data.get("product_line_drilldown") or {}
    if drilldown:
        return ""
    path = data.get("paths", {}).get("product_line_drilldown") or "order_repurchase_product_line_drilldown_<month>.csv"
    return f'<p class="block-note">二级/细分品线下钻依赖拆分文件：{esc(Path(path).name)}。刷新订单复购全品线脚本后，本表会自动展示可展开明细。</p>'


def interval_bucket_label(value: Any) -> str:
    return str(value or "").replace("Ėė", "天").strip()


def interval_bucket_key(value: Any) -> str:
    return re.sub(r"\s+", "", interval_bucket_label(value))


def user_behavior_interval_rows(rows: list[dict[str, Any]], breakdown_rows: list[dict[str, Any]] | None = None) -> str:
    if not rows:
        return '<tr><td colspan="3" class="empty-note">暂无复购间隔分布</td></tr>'
    by_bucket: dict[str, list[dict[str, Any]]] = {}
    for line_row in breakdown_rows or []:
        product_line = str(line_row.get("product_line") or "未识别品类").strip() or "未识别品类"
        for bucket_row in line_row.get("repurchase_interval_buckets") or []:
            key = interval_bucket_key(bucket_row.get("bucket"))
            if not key:
                continue
            by_bucket.setdefault(key, []).append(
                {
                    "product_line": product_line,
                    "buyer_pairs": bucket_row.get("buyer_pairs"),
                    "share_pct": bucket_row.get("share_pct"),
                    "buyers": line_row.get("buyers"),
                    "historical_repeat_buyer_rate_pct": line_row.get("historical_repeat_buyer_rate_pct"),
                    "same_month_multi_order_buyer_rate_pct": line_row.get("same_month_multi_order_buyer_rate_pct"),
                    "repeat_sales_share_pct": line_row.get("repeat_sales_share_pct"),
                    "repurchase_pairs": line_row.get("repurchase_pairs"),
                }
            )

    output: list[str] = []
    for idx, row in enumerate(rows, start=1):
        label = interval_bucket_label(row.get("bucket"))
        details = sorted(
            by_bucket.get(interval_bucket_key(row.get("bucket")), []),
            key=lambda item: float(item.get("buyer_pairs") or 0),
            reverse=True,
        )
        toggle = (
            f'<button type="button" class="interval-row-toggle" data-interval-toggle aria-expanded="false" aria-controls="interval-detail-{idx}">+</button>'
            if details
            else '<span class="interval-row-spacer" aria-hidden="true"></span>'
        )
        output.append(
            f"""
        <tr class="interval-main-row">
          <td><span class="interval-row-head">{toggle}<strong>{esc(label)}</strong></span></td>
          <td class="num">{num(row.get("buyer_pairs"))}</td>
          <td class="num">{pct(row.get("share_pct"))}</td>
        </tr>
        """
        )
        if details:
            detail_rows = "".join(
                f"""
                <tr>
                  <td><strong>{esc(item.get("product_line"))}</strong></td>
                  <td class="num">{num(item.get("buyer_pairs"))}</td>
                  <td class="num">{pct(item.get("share_pct"))}</td>
                  <td class="num">{num(item.get("repurchase_pairs"))}</td>
                  <td class="num">{num(item.get("buyers"))}</td>
                  <td class="num">{pct(item.get("historical_repeat_buyer_rate_pct"))}</td>
                  <td class="num">{pct(item.get("same_month_multi_order_buyer_rate_pct"))}</td>
                  <td class="num">{pct(item.get("repeat_sales_share_pct"))}</td>
                </tr>
                """
                for item in details
            )
            output.append(
                f"""
        <tr class="interval-detail-row" id="interval-detail-{idx}" hidden>
          <td colspan="3">
            <div class="wide-table-wrap interval-drill-table">
              <table class="interval-breakdown-table">
                <thead><tr><th>品线</th><th class="num-head">该间隔复购对数</th><th class="num-head">该品线内占比</th><th class="num-head">品线总复购对数</th><th class="num-head">品线买家</th><th class="num-head">历史复购率</th><th class="num-head">当月多次</th><th class="num-head">复购销售占比</th></tr></thead>
                <tbody>{detail_rows}</tbody>
              </table>
            </div>
          </td>
        </tr>
        """
            )
    return "".join(output)


def user_behavior_interval_foldouts(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    output: list[str] = []
    for row in rows:
        buckets = row.get("repurchase_interval_buckets") or []
        bucket_rows = "".join(
            f"""
            <tr>
              <td><strong>{esc(interval_bucket_label(bucket.get("bucket")))}</strong></td>
              <td class="num">{num(bucket.get("buyer_pairs"))}</td>
              <td class="num">{pct(bucket.get("share_pct"))}</td>
            </tr>
            """
            for bucket in buckets
        )
        if not bucket_rows:
            bucket_rows = '<tr><td colspan="3" class="empty-note">暂无复购间隔明细</td></tr>'
        output.append(
            f"""
            <details class="interval-breakdown-fold">
              <summary>
                <strong>{esc(row.get("product_line") or "未识别品类")}</strong>
                <span>{num(row.get("buyers"))} 买家 · 历史复购率 {pct(row.get("historical_repeat_buyer_rate_pct"))}</span>
              </summary>
              <div class="wide-table-wrap interval-drill-table">
                <table>
                  <thead><tr><th>间隔</th><th class="num-head">买家-复购对数</th><th class="num-head">该品类内占比</th></tr></thead>
                  <tbody>{bucket_rows}</tbody>
                </table>
              </div>
            </details>
            """
        )
    return "".join(output)


def user_behavior_top_repeat_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="6" class="empty-note">暂无复购 ASIN 明细</td></tr>'
    return "".join(
        f"""
        <tr>
          <td>{idx}</td>
          <td><a class="lnk" href="{product_link(str(row.get("asin") or ""))}" target="_blank" rel="noreferrer">{esc(row.get("asin"))}</a></td>
          <td>{esc(row.get("msku"))}</td>
          <td class="num">{num(row.get("repeat_buyers"))}</td>
          <td class="num">{num(row.get("repeat_orders"))}</td>
          <td class="num">{money_short(row.get("repeat_sales"))}</td>
        </tr>
        """
        for idx, row in enumerate(rows[:12], start=1)
    )


def user_behavior_flow_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="6" class="empty-note">暂无品线流动路径</td></tr>'
    return "".join(
        f"""
        <tr>
          <td>{idx}</td>
          <td><strong>{esc(row.get("prev_firstType"))}</strong></td>
          <td><strong>{esc(row.get("curr_firstType"))}</strong></td>
          <td>{esc(row.get("buyer_type") or "-")}</td>
          <td class="num">{num(row.get("buyers"))}</td>
          <td class="num">{pct(row.get("buyer_share_pct"))}</td>
        </tr>
        """
        for idx, row in enumerate(rows[:12], start=1)
    )


def user_behavior_frm_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="7" class="empty-note">暂无 FRM 分层明细。需要 buyer 级订单明细重新生成 order_repurchase_frm_segments 文件。</td></tr>'
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row.get("segment"))}</strong></td>
          <td class="num">{num(row.get("buyers"))}</td>
          <td class="num">{pct(row.get("buyer_share_pct"))}</td>
          <td class="num">{num(row.get("avg_orders"), 2)}</td>
          <td class="num">{money(row.get("avg_sales"))}</td>
          <td class="num">{num(row.get("avg_recency_days"), 1) if row.get("avg_recency_days") not in (None, "") else "-"}</td>
          <td>{esc(row.get("definition") or row.get("note") or "-")}</td>
        </tr>
        """
        for row in rows
    )


def sorted_monthly_behavior_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        [row for row in rows if (row.get("month") or "").strip()],
        key=lambda row: str(row.get("month") or ""),
    )


def order_per_buyer(row: dict[str, Any]) -> float | None:
    if row.get("orders_per_buyer") not in (None, ""):
        return parse_float(row.get("orders_per_buyer"))
    return ratio(row.get("orders"), row.get("buyers"), 1)


def sales_per_buyer(row: dict[str, Any]) -> float | None:
    return ratio(row.get("sales"), row.get("buyers"), 1)


def user_behavior_rfm_history_rows(rows: list[dict[str, Any]], limit: int = 18) -> str:
    monthly_rows = sorted_monthly_behavior_rows(rows)[-limit:]
    if not monthly_rows:
        return '<tr><td colspan="6" class="empty-note">暂无历史月复购趋势，无法做 RFM 长期观测。</td></tr>'
    output = []
    for row in monthly_rows:
        recency = parse_float(row.get("avg_recency_days"))
        frequency = order_per_buyer(row)
        monetary = sales_per_buyer(row)
        output.append(
            f"""
            <tr>
              <td><strong>{esc(row.get("month"))}</strong></td>
              <td class="num">{num(row.get("buyers"))}</td>
              <td class="num">{num(recency, 1) if recency is not None else "-"}<br><span class="muted">距月末天数</span></td>
              <td class="num">{num(frequency, 2)}<br><span class="muted">多次 {pct(row.get("same_month_multi_order_buyer_rate_pct"))}</span></td>
              <td class="num">{money(monetary) if monetary is not None else "-"}<br><span class="muted">{money_short(row.get("sales"))}</span></td>
              <td>{esc(rfm_history_judgement(row, monthly_rows))}</td>
            </tr>
            """
        )
    return "".join(output)


def rfm_history_judgement(row: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    recency_values = [parse_float(r.get("avg_recency_days")) for r in rows]
    recency_values = [float(v) for v in recency_values if v is not None]
    freq_values = [order_per_buyer(r) for r in rows]
    freq_values = [float(v) for v in freq_values if v is not None]
    monetary_values = [sales_per_buyer(r) for r in rows]
    monetary_values = [float(v) for v in monetary_values if v is not None]
    recency = parse_float(row.get("avg_recency_days"))
    frequency = order_per_buyer(row)
    monetary = sales_per_buyer(row)
    notes = []
    if recency is not None and recency_values:
        notes.append("近度更好" if recency <= sum(recency_values) / len(recency_values) else "近度偏弱")
    if frequency is not None and freq_values:
        notes.append("频次偏高" if frequency >= sum(freq_values) / len(freq_values) else "频次偏低")
    if monetary is not None and monetary_values:
        notes.append("金额偏高" if monetary >= sum(monetary_values) / len(monetary_values) else "金额偏低")
    return " / ".join(notes) if notes else "-"


def user_behavior_retention_history_rows(rows: list[dict[str, Any]], limit: int = 18) -> str:
    monthly_rows = sorted_monthly_behavior_rows(rows)[-limit:]
    if not monthly_rows:
        return '<tr><td colspan="7" class="empty-note">暂无历史月复购趋势，无法做留存长期观测。</td></tr>'
    output = []
    for row in monthly_rows:
        buyers = parse_float(row.get("buyers")) or 0
        repeat_buyers = parse_float(row.get("historical_repeat_buyers")) or 0
        new_buyers = max(buyers - repeat_buyers, 0)
        output.append(
            f"""
            <tr>
              <td><strong>{esc(row.get("month"))}</strong></td>
              <td class="num">{num(buyers)}</td>
              <td class="num">{num(repeat_buyers)}</td>
              <td class="num">{num(new_buyers)}</td>
              <td class="num">{pct(row.get("historical_repeat_buyer_rate_pct"))}</td>
              <td class="num">{pct(row.get("repeat_sales_share_pct"))}</td>
              <td class="num">{money_short(row.get("sales"))}</td>
            </tr>
            """
        )
    return "".join(output)


def retention_cell(row: dict[str, Any], offset: int) -> str:
    paid_key = f"m{offset}_paid_buyers"
    rate_key = f"m{offset}_retention_pct"
    paid = parse_float(row.get(paid_key))
    rate = parse_float(row.get(rate_key))
    if paid is None:
        return "-"
    if rate is None and offset == 0:
        rate = ratio(paid, parse_float(row.get("cohort_buyers")), 100)
    return f"{pct(rate)}<br><span class=\"muted\">{num(paid)} 人</span>"


def retention_rate_scale(rows: list[dict[str, Any]], max_offset: int = 24) -> tuple[float, float] | None:
    rates = []
    for row in rows:
        for offset in range(1, max_offset + 1):
            rate = parse_float(row.get(f"m{offset}_retention_pct"))
            if rate is not None:
                rates.append(rate)
    if not rates:
        return None
    return min(rates), max(rates)


def retention_cell_background(row: dict[str, Any], offset: int, scale: tuple[float, float] | None = None) -> str:
    rate = parse_float(row.get(f"m{offset}_retention_pct"))
    if rate is None and offset == 0:
        rate = ratio(parse_float(row.get("m0_paid_buyers")), parse_float(row.get("cohort_buyers")), 100)
    if rate is None:
        return ""
    if scale is None:
        alpha = 0.12 + min(max(rate, 0), 100) / 100 * 0.56
    else:
        low, high = scale
        if high <= low:
            alpha = 0.40
        else:
            normalized = min(max((rate - low) / (high - low), 0), 1)
            alpha = 0.12 + normalized * 0.56
    return f' style="background:rgba(69,145,220,{alpha:.2f});"'


def retention_curve_points(rows: list[dict[str, Any]], max_offset: int = 24) -> list[dict[str, Any]]:
    points = []
    for offset in range(1, max_offset + 1):
        paid_total = 0.0
        cohort_total = 0.0
        cohort_count = 0
        for row in rows:
            paid = parse_float(row.get(f"m{offset}_paid_buyers"))
            cohort_buyers = parse_float(row.get("cohort_buyers"))
            if paid is None or cohort_buyers in (None, 0):
                continue
            paid_total += paid
            cohort_total += cohort_buyers
            cohort_count += 1
        if cohort_total:
            points.append(
                {
                    "offset": offset,
                    "retention_pct": paid_total * 100 / cohort_total,
                    "paid_buyers": paid_total,
                    "cohort_buyers": cohort_total,
                    "cohorts": cohort_count,
                }
            )
    return points


def retention_plateau_point(points: list[dict[str, Any]], start_offset: int = 9, threshold_pp: float = 0.2, window: int = 3) -> dict[str, Any] | None:
    for idx in range(1, max(len(points) - window + 1, 1)):
        if int(points[idx].get("offset") or 0) < start_offset:
            continue
        changes = [
            abs(float(points[j].get("retention_pct") or 0) - float(points[j - 1].get("retention_pct") or 0))
            for j in range(idx, min(idx + window, len(points)))
        ]
        if len(changes) >= window and max(changes) <= threshold_pp:
            return points[idx]
    return None


def retention_curve_svg(rows: list[dict[str, Any]], max_offset: int = 24) -> str:
    points = retention_curve_points(rows, max_offset)
    if not points:
        return '<div class="retention-curve-card empty-note">暂无可绘制的留存曲线。</div>'
    width, height = 1040, 330
    left, right, top, bottom = 62, 34, 34, 54
    values = [float(point["retention_pct"]) for point in points]
    y_max = max(values) * 1.18
    if y_max < 1:
        y_max = 1
    x_step = (width - left - right) / max(len(points) - 1, 1)

    def x_at(index: int) -> float:
        return left + index * x_step

    def y_at(value: float) -> float:
        return top + (y_max - value) / y_max * (height - top - bottom)

    polyline = " ".join(f"{x_at(idx):.1f},{y_at(float(point['retention_pct'])):.1f}" for idx, point in enumerate(points))
    area = f"{left},{height-bottom} {polyline} {x_at(len(points)-1):.1f},{height-bottom}"
    grid = []
    for i in range(5):
        value = y_max * i / 4
        yy = y_at(value)
        grid.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{width-right}" y2="{yy:.1f}" class="retention-grid"/>')
        grid.append(f'<text x="{left-12}" y="{yy+4:.1f}" text-anchor="end" class="retention-axis">{value:.1f}%</text>')

    label_offsets = [1, 3, 6, 9, 12, 18, 24]
    x_labels = []
    for offset in label_offsets:
        point_idx = next((idx for idx, point in enumerate(points) if int(point["offset"]) == offset), None)
        if point_idx is None:
            continue
        x_labels.append(f'<text x="{x_at(point_idx):.1f}" y="{height-18}" text-anchor="middle" class="retention-axis">M+{offset}</text>')

    dots = "".join(
        (
            f'<circle cx="{x_at(idx):.1f}" cy="{y_at(float(point["retention_pct"])):.1f}" r="3.8" class="retention-dot">'
            f'<title>M+{int(point["offset"])}: {float(point["retention_pct"]):.2f}% · {int(point["cohorts"])} 个 cohort</title></circle>'
        )
        for idx, point in enumerate(points)
    )
    value_labels = []
    for idx, point in enumerate(points):
        offset = int(point["offset"])
        if offset not in {1, 3, 6, 9, 12, 18, 24}:
            continue
        value_labels.append(
            f'<text x="{x_at(idx):.1f}" y="{y_at(float(point["retention_pct"]))-9:.1f}" text-anchor="middle" class="retention-value-label">{float(point["retention_pct"]):.2f}%</text>'
        )

    plateau = retention_plateau_point(points)
    marker = ""
    plateau_text = "可观测点不足，暂不判断趋稳点。"
    if plateau:
        plateau_idx = points.index(plateau)
        px = x_at(plateau_idx)
        py = y_at(float(plateau["retention_pct"]))
        marker = (
            f'<line x1="{px:.1f}" y1="{top}" x2="{px:.1f}" y2="{height-bottom}" class="retention-marker-line"/>'
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" class="retention-marker-dot"/>'
            f'<text x="{px+8:.1f}" y="{py-12:.1f}" class="retention-marker-label">趋稳参考 M+{int(plateau["offset"])}</text>'
        )
        plateau_text = f"趋稳参考：M+{int(plateau['offset'])} 后，连续区间月度变化进入约 ±0.2pp 内。"
    latest = points[-1]
    summary = f"加权平均：M+1 {float(points[0]['retention_pct']):.2f}%；M+{int(latest['offset'])} {float(latest['retention_pct']):.2f}%。{plateau_text}"
    return f"""
    <div class="retention-curve-card">
      <div class="retention-curve-head"><strong>留存曲线</strong><span>{esc(summary)}</span></div>
      <svg class="retention-curve-svg" viewBox="0 0 {width} {height}" role="img" aria-label="月留存加权平均曲线">
        <polygon points="{area}" class="retention-area"/>
        {''.join(grid)}
        <line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" class="retention-axis-line"/>
        {''.join(x_labels)}
        <polyline points="{polyline}" class="retention-line"/>
        {dots}
        {''.join(value_labels)}
        {marker}
      </svg>
    </div>
    """


def user_behavior_retention_rows(rows: list[dict[str, Any]], max_offset: int = 24) -> str:
    if not rows:
        return '<tr><td colspan="26" class="empty-note">暂无月留存 cohort。需要先按 buyer_Email + 首购支付月 + 后续支付月生成 order_repurchase_retention_cohort 文件，不能从聚合复购率反推。</td></tr>'
    output = []
    sorted_rows = sorted(rows, key=lambda item: str(item.get("cohort_month") or ""))
    scale = retention_rate_scale(sorted_rows, max_offset)
    for row in sorted_rows:
        cells = [
            f'<td><strong>{esc(row.get("cohort_month"))}</strong></td>',
            f'<td class="num">{num(row.get("cohort_buyers"))}</td>',
        ]
        for offset in range(1, max_offset + 1):
            cells.append(f'<td class="num retention-cell"{retention_cell_background(row, offset, scale)}>{retention_cell(row, offset)}</td>')
        output.append("<tr>" + "".join(cells) + "</tr>")
    return "".join(output)


def user_behavior_page_body(data: dict[str, Any], latest_month: str) -> str:
    repurchase = data.get("repurchase") or {}
    cohort = repurchase.get("month_cohort") or {}
    overview = repurchase.get("overview") or {}
    monthly_rows = repurchase.get("monthly_trend") or []
    flow = data.get("flow") or {}
    flow_overview = flow.get("overview") or {}
    line_source_rows = flow.get("line_source_flows") or []
    segment_source_rows = flow.get("segment_source_flows") or []
    latest_trend = monthly_rows[-1] if monthly_rows else {}
    prev_trend = monthly_rows[-2] if len(monthly_rows) >= 2 else {}
    latest_rate = latest_trend.get("historical_repeat_buyer_rate_pct", cohort.get("historical_repeat_buyer_rate_pct"))
    prev_rate = prev_trend.get("historical_repeat_buyer_rate_pct")
    retention_headers = "".join(f"<th>{offset}个月后</th>" for offset in range(1, 25))
    return f"""
    {user_behavior_note_rows(data.get("notes") or [])}
    <h3>4.A 复购概览</h3>
    <div class="kpi-grid">
      {kpi("本月买家数", num(cohort.get("buyers")), f"邮箱覆盖 {pct(overview.get('email_coverage_pct'))}")}
      {kpi("历史复购买家率", pct(cohort.get("historical_repeat_buyer_rate_pct")), f"{num(cohort.get('historical_repeat_buyers'))} / {num(cohort.get('buyers'))}")}
      {kpi("当月多次下单率", pct(cohort.get("same_month_multi_order_buyer_rate_pct")), f"{num(cohort.get('same_month_multi_order_buyers'))} / {num(cohort.get('buyers'))}")}
      {kpi("复购买家销售占比", pct(cohort.get("repeat_sales_share_pct")), f"{money_short(cohort.get('repeat_sales'))} / {money_short(cohort.get('sales'))}")}
      {kpi("人均订单数", num(cohort.get("orders_per_buyer"), 2), f"订单 {num(cohort.get('orders'))}")}
      {kpi("复购率环比", pp(float(latest_rate) - float(prev_rate)) if latest_rate is not None and prev_rate is not None else "-", f"{latest_month} vs 上月")}
    </div>
    <p class="section-intro">复购口径来自订单宽表买家邮箱去重：本月买家中，首次有效同品线订单早于本月 1 日的买家记为历史复购；金额仅作订单行为分析，不与利润表口径混用。</p>
    <div class="sub-card product-line-panel">
        <h4>大品线复购对比</h4>
        <table><thead><tr><th>品线</th><th class="num-head">买家</th><th class="num-head">订单金额</th><th class="num-head">历史复购率</th><th class="num-head">当月多次</th><th class="num-head">复购销售占比</th></tr></thead><tbody>{user_behavior_product_line_rows(data.get("product_line_summary") or [], data.get("product_line_drilldown") or {})}</tbody></table>
        {user_behavior_product_line_drilldown_note(data)}
    </div>
    <div class="sub-card repurchase-interval-panel">
        <h4>复购间隔分布</h4>
        <div class="interval-panel-stack">
          <table class="interval-master-table"><thead><tr><th>间隔</th><th class="num-head">买家-复购对数</th><th class="num-head">占比</th></tr></thead><tbody>{user_behavior_interval_rows(repurchase.get("repurchase_interval_buckets") or [], data.get("product_line_interval_breakdown") or [])}</tbody></table>
          <h5>按品类拆分</h5>
          {user_behavior_interval_foldouts(data.get("product_line_interval_breakdown") or [])}
        </div>
      </div>

    <h3>4.B RFM 长期观测</h3>
    <p class="section-intro">按标准 RFM 顺序做历史月长期观察：Recency 看该月支付买家最近支付距月末天数，Frequency 看人均订单数和当月多次下单率，Monetary 看人均支付金额和总支付金额。</p>
    <div class="wide-table-wrap">
      <table class="rfm-history-table">
        <thead><tr><th>月份</th><th class="num-head">支付买家</th><th class="num-head">Recency</th><th class="num-head">Frequency</th><th class="num-head">Monetary</th><th>长期观察</th></tr></thead>
        <tbody>{user_behavior_rfm_history_rows(monthly_rows)}</tbody>
      </table>
    </div>

    <h3>4.C 月留存 cohort（留存=支付）</h3>
    <p class="section-intro">按首购支付月分 cohort：行是当月新增支付用户，列是该 cohort 在首购后第 N 个月仍有有效支付订单的人数和留存率，用来判断新增用户何时流失。</p>
    {retention_curve_svg(data.get("retention_cohort") or [])}
    <div class="wide-table-wrap">
      <table class="retention-table">
        <thead><tr><th>首购月</th><th class="num-head">新增支付用户</th>{retention_headers}</tr></thead>
        <tbody>{user_behavior_retention_rows(data.get("retention_cohort") or [])}</tbody>
      </table>
    </div>

    <h3>4.D 行为路径与复购商品</h3>
    <div class="kpi-grid compact">
      {kpi("跨品线买家率", pct(flow_overview.get("cross_line_buyer_rate_pct")), f"全部品线买家 {num(flow_overview.get('buyers'))}")}
      {kpi("历史老客率", pct(flow_overview.get("existing_buyer_rate_pct")), f"老客 {num(flow_overview.get('existing_buyers'))}")}
      {kpi("新客/首购率", pct(flow_overview.get("new_buyer_rate_pct")), f"新客 {num(flow_overview.get('new_buyers'))}")}
      {kpi("行为订单数", num(flow_overview.get("orders")), "按 orderId 去重")}
      {kpi("行为销售额", money_short(flow_overview.get("sales")), "订单宽表")}
    </div>
    <div class="sub-card">
      <h4>总览视图</h4>
      <table><thead><tr><th>视图</th><th class="num-head">买家数</th><th class="num-head">占比</th><th>说明</th></tr></thead>
      <tbody>
        <tr><td><strong>新客首购</strong></td><td class="num">{num(flow_overview.get("new_buyers"))}</td><td class="num">{pct(flow_overview.get("new_buyer_rate_pct"))}</td><td>本月首次有效购买的买家。</td></tr>
        <tr><td><strong>老客复购</strong></td><td class="num">{num(flow_overview.get("existing_buyers"))}</td><td class="num">{pct(flow_overview.get("existing_buyer_rate_pct"))}</td><td>本月购买且历史有有效订单的买家。</td></tr>
        <tr><td><strong>跨品线流动</strong></td><td class="num">{num(flow_overview.get("cross_line_buyers"))}</td><td class="num">{pct(flow_overview.get("cross_line_buyer_rate_pct"))}</td><td>历史品线与本月品线不同的买家。</td></tr>
      </tbody></table>
    </div>
    <div class="two-col">
      <div class="sub-card">
        <h4>品线流动 Top 路径</h4>
        <table><thead><tr><th>#</th><th>上次购买</th><th>本月购买</th><th>买家类型</th><th class="num-head">买家</th><th class="num-head">占本月买家</th></tr></thead><tbody>{user_behavior_flow_rows(line_source_rows)}</tbody></table>
      </div>
      <div class="sub-card">
        <h4>细分胶体流动 Top 路径</h4>
        <table><thead><tr><th>#</th><th>上次购买</th><th>本月购买</th><th>买家类型</th><th class="num-head">买家</th><th class="num-head">占胶体路径</th></tr></thead><tbody>{user_behavior_flow_rows(segment_source_rows)}</tbody></table>
      </div>
    </div>
    <div class="sub-card">
      <h4>复购买家 Top ASIN</h4>
      <table><thead><tr><th>#</th><th>ASIN</th><th>MSKU</th><th class="num-head">复购买家</th><th class="num-head">复购订单</th><th class="num-head">复购金额</th></tr></thead><tbody>{user_behavior_top_repeat_rows(repurchase.get("top_repeat_products") or [])}</tbody></table>
    </div>
    <p class="block-note">展示量只使用广告/搜索已有曝光字段；订单行为路径暂不能反推出自然展示占比。</p>
    """


SEARCH_CATEGORY_CONFIG = [
    {
        "key": "brand",
        "label": "品牌词（Beetles + 拼写变体）",
        "judgement": "品牌粘性",
        "terms": ["beetles", "beetle"],
    },
    {
        "key": "competitor_brand",
        "label": "竞品品牌词（Modelones 等被动流量）",
        "judgement": "竞品流量截取效率",
        "terms": [
            "modelones", "gaoy", "canni", "born pretty", "bornpretty", "opi", "dnd",
            "double rhythm", "rarjsm", "vanreesa", "jodsone", "melodysusie", "mizhse",
            "coscelia", "venalisa", "makartt", "aimeili", "aimeli", "btartbox", "btartboxnails",
        ],
    },
    {
        "key": "category",
        "label": "品类词（gel polish / nail kit）",
        "judgement": "品类竞争",
        "terms": ["gel polish", "gel nail", "nail polish", "nail kit", "gel x", "nail art", "manicure"],
    },
    {
        "key": "color",
        "label": "颜色词（pink/white/nude/pastel）",
        "judgement": "色彩心智",
        "terms": [
            "pink", "white", "nude", "pastel", "black", "red", "blue", "green", "yellow",
            "purple", "silver", "gold", "orange", "brown", "gray", "grey", "neon", "milky",
        ],
    },
    {
        "key": "function",
        "label": "功能词（long lasting / no chip）",
        "judgement": "卖点匹配",
        "terms": [
            "long lasting", "no chip", "builder", "top coat", "base coat", "rubber base",
            "cat eye", "magnetic", "glitter", "chrome", "jelly", "sheer", "thermal",
            "glow", "luminous", "peel off", "quick dry",
        ],
    },
    {
        "key": "compliance",
        "label": "合规词（hema free / non-toxic）",
        "judgement": "合规心智",
        "terms": ["hema", "non toxic", "non-toxic", "tpo", "vegan", "cruelty", "hypoallergenic"],
    },
    {
        "key": "scenario",
        "label": "使用场景词（wedding / vacation）",
        "judgement": "场景营销",
        "terms": [
            "wedding", "vacation", "christmas", "halloween", "summer", "spring", "party",
            "valentine", "easter", "birthday", "salon", "french", "holiday", "winter", "mothers day",
        ],
    },
]


def keyword_category_rule_records() -> list[dict[str, str]]:
    return [
        {
            "category_key": str(item["key"]),
            "category_name": str(item["label"]),
            "judgement": str(item["judgement"]),
            "match_terms": " / ".join(str(term) for term in item["terms"]),
            "match_rule": "搜索词转小写后，包含任一命中词根即归入该类型；不同类型允许重叠。",
        }
        for item in SEARCH_CATEGORY_CONFIG
    ]


def write_keyword_category_csv(path: Path) -> None:
    rows = keyword_category_rule_records()
    fieldnames = ["category_key", "category_name", "judgement", "match_terms", "match_rule"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def keyword_category_rule_table() -> str:
    rows = "".join(
        f"""
        <tr>
          <td><strong>{esc(row["category_name"])}</strong></td>
          <td>{esc(row["judgement"])}</td>
          <td class="rule-terms">{esc(row["match_terms"])}</td>
          <td>{esc(row["match_rule"])}</td>
        </tr>
        """
        for row in keyword_category_rule_records()
    )
    return f"""
    <div class="keyword-rule-panel">
      <div class="rule-actions">
        <div>
          <h4>搜索词类型规则表</h4>
          <p>该分类不是源表字段，是当前报告用于理解用户搜索意图的规则词篮；业务确认后可继续调整词根。</p>
        </div>
        <a class="download-btn" href="{KEYWORD_CATEGORY_CSV_NAME}" download>下载分类规则 CSV</a>
      </div>
      <table class="rule-table">
        <thead><tr><th>搜索词类型</th><th>页面判断</th><th>命中词根</th><th>匹配方式</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
      <p class="block-note">注意：词篮允许重叠，例如 “beetles pink gel polish” 可同时命中品牌词、颜色词和品类词；因此下方各类型占比不能相加。</p>
    </div>
    """


def search_matches(row: dict[str, Any], terms: list[str]) -> bool:
    query = (row.get("search_query") or "").lower()
    return bool(query) and any(term in query for term in terms)


def sum_search_metrics(rows: list[dict[str, Any]]) -> dict[str, float]:
    totals = {
        "query_qty": 0.0,
        "exposure_total": 0.0,
        "exposure_asin": 0.0,
        "hits_total": 0.0,
        "hits_asin": 0.0,
        "purchase_total": 0.0,
        "purchase_asin": 0.0,
    }
    for row in rows:
        if not (row.get("search_query") or "").strip():
            continue
        for key in totals:
            totals[key] += float(row.get(key) or 0)
    totals["bt_cvr_pct"] = ratio(totals["purchase_asin"], totals["hits_asin"], 100) or 0
    totals["market_cvr_pct"] = ratio(totals["purchase_total"], totals["hits_total"], 100) or 0
    totals["purchase_share_pct"] = ratio(totals["purchase_asin"], totals["purchase_total"], 100) or 0
    return totals


def search_category_stats(data: dict[str, Any], latest_month: str) -> dict[str, Any]:
    rows_by_label = data.get("search_rows_by_label", {})
    current_rows = rows_by_label.get(latest_month, [])
    year, month = latest_month.split("-")
    yoy_rows = rows_by_label.get(f"{int(year) - 1}-{month}", [])
    current_total = sum_search_metrics(current_rows)
    yoy_total = sum_search_metrics(yoy_rows)
    categories = []
    by_key = {}
    for config in SEARCH_CATEGORY_CONFIG:
        cur_rows = [row for row in current_rows if search_matches(row, config["terms"])]
        old_rows = [row for row in yoy_rows if search_matches(row, config["terms"])]
        cur = sum_search_metrics(cur_rows)
        old = sum_search_metrics(old_rows)
        cur["share_pct"] = ratio(cur["query_qty"], current_total["query_qty"], 100) or 0
        cur["yoy_pct"] = delta(cur["query_qty"], old["query_qty"])
        item = {"config": config, **cur}
        categories.append(item)
        by_key[config["key"]] = item

    top_queries = sorted(
        [row for row in current_rows if (row.get("search_query") or "").strip()],
        key=lambda row: float(row.get("query_qty") or 0),
        reverse=True,
    )[:10]
    low_coverage = [
        row
        for row in current_rows
        if (row.get("search_query") or "").strip()
        and float(row.get("purchase_total") or 0) > 0
        and float(row.get("purchase_share_pct") or 0) < 5
    ]
    low_coverage = sorted(
        low_coverage,
        key=lambda row: (float(row.get("query_qty") or 0), float(row.get("purchase_total") or 0)),
        reverse=True,
    )[:10]
    brand = by_key.get("brand", {})
    category = by_key.get("category", {})
    return {
        "current_total": current_total,
        "yoy_total": yoy_total,
        "categories": categories,
        "by_key": by_key,
        "top_queries": top_queries,
        "low_coverage": low_coverage,
        "brand_search_qty": brand.get("query_qty", 0),
        "brand_share_pct": brand.get("share_pct", 0),
        "brand_yoy_pct": brand.get("yoy_pct"),
        "category_purchase_share_pct": category.get("purchase_share_pct", 0),
    }


def search_category_rows(stats: dict[str, Any]) -> str:
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(item["config"]["label"])}</strong></td>
          <td class="num">{num(item.get("query_qty"))}</td>
          <td class="num">{pct(item.get("share_pct"))}</td>
          <td class="num">{pct(item.get("yoy_pct"), True)}</td>
          <td class="num">{pct(item.get("bt_cvr_pct"))}</td>
          <td class="num">{pct(item.get("market_cvr_pct"))}</td>
          <td>{esc(item["config"]["judgement"])}</td>
        </tr>
        """
        for item in stats["categories"]
    )


def search_list_rows(rows: list[dict[str, Any]], total_query_qty: float) -> str:
    if not rows:
        return '<tr><td colspan="3" class="empty-note">暂无可展示搜索词</td></tr>'
    output = []
    for row in rows:
        share = ratio(row.get("query_qty"), total_query_qty, 100)
        purchase_share = float(row.get("purchase_share_pct") or 0)
        share_class = "search-share-hit" if purchase_share >= 0.01 else "search-share-zero"
        purchase_label = f"BT购买份额 {pct(purchase_share)}"
        output.append(
            f"""
            <tr>
              <td><em>{esc(row.get("search_query"))}</em></td>
              <td class="num">{pct(share)}</td>
              <td class="num"><span class="{share_class}">{purchase_label}</span></td>
            </tr>
            """
        )
    return "".join(output)


KEYWORD_SCOPE_FIELD_MAP = {
    "s04_segment_code": "segment",
    "s05_price_band_standard": "price",
    "s05_color_family_standard": "color",
    "s05_compliance_standard": "hema",
    "s05_bottle_craft_standard": "bottle",
    "s05_color_count_standard": "count",
}
KEYWORD_SCOPE_CACHE: dict[str, dict[tuple[str, str], list[dict[str, Any]]]] = {}


def ensure_keyword_scope_cache(conn: sqlite3.Connection, latest_month: str) -> bool:
    if latest_month in KEYWORD_SCOPE_CACHE:
        return True
    if not table_exists(conn, "mid_bt_search_query_asin_4w"):
        return False
    std_rows = conn.execute(
        f"""
        SELECT
            asin,
            s04_segment_code,
            s05_price_band_standard,
            s05_color_family_standard,
            s05_compliance_standard,
            s05_bottle_craft_standard,
            s05_color_count_standard
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND is_bt = 1
          AND asin IS NOT NULL
          AND asin != ''
        """,
        [latest_month],
    ).fetchall()
    scopes_by_asin: dict[str, list[tuple[str, str]]] = {}
    for row in std_rows:
        asin = row[0]
        scopes: list[tuple[str, str]] = []
        for scope_type, value in [
            ("segment", row[1]),
            ("price", row[2]),
            ("color", row[3]),
            ("hema", row[4]),
            ("bottle", row[5]),
            ("count", row[6]),
        ]:
            if value and value != "未映射/待确认":
                scopes.append((scope_type, str(value)))
        if scopes:
            scopes_by_asin[asin] = scopes
    if not scopes_by_asin:
        KEYWORD_SCOPE_CACHE[latest_month] = {}
        return True

    agg: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in conn.execute(
        """
        SELECT
            asin,
            search_query,
            period_start,
            period_end,
            query_qty,
            hits_total,
            hits_asin,
            purchase_total,
            purchase_asin,
            exposure_asin
        FROM mid_bt_search_query_asin_4w
        WHERE report_month = ?
          AND search_query IS NOT NULL
          AND TRIM(search_query) != ''
        """,
        [latest_month],
    ).fetchall():
        asin = row[0]
        scopes = scopes_by_asin.get(asin)
        if not scopes:
            continue
        search_query = str(row[1] or "").strip()
        period_key = f"{row[2] or ''}|{row[3] or ''}"
        for scope_type, scope_value in scopes:
            key = (scope_type, scope_value, search_query)
            item = agg.setdefault(
                key,
                {
                    "search_query": search_query,
                    "_asins": set(),
                    "_query_qty_by_period": {},
                    "_hits_total_by_period": {},
                    "_purchase_total_by_period": {},
                    "asin_count": 0,
                    "query_qty": 0.0,
                    "hits_total": 0.0,
                    "hits_asin": 0.0,
                    "purchase_total": 0.0,
                    "purchase_asin": 0.0,
                    "exposure_asin": 0.0,
                },
            )
            item["_asins"].add(asin)
            item["_query_qty_by_period"][period_key] = max(
                item["_query_qty_by_period"].get(period_key, 0.0),
                float(row[4] or 0),
            )
            item["_hits_total_by_period"][period_key] = max(
                item["_hits_total_by_period"].get(period_key, 0.0),
                float(row[5] or 0),
            )
            item["hits_asin"] += float(row[6] or 0)
            item["_purchase_total_by_period"][period_key] = max(
                item["_purchase_total_by_period"].get(period_key, 0.0),
                float(row[7] or 0),
            )
            item["purchase_asin"] += float(row[8] or 0)
            item["exposure_asin"] += float(row[9] or 0)

    cache: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for (scope_type, scope_value, _query), item in agg.items():
        item["asin_count"] = len(item["_asins"])
        item["query_qty"] = sum(item["_query_qty_by_period"].values())
        item["hits_total"] = sum(item["_hits_total_by_period"].values())
        item["purchase_total"] = sum(item["_purchase_total_by_period"].values())
        item["click_share_pct"] = ratio(item["hits_asin"], item["hits_total"], 100)
        item["purchase_share_pct"] = ratio(item["purchase_asin"], item["purchase_total"], 100)
        item["asin_ctr_pct"] = ratio(item["hits_asin"], item["exposure_asin"], 100)
        for hidden_key in ["_asins", "_query_qty_by_period", "_hits_total_by_period", "_purchase_total_by_period"]:
            item.pop(hidden_key, None)
        if item["purchase_asin"] > 0 or item["hits_asin"] > 0:
            cache.setdefault((scope_type, scope_value), []).append(item)
    KEYWORD_SCOPE_CACHE[latest_month] = cache
    return True


def dimension_condition_sql_with_alias(condition: tuple[str, str, Any] | None, alias: str) -> tuple[str, list[Any]]:
    if condition is None:
        return "1=0", []
    field, operator, value = condition
    allowed = {
        "s04_segment_code",
        "s04_segment_name",
        "s05_price_band_standard",
        "s05_color_family_standard",
        "s05_compliance_standard",
        "s05_bottle_craft_standard",
        "s05_color_count_standard",
    }
    if field not in allowed:
        raise ValueError(f"Unsupported keyword dimension field: {field}")
    column = f"{alias}.{field}"
    if operator == "=":
        return f"{column} = ?", [value]
    if operator == "IN":
        values = list(value)
        return f"{column} IN ({','.join('?' for _ in values)})", values
    raise ValueError(f"Unsupported keyword dimension condition: {condition}")


def fetch_keyword_rows_for_condition(
    conn: sqlite3.Connection,
    latest_month: str,
    condition: tuple[str, str, Any] | None,
    limit: int = 10,
    mode: str = "top_purchase",
) -> list[dict[str, Any]]:
    if not ensure_keyword_scope_cache(conn, latest_month):
        return []
    if condition is None:
        return []
    field, operator, value = condition
    if operator != "=" or field not in KEYWORD_SCOPE_FIELD_MAP:
        return []
    scope_type = KEYWORD_SCOPE_FIELD_MAP[field]
    low_filter = "AND purchase_total > 0 AND purchase_share_pct < 5" if mode == "low_share" else ""
    order_sql = (
        "query_qty DESC, purchase_total DESC, purchase_asin DESC"
        if mode == "low_share"
        else "purchase_asin DESC, hits_asin DESC, query_qty DESC"
    )
    rows = list(KEYWORD_SCOPE_CACHE.get(latest_month, {}).get((scope_type, str(value)), []))
    if mode == "low_share":
        rows = [
            row for row in rows
            if float(row.get("purchase_total") or 0) > 0
            and row.get("purchase_share_pct") is not None
            and float(row.get("purchase_share_pct") or 0) < 5
        ]
        return sorted(
            rows,
            key=lambda row: (
                float(row.get("query_qty") or 0),
                float(row.get("purchase_total") or 0),
                float(row.get("purchase_asin") or 0),
            ),
            reverse=True,
        )[:limit]
    return sorted(
        rows,
        key=lambda row: (
            float(row.get("purchase_asin") or 0),
            float(row.get("hits_asin") or 0),
            float(row.get("query_qty") or 0),
        ),
        reverse=True,
    )[:limit]


def scoped_search_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="6" class="empty-note">暂无该维度下的 ASIN 搜索词数据</td></tr>'
    output = []
    for row in rows:
        purchase_share = row.get("purchase_share_pct")
        share_cls = " search-share-hit" if purchase_share is not None and purchase_share > 0 else ""
        output.append(
            f"""
            <tr>
              <td><em>{esc(row.get("search_query"))}</em></td>
              <td class="num">{num(row.get("query_qty"))}</td>
              <td class="num">{num(row.get("hits_asin"))}</td>
              <td class="num">{num(row.get("purchase_asin"))}</td>
              <td class="num"><strong class="{share_cls.strip()}">{pct(purchase_share)}</strong></td>
              <td class="num">{row.get("asin_count")}</td>
            </tr>
            """
        )
    return "".join(output)


def scoped_keyword_tables(top_rows: list[dict[str, Any]], low_rows: list[dict[str, Any]]) -> str:
    return f"""
    <div class="two-col keyword-scope-grid">
      <div class="sub-card">
        <h4>BT 搜索关键词 TOP 10</h4>
        <table>
          <thead><tr><th>搜索词</th><th>查询量</th><th>BT点击</th><th>BT购买</th><th>BT购买份额</th><th>ASIN数</th></tr></thead>
          <tbody>{scoped_search_rows(top_rows)}</tbody>
        </table>
      </div>
      <div class="sub-card">
        <h4>高流量低购买份额词</h4>
        <table>
          <thead><tr><th>搜索词</th><th>查询量</th><th>BT点击</th><th>BT购买</th><th>BT购买份额</th><th>ASIN数</th></tr></thead>
          <tbody>{scoped_search_rows(low_rows)}</tbody>
        </table>
      </div>
    </div>
    """


def segment_keyword_block(
    conn: sqlite3.Connection,
    latest_month: str,
    title: str,
    condition: tuple[str, str, Any] | None,
) -> str:
    top_rows = fetch_keyword_rows_for_condition(conn, latest_month, condition, 10, "top_purchase")
    low_rows = fetch_keyword_rows_for_condition(conn, latest_month, condition, 10, "low_share")
    return f"""
    <div class="mini-head">★ 搜索词表现（BT ASIN · {esc(title)}）</div>
    <p class="block-note">按该胶体下 BT ASIN 的近4周搜索词表现聚合；当前数据不含竞品搜索词归因，也不含 VOC 好评/差评关键词。</p>
    {scoped_keyword_tables(top_rows, low_rows)}
    """


def fetch_keyword_dimension_values(
    conn: sqlite3.Connection,
    latest_month: str,
    field: str,
) -> list[dict[str, Any]]:
    field = ensure_standard_dim_field(field)
    rows = conn.execute(
        f"""
        SELECT
            {field} AS dimension_value,
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND is_bt = 1
          AND {field} IS NOT NULL
          AND {field} != ''
          AND {field} != '未映射/待确认'
        GROUP BY {field}
        HAVING bt_sales > 0
        """,
        [latest_month],
    ).fetchall()
    return sorted(
        [
            {"dimension_value": row[0], "total_sales": float(row[1] or 0), "bt_sales": float(row[2] or 0)}
            for row in rows
        ],
        key=lambda item: standard_dim_sort_key(field, item["dimension_value"]),
    )


def dimension_keyword_block(
    conn: sqlite3.Connection,
    latest_month: str,
    dim_label: str,
    field: str,
) -> str:
    if not table_exists(conn, "mid_bt_search_query_asin_4w"):
        return '<div class="empty-note">暂无 ASIN×搜索词表，请先更新搜索词中间表。</div>'
    values = fetch_keyword_dimension_values(conn, latest_month, field)
    if not values:
        return f'<div class="empty-note">暂无{esc(dim_label)}搜索词数据</div>'
    blocks = []
    for idx, item in enumerate(values):
        value = item["dimension_value"]
        condition = (field, "=", value)
        top_rows = fetch_keyword_rows_for_condition(conn, latest_month, condition, 10, "top_purchase")
        low_rows = fetch_keyword_rows_for_condition(conn, latest_month, condition, 10, "low_share")
        if not top_rows and not low_rows:
            continue
        open_attr = " open" if idx < 2 else ""
        blocks.append(
            f"""
            <details class="price-compare-block keyword-dimension-block"{open_attr}>
              <summary>
                <strong>{esc(value)}</strong>
                <span>BT 销售额 {money_short(item.get("bt_sales"))}</span>
              </summary>
              {scoped_keyword_tables(top_rows, low_rows)}
            </details>
            """
        )
    return f"""
    <div class="mini-head">★ {esc(dim_label)} · 搜索词表现（BT ASIN）</div>
    <p class="block-note">按每个{esc(dim_label)}值下 BT ASIN 的近4周搜索词表现聚合；这里只做 BT 自身搜索承接，不虚构竞品关键词和 VOC 词。</p>
    <div class="price-products-list">{''.join(blocks) or '<div class="empty-note">暂无可展示搜索词</div>'}</div>
    """


def search_behavior_block(data: dict[str, Any], latest_month: str, heading: str = "3.B 搜索词数据") -> str:
    stats = search_category_stats(data, latest_month)
    total_query_qty = stats["current_total"].get("query_qty", 0)
    nonbrand_share = 100 - float(stats.get("brand_share_pct") or 0)
    return f"""
    <h3>{esc(heading)}</h3>
    {keyword_category_rule_table()}
    <div class="kpi-grid">
      {kpi("品牌词搜索量", num(stats.get("brand_search_qty")), f"YoY {pct(stats.get('brand_yoy_pct'), True)}")}
      {kpi("品牌词/非品牌词占比", f"{pct(stats.get('brand_share_pct'))} / {pct(nonbrand_share)}", "品牌健康线")}
      {kpi("Branded Search YoY", pct(stats.get("brand_yoy_pct"), True), "品牌力指标")}
      {kpi("品类词购买份额", pct(stats.get("category_purchase_share_pct")), "BT 在品类词购买中的份额")}
    </div>
    <table>
      <thead><tr><th>搜索词类型</th><th>搜索量</th><th>占比</th><th>YoY</th><th>BT转化率</th><th>品类平均转化率</th><th>判断</th></tr></thead>
      <tbody>{search_category_rows(stats)}</tbody>
    </table>
    <div class="two-col">
      <div class="sub-card">
        <h4>BT 流量 TOP 10 搜索词</h4>
        <table><tbody>{search_list_rows(stats["top_queries"], total_query_qty)}</tbody></table>
      </div>
      <div class="sub-card">
        <h4>BT 低购买份额词（当前窗口）</h4>
        <table><tbody>{search_list_rows(stats["low_coverage"], total_query_qty)}</tbody></table>
      </div>
    </div>
    <p class="section-intro">搜索词类型为 query 文本规则识别，允许一个词命中多个类型；这里不展示真 SOV、不展示用户画像，也不把规则识别结果当作平台原生字段。</p>
    """


def ads_keyword_page_body(data: dict[str, Any], latest_month: str) -> str:
    ads = data.get("ads") or {}
    search = data.get("search") or {}
    search_window = (
        f"{search.get('window_start')} ~ {search.get('window_end')}"
        if search.get("window_start") and search.get("window_end")
        else "近4周"
    )
    return f"""
    <h3>3.A 广告转化数据</h3>
    <div class="kpi-grid">
      {kpi("Session", num(ads.get("sessions")), "广告月表全站 Session")}
      {kpi("全站 CVR", pct(ads.get("total_cvr_pct")), "全站订单 / Session")}
      {kpi("全站销售额", money_short(ads.get("total_sales")), f"订单 {num(ads.get('total_orders'))}")}
      {kpi("非广告归因销售额", money_short(ads.get("non_ad_sales")), f"占全站 {pct(ads.get('non_ad_sales_share_pct'))}")}
      {kpi("广告曝光", num(ads.get("impressions")), f"ASIN {int(ads.get('asin_count') or 0)}")}
      {kpi("广告点击", num(ads.get("clicks")), f"CTR {pct(ads.get('ctr_pct'))}")}
      {kpi("站内广告花费", money_short(ads.get("ad_spend")), f"CPC {money(ads.get('cpc'))}")}
      {kpi("广告销售额", money_short(ads.get("ad_sales")), f"ROAS {num(ads.get('roas'), 2)}")}
      {kpi("广告 CTR", pct(ads.get("ctr_pct")), "点击 / 曝光")}
      {kpi("广告 CVR", pct(ads.get("ad_cvr_pct")), "广告订单 / 点击")}
      {kpi("广告 ACOS", pct(ads.get("acos_pct")), "站内广告花费 / 广告销售额")}
      {kpi("站内广告 TACoS", pct(ads.get("station_ads_tacos_pct")), "站内广告花费 / 广告月表销售额")}
    </div>
    <p class="section-intro">广告月表提供全站 Session、全站订单和全站销售额；全站 CVR = 全站订单 / Session。非广告归因销售额 = 全站销售额 - 广告销售额。自然 Session 暂无原生字段，不能用 Session - 广告点击硬算。站内广告 TACoS 统一使用广告月表内部口径：站内广告花费 / 广告月表销售额；利润表推广费合计不参与 TACoS。</p>
    <table>
      <thead><tr><th>ASIN</th><th>品线</th><th>标题</th><th>站内广告花费</th><th>广告销售额</th><th>ACOS</th><th>点击</th><th>CTR</th><th>CPC</th></tr></thead>
      <tbody>{ads_asin_rows(data.get("ads_top_asins", []))}</tbody>
    </table>

    {search_behavior_block(data, latest_month, "3.B 搜索词数据")}

    <h3>3.C 搜索词近4周漏斗</h3>
    <div class="kpi-grid">
      {kpi("搜索词数", num(search.get("query_count")), search_window)}
      {kpi("搜索点击份额", pct(search.get("click_share_pct")), f"BT点击 {num(search.get('hits_asin'))}")}
      {kpi("搜索购买份额", pct(search.get("purchase_share_pct")), f"BT购买 {num(search.get('purchase_asin'))}")}
      {kpi("搜索曝光份额", pct(search.get("exposure_share_pct")), f"BT曝光 {num(search.get('exposure_asin'))}")}
    </div>
    <p class="section-intro">搜索词表是 BT ASIN 在 Amazon 查询词中的曝光、点击、加购、购买份额；当前无法识别竞品品牌，也不能替代全市场关键词份额。</p>
    <table>
      <thead><tr><th>搜索词</th><th>查询量</th><th>BT点击</th><th>BT购买</th><th>BT点击份额</th><th>BT购买份额</th><th>BT CTR</th></tr></thead>
      <tbody>{search_query_rows(data.get("search_top_queries", []))}</tbody>
    </table>
    """


def nav_html() -> str:
    groups = [
        ("总体 · Overall", [("s01", "01", "问题共识"), ("s02", "02", "经营漏斗"), ("s02b", "02b", "库存动销")]),
        ("03 广告&搜索", [("s03", "03", "广告&搜索")]),
        ("04 用户行为", [("s04-user", "04", "用户行为")]),
        (
            "04 胶体细分",
            [
                ("s04-0", "4.0", "胶体市场总览"),
                ("s04-1", "4.1", "纯色"),
                ("s04-2", "4.2", "猫眼"),
                ("s04-3", "4.3", "闪粉"),
                ("s04-4", "4.4", "螺纹"),
                ("s04-5", "4.5", "夜光"),
                ("s04-6", "4.6", "温变"),
                ("s04-7", "4.7", "透色"),
                ("s04-8", "4.8", "混合套组"),
            ],
        ),
        (
            "05 横切维度",
            [
                ("s05-1", "5.1", "价格段"),
                ("s05-2", "5.2", "颜色趋势"),
                ("s05-3", "5.3", "合规 HEMA"),
                ("s05-4", "5.4", "瓶身工艺"),
                ("s05-5", "5.5", "颜色支数"),
            ],
        ),
        (
            "索引、VOC与总结",
            [("s01b", "05b", "细维度清单"), ("s06", "06", "VOC质量"), ("s07", "07", "综合总结"), ("s08", "08", "发版说明")],
        ),
    ]
    return "".join(
        f"""
        <div class="nav-group">
          <div class="nav-group-title">{esc(title)}</div>
          {''.join(f'<a class="nav-item" data-target="{sid}"><span class="nav-num">{num_}</span>{esc(label)}</a>' for sid, num_, label in links)}
        </div>
        """
        for title, links in groups
    )


def kpi(label: str, value: str, note: str = "", cls: str = "", note_html: bool = False) -> str:
    tooltip = KPI_TOOLTIPS.get(label.strip())
    help_html = (
        f'<span class="k-help" tabindex="0" aria-label="指标口径：{esc(tooltip)}" data-tip="{esc(tooltip)}">?</span>'
        if tooltip
        else ""
    )
    note_out = note if note_html else esc(note)
    return f'<div class="kpi {cls}"><div class="k-label"><span>{esc(label)}</span>{help_html}</div><div class="k-value">{value}</div><div class="k-delta">{note_out}</div></div>'


def manual_conclusion_module(section_id: str) -> str:
    storage_key = f"bt-color-gel-manual-conclusion:{section_id}"
    return f"""
    <div class="manual-conclusion" data-section="{esc(section_id)}" data-manual-section="{esc(section_id)}">
      <div class="manual-conclusion-head">
        <div>
          <strong>人工结论汇报</strong>
          <span>多人同步保存；同一模块编辑时会软锁并做版本冲突提示，避免互相覆盖。</span>
        </div>
        <div class="manual-actions">
          <span class="manual-sync-status" data-manual-status>同步准备中</span>
          <button type="button" class="manual-author" data-manual-author>署名</button>
          <button type="button" class="manual-save" data-manual-save>保存</button>
          <button type="button" class="manual-clear" data-manual-clear="{esc(storage_key)}">清空</button>
        </div>
      </div>
      <textarea
        class="manual-conclusion-editor"
        aria-label="人工结论汇报"
        data-manual-key="{esc(storage_key)}"
        data-manual-section="{esc(section_id)}"
        placeholder="在这里补充本板块的汇报结论、业务判断、后续动作和责任人。"
      ></textarea>
    </div>
    """


def section_page(section_id: str, tag: str, title: str, intro: str, body: str) -> str:
    return f"""
    <div id="{section_id}" class="page">
      <div class="section-tag">{esc(tag)}</div>
      <h2>{esc(title)}</h2>
      <p class="section-intro">{esc(intro)}</p>
      {body}
      {manual_conclusion_module(section_id)}
    </div>
    """


def release_notes_body() -> str:
    releases = [
        {
            "date": "2026-06-03",
            "title": "彩胶月度报告 · 本地待发布版",
            "badge": "当前版",
            "items_title": "新增能力 / 关键调整：",
            "items": [
                "库存动销独立成章：补库存周转、ROIC、FBA 90+/180+/270+/365+ 库龄 KPI，支持全量 SKU CSV 下载。",
                "库存动销前端交互增强：新增季节性、品线、胶体、颜色支数筛选；SKU 明细改分页加载，避免长表一次性撑爆页面。",
                "清库协同字段：清库措施支持在线自动保存；人工冗余原因独立管理，支持多选、筛选和表格风格下拉选择。",
                "用户行为增强：复购间隔分布改为行内展开，可从总览下钻到各品线复购间隔结构。",
                "广告明细补品线字段：ASIN 广告表增加品线列；TACoS 继续固定为广告月表自身销售额口径。",
                "胶体细分与横切组合增强：横切组合支持 Tab 切换，补市场总额、BT 总额、BT 市占、BT 利润额、BT 利润率及环比信息。",
                "视觉与可读性修正：长表表头冻结、部分列宽/对齐优化、颜色支数新版分桶和升序展示。",
            ],
        },
        {
            "date": "2026-05-27",
            "title": "彩胶月度报告 · 线上稳定版基础能力",
            "badge": "",
            "items_title": "已接入能力：",
            "items": [
                "M1/M2 大盘、BT 定位、竞品品牌和 Top ASIN 分析。",
                "广告&搜索独立板块：接入站内广告月表和搜索词数据，TACoS 使用广告月表口径。",
                "用户行为模块：接入订单宽表，覆盖复购、RFM、cohort 和品线流动路径。",
                "VOC 与质量风险：接入客诉问题点出口和好评卖点出口，按 ASIN 关联彩胶产品属性。",
                "胶体细分、价格段、颜色族、HEMA、瓶身工艺、颜色支数等主分析框架已形成。",
                "细维度清单汇总：基于数据库实际枚举输出 6 维组合 Top10，并提供完整底表下载。",
            ],
        },
    ]
    cards = []
    for release in releases:
        badge = f'<span class="release-badge">{esc(release["badge"])}</span>' if release["badge"] else ""
        items = "".join(f"<li>{esc(item)}</li>" for item in release["items"])
        cards.append(
            f"""
            <div class="release-item">
              <div class="release-dot"></div>
              <div class="release-card">
                <div class="release-meta">{esc(release["date"])} · {esc(release["title"])} {badge}</div>
                <h3>{esc(release["items_title"])}</h3>
                <ol>{items}</ol>
              </div>
            </div>
            """
        )
    return f"""
    <div class="release-timeline">
      {''.join(cards)}
    </div>
    <div class="subpanel release-checklist">
      <div class="subpanel-title">发布前本地视觉抽检范围</div>
      <table>
        <thead><tr><th>检查对象</th><th>重点看什么</th><th>通过标准</th></tr></thead>
        <tbody>
          <tr><td>02b 库存动销</td><td>筛选器、分页、清库措施、人工冗余原因下拉</td><td>页面不卡顿，字段可读，交互不遮挡表格</td></tr>
          <tr><td>04 用户行为</td><td>复购间隔行内展开</td><td>点击 + 后能展开品线明细，表头和数值不错位</td></tr>
          <tr><td>04 胶体细分</td><td>横切组合 Tab、价格段、颜色支数</td><td>8 个胶体页顺序一致，表格横向滚动可用</td></tr>
          <tr><td>03 广告&搜索</td><td>ASIN 品线字段和 TACoS 口径说明</td><td>品线列展示正常，口径提示不混用利润表推广费</td></tr>
          <tr><td>06 VOC质量</td><td>好评/差评叙事顺序和表格布局</td><td>指标不重复、标题和数值不错列</td></tr>
        </tbody>
      </table>
    </div>
    """


def gel_overview_rows(rows: list[dict[str, Any]]) -> str:
    output = []
    for row in rows:
        if row["dimension_value"] == "未映射/待确认":
            continue
        top_brand = " / ".join(f'{b["brand"]} {pct(b["segment_share_pct"])}' for b in row.get("top_brands", [])[:2])
        output.append(
            f"""
            <tr>
              <td><strong>{esc(row["code"])}</strong></td>
              <td>{esc(row["dimension_value"])}</td>
              <td class="num">{money_short(row["total_sales"])}</td>
              <td class="num">{pct(row["market_share_pct"])}</td>
              <td class="num">{pct(row.get("sales_mom"), True)}</td>
              <td class="num">{pct(row["sales_yoy"], True)}</td>
              <td class="num">{money_short(row.get("bt_sales"))}</td>
              <td class="num">{num(row.get("bt_amount"))}</td>
              <td class="num">{pct(row["bt_share_pct"])}</td>
              <td class="num">{pp(row.get("bt_share_mom_pp"))}</td>
              <td class="num">{pct(row.get("bt_profit_rate_pct"))}</td>
              <td>{esc(top_brand)}</td>
              <td>{gel_signal(row)}</td>
            </tr>
            """
        )
    return "".join(output)


def gel_signal(row: dict[str, Any]) -> str:
    share = row.get("market_share_pct") or 0
    bt = row.get("bt_share_pct")
    yoy = row.get("sales_yoy")
    if row["code"] == "s04-0":
        return "全品线基准：用于判断 BT 总体防守/补位。"
    if bt is not None and bt >= 50:
        return "BT 优势板块，重点防守供给、价格与评价。"
    if bt is not None and bt <= 20 and share >= 5:
        return "BT 低配板块，优先拆竞品 ASIN 学习。"
    if yoy is not None and yoy >= 30:
        return "增长板块，关注新品/套组驱动。"
    return "结构性板块，结合价格与支数继续判断。"


def product_grid(title: str, products: list[dict[str, Any]], label: str) -> str:
    return f"""
    <div class="product-block">
      <div class="mini-head">{esc(title)}</div>
      <div class="prod-grid">{''.join(product_card(item, f'{label} #{idx}') for idx, item in enumerate(products[:3], 1)) or '<div class="empty-note">暂无产品</div>'}</div>
    </div>
    """


def aligned_table(rows: list[dict[str, Any]], limit: int = 3) -> str:
    selected = rows[:limit]
    if not selected:
        return '<div class="empty-note">暂无同维对标样本</div>'
    body = []
    for row in selected:
        bt = row["bt_product"]
        comp = row.get("competitors", [])[:2]
        body.append(
            f"""
            <tr>
              <td>{esc(bt.get("asin"))}<br><span class="muted">{money_short(bt.get("sales"))}</span></td>
              <td>{esc(bt.get("price_band") or "-")} / {esc(bt.get("color_count") or "-")}</td>
              <td>{esc(row.get("match_scope"))}</td>
              <td>{'<br>'.join(competitor_cell(item) for item in comp) or '-'}</td>
              <td>{'学习竞品表达' if comp and float(comp[0].get("sales") or 0) > float(bt.get("sales") or 0) else 'BT 相对领先，重点防守'}</td>
            </tr>
            """
        )
    return f"""
    <div class="mini-head">★ 同价格段 × 同颜色支数对标</div>
    <table><thead><tr><th>BT 本品</th><th>同维口径</th><th>匹配范围</th><th>竞品对照</th><th>判断</th></tr></thead><tbody>{''.join(body)}</tbody></table>
    """


def distribution_tags(row: dict[str, Any], visible_rows: list[dict[str, Any]]) -> list[str]:
    if row.get("conclusion_tags"):
        return [str(item) for item in row.get("conclusion_tags") or [] if item]
    sales_values = [float(item.get("total_sales") or 0) for item in visible_rows if float(item.get("total_sales") or 0) > 0]
    bt_share_values = [
        float(item.get("bt_share_pct"))
        for item in visible_rows
        if item.get("bt_share_pct") is not None and float(item.get("total_sales") or 0) > 0
    ]
    avg_sales = sum(sales_values) / len(sales_values) if sales_values else 0
    avg_bt_share = sum(bt_share_values) / len(bt_share_values) if bt_share_values else None
    sorted_sales = sorted(sales_values, reverse=True)
    top3_cutoff = sorted_sales[2] if len(sorted_sales) >= 3 else (sorted_sales[-1] if sorted_sales else None)
    total_sales = float(row.get("total_sales") or 0)
    bt_share = row.get("bt_share_pct")
    tags = []
    if total_sales > 0 and (total_sales >= avg_sales or (top3_cutoff is not None and total_sales >= top3_cutoff)):
        tags.append("大盘主战场")
    if bt_share is not None and avg_bt_share is not None:
        if float(bt_share) >= avg_bt_share:
            tags.append("BT优势段")
        elif total_sales >= avg_sales:
            tags.append("BT弱势段")
    return tags or ["观察段"]


def distribution_table(title: str, rows: list[dict[str, Any]], first_col: str, limit: int | None = 10) -> str:
    visible = [row for row in rows if float(row.get("total_sales") or 0) > 0]
    if limit is not None:
        visible = visible[:limit]
    body = "".join(
        f"""
        <tr>
          <td><strong>{esc(row["bucket"])}</strong></td>
          <td class="num">{money_short(row["total_sales"])}</td>
          <td class="num">{pct(row["share_pct"])}</td>
          <td class="num">{pct(row.get("sales_mom"), True)}</td>
          <td class="num">{pct(row["sales_yoy"], True)}</td>
          <td class="num">{money_short(row.get("bt_sales"))}</td>
          <td class="num">{num(row.get("bt_amount"))}</td>
          <td class="num">{pct(row["bt_share_pct"])}</td>
          <td class="num">{pct(row.get("bt_profit_rate_pct"))}</td>
          <td>{inline_asin_list(row.get("bt_top_asins") or ([row.get("bt_sku")] if row.get("bt_sku") else []), False, 5)}</td>
          <td>{inline_asin_list(row.get("market_top_asins") or ([row.get("competitor")] if row.get("competitor") else []), True, 5)}</td>
          <td>{' / '.join(esc(tag) for tag in distribution_tags(row, visible))}</td>
        </tr>
        """
        for row in visible
    )
    return f"""
    <div class="mini-head">{esc(title)}</div>
    <table>
      <thead><tr><th>{esc(first_col)}</th><th>销售额</th><th>占比</th><th>MoM</th><th>YoY</th><th>BT 销售额</th><th>BT 销量</th><th>BT 占比</th><th>BT 利润率</th><th>BT Top5 ASIN</th><th>市场 Top5 ASIN</th><th>结论标签</th></tr></thead>
      <tbody>{body or f'<tr><td colspan="12" class="empty-note">暂无数据</td></tr>'}</tbody>
    </table>
    """


COLOR_STRUCTURE_COLORS = [
    "#d279a2",
    "#3b9c7a",
    "#d8a877",
    "#7aa6d8",
    "#b593d6",
    "#87b891",
    "#cfd3dc",
    "#efb3c8",
    "#f1c66d",
    "#8db7b3",
    "#b66a6a",
]


def color_family_hex(label: str, idx: int) -> str:
    text = str(label or "").lower()
    if "混合" in text or "multi" in text:
        return "#8db7b3"
    if "pink" in text or "粉" in text:
        return "#d279a2"
    if "nude" in text or "裸" in text:
        return "#d8a877"
    if "white" in text or "白" in text:
        return "#d7dde6"
    if "blue" in text or "蓝" in text:
        return "#6fa3d8"
    if "red" in text or "红" in text:
        return "#c85c5c"
    if "green" in text or "绿" in text:
        return "#75a976"
    if "purple" in text or "紫" in text:
        return "#a481c9"
    if "black" in text or "黑" in text:
        return "#374151"
    if "yellow" in text or "黄" in text:
        return "#e7c45f"
    if "orange" in text or "橙" in text:
        return "#df9658"
    if "silver" in text or "银" in text or "grey" in text or "灰" in text:
        return "#aeb5c0"
    if "gold" in text or "金" in text:
        return "#d0a640"
    return COLOR_STRUCTURE_COLORS[idx % len(COLOR_STRUCTURE_COLORS)]


def fetch_color_structure_comparison(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    segment_code: str | None = None,
    top_n: int = 10,
) -> dict[str, Any]:
    segment_sql = "AND s04_segment_code = ?" if segment_code else ""
    params: list[Any] = [latest_month, source_filter]
    if segment_code:
        params.append(segment_code)
    rows = conn.execute(
        f"""
        SELECT
            s05_color_family_standard,
            SUM(sales) AS market_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN is_bt = 0 THEN sales ELSE 0 END) AS competitor_sales
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ?
          AND source_date = ?
          {VALID_ATTR_ROW_FILTER}
          {segment_sql}
          AND s05_color_family_standard IS NOT NULL
          AND s05_color_family_standard != ''
          AND s05_color_family_standard NOT LIKE '%未映射%'
          AND s05_color_family_standard NOT LIKE '%待确认%'
        GROUP BY s05_color_family_standard
        HAVING SUM(sales) > 0
        ORDER BY market_sales DESC
        """,
        params,
    ).fetchall()
    items = [
        {
            "label": row[0],
            "market_sales": float(row[1] or 0),
            "bt_sales": float(row[2] or 0),
            "competitor_sales": float(row[3] or 0),
        }
        for row in rows
    ]
    if len(items) > top_n:
        visible = items[:top_n]
        rest = items[top_n:]
        visible.append(
            {
                "label": "其他",
                "market_sales": sum(float(item["market_sales"]) for item in rest),
                "bt_sales": sum(float(item["bt_sales"]) for item in rest),
                "competitor_sales": sum(float(item["competitor_sales"]) for item in rest),
            }
        )
    else:
        visible = items

    totals = {
        "market_sales": sum(float(item["market_sales"]) for item in visible),
        "bt_sales": sum(float(item["bt_sales"]) for item in visible),
        "competitor_sales": sum(float(item["competitor_sales"]) for item in visible),
    }
    for idx, item in enumerate(visible):
        item["color"] = color_family_hex(str(item["label"]), idx)
        item["market_share_pct"] = ratio(item["market_sales"], totals["market_sales"], 100)
        item["bt_share_pct"] = ratio(item["bt_sales"], totals["bt_sales"], 100)
        item["competitor_share_pct"] = ratio(item["competitor_sales"], totals["competitor_sales"], 100)
        if item["bt_share_pct"] is not None and item["competitor_share_pct"] is not None:
            item["gap_pp"] = float(item["bt_share_pct"]) - float(item["competitor_share_pct"])
        else:
            item["gap_pp"] = None
    return {"items": visible, "totals": totals}


def color_structure_bar(items: list[dict[str, Any]], value_key: str, total: float) -> str:
    if total <= 0:
        return '<div class="structure-bar empty-note">暂无数据</div>'
    segments = []
    for item in items:
        value = float(item.get(value_key) or 0)
        if value <= 0:
            continue
        share = value * 100 / total
        label = str(item.get("label") or "-")
        inner = esc(label) if share >= 8 else ""
        segments.append(
            f"""
            <span class="structure-segment"
                  style="width:{share:.4f}%;background:{esc(item.get("color"))};"
                  title="{esc(label)}：{share:.2f}% / {money_short(value)}">{inner}</span>
            """
        )
    return f'<div class="structure-bar">{"".join(segments)}</div>'


def color_structure_comparison_block(data: dict[str, Any], title: str = "BT vs 竞品颜色结构对比") -> str:
    items = data.get("items") or []
    totals = data.get("totals") or {}
    if not items:
        return f"""
        <div class="mini-head">{esc(title)}</div>
        <div class="empty-note">暂无颜色结构数据</div>
        """
    diff_rows = sorted(
        [item for item in items if item.get("gap_pp") is not None],
        key=lambda item: abs(float(item.get("gap_pp") or 0)),
        reverse=True,
    )[:6]
    legend = "".join(
        f"""
        <span class="structure-legend-item">
          <i style="background:{esc(item["color"])}"></i>{esc(item["label"])}
          <em>BT {pct(item.get("bt_share_pct"))} / 竞品 {pct(item.get("competitor_share_pct"))}</em>
        </span>
        """
        for item in items
    )
    diff_body = "".join(
        f"""
        <tr>
          <td><span class="structure-dot" style="background:{esc(item["color"])}"></span><strong>{esc(item["label"])}</strong></td>
          <td class="num">{pct(item.get("market_share_pct"))}</td>
          <td class="num">{pct(item.get("bt_share_pct"))}</td>
          <td class="num">{pct(item.get("competitor_share_pct"))}</td>
          <td class="num {change_class(item.get("gap_pp"))}">{pct(item.get("gap_pp"), True)}</td>
          <td>{'BT 高配' if float(item.get("gap_pp") or 0) > 0 else '竞品高配'}</td>
        </tr>
        """
        for item in diff_rows
    )
    return f"""
    <div class="mini-head">{esc(title)}</div>
    <div class="structure-compare-card">
      <div class="structure-bars">
        <div class="structure-row"><strong>大盘</strong>{color_structure_bar(items, "market_sales", float(totals.get("market_sales") or 0))}<span>{money_short(totals.get("market_sales"))}</span></div>
        <div class="structure-row"><strong>BT</strong>{color_structure_bar(items, "bt_sales", float(totals.get("bt_sales") or 0))}<span>{money_short(totals.get("bt_sales"))}</span></div>
        <div class="structure-row"><strong>竞品</strong>{color_structure_bar(items, "competitor_sales", float(totals.get("competitor_sales") or 0))}<span>{money_short(totals.get("competitor_sales"))}</span></div>
      </div>
      <div class="structure-legend">{legend}</div>
      <div class="table-wrap compact">
        <table class="compact-table">
          <thead><tr><th>颜色族</th><th>大盘占比</th><th>BT结构</th><th>竞品结构</th><th>BT-竞品</th><th>判断</th></tr></thead>
          <tbody>{diff_body}</tbody>
        </table>
      </div>
    </div>
    """


def attribute_rows(rows: list[dict[str, Any]], dimension: str) -> str:
    selected = [row for row in rows if row["dimension"] == dimension]
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["value"])}</strong></td>
          <td class="num">{money_short(row["total_sales"])}</td>
          <td class="num">{pct(row["market_share_pct"])}</td>
          <td class="num">{pct(row["sales_yoy"], True)}</td>
          <td class="num">{pct(row["bt_share_pct"])}</td>
          <td>{mini_sku(row.get("bt_sku"))}</td>
          <td>{competitor_cell(row.get("competitor"))}</td>
        </tr>
        """
        for row in selected
    ) or '<tr><td colspan="7" class="empty-note">暂无数据</td></tr>'


def combo_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{' · '.join(esc(v) for v in row["values"].values())}</td>
          <td class="num">{money_short(row["total_sales"])}</td>
          <td class="num">{pct(row["bt_share_pct"])}</td>
          <td><span class="status {status_class(row["status"])}">{esc(row["status"])}</span></td>
          <td>{mini_sku(row.get("bt_sku"))}</td>
          <td>{competitor_cell(row.get("competitor"))}</td>
          <td>{'补位学习竞品' if row["status"] == '劣势补位' else '优势防守，沉淀打法' if row["status"] == '优势防守' else '观察'}</td>
        </tr>
        """
        for row in rows
    )


def status_class(status: str) -> str:
    return "bad" if status == "劣势补位" else "done" if status == "优势防守" else "todo"


def read_csv_dicts(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    if not path.exists():
        return [], []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader), list(reader.fieldnames or [])


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"true", "1", "yes", "y", "是"}


def parse_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def is_report_month(value: Any, latest_month: str) -> bool:
    return str(value or "").strip().startswith(f"{latest_month}-")


def truncate_text(value: Any, length: int = 120) -> str:
    text = str(value or "").strip().replace("\n", " ")
    return text if len(text) <= length else text[: length - 1] + "…"


def fetch_color_gel_product_attrs(conn: sqlite3.Connection, latest_month: str) -> dict[str, dict[str, Any]]:
    if not table_exists(conn, COLOR_GEL_STD_TABLE):
        return {}
    fields = [
        "asin",
        "title",
        "image_url",
        "product_url",
        "s04_segment_code",
        "s04_segment_name",
        "s05_price_band_standard",
        "s05_color_family_standard",
        "s05_compliance_standard",
        "s05_bottle_craft_standard",
        "s05_color_count_standard",
    ]
    cur = conn.execute(
        f"""
        SELECT {", ".join(fields)}
        FROM {COLOR_GEL_STD_TABLE}
        WHERE s_date = ? AND source_date = '彩胶'
        """,
        (latest_month,),
    )
    cols = [col[0] for col in cur.description]
    return {
        row_dict["asin"]: row_dict
        for row_dict in (dict(zip(cols, row)) for row in cur.fetchall())
        if row_dict.get("asin")
    }


def enrich_review_rows(
    rows: list[dict[str, str]],
    product_attrs: dict[str, dict[str, Any]],
    latest_month: str,
    review_level: bool,
) -> list[dict[str, Any]]:
    output = []
    for row in rows:
        if row.get("一级品线") != "彩胶" or not is_report_month(row.get("review_date"), latest_month):
            continue
        asin = (row.get("asin") or "").strip()
        attr = product_attrs.get(asin, {})
        enriched: dict[str, Any] = dict(row)
        enriched["asin"] = asin
        enriched["rating_num"] = parse_float(row.get("rating"))
        enriched["is_quality"] = parse_bool(row.get("是否质量问题"))
        if review_level:
            enriched["is_bad"] = parse_bool(row.get("是否差评"))
            enriched["is_good"] = parse_bool(row.get("是否好评"))
        enriched["segment"] = attr.get("s04_segment_name") or "未匹配产品属性"
        enriched["segment_code"] = attr.get("s04_segment_code") or ""
        for field in [
            "s05_price_band_standard",
            "s05_color_family_standard",
            "s05_compliance_standard",
            "s05_bottle_craft_standard",
            "s05_color_count_standard",
        ]:
            enriched[field] = attr.get(field) or "未匹配产品属性"
        enriched["product_title"] = attr.get("title") or ""
        enriched["image_url"] = attr.get("image_url") or ""
        enriched["product_url"] = attr.get("product_url") or product_link(asin)
        output.append(enriched)
    return output


def count_by_key(rows: list[dict[str, Any]], key: str, limit: int = 10) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for row in rows:
        value = str(row.get(key) or "").strip()
        if not value:
            continue
        counts[value] = counts.get(value, 0) + 1
    return [
        {"name": name, "count": count}
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    ]


def problem_tag_summary(problem_rows: list[dict[str, Any]], limit: int = 12) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for row in problem_rows:
        first_tag = str(row.get("一级标签") or "未填").strip() or "未填"
        second_tag = str(row.get("二级标签") or "未填").strip() or "未填"
        key = (first_tag, second_tag)
        item = groups.setdefault(
            key,
            {"first_tag": first_tag, "second_tag": second_tag, "point_count": 0, "review_ids": set(), "root_causes": {}},
        )
        item["point_count"] += 1
        if row.get("review_id"):
            item["review_ids"].add(row["review_id"])
        root = str(row.get("主根因") or "").strip()
        if root:
            item["root_causes"][root] = item["root_causes"].get(root, 0) + 1
    output = []
    for item in groups.values():
        roots = sorted(item["root_causes"].items(), key=lambda kv: (-kv[1], kv[0]))
        output.append(
            {
                "first_tag": item["first_tag"],
                "second_tag": item["second_tag"],
                "point_count": item["point_count"],
                "review_count": len(item["review_ids"]),
                "top_root": roots[0][0] if roots else "-",
            }
        )
    return sorted(output, key=lambda row: (-row["point_count"], row["first_tag"], row["second_tag"]))[:limit]


def positive_selling_point_summary(
    point_rows: list[dict[str, Any]],
    limit: int = 12,
    concrete_only: bool = True,
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for row in point_rows:
        tag_type = str(row.get("标签类型") or "").strip()
        if concrete_only and tag_type == "低信息兜底":
            continue
        first_tag = str(row.get("一级卖点") or "未填").strip() or "未填"
        second_tag = str(row.get("二级卖点") or "未填").strip() or "未填"
        key = (first_tag, second_tag)
        item = groups.setdefault(
            key,
            {
                "first_tag": first_tag,
                "second_tag": second_tag,
                "point_count": 0,
                "review_ids": set(),
                "keywords": {},
                "tag_types": {},
            },
        )
        item["point_count"] += 1
        if row.get("review_id"):
            item["review_ids"].add(row["review_id"])
        keyword = str(row.get("命中关键词") or "").strip()
        if keyword:
            item["keywords"][keyword] = item["keywords"].get(keyword, 0) + 1
        if tag_type:
            item["tag_types"][tag_type] = item["tag_types"].get(tag_type, 0) + 1
    output = []
    for item in groups.values():
        keywords = sorted(item["keywords"].items(), key=lambda kv: (-kv[1], kv[0]))
        tag_types = sorted(item["tag_types"].items(), key=lambda kv: (-kv[1], kv[0]))
        output.append(
            {
                "first_tag": item["first_tag"],
                "second_tag": item["second_tag"],
                "point_count": item["point_count"],
                "review_count": len(item["review_ids"]),
                "top_keyword": keywords[0][0] if keywords else "-",
                "tag_type": tag_types[0][0] if tag_types else "-",
            }
        )
    return sorted(output, key=lambda row: (-row["point_count"], row["first_tag"], row["second_tag"]))[:limit]


def segment_voc_summary(
    review_rows: list[dict[str, Any]],
    problem_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in review_rows:
        segment = row.get("segment") or "未匹配产品属性"
        item = groups.setdefault(
            segment,
            {
                "segment": segment,
                "review_count": 0,
                "bad_count": 0,
                "good_count": 0,
                "quality_review_count": 0,
                "rating_sum": 0.0,
                "rating_count": 0,
                "problem_count": 0,
                "tags": {},
            },
        )
        item["review_count"] += 1
        item["bad_count"] += 1 if row.get("is_bad") else 0
        item["good_count"] += 1 if row.get("is_good") else 0
        item["quality_review_count"] += 1 if row.get("is_quality") else 0
        if row.get("rating_num") is not None:
            item["rating_sum"] += float(row["rating_num"])
            item["rating_count"] += 1
    for row in problem_rows:
        segment = row.get("segment") or "未匹配产品属性"
        item = groups.setdefault(
            segment,
            {
                "segment": segment,
                "review_count": 0,
                "bad_count": 0,
                "good_count": 0,
                "quality_review_count": 0,
                "rating_sum": 0.0,
                "rating_count": 0,
                "problem_count": 0,
                "tags": {},
            },
        )
        item["problem_count"] += 1
        tag = str(row.get("一级标签") or "").strip()
        if tag:
            item["tags"][tag] = item["tags"].get(tag, 0) + 1
    output = []
    for item in groups.values():
        review_count = item["review_count"]
        top_tags = sorted(item["tags"].items(), key=lambda kv: (-kv[1], kv[0]))
        output.append(
            {
                "segment": item["segment"],
                "review_count": review_count,
                "bad_rate_pct": ratio(item["bad_count"], review_count, 100),
                "good_rate_pct": ratio(item["good_count"], review_count, 100),
                "quality_rate_pct": ratio(item["quality_review_count"], review_count, 100),
                "avg_rating": ratio(item["rating_sum"], item["rating_count"], 1),
                "problem_count": item["problem_count"],
                "top_tags": " / ".join(tag for tag, _ in top_tags[:3]) or "-",
            }
        )
    return sorted(output, key=lambda row: (-row["problem_count"], -row["review_count"], row["segment"]))


def asin_voc_risk_rows(
    review_rows: list[dict[str, Any]],
    problem_rows: list[dict[str, Any]],
    limit: int = 10,
) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in review_rows:
        asin = row.get("asin") or ""
        if not asin:
            continue
        item = groups.setdefault(
            asin,
            {
                "asin": asin,
                "segment": row.get("segment") or "-",
                "title": row.get("product_title") or "",
                "product_url": row.get("product_url") or product_link(asin),
                "review_count": 0,
                "bad_count": 0,
                "quality_count": 0,
                "rating_sum": 0.0,
                "rating_count": 0,
                "problem_count": 0,
                "tags": {},
            },
        )
        item["review_count"] += 1
        item["bad_count"] += 1 if row.get("is_bad") else 0
        item["quality_count"] += 1 if row.get("is_quality") else 0
        if row.get("rating_num") is not None:
            item["rating_sum"] += float(row["rating_num"])
            item["rating_count"] += 1
    for row in problem_rows:
        asin = row.get("asin") or ""
        if not asin:
            continue
        item = groups.setdefault(
            asin,
            {
                "asin": asin,
                "segment": row.get("segment") or "-",
                "title": row.get("product_title") or "",
                "product_url": row.get("product_url") or product_link(asin),
                "review_count": 0,
                "bad_count": 0,
                "quality_count": 0,
                "rating_sum": 0.0,
                "rating_count": 0,
                "problem_count": 0,
                "tags": {},
            },
        )
        item["problem_count"] += 1
        tag = str(row.get("一级标签") or "").strip()
        if tag:
            item["tags"][tag] = item["tags"].get(tag, 0) + 1
    output = []
    for item in groups.values():
        top_tags = sorted(item["tags"].items(), key=lambda kv: (-kv[1], kv[0]))
        output.append(
            {
                **item,
                "avg_rating": ratio(item["rating_sum"], item["rating_count"], 1),
                "top_tag": top_tags[0][0] if top_tags else "-",
            }
        )
    return sorted(
        output,
        key=lambda row: (-row["bad_count"], -row["quality_count"], -row["problem_count"], -row["review_count"], row["asin"]),
    )[:limit]


def positive_asin_rows(
    review_rows: list[dict[str, Any]],
    point_rows: list[dict[str, Any]],
    limit: int = 10,
) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in review_rows:
        asin = row.get("asin") or ""
        if not asin:
            continue
        item = groups.setdefault(
            asin,
            {
                "asin": asin,
                "segment": row.get("segment") or "-",
                "title": row.get("product_title") or "",
                "product_url": row.get("product_url") or product_link(asin),
                "review_count": 0,
                "rating_sum": 0.0,
                "rating_count": 0,
                "point_count": 0,
                "selling_points": {},
            },
        )
        item["review_count"] += 1
        if row.get("rating_num") is not None:
            item["rating_sum"] += float(row["rating_num"])
            item["rating_count"] += 1
    for row in point_rows:
        asin = row.get("asin") or ""
        if not asin:
            continue
        item = groups.setdefault(
            asin,
            {
                "asin": asin,
                "segment": row.get("segment") or "-",
                "title": row.get("product_title") or "",
                "product_url": row.get("product_url") or product_link(asin),
                "review_count": 0,
                "rating_sum": 0.0,
                "rating_count": 0,
                "point_count": 0,
                "selling_points": {},
            },
        )
        item["point_count"] += 1
        second_tag = str(row.get("二级卖点") or "").strip()
        if second_tag and str(row.get("标签类型") or "").strip() != "低信息兜底":
            item["selling_points"][second_tag] = item["selling_points"].get(second_tag, 0) + 1
    output = []
    for item in groups.values():
        top_points = sorted(item["selling_points"].items(), key=lambda kv: (-kv[1], kv[0]))
        output.append(
            {
                **item,
                "avg_rating": ratio(item["rating_sum"], item["rating_count"], 1),
                "top_selling_point": " / ".join(name for name, _ in top_points[:3]) or "-",
            }
        )
    return sorted(
        output,
        key=lambda row: (-row["point_count"], -row["review_count"], row["asin"]),
    )[:limit]


def load_positive_export(
    product_attrs: dict[str, dict[str, Any]],
    latest_month: str,
) -> dict[str, Any]:
    errors = []
    if not POSITIVE_MANIFEST_PATH.exists():
        return {"available": False, "errors": [f"未找到好评 manifest：{POSITIVE_MANIFEST_PATH}"]}
    try:
        manifest = json.loads(POSITIVE_MANIFEST_PATH.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        return {"available": False, "errors": [f"好评 manifest JSON 解析失败：{exc}"]}
    if manifest.get("schema_version") != POSITIVE_SCHEMA_VERSION:
        errors.append(f"positive schema_version 不匹配：{manifest.get('schema_version')} != {POSITIVE_SCHEMA_VERSION}")

    review_raw, review_fields = read_csv_dicts(POSITIVE_REVIEW_LEVEL_PATH)
    point_raw, point_fields = read_csv_dicts(POSITIVE_SELLING_POINT_PATH)
    review_required = {"review_id", "review_date", "rating", "review_text", "asin", "一级品线", "是否好评"}
    point_required = {"review_id", "review_date", "rating", "review_text", "asin", "一级品线", "一级卖点", "二级卖点", "卖点点id", "标签类型"}
    missing_review = sorted(review_required - set(review_fields))
    missing_point = sorted(point_required - set(point_fields))
    if missing_review:
        errors.append(f"positive_review_level 缺字段：{', '.join(missing_review)}")
    if missing_point:
        errors.append(f"positive_selling_point 缺字段：{', '.join(missing_point)}")
    quality_checks = manifest.get("quality_checks") or {}
    if quality_checks.get("review_missing_asin_rate", 1) != 0:
        errors.append("positive_review_level asin 缺失率不为 0")
    if quality_checks.get("point_missing_asin_rate", 1) != 0:
        errors.append("positive_selling_point asin 缺失率不为 0")
    if not quality_checks.get("positive_review_id_unique", False):
        errors.append("positive review_id 唯一性校验未通过")
    if not quality_checks.get("selling_point_id_unique", False):
        errors.append("卖点点id 唯一性校验未通过")

    review_rows = enrich_review_rows(review_raw, product_attrs, latest_month, review_level=True)
    point_rows = enrich_review_rows(point_raw, product_attrs, latest_month, review_level=False)
    low_info_point_rows = [row for row in point_rows if str(row.get("标签类型") or "").strip() == "低信息兜底"]
    concrete_point_rows = [row for row in point_rows if str(row.get("标签类型") or "").strip() != "低信息兜底"]
    review_asins = {row["asin"] for row in review_rows if row.get("asin")}
    matched_review_asins = {asin for asin in review_asins if asin in product_attrs}
    review_ids = {str(row.get("review_id") or "").strip() for row in review_rows if row.get("review_id")}
    point_review_ids = {str(row.get("review_id") or "").strip() for row in point_rows if row.get("review_id")}
    concrete_review_ids = {str(row.get("review_id") or "").strip() for row in concrete_point_rows if row.get("review_id")}

    return {
        "available": not errors and len(review_rows) > 0,
        "errors": errors,
        "manifest": manifest,
        "review_rows": review_rows,
        "point_rows": point_rows,
        "concrete_point_rows": concrete_point_rows,
        "summary": {
            "positive_review_count": len(review_rows),
            "positive_selling_point_count": len(point_rows),
            "concrete_selling_point_count": len(concrete_point_rows),
            "low_info_point_count": len(low_info_point_rows),
            "unique_review_with_concrete_selling_point": len(concrete_review_ids),
            "unique_review_unrecognized": max(len(review_ids) - len(point_review_ids), 0),
            "asin_count": len(review_asins),
            "product_attr_match_rate_pct": ratio(len(matched_review_asins), len(review_asins), 100),
        },
        "selling_points": positive_selling_point_summary(point_rows, 12, concrete_only=True),
        "low_info_tags": positive_selling_point_summary(point_rows, 8, concrete_only=False),
        "asin_highlights": positive_asin_rows(review_rows, concrete_point_rows, 10),
    }


def load_voc_export(conn: sqlite3.Connection, latest_month: str) -> dict[str, Any]:
    errors = []
    if not REVIEW_MANIFEST_PATH.exists():
        return {"available": False, "errors": [f"未找到 manifest：{REVIEW_MANIFEST_PATH}"]}
    try:
        manifest = json.loads(REVIEW_MANIFEST_PATH.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        return {"available": False, "errors": [f"manifest JSON 解析失败：{exc}"]}
    if manifest.get("schema_version") != REVIEW_SCHEMA_VERSION:
        errors.append(f"schema_version 不匹配：{manifest.get('schema_version')} != {REVIEW_SCHEMA_VERSION}")

    review_raw, review_fields = read_csv_dicts(REVIEW_LEVEL_PATH)
    problem_raw, problem_fields = read_csv_dicts(PROBLEM_POINT_PATH)
    review_required = {"review_id", "review_date", "rating", "review_text", "asin", "一级品线", "是否差评", "是否好评", "是否质量问题"}
    problem_required = {"review_id", "review_date", "rating", "review_text", "asin", "一级品线", "一级标签", "二级标签", "主根因", "问题点id", "是否质量问题"}
    missing_review = sorted(review_required - set(review_fields))
    missing_problem = sorted(problem_required - set(problem_fields))
    if missing_review:
        errors.append(f"review_level 缺字段：{', '.join(missing_review)}")
    if missing_problem:
        errors.append(f"problem_point 缺字段：{', '.join(missing_problem)}")
    quality_checks = manifest.get("quality_checks") or {}
    if quality_checks.get("review_missing_asin_rate", 1) != 0:
        errors.append("review_level asin 缺失率不为 0")
    if quality_checks.get("problem_missing_asin_rate", 1) != 0:
        errors.append("problem_point asin 缺失率不为 0")
    if not quality_checks.get("review_id_unique", False):
        errors.append("review_id 唯一性校验未通过")
    if not quality_checks.get("problem_point_id_unique", False):
        errors.append("问题点id 唯一性校验未通过")

    product_attrs = fetch_color_gel_product_attrs(conn, latest_month)
    review_rows = enrich_review_rows(review_raw, product_attrs, latest_month, review_level=True)
    problem_rows = enrich_review_rows(problem_raw, product_attrs, latest_month, review_level=False)
    positive = load_positive_export(product_attrs, latest_month)
    review_count = len(review_rows)
    rating_values = [row["rating_num"] for row in review_rows if row.get("rating_num") is not None]
    bad_count = sum(1 for row in review_rows if row.get("is_bad"))
    good_count = sum(1 for row in review_rows if row.get("is_good"))
    quality_review_count = sum(1 for row in review_rows if row.get("is_quality"))
    quality_problem_count = sum(1 for row in problem_rows if row.get("is_quality"))
    review_asins = {row["asin"] for row in review_rows if row.get("asin")}
    matched_review_asins = {asin for asin in review_asins if asin in product_attrs}

    return {
        "available": not errors and review_count > 0,
        "errors": errors,
        "manifest": manifest,
        "positive": positive,
        "review_rows": review_rows,
        "problem_rows": problem_rows,
        "summary": {
            "review_count": review_count,
            "problem_point_count": len(problem_rows),
            "bad_count": bad_count,
            "good_count": good_count,
            "quality_review_count": quality_review_count,
            "quality_problem_count": quality_problem_count,
            "bad_rate_pct": ratio(bad_count, review_count, 100),
            "good_rate_pct": ratio(good_count, review_count, 100),
            "quality_review_rate_pct": ratio(quality_review_count, review_count, 100),
            "quality_problem_rate_pct": ratio(quality_problem_count, len(problem_rows), 100),
            "avg_rating": ratio(sum(float(v) for v in rating_values), len(rating_values), 1),
            "asin_count": len(review_asins),
            "product_attr_match_rate_pct": ratio(len(matched_review_asins), len(review_asins), 100),
        },
        "segments": segment_voc_summary(review_rows, problem_rows),
        "problem_tags": problem_tag_summary(problem_rows, 12),
        "root_causes": count_by_key(problem_rows, "主根因", 10),
        "asin_risks": asin_voc_risk_rows(review_rows, problem_rows, 10),
        "bad_review_samples": sorted(
            [row for row in review_rows if row.get("is_bad") or row.get("is_quality")],
            key=lambda row: (str(row.get("review_date") or ""), str(row.get("review_id") or "")),
            reverse=True,
        )[:8],
    }


def voc_segment_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["segment"])}</strong></td>
          <td class="num">{num(row["review_count"])}</td>
          <td class="num">{pct(row["bad_rate_pct"])}</td>
          <td class="num">{pct(row["quality_rate_pct"])}</td>
          <td class="num">{num(row["problem_count"])}</td>
          <td class="num">{num(row["avg_rating"], 2) if row["avg_rating"] is not None else "-"}</td>
          <td>{esc(row["top_tags"])}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="7" class="empty-note">暂无 VOC 数据</td></tr>'


def voc_problem_tag_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{esc(row["first_tag"])}</td>
          <td>{esc(row["second_tag"])}</td>
          <td class="num">{num(row["point_count"])}</td>
          <td class="num">{num(row["review_count"])}</td>
          <td>{esc(row["top_root"])}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="5" class="empty-note">暂无问题点标签</td></tr>'


def voc_root_cause_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{esc(row["name"])}</td>
          <td class="num">{num(row["count"])}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="2" class="empty-note">暂无主根因</td></tr>'


def voc_asin_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><a class="lnk" href="{esc(row["product_url"])}" target="_blank" rel="noreferrer">{esc(row["asin"])}</a></td>
          <td>{esc(row["segment"])}</td>
          <td class="num">{num(row["review_count"])}</td>
          <td class="num">{num(row["bad_count"])}</td>
          <td class="num">{num(row["quality_count"])}</td>
          <td class="num">{num(row["problem_count"])}</td>
          <td class="num">{num(row["avg_rating"], 2) if row["avg_rating"] is not None else "-"}</td>
          <td>{esc(row["top_tag"])}</td>
          <td class="voc-text">{esc(truncate_text(row["title"], 72))}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="9" class="empty-note">暂无 ASIN 风险数据</td></tr>'


def voc_review_sample_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{esc(row.get("review_date"))}</td>
          <td class="num">{num(row.get("rating_num"), 1) if row.get("rating_num") is not None else "-"}</td>
          <td><a class="lnk" href="{esc(row.get("product_url"))}" target="_blank" rel="noreferrer">{esc(row.get("asin"))}</a></td>
          <td>{esc(row.get("segment"))}</td>
          <td class="voc-text">{esc(truncate_text(row.get("review_text"), 140))}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="5" class="empty-note">暂无差评/质量评论样本</td></tr>'


def voc_scope_summary(
    review_rows: list[dict[str, Any]],
    problem_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    review_count = len(review_rows)
    rating_values = [row["rating_num"] for row in review_rows if row.get("rating_num") is not None]
    bad_count = sum(1 for row in review_rows if row.get("is_bad"))
    good_count = sum(1 for row in review_rows if row.get("is_good"))
    quality_review_count = sum(1 for row in review_rows if row.get("is_quality"))
    quality_problem_count = sum(1 for row in problem_rows if row.get("is_quality"))
    return {
        "review_count": review_count,
        "problem_point_count": len(problem_rows),
        "bad_count": bad_count,
        "good_count": good_count,
        "quality_review_count": quality_review_count,
        "quality_problem_count": quality_problem_count,
        "bad_rate_pct": ratio(bad_count, review_count, 100),
        "good_rate_pct": ratio(good_count, review_count, 100),
        "quality_review_rate_pct": ratio(quality_review_count, review_count, 100),
        "quality_problem_rate_pct": ratio(quality_problem_count, len(problem_rows), 100),
        "avg_rating": ratio(sum(float(v) for v in rating_values), len(rating_values), 1),
        "asin_count": len({row["asin"] for row in review_rows if row.get("asin")}),
    }


def voc_top_tag_inline(problem_rows: list[dict[str, Any]], limit: int = 3) -> str:
    tags = count_by_key(problem_rows, "一级标签", limit)
    return " / ".join(f'{row["name"]}({row["count"]})' for row in tags) or "-"


def positive_top_point_inline(point_rows: list[dict[str, Any]], limit: int = 3) -> str:
    rows = positive_selling_point_summary(point_rows, limit, concrete_only=True)
    return " / ".join(f'{row["second_tag"]}({row["point_count"]})' for row in rows) or "-"


def positive_scope_summary(
    review_rows: list[dict[str, Any]],
    point_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    concrete_rows = [row for row in point_rows if str(row.get("标签类型") or "").strip() != "低信息兜底"]
    return {
        "positive_review_count": len(review_rows),
        "positive_selling_point_count": len(point_rows),
        "concrete_selling_point_count": len(concrete_rows),
        "asin_count": len({row["asin"] for row in review_rows if row.get("asin")}),
        "top_points": positive_top_point_inline(concrete_rows),
    }


def positive_selling_point_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{esc(row["first_tag"])}</td>
          <td>{esc(row["second_tag"])}</td>
          <td class="num">{num(row["point_count"])}</td>
          <td class="num">{num(row["review_count"])}</td>
          <td>{esc(row["top_keyword"])}</td>
          <td>{esc(row["tag_type"])}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="6" class="empty-note">暂无好评卖点</td></tr>'


def positive_asin_table_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><a class="lnk" href="{esc(row["product_url"])}" target="_blank" rel="noreferrer">{esc(row["asin"])}</a></td>
          <td>{esc(row["segment"])}</td>
          <td class="num">{num(row["review_count"])}</td>
          <td class="num">{num(row["point_count"])}</td>
          <td class="num">{num(row["avg_rating"], 2) if row["avg_rating"] is not None else "-"}</td>
          <td>{esc(row["top_selling_point"])}</td>
          <td>{esc(truncate_text(row["title"], 58))}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="7" class="empty-note">暂无好评 ASIN</td></tr>'


def positive_segment_rows(voc: dict[str, Any]) -> str:
    positive = voc.get("positive") or {}
    if not positive.get("available"):
        return '<tr><td colspan="6" class="empty-note">暂无好评卖点数据</td></tr>'
    segments = sorted(
        {
            *(row.get("segment") or "未匹配产品属性" for row in positive.get("review_rows", [])),
            *(row.get("segment") or "未匹配产品属性" for row in positive.get("point_rows", [])),
        },
        key=lambda value: (SEGMENT_ORDER.index(value) if value in SEGMENT_ORDER else 99, value),
    )
    rows = []
    for segment in segments:
        review_rows = [row for row in positive.get("review_rows", []) if (row.get("segment") or "未匹配产品属性") == segment]
        point_rows = [row for row in positive.get("point_rows", []) if (row.get("segment") or "未匹配产品属性") == segment]
        summary = positive_scope_summary(review_rows, point_rows)
        rows.append(
            f"""
            <tr>
              <td><strong>{esc(segment)}</strong></td>
              <td class="num">{num(summary["positive_review_count"])}</td>
              <td class="num">{num(summary["positive_selling_point_count"])}</td>
              <td class="num">{num(summary["concrete_selling_point_count"])}</td>
              <td class="num">{num(summary["asin_count"])}</td>
              <td>{esc(summary["top_points"])}</td>
            </tr>
            """
        )
    return "".join(rows) or '<tr><td colspan="6" class="empty-note">暂无好评卖点数据</td></tr>'


def voc_segment_combined_rows(voc: dict[str, Any]) -> str:
    if not voc.get("available"):
        return '<tr><td colspan="8" class="empty-note">暂无 VOC 数据</td></tr>'
    positive = voc.get("positive") or {}
    segments = sorted(
        {
            *(row.get("segment") or "未匹配产品属性" for row in voc.get("review_rows", [])),
            *(row.get("segment") or "未匹配产品属性" for row in voc.get("problem_rows", [])),
            *(row.get("segment") or "未匹配产品属性" for row in positive.get("review_rows", [])),
            *(row.get("segment") or "未匹配产品属性" for row in positive.get("point_rows", [])),
        },
        key=lambda value: (SEGMENT_ORDER.index(value) if value in SEGMENT_ORDER else 99, value),
    )
    rows = []
    for segment in segments:
        review_rows = [row for row in voc.get("review_rows", []) if (row.get("segment") or "未匹配产品属性") == segment]
        problem_rows = [row for row in voc.get("problem_rows", []) if (row.get("segment") or "未匹配产品属性") == segment]
        positive_review_rows = [
            row for row in positive.get("review_rows", [])
            if positive.get("available") and (row.get("segment") or "未匹配产品属性") == segment
        ]
        positive_point_rows = [
            row for row in positive.get("point_rows", [])
            if positive.get("available") and (row.get("segment") or "未匹配产品属性") == segment
        ]
        risk = voc_scope_summary(review_rows, problem_rows)
        positive_summary = positive_scope_summary(positive_review_rows, positive_point_rows)
        rows.append(
            f"""
            <tr>
              <td><strong>{esc(segment)}</strong></td>
              <td class="num">{num(positive_summary["positive_review_count"])}</td>
              <td class="num">{num(positive_summary["concrete_selling_point_count"])}</td>
              <td>{esc(positive_summary["top_points"])}</td>
              <td class="num">{num(risk["review_count"])}</td>
              <td class="num">{pct(risk["bad_rate_pct"])}</td>
              <td class="num">{num(risk["problem_point_count"])}</td>
              <td>{esc(voc_top_tag_inline(problem_rows))}</td>
            </tr>
            """
        )
    return "".join(rows) or '<tr><td colspan="8" class="empty-note">暂无 VOC 数据</td></tr>'


def voc_scope_block(
    voc: dict[str, Any],
    title: str,
    review_filter: Any,
    problem_filter: Any,
) -> str:
    if not voc.get("available"):
        return ""
    review_rows = [row for row in voc["review_rows"] if review_filter(row)]
    problem_rows = [row for row in voc["problem_rows"] if problem_filter(row)]
    positive = voc.get("positive") or {}
    positive_review_rows = [
        row for row in positive.get("review_rows", [])
        if positive.get("available") and review_filter(row)
    ]
    positive_point_rows = [
        row for row in positive.get("point_rows", [])
        if positive.get("available") and problem_filter(row)
    ]
    summary = voc_scope_summary(review_rows, problem_rows)
    positive_summary = positive_scope_summary(positive_review_rows, positive_point_rows)
    asin_rows = asin_voc_risk_rows(review_rows, problem_rows, 5)
    tag_rows = problem_tag_summary(problem_rows, 5)
    selling_point_rows = positive_selling_point_summary(positive_point_rows, 5, concrete_only=True)
    return f"""
    <h3>{esc(title)}</h3>
    <div class="kpi-grid compact">
      {kpi("好评评论", num(positive_summary["positive_review_count"]), f"ASIN {num(positive_summary['asin_count'])}")}
      {kpi("正向卖点", num(positive_summary["concrete_selling_point_count"]), f"主要卖点 {positive_summary['top_points']}")}
      {kpi("评论量", num(summary["review_count"]), f"ASIN {num(summary['asin_count'])}")}
      {kpi("差评率", pct(summary["bad_rate_pct"]), f"差评 {num(summary['bad_count'])}")}
      {kpi("质量问题评论率", pct(summary["quality_review_rate_pct"]), f"质量评论 {num(summary['quality_review_count'])}")}
      {kpi("问题点数", num(summary["problem_point_count"]), f"主要标签 {voc_top_tag_inline(problem_rows)}")}
    </div>
    <details class="price-compare-block">
      <summary><strong>VOC 明细</strong><span>该范围内问题标签、正向卖点与风险 ASIN</span></summary>
      <div class="two-col keyword-scope-grid">
        <div class="sub-card">
          <h4>正向卖点 Top 5</h4>
          <table>
            <thead><tr><th>一级卖点</th><th>二级卖点</th><th>卖点点数</th><th>评论数</th><th>关键词</th><th>类型</th></tr></thead>
            <tbody>{positive_selling_point_rows(selling_point_rows)}</tbody>
          </table>
        </div>
        <div class="sub-card">
          <h4>问题点标签 Top 5</h4>
          <table>
            <thead><tr><th>一级标签</th><th>二级标签</th><th>问题点数</th><th>评论数</th><th>主根因</th></tr></thead>
            <tbody>{voc_problem_tag_rows(tag_rows)}</tbody>
          </table>
        </div>
        <div class="sub-card">
          <h4>风险 ASIN Top 5</h4>
          <table>
            <thead><tr><th>ASIN</th><th>评论量</th><th>差评</th><th>问题点</th><th>主要标签</th></tr></thead>
            <tbody>{voc_scope_asin_rows(asin_rows)}</tbody>
          </table>
        </div>
      </div>
    </details>
    """


def voc_scope_asin_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><a class="lnk" href="{esc(row["product_url"])}" target="_blank" rel="noreferrer">{esc(row["asin"])}</a></td>
          <td class="num">{num(row["review_count"])}</td>
          <td class="num">{num(row["bad_count"])}</td>
          <td class="num">{num(row["problem_count"])}</td>
          <td>{esc(row["top_tag"])}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="5" class="empty-note">暂无风险 ASIN</td></tr>'


def voc_dimension_distribution_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["value"])}</strong></td>
          <td class="num">{num(row["positive_review_count"])}</td>
          <td class="num">{num(row["concrete_selling_point_count"])}</td>
          <td>{esc(row["top_points"])}</td>
          <td class="num">{num(row["review_count"])}</td>
          <td class="num">{pct(row["bad_rate_pct"])}</td>
          <td class="num">{pct(row["quality_review_rate_pct"])}</td>
          <td class="num">{num(row["problem_point_count"])}</td>
          <td class="num">{num(row["avg_rating"], 2) if row["avg_rating"] is not None else "-"}</td>
          <td>{esc(row["top_tags"])}</td>
        </tr>
        """
        for row in rows
    ) or '<tr><td colspan="10" class="empty-note">暂无 VOC 分布数据</td></tr>'


def voc_dimension_distribution_block(voc: dict[str, Any], dim_label: str, field: str) -> str:
    if not voc.get("available"):
        return ""
    values = sorted(
        {
            *(row.get(field) or "未匹配产品属性" for row in voc["review_rows"]),
            *(row.get(field) or "未匹配产品属性" for row in voc["problem_rows"]),
            *(row.get(field) or "未匹配产品属性" for row in (voc.get("positive") or {}).get("review_rows", [])),
            *(row.get(field) or "未匹配产品属性" for row in (voc.get("positive") or {}).get("point_rows", [])),
        }
    )
    output = []
    positive = voc.get("positive") or {}
    for value in values:
        review_rows = [row for row in voc["review_rows"] if (row.get(field) or "未匹配产品属性") == value]
        problem_rows = [row for row in voc["problem_rows"] if (row.get(field) or "未匹配产品属性") == value]
        positive_review_rows = [
            row for row in positive.get("review_rows", [])
            if positive.get("available") and (row.get(field) or "未匹配产品属性") == value
        ]
        positive_point_rows = [
            row for row in positive.get("point_rows", [])
            if positive.get("available") and (row.get(field) or "未匹配产品属性") == value
        ]
        summary = voc_scope_summary(review_rows, problem_rows)
        positive_summary = positive_scope_summary(positive_review_rows, positive_point_rows)
        output.append(
            {
                "value": value,
                **summary,
                **positive_summary,
                "top_tags": voc_top_tag_inline(problem_rows),
            }
        )
    output.sort(key=lambda row: (-row["problem_point_count"], -row["review_count"], row["value"]))
    return f"""
    <h3>{esc(dim_label)} · VOC 分布</h3>
    <table>
      <thead><tr><th>{esc(dim_label)}</th><th>好评评论</th><th>正向卖点</th><th>主要卖点</th><th>评论量</th><th>差评率</th><th>质量评论率</th><th>问题点数</th><th>平均评分</th><th>主要问题标签</th></tr></thead>
      <tbody>{voc_dimension_distribution_rows(output)}</tbody>
    </table>
    """


def voc_page_body(voc: dict[str, Any], latest_month: str) -> str:
    if not voc.get("available"):
        errors = voc.get("errors") or ["当前月份无彩胶评论数据"]
        return f"""
        <div class="diag warning">
          <h4>VOC 标准出口未通过校验</h4>
          <p>{esc("；".join(errors))}</p>
        </div>
        """
    summary = voc["summary"]
    manifest = voc.get("manifest") or {}
    positive = voc.get("positive") or {}
    positive_summary = positive.get("summary") or {}
    positive_manifest = positive.get("manifest") or {}
    positive_block = ""
    if positive.get("available"):
        positive_block = f"""
    <h3>正向卖点：用户为什么喜欢</h3>
    <div class="kpi-grid">
      {kpi("好评评论量", num(positive_summary.get("positive_review_count")), f"4-5星非空评论 / ASIN {num(positive_summary.get('asin_count'))}")}
      {kpi("具体卖点点数", num(positive_summary.get("concrete_selling_point_count")), f"命中评论 {num(positive_summary.get('unique_review_with_concrete_selling_point'))}")}
      {kpi("低信息标签点数", num(positive_summary.get("low_info_point_count")), "整体好评等兜底标签")}
      {kpi("主要卖点", positive_top_point_inline(positive.get("concrete_point_rows", []), 2), "按卖点点数排序", "text-kpi")}
    </div>
    <p class="section-intro">好评数据来自 positive_review_level_latest.csv / positive_selling_point_latest.csv；一条 4-5星非空评论为一行，一条评论命中的一个正向卖点为一行。生成时间：{esc(positive_manifest.get("generated_at"))}。</p>

    <div class="positive-stack">
      <div>
        <h3>正向卖点 Top</h3>
        <table>
          <thead><tr><th>一级卖点</th><th>二级卖点</th><th>卖点点数</th><th>评论数</th><th>关键词</th><th>类型</th></tr></thead>
          <tbody>{positive_selling_point_rows(positive.get("selling_points", []))}</tbody>
        </table>
      </div>
      <div>
        <h3>好评 ASIN Top</h3>
        <table>
          <thead><tr><th>ASIN</th><th>胶体</th><th>好评评论</th><th>卖点点数</th><th>评分</th><th>主要卖点</th><th>标题</th></tr></thead>
          <tbody>{positive_asin_table_rows(positive.get("asin_highlights", []))}</tbody>
        </table>
      </div>
    </div>
        """
    return f"""
    <h3>用户反馈总览</h3>
    <div class="kpi-grid">
      {kpi("评论量", num(summary["review_count"]), f"ASIN {num(summary['asin_count'])} / 属性匹配 {pct(summary['product_attr_match_rate_pct'])}")}
      {kpi("平均评分", num(summary["avg_rating"], 2), "1-5星均值")}
      {kpi("好评率", pct(summary["good_rate_pct"]), f"好评数 {num(summary['good_count'])}")}
      {kpi("差评率", pct(summary["bad_rate_pct"]), f"差评数 {num(summary['bad_count'])}")}
      {kpi("问题点数", num(summary["problem_point_count"]), f"质量问题点 {num(summary['quality_problem_count'])}")}
      {kpi("质量问题评论率", pct(summary["quality_review_rate_pct"]), f"质量评论 {num(summary['quality_review_count'])}")}
    </div>
    <p class="section-intro">用户反馈页按“先看用户为什么喜欢，再看阻碍复购的问题，最后落到胶体承接和明细样本”的顺序阅读。负向数据来自 review_level_latest.csv / problem_point_latest.csv；好评数据来自 positive_review_level_latest.csv / positive_selling_point_latest.csv。两套出口均按 review_date 属于 {esc(latest_month)} 且一级品线=彩胶过滤，并用 ASIN 关联本月彩胶标准化产品属性。</p>

    {positive_block}

    <h3>负向风险：阻碍复购的问题</h3>
    <div class="two-col">
      <div>
        <h3>问题点标签 Top</h3>
        <table>
          <thead><tr><th>一级标签</th><th>二级标签</th><th>问题点数</th><th>评论数</th><th>主根因</th></tr></thead>
          <tbody>{voc_problem_tag_rows(voc["problem_tags"])}</tbody>
        </table>
      </div>
      <div>
        <h3>主根因 Top</h3>
        <table>
          <thead><tr><th>主根因</th><th>问题点数</th></tr></thead>
          <tbody>{voc_root_cause_rows(voc["root_causes"])}</tbody>
        </table>
      </div>
    </div>

    <h3>ASIN 风险清单</h3>
    <table>
      <thead><tr><th>ASIN</th><th>胶体</th><th>评论量</th><th>差评</th><th>质量评论</th><th>问题点</th><th>评分</th><th>主要标签</th><th>标题</th></tr></thead>
      <tbody>{voc_asin_rows(voc["asin_risks"])}</tbody>
    </table>

    <h3>胶体承接：卖点与风险一起看</h3>
    <table>
      <thead><tr><th>胶体细分</th><th>好评评论</th><th>正向卖点</th><th>主要卖点</th><th>评论量</th><th>差评率</th><th>问题点数</th><th>主要问题标签</th></tr></thead>
      <tbody>{voc_segment_combined_rows(voc)}</tbody>
    </table>

    <details class="price-compare-block">
      <summary><strong>差评/质量评论样本</strong><span>只展示近期样本，完整明细以标准出口为准</span></summary>
      <table>
        <thead><tr><th>日期</th><th>评分</th><th>ASIN</th><th>胶体</th><th>评论内容</th></tr></thead>
        <tbody>{voc_review_sample_rows(voc["bad_review_samples"])}</tbody>
      </table>
    </details>
    """


def priority_badge(priority: str) -> str:
    cls = "p0" if str(priority).upper() == "P0" else "p1"
    return f'<span class="priority-badge {cls}">{esc(priority)}</span>'


def summary_action_table(actions: list[dict[str, str]]) -> str:
    rows = []
    for action in actions:
        rows.append(
            f"""
            <tr>
              <td>{priority_badge(action.get("priority", "-"))}</td>
              <td><strong>{esc(action.get("action", "-"))}</strong></td>
              <td>{esc(action.get("target", "-"))}</td>
              <td>{esc(action.get("basis", "-"))}</td>
              <td>{esc(action.get("owner", "-"))}</td>
              <td>{esc(action.get("benefit", "-"))}</td>
            </tr>
            """
        )
    return f"""
    <div class="action-list-head">
      <h3>本月动作清单</h3>
      <p>收益列使用当前数据可追踪的回收池或验收口径，不填无法验证的财务 ROI。</p>
    </div>
    <table class="action-table">
      <thead><tr><th>优先级</th><th>动作</th><th>对象</th><th>依据</th><th>负责人</th><th>预计收益 / ROI假设</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    """


def build_report() -> str:
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    source_filter = "彩胶"
    latest_month = results["M2_1_month"]
    bt_rows = results["M1_2_bt_share"]
    asp_rows = results["M1_3_asp_comparison"]
    latest = bt_rows[-1]
    previous = bt_rows[-2]
    yoy = get_yoy(bt_rows, latest_month)
    asp_latest = asp_rows[-1]
    asp_prev = asp_rows[-2]
    asp_yoy = get_yoy(asp_rows, latest_month)
    sales_mom = delta(latest["total_sales"], previous["total_sales"])
    sales_yoy = delta(latest["total_sales"], yoy["total_sales"] if yoy else None)
    amount_mom = delta(latest["total_amount"], previous["total_amount"])
    amount_yoy = delta(latest["total_amount"], yoy["total_amount"] if yoy else None)
    bt_sales_mom = delta(latest["bt_sales"], previous["bt_sales"])
    bt_sales_yoy = delta(latest["bt_sales"], yoy["bt_sales"] if yoy else None)
    bt_amount_mom = delta(latest["bt_amount"], previous["bt_amount"])
    bt_amount_yoy = delta(latest["bt_amount"], yoy["bt_amount"] if yoy else None)
    share_mom = latest["bt_share_pct"] - previous["bt_share_pct"]
    share_yoy = latest["bt_share_pct"] - yoy["bt_share_pct"] if yoy else None
    asp_mom = delta(asp_latest["bt_avg_asp"], asp_prev["bt_avg_asp"])
    asp_yoy_delta = delta(asp_latest["bt_avg_asp"], asp_yoy["bt_avg_asp"] if asp_yoy else None)

    conn = sqlite3.connect(DB_PATH)
    bt_profit = fetch_bt_profitability(conn, latest_month, previous["s_date"], yoy["s_date"] if yoy else None)
    ads_keyword = fetch_ads_keyword_snapshot(conn, latest_month, latest.get("bt_sales"), previous["s_date"])
    gel_rows = fetch_gel_hierarchy_competition(conn, source_filter, latest_month, previous["s_date"], yoy["s_date"] if yoy else None, latest["total_sales"])
    benchmarks = fetch_gel_hierarchy_product_benchmarks(conn, source_filter, latest_month, bt_top_n=3, competitor_top_n=3)
    count_segments = fetch_gel_hierarchy_color_count_distribution(conn, source_filter, latest_month, yoy["s_date"] if yoy else None, previous["s_date"])
    price_segments = fetch_gel_hierarchy_price_distribution(conn, source_filter, latest_month, yoy["s_date"] if yoy else None, previous["s_date"])
    attr_summary = fetch_attribute_dimension_summary(conn, source_filter, latest_month, yoy["s_date"] if yoy else None)
    attr_combo = fetch_attribute_combo_opportunities(conn, source_filter, latest_month, latest["bt_share_pct"])
    dim_index_rows = dimension_index_data(conn, latest_month)
    combo_top10_html = color_gel_combo_top10_table(conn, latest_month)
    price_signal_rows = fetch_price_signal_rows(conn, latest_month, float(latest.get("bt_share_pct") or 0))
    price_lifecycle_rows = fetch_price_lifecycle_summary(conn, source_filter, latest_month)
    price_product_groups = fetch_price_product_groups(conn, source_filter, latest_month)
    price_cost_rows = fetch_price_cost_rows(conn, source_filter, latest_month)
    attribute_detail_blocks = {}
    for key, field, label in [
        ("color", "s05_color_family_standard", "颜色族"),
        ("hema", "s05_compliance_standard", "HEMA状态"),
        ("bottle", "s05_bottle_craft_standard", "瓶身工艺"),
        ("count", "s05_color_count_standard", "颜色支数"),
    ]:
        attribute_detail_blocks[key] = {
            "label": label,
            "lifecycle": fetch_dimension_lifecycle_summary(conn, source_filter, latest_month, field),
            "products": fetch_dimension_product_groups(conn, source_filter, latest_month, field),
            "costs": fetch_dimension_cost_rows(conn, source_filter, latest_month, field),
        }
    bt_rows_for_chart = enrich_trend_rows_with_brand_stack(conn, bt_rows, latest_month)
    overview_signal_html = overview_signal_panel(conn, bt_rows_for_chart, latest, latest_month, yoy["s_date"] if yoy else None, share_yoy, source_filter)
    segment_kpis = fetch_segment_market_bt_kpis(conn, source_filter, latest_month, previous["s_date"], yoy["s_date"] if yoy else None, latest["total_sales"])
    segment_lifecycle = fetch_segment_new_old_kpis(conn, source_filter, latest_month)
    segment_titles_for_keywords = {
        "s04-1": "纯色 Solid Color",
        "s04-2": "猫眼 Cat Eye",
        "s04-3": "闪粉 Glitter",
        "s04-4": "螺纹 Thread",
        "s04-5": "夜光 Luminous",
        "s04-6": "温变 Thermal",
        "s04-7": "透色 Sheer / Jelly",
        "s04-8": "混合套组 Mixed Kit",
    }
    segment_keyword_blocks = {
        code: segment_keyword_block(conn, latest_month, title, ("s04_segment_code", "=", code))
        for code, title in segment_titles_for_keywords.items()
    }
    dimension_keyword_blocks = {
        "price": dimension_keyword_block(conn, latest_month, "价格段", "s05_price_band_standard"),
        "color": dimension_keyword_block(conn, latest_month, "颜色族", "s05_color_family_standard"),
        "hema": dimension_keyword_block(conn, latest_month, "HEMA状态", "s05_compliance_standard"),
        "bottle": dimension_keyword_block(conn, latest_month, "瓶身工艺", "s05_bottle_craft_standard"),
        "count": dimension_keyword_block(conn, latest_month, "颜色支数", "s05_color_count_standard"),
    }
    voc_data = load_voc_export(conn, latest_month)
    user_behavior = load_user_behavior_snapshot(latest_month)
    enrich_user_behavior_paths(conn, user_behavior, latest_month)
    segment_matrices = {
        code: fetch_segment_bt_matrix(
            conn,
            latest_month,
            previous["s_date"],
            code,
            segment_kpis.get(code, {}).get("bt_share_pct"),
            voc_data,
        )
        for code in [f"s04-{idx}" for idx in range(1, 9)]
    }
    color_structure = fetch_color_structure_comparison(conn, source_filter, latest_month)
    conn.close()

    for row in gel_rows:
        code = row.get("code")
        if code in segment_kpis:
            row.update(
                {
                    key: segment_kpis[code].get(key)
                    for key in [
                        "bt_amount",
                        "bt_share_mom_pp",
                        "bt_profit_rate_pct",
                        "bt_operation_profit",
                    ]
                }
            )

    gel_by_code = {row["code"]: row for row in gel_rows}
    bench_by_code = {row["code"]: row for row in benchmarks}
    count_by_code = {row["code"]: row for row in count_segments}
    price_by_code = {row["code"]: row for row in price_segments}
    top_brands = results["M2_1_top10_brands"]
    top_asins = results["M2_2_top10_asins"]
    gap_price = max(price_signal_rows, key=lambda row: row["gap_sales"], default=None)
    strong_price_candidates = [
        row for row in price_signal_rows
        if row.get("total_sales", 0) >= 700_000 and row.get("bt_share_pct") is not None
    ] or [row for row in price_signal_rows if row.get("bt_share_pct") is not None]
    strong_price = max(strong_price_candidates, key=lambda row: row["bt_share_pct"], default=None)
    competitor_focus = [
        row.get("brand", "")
        for row in top_brands
        if row.get("brand") and row.get("brand", "").strip().lower() not in {"beetles", "beetles gel polish"}
    ][:4]
    competitor_focus_text = "、".join(competitor_focus) or "Top竞品品牌"
    ads_snapshot = ads_keyword.get("ads") or {}
    search_snapshot = ads_keyword.get("search") or {}
    voc_summary = voc_data.get("summary") or {}
    problem_tags = voc_top_tag_inline(voc_data.get("problem_rows", []))
    operating_mom = operating_funnel_mom_map(latest, previous, asp_latest, asp_prev, bt_profit, ads_keyword)
    prev_profit = bt_profit.get("previous") or {}
    profit_mom = delta(bt_profit.get("operation_profit"), prev_profit.get("operation_profit"))
    profit_rate_mom_pp = (
        float(bt_profit.get("profit_rate_pct")) - float(prev_profit.get("profit_rate_pct"))
        if bt_profit.get("profit_rate_pct") is not None and prev_profit.get("profit_rate_pct") is not None
        else None
    )
    action_table_html = summary_action_table(
        [
            {
                "priority": "P0",
                "action": "异常标记与经营口径统一",
                "target": "大盘KPI、横向经营指标、经营漏斗环比",
                "basis": f"本月BT市占 {pct(latest.get('bt_share_pct'))}；运营渠道利润率 {pct(bt_profit.get('profit_rate_pct'))}",
                "owner": "品类运营 / 数据",
                "benefit": "让销售、利润、成本、退货、库存方向一眼可读，减少复盘误判",
            },
            {
                "priority": "P0",
                "action": "胶体市场、价格段、颜色支数微调",
                "target": f"胶体总览 / {strong_price.get('price_band') if strong_price else '主力价格段'} / 颜色支数",
                "basis": f"最大价格带缺口池 {money_short(gap_price.get('gap_sales') if gap_price else None)}；胶体页已补BT销售、销量、利润率和MoM",
                "owner": "产品经理 / 运营",
                "benefit": "先锁定高规模低BT占比的规格组合，再拆竞品ASIN做页面和规格对标",
            },
            {
                "priority": "P0",
                "action": "用户行为细分下钻",
                "target": "总览 / 大品线路径 / 胶体细分路径",
                "basis": f"订单行为买家 {num((user_behavior.get('flow') or {}).get('overview', {}).get('buyers'))}；跨品线率 {pct((user_behavior.get('flow') or {}).get('overview', {}).get('cross_line_buyer_rate_pct'))}",
                "owner": "运营 / 数据",
                "benefit": "区分新客首购和老客复购，识别彩胶内部胶体迁移与复购路径",
            },
            {
                "priority": "P1",
                "action": "库存动销轻量模块",
                "target": "库存周转、ROIC、FBA库龄、冗余ASIN Top10",
                "basis": f"库存周转 {num(bt_profit.get('inventory_turnover'), 2) if bt_profit.get('inventory_turnover') is not None else '-'}；ROIC {pct(roic_pct(bt_profit))}",
                "owner": "供应链 / 运营",
                "benefit": "前端只看高风险Top10，完整明细底表下载后给供应链和运营细查",
            },
            {
                "priority": "P1",
                "action": "细分品线结构与利润复盘",
                "target": "猫眼、透色、混合套组等核心胶体",
                "basis": f"竞品关注：{competitor_focus_text}；VOC高频：{problem_tags}",
                "owner": "品类经理 / 产品 / 质量",
                "benefit": "把结构机会和运营渠道利润率联动，优先处理高规模低利润或高差评组合",
            },
            {
                "priority": "P2",
                "action": "广告复盘专项改版",
                "target": "站内广告转化、搜索词承接、素材/站外维度",
                "basis": f"当前站内广告花费 {money_short(ads_snapshot.get('ad_spend'))}；搜索购买份额 {pct(search_snapshot.get('purchase_share_pct'))}",
                "owner": "广告投手 / 数据",
                "benefit": "本轮只保留现状和缺口说明，后续独立重构广告归因与搜索词框架",
            },
        ]
    )

    pages = []
    pages.append(
        section_page(
            "s01",
            "Section 01 · Problem Consensus",
            "问题共识",
            "先统一本月彩胶经营判断：BT 仍是第一品牌，但份额进入防守期；低价单支/一色一印/无 HEMA 等板块需要从竞品 ASIN 学打法。",
            f"""
            <h3>大盘 KPI</h3>
            <div class="kpi-grid">
              {kpi("市场大盘销售额", money_short(latest["total_sales"]), join_change_text(change_html("MoM", sales_mom), change_html("YoY", sales_yoy)), note_html=True)}
              {kpi("市场大盘销量", num(latest["total_amount"]), join_change_text(change_html("MoM", amount_mom), change_html("YoY", amount_yoy)), note_html=True)}
              {kpi("BT 销售额", money_short(latest["bt_sales"]), join_change_text(change_html("MoM", bt_sales_mom), change_html("YoY", bt_sales_yoy)), note_html=True)}
              {kpi("BT 销量", num(latest["bt_amount"]), join_change_text(change_html("MoM", bt_amount_mom), change_html("YoY", bt_amount_yoy)), note_html=True)}
              {kpi("BT 销售额市占率", pct(latest["bt_share_pct"]), join_change_text(change_html("MoM", share_mom, unit="pp"), change_html("YoY", share_yoy, unit="pp")), note_html=True)}
              {kpi("BT ASP", money(asp_latest["bt_avg_asp"]), join_change_text(change_html("较大盘", asp_latest["asp_premium_pct"]), change_html("YoY", asp_yoy_delta)), note_html=True)}
              {kpi("BT 运营渠道利润额", money_short(bt_profit.get("operation_profit")), join_change_text(change_html("MoM", profit_mom), change_html("YoY", bt_profit.get("operation_profit_yoy"))), note_html=True)}
              {kpi("BT 运营渠道利润率", pct(bt_profit.get("profit_rate_pct")), join_change_text(change_html("MoM", profit_rate_mom_pp, unit="pp"), change_html("YoY", bt_profit.get("profit_rate_yoy_pp"), unit="pp")), note_html=True)}
            </div>
            {horizontal_operating_metrics_block(bt_profit, latest, ads_keyword)}
            <h3>TOP 5 竞品品牌变动汇总</h3>
            <table><thead><tr><th>排名</th><th>品牌</th><th>销售额</th><th>市占</th><th>销量</th><th>ASP</th><th>ASIN数</th><th>判断</th></tr></thead>
            <tbody>{''.join(f'<tr><td class="num">{i}</td><td><strong>{esc(row["brand"])}</strong></td><td class="num">{money_short(row["total_sales"])}</td><td class="num">{pct(row["market_share_pct"])}</td><td class="num">{num(row["total_amount"])}</td><td class="num">{money(row["avg_asp"])}</td><td class="num">{row["asin_count"]}</td><td>{"BT 自身基准" if row.get("is_bt") else "主要对标竞品"}</td></tr>' for i, row in enumerate(top_brands[:5], 1))}</tbody></table>
            {overview_signal_html}
            """,
        )
    )

    dimension_index_page = section_page(
        "s01b",
        "Section 05b · Granular Dimension Index",
        "细维度清单汇总",
        '本页主展示“胶体细分 × 价格段 × 颜色族 × HEMA状态 × 瓶身工艺 × 颜色支数”的 6维实际组合 Top10；完整底表可下载 CSV。',
        f"""
        {combo_top10_html}
        """,
    )

    pages.append(
        section_page(
            "s02",
            "Section 02 · Operating Funnel",
            "经营漏斗与横向指标",
            "当前数据可覆盖销售额、销量、ASP、运营渠道利润、广告/搜索词基础漏斗、推广费、物流费、采购费、退货数和 BT 自有评论 VOC；库存动销已拆到独立章节。",
            f"""
            <h3>彩胶品线 AMZ 经营漏斗</h3>
            {operating_funnel_visual(ads_keyword, bt_profit)}
            {operating_funnel_cards([
                {
                    "level": "流量",
                    "metrics": "Session、全站CVR、广告曝光/点击、搜索词点击/购买份额",
                    "current": f"Session {num((ads_keyword.get('ads') or {}).get('sessions'))}<br>广告点击 {num((ads_keyword.get('ads') or {}).get('clicks'))}<br>全站CVR {pct((ads_keyword.get('ads') or {}).get('total_cvr_pct'))}<br>搜索购买份额 {pct((ads_keyword.get('search') or {}).get('purchase_share_pct'))}",
                    "mom": operating_mom["traffic"],
                    "gap": "自然Session原生字段、竞品关键词",
                    "advice": "广告月表已覆盖全站 Session 和 CVR；自然 Session 暂无原生字段，不用 Session-点击硬算",
                },
                {
                    "level": "销售",
                    "metrics": "销售额 / 销量",
                    "current": f"{money_short(latest['total_sales'])}<br>{num(latest['total_amount'])}件",
                    "mom": operating_mom["sales"],
                    "gap": "无",
                    "advice": "大盘使用市占表反向修正，BT使用官方利润表",
                },
                {
                    "level": "价格",
                    "metrics": "ASP",
                    "current": f"大盘 {money(asp_latest['avg_asp'])}<br>BT {money(asp_latest['bt_avg_asp'])}",
                    "mom": operating_mom["price"],
                    "gap": "无",
                    "advice": "结合运营渠道利润率看价格效率",
                },
                {
                    "level": "利润",
                    "metrics": "运营渠道利润额 / 运营渠道利润率",
                    "current": f"{money_short(bt_profit.get('operation_profit'))}<br>{pct(bt_profit.get('profit_rate_pct'))}",
                    "mom": operating_mom["profit"],
                    "gap": "无",
                    "advice": "运营渠道利润率按运营渠道利润额 / BT 销售额计算",
                },
                {
                    "level": "广告",
                    "metrics": "站内广告花费 / 推广费合计",
                    "current": f"站内 {money_short((ads_keyword.get('ads') or {}).get('ad_spend'))}<br>推广费合计 {money_short(bt_profit.get('ad_total_fee'))}",
                    "mom": operating_mom["ads"],
                    "gap": "站外明细、素材维度",
                    "advice": "站内广告 TACoS 用广告月表 ad_spend / SalesAmount；推广费合计只作经营费用参考",
                },
                {
                    "level": "物流",
                    "metrics": "FBA尾程 / 头程",
                    "current": f"FBA {pct(cost_rate(bt_profit.get('logistics_fba_fee'), latest.get('bt_sales')))}<br>头程 {pct(cost_rate(bt_profit.get('logistics_inbound_fee'), latest.get('bt_sales')))}",
                    "mom": operating_mom["logistics"],
                    "gap": "无",
                    "advice": "物流费拆分看，头程不并入采购费",
                },
                {
                    "level": "采购",
                    "metrics": "产品成本 / 采购费比",
                    "current": f"{money_short(bt_profit.get('purchase_cost'))}<br>{pct(cost_rate(bt_profit.get('purchase_cost'), latest.get('bt_sales')))}",
                    "mom": operating_mom["purchase"],
                    "gap": "无",
                    "advice": "采购费仅产品成本，不含头程",
                },
                {
                    "level": "售后",
                    "metrics": "退货数 / 退货率 / VOC",
                    "current": f"退货 {num(bt_profit.get('return_count'))}<br>退货率 {pct(ratio(bt_profit.get('return_count'), latest.get('bt_amount'), 100))}<br>评论 {num((voc_data.get('summary') or {}).get('review_count'))}",
                    "mom": operating_mom["returns"],
                    "gap": "退货原因",
                    "advice": "VOC 已接入评论口径；退货原因需等售后明细再拆",
                },
            ])}
            """,
        )
    )

    pages.append(
        section_page(
            "s02b",
            "Section 02b · Inventory Health",
            "库存动销分析",
            "库存动销后续会持续迭代库龄、周转、ROIC、冗余 SKU、清库动作和供应链备注，因此独立成章，不再塞进经营漏斗。",
            inventory_health_block(bt_profit, latest_month),
        )
    )

    pages.append(
        section_page(
            "s03",
            "Section 03 · Ads & Search",
            "广告转化与搜索词",
            "本页作为广告相关独立板块：先看站内广告转化数据，再看搜索词数据。广告 TACoS、ACOS、CTR、CVR 全部来自广告月表；搜索词只展示 BT ASIN 的搜索承接，不虚构竞品关键词。",
            ads_keyword_page_body(ads_keyword, latest_month),
        )
    )

    pages.append(
        section_page(
            "s04-user",
            "Section 04 · User Behavior",
            "用户行为",
            "本页独立承接订单行为：先看复购和大品线流动，再看 RFM 长期观测，最后放月留存 cohort。03 广告&搜索保持原样，不与本页混合。",
            user_behavior_page_body(user_behavior, latest_month),
        )
    )

    pages.append(
        section_page(
            "s04-0",
            "Section 04 · Gel Market",
            "by 胶体市场分析（占比 / 趋势 / Top 5 品牌矩阵）",
            "按业务确认后的胶体结构：纯色、猫眼、闪粉、螺纹、夜光、温变、透色、混合套组。特色胶只作为猫眼/闪粉/螺纹/夜光/温变的上层汇总，不单独作为页面。",
            f"""
            <h3>大盘 · 胶体类型占比</h3>
            <table><thead><tr><th>章节</th><th>胶体类型</th><th>销售额</th><th>占大盘</th><th>MoM</th><th>YoY</th><th>BT 销售额</th><th>BT 销量</th><th>BT 占比</th><th>BT 占比变化</th><th>BT 利润率</th><th>主要竞品</th><th>判断</th></tr></thead><tbody>{gel_overview_rows(gel_rows)}</tbody></table>
            """,
        )
    )

    segment_titles = {
        "s04-1": "纯色 Solid Color",
        "s04-2": "猫眼 Cat Eye",
        "s04-3": "闪粉 Glitter",
        "s04-4": "螺纹 Thread",
        "s04-5": "夜光 Luminous",
        "s04-6": "温变 Thermal",
        "s04-7": "透色 Sheer / Jelly",
        "s04-8": "混合套组 Mixed Kit",
    }
    for code, title in segment_titles.items():
        row = gel_by_code.get(code, {})
        bench = bench_by_code.get(code, {})
        cc = count_by_code.get(code, {"rows": []})
        pr = price_by_code.get(code, {"rows": []})
        pages.append(
            section_page(
                code,
                f"Section {code.replace('s', '')} · Gel Segment",
                title,
                f"{title} 的细分页：按市场/BT概览、价格段、颜色支数、横切组合、搜索词表现、新品VS老品的顺序阅读。",
                f"""
                {segment_market_bt_blocks(title, segment_kpis.get(code, row))}
                {distribution_table("★ 价格段分布（该胶体内）", pr.get("rows", []), "价格段", 8)}
                {distribution_table("★ 颜色支数分布（该胶体内）", cc.get("rows", []), "颜色支数", None)}
                {segment_bt_matrix_block(title, segment_matrices.get(code, {"price_bands": [], "groups": []}))}
                {segment_keyword_blocks.get(code, "")}
                {segment_lifecycle_block(title, segment_lifecycle.get(code, {}))}
                """,
            )
        )

    price_total = price_by_code["s04-0"]["rows"]
    count_total = count_by_code["s04-0"]["rows"]
    pages.append(
        section_page(
            "s05-1",
            "Section 5.1 · Price",
            "价格段分析",
            "价格段按 AMZ 标准枚举重算，优先用实际价格拆分 45+ 区间。",
            f"""
            {distribution_table("★ 市场大盘 · 标准价格段", price_total, "价格段", 13)}
            """,
        )
    )
    pages.append(
        section_page(
            "s05-2",
            "Section 5.2 · Color",
            "颜色趋势分析",
            "颜色族直接使用数据库实际颜色标签，所有横切矩阵与产品对标均按原始标签展开。",
            f"""
            <table><thead><tr><th>颜色族</th><th>销售额</th><th>占大盘</th><th>YoY</th><th>BT 占比</th><th>BT 主力SKU</th><th>主要竞品</th></tr></thead><tbody>{attribute_rows(attr_summary, "颜色族")}</tbody></table>
            """,
        )
    )
    pages.append(
        section_page(
            "s05-3",
            "Section 5.3 · HEMA",
            "合规 HEMA",
            "当前源表只有 HEMA-free，缺 TPO 字段，所以本页只呈现 HEMA 侧口径；TPO 不做业务结论。",
            f"""
            <table><thead><tr><th>合规状态</th><th>销售额</th><th>占大盘</th><th>YoY</th><th>BT 占比</th><th>BT 主力SKU</th><th>主要竞品</th></tr></thead><tbody>{attribute_rows(attr_summary, "合规状态（HEMA）")}</tbody></table>
            """,
        )
    )
    pages.append(
        section_page(
            "s05-4",
            "Section 5.4 · Bottle Craft",
            "瓶身工艺",
            "当前可用字段为一色一印；材质字段暂缺。本页只保留一色一印 vs 普通瓶身的大盘分布。",
            f"""
            <table><thead><tr><th>瓶身工艺</th><th>销售额</th><th>占大盘</th><th>YoY</th><th>BT 占比</th><th>BT 主力SKU</th><th>主要竞品</th></tr></thead><tbody>{attribute_rows(attr_summary, "瓶身工艺")}</tbody></table>
            """,
        )
    )
    pages.append(
        section_page(
            "s05-5",
            "Section 5.5 · Color Count",
            "颜色支数 Color Count",
            "颜色支数直接影响客单价、入门门槛、套组策略和用户升级路径。",
            f"""
            {distribution_table("★ 市场大盘 · 颜色支数分布", count_total, "颜色支数", None)}
            {color_structure_comparison_block(color_structure)}
            """,
        )
    )

    pages.append(dimension_index_page)

    pages.append(
        section_page(
            "s06",
            "Section 06 · VOC",
            "VOC 与质量风险",
            f"读取客诉打标标准出口，按 {latest_month} 彩胶评论过滤，并通过 ASIN 关联本月彩胶产品属性；本页只展示 BT 自有评论和问题点口径。",
            voc_page_body(voc_data, latest_month),
        )
    )

    pages.append(
        section_page(
            "s07",
            "Section 07 · Summary",
            "综合总结 · By Section 问题与 Next Step",
            "把结论落到本月可执行动作：每条动作给出对象、依据、负责人角色和可追踪的收益/验收口径。",
            f"""
            {action_table_html}
            """,
        )
    )

    pages.append(
        f"""
        <div id="s08" class="page">
          <div class="section-tag">Section 08 · Release Notes</div>
          <h2>发版说明</h2>
          <p class="section-intro">记录本报告每次重要迭代的新增能力、口径调整和发布前检查范围，方便对照线上版本和回溯当前口径。</p>
          {release_notes_body()}
        </div>
        """
    )

    return render_html(latest_month, "".join(pages))


def render_html(latest_month: str, pages: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>彩胶品线月度经营报告 · v8 对齐版</title>
<style>
:root {{
  --bg:#f9eaf1; --surface:#fff; --sidebar-bg:#f4dee7; --sidebar-bg-hover:#efd1dd;
  --accent:#c44569; --accent-dark:#7a3550; --accent-soft:#fadce3; --accent-tint:#fdeef3;
  --text:#1f1f1f; --text-2:#6b6b6b; --text-3:#a8a8a8; --border:#e8d0d9;
  --success:#2f7a4f; --success-bg:#ecf3ed; --warning:#c89b3c; --warning-bg:#fcf3d9; --danger:#b1392d; --danger-bg:#fdf3f1;
  --teal:#3b9b78; --coral:#c86b95; --amber:#d7a678; --line:#dfe5ee;
}}
* {{ box-sizing:border-box; margin:0; padding:0; }}
html {{ font-size:14px; scroll-behavior:smooth; }}
body {{ font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, "PingFang SC", "Microsoft YaHei", Arial, sans-serif; background:var(--bg); color:var(--text); line-height:1.6; }}
.app {{ display:flex; min-height:100vh; }}
.sidebar {{ width:260px; background:var(--sidebar-bg); flex-shrink:0; position:sticky; top:0; height:100vh; overflow:auto; border-right:1px solid var(--border); transition:width .18s ease; }}
.brand {{ position:relative; padding:20px 52px 16px 22px; border-bottom:1px solid var(--border); background:var(--accent); color:white; }}
.brand-name {{ font-weight:800; font-size:15px; }}
.brand-sub {{ font-size:10.5px; color:var(--accent-soft); margin-top:3px; letter-spacing:.08em; text-transform:uppercase; }}
.sidebar-toggle {{ position:absolute; right:12px; top:14px; width:28px; height:28px; border:1px solid rgba(255,255,255,.55); border-radius:999px; background:rgba(255,255,255,.14); color:white; font:inherit; font-size:14px; font-weight:900; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; }}
.sidebar-toggle:hover {{ background:rgba(255,255,255,.24); }}
.app.nav-collapsed .sidebar {{ width:58px; overflow-x:hidden; }}
.app.nav-collapsed .brand {{ padding:48px 8px 12px; min-height:86px; }}
.app.nav-collapsed .brand-name,.app.nav-collapsed .brand-sub,.app.nav-collapsed .nav-group-title {{ display:none; }}
.app.nav-collapsed .sidebar-toggle {{ top:12px; left:14px; right:auto; }}
.app.nav-collapsed .nav-item {{ justify-content:center; padding:8px 0; font-size:0; border-left-width:0; border-right:3px solid transparent; }}
.app.nav-collapsed .nav-item.active {{ border-right-color:var(--accent); }}
.app.nav-collapsed .nav-num {{ width:auto; font-size:11px; opacity:.95; }}
.app.nav-collapsed .nav-group {{ margin-top:8px; }}
.nav {{ padding:10px 0 40px; }}
.nav-group {{ margin-top:10px; }}
.nav-group-title {{ font-size:10px; letter-spacing:.12em; color:var(--accent-dark); text-transform:uppercase; font-weight:800; padding:8px 22px 4px; }}
.nav-item {{ display:flex; align-items:center; padding:6.5px 22px; color:#4a3a40; font-size:12.5px; text-decoration:none; border-left:2px solid transparent; cursor:pointer; }}
.nav-item:hover {{ color:var(--accent-dark); background:var(--sidebar-bg-hover); }}
.nav-item.active {{ color:var(--accent-dark); border-left-color:var(--accent); background:var(--accent-tint); font-weight:700; }}
.nav-num {{ font-size:10.5px; width:28px; flex-shrink:0; opacity:.65; font-variant-numeric:tabular-nums; }}
.main {{ flex:1; min-width:0; }}
.topbar {{ position:sticky; top:0; z-index:10; background:rgba(249,234,241,.94); backdrop-filter:blur(8px); border-bottom:1px solid var(--border); padding:12px 36px; display:flex; justify-content:space-between; align-items:center; }}
.breadcrumb {{ color:var(--text-2); font-size:12px; }} .breadcrumb .current {{ color:var(--accent-dark); font-weight:800; }} .sep {{ padding:0 8px; }}
.topbar-meta {{ display:flex; gap:16px; align-items:center; font-size:11px; }} .topbar-meta .label {{ color:var(--text-3); margin-right:5px; }} .topbar-meta .val {{ color:var(--accent-dark); font-weight:800; }}
.main-inner {{ max-width:1520px; margin:0 auto; }}
.pages {{ padding:28px 36px 60px; }}
.page {{ background:var(--surface); border:1px solid var(--border); border-radius:8px; padding:28px; margin-bottom:28px; box-shadow:0 10px 28px rgba(122,53,80,.05); }}
.section-tag {{ font-size:10px; letter-spacing:.12em; text-transform:uppercase; color:var(--accent); font-weight:800; margin-bottom:8px; }}
h2 {{ font-size:26px; line-height:1.2; margin-bottom:12px; padding-bottom:12px; border-bottom:2px solid var(--accent); }}
h3 {{ font-size:18px; margin:22px 0 10px; }}
h4 {{ font-size:14px; margin-bottom:8px; }}
.section-intro {{ color:var(--text-2); margin-bottom:18px; max-width:1160px; }}
.mini-head {{ font-weight:900; margin:24px 0 10px; padding-left:12px; border-left:3px solid var(--accent); }}
.kpi-grid {{ display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:10px; margin:14px 0 20px; }}
.kpi-grid.compact {{ grid-template-columns:repeat(5,minmax(0,1fr)); margin-bottom:8px; }}
.inventory-kpi-grid {{ grid-template-columns:repeat(6,minmax(0,1fr)); margin-bottom:8px; }}
.kpi {{ border:1px solid var(--border); border-radius:7px; padding:14px; background:#fffafc; min-height:96px; }}
.k-label {{ color:var(--text-2); font-size:12px; font-weight:700; display:flex; align-items:flex-start; justify-content:space-between; gap:8px; }}
.k-help {{ position:relative; flex:0 0 auto; width:18px; height:18px; border:1px solid #8da0bc; border-radius:50%; color:#37516e; display:inline-flex; align-items:center; justify-content:center; font-size:12px; line-height:1; cursor:help; background:#fff; font-weight:900; }}
.k-help::after {{ content:attr(data-tip); position:absolute; right:-2px; top:26px; z-index:80; width:300px; max-width:70vw; padding:10px 12px; border-radius:7px; background:#101828; color:#fff; box-shadow:0 12px 30px rgba(16,24,40,.18); font-size:12px; line-height:1.6; font-weight:700; white-space:normal; opacity:0; visibility:hidden; transform:translateY(-4px); transition:opacity .12s ease, transform .12s ease, visibility .12s ease; pointer-events:none; }}
.k-help::before {{ content:""; position:absolute; right:5px; top:20px; border:6px solid transparent; border-bottom-color:#101828; opacity:0; visibility:hidden; transform:translateY(-4px); transition:opacity .12s ease, transform .12s ease, visibility .12s ease; z-index:81; }}
.k-help:hover::after,.k-help:focus::after,.k-help:hover::before,.k-help:focus::before {{ opacity:1; visibility:visible; transform:translateY(0); }}
.k-value {{ font-size:25px; line-height:1.2; font-weight:900; margin:8px 0 4px; color:#20202a; }}
.kpi.text-kpi .k-value {{ font-size:18px; line-height:1.32; word-break:keep-all; overflow-wrap:anywhere; }}
.k-delta {{ color:var(--text-3); font-size:11.5px; }}
.change-good {{ color:var(--success); font-weight:900; }}
.change-bad {{ color:var(--danger); font-weight:900; }}
.change-neutral {{ color:var(--text-3); font-weight:750; }}
.segment-kpi-pair {{ display:grid; grid-template-columns:1fr; gap:14px; margin-bottom:20px; }}
.subpanel {{ border:1px solid var(--border); border-radius:8px; padding:16px; background:#fffafc; }}
.subpanel-title {{ font-size:15px; font-weight:900; margin-bottom:10px; color:#1f1f1f; }}
.life-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; margin:10px 0 16px; }}
.life-card {{ border:1px solid var(--border); border-radius:8px; padding:16px; background:#fff; border-top-width:6px; }}
.life-new {{ border-top-color:var(--accent); }}
.life-old {{ border-top-color:#6b6b6b; }}
.life-head {{ display:flex; justify-content:space-between; gap:12px; align-items:flex-start; font-size:16px; margin-bottom:12px; }}
.life-head span {{ color:var(--text-2); font-size:13px; white-space:nowrap; }}
.life-metrics {{ color:var(--text-2); margin-bottom:12px; }}
.life-products {{ border:1px dashed var(--border); border-radius:7px; background:#fff7fa; padding:10px; line-height:1.8; }}
.life-note {{ color:var(--text-3); font-size:12px; margin-top:-4px; }}
.matrix-note {{ color:var(--text-2); margin:4px 0 12px; }}
.matrix-tab-block {{ margin:10px 0 20px; }}
.matrix-tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 12px; }}
.matrix-tab {{ border:1px solid var(--border); border-radius:999px; background:#fffafc; color:var(--text-2); padding:8px 16px; font:inherit; font-size:13px; font-weight:900; cursor:pointer; }}
.matrix-tab:hover {{ color:var(--accent-dark); border-color:#dca9bb; background:#fff4f8; }}
.matrix-tab.active {{ background:var(--accent); color:white; border-color:var(--accent); box-shadow:0 10px 22px rgba(196,69,105,.18); }}
.matrix-tab-panel {{ display:none; }}
.matrix-tab-panel.active {{ display:block; }}
.count-summary-wrap {{ overflow:auto; border:1px solid var(--border); border-radius:8px; background:white; margin:8px 0 24px; }}
.count-summary-table {{ min-width:980px; margin:0; table-layout:fixed; }}
.count-summary-table th, .count-summary-table td {{ border-bottom:1px solid var(--border); padding:12px 14px; vertical-align:top; }}
.count-summary-table thead th {{ position:sticky; top:0; z-index:2; background:#fdebf2; color:#2f4058; text-align:left; }}
.count-summary-table td:first-child, .count-summary-table th:first-child {{ width:180px; }}
.count-summary-table strong {{ font-size:15px; }}
.bt-matrix-wrap {{ overflow:auto; max-height:calc(100vh - 124px); border:1px solid var(--border); border-radius:8px; background:white; margin-bottom:20px; }}
.bt-matrix {{ min-width:2200px; margin:0; table-layout:fixed; }}
.bt-matrix th, .bt-matrix td {{ border:1px solid var(--border); padding:10px; }}
.bt-matrix thead th {{ text-align:center; background:#fdebf2; color:#21151b; }}
.matrix-group td {{ background:var(--accent-dark); color:white; font-weight:900; font-size:14px; }}
.matrix-total-row th, .matrix-total-row td {{ border-top:3px solid var(--accent) !important; }}
.matrix-row-label {{ width:210px; background:#fff4f8; color:#21151b; }}
.matrix-summary-cell {{ width:250px; min-width:250px; vertical-align:top; background:#fffafc; text-align:left; }}
.matrix-summary-cell span {{ display:block; color:#63525b; font-size:11px; line-height:1.35; margin-bottom:6px; }}
.matrix-summary-cell strong {{ display:inline; font-size:12px; color:#21151b; }}
.matrix-summary-cell .muted {{ display:inline; font-size:11px; color:#8a7d84; }}
.matrix-cell {{ width:285px; min-height:160px; vertical-align:top; }}
.matrix-cell strong {{ display:block; font-size:16px; line-height:1.1; margin-bottom:3px; }}
.matrix-cell > span {{ display:block; color:#63525b; font-size:11px; margin-bottom:5px; }}
.matrix-mom {{ line-height:1.35; }}
.matrix-products {{ margin-top:6px; padding-top:5px; border-top:1px dashed rgba(122,53,80,.22); }}
.matrix-products b {{ display:block; font-size:11px; color:#2f4058; margin-bottom:2px; }}
.matrix-product {{ display:block; font-size:10.5px; line-height:1.35; margin-top:3px; }}
.matrix-product em {{ display:block; color:#6e6070; font-style:normal; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.matrix-voc {{ display:block; margin-top:5px; font-size:10.5px; line-height:1.35; }}
.matrix-voc.positive {{ color:#236b3e; }}
.matrix-voc.negative {{ color:#9f3535; }}
.matrix-adv {{ background:#edf7f0; border-color:#9fd0ae !important; }}
.matrix-adv strong {{ color:#236b3e; }}
.matrix-flat {{ background:#fff8df; border-color:#e7c974 !important; }}
.matrix-flat strong {{ color:#8a6a18; }}
.matrix-weak {{ background:#fff0f0; border-color:#e5aaaa !important; }}
.matrix-weak strong {{ color:#a13535; }}
.matrix-low {{ background:#f5f2f4; color:#63525b; text-align:left; vertical-align:top; }}
.matrix-low strong {{ color:#6d6068; }}
.matrix-na {{ background:#f5f2f4; color:#b7a9b0; text-align:center; vertical-align:middle; }}
table {{ width:100%; border-collapse:collapse; margin:10px 0 18px; font-size:12.5px; }}
th {{ text-align:left; color:#4b6078; background:#fff4f8; border-bottom:2px solid var(--accent); padding:10px 9px; white-space:nowrap; }}
td {{ border-bottom:1px solid var(--border); padding:10px 9px; vertical-align:top; }}
.num {{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }}
th.num-head {{ text-align:right; font-variant-numeric:tabular-nums; }}
table:not(.dim-list-enum) thead th {{ position:sticky; top:58px; z-index:6; background:#fff4f8; box-shadow:0 2px 0 var(--accent), 0 8px 14px rgba(122,53,80,.06); }}
.bt-matrix thead th {{ background:#fdebf2; }}
.bt-matrix-wrap table thead th,
.wide-table-wrap table thead th,
.combo-top-wrap table thead th {{ top:0; z-index:7; }}
.muted {{ color:var(--text-3); font-size:11px; }}
.search-share-hit {{ color:var(--accent-dark); font-weight:900; }}
.search-share-zero {{ color:var(--text-3); font-weight:600; }}
.lnk {{ color:#1456a6; text-decoration:none; }}
.status {{ display:inline-block; border-radius:999px; padding:3px 8px; font-size:11px; font-weight:800; }}
.status.done {{ color:var(--success); background:var(--success-bg); }}
.status.bad {{ color:var(--danger); background:var(--danger-bg); }}
.status.todo {{ color:var(--warning); background:var(--warning-bg); }}
.prod-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }}
.prod-card {{ border:1px solid var(--border); border-radius:8px; padding:10px; background:#fffafc; display:grid; grid-template-columns:82px minmax(0,1fr); gap:10px; }}
.prod-img {{ width:82px; aspect-ratio:1; border:1px dashed var(--border); border-radius:6px; background:white; display:grid; place-items:center; overflow:hidden; }}
.prod-img img {{ width:100%; height:100%; object-fit:contain; }}
.prod-img.image-failed::after {{ content:"图"; color:var(--text-3); }}
.prod-kicker {{ font-size:11px; color:var(--accent); font-weight:800; }}
.prod-copy strong {{ display:block; margin-top:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.prod-copy p {{ color:var(--text-2); font-size:12px; line-height:1.35; margin:4px 0; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }}
.prod-copy span {{ color:var(--accent-dark); font-weight:800; font-size:12px; }}
.block-note {{ color:var(--text-2); font-size:12.5px; margin:2px 0 12px; }}
.manual-conclusion {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; margin:22px 0 0; overflow:hidden; }}
.manual-conclusion-head {{ display:flex; justify-content:space-between; gap:14px; align-items:center; padding:12px 14px; border-bottom:1px solid var(--border); background:#fff5f9; }}
.manual-conclusion-head strong {{ display:block; font-size:14px; color:#20202a; }}
.manual-conclusion-head span {{ display:block; margin-top:2px; color:var(--text-3); font-size:11.5px; }}
.manual-actions {{ display:flex; align-items:center; justify-content:flex-end; flex-wrap:wrap; gap:7px; }}
.manual-sync-status {{ color:var(--text-3); font-size:11px; font-weight:800; min-width:70px; text-align:right; }}
.manual-sync-status.ok {{ color:#23855b; }}
.manual-sync-status.warn {{ color:#9b6a10; }}
.manual-sync-status.err {{ color:#a33636; }}
.manual-author,.manual-save,.manual-clear {{ border:1px solid var(--border); background:white; color:var(--accent-dark); border-radius:999px; padding:5px 10px; font:inherit; font-size:11px; font-weight:800; cursor:pointer; white-space:nowrap; }}
.manual-author:hover,.manual-save:hover,.manual-clear:hover {{ background:var(--accent-tint); }}
.manual-conclusion-editor {{ display:block; width:100%; min-height:104px; padding:14px; outline:none; border:0; resize:vertical; box-sizing:border-box; color:#20202a; line-height:1.7; background:#fffafc; font:inherit; font-size:13px; }}
.manual-conclusion-editor::placeholder {{ color:var(--text-3); font-style:italic; }}
.manual-conclusion-editor:focus {{ box-shadow:inset 0 0 0 2px rgba(196,69,105,.18); background:white; }}
.wide-table-wrap {{ width:100%; overflow:auto; max-height:calc(100vh - 124px); border:1px solid var(--border); border-radius:8px; background:white; margin:10px 0 18px; }}
.wide-table-wrap table {{ margin:0; }}
.rfm-history-table {{ min-width:980px; }}
.retention-table {{ min-width:2500px; table-layout:fixed; }}
.retention-table th:first-child {{ width:92px; }}
.retention-table th:nth-child(2) {{ width:104px; }}
.retention-cell {{ color:#183e67; font-weight:850; }}
.retention-cell .muted {{ display:block; color:#244f7b; font-weight:650; }}
.retention-curve-card {{ border:1px solid var(--border); border-radius:8px; background:white; padding:12px 14px; margin:10px 0 14px; }}
.retention-curve-head {{ display:flex; justify-content:space-between; gap:14px; align-items:baseline; margin-bottom:6px; }}
.retention-curve-head strong {{ font-size:14px; color:#20202a; }}
.retention-curve-head span {{ color:var(--text-2); font-size:12px; line-height:1.45; text-align:right; }}
.retention-curve-svg {{ display:block; width:100%; height:auto; }}
.retention-grid {{ stroke:var(--line); stroke-width:1; }}
.retention-axis,.retention-value-label {{ fill:#52657d; font-size:11px; font-weight:750; }}
.retention-axis-line {{ stroke:#8aa0ba; stroke-width:1.2; }}
.retention-area {{ fill:#4591dc; opacity:.09; }}
.retention-line {{ fill:none; stroke:#276fb8; stroke-width:3.5; stroke-linecap:round; stroke-linejoin:round; }}
.retention-dot {{ fill:#276fb8; stroke:#fff; stroke-width:2; }}
.retention-marker-line {{ stroke:#c44569; stroke-width:1.5; stroke-dasharray:5 5; }}
.retention-marker-dot {{ fill:#c44569; stroke:#fff; stroke-width:2; }}
.retention-marker-label {{ fill:#8b2946; font-size:12px; font-weight:900; paint-order:stroke; stroke:#fff; stroke-width:3px; }}
.price-life-table {{ min-width:1560px; table-layout:fixed; }}
.price-life-table th,.price-life-table td {{ padding:10px 12px; }}
.price-life-table th:nth-child(1) {{ width:130px; }}
.price-life-table th:nth-child(2), .price-life-table th:nth-child(5) {{ width:130px; }}
.price-life-table th:nth-child(3), .price-life-table th:nth-child(6) {{ width:220px; }}
.price-life-table th:nth-child(4), .price-life-table th:nth-child(7) {{ width:270px; }}
.price-life-table th:nth-child(8) {{ width:250px; }}
.price-life-table td:nth-child(8) {{ line-height:1.55; word-break:keep-all; overflow-wrap:break-word; }}
.price-life-table .muted {{ display:block; margin-top:4px; line-height:1.55; }}
.price-cost-table th:nth-child(1) {{ width:120px; }}
.price-products-list {{ display:grid; gap:12px; margin:10px 0 18px; }}
.price-compare-block {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; overflow:hidden; }}
.price-compare-block summary {{ cursor:pointer; list-style:none; padding:13px 16px; display:flex; justify-content:space-between; gap:16px; align-items:center; border-bottom:1px solid var(--border); }}
.price-compare-block summary::-webkit-details-marker {{ display:none; }}
.price-compare-block summary strong {{ color:var(--accent); font-size:16px; }}
.price-compare-block summary span {{ color:var(--text-2); font-size:12px; }}
.price-compare-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; padding:14px; }}
.price-compare-grid section {{ border:1px solid var(--border); border-radius:8px; background:white; padding:12px; }}
.price-compare-grid h4 {{ margin:0 0 10px; color:#6f334c; letter-spacing:.04em; text-transform:uppercase; }}
.price-prod-grid {{ display:grid; grid-template-columns:1fr; gap:10px; }}
.structure-compare-card {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; padding:14px; margin:12px 0 20px; }}
.structure-bars {{ display:grid; gap:10px; margin-bottom:12px; }}
.structure-row {{ display:grid; grid-template-columns:64px minmax(0,1fr) 72px; gap:10px; align-items:center; }}
.structure-row strong {{ color:#20202a; font-size:13px; }}
.structure-row > span:last-child {{ color:var(--text-2); font-size:12px; font-weight:850; text-align:right; }}
.structure-bar {{ height:34px; border:1px solid var(--border); border-radius:999px; overflow:hidden; background:white; display:flex; min-width:0; }}
.structure-segment {{ display:flex; align-items:center; justify-content:center; min-width:3px; color:white; font-size:10px; font-weight:900; white-space:nowrap; overflow:hidden; text-shadow:0 1px 2px rgba(0,0,0,.25); }}
.structure-legend {{ display:flex; flex-wrap:wrap; gap:8px 12px; padding:10px 0 12px; border-top:1px dashed var(--border); border-bottom:1px dashed var(--border); margin-bottom:10px; }}
.structure-legend-item {{ display:inline-flex; align-items:center; gap:6px; color:var(--text-2); font-size:11.5px; font-weight:850; }}
.structure-legend-item i,.structure-dot {{ display:inline-block; width:10px; height:10px; border-radius:999px; flex:0 0 auto; }}
.structure-legend-item em {{ color:var(--text-3); font-style:normal; font-weight:700; }}
.compact-table {{ margin:0; }}
.compact-table th,.compact-table td {{ padding:8px 10px; font-size:12px; }}
.diag-grid {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; }}
.diag {{ border:1px solid var(--border); border-radius:8px; padding:14px; background:#fffafc; }}
.action-list-head {{ display:flex; justify-content:space-between; gap:16px; align-items:flex-end; margin:4px 0 12px; }}
.action-list-head h3 {{ margin:0; }}
.action-list-head p {{ color:var(--text-2); font-size:12px; max-width:560px; }}
.action-table th:nth-child(1) {{ width:84px; }}
.action-table th:nth-child(2) {{ width:190px; }}
.action-table th:nth-child(5) {{ width:140px; }}
.priority-badge {{ display:inline-flex; align-items:center; justify-content:center; min-width:42px; border-radius:999px; padding:4px 9px; font-weight:900; font-size:11px; letter-spacing:.05em; }}
.priority-badge.p0 {{ color:white; background:var(--accent); }}
.priority-badge.p1 {{ color:var(--accent-dark); background:var(--accent-soft); border:1px solid var(--border); }}
.release-timeline {{ position:relative; display:grid; gap:18px; margin:18px 0 24px; padding-left:34px; }}
.release-timeline::before {{ content:""; position:absolute; left:10px; top:8px; bottom:8px; width:4px; border-radius:999px; background:#dfe7f0; }}
.release-item {{ position:relative; display:grid; grid-template-columns:1fr; }}
.release-dot {{ position:absolute; left:-32px; top:22px; width:22px; height:22px; border-radius:50%; background:#8ea1bb; border:7px solid #edf3f8; box-shadow:0 0 0 1px #d5dee9; }}
.release-item:first-child .release-dot {{ background:var(--teal); border-color:#e6f5ef; }}
.release-card {{ border:1px solid #ccd7e4; border-left:6px solid #8ea1bb; border-radius:10px; background:#fff; padding:20px 24px; }}
.release-item:first-child .release-card {{ border-left-color:var(--teal); }}
.release-meta {{ display:flex; align-items:center; flex-wrap:wrap; gap:10px; color:#52657d; font-size:14px; font-weight:750; }}
.release-badge {{ display:inline-flex; align-items:center; border-radius:999px; background:var(--teal); color:white; padding:3px 11px; font-size:12px; font-weight:900; }}
.release-card h3 {{ margin:14px 0 10px; font-size:19px; }}
.release-card ol {{ margin-left:22px; display:grid; gap:8px; font-size:16px; line-height:1.55; }}
.release-card li::marker {{ color:#2c63df; font-weight:950; }}
.release-checklist {{ margin-top:20px; }}
.op-funnel {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; padding:16px; margin:10px 0 18px; }}
.op-funnel-head {{ display:flex; justify-content:space-between; gap:16px; align-items:flex-start; margin-bottom:12px; }}
.op-funnel-head h4 {{ margin:0 0 4px; font-size:16px; color:#20202a; }}
.op-funnel-head p {{ color:var(--text-2); font-size:12px; margin:0; }}
.op-funnel-flow {{ display:grid; grid-template-columns:1fr 28px 1fr 28px 1fr 28px 1fr 28px 1fr 28px 1fr; gap:8px; align-items:stretch; }}
.op-funnel-step {{ border:1px solid var(--border); border-top:5px solid var(--accent); border-radius:8px; background:#fff; padding:12px; min-height:104px; display:flex; flex-direction:column; justify-content:center; }}
.op-funnel-label {{ color:var(--text-2); font-size:12px; font-weight:900; margin-bottom:5px; }}
.op-funnel-value {{ color:#20202a; font-size:23px; line-height:1.1; font-weight:950; font-variant-numeric:tabular-nums; }}
.op-funnel-note {{ color:var(--accent-dark); font-size:11.5px; font-weight:800; margin-top:7px; }}
.op-funnel-arrow {{ display:flex; align-items:center; justify-content:center; color:var(--accent); font-size:24px; font-weight:900; }}
.funnel-grid {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; margin:12px 0 20px; }}
.funnel-card {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; padding:15px; display:grid; gap:10px; }}
.funnel-card-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; }}
.funnel-level {{ font-size:17px; font-weight:900; color:#20202a; }}
.funnel-gap {{ color:var(--accent-dark); background:#fdeef3; border:1px solid var(--border); border-radius:999px; padding:3px 9px; font-size:11px; font-weight:800; max-width:48%; line-height:1.4; }}
.funnel-gap.is-clear {{ color:var(--success); background:var(--success-bg); }}
.funnel-metrics {{ color:var(--text-2); font-size:12px; min-height:20px; }}
.funnel-values {{ display:grid; grid-template-columns:1.25fr .9fr; gap:10px; }}
.funnel-values > div {{ border:1px solid var(--border); border-radius:7px; background:#fff; padding:10px; }}
.funnel-label {{ color:var(--text-3); font-size:11px; font-weight:900; margin-bottom:5px; }}
.funnel-current {{ font-size:14px; font-weight:850; color:#20202a; line-height:1.55; }}
.funnel-mom {{ color:var(--accent-dark); font-size:12.5px; line-height:1.55; font-variant-numeric:tabular-nums; }}
.funnel-advice {{ color:var(--text-2); font-size:12px; line-height:1.55; border-top:1px dashed var(--border); padding-top:9px; }}
.funnel-advice strong {{ color:#20202a; margin-right:8px; }}
.two-col {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; margin:16px 0 20px; }}
.positive-stack {{ display:grid; grid-template-columns:1fr; gap:22px; margin:16px 0 20px; }}
.positive-stack > div {{ overflow:auto; }}
.sub-card {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; padding:14px; }}
.sub-card h4 {{ color:var(--accent-dark); margin:0 0 8px; font-size:15px; }}
.sub-card table {{ margin:0; }}
.sub-card-title-row {{ display:flex; align-items:flex-start; justify-content:space-between; gap:16px; margin-bottom:10px; }}
.sub-card-title-row h4 {{ margin:0 0 4px; }}
.sub-card-title-row p {{ margin:0; color:var(--text-2); font-size:12px; line-height:1.45; }}
.redundant-sku-card {{ margin-top:16px; }}
.inventory-dist {{ display:grid; gap:8px; margin:10px 0 14px; }}
.inventory-dist-row {{ display:grid; grid-template-columns:160px minmax(0,1fr) 160px; gap:12px; align-items:center; }}
.inventory-dist-label {{ color:#20202a; font-size:12.5px; font-weight:900; }}
.inventory-dist-track {{ height:16px; border-radius:999px; background:#f3e4ea; overflow:hidden; }}
.inventory-dist-track span {{ display:block; height:100%; border-radius:999px; background:linear-gradient(90deg,var(--accent),#56c48b); }}
.inventory-dist-meta {{ display:flex; justify-content:flex-end; align-items:baseline; gap:8px; color:var(--text-2); font-variant-numeric:tabular-nums; }}
.inventory-dist-meta strong {{ color:#20202a; font-size:14px; }}
.inventory-dist-meta small {{ color:var(--text-3); font-size:11px; }}
.inventory-filter-row {{ display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin:12px 0 10px; padding:10px 12px; border:1px dashed var(--border); border-radius:8px; background:#fff; }}
.inventory-filter-row label {{ display:inline-flex; align-items:center; gap:8px; color:#20202a; font-size:12px; font-weight:900; }}
.inventory-filter-row select {{ border:1px solid var(--border); border-radius:999px; padding:7px 28px 7px 12px; background:#fffafc; color:var(--accent-dark); font:inherit; font-size:12px; font-weight:850; }}
.inventory-filter-row span {{ color:var(--text-3); font-size:11.5px; line-height:1.45; }}
.inventory-filter-row code {{ color:var(--accent-dark); background:#fff4f8; border:1px solid var(--border); border-radius:5px; padding:1px 4px; }}
.redundancy-reason-tools {{ display:flex; align-items:center; justify-content:flex-start; gap:10px; flex-wrap:wrap; margin:10px 0 12px; padding:10px 12px; border:1px solid var(--border); border-radius:8px; background:#fffafc; }}
.redundancy-reason-tools label {{ display:inline-flex; align-items:center; gap:8px; color:#20202a; font-size:12px; font-weight:900; }}
.redundancy-reason-tools input {{ width:260px; max-width:58vw; border:1px solid var(--border); border-radius:999px; padding:8px 12px; background:white; color:var(--text); font:inherit; font-size:12px; }}
.redundancy-reason-tools input:focus {{ outline:none; box-shadow:0 0 0 2px rgba(196,69,105,.16); }}
.redundancy-reason-tools button {{ border:1px solid var(--accent); border-radius:999px; background:var(--accent); color:white; padding:8px 14px; font:inherit; font-size:12px; font-weight:900; cursor:pointer; }}
.redundancy-reason-tools span {{ color:var(--text-3); font-size:11.5px; }}
.redundancy-reason-list {{ display:flex; flex-wrap:wrap; gap:8px; margin:8px 0 12px; min-height:28px; }}
.redundancy-reason-chip {{ display:inline-flex; align-items:center; gap:7px; border:1px solid var(--border); border-radius:999px; background:white; color:var(--accent-dark); padding:6px 9px 6px 11px; font-size:12px; font-weight:850; }}
.redundancy-reason-chip small {{ color:var(--text-3); font-weight:800; }}
.redundancy-reason-chip button {{ width:18px; height:18px; border:0; border-radius:999px; background:#f4d9e3; color:var(--accent-dark); cursor:pointer; font:inherit; font-size:12px; line-height:18px; padding:0; }}
.redundancy-reason-chip button:hover {{ background:var(--accent); color:white; }}
.inventory-reason-tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:12px 0; }}
.inventory-reason-tab {{ border:1px solid var(--border); background:#fffafc; color:var(--text-2); border-radius:999px; padding:8px 13px; font:inherit; font-weight:850; font-size:12px; cursor:pointer; display:inline-flex; align-items:center; gap:8px; }}
.inventory-reason-tab small {{ color:var(--text-3); font-weight:800; }}
.inventory-reason-tab.active {{ background:var(--accent); color:white; border-color:var(--accent); box-shadow:0 6px 14px rgba(196,69,105,.18); }}
.inventory-reason-tab.active small {{ color:rgba(255,255,255,.82); }}
.inventory-reason-table {{ max-height:420px; }}
.inventory-reason-table table {{ min-width:1460px; table-layout:fixed; }}
.inventory-reason-table th:nth-child(1) {{ width:46px; }}
.inventory-reason-table th:nth-child(2) {{ width:126px; }}
.inventory-reason-table th:nth-child(3) {{ width:180px; }}
.inventory-reason-table th:nth-child(4) {{ width:120px; }}
.inventory-reason-table th:nth-child(10) {{ width:230px; }}
.inventory-reason-table th:nth-child(11) {{ width:260px; }}
.inventory-table-toolbar {{ display:flex; justify-content:space-between; gap:12px; align-items:center; color:var(--text-3); font-size:12px; margin:8px 0; }}
.inventory-table-toolbar strong {{ color:var(--text); }}
.inventory-pagination {{ display:flex; justify-content:flex-end; align-items:center; gap:8px; margin-top:10px; }}
.inventory-pagination button {{ border:1px solid var(--border); border-radius:999px; background:#fffafc; color:var(--accent-dark); font:inherit; font-size:12px; font-weight:850; padding:7px 12px; cursor:pointer; }}
.inventory-pagination button:disabled {{ color:var(--text-3); opacity:.45; cursor:not-allowed; }}
.inventory-pagination .page-chip {{ color:var(--text-2); font-size:12px; font-weight:850; }}
.clearance-action-cell {{ display:grid; gap:6px; min-width:220px; }}
.clearance-action-input {{ width:100%; min-height:52px; resize:vertical; border:1px solid var(--border); border-radius:8px; padding:8px 9px; font:inherit; font-size:12px; line-height:1.4; background:#fffafc; color:var(--text); }}
.clearance-action-input:focus {{ outline:none; box-shadow:0 0 0 2px rgba(196,69,105,.16); background:white; }}
.redundancy-reason-cell {{ display:grid; gap:6px; min-width:190px; position:relative; }}
.redundancy-reason-picker {{ position:relative; }}
.redundancy-reason-trigger {{ width:100%; min-height:38px; border:1px solid var(--border); border-radius:10px; padding:6px 30px 6px 8px; background:#fffafc; color:var(--text); font:inherit; text-align:left; cursor:pointer; display:flex; align-items:center; gap:6px; flex-wrap:wrap; position:relative; }}
.redundancy-reason-trigger::after {{ content:""; position:absolute; right:10px; top:50%; width:0; height:0; border-left:5px solid transparent; border-right:5px solid transparent; border-top:6px solid #7e8997; transform:translateY(-50%); }}
.redundancy-reason-trigger.open {{ background:white; box-shadow:0 0 0 2px rgba(196,69,105,.16); }}
.redundancy-reason-menu {{ display:none; position:fixed; z-index:999; width:min(340px, 82vw); max-height:310px; border:1px solid var(--border); border-radius:12px; background:white; box-shadow:0 16px 36px rgba(35,32,38,.16); overflow:hidden; }}
.redundancy-reason-picker.open .redundancy-reason-menu {{ display:block; }}
.redundancy-reason-search {{ width:100%; border:0; border-bottom:1px solid var(--border); padding:10px 12px; background:white; color:var(--text); font:inherit; font-size:13px; outline:none; }}
.redundancy-reason-option-list {{ max-height:238px; overflow:auto; padding:8px; display:grid; gap:4px; }}
.redundancy-reason-option {{ width:100%; border:0; border-radius:8px; background:transparent; padding:8px 10px; display:flex; align-items:center; justify-content:space-between; gap:10px; cursor:pointer; font:inherit; text-align:left; }}
.redundancy-reason-option:hover,.redundancy-reason-option.selected {{ background:#f7edf2; }}
.reason-pill {{ display:inline-flex; max-width:100%; align-items:center; border-radius:999px; padding:4px 9px; font-size:12px; font-weight:850; color:#384055; background:#e8eefb; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.reason-pill.tone-1 {{ background:#ffe2b8; }}
.reason-pill.tone-2 {{ background:#fff0a8; }}
.reason-pill.tone-3 {{ background:#ccebf4; }}
.reason-pill.tone-4 {{ background:#dbe8ff; }}
.reason-pill.tone-5 {{ background:#ead8fb; }}
.reason-pill.tone-6 {{ background:#dff4e8; }}
.reason-placeholder {{ color:var(--text-3); font-size:12px; }}
.reason-check {{ color:#346cf5; font-weight:950; font-size:18px; line-height:1; min-width:18px; text-align:right; }}
.reason-empty {{ padding:12px; color:var(--text-3); font-size:12px; }}
.clearance-action-controls {{ display:flex; justify-content:flex-end; align-items:center; gap:8px; }}
.clearance-status {{ color:var(--text-3); font-size:10.5px; text-align:right; min-width:70px; }}
.clearance-status.ok {{ color:#23855b; }}
.clearance-status.warn {{ color:#9b6a10; }}
.clearance-status.err {{ color:#a33636; }}
.product-line-panel,.repurchase-interval-panel {{ margin:16px 0 20px; }}
.interval-panel-stack {{ display:grid; grid-template-columns:1fr; gap:14px; }}
.interval-master-table {{ min-width:760px; }}
.interval-row-head {{ display:inline-flex; align-items:center; gap:8px; min-width:130px; }}
.interval-row-toggle,.interval-row-spacer {{ width:24px; height:24px; flex:0 0 24px; }}
.interval-row-toggle {{ display:inline-flex; align-items:center; justify-content:center; border:1px solid var(--border); border-radius:999px; background:#fff4f8; color:var(--accent-dark); font-size:16px; line-height:1; font-weight:950; cursor:pointer; }}
.interval-row-toggle:hover {{ border-color:#dca9bb; background:#fff0f6; }}
.interval-row-toggle[aria-expanded="true"] {{ background:var(--accent); color:white; border-color:var(--accent); }}
.interval-detail-row[hidden] {{ display:none; }}
.interval-detail-row > td {{ padding:0 12px 14px !important; background:#fffafc; border-bottom:1px solid var(--border); }}
.interval-drill-table {{ max-height:320px; margin:0; border:1px dashed var(--border); border-radius:8px; background:white; }}
.interval-breakdown-table {{ min-width:980px; font-size:12px; }}
.interval-breakdown-table th,.interval-breakdown-table td {{ padding:8px 10px; }}
.interval-panel-stack h5 {{ margin:2px 0 -4px; color:var(--text-2); font-size:13px; }}
.interval-breakdown-fold {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; overflow:hidden; }}
.interval-breakdown-fold summary {{ cursor:pointer; list-style:none; display:flex; flex-wrap:wrap; gap:8px 12px; align-items:center; justify-content:space-between; padding:10px 12px; font-size:13px; }}
.interval-breakdown-fold summary::-webkit-details-marker {{ display:none; }}
.interval-breakdown-fold summary span {{ color:var(--text-3); font-size:12px; }}
.interval-breakdown-fold[open] summary {{ border-bottom:1px solid var(--border); background:white; }}
.product-line-drill-row td {{ background:#fffafc; padding:0 12px 14px; border-bottom:1px solid var(--border); }}
.product-line-drill {{ border:1px dashed var(--border); border-radius:8px; background:white; overflow:hidden; }}
.product-line-drill summary {{ cursor:pointer; list-style:none; padding:10px 12px; color:var(--accent-dark); font-size:12px; font-weight:900; }}
.product-line-drill summary::-webkit-details-marker {{ display:none; }}
.compact-drill-table {{ max-height:360px; margin:0; border:0; border-top:1px solid var(--border); border-radius:0; }}
.compact-drill-table table {{ font-size:12px; min-width:760px; }}
.voc-text {{ max-width:520px; color:var(--text-2); line-height:1.45; }}
.keyword-scope-grid {{ align-items:start; }}
.keyword-scope-grid .sub-card {{ overflow:auto; }}
.keyword-scope-grid table {{ min-width:620px; }}
.keyword-dimension-block > .keyword-scope-grid {{ padding:14px; }}
.keyword-dimension-block summary span {{ font-size:13px; }}
.keyword-dimension-block .search-share-hit {{ color:#0b7d55; font-weight:900; }}
.empty-note {{ color:var(--text-3); font-style:italic; }}
.overview-signal {{ margin:18px 0 4px; }}
.note-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; margin:12px 0 14px; }}
.note {{ border:1px solid var(--border); border-radius:7px; background:#fffafc; padding:13px 14px; }}
.note.good {{ background:#edf8f1; border-color:#b9dfc6; }}
.note.risk {{ background:#fff3f7; border-color:#e8c2d1; }}
.note strong {{ display:block; font-size:14px; margin-bottom:6px; color:#20202a; }}
.note p {{ color:var(--text-2); font-size:12px; line-height:1.55; margin:0; }}
.trend-panel {{ border:1px solid var(--border); border-radius:8px; background:white; padding:16px; margin-top:12px; }}
.trend-head {{ display:flex; justify-content:space-between; gap:18px; align-items:flex-start; margin-bottom:6px; }}
.trend-head h3 {{ margin:0 0 6px; }}
.trend-head p {{ color:var(--text-2); font-size:12.5px; }}
.trend-head > span {{ white-space:nowrap; color:#2f7a4f; background:#eef8f2; border-radius:999px; padding:6px 10px; font-weight:800; font-size:11px; }}
.chart-svg {{ display:block; width:100%; height:auto; }}
.grid line {{ stroke:var(--line); stroke-width:1; }}
.grid text, .axis-labels text, .legend text, .right-axis text, .axis-title {{ fill:#6f7d90; font-size:12px; }}
.series {{ fill:none; stroke-width:4; stroke-linecap:round; stroke-linejoin:round; }}
.series.total {{ stroke:var(--teal); }}
.series.bt {{ stroke:var(--coral); }}
.dot.total {{ fill:var(--teal); }}
.dot.bt {{ fill:var(--coral); }}
.share-bar {{ fill:var(--amber); opacity:.3; }}
.legend-bar {{ opacity:.55; }}
.series-halo {{ fill:none; stroke:#fff; stroke-width:9; stroke-linecap:round; stroke-linejoin:round; opacity:.85; }}
.stack-bar-segment {{ opacity:.42; stroke:#fff; stroke-width:.7; }}
.line-value-label {{ font-size:9px; font-weight:850; paint-order:stroke; stroke:#fff; stroke-width:3px; stroke-linejoin:round; }}
.line-value-label.total-label {{ fill:var(--teal); }}
.line-value-label.bt-label {{ fill:var(--coral); }}
.bar-value-label {{ font-size:8.5px; font-weight:900; fill:#35465d; paint-order:stroke; stroke:#fff; stroke-width:2px; stroke-linejoin:round; pointer-events:none; }}
.bar-total-label {{ font-size:9px; font-weight:900; fill:#59697f; paint-order:stroke; stroke:#fff; stroke-width:2px; stroke-linejoin:round; }}
.combo-top-panel {{ margin-top:12px; }}
.combo-top-actions {{ display:flex; justify-content:space-between; align-items:flex-start; gap:16px; padding:14px 16px; border:1px solid var(--border); border-radius:8px; background:#fff7fa; margin-bottom:14px; }}
.combo-top-actions h3 {{ margin:0 0 4px; }}
.combo-top-actions p {{ color:var(--text-2); font-size:12px; }}
.download-btn {{ display:inline-flex; align-items:center; justify-content:center; border:1px solid #42c885; border-radius:999px; padding:9px 14px; background:#e9f8f0; color:#258656; text-decoration:none; font-weight:900; white-space:nowrap; }}
.keyword-rule-panel {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; padding:14px 16px; margin:8px 0 18px; }}
.rule-actions {{ display:flex; justify-content:space-between; gap:16px; align-items:flex-start; margin-bottom:10px; }}
.rule-actions h4 {{ margin:0 0 4px; color:var(--accent-dark); font-size:16px; }}
.rule-actions p {{ margin:0; color:var(--text-2); font-size:12.5px; line-height:1.5; }}
.rule-table {{ margin:8px 0 8px; table-layout:fixed; }}
.rule-table th:nth-child(1) {{ width:250px; }}
.rule-table th:nth-child(2) {{ width:140px; }}
.rule-table th:nth-child(4) {{ width:280px; }}
.rule-terms {{ color:var(--text-2); line-height:1.55; word-break:break-word; }}
.combo-tabs {{ display:flex; gap:8px; overflow-x:auto; padding:2px 2px 10px; margin:0 0 10px; scrollbar-width:thin; }}
.combo-tab {{ border:1px solid var(--border); background:#fffafc; color:var(--text-2); border-radius:999px; padding:8px 13px; font:inherit; font-weight:800; cursor:pointer; display:inline-flex; align-items:center; gap:8px; white-space:nowrap; }}
.combo-tab small {{ color:var(--text-3); font-weight:700; }}
.combo-tab.active {{ background:var(--accent); color:white; border-color:var(--accent); box-shadow:0 6px 14px rgba(196,69,105,.18); }}
.combo-tab.active small {{ color:rgba(255,255,255,.82); }}
.combo-tab-panel {{ display:none; }}
.combo-tab-panel.active {{ display:block; }}
.combo-segment-block {{ border:1px solid var(--border); border-radius:8px; background:#fffafc; padding:14px; margin:14px 0; }}
.combo-seg-head {{ display:flex; justify-content:space-between; gap:14px; align-items:baseline; border-bottom:1px solid var(--border); padding-bottom:8px; margin-bottom:10px; }}
.combo-seg-head h3 {{ margin:0; }}
.combo-seg-head span {{ color:var(--accent-dark); font-weight:800; font-size:12px; }}
.combo-top-wrap {{ overflow:auto; max-height:calc(100vh - 124px); border:1px solid var(--border); border-radius:8px; background:white; }}
.combo-top-table {{ min-width:1320px; margin:0; table-layout:fixed; }}
.combo-top-table th, .combo-top-table td {{ padding:8px 8px; font-size:11.5px; }}
.combo-top-table th:nth-child(1) {{ width:42px; }}
.combo-top-table th:nth-child(2) {{ width:82px; }} .combo-top-table th:nth-child(3) {{ width:112px; }}
.combo-top-table th:nth-child(4) {{ width:118px; }} .combo-top-table th:nth-child(5) {{ width:88px; }}
.combo-top-table th:nth-child(6) {{ width:80px; }}
.combo-top-table th:nth-child(7), .combo-top-table th:nth-child(8), .combo-top-table th:nth-child(9), .combo-top-table th:nth-child(10) {{ width:86px; }}
.combo-top-table th:nth-child(11), .combo-top-table th:nth-child(12) {{ width:220px; }}
.combo-top-table tr.supplemental-row td {{ background:#fff8fb; }}
.combo-top-table tr.supplemental-row td:first-child {{ color:var(--accent); font-weight:900; }}
.combo-products {{ display:grid; gap:4px; }}
.combo-products span {{ display:block; border:1px solid #f0d5df; border-radius:6px; padding:5px 6px; background:#fff; line-height:1.35; }}
.combo-products strong {{ display:block; color:var(--accent-dark); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.dim-scroll-hint {{ margin:12px 0 14px; padding:10px 12px; border:1px dashed var(--border); border-radius:8px; background:#fff7fa; color:var(--text-2); font-size:12px; }}
.dim-grid-wrap {{ width:100%; overflow:auto; max-height:calc(100vh - 124px); border:1px solid var(--border); border-radius:8px; background:white; }}
.dim-list-enum {{ min-width:3200px; margin:0; font-size:11px; }}
.dim-list-enum th, .dim-list-enum td {{ padding:7px 8px; border-color:#edd7df; }}
.dim-list-enum thead th {{ position:sticky; z-index:7; box-shadow:0 1px 0 var(--line); }}
.dim-list-enum thead tr:nth-child(1) th {{ top:0; z-index:10; }}
.dim-list-enum thead tr:nth-child(2) th {{ top:34px; z-index:9; }}
.dim-list-enum thead tr:nth-child(3) th {{ top:68px; z-index:8; }}
.enum-dim-h, .enum-val-h, .enum-list-h {{ background:#fdebf2; color:#73314a; }}
.bt-head {{ background:#eef7f1; color:#2f7a4f; text-align:center; }}
.comp-head {{ background:#fff1e6; color:#9a5a24; text-align:center; }}
.enum-dim-cell {{ width:105px; font-size:12px; color:#341d28; background:#fff4f8; }}
.enum-dim-cell span {{ color:var(--text-3); font-size:10px; }}
.enum-val-cell {{ width:150px; font-size:12px; background:#fffafc; }}
.enum-list-cell {{ width:112px; color:#6e5963; background:#fff; }}
.enum-list-active {{ background:#fde6ee; color:#7a3550; font-weight:800; }}
.enum-list-empty {{ background:#fff; color:#d2bdc6; }}
.seg-a {{ border-left-color:#c44569; }} .seg-b {{ border-left-color:#d78b45; }} .seg-c {{ border-left-color:#9470c9; }}
.seg-d {{ border-left-color:#b1392d; }} .seg-e {{ border-left-color:#2f7a4f; }} .seg-f {{ border-left-color:#286fb4; }}
.dim-img-cell {{ width:54px; text-align:center; }}
.dim-thumb {{ width:46px; height:46px; object-fit:contain; border:1px solid var(--border); border-radius:6px; background:#fff; }}
.dim-img-cell.image-failed::after {{ content:"无图"; color:var(--text-3); }}
.dim-title {{ width:190px; max-width:190px; line-height:1.32; color:#2d2930; }}
.enum-subhead th {{ font-size:10px; color:#6f6470; }}
@media (max-width:1100px) {{ .app {{ display:block; }} .sidebar {{ position:relative; width:auto; height:auto; }} .kpi-grid,.kpi-grid.compact,.inventory-kpi-grid,.diag-grid,.prod-grid,.life-grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} .price-compare-grid,.two-col,.funnel-grid {{ grid-template-columns:1fr; }} .op-funnel-flow {{ grid-template-columns:1fr; }} .op-funnel-arrow {{ transform:rotate(90deg); min-height:18px; }} }}
@media (max-width:720px) {{ .pages {{ padding:18px; }} .page {{ padding:20px; }} .kpi-grid,.kpi-grid.compact,.inventory-kpi-grid,.diag-grid,.prod-grid,.life-grid,.two-col,.funnel-grid {{ grid-template-columns:1fr; }} .funnel-values {{ grid-template-columns:1fr; }} .op-funnel-flow {{ grid-template-columns:1fr; }} .price-compare-block summary {{ align-items:flex-start; flex-direction:column; }} }}
</style>
</head>
<body>
<div class="app">
  <aside class="sidebar">
    <button type="button" class="sidebar-toggle" aria-label="收起目录" title="收起/展开目录">‹</button>
    <div class="brand"><div class="brand-name">彩胶品线月度报告</div><div class="brand-sub">Color Gel Polish · v8 aligned</div></div>
    <nav class="nav">{nav_html()}</nav>
  </aside>
  <main class="main">
    <header class="topbar">
      <div class="breadcrumb"><span>彩胶品线月度报告</span><span class="sep">›</span><span class="current" id="crumb-current">问题共识</span></div>
      <div class="topbar-meta"><span><span class="label">期间</span><span class="val">{esc(latest_month)}</span></span><span><span class="label">数据</span><span class="val">SQLite + 标准化表</span></span></div>
    </header>
    <div class="main-inner"><div class="pages">{pages}</div></div>
  </main>
</div>
<script>
const items = Array.from(document.querySelectorAll('.nav-item'));
const pages = Array.from(document.querySelectorAll('.page'));
const crumb = document.getElementById('crumb-current');
const sidebar = document.querySelector('.sidebar');
const app = document.querySelector('.app');
const sidebarToggle = document.querySelector('.sidebar-toggle');
const navCollapsedKey = 'bt-color-gel-template-v8:nav-collapsed';

function syncSidebarToggleLabel() {{
  if (!sidebarToggle || !app) return;
  const collapsed = app.classList.contains('nav-collapsed');
  sidebarToggle.textContent = collapsed ? '›' : '‹';
  sidebarToggle.setAttribute('aria-label', collapsed ? '展开目录' : '收起目录');
  sidebarToggle.setAttribute('title', collapsed ? '展开目录' : '收起目录');
}}

if (app && localStorage.getItem(navCollapsedKey) === '1') {{
  app.classList.add('nav-collapsed');
}}
syncSidebarToggleLabel();

if (sidebarToggle && app) {{
  sidebarToggle.addEventListener('click', () => {{
    app.classList.toggle('nav-collapsed');
    localStorage.setItem(navCollapsedKey, app.classList.contains('nav-collapsed') ? '1' : '0');
    syncSidebarToggleLabel();
    syncActiveByScroll();
  }});
}}

function labelFromItem(item) {{
  return item.textContent.replace(/^\\s*\\S+\\s*/, '').trim();
}}

function isNumericLikeText(text) {{
  const s = (text || '').replace(/\\s+/g, ' ').trim();
  if (!s || s === '-') return false;
  if (/[A-Za-z]{{3,}}/.test(s.replace(/SKU|ASP|YoY|MoM|BT|FBA|TACoS|ACOS|CVR|CTR|CPC|ROAS|ASIN/gi, ''))) return false;
  return /[\\d]/.test(s) && /^[+$\\-\\s$¥€£\\d,.%/KMBkmbpp个件次星]+$/.test(s.replace(/SKU|ASP|YoY|MoM|BT|FBA|TACoS|ACOS|CVR|CTR|CPC|ROAS|ASIN/gi, ''));
}}

function alignNumericTableHeaders() {{
  document.querySelectorAll('table').forEach(table => {{
    const headerRow = table.querySelector('thead tr:last-child');
    if (!headerRow) return;
    const headers = Array.from(headerRow.children).filter(cell => cell.tagName === 'TH');
    if (!headers.length) return;
    const rows = Array.from(table.querySelectorAll('tbody tr')).filter(row => row.children.length === headers.length);
    if (!rows.length) return;
    headers.forEach((header, index) => {{
      const cells = rows.map(row => row.children[index]).filter(Boolean);
      if (!cells.length) return;
      const numericCells = cells.filter(cell => cell.classList.contains('num') || isNumericLikeText(cell.textContent));
      if (numericCells.length / cells.length >= 0.55) {{
        header.classList.add('num-head');
      }}
    }});
  }});
}}

function setActive(id) {{
  let active = null;
  items.forEach(item => {{
    const isActive = item.dataset.target === id;
    item.classList.toggle('active', isActive);
    if (isActive) active = item;
  }});
  if (active && crumb) crumb.textContent = labelFromItem(active);
  if (active && sidebar) {{
    const itemTop = active.offsetTop;
    const itemBottom = itemTop + active.offsetHeight;
    const viewTop = sidebar.scrollTop;
    const viewBottom = viewTop + sidebar.clientHeight;
    if (itemTop < viewTop + 48 || itemBottom > viewBottom - 48) {{
      sidebar.scrollTo({{ top: Math.max(itemTop - 120, 0), behavior: 'smooth' }});
    }}
  }}
}}

function currentSectionId() {{
  const topbar = document.querySelector('.topbar');
  const offset = (topbar ? topbar.offsetHeight : 0) + 36;
  const probeY = window.scrollY + offset;
  let current = pages[0] ? pages[0].id : null;
  for (const page of pages) {{
    const top = page.getBoundingClientRect().top + window.scrollY;
    if (top <= probeY) current = page.id;
    else break;
  }}
  return current;
}}

let ticking = false;
function syncActiveByScroll() {{
  if (ticking) return;
  ticking = true;
  window.requestAnimationFrame(() => {{
    const id = currentSectionId();
    if (id) setActive(id);
    ticking = false;
  }});
}}

items.forEach(item => item.addEventListener('click', () => {{
  const target = document.getElementById(item.dataset.target);
  if (target) {{
    setActive(item.dataset.target);
    target.scrollIntoView({{behavior:'smooth', block:'start'}});
    history.replaceState(null, '', `#${{item.dataset.target}}`);
  }}
}}));

document.querySelectorAll('.combo-top-panel').forEach(panel => {{
  const comboTabs = Array.from(panel.querySelectorAll('[data-combo-tab]'));
  const comboPanels = Array.from(panel.querySelectorAll('[data-combo-panel]'));
  comboTabs.forEach(tab => tab.addEventListener('click', () => {{
    const targetId = tab.dataset.comboTab;
    comboTabs.forEach(item => item.classList.toggle('active', item === tab));
    comboPanels.forEach(item => item.classList.toggle('active', item.dataset.comboPanel === targetId));
  }}));
}});

document.querySelectorAll('.matrix-tab-block').forEach(block => {{
  const matrixTabs = Array.from(block.querySelectorAll('[data-matrix-tab]'));
  const matrixPanels = Array.from(block.querySelectorAll('[data-matrix-panel]'));
  matrixTabs.forEach(tab => tab.addEventListener('click', () => {{
    const targetId = tab.dataset.matrixTab;
    matrixTabs.forEach(item => item.classList.toggle('active', item === tab));
    matrixPanels.forEach(item => item.classList.toggle('active', item.dataset.matrixPanel === targetId));
  }}));
}});

document.querySelectorAll('.redundant-sku-card').forEach(block => {{
  const dataNode = block.querySelector('[data-inventory-rows]');
  if (!dataNode) return;
  let rows = [];
  try {{ rows = JSON.parse(dataNode.textContent || '[]'); }} catch (err) {{ rows = []; }}
  const groupOrder = ['近30日无销量', '预计消耗超过365天', '预计消耗超过180天', '预计消耗超过90天', '周转正常'];
  const pageSize = 10;
  const distNode = block.querySelector('[data-inventory-dist]');
  const tabsNode = block.querySelector('[data-inventory-reason-tabs]');
  const bodyNode = block.querySelector('[data-inventory-table-body]');
  const paginationNode = block.querySelector('[data-inventory-pagination]');
  const summaryNode = block.querySelector('[data-inventory-summary]');
  const pageInfoNode = block.querySelector('[data-inventory-page-info]');
  const seasonFilter = block.querySelector('[data-inventory-season-filter]');
  const lineMajorFilter = block.querySelector('[data-inventory-line-major-filter]');
  const lineDetailFilter = block.querySelector('[data-inventory-line-detail-filter]');
  const redundancyReasonFilter = block.querySelector('[data-inventory-redundancy-reason-filter]');
  const reasonOptionInput = block.querySelector('[data-redundancy-reason-new]');
  const reasonOptionAdd = block.querySelector('[data-redundancy-reason-add]');
  const reasonOptionStatus = block.querySelector('[data-redundancy-reason-add-status]');
  const reasonOptionList = block.querySelector('[data-redundancy-reason-list]');
  const reportMonth = block.dataset.inventoryMonth || '2026-04';
  const clearanceApiBase = (window.__CLEARANCE_ACTION_API_BASE__ || localStorage.getItem('bt_color_gel_clearance_api_base') || '').replace(/[/]$/, '');
  const clearanceStorageKey = `bt-color-gel-clearance-actions:${{reportMonth}}`;
  const redundancyReasonOptionsKey = `bt-color-gel-redundancy-reason-options:${{reportMonth}}`;
  const clearanceAuthorKey = 'bt-color-gel-clearance-author';
  const remoteClearanceEnabled = ['http:', 'https:'].includes(window.location.protocol);
  const clearanceAutoSaveTimers = new Map();
  const redundancyReasonAutoSaveTimers = new Map();
  let customReasonOptions = [];
  let activeReason = groupOrder.find(reason => rows.some(row => row.reason === reason)) || (rows[0] ? rows[0].reason : '');
  let page = 1;

  const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, ch => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[ch]));
  const formatInt = value => Number(value || 0).toLocaleString('en-US', {{maximumFractionDigits:0}});
  const formatNum = (value, digits = 2) => Number(value || 0).toLocaleString('en-US', {{minimumFractionDigits:digits, maximumFractionDigits:digits}});
  const formatPct = value => Number.isFinite(value) ? `${{value.toFixed(2)}}%` : '-';
  const formatMoneyShort = value => {{
    const n = Number(value || 0);
    if (Math.abs(n) >= 1000000) return `$${{(n / 1000000).toFixed(2)}}M`;
    if (Math.abs(n) >= 1000) return `$${{(n / 1000).toFixed(1)}}K`;
    return `$${{n.toFixed(2)}}`;
  }};
  const selectedSeason = () => seasonFilter ? seasonFilter.value : '全部';
  const selectedLineMajor = () => lineMajorFilter ? lineMajorFilter.value : '全部';
  const selectedLineDetail = () => lineDetailFilter ? lineDetailFilter.value : '全部';
  const selectedRedundancyReason = () => redundancyReasonFilter ? redundancyReasonFilter.value : '全部';
  const baseRows = () => rows.filter(row =>
    (selectedSeason() === '全部' || row.season === selectedSeason()) &&
    (selectedLineMajor() === '全部' || row.lineMajor === selectedLineMajor()) &&
    (selectedLineDetail() === '全部' || row.lineDetail === selectedLineDetail()) &&
    (selectedRedundancyReason() === '全部' ||
      (selectedRedundancyReason() === '未选择' && parseReasonList(row.redundancyReason).length === 0) ||
      parseReasonList(row.redundancyReason).includes(selectedRedundancyReason()))
  );
  const orderedReasons = base => {{
    const set = new Set(base.map(row => row.reason || '未分组'));
    return groupOrder.filter(reason => set.has(reason)).concat(Array.from(set).filter(reason => !groupOrder.includes(reason)).sort());
  }};
  const sortRows = list => list.slice().sort((a, b) => {{
    const ga = groupOrder.includes(a.reason) ? groupOrder.indexOf(a.reason) : 99;
    const gb = groupOrder.includes(b.reason) ? groupOrder.indexOf(b.reason) : 99;
    if (ga !== gb) return ga - gb;
    if ((b.daysSort || 0) !== (a.daysSort || 0)) return (b.daysSort || 0) - (a.daysSort || 0);
    if ((b.inventory || 0) !== (a.inventory || 0)) return (b.inventory || 0) - (a.inventory || 0);
    return (b.sales30 || 0) - (a.sales30 || 0);
  }});

  function normalizeReasonOption(value) {{
    return String(value || '').replace(/[\\u0000-\\u001f]/g, '').trim().slice(0, 80);
  }}

  function parseReasonList(value) {{
    return Array.from(new Set(String(value || '')
      .split(/[;,；，|]/)
      .map(normalizeReasonOption)
      .filter(Boolean)));
  }}

  function stringifyReasonList(values) {{
    return parseReasonList(Array.isArray(values) ? values.join('；') : values).join('；');
  }}

  function flattenReasonOptions(options) {{
    return (options || []).flatMap(option => parseReasonList(option));
  }}

  function selectedReasonLabel(value) {{
    const list = parseReasonList(value);
    return list.length ? `已选 ${{list.length}} 项` : '选择后自动保存';
  }}

  function loadLocalReasonOptions() {{
    try {{
      const data = JSON.parse(localStorage.getItem(redundancyReasonOptionsKey) || '[]');
      return Array.isArray(data) ? data.map(normalizeReasonOption).filter(Boolean) : [];
    }} catch (error) {{
      return [];
    }}
  }}

  function saveLocalReasonOptions(options) {{
    const clean = Array.from(new Set(flattenReasonOptions(options)));
    localStorage.setItem(redundancyReasonOptionsKey, JSON.stringify(clean));
    customReasonOptions = clean;
    return clean;
  }}

  function mergeReasonOptions(options) {{
    return saveLocalReasonOptions([...(customReasonOptions || []), ...flattenReasonOptions(options)]);
  }}

  function reasonOptions() {{
    const set = new Set();
    customReasonOptions.forEach(option => set.add(option));
    return Array.from(set).sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'));
  }}

  function reasonTone(option) {{
    const text = String(option || '');
    let hash = 0;
    for (let i = 0; i < text.length; i += 1) {{
      hash = ((hash * 31) + text.charCodeAt(i)) >>> 0;
    }}
    return `tone-${{(hash % 6) + 1}}`;
  }}

  function reasonPill(option) {{
    return `<span class="reason-pill ${{reasonTone(option)}}">${{escapeHtml(option)}}</span>`;
  }}

  function renderReasonSelected(selected) {{
    const values = parseReasonList(selected);
    if (!values.length) return '<span class="reason-placeholder">选择原因</span>';
    return values.map(reasonPill).join('');
  }}

  function renderReasonOptionRows(selected, query = '') {{
    const selectedSet = new Set(parseReasonList(selected));
    const options = reasonOptions();
    selectedSet.forEach(value => {{ if (!options.includes(value)) options.push(value); }});
    const q = String(query || '').trim().toLowerCase();
    const filtered = q ? options.filter(option => option.toLowerCase().includes(q)) : options;
    if (!filtered.length) return '<div class="reason-empty">没有匹配选项。可先在上方原因字典新增。</div>';
    return filtered.map(option => {{
      const selectedClass = selectedSet.has(option) ? ' selected' : '';
      const checked = selectedSet.has(option) ? '✓' : '';
      return `<button type="button" class="redundancy-reason-option${{selectedClass}}" data-redundancy-reason-option="${{escapeHtml(option)}}">${{reasonPill(option)}}<span class="reason-check">${{checked}}</span></button>`;
    }}).join('');
  }}

  function setReasonOptionStatus(message, cls = '') {{
    if (!reasonOptionStatus) return;
    reasonOptionStatus.textContent = message;
    reasonOptionStatus.className = cls ? `clearance-status ${{cls}}` : '';
  }}

  function renderReasonDictionary() {{
    const options = reasonOptions();
    if (reasonOptionList) {{
      reasonOptionList.innerHTML = options.length
        ? options.map(option => {{
            const used = rows.filter(row => parseReasonList(row.redundancyReason).includes(option)).length;
            return `<span class="redundancy-reason-chip">${{escapeHtml(option)}} <small>${{formatInt(used)}}</small><button type="button" title="从字典移除" data-redundancy-reason-delete="${{escapeHtml(option)}}">×</button></span>`;
          }}).join('')
        : '<span class="empty-note">暂无人工原因。先新增原因，再在 ASIN 明细里多选。</span>';
      reasonOptionList.querySelectorAll('[data-redundancy-reason-delete]').forEach(button => {{
        button.addEventListener('click', () => deleteReasonOption(button.dataset.redundancyReasonDelete || ''));
      }});
    }}
    if (redundancyReasonFilter) {{
      const current = selectedRedundancyReason();
      const optionHtml = ['全部', '未选择'].concat(options).map(option => {{
        const count = option === '全部'
          ? rows.length
          : option === '未选择'
            ? rows.filter(row => parseReasonList(row.redundancyReason).length === 0).length
            : rows.filter(row => parseReasonList(row.redundancyReason).includes(option)).length;
        return `<option value="${{escapeHtml(option)}}"${{option === current ? ' selected' : ''}}>${{escapeHtml(option)}}（${{formatInt(count)}}）</option>`;
      }}).join('');
      redundancyReasonFilter.innerHTML = optionHtml;
      if (!Array.from(redundancyReasonFilter.options).some(option => option.value === current)) redundancyReasonFilter.value = '全部';
    }}
  }}

  function loadLocalClearanceActions() {{
    try {{
      const data = JSON.parse(localStorage.getItem(clearanceStorageKey) || '{{}}');
      return data && typeof data === 'object' && !Array.isArray(data) ? data : {{}};
    }} catch (error) {{
      return {{}};
    }}
  }}

  function saveLocalClearanceAction(payload) {{
    const data = loadLocalClearanceActions();
    const previous = data[payload.asin] || {{}};
    const history = Array.isArray(previous.history) ? previous.history.slice(-29) : [];
    if (previous.asin) {{
      history.push({{
        redundancy_reason: previous.redundancy_reason || '',
        clearance_action: previous.clearance_action || '',
        reviewer: previous.reviewer || '',
        updated_at: previous.updated_at || null,
        revision: Number(previous.revision || 0)
      }});
    }}
    const row = {{
      ...previous,
      ...payload,
      updated_at: new Date().toLocaleString('zh-CN', {{hour12:false}}),
      revision: Number(previous.revision || 0) + 1,
      history
    }};
    data[payload.asin] = row;
    localStorage.setItem(clearanceStorageKey, JSON.stringify(data));
    return row;
  }}

  function applyClearanceActions(actions) {{
    if (!actions || typeof actions !== 'object') return;
    rows.forEach(row => {{
      const saved = row.asin ? actions[row.asin] : null;
      if (!saved || typeof saved !== 'object') return;
      if (typeof saved.redundancy_reason === 'string') row.redundancyReason = saved.redundancy_reason;
      if (typeof saved.clearance_action === 'string') row.action = saved.clearance_action;
      row.actionUpdatedAt = saved.updated_at || '';
      row.actionReviewer = saved.reviewer || '';
      row.actionRevision = Number(saved.revision || 0);
    }});
  }}

  async function loadRemoteClearanceActions() {{
    if (!remoteClearanceEnabled || !reportMonth) return;
    try {{
      const res = await fetch(`${{clearanceApiBase}}/api/clearance-actions?month=${{encodeURIComponent(reportMonth)}}`);
      if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
      const data = await res.json();
      mergeReasonOptions(data.reason_options || []);
      applyClearanceActions(data.actions || {{}});
      render();
    }} catch (error) {{
      console.warn('clearance action sync load failed', error);
    }}
  }}

  function clearanceReviewer() {{
    let name = localStorage.getItem(clearanceAuthorKey) || localStorage.getItem('bt-color-gel-manual-author') || '';
    name = String(name || '').trim();
    return name || '匿名';
  }}

  function setClearanceStatus(cell, message, cls = '') {{
    const status = cell ? cell.querySelector('[data-clearance-status]') : null;
    if (!status) return;
    status.textContent = message;
    status.className = `clearance-status ${{cls}}`.trim();
  }}

  async function saveClearanceAction(row, value, cell) {{
    if (!row || !row.asin) return;
    const actionText = String(value || '').trim();
    const payload = {{
      report_month: reportMonth,
      asin: row.asin,
      sku: row.sku || '',
      line: row.line || '',
      season: row.season || '',
      reason: row.reason || '',
      redundancy_reason: row.redundancyReason || '',
      clearance_action: actionText,
      reviewer: clearanceReviewer()
    }};
    setClearanceStatus(cell, '自动保存中...', 'warn');
    if (remoteClearanceEnabled) {{
      try {{
        const res = await fetch(`${{clearanceApiBase}}/api/clearance-actions`, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify(payload)
        }});
        if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
        const data = await res.json();
        row.action = data.clearance_action || '';
        row.actionUpdatedAt = data.updated_at || '';
        row.actionReviewer = data.reviewer || '';
        row.actionRevision = Number(data.revision || 0);
        saveLocalClearanceAction(data);
        setClearanceStatus(cell, '已自动保存', 'ok');
        return;
      }} catch (error) {{
        console.warn('clearance action remote save failed', error);
      }}
    }}
    const saved = saveLocalClearanceAction(payload);
    row.action = saved.clearance_action || '';
    row.actionUpdatedAt = saved.updated_at || '';
    row.actionReviewer = saved.reviewer || '';
    row.actionRevision = Number(saved.revision || 0);
    setClearanceStatus(cell, remoteClearanceEnabled ? '本地暂存' : '已本地保存', remoteClearanceEnabled ? 'warn' : 'ok');
  }}

  function scheduleClearanceAutoSave(row, input, cell) {{
    if (!row || !row.asin || !input || !cell) return;
    const asin = row.asin;
    window.clearTimeout(clearanceAutoSaveTimers.get(asin));
    setClearanceStatus(cell, '输入中...', 'warn');
    clearanceAutoSaveTimers.set(asin, window.setTimeout(async () => {{
      await saveClearanceAction(row, input.value, cell);
      clearanceAutoSaveTimers.delete(asin);
    }}, 700));
  }}

  function setRedundancyReasonStatus(cell, message, cls = '') {{
    const status = cell ? cell.querySelector('[data-redundancy-reason-status]') : null;
    if (!status) return;
    status.textContent = message;
    status.className = `clearance-status ${{cls}}`.trim();
  }}

  async function saveRedundancyReason(row, value, cell) {{
    if (!row || !row.asin) return;
    const reasonText = stringifyReasonList(value);
    row.redundancyReason = reasonText;
    const payload = {{
      report_month: reportMonth,
      asin: row.asin,
      sku: row.sku || '',
      line: row.line || '',
      season: row.season || '',
      reason: row.reason || '',
      redundancy_reason: reasonText,
      clearance_action: row.action && row.action !== '待运营填写' ? row.action : '',
      reviewer: clearanceReviewer()
    }};
    setRedundancyReasonStatus(cell, '自动保存中...', 'warn');
    if (remoteClearanceEnabled) {{
      try {{
        const res = await fetch(`${{clearanceApiBase}}/api/clearance-actions`, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify(payload)
        }});
        if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
        const data = await res.json();
        row.redundancyReason = data.redundancy_reason || '';
        row.action = data.clearance_action || '';
        row.actionUpdatedAt = data.updated_at || '';
        row.actionReviewer = data.reviewer || '';
        row.actionRevision = Number(data.revision || 0);
        if (row.redundancyReason) mergeReasonOptions(parseReasonList(row.redundancyReason));
        saveLocalClearanceAction(data);
        setRedundancyReasonStatus(cell, '已自动保存', 'ok');
        return;
      }} catch (error) {{
        console.warn('redundancy reason remote save failed', error);
      }}
    }}
    const saved = saveLocalClearanceAction(payload);
    row.redundancyReason = saved.redundancy_reason || reasonText;
    row.action = saved.clearance_action || row.action || '';
    row.actionUpdatedAt = saved.updated_at || '';
    row.actionReviewer = saved.reviewer || '';
    row.actionRevision = Number(saved.revision || 0);
    if (row.redundancyReason) mergeReasonOptions(parseReasonList(row.redundancyReason));
    setRedundancyReasonStatus(cell, remoteClearanceEnabled ? '本地暂存' : '已本地保存', remoteClearanceEnabled ? 'warn' : 'ok');
  }}

  function scheduleRedundancyReasonAutoSave(row, values, cell) {{
    if (!row || !row.asin || !cell) return;
    const asin = row.asin;
    window.clearTimeout(redundancyReasonAutoSaveTimers.get(asin));
    setRedundancyReasonStatus(cell, '选择中...', 'warn');
    redundancyReasonAutoSaveTimers.set(asin, window.setTimeout(async () => {{
      await saveRedundancyReason(row, values, cell);
      redundancyReasonAutoSaveTimers.delete(asin);
      render();
    }}, 250));
  }}

  function closeReasonPickers(except = null) {{
    block.querySelectorAll('[data-redundancy-reason-picker]').forEach(picker => {{
      if (except && picker === except) return;
      picker.classList.remove('open');
      const trigger = picker.querySelector('[data-redundancy-reason-trigger]');
      if (trigger) trigger.classList.remove('open');
    }});
  }}

  function updateReasonPicker(picker, row, query = '') {{
    if (!picker || !row) return;
    const trigger = picker.querySelector('[data-redundancy-reason-trigger]');
    const list = picker.querySelector('[data-redundancy-reason-option-list]');
    const selected = row.redundancyReason || '';
    if (trigger) trigger.innerHTML = renderReasonSelected(selected);
    if (!list) return;
    list.innerHTML = renderReasonOptionRows(selected, query);
    list.querySelectorAll('[data-redundancy-reason-option]').forEach(button => {{
      button.addEventListener('click', () => {{
        const option = button.dataset.redundancyReasonOption || '';
        if (!option) return;
        const values = parseReasonList(row.redundancyReason);
        const next = values.includes(option) ? values.filter(item => item !== option) : [...values, option];
        row.redundancyReason = stringifyReasonList(next);
        updateReasonPicker(picker, row, picker.querySelector('[data-redundancy-reason-search]')?.value || '');
        const cell = picker.closest('[data-redundancy-reason-cell]');
        setRedundancyReasonStatus(cell, selectedReasonLabel(row.redundancyReason), 'warn');
        scheduleRedundancyReasonAutoSave(row, next, cell);
      }});
    }});
  }}

  function positionReasonMenu(picker) {{
    const trigger = picker ? picker.querySelector('[data-redundancy-reason-trigger]') : null;
    const menu = picker ? picker.querySelector('[data-redundancy-reason-menu]') : null;
    if (!trigger || !menu) return;
    const rect = trigger.getBoundingClientRect();
    const width = Math.min(340, Math.max(220, rect.width), window.innerWidth - 24);
    const left = Math.min(Math.max(12, rect.left), Math.max(12, window.innerWidth - width - 12));
    const top = Math.min(rect.bottom + 6, Math.max(12, window.innerHeight - 320));
    menu.style.width = `${{width}}px`;
    menu.style.left = `${{left}}px`;
    menu.style.top = `${{top}}px`;
  }}

  function bindReasonPicker(picker, row) {{
    if (!picker || !row) return;
    const trigger = picker.querySelector('[data-redundancy-reason-trigger]');
    const menu = picker.querySelector('[data-redundancy-reason-menu]');
    const search = picker.querySelector('[data-redundancy-reason-search]');
    updateReasonPicker(picker, row);
    if (trigger) {{
      trigger.addEventListener('click', event => {{
        event.stopPropagation();
        const nextOpen = !picker.classList.contains('open');
        closeReasonPickers(picker);
        picker.classList.toggle('open', nextOpen);
        trigger.classList.toggle('open', nextOpen);
        if (nextOpen && search) {{
          search.value = '';
          updateReasonPicker(picker, row);
          positionReasonMenu(picker);
          window.setTimeout(() => search.focus(), 0);
        }}
      }});
    }}
    if (menu) menu.addEventListener('click', event => event.stopPropagation());
    if (search) {{
      search.addEventListener('click', event => event.stopPropagation());
      search.addEventListener('input', () => updateReasonPicker(picker, row, search.value));
    }}
  }}

  async function persistReasonOption(option) {{
    const value = normalizeReasonOption(option);
    if (!value) return;
    mergeReasonOptions([value]);
    if (!remoteClearanceEnabled) {{
      setReasonOptionStatus('已加入本地原因字典', 'ok');
      return;
    }}
    setReasonOptionStatus('同步原因字典中...', 'warn');
    try {{
      const res = await fetch(`${{clearanceApiBase}}/api/clearance-actions`, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ report_month: reportMonth, reason_option: value, reviewer: clearanceReviewer() }})
      }});
      if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
      const data = await res.json();
      mergeReasonOptions(data.reason_options || [value]);
      setReasonOptionStatus('已加入原因字典', 'ok');
    }} catch (error) {{
      console.warn('redundancy reason option sync failed', error);
      setReasonOptionStatus('已本地暂存', 'warn');
    }}
  }}

  async function deleteReasonOption(option) {{
    const value = normalizeReasonOption(option);
    if (!value) return;
    const next = (customReasonOptions || []).filter(item => item !== value);
    const affectedRows = rows.filter(row => parseReasonList(row.redundancyReason).includes(value));
    affectedRows.forEach(row => {{
      row.redundancyReason = stringifyReasonList(parseReasonList(row.redundancyReason).filter(item => item !== value));
      saveLocalClearanceAction({{
        asin: row.asin,
        reason: row.reason || '',
        redundancy_reason: row.redundancyReason || '',
        clearance_action: row.action && row.action !== '待运营填写' ? row.action : '',
        reviewer: clearanceReviewer()
      }});
    }});
    saveLocalReasonOptions(next);
    setReasonOptionStatus(`已从字典和 ${{affectedRows.length}} 个 ASIN 移除`, 'ok');
    if (remoteClearanceEnabled) {{
      try {{
        const res = await fetch(`${{clearanceApiBase}}/api/clearance-actions?month=${{encodeURIComponent(reportMonth)}}&reason_option=${{encodeURIComponent(value)}}`, {{ method: 'DELETE' }});
        if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
        const data = await res.json();
        saveLocalReasonOptions(data.reason_options || next);
        setReasonOptionStatus(`已从线上字典和 ${{data.updated_actions || affectedRows.length}} 个 ASIN 移除`, 'ok');
      }} catch (error) {{
        console.warn('redundancy reason option delete failed', error);
        setReasonOptionStatus('线上删除失败，已本地移除', 'warn');
      }}
    }}
    page = 1;
    render();
  }}

  async function addReasonOptionFromInput() {{
    if (!reasonOptionInput) return;
    const value = normalizeReasonOption(reasonOptionInput.value);
    if (!value) {{
      setReasonOptionStatus('请输入原因名称', 'warn');
      return;
    }}
    await persistReasonOption(value);
    reasonOptionInput.value = '';
    render();
  }}

  function renderDistribution(base) {{
    if (!distNode) return;
    const reasons = orderedReasons(base);
    const counts = new Map(reasons.map(reason => [reason, base.filter(row => row.reason === reason)]));
    const maxCount = Math.max(1, ...Array.from(counts.values()).map(list => list.length));
    distNode.innerHTML = reasons.map(reason => {{
      const list = counts.get(reason) || [];
      const count = list.length;
      const inventory = list.reduce((sum, row) => sum + Number(row.inventory || 0), 0);
      const share = base.length ? count * 100 / base.length : 0;
      const width = count ? Math.max(4, count * 100 / maxCount) : 0;
      return `<div class="inventory-dist-row">
        <div class="inventory-dist-label">${{escapeHtml(reason)}}</div>
        <div class="inventory-dist-track"><span style="width:${{width.toFixed(2)}}%"></span></div>
        <div class="inventory-dist-meta"><strong>${{formatInt(count)}}</strong><small>${{formatPct(share)}} / 库存 ${{formatInt(inventory)}}</small></div>
      </div>`;
    }}).join('') || '<p class="empty-note">当前筛选下暂无库存记录。</p>';
  }}

  function renderTabs(base) {{
    if (!tabsNode) return;
    const reasons = orderedReasons(base);
    if (!reasons.includes(activeReason)) activeReason = reasons[0] || '';
    tabsNode.innerHTML = reasons.map(reason => {{
      const count = base.filter(row => row.reason === reason).length;
      const active = reason === activeReason ? ' active' : '';
      return `<button class="inventory-reason-tab${{active}}" type="button" data-inventory-reason="${{escapeHtml(reason)}}">${{escapeHtml(reason)}} <small>${{formatInt(count)}}</small></button>`;
    }}).join('');
    Array.from(tabsNode.querySelectorAll('[data-inventory-reason]')).forEach(tab => {{
      tab.addEventListener('click', () => {{
        activeReason = tab.dataset.inventoryReason || '';
        page = 1;
        render();
      }});
    }});
  }}

  function renderTable(base) {{
    const filtered = sortRows(activeReason ? base.filter(row => row.reason === activeReason) : base);
    const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
    if (page > pages) page = pages;
    const start = (page - 1) * pageSize;
    const pageRows = filtered.slice(start, start + pageSize);
    if (summaryNode) summaryNode.innerHTML = `当前筛选 <strong>${{formatInt(base.length)}}</strong> 条；${{escapeHtml(activeReason || '全部分组')}} <strong>${{formatInt(filtered.length)}}</strong> 条`;
    if (pageInfoNode) pageInfoNode.textContent = filtered.length ? `第 ${{page}} / ${{pages}} 页` : '';
    if (bodyNode) {{
      bodyNode.innerHTML = pageRows.map((row, idx) => {{
        const rank = start + idx + 1;
        const asin = row.asin ? `<a href="${{escapeHtml(row.asinUrl)}}" target="_blank" rel="noreferrer">${{escapeHtml(row.asin)}}</a>` : '-';
        const actionText = row.action && row.action !== '待运营填写' ? row.action : '';
        const actionStatus = row.asin ? (row.actionUpdatedAt ? `已自动保存${{row.actionReviewer ? ' · ' + row.actionReviewer : ''}}` : '输入后自动保存') : '无ASIN';
        return `<tr>
          <td class="num">${{rank}}</td>
          <td>${{asin}}</td>
          <td>${{escapeHtml(row.line || '-')}}</td>
          <td>${{escapeHtml(row.season || '-')}}</td>
          <td class="num">${{formatInt(row.inventory)}}</td>
          <td class="num">${{formatNum(row.units30)}}</td>
          <td class="num">${{formatMoneyShort(row.sales30)}}</td>
        <td class="num">${{formatNum(row.avgDailyUnits30)}}</td>
        <td class="num">${{escapeHtml(row.daysLabel || '-')}}</td>
          <td>
            <div class="redundancy-reason-cell" data-redundancy-reason-cell data-asin="${{escapeHtml(row.asin || '')}}">
              <div class="redundancy-reason-picker" data-redundancy-reason-picker data-asin="${{escapeHtml(row.asin || '')}}">
                <button type="button" class="redundancy-reason-trigger" data-redundancy-reason-trigger aria-label="选择人工冗余原因">
                  ${{renderReasonSelected(row.redundancyReason)}}
                </button>
                <div class="redundancy-reason-menu" data-redundancy-reason-menu>
                  <input class="redundancy-reason-search" data-redundancy-reason-search placeholder="查找选项">
                  <div class="redundancy-reason-option-list" data-redundancy-reason-option-list></div>
                </div>
              </div>
              <span class="clearance-status${{row.actionUpdatedAt ? ' ok' : ''}}" data-redundancy-reason-status>${{selectedReasonLabel(row.redundancyReason)}}</span>
            </div>
          </td>
          <td>
            <div class="clearance-action-cell" data-clearance-cell data-asin="${{escapeHtml(row.asin || '')}}">
              <textarea class="clearance-action-input" data-clearance-input placeholder="填写清仓措施...">${{escapeHtml(actionText)}}</textarea>
              <div class="clearance-action-controls">
                <span class="clearance-status${{row.actionUpdatedAt ? ' ok' : ''}}" data-clearance-status>${{escapeHtml(actionStatus)}}</span>
              </div>
            </div>
          </td>
        </tr>`;
      }}).join('') || '<tr><td colspan="11" class="empty-note">当前筛选下暂无 SKU。</td></tr>';
      bodyNode.querySelectorAll('[data-redundancy-reason-picker]').forEach(picker => {{
        const cell = picker.closest('[data-redundancy-reason-cell]');
        const asinValue = cell ? cell.dataset.asin || '' : '';
        const row = rows.find(item => item.asin === asinValue);
        bindReasonPicker(picker, row);
      }});
      bodyNode.querySelectorAll('[data-clearance-input]').forEach(input => {{
        input.addEventListener('input', () => {{
          const cell = input.closest('[data-clearance-cell]');
          const asinValue = cell ? cell.dataset.asin || '' : '';
          const row = rows.find(item => item.asin === asinValue);
          scheduleClearanceAutoSave(row, input, cell);
        }});
      }});
    }}
    if (paginationNode) {{
      paginationNode.innerHTML = `<button type="button" data-page-prev ${{page <= 1 ? 'disabled' : ''}}>上一页</button><span class="page-chip">${{page}} / ${{pages}}</span><button type="button" data-page-next ${{page >= pages ? 'disabled' : ''}}>下一页</button>`;
      const prev = paginationNode.querySelector('[data-page-prev]');
      const next = paginationNode.querySelector('[data-page-next]');
      if (prev) prev.addEventListener('click', () => {{ if (page > 1) {{ page -= 1; render(); }} }});
      if (next) next.addEventListener('click', () => {{ if (page < pages) {{ page += 1; render(); }} }});
    }}
  }}

  function render() {{
    renderReasonDictionary();
    const base = baseRows();
    renderDistribution(base);
    renderTabs(base);
    renderTable(base);
  }}

  if (seasonFilter) seasonFilter.addEventListener('change', () => {{ page = 1; render(); }});
  if (lineMajorFilter) lineMajorFilter.addEventListener('change', () => {{ page = 1; render(); }});
  if (lineDetailFilter) lineDetailFilter.addEventListener('change', () => {{ page = 1; render(); }});
  if (redundancyReasonFilter) redundancyReasonFilter.addEventListener('change', () => {{ page = 1; render(); }});
  if (reasonOptionAdd) reasonOptionAdd.addEventListener('click', addReasonOptionFromInput);
  if (reasonOptionInput) reasonOptionInput.addEventListener('keydown', event => {{
    if (event.key === 'Enter') {{
      event.preventDefault();
      addReasonOptionFromInput();
    }}
  }});
  document.addEventListener('click', () => closeReasonPickers());
  customReasonOptions = loadLocalReasonOptions();
  applyClearanceActions(loadLocalClearanceActions());
  render();
  loadRemoteClearanceActions();
}});

document.querySelectorAll('[data-interval-toggle]').forEach(button => {{
  button.addEventListener('click', () => {{
    const row = button.closest('tr');
    const detail = row ? row.nextElementSibling : null;
    const isOpen = button.getAttribute('aria-expanded') === 'true';
    button.setAttribute('aria-expanded', String(!isOpen));
    button.textContent = isOpen ? '+' : '−';
    if (detail && detail.classList.contains('interval-detail-row')) {{
      detail.hidden = isOpen;
    }}
  }});
}});

(function initManualConclusions() {{
  const editors = Array.from(document.querySelectorAll('.manual-conclusion-editor'));
  if (!editors.length) return;
  const docKey = 'bt-color-gel-template-v8:{esc(latest_month)}';
  const apiBaseRaw = (window.__MANUAL_CONCLUSION_API_BASE__ || localStorage.getItem('bt_color_gel_manual_api_base') || '').trim();
  const apiBase = apiBaseRaw || (((location.protocol === 'http:' || location.protocol === 'https:') && location.hostname.includes('netlify.app')) ? location.origin : '');
  const authorKey = 'bt-color-gel-manual-author';
  const clientKey = 'bt-color-gel-manual-client-id';
  const timers = new Map();
  const lockRenewedAt = new Map();

  function getClientId() {{
    let id = (localStorage.getItem(clientKey) || '').trim();
    if (!id) {{
      id = `${{Date.now()}}-${{Math.random().toString(16).slice(2)}}`;
      localStorage.setItem(clientKey, id);
    }}
    return id;
  }}

  const clientId = getClientId();

  function getEditorValue(editor) {{
    return 'value' in editor ? editor.value : editor.innerText;
  }}

  function setEditorValue(editor, value) {{
    if ('value' in editor) editor.value = value || '';
    else editor.innerText = value || '';
  }}

  function setStatus(box, text, cls) {{
    if (!box) return;
    box.textContent = text;
    box.classList.remove('ok', 'warn', 'err');
    if (cls) box.classList.add(cls);
  }}

  function statusFor(editor) {{
    return editor.closest('.manual-conclusion')?.querySelector('[data-manual-status]');
  }}

  function sectionTitle(editor) {{
    const page = editor.closest('.page');
    return page?.querySelector('h2')?.textContent?.trim() || editor.dataset.manualSection || '';
  }}

  function getAuthor(ask) {{
    let name = (localStorage.getItem(authorKey) || '').trim();
    if (!name && ask) {{
      name = (prompt('请输入你的姓名或角色，用于人工结论署名：') || '').trim();
      if (name) localStorage.setItem(authorKey, name);
    }}
    return name || '匿名';
  }}

  function localSave(editor) {{
    const key = editor.dataset.manualKey;
    if (key) localStorage.setItem(key, getEditorValue(editor));
  }}

  function currentRevision(editor) {{
    return Number(editor.dataset.manualRevision || '0') || 0;
  }}

  function sectionIdFor(editor) {{
    return editor.dataset.manualSection || '';
  }}

  function lockText(lock) {{
    if (!lock) return '';
    const by = lock.author ? `${{lock.author}} ` : '';
    return `${{by}}编辑中`;
  }}

  async function remoteLock(editor) {{
    if (!apiBase) return true;
    const sectionId = sectionIdFor(editor);
    if (!sectionId) return true;
    try {{
      const res = await fetch(`${{apiBase}}/api/manual-conclusions`, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{
          action: 'lock',
          doc: docKey,
          section_id: sectionId,
          section_title: sectionTitle(editor),
          author: getAuthor(false),
          client_id: clientId,
        }}),
      }});
      if (res.status === 423) {{
        const data = await res.json();
        setStatus(statusFor(editor), lockText(data.lock) || '其他人编辑中', 'warn');
        editor.dataset.manualLockedByOther = '1';
        return false;
      }}
      if (!res.ok) throw new Error(await res.text());
      editor.dataset.manualLockedByOther = '0';
      setStatus(statusFor(editor), '编辑中', 'warn');
      return true;
    }} catch (error) {{
      console.warn('manual conclusion lock failed', error);
      setStatus(statusFor(editor), '锁定失败，本地编辑', 'warn');
      return true;
    }}
  }}

  async function remoteUnlock(editor) {{
    if (!apiBase) return;
    const sectionId = sectionIdFor(editor);
    if (!sectionId) return;
    try {{
      await fetch(`${{apiBase}}/api/manual-conclusions`, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{
          action: 'unlock',
          doc: docKey,
          section_id: sectionId,
          client_id: clientId,
        }}),
      }});
    }} catch (error) {{
      console.warn('manual conclusion unlock failed', error);
    }}
  }}

  function maybeRenewLock(editor) {{
    if (!apiBase) return;
    const sectionId = sectionIdFor(editor);
    if (!sectionId) return;
    const last = Number(lockRenewedAt.get(sectionId) || 0);
    const now = Date.now();
    if (now - last > 45000) {{
      lockRenewedAt.set(sectionId, now);
      remoteLock(editor);
    }}
  }}

  async function remoteSave(editor, askAuthor, options = {{}}) {{
    localSave(editor);
    const box = statusFor(editor);
    if (!apiBase) {{
      setStatus(box, '本地已保存', 'warn');
      return;
    }}
    const sectionId = sectionIdFor(editor);
    if (!sectionId) return;
    const releaseLock = options.releaseLock === true;
    const force = options.force === true;
    setStatus(box, releaseLock ? '保存中' : '同步中', '');
    try {{
      const res = await fetch(`${{apiBase}}/api/manual-conclusions`, {{
        method: 'PUT',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{
          doc: docKey,
          section_id: sectionId,
          section_title: sectionTitle(editor),
          content: getEditorValue(editor),
          author: getAuthor(askAuthor),
          client_id: clientId,
          base_revision: currentRevision(editor),
          release_lock: releaseLock,
          force,
        }}),
      }});
      if (res.status === 423) {{
        const data = await res.json();
        setStatus(box, lockText(data.lock) || '其他人编辑中', 'warn');
        return;
      }}
      if (res.status === 409) {{
        const data = await res.json();
        const current = data.current || {{}};
        const by = current.author ? ` · ${{current.author}}` : '';
        setStatus(box, `冲突：已有新版本${{by}}`, 'err');
        if (askAuthor && confirm('远端已有更新。是否用当前内容覆盖远端版本？')) {{
          return remoteSave(editor, true, {{ ...options, force: true }});
        }}
        return;
      }}
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      editor.dataset.manualRevision = String(data.revision || currentRevision(editor));
      editor.dataset.manualDirty = '0';
      const by = data.author ? ` · ${{data.author}}` : '';
      setStatus(box, `已同步${{by}}`, 'ok');
      if (releaseLock) await remoteUnlock(editor);
    }} catch (error) {{
      console.warn('manual conclusion sync failed', error);
      setStatus(box, '同步失败，本地已存', 'err');
    }}
  }}

  function debounceSave(editor) {{
    const sectionId = editor.dataset.manualSection || editor.dataset.manualKey;
    if (timers.has(sectionId)) clearTimeout(timers.get(sectionId));
    timers.set(sectionId, setTimeout(() => remoteSave(editor, false, {{ releaseLock: false }}), 900));
  }}

  editors.forEach(editor => {{
    const key = editor.dataset.manualKey;
    const saved = key ? localStorage.getItem(key) : '';
    if (saved) setEditorValue(editor, saved);
    editor.dataset.manualRevision = editor.dataset.manualRevision || '0';
    editor.dataset.manualDirty = saved ? '1' : '0';
    setStatus(statusFor(editor), apiBase ? '待同步' : '本地模式', apiBase ? 'warn' : 'warn');
    editor.addEventListener('focus', () => {{
      lockRenewedAt.set(sectionIdFor(editor), Date.now());
      remoteLock(editor);
    }});
    editor.addEventListener('input', () => {{
      editor.dataset.manualDirty = '1';
      maybeRenewLock(editor);
      debounceSave(editor);
    }});
    editor.addEventListener('blur', () => remoteSave(editor, false, {{ releaseLock: true }}));
  }});

  document.querySelectorAll('[data-manual-save]').forEach(button => {{
    button.addEventListener('click', () => {{
      const editor = button.closest('.manual-conclusion')?.querySelector('.manual-conclusion-editor');
      if (editor) remoteSave(editor, true, {{ releaseLock: true }});
    }});
  }});

  document.querySelectorAll('[data-manual-author]').forEach(button => {{
    button.addEventListener('click', () => {{
      const current = (localStorage.getItem(authorKey) || '').trim();
      const name = (prompt('请输入你的姓名或角色，用于人工结论署名：', current) || '').trim();
      if (name) localStorage.setItem(authorKey, name);
      const editor = button.closest('.manual-conclusion')?.querySelector('.manual-conclusion-editor');
      if (editor && name) remoteSave(editor, false, {{ releaseLock: false }});
    }});
  }});

  document.querySelectorAll('[data-manual-clear]').forEach(button => {{
    button.addEventListener('click', async () => {{
      const editor = button.closest('.manual-conclusion')?.querySelector('.manual-conclusion-editor');
      if (!editor) return;
      const key = button.dataset.manualClear;
      setEditorValue(editor, '');
      if (key) localStorage.removeItem(key);
      const box = statusFor(editor);
      if (!apiBase) {{
        setStatus(box, '本地已清空', 'warn');
        return;
      }}
      try {{
        const sectionId = sectionIdFor(editor);
        const res = await fetch(`${{apiBase}}/api/manual-conclusions?doc=${{encodeURIComponent(docKey)}}&section=${{encodeURIComponent(sectionId)}}&client_id=${{encodeURIComponent(clientId)}}&base_revision=${{encodeURIComponent(currentRevision(editor))}}`, {{ method: 'DELETE' }});
        if (res.status === 423) {{
          const data = await res.json();
          setStatus(box, lockText(data.lock) || '其他人编辑中', 'warn');
          return;
        }}
        if (res.status === 409) {{
          setStatus(box, '清空冲突，请先刷新', 'err');
          return;
        }}
        if (!res.ok) throw new Error(await res.text());
        editor.dataset.manualRevision = '0';
        editor.dataset.manualDirty = '0';
        setStatus(box, '已清空同步', 'ok');
      }} catch (error) {{
        console.warn('manual conclusion clear failed', error);
        setStatus(box, '清空同步失败', 'err');
      }}
    }});
  }});

  async function loadRemote() {{
    if (!apiBase) return;
    try {{
      const res = await fetch(`${{apiBase}}/api/manual-conclusions?doc=${{encodeURIComponent(docKey)}}`);
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      const sections = data.sections || {{}};
      const locks = data.locks || {{}};
      editors.forEach(editor => {{
        const row = sections[editor.dataset.manualSection];
        const lock = locks[editor.dataset.manualSection];
        if (row && typeof row.content === 'string') {{
          setEditorValue(editor, row.content);
          editor.dataset.manualRevision = String(row.revision || 0);
          editor.dataset.manualDirty = '0';
          localSave(editor);
          const by = row.author ? ` · ${{row.author}}` : '';
          setStatus(statusFor(editor), `已同步${{by}}`, 'ok');
        }}
        if (lock && lock.client_id !== clientId) {{
          setStatus(statusFor(editor), lockText(lock), 'warn');
        }}
      }});
    }} catch (error) {{
      console.warn('manual conclusions load failed', error);
      editors.forEach(editor => setStatus(statusFor(editor), '本地模式', 'warn'));
    }}
  }}

  loadRemote();
}})();

alignNumericTableHeaders();
window.addEventListener('scroll', syncActiveByScroll, {{ passive: true }});
window.addEventListener('resize', syncActiveByScroll);
window.addEventListener('hashchange', () => {{
  const id = location.hash.replace('#', '');
  if (id && document.getElementById(id)) setActive(id);
}});
syncActiveByScroll();
</script>
</body>
</html>
"""


def main() -> int:
    html = build_report()
    latest_month = json.loads(RESULTS_PATH.read_text(encoding="utf-8")).get("M2_1_month", "2026-04")
    write_keyword_category_csv(ROOT / KEYWORD_CATEGORY_CSV_NAME)
    write_redundant_sku_csv_copy(latest_month, ROOT)
    OUTPUT_PATH.write_text(html, encoding="utf-8")
    DEPLOY_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_keyword_category_csv(DEPLOY_OUTPUT_PATH.parent / KEYWORD_CATEGORY_CSV_NAME)
    write_redundant_sku_csv_copy(latest_month, DEPLOY_OUTPUT_PATH.parent)
    DEPLOY_OUTPUT_PATH.write_text(html, encoding="utf-8")
    DEPLOY_INDEX_PATH.write_text(html, encoding="utf-8")
    print(f"wrote {ROOT / KEYWORD_CATEGORY_CSV_NAME}")
    print(f"wrote {OUTPUT_PATH}")
    print(f"wrote {DEPLOY_OUTPUT_PATH.parent / KEYWORD_CATEGORY_CSV_NAME}")
    redundant_csv = ROOT / redundant_sku_csv_name(latest_month)
    if redundant_csv.exists():
        print(f"wrote {DEPLOY_OUTPUT_PATH.parent / redundant_csv.name}")
    print(f"wrote {DEPLOY_OUTPUT_PATH}")
    print(f"wrote {DEPLOY_INDEX_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
