import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


NUMERIC_COLUMNS = [
    "实际订单量（含样品）",
    "订单量（不含样品）",
    "FBA库存",
    "FBA在途",
    "FBA90+",
    "国内库存",
    "国内90+",
    "3月缺货率",
    "4月缺货率",
    "5月缺货率",
    "订单数量",
    "FBA90+占比",
    "国内90+占比",
    "FBA冗余个数",
    "国内冗余个数",
    "3月缺货",
    "4月缺货",
    "5月缺货",
    "首批没发完",
]

DATE_COLUMNS = [
    "实际提货时间",
    "PMC下单时间",
    "工程师预估交期",
    "PMC预计交期",
    "预计上架时间\n（数据来源：项目管理系统）",
]


def to_number(series):
    return pd.to_numeric(series, errors="coerce").fillna(0)


def clean_scalar(value):
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return "" if pd.isna(value) else value.strftime("%Y-%m-%d")
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, float):
        return None if not np.isfinite(value) else value
    if pd.isna(value):
        return None
    return value


def records_from_df(df):
    records = []
    for row in df.to_dict(orient="records"):
        records.append({str(k): clean_scalar(v) for k, v in row.items()})
    return records


def pct(numerator, denominator):
    if denominator == 0:
        return 0.0
    return float(numerator) / float(denominator)


def pct_text(value):
    return f"{value:.1%}"


def int_text(value):
    return f"{int(round(value)):,}"


def normalize_text(series):
    return series.fillna("").astype(str).str.strip()


def action_for_row(row):
    actions = []
    if row["FBA冗余风险"]:
        actions.append("清理FBA冗余/暂停补货")
    if row["国内冗余风险"]:
        actions.append("国内库存调拨或清仓")
    if row["结构性错配"]:
        actions.append("同时排查缺货与滞销SKU错配")
    elif row["缺货风险"]:
        actions.append("补货与排产优先")
    if row["新品标记"] and row["首批未发完"]:
        actions.append("推进首批发运闭环")
    if row["排期超时"]:
        actions.append("跟进PMC交期")
    if not actions:
        actions.append("维持观察")
    return "；".join(actions)


def issue_flags_for_row(row):
    flags = []
    if row["FBA冗余风险"]:
        flags.append("FBA冗余")
    if row["国内冗余风险"]:
        flags.append("国内冗余")
    if row["FBA90+"] > 0:
        flags.append("FBA90+")
    if row["国内90+"] > 0:
        flags.append("国内90+")
    if row["缺货风险"]:
        flags.append("缺货")
    if row["首批未发完"]:
        flags.append("首批未发完")
    if row["排期超时"]:
        flags.append("排期超时")
    return "、".join(flags) if flags else "无"


def risk_level(score):
    if score >= 6:
        return "高"
    if score >= 3:
        return "中"
    if score >= 1:
        return "低"
    return "观察"


