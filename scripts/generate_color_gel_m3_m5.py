from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from build_bt_analysis_v1_config_driven import load_config


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bt_analysis_v1.db"
JSON_PATH = ROOT / "color_gel_m3_m5_asof_2026_04.json"
MD_PATH = ROOT / "color_gel_m3_m5_report.md"
AS_OF_MONTH = "2026-04"
PRODUCT_LINE = "color_gel"


def rows(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    out = []
    for row in conn.execute(sql, args).fetchall():
        item = {}
        for key in row.keys():
            value = row[key]
            if isinstance(value, float):
                value = round(value, 2)
            item[key] = value
        out.append(item)
    return out


def one(conn: sqlite3.Connection, sql: str, args: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    result = rows(conn, sql, args)
    return result[0] if result else None


def pct(part: float | int | None, total: float | int | None) -> float | None:
    if total in (None, 0) or part is None:
        return None
    return round(float(part) * 100.0 / float(total), 2)


def delta_pct(current: float | int | None, base: float | int | None) -> float | None:
    if base in (None, 0) or current is None:
        return None
    return round((float(current) - float(base)) * 100.0 / float(base), 2)


def money(value: Any) -> str:
    return f"{float(value or 0):,.0f}"


def pct_text(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value):.2f}%"


def parse_color_count(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"\d+", str(value))
    return int(match.group()) if match else None


def color_count_band(value: str | None) -> str:
    n = parse_color_count(value)
    if n is None:
        return "未知"
    if n == 1:
        return "1色"
    if 2 <= n <= 5:
        return "2-5色"
    if n == 6:
        return "6色"
    if 7 <= n <= 12:
        return "7-12色"
    if 13 <= n <= 24:
        return "13-24色"
    if 25 <= n <= 36:
        return "25-36色"
    if 37 <= n <= 60:
        return "37-60色"
    return "61色以上"


def get_months(conn: sqlite3.Connection, latest_month: str, count: int = 13) -> list[str]:
    data = rows(
        conn,
        """
        SELECT s_date
        FROM mid_monthly_summary
        WHERE product_line_name = ? AND dimension_name = '_total' AND dimension_value = '_all' AND s_date <= ?
        ORDER BY s_date DESC
        LIMIT ?
        """,
        (PRODUCT_LINE, latest_month, count),
    )
    return [row["s_date"] for row in reversed(data)]


def enrich_segment(row: dict[str, Any], total_sales: float, total_bt_share: float, previous: dict[str, Any] | None, yoy: dict[str, Any] | None) -> dict[str, Any]:
    total = float(row.get("total_sales") or 0)
    bt_sales = float(row.get("bt_sales") or 0)
    enriched = dict(row)
    enriched["market_share_pct"] = pct(total, total_sales)
    enriched["bt_share_pct"] = pct(bt_sales, total)
    enriched["bt_gap_pp"] = round(total_bt_share - (enriched["bt_share_pct"] or 0), 2)
    enriched["mom_sales_pct"] = delta_pct(total, previous.get("total_sales") if previous else None)
    enriched["yoy_sales_pct"] = delta_pct(total, yoy.get("total_sales") if yoy else None)
    return enriched


def dimension_latest(conn: sqlite3.Connection, dimension: str, latest_month: str, previous_month: str | None, yoy_month: str | None, total_sales: float, total_bt_share: float, limit: int = 12) -> list[dict[str, Any]]:
    current_rows = rows(
        conn,
        """
        SELECT dimension_value, total_sales, bt_sales, total_amount, bt_amount, asin_count, bt_asin_count, avg_asp, bt_avg_asp
        FROM mid_monthly_summary
        WHERE product_line_name = ? AND dimension_name = ? AND s_date = ?
          AND dimension_value IS NOT NULL AND dimension_value != ''
        ORDER BY total_sales DESC
        LIMIT ?
        """,
        (PRODUCT_LINE, dimension, latest_month, limit),
    )
    previous_map = {}
    yoy_map = {}
    if previous_month:
        previous_map = {
            row["dimension_value"]: row
            for row in rows(
                conn,
                """
                SELECT dimension_value, total_sales, bt_sales
                FROM mid_monthly_summary
                WHERE product_line_name = ? AND dimension_name = ? AND s_date = ?
                """,
                (PRODUCT_LINE, dimension, previous_month),
            )
        }
    if yoy_month:
        yoy_map = {
            row["dimension_value"]: row
            for row in rows(
                conn,
                """
                SELECT dimension_value, total_sales, bt_sales
                FROM mid_monthly_summary
                WHERE product_line_name = ? AND dimension_name = ? AND s_date = ?
                """,
                (PRODUCT_LINE, dimension, yoy_month),
            )
        }
    return [
        enrich_segment(row, total_sales, total_bt_share, previous_map.get(row["dimension_value"]), yoy_map.get(row["dimension_value"]))
        for row in current_rows
    ]


def dimension_coverage(conn: sqlite3.Connection, dimensions: list[str], latest_month: str, total_sales: float) -> list[dict[str, Any]]:
    out = []
    for dimension in dimensions:
        row = one(
            conn,
            """
            SELECT SUM(total_sales) AS mapped_sales, COUNT(DISTINCT dimension_value) AS value_count
            FROM mid_monthly_summary
            WHERE product_line_name = ? AND dimension_name = ? AND s_date = ?
              AND dimension_value IS NOT NULL AND dimension_value != ''
            """,
            (PRODUCT_LINE, dimension, latest_month),
        ) or {}
        mapped = float(row.get("mapped_sales") or 0)
        out.append(
            {
                "dimension_name": dimension,
                "mapped_sales": round(mapped, 2),
                "coverage_pct": pct(mapped, total_sales),
                "unmapped_sales": round(total_sales - mapped, 2),
                "value_count": row.get("value_count") or 0,
            }
        )
    return out


def color_count_bands(conn: sqlite3.Connection, months: list[str], latest_month: str, previous_month: str | None, yoy_month: str | None, total_sales: float, total_bt_share: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw = rows(
        conn,
        """
        SELECT s_date, dimension_value, total_sales, bt_sales, total_amount, bt_amount, asin_count
        FROM mid_monthly_summary
        WHERE product_line_name = ? AND dimension_name = 'color_count' AND s_date IN (%s)
          AND dimension_value IS NOT NULL AND dimension_value != ''
        """ % ",".join("?" for _ in months),
        (PRODUCT_LINE, *months),
    )
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for row in raw:
        key = (row["s_date"], color_count_band(row["dimension_value"]))
        item = grouped.setdefault(
            key,
            {
                "s_date": row["s_date"],
                "band": key[1],
                "total_sales": 0.0,
                "bt_sales": 0.0,
                "total_amount": 0.0,
                "bt_amount": 0.0,
                "asin_count": 0,
            },
        )
        item["total_sales"] += float(row["total_sales"] or 0)
        item["bt_sales"] += float(row["bt_sales"] or 0)
        item["total_amount"] += float(row["total_amount"] or 0)
        item["bt_amount"] += float(row["bt_amount"] or 0)
        item["asin_count"] += int(row["asin_count"] or 0)

    latest_items = [dict(item) for key, item in grouped.items() if key[0] == latest_month]
    previous_map = {key[1]: item for key, item in grouped.items() if previous_month and key[0] == previous_month}
    yoy_map = {key[1]: item for key, item in grouped.items() if yoy_month and key[0] == yoy_month}
    latest = [
        enrich_segment(item, total_sales, total_bt_share, previous_map.get(item["band"]), yoy_map.get(item["band"]))
        for item in latest_items
    ]
    latest.sort(key=lambda row: row["total_sales"], reverse=True)

    trend = []
    for item in grouped.values():
        total = float(item["total_sales"] or 0)
        trend.append(
            {
                "s_date": item["s_date"],
                "band": item["band"],
                "total_sales": round(total, 2),
                "bt_sales": round(float(item["bt_sales"] or 0), 2),
                "bt_share_pct": pct(item["bt_sales"], total),
                "asin_count": item["asin_count"],
            }
        )
    trend.sort(key=lambda row: (row["band"], row["s_date"]))
    return latest, trend


def top_asins_for_segments(conn: sqlite3.Connection, latest_month: str, dimension: str, values: list[str], limit_each: int = 5) -> dict[str, list[dict[str, Any]]]:
    field_map = {
        "gel_type": "pm.color_gel_category_old",
        "gel_subtype": "pm.color_gel_category_class",
        "color_family": "pm.color_gel_color",
        "color_count": "pm.color_gel_quantity",
        "price_range": "ms.price_range_clean",
    }
    field_expr = field_map.get(dimension)
    if not field_expr:
        return {}
    out = {}
    for value in values:
        out[value] = rows(
            conn,
            f"""
            SELECT ms.asin, ms.brand_raw, ms.brand, ms.title, ms.sales, ms.amount, ms.asp, ms.is_bt,
                   COALESCE(pm.image_url, ms.image_url) AS image_url,
                   COALESCE(pm.product_url, 'https://www.amazon.com/dp/' || ms.asin) AS product_url
            FROM mid_monthly_sales ms
            LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
            WHERE ms.source_date = '彩胶'
              AND ms.s_date = ?
              AND {field_expr} = ?
            ORDER BY ms.sales DESC
            LIMIT ?
            """,
            (latest_month, value, limit_each),
        )
    return out


def price_decomposition(latest: list[dict[str, Any]], base: dict[str, dict[str, Any]], total_delta: float) -> list[dict[str, Any]]:
    out = []
    for row in latest:
        value = row["dimension_value"]
        base_sales = float((base.get(value) or {}).get("total_sales") or 0)
        current_sales = float(row.get("total_sales") or 0)
        delta = current_sales - base_sales
        out.append(
            {
                "price_range": value,
                "current_sales": round(current_sales, 2),
                "base_sales": round(base_sales, 2),
                "sales_delta": round(delta, 2),
                "delta_contribution_pct": pct(delta, total_delta) if total_delta else None,
                "bt_sales_delta": round(float(row.get("bt_sales") or 0) - float((base.get(value) or {}).get("bt_sales") or 0), 2),
            }
        )
    out.sort(key=lambda row: abs(row["sales_delta"]), reverse=True)
    return out


def markdown_table(headers: list[str], data: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines.extend("| " + " | ".join(str(item) for item in row) + " |" for row in data)
    return "\n".join(lines)


def write_report(result: dict[str, Any]) -> None:
    context = result["context"]
    lines = [
        "# 彩胶 M3-M5 维度分析报告",
        "",
        f"- 最新完整月：{context['latest_month']}",
        f"- 环比月：{context['previous_month']}",
        f"- 同比月：{context['yoy_month']}",
        f"- 最新月彩胶销售额：{money(context['total_latest']['total_sales'])}",
        f"- BT 销额市占：{pct_text(context['total_latest']['bt_sales_share_pct'])}",
        "",
        "## M3 维度细分",
        "",
        "### 维度覆盖率",
        markdown_table(
            ["维度", "已映射销售额", "覆盖率", "未映射销售额", "值数"],
            [
                [row["dimension_name"], money(row["mapped_sales"]), pct_text(row["coverage_pct"]), money(row["unmapped_sales"]), row["value_count"]]
                for row in result["M3"]["dimension_coverage"]
            ],
        ),
        "",
    ]
    for dimension in ["gel_type", "color_family", "color_count", "price_range", "hema_free", "one_color_print"]:
        lines.extend(
            [
                f"### {dimension}",
                markdown_table(
                    ["维度值", "销售额", "市场占比", "BT占比", "同比", "环比", "ASIN数"],
                    [
                        [
                            row["dimension_value"],
                            money(row["total_sales"]),
                            pct_text(row["market_share_pct"]),
                            pct_text(row["bt_share_pct"]),
                            pct_text(row["yoy_sales_pct"]),
                            pct_text(row["mom_sales_pct"]),
                            row["asin_count"],
                        ]
                        for row in result["M3"]["latest_by_dimension"][dimension][:10]
                    ],
                ),
                "",
            ]
        )
    lines.extend(
        [
            "## M4 颜色支数专项",
            "",
            markdown_table(
                ["支数带", "销售额", "市场占比", "BT占比", "同比", "环比"],
                [
                    [
                        row["band"],
                        money(row["total_sales"]),
                        pct_text(row["market_share_pct"]),
                        pct_text(row["bt_share_pct"]),
                        pct_text(row["yoy_sales_pct"]),
                        pct_text(row["mom_sales_pct"]),
                    ]
                    for row in result["M4"]["color_count_band_latest"]
                ],
            ),
            "",
            "## M5 价格段分析",
            "",
            markdown_table(
                ["价格段", "销售额", "市场占比", "BT占比", "同比", "环比"],
                [
                    [
                        row["dimension_value"],
                        money(row["total_sales"]),
                        pct_text(row["market_share_pct"]),
                        pct_text(row["bt_share_pct"]),
                        pct_text(row["yoy_sales_pct"]),
                        pct_text(row["mom_sales_pct"]),
                    ]
                    for row in result["M5"]["price_range_latest"]
                ],
            ),
            "",
            "### BT 缺口段",
            markdown_table(
                ["维度", "维度值", "销售额", "市场占比", "BT占比", "BT差距pp", "差距销售额"],
                [
                    [
                        row["dimension_name"],
                        row["dimension_value"],
                        money(row["total_sales"]),
                        pct_text(row["market_share_pct"]),
                        pct_text(row["bt_share_pct"]),
                        pct_text(row["bt_gap_pp"]),
                        money(row["gap_sales"]),
                    ]
                    for row in result["M3"]["bt_gap_segments"][:15]
                ],
            ),
        ]
    )
    MD_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    config = load_config()
    product_line = next(row for row in config["product_lines"] if row["name"] == PRODUCT_LINE)
    dimensions = [row["name"] for row in product_line["dimensions"]]
    conn = sqlite3.connect(DB_PATH)

    latest_month = one(
        conn,
        """
        SELECT MAX(s_date) AS latest_month
        FROM mid_monthly_summary
        WHERE product_line_name = ? AND dimension_name = '_total' AND dimension_value = '_all' AND s_date <= ?
        """,
        (PRODUCT_LINE, AS_OF_MONTH),
    )["latest_month"]
    months = get_months(conn, latest_month, 13)
    previous_month = months[-2] if len(months) >= 2 else None
    yoy_month = f"{int(latest_month[:4]) - 1}{latest_month[4:]}"
    if yoy_month not in months:
        yoy_exists = one(
            conn,
            """
            SELECT s_date
            FROM mid_monthly_summary
            WHERE product_line_name = ? AND dimension_name = '_total' AND dimension_value = '_all' AND s_date = ?
            """,
            (PRODUCT_LINE, yoy_month),
        )
        if not yoy_exists:
            yoy_month = None

    total_latest = one(
        conn,
        """
        SELECT total_sales, bt_sales, total_amount, bt_amount, asin_count, bt_asin_count, avg_asp, bt_avg_asp
        FROM mid_monthly_summary
        WHERE product_line_name = ? AND dimension_name = '_total' AND dimension_value = '_all' AND s_date = ?
        """,
        (PRODUCT_LINE, latest_month),
    )
    total_sales = float(total_latest["total_sales"] or 0)
    total_bt_share = pct(total_latest["bt_sales"], total_sales) or 0
    total_latest["bt_sales_share_pct"] = total_bt_share
    total_latest["bt_amount_share_pct"] = pct(total_latest["bt_amount"], total_latest["total_amount"])

    coverage = dimension_coverage(conn, dimensions, latest_month, total_sales)
    latest_by_dimension = {
        dimension: dimension_latest(conn, dimension, latest_month, previous_month, yoy_month, total_sales, total_bt_share)
        for dimension in dimensions
    }

    trends = {}
    for dimension in dimensions:
        trends[dimension] = rows(
            conn,
            """
            SELECT s_date, dimension_value, total_sales, bt_sales,
                   ROUND(bt_sales * 100.0 / NULLIF(total_sales, 0), 2) AS bt_share_pct,
                   asin_count
            FROM mid_monthly_summary
            WHERE product_line_name = ? AND dimension_name = ? AND s_date IN (%s)
              AND dimension_value IS NOT NULL AND dimension_value != ''
            ORDER BY dimension_value, s_date
            """ % ",".join("?" for _ in months),
            (PRODUCT_LINE, dimension, *months),
        )

    color_band_latest, color_band_trend = color_count_bands(conn, months, latest_month, previous_month, yoy_month, total_sales, total_bt_share)
    price_latest = latest_by_dimension["price_range"]
    previous_price = {
        row["dimension_value"]: row
        for row in rows(
            conn,
            "SELECT dimension_value, total_sales, bt_sales FROM mid_monthly_summary WHERE product_line_name=? AND dimension_name='price_range' AND s_date=?",
            (PRODUCT_LINE, previous_month),
        )
    } if previous_month else {}
    yoy_price = {
        row["dimension_value"]: row
        for row in rows(
            conn,
            "SELECT dimension_value, total_sales, bt_sales FROM mid_monthly_summary WHERE product_line_name=? AND dimension_name='price_range' AND s_date=?",
            (PRODUCT_LINE, yoy_month),
        )
    } if yoy_month else {}

    total_previous = one(conn, "SELECT total_sales FROM mid_monthly_summary WHERE product_line_name=? AND dimension_name='_total' AND dimension_value='_all' AND s_date=?", (PRODUCT_LINE, previous_month)) if previous_month else None
    total_yoy = one(conn, "SELECT total_sales FROM mid_monthly_summary WHERE product_line_name=? AND dimension_name='_total' AND dimension_value='_all' AND s_date=?", (PRODUCT_LINE, yoy_month)) if yoy_month else None
    mom_total_delta = total_sales - float((total_previous or {}).get("total_sales") or 0)
    yoy_total_delta = total_sales - float((total_yoy or {}).get("total_sales") or 0)

    gap_segments = []
    for dimension, data in latest_by_dimension.items():
        for row in data:
            bt_share = row["bt_share_pct"] or 0
            gap_pp = round(total_bt_share - bt_share, 2)
            if gap_pp <= 0:
                continue
            gap_segments.append(
                {
                    "dimension_name": dimension,
                    "dimension_value": row["dimension_value"],
                    "total_sales": row["total_sales"],
                    "market_share_pct": row["market_share_pct"],
                    "bt_share_pct": bt_share,
                    "bt_gap_pp": gap_pp,
                    "gap_sales": round(float(row["total_sales"] or 0) * gap_pp / 100.0, 2),
                    "asin_count": row["asin_count"],
                }
            )
    gap_segments.sort(key=lambda row: row["gap_sales"], reverse=True)

    top_asins = {
        "price_range": top_asins_for_segments(conn, latest_month, "price_range", [row["dimension_value"] for row in price_latest[:5]]),
        "color_count": top_asins_for_segments(conn, latest_month, "color_count", [row["dimension_value"] for row in latest_by_dimension["color_count"][:5]]),
        "gel_type": top_asins_for_segments(conn, latest_month, "gel_type", [row["dimension_value"] for row in latest_by_dimension["gel_type"][:4]]),
    }

    result = {
        "context": {
            "product_line_name": PRODUCT_LINE,
            "product_line_display": product_line["display_name"],
            "source_filter": product_line["source_date_filter"],
            "as_of_month": AS_OF_MONTH,
            "latest_month": latest_month,
            "previous_month": previous_month,
            "yoy_month": yoy_month,
            "recent_13_months": months,
            "total_latest": total_latest,
        },
        "M3": {
            "dimension_coverage": coverage,
            "latest_by_dimension": latest_by_dimension,
            "trend_13m_by_dimension": trends,
            "bt_gap_segments": gap_segments,
            "top_asins_by_dimension": top_asins,
        },
        "M4": {
            "color_count_latest": latest_by_dimension["color_count"],
            "color_count_band_latest": color_band_latest,
            "color_count_band_trend_13m": color_band_trend,
        },
        "M5": {
            "price_range_latest": price_latest,
            "price_range_trend_13m": trends["price_range"],
            "price_range_mom_growth_decomposition": price_decomposition(price_latest, previous_price, mom_total_delta),
            "price_range_yoy_growth_decomposition": price_decomposition(price_latest, yoy_price, yoy_total_delta),
            "price_x_gel_type_latest": rows(
                conn,
                """
                SELECT ms.price_range_clean AS price_range, pm.color_gel_category_old AS gel_type,
                       SUM(ms.sales) AS total_sales,
                       SUM(CASE WHEN ms.is_bt=1 THEN ms.sales ELSE 0 END) AS bt_sales,
                       COUNT(DISTINCT ms.asin) AS asin_count
                FROM mid_monthly_sales ms
                LEFT JOIN mid_product_master pm ON ms.asin = pm.asin
                WHERE ms.source_date='彩胶' AND ms.s_date=? AND ms.price_range_clean IS NOT NULL AND pm.color_gel_category_old IS NOT NULL
                GROUP BY ms.price_range_clean, pm.color_gel_category_old
                ORDER BY total_sales DESC
                LIMIT 40
                """,
                (latest_month,),
            ),
        },
    }

    JSON_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(result)
    conn.close()
    print(f"wrote {JSON_PATH}")
    print(f"wrote {MD_PATH}")
    print(json.dumps(result["context"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
