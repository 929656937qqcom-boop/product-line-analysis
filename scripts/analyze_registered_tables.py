from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "offline" / "source_admin_state.json"
SCAN_DIR = ROOT / "offline" / "table_scans"
ASSESSMENT_PATH = ROOT / "docs" / "table_scan_assessment.md"


COMMON_SCHEMAS = ("dwd", "ods", "dim", "ads")


FIELD_SYNONYMS = {
    "brand": ["brand", "品牌", "sid_name", "seller", "店铺"],
    "sku": ["sku", "msku", "warehouse_sku", "仓库sku"],
    "asin": ["asin"],
    "product_name": ["product_name", "item_name", "title", "产品名", "商品名"],
    "image_url": ["image", "img", "pic", "图片"],
    "link": ["link", "url", "链接"],
    "launch_date": ["launch", "first_order", "amazon_first_order_time", "首单", "上架"],
    "capacity": ["capacity", "容量", "规格"],
    "销额": ["sales_amount", "amount", "gmv", "销额", "销售额"],
    "销量": ["units", "qty", "quantity", "销量", "件数"],
    "订单数": ["order", "订单"],
    "asp": ["asp", "price", "售价", "均价"],
    "搜索量": ["search_volume", "searches", "搜索量"],
    "品牌词": ["brand", "品牌", "searchword", "keyword"],
    "品类词": ["category", "sov_category", "keyword", "searchword", "品类"],
    "机会词": ["keyword", "searchword", "关键词", "搜索词"],
    "bt": ["brand", "beetles", "bt"],
    "关键词": ["keyword", "search_term", "搜索词", "关键词"],
    "sov": ["sov", "share_of_voice"],
    "cvr": ["cvr", "conversion", "转化"],
    "广告费": ["ad_spend", "cost", "广告费", "花费"],
    "点击": ["click", "点击"],
    "曝光": ["impression", "曝光"],
    "退货": ["return", "refund", "退货", "退款"],
    "评论": ["review", "comment", "评论"],
    "星级": ["rating", "star", "星级"],
    "利润": ["profit", "margin", "利润", "毛利", "operatingprofit", "grossprofit"],
    "毛利": ["grossprofit", "gross_profit", "grossmargin", "gross_margin", "毛利"],
    "利润率": ["grossprofit", "gross_profit", "grossmargin", "gross_margin", "margin", "毛利率", "利润率"],
    "运营渠道利润率": ["operatingprofit", "grossprofit", "grossmargin", "运营利润", "毛利"],
    "净贡献": ["operatingprofit", "totalrevenue", "grossprofit", "net_amount", "净销售", "净贡献"],
    "扣除链项目": ["sellingfees", "fbafees", "couponfee", "promotion", "storage", "fee", "cost", "费用"],
    "采购": ["purchase", "productunitcost", "producttotalcost", "采购", "单位成本"],
    "头程": ["firstpass", "firstleg", "first_pass", "头程"],
    "物流": ["fba", "fbafees", "shipping", "transport", "物流"],
    "平均库存": ["avg_inventory", "average_inventory", "available_inventory", "afn_total_inbound", "平均库存"],
    "库存金额": ["inventory_amount", "stock_amount", "库存金额"],
    "周转": ["turnover", "stock_sales_ratio", "库销比", "周转"],
    "库存": ["inventory", "stock", "库存", "fba"],
    "roic": ["roic"],
}


