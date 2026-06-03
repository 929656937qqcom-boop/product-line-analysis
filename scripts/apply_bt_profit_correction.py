from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import argparse
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
SOURCE_STD_TABLE = "mid_color_gel_standardized_asin_monthly"
SOURCE_SUMMARY_TABLE = "mid_monthly_summary"
RAW_STD_BACKUP = "mid_color_gel_standardized_asin_monthly_pre_bt_profit_correction"
RAW_SUMMARY_BACKUP = "mid_monthly_summary_pre_bt_profit_correction"
BT_PROFIT_TABLE = "mid_bt_profit_monthly"
BT_PROFIT_ASIN_TABLE = "mid_bt_profit_monthly_asin"
CORRECTION_TABLE = "mid_color_gel_bt_correction_factors"
CORRECTED_STD_TABLE = "mid_color_gel_standardized_asin_monthly_bt_corrected"
CORRECTED_SUMMARY_TABLE = "mid_monthly_summary_bt_corrected"
SOURCE_DATE = "\u5f69\u80f6"
COUNTRY = "US"
BT_FIRST_TYPE = "\u5f69\u80f6"
UNMAPPED = "\u672a\u6620\u5c04/\u5f85\u786e\u8ba4"
BT_BRAND = "Beetles Gel Polish"
ASOF_MONTH = "2026-04"
MIN_MARKET_AMOUNT = 50
OLD_RESULTS = ROOT / "m1_m2_results_color_gel_asof_2026_04.json"
OLD_RESULTS_BACKUP = ROOT / "m1_m2_results_color_gel_asof_2026_04.pre_bt_profit_correction.json"
CORRECTED_RESULTS = ROOT / "m1_m2_results_color_gel_bt_corrected_asof_2026_04.json"
AUDIT_PATH = ROOT / "bt_profit_correction_audit_color_gel_2026_04.json"
PROFIT_TABLE = "dws.dws_profit_month_realtime_report_di"
METRIC_DEFINITIONS_PATH = ROOT / "bt_metric_definitions.json"


def load_metric_definitions() -> dict[str, Any]:
    return json.loads(METRIC_DEFINITIONS_PATH.read_text(encoding="utf-8"))


METRIC_DEFINITIONS = load_metric_definitions()


def metric_field(metric_key: str) -> str:
    try:
        field = METRIC_DEFINITIONS["metrics"][metric_key]["source_field"]
    except KeyError as exc:
        raise KeyError(f"Metric definition missing: {metric_key}") from exc
    if not re.fullmatch(r"[A-Za-z0-9_]+", field):
        raise ValueError(f"Unsafe source field for {metric_key}: {field}")
    return field


def metric_expr(metric_key: str) -> str:
    field = metric_field(metric_key)
    return f"CAST(COALESCE({field}, '0') AS REAL)"


def as_sqlite_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def mysql_connect() -> pymysql.connections.Connection:
    missing = [key for key in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD") if not os.environ.get(key)]
    if missing:
        raise SystemExit(f"Missing required env vars: {', '.join(missing)}")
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


def table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=? LIMIT 1",
            (table_name,),
        ).fetchone()
        is not None
    )


def table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    return {str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()}


def ensure_backup(conn: sqlite3.Connection, source_table: str, backup_table: str) -> None:
    if not table_exists(conn, backup_table):
        conn.execute(f'DROP TABLE IF EXISTS "{backup_table}"')
        conn.execute(f'CREATE TABLE "{backup_table}" AS SELECT * FROM "{source_table}"')
        conn.commit()


