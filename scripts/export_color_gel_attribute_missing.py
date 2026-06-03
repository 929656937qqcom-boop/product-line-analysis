from __future__ import annotations

import csv
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
OUT_DIR = ROOT / "exports"
DEFAULT_MONTH = "2026-04"
MIN_TAGGING_AMOUNT = 50

FIELDS = [
    ("胶体类型", "s04_segment_name", "color_gel_category_old / color_gel_category_class"),
    ("瓶身工艺", "s05_bottle_craft_standard", "color_gel_one_color_one_impression"),
    ("HEMA状态", "s05_compliance_standard", "color_gel_is_hema_free"),
    ("颜色支数", "s05_color_count_standard", "color_gel_quantity"),
    ("颜色族", "s05_color_family_standard", "color_gel_color"),
]

MISSING_TOKENS = {"", "未映射/待确认", "未映射", "待确认", "None", "NULL", "null"}


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    return text in MISSING_TOKENS


def is_source_missing(row: sqlite3.Row) -> bool:
    return "missing_competition_attribute" in str(row["standard_missing_fields"] or "")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> Path:
    try:
        f = path.open("w", encoding="utf-8-sig", newline="")
    except PermissionError:
        suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = path.with_name(f"{path.stem}_{suffix}{path.suffix}")
        f = path.open("w", encoding="utf-8-sig", newline="")
    with f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    return path


def write_xlsx(path: Path, sheets: dict[str, list[dict[str, Any]]]) -> None:
    wb = Workbook()
    default = wb.active
    wb.remove(default)
    header_fill = PatternFill("solid", fgColor="FCE4EC")
    for sheet_name, rows in sheets.items():
        ws = wb.create_sheet(title=sheet_name[:31])
        if not rows:
            continue
        headers = list(rows[0].keys())
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
        for row in rows:
            ws.append([row.get(header) for header in headers])
        ws.freeze_panes = "A2"
        for idx, header in enumerate(headers, 1):
            values = [str(header)] + [str(row.get(header, "")) for row in rows[:200]]
            width = min(max(len(value) for value in values) + 2, 55)
            ws.column_dimensions[get_column_letter(idx)].width = width
    wb.save(path)