MODULE_KEYWORDS = {
    "D002": ["asin", "sku", "msku", "warehouse_sku", "product", "品线", "负责人", "首单", "brand", "site"],
    "D003": ["firsttype", "secondtype", "detailtype", "category", "tag", "品线", "分类", "listing_tags"],
    "D004": ["brand", "品牌", "sid_name", "site", "shop"],
    "D005": ["salesamount", "sales_amount", "amount", "salescount", "volume", "order", "asp", "销售", "销量", "订单"],
    "D006": ["operatingprofit", "grossprofit", "gross_margin", "profit", "margin", "fee", "cost", "毛利", "利润", "费用"],
    "D007": ["inventory", "stock", "fba", "available_inventory", "productunitcost", "firstpass", "purchase", "库存", "成本", "头程"],
    "D008": ["impressions", "clicks", "spend", "acos", "cvr", "sessions", "page_views", "广告", "曝光", "点击"],
    "D009": ["keyword", "searchword", "sov", "search_term", "关键词", "搜索"],
    "D010": ["repurchase", "repeat", "cohort", "复购"],
    "D011": ["asin", "brand", "rank", "market_share", "sales_amount", "keyword_sales_amount", "竞品", "市占"],
    "D012": ["brand", "share", "sales_amount", "rank", "品牌", "市占"],
    "D013": ["return", "refund", "returnrate", "退货", "退款"],
    "D014": ["review", "rating", "star", "comment", "评论", "星级", "voc"],
    "D015": ["hema", "tpo", "formula", "compliance", "合规", "配方"],
    "D016": ["bottle", "glass", "pack", "capacity", "材质", "瓶", "包装", "容量"],
    "D017": ["action", "deadline", "owner", "status"],
    "D018": ["issue", "next", "roi", "summary", "结论"],
}


def table_signature(table_result: dict) -> str:
    return " ".join(
        f"{col.get('name', '')} {col.get('comment', '')}".lower()
        for col in table_result.get("columns", [])
    )


def infer_modules_for_tables(results: list[dict]) -> dict[str, list[dict]]:
    suggestions: dict[str, list[dict]] = {}
    for result in results:
        for table in result.get("tables", []):
            signature = table_signature(table)
            full_name = f"{table['schema']}.{table['table']}"
            for module_id, keywords in MODULE_KEYWORDS.items():
                hits = [kw for kw in keywords if kw.lower() in signature]
                if not hits:
                    continue
                score = round(len(hits) / len(keywords), 2)
                if score >= 0.18 or len(hits) >= 3:
                    suggestions.setdefault(module_id, []).append(
                        {
                            "table": full_name,
                            "score": score,
                            "hits": hits[:8],
                            "sourceModule": result.get("id"),
                        }
                    )
    for module_id, items in suggestions.items():
        deduped: dict[str, dict] = {}
        for item in sorted(items, key=lambda x: x["score"], reverse=True):
            deduped.setdefault(item["table"], item)
        suggestions[module_id] = list(deduped.values())[:5]
    return suggestions


def assess_table_against_module(table_result: dict, module_record: dict) -> dict:
    required = split_required_fields(module_record.get("requiredFields", ""))
    signature = table_signature(table_result)
    matched_required = [token for token in required if token_satisfied(token, signature)]
    required_coverage = (len(matched_required) / len(required)) if required else 0
    keywords = MODULE_KEYWORDS.get(module_record.get("id"), [])
    keyword_hits = [kw for kw in keywords if kw.lower() in signature]
    keyword_score = (len(keyword_hits) / len(keywords)) if keywords else 0
    blended = round(max(required_coverage, keyword_score), 2)
    return {
        "coverage": round(required_coverage, 2),
        "keywordScore": round(keyword_score, 2),
        "score": blended,
        "matchedRequired": matched_required,
        "keywordHits": keyword_hits[:8],
    }


def find_misplacements(state: dict, results: list[dict]) -> list[dict]:
    records = {record.get("id"): record for record in state.get("records", []) if record.get("id") != "D001"}
    findings: list[dict] = []
    for result in results:
        current_id = result.get("id")
        current_record = records.get(current_id)
        if not current_record:
            continue
        for table in result.get("tables", []):
            current_assessment = assess_table_against_module(table, current_record)
            alternatives = []
            for target_id, target_record in records.items():
                if target_id == current_id or target_id in {"D017", "D018"}:
                    continue
                target_assessment = assess_table_against_module(table, target_record)
                if target_assessment["score"] >= 0.45:
                    alternatives.append(
                        {
                            "targetId": target_id,
                            "targetName": target_record.get("name"),
                            **target_assessment,
                        }
                    )
            alternatives.sort(key=lambda item: item["score"], reverse=True)
            if not alternatives:
                continue
            best = alternatives[0]
            relation = "一表多用"
            if current_assessment["score"] < 0.25 and best["score"] >= 0.45:
                relation = "疑似放错"
            elif best["score"] - current_assessment["score"] >= 0.35:
                relation = "更适合其他模块"
            findings.append(
                {
                    "sourceId": current_id,
                    "sourceName": current_record.get("name"),
                    "table": f"{table['schema']}.{table['table']}",
                    "currentScore": current_assessment["score"],
                    "bestTargetId": best["targetId"],
                    "bestTargetName": best["targetName"],
                    "bestScore": best["score"],
                    "relation": relation,
                    "bestHits": best.get("keywordHits", []) or best.get("matchedRequired", []),
                }
            )
    return findings


