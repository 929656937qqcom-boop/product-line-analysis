from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pymysql


ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "bsr_nr_validation_checker.html"
DEFAULT_LIST_TABLE = "ods.ods_amazon_hour_bsr_nr_list_di"
DEFAULT_DETAIL_TABLE = "ods.ods_amazon_hour_product_detail_di"

FIELD_CANDIDATES: dict[str, dict[str, list[str]]] = {
    "list": {
        "asin": ["asin", "child_asin", "childAsin"],
        "crawlTime": ["crawl_time", "crawlTime", "crawltime", "snapshot_time", "capture_time", "spider_time"],
        "listType": ["list_type", "type", "rank_type", "ranking_type", "rankType"],
        "rank": ["rank", "ranking", "rank_no", "rank_num", "position", "bsr_rank", "nr_rank"],
        "category": ["category", "category_name", "node_name", "rank_category"],
    },
    "detail": {
        "asin": ["asin", "child_asin", "childAsin"],
        "crawlTime": ["crawl_time", "crawlTime", "crawltime", "snapshot_time", "capture_time", "spider_time"],
        "title": ["title", "product_title", "item_title", "name", "product_name"],
        "brand": ["brand", "brand_name", "store_brand"],
        "price": ["price", "sell_price", "current_price", "final_price"],
        "rating": ["rating", "star", "stars", "review_rating"],
        "reviewCount": ["review_count", "reviews", "ratings_total", "comment_count"],
        "firstAvailable": ["date_first_available", "first_available", "listing_date", "available_date", "first_online_date", "launch_date"],
    },
}


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def db_config() -> dict[str, Any]:
    load_dotenv(ROOT / ".env.local")
    load_dotenv(ROOT / ".env")
    missing = [key for key in ("DB_HOST", "DB_USER", "DB_PASSWORD") if not os.environ.get(key)]
    if missing:
        raise RuntimeError(f"Missing Doris env vars: {', '.join(missing)}")
    return {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ.get("DB_PORT", "19330")),
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "charset": "utf8mb4",
        "connect_timeout": 10,
        "read_timeout": 60,
        "write_timeout": 10,
        "cursorclass": pymysql.cursors.DictCursor,
    }


def quote_ident(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier or ""):
        raise ValueError(f"Unsafe identifier: {identifier}")
    return f"`{identifier}`"


def split_table_name(value: str, default_schema: str = "ods") -> tuple[str, str]:
    clean = value.strip().strip("`")
    if "." in clean:
        schema, table = clean.split(".", 1)
        return schema, table
    return default_schema, clean


def query(conn, sql: str) -> list[dict[str, Any]]:
    verb = sql.strip().split(None, 1)[0].lower()
    if verb not in {"show", "describe", "select"}:
        raise ValueError(f"SQL verb not allowed: {verb}")
    if verb == "select" and not re.search(r"\blimit\s+\d+\b", sql, re.I):
        raise ValueError("SELECT must include LIMIT")
    with conn.cursor() as cur:
        cur.execute(sql)
        return list(cur.fetchall())


def table_exists(conn, schema: str, table: str) -> bool:
    rows = query(conn, f"SHOW TABLES FROM {quote_ident(schema)}")
    return any(str(value) == table for row in rows for value in row.values())


def resolve_table(conn, configured: str) -> tuple[str, str]:
    schema, table = split_table_name(configured)
    if table_exists(conn, schema, table):
        return schema, table
    schemas = [item.strip() for item in os.environ.get("DB_SCHEMAS", "ods,dwd,dim,ads,dws,sqt_bi").split(",") if item.strip()]
    for candidate_schema in schemas:
        if table_exists(conn, candidate_schema, table):
            return candidate_schema, table
    raise RuntimeError(f"Cannot resolve table {configured}")


def describe(conn, schema: str, table: str) -> list[str]:
    rows = query(conn, f"DESCRIBE {quote_ident(schema)}.{quote_ident(table)}")
    return [str(row.get("Field") or row.get("Column") or row.get("name") or "") for row in rows]


def compact(value: str) -> str:
    return re.sub(r"[\s_\-./()\[\]]+", "", value.strip().lower())


def auto_map(columns: list[str], kind: str) -> dict[str, str]:
    by_compact = {compact(column): column for column in columns}
    mapping: dict[str, str] = {}
    for field, candidates in FIELD_CANDIDATES[kind].items():
        found = next((candidate for candidate in candidates if compact(candidate) in by_compact), "")
        mapping[field] = by_compact.get(compact(found), "") if found else ""
    return mapping


