import type { Config } from "@netlify/functions";
import type { Connection } from "mysql2/promise";
import {
  describeTable,
  env,
  query,
  quoteIdent,
  resolveTable,
  splitTableName,
  withDoris,
  type Row
} from "./_shared/doris";
import { json } from "./_shared/requirements";

type SourceRef = {
  schema: string;
  table: string;
};

type FieldMap = Record<string, string>;

type JoinedRow = {
  asin: string;
  crawl_time: string;
  list_type: string;
  rank: number | null;
  category: string;
  detail_hit: 0 | 1;
  duplicate_key: 0 | 1;
  invalid_time: 0 | 1;
  title: string;
  brand: string;
  price: string;
  rating: string;
  review_count: string;
  date_first_available: string;
  market_new_tag: "new_in_month" | "nr_signal" | "not_new";
  key: string;
  source_row: number;
};

type CandidateRow = {
  asin: string;
  s_date: string;
  in_nr: 0 | 1;
  in_bsr: 0 | 1;
  best_nr_rank: number | null;
  best_bsr_rank: number | null;
  active_days: number;
  first_crawl_time: string;
  latest_crawl_time: string;
  detail_hit_rows: number;
  list_rows: number;
  date_first_available: string;
  market_new_tag: "new_in_month" | "nr_signal" | "not_new";
  title: string;
  brand: string;
  price: string;
  rating: string;
  review_count: string;
};

const LIST_TABLE_ENV = "BSR_NR_LIST_TABLE";
const DETAIL_TABLE_ENV = "BSR_NR_DETAIL_TABLE";
const DEFAULT_LIST_TABLE = "ods.ods_amazon_hour_bsr_nr_list_di";
const DEFAULT_DETAIL_TABLE = "ods.ods_amazon_hour_product_detail_di";

const FIELD_CANDIDATES: Record<"list" | "detail", Record<string, string[]>> = {
  list: {
    asin: ["asin", "child_asin", "childAsin"],
    crawlTime: ["crawl_time", "crawlTime", "crawltime", "snapshot_time", "capture_time", "spider_time"],
    listType: ["list_type", "type", "rank_type", "ranking_type", "rankType", "榜单类型"],
    rank: ["rank", "ranking", "rank_no", "rank_num", "position", "bsr_rank", "nr_rank"],
    category: ["category", "category_name", "node_name", "rank_category", "类目"]
  },
  detail: {
    asin: ["asin", "child_asin", "childAsin"],
    crawlTime: ["crawl_time", "crawlTime", "crawltime", "snapshot_time", "capture_time", "spider_time"],
    title: ["title", "product_title", "item_title", "name", "product_name"],
    brand: ["brand", "brand_name", "store_brand"],
    price: ["price", "sell_price", "current_price", "final_price"],
    rating: ["rating", "star", "stars", "review_rating"],
    reviewCount: ["review_count", "reviews", "ratings_total", "comment_count"],
    firstAvailable: ["date_first_available", "first_available", "listing_date", "available_date", "first_online_date", "launch_date"]
  }
};

function compact(value: string): string {
  return String(value || "").trim().toLowerCase().replace(/[\s_\-./()（）[\]【】]/g, "");
}

function monthRange(month: string): { start: string; end: string } {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  if (!match) throw new Error("month must be YYYY-MM");
  const year = Number(match[1]);
  const monthIndex = Number(match[2]) - 1;
  if (monthIndex < 0 || monthIndex > 11) throw new Error("month must be YYYY-MM");
  const start = new Date(Date.UTC(year, monthIndex, 1));
  const end = new Date(Date.UTC(year, monthIndex + 1, 1));
  return {
    start: `${start.getUTCFullYear()}-${String(start.getUTCMonth() + 1).padStart(2, "0")}-01 00:00:00`,
    end: `${end.getUTCFullYear()}-${String(end.getUTCMonth() + 1).padStart(2, "0")}-01 00:00:00`
  };
}

