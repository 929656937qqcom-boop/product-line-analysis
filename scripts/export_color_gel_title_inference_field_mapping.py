from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "exports"
AS_OF_MONTH = "2026-04"


ROWS = [
    {
        "展示字段": "报告月份",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.s_date",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df / dws.dws_profit_month_realtime_report_di",
        "上游数据库字段": "s_date / statistical_time",
        "字段类型": "数据库字段",
        "计算口径/说明": "报告月份。竞品来自市占销售表 s_date；BT 官方利润表按 statistical_time 截取 YYYY-MM。",
    },
    {
        "展示字段": "ASIN",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.asin",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df / dws.dws_profit_month_realtime_report_di",
        "上游数据库字段": "asin",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品 ASIN；后续 Amazon 链接也按该字段拼接。",
    },
    {
        "展示字段": "品牌",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.brand",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df / dws.dws_profit_month_realtime_report_di",
        "上游数据库字段": "brand / firstType + BT 固定品牌兜底",
        "字段类型": "数据库字段+修复字段",
        "计算口径/说明": "竞品沿用市占表品牌并经过缺失品牌修复；BT 官方利润表补入行默认品牌为 Beetles Gel Polish。",
    },
    {
        "展示字段": "原始品牌",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.brand_raw",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df",
        "上游数据库字段": "brand",
        "字段类型": "数据库字段",
        "计算口径/说明": "品牌修复前的原始品牌值；用于核对品牌缺失或修复逻辑。",
    },
    {
        "展示字段": "是否BT",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.is_bt",
        "上游数据库表": "脚本派生",
        "上游数据库字段": "brand / dws_profit 行",
        "字段类型": "派生字段",
        "计算口径/说明": "品牌名命中 BT 品牌或来自 BT 官方利润表则为 1，否则为 0。",
    },
    {
        "展示字段": "销售额",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.sales",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df / dws.dws_profit_month_realtime_report_di",
        "上游数据库字段": "sales_from_by / sales_revenue",
        "字段类型": "数据库字段+修正字段",
        "计算口径/说明": "竞品/大盘来自市占销售额并按 BT 官方利润表反向系数修正；BT 自身直接使用利润表 sales_revenue。",
    },
    {
        "展示字段": "销量",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.amount",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df / dws.dws_profit_month_realtime_report_di",
        "上游数据库字段": "amount_from_by / sales_volume",
        "字段类型": "数据库字段+修正字段",
        "计算口径/说明": "竞品/大盘来自市占销量并按 BT 官方利润表反向系数修正；BT 自身直接使用利润表 sales_volume。",
    },
    {
        "展示字段": "ASP",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.asp",
        "上游数据库表": "dws.dws_pro_competition_product_sales_info_basic_df / dws.dws_profit_month_realtime_report_di",
        "上游数据库字段": "asp_from_by / sales_revenue ÷ sales_volume",
        "字段类型": "派生字段",
        "计算口径/说明": "修正后销售额 ÷ 修正后销量；BT 官方行按 sales_revenue ÷ sales_volume。",
    },
    {
        "展示字段": "缺损字段",
        "本地表/脚本字段": "export_color_gel_attribute_missing.py: missing_labels",
        "上游数据库表": "脚本派生",
        "上游数据库字段": "s04_segment_name, s05_bottle_craft_standard, s05_compliance_standard, s05_color_count_standard, s05_color_family_standard",
        "字段类型": "派生字段",
        "计算口径/说明": "上述标准字段为 NULL、空值或未映射/待确认时，输出对应中文字段名。",
    },
    {
        "展示字段": "缺损字段数",
        "本地表/脚本字段": "export_color_gel_attribute_missing.py: len(missing_labels)",
        "上游数据库表": "脚本派生",
        "上游数据库字段": "同“缺损字段”",
        "字段类型": "派生字段",
        "计算口径/说明": "当前 ASIN 需要业务补充的标准字段个数。",
    },
    {
        "展示字段": "缺损标准字段名",
        "本地表/脚本字段": "export_color_gel_attribute_missing.py: missing_fields",
        "上游数据库表": "脚本派生",
        "上游数据库字段": "同“缺损字段”",
        "字段类型": "派生字段",
        "计算口径/说明": "当前缺损字段对应的数据库标准字段名，便于回填追溯。",
    },
    {
        "展示字段": "原始胶体大类",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.color_gel_category_old",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df",
        "上游数据库字段": "color_gel_category_old",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品属性底表原始胶体大类。",
    },
    {
        "展示字段": "原始胶体细分",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.color_gel_category_class",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df",
        "上游数据库字段": "color_gel_category_class",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品属性底表原始胶体细分。",
    },
    {
        "展示字段": "标准胶体类型",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.s04_segment_name",
        "上游数据库表": "脚本标准化",
        "上游数据库字段": "color_gel_category_old + color_gel_category_class",
        "字段类型": "派生字段",
        "计算口径/说明": "按 product_dimension_standard.yaml 的 s04 规则映射为纯色、猫眼、闪粉、螺纹、夜光、温变、透色、混合套组等。",
    },
    {
        "展示字段": "原始一色一印",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.color_gel_one_color_one_impression",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df",
        "上游数据库字段": "color_gel_one_color_one_impression",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品属性底表原始一色一印字段。",
    },
    {
        "展示字段": "标准瓶身工艺",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.s05_bottle_craft_standard",
        "上游数据库表": "脚本标准化",
        "上游数据库字段": "color_gel_one_color_one_impression",
        "字段类型": "派生字段",
        "计算口径/说明": "按配置映射为一色一印、普通瓶身、未映射/待确认。",
    },
    {
        "展示字段": "原始HEMA Free",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.color_gel_is_hema_free",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df",
        "上游数据库字段": "color_gel_is_hema_free",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品属性底表原始 HEMA Free 字段；目前没有 TPO 原始字段。",
    },
    {
        "展示字段": "标准HEMA状态",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.s05_compliance_standard",
        "上游数据库表": "脚本标准化",
        "上游数据库字段": "color_gel_is_hema_free",
        "字段类型": "派生字段",
        "计算口径/说明": "是 -> 无HEMA / TPO缺失；否 -> 含HEMA / TPO缺失；空值 -> 未映射/待确认。",
    },
    {
        "展示字段": "原始颜色支数",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.color_gel_quantity",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df",
        "上游数据库字段": "color_gel_quantity",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品属性底表原始颜色支数。",
    },
    {
        "展示字段": "标准颜色支数",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.s05_color_count_standard",
        "上游数据库表": "脚本标准化",
        "上游数据库字段": "color_gel_quantity",
        "字段类型": "派生字段",
        "计算口径/说明": "仅保留配置标准枚举内的颜色支数；非标准枚举进入未映射/待确认。",
    },
    {
        "展示字段": "原始颜色族",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.color_gel_color",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df",
        "上游数据库字段": "color_gel_color",
        "字段类型": "数据库字段",
        "计算口径/说明": "产品属性底表原始颜色族。",
    },
    {
        "展示字段": "标准颜色族",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.s05_color_family_standard",
        "上游数据库表": "脚本标准化",
        "上游数据库字段": "color_gel_color",
        "字段类型": "派生字段",
        "计算口径/说明": "仅保留配置标准枚举内的颜色族；非标准枚举进入未映射/待确认。",
    },
    {
        "展示字段": "标题",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.title",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df / dws.dws_pro_competition_product_sales_info_basic_df",
        "上游数据库字段": "title",
        "字段类型": "数据库字段",
        "计算口径/说明": "优先产品属性表标题，缺失时取销售表标题。",
    },
    {
        "展示字段": "Amazon链接",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.product_url",
        "上游数据库表": "脚本派生",
        "上游数据库字段": "asin",
        "字段类型": "派生字段",
        "计算口径/说明": "https://www.amazon.com/dp/ + ASIN。",
    },
    {
        "展示字段": "图片链接",
        "本地表/脚本字段": "mid_color_gel_standardized_asin_monthly.image_url",
        "上游数据库表": "dws.dws_pro_competition_product_info_basic_df / dws.dws_pro_competition_product_sales_info_basic_df",
        "上游数据库字段": "image_url",
        "字段类型": "数据库字段",
        "计算口径/说明": "优先产品属性表主图，缺失时取销售表主图。",
    },
]