def month_range(month: str) -> tuple[str, str]:
    match = re.fullmatch(r"(\d{4})-(\d{2})", month)
    if not match:
        raise ValueError("month must be YYYY-MM")
    year = int(match.group(1))
    month_num = int(match.group(2))
    if month_num < 1 or month_num > 12:
        raise ValueError("month must be YYYY-MM")
    next_year = year + (1 if month_num == 12 else 0)
    next_month = 1 if month_num == 12 else month_num + 1
    return f"{year:04d}-{month_num:02d}-01 00:00:00", f"{next_year:04d}-{next_month:02d}-01 00:00:00"


def default_month() -> str:
    now = datetime.now(timezone.utc)
    year = now.year
    month_num = now.month - 1
    if month_num == 0:
        year -= 1
        month_num = 12
    return f"{year:04d}-{month_num:02d}"


def table_sql(ref: tuple[str, str]) -> str:
    return f"{quote_ident(ref[0])}.{quote_ident(ref[1])}"


def col_expr(alias: str, column: str | None, fallback: str = "''") -> str:
    return f"CAST({alias}.{quote_ident(column)} AS CHAR)" if column else fallback


def date_filter(alias: str, column: str, start: str, end: str) -> str:
    col = f"{alias}.{quote_ident(column)}"
    return f"{col} >= '{start}' AND {col} < '{end}'"


def text(value: Any) -> str:
    return "" if value is None else str(value)


def number(value: Any) -> int:
    try:
        return int(float(value or 0))
    except (TypeError, ValueError):
        return 0


def rank_number(value: Any) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", text(value))
    return float(match.group(0)) if match else None


def normalize_type(value: Any) -> str:
    raw = text(value).strip().upper()
    if raw == "NR" or "NEW" in raw:
        return "NR"
    if raw == "BSR" or "BEST" in raw or "SELLER" in raw:
        return "BSR"
    return raw or "OTHER"


def date_only(value: Any) -> str:
    match = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text(value).strip())
    return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}" if match else ""


def date_in_month(value: str, month: str) -> bool:
    if not value:
        return False
    start, end = month_range(month)
    candidate = f"{value} 00:00:00"
    return start <= candidate < end


def build_candidates(rows: list[dict[str, Any]], month: str) -> list[dict[str, Any]]:
    by_asin: dict[str, dict[str, Any]] = {}
    for row in rows:
        asin = row["asin"]
        item = by_asin.setdefault(
            asin,
            {
                "asin": asin,
                "s_date": month,
                "in_nr": 0,
                "in_bsr": 0,
                "best_nr_rank": None,
                "best_bsr_rank": None,
                "_days": set(),
                "first_crawl_time": row["crawl_time"],
                "latest_crawl_time": row["crawl_time"],
                "detail_hit_rows": 0,
                "list_rows": 0,
                "date_first_available": "",
                "market_new_tag": "not_new",
                "title": "",
                "brand": "",
                "price": "",
                "rating": "",
                "review_count": "",
            },
        )
        item["list_rows"] += 1
        item["detail_hit_rows"] += row["detail_hit"]
        item["_days"].add(row["crawl_time"][:10])
        item["first_crawl_time"] = min(item["first_crawl_time"], row["crawl_time"])
        item["latest_crawl_time"] = max(item["latest_crawl_time"], row["crawl_time"])
        if row["list_type"] == "NR":
            item["in_nr"] = 1
            if row["rank"] is not None and (item["best_nr_rank"] is None or row["rank"] < item["best_nr_rank"]):
                item["best_nr_rank"] = row["rank"]
        if row["list_type"] == "BSR":
            item["in_bsr"] = 1
            if row["rank"] is not None and (item["best_bsr_rank"] is None or row["rank"] < item["best_bsr_rank"]):
                item["best_bsr_rank"] = row["rank"]
        for field in ("date_first_available", "title", "brand", "price", "rating", "review_count"):
            if not item[field] and row.get(field):
                item[field] = row[field]
    out = []
    for item in by_asin.values():
        item["active_days"] = len(item.pop("_days"))
        item["market_new_tag"] = (
            "new_in_month"
            if date_in_month(item["date_first_available"], month)
            else ("nr_signal" if not item["date_first_available"] and item["in_nr"] else "not_new")
        )
        out.append(item)
    return sorted(out, key=lambda row: ({"new_in_month": 0, "nr_signal": 1, "not_new": 2}[row["market_new_tag"]], row["asin"]))


