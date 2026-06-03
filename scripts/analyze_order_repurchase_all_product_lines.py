from __future__ import annotations

import csv
import html
import json
import os
import subprocess
import sys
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
    money,
    num,
    pct,
    safe_filename,
)


SCRIPT = Path(__file__).resolve().with_name("analyze_order_repurchase.py")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def fetch_product_lines() -> list[dict[str, Any]]:
    conn = connect()
    try:
        with conn.cursor() as cur:
            return fetch_all(
                cur,
                f"""
                SELECT
                    firstType AS product_line,
                    COUNT(*) AS raw_rows,
                    COUNT(DISTINCT orderId) AS raw_orders,
                    COUNT(DISTINCT asin) AS raw_asins,
                    SUM(quantityOrdered) AS raw_units,
                    SUM(itemPriceAmount_usd) AS raw_sales
                FROM {TABLE}
                WHERE country_code=%s
                  AND purchaseDateLocal >= %s AND purchaseDateLocal < %s
                  AND firstType IS NOT NULL AND firstType != ''
                  AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                  AND buyer_Email IS NOT NULL AND buyer_Email != ''
                  AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                  AND COALESCE(isReturnOrder,0) = 0
                  AND COALESCE(isReplacementOrder,0) = 0
                GROUP BY firstType
                ORDER BY raw_sales DESC
                """,
                (COUNTRY, MONTH_START, MONTH_END),
            )
    finally:
        conn.close()


def fetch_product_line_drilldown() -> list[dict[str, Any]]:
    conn = connect()
    try:
        with conn.cursor() as cur:
            return fetch_all(
                cur,
                f"""
                WITH valid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        firstType AS product_line,
                        COALESCE(NULLIF(secondType, ''), '未识别') AS second_type,
                        COALESCE(NULLIF(detailType, ''), '未识别') AS detail_type,
                        purchaseDateLocal,
                        quantityOrdered,
                        itemPriceAmount_usd
                    FROM {TABLE}
                    WHERE country_code=%s
                      AND firstType IS NOT NULL AND firstType != ''
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                ),
                first_purchase AS (
                    SELECT
                        buyer_key,
                        product_line,
                        second_type,
                        detail_type,
                        MIN(purchaseDateLocal) AS first_purchase_time
                    FROM valid_orders
                    GROUP BY buyer_key, product_line, second_type, detail_type
                ),
                month_buyer AS (
                    SELECT
                        vo.product_line,
                        vo.second_type,
                        vo.detail_type,
                        vo.buyer_key,
                        COUNT(DISTINCT vo.orderId) AS orders,
                        SUM(vo.quantityOrdered) AS units,
                        SUM(vo.itemPriceAmount_usd) AS sales,
                        MAX(CASE WHEN fp.first_purchase_time < %s THEN 1 ELSE 0 END) AS is_historical_repeat
                    FROM valid_orders vo
                    JOIN first_purchase fp
                      ON vo.buyer_key = fp.buyer_key
                     AND vo.product_line = fp.product_line
                     AND vo.second_type = fp.second_type
                     AND vo.detail_type = fp.detail_type
                    WHERE vo.purchaseDateLocal >= %s AND vo.purchaseDateLocal < %s
                    GROUP BY vo.product_line, vo.second_type, vo.detail_type, vo.buyer_key
                )
                SELECT
                    product_line,
                    second_type,
                    detail_type,
                    COUNT(*) AS buyers,
                    SUM(orders) AS orders,
                    SUM(units) AS units,
                    SUM(sales) AS sales,
                    SUM(is_historical_repeat) AS historical_repeat_buyers,
                    SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) AS same_month_multi_order_buyers,
                    SUM(CASE WHEN is_historical_repeat=1 THEN sales ELSE 0 END) AS repeat_sales,
                    SUM(orders) / NULLIF(COUNT(*),0) AS orders_per_buyer,
                    SUM(is_historical_repeat) * 100.0 / NULLIF(COUNT(*),0) AS historical_repeat_buyer_rate_pct,
                    SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*),0) AS same_month_multi_order_buyer_rate_pct,
                    SUM(CASE WHEN is_historical_repeat=1 THEN sales ELSE 0 END) * 100.0 / NULLIF(SUM(sales),0) AS repeat_sales_share_pct
                FROM month_buyer
                GROUP BY product_line, second_type, detail_type
                ORDER BY product_line, sales DESC
                """,
                (COUNTRY, MONTH_START, MONTH_START, MONTH_END),
            )
    finally:
        conn.close()


def run_one_product_line(product_line: str) -> dict[str, Any]:
    env = os.environ.copy()
    env["PRODUCT_LINE"] = "__ALL__" if product_line == "整体" else product_line
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(SCRIPT.parents[1]),
        env=env,
        check=True,
        text=True,
        capture_output=True,
    )
    if completed.stdout.strip():
        print(completed.stdout.strip())
    suffix = safe_filename(product_line)
    result_path = OUT_DIR / f"order_repurchase_analysis_{REPORT_MONTH}_{suffix}.json"
    return json.loads(result_path.read_text(encoding="utf-8"))


