from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymysql


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs" / "order_repurchase"
TABLE = "dws.dws_mkt_amazon_day_sales_order_fact_wide_di"
REPORT_MONTH = "2026-04"
MONTH_START = f"{REPORT_MONTH}-01"
MONTH_END = "2026-05-01"
COUNTRY = "US"
VALID_ORDER_STATUS_SQL = "('Shipped','Pending','Unshipped','PendingAvailability','PartiallyShipped')"
PRODUCT_LINE_ENV = os.environ.get("PRODUCT_LINE", "彩胶")
ALL_PRODUCT_LINES = PRODUCT_LINE_ENV in {"__ALL__", "ALL", "_all", "整体"}
PRODUCT_LINE = "整体" if ALL_PRODUCT_LINES else PRODUCT_LINE_ENV
PRODUCT_LINE_TEXT = "全部品线" if ALL_PRODUCT_LINES else PRODUCT_LINE


def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", value.strip(), flags=re.UNICODE).strip("_")
    return cleaned or "unknown"


def product_line_clause() -> tuple[str, tuple[Any, ...]]:
    if ALL_PRODUCT_LINES:
        return "AND firstType IS NOT NULL AND firstType != ''", ()
    return "AND firstType=%s", (PRODUCT_LINE,)


def connect() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def as_jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


def fetch_all(cur: pymysql.cursors.DictCursor, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    cur.execute(sql, args)
    return [{k: as_jsonable(v) for k, v in row.items()} for row in cur.fetchall()]


def fetch_one(cur: pymysql.cursors.DictCursor, sql: str, args: tuple[Any, ...] = ()) -> dict[str, Any]:
    rows = fetch_all(cur, sql, args)
    return rows[0] if rows else {}


def money(value: Any) -> str:
    value = float(value or 0)
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.2f}"


def pct(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):.2f}%"


def delta_pp(cur: Any, prev: Any) -> str:
    if cur is None or prev is None:
        return "-"
    value = float(cur) - float(prev)
    return f"{value:+.2f}pp"


def num(value: Any) -> str:
    return f"{float(value or 0):,.0f}"


def hash_email(email: str) -> str:
    normalized = (email or "").strip().lower()
    if not normalized:
        return ""
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def normalize_interval_bucket(bucket: str) -> str:
    mapping = {
        "b1_0_30": "0-30天",
        "b2_31_60": "31-60天",
        "b3_61_90": "61-90天",
        "b4_91_180": "91-180天",
        "b5_181_365": "181-365天",
        "b6_365_plus": "365天+",
    }
    return mapping.get(bucket, bucket)


def month_diff(start_month: str, end_month: str) -> int:
    start_year, start_mon = [int(part) for part in start_month.split("-")]
    end_year, end_mon = [int(part) for part in end_month.split("-")]
    return (end_year - start_year) * 12 + (end_mon - start_mon)


