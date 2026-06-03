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
from typing import Any

try:
    import pymysql
except ModuleNotFoundError:  # Report-only workflows do not need the MySQL client.
    pymysql = None  # type: ignore[assignment]


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "product_line_config.yaml"
DB_PATH = ROOT / "bt_analysis_v1.db"
RESULT_PATH = ROOT / "m1_m2_results.json"


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    user: str
    password: str


def strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    for idx, char in enumerate(line):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == "#" and not in_single and not in_double:
            return line[:idx]
    return line


def parse_scalar(value: str) -> Any:
    value = value.strip()
    if value in {"", "null", "NULL", "~"}:
        return None
    if value == "{}":
        return {}
    if value == "[]":
        return []
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        items: list[str] = []
        current = ""
        in_single = False
        in_double = False
        for char in inner:
            if char == "'" and not in_double:
                in_single = not in_single
            elif char == '"' and not in_single:
                in_double = not in_double
            if char == "," and not in_single and not in_double:
                items.append(current.strip())
                current = ""
            else:
                current += char
        if current.strip():
            items.append(current.strip())
        return [parse_scalar(item) for item in items]
    if value in {"true", "True"}:
        return True
    if value in {"false", "False"}:
        return False
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    return value


def split_key_value(text: str) -> tuple[str, str]:
    in_single = False
    in_double = False
    for idx, char in enumerate(text):
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        elif char == ":" and not in_single and not in_double:
            return text[:idx].strip(), text[idx + 1 :].strip()
    raise ValueError(f"Invalid YAML mapping line: {text}")


def parse_key(key: str) -> str:
    parsed = parse_scalar(key.strip())
    return str(parsed)


