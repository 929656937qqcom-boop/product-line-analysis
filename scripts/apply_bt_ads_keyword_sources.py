from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import date
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"

ADS_TABLE = "ads.ads_mkt_month_sid_asin_metrics_summary"
KEYWORD_TABLE = "ods.ods_sqt_bi_bi_amazon_asin_view_df"
PROFIT_TABLE = "dws.dws_profit_month_realtime_report_di"

ADS_ASIN_TABLE = "mid_bt_ads_monthly_asin"
ADS_SUMMARY_TABLE = "mid_bt_ads_monthly_summary"
KW_QUERY_4W_TABLE = "mid_bt_search_query_4w_summary"
KW_ASIN_4W_TABLE = "mid_bt_search_query_asin_4w"

BT_FIRST_TYPE = "彩胶"
COUNTRY_CODE = "US"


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


def value_for_sqlite(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


def recreate_table(conn: sqlite3.Connection, table_name: str, columns: list[tuple[str, str]]) -> None:
    conn.execute(f'DROP TABLE IF EXISTS "{table_name}"')
    conn.execute(
        f'CREATE TABLE "{table_name}" ({", ".join(f"{name} {typ}" for name, typ in columns)})'
    )
    conn.commit()


def insert_rows(conn: sqlite3.Connection, table_name: str, columns: list[str], rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    placeholders = ", ".join("?" for _ in columns)
    col_names = ", ".join(f'"{col}"' for col in columns)
    conn.executemany(
        f'INSERT INTO "{table_name}" ({col_names}) VALUES ({placeholders})',
        [tuple(value_for_sqlite(row.get(col)) for col in columns) for row in rows],
    )
    conn.commit()


def fetch_ads_asin_rows(mysql_conn: pymysql.connections.Connection, start_month: str, end_month: str) -> list[dict[str, Any]]:
    with mysql_conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT
                DATE_FORMAT(time_day, '%%Y-%%m') AS s_date,
                asin,
                MAX(sid_name) AS sid_name,
                MAX(product_status) AS product_status,
                MAX(firstType) AS firstType,
                MAX(secondType) AS secondType,
                MAX(detailType) AS detailType,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Impressions' THEN COALESCE(metrics_value,0) ELSE 0 END) AS impressions,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Clicks' THEN COALESCE(metrics_value,0) ELSE 0 END) AS clicks,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSpend' THEN COALESCE(metrics_value,0) ELSE 0 END) AS ad_spend,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdOrderCount' THEN COALESCE(metrics_value,0) ELSE 0 END) AS ad_orders,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSalesAmount' THEN COALESCE(metrics_value,0) ELSE 0 END) AS ad_sales,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_OrderCount' THEN COALESCE(metrics_value,0) ELSE 0 END) AS total_orders,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Sales' THEN COALESCE(metrics_value,0) ELSE 0 END) AS total_units,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_SalesAmount' THEN COALESCE(metrics_value,0) ELSE 0 END) AS total_sales,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_SessionsTotal' THEN COALESCE(metrics_value,0) ELSE 0 END) AS sessions,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Clicks' THEN COALESCE(metrics_value,0) ELSE 0 END) * 100.0 /
                    NULLIF(SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Impressions' THEN COALESCE(metrics_value,0) ELSE 0 END),0) AS ctr_pct,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdOrderCount' THEN COALESCE(metrics_value,0) ELSE 0 END) * 100.0 /
                    NULLIF(SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Clicks' THEN COALESCE(metrics_value,0) ELSE 0 END),0) AS ad_cvr_pct,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSpend' THEN COALESCE(metrics_value,0) ELSE 0 END) /
                    NULLIF(SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_Clicks' THEN COALESCE(metrics_value,0) ELSE 0 END),0) AS cpc,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSpend' THEN COALESCE(metrics_value,0) ELSE 0 END) * 100.0 /
                    NULLIF(SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSalesAmount' THEN COALESCE(metrics_value,0) ELSE 0 END),0) AS acos_pct,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSalesAmount' THEN COALESCE(metrics_value,0) ELSE 0 END) /
                    NULLIF(SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSpend' THEN COALESCE(metrics_value,0) ELSE 0 END),0) AS roas,
                SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_AdSpend' THEN COALESCE(metrics_value,0) ELSE 0 END) * 100.0 /
                    NULLIF(SUM(CASE WHEN metrics_code='ato_month_amz_sid_asin_ad_SalesAmount' THEN COALESCE(metrics_value,0) ELSE 0 END),0) AS ads_tacos_pct
            FROM {ADS_TABLE}
            WHERE country_code=%s
              AND firstType=%s
              AND time_day >= %s
              AND time_day < %s
            GROUP BY DATE_FORMAT(time_day, '%%Y-%%m'), asin
            ORDER BY s_date, asin
            LIMIT 50000
            """,
            (COUNTRY_CODE, BT_FIRST_TYPE, start_month, end_month),
        )
        return cur.fetchall()


def fetch_keyword_rows(
    mysql_conn: pymysql.connections.Connection,
    report_month: str,
    start_date: str,
    end_date: str,
    asin_month: str | None = None,
) -> list[dict[str, Any]]:
    month_start = parse_month(asin_month or report_month)
    next_month = add_months(month_start, 1)
    with mysql_conn.cursor() as cur:
        cur.execute(
            f"""
            WITH profit_latest AS (
                SELECT statistical_time, MAX(etl_time) latest_etl_time
                FROM {PROFIT_TABLE}
                WHERE statistical_time >= %s AND statistical_time < %s
                GROUP BY statistical_time
            ),
            bt_asins AS (
                SELECT DISTINCT p.asin
                FROM {PROFIT_TABLE} p
                JOIN profit_latest l
                  ON p.statistical_time=l.statistical_time
                 AND p.etl_time=l.latest_etl_time
                WHERE p.country_code=%s
                  AND p.firstType=%s
                  AND p.asin IS NOT NULL AND p.asin!=''
            ),
            kw AS (
                SELECT k.*
                FROM {KEYWORD_TABLE} k
                JOIN bt_asins b ON k.asin=b.asin
                WHERE k.pullStartDate >= %s
                  AND k.pullEndDate <= %s
            ),
            period_query AS (
                SELECT
                    searchQuery AS search_query,
                    pullStartDate AS period_start,
                    pullEndDate AS period_end,
                    COUNT(*) AS row_count,
                    COUNT(DISTINCT asin) AS asin_count,
                    MAX(COALESCE(searchQueryQty,0)) AS query_qty,
                    MAX(COALESCE(exposureTotalQty,0)) AS exposure_total,
                    SUM(COALESCE(exposureAsinQty,0)) AS exposure_asin,
                    MAX(COALESCE(hitsTotal,0)) AS hits_total,
                    SUM(COALESCE(hitsAsinQty,0)) AS hits_asin,
                    MAX(COALESCE(shoppingTrolleyTotal,0)) AS cart_total,
                    SUM(COALESCE(shoppingTrolleyAsinQty,0)) AS cart_asin,
                    MAX(COALESCE(purchasesTotal,0)) AS purchase_total,
                    SUM(COALESCE(purchasesAsinQty,0)) AS purchase_asin
                FROM kw
                GROUP BY searchQuery, pullStartDate, pullEndDate
            ),
            query_asins AS (
                SELECT searchQuery AS search_query, COUNT(DISTINCT asin) AS asin_count
                FROM kw
                GROUP BY searchQuery
            )
            SELECT
                %s AS report_month,
                %s AS window_start,
                %s AS window_end,
                pq.search_query,
                SUM(pq.row_count) AS row_count,
                MAX(qa.asin_count) AS asin_count,
                SUM(pq.query_qty) AS query_qty,
                SUM(pq.exposure_total) AS exposure_total,
                SUM(pq.exposure_asin) AS exposure_asin,
                SUM(pq.hits_total) AS hits_total,
                SUM(pq.hits_asin) AS hits_asin,
                SUM(pq.cart_total) AS cart_total,
                SUM(pq.cart_asin) AS cart_asin,
                SUM(pq.purchase_total) AS purchase_total,
                SUM(pq.purchase_asin) AS purchase_asin,
                SUM(pq.exposure_asin)*100.0/NULLIF(SUM(pq.exposure_total),0) AS exposure_share_pct,
                SUM(pq.hits_asin)*100.0/NULLIF(SUM(pq.hits_total),0) AS click_share_pct,
                SUM(pq.cart_asin)*100.0/NULLIF(SUM(pq.cart_total),0) AS cart_share_pct,
                SUM(pq.purchase_asin)*100.0/NULLIF(SUM(pq.purchase_total),0) AS purchase_share_pct,
                SUM(pq.hits_asin)*100.0/NULLIF(SUM(pq.exposure_asin),0) AS asin_ctr_pct,
                SUM(pq.cart_asin)*100.0/NULLIF(SUM(pq.hits_asin),0) AS asin_cart_rate_pct,
                SUM(pq.purchase_asin)*100.0/NULLIF(SUM(pq.cart_asin),0) AS asin_purchase_rate_from_cart_pct
            FROM period_query pq
            JOIN query_asins qa ON pq.search_query=qa.search_query
            GROUP BY pq.search_query
            ORDER BY purchase_asin DESC, hits_asin DESC
            LIMIT 50000
            """,
            (
                month_start.isoformat(),
                next_month.isoformat(),
                COUNTRY_CODE,
                BT_FIRST_TYPE,
                start_date,
                end_date,
                report_month,
                start_date,
                end_date,
            ),
        )
        return cur.fetchall()


def fetch_keyword_asin_rows(
    mysql_conn: pymysql.connections.Connection,
    report_month: str,
    start_date: str,
    end_date: str,
    asin_month: str | None = None,
    batch_size: int = 50000,
) -> list[dict[str, Any]]:
    month_start = parse_month(asin_month or report_month)
    next_month = add_months(month_start, 1)
    rows: list[dict[str, Any]] = []
    offset = 0
    with mysql_conn.cursor() as cur:
        while True:
            cur.execute(
                f"""
                WITH profit_latest AS (
                    SELECT statistical_time, MAX(etl_time) latest_etl_time
                    FROM {PROFIT_TABLE}
                    WHERE statistical_time >= %s AND statistical_time < %s
                    GROUP BY statistical_time
                ),
                bt_asins AS (
                    SELECT DISTINCT p.asin
                    FROM {PROFIT_TABLE} p
                    JOIN profit_latest l
                      ON p.statistical_time=l.statistical_time
                     AND p.etl_time=l.latest_etl_time
                    WHERE p.country_code=%s
                      AND p.firstType=%s
                      AND p.asin IS NOT NULL AND p.asin!=''
                ),
                kw AS (
                    SELECT k.*
                    FROM {KEYWORD_TABLE} k
                    JOIN bt_asins b ON k.asin=b.asin
                    WHERE k.pullStartDate >= %s
                      AND k.pullEndDate <= %s
                )
                SELECT
                    %s AS report_month,
                    %s AS window_start,
                    %s AS window_end,
                    asin,
                    searchQuery AS search_query,
                    pullStartDate AS period_start,
                    pullEndDate AS period_end,
                    COUNT(*) AS row_count,
                    MAX(COALESCE(searchQueryQty,0)) AS query_qty,
                    MAX(COALESCE(exposureTotalQty,0)) AS exposure_total,
                    SUM(COALESCE(exposureAsinQty,0)) AS exposure_asin,
                    MAX(COALESCE(hitsTotal,0)) AS hits_total,
                    SUM(COALESCE(hitsAsinQty,0)) AS hits_asin,
                    MAX(COALESCE(shoppingTrolleyTotal,0)) AS cart_total,
                    SUM(COALESCE(shoppingTrolleyAsinQty,0)) AS cart_asin,
                    MAX(COALESCE(purchasesTotal,0)) AS purchase_total,
                    SUM(COALESCE(purchasesAsinQty,0)) AS purchase_asin,
                    SUM(COALESCE(hitsAsinQty,0))*100.0/NULLIF(SUM(COALESCE(exposureAsinQty,0)),0) AS asin_ctr_pct,
                    SUM(COALESCE(shoppingTrolleyAsinQty,0))*100.0/NULLIF(SUM(COALESCE(hitsAsinQty,0)),0) AS asin_cart_rate_pct,
                    SUM(COALESCE(purchasesAsinQty,0))*100.0/NULLIF(SUM(COALESCE(shoppingTrolleyAsinQty,0)),0) AS asin_purchase_rate_from_cart_pct
                FROM kw
                GROUP BY asin, searchQuery, pullStartDate, pullEndDate
                ORDER BY asin, searchQuery, pullStartDate, pullEndDate
                LIMIT %s OFFSET %s
                """,
                (
                    month_start.isoformat(),
                    next_month.isoformat(),
                    COUNTRY_CODE,
                    BT_FIRST_TYPE,
                    start_date,
                    end_date,
                    report_month,
                    start_date,
                    end_date,
                    batch_size,
                    offset,
                ),
            )
            batch = cur.fetchall()
            rows.extend(batch)
            print(f"[{KW_ASIN_4W_TABLE}] {report_month} offset {offset}: {len(batch)} rows")
            if len(batch) < batch_size:
                break
            offset += batch_size
    return rows


def write_ads_tables(sqlite_conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    columns = [
        ("s_date", "TEXT"),
        ("asin", "TEXT"),
        ("sid_name", "TEXT"),
        ("product_status", "TEXT"),
        ("firstType", "TEXT"),
        ("secondType", "TEXT"),
        ("detailType", "TEXT"),
        ("impressions", "REAL"),
        ("clicks", "REAL"),
        ("ad_spend", "REAL"),
        ("ad_orders", "REAL"),
        ("ad_sales", "REAL"),
        ("total_orders", "REAL"),
        ("total_units", "REAL"),
        ("total_sales", "REAL"),
        ("sessions", "REAL"),
        ("ctr_pct", "REAL"),
        ("ad_cvr_pct", "REAL"),
        ("cpc", "REAL"),
        ("acos_pct", "REAL"),
        ("roas", "REAL"),
        ("ads_tacos_pct", "REAL"),
    ]
    recreate_table(sqlite_conn, ADS_ASIN_TABLE, columns)
    insert_rows(sqlite_conn, ADS_ASIN_TABLE, [name for name, _ in columns], rows)
    sqlite_conn.execute(f'CREATE INDEX idx_ads_asin_month ON "{ADS_ASIN_TABLE}"(s_date, asin)')

    sqlite_conn.execute(f'DROP TABLE IF EXISTS "{ADS_SUMMARY_TABLE}"')
    sqlite_conn.execute(
        f"""
        CREATE TABLE "{ADS_SUMMARY_TABLE}" AS
        SELECT
            s_date,
            COUNT(DISTINCT asin) AS asin_count,
            SUM(impressions) AS impressions,
            SUM(clicks) AS clicks,
            SUM(ad_spend) AS ad_spend,
            SUM(ad_orders) AS ad_orders,
            SUM(ad_sales) AS ad_sales,
            SUM(total_orders) AS total_orders,
            SUM(total_units) AS total_units,
            SUM(total_sales) AS total_sales,
            SUM(sessions) AS sessions,
            SUM(clicks) * 100.0 / NULLIF(SUM(impressions),0) AS ctr_pct,
            SUM(ad_orders) * 100.0 / NULLIF(SUM(clicks),0) AS ad_cvr_pct,
            SUM(total_orders) * 100.0 / NULLIF(SUM(sessions),0) AS total_cvr_pct,
            SUM(ad_spend) / NULLIF(SUM(clicks),0) AS cpc,
            SUM(ad_spend) * 100.0 / NULLIF(SUM(ad_sales),0) AS acos_pct,
            SUM(ad_sales) / NULLIF(SUM(ad_spend),0) AS roas,
            SUM(ad_spend) * 100.0 / NULLIF(SUM(total_sales),0) AS ads_tacos_pct
        FROM "{ADS_ASIN_TABLE}"
        GROUP BY s_date
        """
    )
    sqlite_conn.execute(f'CREATE INDEX idx_ads_summary_month ON "{ADS_SUMMARY_TABLE}"(s_date)')
    sqlite_conn.commit()


def write_keyword_table(sqlite_conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    columns = [
        ("report_month", "TEXT"),
        ("window_start", "TEXT"),
        ("window_end", "TEXT"),
        ("search_query", "TEXT"),
        ("row_count", "INTEGER"),
        ("asin_count", "INTEGER"),
        ("query_qty", "REAL"),
        ("exposure_total", "REAL"),
        ("exposure_asin", "REAL"),
        ("hits_total", "REAL"),
        ("hits_asin", "REAL"),
        ("cart_total", "REAL"),
        ("cart_asin", "REAL"),
        ("purchase_total", "REAL"),
        ("purchase_asin", "REAL"),
        ("exposure_share_pct", "REAL"),
        ("click_share_pct", "REAL"),
        ("cart_share_pct", "REAL"),
        ("purchase_share_pct", "REAL"),
        ("asin_ctr_pct", "REAL"),
        ("asin_cart_rate_pct", "REAL"),
        ("asin_purchase_rate_from_cart_pct", "REAL"),
    ]
    recreate_table(sqlite_conn, KW_QUERY_4W_TABLE, columns)
    insert_rows(sqlite_conn, KW_QUERY_4W_TABLE, [name for name, _ in columns], rows)
    sqlite_conn.execute(f'CREATE INDEX idx_kw_query_report ON "{KW_QUERY_4W_TABLE}"(report_month, purchase_asin DESC)')
    sqlite_conn.commit()


def write_keyword_asin_table(sqlite_conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    columns = [
        ("report_month", "TEXT"),
        ("window_start", "TEXT"),
        ("window_end", "TEXT"),
        ("asin", "TEXT"),
        ("search_query", "TEXT"),
        ("period_start", "TEXT"),
        ("period_end", "TEXT"),
        ("row_count", "INTEGER"),
        ("query_qty", "REAL"),
        ("exposure_total", "REAL"),
        ("exposure_asin", "REAL"),
        ("hits_total", "REAL"),
        ("hits_asin", "REAL"),
        ("cart_total", "REAL"),
        ("cart_asin", "REAL"),
        ("purchase_total", "REAL"),
        ("purchase_asin", "REAL"),
        ("asin_ctr_pct", "REAL"),
        ("asin_cart_rate_pct", "REAL"),
        ("asin_purchase_rate_from_cart_pct", "REAL"),
    ]
    recreate_table(sqlite_conn, KW_ASIN_4W_TABLE, columns)
    insert_rows(sqlite_conn, KW_ASIN_4W_TABLE, [name for name, _ in columns], rows)
    sqlite_conn.execute(f'CREATE INDEX idx_kw_asin_report_asin ON "{KW_ASIN_4W_TABLE}"(report_month, asin)')
    sqlite_conn.execute(f'CREATE INDEX idx_kw_asin_report_query ON "{KW_ASIN_4W_TABLE}"(report_month, search_query)')
    sqlite_conn.execute(f'CREATE INDEX idx_kw_asin_report_period_query ON "{KW_ASIN_4W_TABLE}"(report_month, period_start, period_end, search_query)')
    sqlite_conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-month", default="2026-04")
    parser.add_argument("--ads-start", default="2024-01-01")
    parser.add_argument("--ads-end", default="2026-05-01")
    parser.add_argument("--keyword-start", default="2026-04-05")
    parser.add_argument("--keyword-end", default="2026-05-02")
    parser.add_argument("--include-keyword-comparisons", action="store_true", default=True)
    args = parser.parse_args()

    mysql_conn = mysql_connect()
    try:
        ads_rows = fetch_ads_asin_rows(mysql_conn, args.ads_start, args.ads_end)
        keyword_windows = [(args.report_month, args.keyword_start, args.keyword_end, args.report_month)]
        if args.include_keyword_comparisons:
            start_dt = date.fromisoformat(args.keyword_start)
            end_dt = date.fromisoformat(args.keyword_end)
            span = end_dt - start_dt
            prev_end = start_dt - timedelta(days=1)
            prev_start = prev_end - span
            year, month = args.report_month.split("-")
            yoy_month = f"{int(year) - 1}-{month}"
            keyword_windows.extend(
                [
                    (f"{args.report_month}_prev", prev_start.isoformat(), prev_end.isoformat(), prev_start.strftime("%Y-%m")),
                    (yoy_month, start_dt.replace(year=start_dt.year - 1).isoformat(), end_dt.replace(year=end_dt.year - 1).isoformat(), yoy_month),
                ]
            )
        keyword_rows = []
        keyword_asin_rows = []
        for label, start, end, asin_month in keyword_windows:
            keyword_rows.extend(fetch_keyword_rows(mysql_conn, label, start, end, asin_month))
            keyword_asin_rows.extend(fetch_keyword_asin_rows(mysql_conn, label, start, end, asin_month))
    finally:
        mysql_conn.close()

    sqlite_conn = sqlite3.connect(DB_PATH)
    try:
        write_ads_tables(sqlite_conn, ads_rows)
        write_keyword_table(sqlite_conn, keyword_rows)
        write_keyword_asin_table(sqlite_conn, keyword_asin_rows)
    finally:
        sqlite_conn.close()

    print("广告&搜索词中间表已更新")
    print(f"{ADS_ASIN_TABLE}: {len(ads_rows):,} rows")
    print(f"{KW_QUERY_4W_TABLE}: {len(keyword_rows):,} rows")
    print(f"{KW_ASIN_4W_TABLE}: {len(keyword_asin_rows):,} rows")


if __name__ == "__main__":
    main()
