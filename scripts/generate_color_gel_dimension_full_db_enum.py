from __future__ import annotations

import csv
import html
import sqlite3
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
ASOF_MONTH = "2026-04"
SOURCE_TABLE = "mid_color_gel_standardized_asin_monthly"
OUT_FILE = ROOT / "bt_color_gel_dimension_full_db_enum.html"
DEPLOY_FILE = ROOT / "deploy" / "bt-color-gel-report" / "dimension_full_db_enum.html"
CSV_NAME = "color_gel_6d_combinations_2026_04.csv"
CSV_FILE = ROOT / CSV_NAME
DEPLOY_CSV_FILE = ROOT / "deploy" / "bt-color-gel-report" / CSV_NAME

MAIN_FIELD = "s04_segment_name"
AUX_FIELDS = [
    ("s05_price_band_standard", "价格段"),
    ("s05_color_family_standard", "颜色族"),
    ("s05_compliance_standard", "HEMA状态"),
    ("s05_bottle_craft_standard", "瓶身工艺"),
    ("s05_color_count_standard", "颜色支数"),
]
ALL_FIELDS = {MAIN_FIELD, *(field for field, _label in AUX_FIELDS)}
UNMAPPED = "未映射/待确认"
SEGMENT_ORDER = ["纯色", "猫眼", "闪粉", "螺纹", "夜光", "温变", "透色", "混合套组", UNMAPPED]
VALID_ATTR_ROW_FILTER = """
          AND CAST(COALESCE(amount, 0) AS REAL) >= 50
          AND COALESCE(standard_missing_fields, '') != 'missing_competition_attribute'
"""


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def quote_ident(field: str) -> str:
    if field not in ALL_FIELDS:
        raise ValueError(f"Unsupported field: {field}")
    return f'"{field}"'


def amazon_url(asin: str | None) -> str:
    return f"https://www.amazon.com/dp/{asin or ''}"


def money(value: Any) -> str:
    num = float(value or 0)
    if abs(num) >= 1_000_000:
        return f"${num / 1_000_000:.2f}M"
    if abs(num) >= 1_000:
        return f"${num / 1_000:.1f}K"
    return f"${num:,.2f}"


def pct(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):.2f}%"


def number(value: Any) -> str:
    return f"{float(value or 0):,.0f}"


def fetch_total(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        f"""
        SELECT
            SUM(sales),
            SUM(amount),
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END),
            SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END),
            COUNT(DISTINCT asin),
            COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END)
        FROM {SOURCE_TABLE}
        WHERE s_date = ?
          {VALID_ATTR_ROW_FILTER}
        """,
        [ASOF_MONTH],
    ).fetchone()
    return {
        "sales": float(row[0] or 0),
        "amount": float(row[1] or 0),
        "bt_sales": float(row[2] or 0),
        "bt_amount": float(row[3] or 0),
        "asin_count": int(row[4] or 0),
        "bt_asin_count": int(row[5] or 0),
    }


