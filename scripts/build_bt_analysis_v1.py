from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

import pymysql


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
RESULT_PATH = ROOT / "bt_analysis_v1_results.json"
MAX_BATCH_SIZE = 50_000

INFO_TABLE = "dws.dws_pro_competition_product_info_basic_df"
SALES_TABLE = "dws.dws_pro_competition_product_sales_info_basic_df"

BT_BRANDS = {"beetles gel polish", "btartbox", "btartboxnails"}

INFO_COLUMNS = [
    "s_date",
    "asin",
    "source_date",
    "country_code",
    "first_type",
    "second_type",
    "detail_type",
    "brand",
    "title",
    "image_url",
    "color_gel_category_old",
    "color_gel_category_class",
    "color_gel_color",
    "color_gel_quantity",
    "color_gel_net_volume",
    "color_gel_is_hema_free",
    "color_gel_one_color_one_impression",
    "color_gel_seasonal_collection",
]

SALES_COLUMNS = [
    "s_date",
    "asin",
    "source_date",
    "country_code",
    "first_type",
    "second_type",
    "detail_type",
    "brand",
    "title",
    "image_url",
    "amount_from_by",
    "sales_from_by",
    "asp_from_by",
    "price_from_by_p",
    "price_from_by_range",
]


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    user: str
    password: str