def export_missing(month: str) -> dict[str, Any]:
    OUT_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    raw_rows = con.execute(
        """
        SELECT
            s_date, asin, brand, brand_raw, title, image_url, product_url, is_bt,
            amount, sales, asp, price,
            color_gel_category_old, color_gel_category_class, color_gel_color,
            color_gel_quantity, color_gel_is_hema_free, color_gel_one_color_one_impression,
            s04_segment_name, s05_bottle_craft_standard, s05_compliance_standard,
            s05_color_count_standard, s05_color_family_standard, standard_missing_fields
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date = ?
        """,
        (month,),
    ).fetchall()
    candidate_rows = [row for row in raw_rows if float(row["amount"] or 0) >= MIN_TAGGING_AMOUNT]
    source_missing_rows = [row for row in candidate_rows if is_source_missing(row)]
    rows = [row for row in candidate_rows if not is_source_missing(row)]
    low_amount_rows = [row for row in raw_rows if float(row["amount"] or 0) < MIN_TAGGING_AMOUNT]
    if not rows:
        raise RuntimeError(f"No taggable rows found for month={month}, amount>={MIN_TAGGING_AMOUNT}")

    total_sales = sum(float(row["sales"] or 0) for row in rows)
    total_asins = len({row["asin"] for row in rows})
    summary: list[dict[str, Any]] = []
    bt_summary: list[dict[str, Any]] = []
    detail: list[dict[str, Any]] = []

    for label, field, source in FIELDS:
        missed = [row for row in rows if is_missing(row[field])]
        missed_sales = sum(float(row["sales"] or 0) for row in missed)
        missed_asins = len({row["asin"] for row in missed})
        share = missed_sales / total_sales if total_sales else 0
        summary.append(
            {
                "报告月份": month,
                "待补字段": label,
                "标准字段名": field,
                "原始参考字段": source,
                "缺损ASIN数": missed_asins,
                "总ASIN数": total_asins,
                "缺损ASIN占比": round(missed_asins * 100 / total_asins, 2) if total_asins else 0,
                "缺损销售额": round(missed_sales, 2),
                "彩胶大盘销售额": round(total_sales, 2),
                "缺损销售额占比": round(missed_sales * 100 / total_sales, 2) if total_sales else 0,
                "补充优先级": "P0" if share >= 0.25 else "P1" if share >= 0.10 else "P2",
            }
        )
        bt_rows = [row for row in rows if int(row["is_bt"] or 0) == 1]
        bt_missed = [row for row in bt_rows if is_missing(row[field])]
        bt_sales = sum(float(row["sales"] or 0) for row in bt_rows)
        bt_missed_sales = sum(float(row["sales"] or 0) for row in bt_missed)
        bt_summary.append(
            {
                "报告月份": month,
                "待补字段": label,
                "标准字段名": field,
                "BT缺损ASIN数": len({row["asin"] for row in bt_missed}),
                "BT总ASIN数": len({row["asin"] for row in bt_rows}),
                "BT缺损销售额": round(bt_missed_sales, 2),
                "BT销售额": round(bt_sales, 2),
                "BT缺损销售额占比": round(bt_missed_sales * 100 / bt_sales, 2) if bt_sales else 0,
            }
        )

    for row in rows:
        missing_labels: list[str] = []
        missing_fields: list[str] = []
        for label, field, _source in FIELDS:
            if is_missing(row[field]):
                missing_labels.append(label)
                missing_fields.append(field)
        if not missing_labels:
            continue
        detail.append(
            {
                "报告月份": month,
                "ASIN": row["asin"],
                "品牌": row["brand"],
                "原始品牌": row["brand_raw"],
                "是否BT": row["is_bt"],
                "销售额": round(float(row["sales"] or 0), 2),
                "销量": round(float(row["amount"] or 0), 2),
                "ASP": round(float(row["asp"] or 0), 2),
                "缺损字段": "、".join(missing_labels),
                "缺损字段数": len(missing_labels),
                "缺损标准字段名": ",".join(missing_fields),
                "原始胶体大类": row["color_gel_category_old"],
                "原始胶体细分": row["color_gel_category_class"],
                "标准胶体类型": row["s04_segment_name"],
                "原始一色一印": row["color_gel_one_color_one_impression"],
                "标准瓶身工艺": row["s05_bottle_craft_standard"],
                "原始HEMA Free": row["color_gel_is_hema_free"],
                "标准HEMA状态": row["s05_compliance_standard"],
                "原始颜色支数": row["color_gel_quantity"],
                "标准颜色支数": row["s05_color_count_standard"],
                "原始颜色族": row["color_gel_color"],
                "标准颜色族": row["s05_color_family_standard"],
                "标题": row["title"],
                "Amazon链接": row["product_url"],
                "图片链接": row["image_url"],
            }
        )

    detail.sort(key=lambda item: (int(item["缺损字段数"]), float(item["销售额"])), reverse=True)

    source_missing_detail = [
        {
            "报告月份": month,
            "ASIN": row["asin"],
            "品牌": row["brand"],
            "是否BT": row["is_bt"],
            "销售额": round(float(row["sales"] or 0), 2),
            "销量": round(float(row["amount"] or 0), 2),
            "ASP": round(float(row["asp"] or 0), 2),
            "缺口原因": "利润表/官方BT数据有销售记录，但产品属性底表和市占底表没有该ASIN",
            "标题": row["title"],
            "Amazon链接": row["product_url"],
        }
        for row in source_missing_rows
    ]

    summary_csv = OUT_DIR / f"color_gel_attribute_missing_summary_{month}.csv"
    detail_csv = OUT_DIR / f"color_gel_attribute_missing_asin_detail_{month}.csv"
    source_missing_csv = OUT_DIR / f"color_gel_attribute_source_missing_asins_{month}.csv"
    summary_json = OUT_DIR / f"color_gel_attribute_missing_summary_{month}.json"
    workbook_path = OUT_DIR / f"color_gel_attribute_missing_product_fill_{month}.xlsx"

    summary_csv = write_csv(summary_csv, summary)
    detail_csv = write_csv(detail_csv, detail)
    source_missing_csv = write_csv(source_missing_csv, source_missing_detail)
    workbook_sheets = {
        "缺损汇总": summary,
        "BT自有缺损": bt_summary,
        "ASIN补充清单": detail,
        "底表缺失ASIN": source_missing_detail,
        "TOP30优先补充": detail[:30],
    }
    try:
        write_xlsx(workbook_path, workbook_sheets)
    except PermissionError:
        suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
        workbook_path = OUT_DIR / f"color_gel_attribute_missing_product_fill_{month}_{suffix}.xlsx"
        write_xlsx(workbook_path, workbook_sheets)
    summary_json.write_text(
        json.dumps(
            {
                "month": month,
                "tagging_filter": f"amount >= {MIN_TAGGING_AMOUNT}",
                "raw_asins": len({row["asin"] for row in raw_rows}),
                "low_amount_filtered_asins": len({row["asin"] for row in low_amount_rows}),
                "low_amount_filtered_sales": round(sum(float(row["sales"] or 0) for row in low_amount_rows), 2),
                "source_missing_asins": len({row["asin"] for row in source_missing_rows}),
                "source_missing_sales": round(sum(float(row["sales"] or 0) for row in source_missing_rows), 2),
                "summary": summary,
                "bt_summary": bt_summary,
                "source_missing_asins_detail": source_missing_detail,
                "top_missing_asins": detail[:30],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return {
        "month": month,
        "tagging_filter": f"amount >= {MIN_TAGGING_AMOUNT}",
        "raw_asins": len({row["asin"] for row in raw_rows}),
        "low_amount_filtered_asins": len({row["asin"] for row in low_amount_rows}),
        "low_amount_filtered_sales": round(sum(float(row["sales"] or 0) for row in low_amount_rows), 2),
        "source_missing_asins": len({row["asin"] for row in source_missing_rows}),
        "source_missing_sales": round(sum(float(row["sales"] or 0) for row in source_missing_rows), 2),
        "total_asins": total_asins,
        "total_sales": round(total_sales, 2),
        "missing_any_asins": len({row["ASIN"] for row in detail}),
        "missing_any_sales": round(sum(float(row["销售额"]) for row in detail), 2),
        "summary_csv": str(summary_csv),
        "detail_csv": str(detail_csv),
        "source_missing_csv": str(source_missing_csv),
        "summary_json": str(summary_json),
        "workbook": str(workbook_path),
        "summary": summary,
        "bt_summary": bt_summary,
        "top10": detail[:10],
    }


def main() -> int:
    month = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MONTH
    print(json.dumps(export_missing(month), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
