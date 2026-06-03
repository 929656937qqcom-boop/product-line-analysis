import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const [, , dataPath, outputPath] = process.argv;

if (!dataPath || !outputPath) {
  throw new Error("Usage: node build_fba_inventory_report.mjs <analysis.json> <output.xlsx>");
}

const data = JSON.parse(await fs.readFile(dataPath, "utf8"));
const outputDir = path.dirname(outputPath);
await fs.mkdir(outputDir, { recursive: true });

const workbook = Workbook.create();
let tableCounter = 1;

const palette = {
  navy: "#17324D",
  teal: "#0F766E",
  green: "#2F855A",
  amber: "#B7791F",
  red: "#B91C1C",
  blue: "#2563EB",
  lightBlue: "#EAF3FA",
  lightTeal: "#E8F4F2",
  lightAmber: "#FFF4DE",
  lightRed: "#FDECEC",
  gray: "#F5F7FA",
  border: "#D8DEE6",
  text: "#1F2937",
};

function colLetter(index) {
  let n = index + 1;
  let s = "";
  while (n > 0) {
    const mod = (n - 1) % 26;
    s = String.fromCharCode(65 + mod) + s;
    n = Math.floor((n - mod) / 26);
  }
  return s;
}

function a1(row, col) {
  return `${colLetter(col)}${row + 1}`;
}

function rangeA1(row, col, rows, cols) {
  return `${a1(row, col)}:${a1(row + rows - 1, col + cols - 1)}`;
}

function asValue(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value ? "是" : "否";
  return value;
}

function rowsToMatrix(records, headers) {
  return records.map((record) => headers.map((header) => asValue(record[header])));
}

function addSheet(name) {
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  return sheet;
}

function styleTitle(sheet, range, titleCell) {
  const title = sheet.getRange(titleCell).values?.[0]?.[0] || "";
  sheet.getRange(range).merge();
  sheet.getRange(titleCell).values = [[title]];
  sheet.getRange(range).format = {
    fill: palette.navy,
    font: { bold: true, color: "#FFFFFF", size: 16 },
  };
  sheet.getRange(range).format.rowHeightPx = 34;
  sheet.getRange(titleCell).format.wrapText = true;
}

function styleHeader(range) {
  range.format = {
    fill: palette.teal,
    font: { bold: true, color: "#FFFFFF" },
  };
  range.format.wrapText = true;
}

function styleSection(sheet, row, col, cols, title, fill = palette.lightBlue) {
  const range = sheet.getRangeByIndexes(row, col, 1, cols);
  range.values = [[title, ...Array(cols - 1).fill("")]];
  range.format = {
    fill,
    font: { bold: true, color: palette.text, size: 12 },
  };
  range.format.rowHeightPx = 24;
}

function setWidths(sheet, startCol, headers, profile = {}) {
  headers.forEach((header, offset) => {
    let width = 96;
    if (/SKU|委外订单/.test(header)) width = 138;
    if (/品线明细|建议动作|问题标签|结论/.test(header)) width = 220;
    if (/日期|时间|交期|上架/.test(header)) width = 112;
    if (/占比|缺货率/.test(header)) width = 82;
    if (/库存|数量|SKU数|风险分|90/.test(header)) width = 92;
    if (profile[header]) width = profile[header];
    sheet.getRangeByIndexes(0, startCol + offset, 80, 1).format.columnWidthPx = width;
  });
}

function applyNumberFormats(sheet, startRow, startCol, rowCount, headers) {
  if (rowCount <= 1) return;
  headers.forEach((header, offset) => {
    const colRange = sheet.getRangeByIndexes(startRow + 1, startCol + offset, rowCount - 1, 1);
    if (/占比|缺货率|平均缺货率|最高缺货率/.test(header)) {
      colRange.format.numberFormat = "0.0%";
    } else if (/库存|SKU数|数量|风险分|缺货月数|独立SKU|行数|列数|90\+|冗余|首批|超时/.test(header)) {
      colRange.format.numberFormat = "#,##0";
    }
  });
}

function addTable(sheet, startRow, startCol, records, headers, tableName, options = {}) {
  const title = options.title;
  let tableRow = startRow;
  if (title) {
    styleSection(sheet, startRow, startCol, headers.length, title, options.titleFill || palette.lightBlue);
    tableRow += 1;
  }

  const matrix = [headers, ...rowsToMatrix(records, headers)];
  const tableRange = sheet.getRangeByIndexes(tableRow, startCol, matrix.length, headers.length);
  tableRange.values = matrix;
  styleHeader(sheet.getRangeByIndexes(tableRow, startCol, 1, headers.length));
  tableRange.format.wrapText = false;
  applyNumberFormats(sheet, tableRow, startCol, matrix.length, headers);
  setWidths(sheet, startCol, headers, options.widths || {});

  const safeName = `${tableName.replace(/[^A-Za-z0-9_]/g, "") || "Table"}_${tableCounter++}`;
  const table = sheet.tables.add(rangeA1(tableRow, startCol, matrix.length, headers.length), true, safeName);
  table.style = options.style || "TableStyleMedium2";
  return { table, nextRow: tableRow + matrix.length + 2, range: tableRange };
}

function addDashboard() {
  const sheet = addSheet("管理层摘要");
  sheet.getRange("A1:L1").values = [["FBA冗余与新品库存分析报告", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(sheet, "A1:L1", "A1");
  sheet.getRange("A2:L2").values = [[
    `源文件：${data.source_file}；源表：${data.sheet_name}；生成时间：${data.generated_at}`,
    "", "", "", "", "", "", "", "", "", "", "",
  ]];
  sheet.getRange("A2:L2").merge();
  sheet.getRange("A2:L2").format = { fill: palette.gray, font: { color: palette.text } };
  sheet.getRange("A2:L2").format.wrapText = true;
  sheet.getRange("A2:L2").format.rowHeightPx = 34;

  addTable(sheet, 3, 0, data.kpis, ["指标", "数值", "补充"], "KpiSummary", {
    title: "核心指标",
    titleFill: palette.lightBlue,
    widths: { "指标": 160, "数值": 110, "补充": 130 },
  });

  addTable(sheet, 3, 4, data.insights, ["序号", "结论"], "Insights", {
    title: "关键结论",
    titleFill: palette.lightTeal,
    widths: { "序号": 54, "结论": 780 },
  });

  const actionRows = [
    { "优先级": "P0", "触发条件": "FBA冗余/国内冗余，同时存在90+库存或缺货", "建议动作": "冻结后续补货，先做清仓、站内促销、调拨与组合销售；同步排查SKU结构错配。" },
    { "优先级": "P1", "触发条件": "5月仍缺货或连续2个月缺货", "建议动作": "结合返单标记确认补货优先级，推进排产与FBA发运。" },
    { "优先级": "P1", "触发条件": "新品且首批没发完/排期超时", "建议动作": "追踪PMC交期和首批发运闭环，避免新品上市断档。" },
    { "优先级": "P2", "触发条件": "仅存在90+库存但未触发冗余", "建议动作": "纳入周度观察，控制补货并验证销量恢复情况。" },
  ];
  addTable(sheet, 15, 4, actionRows, ["优先级", "触发条件", "建议动作"], "Actions", {
    title: "行动建议",
    titleFill: palette.lightAmber,
    widths: { "优先级": 70, "触发条件": 310, "建议动作": 520 },
  });

  setWidths(sheet, 0, ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"], {
    A: 160, B: 110, C: 130, D: 24, E: 70, F: 780, G: 520, H: 24, I: 70, J: 130, K: 130, L: 24,
  });
  sheet.freezePanes.freezeRows(3);
  return sheet;
}

function addChartSheet() {
  const sheet = addSheet("图表分析");
  sheet.getRange("A1:L1").values = [["库存风险图表分析", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(sheet, "A1:L1", "A1");

  const riskHeaders = ["风险项", "SKU数", "占比"];
  addTable(sheet, 3, 0, data.risk_breakdown, riskHeaders, "RiskBreakdown", {
    title: "风险项分布",
    widths: { "风险项": 126, "SKU数": 86, "占比": 76 },
  });
  const riskChart = sheet.charts.add("bar", sheet.getRange(`A5:B${5 + data.risk_breakdown.length}`));
  riskChart.title = "风险项SKU数";
  riskChart.hasLegend = false;
  riskChart.yAxis = { numberFormatCode: "#,##0" };
  riskChart.setPosition("E4", "L18");

  const agedHeaders = ["一级品线", "总90加库存", "FBA90加库存", "国内90加库存", "风险SKU数"];
  addTable(sheet, 20, 0, data.top_aged_lines, agedHeaders, "TopAgedLines", {
    title: "90+库存Top品线",
    widths: { "一级品线": 138, "总90加库存": 100, "FBA90加库存": 100, "国内90加库存": 100, "风险SKU数": 86 },
  });
  const agedChart = sheet.charts.add("bar", sheet.getRange(`A22:B${22 + data.top_aged_lines.length}`));
  agedChart.title = "90+库存Top品线";
  agedChart.hasLegend = false;
  agedChart.yAxis = { numberFormatCode: "#,##0" };
  agedChart.setPosition("G21", "N36");

  const stockoutHeaders = ["月份", "缺货SKU数", "缺货SKU占比", "平均缺货率"];
  addTable(sheet, 39, 0, data.monthly_stockout, stockoutHeaders, "MonthlyStockout", {
    title: "3-5月缺货趋势",
    widths: { "月份": 70, "缺货SKU数": 96, "缺货SKU占比": 96, "平均缺货率": 96 },
  });
  const stockoutChart = sheet.charts.add("line", sheet.getRange("A41:B44"));
  stockoutChart.title = "缺货SKU数趋势";
  stockoutChart.hasLegend = false;
  stockoutChart.xAxis = { axisType: "textAxis" };
  stockoutChart.yAxis = { numberFormatCode: "#,##0" };
  stockoutChart.setPosition("G39", "N53");

  sheet.freezePanes.freezeRows(2);
}

function addSummarySheets() {
  const byLineSheet = addSheet("品线汇总");
  byLineSheet.getRange("A1:Q1").values = [["品线层级库存与风险汇总", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(byLineSheet, "A1:Q1", "A1");
  const lineHeaders = [
    "一级品线", "SKU数", "独立SKU数", "新品SKU数", "新品占比", "返单SKU数", "FBA库存", "FBA在途",
    "FBA90加库存", "FBA90+占比", "国内库存", "国内90加库存", "国内90+占比", "FBA冗余SKU数",
    "国内冗余SKU数", "缺货SKU数", "首批未发完SKU数", "风险SKU数", "风险SKU占比", "平均风险分", "综合优先级",
  ];
  const detailHeaders = [
    "品线明细", "SKU数", "独立SKU数", "新品SKU数", "新品占比", "返单SKU数", "FBA库存", "FBA在途",
    "FBA90加库存", "FBA90+占比", "国内库存", "国内90加库存", "国内90+占比", "FBA冗余SKU数",
    "国内冗余SKU数", "缺货SKU数", "首批未发完SKU数", "风险SKU数", "风险SKU占比", "平均风险分", "综合优先级",
  ];
  let result = addTable(byLineSheet, 3, 0, data.by_line, lineHeaders, "LineSummary", { title: "一级品线汇总" });
  addTable(byLineSheet, result.nextRow, 0, data.by_detail, detailHeaders, "DetailSummary", {
    title: "品线明细风险Top60",
    titleFill: palette.lightTeal,
  });
  byLineSheet.freezePanes.freezeRows(4);

  const segmentSheet = addSheet("等级季节汇总");
  segmentSheet.getRange("A1:Q1").values = [["产品等级与季节性汇总", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(segmentSheet, "A1:Q1", "A1");
  const segmentHeaders = lineHeaders.slice();
  segmentHeaders[0] = "产品等级";
  result = addTable(segmentSheet, 3, 0, data.by_grade, segmentHeaders, "GradeSummary", { title: "产品等级汇总" });
  const seasonHeaders = lineHeaders.slice();
  seasonHeaders[0] = "产品季节性";
  addTable(segmentSheet, result.nextRow, 0, data.by_season, seasonHeaders, "SeasonSummary", {
    title: "产品季节性汇总",
    titleFill: palette.lightTeal,
  });
  segmentSheet.freezePanes.freezeRows(4);
}

function addRiskSheets() {
  const headers = [
    "平台SKU", "渠道", "产品等级", "一级品线", "品线明细", "产品季节性", "是否新品", "FBA库存", "FBA在途",
    "FBA90+", "FBA90+占比", "国内库存", "国内90+", "国内90+占比", "FBA冗余个数", "国内冗余个数",
    "3月缺货率", "4月缺货率", "5月缺货率", "缺货月数", "订单数量", "是否返单", "首批没发完",
    "是否超时-按PMC预计", "总库存", "总90+库存", "风险分", "风险等级", "问题标签", "建议动作",
  ];

  const riskSheet = addSheet("风险SKU清单");
  riskSheet.getRange("A1:AD1").values = [["高优先级风险SKU清单", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(riskSheet, "A1:AD1", "A1");
  addTable(riskSheet, 3, 0, data.risk_rows, headers, "RiskSkuList", {
    title: "全部风险SKU（按风险分、90+库存、总库存排序）",
    titleFill: palette.lightRed,
    widths: { "平台SKU": 138, "品线明细": 220, "问题标签": 180, "建议动作": 260 },
  });
  riskSheet.freezePanes.freezeRows(5);

  const newSheet = addSheet("新品风险清单");
  newSheet.getRange("A1:AD1").values = [["新品库存与首批履约风险清单", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(newSheet, "A1:AD1", "A1");
  addTable(newSheet, 3, 0, data.new_product_rows, headers, "NewRiskSkuList", {
    title: "新品风险SKU",
    titleFill: palette.lightAmber,
    widths: { "平台SKU": 138, "品线明细": 220, "问题标签": 180, "建议动作": 260 },
  });
  newSheet.freezePanes.freezeRows(5);
}

function addStockoutSheet() {
  const sheet = addSheet("缺货与返单");
  sheet.getRange("A1:Q1").values = [["缺货、返单与履约风险分析", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""]];
  styleTitle(sheet, "A1:Q1", "A1");
  addTable(sheet, 3, 0, data.monthly_stockout, ["月份", "缺货SKU数", "缺货SKU占比", "平均缺货率", "最高缺货率"], "StockoutTrend", {
    title: "月度缺货趋势",
    widths: { "月份": 70 },
  });
  addTable(sheet, 3, 7, data.risk_level_counts, ["风险等级", "SKU数", "占比"], "RiskLevels", {
    title: "风险等级分布",
    titleFill: palette.lightTeal,
  });
  const stockoutLineHeaders = [
    "一级品线", "SKU数", "返单SKU数", "缺货SKU数", "五月缺货SKU数", "FBA库存", "FBA在途",
    "FBA冗余SKU数", "国内冗余SKU数", "风险SKU数", "平均风险分", "综合优先级",
  ];
  const rows = [...data.by_line].sort((a, b) => (b["缺货SKU数"] - a["缺货SKU数"]) || (b["五月缺货SKU数"] - a["五月缺货SKU数"]));
  addTable(sheet, 12, 0, rows, stockoutLineHeaders, "StockoutByLine", {
    title: "按品线查看缺货与返单",
    titleFill: palette.lightAmber,
  });
  sheet.freezePanes.freezeRows(4);
}

function addSourceSheet() {
  const sheet = addSheet("源数据与计算");
  const rawHeaders = data.source_headers;
  const calcHeaders = data.calculated_source_headers;
  const headers = [...rawHeaders, ...calcHeaders];
  const values = data.source_rows.map((record) => [
    ...rawHeaders.map((header) => asValue(record[header])),
    ...calcHeaders.map(() => ""),
  ]);
  const matrix = [headers, ...values];
  const range = sheet.getRangeByIndexes(0, 0, matrix.length, headers.length);
  range.values = matrix;
  styleHeader(sheet.getRangeByIndexes(0, 0, 1, headers.length));
  range.format.wrapText = false;
  applyNumberFormats(sheet, 0, 0, matrix.length, headers);
  setWidths(sheet, 0, headers, {
    "品线明细": 220,
    "预计上架时间\n（数据来源：项目管理系统）": 170,
    "是否超时-按PMC预计": 130,
    "建议动作": 240,
  });

  const idx = Object.fromEntries(headers.map((header, index) => [header, index]));
  const c = (header, rowNumber = 2) => `${colLetter(idx[header])}${rowNumber}`;
  const calcStart = rawHeaders.length;
  const formulaRow = [
    `=${c("FBA库存")}+${c("FBA在途")}+${c("国内库存")}`,
    `=${c("FBA90+")}+${c("国内90+")}`,
    `=${c("3月缺货")}+${c("4月缺货")}+${c("5月缺货")}`,
    `=IF(${c("缺货月数")}>0,"是","否")`,
    `=IF(${c("FBA冗余个数")}>0,2,0)+IF(${c("国内冗余个数")}>0,2,0)+IF(${c("任意缺货")}="是",2,0)+IF(${c("缺货月数")}>=2,1,0)+IF(${c("首批没发完")}>0,1,0)+IF(${c("是否超时-按PMC预计")}="超时",1,0)+IF(${c("总90+库存")}>0,1,0)`,
    `=IF(${c("风险分")}>=6,"高",IF(${c("风险分")}>=3,"中",IF(${c("风险分")}>=1,"低","观察")))`,
    `=IF(OR(${c("FBA冗余个数")}>0,${c("国内冗余个数")}>0),"清理冗余/冻结补货",IF(${c("任意缺货")}="是","补货与排产跟进",IF(${c("首批没发完")}>0,"推进首批发运","维持观察")))`,
  ];
  sheet.getRangeByIndexes(1, calcStart, 1, calcHeaders.length).formulas = [formulaRow];
  sheet.getRangeByIndexes(1, calcStart, data.source_rows.length, calcHeaders.length).fillDown();

  const table = sheet.tables.add(rangeA1(0, 0, matrix.length, headers.length), true, `SourceData_${tableCounter++}`);
  table.style = "TableStyleMedium2";
  sheet.freezePanes.freezeRows(1);
}

function addNotesSheet() {
  const sheet = addSheet("口径说明");
  sheet.getRange("A1:F1").values = [["分析口径与字段说明", "", "", "", "", ""]];
  styleTitle(sheet, "A1:F1", "A1");
  const profile = data.source_profile;
  const rows = [
    { "项目": "数据范围", "说明": `源表 ${data.sheet_name}，共 ${profile["行数"]} 行、${profile["列数"]} 个源字段、${profile["独立SKU数"]} 个独立SKU。` },
    { "项目": "冗余风险", "说明": "FBA冗余个数或国内冗余个数大于0时标记为对应冗余风险。" },
    { "项目": "90+库存", "说明": "使用源字段FBA90+、国内90+汇总，FBA/国内90+占比为90+库存除以对应库存。" },
    { "项目": "缺货风险", "说明": "3月缺货、4月缺货、5月缺货任一月份大于0即标记为缺货风险；连续缺货为缺货月数大于等于2。" },
    { "项目": "新品风险", "说明": "是否新品为“是”，且存在首批没发完、缺货、冗余、90+库存或排期超时时，进入新品风险清单。" },
    { "项目": "风险分", "说明": "FBA冗余2分、国内冗余2分、缺货2分、连续缺货1分、首批未发完1分、排期超时1分、90+库存1分；6分及以上为高风险。" },
    { "项目": "数据质量提示", "说明": `是否新品空白 ${profile["空白是否新品"]} 行，产品等级空白 ${profile["空白产品等级"]} 行；报告未对源数据做外部校验。` },
  ];
  addTable(sheet, 3, 0, rows, ["项目", "说明"], "Methodology", {
    title: "口径说明",
    widths: { "项目": 130, "说明": 720 },
  });
}

addDashboard();
addChartSheet();
addSummarySheets();
addRiskSheets();
addStockoutSheet();
addSourceSheet();
addNotesSheet();

const dashboardCheck = await workbook.inspect({
  kind: "table",
  range: "管理层摘要!A1:L35",
  include: "values,formulas",
  tableMaxRows: 35,
  tableMaxCols: 12,
  maxChars: 4000,
});
console.log(dashboardCheck.ndjson);

const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 300 },
  summary: "final formula error scan",
  maxChars: 3000,
});
console.log(errors.ndjson);

const previews = [
  ["管理层摘要", "A1:L35"],
  ["图表分析", "A1:N55"],
  ["品线汇总", "A1:U40"],
  ["风险SKU清单", "A1:AD35"],
  ["新品风险清单", "A1:AD35"],
  ["缺货与返单", "A1:L35"],
  ["源数据与计算", "A1:AR35"],
  ["口径说明", "A1:F18"],
];

for (const [sheetName, renderRange] of previews) {
  const preview = await workbook.render({
    sheetName,
    range: renderRange,
    scale: 1,
    format: "png",
  });
  const bytes = new Uint8Array(await preview.arrayBuffer());
  await fs.writeFile(path.join(outputDir, `${sheetName}.png`), bytes);
}

const exported = await SpreadsheetFile.exportXlsx(workbook);
await exported.save(outputPath);
console.log(`Saved ${outputPath}`);
process.exit(0);
