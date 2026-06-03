# 彩胶月报 v8 AI 协作与离线中间表方案

目标：在数据安全约束下，通过“Doris 数仓只读 + 离线中间表 + AI 分析回填”的方式，把 v8 HTML 月报从模板推进到可审计、可复用、可迭代的经营报告。

来源模板：`C:/Users/it/Downloads/彩胶月度报告模板_v8 (3).html`

## 1. 协作定位

这个项目不应该理解为“人工填 21 页 HTML”，而应理解为：

1. 你们提供源数据、Doris 数仓只读账号、业务口径和必要的人工判断。
2. 我负责把报告需求拆成数据模型、SQL、离线中间表、校验规则和报告填数产物。
3. 所有生产系统只读，不向数仓写表；中间表只在本地/离线工作区生成。
4. 最终交付的是一套可复跑的离线数据包，而不是一次性的手工填数。

## 2. 安全边界

| 项目 | 规则 |
|---|---|
| 数仓权限 | Doris 只读账号，只允许 `SELECT` / `SHOW` / `DESCRIBE`，不建表、不改表、不删表 |
| 凭证处理 | 不写入 Markdown、HTML、代码仓库；通过环境变量或本地配置注入 |
| 数据落地 | 只落在本地工作区离线文件，例如 DuckDB / Parquet / CSV / Excel |
| 数据范围 | 只抽取报告所需字段和月份范围，避免全量无关数据外流 |
| 可追溯性 | 每张离线中间表保留来源表、SQL、抽取时间、统计月份、owner |
| 敏感数据 | 不需要用户个人身份数据；如果源表含 PII，应在 SQL 层过滤或脱敏 |

建议离线目录结构：

```text
offline/
  cjg_report_v8.duckdb
  extracts/
    raw_*.parquet
  marts/
    mart_*.parquet
  exports/
    report_tables.xlsx
    data_quality_checks.xlsx
    html_payload.json
sql/
  00_source_inventory.sql
  stg_*.sql
  mart_*.sql
docs/
  metric_dictionary.md
  source_lineage.md
```

## 3. AI 参与方式

| 阶段 | 你们提供 | 我负责 |
|---|---|---|
| 数据盘点 | 数仓连接方式、可读库表、字段说明、样例数据 | 识别源表、字段、主键、时间粒度、可用性缺口 |
| 口径冻结 | 销额、销量、利润率、TACoS、ROIC、退货率等业务定义 | 整理指标字典，标出冲突口径和不可计算项 |
| 离线建模 | Doris 只读查询权限 | 编写查询、抽取必要字段、构建本地 DuckDB/Parquet 中间层 |
| 数据校验 | 业务基准数、历史报告、可接受误差 | 做 row count、空值、重复、口径对账、异常值检查 |
| 报告回填 | 最终 HTML 模板和确认后的数据 | 生成报告级表、JSON payload、可回填清单和待人工确认项 |
| 复盘迭代 | 哪些结论不符合业务预期 | 追溯来源、修正映射、更新 SQL 和中间表 |

## 4. 离线数据层设计

建议分 4 层：`raw_extract`、`stg`、`mart`、`report_payload`。

### 4.1 raw_extract：只读抽取快照

这一层尽量保持源表字段原貌，只做时间范围和字段裁剪。

| 表 | 来源方向 | 说明 |
|---|---|---|
| `raw_bt_sales_orders` | 内部销售/订单 | BT 自有 SKU/ASIN 月度销售、订单、退款、净销售 |
| `raw_bt_finance_profit` | 财务 | COGS、毛利、运营渠道利润、平台费、折扣、净贡献 |
| `raw_ads_search` | 广告/搜索 | 曝光、点击、CTR、CPC、广告费、ACoS、TACoS、搜索词 |
| `raw_inventory_cost` | 库存/供应链 | 平均库存、库存金额、采购成本、头程、物流/FBA、仓储 |
| `raw_returns` | 退货 | 退货原因、退货笔数、退货金额、退货 SKU |
| `raw_reviews` | 评论/VOC | 星级、评论文本、时间、ASIN、品牌 |
| `raw_market_asin` | 市场/竞品 | 竞品 ASIN、品牌、类目、销额、销量、ASP、排名、市占 |
| `raw_product_catalog` | 商品主数据 | SKU、ASIN、产品名、容量、上市日期、图片、Link |
| `raw_formula_compliance` | 研发/合规 | HEMA/TPO、配方版本、适用市场、替换进度 |

### 4.2 stg：统一口径和维度映射

| 表 | 粒度 | 关键字段 | 作用 |
|---|---|---|---|
| `stg_product_master_v8` | SKU/ASIN | brand、sku、asin、product_name、image_url、link、launch_date | 全报告主键 |
| `stg_product_attributes_v8` | SKU/ASIN | gel_type、price_band、color_family、risk_combo、bottle_process_combo、color_count_band、capacity | 6 大维度映射 |
| `stg_brand_mapping` | brand | brand_raw、brand_std、brand_group | 统一 BT、DR、Gaoy、OPI、Canni、Vanreesa |
| `stg_month_calendar` | month | current_month、prev_month、same_month_last_year | MoM/YoY 时间口径 |
| `stg_bt_sku_monthly_ops` | month + SKU/ASIN | sales_amount、units、asp、orders、refund_amount、profit、profit_rate | BT 经营宽表 |
| `stg_market_asin_monthly` | month + ASIN | brand、sales_amount、units、asp、rank、market_share | 竞品市场宽表 |
| `stg_cost_inventory_monthly` | month + SKU/ASIN | purchase_cost、first_leg_cost、fba_fee、inventory_amount、turnover、roic | 成本库存宽表 |
| `stg_funnel_monthly` | month + SKU/ASIN/keyword | impressions、clicks、ctr、cvr、ad_spend、acos、tacos | 漏斗和广告 |
| `stg_voc_monthly` | month + SKU/ASIN | return_rate、bad_review_rate、good_review_rate、voc_topic、topic_count | VOC 主题化 |

### 4.3 mart：报告级中间表

这些表直接对应 v8 HTML 的页面和节点。

| Mart | 对应页面 | 粒度 | 说明 |
|---|---|---|---|
| `mart_00_action_tracker` | 00 | action item | 上期 action、状态、延期、owner |
| `mart_01_problem_consensus_kpi` | 01 | month | 大盘 KPI、BT KPI、利润率、MoM/YoY |
| `mart_01_top5_brand_change` | 01 | brand | Top 5 竞品品牌变动 |
| `mart_01_growth_decomposition` | 01 | dimension | 价格、销量、结构、ROIC 贡献拆解 |
| `mart_01b_dimension_top3` | 01b | 主属维度 + 维度值 | 6 维度清单 + BT Top 3 + 竞品 Top 3 |
| `mart_02_funnel` | 02 | funnel step | 曝光到净贡献漏斗 |
| `mart_02_deduction_chain` | 02 | deduction step | Gross GMV 到净贡献扣除链 |
| `mart_03_search_behavior` | 03 | keyword type | 品牌词、品类词、机会词、SOV、CVR |
| `mart_03_repurchase_behavior` | 03 | customer/SKU | 复购率、复购 Top SKU、跨胶体矩阵；可二期 |
| `mart_04_gel_overview` | 04.0 | gel_type | 胶体类型大盘、BT 占比、Top 5 品牌矩阵 |
| `mart_04_gel_detail_kpi` | 04.1-04.8 | gel_type | 每个胶体的大盘、BT、新老品、横向指标 |
| `mart_04_gel_top_products` | 04.1-04.8 | gel_type + brand + rank | BT/竞品 Top 产品，含图、ASIN、ASP、销量、Link |
| `mart_04_gel_combo_analysis` | 04.1-04.8 | gel_type + 维度组合 | 横切组合 x BT 优劣分析、重点组合清单 |
| `mart_05_price_band` | 5.1 | price_band | 市场分布、Top 3、成本、漏斗、VOC |
| `mart_05_color_trend` | 5.2 | color_family | 重点颜色趋势、新老品、成本、VOC |
| `mart_05_risk_combo` | 5.3 | risk_combo | HEMA x TPO 4 组合分布、BT 配置、Top 3、成本、VOC |
| `mart_05_bottle_process` | 5.4 | bottle_process_combo | 一色一印 x 材质 4 组合分布、Top 3、成本、VOC |
| `mart_05_color_count` | 5.5 | color_count_band | 颜色支数分布、品牌矩阵、Top 3、成本、升级路径 |
| `mart_06_voc_quality` | 06 | SKU/维度/VOC 主题 | 退货原因、高风险 SKU、VOC 矩阵、竞品 VOC |
| `mart_07_summary_inputs` | 07 | section | 每节核心问题、证据表、next step、owner、ROI 假设 |

### 4.4 report_payload：回填层

| 表/文件 | 用途 |
|---|---|
| `report_section_values` | section、node、metric、value、format、source_mart |
| `report_tables_long` | 页面表格的长表形式，方便校验 |
| `report_tables_wide.xlsx` | 给业务审核的 Excel 版本 |
| `html_payload.json` | 给 HTML 回填或脚本消费的结构化数据 |
| `data_gaps.md` | 无法计算、缺字段、需人工确认的清单 |

## 5. 核心维度字典

v8 最关键的是 6 个横切维度，必须先冻结。

| 维度 | 建议值 |
|---|---|
| 胶体细分 | 纯色、猫眼、闪粉、螺纹、夜光、温变、透色、混合套组 |
| 价格段 | 5-9.99、10-14.99、15-19.99、20-24.99、25-29.99、30+ |
| 颜色族 | 主流色、机会色、衰退色，以及实际需要的具体颜色族 |
| 风险成分 | 双有 HEMA+TPO、无 HEMA 有 TPO、有 HEMA 无 TPO、双无 |
| 瓶身工艺 | 一色一印玻璃瓶、一色一印非玻璃、传统玻璃、传统非玻璃 |
| 颜色支数 | 1 色单瓶、6 色套、12 色套、20 色套、30+ 色大套 |

其中 `风险成分` 和 `瓶身工艺` 不能只靠标题自动判断，需要产品详情、配方表、图片或人工审核作为证据。

## 6. AI 可直接完成的工作

在你们提供 Doris 只读数据入口后，我可以直接做：

1. 盘点源表和字段，输出 `source_inventory.md`。
2. 建立指标字典，输出 `metric_dictionary.md`。
3. 编写只读 SQL，抽取限定月份和字段。
4. 在本地创建 DuckDB/Parquet 离线中间表。
5. 生成 `stg` 和 `mart` 层 SQL。
6. 做数据质量检查：空值、重复、join 成功率、异常值、同比/环比可计算性。
7. 生成每个 section 的数据准备度评分。
8. 生成 Excel 审核表和 HTML 回填 payload。
9. 根据业务反馈修正维度映射和指标口径。

需要你们人工确认的部分：

1. 品牌/竞品范围是否正确。
2. 颜色族、瓶身工艺、风险成分等属性识别是否可信。
3. 财务指标口径，尤其利润率、净贡献、ROIC。
4. 哪些结论可以进入经营会，哪些只能作为内部线索。
5. 无法从数仓取得的数据是否允许人工补表。

## 7. 第一轮需要你们提供的材料

| 材料 | 用途 |
|---|---|
| Doris 只读连接方式 | 盘点源表和抽数 |
| 可读库表清单或 schema | 快速定位销售、财务、广告、库存、VOC、商品表 |
| 统计月份 | 确定本月、上月、去年同月 |
| 历史报告或业务基准数 | 做口径对账 |
| BT SKU/ASIN 清单 | 建立主数据 |
| 竞品品牌清单 | 固定 Top 5 和主要对比品牌 |
| 维度判定规则 | 胶体、颜色族、风险成分、瓶身工艺、颜色支数 |
| 数据不可出域限制 | 决定离线文件粒度和脱敏规则 |

## 8. 执行里程碑

| 里程碑 | 交付物 | 验收 |
|---|---|---|
| M1 源表盘点 | `source_inventory.md`、可用字段清单 | 知道哪些数据有、哪些没有 |
| M2 主数据和维度表 | `stg_product_master_v8`、`stg_product_attributes_v8` | 01b 可以开始填 |
| M3 内部经营宽表 | `stg_bt_sku_monthly_ops`、`stg_cost_inventory_monthly` | 01/02/05 成本和利润可算 |
| M4 市场竞品宽表 | `stg_market_asin_monthly`、Top 产品清单 | 01b/04/05 竞品侧可填 |
| M5 VOC 宽表 | `stg_voc_monthly` | 06 和各页 VOC 可填 |
| M6 Report marts | `mart_*` 全套 | 主要页面达到 P2 |
| M7 回填与 QA | `report_tables.xlsx`、`html_payload.json`、`data_gaps.md` | 可审阅、可追溯、可复跑 |

## 9. 推荐 MVP

第一版不要追求 21 页全 P3。建议先完成：

1. `01b 细维度清单`
2. `01 问题共识`
3. `02 经营漏斗`
4. `04.0 胶体市场总览`
5. `5.1 价格段`
6. `5.3 风险成分`
7. `5.4 瓶身工艺`
8. `5.5 颜色支数`
9. `06 VOC 与质量风险`
10. `07 综合总结`

4.1-4.8 胶体细页先做销额 Top 3 胶体到 P2/P3，其余保留 P1/P2。

## 10. 关键判断

这个项目的核心不是 HTML，而是中间表建设。只要 `sku_master_v8`、`bt_monthly_sku_metrics`、`market_competitor_asin_monthly`、`cost_inventory_monthly`、`funnel_ads_search_monthly`、`voc_returns_reviews_monthly` 六类中间层建起来，v8 报告可以复用、复跑、滚动更新。

在 Doris 只读限制下，最稳妥的方案是：生产库不动，所有分析在本地 DuckDB/Parquet 离线层完成；最终用 Excel/JSON/HTML payload 给业务验收和回填。
