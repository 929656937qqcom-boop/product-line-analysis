from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
SOURCE_TABLE = "dim.dim_sku_product_df"
TARGET_TABLE = "bt_product_dimension_season"
INVENTORY_TABLE = "mid_bt_inventory_redundant_sku_30d"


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


def sqlite_table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND name=? LIMIT 1",
            (table_name,),
        ).fetchone()
        is not None
    )


def inventory_asins(report_month: str) -> list[str]:
    conn = sqlite3.connect(DB_PATH)
    try:
        if not sqlite_table_exists(conn, INVENTORY_TABLE):
            return []
        rows = conn.execute(
            f"""
            SELECT DISTINCT asin
            FROM {INVENTORY_TABLE}
            WHERE report_month = ?
              AND asin IS NOT NULL
              AND TRIM(asin) != ''
            ORDER BY asin
            """,
            (report_month,),
        ).fetchall()
        return [str(row[0]).strip() for row in rows if row[0]]
    finally:
        conn.close()


def fetch_dim_rows(mysql_conn: pymysql.connections.Connection, asins: list[str], batch_size: int = 500) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    with mysql_conn.cursor() as cur:
        for idx in range(0, len(asins), batch_size):
            chunk = asins[idx : idx + batch_size]
            placeholders = ",".join(["%s"] * len(chunk))
            cur.execute(
                f"""
                SELECT
                    asin,
                    msku,
                    sid_name,
                    warehouse_sku,
                    firstType AS first_type,
                    secondType AS second_type,
                    detailType AS detail_type,
                    product_planner,
                    sku_operator_name,
                    SUBSTR(MIN(amazon_first_order_time), 1, 10) AS first_order_date,
                    sales_season
                FROM {SOURCE_TABLE}
                WHERE firstType IS NOT NULL
                  AND product_planner IS NOT NULL
                  AND amazon_first_order_time IS NOT NULL
                  AND channel = 'AMAZON'
                  AND asin IN ({placeholders})
                GROUP BY
                    asin,
                    msku,
                    sid_name,
                    warehouse_sku,
                    firstType,
                    secondType,
                    detailType,
                    product_planner,
                    sku_operator_name,
                    sales_season
                LIMIT 50000
                """,
                tuple(chunk),
            )
            output.extend(cur.fetchall())
    return output


def write_sqlite(rows: list[dict[str, Any]]) -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(f"DROP TABLE IF EXISTS {TARGET_TABLE}")
        conn.execute(
            f"""
            CREATE TABLE {TARGET_TABLE} (
                asin TEXT,
                msku TEXT,
                sid_name TEXT,
                warehouse_sku TEXT,
                first_type TEXT,
                second_type TEXT,
                detail_type TEXT,
                product_planner TEXT,
                sku_operator_name TEXT,
                first_order_date TEXT,
                sales_season TEXT,
                refreshed_at TEXT
            )
            """
        )
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.executemany(
            f"""
            INSERT INTO {TARGET_TABLE} (
                asin, msku, sid_name, warehouse_sku, first_type, second_type, detail_type,
                product_planner, sku_operator_name, first_order_date, sales_season, refreshed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    row.get("asin"),
                    row.get("msku"),
                    row.get("sid_name"),
                    row.get("warehouse_sku"),
                    row.get("first_type"),
                    row.get("second_type"),
                    row.get("detail_type"),
                    row.get("product_planner"),
                    row.get("sku_operator_name"),
                    row.get("first_order_date"),
                    row.get("sales_season"),
                    now,
                )
                for row in rows
            ],
        )
        conn.execute(f"CREATE INDEX idx_{TARGET_TABLE}_asin_sku ON {TARGET_TABLE}(asin, msku, warehouse_sku)")
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default="2026-04")
    args = parser.parse_args()
    asins = inventory_asins(args.month)
    if not asins:
        raise SystemExit(f"未找到 {args.month} 库存 ASIN，先生成 {INVENTORY_TABLE}")
    mysql_conn = mysql_connect()
    try:
        rows = fetch_dim_rows(mysql_conn, asins)
    finally:
        mysql_conn.close()
    write_sqlite(rows)
    seasons = sorted({str(row.get("sales_season") or "").strip() for row in rows if str(row.get("sales_season") or "").strip()})
    print(f"wrote {TARGET_TABLE}: {len(rows)} rows, {len(asins)} inventory asins, seasons={seasons}")


if __name__ == "__main__":
    main()
