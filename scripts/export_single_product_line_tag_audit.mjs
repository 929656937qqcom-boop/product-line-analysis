import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const args = Object.fromEntries(
  process.argv.slice(2).map((arg) => {
    const [key, ...rest] = arg.replace(/^--/, "").split("=");
    return [key, rest.join("=") || "true"];
  }),
);

const productLine = args["source-date"] || "功能胶";
const month = args.month || "2026_04";
const monthLabel = month.replace("_", "-");
const inputDir = args.input || "outputs/product_line_tag_audit";
const outDir = args.output || "outputs/product_line_tag_audit";
const suffix = `${month}_amount_ge_50_0`;

const paths = {
  summary: path.join(inputDir, `non_color_product_line_tag_summary_${suffix}.csv`),
  fields: path.join(inputDir, `non_color_product_line_tag_field_coverage_${suffix}.csv`),
  missing: path.join(inputDir, `non_color_product_line_tag_missing_asins_${suffix}.csv`),
};

const fieldLabel = new Map([
  ["utility_gel_consistency", "功能细分"],
  ["utility_is_hema_free", "HEMA状态"],
  ["utility_gel_function_set", "功能集合"],
  ["utility_gel_top", "封层标识"],
  ["utility_gel_function_set_volume", "容量规格"],
  ["utility_gel_top_type", "封层类型"],
  ["utility_detergent_set", "清洁剂套装"],
  ["utility_rubber_bottom_gel_color", "橡胶底胶颜色"],
  ["utility_bottom_gel_type", "底胶类型"],
  ["utility_nail_application_date", "上架/应用日期"],
]);

const fieldMeaning = new Map([
  ["utility_gel_consistency", "功能胶主属细分，用于功能胶核心结构分层。"],
  ["utility_is_hema_free", "功能胶HEMA Free标识，用于合规/安全状态观察。"],
  ["utility_gel_function_set", "原始功能集合标签。"],
  ["utility_gel_top", "原始封层相关标签，目前该字段覆盖为0时不建议直接分析。"],
  ["utility_gel_function_set_volume", "原始容量/规格标签。"],
  ["utility_gel_top_type", "原始封层类型标签。"],
  ["utility_detergent_set", "原始清洁剂套装标签。"],
  ["utility_rubber_bottom_gel_color", "原始橡胶底胶颜色标签。"],
  ["utility_bottom_gel_type", "原始底胶类型标签。"],
  ["utility_nail_application_date", "原始上架/应用日期标签。"],
]);

const palette = {
  primary: "#C63D6F",
  dark: "#26384F",
  text: "#1F2937",
  muted: "#6B7280",
  soft: "#FCEAF2",
  soft2: "#F8F1F5",
  border: "#E7C7D4",
  good: "#ECFDF5",
  warn: "#FFF7ED",
};

function parseCsv(text) {
  text = text.replace(/^\uFEFF/, "");
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    const next = text[i + 1];
    if (quoted) {
      if (ch === '"' && next === '"') {
        cell += '"';
        i += 1;
      } else if (ch === '"') {
        quoted = false;
      } else {
        cell += ch;
      }
    } else if (ch === '"') {
      quoted = true;
    } else if (ch === ",") {
      row.push(cell);
      cell = "";
    } else if (ch === "\n") {
      row.push(cell.replace(/\r$/, ""));
      rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += ch;
    }
  }
  if (cell.length || row.length) {
    row.push(cell.replace(/\r$/, ""));
    rows.push(row);
  }
  if (!rows.length) return [];
  const headers = rows.shift();
  return rows
    .filter((r) => r.some((v) => v !== ""))
    .map((r) => Object.fromEntries(headers.map((h, idx) => [h, r[idx] ?? ""])));
}

function toNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function pct(value) {
  const n = toNumber(value);
  return n / 100;
}

function currency(value) {
  return toNumber(value);
}

function translateGroup(group) {
  if (group === "config_dimensions") return "核心字段";
  if (group === "raw_line_fields") return "原始字段";
  return group || "";
}

function translateFieldList(value) {
  if (!value) return "";
  return value
    .split("、")
    .map((field) => fieldLabel.get(field) || field)
    .join("、");
}

function splitWorst(value) {
  if (!value) return "";
  return value
    .split("；")
    .map((part) => {
      const [field, ...rest] = part.split(" ");
      return `${fieldLabel.get(field) || field} ${rest.join(" ")}`.trim();
    })
    .join("；");
}

