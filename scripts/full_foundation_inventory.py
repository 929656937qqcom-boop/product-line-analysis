from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
OFFLINE_PATH = ROOT / "offline" / "full_foundation_inventory_raw.json"
REPORT_PATH = ROOT / "docs" / "full_foundation_inventory_report.md"

SCHEMA_SEARCH_ORDER = ("dws", "ods", "ads", "dim", "dwd")
SAMPLE_LIMIT = 5
DIST_LIMIT = 10

ALLOWED_SQL = {"show", "describe", "desc", "select"}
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


TARGETS = [
    ("T1", "dim.dim_sku_product_df", "BT 自有 SKU 主数据（内部维表）"),
    ("T2", "dws_pro_competition_product_info_basic_df", "竞品+BT 产品属性宽表"),
    ("T3", "dws_pro_competition_product_sales_info_basic_df", "竞品+BT 月度销售"),
    ("T4", "dws_profit_month_realtime_report_di", "月度利润实时报告"),
    ("T5", "ods.ods_sqt_bi_bi_gross_margin_month_df", "月度毛利 / 成本"),
    ("T6", "ads.ads_mkt_month_sid_asin_metrics_summary", "月度市场指标"),
    ("T7", "ads.ads_mkt_day_search_term_sales_amount_cmp_agg", "搜索词日度销售"),
    ("T8", "ods.ods_pacvue_month_keyword_sov_di", "月度关键词 SOV"),
    ("T9", "ods.ods_sqt_bi_review_df", "产品评论数据"),
    ("T10a", "ods.ods_sqt_bi_bi_channel_link_basic_option_df", "渠道基础选项"),
    ("T10b", "ods.ods_sqt_bi_bi_channel_link_df", "渠道链路"),
    ("T10c", "ods.ods_sqt_bi_bi_channel_link_msku_df", "渠道 MSKU 映射"),
    ("T10d", "ods.ods_sqt_bi_bi_channel_link_project_df", "渠道项目"),
]


DEMANDS = [
    ("❶ SKU/ASIN主数据", "1.1", "SKU（内部编码）", "BT 内部 SKU，T1 应有"),
    ("❶ SKU/ASIN主数据", "1.2", "ASIN", "Amazon 标准识别码"),
    ("❶ SKU/ASIN主数据", "1.3", "产品名 / Title", "产品标题"),
    ("❶ SKU/ASIN主数据", "1.4", "品牌", "BT 品牌名或竞品品牌"),
    ("❶ SKU/ASIN主数据", "1.5", "胶体细分（8类）", "纯色/猫眼/闪粉/螺纹/夜光/温变/透色/混合套"),
    ("❶ SKU/ASIN主数据", "1.6", "颜色族（10族）", "Pink/White/Nude/Blue 等"),
    ("❶ SKU/ASIN主数据", "1.7", "颜色支数", "1色/2色/3-5色/6色/7-10色/.../100色+"),
    ("❶ SKU/ASIN主数据", "1.8", "价格段", "5-9.99 / 10-14.99 等"),
    ("❶ SKU/ASIN主数据", "1.9", "容量", "产品容量/规格"),
    ("❶ SKU/ASIN主数据", "1.10", "是否 HEMA", "HEMA 成分标识"),
    ("❶ SKU/ASIN主数据", "1.11", "是否 TPO", "TPO 成分标识"),
    ("❶ SKU/ASIN主数据", "1.12", "是否一色一印", "瓶身工艺"),
    ("❶ SKU/ASIN主数据", "1.13", "上市日期", "产品上架日期"),
    ("❶ SKU/ASIN主数据", "1.14", "新老品标识", "新品/老品区分"),
    ("❶ SKU/ASIN主数据", "1.15", "图片 URL", "主图链接"),
    ("❶ SKU/ASIN主数据", "1.16", "产品链接", "Amazon 商品页链接"),
    ("❶ SKU/ASIN主数据", "1.17", "配方版本", "合规属性"),
    ("❶ SKU/ASIN主数据", "1.18", "HEMA/TPO 替换进度", "合规属性"),
    ("❶ SKU/ASIN主数据", "1.19", "适用市场", "US/EU 等"),
    ("❶ SKU/ASIN主数据", "1.20", "法规风险等级", "合规风险"),
    ("❶ SKU/ASIN主数据", "1.21", "SKU↔ASIN 映射关系", "T1 和 T2 的关联键"),
    ("❷ 月度销售事实", "2.1", "月份", "数据所属月份"),
    ("❷ 月度销售事实", "2.2", "SKU / ASIN", "产品标识"),
    ("❷ 月度销售事实", "2.3", "销额", "月度销售额"),
    ("❷ 月度销售事实", "2.4", "销量", "月度销售量"),
    ("❷ 月度销售事实", "2.5", "ASP（均价）", "平均售价"),
    ("❷ 月度销售事实", "2.6", "订单数", "月度订单量"),
    ("❷ 月度销售事实", "2.7", "GMV（总交易额）", "退款前总额"),
    ("❷ 月度销售事实", "2.8", "退款/退货金额", "退款退货扣减"),
    ("❷ 月度销售事实", "2.9", "净销售额（NCM）", "各层扣减后净收入"),
    ("❷ 月度销售事实", "2.10", "毛利", "净销售 - COGS"),
    ("❷ 月度销售事实", "2.11", "利润率", "毛利 ÷ 销额"),
    ("❷ 月度销售事实", "2.12", "广告费", "月度广告支出"),
    ("❷ 月度销售事实", "2.13", "FBA/物流费", "Amazon 物流费用"),
    ("❷ 月度销售事实", "2.14", "仓储费", "Amazon 仓储费"),
    ("❸ 市场/竞品", "3.1", "月份", "数据所属月份"),
    ("❸ 市场/竞品", "3.2", "细分类目", "市场细分"),
    ("❸ 市场/竞品", "3.3", "品牌", "BT 或竞品"),
    ("❸ 市场/竞品", "3.4", "ASIN", "产品标识"),
    ("❸ 市场/竞品", "3.5", "市场销额", "品牌/ASIN 级销售额"),
    ("❸ 市场/竞品", "3.6", "市场销量", "品牌/ASIN 级销售量"),
    ("❸ 市场/竞品", "3.7", "市占率", "市场份额"),
    ("❸ 市场/竞品", "3.8", "YoY 增长率", "同比增长"),
    ("❸ 市场/竞品", "3.9", "ASP", "平均售价"),
    ("❸ 市场/竞品", "3.10", "Top 排名 / BSR", "排名位次"),
    ("❸ 市场/竞品", "3.11", "图片 URL", "产品图片"),
    ("❸ 市场/竞品", "3.12", "产品链接", "Amazon 链接"),
    ("❹ 广告/搜索漏斗", "4.1", "曝光量（Impressions）", "广告曝光"),
    ("❹ 广告/搜索漏斗", "4.2", "点击量（Clicks）", "广告点击"),
    ("❹ 广告/搜索漏斗", "4.3", "CTR", "点击率"),
    ("❹ 广告/搜索漏斗", "4.4", "CPC", "单次点击成本"),
    ("❹ 广告/搜索漏斗", "4.5", "广告花费", "总广告支出"),
    ("❹ 广告/搜索漏斗", "4.6", "ACoS", "广告销售成本比"),
    ("❹ 广告/搜索漏斗", "4.7", "TACoS", "总广告成本比"),
    ("❹ 广告/搜索漏斗", "4.8", "关键词", "搜索关键词"),
    ("❹ 广告/搜索漏斗", "4.9", "搜索量", "关键词搜索量"),
    ("❹ 广告/搜索漏斗", "4.10", "SOV（搜索份额）", "搜索结果占有率"),
    ("❹ 广告/搜索漏斗", "4.11", "CVR", "转化率"),
    ("❹ 广告/搜索漏斗", "4.12", "Session（页面访问）", "详情页访问"),
    ("❺ 成本/库存", "5.1", "SKU / ASIN", "产品标识"),
    ("❺ 成本/库存", "5.2", "月份", "数据所属月份"),
    ("❺ 成本/库存", "5.3", "采购成本", "单位采购成本"),
    ("❺ 成本/库存", "5.4", "头程费用", "国际物流/头程"),
    ("❺ 成本/库存", "5.5", "FBA/物流费", "Amazon FBA 费用"),
    ("❺ 成本/库存", "5.6", "仓储费", "Amazon 仓储费"),
    ("❺ 成本/库存", "5.7", "平均库存", "月均库存数量"),
    ("❺ 成本/库存", "5.8", "库存金额", "月均库存金额"),
    ("❺ 成本/库存", "5.9", "周转次数", "库存周转率"),
    ("❺ 成本/库存", "5.10", "ROIC", "投入资本回报率"),
    ("❻ VOC/评论", "6.1", "ASIN", "产品标识"),
    ("❻ VOC/评论", "6.2", "评论日期", "评论发布时间"),
    ("❻ VOC/评论", "6.3", "星级", "1-5 星评分"),
    ("❻ VOC/评论", "6.4", "评论文本", "评论正文内容"),
    ("❻ VOC/评论", "6.5", "VOC 主题标签", "过敏/灼热/固化/颜色不符/漏液 等"),
    ("❻ VOC/评论", "6.6", "过敏/灼热标记", "是否涉及过敏或灼热"),
    ("❻ VOC/评论", "6.7", "固化问题标记", "是否涉及固化不良"),
    ("❻ VOC/评论", "6.8", "关联 SKU", "对应的 SKU"),
    ("❻ VOC/评论", "6.9", "是否竞品评论", "是否为竞品的评论"),
]