def load_config_without_pyyaml(path: Path) -> dict[str, Any]:
    lines: list[tuple[int, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        cleaned = strip_comment(raw).rstrip()
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        lines.append((indent, cleaned.strip()))

    def parse_block(idx: int, indent: int) -> tuple[Any, int]:
        if idx >= len(lines):
            return {}, idx
        line_indent, content = lines[idx]
        if line_indent < indent:
            return {}, idx
        if content.startswith("- "):
            return parse_sequence(idx, line_indent)
        return parse_mapping(idx, line_indent)

    def parse_mapping(idx: int, indent: int) -> tuple[dict[str, Any], int]:
        result: dict[str, Any] = {}
        while idx < len(lines):
            line_indent, content = lines[idx]
            if line_indent < indent:
                break
            if line_indent > indent:
                raise ValueError(f"Unexpected indentation near: {content}")
            if content.startswith("- "):
                break
            key, value = split_key_value(content)
            key = parse_key(key)
            idx += 1
            if value == "":
                if idx < len(lines) and lines[idx][0] > line_indent:
                    child, idx = parse_block(idx, lines[idx][0])
                else:
                    child = {}
                result[key] = child
            else:
                result[key] = parse_scalar(value)
        return result, idx

    def parse_sequence(idx: int, indent: int) -> tuple[list[Any], int]:
        result: list[Any] = []
        while idx < len(lines):
            line_indent, content = lines[idx]
            if line_indent < indent:
                break
            if line_indent != indent or not content.startswith("- "):
                break
            rest = content[2:].strip()
            idx += 1
            if rest == "":
                if idx < len(lines) and lines[idx][0] > line_indent:
                    child, idx = parse_block(idx, lines[idx][0])
                else:
                    child = None
                result.append(child)
                continue
            if ":" in rest:
                key, value = split_key_value(rest)
                key = parse_key(key)
                item: dict[str, Any] = {}
                if value == "":
                    if idx < len(lines) and lines[idx][0] > line_indent:
                        child, idx = parse_block(idx, lines[idx][0])
                    else:
                        child = {}
                    item[key] = child
                else:
                    item[key] = parse_scalar(value)
                if idx < len(lines) and lines[idx][0] > line_indent:
                    extra, idx = parse_mapping(idx, lines[idx][0])
                    item.update(extra)
                result.append(item)
            else:
                result.append(parse_scalar(rest))
        return result, idx

    parsed, final_idx = parse_block(0, lines[0][0])
    if final_idx != len(lines):
        raise ValueError("Could not parse complete YAML file")
    if not isinstance(parsed, dict):
        raise ValueError("Top-level YAML must be a mapping")
    return parsed


def load_config() -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except ModuleNotFoundError:
        print("PyYAML not installed; using built-in YAML subset parser.", flush=True)
        return load_config_without_pyyaml(CONFIG_PATH)


def read_db_config() -> DbConfig:
    missing = [k for k in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD") if not os.environ.get(k)]
    if missing:
        raise SystemExit(f"Missing required env vars: {', '.join(missing)}")
    return DbConfig(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )


def assert_identifier(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe identifier: {identifier}")
    return identifier


def quote_sqlite(identifier: str) -> str:
    return '"' + assert_identifier(identifier).replace('"', '""') + '"'


def quote_mysql(identifier: str) -> str:
    return "`" + assert_identifier(identifier).replace("`", "``") + "`"


def quote_mysql_table(table_name: str) -> str:
    return ".".join(quote_mysql(part) for part in table_name.split("."))


def ensure_select_with_limit(sql: str) -> None:
    lowered = f" {sql.lower()} "
    if not sql.lstrip().lower().startswith("select"):
        raise ValueError(f"Only SELECT queries are allowed: {sql}")
    if " limit " not in lowered:
        raise ValueError(f"Every source query must include LIMIT: {sql}")
    forbidden = ("insert", "update", "delete", "drop", "alter", "truncate", "replace", "create")
    for token in forbidden:
        if re.search(rf"\b{token}\b", lowered):
            raise ValueError(f"Forbidden SQL token found in source query: {token}")


def fetch_dicts(conn: pymysql.connections.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if pymysql is None:
        raise RuntimeError("PyMySQL is required for online MySQL reads. Install requirements.txt before running data pull.")
    ensure_select_with_limit(sql)
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(sql, args)
        return list(cursor.fetchall())


def mysql_connect(config: DbConfig) -> pymysql.connections.Connection:
    if pymysql is None:
        raise RuntimeError("PyMySQL is required for online MySQL reads. Install requirements.txt before running data pull.")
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
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def convert_for_sqlite(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def create_raw_table(sqlite_conn: sqlite3.Connection, table_name: str, columns: list[str]) -> None:
    column_sql = ", ".join(f"{quote_sqlite(col)} TEXT" for col in columns)
    sqlite_conn.execute(f"DROP TABLE IF EXISTS {quote_sqlite(table_name)}")
    sqlite_conn.execute(f"CREATE TABLE {quote_sqlite(table_name)} ({column_sql})")


def insert_raw_rows(
    sqlite_conn: sqlite3.Connection,
    table_name: str,
    columns: list[str],
    rows: list[dict[str, Any]],
) -> None:
    if not rows:
        return
    placeholders = ", ".join("?" for _ in columns)
    column_sql = ", ".join(quote_sqlite(col) for col in columns)
    values = [tuple(convert_for_sqlite(row.get(col)) for col in columns) for row in rows]
    sqlite_conn.executemany(
        f"INSERT INTO {quote_sqlite(table_name)} ({column_sql}) VALUES ({placeholders})",
        values,
    )


def get_source_columns(mysql_conn: pymysql.connections.Connection, source_table: str) -> list[str]:
    sql = f"SELECT * FROM {quote_mysql_table(source_table)} LIMIT 1"
    rows = fetch_dicts(mysql_conn, sql)
    if not rows:
        raise ValueError(f"Source table returned no rows: {source_table}")
    return list(rows[0].keys())


def fetch_raw_table(
    mysql_conn: pymysql.connections.Connection,
    sqlite_conn: sqlite3.Connection,
    source_table: str,
    raw_table: str,
    batch_size: int,
    date_field: str | None,
) -> tuple[int, int, list[str]]:
    source_sql_name = quote_mysql_table(source_table)
    count_sql = f"SELECT COUNT(*) AS cnt FROM {source_sql_name} LIMIT 1"
    total = int(fetch_dicts(mysql_conn, count_sql)[0]["cnt"])
    columns = get_source_columns(mysql_conn, source_table)
    create_raw_table(sqlite_conn, raw_table, columns)
    print(f"[{raw_table}] 总行数: {total}", flush=True)

    loaded = 0
    if date_field:
        date_sql = (
            f"SELECT DISTINCT {quote_mysql(date_field)} AS batch_date "
            f"FROM {source_sql_name} ORDER BY {quote_mysql(date_field)} LIMIT {batch_size}"
        )
        dates = [row["batch_date"] for row in fetch_dicts(mysql_conn, date_sql)]
        for batch_date in dates:
            offset = 0
            while True:
                sql = (
                    f"SELECT * FROM {source_sql_name} "
                    f"WHERE {quote_mysql(date_field)} = %s "
                    f"ORDER BY {quote_mysql(date_field)}, {quote_mysql(columns[0])} "
                    f"LIMIT {batch_size} OFFSET {offset}"
                )
                rows = fetch_dicts(mysql_conn, sql, (batch_date,))
                insert_raw_rows(sqlite_conn, raw_table, columns, rows)
                sqlite_conn.commit()
                loaded += len(rows)
                print(f"  [{raw_table}] {batch_date}: +{len(rows)} ({loaded}/{total})", flush=True)
                if len(rows) < batch_size:
                    break
                offset += batch_size
    else:
        offset = 0
        order_cols = ", ".join(quote_mysql(c) for c in columns[:2])
        while True:
            sql = f"SELECT * FROM {source_sql_name} ORDER BY {order_cols} LIMIT {batch_size} OFFSET {offset}"
            rows = fetch_dicts(mysql_conn, sql)
            insert_raw_rows(sqlite_conn, raw_table, columns, rows)
            sqlite_conn.commit()
            loaded += len(rows)
            print(f"  [{raw_table}] {loaded}/{total} 已写入", flush=True)
            if len(rows) < batch_size:
                break
            offset += batch_size

    print(f"[{raw_table}] 完成", flush=True)
    return total, loaded, columns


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
    return None


def build_helpers(config: dict[str, Any]):
    bt_brands = {str(item).strip().lower() for item in config["global"]["bt_brands"]}

    def is_bt(brand: Any) -> int:
        if brand is None:
            return 0
        return 1 if str(brand).strip().lower() in bt_brands else 0

    return is_bt


def build_brand_repair(config: dict[str, Any]):
    repair_config = config["global"].get("brand_repair", {})
    enabled = bool(repair_config.get("enabled", False))
    only_when_missing = bool(repair_config.get("only_when_brand_missing", True))
    rules = repair_config.get("rules", [])
    normalized_rules: list[tuple[str, list[str], list[str]]] = []
    for rule in rules:
        brand = str(rule.get("brand", "")).strip()
        prefixes = [str(item).strip().lower() for item in rule.get("title_prefixes", []) if str(item).strip()]
        contains = [str(item).strip().lower() for item in rule.get("title_contains", []) if str(item).strip()]
        if brand and (prefixes or contains):
            normalized_rules.append((brand, prefixes, contains))

    def repair_brand(brand: Any, title: Any) -> str | None:
        raw_brand = "" if brand is None else str(brand).strip()
        if not enabled:
            return raw_brand or None
        if raw_brand and only_when_missing:
            return raw_brand
        title_text = "" if title is None else str(title).strip()
        title_lower = title_text.lower()
        for repaired_brand, prefixes, contains in normalized_rules:
            if any(title_lower.startswith(prefix) for prefix in prefixes):
                return repaired_brand
            if any(token in title_lower for token in contains):
                return repaired_brand
        return raw_brand or None

    return repair_brand


def sqlite_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({quote_sqlite(table_name)})").fetchall()]


def validate_enabled_config(config: dict[str, Any], raw_info_cols: set[str], raw_sales_cols: set[str]) -> None:
    g = config["global"]
    core = g["core_fields"]
    sales_required = {
        core["s_date"],
        core["asin"],
        core["source_date"],
        core["country_code"],
        core["brand"],
        core["title"],
        core["image_url"],
        g["sales_amount_field"],
        g["sales_revenue_field"],
        g["asp_field"],
        g["price_field"],
        g["price_range_field"],
    }
    info_required = {
        core["s_date"],
        core["asin"],
        core["country_code"],
        core["brand"],
        core["title"],
        core["image_url"],
    }
    for pl in config["product_lines"]:
        if not pl.get("enabled"):
            continue
        for dim in pl.get("dimensions", []):
            if dim["source_table"] == "info":
                info_required.add(dim["source_field"])
            elif dim["source_table"] == "sales":
                field = dim["source_field"]
                if field != g["derived_fields"]["price_range_clean"]:
                    sales_required.add(field)
            else:
                raise ValueError(f"Unsupported source_table in config: {dim['source_table']}")
    for dim in g.get("common_dimensions", []):
        if dim["source_table"] == "info":
            info_required.add(dim["source_field"])
        elif dim["source_table"] == "sales":
            sales_required.add(dim["source_field"])

    missing_info = sorted(info_required - raw_info_cols)
    missing_sales = sorted(sales_required - raw_sales_cols)
    if missing_info or missing_sales:
        raise ValueError(f"Missing configured fields. info={missing_info}, sales={missing_sales}")


def build_middle_tables(conn: sqlite3.Connection, config: dict[str, Any]) -> None:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    raw_brand_field = g.get("brand_repair", {}).get("raw_brand_field", "brand_raw")
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    raw_aliases = g["source_table_aliases"]

    conn.create_function("is_bt", 1, build_helpers(config))
    conn.create_function("repair_brand", 2, build_brand_repair(config))
    conn.create_function("clean_price_range", 1, clean_price_range)

    raw_info = raw_aliases["info"]
    raw_sales = raw_aliases["sales"]
    product_master = tables["product_master"]
    monthly_sales = tables["monthly_sales"]
    monthly_summary = tables["monthly_summary"]

    for table in (product_master, monthly_sales, monthly_summary):
        conn.execute(f"DROP TABLE IF EXISTS {quote_sqlite(table)}")

    info_cols = sqlite_columns(conn, raw_info)
    raw_brand_field = g.get("brand_repair", {}).get("raw_brand_field", "brand_raw")
    product_master_projection_parts: list[str] = []
    for col in info_cols:
        if col == core["brand"]:
            product_master_projection_parts.append(f"t.{quote_sqlite(col)} AS {quote_sqlite(raw_brand_field)}")
            product_master_projection_parts.append(
                f"repair_brand(t.{quote_sqlite(core['brand'])}, t.{quote_sqlite(core['title'])}) AS {quote_sqlite(core['brand'])}"
            )
        else:
            product_master_projection_parts.append(f"t.{quote_sqlite(col)}")
    raw_projection = ", ".join(product_master_projection_parts)
    latest_price = derived["price_range_clean"]

    conn.execute(
        f"""
        CREATE TABLE {quote_sqlite(product_master)} AS
        WITH ranked AS (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY {quote_sqlite(core["asin"])}
                    ORDER BY
                        CASE WHEN {quote_sqlite(core["country_code"])} = ? THEN 0 ELSE 1 END,
                        {quote_sqlite(core["s_date"])} DESC
                ) AS _rn
            FROM {quote_sqlite(raw_info)}
            WHERE {quote_sqlite(core["asin"])} IS NOT NULL AND {quote_sqlite(core["asin"])} != ''
        ),
        latest_price AS (
            SELECT {quote_sqlite(core["asin"])} AS _asin, {quote_sqlite(latest_price)} AS _price_range_clean
            FROM (
                SELECT
                    {quote_sqlite(core["asin"])},
                    clean_price_range({quote_sqlite(g["price_range_field"])}) AS {quote_sqlite(latest_price)},
                    ROW_NUMBER() OVER (
                        PARTITION BY {quote_sqlite(core["asin"])}
                        ORDER BY {quote_sqlite(core["s_date"])} DESC
                    ) AS _rn
                FROM {quote_sqlite(raw_sales)}
                WHERE {quote_sqlite(core["asin"])} IS NOT NULL AND {quote_sqlite(core["asin"])} != ''
            )
            WHERE _rn = 1
        )
        SELECT
            {raw_projection},
            is_bt(repair_brand(t.{quote_sqlite(core["brand"])}, t.{quote_sqlite(core["title"])})) AS {quote_sqlite(derived["is_bt"])},
            'https://www.amazon.com/dp/' || t.{quote_sqlite(core["asin"])} AS {quote_sqlite(derived["product_url"])},
            latest_price._price_range_clean AS {quote_sqlite(latest_price)}
        FROM ranked t
        LEFT JOIN latest_price ON t.{quote_sqlite(core["asin"])} = latest_price._asin
        WHERE t._rn = 1
        """,
        (g["country_filter"],),
    )

    conn.execute(
        f"""
        CREATE TABLE {quote_sqlite(monthly_sales)} AS
        SELECT
            {quote_sqlite(core["s_date"])} AS {quote_sqlite(core["s_date"])},
            {quote_sqlite(core["asin"])} AS {quote_sqlite(core["asin"])},
            {quote_sqlite(core["source_date"])} AS {quote_sqlite(core["source_date"])},
            {quote_sqlite(core["country_code"])} AS {quote_sqlite(core["country_code"])},
            {quote_sqlite(core["brand"])} AS {quote_sqlite(raw_brand_field)},
            repair_brand({quote_sqlite(core["brand"])}, {quote_sqlite(core["title"])}) AS {quote_sqlite(core["brand"])},
            {quote_sqlite(core["title"])} AS {quote_sqlite(core["title"])},
            {quote_sqlite(core["image_url"])} AS {quote_sqlite(core["image_url"])},
            CAST(COALESCE(NULLIF({quote_sqlite(g["sales_amount_field"])}, ''), '0') AS REAL) AS {quote_sqlite(derived["amount"])},
            CAST(COALESCE(NULLIF({quote_sqlite(g["sales_revenue_field"])}, ''), '0') AS REAL) AS {quote_sqlite(derived["sales"])},
            CAST(COALESCE(NULLIF({quote_sqlite(g["asp_field"])}, ''), '0') AS REAL) AS {quote_sqlite(derived["asp"])},
            CAST(COALESCE(NULLIF({quote_sqlite(g["price_field"])}, ''), '0') AS REAL) AS {quote_sqlite(derived["price"])},
            {quote_sqlite(g["price_range_field"])} AS {quote_sqlite(derived["price_range_raw"])},
            clean_price_range({quote_sqlite(g["price_range_field"])}) AS {quote_sqlite(derived["price_range_clean"])},
            is_bt(repair_brand({quote_sqlite(core["brand"])}, {quote_sqlite(core["title"])})) AS {quote_sqlite(derived["is_bt"])}
        FROM {quote_sqlite(raw_sales)}
        WHERE {quote_sqlite(core["country_code"])} = ?
        """,
        (g["country_filter"],),
    )

    conn.execute(f"CREATE INDEX idx_pm_asin ON {quote_sqlite(product_master)}({quote_sqlite(core['asin'])})")
    conn.execute(
        f"CREATE INDEX idx_ms_source_date ON {quote_sqlite(monthly_sales)}"
        f"({quote_sqlite(core['source_date'])}, {quote_sqlite(core['s_date'])})"
    )
    conn.execute(f"CREATE INDEX idx_ms_asin ON {quote_sqlite(monthly_sales)}({quote_sqlite(core['asin'])})")

    conn.execute(
        f"""
        CREATE TABLE {quote_sqlite(monthly_summary)} (
            {quote_sqlite(core["s_date"])} TEXT,
            {quote_sqlite(core["source_date"])} TEXT,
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

    def insert_aggregation(pl: dict[str, Any], dimension: dict[str, Any]) -> None:
        source_table = dimension["source_table"]
        source_field = dimension["source_field"]
        if source_table == "info":
            value_expr = f"pm.{quote_sqlite(source_field)}"
            join_clause = (
                f"LEFT JOIN {quote_sqlite(product_master)} pm "
                f"ON ms.{quote_sqlite(core['asin'])} = pm.{quote_sqlite(core['asin'])}"
            )
        elif source_table == "sales":
            value_expr = f"ms.{quote_sqlite(source_field)}"
            join_clause = ""
        else:
            raise ValueError(f"Unsupported dimension source_table: {source_table}")

        conn.execute(
            f"""
            INSERT INTO {quote_sqlite(monthly_summary)}
            SELECT
                ms.{quote_sqlite(core["s_date"])},
                ? AS {quote_sqlite(core["source_date"])},
                ? AS product_line_name,
                ? AS dimension_name,
                {value_expr} AS dimension_value,
                SUM(ms.{quote_sqlite(derived["sales"])}) AS total_sales,
                SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["sales"])} ELSE 0 END) AS bt_sales,
                SUM(ms.{quote_sqlite(derived["amount"])}) AS total_amount,
                SUM(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(derived["amount"])} ELSE 0 END) AS bt_amount,
                COUNT(DISTINCT ms.{quote_sqlite(core["asin"])}) AS asin_count,
                COUNT(DISTINCT CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 THEN ms.{quote_sqlite(core["asin"])} END) AS bt_asin_count,
                AVG(CASE WHEN ms.{quote_sqlite(derived["asp"])} > 0 THEN ms.{quote_sqlite(derived["asp"])} END) AS avg_asp,
                AVG(CASE WHEN ms.{quote_sqlite(derived["is_bt"])} = 1 AND ms.{quote_sqlite(derived["asp"])} > 0 THEN ms.{quote_sqlite(derived["asp"])} END) AS bt_avg_asp
            FROM {quote_sqlite(monthly_sales)} ms
            {join_clause}
            WHERE ms.{quote_sqlite(core["source_date"])} = ?
              AND {value_expr} IS NOT NULL AND {value_expr} != ''
            GROUP BY ms.{quote_sqlite(core["s_date"])}, dimension_value
            """,
            (pl["source_date_filter"], pl["name"], dimension["name"], pl["source_date_filter"]),
        )

    def insert_total(pl: dict[str, Any]) -> None:
        conn.execute(
            f"""
            INSERT INTO {quote_sqlite(monthly_summary)}
            SELECT
                {quote_sqlite(core["s_date"])},
                ? AS {quote_sqlite(core["source_date"])},
                ? AS product_line_name,
                ? AS dimension_name,
                ? AS dimension_value,
                SUM({quote_sqlite(derived["sales"])}),
                SUM(CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 THEN {quote_sqlite(derived["sales"])} ELSE 0 END),
                SUM({quote_sqlite(derived["amount"])}),
                SUM(CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 THEN {quote_sqlite(derived["amount"])} ELSE 0 END),
                COUNT(DISTINCT {quote_sqlite(core["asin"])}),
                COUNT(DISTINCT CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 THEN {quote_sqlite(core["asin"])} END),
                AVG(CASE WHEN {quote_sqlite(derived["asp"])} > 0 THEN {quote_sqlite(derived["asp"])} END),
                AVG(CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 AND {quote_sqlite(derived["asp"])} > 0 THEN {quote_sqlite(derived["asp"])} END)
            FROM {quote_sqlite(monthly_sales)}
            WHERE {quote_sqlite(core["source_date"])} = ?
            GROUP BY {quote_sqlite(core["s_date"])}
            """,
            (
                pl["source_date_filter"],
                pl["name"],
                labels["total_dimension"],
                labels["total_value"],
                pl["source_date_filter"],
            ),
        )

    for pl in config["product_lines"]:
        if not pl.get("enabled", False):
            continue
        print(f"  聚合品线: {pl['display_name']} ...", flush=True)
        insert_total(pl)
        for dim in g.get("common_dimensions", []) + pl.get("dimensions", []):
            insert_aggregation(pl, dim)
        print(f"    维度数: {len(pl.get('dimensions', []))} + {len(g.get('common_dimensions', []))} + 1", flush=True)

    conn.execute(
        f"""
        INSERT INTO {quote_sqlite(monthly_summary)}
        SELECT
            {quote_sqlite(core["s_date"])},
            {quote_sqlite(core["source_date"])},
            ?,
            ?,
            ?,
            SUM({quote_sqlite(derived["sales"])}),
            SUM(CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 THEN {quote_sqlite(derived["sales"])} ELSE 0 END),
            SUM({quote_sqlite(derived["amount"])}),
            SUM(CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 THEN {quote_sqlite(derived["amount"])} ELSE 0 END),
            COUNT(DISTINCT {quote_sqlite(core["asin"])}),
            COUNT(DISTINCT CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 THEN {quote_sqlite(core["asin"])} END),
            AVG(CASE WHEN {quote_sqlite(derived["asp"])} > 0 THEN {quote_sqlite(derived["asp"])} END),
            AVG(CASE WHEN {quote_sqlite(derived["is_bt"])} = 1 AND {quote_sqlite(derived["asp"])} > 0 THEN {quote_sqlite(derived["asp"])} END)
        FROM {quote_sqlite(monthly_sales)}
        WHERE {quote_sqlite(core["source_date"])} IS NOT NULL AND {quote_sqlite(core["source_date"])} != ''
        GROUP BY {quote_sqlite(core["s_date"])}, {quote_sqlite(core["source_date"])}
        """,
        (labels["cross_product_line"], labels["total_dimension"], labels["total_value"]),
    )
    conn.execute(
        f"CREATE INDEX idx_mms_lookup ON {quote_sqlite(monthly_summary)}"
        f"(product_line_name, dimension_name, {quote_sqlite(core['s_date'])})"
    )
    conn.commit()


def rows_as_dicts(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    previous = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql, args)
        rows = []
        for row in cur.fetchall():
            item: dict[str, Any] = {}
            for key in row.keys():
                value = row[key]
                if isinstance(value, float):
                    value = round(value, 2)
                item[key] = value
            rows.append(item)
        return rows
    finally:
        conn.row_factory = previous


def scalar(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> Any:
    return conn.execute(sql, args).fetchone()[0]


def active_analysis_line(config: dict[str, Any]) -> dict[str, Any]:
    target = config["global"].get("analysis_product_line")
    for pl in config["product_lines"]:
        if pl["name"] == target:
            return pl
    for pl in config["product_lines"]:
        if pl.get("enabled", False):
            return pl
    raise ValueError("No enabled product line found")


def build_data_quality(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    totals: dict[str, int],
    loaded: dict[str, int],
) -> tuple[dict[str, Any], str]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    raw_brand_field = g.get("brand_repair", {}).get("raw_brand_field", "brand_raw")
    labels = g["summary_labels"]
    raw_aliases = g["source_table_aliases"]
    tables = g["middle_tables"]
    analysis_pl = active_analysis_line(config)
    price_total = scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(tables['monthly_sales'])}")
    price_clean = scalar(
        conn,
        f"SELECT COUNT(1) FROM {quote_sqlite(tables['monthly_sales'])} "
        f"WHERE {quote_sqlite(derived['price_range_clean'])} IS NOT NULL AND {quote_sqlite(derived['price_range_clean'])} != ''",
    )
    date_min, date_max = conn.execute(
        f"SELECT MIN({quote_sqlite(core['s_date'])}), MAX({quote_sqlite(core['s_date'])}) "
        f"FROM {quote_sqlite(tables['monthly_sales'])}"
    ).fetchone()
    source_rows = conn.execute(
        f"""
        SELECT {quote_sqlite(core["source_date"])}, COUNT(1), COUNT(DISTINCT {quote_sqlite(core["asin"])})
        FROM {quote_sqlite(tables["monthly_sales"])}
        GROUP BY {quote_sqlite(core["source_date"])}
        ORDER BY COUNT(1) DESC
        """
    ).fetchall()
    dimension_rows = []
    dimension_names = [labels["total_dimension"]]
    dimension_names.extend(dim["name"] for dim in g.get("common_dimensions", []))
    dimension_names.extend(dim["name"] for dim in analysis_pl.get("dimensions", []))
    for name in dimension_names:
        cnt = scalar(
            conn,
            f"""
            SELECT COUNT(1) FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ? AND dimension_name = ?
            """,
            (analysis_pl["name"], name),
        )
        dimension_rows.append((name, cnt))

    data_quality = {
        "raw_info_rows": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(raw_aliases['info'])}"),
        "raw_sales_rows": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(raw_aliases['sales'])}"),
        "info_total_rows": totals["info"],
        "info_loaded_rows": loaded["info"],
        "sales_total_rows": totals["sales"],
        "sales_loaded_rows": loaded["sales"],
        "mid_product_master_rows": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(tables['product_master'])}"),
        "mid_monthly_sales_rows": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(tables['monthly_sales'])}"),
        "mid_monthly_summary_rows": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(tables['monthly_summary'])}"),
        "date_range": f"{date_min} ~ {date_max}",
        "bt_asin_count": scalar(
            conn,
            f"SELECT COUNT(DISTINCT {quote_sqlite(core['asin'])}) FROM {quote_sqlite(tables['monthly_sales'])} "
            f"WHERE {quote_sqlite(derived['is_bt'])} = 1",
        ),
        "price_range_clean_coverage": f"{round(price_clean * 100.0 / price_total, 2) if price_total else 0}%",
        "source_date_distribution": [
            {"source_date": row[0], "rows": row[1], "asins": row[2]} for row in source_rows
        ],
        "analysis_product_line_dimension_rows": [
            {"dimension_name": name, "rows": cnt} for name, cnt in dimension_rows
        ],
    }

    lines = ["=== 数据质量检查 ===", ""]
    for tbl in (
        raw_aliases["info"],
        raw_aliases["sales"],
        tables["product_master"],
        tables["monthly_sales"],
        tables["monthly_summary"],
    ):
        lines.append(f"  {tbl}: {scalar(conn, f'SELECT COUNT(1) FROM {quote_sqlite(tbl)}')} 行")
    lines.append("")
    lines.append(f"  时间范围: {date_min} ~ {date_max}")
    lines.append(f"  BT ASIN 数: {data_quality['bt_asin_count']}")
    lines.append("")
    lines.append("  品线分布:")
    for row in source_rows:
        lines.append(f"    {row[0]}: {row[1]} 行, {row[2]} ASIN")
    coverage_int = int(price_clean * 100 // price_total) if price_total else 0
    lines.append("")
    lines.append(f"  价格段清洗覆盖率: {price_clean}/{price_total} = {coverage_int}%")
    lines.append("")
    lines.append(f"  {analysis_pl['source_date_filter']}维度覆盖率:")
    for name, cnt in dimension_rows:
        lines.append(f"    {name}: {cnt} 行")
    return data_quality, "\n".join(lines)


def run_m1_m2(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    data_quality: dict[str, Any],
    as_of_month: str | None = None,
) -> dict[str, Any]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    raw_brand_field = g.get("brand_repair", {}).get("raw_brand_field", "brand_raw")
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    analysis_pl = active_analysis_line(config)
    brand_dimension = g["common_dimensions"][0]["name"]
    source_filter = analysis_pl["source_date_filter"]
    product_line_name = analysis_pl["name"]
    monthly_summary = tables["monthly_summary"]
    monthly_sales = tables["monthly_sales"]
    product_master = tables["product_master"]

    if as_of_month:
        latest = scalar(
            conn,
            f"""
            SELECT MAX({quote_sqlite(core['s_date'])})
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ? AND {quote_sqlite(core['s_date'])} <= ?
            """,
            (product_line_name, as_of_month),
        )
    else:
        latest = scalar(
            conn,
            f"SELECT MAX({quote_sqlite(core['s_date'])}) FROM {quote_sqlite(monthly_summary)} WHERE product_line_name = ?",
            (product_line_name,),
        )
    if latest is None:
        raise ValueError(f"No M1/M2 data found for product_line={product_line_name}, as_of_month={as_of_month}")
    latest_total_sales = scalar(
        conn,
        f"""
        SELECT total_sales FROM {quote_sqlite(monthly_summary)}
        WHERE product_line_name = ? AND dimension_name = ? AND dimension_value = ? AND {quote_sqlite(core["s_date"])} = ?
        """,
        (product_line_name, labels["total_dimension"], labels["total_value"], latest),
    )

    results: dict[str, Any] = {
        "data_quality": data_quality,
        "M1_1_market_trend": rows_as_dicts(
            conn,
            f"""
            SELECT {quote_sqlite(core["s_date"])} AS s_date, {quote_sqlite(core["source_date"])} AS source_date,
                   total_sales, total_amount
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ? AND {quote_sqlite(core["s_date"])} <= ?
            ORDER BY source_date, s_date
            """,
            (labels["cross_product_line"], latest),
        ),
        "M1_2_bt_share": rows_as_dicts(
            conn,
            f"""
            SELECT {quote_sqlite(core["s_date"])} AS s_date,
                   total_sales,
                   bt_sales,
                   ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_share_pct,
                   total_amount,
                   bt_amount,
                   ROUND(bt_amount * 100.0 / NULLIF(total_amount, 0), 2) AS bt_amount_share_pct
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ? AND dimension_name = ? AND dimension_value = ?
              AND {quote_sqlite(core["s_date"])} <= ?
            ORDER BY s_date
            """,
            (product_line_name, labels["total_dimension"], labels["total_value"], latest),
        ),
        "M1_3_asp_comparison": rows_as_dicts(
            conn,
            f"""
            SELECT {quote_sqlite(core["s_date"])} AS s_date,
                   avg_asp,
                   bt_avg_asp,
                   ROUND((bt_avg_asp - avg_asp) * 100.0 / NULLIF(avg_asp, 0), 2) AS asp_premium_pct
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ? AND dimension_name = ? AND dimension_value = ?
              AND {quote_sqlite(core["s_date"])} <= ?
            ORDER BY s_date
            """,
            (product_line_name, labels["total_dimension"], labels["total_value"], latest),
        ),
        "M1_4_recent_13m": rows_as_dicts(
            conn,
            f"""
            SELECT {quote_sqlite(core["s_date"])} AS s_date, total_sales, bt_sales, total_amount, bt_amount
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ? AND dimension_name = ? AND dimension_value = ?
              AND {quote_sqlite(core["s_date"])} <= ?
            ORDER BY s_date DESC
            LIMIT 13
            """,
            (product_line_name, labels["total_dimension"], labels["total_value"], latest),
        ),
        "M2_1_month": latest,
        "M2_1_top10_brands": rows_as_dicts(
            conn,
            f"""
            SELECT
                dimension_value AS brand,
                total_sales,
                total_amount,
                avg_asp,
                asin_count,
                ROUND(total_sales * 100.0 / NULLIF(?, 0), 2) AS market_share_pct,
                CASE WHEN LOWER(TRIM(dimension_value)) IN ({",".join("?" for _ in g["bt_brands"])}) THEN 1 ELSE 0 END AS is_bt
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
              AND dimension_value IS NOT NULL AND dimension_value != ''
            ORDER BY total_sales DESC
            LIMIT 10
            """,
            (
                latest_total_sales,
                *[str(item).strip().lower() for item in g["bt_brands"]],
                product_line_name,
                brand_dimension,
                latest,
            ),
        ),
        "M2_2_top10_asins": rows_as_dicts(
            conn,
            f"""
            SELECT
                ms.{quote_sqlite(core["asin"])} AS asin,
                ms.{quote_sqlite(raw_brand_field)} AS brand_raw,
                ms.{quote_sqlite(core["brand"])} AS brand,
                ms.{quote_sqlite(core["title"])} AS title,
                ms.{quote_sqlite(derived["sales"])} AS sales,
                ms.{quote_sqlite(derived["amount"])} AS amount,
                ms.{quote_sqlite(derived["asp"])} AS asp,
                ms.{quote_sqlite(derived["is_bt"])} AS is_bt,
                COALESCE(pm.{quote_sqlite(core["image_url"])}, ms.{quote_sqlite(core["image_url"])}) AS image_url,
                COALESCE(pm.{quote_sqlite(derived["product_url"])}, 'https://www.amazon.com/dp/' || ms.{quote_sqlite(core["asin"])}) AS product_url
            FROM {quote_sqlite(monthly_sales)} ms
            LEFT JOIN {quote_sqlite(product_master)} pm ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
            WHERE ms.{quote_sqlite(core["source_date"])} = ? AND ms.{quote_sqlite(core["s_date"])} = ?
            ORDER BY ms.{quote_sqlite(derived["sales"])} DESC
            LIMIT 10
            """,
            (source_filter, latest),
        ),
        "M2_3_brand_asp": rows_as_dicts(
            conn,
            f"""
            SELECT dimension_value AS brand, avg_asp, bt_avg_asp, total_sales
            FROM {quote_sqlite(monthly_summary)}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
              AND dimension_value IS NOT NULL AND dimension_value != ''
            ORDER BY total_sales DESC
            LIMIT 10
            """,
            (product_line_name, brand_dimension, latest),
        ),
        "M2_4_month": latest,
        "M2_4_new_asins": rows_as_dicts(
            conn,
            f"""
            WITH prev_asins AS (
                SELECT DISTINCT {quote_sqlite(core["asin"])} FROM {quote_sqlite(monthly_sales)}
                WHERE {quote_sqlite(core["source_date"])} = ? AND {quote_sqlite(core["s_date"])} < ?
            )
            SELECT
                ms.{quote_sqlite(core["asin"])} AS asin,
                ms.{quote_sqlite(raw_brand_field)} AS brand_raw,
                ms.{quote_sqlite(core["brand"])} AS brand,
                ms.{quote_sqlite(core["title"])} AS title,
                ms.{quote_sqlite(derived["sales"])} AS sales,
                ms.{quote_sqlite(derived["amount"])} AS amount,
                ms.{quote_sqlite(derived["asp"])} AS asp,
                ms.{quote_sqlite(derived["is_bt"])} AS is_bt,
                COALESCE(pm.{quote_sqlite(core["image_url"])}, ms.{quote_sqlite(core["image_url"])}) AS image_url
            FROM {quote_sqlite(monthly_sales)} ms
            LEFT JOIN {quote_sqlite(product_master)} pm ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
            WHERE ms.{quote_sqlite(core["source_date"])} = ?
              AND ms.{quote_sqlite(core["s_date"])} = ?
              AND ms.{quote_sqlite(core["asin"])} NOT IN (SELECT {quote_sqlite(core["asin"])} FROM prev_asins)
            ORDER BY ms.{quote_sqlite(derived["sales"])} DESC
            LIMIT 20
            """,
            (source_filter, latest, source_filter, latest),
        ),
    }
    RESULT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def main() -> int:
    started = time.time()
    config = load_config()
    db_config = read_db_config()
    g = config["global"]
    core = g["core_fields"]
    raw_aliases = g["source_table_aliases"]
    source_tables = g["source_tables"]
    batch_size = int(g["batch_size"])

    mysql_conn = mysql_connect(db_config)
    sqlite_conn = sqlite_connect()
    totals: dict[str, int] = {}
    loaded: dict[str, int] = {}
    try:
        info_total, info_loaded, info_cols = fetch_raw_table(
            mysql_conn,
            sqlite_conn,
            source_tables["info"],
            raw_aliases["info"],
            batch_size,
            None,
        )
        totals["info"] = info_total
        loaded["info"] = info_loaded
        sales_total, sales_loaded, sales_cols = fetch_raw_table(
            mysql_conn,
            sqlite_conn,
            source_tables["sales"],
            raw_aliases["sales"],
            batch_size,
            core["s_date"],
        )
        totals["sales"] = sales_total
        loaded["sales"] = sales_loaded
    finally:
        mysql_conn.close()

    validate_enabled_config(config, set(info_cols), set(sales_cols))
    print("=== 源表拉取完成 ===", flush=True)
    print("构建中间表 ...", flush=True)
    build_middle_tables(sqlite_conn, config)
    print("=== 中间表构建完成 ===", flush=True)
    data_quality, quality_text = build_data_quality(sqlite_conn, config, totals, loaded)
    print("", flush=True)
    print(quality_text, flush=True)
    results = run_m1_m2(sqlite_conn, config, data_quality)
    sqlite_conn.close()

    print("", flush=True)
    print("=== M1/M2 分析完成，结果已保存到 m1_m2_results.json ===", flush=True)
    print(f"最新月份: {results['M2_1_month']}", flush=True)
    print(f"JSON 键: {list(results.keys())}", flush=True)
    print(f"wrote {DB_PATH}", flush=True)
    print(f"wrote {RESULT_PATH}", flush=True)
    print(f"elapsed_seconds={time.time() - started:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
