from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any

from build_bt_analysis_v1_config_driven import load_config


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
OUTPUT_MD = ROOT / "result_field_mapping.md"
OUTPUT_CSV = ROOT / "result_field_mapping.csv"


def add(rows: list[dict[str, str]], section: str, field: str, source: str, logic: str, materialized: str, used_by: str, note: str = "") -> None:
    rows.append(
        {
            "模块": section,
            "字段/指标": field,
            "来源字段/表": source,
            "逻辑/公式": logic,
            "落地位置": materialized,
            "使用位置": used_by,
            "检查备注": note,
        }
    )


def sqlite_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def main() -> int:
    config = load_config()
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    brand_repair = g.get("brand_repair", {})
    rows: list[dict[str, str]] = []

    add(rows, "源表", "raw_info", g["source_tables"]["info"], "SELECT * 全量落本地；保留线上原始字段文本值", "raw_info", "mid_product_master", "只读源表，不做修复")
    add(rows, "源表", "raw_sales", g["source_tables"]["sales"], "SELECT * 全量落本地；保留线上原始字段文本值", "raw_sales", "mid_monthly_sales", "只读源表，不做修复")

    for key, value in core.items():
        add(rows, "核心字段配置", key, value, "由 product_line_config.yaml.global.core_fields 映射", "mid_*", "所有查询")

    for key in ["sales_amount_field", "sales_revenue_field", "asp_field", "price_field", "price_range_field", "country_filter"]:
        add(rows, "全局口径配置", key, str(g[key]), "由 product_line_config.yaml.global 读取，不在 SQL 中硬编码", "mid_monthly_sales", "M1/M2")

    add(rows, "BT 识别", "is_bt", "修复后的 brand", "LOWER(TRIM(brand)) IN ('beetles gel polish','btartbox','btartboxnails')", "mid_product_master, mid_monthly_sales", "bt_sales / bt_amount / bt_avg_asp / bt_asin_count", "BT 判断基于修复后的 brand")
    add(rows, "品牌修复", "brand_raw", core["brand"], "保存源表原始 brand，不参与品牌榜聚合", "mid_product_master, mid_monthly_sales", "修复审计 / HTML 修复明细")
    add(rows, "品牌修复", "brand", f"brand_raw + title；规则数={len(brand_repair.get('rules', []))}", "only_when_brand_missing=true 时，仅 brand_raw 为空才按标题前缀/包含规则修复；否则保留原始 brand", "mid_product_master, mid_monthly_sales", "品牌榜 / Top ASIN / BT 识别", "规则在 product_line_config.yaml.global.brand_repair.rules")

    add(rows, "派生字段", "product_url", "asin", "'https://www.amazon.com/dp/' || asin", "mid_product_master；JSON Top ASIN", "HTML 商品链接")
    add(rows, "派生字段", "price_range_clean", g["price_range_field"], "提取前两个数字，格式化为 [lo,hi)；无法提取返回 NULL", "mid_product_master, mid_monthly_sales", "price_range 维度", "价格段覆盖率不是 100%，报告需提示")

    add(rows, "中间表", "mid_product_master", "raw_info + raw_sales 最新价格段", "每个 ASIN 取最新 s_date；优先 US；附加 brand_raw / brand / is_bt / product_url / price_range_clean", "mid_product_master", "维度聚合、商品信息")
    add(rows, "中间表", "mid_monthly_sales", "raw_sales", "筛 country_code=US；销售额/销量/ASP/价格字段 CAST REAL；附加 brand_raw / brand / is_bt / price_range_clean", "mid_monthly_sales", "事实表、Top ASIN、新 ASIN")
    add(rows, "中间表", "mid_monthly_summary", "mid_monthly_sales LEFT JOIN mid_product_master", "按月 × 品线 × 维度聚合；启用品线维度来自配置；另有 _cross_pl 跨品线汇总", "mid_monthly_summary", "M1/M2")

    summary_fields = {
        "total_sales": "SUM(ms.sales)",
        "bt_sales": "SUM(CASE WHEN ms.is_bt=1 THEN ms.sales ELSE 0 END)",
        "total_amount": "SUM(ms.amount)",
        "bt_amount": "SUM(CASE WHEN ms.is_bt=1 THEN ms.amount ELSE 0 END)",
        "asin_count": "COUNT(DISTINCT ms.asin)",
        "bt_asin_count": "COUNT(DISTINCT CASE WHEN ms.is_bt=1 THEN ms.asin END)",
        "avg_asp": "AVG(CASE WHEN ms.asp > 0 THEN ms.asp END)",
        "bt_avg_asp": "AVG(CASE WHEN ms.is_bt=1 AND ms.asp > 0 THEN ms.asp END)",
    }
    for field, formula in summary_fields.items():
        note = "ASP 为行级简单均值，不按销量加权" if "asp" in field else ""
        add(rows, "聚合字段", field, "mid_monthly_sales", formula, "mid_monthly_summary", "M1/M2", note)

    add(rows, "维度标签", "dimension_name=_total / dimension_value=_all", "配置 summary_labels", "品线整体汇总", "mid_monthly_summary", "M1.2 / M1.3 / M1.4")
    add(rows, "维度标签", "product_line_name=_cross_pl", "配置 summary_labels", "跨品线月度汇总，按 source_date 聚合", "mid_monthly_summary", "M1.1")

    for product_line in config["product_lines"]:
        for dimension in product_line.get("dimensions", []):
            add(
                rows,
                "品线维度配置",
                f"{product_line['name']}.{dimension['name']}",
                f"{dimension['source_table']}.{dimension['source_field']}",
                f"source_date_filter={product_line['source_date_filter']}；enabled={product_line.get('enabled')}",
                "mid_monthly_summary",
                "维度分析 / M3-M5",
            )

    json_map = {
        "M1_1_market_trend": "_cross_pl + _total：每月各 source_date total_sales / total_amount",
        "M1_2_bt_share": "目标品线 _total：total_sales / bt_sales / bt_share_pct / total_amount / bt_amount / bt_amount_share_pct",
        "M1_3_asp_comparison": "目标品线 _total：avg_asp / bt_avg_asp / asp_premium_pct",
        "M1_4_recent_13m": "目标品线 _total：截至 as_of_month 最近 13 个月 total_sales / bt_sales / total_amount / bt_amount",
        "M2_1_top10_brands": "目标品线 brand 维度：最新完整月 Top10 品牌，market_share_pct=品牌销售额/品线 total_sales",
        "M2_2_top10_asins": "目标品线最新完整月 ASIN 按 sales 排序 Top10，带 brand_raw / brand / title / image / product_url",
        "M2_3_brand_asp": "目标品线 brand 维度 Top10 品牌 ASP 对比",
        "M2_4_new_asins": "目标品线最新完整月出现、此前月份未出现的 ASIN Top20",
    }
    for key, logic in json_map.items():
        add(rows, "JSON 输出", key, "mid_monthly_summary / mid_monthly_sales", logic, "m1_m2_results_*.json", "HTML 报告", "当前报告 as_of_month=2026-04")

    calc_map = {
        "bt_share_pct": "bt_sales * 100 / total_sales",
        "bt_amount_share_pct": "bt_amount * 100 / total_amount",
        "asp_premium_pct": "(bt_avg_asp - avg_asp) * 100 / avg_asp",
        "market_share_pct": "brand total_sales * 100 / product-line total_sales",
        "Top10内占比": "ASIN sales * 100 / SUM(Top10 ASIN sales)",
        "环比": "latest month metric vs previous month metric",
        "同比": "latest month metric vs same month previous year",
    }
    for field, formula in calc_map.items():
        add(rows, "展示计算字段", field, "JSON 字段", formula, "HTML 生成脚本", "HTML 报告")

    add(rows, "报告口径", "as_of_month", "脚本参数", "当前使用 2026-04，避免使用未结束的 2026-05", "m1_m2_results_*_asof_2026_04.json", "HTML 报告", "如需更保守可切 2026-03")

    conn = sqlite3.connect(DB_PATH)
    add(rows, "当前数据库字段", "mid_monthly_sales columns", "SQLite PRAGMA", ", ".join(sqlite_columns(conn, "mid_monthly_sales")), "bt_analysis_v1.db", "底表核对")
    add(rows, "当前数据库字段", "mid_monthly_summary columns", "SQLite PRAGMA", ", ".join(sqlite_columns(conn, "mid_monthly_summary")), "bt_analysis_v1.db", "聚合核对")
    conn.close()

    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_lines = [
        "# 结果字段映射与口径检查表",
        "",
        "生成口径：本地 SQLite `bt_analysis_v1.db`；当前 HTML 报告使用 `as_of_month=2026-04`。",
        "",
        "## 重点口径提醒",
        "",
        "- `sales` 是销售额，来自 `sales_from_by`。",
        "- `amount` 是销量，来自 `amount_from_by`。",
        "- `brand_raw` 保留源表原始品牌；`brand` 是修复后品牌，品牌榜和 BT 识别使用修复后字段。",
        "- `avg_asp` / `bt_avg_asp` 是行级 ASP 简单均值，排除 `asp <= 0`，不是销量加权 ASP。",
        "- 当前完整月口径是 `2026-04`，未使用未结束的 `2026-05`。",
        "- `market_share_pct` 的分母是对应品线最新完整月 `total_sales`，不是 Top10 合计。",
        "",
        "## 映射明细",
        "",
        "| 模块 | 字段/指标 | 来源字段/表 | 逻辑/公式 | 落地位置 | 使用位置 | 检查备注 |",
        "|---|---|---|---|---|---|---|",
    ]
    columns = list(rows[0].keys())
    for row in rows:
        md_lines.append("| " + " | ".join(row[col].replace("|", "\\|").replace("\n", " ") for col in columns) + " |")
    OUTPUT_MD.write_text("\n".join(md_lines), encoding="utf-8")

    print(f"wrote {OUTPUT_MD}")
    print(f"wrote {OUTPUT_CSV}")
    print(f"rows={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