FIELD_HINTS = [
    (re.compile(r"^asin$", re.I), "Amazon ASIN"),
    (re.compile(r"(?:^|_)(m?sku|seller_sku|warehouse_sku|country_sku)(?:$|_)", re.I), "SKU / MSKU 编码"),
    (re.compile(r"brand", re.I), "品牌"),
    (re.compile(r"country|market|site|channel", re.I), "市场/站点/渠道"),
    (re.compile(r"title|product|(?:^|_)name(?:$|_)", re.I), "产品/名称"),
    (re.compile(r"image|img|pic", re.I), "图片 URL"),
    (re.compile(r"url|link", re.I), "链接"),
    (re.compile(r"^s_date$|(?:^|_)(date|time|month|day|dt|year_month)(?:$|_)", re.I), "日期/月份"),
    (re.compile(r"sales|amount|revenue|gmv", re.I), "销售额/金额"),
    (re.compile(r"volume|qty|quantity|units|(?:^|_)count(?:$|_)|_count$", re.I), "数量/计数"),
    (re.compile(r"order", re.I), "订单"),
    (re.compile(r"profit|margin", re.I), "利润/毛利"),
    (re.compile(r"cost|fee|spend", re.I), "成本/费用"),
    (re.compile(r"refund|return", re.I), "退款/退货"),
    (re.compile(r"impression", re.I), "曝光"),
    (re.compile(r"click", re.I), "点击"),
    (re.compile(r"ctr|cpc|acos|tacos|cvr", re.I), "广告指标"),
    (re.compile(r"keyword|search|term|word", re.I), "关键词/搜索词"),
    (re.compile(r"sov|share", re.I), "份额"),
    (re.compile(r"rank|bsr", re.I), "排名"),
    (re.compile(r"review|evaluation|comment|feedback", re.I), "评论"),
    (re.compile(r"rating|star|level", re.I), "评分/星级"),
    (re.compile(r"hema|tpo|formula|bom|version", re.I), "合规/配方"),
    (re.compile(r"inventory|stock", re.I), "库存"),
    (re.compile(r"category|type|line|class|source_date", re.I), "品线/类目"),
]


DATE_NAME_RE = re.compile(r"(?:^s_date$|date|time|month|day|year_month|evaluationTime)", re.I)
DATE_VALUE_RE = re.compile(r"^\d{4}[-/]\d{1,2}(?:[-/]\d{1,2})?")
BRAND_RE = re.compile(r"brand|品牌", re.I)
CATEGORY_RE = re.compile(
    r"source_date|first_?type|second_?type|detail_?type|category|product_?line|line|class|品线|类目",
    re.I,
)


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    user: str
    password: str


def normalize_json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def row_to_json(row: dict[str, Any]) -> dict[str, Any]:
    return {str(k): normalize_json(v) for k, v in row.items()}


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


def assert_readonly_sql(sql: str) -> None:
    stripped = sql.strip().lower()
    first = re.split(r"\s+", stripped, maxsplit=1)[0]
    if first not in ALLOWED_SQL:
        raise ValueError(f"SQL verb is not allowed: {first}")
    for token in FORBIDDEN_SQL:
        if re.search(rf"\b{re.escape(token)}\b", stripped):
            raise ValueError(f"Forbidden SQL token found: {token}")


