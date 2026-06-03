# 彩胶月报 v8 内部数据关系梳理

创建日期：2026-05-14

用途：把 v8 报告内部的数据依赖关系梳理清楚，方便后续到观远 BI 和 Doris 中逐项寻找真实数据源。

## 1. 总体关系

报告不是按页面独立取数，而是由几类公共数据底座反复派生：

```mermaid
flowchart TD
  A["月份口径 dim_period"] --> M["报告级 mart"]
  B["SKU/ASIN 主数据 dim_product"] --> C["产品属性维度 dim_product_attributes"]
  C --> M
  D["BT 销售事实 fact_bt_sales"] --> M
  E["财务/利润 fact_finance_profit"] --> M
  F["成本/库存 fact_cost_inventory"] --> M
  G["广告/漏斗 fact_ads_funnel"] --> M
  H["搜索词 fact_search_keyword"] --> M
  I["市场竞品 fact_market_competitor"] --> M
  J["退货/VOC fact_returns_reviews"] --> M
  K["上期 action 台账 action_tracker"] --> M
  M --> R["v8 HTML 报告页面"]
```

核心判断：`SKU/ASIN 主数据 + 6 大维度映射` 是所有后续分析的主轴。没有这张表，04 胶体、05 横切维度、06 VOC 都无法稳定串起来。

## 2. 公共数据对象

| 数据对象 ID | 数据对象 | 推荐粒度 | 关键字段 | 主要服务页面 |
|---|---|---|---|---|
| D001 | 月份口径 | month | 本月、上月、去年同月、统计周期起止日期 | 全部 |
| D002 | SKU/ASIN 主数据 | SKU/ASIN | brand、sku、asin、product_name、image_url、link、launch_date、capacity | 01b、04、05、06 |
| D003 | 产品属性维度 | SKU/ASIN | gel_type、price_band、color_family、risk_combo、bottle_process_combo、color_count_band、新老品 | 01b、04、05 |
| D004 | 品牌映射 | brand | brand_raw、brand_std、brand_group、是否 BT、是否 Top 竞品 | 01、01b、04、05、06 |
| D005 | BT 销售事实 | month + SKU/ASIN | 销额、销量、订单数、GMV、净销售、ASP、MoM、YoY | 01、02、04、05、07 |
| D006 | 财务/利润事实 | month + SKU/ASIN | 毛利、利润率、运营渠道利润率、净贡献、扣除链项目 | 01、02、04、05、07 |
| D007 | 成本/库存事实 | month + SKU/ASIN | 采购成本、头程、物流/FBA、平均库存、库存金额、库存周转、ROIC | 01、02、04、05 |
| D008 | 广告/经营漏斗 | month + SKU/ASIN 或 campaign | 曝光、点击、CTR、CVR、广告费、ACoS、TACoS、订单、净贡献 | 02、03、04、05 |
| D009 | 搜索词数据 | month + keyword | 搜索量、品牌词/品类词、SOV、BT CVR、品类平均 CVR、机会词 | 03、05.2、06 |
| D010 | 复购数据 | cohort/month + customer/SKU | 90/180/365 天复购率、复购订单、平均复购周期、跨胶体复购 | 03，可二期 |
| D011 | 市场竞品 ASIN 事实 | month + ASIN | 品牌、类目、销额、销量、ASP、市占、排名、YoY、图片、link | 01、01b、04、05 |
| D012 | 市场品牌汇总 | month + brand + segment | 销额市占、销量 YoY、销额 YoY、ASP 变动、Top 5 排名 | 01、04、05 |
| D013 | 退货事实 | month + SKU/ASIN + reason | 退货笔数、退货金额、退货率、退货原因、关联高风险 SKU | 06、04、05 |
| D014 | 评论/VOC 事实 | month + SKU/ASIN + topic | 星级、评论文本、好评/差评、VOC 主题、主题频次、过敏/灼热、固化问题 | 06、04、05 |
| D015 | 合规/配方属性 | SKU/ASIN | HEMA、TPO、配方版本、适用市场、替换进度、合规风险 | 5.3、06 |
| D016 | 瓶身工艺属性 | SKU/ASIN | 是否一色一印、材质、容量、包装形态、图片证据 | 5.4、01b、04 |
| D017 | Action 台账 | action item | 来源 section、owner、deadline、状态、完成日、延期原因、升级动作 | 00、07 |
| D018 | 报告结论台账 | section + issue | 核心问题、证据数据、next step、owner、deadline、ROI 假设 | 07 |

## 3. Section 依赖关系

