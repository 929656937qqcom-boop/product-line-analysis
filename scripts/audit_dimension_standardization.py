from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from build_bt_analysis_v1_config_driven import load_config_without_pyyaml


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
STANDARD_CONFIG_PATH = ROOT / "product_dimension_standard.yaml"
JSON_PATH = ROOT / "dimension_standardization_audit_color_gel.json"
MD_PATH = ROOT / "dimension_standardization_audit_color_gel.md"
SOURCE_FILTER = "彩胶"
AS_OF_MONTH = "2026-04"


def load_standard_config() -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        return yaml.safe_load(STANDARD_CONFIG_PATH.read_text(encoding="utf-8"))
    except ModuleNotFoundError:
        return load_config_without_pyyaml(STANDARD_CONFIG_PATH)


def ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise ValueError(f"Unsafe identifier: {name}")
    return '"' + name.replace('"', '""') + '"'


def condition_from_match(match: dict[str, Any] | None) -> tuple[str, tuple[Any, ...]]:
    if not match:
        return "1=1", ()
    clauses = []
    params: list[Any] = []
    for field, values in match.items():
        value_list = values if isinstance(values, list) else [values]
        placeholders = ",".join("?" for _ in value_list)
        clauses.append(f'pm.{ident(field)} IN ({placeholders})')
        params.extend(value_list)
    return " AND ".join(clauses), tuple(params)


def field_expr(source_table: str, source_field: str) -> str:
    alias = "ms" if source_table == "sales" else "pm"
    return f"{alias}.{ident(source_field)}"


def money(value: Any) -> str:
    return f"${float(value or 0):,.0f}"


def pct(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):.2f}%"