def fetch_latest_profit_snapshots(sqlite_conn: sqlite3.Connection, batch_size: int = 50000) -> None:
    mysql_conn = mysql_connect()
    try:
        with mysql_conn.cursor() as cur:
            count_sql = f"""
                SELECT COUNT(*) AS cnt
                FROM (
                    SELECT p.statistical_time
                    FROM {PROFIT_TABLE} p
                    JOIN (
                        SELECT statistical_time, MAX(etl_time) AS latest_etl_time
                        FROM {PROFIT_TABLE}
                        GROUP BY statistical_time
                    ) latest
                      ON p.statistical_time = latest.statistical_time
                     AND p.etl_time = latest.latest_etl_time
                    LIMIT 1000000000
                ) t
                LIMIT 1
            """
            cur.execute(count_sql)
            total = int(cur.fetchone()["cnt"] or 0)
            print(f"[{BT_PROFIT_TABLE}] latest snapshot rows: {total}", flush=True)

            sqlite_conn.execute(f'DROP TABLE IF EXISTS "{BT_PROFIT_TABLE}"')
            sqlite_conn.commit()

            offset = 0
            first_batch = True
            columns: list[str] = []
            while offset < total:
                batch_sql = f"""
                    SELECT p.*
                    FROM {PROFIT_TABLE} p
                    JOIN (
                        SELECT statistical_time, MAX(etl_time) AS latest_etl_time
                        FROM {PROFIT_TABLE}
                        GROUP BY statistical_time
                    ) latest
                      ON p.statistical_time = latest.statistical_time
                     AND p.etl_time = latest.latest_etl_time
                    ORDER BY p.statistical_time, p.country_code, p.sku, p.asin
                    LIMIT {batch_size} OFFSET {offset}
                """
                cur.execute(batch_sql)
                rows = cur.fetchall()
                if not rows:
                    break
                if first_batch:
                    columns = list(rows[0].keys())
                    col_defs = ", ".join(f'"{col}" TEXT' for col in columns)
                    sqlite_conn.execute(f'CREATE TABLE "{BT_PROFIT_TABLE}" ({col_defs})')
                    first_batch = False
                placeholders = ", ".join("?" for _ in columns)
                col_names = ", ".join(f'"{col}"' for col in columns)
                sqlite_conn.executemany(
                    f'INSERT INTO "{BT_PROFIT_TABLE}" ({col_names}) VALUES ({placeholders})',
                    [tuple(as_sqlite_value(row.get(col)) for col in columns) for row in rows],
                )
                sqlite_conn.commit()
                offset += len(rows)
                print(f"  loaded {min(offset, total)}/{total}", flush=True)

        sqlite_conn.execute(f'CREATE INDEX IF NOT EXISTS idx_bt_profit_month ON "{BT_PROFIT_TABLE}"(statistical_time)')
        sqlite_conn.execute(f'CREATE INDEX IF NOT EXISTS idx_bt_profit_scope ON "{BT_PROFIT_TABLE}"(country_code, firstType, statistical_time)')
        sqlite_conn.execute(f'CREATE INDEX IF NOT EXISTS idx_bt_profit_asin ON "{BT_PROFIT_TABLE}"(asin, statistical_time)')
        sqlite_conn.commit()
    finally:
        mysql_conn.close()


def create_profit_aggregates(conn: sqlite3.Connection) -> None:
    sales_volume_expr = metric_expr("bt_sales_volume")
    sales_revenue_expr = metric_expr("bt_sales_revenue")
    profit_expr = metric_expr("profit_amount")
    gross_profit_expr = metric_expr("gross_profit")
    ad_total_expr = metric_expr("ad_total_fee")
    fba_logistics_expr = metric_expr("logistics_fba_fee")
    inbound_logistics_expr = metric_expr("logistics_inbound_fee")
    purchase_cost_expr = metric_expr("purchase_cost")
    return_count_expr = metric_expr("return_count")
    conn.execute(f'DROP TABLE IF EXISTS "{BT_PROFIT_ASIN_TABLE}"')
    conn.execute(
        f"""
        CREATE TABLE "{BT_PROFIT_ASIN_TABLE}" AS
        SELECT
            substr(statistical_time, 1, 7) AS s_date,
            country_code,
            firstType,
            secondType,
            detailType,
            asin,
            MAX(NULLIF(new_product_tag, '')) AS new_product_tag,
            SUM({sales_volume_expr}) AS sales_volume,
            SUM({sales_revenue_expr}) AS sales_revenue,
            SUM(CAST(COALESCE(total_income, '0') AS REAL)) AS total_income,
            SUM({gross_profit_expr}) AS gross_profit,
            CASE
                WHEN SUM({sales_revenue_expr}) != 0
                THEN SUM({gross_profit_expr}) * 100.0 / SUM({sales_revenue_expr})
            END AS gross_profit_rate,
            SUM({profit_expr}) AS operation_bonus_profit,
            CASE
                WHEN SUM({sales_revenue_expr}) != 0
                THEN SUM({profit_expr}) * 100.0 / SUM({sales_revenue_expr})
            END AS operation_bonus_rate,
            SUM(CAST(COALESCE(total_on_site_ad_spend, '0') AS REAL)) AS total_on_site_ad_spend,
            SUM({ad_total_expr}) AS total_promo_fee,
            SUM({fba_logistics_expr}) AS logistics_transaction_fee,
            SUM({inbound_logistics_expr}) AS inbound_shipping_cost,
            SUM({purchase_cost_expr}) AS product_cost,
            SUM({return_count_expr}) AS after_quantity,
            COUNT(*) AS row_count,
            COUNT(DISTINCT sku) AS sku_count,
            MAX(etl_time) AS latest_etl_time
        FROM "{BT_PROFIT_TABLE}"
        WHERE asin IS NOT NULL AND asin != ''
        GROUP BY substr(statistical_time, 1, 7), country_code, firstType, secondType, detailType, asin
        """
    )
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_bt_profit_asin_month ON "{BT_PROFIT_ASIN_TABLE}"(s_date, asin)')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_bt_profit_asin_scope ON "{BT_PROFIT_ASIN_TABLE}"(s_date, country_code, firstType)')
    conn.commit()


