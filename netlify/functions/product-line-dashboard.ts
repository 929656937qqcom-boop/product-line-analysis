import type { Config } from "@netlify/functions";
import type { Connection } from "mysql2/promise";
import { query, quoteIdent, withDoris, type Row } from "./_shared/doris";
import { json } from "./_shared/requirements";

type SourceConfig = {
  id: string;
  purpose: string;
  schema: string;
  table: string;
};

type ProductLine = {
  name: string;
  salesRows: number;
  salesAsin: number;
  salesBrand: number;
  infoRows: number;
  infoAsin: number;
  minMonth: string;
  maxMonth: string;
  infoMinMonth: string;
  infoMaxMonth: string;
  status: string;
  note: string;
  recentMonths: Array<{ month: string; salesRows: number; infoRows: number }>;
};

const SALES: SourceConfig = {
  id: "C1",
  purpose: "竞品月度销售/价格事实",
  schema: "dws",
  table: "dws_pro_competition_product_sales_info_basic_df"
};

const INFO: SourceConfig = {
  id: "C2",
  purpose: "竞品产品属性宽表",
  schema: "dws",
  table: "dws_pro_competition_product_info_basic_df"
};

const COMMON_SALES_COLUMNS = [
  "s_date",
  "asin",
  "source_date",
  "country_code",
  "first_type",
  "second_type",
  "detail_type",
  "image_url",
  "title",
  "brand",
  "amount_from_by",
  "sales_from_by",
  "price_from_by_m",
  "price_from_by_range",
  "asp_from_by",
  "sales_season",
  "days_listed"
];

const COMMON_INFO_COLUMNS = [
  "s_date",
  "asin",
  "source_date",
  "country_code",
  "first_type",
  "second_type",
  "detail_type",
  "image_url",
  "title",
  "brand",
  "first_category",
  "second_category",
  "third_category"
];

const ATTRIBUTE_GROUPS = [
  { id: "nail_lamp", name: "美甲灯属性", prefix: "nail_lamp_" },
  { id: "starter_lamp", name: "套装/灯具组合属性", prefix: "st_" },
  { id: "color_gel", name: "彩胶属性", prefix: "color_gel_" },
  { id: "nail_brush", name: "美甲笔属性", prefix: "nail_brush_" },
  { id: "builder_gel", name: "构建胶属性", prefix: "builder_gel_" },
  { id: "false_nail", name: "假指甲属性", prefix: "false_nail_" },
  { id: "utility_gel", name: "功能胶属性", prefix: "utility_" },
  { id: "nail_polish", name: "指甲油属性", prefix: "nail_polish_" },
  { id: "press_on_nails", name: "穿戴甲属性", prefix: "press_on_nails_" },
  { id: "eyelashes", name: "假睫毛属性", prefix: "eyelashes_" },
  { id: "mirror_powder", name: "魔镜粉属性", prefix: "mirror_powder_" },
  { id: "line_drawing_gel", name: "拉线胶属性", prefix: "line_drawing_gel_" }
];

function tableName(source: SourceConfig): string {
  return `${quoteIdent(source.schema)}.${quoteIdent(source.table)}`;
}

function literal(value: string): string {
  return `'${String(value).replace(/\\/g, "\\\\").replace(/'/g, "''")}'`;
}

function asNumber(value: unknown): number {
  return Number(value ?? 0) || 0;
}

function asText(value: unknown): string {
  return value === null || value === undefined ? "" : String(value);
}

function monthNumber(value: string): number {
  const match = /^(\d{4})-(\d{2})$/.exec(value || "");
  if (!match) return 0;
  return Number(match[1]) * 12 + Number(match[2]);
}

function monthGap(later: string, earlier: string): number {
  const left = monthNumber(later);
  const right = monthNumber(earlier);
  if (!left || !right) return 999;
  return left - right;
}

function statusFromFill(fillRate: number): string {
  if (fillRate >= 0.8) return "直接可用";
  if (fillRate > 0) return "需加工";
  return "缺失";
}

function pickColumns(columns: string[], wanted: string[]): string[] {
  const set = new Set(columns);
  return wanted.filter((column) => set.has(column));
}

function selectList(columns: string[]): string {
  return columns.map((column) => quoteIdent(column)).join(", ");
}

async function describeColumns(conn: Connection, source: SourceConfig): Promise<string[]> {
  const rows = await query(conn, `DESCRIBE ${tableName(source)}`);
  return rows.map((row) => asText(row.Field ?? row.field ?? row.Column)).filter(Boolean);
}