INFERENCE_ROWS = [
    ("标题可提炼字段", "标题 + 缺损标准字段名", "标题规则命中且该标准字段当前缺损时输出字段名。"),
    ("标题提炼结论", "标题可提炼字段 + 缺损字段数", "全部缺损字段可提炼为“标题可完全预填”；部分可提炼为“标题可部分预填”；否则为“标题暂不可补”。"),
    ("标题推断胶体类型", "标题", "按 cat eye/magnetic、jelly/sheer、glitter/sparkle、thermal、glow 等关键词推断候选胶体类型。"),
    ("胶体类型命中词", "标题", "记录命中的标题关键词规则，便于人工复核。"),
    ("胶体类型置信度", "标题", "单一规则命中为高；多个胶体信号同时命中为需复核。"),
    ("标题推断颜色支数_标准枚举", "标题", "标题中识别到颜色数且落在当前标准枚举内时输出，例如 6色、20色。"),
    ("标题推断颜色支数_原始值", "标题", "标题中识别到的原始颜色数，即使未进入标准枚举也保留，例如 28色、30色、120色。"),
    ("颜色支数命中词", "标题", "记录标题中的 colors/pcs/pieces/pack 命中片段。"),
    ("颜色支数置信度", "标题", "标准枚举内且单一信号为高；不在标准枚举为需扩枚举；多个数字信号为需复核。"),
    ("标题推断颜色族", "标题", "按 pink/nude/white/blue/red/pastel 等颜色词推断候选颜色族；多个颜色词时输出混合或待复核组合。"),
    ("颜色族命中词", "标题", "记录命中的颜色词规则。"),
    ("颜色族置信度", "标题", "单一颜色族或混合色系为高；两个颜色族组合为需复核。"),
    ("标题推断HEMA状态", "标题", "仅标题明确出现 HEMA free/no HEMA/without HEMA 时输出无HEMA / TPO缺失。"),
    ("HEMA命中词", "标题", "记录 HEMA 相关命中词。"),
    ("HEMA置信度", "标题", "标题明确 HEMA free 规则命中时为高。"),
    ("标题推断瓶身工艺", "标题", "仅标题出现 one color one print/one bottle one color 时推断一色一印。"),
    ("瓶身工艺命中词", "标题", "记录瓶身工艺相关命中词。"),
    ("瓶身工艺置信度", "标题", "标题规则命中但仍需业务复核。"),
    ("标题提炼备注", "脚本固定文案", "提示该字段仅为预填候选，需业务确认后回填数据库。"),
]