def create_correction_factors(conn: sqlite3.Connection, raw_std_table: str) -> None:
    sales_volume_expr = metric_expr("bt_sales_volume")
    sales_revenue_expr = metric_expr("bt_sales_revenue")
    profit_expr = metric_expr("profit_amount")
    gross_profit_expr = metric_expr("gross_profit")
    ad_total_expr = metric_expr("ad_total_fee")
    fba_logistics_expr = metric_expr("logistics_fba_fee")
    inbound_logistics_expr = metric_expr("logistics_inbound_fee")
    purchase_cost_expr = metric_expr("purchase_cost")
    return_count_expr = metric_expr("return_count")
    conn.execute(f'DROP TABLE IF EXISTS "{CORRECTION_TABLE}"')
    conn.execute(
        f"""
        CREATE TABLE "{CORRECTION_TABLE}" AS
        WITH market AS (
            SELECT
                s_date,
                SUM(sales) AS raw_total_sales,
                SUM(amount) AS raw_total_amount,
                SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS raw_bt_sales,
                SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END) AS raw_bt_amount,
                COUNT(DISTINCT asin) AS raw_asin_count,
                COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END) AS raw_bt_asin_count
            FROM "{raw_std_table}"
            WHERE source_date = ?
              AND CAST(COALESCE(amount, 0) AS REAL) >= {MIN_MARKET_AMOUNT}
            GROUP BY s_date
        ),
        profit AS (
            SELECT
                substr(statistical_time, 1, 7) AS s_date,
                SUM({sales_revenue_expr}) AS bt_profit_sales,
                SUM({sales_volume_expr}) AS bt_profit_amount,
                SUM(CAST(COALESCE(total_income, '0') AS REAL)) AS bt_total_income,
                SUM({gross_profit_expr}) AS bt_gross_profit,
                CASE
                    WHEN SUM({sales_revenue_expr}) != 0
                    THEN SUM({gross_profit_expr}) * 100.0 / SUM({sales_revenue_expr})
                END AS bt_gross_margin_pct,
                SUM({profit_expr}) AS bt_operation_profit,
                CASE
                    WHEN SUM({sales_revenue_expr}) != 0
                    THEN SUM({profit_expr}) * 100.0 / SUM({sales_revenue_expr})
                END AS bt_operation_bonus_rate_pct,
                SUM(CAST(COALESCE(total_on_site_ad_spend, '0') AS REAL)) AS bt_ad_spend,
                SUM({ad_total_expr}) AS bt_promo_fee,
                SUM({ad_total_expr}) AS bt_ad_total_fee,
                SUM({fba_logistics_expr}) AS bt_logistics_fba_fee,
                SUM({inbound_logistics_expr}) AS bt_logistics_inbound_fee,
                SUM({purchase_cost_expr}) AS bt_purchase_cost,
                SUM({return_count_expr}) AS bt_return_count,
                COUNT(DISTINCT NULLIF(asin, '')) AS bt_profit_asin_count,
                MAX(etl_time) AS latest_etl_time
            FROM "{BT_PROFIT_TABLE}"
            WHERE country_code = ? AND firstType = ?
            GROUP BY substr(statistical_time, 1, 7)
        )
        SELECT
            market.s_date,
            market.raw_total_sales,
            market.raw_total_amount,
            market.raw_bt_sales,
            market.raw_bt_amount,
            market.raw_asin_count,
            market.raw_bt_asin_count,
            profit.bt_profit_sales,
            profit.bt_profit_amount,
            profit.bt_total_income,
            profit.bt_gross_profit,
            profit.bt_gross_margin_pct,
            profit.bt_operation_profit,
            profit.bt_operation_bonus_rate_pct,
            profit.bt_ad_spend,
            profit.bt_promo_fee,
            profit.bt_ad_total_fee,
            profit.bt_logistics_fba_fee,
            profit.bt_logistics_inbound_fee,
            profit.bt_purchase_cost,
            profit.bt_return_count,
            profit.bt_profit_asin_count,
            profit.latest_etl_time,
            CASE WHEN market.raw_bt_sales > 0 THEN profit.bt_profit_sales / market.raw_bt_sales ELSE 1 END AS sales_factor,
            CASE WHEN market.raw_bt_amount > 0 THEN profit.bt_profit_amount / market.raw_bt_amount ELSE 1 END AS amount_factor,
            market.raw_total_sales * CASE WHEN market.raw_bt_sales > 0 THEN profit.bt_profit_sales / market.raw_bt_sales ELSE 1 END AS corrected_total_sales,
            market.raw_total_amount * CASE WHEN market.raw_bt_amount > 0 THEN profit.bt_profit_amount / market.raw_bt_amount ELSE 1 END AS corrected_total_amount
        FROM market
        LEFT JOIN profit ON market.s_date = profit.s_date
        """
        ,
        (SOURCE_DATE, COUNTRY, BT_FIRST_TYPE),
    )
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_color_gel_correction_month ON "{CORRECTION_TABLE}"(s_date)')
    conn.commit()


def price_band_from_asp_sql(expr: str) -> str:
    return f"""
    CASE
      WHEN {expr} <= 0 THEN '{UNMAPPED}'
      WHEN {expr} < 5 THEN '0-4.99'
      WHEN {expr} < 10 THEN '5-9.99'
      WHEN {expr} < 15 THEN '10-14.99'
      WHEN {expr} < 20 THEN '15-19.99'
      WHEN {expr} < 25 THEN '20-24.99'
      WHEN {expr} < 30 THEN '25-29.99'
      WHEN {expr} < 35 THEN '30-34.99'
      WHEN {expr} < 40 THEN '35-39.99'
      WHEN {expr} < 45 THEN '40-44.99'
      WHEN {expr} < 50 THEN '45-49.99'
      WHEN {expr} < 55 THEN '50-54.99'
      WHEN {expr} < 60 THEN '55-59.99'
      ELSE '60+'
    END
    """


