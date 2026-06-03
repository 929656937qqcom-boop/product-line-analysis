from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCAN_DIR = ROOT / "offline" / "table_scans"
OUT_PATH = ROOT / "docs" / "source_table_summary.md"
JSON_PATH = ROOT / "offline" / "source_table_summary.json"


KEY_PATTERNS = {
    "asin": re.compile(r"asin", re.I),
    "sku/msku": re.compile(r"\b(msku|sku|warehouse_sku|seller_sku)\b", re.I),
    "brand": re.compile(r"brand|品牌", re.I),
    "site/shop": re.compile(r"site|shop|store|sid|店铺|站点", re.I),
    "date/month": re.compile(r"date|time|month|week|stat|s_date|日期|时间|月份|周", re.I),
    "keyword": re.compile(r"keyword|search|word|term|关键词|搜索词", re.I),
    "campaign": re.compile(r"campaign|ad_group|广告活动", re.I),
    "order": re.compile(r"order|订单", re.I),
}


METRIC_PATTERN = re.compile(
    r"sales|amount|gmv|revenue|qty|quantity|count|order|profit|margin|cost|fee|"
    r"inventory|stock|return|refund|impression|click|spend|acos|cvr|ctr|sov|rank|"
    r"销售|销额|销量|金额|收入|利润|毛利|成本|费用|库存|退货|退款|曝光|点击|花费|排名|转化",
    re.I,
)


def read_scans() -> list[dict[str, Any]]:
    rows = []
    for path in sorted(SCAN_DIR.glob("D*.json")):
        try:
            rows.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return rows


def full_name(table: dict[str, Any]) -> str:
    return f"{table.get('schema')}.{table.get('table')}"


def sample_values(rows: list[dict[str, Any]], field: str, limit: int = 3) -> list[str]:
    values: list[str] = []
    for row in rows:
        value = row.get(field)
        if value is None or value == "":
            continue
        text = str(value)
        if text not in values:
            values.append(text[:80])
        if len(values) >= limit:
            break
    return values


def compact(values: list[str], limit: int = 8) -> str:
    if not values:
        return "无"
    shown = values[:limit]
    suffix = " ..." if len(values) > limit else ""
    return "、".join(shown) + suffix


def collect_fields(columns: list[dict[str, Any]], pattern: re.Pattern[str], limit: int = 12) -> list[str]:
    fields = []
    for col in columns:
        text = f"{col.get('name', '')} {col.get('comment', '')}"
        if pattern.search(text):
            fields.append(str(col.get("name", "")))
    return fields[:limit]


def summarize_table(item: dict[str, Any]) -> dict[str, Any]:
    table = item["table"]
    columns = table.get("columns", [])
    sample_rows = table.get("sampleRows", [])
    key_fields = {
        name: collect_fields(columns, pattern)
        for name, pattern in KEY_PATTERNS.items()
    }
    metric_fields = collect_fields(columns, METRIC_PATTERN, limit=18)
    samples = {}
    for group, fields in key_fields.items():
        if fields:
            samples[group] = {field: sample_values(sample_rows, field) for field in fields[:3]}
    return {
        "table": item["tableName"],
        "sourceTableNameCn": table.get("sourceTableNameCn") or table.get("tableComment") or item["tableName"],
        "tableComment": table.get("tableComment", ""),
        "columnCount": len(columns),
        "sampleRowCount": table.get("sampleRowCount", 0),
        "joinKey": "asin",
        "joinKeyAvailable": bool(table.get("joinKeyAvailable")),
        "joinFields": table.get("joinFields", []),
        "usedBy": item["usedBy"],
        "keyFields": key_fields,
        "metricFields": metric_fields,
        "sampleValues": samples,
        "risks": item["risks"],
    }


