from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any

from analyze_order_repurchase import (
    COUNTRY,
    MONTH_END,
    MONTH_START,
    OUT_DIR,
    REPORT_MONTH,
    TABLE,
    VALID_ORDER_STATUS_SQL,
    connect,
    fetch_all,
    fetch_one,
    money,
    num,
    pct,
)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def asin_link(asin: Any) -> str:
    value = str(asin or "").strip()
    if not value:
        return "-"
    return f'<a href="https://www.amazon.com/dp/{value}" target="_blank">{value}</a>'


def short_text(value: Any, length: int = 72) -> str:
    text = str(value or "").strip()
    return text if len(text) <= length else text[:length] + "..."


def tr(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def flow_svg(line_flows: list[dict[str, Any]], max_links: int = 24) -> str:
    links = [
        {
            "prev": str(row.get("prev_firstType") or "-"),
            "curr": str(row.get("curr_firstType") or "-"),
            "buyers": float(row.get("buyers") or 0),
            "share": float(row.get("buyer_share_pct") or 0),
        }
        for row in line_flows
        if float(row.get("buyers") or 0) > 0
    ][:max_links]
    if not links:
        return '<div class="note">暂无可绘制的流动路径。</div>'

    left_totals: dict[str, float] = {}
    right_totals: dict[str, float] = {}
    for link in links:
        left_totals[link["prev"]] = left_totals.get(link["prev"], 0) + link["buyers"]
        right_totals[link["curr"]] = right_totals.get(link["curr"], 0) + link["buyers"]
    left_nodes = sorted(left_totals, key=left_totals.get, reverse=True)
    right_nodes = sorted(right_totals, key=right_totals.get, reverse=True)

    width = 1180
    height = max(420, max(len(left_nodes), len(right_nodes)) * 54 + 110)
    left_x, right_x = 210, 930
    top = 72
    node_h = 30
    colors = ["#c44569", "#3f9b73", "#2f6fe4", "#d7a67b", "#7a3550", "#6b8aa6", "#b96b96", "#8c7a2f"]
    color_map = {node: colors[i % len(colors)] for i, node in enumerate(left_nodes)}

    def positions(nodes: list[str]) -> dict[str, float]:
        if len(nodes) == 1:
            return {nodes[0]: height / 2}
        span = height - top - 54
        step = span / (len(nodes) - 1)
        return {node: top + i * step for i, node in enumerate(nodes)}

    left_y = positions(left_nodes)
    right_y = positions(right_nodes)
    max_buyers = max(link["buyers"] for link in links)

    paths = []
    for link in links:
        y1 = left_y[link["prev"]]
        y2 = right_y[link["curr"]]
        stroke = 2.5 + (link["buyers"] / max_buyers) ** 0.65 * 26
        color = color_map.get(link["prev"], "#c44569")
        title = html.escape(f'{link["prev"]} → {link["curr"]}: {num(link["buyers"])} 买家，占 {link["share"]:.2f}%')
        paths.append(
            f'<path d="M {left_x+12} {y1} C {left_x+260} {y1}, {right_x-260} {y2}, {right_x-12} {y2}" '
            f'stroke="{color}" stroke-width="{stroke:.1f}" class="flow-link"><title>{title}</title></path>'
        )

    def node_markup(nodes: list[str], totals: dict[str, float], y_map: dict[str, float], x: int, anchor: str) -> str:
        parts = []
        for node in nodes:
            y = y_map[node]
            fill = color_map.get(node, "#6b8aa6") if anchor == "end" else "#6b8aa6"
            rect_x = x - 14 if anchor == "end" else x - 2
            text_x = x - 24 if anchor == "end" else x + 24
            parts.append(f'<rect x="{rect_x}" y="{y-node_h/2:.1f}" width="16" height="{node_h}" rx="6" fill="{fill}"/>')
            parts.append(
                f'<text x="{text_x}" y="{y-2:.1f}" text-anchor="{anchor}" class="flow-node-title">{html.escape(node)}</text>'
            )
            parts.append(
                f'<text x="{text_x}" y="{y+16:.1f}" text-anchor="{anchor}" class="flow-node-meta">{num(totals[node])} 买家</text>'
            )
        return "".join(parts)

    return f"""
    <div class="flow-card">
      <div class="flow-head"><span>上次购买品线</span><span>本月购买品线</span></div>
      <svg viewBox="0 0 {width} {height}" role="img" aria-label="品线流动桑基图">
        <text x="{left_x-18}" y="34" text-anchor="end" class="flow-axis">上次购买</text>
        <text x="{right_x+18}" y="34" text-anchor="start" class="flow-axis">本月购买</text>
        {''.join(paths)}
        {node_markup(left_nodes, left_totals, left_y, left_x, "end")}
        {node_markup(right_nodes, right_totals, right_y, right_x, "start")}
      </svg>
      <p class="muted">展示买家数最高的 Top {len(links)} 条路径；线越粗代表买家数越多，鼠标悬停可看路径数值。</p>
    </div>
    """


def build_html(result: dict[str, Any]) -> str:
    overview = result["overview"]
    line_flows = result["line_source_flows"]
    same_order_pairs = result["same_order_line_pairs"]
    product_paths = result["product_paths"]

    line_flow_html = "".join(
        tr([
            str(i + 1),
            str(r.get("prev_firstType") or "-"),
            str(r.get("curr_firstType") or "-"),
            num(r.get("buyers")),
            num(r.get("orders")),
            money(r.get("sales")),
            pct(r.get("buyer_share_pct")),
        ])
        for i, r in enumerate(line_flows[:60])
    )
    pair_html = "".join(
        tr([
            str(i + 1),
            str(r.get("line_a") or "-"),
            str(r.get("line_b") or "-"),
            num(r.get("orders")),
            num(r.get("buyers")),
            money(r.get("pair_line_sales")),
        ])
        for i, r in enumerate(same_order_pairs[:50])
    )
    product_path_html = "".join(
        tr([
            str(i + 1),
            str(r.get("prev_firstType") or "-"),
            asin_link(r.get("prev_asin")),
            str(r.get("curr_firstType") or "-"),
            asin_link(r.get("curr_asin")),
            num(r.get("buyers")),
            num(r.get("orders")),
            money(r.get("curr_sales")),
            f"{float(r.get('avg_days_between') or 0):.0f}",
        ])
        for i, r in enumerate(product_paths[:80])
    )
    css = """
    body{margin:0;background:#f9eaf1;color:#1f2937;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",Arial,sans-serif;line-height:1.65}
    main{max-width:1360px;margin:0 auto;padding:32px}
    h1{font-size:34px;margin:0 0 8px} h2{font-size:24px;margin:28px 0 12px;border-bottom:2px solid #c44569;padding-bottom:10px}
    .muted{color:#68768a}.grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:18px 0}
    .kpi{background:#fffafc;border:1px solid #e8d0d9;border-radius:8px;padding:16px;min-height:112px}.kpi b{display:block;color:#68768a}.kpi strong{display:block;font-size:28px;margin:8px 0;color:#20202a}
    .note{background:#fffafc;border:1px solid #e8d0d9;border-radius:8px;padding:14px;margin:14px 0}.warn{background:#fff8e9;border-color:#e0be75}
    .flow-card{background:white;border:1px solid #e8d0d9;border-radius:10px;padding:16px;margin:16px 0 22px;overflow-x:auto}
    .flow-card svg{display:block;width:100%;min-width:900px;height:auto}.flow-head{display:flex;justify-content:space-between;color:#7a3550;font-weight:800;letter-spacing:.02em;margin:0 12px 4px}
    .flow-link{fill:none;opacity:.28;stroke-linecap:round;transition:.15s}.flow-link:hover{opacity:.62}
    .flow-node-title{font-size:15px;font-weight:800;fill:#1f2937}.flow-node-meta,.flow-axis{font-size:12px;fill:#68768a}.flow-axis{font-weight:800}
    table{width:100%;border-collapse:collapse;background:white;margin:12px 0 24px;font-size:13px}th{background:#fff4f8;color:#4b6078;border-bottom:2px solid #c44569;text-align:left;padding:10px}td{border-bottom:1px solid #e8d0d9;padding:10px;vertical-align:top}
    a{color:#1456a6;font-weight:700}.scroll{overflow-x:auto}
    @media(max-width:1000px){main{padding:18px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
    """
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>订单流动关系分析 · {REPORT_MONTH}</title><style>{css}</style></head>
<body><main>
<h1>订单流动关系分析 · {REPORT_MONTH}</h1>
<p class="muted">独立分析页，暂不并入主看板。数据源：<code>{TABLE}</code>；仅做聚合分析，不展示明文邮箱。</p>
<div class="note warn">口径提醒：品线流动看的是“同一买家上次有效订单的主品线 → 本月有效订单品线”；同单搭配看同一个 orderId 内出现的多品线组合；产品路径看“上次订单主 ASIN → 本月订单主 ASIN”。同一订单内没有先后顺序，因此不放入跨订单路径。</div>

<h2>1. 整体流动概览</h2>
<div class="grid">
  <div class="kpi"><b>本月买家数</b><strong>{num(overview.get("buyers"))}</strong><span>全部品线去重邮箱</span></div>
  <div class="kpi"><b>历史老客</b><strong>{num(overview.get("existing_buyers"))}</strong><span>{pct(overview.get("existing_buyer_rate_pct"))}</span></div>
  <div class="kpi"><b>新客/首购</b><strong>{num(overview.get("new_buyers"))}</strong><span>{pct(overview.get("new_buyer_rate_pct"))}</span></div>
  <div class="kpi"><b>本月跨品线买家</b><strong>{num(overview.get("cross_line_buyers"))}</strong><span>{pct(overview.get("cross_line_buyer_rate_pct"))}</span></div>
  <div class="kpi"><b>本月订单数</b><strong>{num(overview.get("orders"))}</strong><span>按 orderId 去重</span></div>
</div>

<h2>2. 品线流入/流出路径</h2>
<p class="muted">上一单主品线到本月购买品线。上一单没有历史记录的买家归为“新客/首购”。</p>
{flow_svg(line_flows)}
<div class="scroll"><table><thead><tr><th>#</th><th>上次购买品线</th><th>本月购买品线</th><th>买家数</th><th>订单数</th><th>订单金额</th><th>占本月买家</th></tr></thead><tbody>{line_flow_html}</tbody></table></div>

<h2>3. 同单品线搭配</h2>
<p class="muted">同一个订单里同时出现两个大品线，适合看组合购买和加购关系，不代表先后复购。</p>
<div class="scroll"><table><thead><tr><th>#</th><th>品线 A</th><th>品线 B</th><th>同单订单数</th><th>买家数</th><th>组合行金额</th></tr></thead><tbody>{pair_html}</tbody></table></div>

<h2>4. 产品主路径 Top</h2>
<p class="muted">每个订单取销售额最高的主 ASIN，观察买家从上一单主 ASIN 流向本月主 ASIN 的路径。</p>
<div class="scroll"><table><thead><tr><th>#</th><th>上次品线</th><th>上次 ASIN</th><th>本月品线</th><th>本月 ASIN</th><th>买家数</th><th>订单数</th><th>本月金额</th><th>平均间隔天</th></tr></thead><tbody>{product_path_html}</tbody></table></div>

</main></body></html>"""


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        with conn.cursor() as cur:
            overview = fetch_one(
                cur,
                f"""
                WITH valid_order_type AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        MIN(purchaseDateLocal) AS order_time,
                        firstType,
                        SUM(itemPriceAmount_usd) AS sales
                    FROM {TABLE}
                    WHERE country_code=%s
                      AND firstType IS NOT NULL AND firstType != ''
                      AND purchaseDateLocal < %s
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                    GROUP BY LOWER(TRIM(buyer_Email)), orderId, firstType
                ),
                month_buyer AS (
                    SELECT
                        buyer_key,
                        COUNT(DISTINCT orderId) AS orders,
                        COUNT(DISTINCT firstType) AS line_count,
                        SUM(sales) AS sales
                    FROM valid_order_type
                    WHERE order_time >= %s AND order_time < %s
                    GROUP BY buyer_key
                ),
                history AS (
                    SELECT DISTINCT buyer_key
                    FROM valid_order_type
                    WHERE order_time < %s
                )
                SELECT
                    COUNT(*) AS buyers,
                    SUM(month_buyer.orders) AS orders,
                    SUM(month_buyer.sales) AS sales,
                    SUM(CASE WHEN history.buyer_key IS NOT NULL THEN 1 ELSE 0 END) AS existing_buyers,
                    SUM(CASE WHEN history.buyer_key IS NULL THEN 1 ELSE 0 END) AS new_buyers,
                    SUM(CASE WHEN month_buyer.line_count >= 2 THEN 1 ELSE 0 END) AS cross_line_buyers,
                    SUM(CASE WHEN history.buyer_key IS NOT NULL THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*),0) AS existing_buyer_rate_pct,
                    SUM(CASE WHEN history.buyer_key IS NULL THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*),0) AS new_buyer_rate_pct,
                    SUM(CASE WHEN month_buyer.line_count >= 2 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*),0) AS cross_line_buyer_rate_pct
                FROM month_buyer
                LEFT JOIN history ON month_buyer.buyer_key = history.buyer_key
                """,
                (COUNTRY, MONTH_END, MONTH_START, MONTH_END, MONTH_START),
            )

            line_source_flows = fetch_all(
                cur,
                f"""
                WITH valid_order_type AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        MIN(purchaseDateLocal) AS order_time,
                        firstType,
                        SUM(itemPriceAmount_usd) AS sales
                    FROM {TABLE}
                    WHERE country_code=%s
                      AND firstType IS NOT NULL AND firstType != ''
                      AND purchaseDateLocal < %s
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                    GROUP BY LOWER(TRIM(buyer_Email)), orderId, firstType
                ),
                month_buyers AS (
                    SELECT DISTINCT buyer_key
                    FROM valid_order_type
                    WHERE order_time >= %s AND order_time < %s
                ),
                prev_order_time AS (
                    SELECT v.buyer_key, MAX(v.order_time) AS prev_time
                    FROM valid_order_type v
                    JOIN month_buyers mb ON v.buyer_key = mb.buyer_key
                    WHERE v.order_time < %s
                    GROUP BY v.buyer_key
                ),
                prev_type AS (
                    SELECT buyer_key, firstType AS prev_firstType
                    FROM (
                        SELECT
                            v.buyer_key,
                            v.firstType,
                            ROW_NUMBER() OVER (PARTITION BY v.buyer_key ORDER BY v.sales DESC, v.firstType) AS rn
                        FROM valid_order_type v
                        JOIN prev_order_time p ON v.buyer_key = p.buyer_key AND v.order_time = p.prev_time
                    ) t
                    WHERE rn = 1
                ),
                curr_type AS (
                    SELECT
                        buyer_key,
                        firstType AS curr_firstType,
                        COUNT(DISTINCT orderId) AS orders,
                        SUM(sales) AS sales
                    FROM valid_order_type
                    WHERE order_time >= %s AND order_time < %s
                    GROUP BY buyer_key, firstType
                ),
                total AS (
                    SELECT COUNT(DISTINCT buyer_key) AS buyers FROM curr_type
                )
                SELECT
                    COALESCE(prev_type.prev_firstType, '新客/首购') AS prev_firstType,
                    curr_type.curr_firstType,
                    COUNT(DISTINCT curr_type.buyer_key) AS buyers,
                    SUM(curr_type.orders) AS orders,
                    SUM(curr_type.sales) AS sales,
                    COUNT(DISTINCT curr_type.buyer_key) * 100.0 / NULLIF(MAX(total.buyers),0) AS buyer_share_pct
                FROM curr_type
                LEFT JOIN prev_type ON curr_type.buyer_key = prev_type.buyer_key
                CROSS JOIN total
                GROUP BY COALESCE(prev_type.prev_firstType, '新客/首购'), curr_type.curr_firstType
                ORDER BY buyers DESC, sales DESC
                LIMIT 100
                """,
                (COUNTRY, MONTH_END, MONTH_START, MONTH_END, MONTH_START, MONTH_START, MONTH_END),
            )

            same_order_line_pairs = fetch_all(
                cur,
                f"""
                WITH order_type AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        firstType,
                        SUM(itemPriceAmount_usd) AS sales
                    FROM {TABLE}
                    WHERE country_code=%s
                      AND firstType IS NOT NULL AND firstType != ''
                      AND purchaseDateLocal >= %s AND purchaseDateLocal < %s
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                    GROUP BY LOWER(TRIM(buyer_Email)), orderId, firstType
                )
                SELECT
                    a.firstType AS line_a,
                    b.firstType AS line_b,
                    COUNT(DISTINCT a.orderId) AS orders,
                    COUNT(DISTINCT a.buyer_key) AS buyers,
                    SUM(a.sales + b.sales) AS pair_line_sales
                FROM order_type a
                JOIN order_type b ON a.orderId = b.orderId AND a.firstType < b.firstType
                GROUP BY a.firstType, b.firstType
                ORDER BY orders DESC, pair_line_sales DESC
                LIMIT 50
                """,
                (COUNTRY, MONTH_START, MONTH_END),
            )

            product_paths = fetch_all(
                cur,
                f"""
                WITH order_product AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        MIN(purchaseDateLocal) AS order_time,
                        firstType,
                        asin,
                        MAX(productName) AS product_name,
                        SUM(itemPriceAmount_usd) AS sales
                    FROM {TABLE}
                    WHERE country_code=%s
                      AND firstType IS NOT NULL AND firstType != ''
                      AND asin IS NOT NULL AND asin != ''
                      AND purchaseDateLocal < %s
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                    GROUP BY LOWER(TRIM(buyer_Email)), orderId, firstType, asin
                ),
                order_main AS (
                    SELECT *
                    FROM (
                        SELECT
                            order_product.*,
                            ROW_NUMBER() OVER (PARTITION BY buyer_key, orderId ORDER BY sales DESC, asin) AS rn
                        FROM order_product
                    ) t
                    WHERE rn = 1
                ),
                sequenced AS (
                    SELECT
                        buyer_key,
                        orderId,
                        order_time,
                        firstType,
                        asin,
                        product_name,
                        sales,
                        LAG(order_time, 1, NULL) OVER (PARTITION BY buyer_key ORDER BY order_time, orderId) AS prev_order_time,
                        LAG(firstType, 1, NULL) OVER (PARTITION BY buyer_key ORDER BY order_time, orderId) AS prev_firstType,
                        LAG(asin, 1, NULL) OVER (PARTITION BY buyer_key ORDER BY order_time, orderId) AS prev_asin,
                        LAG(product_name, 1, NULL) OVER (PARTITION BY buyer_key ORDER BY order_time, orderId) AS prev_product_name
                    FROM order_main
                )
                SELECT
                    prev_firstType,
                    prev_asin,
                    MAX(prev_product_name) AS prev_product_name,
                    firstType AS curr_firstType,
                    asin AS curr_asin,
                    MAX(product_name) AS curr_product_name,
                    COUNT(DISTINCT buyer_key) AS buyers,
                    COUNT(DISTINCT orderId) AS orders,
                    SUM(sales) AS curr_sales,
                    AVG(DATEDIFF(order_time, prev_order_time)) AS avg_days_between
                FROM sequenced
                WHERE order_time >= %s AND order_time < %s
                  AND prev_asin IS NOT NULL
                GROUP BY prev_firstType, prev_asin, firstType, asin
                ORDER BY buyers DESC, curr_sales DESC
                LIMIT 100
                """,
                (COUNTRY, MONTH_END, MONTH_START, MONTH_END),
            )

            result = {
                "source_table": TABLE,
                "report_month": REPORT_MONTH,
                "filters": {
                    "country_code": COUNTRY,
                    "month_start": MONTH_START,
                    "month_end_exclusive": MONTH_END,
                    "valid_order_filter": f"buyer_Email not null; firstType not null; orderStatus in {VALID_ORDER_STATUS_SQL}; origin_orderStatus not Canceled/Cancelled; isReturnOrder=0; isReplacementOrder=0",
                },
                "overview": overview,
                "line_source_flows": line_source_flows,
                "same_order_line_pairs": same_order_line_pairs,
                "product_paths": product_paths,
            }

            (OUT_DIR / f"order_flow_analysis_{REPORT_MONTH}.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
            (OUT_DIR / f"order_flow_analysis_{REPORT_MONTH}.html").write_text(build_html(result), encoding="utf-8")
            write_csv(OUT_DIR / f"order_flow_line_source_{REPORT_MONTH}.csv", line_source_flows)
            write_csv(OUT_DIR / f"order_flow_same_order_pairs_{REPORT_MONTH}.csv", same_order_line_pairs)
            write_csv(OUT_DIR / f"order_flow_product_paths_{REPORT_MONTH}.csv", product_paths)
            print(json.dumps({
                "html": str(OUT_DIR / f"order_flow_analysis_{REPORT_MONTH}.html"),
                "buyers": overview.get("buyers"),
                "existing_buyer_rate_pct": overview.get("existing_buyer_rate_pct"),
                "cross_line_buyer_rate_pct": overview.get("cross_line_buyer_rate_pct"),
                "line_flow_rows": len(line_source_flows),
                "same_order_pairs": len(same_order_line_pairs),
                "product_paths": len(product_paths),
            }, ensure_ascii=False, indent=2, default=str))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