def create_corrected_standardized_table(conn: sqlite3.Connection, raw_std_table: str) -> None:
    conn.execute(f'DROP TABLE IF EXISTS "{CORRECTED_STD_TABLE}"')
    conn.execute(
        f"""
        CREATE TABLE "{CORRECTED_STD_TABLE}" AS
        SELECT
            std.s_date,
            std.asin,
            std.source_date,
            std.country_code,
            std.brand_raw,
            std.brand,
            std.title,
            std.image_url,
            std.product_url,
            std.is_bt,
            std.amount * COALESCE(cf.amount_factor, 1) AS amount,
            std.sales * COALESCE(cf.sales_factor, 1) AS sales,
            CASE
                WHEN std.amount * COALESCE(cf.amount_factor, 1) > 0
                THEN std.sales * COALESCE(cf.sales_factor, 1) / (std.amount * COALESCE(cf.amount_factor, 1))
                ELSE 0
            END AS asp,
            std.price,
            std.price_range_raw,
            std.price_range_clean,
            std.color_gel_category_old,
            std.color_gel_category_class,
            std.color_gel_color,
            std.color_gel_quantity,
            std.color_gel_is_hema_free,
            std.color_gel_one_color_one_impression,
            std.s04_segment_code,
            std.s04_segment_name,
            std.s05_price_band_standard,
            std.s05_color_family_standard,
            std.s05_compliance_standard,
            std.s05_compliance_status,
            std.s05_bottle_craft_standard,
            std.s05_color_count_standard,
            std.s05_gel_type_standard,
            std.standard_missing_fields,
            0 AS gross_profit,
            NULL AS gross_profit_rate,
            0 AS operation_bonus_profit,
            NULL AS operation_bonus_rate,
            0 AS ad_total_fee,
            0 AS logistics_fba_fee,
            0 AS logistics_inbound_fee,
            0 AS purchase_cost,
            0 AS return_count
        FROM "{raw_std_table}" std
        LEFT JOIN "{CORRECTION_TABLE}" cf ON std.s_date = cf.s_date
        WHERE std.is_bt = 0
          AND CAST(COALESCE(std.amount, 0) AS REAL) >= {MIN_MARKET_AMOUNT}
        """
    )
    asp_expr = "CASE WHEN p.sales_volume > 0 THEN p.sales_revenue / p.sales_volume ELSE 0 END"
    conn.execute(
        f"""
        INSERT INTO "{CORRECTED_STD_TABLE}" (
            s_date, asin, source_date, country_code, brand_raw, brand, title, image_url, product_url, is_bt,
            amount, sales, asp, price, price_range_raw, price_range_clean,
            color_gel_category_old, color_gel_category_class, color_gel_color, color_gel_quantity,
            color_gel_is_hema_free, color_gel_one_color_one_impression,
            s04_segment_code, s04_segment_name, s05_price_band_standard, s05_color_family_standard,
            s05_compliance_standard, s05_compliance_status, s05_bottle_craft_standard, s05_color_count_standard,
            s05_gel_type_standard, standard_missing_fields, gross_profit, gross_profit_rate,
            operation_bonus_profit, operation_bonus_rate, ad_total_fee, logistics_fba_fee,
            logistics_inbound_fee, purchase_cost, return_count
        )
        WITH bt_attr_monthly AS (
            SELECT
                s_date, asin,
                MAX(NULLIF(source_date, '')) AS source_date,
                MAX(NULLIF(country_code, '')) AS country_code,
                MAX(NULLIF(brand_raw, '')) AS brand_raw,
                MAX(NULLIF(brand, '')) AS brand,
                MAX(NULLIF(title, '')) AS title,
                MAX(NULLIF(image_url, '')) AS image_url,
                MAX(NULLIF(product_url, '')) AS product_url,
                MAX(CASE WHEN price > 0 THEN price END) AS price,
                MAX(NULLIF(price_range_raw, '')) AS price_range_raw,
                MAX(NULLIF(price_range_clean, '')) AS price_range_clean,
                MAX(NULLIF(color_gel_category_old, '')) AS color_gel_category_old,
                MAX(NULLIF(color_gel_category_class, '')) AS color_gel_category_class,
                MAX(NULLIF(color_gel_color, '')) AS color_gel_color,
                MAX(NULLIF(color_gel_quantity, '')) AS color_gel_quantity,
                MAX(NULLIF(color_gel_is_hema_free, '')) AS color_gel_is_hema_free,
                MAX(NULLIF(color_gel_one_color_one_impression, '')) AS color_gel_one_color_one_impression,
                MAX(NULLIF(s04_segment_code, '')) AS s04_segment_code,
                MAX(NULLIF(s04_segment_name, '')) AS s04_segment_name,
                MAX(
                    CASE
                        WHEN s05_price_band_standard IS NOT NULL
                         AND s05_price_band_standard != ''
                         AND s05_price_band_standard != '未映射/待确认'
                        THEN s05_price_band_standard
                    END
                ) AS s05_price_band_standard,
                MAX(NULLIF(s05_color_family_standard, '')) AS s05_color_family_standard,
                MAX(NULLIF(s05_compliance_standard, '')) AS s05_compliance_standard,
                MAX(NULLIF(s05_compliance_status, '')) AS s05_compliance_status,
                MAX(NULLIF(s05_bottle_craft_standard, '')) AS s05_bottle_craft_standard,
                MAX(NULLIF(s05_color_count_standard, '')) AS s05_color_count_standard,
                MAX(NULLIF(s05_gel_type_standard, '')) AS s05_gel_type_standard,
                MAX(NULLIF(standard_missing_fields, '')) AS standard_missing_fields
            FROM "{raw_std_table}"
            WHERE is_bt = 1
              AND CAST(COALESCE(amount, 0) AS REAL) >= {MIN_MARKET_AMOUNT}
            GROUP BY s_date, asin
        ),
        bt_attr AS (
            SELECT *
            FROM (
                SELECT
                    bt_attr_monthly.*,
                    ROW_NUMBER() OVER (PARTITION BY asin ORDER BY s_date DESC) AS rn
                FROM bt_attr_monthly
            )
            WHERE rn = 1
        ),
        p AS (
            SELECT
                s_date, asin,
                SUM(sales_volume) AS sales_volume,
                SUM(sales_revenue) AS sales_revenue,
                SUM(gross_profit) AS gross_profit,
                SUM(operation_bonus_profit) AS operation_bonus_profit,
                SUM(total_promo_fee) AS ad_total_fee,
                SUM(logistics_transaction_fee) AS logistics_fba_fee,
                SUM(inbound_shipping_cost) AS logistics_inbound_fee,
                SUM(product_cost) AS purchase_cost,
                SUM(after_quantity) AS return_count
            FROM "{BT_PROFIT_ASIN_TABLE}"
            WHERE country_code = ? AND firstType = ?
              AND s_date IN (
                  SELECT DISTINCT s_date
                  FROM "{raw_std_table}"
                  WHERE source_date = ?
              )
              AND asin IS NOT NULL AND asin != ''
            GROUP BY s_date, asin
        )
        SELECT
            p.s_date,
            p.asin,
            ? AS source_date,
            ? AS country_code,
            COALESCE(a.brand_raw, ?) AS brand_raw,
            COALESCE(a.brand, ?) AS brand,
            COALESCE(a.title, '') AS title,
            COALESCE(a.image_url, '') AS image_url,
            COALESCE(a.product_url, 'https://www.amazon.com/dp/' || p.asin) AS product_url,
            1 AS is_bt,
            p.sales_volume AS amount,
            p.sales_revenue AS sales,
            {asp_expr} AS asp,
            COALESCE(a.price, {asp_expr}) AS price,
            COALESCE(a.price_range_raw, '') AS price_range_raw,
            COALESCE(a.price_range_clean, '') AS price_range_clean,
            COALESCE(a.color_gel_category_old, '') AS color_gel_category_old,
            COALESCE(a.color_gel_category_class, '') AS color_gel_category_class,
            COALESCE(a.color_gel_color, '') AS color_gel_color,
            COALESCE(a.color_gel_quantity, '') AS color_gel_quantity,
            COALESCE(a.color_gel_is_hema_free, '') AS color_gel_is_hema_free,
            COALESCE(a.color_gel_one_color_one_impression, '') AS color_gel_one_color_one_impression,
            COALESCE(a.s04_segment_code, 's04-unmapped') AS s04_segment_code,
            COALESCE(a.s04_segment_name, ?) AS s04_segment_name,
            COALESCE(a.s05_price_band_standard, {price_band_from_asp_sql(asp_expr)}) AS s05_price_band_standard,
            COALESCE(a.s05_color_family_standard, ?) AS s05_color_family_standard,
            COALESCE(a.s05_compliance_standard, ?) AS s05_compliance_standard,
            COALESCE(a.s05_compliance_status, 'source_missing') AS s05_compliance_status,
            COALESCE(a.s05_bottle_craft_standard, ?) AS s05_bottle_craft_standard,
            COALESCE(a.s05_color_count_standard, ?) AS s05_color_count_standard,
            COALESCE(a.s05_gel_type_standard, ?) AS s05_gel_type_standard,
            CASE
                WHEN a.asin IS NULL THEN 'missing_competition_attribute'
                ELSE NULLIF(
                    TRIM(
                        REPLACE(
                            ',' || COALESCE(a.standard_missing_fields, '') || ',',
                            ',price_range,',
                            ','
                        ),
                        ','
                    ),
                    ''
                )
            END AS standard_missing_fields,
            p.gross_profit AS gross_profit,
            CASE WHEN p.sales_revenue != 0 THEN p.gross_profit * 100.0 / p.sales_revenue END AS gross_profit_rate,
            p.operation_bonus_profit AS operation_bonus_profit,
            CASE WHEN p.sales_revenue != 0 THEN p.operation_bonus_profit * 100.0 / p.sales_revenue END AS operation_bonus_rate,
            p.ad_total_fee AS ad_total_fee,
            p.logistics_fba_fee AS logistics_fba_fee,
            p.logistics_inbound_fee AS logistics_inbound_fee,
            p.purchase_cost AS purchase_cost,
            p.return_count AS return_count
        FROM p
        LEFT JOIN bt_attr a ON p.asin = a.asin
        WHERE p.sales_revenue != 0 OR p.sales_volume != 0
        """,
        (
            COUNTRY,
            BT_FIRST_TYPE,
            SOURCE_DATE,
            SOURCE_DATE,
            COUNTRY,
            BT_BRAND,
            BT_BRAND,
            UNMAPPED,
            UNMAPPED,
            UNMAPPED,
            UNMAPPED,
            UNMAPPED,
            UNMAPPED,
        ),
    )
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_std_corrected_month ON "{CORRECTED_STD_TABLE}"(s_date)')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_std_corrected_asin ON "{CORRECTED_STD_TABLE}"(asin, s_date)')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_std_corrected_segment ON "{CORRECTED_STD_TABLE}"(s_date, s04_segment_code)')
    conn.commit()