def group_sales(conn: sqlite3.Connection, expr: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT {expr} AS value, COUNT(DISTINCT ms.asin) AS asins, SUM(ms.sales) AS sales
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE ms.source_date = ? AND ms.s_date = ?
        GROUP BY value
        ORDER BY sales DESC
        """,
        (SOURCE_FILTER, AS_OF_MONTH),
    ).fetchall()
    return [
        {"value": row[0], "asins": int(row[1] or 0), "sales": round(float(row[2] or 0), 2)}
        for row in rows
    ]


def main() -> int:
    config = load_standard_config()
    conn = sqlite3.connect(DB_PATH)

    total_sales = float(
        conn.execute(
            "SELECT SUM(sales) FROM mid_monthly_sales WHERE source_date=? AND s_date=?",
            (SOURCE_FILTER, AS_OF_MONTH),
        ).fetchone()[0]
        or 0
    )
    total_asins = int(
        conn.execute(
            "SELECT COUNT(DISTINCT asin) FROM mid_monthly_sales WHERE source_date=? AND s_date=?",
            (SOURCE_FILTER, AS_OF_MONTH),
        ).fetchone()[0]
        or 0
    )

    s04 = config["s04_product_line_segments"]["color_gel"]
    s04_rows = []
    mapped_s04_sales = 0.0
    for segment in s04["segments"]:
        if segment["code"] == "s04-0":
            segment_sales = total_sales
            asins = total_asins
        else:
            condition, params = condition_from_match(segment.get("match"))
            row = conn.execute(
                f"""
                SELECT COUNT(DISTINCT ms.asin), SUM(ms.sales)
                FROM mid_monthly_sales ms
                LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
                WHERE ms.source_date=? AND ms.s_date=? AND ({condition})
                """,
                (SOURCE_FILTER, AS_OF_MONTH, *params),
            ).fetchone()
            asins = int(row[0] or 0)
            segment_sales = float(row[1] or 0)
            mapped_s04_sales += segment_sales
        s04_rows.append(
            {
                "code": segment["code"],
                "name": segment["name"],
                "asins": asins,
                "sales": round(segment_sales, 2),
                "share_pct": round(segment_sales * 100 / total_sales, 2) if total_sales else None,
            }
        )

    raw_gel_pairs = conn.execute(
        """
        SELECT pm.color_gel_category_old, pm.color_gel_category_class,
               COUNT(DISTINCT ms.asin) AS asins, SUM(ms.sales) AS sales
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE ms.source_date=? AND ms.s_date=?
        GROUP BY pm.color_gel_category_old, pm.color_gel_category_class
        ORDER BY sales DESC
        """,
        (SOURCE_FILTER, AS_OF_MONTH),
    ).fetchall()

    def is_mapped_pair(old: Any, subtype: Any) -> bool:
        row = {"color_gel_category_old": old, "color_gel_category_class": subtype}
        for segment in s04["segments"]:
            if segment["code"] == "s04-0":
                continue
            match = segment.get("match") or {}
            if all(row.get(field) in values for field, values in match.items()):
                return True
        return False

    s04_unmapped_pairs = [
        {
            "color_gel_category_old": row[0],
            "color_gel_category_class": row[1],
            "asins": int(row[2] or 0),
            "sales": round(float(row[3] or 0), 2),
        }
        for row in raw_gel_pairs
        if not is_mapped_pair(row[0], row[1])
    ]

    standard_price_clean = [item["clean_value"] for item in config["global"]["price_ranges"]]
    cross_audit = []
    color_gel_cross = config["s05_cross_dimensions"]["color_gel"]["dimensions"]
    for dimension in color_gel_cross:
        key = dimension.get("key")
        if key == "price_range":
            grouped = group_sales(conn, "ms.price_range_clean")
            standard_values = standard_price_clean
        elif key in {"color_family", "color_count"}:
            grouped = group_sales(conn, field_expr(dimension["source_table"], dimension["source_field"]))
            standard_values = dimension["standard_values"]
        elif key == "bottle_craft":
            grouped = group_sales(conn, field_expr(dimension["source_table"], dimension["source_field"]))
            standard_values = list((dimension.get("raw_value_map") or {}).keys())
        elif key == "compliance_safety":
            cross_audit.append(
                {
                    "key": key,
                    "name": dimension["name"],
                    "status": "source_missing",
                    "note": dimension.get("note", "缺源字段"),
                    "source_values": group_sales(conn, "pm.color_gel_is_hema_free"),
                }
            )
            continue
        else:
            continue
        standard_set = set(standard_values)
        unmapped = [item for item in grouped if item["value"] not in standard_set]
        mapped_sales = sum(item["sales"] for item in grouped if item["value"] in standard_set)
        cross_audit.append(
            {
                "key": key,
                "name": dimension["name"],
                "mapped_sales": round(mapped_sales, 2),
                "mapped_pct": round(mapped_sales * 100 / total_sales, 2) if total_sales else None,
                "unmapped_sales": round(total_sales - mapped_sales, 2),
                "unmapped_top": unmapped[:12],
            }
        )

    db_source_dates = [
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT source_date FROM mid_monthly_sales WHERE source_date IS NOT NULL AND source_date!='' ORDER BY source_date"
        ).fetchall()
    ]
    standard_source_dates = [
        item["source_date_filter"]
        for item in config["s04_product_line_segments"].values()
        if item.get("source_date_filter")
    ]
    def segment_value_count(item: dict[str, Any]) -> int:
        segments = item.get("segments", [])
        if segments and isinstance(segments[0], dict):
            return len([segment for segment in segments if segment.get("code") != "s04-0"])
        return len(segments)

    line_audit = {
        "standard_missing_in_db": sorted(set(standard_source_dates) - set(db_source_dates)),
        "db_not_in_standard_10_lines": sorted(set(db_source_dates) - set(standard_source_dates)),
        "section_count_mismatch": [
            {
                "line_key": key,
                "line_label": item.get("line_label"),
                "section_count": item.get("section_count"),
                "segment_values_count": segment_value_count(item),
            }
            for key, item in config["s04_product_line_segments"].items()
            if isinstance(item.get("segments"), list)
            and item.get("section_count") is not None
            and segment_value_count(item) != item.get("section_count")
        ],
    }

    audit = {
        "context": {
            "source_filter": SOURCE_FILTER,
            "as_of_month": AS_OF_MONTH,
            "total_sales": round(total_sales, 2),
            "total_asins": total_asins,
            "standard_config": str(STANDARD_CONFIG_PATH.name),
        },
        "s04_segments": s04_rows,
        "s04_unmapped_sales": round(total_sales - mapped_s04_sales, 2),
        "s04_unmapped_pct": round((total_sales - mapped_s04_sales) * 100 / total_sales, 2) if total_sales else None,
        "s04_unmapped_raw_pairs_top": s04_unmapped_pairs[:20],
        "s05_cross_dimension_audit": cross_audit,
        "line_audit": line_audit,
    }

    JSON_PATH.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 彩胶维度标准化映射审计",
        "",
        f"- 口径月份：{AS_OF_MONTH}",
        f"- 彩胶销售额：{money(total_sales)}",
        f"- 彩胶 ASIN：{total_asins:,}",
        "",
        "## 04 胶体细分",
        "",
        "| 标准子页 | 销售额 | 占比 | ASIN |",
        "|---|---:|---:|---:|",
    ]
    for row in s04_rows:
        lines.append(f"| {row['code']} {row['name']} | {money(row['sales'])} | {pct(row['share_pct'])} | {row['asins']:,} |")
    lines.extend(
        [
            f"| 未映射/待确认 | {money(audit['s04_unmapped_sales'])} | {pct(audit['s04_unmapped_pct'])} | - |",
            "",
            "### 04 未映射 Top 原始组合",
            "",
            "| 一级原值 | 二级原值 | 销售额 | ASIN |",
            "|---|---|---:|---:|",
        ]
    )
    for row in audit["s04_unmapped_raw_pairs_top"][:12]:
        lines.append(
            f"| {row['color_gel_category_old'] or '空'} | {row['color_gel_category_class'] or '空'} | {money(row['sales'])} | {row['asins']:,} |"
        )

    lines.extend(["", "## 05 横切维度", "", "| 维度 | 已映射销售额 | 覆盖率 | 主要未映射/缺失 |", "|---|---:|---:|---|"])
    for item in cross_audit:
        if item.get("status") == "source_missing":
            unmapped_text = item["note"]
            mapped_sales_text = "-"
            mapped_pct_text = "-"
        else:
            top_values = [
                f"{row['value'] or '空'} {money(row['sales'])}"
                for row in item.get("unmapped_top", [])[:6]
            ]
            unmapped_text = "；".join(top_values) if top_values else "-"
            mapped_sales_text = money(item.get("mapped_sales"))
            mapped_pct_text = pct(item.get("mapped_pct"))
        lines.append(f"| {item['name']} | {mapped_sales_text} | {mapped_pct_text} | {unmapped_text} |")

    lines.extend(
        [
            "",
            "## 品线口径差异",
            "",
            f"- 标准 10 品线在当前 DB 未出现：{', '.join(line_audit['standard_missing_in_db']) or '-'}",
            f"- 当前 DB 存在但不在标准 10 品线：{', '.join(line_audit['db_not_in_standard_10_lines']) or '-'}",
            "- 细分数量与枚举数量不一致："
        ]
    )
    for item in line_audit["section_count_mismatch"]:
        lines.append(
            f"  - {item['line_label']}：细分数量 {item['section_count']}，当前枚举拆出 {item['segment_values_count']} 个"
        )
    MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {JSON_PATH.name}")
    print(f"wrote {MD_PATH.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