def build_summary(scans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    assessments_by_id = {
        scan.get("id"): {
            row.get("table"): row
            for row in scan.get("assessment", {}).get("tableAssessments", [])
        }
        for scan in scans
    }
    for scan in scans:
        module_id = scan.get("id", "")
        module_name = scan.get("name", "")
        unresolved = scan.get("unresolvedTables", [])
        for table in scan.get("tables", []):
            name = full_name(table)
            item = grouped.setdefault(
                name,
                {
                    "tableName": name,
                    "table": table,
                    "usedBy": [],
                    "risks": [],
                },
            )
            assessment = assessments_by_id.get(module_id, {}).get(name, {})
            item["usedBy"].append(
                {
                    "id": module_id,
                    "name": module_name,
                    "role": assessment.get("role", "待判断"),
                    "coverage": assessment.get("coverage", 0),
                    "matchedFields": assessment.get("matchedFields", []),
                }
            )
            if not table.get("joinKeyAvailable") and "缺少 asin 关联字段" not in item["risks"]:
                item["risks"].append("缺少 asin 关联字段")
            if not table.get("sampleRows") and "样例为空" not in item["risks"]:
                item["risks"].append("样例为空")
            if unresolved:
                for missing in unresolved:
                    risk = f"{module_id} 存在未解析源表：{missing}"
                    if risk not in item["risks"]:
                        item["risks"].append(risk)
    return [summarize_table(item) for item in grouped.values()]


def write_markdown(summaries: list[dict[str, Any]]) -> None:
    lines = [
        "# 源表访问总结",
        "",
        f"生成时间：`{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`",
        "",
        "说明：基于 Doris 只读扫描结果生成。每张源表已读取表结构、字段注释和最多 10 行样例；底层关联统一按 `asin` 检查。",
        "",
        "| 源表中文名 | Doris 表 | 用到的板块 | asin 关联 | 字段数 | 样例行 | 主要风险 |",
        "|---|---|---|---|---:|---:|---|",
    ]
    for item in summaries:
        used_by = "<br>".join(
            f"{use['id']} {use['name']}（{use['role']} {use['coverage']:.0%}）"
            for use in item["usedBy"]
        )
        asin = "可用：" + "、".join(item["joinFields"]) if item["joinKeyAvailable"] else "缺少"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(item["sourceTableNameCn"]).replace("|", "\\|"),
                    str(item["table"]).replace("|", "\\|"),
                    used_by.replace("|", "\\|"),
                    asin.replace("|", "\\|"),
                    str(item["columnCount"]),
                    str(item["sampleRowCount"]),
                    compact(item["risks"], 3).replace("|", "\\|"),
                ]
            )
            + " |"
        )

    lines.extend(["", "## 明细", ""])
    for item in summaries:
        lines.extend(
            [
                f"### {item['sourceTableNameCn']}",
                "",
                f"- Doris 表：`{item['table']}`",
                f"- asin 关联：{'可用：' + '、'.join(item['joinFields']) if item['joinKeyAvailable'] else '缺少 asin 字段'}",
                f"- 字段规模：{item['columnCount']} 个字段；样例行：{item['sampleRowCount']} 行",
                f"- 使用板块：{compact([use['id'] + ' ' + use['name'] for use in item['usedBy']], 10)}",
                f"- 关键维度字段：{compact([field for fields in item['keyFields'].values() for field in fields], 18)}",
                f"- 主要指标字段：{compact(item['metricFields'], 18)}",
                f"- 风险提示：{compact(item['risks'], 6)}",
                "",
            ]
        )
        if item["sampleValues"]:
            lines.append("| 字段组 | 字段样例 |")
            lines.append("|---|---|")
            for group, fields in item["sampleValues"].items():
                sample_text = "<br>".join(
                    f"{field}: {compact(values, 3)}"
                    for field, values in fields.items()
                    if values
                )
                if sample_text:
                    lines.append(f"| {group} | {sample_text.replace('|', '\\|')} |")
            lines.append("")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    summaries = build_summary(read_scans())
    summaries.sort(key=lambda item: item["table"])
    JSON_PATH.write_text(json.dumps(summaries, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    write_markdown(summaries)
    print(json.dumps({"ok": True, "tables": len(summaries), "path": str(OUT_PATH)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