def aggregate_summary(conn: sqlite3.Connection, table_name: str, dimension_name: str, value_expr: str, where_extra: str = "") -> None:
    conn.execute(
        f"""
        INSERT INTO "{CORRECTED_SUMMARY_TABLE}"
        SELECT
            s_date,
            ? AS source_date,
            'color_gel' AS product_line_name,
            ? AS dimension_name,
            {value_expr} AS dimension_value,
            SUM(sales) AS total_sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(amount) AS total_amount,
            SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END) AS bt_amount,
            COUNT(DISTINCT asin) AS asin_count,
            COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END) AS bt_asin_count,
            SUM(sales) / NULLIF(SUM(amount), 0) AS avg_asp,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) / NULLIF(SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END), 0) AS bt_avg_asp
        FROM "{table_name}"
        WHERE source_date = ? {where_extra}
        GROUP BY s_date, dimension_value
        """,
        (SOURCE_DATE, dimension_name, SOURCE_DATE),
    )


def create_corrected_summary(conn: sqlite3.Connection) -> None:
    conn.execute(f'DROP TABLE IF EXISTS "{CORRECTED_SUMMARY_TABLE}"')
    conn.execute(
        f"""
        CREATE TABLE "{CORRECTED_SUMMARY_TABLE}" (
            s_date TEXT,
            source_date TEXT,
            product_line_name TEXT,
            dimension_name TEXT,
            dimension_value TEXT,
            total_sales REAL,
            bt_sales REAL,
            total_amount REAL,
            bt_amount REAL,
            asin_count INTEGER,
            bt_asin_count INTEGER,
            avg_asp REAL,
            bt_avg_asp REAL
        )
        """
    )
    aggregate_summary(conn, CORRECTED_STD_TABLE, "_total", "'_all'")
    for dim_name, field in [
        ("brand", "brand"),
        ("gel_type", "s05_gel_type_standard"),
        ("gel_subtype", "s04_segment_name"),
        ("color_family", "s05_color_family_standard"),
        ("color_count", "s05_color_count_standard"),
        ("hema_free", "s05_compliance_standard"),
        ("one_color_print", "s05_bottle_craft_standard"),
        ("price_range", "s05_price_band_standard"),
    ]:
        aggregate_summary(
            conn,
            CORRECTED_STD_TABLE,
            dim_name,
            f'"{field}"',
            f'AND "{field}" IS NOT NULL AND "{field}" != \'\'',
        )
    conn.execute(
        f"""
        INSERT INTO "{CORRECTED_SUMMARY_TABLE}"
        SELECT
            s_date, source_date, '_cross_pl', '_total', '_all',
            total_sales, bt_sales, total_amount, bt_amount,
            asin_count, bt_asin_count, avg_asp, bt_avg_asp
        FROM "{CORRECTED_SUMMARY_TABLE}"
        WHERE product_line_name = 'color_gel'
          AND dimension_name = '_total'
          AND dimension_value = '_all'
        """
    )
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_summary_corrected_lookup ON "{CORRECTED_SUMMARY_TABLE}"(product_line_name, dimension_name, s_date)')
    conn.commit()


def replace_working_tables(conn: sqlite3.Connection) -> None:
    conn.execute(f'DROP TABLE IF EXISTS "{SOURCE_STD_TABLE}"')
    conn.execute(f'CREATE TABLE "{SOURCE_STD_TABLE}" AS SELECT * FROM "{CORRECTED_STD_TABLE}"')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_std_month ON "{SOURCE_STD_TABLE}"(s_date)')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_std_asin ON "{SOURCE_STD_TABLE}"(asin, s_date)')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_std_segment ON "{SOURCE_STD_TABLE}"(s_date, s04_segment_code)')

    conn.execute(
        f"""
        DELETE FROM "{SOURCE_SUMMARY_TABLE}"
        WHERE product_line_name = 'color_gel'
           OR (product_line_name = '_cross_pl' AND source_date = ?)
        """,
        (SOURCE_DATE,),
    )
    conn.execute(f'INSERT INTO "{SOURCE_SUMMARY_TABLE}" SELECT * FROM "{CORRECTED_SUMMARY_TABLE}"')
    conn.commit()


def rows(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    out: list[dict[str, Any]] = []
    for row in conn.execute(sql, args).fetchall():
        item = dict(row)
        for key, value in item.items():
            if isinstance(value, float):
                item[key] = round(value, 2)
        out.append(item)
    return out


def raw_rows(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    return [dict(row) for row in conn.execute(sql, args).fetchall()]


def generate_corrected_results(conn: sqlite3.Connection) -> dict[str, Any]:
    latest = ASOF_MONTH
    base_results = json.loads(OLD_RESULTS_BACKUP.read_text(encoding="utf-8") if OLD_RESULTS_BACKUP.exists() else OLD_RESULTS.read_text(encoding="utf-8"))
    trend_rows = rows(
        conn,
        """
        SELECT s_date, source_date, total_sales, total_amount
        FROM mid_monthly_summary
        WHERE product_line_name = '_cross_pl'
          AND s_date <= ?
        ORDER BY source_date, s_date
        """,
        (latest,),
    )
    base_results["M1_1_market_trend"] = [
        {
            "s_date": row["s_date"],
            "source_date": row["source_date"],
            "total_sales": round(float(row["total_sales"] or 0), 2),
            "total_amount": round(float(row["total_amount"] or 0), 2),
        }
        for row in trend_rows
    ]
    base_results["M1_2_bt_share"] = rows(
        conn,
        """
        SELECT
            s_date,
            total_sales,
            bt_sales,
            ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_share_pct,
            total_amount,
            bt_amount,
            ROUND(bt_amount * 100.0 / NULLIF(total_amount, 0), 2) AS bt_amount_share_pct
        FROM mid_monthly_summary
        WHERE product_line_name = 'color_gel'
          AND dimension_name = '_total'
          AND dimension_value = '_all'
          AND s_date <= ?
        ORDER BY s_date
        """,
        (latest,),
    )
    base_results["M1_3_asp_comparison"] = rows(
        conn,
        """
        SELECT
            s_date,
            avg_asp,
            bt_avg_asp,
            ROUND((bt_avg_asp - avg_asp) * 100.0 / NULLIF(avg_asp, 0), 2) AS asp_premium_pct
        FROM mid_monthly_summary
        WHERE product_line_name = 'color_gel'
          AND dimension_name = '_total'
          AND dimension_value = '_all'
          AND s_date <= ?
        ORDER BY s_date
        """,
        (latest,),
    )
    base_results["M1_4_recent_13m"] = rows(
        conn,
        """
        SELECT s_date, total_sales, bt_sales, total_amount, bt_amount
        FROM mid_monthly_summary
        WHERE product_line_name = 'color_gel'
          AND dimension_name = '_total'
          AND dimension_value = '_all'
          AND s_date <= ?
        ORDER BY s_date DESC
        LIMIT 13
        """,
        (latest,),
    )
    base_results["M1_5_bt_profitability"] = rows(
        conn,
        f"""
        SELECT
            s_date,
            bt_profit_sales AS bt_sales,
            bt_gross_profit,
            bt_gross_margin_pct,
            bt_operation_profit AS bt_profit_amount,
            bt_operation_bonus_rate_pct AS bt_profit_rate_pct,
            bt_ad_total_fee,
            bt_logistics_fba_fee,
            bt_logistics_inbound_fee,
            bt_purchase_cost,
            bt_return_count,
            bt_ad_spend AS bt_on_site_ad_spend,
            bt_promo_fee
        FROM "{CORRECTION_TABLE}"
        WHERE s_date <= ?
        ORDER BY s_date
        """,
        (latest,),
    )
    total_sales = conn.execute(
        """
        SELECT total_sales
        FROM mid_monthly_summary
        WHERE product_line_name='color_gel'
          AND dimension_name='_total'
          AND dimension_value='_all'
          AND s_date=?
        """,
        (latest,),
    ).fetchone()[0]
    brand_rows = rows(
        conn,
        """
        SELECT
            dimension_value AS brand,
            total_sales,
            total_amount,
            avg_asp,
            asin_count,
            bt_sales,
            ROUND(total_sales * 100.0 / NULLIF(?, 0), 2) AS market_share_pct
        FROM mid_monthly_summary
        WHERE product_line_name = 'color_gel'
          AND dimension_name = 'brand'
          AND s_date = ?
          AND dimension_value IS NOT NULL AND dimension_value != ''
        ORDER BY total_sales DESC
        LIMIT 10
        """,
        (total_sales, latest),
    )
    bt_brands = {"beetles gel polish", "btartbox", "btartboxnails"}
    for row in brand_rows:
        row["is_bt"] = 1 if str(row.get("brand") or "").strip().lower() in bt_brands else 0
    base_results["M2_1_top10_brands"] = brand_rows
    base_results["M2_1_month"] = latest
    base_results["M2_2_top10_asins"] = rows(
        conn,
        f"""
        SELECT
            asin,
            brand,
            substr(COALESCE(title,''), 1, 120) AS title,
            sales,
            amount,
            asp,
            is_bt,
            image_url,
            product_url
        FROM "{SOURCE_STD_TABLE}"
        WHERE source_date = ?
          AND s_date = ?
        ORDER BY sales DESC
        LIMIT 10
        """,
        (SOURCE_DATE, latest),
    )
    base_results["M2_3_brand_asp"] = [
        {"brand": row["brand"], "avg_asp": row["avg_asp"], "total_sales": row["total_sales"]}
        for row in brand_rows
    ]
    base_results["M2_4_new_asins"] = rows(
        conn,
        f"""
        WITH prev_asins AS (
            SELECT DISTINCT asin
            FROM "{SOURCE_STD_TABLE}"
            WHERE source_date = ?
              AND s_date < ?
              AND is_bt = 1
        )
        SELECT
            asin,
            brand,
            substr(COALESCE(title,''), 1, 120) AS title,
            sales,
            amount,
            asp,
            is_bt,
            image_url
        FROM "{SOURCE_STD_TABLE}"
        WHERE source_date = ?
          AND s_date = ?
          AND is_bt = 1
          AND asin NOT IN (SELECT asin FROM prev_asins)
        ORDER BY sales DESC
        LIMIT 20
        """,
        (SOURCE_DATE, latest, SOURCE_DATE, latest),
    )
    base_results["M2_4_month"] = latest
    correction_row = raw_rows(conn, f'SELECT * FROM "{CORRECTION_TABLE}" WHERE s_date=? LIMIT 1', (latest,))
    base_results.setdefault("data_quality", {})["bt_profit_correction"] = correction_row[0] if correction_row else {}
    return base_results


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def create_audit(conn: sqlite3.Connection, results: dict[str, Any]) -> dict[str, Any]:
    correction = raw_rows(conn, f'SELECT * FROM "{CORRECTION_TABLE}" WHERE s_date=? LIMIT 1', (ASOF_MONTH,))
    summary = rows(
        conn,
        """
        SELECT total_sales, bt_sales, total_amount, bt_amount,
               ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_share_pct
        FROM mid_monthly_summary
        WHERE product_line_name='color_gel'
          AND dimension_name='_total'
          AND dimension_value='_all'
          AND s_date=?
        LIMIT 1
        """,
        (ASOF_MONTH,),
    )
    beginner = rows(
        conn,
        f"""
        SELECT
            COUNT(*) AS rows_cnt,
            SUM(CAST(COALESCE(sales_revenue, '0') AS REAL)) AS sales_revenue
        FROM "{BT_PROFIT_TABLE}"
        WHERE substr(statistical_time, 1, 7)=?
          AND country_code=?
          AND firstType='\u5f69\u80f6\u521d\u5b66\u8005\u5957\u88c5'
        """,
        (ASOF_MONTH, COUNTRY),
    )
    audit = {
        "asof_month": ASOF_MONTH,
        "source_profit_table": PROFIT_TABLE,
        "metric_definitions_file": METRIC_DEFINITIONS_PATH.name,
        "metric_definitions_version": METRIC_DEFINITIONS.get("version"),
        "bt_profit_table": BT_PROFIT_TABLE,
        "bt_profit_asin_table": BT_PROFIT_ASIN_TABLE,
        "standardized_backup_table": RAW_STD_BACKUP,
        "summary_backup_table": RAW_SUMMARY_BACKUP,
        "corrected_standardized_table": SOURCE_STD_TABLE,
        "correction_factor_table": CORRECTION_TABLE,
        "correction": correction[0] if correction else {},
        "corrected_summary": summary[0] if summary else {},
        "excluded_beginner_set_us": beginner[0] if beginner else {},
        "result_files": [str(OLD_RESULTS.name), str(CORRECTED_RESULTS.name)],
    }
    write_json(AUDIT_PATH, audit)
    return audit


def main(skip_fetch: bool = False) -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    try:
        ensure_backup(conn, SOURCE_STD_TABLE, RAW_STD_BACKUP)
        ensure_backup(conn, SOURCE_SUMMARY_TABLE, RAW_SUMMARY_BACKUP)
        raw_std_input = SOURCE_STD_TABLE
        if "gross_profit" in table_columns(conn, SOURCE_STD_TABLE):
            raw_std_input = RAW_STD_BACKUP
        if not skip_fetch:
            fetch_latest_profit_snapshots(conn)
        create_profit_aggregates(conn)
        create_correction_factors(conn, raw_std_input)
        create_corrected_standardized_table(conn, raw_std_input)
        create_corrected_summary(conn)
        replace_working_tables(conn)

        if OLD_RESULTS.exists() and not OLD_RESULTS_BACKUP.exists():
            shutil.copy2(OLD_RESULTS, OLD_RESULTS_BACKUP)
        results = generate_corrected_results(conn)
        write_json(CORRECTED_RESULTS, results)
        write_json(OLD_RESULTS, results)
        audit = create_audit(conn, results)
        print(json.dumps(audit, ensure_ascii=False, indent=2), flush=True)
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-fetch", action="store_true", help="Reuse existing mid_bt_profit_monthly in SQLite.")
    args = parser.parse_args()
    main(skip_fetch=args.skip_fetch)
