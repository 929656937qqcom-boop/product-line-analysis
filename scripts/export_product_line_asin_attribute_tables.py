from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
OUT_DIR = ROOT / "exports"
MIN_TAGGING_AMOUNT = 50.0


PRODUCT_LINE_CONFIG: dict[str, dict[str, Any]] = {
    "utility_gel": {
        "source_date": "功能胶",
        "display_name": "功能胶",
        "file_prefix": "utility_gel",
        "core_fields": [
            {
                "label": "功能细分",
                "field": "utility_gel_consistency",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "功能胶主属细分，用于后续功能胶 s04 细分分析。",
            },
            {
                "label": "HEMA状态",
                "field": "utility_is_hema_free",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "功能胶 HEMA Free 标识，用于合规/安全状态分析。",
            },
        ],
        "raw_fields": [
            {
                "label": "功能集合",
                "field": "utility_gel_function_set",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始功能集合标签，辅助解释功能细分。",
            },
            {
                "label": "封层标识",
                "field": "utility_gel_top",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始封层相关标签。",
            },
            {
                "label": "容量规格",
                "field": "utility_gel_function_set_volume",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始容量/规格标签。",
            },
            {
                "label": "封层类型",
                "field": "utility_gel_top_type",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始封层类型标签。",
            },
            {
                "label": "清洁剂套装",
                "field": "utility_detergent_set",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始清洁剂套装标签。",
            },
            {
                "label": "橡胶底胶颜色",
                "field": "utility_rubber_bottom_gel_color",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始橡胶底胶颜色标签。",
            },
            {
                "label": "底胶类型",
                "field": "utility_bottom_gel_type",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始底胶类型标签。",
            },
            {
                "label": "上架/应用日期",
                "field": "utility_nail_application_date",
                "db_table": "mid_product_master",
                "source_table": "dws.dws_pro_competition_product_info_basic_df",
                "description": "原始日期类标签，当前仅作为辅助追溯字段。",
            },
        ],
    }
}


MISSING_TOKENS = {
    "",
    "-",
    "None",
    "none",
    "NULL",
    "null",
    "nan",
    "NaN",
    "未映射",
    "待确认",
    "未映射/待确认",
    "未知",
}


BASE_HEADERS = [
    "报告月份",
    "ASIN",
    "品线",
    "品牌",
    "原始品牌",
    "是否BT",
    "是否进入业务打标范围",
    "过滤原因",
    "销售额",
    "销量",
    "ASP",
    "价格",
    "原始价格段",
    "清洗价格段",
]

TAIL_HEADERS = [
    "缺失核心字段",
    "缺失核心字段数",
    "缺失核心字段名",
    "缺失原始字段",
    "缺失原始字段数",
    "缺失原始字段名",
    "产品标题",
    "Amazon链接",
    "图片链接",
]


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    return text in MISSING_TOKENS


def to_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def write_csv(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> Path:
    if path.exists():
        try:
            path.unlink()
        except PermissionError:
            suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = path.with_name(f"{path.stem}_{suffix}{path.suffix}")
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_xlsx(path: Path, sheets: dict[str, tuple[list[str], list[dict[str, Any]]]]) -> Path:
    if path.exists():
        try:
            path.unlink()
        except PermissionError:
            suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = path.with_name(f"{path.stem}_{suffix}{path.suffix}")

    wb = Workbook()
    default = wb.active
    wb.remove(default)

    header_fill = PatternFill("solid", fgColor="F7E6EE")
    summary_fill = PatternFill("solid", fgColor="FFF4F8")
    for sheet_name, (headers, rows) in sheets.items():
        ws = wb.create_sheet(sheet_name[:31])
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="26384F")
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row in rows:
            ws.append([row.get(header, "") for header in headers])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        for idx, header in enumerate(headers, 1):
            sample = [str(header)] + [str(row.get(header, "")) for row in rows[:200]]
            width = min(max(len(text) for text in sample) + 2, 48)
            ws.column_dimensions[get_column_letter(idx)].width = max(width, 10)
        if sheet_name == "字段覆盖":
            for row in ws.iter_rows(min_row=2):
                if row[1].value == "核心字段":
                    for cell in row:
                        cell.fill = summary_fill
    wb.save(path)
    return path