for display, source_field, note in INFERENCE_ROWS:
    ROWS.append(
        {
            "展示字段": display,
            "本地表/脚本字段": f"export_color_gel_title_inference_readable.py: {display}",
            "上游数据库表": "脚本派生",
            "上游数据库字段": source_field,
            "字段类型": "标题规则派生字段",
            "计算口径/说明": note,
        }
    )


def write_csv(path: Path) -> None:
    columns = ["展示字段", "本地表/脚本字段", "上游数据库表", "上游数据库字段", "字段类型", "计算口径/说明"]
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(ROWS)


def write_xlsx(path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    columns = ["展示字段", "本地表/脚本字段", "上游数据库表", "上游数据库字段", "字段类型", "计算口径/说明"]
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "field_mapping"
    worksheet.append(columns)
    for row in ROWS:
        worksheet.append([row[column] for column in columns])
    header_fill = PatternFill("solid", fgColor="FCE4EC")
    thin = Side(style="thin", color="E5C9D4")
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="24364B")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=thin)
    widths = [22, 58, 62, 58, 22, 90]
    for idx, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(idx)].width = width
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    for row in worksheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    workbook.save(path)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"color_gel_title_inference_field_mapping_{AS_OF_MONTH}.csv"
    xlsx_path = OUT_DIR / f"color_gel_title_inference_field_mapping_{AS_OF_MONTH}.xlsx"
    write_csv(csv_path)
    write_xlsx(xlsx_path)
    print(f"csv={csv_path}")
    print(f"xlsx={xlsx_path}")
    print(f"rows={len(ROWS)}")


if __name__ == "__main__":
    main()