function defaultMonth(): string {
  const now = new Date();
  const target = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - 1, 1));
  return `${target.getUTCFullYear()}-${String(target.getUTCMonth() + 1).padStart(2, "0")}`;
}

function normalizeDateOnly(value: unknown): string {
  const raw = String(value ?? "").trim();
  const match = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})/.exec(raw);
  if (!match) return "";
  return `${match[1]}-${String(match[2]).padStart(2, "0")}-${String(match[3]).padStart(2, "0")}`;
}

function isDateInMonth(date: string, month: string): boolean {
  if (!date) return false;
  const range = monthRange(month);
  return `${date} 00:00:00` >= range.start && `${date} 00:00:00` < range.end;
}

function normalizeType(value: unknown): "NR" | "BSR" | "OTHER" {
  const raw = String(value ?? "").trim().toUpperCase();
  if (!raw) return "OTHER";
  if (raw === "NR" || raw.includes("NEW") || raw.includes("NEWRELEASE")) return "NR";
  if (raw === "BSR" || raw.includes("BEST") || raw.includes("SELLER")) return "BSR";
  return "OTHER";
}

function asText(value: unknown): string {
  return value == null ? "" : String(value);
}

function asNumber(value: unknown): number | null {
  const n = Number(String(value ?? "").replace(/[^\d.]/g, ""));
  return Number.isFinite(n) && n > 0 ? n : null;
}

function tableSql(ref: SourceRef): string {
  return `${quoteIdent(ref.schema)}.${quoteIdent(ref.table)}`;
}

function columnSql(alias: string, column?: string, fallback = "''"): string {
  return column ? `CAST(${alias}.${quoteIdent(column)} AS CHAR)` : fallback;
}

function dateFilter(alias: string, column: string, start: string, end: string): string {
  const col = `${alias}.${quoteIdent(column)}`;
  return `${col} >= '${start}' AND ${col} < '${end}'`;
}

function autoMap(columns: Row[], kind: "list" | "detail"): FieldMap {
  const names = columns.map((col) => String(col.name ?? col.Field ?? col.Column ?? "")).filter(Boolean);
  const byCompact = new Map(names.map((name) => [compact(name), name]));
  const mapping: FieldMap = {};
  for (const [field, candidates] of Object.entries(FIELD_CANDIDATES[kind])) {
    const found = candidates.find((candidate) => byCompact.has(compact(candidate)));
    mapping[field] = found ? byCompact.get(compact(found)) ?? "" : "";
  }
  return mapping;
}

async function resolveConfiguredTable(conn: Connection, envName: string, fallback: string): Promise<SourceRef> {
  const configured = env(envName, fallback);
  const direct = splitTableName(configured, "ods");
  const resolved = await resolveTable(conn, `${direct.schema}.${direct.table}`, [direct.schema]);
  if (resolved) return resolved;
  const loose = await resolveTable(conn, direct.table);
  if (loose) return loose;
  throw new Error(`Cannot resolve table ${configured}. Set ${envName} if the table name differs.`);
}

async function scalar(conn: Connection, sql: string): Promise<Row> {
  const rows = await query(conn, sql);
  return rows[0] ?? {};
}

async function fetchRows(conn: Connection, sql: string): Promise<Row[]> {
  return query(conn, sql);
}