def fetch_rows(month: str, config: dict[str, Any]) -> list[sqlite3.Row]:
    fields = [item["field"] for item in config["core_fields"] + config["raw_fields"]]
    field_sql = ",\n            ".join([f"pm.{field} AS {field}" for field in fields])
    sql = f"""
        SELECT
            ms.s_date,
            ms.asin,
            ms.source_date,
            ms.brand_raw AS sales_brand_raw,
            ms.brand AS sales_brand,
            pm.brand_raw AS master_brand_raw,
            pm.brand AS master_brand,
            COALESCE(ms.title, pm.title) AS title,
            COALESCE(ms.image_url, pm.image_url) AS image_url,
            ms.amount,
            ms.sales,
            ms.asp,
            ms.price,
            ms.price_range_raw,
            ms.price_range_clean,
            ms.is_bt,
            {field_sql}
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE ms.s_date = ? AND ms.source_date = ?
        ORDER BY ms.sales DESC, ms.amount DESC, ms.asin
    """
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(sql, (month, config["source_date"])).fetchall()
    finally:
        con.close()


def build_outputs(month: str, line_key: str) -> dict[str, Any]:
    config = PRODUCT_LINE_CONFIG[line_key]
    raw_rows = fetch_rows(month, config)
    core_fields = config["core_fields"]
    raw_fields = config["raw_fields"]
    all_attr_fields = core_fields + raw_fields

    dynamic_headers: list[str] = []
    for item in all_attr_fields:
        dynamic_headers.extend([item["label"], f'{item["label"]}字段名'])
    full_headers = BASE_HEADERS + dynamic_headers + TAIL_HEADERS

    full_rows: list[dict[str, Any]] = []
    missing_rows: list[dict[str, Any]] = []

    for row in raw_rows:
        amount = to_float(row["amount"])
        in_scope = amount >= MIN_TAGGING_AMOUNT
        brand = row["sales_brand"] or row["master_brand"] or ""
        brand_raw = row["sales_brand_raw"] or row["master_brand_raw"] or ""

        missing_core = [item for item in core_fields if is_missing(row[item["field"]])]
        missing_raw = [item for item in raw_fields if is_missing(row[item["field"]])]
        record: dict[str, Any] = {
            "报告月份": row["s_date"],
            "ASIN": row["asin"],
            "品线": row["source_date"],
            "品牌": brand,
            "原始品牌": brand_raw,
            "是否BT": int(row["is_bt"] or 0),
            "是否进入业务打标范围": "是" if in_scope else "否",
            "过滤原因": "" if in_scope else "销量<50，业务不打标",
            "销售额": round(to_float(row["sales"]), 2),
            "销量": round(amount, 2),
            "ASP": round(to_float(row["asp"]), 2),
            "价格": round(to_float(row["price"]), 2),
            "原始价格段": row["price_range_raw"] or "",
            "清洗价格段": row["price_range_clean"] or "",
            "缺失核心字段": "、".join(item["label"] for item in missing_core),
            "缺失核心字段数": len(missing_core),
            "缺失核心字段名": ",".join(item["field"] for item in missing_core),
            "缺失原始字段": "、".join(item["label"] for item in missing_raw),
            "缺失原始字段数": len(missing_raw),
            "缺失原始字段名": ",".join(item["field"] for item in missing_raw),
            "产品标题": row["title"] or "",
            "Amazon链接": f'https://www.amazon.com/dp/{row["asin"]}',
            "图片链接": row["image_url"] or "",
        }
        for item in all_attr_fields:
            record[item["label"]] = "" if row[item["field"]] is None else row[item["field"]]
            record[f'{item["label"]}字段名'] = item["field"]
        full_rows.append(record)
        if in_scope and missing_core:
            missing_rows.append(record)

    field_rows: list[dict[str, Any]] = []
    in_scope_rows = [row for row in raw_rows if to_float(row["amount"]) >= MIN_TAGGING_AMOUNT]
    total_asins = len({row["asin"] for row in in_scope_rows})
    total_sales = sum(to_float(row["sales"]) for row in in_scope_rows)
    for group_name, fields in [("核心字段", core_fields), ("原始辅助字段", raw_fields)]:
        for item in fields:
            filled = [row for row in in_scope_rows if not is_missing(row[item["field"]])]
            filled_asins = len({row["asin"] for row in filled})
            filled_sales = sum(to_float(row["sales"]) for row in filled)
            value_rows = {}
            for row in filled:
                value = str(row[item["field"]]).strip()
                value_rows[value] = value_rows.get(value, 0) + to_float(row["sales"])
            top_values = sorted(value_rows.items(), key=lambda kv: kv[1], reverse=True)[:8]
            field_rows.append(
                {
                    "品线": config["display_name"],
                    "字段分组": group_name,
                    "字段中文名": item["label"],
                    "数据库字段名": item["field"],
                    "本地中间表": item["db_table"],
                    "源表": item["source_table"],
                    "字段说明": item["description"],
                    "业务ASIN数": total_asins,
                    "已填ASIN数": filled_asins,
                    "ASIN覆盖率": round(filled_asins * 100 / total_asins, 2) if total_asins else 0,
                    "覆盖销售额": round(filled_sales, 2),
                    "销售额覆盖率": round(filled_sales * 100 / total_sales, 2) if total_sales else 0,
                    "主要取值": "；".join(f"{name}:{sales:,.0f}" for name, sales in top_values),
                }
            )

    summary_rows = [
        {"指标": "报告月份", "数值": month, "说明": "固定完整月口径"},
        {"指标": "品线", "数值": config["display_name"], "说明": f'按 source_date={config["source_date"]} 过滤'},
        {"指标": "全量ASIN数", "数值": len({row["asin"] for row in raw_rows}), "说明": "未过滤销量"},
        {"指标": "业务打标ASIN数", "数值": total_asins, "说明": f"销量 >= {MIN_TAGGING_AMOUNT:g}"},
        {"指标": "业务打标销售额", "数值": round(total_sales, 2), "说明": "业务打标范围内销售额"},
        {"指标": "待补核心字段ASIN数", "数值": len({row["ASIN"] for row in missing_rows}), "说明": "业务打标范围内缺任一核心字段"},
        {"指标": "核心字段数量", "数值": len(core_fields), "说明": "不同品线单独配置"},
        {"指标": "原始辅助字段数量", "数值": len(raw_fields), "说明": "只用于追溯，不直接代表业务分析维度"},
    ]

    OUT_DIR.mkdir(exist_ok=True)
    prefix = config["file_prefix"]
    xlsx_path = OUT_DIR / f"{prefix}_asin_product_attribute_full_{month}.xlsx"
    csv_path = OUT_DIR / f"{prefix}_asin_product_attribute_full_{month}.csv"
    missing_csv_path = OUT_DIR / f"{prefix}_attribute_missing_asin_detail_{month}.csv"
    manifest_path = OUT_DIR / f"{prefix}_attribute_export_manifest_{month}.json"

    write_csv(csv_path, full_rows, full_headers)
    write_csv(missing_csv_path, missing_rows, full_headers)
    write_xlsx(
        xlsx_path,
        {
            "全量ASIN属性": (full_headers, full_rows),
            "待补ASIN明细": (full_headers, missing_rows),
            "字段覆盖": (
                [
                    "品线",
                    "字段分组",
                    "字段中文名",
                    "数据库字段名",
                    "本地中间表",
                    "源表",
                    "字段说明",
                    "业务ASIN数",
                    "已填ASIN数",
                    "ASIN覆盖率",
                    "覆盖销售额",
                    "销售额覆盖率",
                    "主要取值",
                ],
                field_rows,
            ),
            "导出摘要": (["指标", "数值", "说明"], summary_rows),
        },
    )
    manifest = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "month": month,
        "line_key": line_key,
        "source_date": config["source_date"],
        "min_tagging_amount": MIN_TAGGING_AMOUNT,
        "full_rows": len(full_rows),
        "business_scope_rows": total_asins,
        "missing_core_rows": len(missing_rows),
        "outputs": {
            "full_xlsx": str(xlsx_path.relative_to(ROOT)),
            "full_csv": str(csv_path.relative_to(ROOT)),
            "missing_csv": str(missing_csv_path.relative_to(ROOT)),
        },
        "core_fields": core_fields,
        "raw_fields": raw_fields,
        "field_coverage": field_rows,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default="2026-04")
    parser.add_argument("--line", default="utility_gel", choices=sorted(PRODUCT_LINE_CONFIG))
    args = parser.parse_args()
    manifest = build_outputs(args.month, args.line)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