def read_config() -> DbConfig:
    missing = [k for k in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD") if not os.environ.get(k)]
    if missing:
        raise SystemExit(f"Missing required env vars: {', '.join(missing)}")
    return DbConfig(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )


def quote_ident(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe identifier: {identifier}")
    return f"`{identifier}`"


def quote_table(table_name: str) -> str:
    return ".".join(quote_ident(part) for part in table_name.split("."))


def clean_price_range(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip().replace(" ", "")
    if not s:
        return None
    nums = re.findall(r"[\d.]+", s)
    if len(nums) >= 2:
        lo, hi = float(nums[0]), float(nums[1])
        return f"[{lo:.0f},{hi:.0f})"
    if len(nums) == 1 and any(token in s for token in ("+", "∞", "inf", "INF")):
        lo = float(nums[0])
        return f"[{lo:.0f},+∞)"
    return str(raw)


def is_bt_brand(brand: Any) -> int:
    return 1 if str(brand or "").strip().lower() in BT_BRANDS else 0


def as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_row(row: dict[str, Any], columns: Iterable[str]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for col in columns:
        value = row.get(col)
        if isinstance(value, Decimal):
            value = float(value)
        normalized[col] = value
    return normalized


def fetch_dicts(conn: pymysql.connections.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if " limit " not in f" {sql.lower()} ":
        raise ValueError(f"Every source query must include LIMIT: {sql}")
    if not sql.lstrip().lower().startswith("select"):
        raise ValueError(f"Only SELECT queries are allowed: {sql}")
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(sql, args)
        return list(cursor.fetchall())


def mysql_connect(config: DbConfig) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=15,
        read_timeout=180,
        write_timeout=30,
    )


def sqlite_connect() -> sqlite3.Connection:
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA temp_store = MEMORY")
    return conn


def create_raw_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS raw_info_basic;
        DROP TABLE IF EXISTS raw_sales_info_basic;
        DROP TABLE IF EXISTS mid_product_master;
        DROP TABLE IF EXISTS mid_monthly_sales;
        DROP TABLE IF EXISTS mid_monthly_summary;

        CREATE TABLE raw_info_basic (
            s_date TEXT,
            asin TEXT,
            source_date TEXT,
            country_code TEXT,
            first_type TEXT,
            second_type TEXT,
            detail_type TEXT,
            brand TEXT,
            title TEXT,
            image_url TEXT,
            color_gel_category_old TEXT,
            color_gel_category_class TEXT,
            color_gel_color TEXT,
            color_gel_quantity TEXT,
            color_gel_net_volume TEXT,
            color_gel_is_hema_free TEXT,
            color_gel_one_color_one_impression TEXT,
            color_gel_seasonal_collection TEXT
        );

        CREATE TABLE raw_sales_info_basic (
            s_date TEXT,
            asin TEXT,
            source_date TEXT,
            country_code TEXT,
            first_type TEXT,
            second_type TEXT,
            detail_type TEXT,
            brand TEXT,
            title TEXT,
            image_url TEXT,
            amount_from_by REAL,
            sales_from_by REAL,
            asp_from_by REAL,
            price_from_by_p REAL,
            price_from_by_range TEXT,
            price_range_clean TEXT
        );
        """
    )


def insert_rows(conn: sqlite3.Connection, table: str, columns: list[str], rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    placeholders = ",".join("?" for _ in columns)
    col_sql = ",".join(quote_ident(c) for c in columns)
    sql = f"INSERT INTO {quote_ident(table)} ({col_sql}) VALUES ({placeholders})"
    values = [tuple(row.get(col) for col in columns) for row in rows]
    conn.executemany(sql, values)


def fetch_info(mysql_conn: pymysql.connections.Connection, sqlite_conn: sqlite3.Connection) -> tuple[int, int]:
    count_sql = f"SELECT COUNT(*) AS n FROM {quote_table(INFO_TABLE)} LIMIT 1"
    info_total = int(fetch_dicts(mysql_conn, count_sql)[0]["n"])
    select_cols = ", ".join(quote_ident(c) for c in INFO_COLUMNS)
    loaded = 0
    offset = 0
    while True:
        sql = (
            f"SELECT {select_cols} FROM {quote_table(INFO_TABLE)} "
            f"ORDER BY `s_date`, `asin` LIMIT {MAX_BATCH_SIZE} OFFSET {offset}"
        )
        rows = fetch_dicts(mysql_conn, sql)
        normalized = [normalize_row(row, INFO_COLUMNS) for row in rows]
        insert_rows(sqlite_conn, "raw_info_basic", INFO_COLUMNS, normalized)
        sqlite_conn.commit()
        loaded += len(rows)
        print(f"info loaded {loaded}/{info_total}", flush=True)
        if len(rows) < MAX_BATCH_SIZE:
            break
        offset += MAX_BATCH_SIZE
    return info_total, loaded


def fetch_sales(mysql_conn: pymysql.connections.Connection, sqlite_conn: sqlite3.Connection) -> tuple[int, int]:
    count_sql = f"SELECT COUNT(*) AS n FROM {quote_table(SALES_TABLE)} WHERE `country_code` = 'US' LIMIT 1"
    sales_total = int(fetch_dicts(mysql_conn, count_sql)[0]["n"])

    months_sql = (
        f"SELECT DISTINCT `s_date` FROM {quote_table(SALES_TABLE)} "
        "WHERE `country_code` = 'US' ORDER BY `s_date` LIMIT 50000"
    )
    months = [row["s_date"] for row in fetch_dicts(mysql_conn, months_sql)]
    select_cols = ", ".join(quote_ident(c) for c in SALES_COLUMNS)
    insert_cols = SALES_COLUMNS + ["price_range_clean"]
    loaded = 0

    for month in months:
        offset = 0
        while True:
            sql = (
                f"SELECT {select_cols} FROM {quote_table(SALES_TABLE)} "
                "WHERE `country_code` = 'US' AND `s_date` = %s "
                f"ORDER BY `asin` LIMIT {MAX_BATCH_SIZE} OFFSET {offset}"
            )
            rows = fetch_dicts(mysql_conn, sql, (month,))
            normalized: list[dict[str, Any]] = []
            for row in rows:
                item = normalize_row(row, SALES_COLUMNS)
                item["amount_from_by"] = as_float(item["amount_from_by"])
                item["sales_from_by"] = as_float(item["sales_from_by"])
                item["asp_from_by"] = as_float(item["asp_from_by"])
                item["price_from_by_p"] = as_float(item["price_from_by_p"])
                item["price_range_clean"] = clean_price_range(item["price_from_by_range"])
                normalized.append(item)
            insert_rows(sqlite_conn, "raw_sales_info_basic", insert_cols, normalized)
            sqlite_conn.commit()
            loaded += len(rows)
            print(f"sales {month} loaded batch={len(rows)} total={loaded}/{sales_total}", flush=True)
            if len(rows) < MAX_BATCH_SIZE:
                break
            offset += MAX_BATCH_SIZE

    return sales_total, loaded


def build_mid_tables(conn: sqlite3.Connection) -> None:
    conn.create_function("is_bt_brand", 1, is_bt_brand)
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_raw_info_asin_date ON raw_info_basic(asin, s_date);
        CREATE INDEX IF NOT EXISTS idx_raw_sales_date_asin ON raw_sales_info_basic(s_date, asin);
        CREATE INDEX IF NOT EXISTS idx_raw_sales_source_date ON raw_sales_info_basic(source_date, s_date);

        CREATE TABLE mid_monthly_sales AS
        SELECT
            s_date,
            asin,
            source_date,
            country_code,
            brand,
            title,
            image_url,
            COALESCE(amount_from_by, 0) AS amount,
            COALESCE(sales_from_by, 0) AS sales,
            COALESCE(asp_from_by, 0) AS asp,
            COALESCE(price_from_by_p, 0) AS price,
            price_from_by_range AS price_range_raw,
            is_bt_brand(brand) AS is_bt,
            price_range_clean
        FROM raw_sales_info_basic
        WHERE country_code = 'US';

        CREATE INDEX IF NOT EXISTS idx_mid_sales_asin ON mid_monthly_sales(asin);
        CREATE INDEX IF NOT EXISTS idx_mid_sales_source_month ON mid_monthly_sales(source_date, s_date);

        CREATE TABLE mid_product_master AS
        WITH ranked_info AS (
            SELECT
                ri.*,
                ROW_NUMBER() OVER (
                    PARTITION BY asin
                    ORDER BY
                        CASE WHEN country_code = 'US' THEN 0 ELSE 1 END,
                        s_date DESC
                ) AS rn
            FROM raw_info_basic ri
            WHERE asin IS NOT NULL AND asin != ''
        ),
        latest_price AS (
            SELECT asin, price_range_clean
            FROM (
                SELECT
                    asin,
                    price_range_clean,
                    ROW_NUMBER() OVER (PARTITION BY asin ORDER BY s_date DESC) AS rn
                FROM mid_monthly_sales
                WHERE asin IS NOT NULL AND asin != ''
            )
            WHERE rn = 1
        )
        SELECT
            r.s_date,
            r.asin,
            r.source_date,
            r.country_code,
            r.first_type,
            r.second_type,
            r.detail_type,
            r.brand,
            r.title,
            r.image_url,
            r.color_gel_category_old,
            r.color_gel_category_class,
            r.color_gel_color,
            r.color_gel_quantity,
            r.color_gel_net_volume,
            r.color_gel_is_hema_free,
            r.color_gel_one_color_one_impression,
            r.color_gel_seasonal_collection,
            is_bt_brand(r.brand) AS is_bt,
            'https://www.amazon.com/dp/' || r.asin AS product_url,
            lp.price_range_clean
        FROM ranked_info r
        LEFT JOIN latest_price lp ON r.asin = lp.asin
        WHERE r.rn = 1;

        CREATE INDEX IF NOT EXISTS idx_mid_product_master_asin ON mid_product_master(asin);
        """
    )

    create_monthly_summary(conn)


def create_monthly_summary(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE mid_monthly_summary (
            s_date TEXT,
            source_date TEXT,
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

    summary_sql = """
        INSERT INTO mid_monthly_summary
        SELECT
            ms.s_date,
            ms.source_date,
            ? AS dimension_name,
            {dimension_expr} AS dimension_value,
            SUM(ms.sales) AS total_sales,
            SUM(CASE WHEN ms.is_bt = 1 THEN ms.sales ELSE 0 END) AS bt_sales,
            SUM(ms.amount) AS total_amount,
            SUM(CASE WHEN ms.is_bt = 1 THEN ms.amount ELSE 0 END) AS bt_amount,
            COUNT(DISTINCT ms.asin) AS asin_count,
            COUNT(DISTINCT CASE WHEN ms.is_bt = 1 THEN ms.asin END) AS bt_asin_count,
            AVG(ms.asp) AS avg_asp,
            AVG(CASE WHEN ms.is_bt = 1 THEN ms.asp END) AS bt_avg_asp
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        {where_clause}
        GROUP BY ms.s_date, ms.source_date, dimension_value
    """

    dimensions = [
        ("_total", "'_all'", "WHERE ms.source_date = '彩胶'"),
        ("brand_top", "COALESCE(NULLIF(ms.brand, ''), pm.brand)", "WHERE ms.source_date = '彩胶'"),
        ("gel_type", "pm.color_gel_category_old", "WHERE ms.source_date = '彩胶'"),
        ("gel_subtype", "pm.color_gel_category_class", "WHERE ms.source_date = '彩胶'"),
        ("color_family", "pm.color_gel_color", "WHERE ms.source_date = '彩胶'"),
        ("color_count", "pm.color_gel_quantity", "WHERE ms.source_date = '彩胶'"),
        ("hema_free", "pm.color_gel_is_hema_free", "WHERE ms.source_date = '彩胶'"),
        ("one_color_print", "pm.color_gel_one_color_one_impression", "WHERE ms.source_date = '彩胶'"),
        ("price_range", "ms.price_range_clean", "WHERE ms.source_date = '彩胶'"),
    ]
    for name, dimension_expr, where_clause in dimensions:
        conn.execute(
            summary_sql.format(dimension_expr=dimension_expr, where_clause=where_clause),
            (name,),
        )

    # Compatibility row for M1.1: dimension_value stores the product line.
    conn.execute(
        summary_sql.format(dimension_expr="ms.source_date", where_clause=""),
        ("_total",),
    )

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_mid_summary_lookup "
        "ON mid_monthly_summary(source_date, dimension_name, dimension_value, s_date)"
    )
    conn.commit()


def round_for_json(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2)
    return value


def query_json(conn: sqlite3.Connection, sql: str) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql).fetchall()
    return [{key: round_for_json(row[key]) for key in row.keys()} for row in rows]


def scalar(conn: sqlite3.Connection, sql: str) -> Any:
    return conn.execute(sql).fetchone()[0]


def list_values(conn: sqlite3.Connection, sql: str) -> list[Any]:
    return [row[0] for row in conn.execute(sql).fetchall()]


def build_data_quality(conn: sqlite3.Connection, info_total: int, info_loaded: int, sales_total: int, sales_loaded: int) -> dict[str, Any]:
    price_total = scalar(conn, "SELECT COUNT(*) FROM mid_monthly_sales")
    price_clean = scalar(conn, "SELECT COUNT(*) FROM mid_monthly_sales WHERE price_range_clean IS NOT NULL AND price_range_clean != ''")
    date_min, date_max = conn.execute("SELECT MIN(s_date), MAX(s_date) FROM mid_monthly_sales").fetchone()
    return {
        "info_total_rows": info_total,
        "info_loaded_rows": info_loaded,
        "sales_total_rows": sales_total,
        "sales_loaded_rows": sales_loaded,
        "mid_product_master_rows": scalar(conn, "SELECT COUNT(*) FROM mid_product_master"),
        "mid_monthly_sales_rows": scalar(conn, "SELECT COUNT(*) FROM mid_monthly_sales"),
        "mid_monthly_summary_rows": scalar(conn, "SELECT COUNT(*) FROM mid_monthly_summary"),
        "bt_asin_count": scalar(conn, "SELECT COUNT(DISTINCT asin) FROM mid_product_master WHERE is_bt = 1"),
        "date_range": f"{date_min} ~ {date_max}",
        "source_date_values": list_values(
            conn,
            "SELECT DISTINCT source_date FROM mid_monthly_sales WHERE source_date IS NOT NULL AND source_date != '' ORDER BY source_date",
        ),
        "price_range_clean_coverage": f"{round(price_clean * 100.0 / price_total, 2) if price_total else 0}%",
    }


def run_analysis(conn: sqlite3.Connection, data_quality: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {
        "data_quality": data_quality,
        "M1.1_market_trend": query_json(
            conn,
            """
            SELECT s_date, dimension_value AS source_date, total_sales, total_amount
            FROM mid_monthly_summary
            WHERE dimension_name = '_total' AND dimension_value != '_all'
            ORDER BY source_date, s_date
            """,
        ),
        "M1.2_bt_share": query_json(
            conn,
            """
            SELECT s_date,
                   total_sales,
                   bt_sales,
                   ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_share_pct,
                   total_amount,
                   bt_amount,
                   ROUND(bt_amount * 100.0 / NULLIF(total_amount, 0), 2) AS bt_amount_share_pct
            FROM mid_monthly_summary
            WHERE source_date = '彩胶' AND dimension_name = '_total' AND dimension_value = '_all'
            ORDER BY s_date
            """,
        ),
        "M1.3_bt_asp_vs_market": query_json(
            conn,
            """
            SELECT s_date, avg_asp, bt_avg_asp,
                   ROUND((bt_avg_asp - avg_asp) * 100.0 / NULLIF(avg_asp, 0), 2) AS asp_premium_pct
            FROM mid_monthly_summary
            WHERE source_date = '彩胶' AND dimension_name = '_total' AND dimension_value = '_all'
            ORDER BY s_date
            """,
        ),
        "M1.4_latest_13_months": query_json(
            conn,
            """
            WITH latest AS (
                SELECT s_date, total_sales, bt_sales, bt_sales * 100.0 / NULLIF(total_sales, 0) AS bt_share
                FROM mid_monthly_summary
                WHERE source_date = '彩胶' AND dimension_name = '_total' AND dimension_value = '_all'
                ORDER BY s_date DESC
                LIMIT 13
            )
            SELECT * FROM latest
            """,
        ),
        "M2.1_top10_brands": query_json(
            conn,
            """
            SELECT dimension_value AS brand,
                   total_sales, total_amount, avg_asp, asin_count,
                   ROUND(total_sales * 100.0 / SUM(total_sales) OVER (), 2) AS market_share_pct
            FROM mid_monthly_summary
            WHERE source_date = '彩胶'
              AND dimension_name = 'brand_top'
              AND s_date = (SELECT MAX(s_date) FROM mid_monthly_summary WHERE source_date = '彩胶')
              AND dimension_value IS NOT NULL AND dimension_value != ''
            ORDER BY total_sales DESC
            LIMIT 10
            """,
        ),
        "M2.2_top10_asins": query_json(
            conn,
            """
            SELECT ms.asin, ms.brand, ms.title, ms.sales, ms.amount, ms.asp, ms.is_bt,
                   COALESCE(pm.image_url, ms.image_url) AS image_url,
                   'https://www.amazon.com/dp/' || ms.asin AS product_url
            FROM mid_monthly_sales ms
            LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
            WHERE ms.source_date = '彩胶'
              AND ms.s_date = (SELECT MAX(s_date) FROM mid_monthly_sales WHERE source_date = '彩胶')
            ORDER BY ms.sales DESC
            LIMIT 10
            """,
        ),
        "M2.3_top10_brand_asp": query_json(
            conn,
            """
            SELECT dimension_value AS brand, avg_asp, bt_avg_asp, total_sales
            FROM mid_monthly_summary
            WHERE source_date = '彩胶'
              AND dimension_name = 'brand_top'
              AND s_date = (SELECT MAX(s_date) FROM mid_monthly_summary WHERE source_date = '彩胶')
              AND dimension_value IS NOT NULL AND dimension_value != ''
            ORDER BY total_sales DESC
            LIMIT 10
            """,
        ),
        "M2.4_new_asins": query_json(
            conn,
            """
            WITH latest_month AS (
                SELECT MAX(s_date) AS m FROM mid_monthly_sales WHERE source_date = '彩胶'
            ),
            prev_asins AS (
                SELECT DISTINCT asin FROM mid_monthly_sales
                WHERE source_date = '彩胶' AND s_date < (SELECT m FROM latest_month)
            )
            SELECT ms.asin, ms.brand, ms.title, ms.sales, ms.amount, ms.asp, ms.is_bt,
                   COALESCE(pm.image_url, ms.image_url) AS image_url
            FROM mid_monthly_sales ms
            LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
            WHERE ms.source_date = '彩胶'
              AND ms.s_date = (SELECT m FROM latest_month)
              AND ms.asin NOT IN (SELECT asin FROM prev_asins)
            ORDER BY ms.sales DESC
            LIMIT 20
            """,
        ),
    }
    RESULT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def main() -> int:
    started = time.time()
    config = read_config()
    sqlite_conn = sqlite_connect()
    create_raw_tables(sqlite_conn)

    mysql_conn = mysql_connect(config)
    try:
        info_total, info_loaded = fetch_info(mysql_conn, sqlite_conn)
        sales_total, sales_loaded = fetch_sales(mysql_conn, sqlite_conn)
    finally:
        mysql_conn.close()

    build_mid_tables(sqlite_conn)
    data_quality = build_data_quality(sqlite_conn, info_total, info_loaded, sales_total, sales_loaded)
    results = run_analysis(sqlite_conn, data_quality)
    sqlite_conn.close()

    print(json.dumps({"data_quality": results["data_quality"]}, ensure_ascii=False, indent=2), flush=True)
    print(f"wrote {DB_PATH}", flush=True)
    print(f"wrote {RESULT_PATH}", flush=True)
    print(f"elapsed_seconds={time.time() - started:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