function buildCandidateRows(rows: JoinedRow[], month: string): CandidateRow[] {
  const byAsin = new Map<string, CandidateRow & { activeSet: Set<string> }>();
  for (const row of rows) {
    if (!byAsin.has(row.asin)) {
      byAsin.set(row.asin, {
        asin: row.asin,
        s_date: month,
        in_nr: 0,
        in_bsr: 0,
        best_nr_rank: null,
        best_bsr_rank: null,
        active_days: 0,
        activeSet: new Set<string>(),
        first_crawl_time: row.crawl_time,
        latest_crawl_time: row.crawl_time,
        detail_hit_rows: 0,
        list_rows: 0,
        date_first_available: "",
        market_new_tag: "not_new",
        title: "",
        brand: "",
        price: "",
        rating: "",
        review_count: ""
      });
    }
    const item = byAsin.get(row.asin)!;
    item.list_rows += 1;
    item.detail_hit_rows += row.detail_hit;
    item.activeSet.add(row.crawl_time.slice(0, 10));
    if (row.crawl_time < item.first_crawl_time) item.first_crawl_time = row.crawl_time;
    if (row.crawl_time > item.latest_crawl_time) item.latest_crawl_time = row.crawl_time;
    if (row.list_type === "NR") {
      item.in_nr = 1;
      if (row.rank != null && (item.best_nr_rank == null || row.rank < item.best_nr_rank)) item.best_nr_rank = row.rank;
    }
    if (row.list_type === "BSR") {
      item.in_bsr = 1;
      if (row.rank != null && (item.best_bsr_rank == null || row.rank < item.best_bsr_rank)) item.best_bsr_rank = row.rank;
    }
    if (!item.date_first_available && row.date_first_available) item.date_first_available = row.date_first_available;
    if (!item.title && row.title) item.title = row.title;
    if (!item.brand && row.brand) item.brand = row.brand;
    if (!item.price && row.price) item.price = row.price;
    if (!item.rating && row.rating) item.rating = row.rating;
    if (!item.review_count && row.review_count) item.review_count = row.review_count;
  }
  return [...byAsin.values()].map((item) => {
    item.active_days = item.activeSet.size;
    item.market_new_tag = isDateInMonth(item.date_first_available, month)
      ? "new_in_month"
      : (!item.date_first_available && item.in_nr ? "nr_signal" : "not_new");
    const { activeSet, ...clean } = item;
    return clean;
  });
}

