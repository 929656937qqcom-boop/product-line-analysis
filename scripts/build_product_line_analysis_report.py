from __future__ import annotations

import html
import json
import statistics
import sqlite3
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_bt_analysis_v1_config_driven import (  # noqa: E402
    active_analysis_line,
    build_data_quality,
    build_middle_tables,
    load_config,
    quote_sqlite,
    run_m1_m2,
    validate_enabled_config,
)


DB_PATH = ROOT / "bt_analysis_v1.db"


def sqlite_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({quote_sqlite(table_name)})").fetchall()]


def require_tables(conn: sqlite3.Connection, tables: list[str]) -> None:
    existing = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    missing = [table for table in tables if table not in existing]
    if missing:
        raise SystemExit(f"Missing required SQLite tables: {', '.join(missing)}")


def round_json(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2)
    return value


def rows_as_dicts(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    previous = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, args).fetchall()
        return [{key: round_json(row[key]) for key in row.keys()} for row in rows]
    finally:
        conn.row_factory = previous


def scalar(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(sql, args).fetchone()
    return row[0] if row else None


def month_index(month: str) -> int:
    year, month_num = month.split("-")
    return int(year) * 12 + int(month_num) - 1


def index_month(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def shift_month(month: str, offset: int) -> str:
    return index_month(month_index(month) + offset)


def month_range(min_month: str, max_month: str) -> list[str]:
    return [index_month(idx) for idx in range(month_index(min_month), month_index(max_month) + 1)]


def pct(part: Any, whole: Any) -> float | None:
    if whole in (None, 0):
        return None
    return round(float(part or 0) * 100.0 / float(whole), 2)


def fmt_num(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.0f}"


def fmt_pct(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):.2f}%"


def get_context(conn: sqlite3.Connection, config: dict[str, Any], m1_m2: dict[str, Any]) -> dict[str, Any]:
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    pl = active_analysis_line(config)

    months = [
        row[0]
        for row in conn.execute(
            f"""
            SELECT {quote_sqlite(core["s_date"])}
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND dimension_value = ?
            ORDER BY {quote_sqlite(core["s_date"])}
            """,
            (pl["name"], labels["total_dimension"], labels["total_value"]),
        ).fetchall()
    ]
    if not months:
        raise SystemExit(f"No summary rows found for {pl['name']}. Is it enabled in product_line_config.yaml?")

    latest = m1_m2["M2_1_month"]
    latest_idx = months.index(latest)
    previous = months[latest_idx - 1] if latest_idx > 0 else None
    yoy_candidate = shift_month(latest, -12)
    yoy = yoy_candidate if yoy_candidate in months else None

    total_latest = rows_as_dicts(
        conn,
        f"""
        SELECT total_sales, bt_sales, total_amount, bt_amount, asin_count, bt_asin_count,
               avg_asp, bt_avg_asp,
               ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_sales_share_pct,
               ROUND(bt_amount * 100.0 / NULLIF(total_amount, 0), 2) AS bt_amount_share_pct
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND dimension_name = ?
          AND dimension_value = ?
          AND {quote_sqlite(core["s_date"])} = ?
        """,
        (pl["name"], labels["total_dimension"], labels["total_value"], latest),
    )[0]

    return {
        "product_line_name": pl["name"],
        "product_line_display": pl.get("display_name", pl["name"]),
        "source_filter": pl["source_date_filter"],
        "latest_month": latest,
        "previous_month": previous,
        "yoy_month": yoy,
        "months": months,
        "missing_months": sorted(set(month_range(months[0], months[-1])) - set(months)),
        "recent_months": months[-13:],
        "total_latest": total_latest,
    }


def monthly_trend(conn: sqlite3.Connection, config: dict[str, Any], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    rows = rows_as_dicts(
        conn,
        f"""
        SELECT {quote_sqlite(core["s_date"])} AS s_date,
               total_sales,
               bt_sales,
               total_amount,
               bt_amount,
               asin_count,
               ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_sales_share_pct
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND dimension_name = ?
          AND dimension_value = ?
        ORDER BY {quote_sqlite(core["s_date"])}
        """,
        (ctx["product_line_name"], labels["total_dimension"], labels["total_value"]),
    )
    by_month = {row["s_date"]: row for row in rows}
    for row in rows:
        prev = by_month.get(shift_month(row["s_date"], -1))
        yoy = by_month.get(shift_month(row["s_date"], -12))
        row["mom_sales_pct"] = pct((row["total_sales"] or 0) - (prev or {}).get("total_sales", 0), (prev or {}).get("total_sales")) if prev else None
        row["yoy_sales_pct"] = pct((row["total_sales"] or 0) - (yoy or {}).get("total_sales", 0), (yoy or {}).get("total_sales")) if yoy else None
    return rows


def dimension_latest(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension_name: str,
    limit: int = 20,
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    latest = ctx["latest_month"]
    prev = ctx["previous_month"] or "__none__"
    yoy = ctx["yoy_month"] or "__none__"
    return rows_as_dicts(
        conn,
        f"""
        WITH cur AS (
            SELECT *
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
              AND dimension_value IS NOT NULL
              AND dimension_value != ''
              AND total_sales > 0
        ),
        total AS (
            SELECT total_sales
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND dimension_value = ?
              AND {quote_sqlite(core["s_date"])} = ?
        ),
        prev AS (
            SELECT dimension_value, total_sales, bt_sales
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
        ),
        yoy AS (
            SELECT dimension_value, total_sales, bt_sales
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND {quote_sqlite(core["s_date"])} = ?
        )
        SELECT
            cur.dimension_value,
            cur.total_sales,
            cur.bt_sales,
            cur.total_amount,
            cur.bt_amount,
            cur.asin_count,
            cur.bt_asin_count,
            ROUND(cur.total_sales / NULLIF(cur.total_amount, 0), 2) AS realized_asp,
            cur.avg_asp,
            cur.bt_avg_asp,
            ROUND(cur.total_sales * 100.0 / NULLIF(total.total_sales, 0), 2) AS market_share_pct,
            ROUND(cur.bt_sales * 100.0 / NULLIF(cur.total_sales, 0), 2) AS bt_sales_share_pct,
            ROUND(cur.total_sales - COALESCE(prev.total_sales, 0), 2) AS mom_sales_delta,
            ROUND((cur.total_sales - prev.total_sales) * 100.0 / NULLIF(prev.total_sales, 0), 2) AS mom_sales_pct,
            ROUND(cur.total_sales - COALESCE(yoy.total_sales, 0), 2) AS yoy_sales_delta,
            ROUND((cur.total_sales - yoy.total_sales) * 100.0 / NULLIF(yoy.total_sales, 0), 2) AS yoy_sales_pct
        FROM cur
        CROSS JOIN total
        LEFT JOIN prev ON cur.dimension_value = prev.dimension_value
        LEFT JOIN yoy ON cur.dimension_value = yoy.dimension_value
        ORDER BY cur.total_sales DESC
        LIMIT ?
        """,
        (
            ctx["product_line_name"],
            dimension_name,
            latest,
            ctx["product_line_name"],
            labels["total_dimension"],
            labels["total_value"],
            latest,
            ctx["product_line_name"],
            dimension_name,
            prev,
            ctx["product_line_name"],
            dimension_name,
            yoy,
            limit,
        ),
    )


def dimension_coverage(
    conn: sqlite3.Connection,
    config: dict[str, Any],
    ctx: dict[str, Any],
    dimension_names: list[str],
) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    tables = g["middle_tables"]
    placeholders = ",".join("?" for _ in dimension_names)
    rows = rows_as_dicts(
        conn,
        f"""
        SELECT dimension_name,
               SUM(total_sales) AS covered_sales,
               COUNT(DISTINCT dimension_value) AS value_count
        FROM {quote_sqlite(tables["monthly_summary"])}
        WHERE product_line_name = ?
          AND {quote_sqlite(core["s_date"])} = ?
          AND dimension_name IN ({placeholders})
          AND dimension_value IS NOT NULL
          AND dimension_value != ''
          AND total_sales > 0
        GROUP BY dimension_name
        """,
        (ctx["product_line_name"], ctx["latest_month"], *dimension_names),
    )
    by_name = {row["dimension_name"]: row for row in rows}
    total_sales = float(ctx["total_latest"]["total_sales"] or 0)
    output = []
    for name in dimension_names:
        covered = float((by_name.get(name) or {}).get("covered_sales") or 0)
        output.append(
            {
                "dimension_name": name,
                "covered_sales": round(covered, 2),
                "coverage_pct": pct(covered, total_sales),
                "unmapped_sales": round(total_sales - covered, 2),
                "value_count": (by_name.get(name) or {}).get("value_count") or 0,
            }
        )
    return output


def top_asins(conn: sqlite3.Connection, config: dict[str, Any], ctx: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    pl = active_analysis_line(config)
    dim_selects = []
    for dim in pl.get("dimensions", []):
        field = quote_sqlite(dim["source_field"])
        alias = quote_sqlite(dim["name"])
        if dim["source_table"] == "info":
            dim_selects.append(f"pm.{field} AS {alias}")
        else:
            dim_selects.append(f"ms.{field} AS {alias}")
    dim_sql = ",\n                " + ",\n                ".join(dim_selects) if dim_selects else ""
    return rows_as_dicts(
        conn,
        f"""
        SELECT
            ms.{quote_sqlite(core["asin"])} AS asin,
            ms.{quote_sqlite(core["brand"])} AS brand,
            ms.{quote_sqlite(core["title"])} AS title,
            ms.{quote_sqlite(derived["sales"])} AS sales,
            ms.{quote_sqlite(derived["amount"])} AS amount,
            ms.{quote_sqlite(derived["asp"])} AS asp,
            ms.{quote_sqlite(derived["is_bt"])} AS is_bt,
            COALESCE(pm.{quote_sqlite(core["image_url"])}, ms.{quote_sqlite(core["image_url"])}) AS image_url,
            COALESCE(pm.{quote_sqlite(derived["product_url"])}, 'https://www.amazon.com/dp/' || ms.{quote_sqlite(core["asin"])}) AS product_url
            {dim_sql}
        FROM {quote_sqlite(tables["monthly_sales"])} ms
        LEFT JOIN {quote_sqlite(tables["product_master"])} pm
          ON ms.{quote_sqlite(core["asin"])} = pm.{quote_sqlite(core["asin"])}
        WHERE ms.{quote_sqlite(core["source_date"])} = ?
          AND ms.{quote_sqlite(core["s_date"])} = ?
          AND ms.{quote_sqlite(derived["sales"])} > 0
        ORDER BY ms.{quote_sqlite(derived["sales"])} DESC
        LIMIT ?
        """,
        (ctx["source_filter"], ctx["latest_month"], limit),
    )


def brand_quality(conn: sqlite3.Connection, config: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    g = config["global"]
    core = g["core_fields"]
    derived = g["derived_fields"]
    tables = g["middle_tables"]
    row = rows_as_dicts(
        conn,
        f"""
        SELECT
            COUNT(1) AS rows,
            COUNT(DISTINCT {quote_sqlite(core["asin"])}) AS asins,
            SUM({quote_sqlite(derived["sales"])}) AS total_sales,
            SUM(CASE WHEN {quote_sqlite(core["brand"])} IS NULL OR TRIM({quote_sqlite(core["brand"])}) = ''
                     THEN {quote_sqlite(derived["sales"])} ELSE 0 END) AS blank_brand_sales,
            COUNT(DISTINCT CASE WHEN {quote_sqlite(core["brand"])} IS NULL OR TRIM({quote_sqlite(core["brand"])}) = ''
                                THEN {quote_sqlite(core["asin"])} END) AS blank_brand_asins
        FROM {quote_sqlite(tables["monthly_sales"])}
        WHERE {quote_sqlite(core["source_date"])} = ?
          AND {quote_sqlite(core["s_date"])} = ?
        """,
        (ctx["source_filter"], ctx["latest_month"]),
    )[0]
    row["blank_brand_sales_pct"] = pct(row["blank_brand_sales"], row["total_sales"])
    row["blank_brand_asin_pct"] = pct(row["blank_brand_asins"], row["asins"])
    return row


def cross_product_latest(conn: sqlite3.Connection, config: dict[str, Any], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    g = config["global"]
    core = g["core_fields"]
    labels = g["summary_labels"]
    tables = g["middle_tables"]
    latest = ctx["latest_month"]
    rows = rows_as_dicts(
        conn,
        f"""
        WITH rows AS (
            SELECT {quote_sqlite(core["source_date"])} AS source_date,
                   total_sales,
                   total_amount,
                   asin_count
            FROM {quote_sqlite(tables["monthly_summary"])}
            WHERE product_line_name = ?
              AND dimension_name = ?
              AND dimension_value = ?
              AND {quote_sqlite(core["s_date"])} = ?
        ),
        total AS (SELECT SUM(total_sales) AS total_sales FROM rows)
        SELECT rows.*,
               ROUND(rows.total_sales * 100.0 / NULLIF(total.total_sales, 0), 2) AS share_pct
        FROM rows CROSS JOIN total
        ORDER BY rows.total_sales DESC
        """,
        (labels["cross_product_line"], labels["total_dimension"], labels["total_value"], latest),
    )
    return rows


def detect_anomalies(ctx: dict[str, Any], trend: list[dict[str, Any]], quality: dict[str, Any]) -> list[str]:
    notes = []
    if ctx["missing_months"]:
        notes.append(f"时间序列缺月：{', '.join(ctx['missing_months'])}。")
    sales_values = [float(row["total_sales"] or 0) for row in trend if row["total_sales"] and row["total_sales"] > 0]
    if len(sales_values) >= 6:
        median_sales = statistics.median(sales_values)
        low_months = [
            row["s_date"]
            for row in trend
            if row["total_sales"] is not None and float(row["total_sales"]) < median_sales * 0.25
        ]
        if low_months:
            notes.append(f"低异常月份：{', '.join(low_months)} 销额低于全周期中位数的 25%，建议回查源表覆盖口径。")
    if quality["blank_brand_sales_pct"] and quality["blank_brand_sales_pct"] > 50:
        notes.append(f"最新月空品牌销额占比 {quality['blank_brand_sales_pct']}%，品牌格局只可作为辅助参考。")
    if ctx["latest_month"] == "2026-05":
        notes.append("最新月为 2026-05；当前日期是 2026-05-14，该月可能尚未完整结算。")
    return notes


def build_analysis(conn: sqlite3.Connection, config: dict[str, Any], m1_m2: dict[str, Any]) -> dict[str, Any]:
    pl = active_analysis_line(config)
    ctx = get_context(conn, config, m1_m2)
    dimensions = [{"name": "brand", "display": "品牌"}] + pl.get("dimensions", [])
    dimension_names = [dim["name"] for dim in dimensions]
    trend = monthly_trend(conn, config, ctx)
    brand_q = brand_quality(conn, config, ctx)
    return {
        "context": ctx,
        "data_quality": {
            "source_rows": scalar(
                conn,
                "SELECT COUNT(1) FROM mid_monthly_sales WHERE source_date = ?",
                (ctx["source_filter"],),
            ),
            "source_asins": scalar(
                conn,
                "SELECT COUNT(DISTINCT asin) FROM mid_monthly_sales WHERE source_date = ?",
                (ctx["source_filter"],),
            ),
            "brand_quality_latest": brand_q,
            "dimension_coverage_latest": dimension_coverage(conn, config, ctx, dimension_names),
            "anomaly_notes": detect_anomalies(ctx, trend, brand_q),
        },
        "M1": {
            "monthly_trend": trend,
            "cross_product_latest": cross_product_latest(conn, config, ctx),
        },
        "M2": {
            "top10_brands": m1_m2["M2_1_top10_brands"],
            "top20_asins": top_asins(conn, config, ctx, 20),
            "new_asins": m1_m2["M2_4_new_asins"],
        },
        "M3": {
            "latest_by_dimension": {
                dim["name"]: dimension_latest(conn, config, ctx, dim["name"], 20)
                for dim in dimensions
            }
        },
    }


def markdown_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]], limit: int = 10) -> list[str]:
    lines = ["| " + " | ".join(title for title, _ in columns) + " |"]
    lines.append("|" + "|".join("---" for _ in columns) + "|")
    for row in rows[:limit]:
        values = []
        for _, key in columns:
            value = row.get(key)
            if key.endswith("_pct"):
                values.append(fmt_pct(value))
            elif key.endswith("_sales") or key.endswith("_amount") or key in {"sales", "amount", "total_sales", "bt_sales"}:
                values.append(fmt_num(value))
            else:
                text = str(value) if value not in (None, "") else "-"
                values.append(text.replace("|", "\\|"))
        lines.append("| " + " | ".join(values) + " |")
    return lines


def write_markdown(analysis: dict[str, Any], path: Path) -> None:
    ctx = analysis["context"]
    q = analysis["data_quality"]
    lines = [
        f"# {ctx['product_line_display']} 分析报告",
        "",
        f"- 最新数据月：{ctx['latest_month']}",
        f"- 数据月份范围：{ctx['months'][0]} ~ {ctx['months'][-1]}",
        f"- 源数据：{q['source_rows']} 行，{q['source_asins']} 个 ASIN",
        f"- 最新月销额：{fmt_num(ctx['total_latest']['total_sales'])}",
        f"- 最新月销量：{fmt_num(ctx['total_latest']['total_amount'])}",
        f"- BT 销额占比：{fmt_pct(ctx['total_latest']['bt_sales_share_pct'])}",
        "",
        "## 数据质量提示",
        "",
    ]
    for note in q["anomaly_notes"]:
        lines.append(f"- {note}")
    if not q["anomaly_notes"]:
        lines.append("- 未发现阻断性数据质量问题。")
    lines.append("")
    lines.extend(
        markdown_table(
            q["dimension_coverage_latest"],
            [
                ("维度", "dimension_name"),
                ("已映射销额", "covered_sales"),
                ("覆盖率", "coverage_pct"),
                ("未映射销额", "unmapped_sales"),
                ("值数量", "value_count"),
            ],
            20,
        )
    )
    lines.extend(["", "## 月度趋势", ""])
    lines.extend(
        markdown_table(
            analysis["M1"]["monthly_trend"],
            [
                ("月份", "s_date"),
                ("销额", "total_sales"),
                ("销量", "total_amount"),
                ("BT占比", "bt_sales_share_pct"),
                ("环比", "mom_sales_pct"),
                ("同比", "yoy_sales_pct"),
            ],
            40,
        )
    )
    lines.extend(["", "## 最新月跨品线位置", ""])
    lines.extend(
        markdown_table(
            analysis["M1"]["cross_product_latest"],
            [
                ("品线", "source_date"),
                ("销额", "total_sales"),
                ("销量", "total_amount"),
                ("全品线占比", "share_pct"),
                ("ASIN数", "asin_count"),
            ],
            15,
        )
    )
    lines.extend(["", "## 维度拆解", ""])
    display_order = ["lamp_type", "price_range", "brand"]
    for dim_name in display_order:
        rows = analysis["M3"]["latest_by_dimension"].get(dim_name, [])
        if not rows:
            continue
        lines.extend([f"### {dim_name}", ""])
        lines.extend(
            markdown_table(
                rows,
                [
                    ("维度值", "dimension_value"),
                    ("销额", "total_sales"),
                    ("市场占比", "market_share_pct"),
                    ("BT占比", "bt_sales_share_pct"),
                    ("环比", "mom_sales_pct"),
                    ("同比", "yoy_sales_pct"),
                    ("ASIN数", "asin_count"),
                ],
                12,
            )
        )
        lines.append("")
    lines.extend(["## Top ASIN", ""])
    lines.extend(
        markdown_table(
            analysis["M2"]["top20_asins"],
            [
                ("ASIN", "asin"),
                ("品牌", "brand"),
                ("销额", "sales"),
                ("销量", "amount"),
                ("ASP", "asp"),
                ("形态", "lamp_type"),
                ("价格段", "price_range"),
                ("BT", "is_bt"),
            ],
            20,
        )
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def html_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]], limit: int = 10) -> str:
    head = "".join(f"<th>{html.escape(title)}</th>" for title, _ in columns)
    body_rows = []
    for row in rows[:limit]:
        cells = []
        for _, key in columns:
            value = row.get(key)
            if key.endswith("_pct"):
                text = fmt_pct(value)
            elif key.endswith("_sales") or key.endswith("_amount") or key in {"sales", "amount", "total_sales", "bt_sales"}:
                text = fmt_num(value)
            else:
                text = str(value) if value not in (None, "") else "-"
            cells.append(f"<td>{html.escape(text)}</td>")
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"


def write_html(analysis: dict[str, Any], path: Path) -> None:
    ctx = analysis["context"]
    q = analysis["data_quality"]
    notes = "".join(f"<li>{html.escape(note)}</li>" for note in q["anomaly_notes"]) or "<li>未发现阻断性数据质量问题。</li>"
    lamp_rows = analysis["M3"]["latest_by_dimension"].get("lamp_type", [])
    price_rows = analysis["M3"]["latest_by_dimension"].get("price_range", [])
    content = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(ctx['product_line_display'])} 分析报告</title>
  <style>
    body {{ margin: 0; font-family: Arial, 'Microsoft YaHei', sans-serif; color: #1f2933; background: #f6f8fb; }}
    main {{ max-width: 1180px; margin: 0 auto; padding: 28px 24px 48px; }}
    header {{ padding: 24px 0 18px; }}
    h1 {{ margin: 0 0 8px; font-size: 30px; letter-spacing: 0; }}
    h2 {{ margin: 30px 0 12px; font-size: 20px; }}
    .sub {{ color: #52606d; }}
    .kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 18px 0 10px; }}
    .kpi {{ background: white; border: 1px solid #d9e2ec; border-radius: 8px; padding: 14px; }}
    .kpi .label {{ color: #52606d; font-size: 12px; }}
    .kpi .value {{ margin-top: 6px; font-size: 22px; font-weight: 700; }}
    .panel {{ background: white; border: 1px solid #d9e2ec; border-radius: 8px; padding: 16px; margin-top: 12px; }}
    table {{ width: 100%; border-collapse: collapse; background: white; font-size: 13px; }}
    th, td {{ border-bottom: 1px solid #e4e7eb; padding: 8px 9px; text-align: left; vertical-align: top; }}
    th {{ color: #334e68; background: #f0f4f8; font-weight: 700; }}
    ul {{ margin: 8px 0 0 20px; padding: 0; }}
    @media (max-width: 820px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} main {{ padding: 20px 14px 36px; }} }}
  </style>
</head>
<body>
<main>
  <header>
    <h1>{html.escape(ctx['product_line_display'])} 分析报告</h1>
    <div class="sub">最新数据月：{html.escape(ctx['latest_month'])}；数据范围：{html.escape(ctx['months'][0])} ~ {html.escape(ctx['months'][-1])}</div>
  </header>
  <section class="kpis">
    <div class="kpi"><div class="label">最新月销额</div><div class="value">{fmt_num(ctx['total_latest']['total_sales'])}</div></div>
    <div class="kpi"><div class="label">最新月销量</div><div class="value">{fmt_num(ctx['total_latest']['total_amount'])}</div></div>
    <div class="kpi"><div class="label">ASIN 数</div><div class="value">{fmt_num(ctx['total_latest']['asin_count'])}</div></div>
    <div class="kpi"><div class="label">BT 销额占比</div><div class="value">{fmt_pct(ctx['total_latest']['bt_sales_share_pct'])}</div></div>
  </section>
  <section class="panel">
    <h2>数据质量提示</h2>
    <ul>{notes}</ul>
  </section>
  <h2>维度覆盖率</h2>
  {html_table(q['dimension_coverage_latest'], [('维度','dimension_name'),('已映射销额','covered_sales'),('覆盖率','coverage_pct'),('未映射销额','unmapped_sales'),('值数量','value_count')], 20)}
  <h2>月度趋势</h2>
  {html_table(analysis['M1']['monthly_trend'], [('月份','s_date'),('销额','total_sales'),('销量','total_amount'),('BT占比','bt_sales_share_pct'),('环比','mom_sales_pct'),('同比','yoy_sales_pct')], 40)}
  <h2>形态拆解</h2>
  {html_table(lamp_rows, [('形态','dimension_value'),('销额','total_sales'),('市场占比','market_share_pct'),('BT占比','bt_sales_share_pct'),('环比','mom_sales_pct'),('同比','yoy_sales_pct'),('ASIN数','asin_count')], 12)}
  <h2>价格段拆解</h2>
  {html_table(price_rows, [('价格段','dimension_value'),('销额','total_sales'),('市场占比','market_share_pct'),('BT占比','bt_sales_share_pct'),('环比','mom_sales_pct'),('同比','yoy_sales_pct'),('ASIN数','asin_count')], 12)}
  <h2>Top ASIN</h2>
  {html_table(analysis['M2']['top20_asins'], [('ASIN','asin'),('品牌','brand'),('销额','sales'),('销量','amount'),('ASP','asp'),('形态','lamp_type'),('价格段','price_range'),('BT','is_bt')], 20)}
</main>
</body>
</html>
"""
    path.write_text(content, encoding="utf-8")


def main() -> int:
    config = load_config()
    g = config["global"]
    raw_aliases = g["source_table_aliases"]
    tables = g["middle_tables"]
    pl = active_analysis_line(config)
    if not pl.get("enabled", False):
        raise SystemExit(f"Configured analysis product line is not enabled: {pl['name']}")

    conn = sqlite3.connect(DB_PATH)
    require_tables(conn, [raw_aliases["info"], raw_aliases["sales"]])
    validate_enabled_config(
        config,
        set(sqlite_columns(conn, raw_aliases["info"])),
        set(sqlite_columns(conn, raw_aliases["sales"])),
    )

    print("Rebuilding middle tables from local SQLite raw tables ...", flush=True)
    build_middle_tables(conn, config)
    totals = {
        "info": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(raw_aliases['info'])}"),
        "sales": scalar(conn, f"SELECT COUNT(1) FROM {quote_sqlite(raw_aliases['sales'])}"),
    }
    data_quality, quality_text = build_data_quality(conn, config, totals, totals.copy())
    print(quality_text, flush=True)

    m1_m2 = run_m1_m2(conn, config, data_quality)
    analysis = build_analysis(conn, config, m1_m2)
    conn.close()

    prefix = pl["name"]
    m1_copy_path = ROOT / f"{prefix}_m1_m2_results.json"
    result_path = ROOT / f"{prefix}_analysis_results.json"
    md_path = ROOT / f"{prefix}_analysis_report.md"
    html_path = ROOT / f"{prefix}_analysis_report.html"
    m1_copy_path.write_text(json.dumps(m1_m2, ensure_ascii=False, indent=2), encoding="utf-8")
    result_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(analysis, md_path)
    write_html(analysis, html_path)

    print(f"M1/M2 copied to {m1_copy_path}", flush=True)
    print(f"wrote {result_path}", flush=True)
    print(f"wrote {md_path}", flush=True)
    print(f"wrote {html_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
