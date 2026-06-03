from __future__ import annotations

import argparse
import csv
import os
import sqlite3
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
ORDER_TABLE = "dws.dws_mkt_amazon_day_sales_order_fact_wide_di"
VALID_ORDER_STATUS_SQL = "('Shipped','Pending','Unshipped','PendingAvailability','PartiallyShipped')"
COLOR_GEL_FIRST_TYPE_HEX = "E5BDA9E883B6"
OUTPUT_TABLE = "mid_bt_inventory_redundant_sku_30d"


def parse_month(month: str) -> date:
    year, month_num = month.split("-")
    return date(int(year), int(month_num), 1)


def add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    return date(value.year + month_index // 12, month_index % 12 + 1, 1)


def to_float(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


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


def csv_name(report_month: str) -> str:
    return f"inventory_redundant_sku_{report_month.replace('-', '_')}.csv"


def fetch_inventory(sqlite_conn: sqlite3.Connection, report_month: str) -> list[dict[str, Any]]:
    etl_row = sqlite_conn.execute(
        """
        SELECT MAX(etl_time)
        FROM raw_bt_sales_inventory_snapshot
        WHERE report_month = ?
        """,
        (report_month,),
    ).fetchone()
    latest_etl = etl_row[0] if etl_row else None
    if not latest_etl:
        return []
    rows = sqlite_conn.execute(
        """
        SELECT
            report_month,
            MAX(snapshot_month) AS snapshot_month,
            COALESCE(msku, '') AS msku,
            COALESCE(platform_product_code, '') AS asin,
            MAX(warehouse_sku) AS warehouse_sku,
            MAX(materialCode) AS material_code,
            MAX(firstType) AS first_type,
            MAX(secondType) AS second_type,
            MAX(detailType) AS detail_type,
            MAX(platform_listing_status_name) AS listing_status,
            SUM(CAST(COALESCE(fba_available_inventory, 0) AS REAL)) AS fba_available_inventory,
            SUM(CAST(COALESCE(awd_available_qty, 0) AS REAL)) AS awd_available_qty,
            SUM(CAST(COALESCE(awd_to_fba_onway_qty, 0) AS REAL)) AS awd_to_fba_onway_qty
        FROM raw_bt_sales_inventory_snapshot
        WHERE report_month = ?
          AND etl_time = ?
        GROUP BY report_month, COALESCE(msku, ''), COALESCE(platform_product_code, '')
        """,
        (report_month, latest_etl),
    ).fetchall()
    output: list[dict[str, Any]] = []
    for row in rows:
        fba = to_float(row[10])
        awd = to_float(row[11])
        onway = to_float(row[12])
        inventory_qty = fba + awd + onway
        if inventory_qty <= 0:
            continue
        output.append(
            {
                "report_month": row[0],
                "snapshot_month": row[1],
                "msku": row[2],
                "asin": row[3],
                "warehouse_sku": row[4] or "",
                "material_code": row[5] or "",
                "first_type": "彩胶",
                "second_type": row[7] or "",
                "detail_type": row[8] or "",
                "listing_status": row[9] or "",
                "fba_available_inventory": fba,
                "awd_available_qty": awd,
                "awd_to_fba_onway_qty": onway,
                "inventory_qty": inventory_qty,
            }
        )
    return output


def fetch_order_30d(
    mysql_conn: pymysql.connections.Connection,
    report_month: str,
    days: int,
) -> list[dict[str, Any]]:
    month_start = parse_month(report_month)
    month_end = add_months(month_start, 1)
    start_date = max(month_start, month_end - timedelta(days=days))
    with mysql_conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT
                COALESCE(msku, '') AS msku,
                COALESCE(asin, '') AS asin,
                MAX(productName) AS product_name,
                SUM(COALESCE(quantityOrdered, 0)) AS units_30d,
                SUM(COALESCE(itemPriceAmount_usd, 0)) AS sales_30d,
                COUNT(DISTINCT orderId) AS orders_30d
            FROM {ORDER_TABLE}
            WHERE country_code = %s
              AND purchaseDateLocal >= %s
              AND purchaseDateLocal < %s
              AND orderStatus IN {VALID_ORDER_STATUS_SQL}
              AND COALESCE(origin_orderStatus, '') NOT IN ('Canceled', 'Cancelled')
              AND COALESCE(isReturnOrder, 0) = 0
              AND COALESCE(isReplacementOrder, 0) = 0
              AND HEX(firstType) = %s
            GROUP BY COALESCE(msku, ''), COALESCE(asin, '')
            LIMIT 50000
            """,
            ("US", start_date.isoformat(), month_end.isoformat(), COLOR_GEL_FIRST_TYPE_HEX),
        )
        return [
            {
                "msku": str(row.get("msku") or ""),
                "asin": str(row.get("asin") or ""),
                "product_name": row.get("product_name") or "",
                "units_30d": to_float(row.get("units_30d")),
                "sales_30d": to_float(row.get("sales_30d")),
                "orders_30d": to_float(row.get("orders_30d")),
            }
            for row in cur.fetchall()
        ]


def build_order_indexes(order_rows: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_pair: dict[str, dict[str, Any]] = {}
    by_msku: dict[str, dict[str, Any]] = {}
    by_asin: dict[str, dict[str, Any]] = {}
    for row in order_rows:
        msku = row["msku"]
        asin = row["asin"]
        if msku or asin:
            by_pair[f"{msku}||{asin}"] = row
        if msku:
            by_msku[msku] = merge_order_rows(by_msku.get(msku), row)
        if asin:
            by_asin[asin] = merge_order_rows(by_asin.get(asin), row)
    return by_pair, by_msku, by_asin


def merge_order_rows(existing: dict[str, Any] | None, row: dict[str, Any]) -> dict[str, Any]:
    if existing is None:
        return dict(row)
    existing["units_30d"] = to_float(existing.get("units_30d")) + to_float(row.get("units_30d"))
    existing["sales_30d"] = to_float(existing.get("sales_30d")) + to_float(row.get("sales_30d"))
    existing["orders_30d"] = to_float(existing.get("orders_30d")) + to_float(row.get("orders_30d"))
    if not existing.get("product_name"):
        existing["product_name"] = row.get("product_name") or ""
    return existing


def classify_reason(inventory_qty: float, avg_daily_units: float, days_to_clear: float | None) -> str:
    if inventory_qty <= 0:
        return ""
    if avg_daily_units <= 0:
        return "近30日无销量"
    if days_to_clear is None:
        return ""
    if days_to_clear >= 365:
        return "预计消耗超过365天"
    if days_to_clear >= 180:
        return "预计消耗超过180天"
    if days_to_clear >= 90:
        return "预计消耗超过90天"
    return "周转正常"


def sort_days_value(value: Any) -> float:
    if value in (None, ""):
        return 99999.0
    return to_float(value)


def build_rows(inventory_rows: list[dict[str, Any]], order_rows: list[dict[str, Any]], report_month: str, days: int) -> list[dict[str, Any]]:
    by_pair, by_msku, by_asin = build_order_indexes(order_rows)
    rows: list[dict[str, Any]] = []
    for inv in inventory_rows:
        msku = inv["msku"]
        asin = inv["asin"]
        order = by_pair.get(f"{msku}||{asin}") or by_msku.get(msku) or by_asin.get(asin) or {}
        units_30d = to_float(order.get("units_30d"))
        avg_daily_units = units_30d / days if days else 0.0
        inventory_qty = to_float(inv.get("inventory_qty"))
        days_to_clear = inventory_qty / avg_daily_units if avg_daily_units > 0 else None
        rows.append(
            {
                "报告月份": report_month,
                "SKU": msku,
                "ASIN": asin,
                "产品名": order.get("product_name") or "",
                "一级品线": inv.get("first_type") or "",
                "二级品线": inv.get("second_type") or "",
                "细分品线": inv.get("detail_type") or "",
                "在售状态": inv.get("listing_status") or "",
                "FBA可用库存": round(to_float(inv.get("fba_available_inventory")), 2),
                "AWD可用量": round(to_float(inv.get("awd_available_qty")), 2),
                "AWD补货至FBA在途": round(to_float(inv.get("awd_to_fba_onway_qty")), 2),
                "库存量": round(inventory_qty, 2),
                "近30日销量": round(units_30d, 2),
                "近30日订单金额": round(to_float(order.get("sales_30d")), 2),
                "近30日日均销量": round(avg_daily_units, 4),
                "预计消耗天数": round(days_to_clear, 1) if days_to_clear is not None else "",
                "冗余原因": classify_reason(inventory_qty, avg_daily_units, days_to_clear),
                "清库措施": "",
            }
        )
    rows.sort(
        key=lambda row: (
            0 if row["冗余原因"] != "周转正常" else 1,
            -sort_days_value(row["预计消耗天数"]),
            -float(row["库存量"] or 0),
        )
    )
    return rows


def persist(sqlite_conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    sqlite_conn.execute(f"DROP TABLE IF EXISTS {OUTPUT_TABLE}")
    sqlite_conn.execute(
        f"""
        CREATE TABLE {OUTPUT_TABLE} (
            report_month TEXT,
            sku TEXT,
            asin TEXT,
            product_name TEXT,
            first_type TEXT,
            second_type TEXT,
            detail_type TEXT,
            listing_status TEXT,
            fba_available_inventory REAL,
            awd_available_qty REAL,
            awd_to_fba_onway_qty REAL,
            inventory_qty REAL,
            units_30d REAL,
            sales_30d REAL,
            avg_daily_units_30d REAL,
            days_to_clear REAL,
            redundancy_reason TEXT,
            clearance_action TEXT
        )
        """
    )
    sqlite_conn.executemany(
        f"""
        INSERT INTO {OUTPUT_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row["报告月份"],
                row["SKU"],
                row["ASIN"],
                row["产品名"],
                row["一级品线"],
                row["二级品线"],
                row["细分品线"],
                row["在售状态"],
                row["FBA可用库存"],
                row["AWD可用量"],
                row["AWD补货至FBA在途"],
                row["库存量"],
                row["近30日销量"],
                row["近30日订单金额"],
                row["近30日日均销量"],
                row["预计消耗天数"] or None,
                row["冗余原因"],
                row["清库措施"],
            )
            for row in rows
        ],
    )
    sqlite_conn.commit()


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames = [
        "报告月份",
        "SKU",
        "ASIN",
        "产品名",
        "一级品线",
        "二级品线",
        "细分品线",
        "在售状态",
        "FBA可用库存",
        "AWD可用量",
        "AWD补货至FBA在途",
        "库存量",
        "近30日销量",
        "近30日订单金额",
        "近30日日均销量",
        "预计消耗天数",
        "冗余原因",
        "清库措施",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default="2026-04")
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()

    sqlite_conn = sqlite3.connect(DB_PATH)
    inventory_rows = fetch_inventory(sqlite_conn, args.month)
    if not inventory_rows:
        raise SystemExit(f"未找到 {args.month} 的库存快照")
    mysql_conn = mysql_connect()
    try:
        order_rows = fetch_order_30d(mysql_conn, args.month, args.days)
    finally:
        mysql_conn.close()
    rows = build_rows(inventory_rows, order_rows, args.month, args.days)
    persist(sqlite_conn, rows)
    output_path = ROOT / csv_name(args.month)
    write_csv(output_path, rows)
    deploy_path = ROOT / "deploy" / "bt-color-gel-report" / output_path.name
    write_csv(deploy_path, rows)
    print(f"inventory rows: {len(inventory_rows)}")
    print(f"order rows: {len(order_rows)}")
    print(f"redundant rows: {len(rows)}")
    print(f"wrote {output_path}")
    print(f"wrote {deploy_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
