from __future__ import annotations

import csv
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pymysql


ROOT = Path(__file__).resolve().parents[1]
OFFLINE_DIR = ROOT / "offline" / "metadata"
DOCS_DIR = ROOT / "docs"

ALLOWED_SQL = {"show", "describe", "desc", "select", "explain"}
FORBIDDEN_SQL = {
    "create",
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "truncate",
    "replace",
    "grant",
    "revoke",
}


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    user: str
    password: str
    schemas: tuple[str, ...]
    sample_limit: int


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def read_config() -> DbConfig:
    load_dotenv(ROOT / ".env.local")
    load_dotenv(ROOT / ".env")

    missing = [k for k in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD") if not os.environ.get(k)]
    if missing:
        raise SystemExit(f"Missing required env vars: {', '.join(missing)}")

    schemas = tuple(s.strip() for s in os.environ.get("DB_SCHEMAS", "").split(",") if s.strip())
    if not schemas:
        raise SystemExit("Missing DB_SCHEMAS, for example: ods,dwd")

    sample_limit = int(os.environ.get("DB_SAMPLE_LIMIT", "10"))
    if sample_limit < 1 or sample_limit > 10:
        raise SystemExit("DB_SAMPLE_LIMIT must be between 1 and 10")

    return DbConfig(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        schemas=schemas,
        sample_limit=sample_limit,
    )


def assert_readonly_sql(sql: str) -> None:
    stripped = sql.strip().lower()
    if not stripped:
        raise ValueError("Empty SQL is not allowed")

    first = re.split(r"\s+", stripped, maxsplit=1)[0]
    if first in FORBIDDEN_SQL:
        raise ValueError(f"Forbidden SQL verb: {first}")
    if first not in ALLOWED_SQL:
        raise ValueError(f"SQL verb is not explicitly allowed: {first}")

    for token in FORBIDDEN_SQL:
        if re.search(rf"\b{re.escape(token)}\b", stripped):
            raise ValueError(f"Forbidden SQL token found: {token}")


def quote_ident(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe identifier: {identifier}")
    return f"`{identifier}`"


def fetch_all(conn, sql: str, args: tuple | None = None) -> list[dict]:
    assert_readonly_sql(sql)
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(sql, args or ())
        return list(cursor.fetchall())


def show_tables(conn, schema: str) -> list[str]:
    rows = fetch_all(conn, f"SHOW TABLES FROM {quote_ident(schema)}")
    tables: list[str] = []
    for row in rows:
        if row:
            tables.append(str(next(iter(row.values()))))
    return tables


def describe_table(conn, schema: str, table: str) -> list[dict]:
    return fetch_all(conn, f"DESCRIBE {quote_ident(schema)}.{quote_ident(table)}")


def normalize_desc_rows(schema: str, table: str, rows: Iterable[dict]) -> list[dict]:
    normalized: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        normalized.append(
            {
                "schema": schema,
                "table": table,
                "ordinal": idx,
                "column_name": row.get("Field") or row.get("Column") or row.get("column_name") or "",
                "data_type": row.get("Type") or row.get("type") or row.get("data_type") or "",
                "nullable": row.get("Null") or row.get("nullable") or "",
                "key": row.get("Key") or row.get("key") or "",
                "default": row.get("Default") or row.get("default") or "",
                "extra": row.get("Extra") or row.get("extra") or "",
            }
        )
    return normalized


def write_outputs(inventory: list[dict], config: DbConfig) -> None:
    OFFLINE_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    generated_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "generated_at_utc": generated_at,
        "db_type": os.environ.get("DB_TYPE", "doris"),
        "schemas": list(config.schemas),
        "sample_limit": config.sample_limit,
        "inventory": inventory,
    }

    json_path = OFFLINE_DIR / "doris_schema_inventory.json"
    csv_path = OFFLINE_DIR / "doris_schema_inventory.csv"
    md_path = DOCS_DIR / "source_inventory.md"

    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    fieldnames = ["schema", "table", "ordinal", "column_name", "data_type", "nullable", "key", "default", "extra"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(inventory)

    tables_by_schema: dict[str, set[str]] = {}
    for row in inventory:
        tables_by_schema.setdefault(row["schema"], set()).add(row["table"])

    lines = [
        "# Source Inventory",
        "",
        f"Generated at UTC: `{generated_at}`",
        "",
        "Credential values are intentionally omitted.",
        "",
        "## Summary",
        "",
        "| Schema | Tables | Columns |",
        "|---|---:|---:|",
    ]
    for schema in config.schemas:
        table_count = len(tables_by_schema.get(schema, set()))
        column_count = sum(1 for row in inventory if row["schema"] == schema)
        lines.append(f"| {schema} | {table_count} | {column_count} |")

    lines.extend(["", "## Tables", ""])
    for schema in config.schemas:
        lines.append(f"### {schema}")
        lines.append("")
        for table in sorted(tables_by_schema.get(schema, set())):
            columns = [r for r in inventory if r["schema"] == schema and r["table"] == table]
            col_preview = ", ".join(r["column_name"] for r in columns[:12] if r["column_name"])
            suffix = " ..." if len(columns) > 12 else ""
            lines.append(f"- `{schema}.{table}` ({len(columns)} columns): {col_preview}{suffix}")
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    config = read_config()
    conn = pymysql.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        charset="utf8mb4",
        connect_timeout=10,
        read_timeout=60,
        write_timeout=10,
    )
    try:
        inventory: list[dict] = []
        for schema in config.schemas:
            tables = show_tables(conn, schema)
            for table in tables:
                rows = describe_table(conn, schema, table)
                inventory.extend(normalize_desc_rows(schema, table, rows))
        write_outputs(inventory, config)
        print(f"Inventory complete: {len(inventory)} columns across {len(set((r['schema'], r['table']) for r in inventory))} tables")
        print("Wrote offline/metadata/doris_schema_inventory.json")
        print("Wrote offline/metadata/doris_schema_inventory.csv")
        print("Wrote docs/source_inventory.md")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