def fetch_segments(conn: sqlite3.Connection, total_sales: float) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT
            {quote_ident(MAIN_FIELD)} AS segment,
            SUM(sales) AS sales,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            COUNT(DISTINCT asin) AS asin_count,
            COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END) AS bt_asin_count,
            COUNT(*) AS rows_count
        FROM {SOURCE_TABLE}
        WHERE s_date = ?
          AND {quote_ident(MAIN_FIELD)} IS NOT NULL
          AND {quote_ident(MAIN_FIELD)} != ''
          {VALID_ATTR_ROW_FILTER}
        GROUP BY {quote_ident(MAIN_FIELD)}
        """,
        [ASOF_MONTH],
    ).fetchall()
    data = []
    for row in rows:
        sales = float(row[1] or 0)
        bt_sales = float(row[2] or 0)
        data.append(
            {
                "segment": row[0],
                "sales": sales,
                "bt_sales": bt_sales,
                "asin_count": int(row[3] or 0),
                "bt_asin_count": int(row[4] or 0),
                "market_share": sales * 100 / total_sales if total_sales else None,
                "bt_share": bt_sales * 100 / sales if sales else None,
            }
        )
    return sorted(
        data,
        key=lambda item: (
            SEGMENT_ORDER.index(item["segment"]) if item["segment"] in SEGMENT_ORDER else 99,
            item["segment"],
        ),
    )


def fetch_combo_rows(conn: sqlite3.Connection, segment: str, segment_sales: float) -> list[dict[str, Any]]:
    group_fields = ", ".join(quote_ident(field) for field, _label in AUX_FIELDS)
    rows = conn.execute(
        f"""
        SELECT
            {group_fields},
            SUM(sales) AS sales,
            SUM(amount) AS amount,
            SUM(CASE WHEN is_bt = 1 THEN sales ELSE 0 END) AS bt_sales,
            SUM(CASE WHEN is_bt = 1 THEN amount ELSE 0 END) AS bt_amount,
            COUNT(DISTINCT asin) AS asin_count,
            COUNT(DISTINCT CASE WHEN is_bt = 1 THEN asin END) AS bt_asin_count,
            AVG(CASE WHEN asp > 0 THEN asp END) AS avg_asp,
            AVG(CASE WHEN is_bt = 1 AND asp > 0 THEN asp END) AS bt_avg_asp,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(operation_bonus_profit, 0) ELSE 0 END) AS bt_operation_profit,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(ad_total_fee, 0) ELSE 0 END) AS bt_ad_total_fee,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(logistics_fba_fee, 0) ELSE 0 END) AS bt_logistics_fba_fee,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(logistics_inbound_fee, 0) ELSE 0 END) AS bt_logistics_inbound_fee,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(purchase_cost, 0) ELSE 0 END) AS bt_purchase_cost,
            SUM(CASE WHEN is_bt = 1 THEN COALESCE(return_count, 0) ELSE 0 END) AS bt_return_count
        FROM {SOURCE_TABLE}
        WHERE s_date = ?
          AND {quote_ident(MAIN_FIELD)} = ?
          {VALID_ATTR_ROW_FILTER}
        GROUP BY {group_fields}
        ORDER BY sales DESC, asin_count DESC
        """,
        [ASOF_MONTH, segment],
    ).fetchall()
    data = []
    for row in rows:
        sales = float(row[5] or 0)
        bt_sales = float(row[7] or 0)
        values = {
            "price": row[0] or "",
            "color": row[1] or "",
            "hema": row[2] or "",
            "craft": row[3] or "",
            "count": row[4] or "",
        }
        data.append(
            {
                **values,
                "sales": sales,
                "amount": float(row[6] or 0),
                "bt_sales": bt_sales,
                "bt_amount": float(row[8] or 0),
                "asin_count": int(row[9] or 0),
                "bt_asin_count": int(row[10] or 0),
                "avg_asp": float(row[11]) if row[11] is not None else None,
                "bt_avg_asp": float(row[12]) if row[12] is not None else None,
                "bt_operation_profit": float(row[13] or 0),
                "bt_profit_rate": (float(row[13] or 0) * 100 / bt_sales) if bt_sales else None,
                "bt_ad_total_fee": float(row[14] or 0),
                "bt_logistics_fba_fee": float(row[15] or 0),
                "bt_logistics_inbound_fee": float(row[16] or 0),
                "bt_purchase_cost": float(row[17] or 0),
                "bt_return_count": float(row[18] or 0),
                "segment_share": sales * 100 / segment_sales if segment_sales else None,
                "bt_share": bt_sales * 100 / sales if sales else None,
                "has_unmapped": any(value == UNMAPPED for value in values.values()),
            }
        )
    return data


def fetch_top_products(conn: sqlite3.Connection, segment: str, combo: dict[str, Any], is_bt: int, limit: int = 3) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT asin, brand, sales, asp
        FROM {SOURCE_TABLE}
        WHERE s_date = ?
          AND {quote_ident(MAIN_FIELD)} = ?
          AND {quote_ident("s05_price_band_standard")} = ?
          AND {quote_ident("s05_color_family_standard")} = ?
          AND {quote_ident("s05_compliance_standard")} = ?
          AND {quote_ident("s05_bottle_craft_standard")} = ?
          AND {quote_ident("s05_color_count_standard")} = ?
          AND is_bt = ?
          {VALID_ATTR_ROW_FILTER}
        ORDER BY sales DESC, amount DESC, asin
        LIMIT ?
        """,
        [
            ASOF_MONTH,
            segment,
            combo["price"],
            combo["color"],
            combo["hema"],
            combo["craft"],
            combo["count"],
            is_bt,
            limit,
        ],
    ).fetchall()
    return [
        {"asin": row[0], "brand": row[1] or ("BT" if is_bt else "竞品"), "sales": float(row[2] or 0), "asp": float(row[3] or 0)}
        for row in rows
    ]


