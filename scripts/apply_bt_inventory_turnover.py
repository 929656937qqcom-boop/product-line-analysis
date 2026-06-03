from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"

PROFIT_TABLE = "dws.dws_profit_month_realtime_report_di"
INVENTORY_TABLE = "dwd.dwd_scm_finished_goods_full_inventory_fact_wide_df"
TURNOVER_TABLE = "mid_bt_inventory_turnover_monthly"

BT_FIRST_TYPE = "彩胶"
COUNTRY_CODE = "US"
BT_FIRST_TYPE_HEX = "E5BDA9E883B6"
COUNTRY_NAME_HEX = "E7BE8EE59BBD"

FBA_STALE_INVENTORY_BUCKETS = {
    "fba_stale_90_plus_qty": (
        "fba_age_91_180_days",
        "fba_age_181_270_days",
        "fba_age_271_330_days",
        "fba_age_331_365_days",
        "fba_age_over_365_days",
    ),
    "fba_stale_180_plus_qty": (
        "fba_age_181_270_days",
        "fba_age_271_330_days",
        "fba_age_331_365_days",
        "fba_age_over_365_days",
    ),
    "fba_stale_270_plus_qty": (
        "fba_age_271_330_days",
        "fba_age_331_365_days",
        "fba_age_over_365_days",
    ),
    "fba_stale_365_plus_qty": ("fba_age_over_365_days",),
}


def stale_inventory_select_sql(alias: str = "i") -> str:
    selects = []
    for output_name, fields in FBA_STALE_INVENTORY_BUCKETS.items():
        expression = " + ".join(f"COALESCE({alias}.{field}, 0)" for field in fields)
        selects.append(f"SUM({expression}) AS {output_name}")
    return ",\n        ".join(selects)
COUNTRY_NAME = "美国"


def parse_month(month: str) -> date:
    year, month_num = month.split("-")
    return date(int(year), int(month_num), 1)


def add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month_num = month_index % 12 + 1
    return date(year, month_num, 1)


def mysql_connect() -> pymysql.connections.Connection:
    missing = [key for key in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD") if not os.environ.get(key)]
    if missing:
        raise SystemExit(f"缺少数据库环境变量：{', '.join(missing)}")
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=15,
        read_timeout=240,
        write_timeout=30,
    )


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def ensure_columns(sqlite_conn: sqlite3.Connection, table_name: str, columns: list[tuple[str, str]]) -> None:
    existing = {row[1] for row in sqlite_conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()}
    for name, column_type in columns:
        if name not in existing:
            sqlite_conn.execute(f'ALTER TABLE "{table_name}" ADD COLUMN {name} {column_type}')