def validation_payload(month: str, limit: int) -> dict[str, Any]:
    start, end = month_range(month)
    conn = pymysql.connect(**db_config())
    try:
        list_ref = resolve_table(conn, os.environ.get("BSR_NR_LIST_TABLE", DEFAULT_LIST_TABLE))
        detail_ref = resolve_table(conn, os.environ.get("BSR_NR_DETAIL_TABLE", DEFAULT_DETAIL_TABLE))
        list_mapping = auto_map(describe(conn, *list_ref), "list")
        detail_mapping = auto_map(describe(conn, *detail_ref), "detail")
        missing_list = [field for field in ("asin", "crawlTime") if not list_mapping.get(field)]
        missing_detail = [field for field in ("asin", "crawlTime") if not detail_mapping.get(field)]
        if missing_list or missing_detail:
            return {
                "ok": False,
                "error": "Missing required fields",
                "sourceTables": {"list": ".".join(list_ref), "detail": ".".join(detail_ref)},
                "listMapping": list_mapping,
                "detailMapping": detail_mapping,
                "missingList": missing_list,
                "missingDetail": missing_detail,
            }

        l_table = table_sql(list_ref)
        d_table = table_sql(detail_ref)
        l_asin = quote_ident(list_mapping["asin"])
        l_time = quote_ident(list_mapping["crawlTime"])
        d_asin = quote_ident(detail_mapping["asin"])
        d_time = quote_ident(detail_mapping["crawlTime"])
        type_expr = col_expr("l", list_mapping.get("listType"))
        rank_expr = col_expr("l", list_mapping.get("rank"))
        nr_cond = f"(UPPER({type_expr}) = 'NR' OR UPPER({type_expr}) LIKE '%NEW%')" if list_mapping.get("listType") else "0=1"
        bsr_cond = (
            f"(UPPER({type_expr}) = 'BSR' OR UPPER({type_expr}) LIKE '%BEST%' OR UPPER({type_expr}) LIKE '%SELLER%')"
            if list_mapping.get("listType")
            else "0=1"
        )
        list_where = date_filter("l", list_mapping["crawlTime"], start, end)
        detail_where = date_filter("d", detail_mapping["crawlTime"], start, end)

        count_row = query(
            conn,
            f"""
            SELECT COUNT(*) AS list_rows,
                   COUNT(DISTINCT l.{l_asin}) AS asin_count,
                   COUNT(DISTINCT CASE WHEN {nr_cond} THEN l.{l_asin} END) AS nr_asins,
                   COUNT(DISTINCT CASE WHEN {bsr_cond} THEN l.{l_asin} END) AS bsr_asins
            FROM {l_table} l
            WHERE {list_where}
            LIMIT 1
            """,
        )[0]
        hit_row = query(
            conn,
            f"""
            SELECT COUNT(*) AS hit_rows
            FROM {l_table} l
            INNER JOIN {d_table} d ON l.{l_asin} = d.{d_asin} AND l.{l_time} = d.{d_time}
            WHERE {list_where}
            LIMIT 1
            """,
        )[0]
        list_dup = query(
            conn,
            f"""
            SELECT COUNT(*) AS duplicate_keys
            FROM (
              SELECT l.{l_asin}, l.{l_time}, COUNT(*) AS n
              FROM {l_table} l
              WHERE {list_where}
              GROUP BY l.{l_asin}, l.{l_time}
              HAVING COUNT(*) > 1
            ) x
            LIMIT 1
            """,
        )[0]
        detail_dup = query(
            conn,
            f"""
            SELECT COUNT(*) AS duplicate_keys
            FROM (
              SELECT d.{d_asin}, d.{d_time}, COUNT(*) AS n
              FROM {d_table} d
              WHERE {detail_where}
              GROUP BY d.{d_asin}, d.{d_time}
              HAVING COUNT(*) > 1
            ) x
            LIMIT 1
            """,
        )[0]

        sample_rows = query(
            conn,
            f"""
            SELECT CAST(l.{l_asin} AS CHAR) AS asin,
                   CAST(l.{l_time} AS CHAR) AS crawl_time,
                   {type_expr} AS list_type_raw,
                   {rank_expr} AS rank_raw,
                   {col_expr("l", list_mapping.get("category"))} AS category,
                   CASE WHEN d.{d_asin} IS NULL THEN 0 ELSE 1 END AS detail_hit,
                   {col_expr("d", detail_mapping.get("title"))} AS title,
                   {col_expr("d", detail_mapping.get("brand"))} AS brand,
                   {col_expr("d", detail_mapping.get("price"))} AS price,
                   {col_expr("d", detail_mapping.get("rating"))} AS rating,
                   {col_expr("d", detail_mapping.get("reviewCount"))} AS review_count,
                   {col_expr("d", detail_mapping.get("firstAvailable"))} AS date_first_available
            FROM {l_table} l
            LEFT JOIN {d_table} d ON l.{l_asin} = d.{d_asin} AND l.{l_time} = d.{d_time}
            WHERE {list_where}
            ORDER BY l.{l_time} DESC
            LIMIT {limit}
            """,
        )

        joined = []
        seen: set[str] = set()
        duplicates: set[str] = set()
        for idx, row in enumerate(sample_rows, start=1):
            asin = text(row.get("asin")).strip().upper()
            crawl_time = text(row.get("crawl_time"))
            key = f"{asin}|{crawl_time}"
            if key in seen:
                duplicates.add(key)
            seen.add(key)
            first_available = date_only(row.get("date_first_available"))
            list_type = normalize_type(row.get("list_type_raw"))
            joined.append(
                {
                    "asin": asin,
                    "crawl_time": crawl_time,
                    "list_type": list_type,
                    "rank": rank_number(row.get("rank_raw")),
                    "category": text(row.get("category")),
                    "detail_hit": 1 if number(row.get("detail_hit")) else 0,
                    "duplicate_key": 0,
                    "invalid_time": 0,
                    "title": text(row.get("title")),
                    "brand": text(row.get("brand")),
                    "price": text(row.get("price")),
                    "rating": text(row.get("rating")),
                    "review_count": text(row.get("review_count")),
                    "date_first_available": first_available,
                    "market_new_tag": "new_in_month" if date_in_month(first_available, month) else ("nr_signal" if not first_available and list_type == "NR" else "not_new"),
                    "key": key,
                    "source_row": idx,
                }
            )
        for row in joined:
            row["duplicate_key"] = 1 if row["key"] in duplicates else 0
        candidates = build_candidates(joined, month)
        list_rows = number(count_row.get("list_rows"))
        hit_rows = number(hit_row.get("hit_rows"))
        list_duplicate_keys = number(list_dup.get("duplicate_keys"))
        detail_duplicate_keys = number(detail_dup.get("duplicate_keys"))
        return {
            "ok": True,
            "mode": "database",
            "sourceTables": {"list": ".".join(list_ref), "detail": ".".join(detail_ref)},
            "listMapping": list_mapping,
            "detailMapping": detail_mapping,
            "missingList": [],
            "missingDetail": [],
            "stats": {
                "targetMonth": month,
                "rangeStart": start,
                "rangeEnd": end,
                "listRows": list_rows,
                "detailRows": None,
                "asinCount": number(count_row.get("asin_count")),
                "nrAsins": number(count_row.get("nr_asins")),
                "bsrAsins": number(count_row.get("bsr_asins")),
                "hitRows": hit_rows,
                "missedRows": max(0, list_rows - hit_rows),
                "detailHitRate": (hit_rows * 100 / list_rows) if list_rows else 0,
                "duplicateKeyCount": list_duplicate_keys + detail_duplicate_keys,
                "listDuplicateKeys": list_duplicate_keys,
                "detailDuplicateKeys": detail_duplicate_keys,
                "invalidTimeCount": 0,
                "listInvalidTimes": 0,
                "detailInvalidTimes": 0,
                "newInMonth": sum(1 for row in candidates if row["market_new_tag"] == "new_in_month"),
                "nrSignal": sum(1 for row in candidates if row["market_new_tag"] == "nr_signal"),
                "notNew": sum(1 for row in candidates if row["market_new_tag"] == "not_new"),
                "sampleLimit": limit,
            },
            "joinedRows": joined,
            "candidateRows": candidates,
        }
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/bsr_nr_validation_checker.html"}:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_PATH.read_bytes())
            return
        if parsed.path == "/api/bsr-nr-validation":
            params = parse_qs(parsed.query)
            month = params.get("month", [default_month()])[0]
            limit = max(100, min(int(params.get("limit", ["3000"])[0] or 3000), 10000))
            try:
                payload = validation_payload(month, limit)
                status = 200
            except Exception as exc:
                payload = {
                    "ok": False,
                    "error": str(exc),
                    "hint": "Configure DB_HOST, DB_PORT, DB_USER, DB_PASSWORD. Override table names with BSR_NR_LIST_TABLE and BSR_NR_DETAIL_TABLE if needed.",
                }
                status = 500
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(404)

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{self.address_string()} - {fmt % args}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8899)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"BSR/NR validation server: http://{args.host}:{args.port}/bsr_nr_validation_checker.html", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