def build_index(results: list[dict[str, Any]]) -> str:
    def row(result: dict[str, Any]) -> str:
        product_line = result["filters"]["firstType"]
        suffix = safe_filename(product_line)
        cohort = result["month_cohort"]
        overview = result["overview"]
        link = f"order_repurchase_analysis_{REPORT_MONTH}_{suffix}.html"
        cells = [
            f'<a href="{html.escape(link)}">{html.escape(product_line)}</a>',
            num(cohort.get("buyers")),
            num(cohort.get("orders")),
            num(cohort.get("units")),
            money(cohort.get("sales")),
            pct(cohort.get("historical_repeat_buyer_rate_pct")),
            pct(cohort.get("same_month_multi_order_buyer_rate_pct")),
            pct(cohort.get("repeat_sales_share_pct")),
            pct(overview.get("email_coverage_pct")),
        ]
        return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"

    rows = "\n".join(row(result) for result in results)
    css = """
    body{margin:0;background:#f9eaf1;color:#1f2937;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",Arial,sans-serif;line-height:1.65}
    main{max-width:1280px;margin:0 auto;padding:32px}
    h1{font-size:34px;margin:0 0 8px} h2{font-size:24px;margin:28px 0 12px;border-bottom:2px solid #c44569;padding-bottom:10px}
    .muted{color:#68768a}.note{background:#fffafc;border:1px solid #e8d0d9;border-radius:8px;padding:14px;margin:14px 0}
    table{width:100%;border-collapse:collapse;background:white;margin:12px 0 24px;font-size:14px}
    th{background:#fff4f8;color:#4b6078;border-bottom:2px solid #c44569;text-align:left;padding:10px}
    td{border-bottom:1px solid #e8d0d9;padding:10px;vertical-align:top}
    a{color:#1456a6;font-weight:700}
    """
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>订单复购分析 · 全大品线 · {REPORT_MONTH}</title><style>{css}</style></head>
<body><main>
<h1>订单复购分析 · 全大品线 · {REPORT_MONTH}</h1>
<p class="muted">每个大品线按订单宽表 <code>firstType</code> 单独生成一份复购分析。点击品线名称进入明细页。</p>
<div class="note">复购核心口径：历史复购买家率 = 本月有效买家中，首次有效同品线订单早于本月 1 日的买家数 / 本月有效买家数。金额字段仍仅用于订单表内部行为参考。</div>
<h2>大品线复购汇总</h2>
<table><thead><tr><th>品线</th><th>买家数</th><th>订单数</th><th>销量</th><th>订单金额</th><th>历史复购买家率</th><th>当月多次下单率</th><th>复购销售占比</th><th>邮箱覆盖率</th></tr></thead><tbody>
{rows}
</tbody></table>
</main></body></html>"""


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    product_lines = fetch_product_lines()
    results: list[dict[str, Any]] = []
    print("=== 生成品线：整体 ===")
    results.append(run_one_product_line("整体"))
    for item in product_lines:
        product_line = str(item["product_line"])
        print(f"=== 生成品线：{product_line} ===")
        results.append(run_one_product_line(product_line))

    summary_rows = []
    for result in results:
        product_line = result["filters"]["firstType"]
        suffix = safe_filename(product_line)
        cohort = result["month_cohort"]
        overview = result["overview"]
        summary_rows.append({
            "product_line": product_line,
            "html": f"order_repurchase_analysis_{REPORT_MONTH}_{suffix}.html",
            "buyers": cohort.get("buyers"),
            "orders": cohort.get("orders"),
            "units": cohort.get("units"),
            "sales": cohort.get("sales"),
            "historical_repeat_buyer_rate_pct": cohort.get("historical_repeat_buyer_rate_pct"),
            "same_month_multi_order_buyer_rate_pct": cohort.get("same_month_multi_order_buyer_rate_pct"),
            "repeat_sales_share_pct": cohort.get("repeat_sales_share_pct"),
            "email_coverage_pct": overview.get("email_coverage_pct"),
        })

    index_path = OUT_DIR / f"order_repurchase_analysis_{REPORT_MONTH}_all_product_lines.html"
    summary_path = OUT_DIR / f"order_repurchase_product_line_summary_{REPORT_MONTH}.csv"
    drilldown_path = OUT_DIR / f"order_repurchase_product_line_drilldown_{REPORT_MONTH}.csv"
    drilldown_rows = fetch_product_line_drilldown()
    index_path.write_text(build_index(results), encoding="utf-8")
    write_csv(summary_path, summary_rows)
    write_csv(drilldown_path, drilldown_rows)
    print(json.dumps({
        "product_line_count": len(results),
        "index": str(index_path),
        "summary_csv": str(summary_path),
        "drilldown_csv": str(drilldown_path),
        "drilldown_rows": len(drilldown_rows),
    }, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
