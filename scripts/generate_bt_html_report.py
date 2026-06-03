from __future__ import annotations

import html
import json
import re
import sqlite3
import argparse
from pathlib import Path
from typing import Any

from build_bt_analysis_v1_config_driven import load_config, load_config_without_pyyaml


ROOT = Path(__file__).resolve().parents[1]
RESULTS_PATH = ROOT / "m1_m2_results.json"
DB_PATH = ROOT / "bt_analysis_v1.db"
OUTPUT_PATH = ROOT / "bt_analysis_v1_m1_m2_report.html"
STANDARD_CONFIG_PATH = ROOT / "product_dimension_standard.yaml"
STANDARDIZED_COLOR_GEL_TABLE = "mid_color_gel_standardized_asin_monthly"
UNMAPPED = "未映射/待确认"


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def load_standard_config() -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        with STANDARD_CONFIG_PATH.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except ModuleNotFoundError:
        return load_config_without_pyyaml(STANDARD_CONFIG_PATH)


def quote_identifier(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", identifier):
        raise ValueError(f"Unsafe SQL identifier: {identifier}")
    return '"' + identifier.replace('"', '""') + '"'


def pm_field(field: str) -> str:
    return f"pm.{quote_identifier(field)}"


def std_field(field: str) -> str:
    return f"std.{quote_identifier(field)}"


def condition_from_match(match: dict[str, Any] | None) -> tuple[str, tuple[Any, ...]]:
    if not match:
        return "1=1", ()
    clauses: list[str] = []
    params: list[Any] = []
    for field, values in match.items():
        value_list = values if isinstance(values, list) else [values]
        placeholders = ",".join("?" for _ in value_list)
        clauses.append(f"{pm_field(field)} IN ({placeholders})")
        params.extend(value_list)
    return " AND ".join(clauses), tuple(params)


def standard_cross_dimension(line_key: str, dimension_key: str) -> dict[str, Any]:
    line_config = load_standard_config()["s05_cross_dimensions"][line_key]
    for dimension in line_config.get("dimensions", []):
        if dimension.get("key") == dimension_key:
            return dimension
    raise KeyError(f"Missing standard cross dimension: {line_key}.{dimension_key}")


def money(value: float | int | None) -> str:
    return f"${float(value or 0):,.2f}"


def money_short(value: float | int | None) -> str:
    value = float(value or 0)
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return money(value)


def num(value: float | int | None, digits: int = 0) -> str:
    return f"{float(value or 0):,.{digits}f}"


def pct(value: float | int | None, signed: bool = False) -> str:
    if value is None:
        return "-"
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{float(value):.2f}%"


def pp(value: float | int | None) -> str:
    if value is None:
        return "-"
    sign = "+" if value > 0 else ""
    return f"{sign}{float(value):.2f}pp"


def delta(new: float | int | None, old: float | int | None) -> float | None:
    if old in (None, 0) or new is None:
        return None
    return (float(new) - float(old)) * 100.0 / float(old)


def change_class(value: float | None) -> str:
    if value is None:
        return "flat"
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "flat"


def get_yoy(rows: list[dict[str, Any]], latest_month: str) -> dict[str, Any] | None:
    target = f"{int(latest_month[:4]) - 1}{latest_month[4:]}"
    return next((row for row in rows if row["s_date"] == target), None)


def infer_report_line(results: dict[str, Any], config: dict[str, Any]) -> tuple[str, str, int | None]:
    latest = results["M1_2_bt_share"][-1]
    latest_month = latest["s_date"]
    target_sales = float(latest["total_sales"])
    latest_lines = [row for row in results["M1_1_market_trend"] if row["s_date"] == latest_month]
    latest_lines.sort(key=lambda row: float(row["total_sales"] or 0), reverse=True)
    source_filter = ""
    rank: int | None = None
    for idx, row in enumerate(latest_lines, start=1):
        if abs(float(row["total_sales"] or 0) - target_sales) < 0.01:
            source_filter = row["source_date"]
            rank = idx
            break
    if not source_filter:
        source_filter = "彩胶"

    display_name = source_filter
    for product_line in config.get("product_lines", []):
        if product_line.get("source_date_filter") == source_filter:
            display_name = product_line.get("display_name", source_filter)
            break
    return source_filter, display_name, rank


def points_for_line(
    rows: list[dict[str, Any]],
    key: str,
    width: int,
    height: int,
    margin: dict[str, int],
    y_max: float,
) -> list[tuple[float, float]]:
    inner_w = width - margin["left"] - margin["right"]
    inner_h = height - margin["top"] - margin["bottom"]
    count = len(rows)
    points: list[tuple[float, float]] = []
    for idx, row in enumerate(rows):
        x = margin["left"] + (inner_w * idx / max(count - 1, 1))
        y = margin["top"] + inner_h * (1 - float(row[key] or 0) / y_max)
        points.append((x, y))
    return points


def path_from_points(points: list[tuple[float, float]]) -> str:
    if not points:
        return ""
    head, *tail = points
    d = f"M {head[0]:.2f} {head[1]:.2f}"
    for x, y in tail:
        d += f" L {x:.2f} {y:.2f}"
    return d


def line_chart(rows: list[dict[str, Any]], source_filter: str) -> str:
    width, height = 920, 330
    margin = {"left": 72, "right": 28, "top": 28, "bottom": 48}
    y_max = max(max(float(row["total_sales"]) for row in rows), 1) * 1.08
    total_points = points_for_line(rows, "total_sales", width, height, margin, y_max)
    bt_points = points_for_line(rows, "bt_sales", width, height, margin, y_max)
    inner_w = width - margin["left"] - margin["right"]
    inner_h = height - margin["top"] - margin["bottom"]

    grid = []
    for i in range(5):
        value = y_max * i / 4
        y = margin["top"] + inner_h * (1 - i / 4)
        grid.append(
            f'<line x1="{margin["left"]}" y1="{y:.2f}" x2="{width - margin["right"]}" y2="{y:.2f}" />'
            f'<text x="{margin["left"] - 12}" y="{y + 4:.2f}" text-anchor="end">{value / 1_000_000:.1f}M</text>'
        )

    labels = []
    every = max(len(rows) // 6, 1)
    for idx, row in enumerate(rows):
        if idx % every == 0 or idx == len(rows) - 1:
            x = margin["left"] + (inner_w * idx / max(len(rows) - 1, 1))
            labels.append(f'<text x="{x:.2f}" y="{height - 17}" text-anchor="middle">{esc(row["s_date"])}</text>')

    dots = []
    for x, y in total_points[-5:]:
        dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" class="dot total" />')
    for x, y in bt_points[-5:]:
        dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" class="dot bt" />')

    return f"""
    <svg class="chart-svg line-chart" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(source_filter)}销售额趋势图">
      <g class="grid">{''.join(grid)}</g>
      <g class="axis-labels">{''.join(labels)}</g>
      <path class="series total" d="{path_from_points(total_points)}" />
      <path class="series bt" d="{path_from_points(bt_points)}" />
      {''.join(dots)}
      <g class="legend">
        <circle cx="720" cy="26" r="5" class="dot total" /><text x="734" y="31">{esc(source_filter)}大盘</text>
        <circle cx="812" cy="26" r="5" class="dot bt" /><text x="826" y="31">BT</text>
      </g>
    </svg>
    """


def share_chart(rows: list[dict[str, Any]]) -> str:
    width, height = 920, 260
    margin = {"left": 58, "right": 26, "top": 26, "bottom": 44}
    y_min = min(float(row["bt_share_pct"]) for row in rows) - 2
    y_max = max(float(row["bt_share_pct"]) for row in rows) + 2
    inner_w = width - margin["left"] - margin["right"]
    inner_h = height - margin["top"] - margin["bottom"]
    points = []
    for idx, row in enumerate(rows):
        x = margin["left"] + inner_w * idx / max(len(rows) - 1, 1)
        y = margin["top"] + inner_h * (1 - (float(row["bt_share_pct"]) - y_min) / (y_max - y_min))
        points.append((x, y))

    grid = []
    for i in range(4):
        value = y_min + (y_max - y_min) * i / 3
        y = margin["top"] + inner_h * (1 - i / 3)
        grid.append(
            f'<line x1="{margin["left"]}" y1="{y:.2f}" x2="{width - margin["right"]}" y2="{y:.2f}" />'
            f'<text x="{margin["left"] - 10}" y="{y + 4:.2f}" text-anchor="end">{value:.0f}%</text>'
        )

    labels = []
    every = max(len(rows) // 6, 1)
    for idx, row in enumerate(rows):
        if idx % every == 0 or idx == len(rows) - 1:
            x = margin["left"] + inner_w * idx / max(len(rows) - 1, 1)
            labels.append(f'<text x="{x:.2f}" y="{height - 16}" text-anchor="middle">{esc(row["s_date"])}</text>')

    dots = [f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" />' for x, y in points]
    return f"""
    <svg class="chart-svg share-chart" viewBox="0 0 {width} {height}" role="img" aria-label="BT 市占率趋势图">
      <g class="grid">{''.join(grid)}</g>
      <g class="axis-labels">{''.join(labels)}</g>
      <path class="series share" d="{path_from_points(points)}" />
      <g class="share-dots">{''.join(dots)}</g>
    </svg>
    """


def sales_share_combo_chart(rows: list[dict[str, Any]], source_filter: str) -> str:
    width, height = 1120, 430
    margin = {"left": 86, "right": 88, "top": 82, "bottom": 58}
    inner_w = width - margin["left"] - margin["right"]
    inner_h = height - margin["top"] - margin["bottom"]
    count = len(rows)
    has_brand_stack = any(row.get("brand_stack") for row in rows)

    stack_max = max(
        (sum(float(item.get("sales") or 0) for item in row.get("brand_stack", [])) for row in rows),
        default=0,
    )
    sales_max = max(max(float(row["total_sales"] or 0) for row in rows), stack_max, 1) * 1.18
    share_max_raw = max(float(row["bt_share_pct"] or 0) for row in rows)
    share_max = max(10, ((int(share_max_raw) // 5) + 2) * 5)
    bar_w = max(10, min(32, inner_w / max(count, 1) * 0.58))

    sales_grid = []
    share_grid = []
    for i in range(5):
        ratio = i / 4
        y = margin["top"] + inner_h * (1 - ratio)
        sales_value = sales_max * ratio
        share_value = share_max * ratio
        sales_grid.append(
            f'<line x1="{margin["left"]}" y1="{y:.2f}" x2="{width - margin["right"]}" y2="{y:.2f}" />'
            f'<text x="{margin["left"] - 12}" y="{y + 4:.2f}" text-anchor="end">{sales_value / 1_000_000:.1f}M</text>'
        )
        share_grid.append(
            f'<text x="{width - margin["right"] + 12}" y="{y + 4:.2f}" text-anchor="start">{share_value:.0f}%</text>'
        )

    bars = []
    labels = []
    every = max(len(rows) // 7, 1)
    stack_palette = ["#d17aa2", "#95b8d9", "#85b891", "#d7a678", "#c5a4df", "#d4d7dd"]
    stack_names: list[str] = []
    for row in rows:
        for item in row.get("brand_stack", []) or []:
            name = str(item.get("brand") or "")
            if name and name not in stack_names:
                stack_names.append(name)
    stack_colors = {name: stack_palette[idx % len(stack_palette)] for idx, name in enumerate(stack_names)}
    for idx, row in enumerate(rows):
        x = margin["left"] + inner_w * idx / max(count - 1, 1)
        if has_brand_stack:
            cursor_y = margin["top"] + inner_h
            stack_items = row.get("brand_stack", []) or []
            for item in stack_items:
                sales = float(item.get("sales") or 0)
                if sales <= 0:
                    continue
                brand = str(item.get("brand") or "其他")
                color = stack_colors.get(brand, "#d4d7dd")
                segment_h = inner_h * sales / sales_max
                y = cursor_y - segment_h
                label = money_short(sales)
                stack_total = sum(float(stack_item.get("sales") or 0) for stack_item in stack_items) or 1
                stack_share = sales * 100 / stack_total
                bars.append(
                    f'<rect class="stack-bar-segment" x="{x - bar_w / 2:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{segment_h:.2f}" fill="{color}" rx="3">'
                    f'<title>{esc(row["s_date"])} · {esc(brand)} · 销售额 {esc(label)} · 占该月柱 {stack_share:.2f}%</title></rect>'
                    )
                cursor_y = y
        else:
            share_value = float(row["bt_share_pct"] or 0)
            bar_h = inner_h * share_value / share_max
            y = margin["top"] + inner_h - bar_h
            bars.append(
                f'<rect class="share-bar" x="{x - bar_w / 2:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" rx="4" />'
                f'<text class="bar-value-label share-label" x="{x:.2f}" y="{max(margin["top"] + 10, y - 6):.2f}" text-anchor="middle">{share_value:.0f}%</text>'
            )
        if idx % every == 0 or idx == len(rows) - 1:
            labels.append(f'<text x="{x:.2f}" y="{height - 18}" text-anchor="middle">{esc(row["s_date"])}</text>')

    if has_brand_stack:
        right_axis = '<text class="axis-title axis-title-right" x="{x}" y="{y:.2f}" transform="rotate(90 {x} {y:.2f})" text-anchor="middle">BT+Top4竞品+其他（柱）</text>'.format(
            x=width - 18,
            y=margin["top"] + inner_h / 2,
        )
        stack_legend = []
        for idx, name in enumerate(stack_names):
            lx = 360 + (idx % 3) * 142
            ly = 16 + (idx // 3) * 20
            stack_legend.append(
                f'<rect x="{lx}" y="{ly}" width="14" height="10" rx="2" fill="{stack_colors.get(name, "#d4d7dd")}" />'
                f'<text x="{lx + 20}" y="{ly + 10}">{esc(name[:14])}</text>'
            )
        bar_legend = "".join(stack_legend)
    else:
        right_axis = (
            f'<g class="right-axis">{"".join(share_grid)}</g>'
            f'<text class="axis-title axis-title-right" x="{width - 18}" y="{margin["top"] + inner_h / 2:.2f}" transform="rotate(90 {width - 18} {margin["top"] + inner_h / 2:.2f})" text-anchor="middle">BT 销售额市占率（右轴）</text>'
        )
        bar_legend = '<rect x="674" y="18" width="18" height="12" rx="3" class="share-bar legend-bar" /><text x="702" y="30">BT 销售额市占率</text>'

    return f"""
    <svg class="chart-svg combo-chart" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(source_filter)}销售额与 BT 市占率组合图">
      <g class="grid">{''.join(sales_grid)}</g>
      <g class="share-bars">{''.join(bars)}</g>
      {right_axis}
      <g class="axis-labels">{''.join(labels)}</g>
      <text class="axis-title axis-title-left" x="18" y="{margin["top"] + inner_h / 2:.2f}" transform="rotate(-90 18 {margin["top"] + inner_h / 2:.2f})" text-anchor="middle">销售额（左轴）</text>
      <g class="legend">
        {bar_legend}
      </g>
    </svg>
    """


def brand_bars(brands: list[dict[str, Any]]) -> str:
    rows = []
    max_share = max(float(row["market_share_pct"]) for row in brands) or 1
    for idx, row in enumerate(brands, start=1):
        width = float(row["market_share_pct"]) / max_share * 100
        rows.append(
            f"""
            <div class="brand-row">
              <div class="rank">{idx}</div>
              <div class="brand-meta">
                <div class="brand-name">{esc(row["brand"])}</div>
                <div class="bar-track"><div class="bar-fill {'bt-fill' if row.get('is_bt') else ''}" style="width:{width:.2f}%"></div></div>
              </div>
              <div class="brand-value">
                <strong>{pct(row["market_share_pct"])}</strong>
                <span>{money_short(row["total_sales"])}</span>
              </div>
            </div>
            """
        )
    return "".join(rows)


def product_line_rows(rows: list[dict[str, Any]], latest_month: str, source_filter: str) -> str:
    latest_rows = [row for row in rows if row["s_date"] == latest_month]
    latest_rows.sort(key=lambda row: float(row["total_sales"] or 0), reverse=True)
    output = []
    total = sum(float(row["total_sales"] or 0) for row in latest_rows)
    for idx, row in enumerate(latest_rows[:8], start=1):
        selected = row["source_date"] == source_filter
        output.append(
            f"""
            <tr class="{'selected-row' if selected else ''}">
              <td>{idx}</td>
              <td>{esc(row["source_date"])}</td>
              <td>{money(row["total_sales"])}</td>
              <td>{num(row["total_amount"], 0)}</td>
              <td>{pct(float(row["total_sales"] or 0) * 100 / total if total else 0)}</td>
            </tr>
            """
        )
    return "".join(output)


def brand_table_rows(brands: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{idx}</td>
          <td>{esc(row["brand"])}</td>
          <td>{money(row["total_sales"])}</td>
          <td>{num(row["total_amount"], 0)}</td>
          <td>{money(row["avg_asp"])}</td>
          <td>{num(row["asin_count"], 0)}</td>
          <td>{pct(row["market_share_pct"])}</td>
        </tr>
        """
        for idx, row in enumerate(brands, start=1)
    )


def metric_delta_cell(value: float | None, is_pp: bool = False) -> str:
    text = pp(value) if is_pp else pct(value, True)
    return f'<b class="delta {change_class(value)}">{text}</b>'


def brand_signal(row: dict[str, Any]) -> str:
    sales_yoy = row.get("sales_yoy")
    amount_yoy = row.get("amount_yoy")
    asp_yoy = row.get("asp_yoy")
    if row.get("is_bt"):
        return "BT 自有品牌：重点看份额防守与 ASP 溢价是否稳定"
    if sales_yoy is None:
        return "去年同期缺少基数：优先核对新品、品牌回填或新增 ASIN"
    if sales_yoy >= 50:
        if amount_yoy is not None and sales_yoy > amount_yoy + 15:
            return "销售额增速快于销量：ASP 或高价 SKU 结构拉动"
        return "同比高增：需要拆主力 ASIN、价格带和套组规格"
    if sales_yoy <= -20:
        return "同比下滑：需要检查主力 ASIN 流失、价格段和评价风险"
    if asp_yoy is not None and asp_yoy >= 10:
        return "ASP 上行：可能来自高价 SKU 或套组结构升级"
    if asp_yoy is not None and asp_yoy <= -10:
        return "ASP 下行：可能有低价 SKU 放量或价格竞争"
    return "结构相对稳定：继续对标 SKU 宽度、价格带和新品节奏"


def brand_change_table_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr class="{'selected-row' if row.get('is_bt') else ''}">
          <td>{idx}</td>
          <td><strong>{esc(row["brand"])}</strong></td>
          <td>{money(row["total_sales"])}</td>
          <td>{pct(row["market_share_pct"])}</td>
          <td>{num(row["total_amount"], 0)}</td>
          <td>{money(row["avg_asp"])}</td>
          <td>{num(row["asin_count"], 0)}</td>
          <td>{metric_delta_cell(row.get("sales_mom"))}</td>
          <td>{metric_delta_cell(row.get("sales_yoy"))}</td>
          <td>{metric_delta_cell(row.get("amount_yoy"))}</td>
          <td>{metric_delta_cell(row.get("asp_yoy"))}</td>
          <td class="title-cell">{esc(brand_signal(row))}</td>
        </tr>
        """
        for idx, row in enumerate(rows, start=1)
    )


def fetch_dimension_competition(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    previous_month: str,
    yoy_month: str | None,
    dim_field: str,
    denominator_sales: float,
    extra_clause: str = "",
    extra_params: tuple[Any, ...] = (),
    top_n: int = 5,
    max_rows: int = 10,
) -> list[dict[str, Any]]:
    months = [latest_month, previous_month]
    if yoy_month:
        months.append(yoy_month)
    month_placeholders = ",".join("?" for _ in months)
    base_conditions = [
        "ms.source_date = ?",
        f"ms.s_date IN ({month_placeholders})",
        f"pm.{dim_field} IS NOT NULL",
        f"pm.{dim_field} != ''",
    ]
    if extra_clause:
        base_conditions.append(extra_clause)
    where_sql = " AND ".join(base_conditions)
    base_params = (source_filter, *months, *extra_params)

    total_rows = conn.execute(
        f"""
        SELECT
            ms.s_date,
            pm.{dim_field} AS dimension_value,
            SUM(ms.sales) AS total_sales,
            SUM(ms.amount) AS total_amount,
            SUM(CASE WHEN ms.is_bt=1 THEN ms.sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN ms.is_bt=1 THEN ms.amount ELSE 0 END) AS bt_amount
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE {where_sql}
        GROUP BY ms.s_date, dimension_value
        """,
        base_params,
    ).fetchall()

    totals = {
        (row[1], row[0]): {
            "total_sales": float(row[2] or 0),
            "total_amount": float(row[3] or 0),
            "bt_sales": float(row[4] or 0),
            "bt_amount": float(row[5] or 0),
        }
        for row in total_rows
    }

    latest_conditions = [
        "ms.source_date = ?",
        "ms.s_date = ?",
        f"pm.{dim_field} IS NOT NULL",
        f"pm.{dim_field} != ''",
        "ms.brand IS NOT NULL",
        "ms.brand != ''",
        "ms.is_bt = 0",
    ]
    if extra_clause:
        latest_conditions.append(extra_clause)
    latest_where = " AND ".join(latest_conditions)
    brand_rows = conn.execute(
        f"""
        SELECT
            pm.{dim_field} AS dimension_value,
            ms.brand,
            SUM(ms.sales) AS sales
        FROM mid_monthly_sales ms
        LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
        WHERE {latest_where}
        GROUP BY dimension_value, ms.brand
        """,
        (source_filter, latest_month, *extra_params),
    ).fetchall()

    brands_by_value: dict[str, list[dict[str, Any]]] = {}
    for dimension_value, brand, sales in brand_rows:
        brands_by_value.setdefault(dimension_value, []).append({"brand": brand, "sales": float(sales or 0)})

    rows: list[dict[str, Any]] = []
    latest_values = [
        (dimension_value, values)
        for (dimension_value, month), values in totals.items()
        if month == latest_month
    ]
    latest_values.sort(key=lambda item: item[1]["total_sales"], reverse=True)
    for dimension_value, current in latest_values[:max_rows]:
        prev = totals.get((dimension_value, previous_month))
        yoy = totals.get((dimension_value, yoy_month)) if yoy_month else None
        segment_sales = current["total_sales"] or 1
        top_brands = sorted(brands_by_value.get(dimension_value, []), key=lambda item: item["sales"], reverse=True)[:top_n]
        for item in top_brands:
            item["segment_share_pct"] = item["sales"] * 100 / segment_sales
        rows.append(
            {
                "dimension_value": dimension_value,
                "total_sales": current["total_sales"],
                "market_share_pct": current["total_sales"] * 100 / denominator_sales if denominator_sales else None,
                "sales_yoy": delta(current["total_sales"], yoy["total_sales"] if yoy else None),
                "bt_share_pct": current["bt_sales"] * 100 / segment_sales,
                "bt_sales": current["bt_sales"],
                "bt_sales_yoy": delta(current["bt_sales"], yoy["bt_sales"] if yoy else None),
                "top_brands": top_brands,
            }
        )
    return rows


def top_competitor_cell(top_brands: list[dict[str, Any]], limit: int = 5) -> str:
    if not top_brands:
        return "-"
    return " / ".join(
        f'{esc(item["brand"])} {pct(item.get("segment_share_pct"))}'
        for item in top_brands[:limit]
    )


def dimension_competition_signal(row: dict[str, Any]) -> str:
    top_brands = row.get("top_brands") or []
    top_brand = top_brands[0] if top_brands else None
    bt_share = float(row.get("bt_share_pct") or 0)
    sales_yoy = row.get("sales_yoy")
    if bt_share >= 50:
        return "BT 强势段：继续守份额和利润空间"
    if top_brand and top_brand.get("segment_share_pct", 0) > bt_share + 8:
        return f'{esc(top_brand["brand"])} 主导：BT 需要补 SKU/价格带'
    if sales_yoy is not None and sales_yoy >= 30:
        return "赛道增长快：优先看新品和放量 ASIN"
    if sales_yoy is not None and sales_yoy <= -15:
        return "赛道收缩：谨慎扩张，先看存量效率"
    return "格局相对均衡：继续按价格带和主力 ASIN 下钻"


def gel_type_competition_table_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["dimension_value"])}</strong></td>
          <td>{money(row["total_sales"])}</td>
          <td>{pct(row["market_share_pct"])}</td>
          <td>{pct(row["sales_yoy"], True)}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td>{money(row["bt_sales"])}</td>
          <td>{pct(row["bt_sales_yoy"], True)}</td>
          <td class="title-cell">{top_competitor_cell(row["top_brands"])}</td>
          <td class="title-cell">{dimension_competition_signal(row)}</td>
        </tr>
        """
        for row in rows
    )


def gel_subtype_competition_table_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["dimension_value"])}</strong></td>
          <td>{money(row["total_sales"])}</td>
          <td>{pct(row["market_share_pct"])}</td>
          <td>{pct(row["sales_yoy"], True)}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td>{esc(row["top_brands"][0]["brand"]) if row["top_brands"] else "-"}</td>
          <td>{esc(row["top_brands"][1]["brand"]) if len(row["top_brands"]) > 1 else "-"}</td>
          <td class="title-cell">{top_competitor_cell(row["top_brands"])}</td>
          <td class="title-cell">{dimension_competition_signal(row)}</td>
        </tr>
        """
        for row in rows
    )


def gel_hierarchy_segment_defs() -> list[dict[str, Any]]:
    line_config = load_standard_config()["s04_product_line_segments"]["color_gel"]
    definitions = []
    for segment in line_config["segments"]:
        if segment["code"] == "s04-0":
            condition, params = "1=1", ()
        else:
            condition, params = f'{std_field("s04_segment_code")} = ?', (segment["code"],)
        definitions.append(
            {
                "code": segment["code"],
                "name": segment["name"],
                "level": segment.get("level", line_config["master_dimension"]),
                "condition": condition,
                "params": params,
                "parent": "standard",
            }
        )
    return definitions


def fetch_gel_hierarchy_competition(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    previous_month: str,
    yoy_month: str | None,
    denominator_sales: float,
    top_n: int = 5,
) -> list[dict[str, Any]]:
    months = [latest_month, previous_month]
    if yoy_month:
        months.append(yoy_month)
    month_placeholders = ",".join("?" for _ in months)

    def fetch_segment(condition_sql: str, condition_params: tuple[Any, ...]) -> tuple[dict[str, dict[str, float]], list[dict[str, Any]]]:
        total_rows = conn.execute(
            f"""
            SELECT
                std.s_date,
                SUM(std.sales) AS total_sales,
                SUM(std.amount) AS total_amount,
                SUM(CASE WHEN std.is_bt=1 THEN std.sales ELSE 0 END) AS bt_sales,
                SUM(CASE WHEN std.is_bt=1 THEN std.amount ELSE 0 END) AS bt_amount
            FROM {STANDARDIZED_COLOR_GEL_TABLE} std
            WHERE std.source_date = ?
              AND std.s_date IN ({month_placeholders})
              AND ({condition_sql})
            GROUP BY std.s_date
            """,
            (source_filter, *months, *condition_params),
        ).fetchall()
        totals = {
            row[0]: {
                "total_sales": float(row[1] or 0),
                "total_amount": float(row[2] or 0),
                "bt_sales": float(row[3] or 0),
                "bt_amount": float(row[4] or 0),
            }
            for row in total_rows
        }
        brand_rows = conn.execute(
            f"""
            SELECT std.brand, SUM(std.sales) AS sales
            FROM {STANDARDIZED_COLOR_GEL_TABLE} std
            WHERE std.source_date = ?
              AND std.s_date = ?
              AND ({condition_sql})
              AND std.brand IS NOT NULL
              AND std.brand != ''
              AND std.is_bt = 0
            GROUP BY std.brand
            ORDER BY sales DESC
            LIMIT {top_n}
            """,
            (source_filter, latest_month, *condition_params),
        ).fetchall()
        top_brands = [{"brand": row[0], "sales": float(row[1] or 0)} for row in brand_rows]
        return totals, top_brands

    segment_defs = gel_hierarchy_segment_defs()

    output: list[dict[str, Any]] = []
    for definition in segment_defs:
        totals, top_brands = fetch_segment(definition["condition"], tuple(definition["params"]))
        current = totals.get(latest_month, {"total_sales": 0, "bt_sales": 0})
        prev = totals.get(previous_month)
        yoy = totals.get(yoy_month) if yoy_month else None
        parent_sales = denominator_sales
        segment_sales = current["total_sales"] or 1
        for item in top_brands:
            item["segment_share_pct"] = item["sales"] * 100 / segment_sales
        output.append(
            {
                "code": definition["code"],
                "dimension_value": definition["name"],
                "level": definition["level"],
                "is_child": False,
                "total_sales": current["total_sales"],
                "market_share_pct": current["total_sales"] * 100 / denominator_sales if denominator_sales else None,
                "parent_share_pct": current["total_sales"] * 100 / parent_sales if parent_sales else None,
                "sales_mom": delta(current["total_sales"], prev["total_sales"] if prev else None),
                "sales_yoy": delta(current["total_sales"], yoy["total_sales"] if yoy else None),
                "bt_share_pct": current["bt_sales"] * 100 / segment_sales,
                "bt_sales": current["bt_sales"],
                "bt_sales_yoy": delta(current["bt_sales"], yoy["bt_sales"] if yoy else None),
                "top_brands": top_brands,
            }
        )
    return output


def gel_hierarchy_table_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr class="{'hierarchy-child' if row.get('is_child') else 'hierarchy-parent'}">
          <td class="hierarchy-cell"><strong><span>{esc(row["code"])}</span>{esc(row["dimension_value"])}</strong><em>{esc(row["level"])}</em></td>
          <td>{money(row["total_sales"])}</td>
          <td>{pct(row["parent_share_pct"])}</td>
          <td>{pct(row["sales_yoy"], True)}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td>{pct(row["bt_sales_yoy"], True)}</td>
          <td class="title-cell">{top_competitor_cell(row["top_brands"])}</td>
          <td class="title-cell">{dimension_competition_signal(row)}</td>
        </tr>
        """
        for row in rows
    )


def segment_product_rows(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    condition_sql: str,
    condition_params: tuple[Any, ...],
    segment_sales: float,
    is_bt: int,
    top_n: int,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT
            std.asin,
            COALESCE(MAX(NULLIF(std.brand,'')), {'"BT"' if is_bt else "'品牌未识别'"}) AS brand,
            MAX(NULLIF(std.title,'')) AS title,
            MAX(NULLIF(std.image_url,'')) AS image_url,
            SUM(std.sales) AS sales,
            SUM(std.amount) AS amount,
            AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
            AVG(CASE WHEN std.price > 0 THEN std.price END) AS price,
            MAX(NULLIF(std.s05_price_band_standard,'')) AS price_band,
            MAX(NULLIF(std.s05_color_count_standard,'')) AS color_count
        FROM {STANDARDIZED_COLOR_GEL_TABLE} std
        WHERE std.source_date = ?
          AND std.s_date = ?
          AND std.is_bt = ?
          AND ({condition_sql})
          AND std.brand IS NOT NULL
          AND std.brand != ''
        GROUP BY std.asin
        ORDER BY sales DESC
        LIMIT {top_n}
        """,
        (source_filter, latest_month, is_bt, *condition_params),
    ).fetchall()
    products = []
    for row in rows:
        sales = float(row[4] or 0)
        products.append(
            {
                "asin": row[0],
                "brand": row[1] or ("BT" if is_bt else "品牌未识别"),
                "title": row[2] or "",
                "image_url": row[3] or "",
                "sales": sales,
                "amount": float(row[5] or 0),
                "asp": float(row[6] or 0),
                "price": float(row[7] or 0),
                "price_band": row[8] or "",
                "color_count": row[9] or "",
                "segment_share_pct": sales * 100 / segment_sales if segment_sales else None,
                "product_url": f"https://www.amazon.com/dp/{row[0]}",
            }
        )
    return products


def matched_competitor_rows(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    condition_sql: str,
    condition_params: tuple[Any, ...],
    segment_sales: float,
    price_band: str,
    color_count: str | None,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    params: list[Any] = [source_filter, latest_month, *condition_params, price_band]
    color_clause = ""
    if color_count:
        color_clause = "AND std.s05_color_count_standard = ?"
        params.append(color_count)
    rows = conn.execute(
        f"""
        SELECT
            std.asin,
            COALESCE(MAX(NULLIF(std.brand,'')), '品牌未识别') AS brand,
            MAX(NULLIF(std.title,'')) AS title,
            MAX(NULLIF(std.image_url,'')) AS image_url,
            SUM(std.sales) AS sales,
            SUM(std.amount) AS amount,
            AVG(CASE WHEN std.asp > 0 THEN std.asp END) AS asp,
            AVG(CASE WHEN std.price > 0 THEN std.price END) AS price,
            MAX(NULLIF(std.s05_price_band_standard,'')) AS price_band,
            MAX(NULLIF(std.s05_color_count_standard,'')) AS color_count
        FROM {STANDARDIZED_COLOR_GEL_TABLE} std
        WHERE std.source_date = ?
          AND std.s_date = ?
          AND std.is_bt = 0
          AND ({condition_sql})
          AND std.s05_price_band_standard = ?
          {color_clause}
          AND std.brand IS NOT NULL
          AND std.brand != ''
        GROUP BY std.asin
        ORDER BY sales DESC
        LIMIT {top_n}
        """,
        tuple(params),
    ).fetchall()
    products = []
    for row in rows:
        sales = float(row[4] or 0)
        products.append(
            {
                "asin": row[0],
                "brand": row[1] or "品牌未识别",
                "title": row[2] or "",
                "image_url": row[3] or "",
                "sales": sales,
                "amount": float(row[5] or 0),
                "asp": float(row[6] or 0),
                "price": float(row[7] or 0),
                "price_band": row[8] or "",
                "color_count": row[9] or "",
                "segment_share_pct": sales * 100 / segment_sales if segment_sales else None,
                "product_url": f"https://www.amazon.com/dp/{row[0]}",
            }
        )
    return products


def fetch_gel_hierarchy_product_benchmarks(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    bt_top_n: int = 3,
    competitor_top_n: int = 3,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for definition in gel_hierarchy_segment_defs():
        condition_sql = definition["condition"]
        condition_params = tuple(definition["params"])
        segment_sales = float(
            conn.execute(
                f"""
                SELECT SUM(std.sales)
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date = ?
                  AND std.s_date = ?
                  AND ({condition_sql})
                """,
                (source_filter, latest_month, *condition_params),
            ).fetchone()[0]
            or 0
        )
        bt_products = segment_product_rows(
            conn,
            source_filter,
            latest_month,
            condition_sql,
            condition_params,
            segment_sales,
            1,
            bt_top_n,
        )
        competitor_products = segment_product_rows(
            conn,
            source_filter,
            latest_month,
            condition_sql,
            condition_params,
            segment_sales,
            0,
            competitor_top_n,
        )
        aligned_rows = []
        for bt_product in bt_products:
            price_band = bt_product.get("price_band") or ""
            color_count = bt_product.get("color_count") or ""
            exact_matches = []
            price_matches = []
            if price_band and price_band != UNMAPPED and color_count and color_count != UNMAPPED:
                exact_matches = matched_competitor_rows(
                    conn,
                    source_filter,
                    latest_month,
                    condition_sql,
                    condition_params,
                    segment_sales,
                    price_band,
                    color_count,
                    top_n=3,
                )
            if not exact_matches and price_band and price_band != UNMAPPED:
                price_matches = matched_competitor_rows(
                    conn,
                    source_filter,
                    latest_month,
                    condition_sql,
                    condition_params,
                    segment_sales,
                    price_band,
                    None,
                    top_n=3,
                )
            aligned_rows.append(
                {
                    "bt_product": bt_product,
                    "competitors": exact_matches or price_matches,
                    "match_scope": "同价格段 + 同颜色支数" if exact_matches else "仅同价格段",
                    "is_exact": bool(exact_matches),
                }
            )
        output.append(
            {
                "code": definition["code"],
                "name": definition["name"],
                "level": definition["level"],
                "segment_sales": segment_sales,
                "bt_products": bt_products,
                "competitor_products": competitor_products,
                "aligned_rows": aligned_rows,
            }
        )
    return output


def learning_signal(item: dict[str, Any], idx: int) -> str:
    price_band = item.get("price_band") or ""
    color_count = item.get("color_count") or ""
    if idx == 1:
        return "优先拆解：该细分头部锚点"
    if "60+" in price_band or "55" in color_count or "100" in color_count:
        return "学习套组容量和高客单表达"
    if price_band in {"5-9.99", "10-14.99"}:
        return "学习低价带转化和标题卖点"
    return "对标图片、标题、规格组合"


def visible_dimension_value(value: Any) -> str:
    text = str(value or "").strip()
    return "" if not text or text == UNMAPPED else text


def product_tags_html(item: dict[str, Any]) -> str:
    tags = []
    for key in ("price_band", "color_count"):
        value = visible_dimension_value(item.get(key))
        if value:
            tags.append(f"<span>{esc(value)}</span>")
    if not tags:
        return ""
    return f'<div class="product-tags">{"".join(tags)}</div>'


def bt_product_cards(products: list[dict[str, Any]], group: str = "bt") -> str:
    if not products:
        return '<div class="empty-state">该分层暂无产品进入统计。</div>'
    cards = []
    for idx, item in enumerate(products, start=1):
        title = item["title"]
        is_competitor = group == "competitor"
        cards.append(
            f"""
            <article class="bt-product-card {'competitor-product-card' if is_competitor else ''}">
              <div class="bt-product-rank">#{idx}</div>
              <a class="bt-product-image" href="{esc(item["product_url"])}" target="_blank" rel="noreferrer">
                <img src="{esc(item["image_url"])}" alt="{esc(item["asin"])} product image" loading="lazy" onerror="this.closest('.bt-product-image').classList.add('image-failed'); this.remove();" />
              </a>
              <div class="bt-product-meta">
                <a href="{esc(item["product_url"])}" target="_blank" rel="noreferrer">{esc(item["asin"])}</a>
                <div class="product-brand">{esc(item.get("brand") or ("竞品" if is_competitor else "BT"))}</div>
                <h3>{esc(title[:72])}</h3>
                <p>{money(item["sales"])} / {num(item["amount"], 0)} 件 / ASP {money(item["asp"])}</p>
                {product_tags_html(item)}
                <strong>占该分层 {pct(item["segment_share_pct"])}</strong>
                <span>{esc(learning_signal(item, idx) if is_competitor else ('经典款' if idx == 1 else '主力款'))}</span>
              </div>
            </article>
            """
        )
    return "".join(cards)


def benchmark_product_cell(item: dict[str, Any] | None, label: str = "") -> str:
    if not item:
        return '<div class="empty-state">暂无同维竞品</div>'
    title = item.get("title") or ""
    return f"""
    <div class="benchmark-product-cell">
      <a class="benchmark-product-image" href="{esc(item["product_url"])}" target="_blank" rel="noreferrer">
        <img src="{esc(item.get("image_url", ""))}" alt="{esc(item["asin"])} product image" loading="lazy" onerror="this.closest('.benchmark-product-image').classList.add('image-failed'); this.remove();" />
      </a>
      <div class="benchmark-product-copy">
        <div class="benchmark-product-topline"><span>{esc(label)}</span><a href="{esc(item["product_url"])}" target="_blank" rel="noreferrer">{esc(item["asin"])}</a></div>
        <strong>{esc(item.get("brand") or "-")}</strong>
        <p>{esc(title[:96])}</p>
        <em>{money(item.get("sales"))} / ASP {money(item.get("asp"))}</em>
      </div>
    </div>
    """


def aligned_competitor_cells(items: list[dict[str, Any]]) -> str:
    if not items:
        return '<div class="aligned-empty">没有找到同价格段、同支数竞品；需要扩展到相邻支数或人工挑样。</div>'
    return "".join(benchmark_product_cell(item, f"竞品 #{idx}") for idx, item in enumerate(items, start=1))


def aligned_benchmark_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="5" class="empty-state">该胶体类型暂无可对齐 BT 产品。</td></tr>'
    output = []
    for row in rows:
        bt_product = row["bt_product"]
        competitors = row.get("competitors", [])
        best_competitor = competitors[0] if competitors else None
        price_band = visible_dimension_value(bt_product.get("price_band")) or "-"
        color_count = visible_dimension_value(bt_product.get("color_count")) or "-"
        sales_gap = (
            float(best_competitor.get("sales") or 0) - float(bt_product.get("sales") or 0)
            if best_competitor
            else None
        )
        output.append(
            f"""
            <tr>
              <td>{benchmark_product_cell(bt_product, "BT")}</td>
              <td><strong>{esc(price_band)}</strong><span>{esc(color_count)}</span></td>
              <td><span class="match-scope {'exact' if row.get('is_exact') else 'fallback'}">{esc(row["match_scope"])}</span></td>
              <td>{aligned_competitor_cells(competitors)}</td>
              <td class="title-cell">{esc(aligned_benchmark_signal(bt_product, best_competitor, sales_gap, row.get("is_exact")))}</td>
            </tr>
            """
        )
    return "".join(output)


def aligned_benchmark_signal(
    bt_product: dict[str, Any],
    competitor: dict[str, Any] | None,
    sales_gap: float | None,
    is_exact: bool,
) -> str:
    if not competitor:
        return "缺少严格同维竞品：可人工补相邻支数/相邻价格段样本"

    bt_sales = float(bt_product.get("sales") or 0)
    competitor_sales = float(competitor.get("sales") or 0)
    bt_asp = float(bt_product.get("asp") or 0)
    competitor_asp = float(competitor.get("asp") or 0)
    sales_gap_pct = (competitor_sales - bt_sales) * 100.0 / bt_sales if bt_sales else None
    asp_gap_pct = (competitor_asp - bt_asp) * 100.0 / bt_asp if bt_asp else None
    asp_note = ""
    if asp_gap_pct is not None:
        if abs(asp_gap_pct) < 1:
            asp_note = "，ASP 基本持平"
        else:
            asp_note = f"，竞品 ASP {'高' if asp_gap_pct > 0 else '低'} {abs(asp_gap_pct):.1f}%"

    if not is_exact:
        return f"仅同价位参考：支数不完全一致{asp_note}，先看规格组合、主图和标题卖点"
    if sales_gap is not None and sales_gap > 0:
        gap = f"高 {sales_gap_pct:.1f}%" if sales_gap_pct is not None else "更高"
        return f"竞品同维销售额{gap}{asp_note}，优先学习主图、标题卖点、评价表达和价格锚点"
    gap = f"高 {abs(sales_gap_pct):.1f}%" if sales_gap_pct is not None else "领先"
    return f"BT 同维销售额{gap}{asp_note}，重点防守该规格，检查利润和供给稳定性"


def product_benchmark_section(segments: list[dict[str, Any]]) -> str:
    buttons = []
    panels = []
    for idx, segment in enumerate(segments):
        safe_id = "product-benchmark-" + segment["code"].replace(".", "-")
        active = idx == 0
        buttons.append(
            f'<button class="segment-button {"is-active" if active else ""}" type="button" data-product-segment-target="{safe_id}">{esc(segment["code"])} {esc(segment["name"])}</button>'
        )
        bt_products = segment.get("bt_products", [])
        competitor_products = segment.get("competitor_products", [])
        aligned_rows = segment.get("aligned_rows", [])
        panels.append(
            f"""
            <div class="segment-products {'is-active' if active else ''}" id="{safe_id}" data-product-segment-panel {'hidden' if not active else ''}>
              <div class="segment-products-head">
                <strong>{esc(segment["code"])} {esc(segment["name"])}</strong>
                <span>分层销售额 {money_short(segment["segment_sales"])}</span>
              </div>
              <div class="benchmark-columns">
                <div class="benchmark-column">
                  <div class="benchmark-title"><strong>BT 主力 ASIN</strong><span>看防守和复购效率</span></div>
                  <div class="bt-product-grid compact">{bt_product_cards(bt_products, "bt")}</div>
                </div>
                <div class="benchmark-column">
                  <div class="benchmark-title"><strong>Top3 竞品可学习 ASIN</strong><span>看图片、标题、规格和价格锚点</span></div>
                  <div class="bt-product-grid compact">{bt_product_cards(competitor_products, "competitor")}</div>
                </div>
              </div>
              <div class="aligned-benchmark">
                <div class="benchmark-title"><strong>同价格段 × 同颜色支数对标</strong><span>先看严格同维；没有严格同维时标注仅同价格段</span></div>
                <div class="table-wrap">
                  <table class="aligned-benchmark-table">
                    <thead><tr><th>BT 本品</th><th>同维口径</th><th>匹配范围</th><th>竞品对照 ASIN</th><th>定位判断</th></tr></thead>
                    <tbody>{aligned_benchmark_rows(aligned_rows)}</tbody>
                  </table>
                </div>
              </div>
            </div>
            """
        )
    return f"""
    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">Product Benchmark</div><h2>BT vs Top3 竞品：按胶体类型找可学习 ASIN</h2><p class="panel-desc">先看胶体类型内的头部 ASIN，再用同价格段、同颜色支数做平行对照，避免把不同规格和价位的产品误判为同一竞争组。</p></div>
      </div>
      <div class="segment-switcher">{''.join(buttons)}</div>
      {''.join(panels)}
    </section>
    """


def color_count_bucket_defs() -> list[dict[str, Any]]:
    dimension = standard_cross_dimension("color_gel", "color_count")
    field = std_field("s05_color_count_standard")
    values = list(dimension["standard_values"])
    if dimension.get("include_unmapped_bucket") and UNMAPPED not in values:
        values.append(UNMAPPED)
    buckets = [
        {"name": value, "condition": f"{field} = ?", "params": (value,)}
        for value in values
    ]
    return buckets


def _fetch_gel_hierarchy_bucket_distribution(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    yoy_month: str | None,
    bucket_defs: list[dict[str, Any]],
    previous_month: str | None = None,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    months = [latest_month]
    for month in [previous_month, yoy_month]:
        if month and month not in months:
            months.append(month)
    month_placeholders = ",".join("?" for _ in months)

    for definition in gel_hierarchy_segment_defs():
        condition_sql = definition["condition"]
        condition_params = tuple(definition["params"])
        segment_sales = float(
            conn.execute(
                f"""
                SELECT SUM(std.sales)
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date = ?
                  AND std.s_date = ?
                  AND ({condition_sql})
                """,
                (source_filter, latest_month, *condition_params),
            ).fetchone()[0]
            or 0
        )
        rows = []
        for bucket in bucket_defs:
            bucket_sql = bucket["condition"]
            bucket_params = tuple(bucket.get("params", ()))
            total_rows = conn.execute(
                f"""
                SELECT
                    std.s_date,
                    SUM(std.sales) AS total_sales,
                    SUM(std.amount) AS total_amount,
                    SUM(CASE WHEN std.is_bt=1 THEN std.sales ELSE 0 END) AS bt_sales,
                    SUM(CASE WHEN std.is_bt=1 THEN std.amount ELSE 0 END) AS bt_amount,
                    SUM(CASE WHEN std.is_bt=1 THEN COALESCE(std.operation_bonus_profit, 0) ELSE 0 END) AS bt_operation_profit
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date = ?
                  AND std.s_date IN ({month_placeholders})
                  AND ({condition_sql})
                  AND ({bucket_sql})
                GROUP BY std.s_date
                """,
                (source_filter, *months, *condition_params, *bucket_params),
            ).fetchall()
            totals = {
                row[0]: {
                    "total_sales": float(row[1] or 0),
                    "total_amount": float(row[2] or 0),
                    "bt_sales": float(row[3] or 0),
                    "bt_amount": float(row[4] or 0),
                    "bt_operation_profit": float(row[5] or 0),
                }
                for row in total_rows
            }
            current = totals.get(
                latest_month,
                {"total_sales": 0, "total_amount": 0, "bt_sales": 0, "bt_amount": 0, "bt_operation_profit": 0},
            )
            previous = totals.get(previous_month) if previous_month else None
            yoy = totals.get(yoy_month) if yoy_month else None
            bucket_sales = current["total_sales"]
            bt_top_rows = conn.execute(
                f"""
                SELECT
                    std.asin,
                    MAX(NULLIF(std.title,'')) AS title,
                    MAX(NULLIF(std.image_url,'')) AS image_url,
                    SUM(std.sales) AS sales
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date = ?
                  AND std.s_date = ?
                  AND std.is_bt = 1
                  AND ({condition_sql})
                  AND ({bucket_sql})
                  GROUP BY std.asin
                  ORDER BY sales DESC
                  LIMIT 5
                """,
                (source_filter, latest_month, *condition_params, *bucket_params),
            ).fetchall()
            market_top_rows = conn.execute(
                f"""
                SELECT
                    std.asin,
                    COALESCE(NULLIF(MAX(std.brand),''), '品牌未识别') AS brand,
                    MAX(NULLIF(std.title,'')) AS title,
                    MAX(NULLIF(std.image_url,'')) AS image_url,
                    SUM(std.sales) AS sales
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date = ?
                  AND std.s_date = ?
                  AND ({condition_sql})
                  AND ({bucket_sql})
                GROUP BY std.asin
                ORDER BY sales DESC
                LIMIT 5
                """,
                (source_filter, latest_month, *condition_params, *bucket_params),
            ).fetchall()
            competitor_top = conn.execute(
                f"""
                SELECT
                    COALESCE(NULLIF(std.brand,''), '品牌未识别') AS brand,
                    std.asin,
                    SUM(std.sales) AS sales
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date = ?
                  AND std.s_date = ?
                  AND std.is_bt = 0
                  AND ({condition_sql})
                  AND ({bucket_sql})
                  AND std.brand IS NOT NULL
                  AND std.brand != ''
                GROUP BY std.brand, std.asin
                ORDER BY sales DESC
                LIMIT 1
                """,
                (source_filter, latest_month, *condition_params, *bucket_params),
            ).fetchone()
            rows.append(
                {
                    "bucket": bucket["name"],
                    "total_sales": bucket_sales,
                    "total_amount": current.get("total_amount", 0),
                    "share_pct": bucket_sales * 100 / segment_sales if segment_sales else None,
                    "sales_yoy": delta(bucket_sales, yoy["total_sales"] if yoy else None),
                    "sales_mom": delta(bucket_sales, previous["total_sales"] if previous else None),
                    "bt_sales": current.get("bt_sales", 0),
                    "bt_amount": current.get("bt_amount", 0),
                    "bt_share_pct": current["bt_sales"] * 100 / bucket_sales if bucket_sales else None,
                    "bt_profit_rate_pct": current.get("bt_operation_profit", 0) * 100 / current.get("bt_sales", 0)
                    if current.get("bt_sales", 0)
                    else None,
                    "bt_top_asins": [
                        {
                            "asin": top[0],
                            "title": top[1] or "",
                            "image_url": top[2] or "",
                            "sales": float(top[3] or 0),
                        }
                        for top in bt_top_rows
                    ],
                    "market_top_asins": [
                        {
                            "asin": top[0],
                            "brand": top[1] or "品牌未识别",
                            "title": top[2] or "",
                            "image_url": top[3] or "",
                            "sales": float(top[4] or 0),
                        }
                        for top in market_top_rows
                    ],
                    "bt_sku": {
                        "asin": bt_top_rows[0][0],
                        "title": bt_top_rows[0][1] or "",
                        "image_url": bt_top_rows[0][2] or "",
                        "sales": float(bt_top_rows[0][3] or 0),
                    }
                    if bt_top_rows
                    else None,
                    "competitor": {
                        "brand": competitor_top[0],
                        "asin": competitor_top[1],
                        "sales": float(competitor_top[2] or 0),
                        "segment_share_pct": float(competitor_top[2] or 0) * 100 / bucket_sales if bucket_sales else None,
                    }
                    if competitor_top
                    else None,
                }
            )
        output.append(
            {
                "code": definition["code"],
                "name": definition["name"],
                "segment_sales": segment_sales,
                "rows": rows,
            }
        )
    return output


def fetch_gel_hierarchy_color_count_distribution(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    yoy_month: str | None,
    previous_month: str | None = None,
) -> list[dict[str, Any]]:
    return _fetch_gel_hierarchy_bucket_distribution(
        conn,
        source_filter,
        latest_month,
        yoy_month,
        color_count_bucket_defs(),
        previous_month,
    )


def mini_sku_cell(item: dict[str, Any] | None) -> str:
    if not item:
        return "-"
    return f"""
    <div class="sku-mini">
      <a class="sku-mini-img" href="https://www.amazon.com/dp/{esc(item["asin"])}" target="_blank" rel="noreferrer">
        <img src="{esc(item.get("image_url", ""))}" alt="{esc(item["asin"])} product image" loading="lazy" onerror="this.closest('.sku-mini-img').classList.add('image-failed'); this.remove();" />
      </a>
      <div><a href="https://www.amazon.com/dp/{esc(item["asin"])}" target="_blank" rel="noreferrer">{esc(item["asin"])}</a><span>{money_short(item.get("sales"))}</span></div>
    </div>
    """


def competitor_sku_cell(item: dict[str, Any] | None) -> str:
    if not item:
        return "-"
    return f'{esc(item["brand"])} / <a href="https://www.amazon.com/dp/{esc(item["asin"])}" target="_blank" rel="noreferrer">{esc(item["asin"])}</a> / {pct(item.get("segment_share_pct"))}'


def color_count_signal(row: dict[str, Any]) -> str:
    sales = float(row.get("total_sales") or 0)
    bt_share = row.get("bt_share_pct")
    sales_yoy = row.get("sales_yoy")
    if sales <= 0:
        return "-"
    if bt_share is not None and bt_share >= 50:
        return "BT 核心战场"
    if bt_share is not None and bt_share <= 10:
        return "BT 低配，优先看竞品 SKU"
    if sales_yoy is not None and sales_yoy >= 30:
        return "增长机会带"
    if sales_yoy is not None and sales_yoy <= -20:
        return "收缩带，谨慎扩张"
    return "稳定带，继续看主力款效率"


def price_band_signal(row: dict[str, Any]) -> str:
    sales = float(row.get("total_sales") or 0)
    bt_share = row.get("bt_share_pct")
    sales_yoy = row.get("sales_yoy")
    share_pct = row.get("share_pct") or 0
    if sales <= 0:
        return "-"
    if bt_share is not None and bt_share <= 20 and share_pct >= 5:
        return "补位：优先拆竞品 SKU 和 BT 缺口"
    if bt_share is not None and bt_share >= 50 and share_pct >= 3:
        return "强势：防守利润与主力款供给"
    if sales_yoy is not None and sales_yoy >= 50:
        return "增长：判断是否跟进新品/套组"
    if share_pct < 1:
        return "长尾：低优先级观察"
    return "对标：看主力 SKU 与价格锚点"


def color_count_distribution_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["bucket"])}</strong></td>
          <td>{pct(row["share_pct"])}</td>
          <td>{pct(row["sales_yoy"], True)}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td>{mini_sku_cell(row.get("bt_sku"))}</td>
          <td>{competitor_sku_cell(row.get("competitor"))}</td>
          <td class="title-cell">{esc(color_count_signal(row))}</td>
        </tr>
        """
        for row in rows
    )


def color_count_distribution_section(segments: list[dict[str, Any]]) -> str:
    buttons = []
    panels = []
    for idx, segment in enumerate(segments):
        safe_id = "count-dist-" + segment["code"].replace(".", "-")
        active = idx == 0
        buttons.append(
            f'<button class="segment-button {"is-active" if active else ""}" type="button" data-count-segment-target="{safe_id}">{esc(segment["code"])} {esc(segment["name"])}</button>'
        )
        panels.append(
            f"""
            <div class="segment-products {'is-active' if active else ''}" id="{safe_id}" data-count-segment-panel {'hidden' if not active else ''}>
              <div class="segment-products-head">
                <strong>{esc(segment["code"])} {esc(segment["name"])}</strong>
                <span>分层销售额 {money_short(segment["segment_sales"])}</span>
              </div>
              <div class="table-wrap">
                <table class="count-distribution-table">
                  <thead><tr><th>颜色支数</th><th>销售额占比</th><th>YoY</th><th>BT 占比</th><th>BT 主力SKU</th><th>主要竞品 #1</th><th>判断</th></tr></thead>
                  <tbody>{color_count_distribution_rows(segment["rows"])}</tbody>
                </table>
              </div>
            </div>
            """
        )
    return f"""
    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">SKU Spec</div><h2>按颜色支数看产品规格</h2><p class="panel-desc">按 1色、6色、20色、大套组等标准支数查看各胶体类型的市场占比、增长、BT 占比和主要竞品。</p></div>
      </div>
      <div class="segment-switcher">{''.join(buttons)}</div>
      {''.join(panels)}
    </section>
    """


def price_bucket_defs() -> list[dict[str, Any]]:
    dimension = standard_cross_dimension("color_gel", "price_range")
    field = std_field("s05_price_band_standard")
    buckets = [
        {"name": value, "condition": f"{field} = ?", "params": (value,)}
        for value in dimension["standard_values"]
    ]
    return buckets


def fetch_gel_hierarchy_price_distribution(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    yoy_month: str | None,
    previous_month: str | None = None,
) -> list[dict[str, Any]]:
    return _fetch_gel_hierarchy_bucket_distribution(
        conn,
        source_filter,
        latest_month,
        yoy_month,
        price_bucket_defs(),
        previous_month,
    )


def price_distribution_rows(rows: list[dict[str, Any]]) -> str:
    visible_rows = [row for row in rows if float(row.get("total_sales") or 0) > 0]
    if not visible_rows:
        return '<tr><td colspan="8" class="empty-state">该分层暂无价格段数据。</td></tr>'
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["bucket"])}</strong></td>
          <td>{money_short(row["total_sales"])}</td>
          <td>{pct(row["share_pct"])}</td>
          <td>{pct(row["sales_yoy"], True)}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td>{mini_sku_cell(row.get("bt_sku"))}</td>
          <td>{competitor_sku_cell(row.get("competitor"))}</td>
          <td class="title-cell">{esc(price_band_signal(row))}</td>
        </tr>
        """
        for row in visible_rows
    )


def price_distribution_section(segments: list[dict[str, Any]]) -> str:
    buttons = []
    panels = []
    for idx, segment in enumerate(segments):
        safe_id = "price-dist-" + segment["code"].replace(".", "-")
        active = idx == 0
        buttons.append(
            f'<button class="segment-button {"is-active" if active else ""}" type="button" data-price-segment-target="{safe_id}">{esc(segment["code"])} {esc(segment["name"])}</button>'
        )
        panels.append(
            f"""
            <div class="segment-products {'is-active' if active else ''}" id="{safe_id}" data-price-segment-panel {'hidden' if not active else ''}>
              <div class="segment-products-head">
                <strong>{esc(segment["code"])} {esc(segment["name"])}</strong>
                <span>分层销售额 {money_short(segment["segment_sales"])}</span>
              </div>
              <div class="table-wrap">
                <table class="count-distribution-table">
                  <thead><tr><th>价格段</th><th>销售额</th><th>销售额占比</th><th>YoY</th><th>BT 占比</th><th>BT 主力SKU</th><th>主要竞品 #1</th><th>备注</th></tr></thead>
                  <tbody>{price_distribution_rows(segment["rows"])}</tbody>
                </table>
              </div>
            </div>
            """
        )
    return f"""
    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">Price Bands</div><h2>按价格带看竞争机会</h2><p class="panel-desc">价格段按 AMZ 标准枚举重算，优先用实际价格拆分 45+ 区间；用于识别各胶体类型里 BT 的价格带优势和竞品主力 SKU。</p></div>
      </div>
      <div class="segment-switcher">{''.join(buttons)}</div>
      {''.join(panels)}
    </section>
    """


ATTRIBUTE_DIMENSIONS = [
    {
        "label": "合规状态（HEMA）",
        "field": "s05_compliance_standard",
        "note": "当前只有 HEMA 来源，TPO 字段缺失，暂按 HEMA 有/无 + TPO缺失展示。",
    },
    {
        "label": "瓶身工艺",
        "field": "s05_bottle_craft_standard",
        "note": "对应原始字段 color_gel_one_color_one_impression，一色一印视为差异化瓶身工艺。",
    },
    {
        "label": "颜色族",
        "field": "s05_color_family_standard",
        "note": "用于判断颜色结构里的 BT 优势/弱势，不展开为主导航。",
    },
]


def fetch_attribute_dimension_summary(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    yoy_month: str | None,
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    latest_total = float(
        conn.execute(
            f"""
            SELECT SUM(sales)
            FROM {STANDARDIZED_COLOR_GEL_TABLE}
            WHERE source_date=? AND s_date=?
            """,
            (source_filter, latest_month),
        ).fetchone()[0]
        or 0
    )
    months = [latest_month]
    if yoy_month:
        months.append(yoy_month)
    month_placeholders = ",".join("?" for _ in months)

    for dim in ATTRIBUTE_DIMENSIONS:
        field = std_field(dim["field"])
        rows = conn.execute(
            f"""
            SELECT
                std.s_date,
                {field} AS dimension_value,
                SUM(std.sales) AS total_sales,
                SUM(CASE WHEN std.is_bt=1 THEN std.sales ELSE 0 END) AS bt_sales,
                COUNT(DISTINCT std.asin) AS asin_count
            FROM {STANDARDIZED_COLOR_GEL_TABLE} std
            WHERE std.source_date=?
              AND std.s_date IN ({month_placeholders})
              AND {field} IS NOT NULL
              AND {field} != ''
              AND {field} != ?
            GROUP BY std.s_date, {field}
            """,
            (source_filter, *months, UNMAPPED),
        ).fetchall()
        by_key = {(row[1], row[0]): row for row in rows}
        values = sorted(
            {row[1] for row in rows if row[0] == latest_month},
            key=lambda value: float(by_key[(value, latest_month)][2] or 0),
            reverse=True,
        )
        for value in values:
            current = by_key[(value, latest_month)]
            yoy = by_key.get((value, yoy_month)) if yoy_month else None
            total_sales = float(current[2] or 0)
            bt_sales = float(current[3] or 0)
            bt_top = conn.execute(
                f"""
                SELECT std.asin, MAX(NULLIF(std.title,'')), MAX(NULLIF(std.image_url,'')), SUM(std.sales)
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date=?
                  AND std.s_date=?
                  AND std.is_bt=1
                  AND {field}=?
                GROUP BY std.asin
                ORDER BY SUM(std.sales) DESC
                LIMIT 1
                """,
                (source_filter, latest_month, value),
            ).fetchone()
            competitor_top = conn.execute(
                f"""
                SELECT COALESCE(NULLIF(std.brand,''), '品牌未识别'), std.asin, SUM(std.sales)
                FROM {STANDARDIZED_COLOR_GEL_TABLE} std
                WHERE std.source_date=?
                  AND std.s_date=?
                  AND std.is_bt=0
                  AND {field}=?
                  AND std.brand IS NOT NULL
                  AND std.brand != ''
                GROUP BY std.brand, std.asin
                ORDER BY SUM(std.sales) DESC
                LIMIT 1
                """,
                (source_filter, latest_month, value),
            ).fetchone()
            output.append(
                {
                    "dimension": dim["label"],
                    "note": dim["note"],
                    "value": value,
                    "total_sales": total_sales,
                    "market_share_pct": total_sales * 100 / latest_total if latest_total else None,
                    "sales_yoy": delta(total_sales, float(yoy[2] or 0) if yoy else None),
                    "bt_share_pct": bt_sales * 100 / total_sales if total_sales else None,
                    "asin_count": int(current[4] or 0),
                    "bt_sku": {
                        "asin": bt_top[0],
                        "title": bt_top[1] or "",
                        "image_url": bt_top[2] or "",
                        "sales": float(bt_top[3] or 0),
                    }
                    if bt_top
                    else None,
                    "competitor": {
                        "brand": competitor_top[0],
                        "asin": competitor_top[1],
                        "sales": float(competitor_top[2] or 0),
                        "segment_share_pct": float(competitor_top[2] or 0) * 100 / total_sales if total_sales else None,
                    }
                    if competitor_top
                    else None,
                }
            )
    return output


def attribute_signal(row: dict[str, Any], market_bt_share: float) -> str:
    total_sales = float(row.get("total_sales") or 0)
    bt_share = row.get("bt_share_pct")
    value = str(row.get("value") or "")
    if total_sales <= 0:
        return "-"
    if bt_share is not None and bt_share >= market_bt_share + 15:
        return "BT 优势板块：沉淀主图、标题和组合卖点，优先防守供给与利润。"
    if bt_share is not None and bt_share <= market_bt_share - 10 and total_sales >= 100_000:
        return "BT 劣势板块：优先拆竞品主力 ASIN，判断是否补 SKU 或改表达。"
    if "无HEMA" in value:
        return "合规差异板块：适合做安全卖点，但需补 TPO 字段后再扩结论。"
    if value == "一色一印":
        return "工艺差异板块：BT 当前低配，重点学习竞品包装、套组和视觉表达。"
    return "结构观察板块：继续结合胶体、支数、价格做组合判断。"


def attribute_dimension_rows(rows: list[dict[str, Any]], market_bt_share: float) -> str:
    if not rows:
        return '<tr><td colspan="9" class="empty-state">暂无可用产品属性数据。</td></tr>'
    return "".join(
        f"""
        <tr>
          <td><strong>{esc(row["dimension"])}</strong></td>
          <td>{esc(row["value"])}</td>
          <td>{money_short(row["total_sales"])}</td>
          <td>{pct(row["market_share_pct"])}</td>
          <td>{pct(row["sales_yoy"], True)}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td>{mini_sku_cell(row.get("bt_sku"))}</td>
          <td>{competitor_sku_cell(row.get("competitor"))}</td>
          <td class="title-cell">{esc(attribute_signal(row, market_bt_share))}</td>
        </tr>
        """
        for row in rows
    )


def fetch_attribute_combo_opportunities(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
    market_bt_share: float,
    limit: int = 12,
) -> list[dict[str, Any]]:
    fields = [
        ("胶体", "s05_gel_type_standard"),
        ("合规", "s05_compliance_standard"),
        ("瓶身", "s05_bottle_craft_standard"),
        ("支数", "s05_color_count_standard"),
        ("价格", "s05_price_band_standard"),
    ]
    select_expr = ", ".join(std_field(field) for _, field in fields)
    not_empty = " AND ".join(
        f"{std_field(field)} IS NOT NULL AND {std_field(field)} != '' AND {std_field(field)} != ?"
        for _, field in fields
    )
    rows = conn.execute(
        f"""
        SELECT
            {select_expr},
            SUM(std.sales) AS total_sales,
            SUM(CASE WHEN std.is_bt=1 THEN std.sales ELSE 0 END) AS bt_sales,
            COUNT(DISTINCT std.asin) AS asin_count
        FROM {STANDARDIZED_COLOR_GEL_TABLE} std
        WHERE std.source_date=?
          AND std.s_date=?
          AND {not_empty}
        GROUP BY {select_expr}
        HAVING SUM(std.sales) > 30000
        """,
        (source_filter, latest_month, *(UNMAPPED for _ in fields)),
    ).fetchall()

    output = []
    for row in rows:
        values = list(row[: len(fields)])
        total_sales = float(row[len(fields)] or 0)
        bt_sales = float(row[len(fields) + 1] or 0)
        bt_share = bt_sales * 100 / total_sales if total_sales else None
        gap_pp = (market_bt_share - bt_share) if bt_share is not None else None
        gap_sales = total_sales * max(gap_pp or 0, 0) / 100
        advantage_sales = total_sales * max((bt_share or 0) - market_bt_share, 0) / 100
        filters = " AND ".join(f"{std_field(field)}=?" for _, field in fields)
        bt_top = conn.execute(
            f"""
            SELECT std.asin, MAX(NULLIF(std.title,'')), MAX(NULLIF(std.image_url,'')), SUM(std.sales)
            FROM {STANDARDIZED_COLOR_GEL_TABLE} std
            WHERE std.source_date=?
              AND std.s_date=?
              AND std.is_bt=1
              AND {filters}
            GROUP BY std.asin
            ORDER BY SUM(std.sales) DESC
            LIMIT 1
            """,
            (source_filter, latest_month, *values),
        ).fetchone()
        competitor_top = conn.execute(
            f"""
            SELECT COALESCE(NULLIF(std.brand,''), '品牌未识别'), std.asin, SUM(std.sales)
            FROM {STANDARDIZED_COLOR_GEL_TABLE} std
            WHERE std.source_date=?
              AND std.s_date=?
              AND std.is_bt=0
              AND {filters}
              AND std.brand IS NOT NULL
              AND std.brand != ''
            GROUP BY std.brand, std.asin
            ORDER BY SUM(std.sales) DESC
            LIMIT 1
            """,
            (source_filter, latest_month, *values),
        ).fetchone()
        if bt_share is not None and gap_pp is not None and gap_pp >= 10:
            status = "劣势补位"
            priority = 3
        elif bt_share is not None and bt_share >= market_bt_share + 15:
            status = "优势防守"
            priority = 2
        else:
            status = "对标观察"
            priority = 1
        output.append(
            {
                "values": dict(zip((label for label, _ in fields), values)),
                "total_sales": total_sales,
                "bt_share_pct": bt_share,
                "gap_pp": gap_pp,
                "gap_sales": gap_sales,
                "advantage_sales": advantage_sales,
                "status": status,
                "priority": priority,
                "bt_sku": {
                    "asin": bt_top[0],
                    "title": bt_top[1] or "",
                    "image_url": bt_top[2] or "",
                    "sales": float(bt_top[3] or 0),
                }
                if bt_top
                else None,
                "competitor": {
                    "brand": competitor_top[0],
                    "asin": competitor_top[1],
                    "sales": float(competitor_top[2] or 0),
                    "segment_share_pct": float(competitor_top[2] or 0) * 100 / total_sales if total_sales else None,
                }
                if competitor_top
                else None,
            }
        )
    weakness = [item for item in output if item["status"] == "劣势补位"]
    advantage = [item for item in output if item["status"] == "优势防守"]
    observe = [item for item in output if item["status"] == "对标观察"]
    weakness.sort(key=lambda item: (item["gap_sales"], item["total_sales"]), reverse=True)
    advantage.sort(key=lambda item: (item["advantage_sales"], item["total_sales"]), reverse=True)
    observe.sort(key=lambda item: item["total_sales"], reverse=True)
    selected = weakness[:7] + advantage[:5]
    if len(selected) < limit:
        selected += observe[: limit - len(selected)]
    return selected[:limit]


def combo_signal(row: dict[str, Any]) -> str:
    if row["status"] == "劣势补位":
        return f"BT 低于大盘约 {pp(row.get('gap_pp'))}，先学习竞品同组合 ASIN，再判断是否补产品或改主图卖点。"
    if row["status"] == "优势防守":
        return "BT 高于大盘，优先防守该组合的供给、价格和评价表达。"
    return "先观察规模和竞品表达；若增长继续，再进入单 ASIN 拆解。"


def combo_values_cell(values: dict[str, Any]) -> str:
    order = ["胶体", "合规", "瓶身", "支数", "价格"]
    return '<div class="combo-chips">' + "".join(
        f'<span><b>{esc(label)}</b>{esc(values.get(label) or "-")}</span>'
        for label in order
    ) + "</div>"


def attribute_combo_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="7" class="empty-state">暂无可用属性组合。</td></tr>'
    return "".join(
        f"""
        <tr>
          <td>{combo_values_cell(row["values"])}</td>
          <td>{money_short(row["total_sales"])}</td>
          <td>{pct(row["bt_share_pct"])}</td>
          <td><span class="status-pill {('risk' if row["status"] == "劣势补位" else 'good' if row["status"] == "优势防守" else '')}">{esc(row["status"])}</span></td>
          <td>{mini_sku_cell(row.get("bt_sku"))}</td>
          <td>{competitor_sku_cell(row.get("competitor"))}</td>
          <td class="title-cell">{esc(combo_signal(row))}</td>
        </tr>
        """
        for row in rows
    )


def product_attribute_section(
    attribute_rows: list[dict[str, Any]],
    combo_rows: list[dict[str, Any]],
    market_bt_share: float,
) -> str:
    return f"""
    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">Product Attributes</div><h2>产品属性单维遍历</h2><p class="panel-desc">把 HEMA 合规状态、瓶身工艺和颜色族纳入业务分析；TPO 当前缺字段，所以合规只做 HEMA 侧判断，不扩展为完整法规结论。</p></div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>属性</th><th>属性值</th><th>销售额</th><th>大盘占比</th><th>YoY</th><th>BT 占比</th><th>BT 主力SKU</th><th>主要竞品 #1</th><th>判断</th></tr></thead>
          <tbody>{attribute_dimension_rows(attribute_rows, market_bt_share)}</tbody>
        </table>
      </div>
    </section>

    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">Attribute Matrix</div><h2>属性组合：优势 / 劣势 / 学习对象</h2><p class="panel-desc">按胶体类型 × 合规状态 × 瓶身工艺 × 支数 × 价格段遍历组合，同时保留劣势补位和优势防守样本。</p></div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>组合</th><th>销售额</th><th>BT 占比</th><th>状态</th><th>BT 主力SKU</th><th>可学习竞品</th><th>备注</th></tr></thead>
          <tbody>{attribute_combo_rows(combo_rows)}</tbody>
        </table>
      </div>
    </section>
    """


def dimension_coverage_compact_rows(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f"""
        <tr>
          <td>{esc(row["dimension_name"])}</td>
          <td>{pct(row["coverage_pct"])}</td>
          <td>{money_short(row["mapped_sales"])}</td>
          <td>{money_short(row["unmapped_sales"])}</td>
        </tr>
        """
        for row in rows
    )


def asin_cards(asins: list[dict[str, Any]]) -> str:
    cards = []
    for idx, row in enumerate(asins, start=1):
        brand = row["brand"] or "品牌未识别"
        cards.append(
            f"""
            <article class="asin-card">
              <div class="asin-image">
                <img src="{esc(row["image_url"])}" alt="{esc(row["asin"])} product image" loading="lazy" onerror="this.closest('.asin-image').classList.add('image-failed'); this.remove();" />
              </div>
              <div class="asin-copy">
                <div class="asin-topline"><span>#{idx}</span><a href="{esc(row["product_url"])}" target="_blank" rel="noreferrer">{esc(row["asin"])}</a></div>
                <h3>{esc(brand)}</h3>
                <p>{esc(row["title"])}</p>
                <div class="asin-metrics">
                  <span>{money(row["sales"])}</span>
                  <span>{num(row["amount"], 0)} 件</span>
                  <span>ASP {money(row["asp"])}</span>
                </div>
              </div>
              <div class="bt-pill {'is-bt' if row.get('is_bt') else ''}">{'BT' if row.get('is_bt') else '竞品'}</div>
            </article>
            """
        )
    return "".join(cards)


def infer_brand_from_title(title: str | None) -> str:
    text = (title or "").strip()
    if not text:
        return "-"
    known_tokens = [
        ("Beetles Gel Polish", "Beetles"),
        ("Double Rhythm", "Double Rhythm"),
        ("GAOY", "GAOY"),
        ("CANNI", "CANNI"),
        ("OPI", "OPI"),
        ("JODSONE", "JODSONE"),
        ("VANREESA", "VANREESA"),
        ("Makartt", "Makartt"),
        ("Modelones", "Modelones"),
        ("Born Pretty", "Born Pretty"),
        ("RARJSM", "RARJSM"),
    ]
    lowered = text.lower()
    for label, token in known_tokens:
        if lowered.startswith(token.lower()) or f" {token.lower()} " in f" {lowered} ":
            return label
    first = text.split()[0].strip(" |,-:;")
    return first[:40] if first else "-"


def repaired_top_asin_rows(asins: list[dict[str, Any]]) -> str:
    rows = [
        row
        for row in asins
        if not str(row.get("brand_raw") or "").strip() and str(row.get("brand") or "").strip()
    ]
    if not rows:
        return '<tr><td colspan="9" class="empty-state">Top10 ASIN 中没有通过标题规则修复的品牌记录。</td></tr>'
    return "".join(
        f"""
        <tr>
          <td>{idx}</td>
          <td><a href="{esc(row["product_url"])}" target="_blank" rel="noreferrer">{esc(row["asin"])}</a></td>
          <td>{esc(row.get("brand_raw") or "未填")}</td>
          <td>{esc(row.get("brand") or infer_brand_from_title(row.get("title")))}</td>
          <td>{money(row["sales"])}</td>
          <td>{num(row["amount"], 0)}</td>
          <td>{money(row["asp"])}</td>
          <td>{pct(float(row["sales"] or 0) * 100 / float(total_sales or 1))}</td>
          <td class="title-cell">{esc(row["title"])}</td>
        </tr>
        """
        for idx, row in ((asins.index(item) + 1, item) for item in rows)
        for total_sales in [sum(float(item["sales"] or 0) for item in asins)]
    )


def new_asin_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return '<tr><td colspan="9" class="empty-state">本月按产品维表首单日期未识别到 BT 新 ASIN。</td></tr>'
    output = []
    for row in rows:
        has_sales_row = bool(row.get("has_sales_row"))
        output.append(
            f"""
        <tr>
          <td>{esc(row.get("first_order_date") or "-")}</td>
          <td>{esc(row["asin"])}</td>
          <td>{esc(row.get("brand") or "BT")}</td>
          <td>{money(row["sales"]) if has_sales_row else "-"}</td>
          <td>{num(row["amount"], 0) if has_sales_row else "-"}</td>
          <td>{money(row["asp"]) if has_sales_row else "-"}</td>
          <td>{'已入月销表' if has_sales_row else '未入月销表'}</td>
          <td>{esc(row.get("new_product_tag") or row.get("product_status") or "-")}</td>
          <td>{esc(row["title"])}</td>
        </tr>
        """
        )
    return "".join(output)


def sqlite_table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
            (table_name,),
        ).fetchone()
        is not None
    )


def fetch_bt_new_asins_by_first_order(
    conn: sqlite3.Connection,
    source_filter: str,
    latest_month: str,
) -> list[dict[str, Any]]:
    """Use BT product dimension first order date, not first appearance in sales."""
    if not sqlite_table_exists(conn, "bt_product_dimension"):
        return []
    month_start = f"{latest_month}-01"
    rows = conn.execute(
        """
        WITH product_dim_all AS (
            SELECT
                asin,
                MIN(first_order_date) AS first_order_date,
                MAX(CASE WHEN first_type = ? THEN 1 ELSE 0 END) AS is_report_line,
                MAX(NULLIF(brand_name, '')) AS brand_name,
                MAX(NULLIF(onepage_name, '')) AS onepage_name,
                MAX(NULLIF(material_name, '')) AS material_name,
                MAX(NULLIF(main_image_url, '')) AS main_image_url,
                MAX(NULLIF(onepage_url, '')) AS onepage_url,
                MAX(NULLIF(new_product_tag, '')) AS new_product_tag,
                MAX(NULLIF(product_status, '')) AS product_status
            FROM bt_product_dimension
            WHERE asin IS NOT NULL
              AND asin != ''
              AND first_order_date IS NOT NULL
              AND first_order_date != ''
            GROUP BY asin
        ),
        product_dim AS (
            SELECT *
            FROM product_dim_all
            WHERE is_report_line = 1
              AND date(first_order_date) >= date(?)
              AND date(first_order_date) < date(?, '+1 month')
        )
        SELECT
            pd.asin,
            COALESCE(NULLIF(ms.brand, ''), pd.brand_name, 'BT') AS brand,
            COALESCE(NULLIF(ms.title, ''), NULLIF(pm.title, ''), pd.onepage_name, pd.material_name, pd.asin) AS title,
            COALESCE(ms.sales, 0) AS sales,
            COALESCE(ms.amount, 0) AS amount,
            COALESCE(ms.asp, 0) AS asp,
            1 AS is_bt,
            COALESCE(NULLIF(pm.image_url, ''), NULLIF(ms.image_url, ''), pd.main_image_url) AS image_url,
            COALESCE(pm.product_url, 'https://www.amazon.com/dp/' || pd.asin) AS product_url,
            CASE WHEN ms.asin IS NULL THEN 0 ELSE 1 END AS has_sales_row,
            pd.first_order_date,
            pd.new_product_tag,
            pd.product_status
        FROM product_dim pd
        LEFT JOIN mid_monthly_sales ms
          ON ms.asin = pd.asin
         AND ms.source_date = ?
         AND ms.s_date = ?
         AND ms.is_bt = 1
        LEFT JOIN mid_product_master pm ON pd.asin = pm.asin
        ORDER BY COALESCE(ms.sales, 0) DESC, pd.first_order_date DESC, pd.asin
        LIMIT 20
        """,
        (source_filter, month_start, month_start, source_filter, latest_month),
    ).fetchall()
    return [
        {
            "asin": row[0],
            "brand": row[1],
            "title": row[2],
            "sales": row[3],
            "amount": row[4],
            "asp": row[5],
            "is_bt": row[6],
            "image_url": row[7],
            "product_url": row[8],
            "has_sales_row": row[9],
            "first_order_date": row[10],
            "new_product_tag": row[11],
            "product_status": row[12],
        }
        for row in rows
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the BT M1/M2 HTML report.")
    parser.add_argument("--results", default=str(RESULTS_PATH), help="Path to the M1/M2 JSON results file.")
    parser.add_argument("--output", default=str(OUTPUT_PATH), help="Path to write the HTML report.")
    parser.add_argument("--m3m5", default="", help="Optional path to color-gel M3-M5 JSON results.")
    args = parser.parse_args()

    results_path = Path(args.results)
    output_path = Path(args.output)
    m3m5_path = Path(args.m3m5) if args.m3m5 else None
    config = load_config()
    results = json.loads(results_path.read_text(encoding="utf-8"))
    m3m5_results = json.loads(m3m5_path.read_text(encoding="utf-8")) if m3m5_path and m3m5_path.exists() else None
    source_filter, display_name, source_rank = infer_report_line(results, config)
    report_product_line = next(
        (item for item in config.get("product_lines", []) if item.get("source_date_filter") == source_filter),
        {},
    )

    bt_rows = results["M1_2_bt_share"]
    asp_rows = results["M1_3_asp_comparison"]
    latest = bt_rows[-1]
    report_start_month = bt_rows[0]["s_date"]
    previous = bt_rows[-2]
    yoy = get_yoy(bt_rows, latest["s_date"])
    asp_latest = asp_rows[-1]
    asp_previous = asp_rows[-2]
    asp_yoy = get_yoy(asp_rows, latest["s_date"])
    brands = results["M2_1_top10_brands"]
    top_asins = results["M2_2_top10_asins"]
    latest_month = results["M2_1_month"]
    recent13 = list(reversed(results["M1_4_recent_13m"]))
    recent13_share = [row for row in bt_rows if row["s_date"] in {item["s_date"] for item in recent13}]

    conn = sqlite3.connect(DB_PATH)
    new_asins = fetch_bt_new_asins_by_first_order(conn, source_filter, latest_month)
    blank_sales, blank_asins = conn.execute(
        "SELECT SUM(sales), COUNT(DISTINCT asin) FROM mid_monthly_sales WHERE source_date=? AND s_date=? AND (brand IS NULL OR brand='')",
        (source_filter, latest_month),
    ).fetchone()
    latest_asins = conn.execute(
        "SELECT COUNT(DISTINCT asin) FROM mid_monthly_sales WHERE source_date=? AND s_date=?",
        (source_filter, latest_month),
    ).fetchone()[0]
    latest_bt_asins = conn.execute(
        "SELECT COUNT(DISTINCT asin) FROM mid_monthly_sales WHERE source_date=? AND s_date=? AND is_bt=1",
        (source_filter, latest_month),
    ).fetchone()[0]
    latest_brand_count = conn.execute(
        "SELECT COUNT(DISTINCT brand) FROM mid_monthly_sales WHERE source_date=? AND s_date=? AND brand IS NOT NULL AND brand!=''",
        (source_filter, latest_month),
    ).fetchone()[0]
    brand_month_rows = conn.execute(
        """
        SELECT s_date, dimension_value AS brand, total_sales, total_amount, avg_asp, asin_count, bt_sales
        FROM mid_monthly_summary
        WHERE source_date = ?
          AND dimension_name = 'brand'
          AND s_date IN (?, ?, ?)
          AND dimension_value IS NOT NULL
          AND dimension_value != ''
        """,
        (source_filter, latest_month, previous["s_date"], yoy["s_date"] if yoy else ""),
    ).fetchall()
    gel_hierarchy_rows = fetch_gel_hierarchy_competition(
        conn,
        source_filter,
        latest_month,
        previous["s_date"],
        yoy["s_date"] if yoy else None,
        float(latest["total_sales"] or 0),
    )
    gel_hierarchy_product_benchmark_segments = fetch_gel_hierarchy_product_benchmarks(
        conn,
        source_filter,
        latest_month,
        bt_top_n=3,
        competitor_top_n=3,
    )
    gel_hierarchy_color_count_segments = fetch_gel_hierarchy_color_count_distribution(
        conn,
        source_filter,
        latest_month,
        yoy["s_date"] if yoy else None,
    )
    gel_hierarchy_price_segments = fetch_gel_hierarchy_price_distribution(
        conn,
        source_filter,
        latest_month,
        yoy["s_date"] if yoy else None,
    )
    attribute_dimension_rows_data = fetch_attribute_dimension_summary(
        conn,
        source_filter,
        latest_month,
        yoy["s_date"] if yoy else None,
    )
    attribute_combo_rows_data = fetch_attribute_combo_opportunities(
        conn,
        source_filter,
        latest_month,
        float(latest["bt_share_pct"] or 0),
    )
    conn.close()

    brand_metric_by_month = {
        (row[1], row[0]): {
            "total_sales": float(row[2] or 0),
            "total_amount": float(row[3] or 0),
            "avg_asp": float(row[4] or 0),
            "asin_count": int(row[5] or 0),
            "bt_sales": float(row[6] or 0),
        }
        for row in brand_month_rows
    }
    latest_brand_rows = [
        (brand, values)
        for (brand, month), values in brand_metric_by_month.items()
        if month == latest_month
    ]
    latest_brand_rows.sort(key=lambda item: item[1]["total_sales"], reverse=True)
    bt_brand_set = {item.lower() for item in config.get("global", {}).get("bt_brands", [])}
    brand_change_rows = []
    for brand, current in latest_brand_rows[:10]:
        prev_brand = brand_metric_by_month.get((brand, previous["s_date"]))
        yoy_brand = brand_metric_by_month.get((brand, yoy["s_date"])) if yoy else None
        brand_change_rows.append(
            {
                "brand": brand,
                "total_sales": current["total_sales"],
                "market_share_pct": current["total_sales"] * 100 / float(latest["total_sales"] or 1),
                "total_amount": current["total_amount"],
                "avg_asp": current["avg_asp"],
                "asin_count": current["asin_count"],
                "is_bt": brand.strip().lower() in bt_brand_set or current["bt_sales"] > 0,
                "sales_mom": delta(current["total_sales"], prev_brand["total_sales"] if prev_brand else None),
                "sales_yoy": delta(current["total_sales"], yoy_brand["total_sales"] if yoy_brand else None),
                "amount_yoy": delta(current["total_amount"], yoy_brand["total_amount"] if yoy_brand else None),
                "asp_yoy": delta(current["avg_asp"], yoy_brand["avg_asp"] if yoy_brand else None),
            }
        )

    sales_mom = delta(latest["total_sales"], previous["total_sales"])
    amount_mom = delta(latest["total_amount"], previous["total_amount"])
    bt_sales_mom = delta(latest["bt_sales"], previous["bt_sales"])
    bt_amount_mom = delta(latest["bt_amount"], previous["bt_amount"])
    sales_yoy = delta(latest["total_sales"], yoy["total_sales"] if yoy else None)
    amount_yoy = delta(latest["total_amount"], yoy["total_amount"] if yoy else None)
    bt_sales_yoy = delta(latest["bt_sales"], yoy["bt_sales"] if yoy else None)
    bt_amount_yoy = delta(latest["bt_amount"], yoy["bt_amount"] if yoy else None)
    share_mom = latest["bt_share_pct"] - previous["bt_share_pct"]
    share_yoy = latest["bt_share_pct"] - yoy["bt_share_pct"] if yoy else None
    asp_mom = delta(asp_latest["bt_avg_asp"], asp_previous["bt_avg_asp"])
    bt_asp_yoy = delta(asp_latest["bt_avg_asp"], asp_yoy["bt_avg_asp"] if asp_yoy else None)
    asp_market_mom = delta(asp_latest["avg_asp"], asp_previous["avg_asp"])
    cr3 = sum(float(row["market_share_pct"]) for row in brands[:3])
    cr5 = sum(float(row["market_share_pct"]) for row in brands[:5])
    top10_share = sum(float(row["market_share_pct"]) for row in brands)
    top10_asin_sales = sum(float(row["sales"]) for row in top_asins)
    top10_asin_share = top10_asin_sales * 100 / float(latest["total_sales"])
    top10_bt_sales = sum(float(row["sales"]) for row in top_asins if row.get("is_bt"))
    top10_bt_share = top10_bt_sales * 100 / top10_asin_sales if top10_asin_sales else 0
    blank_share = float(blank_sales or 0) * 100 / float(latest["total_sales"])
    peak_month = max(bt_rows, key=lambda row: float(row["total_sales"] or 0))["s_date"]
    yoy_month = yoy["s_date"] if yoy else "去年同期"
    bt_brand_rank = next((idx for idx, row in enumerate(brands, start=1) if row.get("is_bt")), None)
    if bt_brand_rank == 1:
        bt_position_title = "BT 是第一品牌"
        bt_position_desc = f"BT 最新月销售额 {money_short(latest['bt_sales'])}，领先第二名 {esc(brands[1]['brand']) if len(brands) > 1 else '-'}。"
    elif bt_brand_rank:
        bt_position_title = f"BT 品牌排名第 {bt_brand_rank}"
        bt_position_desc = f"BT 最新月销售额 {money_short(latest['bt_sales'])}，在 Top10 品牌中排第 {bt_brand_rank}。"
    else:
        bt_position_title = "BT 未进入 Top10"
        bt_position_desc = f"BT 最新月销售额 {money_short(latest['bt_sales'])}，当前未进入 Top10 品牌。"
    competitor_names = "、".join(esc(row["brand"]) for row in brands[:3] if not row.get("is_bt"))
    if not competitor_names:
        competitor_names = "Top 竞品"
    dimension_hint = "、".join(esc(dim.get("name", "")) for dim in report_product_line.get("dimensions", [])[:4] if dim.get("name"))
    if not dimension_hint:
        dimension_hint = "核心配置维度"
    dimension_coverage_rows = (
        m3m5_results.get("M3", {}).get("dimension_coverage", [])
        if m3m5_results
        else []
    )
    standard_audit_path = ROOT / f"color_gel_standardized_audit_{latest_month.replace('-', '_')}.json"
    if standard_audit_path.exists():
        standard_audit = json.loads(standard_audit_path.read_text(encoding="utf-8"))
        field_labels = {
            "s04_segment_name": "s04 胶体细分",
            "s05_price_band_standard": "s05 标准价格段",
            "s05_color_family_standard": "s05 颜色色系",
            "s05_bottle_craft_standard": "s05 瓶身工艺",
            "s05_color_count_standard": "s05 支数结构",
            "s05_gel_type_standard": "s05 胶体类型",
        }
        dimension_coverage_rows = [
            {
                "dimension_name": field_labels.get(row["field"], row["field"]),
                "coverage_pct": row["coverage_pct"],
                "mapped_sales": row["mapped_sales"],
                "unmapped_sales": row["unmapped_sales"],
            }
            for row in standard_audit.get("coverage", [])
        ]
    report_scope_text = (
        "当前报告覆盖大盘定位、竞品格局、胶体细分、支数结构和价格带拆解。"
        if m3m5_results
        else "当前报告聚焦 M1 大盘定位与 M2 竞品格局。"
    )
    source_files_text = f"数据来自 {results_path.name}"
    if m3m5_path and m3m5_results:
        source_files_text += f"、{m3m5_path.name}"
    source_files_text += " 和 bt_analysis_v1.db"
    price_total_rows = next(
        (segment["rows"] for segment in gel_hierarchy_price_segments if segment["code"] == "s04-0"),
        [],
    )
    standard_price_latest = [
        {
            "dimension_value": row["bucket"],
            "total_sales": row["total_sales"],
            "market_share_pct": row["share_pct"],
            "bt_share_pct": row["bt_share_pct"],
            "yoy_sales_pct": row["sales_yoy"],
            "mom_sales_pct": None,
        }
        for row in price_total_rows
        if float(row.get("total_sales") or 0) > 0
    ]
    standard_price_gap_rows = []
    for row in standard_price_latest:
        bt_share = row.get("bt_share_pct")
        gap_pp = (latest["bt_share_pct"] - bt_share) if bt_share is not None else None
        gap_sales = float(row["total_sales"] or 0) * max(gap_pp or 0, 0) / 100
        if gap_sales > 0:
            standard_price_gap_rows.append({**row, "bt_gap_pp": gap_pp, "gap_sales": gap_sales})
    standard_price_gap_rows.sort(key=lambda row: row["gap_sales"], reverse=True)
    strong_price_rows = [
        row
        for row in standard_price_latest
        if row.get("bt_share_pct") is not None
        and float(row.get("bt_share_pct") or 0) >= float(latest["bt_share_pct"] or 0) + 15
        and float(row.get("total_sales") or 0) > 50_000
    ]
    strong_price_rows.sort(key=lambda row: float(row.get("total_sales") or 0), reverse=True)
    growth_price_rows = [
        row
        for row in standard_price_latest
        if row.get("yoy_sales_pct") is not None and float(row.get("total_sales") or 0) > 50_000
    ]
    growth_price_rows.sort(key=lambda row: float(row.get("yoy_sales_pct") or 0), reverse=True)
    coverage_by_name = {row["dimension_name"]: row for row in dimension_coverage_rows}
    s04_coverage = coverage_by_name.get("s04 胶体细分", {})
    price_coverage = coverage_by_name.get("s05 标准价格段", {})

    def business_takeaway_section() -> str:
        gap = standard_price_gap_rows[0] if standard_price_gap_rows else None
        strong = strong_price_rows[0] if strong_price_rows else None
        return f"""
        <section class="section note-grid">
          <div class="note good"><strong>BT 仍是头部品牌</strong><p>2026-04 BT 销售额市占率 {pct(latest["bt_share_pct"])}，同比变化 {pp(share_yoy)}；当前更像份额防守期，而不是纯增长期。</p></div>
          <div class="note risk"><strong>最大补位价格带</strong><p>{esc(gap["dimension_value"]) if gap else "-"} 销售额 {money_short(gap["total_sales"]) if gap else "-"}，BT 占比 {pct(gap.get("bt_share_pct")) if gap else "-"}，缺口约 {money_short(gap.get("gap_sales")) if gap else "-"}。</p></div>
          <div class="note"><strong>BT 强势价格带</strong><p>{esc(strong["dimension_value"]) if strong else "-"} BT 占比 {pct(strong.get("bt_share_pct")) if strong else "-"}；优先防守主力 SKU、利润和供给稳定性。</p></div>
        </section>
        """

    def price_opportunity_takeaway_section() -> str:
        gap = standard_price_gap_rows[0] if standard_price_gap_rows else None
        strong = strong_price_rows[0] if strong_price_rows else None
        growth = growth_price_rows[0] if growth_price_rows else None
        return f"""
        <section class="section note-grid">
          <div class="note risk"><strong>优先补位</strong><p>{esc(gap["dimension_value"]) if gap else "-"} 是最大低配带，销售额 {money_short(gap["total_sales"]) if gap else "-"}，BT 占比 {pct(gap.get("bt_share_pct")) if gap else "-"}。</p></div>
          <div class="note good"><strong>优势防守</strong><p>{esc(strong["dimension_value"]) if strong else "-"} 是 BT 强势带，BT 占比 {pct(strong.get("bt_share_pct")) if strong else "-"}，看利润和断货风险。</p></div>
          <div class="note"><strong>增长跟进</strong><p>{esc(growth["dimension_value"]) if growth else "-"} 同比 {pct(growth.get("yoy_sales_pct"), True) if growth else "-"}，需要判断由新品、套组还是价格变化驱动。</p></div>
        </section>
        """

    def segment_table(items: list[dict[str, Any]], label: str, max_rows: int = 8) -> str:
        return f"""
        <div class="mini-table-block">
          <h3>{esc(label)}</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>维度值</th><th>销售额</th><th>市场占比</th><th>BT 占比</th><th>同比</th><th>环比</th></tr></thead>
              <tbody>
                {''.join(f'<tr><td>{esc(row.get("dimension_value") or row.get("band"))}</td><td>{money(row.get("total_sales"))}</td><td>{pct(row.get("market_share_pct"))}</td><td>{pct(row.get("bt_share_pct"))}</td><td>{pct(row.get("yoy_sales_pct"), True)}</td><td>{pct(row.get("mom_sales_pct"), True)}</td></tr>' for row in items[:max_rows])}
              </tbody>
            </table>
          </div>
        </div>
        """

    def gel_segment_section() -> str:
        if not m3m5_results:
            return ""
        ctx = m3m5_results["context"]
        return f"""
        <section class="section panel">
          <div class="panel-head">
            <div><div class="section-label">Gel Segments</div><h2>按胶体类型看市场结构</h2><p class="panel-desc">把彩胶拆成纯色、猫眼、闪粉、螺纹、夜光、温变、透色、混合套组；“特色胶”只作为分析汇总，不再作为独立口径。</p></div>
            <span class="tag">{esc(ctx["latest_month"])}</span>
          </div>
          <div class="table-wrap">
            <table class="gel-hierarchy-table">
              <thead><tr><th>胶体类型</th><th>市场销售额</th><th>占比</th><th>YoY</th><th>BT 占比</th><th>BT 销售额 YoY</th><th>主要竞品</th><th>判断</th></tr></thead>
              <tbody>{gel_hierarchy_table_rows(gel_hierarchy_rows)}</tbody>
            </table>
          </div>
        </section>

        {product_benchmark_section(gel_hierarchy_product_benchmark_segments)}
        """

    def spec_price_section() -> str:
        if not m3m5_results:
            return ""
        return f"""
        {price_opportunity_takeaway_section()}

        {color_count_distribution_section(gel_hierarchy_color_count_segments)}


        {price_distribution_section(gel_hierarchy_price_segments)}
        """

    def m5_opportunity_section() -> str:
        if not m3m5_results:
            return ""
        gap_rows = standard_price_gap_rows[:10]
        gap_table = "".join(
            f"""
            <tr>
              <td>{esc(row["dimension_value"])}</td>
              <td>{money(row["total_sales"])}</td>
              <td>{pct(row["market_share_pct"])}</td>
              <td>{pct(row["bt_share_pct"])}</td>
              <td>{pp(row["bt_gap_pp"])}</td>
              <td>{money(row["gap_sales"])}</td>
            </tr>
            """
            for row in gap_rows
        )
        return f"""
        <section class="section grid-2">
          <div class="panel">
            <div class="panel-head"><div><div class="section-label">M5 Price</div><h2>标准价格段表现</h2><p class="panel-desc">价格段按 AMZ 标准枚举重算，45+ 区间优先用实际价格拆分。</p></div></div>
            {segment_table(standard_price_latest, "标准价格段", 13)}
          </div>
          <div class="panel">
            <div class="panel-head"><div><div class="section-label">BT Gap</div><h2>标准价格段缺口</h2><p class="panel-desc">按“BT 全盘市占 - BT 在该价格段市占”估算缺口，优先看销售额大且 BT 低配的标准价格段。</p></div></div>
            <div class="table-wrap">
              <table>
                <thead><tr><th>价格段</th><th>销售额</th><th>市场占比</th><th>BT 占比</th><th>缺口pp</th><th>缺口销售额</th></tr></thead>
                <tbody>{gap_table}</tbody>
              </table>
            </div>
          </div>
        </section>
        """

    extra_tab_buttons = ""
    extra_tab_panels = ""
    if m3m5_results:
        extra_tab_buttons = """
        <button id="tab-gel-segments" class="tab-button" type="button" data-tab-target="gel-segments" role="tab" aria-controls="gel-segments" aria-selected="false">胶体细分</button>
        <button id="tab-product-attributes" class="tab-button" type="button" data-tab-target="product-attributes" role="tab" aria-controls="product-attributes" aria-selected="false">产品属性</button>
        <button id="tab-spec-price" class="tab-button" type="button" data-tab-target="spec-price" role="tab" aria-controls="spec-price" aria-selected="false">支数&价格</button>
        """
        extra_tab_panels = f"""
      <section class="tab-panel" id="gel-segments" role="tabpanel" aria-labelledby="tab-gel-segments" data-tab-panel hidden>
        {gel_segment_section()}
      </section>

      <section class="tab-panel" id="product-attributes" role="tabpanel" aria-labelledby="tab-product-attributes" data-tab-panel hidden>
        {product_attribute_section(attribute_dimension_rows_data, attribute_combo_rows_data, float(latest["bt_share_pct"] or 0))}
      </section>

      <section class="tab-panel" id="spec-price" role="tabpanel" aria-labelledby="tab-spec-price" data-tab-panel hidden>
        {spec_price_section()}
      </section>
        """

    html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>BT {esc(source_filter)}竞争分析报告 V1</title>
  <style>
    :root {{
      --bg: #fbeaf1;
      --paper: #ffffff;
      --ink: #223247;
      --muted: #64748b;
      --line: #dae2ee;
      --line-strong: #c9d4e4;
      --teal: #3c9a72;
      --teal-soft: #eef8f2;
      --coral: #c86f93;
      --coral-soft: #fce7f0;
      --amber: #b45309;
      --amber-soft: #fff5e8;
      --green: #0f766e;
      --green-soft: #e8f7ef;
      --blue: #2563eb;
      --shadow: 0 12px 30px rgba(34, 50, 71, .08);
      --radius: 8px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: "Inter", "Segoe UI", "Microsoft YaHei", Arial, sans-serif;
      letter-spacing: 0;
    }}
    a {{ color: inherit; }}
    .page {{ margin: 0; padding: 0; }}
    .hero {{
      background: linear-gradient(90deg, #d97fa0, #c86f93);
      color: #fff;
      padding: 14px 28px 16px;
      display: block;
      position: relative;
      overflow: visible;
    }}
    .hero::before {{
      content: none;
    }}
    .eyebrow {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: #ffe3ee;
      font-weight: 800;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: .08em;
    }}
    h1 {{
      margin: 4px 0 4px;
      font-size: 22px;
      line-height: 1.25;
      font-weight: 800;
      letter-spacing: 0;
    }}
    .subtitle {{
      max-width: 780px;
      color: #ffeaf2;
      font-size: 13px;
      line-height: 1.45;
      margin: 0;
    }}
    .period-pill {{
      position: absolute;
      right: 28px;
      bottom: 18px;
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 9px 18px;
      border-radius: 14px;
      background: #58bf8b;
      color: #fff;
      font-weight: 850;
      box-shadow: 0 8px 18px rgba(52, 135, 92, .18);
      white-space: nowrap;
    }}
    .period-pill span {{ color: rgba(255,255,255,.78); font-size: 12px; font-weight: 800; }}
    .period-pill strong {{ font-size: 18px; letter-spacing: 0; }}
    .kpi, .panel, .note, .asin-card {{
      background: var(--paper);
      border: 1px solid var(--line);
      border-radius: var(--radius);
    }}
    .kpi span, .section-label {{
      color: var(--muted);
      font-size: 12px;
      font-weight: 750;
      text-transform: uppercase;
      letter-spacing: .06em;
    }}
    .section {{ margin-top: 20px; }}
    .tab-nav {{
      position: sticky;
      top: 0;
      z-index: 20;
      display: flex;
      align-items: flex-end;
      gap: 18px;
      min-height: 56px;
      margin: 0;
      padding: 0 28px;
      background: #8f4f6b;
      border: 0;
      border-bottom: 1px solid #b56f8e;
      border-radius: 0;
      box-shadow: none;
      overflow-x: auto;
    }}
    .tab-button {{
      border: 1px solid transparent;
      background: transparent;
      color: #f4d7e3;
      border-radius: 0;
      border-bottom: 4px solid transparent;
      padding: 16px 4px 13px;
      font: inherit;
      font-size: 13px;
      font-weight: 850;
      letter-spacing: 0;
      white-space: nowrap;
      cursor: pointer;
    }}
    .tab-button:hover {{ color: #fff; }}
    .tab-button.is-active {{
      background: transparent;
      border-color: transparent transparent #58bf8b;
      color: #58bf8b;
      box-shadow: none;
    }}
    .tab-content {{ min-height: 560px; padding: 20px 28px 34px; background: linear-gradient(180deg, #fbeaf1 0%, #f8e3ed 100%); }}
    .tab-panel {{ display: none; }}
    .tab-panel.is-active {{ display: block; }}
    .tab-panel .section:first-child {{ margin-top: 18px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(6, minmax(0, 1fr));
      gap: 14px;
    }}
    .kpi {{ padding: 18px; min-height: 152px; border-top: 5px solid var(--teal); box-shadow: 0 4px 12px rgba(32, 48, 68, .06); }}
    .kpi strong {{ display: block; margin-top: 10px; font-size: 28px; letter-spacing: 0; }}
    .kpi p {{ color: var(--muted); margin: 10px 0 0; font-size: 13px; line-height: 1.55; }}
    .delta {{ font-weight: 800; }}
    .delta.up {{ color: var(--green); }}
    .delta.down {{ color: var(--coral); }}
    .delta.flat {{ color: var(--muted); }}
    .grid-2 {{ display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(360px, .8fr); gap: 16px; }}
    .grid-3 {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }}
    .panel {{ padding: 22px; box-shadow: 0 4px 12px rgba(32, 48, 68, .05); overflow: hidden; }}
    .panel-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 18px; margin-bottom: 18px; }}
    .panel h2 {{ margin: 0; font-size: 22px; letter-spacing: 0; }}
    .panel h3 {{ margin: 0; font-size: 16px; letter-spacing: 0; }}
    .panel-desc {{ margin: 6px 0 0; color: var(--muted); line-height: 1.6; font-size: 14px; }}
    .tag {{ padding: 6px 10px; border-radius: 999px; background: var(--teal-soft); color: var(--teal); font-weight: 800; font-size: 12px; white-space: nowrap; }}
    .chart-svg {{ display: block; width: 100%; height: auto; }}
    .grid line {{ stroke: var(--line); stroke-width: 1; }}
    .grid text, .axis-labels text, .legend text, .right-axis text, .axis-title {{ fill: var(--muted); font-size: 12px; }}
    .series {{ fill: none; stroke-width: 4; stroke-linecap: round; stroke-linejoin: round; }}
    .series-halo {{ fill: none; stroke: #fff; stroke-width: 9; stroke-linecap: round; stroke-linejoin: round; opacity: .85; }}
    .series.total {{ stroke: var(--teal); }}
    .series.bt {{ stroke: var(--coral); }}
    .series.share {{ stroke: var(--amber); }}
    .dot.total {{ fill: var(--teal); }}
    .dot.bt {{ fill: var(--coral); }}
    .share-dots circle {{ fill: var(--amber); }}
    .share-bar {{ fill: var(--amber); opacity: .28; }}
    .stack-bar-segment {{ opacity: .42; stroke: #fff; stroke-width: .7; }}
    .line-value-label {{ font-size: 9px; font-weight: 850; paint-order: stroke; stroke: #fff; stroke-width: 3px; stroke-linejoin: round; }}
    .line-value-label.total-label {{ fill: var(--teal); }}
    .line-value-label.bt-label {{ fill: var(--coral); }}
    .bar-value-label {{ font-size: 8.5px; font-weight: 900; fill: #35465d; paint-order: stroke; stroke: #fff; stroke-width: 2px; stroke-linejoin: round; pointer-events: none; }}
    .bar-total-label {{ font-size: 9px; font-weight: 900; fill: #59697f; paint-order: stroke; stroke: #fff; stroke-width: 2px; stroke-linejoin: round; }}
    .legend-bar {{ opacity: .5; }}
    .brand-list {{ display: grid; gap: 12px; }}
    .brand-row {{ display: grid; grid-template-columns: 34px minmax(0, 1fr) 92px; align-items: center; gap: 12px; }}
    .rank {{ color: var(--muted); font-weight: 800; text-align: center; }}
    .brand-name {{ font-weight: 800; margin-bottom: 7px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .bar-track {{ height: 9px; background: #eceef2; border-radius: 999px; overflow: hidden; }}
    .bar-fill {{ height: 100%; background: var(--blue); border-radius: 999px; }}
    .bar-fill.bt-fill {{ background: var(--teal); }}
    .brand-value {{ text-align: right; }}
    .brand-value strong {{ display: block; }}
    .brand-value span {{ display: block; color: var(--muted); font-size: 12px; margin-top: 2px; }}
    .note-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }}
    .note {{ padding: 16px; }}
    .note strong {{ display: block; font-size: 20px; margin-bottom: 8px; }}
    .note p {{ margin: 0; color: var(--muted); line-height: 1.5; font-size: 13px; }}
    .note.warning {{ background: var(--amber-soft); border-color: #e2c58a; }}
    .note.risk {{ background: var(--coral-soft); border-color: #e2b2a5; }}
    .note.good {{ background: var(--green-soft); border-color: #b8d3bd; }}
    .mini-table-block {{ margin-top: 16px; }}
    .mini-table-block:first-of-type {{ margin-top: 0; }}
    .mini-table-block h3 {{ margin: 0 0 10px; font-size: 15px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 12px 10px; border-bottom: 1px solid var(--line); text-align: right; vertical-align: top; }}
    th {{ color: var(--muted); font-size: 12px; font-weight: 800; text-transform: uppercase; letter-spacing: .04em; }}
    th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) {{ text-align: left; }}
    tr.selected-row {{ background: var(--teal-soft); }}
    .table-wrap {{ overflow-x: auto; }}
    .title-cell {{ min-width: 360px; max-width: 560px; text-align: left; line-height: 1.45; color: var(--muted); }}
    .hierarchy-cell {{ min-width: 150px; }}
    .hierarchy-cell strong {{ display: flex; align-items: baseline; gap: 8px; }}
    .hierarchy-cell strong span {{ color: var(--muted); font-size: 12px; font-weight: 850; min-width: 34px; }}
    .hierarchy-cell em {{ display: block; margin-top: 4px; color: var(--muted); font-style: normal; font-size: 12px; }}
    tr.hierarchy-child .hierarchy-cell {{ padding-left: 28px; }}
    tr.hierarchy-parent .hierarchy-cell strong {{ color: var(--ink); }}
    .gel-hierarchy-table th, .gel-hierarchy-table td {{ padding: 14px 12px; }}
    .gel-hierarchy-table .title-cell {{ min-width: 280px; max-width: 420px; }}
    .segment-switcher {{ display: flex; gap: 8px; overflow-x: auto; padding-bottom: 8px; margin-bottom: 16px; }}
    .segment-button {{
      flex: 0 0 auto;
      border: 1px solid var(--line);
      background: #fffafb;
      color: var(--muted);
      border-radius: 999px;
      padding: 8px 12px;
      font: inherit;
      font-size: 12px;
      font-weight: 850;
      cursor: pointer;
    }}
    .segment-button.is-active {{ background: #58bf8b; border-color: #58bf8b; color: #fff; }}
    .segment-products {{ display: none; }}
    .segment-products.is-active {{ display: block; }}
    .segment-products-head {{ display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 12px; color: var(--muted); }}
    .segment-products-head strong {{ color: var(--ink); }}
    .bt-product-grid {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 14px; }}
    .bt-product-grid.compact {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
    .benchmark-columns {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; align-items: start; }}
    .benchmark-column {{ border: 1px solid var(--line); border-radius: var(--radius); background: #fffafb; padding: 14px; min-width: 0; }}
    .benchmark-title {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 12px; }}
    .benchmark-title strong {{ color: var(--ink); }}
    .benchmark-title span {{ color: var(--muted); font-size: 12px; }}
    .aligned-benchmark {{ margin-top: 18px; border: 1px solid var(--line); border-radius: var(--radius); background: #fff; padding: 14px; }}
    .aligned-benchmark-table th, .aligned-benchmark-table td {{ padding: 12px; vertical-align: top; }}
    .aligned-benchmark-table td:nth-child(2) span {{ display: block; margin-top: 4px; color: var(--muted); }}
    .benchmark-product-cell {{ display: grid; grid-template-columns: 54px minmax(170px, 1fr); gap: 10px; align-items: start; min-width: 260px; text-align: left; }}
    .benchmark-product-image {{ width: 54px; aspect-ratio: 1; border: 1px solid var(--line); border-radius: 6px; background: #fffafb; display: grid; place-items: center; overflow: hidden; }}
    .benchmark-product-image img {{ width: 100%; height: 100%; object-fit: contain; }}
    .benchmark-product-image.image-failed::after {{ content: "图"; color: var(--muted); font-size: 12px; }}
    .benchmark-product-copy {{ min-width: 0; }}
    .benchmark-product-topline {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 12px; }}
    .benchmark-product-topline span {{ color: #d14f80; font-weight: 900; }}
    .benchmark-product-topline a {{ color: #1558a8; text-decoration: none; }}
    .benchmark-product-copy strong {{ display: block; margin-top: 4px; font-size: 12px; color: var(--ink); }}
    .benchmark-product-copy p {{ margin: 4px 0; color: var(--muted); font-size: 12px; line-height: 1.4; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
    .benchmark-product-copy em {{ color: var(--ink); font-size: 12px; font-style: normal; }}
    .aligned-benchmark td:nth-child(4) {{ display: grid; gap: 10px; }}
    .aligned-empty {{ color: var(--muted); font-size: 12px; text-align: left; min-width: 260px; }}
    .match-scope {{ display: inline-flex; padding: 4px 8px; border-radius: 999px; font-size: 12px; font-weight: 850; }}
    .match-scope.exact {{ background: var(--green-soft); color: var(--green); }}
    .match-scope.fallback {{ background: var(--amber-soft); color: var(--amber); }}
    .bt-product-card {{ position: relative; border: 1px solid var(--line); border-radius: var(--radius); background: #fffafb; padding: 12px; min-width: 0; }}
    .competitor-product-card {{ background: #fff; border-color: #e5cfda; }}
    .bt-product-rank {{ color: #d14f80; font-weight: 900; margin-bottom: 8px; }}
    .bt-product-image {{ display: grid; place-items: center; width: 100%; aspect-ratio: 1; border: 1px dashed #e8bed0; border-radius: 8px; background: #fdebf2; overflow: hidden; text-decoration: none; }}
    .bt-product-image img {{ width: 100%; height: 100%; object-fit: contain; }}
    .bt-product-image.image-failed::after {{ content: "产品图"; color: var(--muted); font-size: 13px; }}
    .bt-product-meta {{ margin-top: 10px; min-width: 0; }}
    .bt-product-meta a {{ color: #1558a8; font-size: 12px; font-style: italic; text-decoration: none; }}
    .product-brand {{ margin-top: 6px; font-size: 12px; font-weight: 850; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .bt-product-meta h3 {{ margin: 8px 0 6px; font-size: 13px; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
    .bt-product-meta p {{ margin: 0; color: var(--ink); font-size: 12px; line-height: 1.45; }}
    .bt-product-meta strong {{ display: block; margin-top: 8px; color: #d14f80; font-size: 12px; }}
    .bt-product-meta span {{ display: inline-flex; margin-top: 8px; padding: 4px 8px; border-radius: 6px; background: var(--amber-soft); color: var(--amber); font-size: 12px; }}
    .product-tags {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
    .product-tags span {{ margin-top: 0; background: var(--teal-soft); color: var(--teal); }}
    .count-distribution-table th, .count-distribution-table td {{ padding: 14px 12px; }}
    .combo-chips {{ display: flex; flex-wrap: wrap; gap: 6px; min-width: 280px; }}
    .combo-chips span {{ display: inline-flex; gap: 5px; align-items: center; padding: 5px 7px; border-radius: 6px; background: #f8edf3; color: var(--ink); font-size: 12px; white-space: nowrap; }}
    .combo-chips b {{ color: var(--muted); font-weight: 800; }}
    .status-pill {{ display: inline-flex; align-items: center; padding: 5px 8px; border-radius: 999px; background: #eef2f7; color: var(--muted); font-size: 12px; font-weight: 900; white-space: nowrap; }}
    .status-pill.risk {{ background: var(--amber-soft); color: var(--amber); }}
    .status-pill.good {{ background: var(--green-soft); color: var(--green); }}
    .sku-mini {{ display: grid; grid-template-columns: 42px minmax(110px, 1fr); gap: 8px; align-items: center; min-width: 180px; text-align: left; }}
    .sku-mini-img {{ width: 42px; aspect-ratio: 1; display: grid; place-items: center; border: 1px solid var(--line); border-radius: 6px; background: #fffafb; overflow: hidden; }}
    .sku-mini-img img {{ width: 100%; height: 100%; object-fit: contain; }}
    .sku-mini-img.image-failed::after {{ content: "图"; color: var(--muted); font-size: 12px; }}
    .sku-mini a {{ color: #1558a8; text-decoration: none; font-size: 12px; }}
    .sku-mini span {{ display: block; margin-top: 2px; color: var(--muted); font-size: 12px; }}
    .empty-state {{ text-align: left; color: var(--muted); }}
    .asin-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
    .asin-card {{
      display: grid;
      grid-template-columns: 104px minmax(0, 1fr) auto;
      gap: 14px;
      padding: 14px;
      position: relative;
    }}
    .asin-image {{ width: 104px; aspect-ratio: 1; border-radius: 8px; border: 1px solid var(--line); background: #f7f8f6; display: grid; place-items: center; overflow: hidden; }}
    .asin-image img {{ width: 100%; height: 100%; object-fit: contain; }}
    .asin-image.image-failed::after {{ content: "No image"; color: var(--muted); font-size: 12px; }}
    .asin-copy {{ min-width: 0; }}
    .asin-topline {{ display: flex; gap: 10px; align-items: center; font-size: 12px; font-weight: 800; color: var(--muted); }}
    .asin-topline a {{ color: var(--teal); text-decoration: none; }}
    .asin-card h3 {{ margin: 8px 0 6px; font-size: 15px; }}
    .asin-card p {{
      margin: 0;
      color: var(--muted);
      line-height: 1.45;
      font-size: 13px;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }}
    .asin-metrics {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }}
    .asin-metrics span {{ padding: 5px 8px; border-radius: 999px; background: #eef2ee; font-size: 12px; font-weight: 750; }}
    .bt-pill {{ align-self: start; padding: 5px 8px; border-radius: 999px; background: #eef2ee; color: var(--muted); font-size: 12px; font-weight: 850; }}
    .bt-pill.is-bt {{ background: var(--teal-soft); color: var(--teal); }}
    .insight-list {{ display: grid; gap: 12px; margin: 0; padding: 0; list-style: none; }}
    .insight-list li {{ border-left: 4px solid var(--line-strong); padding-left: 12px; color: var(--muted); line-height: 1.6; }}
    .insight-list strong {{ color: var(--ink); }}
    .footer {{ color: var(--muted); font-size: 12px; line-height: 1.7; margin: 0; padding: 0 28px 24px; background: #f8e3ed; }}
    @media (max-width: 980px) {{
      .page {{ padding: 0; }}
      .grid-2 {{ grid-template-columns: 1fr; }}
      .kpi-grid, .note-grid, .grid-3 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .bt-product-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .bt-product-grid.compact, .benchmark-columns {{ grid-template-columns: 1fr; }}
      .asin-grid {{ grid-template-columns: 1fr; }}
    }}
    @media (max-width: 620px) {{
      .hero {{ padding: 14px 18px 16px; }}
      .period-pill {{ position: static; margin-top: 12px; width: fit-content; }}
      .tab-nav {{ padding: 0 18px; }}
      .tab-content {{ padding: 18px; }}
      .kpi-grid, .note-grid, .grid-3 {{ grid-template-columns: 1fr; }}
      .bt-product-grid {{ grid-template-columns: 1fr; }}
      .bt-product-grid.compact {{ grid-template-columns: 1fr; }}
      .panel {{ padding: 16px; }}
      .asin-card {{ grid-template-columns: 84px minmax(0, 1fr); }}
      .bt-pill {{ position: absolute; right: 12px; top: 12px; }}
      .asin-image {{ width: 84px; }}
      h1 {{ font-size: 20px; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <header class="hero">
      <div>
        <div class="eyebrow">BT Competition Report V1</div>
        <h1>{esc(source_filter)}大盘与竞品格局</h1>
        <p class="subtitle">基于本地 SQLite 中间表和配置驱动分析结果，覆盖 {esc(report_start_month)} 至 {esc(latest_month)}。{esc(report_scope_text)}</p>
      </div>
      <div class="period-pill"><span>本期</span><strong>{esc(latest_month)}</strong></div>
    </header>

    <nav class="tab-nav" role="tablist" aria-label="报告模块">
      <button id="tab-overview" class="tab-button is-active" type="button" data-tab-target="overview" role="tab" aria-controls="overview" aria-selected="true">大盘&BT</button>
      <button id="tab-competitors" class="tab-button" type="button" data-tab-target="competitors" role="tab" aria-controls="competitors" aria-selected="false">竞品&爆品</button>
      {extra_tab_buttons}
      <button id="tab-new-data" class="tab-button" type="button" data-tab-target="new-data" role="tab" aria-controls="new-data" aria-selected="false">新品&数据</button>
    </nav>

    <main class="tab-content">
      <section class="tab-panel is-active" id="overview" role="tabpanel" aria-labelledby="tab-overview" data-tab-panel>
    <section class="section kpi-grid">
      <div class="kpi"><span>市场大盘销售额</span><strong>{money_short(latest["total_sales"])}</strong><p>MoM <b class="delta {change_class(sales_mom)}">{pct(sales_mom, True)}</b> / YoY <b class="delta {change_class(sales_yoy)}">{pct(sales_yoy, True)}</b></p></div>
      <div class="kpi"><span>市场大盘销量</span><strong>{num(latest["total_amount"], 0)}</strong><p>MoM <b class="delta {change_class(amount_mom)}">{pct(amount_mom, True)}</b> / YoY <b class="delta {change_class(amount_yoy)}">{pct(amount_yoy, True)}</b></p></div>
      <div class="kpi"><span>BT 销售额</span><strong>{money_short(latest["bt_sales"])}</strong><p>MoM <b class="delta {change_class(bt_sales_mom)}">{pct(bt_sales_mom, True)}</b> / YoY <b class="delta {change_class(bt_sales_yoy)}">{pct(bt_sales_yoy, True)}</b></p></div>
      <div class="kpi"><span>BT 销量</span><strong>{num(latest["bt_amount"], 0)}</strong><p>MoM <b class="delta {change_class(bt_amount_mom)}">{pct(bt_amount_mom, True)}</b> / YoY <b class="delta {change_class(bt_amount_yoy)}">{pct(bt_amount_yoy, True)}</b></p></div>
      <div class="kpi"><span>BT 销售额市占率</span><strong>{pct(latest["bt_share_pct"])}</strong><p>MoM <b class="delta {change_class(share_mom)}">{pp(share_mom)}</b> / YoY <b class="delta {change_class(share_yoy)}">{pp(share_yoy)}</b></p></div>
      <div class="kpi"><span>BT ASP</span><strong>{money(asp_latest["bt_avg_asp"])}</strong><p>MoM <b class="delta {change_class(asp_mom)}">{pct(asp_mom, True)}</b> / YoY <b class="delta {change_class(bt_asp_yoy)}">{pct(bt_asp_yoy, True)}</b></p></div>
    </section>

    {business_takeaway_section()}

    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">M1 Trend / Share</div><h2>销售额与 BT 市占率</h2><p class="panel-desc">{esc(source_filter)}大盘在 {esc(peak_month)} 达到区间峰值后回落，{esc(latest_month)} BT 销售额市占率 {pct(latest["bt_share_pct"])}，较 {esc(yoy_month)} 变化 {pp(share_yoy)}。</p></div>
        <span class="tag">{esc(report_start_month)} 至 {esc(latest_month)}</span>
      </div>
      {sales_share_combo_chart(bt_rows, source_filter)}
    </section>

      </section>

      <section class="tab-panel" id="competitors" role="tabpanel" aria-labelledby="tab-competitors" data-tab-panel hidden>
    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">M2 Brand Movement</div><h2>Top10 竞品品牌变动汇总</h2><p class="panel-desc">补充销售额市占率、销量、ASP、ASIN 数和同比/环比变化；{competitor_names} 是当前主要非 BT 对手，后续可继续下钻到价格带和主力 ASIN。</p></div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>排名</th><th>品牌</th><th>销售额</th><th>销售额市占率</th><th>销量</th><th>ASP</th><th>ASIN 数</th><th>销售额 MoM</th><th>销售额 YoY</th><th>销量 YoY</th><th>ASP YoY</th><th>关键变化</th></tr></thead>
          <tbody>{brand_change_table_rows(brand_change_rows)}</tbody>
        </table>
      </div>
    </section>

    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">M2 Top ASIN</div><h2>Top10 ASIN 商品卡片</h2><p class="panel-desc">Top10 ASIN 合计 {money_short(top10_asin_sales)}，占大盘 {pct(top10_asin_share)}；其中 BT 贡献 {pct(top10_bt_share)}。</p></div>
      </div>
      <div class="asin-grid">{asin_cards(top_asins)}</div>
    </section>
      </section>

      {extra_tab_panels}

      <section class="tab-panel" id="new-data" role="tabpanel" aria-labelledby="tab-new-data" data-tab-panel hidden>
    <section class="section grid-2">
      <div class="panel">
        <div class="panel-head">
          <div><div class="section-label">BT New ASIN</div><h2>BT 新 ASIN 监控</h2><p class="panel-desc">按产品维表首单日期识别，只展示 {esc(latest_month)} 首单的 BT ASIN；不再使用销售表首次出现口径。</p></div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>首单日期</th><th>ASIN</th><th>品牌</th><th>销售额</th><th>销量</th><th>ASP</th><th>销售状态</th><th>新品标识</th><th>标题</th></tr></thead>
            <tbody>{new_asin_rows(new_asins)}</tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head">
          <div><div class="section-label">Next Step</div><h2>下一版优先级</h2></div>
        </div>
        <ul class="insight-list">
          <li><strong>品牌归一：</strong>本轮已补回标题可识别的品牌；剩余空品牌销售额占比为 {pct(blank_share)}，还需要继续扩展规则。</li>
          <li><strong>拆 BT 下滑：</strong>BT 同比 -9.05%，大盘同比 +1.39%，需要按价格带、套组规格和流量入口拆解。</li>
          <li><strong>对标主要竞品：</strong>{competitor_names} 是当前优先对标对象，需继续拆解价格、SKU 和流量结构。</li>
          <li><strong>进入 M3-M5：</strong>优先看 {dimension_hint}。</li>
        </ul>
      </div>
    </section>

    <section class="section grid-3">
      <div class="panel"><h3>数据资产</h3><p class="panel-desc">raw_sales {num(results["data_quality"]["raw_sales_rows"], 0)} 行，raw_info {num(results["data_quality"]["raw_info_rows"], 0)} 行，mid_monthly_summary {num(results["data_quality"]["mid_monthly_summary_rows"], 0)} 行。</p></div>
      <div class="panel"><h3>最新月覆盖</h3><p class="panel-desc">{num(latest_asins, 0)} 个 {esc(source_filter)} ASIN，BT ASIN {num(latest_bt_asins, 0)} 个，非空品牌 {num(latest_brand_count, 0)} 个。</p></div>
      <div class="panel"><h3>数据限制</h3><p class="panel-desc">标准价格段覆盖 {pct(price_coverage.get("coverage_pct"))}；胶体细分覆盖 {pct(s04_coverage.get("coverage_pct"))}，未映射 {money_short(s04_coverage.get("unmapped_sales"))}。</p></div>
    </section>

    <section class="section panel">
      <div class="panel-head">
        <div><div class="section-label">Data Quality</div><h2>维度覆盖率检查</h2><p class="panel-desc">仅作为口径检查，不作为主分析模块展开。覆盖率低的维度需要谨慎解读。</p></div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>维度</th><th>覆盖率</th><th>已映射销售额</th><th>未映射销售额</th></tr></thead>
          <tbody>{dimension_coverage_compact_rows(dimension_coverage_rows)}</tbody>
        </table>
      </div>
    </section>
      </section>
    </main>

    <footer class="footer">
      输出文件：{esc(output_path.name)}。{esc(source_files_text)}，脚本为 scripts/generate_bt_html_report.py。
    </footer>
  </div>
  <script>
    (() => {{
      const buttons = Array.from(document.querySelectorAll("[data-tab-target]"));
      const panels = Array.from(document.querySelectorAll("[data-tab-panel]"));

      function activateTab(targetId, updateHash) {{
        const panel = document.getElementById(targetId);
        if (!panel) return;
        buttons.forEach((button) => {{
          const isActive = button.dataset.tabTarget === targetId;
          button.classList.toggle("is-active", isActive);
          button.setAttribute("aria-selected", isActive ? "true" : "false");
        }});
        panels.forEach((item) => {{
          const isActive = item.id === targetId;
          item.classList.toggle("is-active", isActive);
          item.hidden = !isActive;
        }});
        if (updateHash) {{
          history.replaceState(null, "", "#" + targetId);
          document.querySelector(".tab-nav").scrollIntoView({{ block: "start", behavior: "smooth" }});
        }}
      }}

      buttons.forEach((button) => {{
        button.addEventListener("click", () => activateTab(button.dataset.tabTarget, true));
      }});

      const segmentButtons = Array.from(document.querySelectorAll("[data-product-segment-target]"));
      const segmentPanels = Array.from(document.querySelectorAll("[data-product-segment-panel]"));
      segmentButtons.forEach((button) => {{
        button.addEventListener("click", () => {{
          const targetId = button.dataset.productSegmentTarget;
          segmentButtons.forEach((item) => item.classList.toggle("is-active", item === button));
          segmentPanels.forEach((panel) => {{
            const isActive = panel.id === targetId;
            panel.classList.toggle("is-active", isActive);
            panel.hidden = !isActive;
          }});
        }});
      }});

      const countButtons = Array.from(document.querySelectorAll("[data-count-segment-target]"));
      const countPanels = Array.from(document.querySelectorAll("[data-count-segment-panel]"));
      countButtons.forEach((button) => {{
        button.addEventListener("click", () => {{
          const targetId = button.dataset.countSegmentTarget;
          countButtons.forEach((item) => item.classList.toggle("is-active", item === button));
          countPanels.forEach((panel) => {{
            const isActive = panel.id === targetId;
            panel.classList.toggle("is-active", isActive);
            panel.hidden = !isActive;
          }});
        }});
      }});

      const priceButtons = Array.from(document.querySelectorAll("[data-price-segment-target]"));
      const pricePanels = Array.from(document.querySelectorAll("[data-price-segment-panel]"));
      priceButtons.forEach((button) => {{
        button.addEventListener("click", () => {{
          const targetId = button.dataset.priceSegmentTarget;
          priceButtons.forEach((item) => item.classList.toggle("is-active", item === button));
          pricePanels.forEach((panel) => {{
            const isActive = panel.id === targetId;
            panel.classList.toggle("is-active", isActive);
            panel.hidden = !isActive;
          }});
        }});
      }});

      const tabAliases = {{
        dimensions: "gel-segments",
        "price-opportunity": "spec-price"
      }};
      const initialTabRaw = window.location.hash ? window.location.hash.slice(1) : "overview";
      const initialTab = tabAliases[initialTabRaw] || initialTabRaw;
      activateTab(initialTab, false);
    }})();
  </script>
</body>
</html>
"""

    output_path.write_text(html_doc, encoding="utf-8")
    print(f"wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