| Section | 页面 | 直接依赖数据对象 | 派生中间表 |
|---|---|---|---|
| s00 | 上期跟进 | D017 | `mart_00_action_tracker` |
| s01 | 问题共识 | D001、D004、D005、D006、D007、D011、D012 | `mart_01_problem_consensus_kpi`、`mart_01_top5_brand_change`、`mart_01_growth_decomposition` |
| s01b | 细维度清单汇总 | D001、D002、D003、D004、D005、D011、D015、D016 | `mart_01b_dimension_top3` |
| s02 | 经营漏斗与横向指标 | D005、D006、D007、D008、D013 | `mart_02_funnel`、`mart_02_deduction_chain` |
| s03 | 用户行为 | D008、D009、D010、D002、D003 | `mart_03_search_behavior`、`mart_03_repurchase_behavior` |
| s04-0 | 胶体市场总览 | D002、D003、D004、D005、D007、D011、D012、D013 | `mart_04_gel_overview` |
| s04-1 至 s04-8 | 8 个胶体细页 | D001、D002、D003、D004、D005、D006、D007、D008、D011、D013、D014 | `mart_04_gel_detail_kpi`、`mart_04_gel_top_products`、`mart_04_gel_combo_analysis` |
| s05-1 | 价格段 | D002、D003、D005、D006、D007、D008、D011、D013、D014 | `mart_05_price_band` |
| s05-2 | 颜色趋势 | D002、D003、D005、D007、D009、D011、D014 | `mart_05_color_trend` |
| s05-3 | 风险成分 | D002、D003、D005、D006、D007、D008、D011、D014、D015 | `mart_05_risk_combo` |
| s05-4 | 瓶身工艺 | D002、D003、D005、D006、D007、D008、D011、D014、D016 | `mart_05_bottle_process` |
| s05-5 | 颜色支数 | D002、D003、D005、D006、D007、D008、D011、D013、D014 | `mart_05_color_count` |
| s06 | VOC 与质量风险 | D002、D003、D004、D005、D013、D014、D015、D016 | `mart_06_voc_quality` |
| s07 | 综合总结 | s01-s06 派生结论、D018 | `mart_07_summary_inputs` |

## 4. 关键 join 关系

| 主表 | join 对象 | join key | 用途 | 风险 |
|---|---|---|---|---|
| BT 销售事实 | SKU/ASIN 主数据 | SKU 或 ASIN | 给销售数据补产品属性 | SKU 与 ASIN 可能一对多或多对一 |
| 财务/利润事实 | BT 销售事实 | month + SKU/ASIN | 利润率、净贡献、扣除链 | 财务确认周期可能与销售月份错位 |
| 成本/库存事实 | SKU/ASIN 主数据 | SKU 或 ASIN | 库存周转、ROIC | 库存粒度可能是 SKU，不是 ASIN |
| 广告/漏斗 | SKU/ASIN 主数据 | ASIN、campaign、keyword | 漏斗、TACoS、搜索行为 | 搜索词通常不能稳定归因到单 SKU |
| 市场竞品 ASIN | 产品属性维度 | ASIN 或人工映射 | 竞品矩阵、Top 3 产品 | 竞品属性可能需要人工标注 |
| 评论/VOC | SKU/ASIN 主数据 | ASIN | VOC 按胶体/价格/颜色等聚合 | 评论文本需要主题分类 |
| 退货事实 | BT 销售事实 | month + SKU/ASIN | 退货率、风险 SKU | 退货日期和销售日期口径可能不同 |

## 5. 优先确认顺序

优先级按“后续依赖数量”排序：

1. D002 `SKU/ASIN 主数据`
2. D003 `产品属性维度`
3. D005 `BT 销售事实`
4. D011 `市场竞品 ASIN 事实`
5. D006 `财务/利润事实`
6. D007 `成本/库存事实`
7. D008 `广告/经营漏斗`
8. D013 `退货事实`
9. D014 `评论/VOC 事实`
10. D015/D016 `合规与瓶身工艺属性`

## 6. 当前未决问题

| 问题 | 影响 |
|---|---|
| BT 内部主键到底以 SKU、ASIN 还是父 ASIN 为主 | 影响所有 join 和 Top 产品 |
| 观远 BI 与 Doris 是否使用同一套指标口径 | 影响是否以 BI 指标为准还是以源表重算 |
| 市场竞品数据来源是否能到 ASIN 级 | 影响 01b、04、05 的 Top 3 产品清单 |
| HEMA/TPO、瓶身工艺是否有结构化字段 | 影响 5.3、5.4 是否能自动化 |
| VOC 主题是否已有分类表 | 影响 06 和各细分页 VOC 的工作量 |