def summarize_by(df, group_col, limit=None):
    grouped = df.groupby(group_col, dropna=False).agg(
        SKU数=("平台SKU", "count"),
        独立SKU数=("平台SKU", "nunique"),
        新品SKU数=("新品标记", "sum"),
        返单SKU数=("返单标记", "sum"),
        FBA库存=("FBA库存", "sum"),
        FBA在途=("FBA在途", "sum"),
        FBA90加库存=("FBA90+", "sum"),
        国内库存=("国内库存", "sum"),
        国内90加库存=("国内90+", "sum"),
        FBA冗余SKU数=("FBA冗余风险", "sum"),
        国内冗余SKU数=("国内冗余风险", "sum"),
        缺货SKU数=("缺货风险", "sum"),
        五月缺货SKU数=("5月缺货", "sum"),
        首批未发完SKU数=("首批未发完", "sum"),
        排期超时SKU数=("排期超时", "sum"),
        风险SKU数=("有风险", "sum"),
        平均风险分=("风险分", "mean"),
        最高风险分=("风险分", "max"),
    )
    grouped = grouped.reset_index().rename(columns={group_col: group_col})
    grouped["FBA90+占比"] = grouped.apply(lambda r: pct(r["FBA90加库存"], r["FBA库存"]), axis=1)
    grouped["国内90+占比"] = grouped.apply(lambda r: pct(r["国内90加库存"], r["国内库存"]), axis=1)
    grouped["风险SKU占比"] = grouped.apply(lambda r: pct(r["风险SKU数"], r["SKU数"]), axis=1)
    grouped["新品占比"] = grouped.apply(lambda r: pct(r["新品SKU数"], r["SKU数"]), axis=1)
    grouped["综合优先级"] = grouped.apply(lambda r: risk_level(r["平均风险分"]), axis=1)
    grouped = grouped.sort_values(
        ["风险SKU数", "FBA90加库存", "国内90加库存", "SKU数"],
        ascending=[False, False, False, False],
    )
    if limit:
        grouped = grouped.head(limit)
    return grouped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df = pd.read_excel(input_path, sheet_name="新品总表")
    df.columns = [str(col) for col in df.columns]

    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = to_number(df[col])

    for col in DATE_COLUMNS:
        if col in df.columns:
            parsed = pd.to_datetime(df[col], errors="coerce")
            df[col] = parsed.dt.strftime("%Y-%m-%d").fillna("")

    text_columns = [
        "平台SKU",
        "渠道",
        "产品等级",
        "一级品线",
        "品线明细",
        "产品季节性",
        "是否新品",
        "是否返单",
        "是否超时-按PMC预计",
        "委外订单号",
        "委外订单行号",
    ]
    for col in text_columns:
        if col in df.columns:
            df[col] = normalize_text(df[col])

    df["新品标记"] = df["是否新品"].eq("是")
    df["返单标记"] = df["是否返单"].eq("是")
    df["首批未发完"] = df["首批没发完"].gt(0)
    df["排期超时"] = df["是否超时-按PMC预计"].eq("超时")
    df["FBA冗余风险"] = df["FBA冗余个数"].gt(0)
    df["国内冗余风险"] = df["国内冗余个数"].gt(0)
    df["缺货月数"] = df[["3月缺货", "4月缺货", "5月缺货"]].gt(0).sum(axis=1)
    df["缺货风险"] = df["缺货月数"].gt(0)
    df["连续缺货"] = df["缺货月数"].ge(2)
    df["总库存"] = df["FBA库存"] + df["FBA在途"] + df["国内库存"]
    df["总90+库存"] = df["FBA90+"] + df["国内90+"]
    df["结构性错配"] = (df["缺货风险"]) & (df["FBA冗余风险"] | df["国内冗余风险"] | df["总90+库存"].gt(0))
    df["有风险"] = (
        df["FBA冗余风险"]
        | df["国内冗余风险"]
        | df["缺货风险"]
        | df["首批未发完"]
        | df["排期超时"]
        | df["总90+库存"].gt(0)
    )
    df["风险分"] = (
        df["FBA冗余风险"].astype(int) * 2
        + df["国内冗余风险"].astype(int) * 2
        + df["缺货风险"].astype(int) * 2
        + df["连续缺货"].astype(int)
        + df["首批未发完"].astype(int)
        + df["排期超时"].astype(int)
        + df["结构性错配"].astype(int)
        + df["总90+库存"].gt(0).astype(int)
    )
    df["风险等级"] = df["风险分"].map(risk_level)
    df["问题标签"] = df.apply(issue_flags_for_row, axis=1)
    df["建议动作"] = df.apply(action_for_row, axis=1)

    total_rows = int(len(df))
    distinct_skus = int(df["平台SKU"].nunique())
    fba_stock = float(df["FBA库存"].sum())
    fba_aged = float(df["FBA90+"].sum())
    cn_stock = float(df["国内库存"].sum())
    cn_aged = float(df["国内90+"].sum())

    kpis = [
        {"指标": "SKU行数", "数值": total_rows, "补充": f"独立SKU {distinct_skus:,}"},
        {"指标": "新品SKU数", "数值": int(df["新品标记"].sum()), "补充": pct_text(pct(df["新品标记"].sum(), total_rows))},
        {"指标": "返单SKU数", "数值": int(df["返单标记"].sum()), "补充": pct_text(pct(df["返单标记"].sum(), total_rows))},
        {"指标": "FBA库存", "数值": int(fba_stock), "补充": f"在途 {int_text(df['FBA在途'].sum())}"},
        {"指标": "FBA90+库存", "数值": int(fba_aged), "补充": pct_text(pct(fba_aged, fba_stock))},
        {"指标": "国内库存", "数值": int(cn_stock), "补充": f"90+占比 {pct_text(pct(cn_aged, cn_stock))}"},
        {"指标": "FBA冗余SKU数", "数值": int(df["FBA冗余风险"].sum()), "补充": pct_text(pct(df["FBA冗余风险"].sum(), total_rows))},
        {"指标": "国内冗余SKU数", "数值": int(df["国内冗余风险"].sum()), "补充": pct_text(pct(df["国内冗余风险"].sum(), total_rows))},
        {"指标": "任意月份缺货SKU数", "数值": int(df["缺货风险"].sum()), "补充": pct_text(pct(df["缺货风险"].sum(), total_rows))},
        {"指标": "5月缺货SKU数", "数值": int(df["5月缺货"].gt(0).sum()), "补充": pct_text(pct(df["5月缺货"].gt(0).sum(), total_rows))},
        {"指标": "首批未发完SKU数", "数值": int(df["首批未发完"].sum()), "补充": pct_text(pct(df["首批未发完"].sum(), total_rows))},
        {"指标": "排期超时SKU数", "数值": int(df["排期超时"].sum()), "补充": pct_text(pct(df["排期超时"].sum(), total_rows))},
    ]

    monthly_stockout = []
    for month, flag_col, rate_col in [
        ("3月", "3月缺货", "3月缺货率"),
        ("4月", "4月缺货", "4月缺货率"),
        ("5月", "5月缺货", "5月缺货率"),
    ]:
        count = int(df[flag_col].gt(0).sum())
        monthly_stockout.append(
            {
                "月份": month,
                "缺货SKU数": count,
                "缺货SKU占比": pct(count, total_rows),
                "平均缺货率": float(df[rate_col].mean()),
                "最高缺货率": float(df[rate_col].max()),
            }
        )

    risk_breakdown = [
        {"风险项": "FBA冗余", "SKU数": int(df["FBA冗余风险"].sum()), "占比": pct(df["FBA冗余风险"].sum(), total_rows)},
        {"风险项": "国内冗余", "SKU数": int(df["国内冗余风险"].sum()), "占比": pct(df["国内冗余风险"].sum(), total_rows)},
        {"风险项": "FBA90+", "SKU数": int(df["FBA90+"].gt(0).sum()), "占比": pct(df["FBA90+"].gt(0).sum(), total_rows)},
        {"风险项": "国内90+", "SKU数": int(df["国内90+"].gt(0).sum()), "占比": pct(df["国内90+"].gt(0).sum(), total_rows)},
        {"风险项": "任意月份缺货", "SKU数": int(df["缺货风险"].sum()), "占比": pct(df["缺货风险"].sum(), total_rows)},
        {"风险项": "连续缺货", "SKU数": int(df["连续缺货"].sum()), "占比": pct(df["连续缺货"].sum(), total_rows)},
        {"风险项": "首批未发完", "SKU数": int(df["首批未发完"].sum()), "占比": pct(df["首批未发完"].sum(), total_rows)},
        {"风险项": "排期超时", "SKU数": int(df["排期超时"].sum()), "占比": pct(df["排期超时"].sum(), total_rows)},
        {"风险项": "结构性错配", "SKU数": int(df["结构性错配"].sum()), "占比": pct(df["结构性错配"].sum(), total_rows)},
    ]

    risk_level_counts = (
        df["风险等级"]
        .value_counts()
        .reindex(["高", "中", "低", "观察"], fill_value=0)
        .reset_index()
    )
    risk_level_counts.columns = ["风险等级", "SKU数"]
    risk_level_counts["占比"] = risk_level_counts["SKU数"].apply(lambda value: pct(value, total_rows))

    by_line = summarize_by(df, "一级品线")
    by_detail = summarize_by(df, "品线明细", limit=60)
    by_grade = summarize_by(df, "产品等级")
    by_season = summarize_by(df, "产品季节性")

    top_fba_redundant_lines = by_line.sort_values(["FBA冗余SKU数", "FBA90加库存"], ascending=[False, False]).head(5)
    top_stockout_lines = by_line.sort_values(["缺货SKU数", "五月缺货SKU数"], ascending=[False, False]).head(5)
    top_aged_lines = by_line.assign(总90加库存=by_line["FBA90加库存"] + by_line["国内90加库存"]).sort_values(
        ["总90加库存", "风险SKU数"], ascending=[False, False]
    ).head(10)

    insights = [
        f"源表共 {total_rows:,} 行、{distinct_skus:,} 个独立SKU；新品SKU {int(df['新品标记'].sum()):,} 个，占 {pct_text(pct(df['新品标记'].sum(), total_rows))}。",
        f"FBA库存 {int_text(fba_stock)}，其中 FBA90+ {int_text(fba_aged)}，加权占比 {pct_text(pct(fba_aged, fba_stock))}；国内库存 {int_text(cn_stock)}，国内90+ {int_text(cn_aged)}。",
        f"FBA冗余SKU {int(df['FBA冗余风险'].sum()):,} 个，国内冗余SKU {int(df['国内冗余风险'].sum()):,} 个；FBA冗余主要集中在 {', '.join(top_fba_redundant_lines['一级品线'].astype(str).head(3).tolist())}。",
        f"任意月份缺货SKU {int(df['缺货风险'].sum()):,} 个，5月缺货SKU {int(df['5月缺货'].gt(0).sum()):,} 个；缺货问题较集中的品线为 {', '.join(top_stockout_lines['一级品线'].astype(str).head(3).tolist())}。",
        f"首批未发完SKU {int(df['首批未发完'].sum()):,} 个，排期超时SKU {int(df['排期超时'].sum()):,} 个；建议优先处理高风险SKU清单中的冗余、缺货与首批履约交叉项。",
    ]

    detail_columns = [
        "平台SKU",
        "渠道",
        "产品等级",
        "一级品线",
        "品线明细",
        "产品季节性",
        "是否新品",
        "FBA库存",
        "FBA在途",
        "FBA90+",
        "FBA90+占比",
        "国内库存",
        "国内90+",
        "国内90+占比",
        "FBA冗余个数",
        "国内冗余个数",
        "3月缺货率",
        "4月缺货率",
        "5月缺货率",
        "缺货月数",
        "订单数量",
        "是否返单",
        "首批没发完",
        "是否超时-按PMC预计",
        "总库存",
        "总90+库存",
        "风险分",
        "风险等级",
        "问题标签",
        "建议动作",
    ]
    risk_rows = df[df["有风险"]].sort_values(
        ["风险分", "总90+库存", "总库存", "5月缺货率"],
        ascending=[False, False, False, False],
    )
    new_rows = df[df["新品标记"] & df["有风险"]].sort_values(
        ["风险分", "首批未发完", "总90+库存", "总库存"],
        ascending=[False, False, False, False],
    )

    source_columns = list(df.columns[:37])

    output = {
        "source_file": str(input_path),
        "sheet_name": "新品总表",
        "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "kpis": kpis,
        "insights": [{"序号": i + 1, "结论": text} for i, text in enumerate(insights)],
        "monthly_stockout": monthly_stockout,
        "risk_breakdown": risk_breakdown,
        "risk_level_counts": records_from_df(risk_level_counts),
        "by_line": records_from_df(by_line),
        "by_detail": records_from_df(by_detail),
        "by_grade": records_from_df(by_grade),
        "by_season": records_from_df(by_season),
        "top_aged_lines": records_from_df(top_aged_lines[["一级品线", "总90加库存", "FBA90加库存", "国内90加库存", "风险SKU数"]]),
        "risk_rows": records_from_df(risk_rows[detail_columns]),
        "new_product_rows": records_from_df(new_rows[detail_columns]),
        "source_headers": source_columns,
        "source_rows": records_from_df(df[source_columns]),
        "calculated_source_headers": [
            "总库存",
            "总90+库存",
            "缺货月数",
            "任意缺货",
            "风险分",
            "风险等级",
            "建议动作",
        ],
        "source_profile": {
            "行数": total_rows,
            "列数": int(len(source_columns)),
            "独立SKU数": distinct_skus,
            "空白是否新品": int(normalize_text(df["是否新品"]).eq("").sum()),
            "空白产品等级": int(normalize_text(df["产品等级"]).eq("").sum()),
        },
    }

    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
