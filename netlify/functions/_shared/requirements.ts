import { getStore } from "@netlify/blobs";
import { env, query, quoteIdent, splitTableName, withDoris, type Row } from "./doris";

export type SourceRecord = {
  id: string;
  name: string;
  reportPages: string;
  grain: string;
  requiredFields: string;
  priority: string;
  candidateSource: string;
  confirmedSource: string;
  sourceType: string;
  tableOrReport: string;
  timeField: string;
  filters: string;
  metricDefinition: string;
  sampleLimit: string;
  fieldMapping: string;
  owner: string;
  status: string;
  updatedAt: string;
  notes: string;
};

export type SourceState = {
  metadata: Record<string, unknown>;
  records: SourceRecord[];
  changeLog: Array<Record<string, unknown>>;
};

const STORE_NAME = "color-gel-source-admin";
const STATE_KEY = "state.json";

const DEFAULT_RECORDS: SourceRecord[] = [
  record("D002", "SKU/ASIN 主数据", "01b、04、05、06", "SKU/ASIN", "brand、sku、asin、product_name、image_url、link、launch_date、capacity", "P0", "第一优先级。所有横切维度和产品榜单依赖该对象。"),
  record("D003", "产品属性维度", "01b、04、05", "SKU/ASIN", "gel_type、price_band、color_family、risk_combo、bottle_process_combo、color_count_band、新老品", "P0", "可能需要人工标注。"),
  record("D004", "品牌映射", "01、01b、04、05、06", "brand", "brand_raw、brand_std、brand_group、是否 BT、是否 Top 竞品", "P0", "需固定竞品品牌清单。"),
  record("D005", "BT 销售事实", "01、02、04、05、07", "month + SKU/ASIN", "销额、销量、订单数、GMV、净销售、ASP、MoM、YoY", "P0", "需要和观远 BI 销售额对账。"),
  record("D006", "财务/利润事实", "01、02、04、05、07", "month + SKU/ASIN", "毛利、利润率、运营渠道利润率、净贡献、扣除链项目", "P0", "利润率口径需财务确认。"),
  record("D007", "成本/库存事实", "01、02、04、05", "month + SKU/ASIN", "采购、头程、物流 FBA、平均库存、库存金额、周转、ROIC", "P0", "ROIC 依赖库存金额。"),
  record("D008", "广告/经营漏斗", "02、03、04、05", "month + SKU/ASIN/campaign", "曝光、点击、CTR、CVR、广告费、ACoS、TACoS、订单、净贡献", "P1", "需要确认广告口径和 SKU 归因方式。"),
  record("D009", "搜索词数据", "03、05.2、06", "month + keyword", "搜索量、品牌词/品类词、SOV、BT CVR、品类平均 CVR、机会词", "P1", "可先只做搜索行为。"),
  record("D010", "复购数据", "03", "cohort/month + customer/SKU", "90/180/365 天复购率、复购订单、平均复购周期、跨胶体复购", "P2", "可二期。"),
  record("D011", "市场竞品 ASIN 事实", "01、01b、04、05", "month + ASIN", "品牌、类目、销额、销量、ASP、市占、排名、YoY、图片、link", "P0", "第二关键外部来源。"),
  record("D012", "市场品牌汇总", "01、04、05", "month + brand + segment", "销额市占、销量 YoY、销额 YoY、ASP 变动、Top 5 排名", "P1", "可由 D011 汇总。"),
  record("D013", "退货事实", "06、04、05", "month + SKU/ASIN + reason", "退货笔数、退货金额、退货率、退货原因、关联高风险 SKU", "P1", "退货日期口径需确认。"),
  record("D014", "评论/VOC 事实", "06、04、05", "month + SKU/ASIN + topic", "星级、评论文本、好评、差评、VOC 主题、主题频次、过敏、灼热、固化问题", "P1", "看是否已有主题标签。"),
  record("D015", "合规/配方属性", "5.3、06", "SKU/ASIN", "HEMA、TPO、配方版本、适用市场、替换进度、合规风险", "P1", "Doris 里可能没有，需要确认。"),
  record("D016", "瓶身工艺属性", "5.4、01b、04", "SKU/ASIN", "是否一色一印、材质、容量、包装形态、图片证据", "P1", "可能来自商品属性或人工标注。"),
  record("D017", "Action 台账", "00、07", "action item", "来源 section、owner、deadline、状态、完成日、延期原因、升级动作", "P2", "可能是人工表。"),
  record("D018", "报告结论台账", "07", "section + issue", "核心问题、证据数据、next step、owner、deadline、ROI 假设", "P2", "派生表。")
];

function record(id: string, name: string, reportPages: string, grain: string, requiredFields: string, priority: string, notes: string): SourceRecord {
  return {
    id,
    name,
    reportPages,
    grain,
    requiredFields,
    priority,
    candidateSource: "",
    confirmedSource: "",
    sourceType: "",
    tableOrReport: "",
    timeField: "",
    filters: "",
    metricDefinition: "",
    sampleLimit: "10",
    fieldMapping: "",
    owner: "",
    status: "待确认",
    updatedAt: "2026-05-14",
    notes
  };
}

