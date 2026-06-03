from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
OUT_DIR = ROOT / "exports"
SOURCE_DATE = "彩胶"


FIELD_NAME_MAP = {
    "s04": "胶体类型",
    "price_range": "价格段",
    "color_family": "颜色族",
    "compliance_safety": "HEMA状态",
    "bottle_craft": "瓶身工艺",
    "color_count": "颜色支数",
    "gel_type": "横切胶体类型",
    "missing_competition_attribute": "市占属性源缺失",
}


HEADERS = [
    "报告月份",
    "ASIN",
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
    "标准价格段",
    "原始胶体大类",
    "原始胶体细分",
    "标准胶体类型",
    "横切胶体类型",
    "原始颜色族",
    "标准颜色族",
    "原始颜色支数",
    "标准颜色支数",
    "原始HEMA Free",
    "标准HEMA状态",
    "HEMA状态来源状态",
    "原始一色一印",
    "标准瓶身工艺",
    "缺损字段",
    "缺损字段数",
    "缺损字段代码",
    "运营渠道利润",
    "运营渠道利润率(%)",
    "广告/推广费",
    "FBA尾程物流费",
    "头程物流费",
    "产品成本",
    "退货数",
    "标题",
    "Amazon链接",
    "图片链接",
]


FIELD_DESC = [
    ["报告月份", "s_date", "报告主月份"],
    ["ASIN", "asin", "Amazon ASIN"],
    ["品牌", "brand", "修复后品牌"],
    ["原始品牌", "brand_raw", "原始品牌字段"],
    ["是否BT", "is_bt", "1=BT自有品牌"],
    ["销售额", "sales", "市占表修正后销售额；BT使用官方利润表反向修正口径"],
    ["销量", "amount", "市占表修正后销量；BT使用官方利润表反向修正口径"],
    ["ASP", "asp", "sales / amount"],
    ["标准胶体类型", "s04_segment_name", "主属胶体细分"],
    ["横切胶体类型", "s05_gel_type_standard", "横切维度胶体类型"],
    ["标准价格段", "s05_price_band_standard", "按价格/ASP归入AMZ标准价格段"],
    ["标准颜色族", "s05_color_family_standard", "来自 color_gel_color 标准化"],
    ["标准颜色支数", "s05_color_count_standard", "按新版支数桶收敛：1/2/6/20/24/25/32/36/39/55 保留精确值，其余按区间归并"],
    ["标准HEMA状态", "s05_compliance_standard", "当前仅有 HEMA Free，TPO缺失"],
    ["标准瓶身工艺", "s05_bottle_craft_standard", "一色一印/普通瓶身"],
    ["缺损字段", "standard_missing_fields", "标准化后仍缺失的字段，已翻译为中文"],
]


def to_float(value: object) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def missing_cn(value: object) -> str:
    if not value:
        return ""
    parts = [part.strip() for part in str(value).split(",") if part.strip()]
    return "、".join(FIELD_NAME_MAP.get(part, part) for part in parts)


def missing_count(value: object) -> int:
    if not value:
        return 0
    return len([part for part in str(value).split(",") if part.strip()])