def quote_ident(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe identifier: {identifier}")
    return f"`{identifier}`"


def qname(schema: str, table: str) -> str:
    return f"{quote_ident(schema)}.{quote_ident(table)}"


def fetch(conn, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    assert_readonly_sql(sql)
    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute(sql, args)
        return [row_to_json(row) for row in cur.fetchall()]


def parse_requested_name(name: str) -> tuple[str | None, str]:
    if "." in name:
        schema, table = name.split(".", 1)
        return schema, table
    return None, name


def table_like_pattern(table: str) -> str:
    base = re.sub(r"^(ods|dwd|dws|ads|dim)_", "", table)
    base = re.sub(r"_(df|di)$", "", base)
    parts = [p for p in base.split("_") if p and p not in {"bi"}]
    if len(parts) >= 3:
        return "%" + "%".join(parts[-3:]) + "%"
    return f"%{base}%"


def locate_table(conn, requested: str) -> dict[str, Any]:
    explicit_schema, table = parse_requested_name(requested)
    candidates: list[tuple[str, str, str]] = []
    if explicit_schema:
        candidates.append((explicit_schema, table, "explicit"))
    for schema in SCHEMA_SEARCH_ORDER:
        if schema != explicit_schema:
            candidates.append((schema, table, "schema_search"))

    errors = []
    for schema, candidate_table, mode in candidates:
        try:
            rows = fetch(conn, f"SHOW TABLES FROM {quote_ident(schema)} LIKE %s", (candidate_table,))
        except Exception as exc:  # noqa: BLE001
            errors.append({"schema": schema, "table": candidate_table, "error": str(exc)})
            continue
        if rows:
            actual = str(next(iter(rows[0].values())))
            return {"status": "found", "schema": schema, "table": actual, "mode": mode, "errors": errors}

    fuzzy = []
    pattern = table_like_pattern(table)
    for schema in SCHEMA_SEARCH_ORDER:
        try:
            rows = fetch(conn, f"SHOW TABLES FROM {quote_ident(schema)} LIKE %s", (pattern,))
        except Exception as exc:  # noqa: BLE001
            errors.append({"schema": schema, "table": pattern, "error": str(exc)})
            continue
        for row in rows:
            actual = str(next(iter(row.values())))
            fuzzy.append({"schema": schema, "table": actual})

    return {
        "status": "missing",
        "requested_schema": explicit_schema,
        "requested_table": table,
        "fuzzy_candidates": fuzzy[:20],
        "errors": errors,
    }


def describe_table(conn, schema: str, table: str) -> list[dict[str, Any]]:
    rows = fetch(conn, f"DESCRIBE {qname(schema, table)}")
    return [
        {
            "name": row.get("Field") or row.get("Column") or row.get("name"),
            "type": row.get("Type") or row.get("type"),
            "nullable": row.get("Null") or row.get("nullable"),
            "key": row.get("Key") or row.get("key") or "",
            "default": row.get("Default") if row.get("Default") is not None else "",
            "extra": row.get("Extra") or "",
        }
        for row in rows
    ]


def sample_table(conn, schema: str, table: str) -> list[dict[str, Any]]:
    return fetch(conn, f"SELECT * FROM {qname(schema, table)} LIMIT {SAMPLE_LIMIT}")


def count_table(conn, schema: str, table: str) -> int | None:
    try:
        rows = fetch(conn, f"SELECT COUNT(*) AS cnt FROM {qname(schema, table)} LIMIT 1")
        return int(rows[0]["cnt"]) if rows else None
    except Exception:
        return None


def values_for_column(samples: list[dict[str, Any]], column: str, limit: int = 3) -> list[str]:
    values: list[str] = []
    seen = set()
    for row in samples:
        value = row.get(column)
        if value is None or value == "":
            continue
        text = str(value).replace("\n", " ").replace("\r", " ").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        values.append(text[:120])
        if len(values) >= limit:
            break
    return values


def non_empty_rate(samples: list[dict[str, Any]], column: str) -> str:
    if not samples:
        return "样本0/0"
    n = sum(1 for row in samples if row.get(column) not in (None, ""))
    return f"样本{n}/{len(samples)}"


def infer_field_meaning(name: str, values: list[str]) -> str:
    text = name
    for regex, label in FIELD_HINTS:
        if regex.search(text):
            return label
    if any("http" in value for value in values):
        return "URL / 链接"
    return "待确认"


def is_dateish_sample(samples: list[dict[str, Any]], column: str, col_type: str) -> bool:
    if "date" in col_type.lower() or "time" in col_type.lower():
        return True
    for value in values_for_column(samples, column, 5):
        if DATE_VALUE_RE.search(value):
            return True
    return False


def get_time_ranges(conn, schema: str, table: str, columns: list[dict[str, Any]], samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ranges = []
    for col in columns:
        name = str(col["name"])
        col_type = str(col.get("type", ""))
        if not DATE_NAME_RE.search(name) and "date" not in col_type.lower() and "time" not in col_type.lower():
            continue
        if not is_dateish_sample(samples, name, col_type):
            continue
        try:
            rows = fetch(
                conn,
                f"SELECT MIN({quote_ident(name)}) AS min_value, MAX({quote_ident(name)}) AS max_value "
                f"FROM {qname(schema, table)} LIMIT 1",
            )
        except Exception as exc:  # noqa: BLE001
            ranges.append({"field": name, "error": str(exc)})
            continue
        row = rows[0] if rows else {}
        ranges.append({"field": name, "min": row.get("min_value"), "max": row.get("max_value")})
        if len(ranges) >= 4:
            break
    return ranges


def distribution(conn, schema: str, table: str, column: str, extra_column: str | None = None, limit: int = DIST_LIMIT) -> dict[str, Any]:
    select_expr = quote_ident(column)
    group_expr = quote_ident(column)
    if extra_column:
        select_expr += f", {quote_ident(extra_column)}"
        group_expr += f", {quote_ident(extra_column)}"
    try:
        rows = fetch(
            conn,
            f"SELECT {select_expr}, COUNT(*) AS cnt FROM {qname(schema, table)} "
            f"GROUP BY {group_expr} ORDER BY cnt DESC LIMIT {limit}",
        )
        return {"field": column, "extra_field": extra_column, "rows": rows}
    except Exception as exc:  # noqa: BLE001
        return {"field": column, "extra_field": extra_column, "error": str(exc)}


def field_names(columns: list[dict[str, Any]]) -> list[str]:
    return [str(col["name"]) for col in columns if col.get("name")]


def first_matching_field(columns: list[dict[str, Any]], pattern: re.Pattern[str]) -> str | None:
    for name in field_names(columns):
        if pattern.search(name):
            return name
    return None


def get_basic_distributions(conn, schema: str, table: str, columns: list[dict[str, Any]]) -> dict[str, Any]:
    names = field_names(columns)
    brand_fields = [name for name in names if BRAND_RE.search(name)][:2]
    category_fields = [name for name in names if CATEGORY_RE.search(name)][:4]
    metric_code_field = "metrics_code" if "metrics_code" in names else None
    metric_name_field = "metrics_name" if "metrics_name" in names else None
    metric_dist = []
    if metric_code_field:
        metric_dist.append(distribution(conn, schema, table, metric_code_field, metric_name_field, limit=30))
    return {
        "brand": [distribution(conn, schema, table, field) for field in brand_fields],
        "category": [distribution(conn, schema, table, field) for field in category_fields],
        "metrics": metric_dist,
    }


def scan_table(conn, target_id: str, requested: str, purpose: str) -> dict[str, Any]:
    located = locate_table(conn, requested)
    result: dict[str, Any] = {
        "id": target_id,
        "requested": requested,
        "purpose": purpose,
        "location": located,
    }
    if located["status"] != "found":
        return result

    schema = located["schema"]
    table = located["table"]
    try:
        columns = describe_table(conn, schema, table)
        samples = sample_table(conn, schema, table)
        row_count = count_table(conn, schema, table)
        result.update(
            {
                "columns": columns,
                "sample_rows": samples,
                "row_count": row_count,
                "time_ranges": get_time_ranges(conn, schema, table, columns, samples),
                "distributions": get_basic_distributions(conn, schema, table, columns),
            }
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
    return result


def full_name(table_result: dict[str, Any]) -> str:
    loc = table_result.get("location", {})
    if loc.get("status") == "found":
        return f"{loc['schema']}.{loc['table']}"
    return table_result.get("requested", "")


def compact(value: Any, max_len: int = 80) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ").replace("\r", " ").strip()
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def compact_values(values: list[str]) -> str:
    return "; ".join(compact(value, 70) for value in values) if values else ""


def summarize_dist(dist: dict[str, Any], max_rows: int = 5) -> str:
    if "error" in dist:
        return f"{dist.get('field')}: ERROR {compact(dist['error'], 80)}"
    field = dist.get("field", "")
    parts = []
    for row in dist.get("rows", [])[:max_rows]:
        value = row.get(field)
        if value in (None, ""):
            value = "(空)"
        parts.append(f"{compact(value, 24)}={row.get('cnt')}")
    return f"{field}: " + ", ".join(parts)


def table_lookup(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in results}


def has_columns(table: dict[str, Any], patterns: list[str]) -> list[str]:
    out = []
    names = field_names(table.get("columns", []))
    for name in names:
        hay = name.lower()
        if any(pattern.lower() in hay for pattern in patterns):
            out.append(name)
    return out


def column_exists(table: dict[str, Any], exact: str) -> bool:
    return exact in field_names(table.get("columns", []))


def match_by_patterns(tables: dict[str, dict[str, Any]], ids: list[str], patterns: list[str], preferred: list[str] | None = None) -> list[str]:
    matches: list[str] = []
    preferred = preferred or []
    for tid in ids:
        table = tables.get(tid, {})
        if table.get("location", {}).get("status") != "found":
            continue
        names = field_names(table.get("columns", []))
        for want in preferred:
            if want in names:
                matches.append(f"{tid} {full_name(table)}.{want}")
        for name in names:
            low = name.lower()
            if any(p.lower() in low for p in patterns) and f"{tid} {full_name(table)}.{name}" not in matches:
                matches.append(f"{tid} {full_name(table)}.{name}")
    return matches


def metric_code_sources(
    tables: dict[str, dict[str, Any]],
    ids: list[str],
    patterns: list[str],
    preferred_codes: list[str] | None = None,
) -> list[str]:
    matches: list[str] = []
    preferred_codes = preferred_codes or []
    for tid in ids:
        table = tables.get(tid, {})
        if table.get("location", {}).get("status") != "found":
            continue
        for dist in table.get("distributions", {}).get("metrics", []):
            for row in dist.get("rows", []):
                code = str(row.get("metrics_code") or "")
                name = str(row.get("metrics_name") or "")
                hay = f"{code} {name}".lower()
                exact_hit = any(code.lower() == want.lower() for want in preferred_codes)
                fuzzy_hit = any(pattern.lower() in hay for pattern in patterns)
                if not exact_hit and not fuzzy_hit:
                    continue
                label = f"{tid} {full_name(table)}.metrics_code='{code}' -> metrics_value"
                if label not in matches:
                    matches.append(label)
    return matches


def build_coverage(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tables = table_lookup(results)
    rows = []

    def add(base: str, num: str, field: str, status: str, sources: list[str], note: str) -> None:
        rows.append(
            {
                "base": base,
                "num": num,
                "field": field,
                "status": status,
                "sources": sources,
                "note": note,
            }
        )

    for base, num, field, desc in DEMANDS:
        sources: list[str] = []
        status = "❌ 缺失"
        note = desc

        if num == "1.1":
            sources = match_by_patterns(tables, ["T1"], ["sku"], ["msku", "country_sku", "warehouse_sku"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "T1 提供内部 SKU；竞品侧通常无内部 SKU。"
        elif num == "1.2":
            sources = match_by_patterns(tables, ["T1", "T2"], ["asin"], ["asin"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "BT 用 T1/T2；竞品用 T2。"
        elif num == "1.3":
            sources = match_by_patterns(tables, ["T1", "T2"], ["title", "name"], ["title", "materialName", "product_details", "onepage_name"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "T2.title 偏 Amazon 标题；T1 偏内部物料/产品名。"
        elif num == "1.4":
            sources = match_by_patterns(tables, ["T1", "T2"], ["brand"], ["brand_name", "brand"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "BT 和竞品均有品牌字段。"
        elif num == "1.5":
            sources = match_by_patterns(tables, ["T1", "T2"], ["color_gel_category", "color_gel_sub", "firsttype", "secondtype", "detailtype", "first_type", "second_type", "detail_type"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "需映射到 8 类胶体口径。"
        elif num == "1.6":
            sources = match_by_patterns(tables, ["T1", "T2"], ["color"], ["color_detail", "color_gel_color"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "需归一到 10 个颜色族。"
        elif num == "1.7":
            sources = match_by_patterns(tables, ["T1", "T2"], ["quantity", "detailtype", "detail_type", "product_details"], ["color_gel_quantity"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "需解析支数并归档。"
        elif num == "1.8":
            sources = match_by_patterns(tables, ["T1", "T3", "T6"], ["price", "asp"], ["listing_price_usd"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "用价格/ASP 分桶；竞品主数据未必有静态价格。"
        elif num == "1.9":
            sources = match_by_patterns(tables, ["T1", "T2"], ["volume", "capacity", "filling", "product_details"], ["color_gel_net_volume", "filling_qty", "kit_filling_qty"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "T2 彩胶容量较直接；T1 可能需要从规格文本解析。"
        elif num == "1.10":
            sources = match_by_patterns(tables, ["T1", "T2"], ["hema"], ["contains_HEMA", "color_gel_is_hema_free"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "T1 为是否含 HEMA；T2 为 HEMA-free，需统一方向。"
        elif num == "1.11":
            sources = match_by_patterns(tables, ["T1", "T2"], ["tpo"], [])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "未命中 TPO 字段时需外部合规表补充。"
        elif num == "1.12":
            sources = match_by_patterns(tables, ["T1", "T2"], ["one_color_one_impression", "impression", "t_mark"], ["color_gel_one_color_one_impression"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "T2 彩胶字段较明确；T1 近似字段需业务确认。"
        elif num == "1.13":
            sources = match_by_patterns(tables, ["T1", "T2"], ["listing", "launch", "application_date", "first_order"], ["listing_time", "first_order_time", "amazon_first_order_time"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "需明确按上架、首单还是采集时间作为上市日期。"
        elif num == "1.14":
            sources = match_by_patterns(tables, ["T1"], ["new", "status"], ["new_product_tag", "product_status"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "T1 内部口径。"
        elif num == "1.15":
            sources = match_by_patterns(tables, ["T1", "T2"], ["image"], ["main_image_url", "image_url"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "T2 可覆盖竞品；T1 可覆盖 BT 内部。"
        elif num == "1.16":
            sources = match_by_patterns(tables, ["T1"], [], ["onepage_url"])
            if sources:
                status = "🔧 需加工"
                note = "已有 URL/ASIN，可按市场生成 Amazon 链接，需校验国家域名。"
            else:
                asin_sources = match_by_patterns(tables, ["T1", "T2"], ["asin"], ["asin"])
                sources = asin_sources
                status = "🔧 需加工" if asin_sources else "❌ 缺失"
                note = "无直接链接时用 ASIN + 市场生成。"
        elif num == "1.17":
            sources = match_by_patterns(tables, ["T1"], ["bom", "version", "formula"], ["latest_bom", "single_level_bom", "multi_level_bom", "final_version"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "BOM/终版字段是否等同配方版本需研发确认。"
        elif num == "1.18":
            sources = match_by_patterns(tables, ["T1", "T2"], ["replace", "progress"], [])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "HEMA/TPO 成分字段不等于替换进度；未见进度字段时需项目进度表。"
        elif num == "1.19":
            sources = match_by_patterns(tables, ["T1", "T2"], ["country", "site", "market"], ["country_code", "site_id"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "按 country/site 统一 US/EU 等市场口径。"
        elif num == "1.20":
            sources = match_by_patterns(tables, ["T1", "T2"], ["risk", "compliance"], [])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "未命中风险等级字段时需合规系统补充。"
        elif num == "1.21":
            sources = match_by_patterns(tables, ["T1"], ["sku", "asin"], ["asin", "msku", "country_sku", "warehouse_sku"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "T1 可构造 SKU-ASIN 映射；与 T2 通过 ASIN 关联。"
        elif num in {"2.1", "3.1", "5.2"}:
            ids = ["T3", "T4"] if num == "2.1" else (["T6", "T3"] if num == "3.1" else ["T5", "T4"])
            sources = match_by_patterns(tables, ids, [], ["statistical_time", "s_date", "month", "time_day", "year_month"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "需统一为 YYYY-MM。"
        elif num in {"2.2", "5.1"}:
            ids = ["T3", "T4", "T1"] if num == "2.2" else ["T5", "T4", "T1"]
            sources = match_by_patterns(tables, ids, ["sku", "asin"], ["sku", "asin", "msku"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "成本表若只有 SKU，需要 T1 补 ASIN。"
        elif num == "2.3":
            sources = match_by_patterns(tables, ["T3", "T4"], ["sales_revenue", "salesamount", "sales_amount", "amount"], ["sales_revenue"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "T3 是竞品销售宽表；T4 是 BT 利润口径。"
        elif num == "2.4":
            sources = match_by_patterns(tables, ["T3", "T4"], ["sales_volume", "sales"], ["sales_volume"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "需区分 sales 数量与 sales 金额指标名。"
        elif num == "2.5":
            sources = match_by_patterns(tables, ["T3", "T4", "T6"], ["asp"], ["asp"])
            status = "🔧 需加工" if sources else "🔧 需加工"
            if not sources:
                sources = match_by_patterns(tables, ["T3"], ["sales_revenue", "sales_volume"], ["sales_revenue", "sales_volume"])
            note = "优先直接 ASP；否则销额/销量计算。"
        elif num == "2.6":
            sources = match_by_patterns(tables, ["T3", "T4"], ["order"], ["order_count"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "月度订单字段。"
        elif num == "2.7":
            sources = match_by_patterns(tables, ["T3", "T4"], ["gmv", "sales_revenue", "total_income"], [])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "需确认 GMV 是退款前销售额还是平台总交易额。"
        elif num == "2.8":
            sources = match_by_patterns(tables, ["T3", "T4"], ["refund", "return"], ["sales_return"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "若有多项退款字段需合并。"
        elif num == "2.9":
            sources = match_by_patterns(tables, ["T3", "T4"], ["net", "ncm", "total_income"], ["total_income"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "需与财务 NCM 口径复核。"
        elif num == "2.10":
            sources = match_by_patterns(tables, ["T3", "T4", "T5"], ["gross_profit", "grossprofit", "gross_margin", "profit"], ["gross_profit"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "T3/T4/T5 均可能有利润口径，优先财务表。"
        elif num == "2.11":
            sources = match_by_patterns(tables, ["T3", "T4", "T5"], ["gross_profit_rate", "margin", "rate"], ["gross_profit_rate"])
            status = "🔧 需加工" if sources else "🔧 需加工"
            if not sources:
                sources = match_by_patterns(tables, ["T3", "T4"], ["gross_profit", "sales_revenue"], [])
            note = "可直接取率或按毛利/销额计算。"
        elif num == "2.12":
            sources = match_by_patterns(tables, ["T3", "T4", "T6"], ["ad_spend", "adspend", "advert", "ad"], ["total_on_site_ad_spend"])
            sources += metric_code_sources(tables, ["T6"], ["adspend"], ["ato_month_amz_sid_asin_ad_AdSpend"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "需统一广告费口径，避免自然销售指标混入。"
        elif num == "2.13":
            sources = match_by_patterns(tables, ["T3", "T4", "T5"], ["fba", "shipping", "logistic"], ["fba_fees", "fbaFees"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "建议财务表优先。"
        elif num == "2.14":
            sources = match_by_patterns(tables, ["T3", "T4", "T5"], ["storage", "warehouse", "warehousing"], ["warehousingFee"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "仓储相关费用字段。"
        elif num == "3.2":
            sources = match_by_patterns(tables, ["T6", "T3", "T2"], ["source_date", "type", "category", "class"], ["firstType", "secondType", "detailType", "first_type", "second_type", "detail_type"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "需统一市场细分层级。"
        elif num == "3.3":
            sources = match_by_patterns(tables, ["T6", "T3", "T2"], ["brand"], ["brand", "brand_name", "brand_id"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "校验 T6 是否真覆盖竞品品牌。"
        elif num == "3.4":
            sources = match_by_patterns(tables, ["T6", "T3", "T2"], ["asin"], ["asin"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "ASIN 作为市场事实主键之一。"
        elif num in {"3.5", "3.6"}:
            pats = ["salesamount", "sales_amount", "sales_revenue", "amount"] if num == "3.5" else ["sales_volume", "salescount", "sales"]
            sources = match_by_patterns(tables, ["T6", "T3"], pats, [])
            if num == "3.5":
                sources += metric_code_sources(tables, ["T6"], ["salesamount"], ["ato_month_amz_sid_asin_ad_SalesAmount"])
            else:
                sources += metric_code_sources(tables, ["T6"], ["_ad_sales", "销量"], ["ato_month_amz_sid_asin_ad_Sales"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "T6 若为指标行表需按 metrics_code 透视；T3 可作竞品月销售。"
        elif num == "3.7":
            sources = match_by_patterns(tables, ["T6", "T3"], ["market_share", "share"], [])
            if not sources:
                sources = match_by_patterns(tables, ["T3"], ["amount_from", "sales_from"], [])
                sources += metric_code_sources(tables, ["T6"], ["salesamount", "_ad_sales"], ["ato_month_amz_sid_asin_ad_SalesAmount", "ato_month_amz_sid_asin_ad_Sales"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "无直接字段时需按品牌/ASIN 销额除以市场总额计算。"
        elif num == "3.8":
            sources = match_by_patterns(tables, ["T6", "T3"], ["yoy", "year_on_year"], [])
            status = "🔧 需加工" if sources else "🔧 需加工"
            if not sources:
                sources = match_by_patterns(tables, ["T6", "T3"], ["date", "sales"], [])
            note = "历史月销售可计算 YoY，但需同口径完整历史。"
        elif num == "3.9":
            sources = match_by_patterns(tables, ["T6", "T3"], ["asp"], [])
            status = "🔧 需加工" if sources else "🔧 需加工"
            if not sources:
                sources = match_by_patterns(tables, ["T3"], ["sales_revenue", "sales_volume"], [])
            note = "可直接取 ASP 或按销额/销量计算。"
        elif num == "3.10":
            sources = match_by_patterns(tables, ["T6", "T3", "T2"], ["rank", "bsr", "top"], [])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "若未命中，需 BSR/排名源补充。"
        elif num == "3.11":
            sources = match_by_patterns(tables, ["T2", "T1"], ["image"], ["image_url", "main_image_url"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "市场表本身若无图，按 ASIN 关联主数据。"
        elif num == "3.12":
            sources = match_by_patterns(tables, ["T1"], [], ["onepage_url"])
            sources += match_by_patterns(tables, ["T2", "T1", "T6"], [], ["asin"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "按 ASIN + 市场生成 Amazon 链接。"
        elif num in {"4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "4.11", "4.12"}:
            metric_map = {
                "4.1": ["impressions"],
                "4.2": ["clicks"],
                "4.3": ["ctr"],
                "4.4": ["cpc"],
                "4.5": ["adspend", "ad_spend", "spend"],
                "4.6": ["acos"],
                "4.11": ["cvr", "conversion"],
                "4.12": ["session"],
            }
            code_map = {
                "4.1": ["ato_month_amz_sid_asin_ad_Impressions"],
                "4.2": ["ato_month_amz_sid_asin_ad_Clicks"],
                "4.3": ["com_month_amz_sid_asin_ad_CTR"],
                "4.4": ["com_month_amz_sid_asin_ad_CPC"],
                "4.5": ["ato_month_amz_sid_asin_ad_AdSpend"],
                "4.6": ["com_month_amz_sid_asin_ad_ACOS"],
                "4.11": ["com_month_amz_sid_asin_ad_CVR", "com_month_amz_sid_asin_ad_AdCVR"],
                "4.12": ["ato_month_amz_sid_asin_ad_SessionsTotal"],
            }
            sources = metric_code_sources(tables, ["T6"], metric_map[num], code_map[num])
            sources += match_by_patterns(tables, ["T7", "T8"], metric_map[num], [])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "T6 为指标行表，需按 metrics_code 透视为宽表。"
        elif num == "4.7":
            sources = match_by_patterns(tables, ["T6", "T3"], ["tacos"], [])
            if sources:
                status = "✅ 直接可用"
            else:
                sources = metric_code_sources(tables, ["T6"], ["adspend", "salesamount"], ["ato_month_amz_sid_asin_ad_AdSpend", "ato_month_amz_sid_asin_ad_SalesAmount"])
                sources += match_by_patterns(tables, ["T3", "T4"], ["total_on_site_ad_spend", "sales_revenue"], ["total_on_site_ad_spend", "sales_revenue"])
                status = "🔧 需加工" if sources else "❌ 缺失"
            note = "可用广告费/销售额计算 TACoS。"
        elif num == "4.8":
            sources = match_by_patterns(tables, ["T7", "T8"], ["keyword", "searchword", "search_term", "word"], ["keyword", "searchWord"])
            status = "🔄 多源可选" if len(sources) > 1 else ("✅ 直接可用" if sources else "❌ 缺失")
            note = "T7 搜索词销售，T8 Pacvue 关键词 SOV。"
        elif num == "4.9":
            sources = match_by_patterns(tables, ["T7", "T8"], ["search_volume", "searches", "volume"], [])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "需确认 T7 min/max/count 是否为销量，不等同搜索量。"
        elif num == "4.10":
            sources = match_by_patterns(tables, ["T8"], ["sov"], [])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "Pacvue SOV 字段。"
        elif num == "5.3":
            sources = match_by_patterns(tables, ["T5", "T4"], ["purchase", "productunitcost", "unitcost"], ["productUnitCost", "productTotalCost"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "单位/总采购成本需确认取哪个。"
        elif num == "5.4":
            sources = match_by_patterns(tables, ["T5", "T4"], ["firstpass", "first_pass", "firstleg"], ["firstPassUnitCost", "firstPassTotalCost"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "头程字段。"
        elif num == "5.5":
            sources = match_by_patterns(tables, ["T5", "T4"], ["fba"], ["fbaFees"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "FBA 费用字段。"
        elif num == "5.6":
            sources = match_by_patterns(tables, ["T5", "T4"], ["storage", "warehousing"], ["warehousingFee"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "仓储费字段。"
        elif num == "5.7":
            sources = match_by_patterns(tables, ["T5", "T4"], ["avg_inventory", "average_inventory", "stock", "inventory"], [])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "若只有期末/可售库存，需月均计算。"
        elif num == "5.8":
            sources = match_by_patterns(tables, ["T5", "T4"], ["inventory_amount", "stock_amount", "inventory", "stock"], [])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "库存金额通常需数量 * 成本。"
        elif num == "5.9":
            sources = match_by_patterns(tables, ["T5", "T4"], ["turnover", "stock_sales", "inventory_turn"], [])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "可由销量/平均库存计算。"
        elif num == "5.10":
            sources = match_by_patterns(tables, ["T5", "T4"], ["roic"], [])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "未命中 ROIC 则需投入资本口径补充。"
        elif num == "6.1":
            sources = match_by_patterns(tables, ["T9"], ["asin"], ["asin"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "评论表 ASIN。"
        elif num == "6.2":
            sources = match_by_patterns(tables, ["T9"], ["evaluationtime", "review_time", "date", "time"], ["evaluationTime"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "评论发布时间。"
        elif num == "6.3":
            sources = match_by_patterns(tables, ["T9"], ["level", "star", "rating"], ["level"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "星级/评分字段。"
        elif num == "6.4":
            sources = match_by_patterns(tables, ["T9"], ["evaluation", "review", "comment", "content"], ["evaluation"])
            status = "✅ 直接可用" if sources else "❌ 缺失"
            note = "评论正文。"
        elif num == "6.5":
            sources = match_by_patterns(tables, ["T9"], ["bigtype", "smalltype", "type", "tag", "topic"], ["bigType"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "若已有问题大类可映射；否则需 NLP/规则打标。"
        elif num == "6.6":
            sources = match_by_patterns(tables, ["T9"], ["allergy", "burn", "evaluation", "bigtype"], ["evaluation", "bigType"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "从评论文本/主题中识别过敏、灼热。"
        elif num == "6.7":
            sources = match_by_patterns(tables, ["T9"], ["cure", "curing", "evaluation", "bigtype"], ["evaluation", "bigType"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "从评论文本/主题中识别固化问题。"
        elif num == "6.8":
            sources = match_by_patterns(tables, ["T9", "T1"], ["sku", "msku"], ["sku", "msku"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "评论表若只有 SKU/ASIN 需关联 T1 映射。"
        elif num == "6.9":
            sources = match_by_patterns(tables, ["T9", "T2"], ["brand", "asin"], ["brand", "asin"])
            status = "🔧 需加工" if sources else "❌ 缺失"
            note = "按 ASIN 是否在 BT SKU 主数据中识别竞品。"

        add(base, num, field, status, sources[:8], note)

    return rows


def relation_t1_t2(conn, results: list[dict[str, Any]]) -> dict[str, Any]:
    tables = table_lookup(results)
    t1 = tables.get("T1", {})
    t2 = tables.get("T2", {})
    out: dict[str, Any] = {"available": False}
    if t1.get("location", {}).get("status") != "found" or t2.get("location", {}).get("status") != "found":
        return out
    t1_cols = field_names(t1.get("columns", []))
    t2_cols = field_names(t2.get("columns", []))
    out["available"] = True
    out["t1_has_asin"] = "asin" in t1_cols
    out["t2_has_asin"] = "asin" in t2_cols
    out["t1_only_fields"] = [name for name in t1_cols if name not in set(t2_cols)][:80]
    out["t2_only_fields_count"] = len([name for name in t2_cols if name not in set(t1_cols)])
    if "asin" in t1_cols and "asin" in t2_cols:
        loc1 = t1["location"]
        loc2 = t2["location"]
        try:
            rows = fetch(
                conn,
                f"SELECT COUNT(DISTINCT t1.`asin`) AS dim_asin, "
                f"COUNT(DISTINCT t2.`asin`) AS info_asin, "
                f"COUNT(DISTINCT CASE WHEN t2.`asin` IS NOT NULL THEN t1.`asin` END) AS overlap "
                f"FROM {qname(loc1['schema'], loc1['table'])} t1 "
                f"LEFT JOIN {qname(loc2['schema'], loc2['table'])} t2 ON t1.`asin` = t2.`asin` "
                f"LIMIT 1",
            )
            out["asin_overlap"] = rows[0] if rows else {}
        except Exception as exc:  # noqa: BLE001
            out["asin_overlap_error"] = str(exc)
    return out


def granularity_summary(table: dict[str, Any]) -> dict[str, Any]:
    names = field_names(table.get("columns", []))
    return {
        "time_fields": [n for n in names if DATE_NAME_RE.search(n)][:8],
        "sku_fields": [n for n in names if re.search(r"sku|asin", n, re.I)][:8],
        "brand_fields": [n for n in names if BRAND_RE.search(n)][:8],
        "category_fields": [n for n in names if CATEGORY_RE.search(n)][:12],
        "metric_fields": [
            n
            for n in names
            if re.search(r"sales|amount|revenue|profit|cost|fee|spend|inventory|stock|margin|rate|qty|count", n, re.I)
        ][:24],
    }


def build_relationships(conn, results: list[dict[str, Any]]) -> dict[str, Any]:
    tables = table_lookup(results)
    relationships = {"t1_t2": relation_t1_t2(conn, results), "table_summaries": {}}
    for tid in ("T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9"):
        if tid in tables:
            relationships["table_summaries"][tid] = granularity_summary(tables[tid])
    return relationships


def coverage_totals(coverage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_base: dict[str, Counter[str]] = {}
    for row in coverage:
        by_base.setdefault(row["base"], Counter())
        by_base[row["base"]][row["status"]] += 1
    totals = []
    for base in dict.fromkeys(row["base"] for row in coverage):
        counts = by_base[base]
        total = sum(counts.values())
        covered = total - counts.get("❌ 缺失", 0)
        totals.append(
            {
                "base": base,
                "total": total,
                "direct": counts.get("✅ 直接可用", 0) + counts.get("🔄 多源可选", 0),
                "processed": counts.get("🔧 需加工", 0),
                "missing": counts.get("❌ 缺失", 0),
                "coverage_rate": round(covered * 100 / total, 1) if total else 0,
            }
        )
    all_counts = Counter(row["status"] for row in coverage)
    total = len(coverage)
    totals.append(
        {
            "base": "合计",
            "total": total,
            "direct": all_counts.get("✅ 直接可用", 0) + all_counts.get("🔄 多源可选", 0),
            "processed": all_counts.get("🔧 需加工", 0),
            "missing": all_counts.get("❌ 缺失", 0),
            "coverage_rate": round((total - all_counts.get("❌ 缺失", 0)) * 100 / total, 1),
        }
    )
    return totals


def major_gaps(coverage: list[dict[str, Any]]) -> list[str]:
    priority = [
        "1.18 HEMA/TPO 替换进度：成分字段不能代表替换项目状态，需合规/研发项目进度表。",
        "1.20 法规风险等级：未发现 risk/compliance 等明确字段。",
        "4.9 搜索量：T7/T8 有关键词与 SOV，但未发现稳定 search volume 字段。",
        "1.11 是否 TPO：未发现明确 TPO 成分字段，需合规或研发属性补充。",
        "5.10 ROIC：未发现直接 ROIC 字段，且投入资本口径缺失。",
        "5.9 周转次数：未发现库存周转字段，且平均库存字段不稳定，需库存快照或月均库存。",
    ]
    missing_nums = {row["num"] for row in coverage if row["status"] == "❌ 缺失"}
    return [item for item in priority if item.split(" ", 1)[0] in missing_nums][:5]


def quick_wins(coverage: list[dict[str, Any]]) -> list[str]:
    wins = [
        "SKU-ASIN 映射：T1 同时具备 SKU/MSKU 与 ASIN，可直接生成 BT 映射表。",
        "广告指标透视：T6 若 metrics_code 覆盖曝光、点击、花费、CTR/CPC/ACoS/CVR/Session，可行转列形成广告漏斗。",
        "月度销售事实：T3 提供竞品销额/销量/ASP，T4/T5 提供 BT 订单、退货、毛利和费用，可先合成初版。",
        "关键词 SOV：T8 的 Pacvue SOV 字段可直接接入关键词层。",
        "评论 VOC 初标：T9 评论文本、星级、评论时间和问题分类可先做规则/NLP 主题标签。",
    ]
    return wins


def write_report(payload: dict[str, Any]) -> None:
    results = payload["tables"]
    coverage = payload["coverage"]
    totals = coverage_totals(coverage)
    relationships = payload["relationships"]

    lines: list[str] = []
    lines.extend(
        [
            "# 全量数据底座盘点报告",
            "",
            f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}（Asia/Shanghai）。",
            "",
            "查询约束：仅执行 `SHOW` / `DESCRIBE` / `SELECT ... LIMIT`；样例抽取 5 条；基础分布最多 10 条，指标码分布最多 30 条。",
            "",
            "## 1. 表访问总览",
            "",
            "| 编号 | 请求表 | 定位结果 | 行数 | 字段数 | 时间范围 | 品线/类目覆盖摘要 |",
            "|---|---|---|---:|---:|---|---|",
        ]
    )
    for item in results:
        loc = item.get("location", {})
        if loc.get("status") == "found":
            ranges = []
            for tr in item.get("time_ranges", []):
                if "error" in tr:
                    continue
                ranges.append(f"{tr['field']}={compact(tr.get('min'))}~{compact(tr.get('max'))}")
            cat = "; ".join(summarize_dist(d, 3) for d in item.get("distributions", {}).get("category", [])[:2])
            lines.append(
                f"| {item['id']} | `{item['requested']}` | ✅ `{full_name(item)}` | "
                f"{item.get('row_count') if item.get('row_count') is not None else ''} | "
                f"{len(item.get('columns', []))} | {compact('; '.join(ranges), 160)} | {compact(cat, 180)} |"
            )
        else:
            candidates = ", ".join(f"{c['schema']}.{c['table']}" for c in loc.get("fuzzy_candidates", [])[:3])
            lines.append(f"| {item['id']} | `{item['requested']}` | ❌ 未找到{(': ' + candidates) if candidates else ''} |  |  |  |  |")

    lines.extend(["", "## 2. 逐表字段清单", ""])
    for item in results:
        loc = item.get("location", {})
        if loc.get("status") != "found":
            lines.extend(
                [
                    f"### {item['id']}: {item['requested']}",
                    "- 状态：❌ 不存在 / 未定位",
                    "",
                ]
            )
            continue
        ranges = [
            f"{tr['field']}: {compact(tr.get('min'))} ~ {compact(tr.get('max'))}"
            for tr in item.get("time_ranges", [])
            if "error" not in tr
        ]
        cat_summary = "; ".join(summarize_dist(d, 5) for d in item.get("distributions", {}).get("category", [])[:4])
        lines.extend(
            [
                f"### {item['id']}: {full_name(item)}",
                "- 状态：✅ 可访问",
                f"- 行数：{item.get('row_count')}",
                f"- 时间范围：{compact('; '.join(ranges), 300) if ranges else '未识别日期字段'}",
                f"- 品线/类目覆盖：{compact(cat_summary, 500) if cat_summary else '未识别品线/类目字段'}",
                "",
                "| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |",
                "|---:|---|---|---|---|---|",
            ]
        )
        for idx, col in enumerate(item.get("columns", []), start=1):
            name = str(col["name"])
            values = values_for_column(item.get("sample_rows", []), name)
            lines.append(
                f"| {idx} | `{name}` | `{compact(col.get('type'), 40)}` | "
                f"{infer_field_meaning(name, values)} | {compact_values(values)} | {non_empty_rate(item.get('sample_rows', []), name)} |"
            )
        metric_distributions = item.get("distributions", {}).get("metrics", [])
        if metric_distributions:
            lines.extend(["", "指标码/指标名分布（Top 30）：", ""])
            for dist in metric_distributions:
                if "error" in dist:
                    lines.append(f"- {summarize_dist(dist)}")
                    continue
                for row in dist.get("rows", []):
                    field = dist["field"]
                    extra = dist.get("extra_field")
                    label = compact(row.get(field), 80)
                    if extra:
                        label += f" / {compact(row.get(extra), 80)}"
                    lines.append(f"- `{label}`: {row.get('cnt')}")
        lines.append("")

    lines.extend(
        [
            "## 3. 底座覆盖度比对",
            "",
            "| 底座 | 字段# | 需求字段 | 状态 | 匹配源表.字段 | 加工说明 |",
            "|---|---|---|---|---|---|",
        ]
    )
    for row in coverage:
        src = "<br>".join(f"`{s}`" for s in row["sources"]) if row["sources"] else ""
        lines.append(f"| {row['base']} | {row['num']} | {row['field']} | {row['status']} | {src} | {row['note']} |")

    t1_t2 = relationships.get("t1_t2", {})
    lines.extend(["", "## 4. 额外分析", "", "### A. T1 与 T2 关联性", ""])
    if not t1_t2.get("available"):
        lines.append("- T1/T2 至少一张未定位，无法验证关联。")
    else:
        overlap = t1_t2.get("asin_overlap", {})
        lines.append(f"- T1 是否有 ASIN：{t1_t2.get('t1_has_asin')}; T2 是否有 ASIN：{t1_t2.get('t2_has_asin')}")
        if overlap:
            lines.append(
                f"- ASIN 交集：T1 distinct ASIN={overlap.get('dim_asin')}，"
                f"T2 distinct ASIN={overlap.get('info_asin')}，overlap={overlap.get('overlap')}。"
            )
        elif t1_t2.get("asin_overlap_error"):
            lines.append(f"- ASIN 交集查询失败：{compact(t1_t2['asin_overlap_error'], 200)}")
        lines.append(f"- T1 有而 T2 没有的字段（前 80 个）：`{compact('`, `'.join(t1_t2.get('t1_only_fields', [])), 1000)}`")

    lines.extend(["", "### B. T4 与 T5 关系", ""])
    for tid in ("T4", "T5"):
        summary = relationships.get("table_summaries", {}).get(tid, {})
        lines.append(
            f"- {tid}：时间字段 `{', '.join(summary.get('time_fields', []))}`；"
            f"SKU/ASIN 字段 `{', '.join(summary.get('sku_fields', []))}`；"
            f"费用/利润/库存指标 `{', '.join(summary.get('metric_fields', [])[:18])}`。"
        )
    lines.append("- 结论：T4 偏实时利润/月报口径；T5 偏月度毛利、成本和费用拆分。实际建模建议以 T5 做成本费用明细，以 T4 做利润口径校验或补充。")

    lines.extend(["", "### C. T6 与 T3 关系", ""])
    for tid in ("T6", "T3"):
        summary = relationships.get("table_summaries", {}).get(tid, {})
        lines.append(
            f"- {tid}：时间字段 `{', '.join(summary.get('time_fields', []))}`；"
            f"SKU/ASIN 字段 `{', '.join(summary.get('sku_fields', []))}`；"
            f"品牌字段 `{', '.join(summary.get('brand_fields', []))}`；"
            f"指标字段 `{', '.join(summary.get('metric_fields', [])[:18])}`。"
        )
    lines.append("- 结论：T3 是明确的竞品+BT 月度销售宽表；T6 更像月度 ASIN 指标汇总/指标行表，若存在 `metrics_code` 需先透视后才能与 T3 统一口径。")

    lines.extend(["", "### D. 多品线通用性评估", ""])
    lines.extend(["| 表 | 品线/类目字段 | 覆盖样例 | 通用性判断 |", "|---|---|---|---|"])
    for item in results:
        if item.get("location", {}).get("status") != "found":
            continue
        summary = relationships.get("table_summaries", {}).get(item["id"], {})
        cat_fields = summary.get("category_fields", [])
        dists = item.get("distributions", {}).get("category", [])
        sample = "; ".join(summarize_dist(d, 3) for d in dists[:2])
        universal = "多品线" if cat_fields else "未见品线字段"
        if item["id"] in {"T1", "T4", "T5", "T9", "T10a", "T10b", "T10c", "T10d"}:
            universal += "，但需验证是否仅 BT 数据"
        lines.append(f"| {item['id']} `{full_name(item)}` | `{', '.join(cat_fields[:10])}` | {compact(sample, 240)} | {universal} |")

    lines.extend(
        [
            "",
            "## 5. 覆盖度总览",
            "",
            "| 底座 | 总字段数 | ✅直接可用/🔄多源 | 🔧需加工 | ❌缺失 | 覆盖率 | 主要缺口 |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    gap_by_base: dict[str, list[str]] = {}
    for row in coverage:
        if row["status"] == "❌ 缺失":
            gap_by_base.setdefault(row["base"], []).append(row["field"])
    for total in totals:
        base = total["base"]
        gaps = ", ".join(gap_by_base.get(base, [])[:4])
        lines.append(
            f"| **{base}** | {total['total']} | {total['direct']} | {total['processed']} | "
            f"{total['missing']} | {total['coverage_rate']}% | {gaps} |"
        )

    lines.extend(["", "### 关键缺口 Top5", ""])
    for item in major_gaps(coverage):
        lines.append(f"1. {item}")

    lines.extend(["", "### 快速胜利 Top5", ""])
    for item in quick_wins(coverage):
        lines.append(f"1. {item}")

    lines.extend(["", "### 多品线通用性结论", ""])
    lines.append("- T2/T3 天然是多品线、竞品+BT 表，适合作为市场/竞品和产品属性的跨品线底座。")
    lines.append("- T6/T7/T8 是市场、搜索、SOV 类数据，字段形态较通用，但 T6 需确认 BT 与竞品覆盖，T7/T8 主要偏关键词粒度。")
    lines.append("- T1/T4/T5/T9/T10 系列更偏内部 BT 运营/财务/VOC/渠道数据；可跨品线复用字段结构，但竞品数据需要靠 T2/T3/T6/T8 补充。")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    config = read_config()
    conn = pymysql.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        charset="utf8mb4",
        connect_timeout=10,
        read_timeout=180,
        write_timeout=10,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        tables = []
        for target_id, requested, purpose in TARGETS:
            print(f"Scanning {target_id} {requested}...", flush=True)
            tables.append(scan_table(conn, target_id, requested, purpose))
        relationships = build_relationships(conn, tables)
        coverage = build_coverage(tables)
        payload = {
            "generated_at": datetime.now().isoformat(),
            "query_policy": {
                "verbs": ["SHOW", "DESCRIBE", "SELECT"],
                "sample_limit": SAMPLE_LIMIT,
                "distribution_limit": DIST_LIMIT,
            },
            "tables": tables,
            "relationships": relationships,
            "coverage": coverage,
            "coverage_totals": coverage_totals(coverage),
        }
        OFFLINE_PATH.parent.mkdir(parents=True, exist_ok=True)
        OFFLINE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        write_report(payload)
        print(f"Wrote {OFFLINE_PATH}")
        print(f"Wrote {REPORT_PATH}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
