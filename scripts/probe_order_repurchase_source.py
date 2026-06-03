from __future__ import annotations

import json
import os
from pathlib import Path

import pymysql


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "order_repurchase_source_profile.json"
TABLE_NAME = "dws_mkt_amazon_day_sales_order_fact_wide_di"


def connect() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def main() -> int:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_schema, table_name, table_comment
                FROM information_schema.tables
                WHERE table_name = %s
                LIMIT 20
                """,
                (TABLE_NAME,),
            )
            tables = cur.fetchall()
            profile: dict[str, object] = {"tables": tables, "columns": [], "samples": {}, "quick_stats": {}}
            if not tables:
                print(json.dumps(profile, ensure_ascii=False, indent=2))
                OUT.parent.mkdir(parents=True, exist_ok=True)
                OUT.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
                return 0

            schema = tables[0]["table_schema"]
            full_table = f"`{schema}`.`{TABLE_NAME}`"
            cur.execute(
                """
                SELECT ordinal_position, column_name, column_type, data_type, is_nullable, column_comment
                FROM information_schema.columns
                WHERE table_schema = %s AND table_name = %s
                ORDER BY ordinal_position
                """,
                (schema, TABLE_NAME),
            )
            columns = cur.fetchall()
            profile["columns"] = columns

            cur.execute(f"SELECT * FROM {full_table} LIMIT 5")
            profile["samples"] = cur.fetchall()

            candidate_date_cols = [
                row["column_name"]
                for row in columns
                if any(token in row["column_name"].lower() for token in ["date", "time", "day", "month"])
            ][:12]
            candidate_email_cols = [
                row["column_name"]
                for row in columns
                if any(token in row["column_name"].lower() for token in ["email", "mail", "buyer"])
                or any(token in str(row.get("column_comment") or "").lower() for token in ["email", "mail", "买家", "邮箱"])
            ]
            candidate_asin_cols = [
                row["column_name"]
                for row in columns
                if "asin" in row["column_name"].lower()
            ]
            candidate_amount_cols = [
                row["column_name"]
                for row in columns
                if any(token in row["column_name"].lower() for token in ["amount", "sales", "revenue", "price", "qty", "quantity", "volume"])
            ][:30]
            profile["candidate_fields"] = {
                "date": candidate_date_cols,
                "email": candidate_email_cols,
                "asin": candidate_asin_cols,
                "amount": candidate_amount_cols,
            }

            for col in candidate_date_cols[:6]:
                cur.execute(f"SELECT MIN(`{col}`) AS min_value, MAX(`{col}`) AS max_value FROM {full_table} LIMIT 1")
                profile["quick_stats"][col] = cur.fetchone()

            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps(profile, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            print(json.dumps({
                "output": str(OUT),
                "schema": schema,
                "column_count": len(columns),
                "candidate_fields": profile["candidate_fields"],
                "date_stats": profile["quick_stats"],
            }, ensure_ascii=False, indent=2, default=str))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