function csvEscape(value) {
  const s = value == null ? "" : String(value);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

async function writeCsv(file, headers, rows) {
  const lines = [
    headers.join(","),
    ...rows.map((row) => headers.map((h) => csvEscape(row[h])).join(",")),
  ];
  await fs.writeFile(file, `\uFEFF${lines.join("\n")}`, "utf8");
}

function setWidths(sheet, widths) {
  widths.forEach((width, idx) => {
    sheet.getRangeByIndexes(0, idx, 2000, 1).format.columnWidthPx = width;
  });
}

function addTable(sheet, title, headers, rows, startRow = 0) {
  const titleRange = sheet.getRangeByIndexes(startRow, 0, 1, headers.length);
  titleRange.values = [[title, ...Array(headers.length - 1).fill("")]];
  titleRange.merge();
  titleRange.format = {
    fill: palette.soft,
    font: { bold: true, color: palette.dark, size: 15 },
  };
  titleRange.format.rowHeightPx = 34;

  const headerRange = sheet.getRangeByIndexes(startRow + 2, 0, 1, headers.length);
  headerRange.values = [headers];
  headerRange.format = {
    fill: palette.primary,
    font: { bold: true, color: "#FFFFFF" },
  };
  headerRange.format.wrapText = true;
  headerRange.format.rowHeightPx = 30;

  if (rows.length) {
    const matrix = rows.map((row) => headers.map((header) => row[header] ?? ""));
    const dataRange = sheet.getRangeByIndexes(startRow + 3, 0, rows.length, headers.length);
    dataRange.values = matrix;
    dataRange.format = {
      font: { color: palette.text },
    };
    dataRange.format.wrapText = true;
  }
  sheet.freezePanes.freezeRows(startRow + 3);
  sheet.showGridLines = false;
}

const [summaryAll, fieldAll, missingAll] = await Promise.all(
  Object.values(paths).map(async (file) => parseCsv(await fs.readFile(file, "utf8"))),
);

const summary = summaryAll.find((row) => row.source_date === productLine);
if (!summary) {
  throw new Error(`No summary found for source_date=${productLine}`);
}

const fields = fieldAll.filter((row) => row.source_date === productLine);
const missing = missingAll.filter((row) => row.source_date === productLine);

const overviewRows = [
  { 指标: "报告月份", 数值: summary.report_month, 备注: "固定使用完整月口径" },
  { 指标: "数据月份", 数值: summary.data_month, 备注: "该品线本次取数月份" },
  { 指标: "月销量过滤", 数值: `销量 >= ${summary.min_amount_filter}`, 备注: "低销量ASIN不纳入业务打标盘点" },
  { 指标: "有效ASIN数", 数值: toNumber(summary.active_asin_count), 备注: "过滤后参与分析的ASIN数" },
  { 指标: "销售额", 数值: currency(summary.active_sales), 备注: "市占表销售额口径" },
  { 指标: "销量", 数值: toNumber(summary.active_amount), 备注: "市占表销量口径" },
  { 指标: "核心字段数", 数值: toNumber(summary.config_field_count), 备注: "本品线首批用于业务分析的字段数" },
  { 指标: "核心字段平均覆盖率", 数值: pct(summary.config_avg_cell_coverage_pct), 备注: "核心字段按字段覆盖率平均" },
  { 指标: "核心字段完整ASIN覆盖率", 数值: pct(summary.config_full_asin_coverage_pct), 备注: "核心字段全部有值的ASIN占比" },
  { 指标: "核心字段任一标签覆盖率", 数值: pct(summary.config_any_asin_coverage_pct), 备注: "至少一个核心字段有值的ASIN占比" },
  { 指标: "原始字段数", 数值: toNumber(summary.raw_field_count), 备注: "当前数据库中该品线相关原始字段数" },
  { 指标: "原始字段平均覆盖率", 数值: pct(summary.raw_avg_cell_coverage_pct), 备注: "原始字段按字段覆盖率平均" },
  { 指标: "最低覆盖核心字段", 数值: splitWorst(summary.worst_config_fields), 备注: "优先排查/补充对象" },
  { 指标: "最低覆盖原始字段", 数值: splitWorst(summary.worst_raw_fields), 备注: "覆盖为0的字段优先判断是否废弃或未生产" },
];

const fieldRows = fields.map((row) => ({
  品线: row.source_date,
  字段分组: translateGroup(row.field_group),
  数据库字段名: row.field_name,
  字段中文名: fieldLabel.get(row.field_name) || row.field_name,
  ASIN总数: toNumber(row.total_asins),
  已填ASIN数: toNumber(row.filled_asins),
  ASIN覆盖率: pct(row.filled_asin_pct),
  覆盖销售额: currency(row.sales_covered),
  销售额覆盖率: pct(row.sales_covered_pct),
  主要取值: row.top_values,
}));

const missingRows = missing.map((row) => ({
  报告月份: row.report_month,
  数据月份: row.data_month,
  品线: row.source_date,
  ASIN: row.asin,
  品牌: row.brand,
  销售额: currency(row.sales),
  销量: toNumber(row.amount),
  缺失核心字段: translateFieldList(row.missing_config_fields),
  缺失原始字段: translateFieldList(row.missing_raw_fields),
  缺失核心字段数: toNumber(row.missing_field_count),
  产品标题: row.title,
}));

const lineageRows = fields.map((row) => ({
  字段中文名: fieldLabel.get(row.field_name) || row.field_name,
  数据库字段名: row.field_name,
  字段分组: translateGroup(row.field_group),
  来源表: "mid_product_master / raw_info",
  是否核心字段: row.field_group === "config_dimensions" ? "是" : "否",
  当前ASIN覆盖率: pct(row.filled_asin_pct),
  当前销售额覆盖率: pct(row.sales_covered_pct),
  口径说明: fieldMeaning.get(row.field_name) || "数据库原始产品属性字段。",
}));

await fs.mkdir(outDir, { recursive: true });
const outputBase = path.join(outDir, `${productLine}_ASIN标签盘点_${monthLabel}`);

await writeCsv(`${outputBase}_字段覆盖.csv`, Object.keys(fieldRows[0] || {}), fieldRows);
await writeCsv(`${outputBase}_待补ASIN.csv`, Object.keys(missingRows[0] || {}), missingRows);

const workbook = Workbook.create();

const overview = workbook.worksheets.add("概览");
addTable(overview, `${productLine} ASIN 标签盘点概览`, ["指标", "数值", "备注"], overviewRows);
setWidths(overview, [210, 360, 420]);
overview.getRange("B7:B7").format.numberFormat = "$#,##0.00";
overview.getRange("B8:B8").format.numberFormat = "#,##0.00";
overview.getRange("B10:B12").format.numberFormat = "0.00%";
overview.getRange("B14:B14").format.numberFormat = "0.00%";

const fieldSheet = workbook.worksheets.add("字段覆盖");
addTable(fieldSheet, `${productLine} 字段覆盖明细`, Object.keys(fieldRows[0] || {}), fieldRows);
setWidths(fieldSheet, [90, 90, 210, 150, 90, 100, 95, 120, 105, 560]);
fieldSheet.getRangeByIndexes(3, 6, Math.max(fieldRows.length, 1), 1).format.numberFormat = "0.00%";
fieldSheet.getRangeByIndexes(3, 7, Math.max(fieldRows.length, 1), 1).format.numberFormat = "$#,##0.00";
fieldSheet.getRangeByIndexes(3, 8, Math.max(fieldRows.length, 1), 1).format.numberFormat = "0.00%";

const missingSheet = workbook.worksheets.add("待补ASIN");
addTable(missingSheet, `${productLine} 待补 ASIN 清单`, Object.keys(missingRows[0] || {}), missingRows);
setWidths(missingSheet, [90, 90, 90, 130, 150, 120, 100, 260, 520, 120, 620]);
missingSheet.getRangeByIndexes(3, 5, Math.max(missingRows.length, 1), 1).format.numberFormat = "$#,##0.00";
missingSheet.getRangeByIndexes(3, 6, Math.max(missingRows.length, 1), 1).format.numberFormat = "#,##0.00";

const lineage = workbook.worksheets.add("字段口径");
addTable(lineage, `${productLine} 字段口径与数据库追溯`, Object.keys(lineageRows[0] || {}), lineageRows);
setWidths(lineage, [160, 230, 100, 210, 100, 120, 130, 520]);
lineage.getRangeByIndexes(3, 5, Math.max(lineageRows.length, 1), 2).format.numberFormat = "0.00%";

const inspect = await workbook.inspect({
  kind: "workbook,sheet,table",
  maxChars: 4000,
  tableMaxRows: 4,
  tableMaxCols: 8,
});
console.log(inspect.ndjson);

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(`${outputBase}.xlsx`);

console.log(
  JSON.stringify(
    {
      productLine,
      output: `${outputBase}.xlsx`,
      summary_rows: overviewRows.length,
      field_rows: fieldRows.length,
      missing_rows: missingRows.length,
      core_coverage_pct: summary.config_avg_cell_coverage_pct,
      source_files: paths,
    },
    null,
    2,
  ),
);