async function buildResponse(conn: Connection, month: string, limit: number) {
  const range = monthRange(month);
  const listRef = await resolveConfiguredTable(conn, LIST_TABLE_ENV, DEFAULT_LIST_TABLE);
  const detailRef = await resolveConfiguredTable(conn, DETAIL_TABLE_ENV, DEFAULT_DETAIL_TABLE);
  const listColumns = await describeTable(conn, listRef.schema, listRef.table);
  const detailColumns = await describeTable(conn, detailRef.schema, detailRef.table);
  const listMapping = autoMap(listColumns, "list");
  const detailMapping = autoMap(detailColumns, "detail");
  const missingList = ["asin", "crawlTime"].filter((field) => !listMapping[field]);
  const missingDetail = ["asin", "crawlTime"].filter((field) => !detailMapping[field]);
  if (missingList.length || missingDetail.length) {
    return {
      ok: false,
      error: "缺少必须字段",
      sourceTables: {
        list: `${listRef.schema}.${listRef.table}`,
        detail: `${detailRef.schema}.${detailRef.table}`
      },
      listMapping,
      detailMapping,
      missingList,
      missingDetail
    };
  }

  const lTable = tableSql(listRef);
  const dTable = tableSql(detailRef);
  const lAsin = quoteIdent(listMapping.asin);
  const lTime = quoteIdent(listMapping.crawlTime);
  const dAsin = quoteIdent(detailMapping.asin);
  const dTime = quoteIdent(detailMapping.crawlTime);
  const typeExpr = columnSql("l", listMapping.listType);
  const rankExpr = columnSql("l", listMapping.rank);
  const nrCond = listMapping.listType ? `(UPPER(${typeExpr}) = 'NR' OR UPPER(${typeExpr}) LIKE '%NEW%')` : "0=1";
  const bsrCond = listMapping.listType ? `(UPPER(${typeExpr}) = 'BSR' OR UPPER(${typeExpr}) LIKE '%BEST%' OR UPPER(${typeExpr}) LIKE '%SELLER%')` : "0=1";
  const listWhere = dateFilter("l", listMapping.crawlTime, range.start, range.end);
  const detailWhere = dateFilter("d", detailMapping.crawlTime, range.start, range.end);

  const countRow = await scalar(
    conn,
    `
      SELECT
        COUNT(*) AS list_rows,
        COUNT(DISTINCT l.${lAsin}) AS asin_count,
        COUNT(DISTINCT CASE WHEN ${nrCond} THEN l.${lAsin} END) AS nr_asins,
        COUNT(DISTINCT CASE WHEN ${bsrCond} THEN l.${lAsin} END) AS bsr_asins
      FROM ${lTable} l
      WHERE ${listWhere}
      LIMIT 1
    `
  );

  const hitRow = await scalar(
    conn,
    `
      SELECT COUNT(*) AS hit_rows
      FROM ${lTable} l
      INNER JOIN ${dTable} d
        ON l.${lAsin} = d.${dAsin}
       AND l.${lTime} = d.${dTime}
      WHERE ${listWhere}
      LIMIT 1
    `
  );

  const listDupRow = await scalar(
    conn,
    `
      SELECT COUNT(*) AS duplicate_keys
      FROM (
        SELECT l.${lAsin}, l.${lTime}, COUNT(*) AS n
        FROM ${lTable} l
        WHERE ${listWhere}
        GROUP BY l.${lAsin}, l.${lTime}
        HAVING COUNT(*) > 1
      ) x
      LIMIT 1
    `
  );

  const detailDupRow = await scalar(
    conn,
    `
      SELECT COUNT(*) AS duplicate_keys
      FROM (
        SELECT d.${dAsin}, d.${dTime}, COUNT(*) AS n
        FROM ${dTable} d
        WHERE ${detailWhere}
        GROUP BY d.${dAsin}, d.${dTime}
        HAVING COUNT(*) > 1
      ) x
      LIMIT 1
    `
  );

  const nullTimeRow = await scalar(
    conn,
    `
      SELECT
        SUM(CASE WHEN l.${lTime} IS NULL OR TRIM(CAST(l.${lTime} AS CHAR)) = '' THEN 1 ELSE 0 END) AS list_invalid_times
      FROM ${lTable} l
      LIMIT 1
    `
  );

  const detailNullTimeRow = await scalar(
    conn,
    `
      SELECT
        SUM(CASE WHEN d.${dTime} IS NULL OR TRIM(CAST(d.${dTime} AS CHAR)) = '' THEN 1 ELSE 0 END) AS detail_invalid_times
      FROM ${dTable} d
      LIMIT 1
    `
  );

  const sampleRows = await fetchRows(
    conn,
    `
      SELECT
        CAST(l.${lAsin} AS CHAR) AS asin,
        CAST(l.${lTime} AS CHAR) AS crawl_time,
        ${typeExpr} AS list_type_raw,
        ${rankExpr} AS rank_raw,
        ${columnSql("l", listMapping.category)} AS category,
        CASE WHEN d.${dAsin} IS NULL THEN 0 ELSE 1 END AS detail_hit,
        ${columnSql("d", detailMapping.title)} AS title,
        ${columnSql("d", detailMapping.brand)} AS brand,
        ${columnSql("d", detailMapping.price)} AS price,
        ${columnSql("d", detailMapping.rating)} AS rating,
        ${columnSql("d", detailMapping.reviewCount)} AS review_count,
        ${columnSql("d", detailMapping.firstAvailable)} AS date_first_available
      FROM ${lTable} l
      LEFT JOIN ${dTable} d
        ON l.${lAsin} = d.${dAsin}
       AND l.${lTime} = d.${dTime}
      WHERE ${listWhere}
      ORDER BY l.${lTime} DESC
      LIMIT ${limit}
    `
  );

  const joinedRows: JoinedRow[] = sampleRows.map((row, index) => {
    const asin = asText(row.asin).trim().toUpperCase();
    const crawlTime = asText(row.crawl_time);
    const normalizedType = normalizeType(row.list_type_raw);
    const firstAvailable = normalizeDateOnly(row.date_first_available);
    return {
      asin,
      crawl_time: crawlTime,
      list_type: normalizedType,
      rank: asNumber(row.rank_raw),
      category: asText(row.category),
      detail_hit: Number(row.detail_hit) ? 1 : 0,
      duplicate_key: 0,
      invalid_time: 0,
      title: asText(row.title),
      brand: asText(row.brand),
      price: asText(row.price),
      rating: asText(row.rating),
      review_count: asText(row.review_count),
      date_first_available: firstAvailable,
      market_new_tag: firstAvailable && isDateInMonth(firstAvailable, month)
        ? "new_in_month"
        : (!firstAvailable && normalizedType === "NR" ? "nr_signal" : "not_new"),
      key: `${asin}|${crawlTime}`,
      source_row: index + 1
    };
  });

  const duplicateKeys = new Set<string>();
  const seen = new Set<string>();
  for (const row of joinedRows) {
    if (seen.has(row.key)) duplicateKeys.add(row.key);
    seen.add(row.key);
  }
  joinedRows.forEach((row) => {
    row.duplicate_key = duplicateKeys.has(row.key) ? 1 : 0;
  });

  const candidateRows = buildCandidateRows(joinedRows, month);
  const listRows = Number(countRow.list_rows ?? 0);
  const hitRows = Number(hitRow.hit_rows ?? 0);
  const listDuplicateKeys = Number(listDupRow.duplicate_keys ?? 0);
  const detailDuplicateKeys = Number(detailDupRow.duplicate_keys ?? 0);
  const listInvalidTimes = Number(nullTimeRow.list_invalid_times ?? 0);
  const detailInvalidTimes = Number(detailNullTimeRow.detail_invalid_times ?? 0);

  return {
    ok: true,
    mode: "database",
    sourceTables: {
      list: `${listRef.schema}.${listRef.table}`,
      detail: `${detailRef.schema}.${detailRef.table}`
    },
    listMapping,
    detailMapping,
    missingList,
    missingDetail,
    stats: {
      targetMonth: month,
      rangeStart: range.start,
      rangeEnd: range.end,
      listRows,
      detailRows: null,
      asinCount: Number(countRow.asin_count ?? 0),
      nrAsins: Number(countRow.nr_asins ?? 0),
      bsrAsins: Number(countRow.bsr_asins ?? 0),
      hitRows,
      missedRows: Math.max(0, listRows - hitRows),
      detailHitRate: listRows ? hitRows * 100 / listRows : 0,
      duplicateKeyCount: listDuplicateKeys + detailDuplicateKeys,
      listDuplicateKeys,
      detailDuplicateKeys,
      invalidTimeCount: listInvalidTimes + detailInvalidTimes,
      listInvalidTimes,
      detailInvalidTimes,
      newInMonth: candidateRows.filter((row) => row.market_new_tag === "new_in_month").length,
      nrSignal: candidateRows.filter((row) => row.market_new_tag === "nr_signal").length,
      notNew: candidateRows.filter((row) => row.market_new_tag === "not_new").length,
      sampleLimit: limit
    },
    joinedRows,
    candidateRows
  };
}

export default async (req: Request) => {
  if (req.method !== "GET") {
    return json({ ok: false, error: "Method not allowed" }, { status: 405 });
  }

  const url = new URL(req.url);
  const month = url.searchParams.get("month") || defaultMonth();
  const limit = Math.max(100, Math.min(Number(url.searchParams.get("limit") || "3000") || 3000, 10000));

  try {
    const data = await withDoris((conn) => buildResponse(conn, month, limit));
    return json(data);
  } catch (error) {
    return json(
      {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
        hint: "请确认 Netlify/本地环境已配置 DB_HOST、DB_PORT、DB_USER、DB_PASSWORD；如表名不一致，配置 BSR_NR_LIST_TABLE 和 BSR_NR_DETAIL_TABLE。"
      },
      { status: 500 }
    );
  }
};

export const config: Config = {
  path: "/api/bsr-nr-validation",
  method: ["GET"]
};