async function inspectSource(conn: Connection, source: SourceConfig) {
  const columns = await describeColumns(conn, source);
  const samples = await query(conn, `SELECT * FROM ${tableName(source)} LIMIT 5`);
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

async function fillRates(conn: Connection, source: SourceConfig, columns: string[], line: string) {
  if (!columns.length) return { rowsTotal: 0, fields: [] };
  const expressions = [
    "COUNT(*) AS rows_total",
    ...columns.map((column) => `SUM(CASE WHEN ${quoteIdent(column)} IS NOT NULL AND TRIM(CAST(${quoteIdent(column)} AS CHAR)) <> '' THEN 1 ELSE 0 END) AS ${quoteIdent(column)}`)
  ];
  const [row = {}] = await query(
    conn,
    `SELECT ${expressions.join(", ")} FROM ${tableName(source)} WHERE source_date = ${literal(line)} LIMIT 1`
  );
  const rowsTotal = asNumber(row.rows_total);
  return {
    rowsTotal,
    fields: columns.map((column) => {
      const filled = asNumber(row[column]);
      const fillRate = rowsTotal ? filled / rowsTotal : 0;
      return {
        field: column,
        label: column,
        filled,
        total: rowsTotal,
        fillRate,
        status: statusFromFill(fillRate)
      };
    })
  };
}

function mergeLines(salesRows: Row[], infoRows: Row[], salesRecentRows: Row[], infoRecentRows: Row[]): ProductLine[] {
  const byLine = new Map<string, ProductLine>();
  const ensure = (name: string): ProductLine => {
    if (!byLine.has(name)) {
      byLine.set(name, {
        name,
        salesRows: 0,
        salesAsin: 0,
        salesBrand: 0,
        infoRows: 0,
        infoAsin: 0,
        minMonth: "",
        maxMonth: "",
        infoMinMonth: "",
        infoMaxMonth: "",
        status: "需加工",
        note: "",
        recentMonths: []
      });
    }
    return byLine.get(name)!;
  };

  for (const row of salesRows) {
    const line = ensure(asText(row.source_date) || "未分类");
    line.salesRows = asNumber(row.rows_total);
    line.salesAsin = asNumber(row.asin_count);
    line.salesBrand = asNumber(row.brand_count);
    line.minMonth = asText(row.min_month);
    line.maxMonth = asText(row.max_month);
  }

  for (const row of infoRows) {
    const line = ensure(asText(row.source_date) || "未分类");
    line.infoRows = asNumber(row.rows_total);
    line.infoAsin = asNumber(row.asin_count);
    line.infoMinMonth = asText(row.min_month);
    line.infoMaxMonth = asText(row.max_month);
  }

  const recent = new Map<string, Map<string, { month: string; salesRows: number; infoRows: number }>>();
  const ensureRecent = (lineName: string, month: string) => {
    if (!recent.has(lineName)) recent.set(lineName, new Map());
    const lineRecent = recent.get(lineName)!;
    if (!lineRecent.has(month)) lineRecent.set(month, { month, salesRows: 0, infoRows: 0 });
    return lineRecent.get(month)!;
  };
  for (const row of salesRecentRows) {
    ensureRecent(asText(row.source_date) || "未分类", asText(row.s_date)).salesRows = asNumber(row.rows_total);
  }
  for (const row of infoRecentRows) {
    ensureRecent(asText(row.source_date) || "未分类", asText(row.s_date)).infoRows = asNumber(row.rows_total);
  }

  for (const line of byLine.values()) {
    const rows = [...(recent.get(line.name)?.values() ?? [])]
      .sort((a, b) => monthNumber(b.month) - monthNumber(a.month))
      .slice(0, 5);
    line.recentMonths = rows;
    const gap = monthGap(line.maxMonth, line.infoMaxMonth);
    if (line.name.includes("待定")) {
      line.status = "异常/待确认";
      line.note = "分类仍为待定，适合作为归类治理队列，不建议直接作为业务品线。";
    } else if (!line.infoRows) {
      line.status = "缺失";
      line.note = "销售表有该品线，但属性表没有对应 source_date。";
    } else if (gap > 1 || line.infoAsin < line.salesAsin * 0.7) {
      line.status = "需加工";
      line.note = "属性覆盖或月份新鲜度弱于销售表，首版不自动跨月回填。";
    } else {
      line.status = "直接可用";
      line.note = "销售事实与属性宽表均有可用覆盖。";
    }
  }

  return [...byLine.values()].sort((a, b) => b.salesRows - a.salesRows || a.name.localeCompare(b.name));
}

function chooseDefaultLine(lines: ProductLine[]): string {
  const latestMonth = lines.reduce((max, line) => (monthNumber(line.maxMonth) > monthNumber(max) ? line.maxMonth : max), "");
  const candidates = lines
    .filter((line) => line.maxMonth === latestMonth && !line.name.includes("待定") && line.infoRows > 0 && monthGap(line.maxMonth, line.infoMaxMonth) <= 1)
    .sort((a, b) => b.salesRows - a.salesRows);
  return candidates[0]?.name || lines.find((line) => !line.name.includes("待定"))?.name || lines[0]?.name || "";
}

function buildSummary(lines: ProductLine[], salesOverall: Row, infoOverall: Row, anomaliesCount: number) {
  const latestMonth = lines.reduce((max, line) => (monthNumber(line.maxMonth) > monthNumber(max) ? line.maxMonth : max), "");
  return {
    productLineCount: lines.length,
    totalSalesRows: asNumber(salesOverall.rows_total),
    totalInfoRows: asNumber(infoOverall.rows_total),
    totalAsin: asNumber(salesOverall.distinct_asin),
    latestMonth,
    anomalyCount: anomaliesCount
  };
}

function buildAttributeGroups(infoColumns: string[], infoRates: ReturnType<typeof fillRates> extends Promise<infer T> ? T : never) {
  const rateByField = new Map(infoRates.fields.map((field) => [field.field, field]));
  return ATTRIBUTE_GROUPS.map((group) => {
    const fields = infoColumns
      .filter((column) => column.startsWith(group.prefix))
      .map((column) => rateByField.get(column) ?? { field: column, label: column, filled: 0, total: infoRates.rowsTotal, fillRate: 0, status: "缺失" });
    return {
      ...group,
      fields,
      filledFields: fields.filter((field) => field.filled > 0).length,
      fieldCount: fields.length
    };
  }).filter((group) => group.fieldCount > 0 && (group.filledFields > 0 || infoRates.rowsTotal === 0));
}

function buildCommonMetrics(salesRates: Awaited<ReturnType<typeof fillRates>>, infoRates: Awaited<ReturnType<typeof fillRates>>) {
  const rates = new Map([...salesRates.fields, ...infoRates.fields].map((field) => [field.field, field]));
  const metric = (field: string, label: string, source: string, note: string, forcedStatus = "") => {
    const rate = rates.get(field);
    return {
      field,
      label,
      source,
      status: forcedStatus || rate?.status || "缺失",
      fillRate: rate?.fillRate ?? 0,
      sample: "",
      note
    };
  };
  return [
    metric("s_date", "月份", "C1.s_date / C2.s_date", "月度快照字段。"),
    metric("asin", "ASIN", "C1.asin / C2.asin", "两表主关联键之一。"),
    metric("source_date", "品线", "C1.source_date / C2.source_date", "动态品线维度。"),
    metric("country_code", "市场", "C1.country_code / C2.country_code", "需统一 ISO 市场编码。", "需加工"),
    metric("brand", "品牌", "C1.brand / C2.brand", "存在空品牌，需品牌清洗。"),
    metric("title", "标题", "C1.title / C2.title", "优先用属性表补充。"),
    metric("image_url", "图片", "C1.image_url / C2.image_url", "用于样例卡和商品识别。"),
    metric("amount_from_by", "销售数量候选", "C1.amount_from_by", "字段名与数值关系需业务确认。", "异常/待确认"),
    metric("sales_from_by", "销售额候选", "C1.sales_from_by", "结合价格样例更像销售额，需业务确认。", "异常/待确认"),
    metric("price_from_by_m", "价格", "C1.price_from_by_m", "可用于价格段和 ASP 校验。"),
    metric("asp_from_by", "ASP", "C1.asp_from_by", "需与销售额/销量口径确认。"),
    metric("price_from_by_range", "价格段", "C1.price_from_by_range", "可直接用于价格分层。")
  ];
}

async function buildSamples(conn: Connection, line: string, salesColumns: string[], infoColumns: string[], attributeColumns: string[]) {
  const salesSampleColumns = pickColumns(salesColumns, COMMON_SALES_COLUMNS);
  const infoSampleColumns = [...new Set([...pickColumns(infoColumns, COMMON_INFO_COLUMNS), ...attributeColumns])];
  const salesSamples = salesSampleColumns.length
    ? await query(conn, `SELECT ${selectList(salesSampleColumns)} FROM ${tableName(SALES)} WHERE source_date = ${literal(line)} LIMIT 10`)
    : [];
  const infoSamples = infoSampleColumns.length
    ? await query(conn, `SELECT ${selectList(infoSampleColumns)} FROM ${tableName(INFO)} WHERE source_date = ${literal(line)} LIMIT 10`)
    : [];
  return { salesSamples, infoSamples };
}

async function buildAnomalies(
  conn: Connection,
  selectedLine: ProductLine,
  salesRates: Awaited<ReturnType<typeof fillRates>>,
  infoRates: Awaited<ReturnType<typeof fillRates>>
) {
  const anomalies = [
    {
      priority: "P0",
      status: "异常/待确认",
      line: "全部品线",
      field: "amount_from_by / sales_from_by",
      reason: "字段名与样例数值关系存在歧义。",
      suggestion: "确认 amount 是否为销量、sales 是否为销售额，再固化指标命名。"
    }
  ];

  const mismatchRows = await query(
    conn,
    `SELECT s.s_date, s.asin, s.country_code, s.source_date AS sales_source, i.source_date AS info_source FROM ${tableName(SALES)} s INNER JOIN ${tableName(INFO)} i ON s.asin = i.asin AND s.s_date = i.s_date AND s.country_code = i.country_code WHERE (s.source_date = ${literal(selectedLine.name)} OR i.source_date = ${literal(selectedLine.name)}) AND COALESCE(s.source_date, '') <> COALESCE(i.source_date, '') LIMIT 10`
  );
  if (mismatchRows.length) {
    anomalies.push({
      priority: "P0",
      status: "异常/待确认",
      line: selectedLine.name,
      field: "source_date",
      reason: `同 ASIN 同月两表发现 ${mismatchRows.length} 条样例品线不一致。`,
      suggestion: "建立分类冲突队列，优先确认销售表或属性表的归类权威性。"
    });
  }

  if (selectedLine.infoRows && monthGap(selectedLine.maxMonth, selectedLine.infoMaxMonth) > 1) {
    anomalies.push({
      priority: "P0",
      status: "需加工",
      line: selectedLine.name,
      field: "属性表月份",
      reason: `销售表最新 ${selectedLine.maxMonth}，属性表最新 ${selectedLine.infoMaxMonth}。`,
      suggestion: "首版标记缺口，不自动用 ASIN 最新属性跨月回填。"
    });
  }

  const fieldByName = new Map([...salesRates.fields, ...infoRates.fields].map((field) => [field.field, field]));
  for (const field of ["first_category", "second_category", "third_category"]) {
    const rate = fieldByName.get(field);
    if (rate && rate.fillRate < 0.05) {
      anomalies.push({
        priority: "P0",
        status: "缺失",
        line: selectedLine.name,
        field,
        reason: "字段存在但在当前品线几乎为空。",
        suggestion: "首版使用 first_type / second_type / detail_type 和 source_date 替代。"
      });
    }
  }

  for (const field of ["sales_season", "days_listed"]) {
    const rate = fieldByName.get(field);
    if (rate && rate.fillRate === 0) {
      anomalies.push({
        priority: "P1",
        status: "缺失",
        line: selectedLine.name,
        field,
        reason: "销售表字段存在但当前品线为空。",
        suggestion: "若需要季节或上架天数，需从采集系统或第三方补齐。"
      });
    }
  }

  const brandRate = fieldByName.get("brand");
  if (brandRate && brandRate.fillRate < 0.98) {
    anomalies.push({
      priority: "P1",
      status: "需加工",
      line: selectedLine.name,
      field: "brand",
      reason: `当前品线品牌填充率约 ${Math.round(brandRate.fillRate * 100)}%。`,
      suggestion: "通过标题识别或品牌字典补齐空品牌。"
    });
  }

  const infoCountries = await query(
    conn,
    `SELECT country_code, COUNT(*) AS rows_total FROM ${tableName(INFO)} GROUP BY country_code ORDER BY rows_total DESC LIMIT 10`
  );
  if (infoCountries.some((row) => asText(row.country_code) && asText(row.country_code) !== "US")) {
    anomalies.push({
      priority: "P1",
      status: "需加工",
      line: "全部品线",
      field: "country_code",
      reason: "属性表存在 US、英国、德国等混合编码。",
      suggestion: "统一为 ISO 市场编码后再跨市场汇总。"
    });
  }

  return anomalies;
}

export default async (req: Request) => {
  if (req.method !== "GET") {
    return json({ error: "Method not allowed" }, { status: 405 });
  }

  try {
    const url = new URL(req.url);
    const requestedLine = url.searchParams.get("line")?.trim() || "";

    const payload = await withDoris(async (conn) => {
      const [salesColumns, infoColumns, sources] = await Promise.all([
        describeColumns(conn, SALES),
        describeColumns(conn, INFO),
        Promise.all([inspectSource(conn, SALES), inspectSource(conn, INFO)])
      ]);

      const [salesOverall = {}, infoOverall = {}, salesRows, infoRows, salesRecentRows, infoRecentRows] = await Promise.all([
        query(conn, `SELECT COUNT(*) AS rows_total, COUNT(DISTINCT asin) AS distinct_asin, COUNT(DISTINCT brand) AS distinct_brand FROM ${tableName(SALES)} LIMIT 1`),
        query(conn, `SELECT COUNT(*) AS rows_total, COUNT(DISTINCT asin) AS distinct_asin, COUNT(DISTINCT brand) AS distinct_brand FROM ${tableName(INFO)} LIMIT 1`),
        query(conn, `SELECT source_date, COUNT(*) AS rows_total, COUNT(DISTINCT asin) AS asin_count, COUNT(DISTINCT brand) AS brand_count, MIN(s_date) AS min_month, MAX(s_date) AS max_month FROM ${tableName(SALES)} GROUP BY source_date ORDER BY rows_total DESC LIMIT 100`),
        query(conn, `SELECT source_date, COUNT(*) AS rows_total, COUNT(DISTINCT asin) AS asin_count, COUNT(DISTINCT brand) AS brand_count, MIN(s_date) AS min_month, MAX(s_date) AS max_month FROM ${tableName(INFO)} GROUP BY source_date ORDER BY rows_total DESC LIMIT 100`),
        query(conn, `SELECT source_date, s_date, COUNT(*) AS rows_total FROM ${tableName(SALES)} GROUP BY source_date, s_date ORDER BY s_date DESC, rows_total DESC LIMIT 300`),
        query(conn, `SELECT source_date, s_date, COUNT(*) AS rows_total FROM ${tableName(INFO)} GROUP BY source_date, s_date ORDER BY s_date DESC, rows_total DESC LIMIT 300`)
      ]).then(([salesOverallRows, infoOverallRows, ...rest]) => [salesOverallRows[0], infoOverallRows[0], ...rest] as [Row, Row, Row[], Row[], Row[], Row[]]);

      const productLines = mergeLines(salesRows, infoRows, salesRecentRows, infoRecentRows);
      const defaultLine = chooseDefaultLine(productLines);
      const selectedName = productLines.some((line) => line.name === requestedLine) ? requestedLine : defaultLine;
      const selectedLine = productLines.find((line) => line.name === selectedName) ?? productLines[0];

      const salesRateColumns = pickColumns(salesColumns, [...COMMON_SALES_COLUMNS, "first_category", "second_category", "third_category"]);
      const infoRateColumns = pickColumns(infoColumns, [...COMMON_INFO_COLUMNS]);
      const attributeColumns = infoColumns.filter((column) => ATTRIBUTE_GROUPS.some((group) => column.startsWith(group.prefix)));
      const [salesRates, infoCommonRates, infoAttributeRates] = await Promise.all([
        fillRates(conn, SALES, salesRateColumns, selectedLine.name),
        fillRates(conn, INFO, infoRateColumns, selectedLine.name),
        fillRates(conn, INFO, attributeColumns, selectedLine.name)
      ]);

      const attributeGroups = buildAttributeGroups(infoColumns, infoAttributeRates);
      const samples = await buildSamples(
        conn,
        selectedLine.name,
        salesColumns,
        infoColumns,
        attributeGroups.flatMap((group) => group.fields.filter((field) => field.filled > 0).map((field) => field.field)).slice(0, 36)
      );
      const anomalies = await buildAnomalies(conn, selectedLine, salesRates, infoCommonRates);
      const summary = buildSummary(productLines, salesOverall, infoOverall, anomalies.length);

      return {
        generatedAt: new Date().toISOString(),
        sourceMode: "live",
        sourceLabel: "实时只读 · 多品线双表起点",
        selectedLine: selectedLine.name,
        summary,
        productLines,
        commonMetrics: buildCommonMetrics(salesRates, infoCommonRates),
        attributeGroups,
        lineDetail: {
          name: selectedLine.name,
          salesFillRates: salesRates.fields,
          infoFillRates: [...infoCommonRates.fields, ...infoAttributeRates.fields],
          salesSamples: samples.salesSamples,
          infoSamples: samples.infoSamples
        },
        anomalies,
        sources,
        notes: [
          "首版只读取 dws.dws_pro_competition_product_sales_info_basic_df 与 dws.dws_pro_competition_product_info_basic_df。",
          "品线来自 source_date 动态聚合；待定分类和口径异常会显式标记。",
          "所有 SELECT 都带 LIMIT，样例最多 10 条。"
        ]
      };
    });

    return json(payload);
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
  path: "/api/product-line-dashboard",
  method: ["GET"]
};
