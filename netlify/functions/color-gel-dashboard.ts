import type { Config } from "@netlify/functions";
import type { Connection } from "mysql2/promise";
import { query, quoteIdent, withDoris } from "./_shared/doris";
import { json } from "./_shared/requirements";

type SourceConfig = {
  id: string;
  purpose: string;
  schema: string;
  table: string;
};

const SOURCES: SourceConfig[] = [
  { id: "C1", purpose: "竞品销售信息优先起点", schema: "dws", table: "dws_pro_competition_product_sales_info_basic_df" },
  { id: "C2", purpose: "竞品产品属性优先起点", schema: "dws", table: "dws_pro_competition_product_info_basic_df" },
  { id: "T1", purpose: "SKU/ASIN 主数据", schema: "dim", table: "dim_sku_product_df" },
  { id: "T3", purpose: "月度销售/利润", schema: "dws", table: "dws_profit_month_realtime_report_di" },
  { id: "T4", purpose: "市场/竞品月度指标", schema: "ads", table: "ads_mkt_month_sid_asin_metrics_summary" },
  { id: "T5", purpose: "搜索词日度汇总", schema: "ads", table: "ads_mkt_day_search_term_sales_amount_cmp_agg" },
  { id: "T6", purpose: "SOV（搜索份额）", schema: "ods", table: "ods_pacvue_month_keyword_sov_di" },
  { id: "T7", purpose: "成本/毛利", schema: "ods", table: "ods_sqt_bi_bi_gross_margin_month_df" },
  { id: "T8", purpose: "评论/VOC", schema: "ods", table: "ods_sqt_bi_review_df" }
];

const COVERAGE_SUMMARY = {
  totalFields: 74,
  direct: 33,
  process: 29,
  missing: 12,
  coverageRate: 0.838
};

function tableName(source: SourceConfig): string {
  return `${quoteIdent(source.schema)}.${quoteIdent(source.table)}`;
}

async function inspectSource(conn: Connection, source: SourceConfig) {
  const table = tableName(source);
  const columns = await query(conn, `DESCRIBE ${table}`);
  const samples = await query(conn, `SELECT * FROM ${table} LIMIT 5`);
  return {
    id: source.id,
    purpose: source.purpose,
    table: `${source.schema}.${source.table}`,
    status: "可访问",
    fieldCount: columns.length,
    sampleRows: samples.length,
    sampleStatus: samples.length ? "已抽样" : "无样例",
    notes: "实时只读查询通过：DESCRIBE + SELECT LIMIT 5"
  };
}

export default async (req: Request) => {
  if (req.method !== "GET") {
    return json({ error: "Method not allowed" }, { status: 405 });
  }

  try {
    const sources = await withDoris(async (conn) => {
      const rows = [];
      for (const source of SOURCES) {
        try {
          rows.push(await inspectSource(conn, source));
        } catch (error) {
          rows.push({
            id: source.id,
            purpose: source.purpose,
            table: `${source.schema}.${source.table}`,
            status: "不可访问",
            fieldCount: 0,
            sampleRows: 0,
            sampleStatus: "抽样失败",
            notes: error instanceof Error ? error.message : String(error)
          });
        }
      }
      return rows;
    });

    return json({
      generatedAt: new Date().toISOString(),
      sourceMode: "live",
      sourceLabel: "实时只读 · 竞品双表优先",
      coverageSummary: COVERAGE_SUMMARY,
      modules: [],
      anomalies: [],
      sources,
      prioritySources: [
        {
          id: "C1",
          table: "dws.dws_pro_competition_product_sales_info_basic_df",
          purpose: "竞品销售信息优先起点",
          priority: "P0",
          notes: "优先作为竞品销售、价格、ASP、季节和上架天数等市场信息起点。"
        },
        {
          id: "C2",
          table: "dws.dws_pro_competition_product_info_basic_df",
          purpose: "竞品产品属性优先起点",
          priority: "P0",
          notes: "优先作为竞品 ASIN、品牌、标题、图片、胶体属性、颜色、容量、HEMA 和工艺属性起点。"
        }
      ],
      notes: [
        "信息起点优先使用 dws.dws_pro_competition_product_sales_info_basic_df 与 dws.dws_pro_competition_product_info_basic_df。",
        "实时接口只刷新源表访问、字段数和 LIMIT 5 抽样状态。",
        "字段覆盖明细以本地盘点种子为准，避免在页面侧隐藏缺失与口径异常。"
      ]
    });
  } catch (error) {
    return json(
      {
        error: error instanceof Error ? error.message : String(error),
        sourceMode: "unavailable",
        sourceLabel: "实时只读不可用"
      },
      { status: 503 }
    );
  }
};

export const config: Config = {
  path: "/api/color-gel-dashboard",
  method: ["GET"]
};