def build_rows(month: str) -> list[dict[str, object]]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT *
        FROM mid_color_gel_standardized_asin_monthly
        WHERE s_date = ? AND source_date = ?
        ORDER BY sales DESC, amount DESC, asin
        """,
        (month, SOURCE_DATE),
    ).fetchall()
    conn.close()

    output: list[dict[str, object]] = []
    for row in rows:
        amount = to_float(row["amount"])
        std_missing = row["standard_missing_fields"] or ""
        in_scope = "是" if amount >= 50 else "否"
        output.append(
            {
                "报告月份": row["s_date"],
                "ASIN": row["asin"],
                "品牌": row["brand"],
                "原始品牌": row["brand_raw"],
                "是否BT": int(row["is_bt"] or 0),
                "是否进入业务打标范围": in_scope,
                "过滤原因": "" if in_scope == "是" else "销量<50，业务不打标",
                "销售额": round(to_float(row["sales"]), 2),
                "销量": round(amount, 2),
                "ASP": round(to_float(row["asp"]), 2),
                "价格": round(to_float(row["price"]), 2),
                "原始价格段": row["price_range_raw"],
                "清洗价格段": row["price_range_clean"],
                "标准价格段": row["s05_price_band_standard"],
                "原始胶体大类": row["color_gel_category_old"],
                "原始胶体细分": row["color_gel_category_class"],
                "标准胶体类型": row["s04_segment_name"],
                "横切胶体类型": row["s05_gel_type_standard"],
                "原始颜色族": row["color_gel_color"],
                "标准颜色族": row["s05_color_family_standard"],
                "原始颜色支数": row["color_gel_quantity"],
                "标准颜色支数": row["s05_color_count_standard"],
                "原始HEMA Free": row["color_gel_is_hema_free"],
                "标准HEMA状态": row["s05_compliance_standard"],
                "HEMA状态来源状态": row["s05_compliance_status"],
                "原始一色一印": row["color_gel_one_color_one_impression"],
                "标准瓶身工艺": row["s05_bottle_craft_standard"],
                "缺损字段": missing_cn(std_missing),
                "缺损字段数": missing_count(std_missing),
                "缺损字段代码": std_missing,
                "运营渠道利润": round(to_float(row["operation_bonus_profit"]), 2),
                "运营渠道利润率(%)": round(to_float(row["operation_bonus_rate"]), 2)
                if row["operation_bonus_rate"] is not None
                else "",
                "广告/推广费": round(to_float(row["ad_total_fee"]), 2),
                "FBA尾程物流费": round(to_float(row["logistics_fba_fee"]), 2),
                "头程物流费": round(to_float(row["logistics_inbound_fee"]), 2),
                "产品成本": round(to_float(row["purchase_cost"]), 2),
                "退货数": round(to_float(row["return_count"]), 2),
                "标题": row["title"],
                "Amazon链接": row["product_url"],
                "图片链接": row["image_url"],
            }
        )
    return output


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(path: Path, rows: list[dict[str, object]], summary: dict[str, object]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "全量ASIN属性"

    def write_sheet(sheet, data: list[dict[str, object]]) -> None:
        sheet.append(HEADERS)
        for item in data:
            sheet.append([item.get(header, "") for header in HEADERS])
        header_fill = PatternFill("solid", fgColor="F7E6EE")
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        widths = [
            12,
            14,
            18,
            18,
            8,
            18,
            22,
            14,
            12,
            10,
            10,
            14,
            14,
            14,
            16,
            16,
            16,
            16,
            16,
            16,
            14,
            14,
            14,
            18,
            18,
            14,
            16,
            24,
            12,
            24,
            14,
            18,
            14,
            16,
            14,
            14,
            12,
            60,
            34,
            34,
        ]
        for index, width in enumerate(widths, start=1):
            sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = width

    write_sheet(ws, rows)

    scoped_rows = [row for row in rows if row["是否进入业务打标范围"] == "是"]
    ws2 = wb.create_sheet("业务打标范围")
    write_sheet(ws2, scoped_rows)

    ws3 = wb.create_sheet("字段说明")
    ws3.append(["中文字段", "数据库字段/计算字段", "说明"])
    for item in FIELD_DESC:
        ws3.append(item)
    for cell in ws3[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="F7E6EE")
    ws3.freeze_panes = "A2"
    ws3.column_dimensions["A"].width = 24
    ws3.column_dimensions["B"].width = 34
    ws3.column_dimensions["C"].width = 80

    ws4 = wb.create_sheet("导出摘要")
    for key, value in summary.items():
        ws4.append([key, value])
    ws4.column_dimensions["A"].width = 34
    ws4.column_dimensions["B"].width = 90

    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default="2026-04")
    args = parser.parse_args()

    OUT_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = OUT_DIR / f"color_gel_asin_product_attribute_full_{args.month}_{timestamp}"
    csv_path = base.with_suffix(".csv")
    xlsx_path = base.with_suffix(".xlsx")

    rows = build_rows(args.month)
    summary: dict[str, object] = {
        "报告月份": args.month,
        "全量ASIN数": len(rows),
        "业务打标范围ASIN数_销量>=50": sum(1 for row in rows if row["是否进入业务打标范围"] == "是"),
        "低销量过滤ASIN数_销量<50": sum(1 for row in rows if row["是否进入业务打标范围"] == "否"),
        "任一字段缺损ASIN数_业务打标范围内": sum(
            1
            for row in rows
            if row["是否进入业务打标范围"] == "是" and int(row["缺损字段数"]) > 0
        ),
        "BT_ASIN数": sum(1 for row in rows if row["是否BT"] == 1),
        "导出CSV": str(csv_path),
        "导出XLSX": str(xlsx_path),
    }
    write_csv(csv_path, rows)
    try:
        write_xlsx(xlsx_path, rows, summary)
    except Exception as exc:
        summary["Excel导出异常"] = str(exc)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