const ALIASES: Record<keyof Pick<SourceRecord, "id" | "name" | "reportPages" | "grain" | "requiredFields" | "priority" | "notes">, string[]> = {
  id: ["id", "module_id", "data_object_id", "requirement_id", "board_id", "板块ID", "数据对象ID"],
  name: ["name", "module_name", "data_object", "board_name", "requirement_name", "板块", "数据对象", "名称"],
  reportPages: ["report_pages", "pages", "report_location", "used_in_report", "用在报告", "报告页面", "页面"],
  grain: ["grain", "data_grain", "recommended_grain", "推荐粒度", "粒度"],
  requiredFields: ["required_fields", "field_requirements", "fields", "字段需求", "所需字段", "后续要盘字段"],
  priority: ["priority", "优先级"],
  notes: ["notes", "remark", "comment", "备注", "说明"]
};

function first(row: Row, aliases: string[]): string {
  const lowerMap = new Map(Object.keys(row).map((key) => [key.toLowerCase(), key]));
  for (const alias of aliases) {
    const key = lowerMap.get(alias.toLowerCase()) ?? alias;
    const value = row[key];
    if (value !== undefined && value !== null && String(value).trim()) return String(value).trim();
  }
  return "";
}

function normalizeId(value: string, index: number): string {
  const text = value.trim();
  if (/^D\d{3}$/i.test(text)) return text.toUpperCase();
  if (/^\d+$/.test(text)) return `D${String(Number(text)).padStart(3, "0")}`;
  return text || `D${String(index + 2).padStart(3, "0")}`;
}

function rowToRecord(row: Row, index: number): SourceRecord {
  return {
    ...record(
      normalizeId(first(row, ALIASES.id), index),
      first(row, ALIASES.name) || `数据对象 ${index + 1}`,
      first(row, ALIASES.reportPages),
      first(row, ALIASES.grain),
      first(row, ALIASES.requiredFields),
      first(row, ALIASES.priority) || "P1",
      first(row, ALIASES.notes)
    )
  };
}

export async function loadRequirementRecords(): Promise<{ records: SourceRecord[]; source: string; warning?: string }> {
  const tableEnv = env("DWD_REQUIREMENTS_TABLE");
  if (!tableEnv) return { records: DEFAULT_RECORDS, source: "fallback", warning: "DWD_REQUIREMENTS_TABLE 未配置，使用内置板块定义。" };
  const limit = Math.max(1, Math.min(Number(env("DWD_REQUIREMENTS_LIMIT", "500")) || 500, 1000));
  try {
    const { schema, table } = splitTableName(tableEnv, "dwd");
    const rows = await withDoris((conn) => query(conn, `SELECT * FROM ${quoteIdent(schema)}.${quoteIdent(table)} LIMIT ${limit}`));
    return { records: rows.map(rowToRecord).filter((item) => item.id && item.name), source: `${schema}.${table}` };
  } catch (error) {
    return {
      records: DEFAULT_RECORDS,
      source: "fallback",
      warning: `读取 DWD_REQUIREMENTS_TABLE 失败，使用内置板块定义：${error instanceof Error ? error.message : String(error)}`
    };
  }
}

export async function loadSavedState(): Promise<SourceState | null> {
  const store = getStore({ name: STORE_NAME, consistency: "strong" });
  return (await store.get(STATE_KEY, { type: "json" })) as SourceState | null;
}

export async function saveState(state: SourceState): Promise<void> {
  const store = getStore({ name: STORE_NAME, consistency: "strong" });
  await store.setJSON(STATE_KEY, state);
}

export async function currentState(): Promise<SourceState> {
  const base = await loadRequirementRecords();
  const saved = await loadSavedState();
  const savedById = new Map((saved?.records ?? []).map((record) => [record.id, record]));
  const mutable: Array<keyof SourceRecord> = [
    "candidateSource",
    "confirmedSource",
    "sourceType",
    "tableOrReport",
    "timeField",
    "filters",
    "metricDefinition",
    "sampleLimit",
    "fieldMapping",
    "owner",
    "status",
    "updatedAt",
    "notes"
  ];
  const records = base.records.map((baseRecord) => {
    const savedRecord = savedById.get(baseRecord.id);
    if (!savedRecord) return baseRecord;
    const merged = { ...baseRecord };
    for (const key of mutable) {
      if (savedRecord[key] !== undefined) {
        (merged as unknown as Record<string, unknown>)[key] = savedRecord[key];
      }
    }
    return merged;
  });
  for (const savedRecord of saved?.records ?? []) {
    if (!records.some((record) => record.id === savedRecord.id)) records.push(savedRecord);
  }
  return {
    metadata: {
      ...(saved?.metadata ?? {}),
      requirementSource: base.source,
      requirementWarning: base.warning,
      updatedAt: new Date().toISOString()
    },
    records,
    changeLog: saved?.changeLog ?? []
  };
}

export function json(data: unknown, init: ResponseInit = {}): Response {
  return new Response(JSON.stringify(data, null, 2), {
    ...init,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...(init.headers ?? {})
    }
  });
}