def build_retention_cohort(activity_rows: list[dict[str, Any]], report_month: str, max_offset: int = 24) -> list[dict[str, Any]]:
    cohorts: dict[str, dict[int, float]] = {}
    for row in activity_rows:
        cohort_month = str(row.get("cohort_month") or "")
        if not cohort_month:
            continue
        raw_offset = row.get("month_offset")
        if raw_offset in (None, ""):
            pay_month = str(row.get("pay_month") or "")
            if not pay_month:
                continue
            offset = month_diff(cohort_month, pay_month)
        else:
            offset = int(float(raw_offset))
        if offset < 0 or offset > max_offset:
            continue
        cohorts.setdefault(cohort_month, {})[offset] = float(row.get("paid_buyers") or 0)

    output = []
    for cohort_month in sorted(cohorts):
        paid_by_offset = cohorts[cohort_month]
        cohort_buyers = paid_by_offset.get(0, 0)
        age = month_diff(cohort_month, report_month)
        row: dict[str, Any] = {
            "cohort_month": cohort_month,
            "cohort_buyers": cohort_buyers,
        }
        for offset in range(max_offset + 1):
            if offset > age:
                row[f"m{offset}_paid_buyers"] = ""
                row[f"m{offset}_retention_pct"] = ""
                continue
            paid_buyers = paid_by_offset.get(offset, 0)
            row[f"m{offset}_paid_buyers"] = paid_buyers
            row[f"m{offset}_retention_pct"] = paid_buyers * 100.0 / cohort_buyers if cohort_buyers else None
        output.append(row)
    return output


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def build_html(result: dict[str, Any]) -> str:
    overview = result["overview"]
    cohort = result["month_cohort"]
    monthly_rows = result["monthly_trend"]
    top_repeat = result["top_repeat_products"]
    interval_rows = result["repurchase_interval_buckets"]
    product_line = result["filters"]["firstType"]
    product_line_text = result["filters"].get("product_line_text", product_line)

    def tr(cells: list[str]) -> str:
        return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"

    def kpi_card(label: str, value: str, note: str, tooltip: str) -> str:
        tip = tooltip.replace('"', "&quot;")
        return (
            '<div class="kpi">'
            f'<b><span>{label}</span><span class="k-help" tabindex="0" data-tip="{tip}">?</span></b>'
            f'<strong>{value}</strong><span>{note}</span></div>'
        )

    def metric_rows() -> str:
        email_n = float(overview.get("raw_rows") or 0) - float(overview.get("email_missing_rows") or 0)
        rows = [
            [
                "邮箱覆盖率",
                num(email_n),
                num(overview.get("raw_rows")),
                pct(overview.get("email_coverage_pct")),
                f"本月{product_line_text}原始订单行中，buyer_Email 非空的行数占比。用于判断复购分析可用性，不代表有效订单过滤后行数。",
                "buyer_Email, firstType, country_code, purchaseDateLocal",
            ],
            [
                "历史复购买家率",
                num(cohort.get("historical_repeat_buyers")),
                num(cohort.get("buyers")),
                pct(cohort.get("historical_repeat_buyer_rate_pct")),
                f"本月有效{product_line_text}买家中，首次有效{product_line_text}订单时间早于本月 1 日的买家占比。不是“本月买两次”的比例。",
                "buyer_Email, purchaseDateLocal, orderStatus, isReturnOrder, isReplacementOrder",
            ],
            [
                "当月多次下单率",
                num(cohort.get("same_month_multi_order_buyers")),
                num(cohort.get("buyers")),
                pct(cohort.get("same_month_multi_order_buyer_rate_pct")),
                f"本月有效{product_line_text}买家中，本月有效订单数 >= 2 的买家占比。",
                "buyer_Email, orderId, purchaseDateLocal",
            ],
            [
                "复购买家销售占比",
                money(cohort.get("repeat_sales")),
                money(cohort.get("sales")),
                pct(cohort.get("repeat_sales_share_pct")),
                "本月历史复购买家贡献的订单金额 / 本月有效订单金额。金额字段只作订单表内部行为参考。",
                "itemPriceAmount_usd, buyer_Email, purchaseDateLocal",
            ],
            [
                "人均订单数",
                num(cohort.get("orders")),
                num(cohort.get("buyers")),
                f'{float(cohort.get("orders_per_buyer") or 0):.2f}',
                "本月有效订单数 / 本月有效买家数，用于衡量当月购买频次。",
                "orderId, buyer_Email",
            ],
        ]
        return "".join(tr(row) for row in rows)

    def repeat_rate_svg(rows: list[dict[str, Any]]) -> str:
        points = [
            (row["month"], float(row.get("historical_repeat_buyer_rate_pct") or 0))
            for row in rows
            if row.get("historical_repeat_buyer_rate_pct") is not None
        ]
        if len(points) < 2:
            return '<div class="note">趋势数据不足，无法绘制曲线。</div>'
        width, height = 980, 320
        left, right, top, bottom = 58, 24, 26, 46
        vals = [v for _, v in points]
        lo = max(0, min(vals) - 4)
        hi = min(100, max(vals) + 4)
        if hi - lo < 8:
            hi = lo + 8
        x_step = (width - left - right) / (len(points) - 1)
        def x(i: int) -> float:
            return left + i * x_step
        def y(v: float) -> float:
            return top + (hi - v) / (hi - lo) * (height - top - bottom)
        polyline = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, (_, v) in enumerate(points))
        area = f"{left},{height-bottom} {polyline} {width-right},{height-bottom}"
        grid = []
        for i in range(5):
            value = lo + (hi - lo) * i / 4
            yy = y(value)
            grid.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{width-right}" y2="{yy:.1f}" class="grid-line"/>')
            grid.append(f'<text x="10" y="{yy+4:.1f}" class="axis-label">{value:.0f}%</text>')
        labels = []
        label_indexes = sorted(set([0, len(points) - 1, len(points) // 4, len(points) // 2, len(points) * 3 // 4]))
        for i in label_indexes:
            labels.append(f'<text x="{x(i):.1f}" y="{height-14}" text-anchor="middle" class="axis-label">{points[i][0]}</text>')
        dots = "".join(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3.5" class="dot"><title>{m}: {v:.2f}%</title></circle>' for i, (m, v) in enumerate(points))
        latest_m, latest_v = points[-1]
        latest_label = f'<text x="{x(len(points)-1)-6:.1f}" y="{y(latest_v)-10:.1f}" text-anchor="end" class="last-label">{latest_m} {latest_v:.2f}%</text>'
        return f"""
        <div class="chart-card">
          <svg viewBox="0 0 {width} {height}" role="img" aria-label="历史复购买家率趋势">
            <polygon points="{area}" class="area"/>
            {''.join(grid)}
            <line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" class="axis"/>
            <polyline points="{polyline}" class="line"/>
            {dots}
            {latest_label}
            {''.join(labels)}
          </svg>
        </div>
        """

    def trend_interpretation(rows: list[dict[str, Any]]) -> str:
        if len(rows) < 2:
            return "趋势数据不足。"
        latest = rows[-1]
        prev = rows[-2]
        latest_rate = latest.get("historical_repeat_buyer_rate_pct")
        prev_rate = prev.get("historical_repeat_buyer_rate_pct")
        yoy_row = next((r for r in rows if r.get("month") == f"{int(latest['month'][:4])-1}-{latest['month'][5:7]}"), None)
        last_3 = rows[-3:] if len(rows) >= 3 else rows
        avg_3 = sum(float(r.get("historical_repeat_buyer_rate_pct") or 0) for r in last_3) / len(last_3)
        max_row = max(rows, key=lambda r: float(r.get("historical_repeat_buyer_rate_pct") or 0))
        min_row = min(rows, key=lambda r: float(r.get("historical_repeat_buyer_rate_pct") or 0))
        yoy_text = "去年同期缺少数据"
        if yoy_row:
            yoy_text = f"同比 {delta_pp(latest_rate, yoy_row.get('historical_repeat_buyer_rate_pct'))}"
        direction = "基本持平"
        if latest_rate is not None and prev_rate is not None:
            d = float(latest_rate) - float(prev_rate)
            if d > 1:
                direction = "环比明显提升"
            elif d < -1:
                direction = "环比回落"
        return (
            f"{latest['month']} 历史复购买家率 {pct(latest_rate)}，环比 {delta_pp(latest_rate, prev_rate)}，{yoy_text}；"
            f"近 3 个月均值 {avg_3:.2f}%，当前表现为{direction}。"
            f"观察期峰值为 {max_row['month']} 的 {pct(max_row.get('historical_repeat_buyer_rate_pct'))}，"
            f"低点为 {min_row['month']} 的 {pct(min_row.get('historical_repeat_buyer_rate_pct'))}。"
        )

    monthly_html = "".join(
        tr([
            r["month"],
            num(r["buyers"]),
            num(r["orders"]),
            num(r["units"]),
            money(r["sales"]),
            pct(r["historical_repeat_buyer_rate_pct"]),
            pct(r["same_month_multi_order_buyer_rate_pct"]),
            pct(r["repeat_sales_share_pct"]),
        ])
        for r in monthly_rows
    )
    top_html = "".join(
        tr([
            str(i + 1),
            f'<a href="https://www.amazon.com/dp/{r["asin"]}" target="_blank">{r["asin"]}</a>',
            str(r.get("product_name") or r.get("msku") or "")[:70],
            num(r.get("repeat_buyers")),
            num(r.get("repeat_orders")),
            money(r.get("repeat_sales")),
            pct(r.get("repeat_sales_share_pct")),
        ])
        for i, r in enumerate(top_repeat)
    )
    interval_html = "".join(
        tr([
            r["bucket"],
            num(r["buyer_pairs"]),
            pct(r["share_pct"]),
        ])
        for r in interval_rows
    )
    css = """
    body{margin:0;background:#f9eaf1;color:#1f2937;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",Arial,sans-serif;line-height:1.6}
    main{max-width:1280px;margin:0 auto;padding:32px}
    h1{font-size:34px;margin:0 0 8px} h2{font-size:24px;margin:28px 0 12px;border-bottom:2px solid #c44569;padding-bottom:10px}
    .muted{color:#68768a}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:18px 0}
    .kpi{background:#fffafc;border:1px solid #e8d0d9;border-radius:8px;padding:16px;min-height:112px}.kpi b{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;color:#68768a}.kpi strong{display:block;font-size:28px;margin:8px 0;color:#20202a}
    .k-help{position:relative;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;width:22px;height:22px;border:1px solid #91a4bf;border-radius:999px;color:#4b6078;font-size:14px;background:white;cursor:help}
    .k-help::after{content:attr(data-tip);position:absolute;right:0;top:28px;z-index:10;width:310px;max-width:70vw;background:#111827;color:white;border-radius:8px;padding:10px 12px;font-weight:500;line-height:1.55;font-size:13px;box-shadow:0 12px 30px rgba(15,23,42,.22);opacity:0;visibility:hidden;transform:translateY(-4px);transition:.15s}
    .k-help:hover::after,.k-help:focus::after{opacity:1;visibility:visible;transform:translateY(0)}
    table{width:100%;border-collapse:collapse;background:white;margin:12px 0 24px;font-size:13px}th{background:#fff4f8;color:#4b6078;border-bottom:2px solid #c44569;text-align:left;padding:10px}td{border-bottom:1px solid #e8d0d9;padding:10px;vertical-align:top}
    .note{background:#fffafc;border:1px solid #e8d0d9;border-radius:8px;padding:14px;margin:14px 0}.warn{background:#fff8e9;border-color:#e0be75}
    .chart-card{background:white;border:1px solid #e8d0d9;border-radius:8px;padding:16px;margin:14px 0 22px}.chart-card svg{display:block;width:100%;height:auto}.grid-line{stroke:#ead5df;stroke-width:1}.axis{stroke:#91a4bf;stroke-width:1.2}.line{fill:none;stroke:#c44569;stroke-width:3;stroke-linejoin:round;stroke-linecap:round}.area{fill:#c44569;opacity:.08}.dot{fill:#c44569;stroke:white;stroke-width:2}.axis-label{fill:#68768a;font-size:12px}.last-label{fill:#7a3550;font-weight:800;font-size:13px}
    a{color:#1456a6}
    @media(max-width:900px){main{padding:18px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}table{font-size:12px}.k-help::after{right:auto;left:-120px}}
    """
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{product_line}订单复购分析 · {REPORT_MONTH}</title><style>{css}</style></head>
<body><main>
<h1>{product_line}订单复购分析 · {REPORT_MONTH}</h1>
<p class="muted">独立分析页，暂不并入主看板。数据源：<code>{TABLE}</code>；买家邮箱仅用于去重和复购识别，输出不展示明文邮箱。</p>
<div class="note warn">口径提醒：订单宽表适合做“买家/订单行为”分析；当前 <code>itemPriceAmount_usd</code> 与利润表/市占修正后的销售额不完全一致，金额只作为订单表内部参考。</div>

<h2>1. 核心指标分子分母与口径</h2>
<table><thead><tr><th>指标</th><th>分子</th><th>分母</th><th>结果</th><th>口径说明</th><th>追溯字段</th></tr></thead><tbody>{metric_rows()}</tbody></table>

<h2>2. 核心结论</h2>
<div class="grid">
  {kpi_card("本月买家数", num(cohort["buyers"]), f"有效邮箱覆盖 {pct(overview['email_coverage_pct'])}", f"本月有效{product_line_text}订单中，buyer_Email 非空且完成基础订单过滤后，按邮箱去重的买家数。")}
  {kpi_card("历史复购买家率", pct(cohort["historical_repeat_buyer_rate_pct"]), f"{num(cohort['historical_repeat_buyers'])} / {num(cohort['buyers'])}", f"分子是本月买家中首次有效{product_line_text}订单早于本月 1 日的买家数；分母是本月有效买家数。")}
  {kpi_card("当月多次下单率", pct(cohort["same_month_multi_order_buyer_rate_pct"]), f"{num(cohort['same_month_multi_order_buyers'])} / {num(cohort['buyers'])}", "分子是本月有效订单数大于等于 2 的买家数；分母是本月有效买家数。")}
  {kpi_card("复购买家销售占比", pct(cohort["repeat_sales_share_pct"]), f"{money(cohort['repeat_sales'])} / {money(cohort['sales'])}", "分子是历史复购买家贡献的本月订单金额；分母是本月有效订单金额。")}
</div>
<div class="grid">
  {kpi_card("订单数", num(cohort["orders"]), "按 orderId 去重", f"本月有效{product_line_text}订单的去重订单数。")}
  {kpi_card("销量", num(cohort["units"]), "SUM(quantityOrdered)", f"本月有效{product_line_text}订单行的 quantityOrdered 汇总。")}
  {kpi_card("订单金额", money(cohort["sales"]), "SUM(itemPriceAmount_usd)", "订单宽表内金额字段，仅用于本页订单行为分析，不与利润表官方销售额混用。")}
  {kpi_card("人均订单数", f'{float(cohort["orders_per_buyer"] or 0):.2f}', f"{num(cohort['orders'])} / {num(cohort['buyers'])}", "本月有效订单数除以本月有效买家数。")}
</div>

<h2>3. 历史复购买家率趋势</h2>
<div class="note">{trend_interpretation(monthly_rows)}</div>
{repeat_rate_svg(monthly_rows)}

<h2>4. 月度明细表</h2>
<table><thead><tr><th>月份</th><th>买家数</th><th>订单数</th><th>销量</th><th>订单金额</th><th>历史复购买家率</th><th>当月多次下单率</th><th>复购销售占比</th></tr></thead><tbody>{monthly_html}</tbody></table>

<h2>5. 复购间隔分布</h2>
<table><thead><tr><th>间隔</th><th>买家-复购对数</th><th>占比</th></tr></thead><tbody>{interval_html}</tbody></table>

<h2>6. 复购买家 Top ASIN</h2>
<table><thead><tr><th>#</th><th>ASIN</th><th>本地品名/MSKU</th><th>复购买家</th><th>复购订单</th><th>复购订单金额</th><th>复购销售占比</th></tr></thead><tbody>{top_html}</tbody></table>

</main></body></html>"""


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        with conn.cursor() as cur:
            line_clause, line_args = product_line_clause()
            raw_overview = fetch_one(
                cur,
                f"""
                SELECT
                    COUNT(*) AS raw_rows,
                    COUNT(DISTINCT orderId) AS raw_orders,
                    COUNT(DISTINCT buyer_Email) AS raw_buyers,
                    SUM(CASE WHEN buyer_Email IS NULL OR buyer_Email='' THEN 1 ELSE 0 END) AS email_missing_rows
                FROM {TABLE}
                WHERE country_code=%s {line_clause}
                  AND purchaseDateLocal >= %s AND purchaseDateLocal < %s
                  AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_END),
            )
            valid_overview = fetch_one(
                cur,
                f"""
                SELECT
                    COUNT(*) AS row_count,
                    COUNT(DISTINCT orderId) AS orders,
                    COUNT(DISTINCT LOWER(TRIM(buyer_Email))) AS buyers,
                    COUNT(DISTINCT asin) AS asin_count,
                    SUM(quantityOrdered) AS units,
                    SUM(itemPriceAmount_usd) AS sales
                FROM {TABLE}
                WHERE country_code=%s {line_clause}
                  AND purchaseDateLocal >= %s AND purchaseDateLocal < %s
                  AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                  AND buyer_Email IS NOT NULL AND buyer_Email != ''
                  AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                  AND COALESCE(isReturnOrder,0) = 0
                  AND COALESCE(isReplacementOrder,0) = 0
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_END),
            )
            raw_rows = float(raw_overview.get("raw_rows") or 0)
            overview = {
                **raw_overview,
                **{f"valid_{k}": v for k, v in valid_overview.items()},
                "email_coverage_pct": (1 - float(raw_overview.get("email_missing_rows") or 0) / raw_rows) * 100 if raw_rows else None,
            }

            month_cohort = fetch_one(
                cur,
                f"""
                WITH valid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        asin,
                        purchaseDateLocal,
                        quantityOrdered,
                        itemPriceAmount_usd
                    FROM {TABLE}
                    WHERE country_code=%s {line_clause}
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                ),
                first_purchase AS (
                    SELECT buyer_key, MIN(purchaseDateLocal) AS first_purchase_time
                    FROM valid_orders
                    GROUP BY buyer_key
                ),
                month_buyer AS (
                    SELECT
                        vo.buyer_key,
                        COUNT(DISTINCT vo.orderId) AS orders,
                        SUM(vo.quantityOrdered) AS units,
                        SUM(vo.itemPriceAmount_usd) AS sales,
                        MAX(CASE WHEN fp.first_purchase_time < %s THEN 1 ELSE 0 END) AS is_historical_repeat
                    FROM valid_orders vo
                    JOIN first_purchase fp ON vo.buyer_key = fp.buyer_key
                    WHERE vo.purchaseDateLocal >= %s AND vo.purchaseDateLocal < %s
                    GROUP BY vo.buyer_key
                )
                SELECT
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
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_START, MONTH_END),
            )

            monthly_trend = fetch_all(
                cur,
                f"""
                WITH valid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        DATE_FORMAT(purchaseDateLocal, '%%Y-%%m') AS month,
                        purchaseDateLocal,
                        quantityOrdered,
                        itemPriceAmount_usd
                    FROM {TABLE}
                    WHERE country_code=%s {line_clause}
                      AND purchaseDateLocal < %s
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                ),
                first_purchase AS (
                    SELECT buyer_key, MIN(purchaseDateLocal) AS first_purchase_time
                    FROM valid_orders
                    GROUP BY buyer_key
                ),
                month_buyer AS (
                    SELECT
                        vo.month,
                        vo.buyer_key,
                        COUNT(DISTINCT vo.orderId) AS orders,
                        SUM(vo.quantityOrdered) AS units,
                        SUM(vo.itemPriceAmount_usd) AS sales,
                        MAX(vo.purchaseDateLocal) AS last_purchase_time,
                        MAX(CASE WHEN fp.first_purchase_time < CONCAT(vo.month, '-01') THEN 1 ELSE 0 END) AS is_historical_repeat
                    FROM valid_orders vo
                    JOIN first_purchase fp ON vo.buyer_key = fp.buyer_key
                    GROUP BY vo.month, vo.buyer_key
                )
                SELECT
                    month,
                    COUNT(*) AS buyers,
                    SUM(orders) AS orders,
                    SUM(units) AS units,
                    SUM(sales) AS sales,
                    AVG(DATEDIFF(DATE_ADD(CAST(CONCAT(month, '-01') AS DATE), INTERVAL 1 MONTH), last_purchase_time) - 1) AS avg_recency_days,
                    SUM(is_historical_repeat) AS historical_repeat_buyers,
                    SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) AS same_month_multi_order_buyers,
                    SUM(CASE WHEN is_historical_repeat=1 THEN sales ELSE 0 END) AS repeat_sales,
                    SUM(is_historical_repeat) * 100.0 / NULLIF(COUNT(*),0) AS historical_repeat_buyer_rate_pct,
                    SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*),0) AS same_month_multi_order_buyer_rate_pct,
                    SUM(CASE WHEN is_historical_repeat=1 THEN sales ELSE 0 END) * 100.0 / NULLIF(SUM(sales),0) AS repeat_sales_share_pct
                FROM month_buyer
                WHERE month >= '2024-01'
                GROUP BY month
                ORDER BY month
                """,
                (COUNTRY, *line_args, MONTH_END),
            )

            retention_activity = fetch_all(
                cur,
                f"""
                WITH valid_paid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        DATE_FORMAT(purchaseDateLocal, '%%Y-%%m') AS pay_month,
                        orderId
                    FROM {TABLE}
                    WHERE country_code=%s {line_clause}
                      AND purchaseDateLocal < %s
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                      AND COALESCE(itemPriceAmount_usd,0) > 0
                    GROUP BY LOWER(TRIM(buyer_Email)), DATE_FORMAT(purchaseDateLocal, '%%Y-%%m'), orderId
                ),
                paid_months AS (
                    SELECT buyer_key, pay_month
                    FROM valid_paid_orders
                    GROUP BY buyer_key, pay_month
                ),
                first_paid AS (
                    SELECT buyer_key, MIN(pay_month) AS cohort_month
                    FROM paid_months
                    GROUP BY buyer_key
                ),
                activity AS (
                    SELECT
                        fp.cohort_month,
                        pm.pay_month,
                        pm.buyer_key
                    FROM first_paid fp
                    JOIN paid_months pm ON fp.buyer_key = pm.buyer_key
                    WHERE fp.cohort_month >= '2024-01'
                      AND fp.cohort_month <= %s
                )
                SELECT
                    cohort_month,
                    pay_month,
                    COUNT(DISTINCT buyer_key) AS paid_buyers
                FROM activity
                GROUP BY cohort_month, pay_month
                ORDER BY cohort_month, pay_month
                """,
                (COUNTRY, *line_args, MONTH_END, REPORT_MONTH),
            )
            retention_cohort = build_retention_cohort(retention_activity, REPORT_MONTH, max_offset=24)

            status_distribution = fetch_all(
                cur,
                f"""
                SELECT
                    orderStatus,
                    origin_orderStatus,
                    isReturnOrder,
                    isReplacementOrder,
                    isReplacedOrder,
                    COUNT(*) AS row_count,
                    COUNT(DISTINCT orderId) AS order_count,
                    SUM(quantityOrdered) AS units,
                    SUM(itemPriceAmount_usd) AS sales
                FROM {TABLE}
                WHERE country_code=%s {line_clause}
                  AND purchaseDateLocal >= %s AND purchaseDateLocal < %s
                  AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                GROUP BY orderStatus, origin_orderStatus, isReturnOrder, isReplacementOrder, isReplacedOrder
                ORDER BY row_count DESC
                LIMIT 50
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_END),
            )

            top_repeat_products = fetch_all(
                cur,
                f"""
                WITH valid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        asin,
                        msku,
                        productName,
                        purchaseDateLocal,
                        quantityOrdered,
                        itemPriceAmount_usd
                    FROM {TABLE}
                    WHERE country_code=%s {line_clause}
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                ),
                first_purchase AS (
                    SELECT buyer_key, MIN(purchaseDateLocal) AS first_purchase_time
                    FROM valid_orders
                    GROUP BY buyer_key
                ),
                month_orders AS (
                    SELECT vo.*
                    FROM valid_orders vo
                    JOIN first_purchase fp ON vo.buyer_key = fp.buyer_key
                    WHERE vo.purchaseDateLocal >= %s AND vo.purchaseDateLocal < %s
                      AND fp.first_purchase_time < %s
                ),
                total AS (
                    SELECT SUM(itemPriceAmount_usd) AS repeat_total_sales FROM month_orders
                )
                SELECT
                    mo.asin,
                    MAX(mo.msku) AS msku,
                    MAX(mo.productName) AS product_name,
                    COUNT(DISTINCT mo.buyer_key) AS repeat_buyers,
                    COUNT(DISTINCT mo.orderId) AS repeat_orders,
                    SUM(mo.quantityOrdered) AS repeat_units,
                    SUM(mo.itemPriceAmount_usd) AS repeat_sales,
                    SUM(mo.itemPriceAmount_usd) * 100.0 / NULLIF(MAX(total.repeat_total_sales),0) AS repeat_sales_share_pct
                FROM month_orders mo
                CROSS JOIN total
                GROUP BY mo.asin
                ORDER BY repeat_sales DESC
                LIMIT 20
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_END, MONTH_START),
            )

            interval_rows = fetch_all(
                cur,
                f"""
                WITH valid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        MIN(purchaseDateLocal) AS order_time
                    FROM {TABLE}
                    WHERE country_code=%s {line_clause}
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                    GROUP BY LOWER(TRIM(buyer_Email)), orderId
                ),
                ordered AS (
                    SELECT
                        buyer_key,
                        orderId,
                        order_time,
                        LAG(order_time, 1, NULL) OVER (PARTITION BY buyer_key ORDER BY order_time, orderId) AS prev_order_time
                    FROM valid_orders
                ),
                gaps AS (
                    SELECT
                        CASE
                            WHEN DATEDIFF(order_time, prev_order_time) <= 30 THEN 'b1_0_30'
                            WHEN DATEDIFF(order_time, prev_order_time) <= 60 THEN 'b2_31_60'
                            WHEN DATEDIFF(order_time, prev_order_time) <= 90 THEN 'b3_61_90'
                            WHEN DATEDIFF(order_time, prev_order_time) <= 180 THEN 'b4_91_180'
                            WHEN DATEDIFF(order_time, prev_order_time) <= 365 THEN 'b5_181_365'
                            ELSE 'b6_365_plus'
                        END AS bucket
                    FROM ordered
                    WHERE order_time >= %s AND order_time < %s
                      AND prev_order_time IS NOT NULL
                ),
                total AS (SELECT COUNT(*) AS total_pairs FROM gaps)
                SELECT
                    bucket,
                    COUNT(*) AS buyer_pairs,
                    COUNT(*) * 100.0 / NULLIF(MAX(total.total_pairs),0) AS share_pct
                FROM gaps
                CROSS JOIN total
                GROUP BY bucket
                ORDER BY
                    CASE bucket
                        WHEN 'b1_0_30' THEN 1
                        WHEN 'b2_31_60' THEN 2
                        WHEN 'b3_61_90' THEN 3
                        WHEN 'b4_91_180' THEN 4
                        WHEN 'b5_181_365' THEN 5
                        ELSE 6
                    END
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_END),
            )
            for row in interval_rows:
                row["bucket"] = normalize_interval_bucket(str(row.get("bucket") or ""))

            repeat_buyer_samples = fetch_all(
                cur,
                f"""
                WITH valid_orders AS (
                    SELECT
                        LOWER(TRIM(buyer_Email)) AS buyer_key,
                        orderId,
                        purchaseDateLocal,
                        itemPriceAmount_usd
                    FROM {TABLE}
                    WHERE country_code=%s {line_clause}
                      AND orderStatus IN {VALID_ORDER_STATUS_SQL}
                      AND buyer_Email IS NOT NULL AND buyer_Email != ''
                      AND COALESCE(origin_orderStatus,'') NOT IN ('Canceled','Cancelled')
                      AND COALESCE(isReturnOrder,0) = 0
                      AND COALESCE(isReplacementOrder,0) = 0
                ),
                first_purchase AS (
                    SELECT buyer_key, MIN(purchaseDateLocal) AS first_purchase_time
                    FROM valid_orders
                    GROUP BY buyer_key
                ),
                month_buyer AS (
                    SELECT
                        vo.buyer_key,
                        COUNT(DISTINCT vo.orderId) AS orders,
                        SUM(vo.itemPriceAmount_usd) AS sales,
                        MIN(fp.first_purchase_time) AS first_purchase_time,
                        MIN(vo.purchaseDateLocal) AS month_first_order_time
                    FROM valid_orders vo
                    JOIN first_purchase fp ON vo.buyer_key = fp.buyer_key
                    WHERE vo.purchaseDateLocal >= %s AND vo.purchaseDateLocal < %s
                      AND fp.first_purchase_time < %s
                    GROUP BY vo.buyer_key
                    ORDER BY sales DESC
                    LIMIT 200
                )
                SELECT buyer_key, orders, sales, first_purchase_time, month_first_order_time
                FROM month_buyer
                """,
                (COUNTRY, *line_args, MONTH_START, MONTH_END, MONTH_START),
            )
            for row in repeat_buyer_samples:
                row["buyer_hash"] = hash_email(row.pop("buyer_key", ""))

            result = {
                "source_table": TABLE,
                "report_month": REPORT_MONTH,
                "filters": {
                    "country_code": COUNTRY,
                    "firstType": PRODUCT_LINE,
                    "product_line_text": PRODUCT_LINE_TEXT,
                    "product_line_scope": "all_firstType" if ALL_PRODUCT_LINES else "single_firstType",
                    "month_start": MONTH_START,
                    "month_end_exclusive": MONTH_END,
                    "valid_order_filter": f"buyer_Email not null; orderStatus in {VALID_ORDER_STATUS_SQL}; origin_orderStatus not Canceled/Cancelled; isReturnOrder=0; isReplacementOrder=0",
                },
                "overview": overview,
                "month_cohort": month_cohort,
                "monthly_trend": monthly_trend,
                "retention_cohort": retention_cohort,
                "repurchase_interval_buckets": interval_rows,
                "top_repeat_products": top_repeat_products,
                "status_distribution": status_distribution,
                "repeat_buyer_samples_hashed": repeat_buyer_samples,
            }

            suffix = safe_filename(PRODUCT_LINE)
            result_json = json.dumps(result, ensure_ascii=False, indent=2, default=str)
            html = build_html(result)
            json_path = OUT_DIR / f"order_repurchase_analysis_{REPORT_MONTH}_{suffix}.json"
            html_path = OUT_DIR / f"order_repurchase_analysis_{REPORT_MONTH}_{suffix}.html"
            trend_path = OUT_DIR / f"order_repurchase_monthly_trend_{suffix}.csv"
            retention_path = OUT_DIR / f"order_repurchase_retention_cohort_{REPORT_MONTH}_{suffix}.csv"
            top_path = OUT_DIR / f"order_repurchase_top_repeat_products_{suffix}.csv"
            sample_path = OUT_DIR / f"order_repurchase_repeat_buyer_samples_hashed_{suffix}.csv"

            json_path.write_text(result_json, encoding="utf-8")
            html_path.write_text(html, encoding="utf-8")
            write_csv(trend_path, monthly_trend)
            write_csv(retention_path, retention_cohort)
            write_csv(top_path, top_repeat_products)
            write_csv(sample_path, repeat_buyer_samples)

            if PRODUCT_LINE == "彩胶":
                for legacy_month in sorted({REPORT_MONTH, REPORT_MONTH.replace("-", "_")}):
                    (OUT_DIR / f"order_repurchase_analysis_{legacy_month}.json").write_text(result_json, encoding="utf-8")
                    (OUT_DIR / f"order_repurchase_analysis_{legacy_month}.html").write_text(html, encoding="utf-8")
                write_csv(OUT_DIR / "order_repurchase_monthly_trend.csv", monthly_trend)
                write_csv(OUT_DIR / f"order_repurchase_retention_cohort_{REPORT_MONTH}.csv", retention_cohort)
                write_csv(OUT_DIR / "order_repurchase_top_repeat_products.csv", top_repeat_products)
                write_csv(OUT_DIR / "order_repurchase_repeat_buyer_samples_hashed.csv", repeat_buyer_samples)

            print(json.dumps({
                "output_dir": str(OUT_DIR),
                "product_line": PRODUCT_LINE,
                "html": str(html_path),
                "json": str(json_path),
                "buyers": month_cohort.get("buyers"),
                "historical_repeat_buyer_rate_pct": month_cohort.get("historical_repeat_buyer_rate_pct"),
                "same_month_multi_order_buyer_rate_pct": month_cohort.get("same_month_multi_order_buyer_rate_pct"),
                "repeat_sales_share_pct": month_cohort.get("repeat_sales_share_pct"),
                "email_coverage_pct": overview.get("email_coverage_pct"),
            }, ensure_ascii=False, indent=2, default=str))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