def fetch_turnover(mysql_conn: pymysql.connections.Connection, report_month: str) -> dict[str, Any]:
    month_start = parse_month(report_month)
    next_month = add_months(month_start, 1)
    with mysql_conn.cursor() as cur:
        cur.execute(
            f"""
WITH profit_latest AS (
    SELECT statistical_time, MAX(etl_time) AS latest_etl_time
    FROM {PROFIT_TABLE}
    WHERE statistical_time >= %s AND statistical_time < %s
    GROUP BY statistical_time
),
profit_base AS (
    SELECT p.*
    FROM {PROFIT_TABLE} p
    JOIN profit_latest l
      ON p.statistical_time = l.statistical_time
     AND p.etl_time = l.latest_etl_time
    WHERE p.country_code = %s
      AND HEX(p.firstType) = %s
),
profit_total AS (
    SELECT
        MAX(etl_time) AS profit_snapshot_etl,
        COUNT(*) AS profit_row_count,
        COUNT(DISTINCT sku) AS profit_sku_count,
        COUNT(DISTINCT asin) AS profit_asin_count,
        SUM(COALESCE(sales_revenue, 0)) AS sales_revenue,
        SUM(COALESCE(sales_volume, 0)) AS sales_volume,
        SUM(COALESCE(after_quantity, 0)) AS after_quantity,
        SUM(COALESCE(product_cost, 0)) AS purchase_cost_raw,
        SUM(ABS(COALESCE(product_cost, 0))) AS net_sales_out_cost
    FROM profit_base
),
unit_sku AS (
    SELECT
        sku,
        SUM(ABS(COALESCE(product_cost, 0))) / NULLIF(SUM(COALESCE(sales_volume, 0)), 0) AS unit_cost
    FROM profit_base
    WHERE sku IS NOT NULL AND sku != '' AND sales_volume > 0
    GROUP BY sku
),
unit_asin AS (
    SELECT
        asin,
        SUM(ABS(COALESCE(product_cost, 0))) / NULLIF(SUM(COALESCE(sales_volume, 0)), 0) AS unit_cost
    FROM profit_base
    WHERE asin IS NOT NULL AND asin != '' AND sales_volume > 0
    GROUP BY asin
),
line_avg AS (
    SELECT
        SUM(ABS(COALESCE(product_cost, 0))) / NULLIF(SUM(COALESCE(sales_volume, 0)), 0) AS unit_cost
    FROM profit_base
    WHERE sales_volume > 0
),
daily_latest AS (
    SELECT DATE(etl_time) AS snapshot_date, MAX(etl_time) AS latest_etl_time
    FROM {INVENTORY_TABLE}
    WHERE etl_time >= %s AND etl_time < %s
      AND HEX(firstType) = %s
      AND HEX(country_name) = %s
    GROUP BY DATE(etl_time)
),
daily_cost AS (
    SELECT
        DATE(i.etl_time) AS snapshot_date,
        MAX(i.etl_time) AS inventory_snapshot_etl,
        SUM(COALESCE(i.check_system_inventory_qty, 0)) AS domestic_qty,
        SUM(COALESCE(i.fba_available_inventory, 0)) AS fba_qty,
        SUM(COALESCE(i.check_total_onway_qty, 0)) AS onway_qty,
        SUM(COALESCE(i.overseas_inventory_qty, 0)) AS overseas_qty,
        SUM(COALESCE(i.awd_available_qty, 0)) AS awd_qty,
        SUM(COALESCE(i.awd_to_fba_onway_qty, 0)) AS awd_to_fba_qty,
        {stale_inventory_select_sql("i")},
        SUM(
            COALESCE(i.check_system_inventory_qty, 0)
          + COALESCE(i.fba_available_inventory, 0)
          + COALESCE(i.check_total_onway_qty, 0)
          + COALESCE(i.overseas_inventory_qty, 0)
          + COALESCE(i.awd_available_qty, 0)
          + COALESCE(i.awd_to_fba_onway_qty, 0)
        ) AS inventory_qty,
        SUM((
            COALESCE(i.check_system_inventory_qty, 0)
          + COALESCE(i.fba_available_inventory, 0)
          + COALESCE(i.check_total_onway_qty, 0)
          + COALESCE(i.overseas_inventory_qty, 0)
          + COALESCE(i.awd_available_qty, 0)
          + COALESCE(i.awd_to_fba_onway_qty, 0)
        ) * COALESCE(us.unit_cost, ua.unit_cost, la.unit_cost, 0)) AS inventory_cost_with_fallback,
        SUM((
            COALESCE(i.check_system_inventory_qty, 0)
          + COALESCE(i.fba_available_inventory, 0)
          + COALESCE(i.check_total_onway_qty, 0)
          + COALESCE(i.overseas_inventory_qty, 0)
          + COALESCE(i.awd_available_qty, 0)
          + COALESCE(i.awd_to_fba_onway_qty, 0)
        ) * COALESCE(us.unit_cost, ua.unit_cost, 0)) AS inventory_cost_matched_only,
        SUM(CASE
            WHEN COALESCE(us.unit_cost, ua.unit_cost, 0) != 0 THEN
                COALESCE(i.check_system_inventory_qty, 0)
              + COALESCE(i.fba_available_inventory, 0)
              + COALESCE(i.check_total_onway_qty, 0)
              + COALESCE(i.overseas_inventory_qty, 0)
              + COALESCE(i.awd_available_qty, 0)
              + COALESCE(i.awd_to_fba_onway_qty, 0)
            ELSE 0
        END) AS matched_inventory_qty,
        COUNT(*) AS inventory_row_count,
        SUM(CASE WHEN COALESCE(us.unit_cost, ua.unit_cost, 0) != 0 THEN 1 ELSE 0 END) AS matched_inventory_rows
    FROM {INVENTORY_TABLE} i
    JOIN daily_latest d
      ON DATE(i.etl_time) = d.snapshot_date
     AND i.etl_time = d.latest_etl_time
    CROSS JOIN line_avg la
    LEFT JOIN unit_sku us ON i.msku = us.sku
    LEFT JOIN unit_asin ua ON i.platform_product_code = ua.asin
    WHERE HEX(i.firstType) = %s
      AND HEX(i.country_name) = %s
    GROUP BY DATE(i.etl_time)
),
inventory_total AS (
    SELECT
        COUNT(*) AS inventory_days,
        MIN(inventory_snapshot_etl) AS inventory_snapshot_start,
        MAX(inventory_snapshot_etl) AS inventory_snapshot_end,
        AVG(domestic_qty) AS avg_domestic_qty,
        AVG(fba_qty) AS avg_fba_qty,
        AVG(onway_qty) AS avg_onway_qty,
        AVG(overseas_qty) AS avg_overseas_qty,
        AVG(awd_qty) AS avg_awd_qty,
        AVG(awd_to_fba_qty) AS avg_awd_to_fba_qty,
        AVG(fba_stale_90_plus_qty) AS avg_fba_stale_90_plus_qty,
        AVG(fba_stale_180_plus_qty) AS avg_fba_stale_180_plus_qty,
        AVG(fba_stale_270_plus_qty) AS avg_fba_stale_270_plus_qty,
        AVG(fba_stale_365_plus_qty) AS avg_fba_stale_365_plus_qty,
        AVG(inventory_qty) AS avg_inventory_qty,
        AVG(inventory_cost_with_fallback) AS avg_inventory_cost,
        AVG(inventory_cost_matched_only) AS avg_inventory_cost_matched_only,
        SUM(matched_inventory_qty) * 100.0 / NULLIF(SUM(inventory_qty), 0) AS cost_qty_coverage_pct,
        SUM(matched_inventory_rows) * 100.0 / NULLIF(SUM(inventory_row_count), 0) AS cost_row_coverage_pct
    FROM daily_cost
)
SELECT
    pt.profit_snapshot_etl,
    pt.profit_row_count,
    pt.profit_sku_count,
    pt.profit_asin_count,
    pt.sales_revenue,
    pt.sales_volume,
    pt.after_quantity,
    pt.purchase_cost_raw,
    pt.net_sales_out_cost,
    it.inventory_days,
    it.inventory_snapshot_start,
    it.inventory_snapshot_end,
    it.avg_domestic_qty,
    it.avg_fba_qty,
    it.avg_onway_qty,
    it.avg_overseas_qty,
    it.avg_awd_qty,
    it.avg_awd_to_fba_qty,
    it.avg_fba_stale_90_plus_qty,
    it.avg_fba_stale_180_plus_qty,
    it.avg_fba_stale_270_plus_qty,
    it.avg_fba_stale_365_plus_qty,
    it.avg_fba_stale_90_plus_qty / NULLIF(it.avg_fba_qty, 0) * 100 AS fba_stale_90_plus_rate_pct,
    it.avg_fba_stale_180_plus_qty / NULLIF(it.avg_fba_qty, 0) * 100 AS fba_stale_180_plus_rate_pct,
    it.avg_fba_stale_270_plus_qty / NULLIF(it.avg_fba_qty, 0) * 100 AS fba_stale_270_plus_rate_pct,
    it.avg_fba_stale_365_plus_qty / NULLIF(it.avg_fba_qty, 0) * 100 AS fba_stale_365_plus_rate_pct,
    it.avg_inventory_qty,
    it.avg_inventory_cost,
    it.avg_inventory_cost_matched_only,
    it.cost_qty_coverage_pct,
    it.cost_row_coverage_pct,
    pt.net_sales_out_cost / NULLIF(it.avg_inventory_cost, 0) AS monthly_turnover,
    pt.net_sales_out_cost / NULLIF(it.avg_inventory_cost, 0) * 12 AS annual_inventory_turnover,
    365 / NULLIF(pt.net_sales_out_cost / NULLIF(it.avg_inventory_cost, 0) * 12, 0) AS annual_turnover_days,
    30.42 / NULLIF(pt.net_sales_out_cost / NULLIF(it.avg_inventory_cost, 0), 0) AS monthly_turnover_days
FROM profit_total pt
CROSS JOIN inventory_total it
LIMIT 1
            """,
            (
                month_start.isoformat(),
                next_month.isoformat(),
                COUNTRY_CODE,
                BT_FIRST_TYPE_HEX,
                month_start.isoformat(),
                next_month.isoformat(),
                BT_FIRST_TYPE_HEX,
                COUNTRY_NAME_HEX,
                BT_FIRST_TYPE_HEX,
                COUNTRY_NAME_HEX,
            ),
        )
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"{report_month} 没有可用的利润表/库存表数据")
    return row