PLACEHOLDER_MARKERS = (
    "暂无",
    "先忽略",
    "忽略",
    "先不做",
    "不用",
    "不需要",
    "二期",
    "待定",
    "none",
    "null",
    "n/a",
    "na",
    "ignore",
    "skip",
)


def is_placeholder_text(text: str) -> bool:
    value = (text or "").strip()
    if not value:
        return True
    table_like = re.findall(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?", value)
    lower = value.lower()
    compact = re.sub(r"[\s,;，；。/\\|_-]+", "", lower)
    if compact in {"", "无", "暂无", "none", "null", "na"}:
        return True
    return any(marker in lower for marker in PLACEHOLDER_MARKERS) and not table_like


def source_text_for_record(record: dict) -> str:
    for key in ("tableOrReport", "confirmedSource", "candidateSource"):
        value = (record.get(key) or "").strip()
        if value and not is_placeholder_text(value):
            return value
    return ""


def split_table_parts(text: str) -> list[str]:
    if is_placeholder_text(text):
        return []
    return [p.strip().strip("`") for p in re.split(r"[\n,;，；]+", text or "") if p.strip()]


def table_key(value: str) -> str:
    token = (value or "").strip().strip("`").lower()
    if not token:
        return ""
    return token.rsplit(".", 1)[-1]


def same_table(left: str, right: str) -> bool:
    return bool(table_key(left)) and table_key(left) == table_key(right)


def append_table(existing: str, table: str) -> str:
    parts = split_table_parts(existing)
    clean_table = (table or "").strip().strip("`")
    if not clean_table:
        return "\n".join(parts)
    for index, part in enumerate(parts):
        if same_table(part, clean_table):
            if "." in clean_table and "." not in part:
                parts[index] = clean_table
            return "\n".join(parts)
    parts.append(clean_table)
    return "\n".join(parts)


def apply_auto_suggestions(state: dict, suggestions: dict[str, list[dict]], misplacements: list[dict] | None = None) -> list[dict]:
    changes: list[dict] = []
    records = {record.get("id"): record for record in state.get("records", [])}
    initially_empty = {
        record_id
        for record_id, record in records.items()
        if record_id not in {"D001", "D017", "D018"} and not source_text_for_record(record)
    }
    for module_id, items in suggestions.items():
        if module_id in {"D001", "D017", "D018"}:
            continue
        record = records.get(module_id)
        if not record:
            continue
        existing = source_text_for_record(record)
        if existing:
            continue
        best = items[0]
        record["tableOrReport"] = best["table"]
        record["confirmedSource"] = best["table"]
        record["sourceType"] = "Doris"
        record["status"] = "需补充"
        record["updatedAt"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        note = f"自动推断：{best['table']} 可能可用；命中字段/注释：{', '.join(best['hits'])}。需人工复核。"
        record["notes"] = f"{record.get('notes', '')}\n{note}".strip()
        changes.append(
            {
                "time": record["updatedAt"],
                "id": module_id,
                "action": "自动推断表名",
                "summary": note,
                "actor": "Codex",
            }
        )
    for finding in misplacements or []:
        if finding["relation"] not in {"一表多用", "更适合其他模块", "疑似放错"}:
            continue
        target_id = finding["bestTargetId"]
        if target_id in {"D001", "D017", "D018"}:
            continue
        target = records.get(target_id)
        if not target:
            continue
        # 只同步到本轮开始时还没填的板块。已登记板块只在扫描报告里提示复用/错放，避免候选表滚雪球。
        if target_id not in initially_empty:
            continue
        existing = source_text_for_record(target)
        new_tables = append_table(existing, finding["table"])
        if new_tables == existing:
            continue
        target["tableOrReport"] = new_tables
        target["confirmedSource"] = new_tables
        target["sourceType"] = "Doris"
        target["status"] = "需补充" if target.get("status") != "已登记" else target["status"]
        target["updatedAt"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        note = (
            f"自动复用：{finding['table']} 从 {finding['sourceId']} 同步；"
            f"关系={finding['relation']}，目标匹配 {finding['bestScore']:.0%}。需人工复核。"
        )
        target["notes"] = f"{target.get('notes', '')}\n{note}".strip()
        changes.append(
            {
                "time": target["updatedAt"],
                "id": target_id,
                "action": "自动复用/迁移候选表",
                "summary": note,
                "actor": "Codex",
            }
        )
    if changes:
        state.setdefault("changeLog", []).extend(changes)
        state.setdefault("metadata", {})["updatedAt"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return changes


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
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def read_config() -> DbConfig:
    load_dotenv(ROOT / ".env.local")
    load_dotenv(ROOT / ".env")

    missing = [key for key in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD") if not os.environ.get(key)]
    if missing:
        raise RuntimeError(f"Missing Doris env vars: {', '.join(missing)}")

    configured = [s.strip() for s in os.environ.get("DB_SCHEMAS", "").split(",") if s.strip()]
    schemas: list[str] = []
    for schema in [*configured, *COMMON_SCHEMAS]:
        if schema and schema not in schemas:
            schemas.append(schema)

    sample_limit = int(os.environ.get("DB_SAMPLE_LIMIT", "10"))
    sample_limit = max(1, min(sample_limit, 10))

    return DbConfig(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        schemas=tuple(schemas),
        sample_limit=sample_limit,
    )


def quote_ident(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe identifier: {identifier}")
    return f"`{identifier}`"


def query(conn, sql: str, args: tuple[Any, ...] | None = None) -> list[dict]:
    verb = sql.strip().split(None, 1)[0].lower()
    if verb not in {"show", "describe", "desc", "select"}:
        raise ValueError(f"SQL verb not allowed: {verb}")
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute(sql, args or ())
        return list(cursor.fetchall())


def extract_table_tokens(text: str) -> list[str]:
    if not text or is_placeholder_text(text):
        return []
    tokens: list[str] = []
    select_match = re.search(r"\bselect\b", text, re.I)
    if select_match:
        prefix = text[: select_match.start()]
        from_matches = re.findall(r"\bfrom\s+([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)", text, flags=re.I)
        join_matches = re.findall(r"\bjoin\s+([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)", text, flags=re.I)
        prefix_tokens = [
            part.strip().strip("`")
            for part in re.split(r"[\n,;，\s]+", prefix)
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?", part.strip().strip("`"))
        ]
        tokens = [*prefix_tokens, *from_matches, *join_matches]
        deduped: list[str] = []
        for token in tokens:
            if not any(same_table(item, token) for item in deduped):
                deduped.append(token)
        return deduped
    for part in re.split(r"[\n,;，\s]+", text):
        token = part.strip().strip("`")
        if not token:
            continue
        if token.lower() in {"select", "from", "where", "and", "group", "by", "limit"}:
            continue
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?", token):
            tokens.append(token)
    deduped: list[str] = []
    for token in tokens:
        existing_index = next((idx for idx, item in enumerate(deduped) if same_table(item, token)), None)
        if existing_index is None:
            deduped.append(token)
        elif "." in token and "." not in deduped[existing_index]:
            deduped[existing_index] = token
    return deduped


def table_exists(conn, schema: str, table: str) -> bool:
    try:
        rows = query(conn, f"SHOW TABLES FROM {quote_ident(schema)} LIKE %s", (table,))
        return bool(rows)
    except Exception:
        return False


def resolve_table(conn, token: str, schemas: tuple[str, ...]) -> tuple[str, str] | None:
    token = token.strip().strip("`")
    if "." in token:
        schema, table = token.split(".", 1)
        if table_exists(conn, schema, table):
            return schema, table
        return None
    for schema in schemas:
        if table_exists(conn, schema, token):
            return schema, token
    return None


def describe_columns(conn, schema: str, table: str) -> list[dict]:
    rows = query(conn, f"DESCRIBE {quote_ident(schema)}.{quote_ident(table)}")
    normalized: list[dict] = []
    for row in rows:
        normalized.append(
            {
                "name": row.get("Field") or row.get("Column") or row.get("column_name") or "",
                "type": row.get("Type") or row.get("type") or "",
                "nullable": row.get("Null") or row.get("nullable") or "",
                "key": row.get("Key") or row.get("key") or "",
                "default": row.get("Default") or row.get("default") or "",
                "extra": row.get("Extra") or row.get("extra") or "",
                "comment": "",
            }
        )

    try:
        full_rows = query(conn, f"SHOW FULL COLUMNS FROM {quote_ident(schema)}.{quote_ident(table)}")
        comments = {
            (row.get("Field") or row.get("Column") or ""): row.get("Comment") or row.get("comment") or ""
            for row in full_rows
        }
        for col in normalized:
            col["comment"] = comments.get(col["name"], "")
    except Exception:
        pass
    return normalized


def sample_rows(conn, schema: str, table: str, limit: int) -> list[dict]:
    return query(conn, f"SELECT * FROM {quote_ident(schema)}.{quote_ident(table)} LIMIT {limit}")


TABLE_NAME_KEYWORDS = {
    "mkt": "市场",
    "amazon": "Amazon",
    "lingxing": "领星",
    "pacvue": "Pacvue",
    "sqt": "SQT",
    "sku": "SKU",
    "msku": "MSKU",
    "asin": "ASIN",
    "product": "商品",
    "competition": "竞品",
    "sales": "销售",
    "sale": "销售",
    "order": "订单",
    "ads": "广告",
    "ad": "广告",
    "keyword": "关键词",
    "search": "搜索",
    "term": "词",
    "sov": "SOV",
    "gross": "毛利",
    "margin": "利润率",
    "profit": "利润",
    "inventory": "库存",
    "stock": "库存",
    "cost": "成本",
    "return": "退货",
    "refund": "退款",
    "review": "评论",
    "comment": "评论",
    "repurchase": "复购",
    "campaign": "广告活动",
    "performance": "表现",
    "summary": "汇总",
    "month": "月度",
    "day": "日度",
    "week": "周度",
    "fact": "事实",
    "info": "信息",
    "basic": "基础",
    "df": "",
    "di": "",
}


SCHEMA_LABELS = {
    "dim": "维表",
    "dwd": "明细事实",
    "ods": "源表",
    "ads": "应用汇总",
    "dws": "汇总宽表",
}


def table_comment(conn, schema: str, table: str) -> str:
    try:
        rows = query(conn, f"SHOW TABLE STATUS FROM {quote_ident(schema)} LIKE '{table}'")
    except Exception:
        return ""
    for row in rows:
        name = row.get("Name") or row.get("name") or ""
        if name == table:
            return row.get("Comment") or row.get("comment") or ""
    return ""


def infer_source_table_name_cn(schema: str, table: str, columns: list[dict], comment: str = "") -> str:
    if comment and comment.strip():
        return comment.strip()
    tokens = [
        token
        for token in re.split(r"[_\s]+", table.lower())
        if token and token not in {"df", "di", "da", "dt", "new", "old", "v1", "v2"}
    ]
    words: list[str] = []
    for token in tokens:
        words.append(TABLE_NAME_KEYWORDS.get(token, token.upper() if token in {"sku", "msku", "asin", "sov"} else token))
    name = "".join(word for word in words if word)
    if not name:
        name = table
    if schema in SCHEMA_LABELS and not name.startswith(SCHEMA_LABELS.get(schema, "")):
        prefix = SCHEMA_LABELS.get(schema, "")
        if prefix:
            name = f"{prefix}·{name}"
    return name


def asin_fields(columns: list[dict]) -> list[str]:
    fields = []
    for col in columns:
        name = str(col.get("name", ""))
        lower = name.lower()
        if lower == "asin" or lower.endswith("_asin") or lower.startswith("asin_") or "asin" in lower:
            fields.append(name)
    return fields


def split_required_fields(text: str) -> list[str]:
    cleaned = re.sub(r"[`'\"()（）]", "", text or "")
    parts = re.split(r"[、,，/；;+\s]+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) >= 2]


def token_satisfied(token: str, corpus: str) -> bool:
    lower = token.lower()
    candidates = [lower]
    for key, values in FIELD_SYNONYMS.items():
        if lower == key.lower() or lower in [v.lower() for v in values] or token in values:
            candidates.extend(v.lower() for v in values)
    return any(candidate and candidate in corpus for candidate in candidates)


def assess_record(record: dict, table_results: list[dict]) -> dict:
    required = split_required_fields(record.get("requiredFields", ""))
    table_assessments = []
    union_matched: set[str] = set()
    for result in table_results:
        corpus = " ".join(
            f"{col.get('name', '')} {col.get('type', '')} {col.get('comment', '')}".lower()
            for col in result.get("columns", [])
        )
        matched_for_table = [token for token in required if token_satisfied(token, corpus)]
        union_matched.update(matched_for_table)
        coverage_for_table = (len(matched_for_table) / len(required)) if required else 0
        sample_ok = bool(result.get("sampleRows"))
        if coverage_for_table >= 0.6 and sample_ok:
            role = "建议主表"
        elif coverage_for_table >= 0.25:
            role = "辅助表"
        elif coverage_for_table > 0:
            role = "待验证"
        else:
            role = "疑似冗余"
        table_assessments.append(
            {
                "table": f"{result.get('schema')}.{result.get('table')}",
                "sourceTableNameCn": result.get("sourceTableNameCn", ""),
                "joinKey": result.get("joinKey", "asin"),
                "joinKeyAvailable": result.get("joinKeyAvailable", False),
                "joinFields": result.get("joinFields", []),
                "coverage": round(coverage_for_table, 2),
                "matchedFields": matched_for_table,
                "role": role,
                "sampleRowCount": result.get("sampleRowCount", 0),
            }
        )

    matched = sorted(union_matched, key=lambda x: required.index(x) if x in required else 999)
    missing = [token for token in required if token not in matched]
    coverage = (len(matched) / len(required)) if required else 0
    has_sample = any(result.get("sampleRows") for result in table_results)

    if not table_results:
        judgment = "未找到表"
    elif coverage >= 0.7 and has_sample:
        judgment = "基本满足"
    elif coverage >= 0.4:
        judgment = "部分满足"
    else:
        judgment = "不足"

    return {
        "requiredFields": required,
        "matchedFields": matched,
        "missingFields": missing,
        "coverage": round(coverage, 2),
        "judgment": judgment,
        "tableAssessments": sorted(table_assessments, key=lambda x: x["coverage"], reverse=True),
    }


def scan_record(conn, config: DbConfig, record: dict) -> dict:
    source_text = source_text_for_record(record)
    tokens = extract_table_tokens(source_text)
    table_results = []
    unresolved = []
    for token in tokens:
        resolved = resolve_table(conn, token, config.schemas)
        if not resolved:
            unresolved.append(token)
            continue
        schema, table = resolved
        columns = describe_columns(conn, schema, table)
        comment = table_comment(conn, schema, table)
        join_fields = asin_fields(columns)
        samples = sample_rows(conn, schema, table, config.sample_limit)
        table_results.append(
            {
                "input": token,
                "schema": schema,
                "table": table,
                "tableComment": comment,
                "sourceTableNameCn": infer_source_table_name_cn(schema, table, columns, comment),
                "joinKey": "asin",
                "joinKeyAvailable": bool(join_fields),
                "joinFields": join_fields,
                "columns": columns,
                "sampleRows": samples,
                "sampleRowCount": len(samples),
            }
        )
    assessment = assess_record(record, table_results)
    output = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "id": record.get("id"),
        "name": record.get("name"),
        "reportPages": record.get("reportPages"),
        "grain": record.get("grain"),
        "sourceText": source_text,
        "tokens": tokens,
        "unresolvedTables": unresolved,
        "tables": table_results,
        "assessment": assessment,
    }
    scan_path = SCAN_DIR / f"{record.get('id')}.json"
    scan_path.write_text(json.dumps(output, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return output


def analyze() -> dict:
    config = read_config()
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    registered = [
        r
        for r in state.get("records", [])
        if r.get("id") != "D001" and source_text_for_record(r)
    ]

    SCAN_DIR.mkdir(parents=True, exist_ok=True)
    registered_ids = {record.get("id") for record in registered}
    for scan_file in SCAN_DIR.glob("D*.json"):
        if scan_file.stem not in registered_ids:
            scan_file.unlink()
    results = []
    changes: list[dict] = []
    suggestions: dict[str, list[dict]] = {}
    misplacements: list[dict] = []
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
        for record in registered:
            results.append(scan_record(conn, config, record))

        suggestions = infer_modules_for_tables(results)
        misplacements = find_misplacements(state, results)
        changes = apply_auto_suggestions(state, suggestions, misplacements)
        if changes:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            scanned_ids = {result.get("id") for result in results}
            for record in state.get("records", []):
                if record.get("id") in {"D001", *scanned_ids} or not source_text_for_record(record):
                    continue
                results.append(scan_record(conn, config, record))
            suggestions = infer_modules_for_tables(results)
            misplacements = find_misplacements(state, results)
    finally:
        conn.close()

    write_markdown(results, suggestions, changes, misplacements)
    return {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "results": results,
        "suggestions": suggestions,
        "misplacements": misplacements,
        "changes": changes,
    }


def write_markdown(
    results: list[dict],
    suggestions: dict[str, list[dict]] | None = None,
    changes: list[dict] | None = None,
    misplacements: list[dict] | None = None,
) -> None:
    lines = [
        "# 表结构扫描与板块满足度快评",
        "",
        f"生成时间：`{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`",
        "",
        "说明：这是快速判断，只检查字段覆盖、注释/字段名线索和少量样例是否存在；最终业务口径后续逐步对齐。",
        "",
        "| ID | 板块 | 源表中文名 / Doris 表 | 关联键 | 字段覆盖 | 快速判断 | 缺口提示 |",
        "|---|---|---|---|---:|---|---|",
    ]
    for result in results:
        assessment = result.get("assessment", {})
        table_roles = assessment.get("tableAssessments", [])
        if table_roles:
            tables = "<br>".join(
                f"{t.get('sourceTableNameCn') or t['table']}<br>{t['table']}（{t['role']} {t['coverage']:.0%}）"
                for t in table_roles
            )
        else:
            tables = (
                "<br>".join(
                    f"{t.get('sourceTableNameCn') or (str(t['schema']) + '.' + str(t['table']))}<br>{t['schema']}.{t['table']}"
                    for t in result.get("tables", [])
                )
                or "未解析"
            )
        join_key = "<br>".join(
            f"asin：{'可用 ' + '、'.join(t.get('joinFields', [])) if t.get('joinKeyAvailable') else '缺少'}"
            for t in result.get("tables", [])
        ) or "asin：待确认"
        missing = "、".join(assessment.get("missingFields", [])[:8])
        if len(assessment.get("missingFields", [])) > 8:
            missing += " ..."
        unresolved = result.get("unresolvedTables", [])
        if unresolved:
            missing = (missing + "<br>" if missing else "") + "未找到表：" + "、".join(unresolved)
        lines.append(
            "| "
            + " | ".join(
                [
                    str(result.get("id", "")),
                    str(result.get("name", "")),
                    tables.replace("|", "\\|"),
                    join_key.replace("|", "\\|"),
                    f"{assessment.get('coverage', 0):.0%}",
                    str(assessment.get("judgment", "")),
                    missing.replace("|", "\\|"),
                ]
            )
            + " |"
        )

    if suggestions:
        lines.extend(["", "## 自动推断的可复用表", ""])
        lines.append("| 目标 ID | 建议表 | 分数 | 命中线索 | 来源模块 |")
        lines.append("|---|---|---:|---|---|")
        for module_id, items in sorted(suggestions.items()):
            for item in items:
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            module_id,
                            item["table"].replace("|", "\\|"),
                            f"{item['score']:.0%}",
                            "、".join(item["hits"]).replace("|", "\\|"),
                            str(item.get("sourceModule", "")),
                        ]
                    )
                    + " |"
                )

    if misplacements:
        lines.extend(["", "## 错放与一表多用判断", ""])
        lines.append("| 当前 ID | 表 | 当前匹配 | 更适合/可复用到 | 目标匹配 | 判断 | 命中线索 |")
        lines.append("|---|---|---:|---|---:|---|---|")
        for item in misplacements:
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(item["sourceId"]),
                        item["table"].replace("|", "\\|"),
                        f"{item['currentScore']:.0%}",
                        f"{item['bestTargetId']} · {item['bestTargetName']}".replace("|", "\\|"),
                        f"{item['bestScore']:.0%}",
                        item["relation"],
                        "、".join(item.get("bestHits", [])).replace("|", "\\|"),
                    ]
                )
                + " |"
            )

    if changes:
        lines.extend(["", "## 本次自动同步", ""])
        for change in changes:
            lines.append(f"- `{change['id']}`：{change['summary']}")

    lines.extend(["", "## 明细", ""])
    for result in results:
        assessment = result.get("assessment", {})
        lines.extend(
            [
                f"### {result.get('id')} · {result.get('name')}",
                "",
                f"- 用在报告：{result.get('reportPages')}",
                f"- 推荐粒度：{result.get('grain')}",
                f"- 快速判断：{assessment.get('judgment')}，字段覆盖 {assessment.get('coverage', 0):.0%}",
                f"- 匹配字段：{'、'.join(assessment.get('matchedFields', [])) or '无'}",
                f"- 缺口字段：{'、'.join(assessment.get('missingFields', [])) or '无'}",
                "",
            ]
        )
        if assessment.get("tableAssessments"):
            lines.append("| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |")
            lines.append("|---|---|---|---|---:|---|---:|")
            for item in assessment["tableAssessments"]:
                join_status = "asin：" + ("可用 " + "、".join(item.get("joinFields", [])) if item.get("joinKeyAvailable") else "缺少")
                lines.append(
                    f"| {str(item.get('sourceTableNameCn', '')).replace('|', '\\|')} | {item['table'].replace('|', '\\|')} | {join_status.replace('|', '\\|')} | {item['role']} | {item['coverage']:.0%} | {'、'.join(item['matchedFields']).replace('|', '\\|')} | {item['sampleRowCount']} |"
                )
            lines.append("")
        for table in result.get("tables", []):
            lines.append(f"#### {table.get('sourceTableNameCn') or table['schema'] + '.' + table['table']}")
            lines.append("")
            lines.append(f"- Doris 表：{table['schema']}.{table['table']}")
            lines.append(f"- 底层关联键：asin（{'可用：' + '、'.join(table.get('joinFields', [])) if table.get('joinKeyAvailable') else '缺少 asin 字段'}）")
            lines.append(f"- 字段数：{len(table.get('columns', []))}")
            lines.append(f"- 样例行数：{table.get('sampleRowCount', 0)}")
            preview_cols = table.get("columns", [])[:30]
            lines.append("")
            lines.append("| 字段 | 类型 | 注释 |")
            lines.append("|---|---|---|")
            for col in preview_cols:
                lines.append(
                    f"| {str(col.get('name', '')).replace('|', '\\|')} | {str(col.get('type', '')).replace('|', '\\|')} | {str(col.get('comment', '')).replace('|', '\\|')} |"
                )
            lines.append("")
    ASSESSMENT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ASSESSMENT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    result = analyze()
    print(json.dumps({"ok": True, "generatedAt": result["generatedAt"], "assessment": str(ASSESSMENT_PATH)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise
