import type { Config } from "@netlify/functions";
import { getStore } from "@netlify/blobs";
import {
  configuredSchemas,
  describeTable,
  env,
  resolveTable,
  sampleRows,
  withDoris,
  type Row
} from "./_shared/doris";
import { currentState, json, type SourceRecord } from "./_shared/requirements";

const STORE_NAME = "color-gel-source-admin";
const DASHBOARD_KEY = "dashboard.json";

const FIELD_SYNONYMS: Record<string, string[]> = {
  brand: ["brand", "品牌", "sid_name", "seller", "店铺"],
  sku: ["sku", "msku", "warehouse_sku", "仓库sku"],
  asin: ["asin"],
  product_name: ["product_name", "item_name", "title", "产品名", "商品名"],
  image_url: ["image", "img", "pic", "图片"],
  link: ["link", "url", "链接"],
  launch_date: ["launch", "first_order", "amazon_first_order_time", "首单", "上架"],
  capacity: ["capacity", "容量", "规格"],
  销额: ["sales_amount", "amount", "gmv", "销额", "销售额"],
  销量: ["units", "qty", "quantity", "销量", "件数"],
  订单数: ["order", "订单"],
  搜索量: ["search_volume", "searches", "搜索量"],
  退货: ["return", "refund", "退货", "退款"],
  评论: ["review", "comment", "评论"],
  星级: ["rating", "star", "星级"],
  利润: ["profit", "margin", "利润", "毛利", "operatingprofit", "grossprofit"],
  毛利: ["grossprofit", "gross_profit", "grossmargin", "gross_margin", "毛利"],
  利润率: ["grossprofit", "gross_profit", "grossmargin", "gross_margin", "margin", "毛利率", "利润率"],
  采购: ["purchase", "productunitcost", "producttotalcost", "采购", "单位成本"],
  头程: ["firstpass", "firstleg", "first_pass", "头程"],
  物流: ["fba", "fbafees", "shipping", "transport", "物流"],
  库存: ["inventory", "stock", "库存", "fba"],
  关键词: ["keyword", "search_term", "searchword", "搜索词", "关键词"],
  sov: ["sov", "share_of_voice"],
  cvr: ["cvr", "conversion", "转化"],
  广告费: ["ad_spend", "cost", "广告费", "花费"],
  点击: ["click", "点击"],
  曝光: ["impression", "曝光"]
};

const MODULE_KEYWORDS: Record<string, string[]> = {
  D002: ["asin", "sku", "msku", "warehouse_sku", "product", "品线", "负责人", "首单", "brand", "site"],
  D003: ["firsttype", "secondtype", "detailtype", "category", "tag", "品线", "分类", "listing_tags"],
  D004: ["brand", "品牌", "sid_name", "site", "shop"],
  D005: ["salesamount", "sales_amount", "amount", "salescount", "volume", "order", "asp", "销售", "销量", "订单"],
  D006: ["operatingprofit", "grossprofit", "gross_margin", "profit", "margin", "fee", "cost", "毛利", "利润", "费用"],
  D007: ["inventory", "stock", "fba", "available_inventory", "productunitcost", "firstpass", "purchase", "库存", "成本", "头程"],
  D008: ["impressions", "clicks", "spend", "acos", "cvr", "sessions", "page_views", "广告", "曝光", "点击"],
  D009: ["keyword", "searchword", "sov", "search_term", "关键词", "搜索"],
  D010: ["repurchase", "repeat", "cohort", "复购"],
  D011: ["asin", "brand", "rank", "market_share", "sales_amount", "keyword_sales_amount", "竞品", "市占"],
  D012: ["brand", "share", "sales_amount", "rank", "品牌", "市占"],
  D013: ["return", "refund", "returnrate", "退货", "退款"],
  D014: ["review", "rating", "star", "comment", "评论", "星级", "voc"],
  D015: ["hema", "tpo", "formula", "compliance", "合规", "配方"],
  D016: ["bottle", "glass", "pack", "capacity", "材质", "瓶", "包装", "容量"]
};

type TableScan = {
  input: string;
  schema: string;
  table: string;
  sourceTableNameCn: string;
  joinKey: "asin";
  joinKeyAvailable: boolean;
  joinFields: string[];
  columns: Row[];
  sampleRowCount: number;
};

const SCHEMA_LABELS: Record<string, string> = {
  dim: "维表",
  dwd: "明细事实",
  ods: "源表",
  ads: "应用汇总",
  dws: "汇总宽表"
};

const TABLE_NAME_KEYWORDS: Record<string, string> = {
  mkt: "市场",
  amazon: "Amazon",
  lingxing: "领星",
  pacvue: "Pacvue",
  sqt: "SQT",
  sku: "SKU",
  msku: "MSKU",
  asin: "ASIN",
  product: "商品",
  competition: "竞品",
  sales: "销售",
  sale: "销售",
  order: "订单",
  ads: "广告",
  ad: "广告",
  keyword: "关键词",
  search: "搜索",
  term: "词",
  sov: "SOV",
  gross: "毛利",
  margin: "利润率",
  profit: "利润",
  inventory: "库存",
  stock: "库存",
  cost: "成本",
  return: "退货",
  refund: "退款",
  review: "评论",
  comment: "评论",
  repurchase: "复购",
  campaign: "广告活动",
  performance: "表现",
  summary: "汇总",
  month: "月度",
  day: "日度",
  week: "周度",
  fact: "事实",
  info: "信息",
  basic: "基础"
};

function inferSourceTableNameCn(schema: string, table: string): string {
  const words = table
    .toLowerCase()
    .split(/[_\s]+/)
    .filter((token) => token && !["df", "di", "da", "dt", "new", "old", "v1", "v2"].includes(token))
    .map((token) => TABLE_NAME_KEYWORDS[token] ?? (/^(sku|msku|asin|sov)$/.test(token) ? token.toUpperCase() : token));
  const name = words.filter(Boolean).join("") || table;
  const prefix = SCHEMA_LABELS[schema] ?? "";
  return prefix && !name.startsWith(prefix) ? `${prefix}·${name}` : name;
}

function asinFields(columns: Row[]): string[] {
  return columns
    .map((col) => String(col.name ?? ""))
    .filter((name) => {
      const lower = name.toLowerCase();
      return lower === "asin" || lower.endsWith("_asin") || lower.startsWith("asin_") || lower.includes("asin");
    });
}

function sourceText(record: SourceRecord): string {
  return record.tableOrReport || record.confirmedSource || record.candidateSource || "";
}

function extractTableTokens(text: string): string[] {
  if (!text.trim()) return [];
  const tokens: string[] = [];
  const selectMatch = text.match(/\bselect\b/i);
  if (selectMatch && selectMatch.index !== undefined) {
    const prefix = text.slice(0, selectMatch.index);
    const prefixTokens = prefix
      .split(/[\n,;，；\s]+/)
      .map((item) => item.trim().replace(/^`|`$/g, ""))
      .filter((token) => /^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?$/.test(token));
    return [
      ...new Set([
        ...prefixTokens,
        ...[...text.matchAll(/\b(?:from|join)\s+([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)/gi)].map((m) => m[1])
      ])
    ];
  }
  for (const part of text.split(/[\n,;，；\s]+/)) {
    const token = part.trim().replace(/^`|`$/g, "");
    if (/^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?$/.test(token)) tokens.push(token);
  }
  return [...new Set(tokens)];
}

function splitRequiredFields(text: string): string[] {
  return (text || "")
    .replace(/[`'"()（）]/g, "")
    .split(/[、,，/；;+\s]+/)
    .map((item) => item.trim())
    .filter((item) => item.length >= 2);
}

function tokenSatisfied(token: string, corpus: string): boolean {
  const lower = token.toLowerCase();
  const candidates = new Set([lower]);
  for (const [key, values] of Object.entries(FIELD_SYNONYMS)) {
    const lowerValues = values.map((value) => value.toLowerCase());
    if (lower === key.toLowerCase() || lowerValues.includes(lower) || values.includes(token)) {
      for (const value of lowerValues) candidates.add(value);
    }
  }
  return [...candidates].some((candidate) => candidate && corpus.includes(candidate));
}

function tableSignature(table: TableScan): string {
  return table.columns.map((col) => `${col.name ?? ""} ${col.comment ?? ""}`).join(" ").toLowerCase();
}

function assessRecord(record: SourceRecord, tables: TableScan[]) {
  const required = splitRequiredFields(record.requiredFields);
  const union = new Set<string>();
  const tableAssessments = tables.map((table) => {
    const corpus = table.columns.map((col) => `${col.name ?? ""} ${col.type ?? ""} ${col.comment ?? ""}`.toLowerCase()).join(" ");
    const matched = required.filter((token) => tokenSatisfied(token, corpus));
    matched.forEach((token) => union.add(token));
    const coverage = required.length ? matched.length / required.length : 0;
    const role = coverage >= 0.6 ? "建议主表" : coverage >= 0.25 ? "辅助表" : coverage > 0 ? "待验证" : "疑似冗余";
    return {
      table: `${table.schema}.${table.table}`,
      sourceTableNameCn: table.sourceTableNameCn,
      joinKey: table.joinKey,
      joinKeyAvailable: table.joinKeyAvailable,
      joinFields: table.joinFields,
      coverage: Number(coverage.toFixed(2)),
      matchedFields: matched,
      role,
      sampleRowCount: table.sampleRowCount
    };
  });
  const matchedFields = required.filter((token) => union.has(token));
  const missingFields = required.filter((token) => !union.has(token));
  const coverage = required.length ? matchedFields.length / required.length : 0;
  const judgment = !tables.length ? "未找到表" : coverage >= 0.7 ? "基本满足" : coverage >= 0.4 ? "部分满足" : "不足";
  return {
    coverage: Number(coverage.toFixed(2)),
    judgment,
    matchedFields,
    missingFields,
    tableAssessments: tableAssessments.sort((a, b) => b.coverage - a.coverage)
  };
}

function keywordScore(table: TableScan, moduleId: string): { score: number; hits: string[] } {
  const keywords = MODULE_KEYWORDS[moduleId] ?? [];
  const signature = tableSignature(table);
  const hits = keywords.filter((keyword) => signature.includes(keyword.toLowerCase()));
  return { score: keywords.length ? hits.length / keywords.length : 0, hits: hits.slice(0, 8) };
}

function inferRelations(records: SourceRecord[], scans: Array<{ id: string; tables: TableScan[] }>) {
  const byId = new Map(records.map((record) => [record.id, record]));
  const rows = [];
  for (const scan of scans) {
    for (const table of scan.tables) {
      const current = keywordScore(table, scan.id);
      const alternatives = records
        .filter((record) => record.id !== scan.id && !["D001", "D017", "D018"].includes(record.id))
        .map((record) => ({ record, ...keywordScore(table, record.id) }))
        .filter((item) => item.score >= 0.45)
        .sort((a, b) => b.score - a.score);
      const best = alternatives[0];
      if (!best) continue;
      const relation = current.score < 0.25 && best.score >= 0.45 ? "疑似放错" : best.score - current.score >= 0.35 ? "更适合其他模块" : "一表多用";
      rows.push({
        sourceId: scan.id,
        table: `${table.schema}.${table.table}`,
        currentScore: `${Math.round(current.score * 100)}%`,
        target: `${best.record.id} · ${byId.get(best.record.id)?.name ?? best.record.name}`,
        targetScore: `${Math.round(best.score * 100)}%`,
        relation,
        hits: best.hits.join("、")
      });
    }
  }
  return rows;
}

export default async () => {
  const state = await currentState();
  const sampleLimit = Math.max(1, Math.min(Number(env("DB_SAMPLE_LIMIT", "10")) || 10, 10));
  const generatedAt = new Date().toISOString();
  const scanDetails: Array<{ id: string; tables: TableScan[] }> = [];
  const scans = await withDoris(async (conn) => {
    const output = [];
    for (const record of state.records.filter((item) => item.id !== "D001" && sourceText(item).trim())) {
      const tables: TableScan[] = [];
      const unresolvedTables: string[] = [];
      for (const token of extractTableTokens(sourceText(record))) {
        const resolved = await resolveTable(conn, token, configuredSchemas());
        if (!resolved) {
          unresolvedTables.push(token);
          continue;
        }
        const columns = await describeTable(conn, resolved.schema, resolved.table);
        const samples = await sampleRows(conn, resolved.schema, resolved.table, sampleLimit);
        const joinFields = asinFields(columns);
        tables.push({
          input: token,
          schema: resolved.schema,
          table: resolved.table,
          sourceTableNameCn: inferSourceTableNameCn(resolved.schema, resolved.table),
          joinKey: "asin",
          joinKeyAvailable: joinFields.length > 0,
          joinFields,
          columns,
          sampleRowCount: samples.length
        });
      }
      scanDetails.push({ id: record.id, tables });
      const assessment = assessRecord(record, tables);
      output.push({
        id: record.id,
        name: record.name,
        generatedAt,
        sourceText: sourceText(record),
        tokens: extractTableTokens(sourceText(record)),
        unresolvedTables,
        ...assessment
      });
    }
    return output;
  });
  const dashboard = { generatedAt, scans, relations: inferRelations(state.records, scanDetails) };
  const store = getStore({ name: STORE_NAME, consistency: "strong" });
  await store.setJSON(DASHBOARD_KEY, dashboard);
  return json({ ok: true, generatedAt, scanned: scans.length });
};

export const config: Config = {
  path: "/api/run-scan",
  method: ["POST"]
};