def write_combo_csv(conn: sqlite3.Connection) -> int:
    total = fetch_total(conn)
    segments = fetch_segments(conn, total["sales"])
    headers = [
        "月份",
        "胶体细分",
        "价格段",
        "颜色族",
        "HEMA状态",
        "瓶身工艺",
        "颜色支数",
        "组合销售额",
        "占该胶体%",
        "BT销售额",
        "BT占比%",
        "BT利润额",
        "BT利润率%",
        "BT广告费",
        "BT物流费-FBA",
        "BT物流费-头程",
        "BT采购费",
        "BT退货数",
        "ASIN数",
        "BT_ASIN数",
        "平均ASP",
        "BT平均ASP",
    ]
    for prefix in ("BT", "竞品"):
        for idx in range(1, 4):
            headers.extend([f"{prefix}Top{idx}_品牌", f"{prefix}Top{idx}_ASIN", f"{prefix}Top{idx}_销售额", f"{prefix}Top{idx}_ASP"])

    output_rows: list[list[Any]] = []
    for segment in segments:
        for combo in fetch_combo_rows(conn, segment["segment"], segment["sales"]):
            row = [
                ASOF_MONTH,
                segment["segment"],
                combo["price"],
                combo["color"],
                combo["hema"],
                combo["craft"],
                combo["count"],
                round(combo["sales"], 2),
                round(float(combo["segment_share"] or 0), 2),
                round(combo["bt_sales"], 2),
                round(float(combo["bt_share"] or 0), 2),
                round(combo["bt_operation_profit"], 2),
                round(float(combo["bt_profit_rate"] or 0), 2),
                round(combo["bt_ad_total_fee"], 2),
                round(combo["bt_logistics_fba_fee"], 2),
                round(combo["bt_logistics_inbound_fee"], 2),
                round(combo["bt_purchase_cost"], 2),
                round(combo["bt_return_count"], 2),
                combo["asin_count"],
                combo["bt_asin_count"],
                round(float(combo["avg_asp"] or 0), 2),
                round(float(combo["bt_avg_asp"] or 0), 2),
            ]
            for is_bt in (1, 0):
                products = fetch_top_products(conn, segment["segment"], combo, is_bt)
                for product in [*products, *([{}] * (3 - len(products)))]:
                    row.extend(
                        [
                            product.get("brand", ""),
                            product.get("asin", ""),
                            round(float(product.get("sales") or 0), 2) if product else "",
                            round(float(product.get("asp") or 0), 2) if product else "",
                        ]
                    )
            output_rows.append(row)

    for path in (CSV_FILE, DEPLOY_CSV_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(output_rows)
    return len(output_rows)


def product_stack(products: list[dict[str, Any]]) -> str:
    if not products:
        return '<span class="empty">无销售产品</span>'
    items = []
    for product in products:
        asin = product.get("asin") or ""
        items.append(
            f"""
            <span class="prod-chip">
              <span class="brand">{esc(product.get("brand"))}</span>
              <a href="{esc(amazon_url(asin))}" target="_blank" rel="noreferrer">{esc(asin)}</a>
              <span class="prod-metric">{money(product.get("sales"))} / ASP ${float(product.get("asp") or 0):.2f}</span>
            </span>
            """
        )
    return '<div class="prod-stack">' + "".join(items) + "</div>"


def combo_colgroup() -> str:
    return """
          <colgroup>
            <col class="c-rank">
            <col class="c-price">
            <col class="c-color">
            <col class="c-hema">
            <col class="c-craft">
            <col class="c-count">
            <col class="c-money">
            <col class="c-pct">
            <col class="c-money">
            <col class="c-pct">
            <col class="c-money">
            <col class="c-pct">
            <col class="c-asin">
            <col class="c-products">
            <col class="c-products">
          </colgroup>
    """


def combo_row_html(conn: sqlite3.Connection, segment: str, combo: dict[str, Any], idx: int) -> str:
    bt_products = fetch_top_products(conn, segment, combo, 1)
    comp_products = fetch_top_products(conn, segment, combo, 0)
    tag = '<span class="tag tag-muted">含未映射</span>' if combo["has_unmapped"] else ""
    return f"""
    <tr class="{'unmapped-row' if combo['has_unmapped'] else ''}">
      <td class="rank">{idx}</td>
      <td>{esc(combo["price"])}</td>
      <td>{esc(combo["color"])}</td>
      <td>{esc(combo["hema"])}</td>
      <td>{esc(combo["craft"])}</td>
      <td>{esc(combo["count"])}{tag}</td>
      <td class="num">{money(combo["sales"])}</td>
      <td class="num">{pct(combo["segment_share"])}</td>
      <td class="num">{money(combo["bt_sales"])}</td>
      <td class="num">{pct(combo["bt_share"])}</td>
      <td class="num">{money(combo["bt_operation_profit"])}</td>
      <td class="num">{pct(combo["bt_profit_rate"])}</td>
      <td class="num">{number(combo["asin_count"])}<br><span class="muted">BT {number(combo["bt_asin_count"])}</span></td>
      <td>{product_stack(bt_products)}</td>
      <td>{product_stack(comp_products)}</td>
    </tr>
    """


def segment_section(
    conn: sqlite3.Connection,
    segment: dict[str, Any],
    idx: int,
    anchor_prefix: str = "seg",
    limit: int | None = None,
) -> tuple[str, int, int]:
    combos = fetch_combo_rows(conn, segment["segment"], segment["sales"])
    shown_combos = combos[:limit] if limit else combos
    rows = "".join(combo_row_html(conn, segment["segment"], combo, row_idx) for row_idx, combo in enumerate(shown_combos, start=1))
    anchor = f"{anchor_prefix}-{idx}"
    combo_note = (
        f"展示 Top {len(shown_combos)} / 共 {len(combos)} 个组合"
        if limit
        else "只展开实际有销售组合"
    )
    combo_pill = (
        f"Top {len(shown_combos)} / {len(combos)} 个 6维组合"
        if limit
        else f"{len(combos)} 个 6维实际组合"
    )
    section = f"""
    <section class="segment-card {'unmapped-segment' if segment['segment'] == UNMAPPED else ''}" id="{anchor}">
      <div class="segment-head">
        <div>
          <div class="eyebrow">主维度：胶体细分</div>
          <h3>{esc(segment["segment"])}</h3>
        </div>
        <div class="combo-pill">{combo_pill}</div>
      </div>
      <div class="kpi-grid">
        <div><span>胶体销售额</span><strong>{money(segment["sales"])}</strong><em>占彩胶 {pct(segment["market_share"])}</em></div>
        <div><span>BT销售额</span><strong>{money(segment["bt_sales"])}</strong><em>BT占比 {pct(segment["bt_share"])}</em></div>
        <div><span>ASIN数</span><strong>{number(segment["asin_count"])}</strong><em>BT {number(segment["bt_asin_count"])}</em></div>
        <div><span>组合数</span><strong>{len(shown_combos)}</strong><em>{combo_note}</em></div>
      </div>
      <div class="table-wrap">
        <table>
          {combo_colgroup()}
          <thead>
            <tr>
              <th class="rank">#</th>
              <th>价格段</th>
              <th>颜色族</th>
              <th>HEMA状态</th>
              <th>瓶身工艺</th>
              <th>颜色支数</th>
              <th class="num">组合销售额</th>
              <th class="num">占该胶体</th>
              <th class="num">BT销售额</th>
              <th class="num">BT占比</th>
              <th class="num">BT利润额</th>
              <th class="num">BT利润率</th>
              <th class="num">ASIN数</th>
              <th>BT Top 3</th>
              <th>竞品 Top 3</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
      </div>
    </section>
    """
    return section, len(combos), len(shown_combos)


def render(conn: sqlite3.Connection) -> str:
    total = fetch_total(conn)
    segments = fetch_segments(conn, total["sales"])
    full_sections = []
    top_sections = []
    combo_count = 0
    top_combo_count = 0
    for idx, segment in enumerate(segments, start=1):
        section, count, shown = segment_section(conn, segment, idx, "seg")
        full_sections.append(section)
        combo_count += count
        top_section, _top_total, top_shown = segment_section(conn, segment, idx, "top-seg", limit=10)
        top_sections.append(top_section)
        top_combo_count += top_shown
    full_nav = "".join(
        f'<a href="#seg-{idx}" class="seg-link">{esc(segment["segment"])}<span>{money(segment["sales"])}</span></a>'
        for idx, segment in enumerate(segments, start=1)
    )
    top_nav = "".join(
        f'<a href="#top-seg-{idx}" class="seg-link">{esc(segment["segment"])}<span>Top10</span></a>'
        for idx, segment in enumerate(segments, start=1)
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>彩胶 6 维交叉组合穷举｜数据库真实枚举完整版</title>
  <style>
    :root {{
      --ink:#17263a; --muted:#64748b; --line:#eed4df; --brand:#9b4f72;
      --brand-dark:#803555; --green:#42c885; --bg:#fff0f6; --panel:#fffafd;
    }}
    * {{ box-sizing:border-box; }}
    html {{ scroll-behavior:smooth; }}
    body {{ margin:0; font-family:Arial, "Microsoft YaHei", sans-serif; color:var(--ink); background:var(--bg); }}
    .topbar {{ position:sticky; top:0; z-index:10; background:var(--brand); color:#fff; box-shadow:0 2px 12px rgba(60,20,40,.18); }}
    .topbar-inner {{ max-width:1800px; margin:0 auto; padding:16px 28px; display:flex; align-items:center; justify-content:space-between; gap:20px; }}
    .topbar h1 {{ margin:0; font-size:23px; letter-spacing:.02em; }}
    .pill {{ display:inline-flex; align-items:center; border-radius:999px; background:var(--green); color:#fff; padding:8px 14px; font-weight:900; white-space:nowrap; }}
    main {{ max-width:1800px; margin:0 auto; padding:26px 28px 40px; }}
    .hero {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:26px; margin-bottom:20px; }}
    .eyebrow {{ color:var(--brand-dark); font-weight:900; text-transform:uppercase; letter-spacing:.08em; margin-bottom:8px; font-size:13px; }}
    h2 {{ margin:0 0 12px; font-size:34px; line-height:1.15; }}
    h3 {{ margin:0; font-size:30px; }}
    p {{ margin:0; color:var(--muted); font-size:17px; line-height:1.7; }}
    code {{ background:#f3d8e3; padding:2px 6px; border-radius:4px; }}
    .metric-row {{ display:grid; grid-template-columns:repeat(4, minmax(180px,1fr)); gap:14px; margin-top:20px; }}
    .metric-card {{ border:1px solid var(--line); border-radius:8px; background:#fff; padding:16px 18px; }}
    .metric-card span {{ color:var(--muted); font-weight:800; }}
    .metric-card strong {{ display:block; margin-top:9px; font-size:30px; }}
    .metric-card em {{ display:block; margin-top:6px; color:var(--muted); font-style:normal; }}
    .nav-panel {{ background:#fff7fb; border:1px solid var(--line); border-radius:10px; padding:14px; margin-bottom:20px; display:flex; flex-wrap:wrap; gap:10px; }}
    .seg-link {{ text-decoration:none; color:var(--ink); border:1px solid var(--line); background:#fff; border-radius:999px; padding:8px 12px; font-weight:900; display:inline-flex; gap:8px; align-items:center; }}
    .seg-link span {{ color:var(--muted); font-size:12px; font-weight:700; }}
    .tabbar {{ position:sticky; top:70px; z-index:8; display:flex; gap:10px; align-items:center; background:rgba(255,240,246,.94); backdrop-filter:blur(8px); padding:10px 0; margin:2px 0 14px; }}
    .tab-btn {{ border:1px solid var(--line); border-radius:999px; background:#fff; color:var(--ink); padding:10px 16px; font:inherit; font-weight:900; cursor:pointer; box-shadow:0 1px 4px rgba(80,30,50,.06); }}
    .tab-btn.active {{ background:var(--green); border-color:var(--green); color:#fff; }}
    .tab-page {{ display:none; }}
    .tab-page.active {{ display:block; }}
    .tab-note {{ background:#fff7fb; border:1px solid var(--line); border-radius:10px; padding:14px 16px; margin-bottom:14px; color:var(--muted); font-size:15px; line-height:1.6; }}
    .download-link {{ margin-left:auto; text-decoration:none; border:1px solid var(--green); border-radius:999px; background:#e9f8f0; color:#258656; padding:10px 16px; font-weight:900; white-space:nowrap; }}
    .segment-card {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:22px; margin:20px 0; scroll-margin-top:86px; }}
    .unmapped-segment {{ border-color:#d9b55c; background:#fff9ed; }}
    .segment-head {{ display:flex; align-items:flex-start; justify-content:space-between; gap:20px; border-bottom:1px solid var(--line); padding-bottom:16px; margin-bottom:16px; }}
    .combo-pill {{ border-radius:999px; background:#e9f8f0; color:#258656; padding:8px 14px; font-weight:900; white-space:nowrap; }}
    .kpi-grid {{ display:grid; grid-template-columns:repeat(4, minmax(160px,1fr)); border:1px solid var(--line); border-radius:8px; overflow:hidden; background:#fff; margin-bottom:16px; }}
    .kpi-grid div {{ padding:14px 16px; border-right:1px solid var(--line); }}
    .kpi-grid div:last-child {{ border-right:0; }}
    .kpi-grid span {{ display:block; color:var(--muted); font-weight:800; }}
    .kpi-grid strong {{ display:block; margin-top:8px; font-size:25px; }}
    .kpi-grid em {{ display:block; margin-top:5px; color:var(--muted); font-style:normal; font-size:13px; }}
    .table-wrap {{ overflow-x:auto; overflow-y:hidden; border:1px solid var(--line); border-radius:8px; background:#fff; }}
    table {{ border-collapse:separate; border-spacing:0; width:100%; min-width:1500px; table-layout:fixed; }}
    col.c-rank {{ width:44px; }}
    col.c-price {{ width:82px; }}
    col.c-color {{ width:108px; }}
    col.c-hema {{ width:118px; }}
    col.c-craft {{ width:88px; }}
    col.c-count {{ width:82px; }}
    col.c-money {{ width:104px; }}
    col.c-pct {{ width:82px; }}
    col.c-asin {{ width:78px; }}
    col.c-products {{ width:205px; }}
    th, td {{ vertical-align:top; padding:10px 11px; border-bottom:1px solid var(--line); overflow-wrap:anywhere; }}
    th {{ position:sticky; top:0; z-index:3; background:#f8dce8; color:#111827; text-align:left; font-size:13px; line-height:1.25; border-bottom:2px solid #c84673; box-shadow:0 1px 0 #c84673; }}
    tr:last-child td {{ border-bottom:0; }}
    tr.unmapped-row td {{ background:#fff8fb; color:#7c5568; }}
    .rank {{ text-align:right; color:#64748b; }}
    .tag-muted {{ display:inline-block; margin-left:6px; padding:2px 7px; border-radius:999px; background:#f0dce4; color:#9a5f78; font-size:11px; font-weight:900; }}
    .num {{ text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; }}
    .muted {{ color:var(--muted); font-size:12px; }}
    .prod-stack {{ display:grid; grid-template-columns:1fr; gap:6px; }}
    .prod-chip {{ display:block; min-width:0; border:1px solid #f0d5df; border-radius:7px; background:#fff; padding:6px 7px; font-size:12px; line-height:1.32; }}
    .prod-chip .brand {{ display:block; color:#803555; font-weight:900; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .prod-chip a {{ display:block; margin-top:3px; color:#145aa8; font-weight:900; text-decoration:underline; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .prod-chip .prod-metric {{ display:block; margin-top:3px; color:#52647a; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .empty {{ color:#b89aaa; font-style:italic; font-size:13px; }}
    .footnote {{ margin-top:18px; color:var(--muted); font-size:14px; line-height:1.6; }}
    @media (max-width: 1000px) {{
      main {{ padding:18px; }}
      .metric-row, .kpi-grid {{ grid-template-columns:repeat(2, minmax(0,1fr)); }}
      .segment-head {{ flex-direction:column; }}
      h2 {{ font-size:28px; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <h1>彩胶 6 维交叉组合穷举｜数据库真实枚举完整版</h1>
      <span class="pill">{ASOF_MONTH} 完整月口径</span>
    </div>
  </header>
  <main>
    <section class="hero">
      <div class="eyebrow">6D Combination Index</div>
      <h2>每一行都是一个真实出现的 6 维组合</h2>
      <p>组合结构：<code>胶体细分 × 价格段 × 颜色族 × HEMA状态 × 瓶身工艺 × 颜色支数</code>。本页只展开 2026-04 实际有销售记录的组合，不铺没有销售的空笛卡尔积；每个组合附 BT Top 3 与竞品 Top 3 ASIN。第二个页签按每个胶体取销售额 Top10 组合。</p>
      <div class="metric-row">
        <div class="metric-card"><span>彩胶销售额</span><strong>{money(total["sales"])}</strong><em>ASIN {total["asin_count"]:,}</em></div>
        <div class="metric-card"><span>BT 销售额</span><strong>{money(total["bt_sales"])}</strong><em>BT 市占 {pct(total["bt_sales"] * 100 / total["sales"] if total["sales"] else None)}</em></div>
        <div class="metric-card"><span>胶体主维度</span><strong>{len(segments)}</strong><em>含未映射口径项</em></div>
        <div class="metric-card"><span>6维实际组合</span><strong>{combo_count}</strong><em>不是单维枚举</em></div>
      </div>
    </section>
    <div class="tabbar" role="tablist" aria-label="组合视图">
      <button class="tab-btn active" type="button" data-tab="full">全部 6维组合（{combo_count}）</button>
      <button class="tab-btn" type="button" data-tab="top10">胶体 Top10（{top_combo_count}）</button>
      <a class="download-link" href="{CSV_NAME}" download>下载完整底表 CSV</a>
    </div>
    <section class="tab-page active" id="tab-full">
      <nav class="nav-panel">{full_nav}</nav>
      {''.join(full_sections)}
    </section>
    <section class="tab-page" id="tab-top10">
      <div class="tab-note">胶体 Top10 版：每个胶体按 6 维组合销售额降序只展示前 10 个组合，用于快速看主战场、BT 优势/缺口和竞品可学习 ASIN；完整底表仍在“全部 6维组合”页签。</div>
      <nav class="nav-panel">{top_nav}</nav>
      {''.join(top_sections)}
    </section>
    <p class="footnote">说明：这是实际销售记录形成的多维组合清单。若要强制铺满理论笛卡尔积，需要把空组合也输出，行数会按每个胶体的 价格段×颜色族×HEMA×瓶身×支数 膨胀，业务阅读价值较低。</p>
  </main>
  <script>
    const tabButtons = Array.from(document.querySelectorAll('.tab-btn'));
    const tabPages = Array.from(document.querySelectorAll('.tab-page'));
    tabButtons.forEach((button) => {{
      button.addEventListener('click', () => {{
        const target = button.dataset.tab;
        tabButtons.forEach((btn) => btn.classList.toggle('active', btn === button));
        tabPages.forEach((page) => page.classList.toggle('active', page.id === `tab-${{target}}`));
        history.replaceState(null, '', `#${{target}}`);
      }});
    }});
    const hash = location.hash.replace('#', '');
    if (hash === 'top10') {{
      const topButton = document.querySelector('.tab-btn[data-tab="top10"]');
      if (topButton) topButton.click();
    }}
  </script>
</body>
</html>
"""


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        html_text = render(conn)
        csv_rows = write_combo_csv(conn)
    finally:
        conn.close()
    OUT_FILE.write_text(html_text, encoding="utf-8")
    DEPLOY_FILE.parent.mkdir(parents=True, exist_ok=True)
    DEPLOY_FILE.write_text(html_text, encoding="utf-8")
    print(f"wrote {OUT_FILE}")
    print(f"wrote {DEPLOY_FILE}")
    print(f"wrote {CSV_FILE} ({csv_rows} rows)")
    print(f"wrote {DEPLOY_CSV_FILE} ({csv_rows} rows)")


if __name__ == "__main__":
    main()