def write_turnover(sqlite_conn: sqlite3.Connection, report_month: str, row: dict[str, Any]) -> None:
    sqlite_conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS "{TURNOVER_TABLE}" (
            report_month TEXT PRIMARY KEY,
            inventory_scope TEXT,
            profit_snapshot_etl TEXT,
            profit_row_count INTEGER,
            profit_sku_count INTEGER,
            profit_asin_count INTEGER,
            inventory_days INTEGER,
            inventory_snapshot_start TEXT,
            inventory_snapshot_end TEXT,
            sales_revenue REAL,
            sales_volume REAL,
            after_quantity REAL,
            purchase_cost_raw REAL,
            net_sales_out_cost REAL,
            avg_domestic_qty REAL,
            avg_fba_qty REAL,
            avg_onway_qty REAL,
            avg_overseas_qty REAL,
            avg_awd_qty REAL,
            avg_awd_to_fba_qty REAL,
            avg_fba_stale_90_plus_qty REAL,
            avg_fba_stale_180_plus_qty REAL,
            avg_fba_stale_270_plus_qty REAL,
            avg_fba_stale_365_plus_qty REAL,
            fba_stale_90_plus_rate_pct REAL,
            fba_stale_180_plus_rate_pct REAL,
            fba_stale_270_plus_rate_pct REAL,
            fba_stale_365_plus_rate_pct REAL,
            avg_inventory_qty REAL,
            avg_inventory_cost REAL,
            avg_inventory_cost_matched_only REAL,
            cost_qty_coverage_pct REAL,
            cost_row_coverage_pct REAL,
            monthly_turnover REAL,
            annual_inventory_turnover REAL,
            annual_turnover_days REAL,
            monthly_turnover_days REAL,
            inventory_turnover REAL,
            note TEXT
        )
        """
    )
    ensure_columns(
        sqlite_conn,
        TURNOVER_TABLE,
        [
            ("avg_fba_stale_90_plus_qty", "REAL"),
            ("avg_fba_stale_180_plus_qty", "REAL"),
            ("avg_fba_stale_270_plus_qty", "REAL"),
            ("avg_fba_stale_365_plus_qty", "REAL"),
            ("fba_stale_90_plus_rate_pct", "REAL"),
            ("fba_stale_180_plus_rate_pct", "REAL"),
            ("fba_stale_270_plus_rate_pct", "REAL"),
            ("fba_stale_365_plus_rate_pct", "REAL"),
        ],
    )
    sqlite_conn.execute(
        f"""
        INSERT OR REPLACE INTO "{TURNOVER_TABLE}" (
            report_month,
            inventory_scope,
            profit_snapshot_etl,
            profit_row_count,
            profit_sku_count,
            profit_asin_count,
            inventory_days,
            inventory_snapshot_start,
            inventory_snapshot_end,
            sales_revenue,
            sales_volume,
            after_quantity,
            purchase_cost_raw,
            net_sales_out_cost,
            avg_domestic_qty,
            avg_fba_qty,
            avg_onway_qty,
            avg_overseas_qty,
            avg_awd_qty,
            avg_awd_to_fba_qty,
            avg_fba_stale_90_plus_qty,
            avg_fba_stale_180_plus_qty,
            avg_fba_stale_270_plus_qty,
            avg_fba_stale_365_plus_qty,
            fba_stale_90_plus_rate_pct,
            fba_stale_180_plus_rate_pct,
            fba_stale_270_plus_rate_pct,
            fba_stale_365_plus_rate_pct,
            avg_inventory_qty,
            avg_inventory_cost,
            avg_inventory_cost_matched_only,
            cost_qty_coverage_pct,
            cost_row_coverage_pct,
            monthly_turnover,
            annual_inventory_turnover,
            annual_turnover_days,
            monthly_turnover_days,
            inventory_turnover,
            note
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        (
            report_month,
            f"{COUNTRY_CODE}_ALL_CHANNELS",
            str(row.get("profit_snapshot_etl") or ""),
            int(row.get("profit_row_count") or 0),
            int(row.get("profit_sku_count") or 0),
            int(row.get("profit_asin_count") or 0),
            int(row.get("inventory_days") or 0),
            str(row.get("inventory_snapshot_start") or ""),
            str(row.get("inventory_snapshot_end") or ""),
            to_float(row.get("sales_revenue")),
            to_float(row.get("sales_volume")),
            to_float(row.get("after_quantity")),
            to_float(row.get("purchase_cost_raw")),
            to_float(row.get("net_sales_out_cost")),
            to_float(row.get("avg_domestic_qty")),
            to_float(row.get("avg_fba_qty")),
            to_float(row.get("avg_onway_qty")),
            to_float(row.get("avg_overseas_qty")),
            to_float(row.get("avg_awd_qty")),
            to_float(row.get("avg_awd_to_fba_qty")),
            to_float(row.get("avg_fba_stale_90_plus_qty")),
            to_float(row.get("avg_fba_stale_180_plus_qty")),
            to_float(row.get("avg_fba_stale_270_plus_qty")),
            to_float(row.get("avg_fba_stale_365_plus_qty")),
            to_float(row.get("fba_stale_90_plus_rate_pct")),
            to_float(row.get("fba_stale_180_plus_rate_pct")),
            to_float(row.get("fba_stale_270_plus_rate_pct")),
            to_float(row.get("fba_stale_365_plus_rate_pct")),
            to_float(row.get("avg_inventory_qty")),
            to_float(row.get("avg_inventory_cost")),
            to_float(row.get("avg_inventory_cost_matched_only")),
            to_float(row.get("cost_qty_coverage_pct")),
            to_float(row.get("cost_row_coverage_pct")),
            to_float(row.get("monthly_turnover")),
            to_float(row.get("annual_inventory_turnover")),
            to_float(row.get("annual_turnover_days")),
            to_float(row.get("monthly_turnover_days")),
            to_float(row.get("annual_inventory_turnover")),
            "分子=利润表产品成本绝对值；分母=DWD日快照库存数量*同月SKU/ASIN实际产品成本单价的日均值；未匹配成本用彩胶均价兜底。",
        ),
    )
    sqlite_conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default="2026-04", help="报告月份，格式 YYYY-MM")
    args = parser.parse_args()

    mysql_conn = mysql_connect()
    try:
        row = fetch_turnover(mysql_conn, args.month)
    finally:
        mysql_conn.close()

    sqlite_conn = sqlite3.connect(DB_PATH)
    try:
        write_turnover(sqlite_conn, args.month, row)
    finally:
        sqlite_conn.close()

    print("库存周转口径已更新")
    print(f"月份: {args.month}")
    print(f"净销售出库成本: {to_float(row.get('net_sales_out_cost')):,.2f}")
    print(f"日均库存成本: {to_float(row.get('avg_inventory_cost')):,.2f}")
    print(f"月周转次数: {to_float(row.get('monthly_turnover')):.4f}")
    print(f"年化周转次数: {to_float(row.get('annual_inventory_turnover')):.4f}")
    print(f"年化周转天数: {to_float(row.get('annual_turnover_days')):.1f}")
    print(f"成本匹配库存覆盖: {to_float(row.get('cost_qty_coverage_pct')):.2f}%")


if __name__ == "__main__":
    main()
