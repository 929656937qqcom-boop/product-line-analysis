# Doris 表登记台账

创建日期：2026-05-14

用途：记录 v8 报告每个板块当前对应的 Doris 表。后续字段盘点、业务口径和中间表设计会基于这些表继续展开。

## 状态定义

| 状态 | 含义 |
|---|---|
| 未登记 | 还没有提供 Doris 表名 |
| 已登记 | 已提供至少一个 Doris 表名 |
| 需补充 | 表名已知但还需要补充其他关联表 |
| 废弃 | 确认不再使用该板块或该表 |

## 表登记表

| ID | 板块 / 数据对象 | Doris 表名 | 用在报告哪里 | 推荐粒度 | 状态 | 更新时间 | 备注 |
|---|---|---|---|---|---|---|---|
| D010 | 复购数据 |  | 03 | cohort/month + customer/SKU | 未登记 | 2026-05-14 12:37:11 | 可二期。<br>用户标注“暂无，先忽略”，按暂不扫描处理。 |
| D017 | Action 台账 |  | 00、07 | action item | 未登记 | 2026-05-14 | 可能是人工表。 |
| D018 | 报告结论台账 |  | 07 | section + issue | 未登记 | 2026-05-14 | 派生表。 |
| D002 | SKU/ASIN 主数据 | dim.dim_sku_product_df | 01b、04、05、06 | SKU/ASIN | 已登记 | 2026-05-14 12:41:17 | 第一优先级。所有横切维度和产品榜单依赖该对象。<br>用户提供了查询 SQL，已另存 offline/source_sql/D002_sku_asin_master.sql；登记表名归一为 dim.dim_sku_product_df。 |
| D003 | 产品属性维度 | dws_mkt_feishu_year_competition_product_data_new_df -- 和BI同学确认，该表不需要用到<br>dws.dws_pro_competition_product_sales_info_basic_df -- 这个属于产品销售表，不是属性表<br>dws_pro_competition_product_info_basic_df --这个是产品属性表，这里含品牌信息，里面有品牌字段，只有beetles是自有品牌，其他都是竞品 | 01b、04、05 | SKU/ASIN | 已登记 | 2026-05-14 | 可能需要人工标注。风险成分和瓶身工艺不能只靠标题猜。 |
| D005 | BT 销售事实 | dws_pro_competition_product_sales_info_basic_df<br>dws_pro_competition_product_info_basic_df<br>sqt_bi.profit_realtime_report_hour -- 替换用dws_profit_month_realtime_report_di | 01、02、04、05、07 | month + SKU/ASIN | 已登记 | 2026-05-14 | 需要和观远 BI 销售额对账。 |
| D006 | 财务/利润事实 | ods.ods_sqt_bi_bi_gross_margin_month_df | 01、02、04、05、07 | month + SKU/ASIN | 已登记 | 2026-05-14 12:41:17 | 利润率口径需财务确认。 |
| D007 | 成本/库存事实 | ods_sqt_bi_bi_gross_margin_month_df | 01、02、04、05 | month + SKU/ASIN | 已登记 | 2026-05-14 | ROIC 依赖库存金额。 |
| D008 | 广告/经营漏斗 | ods.ods_lingxing_day_product_performance_asin_di -- 这个是天数据，不需要用，直接用下面的月数据<br>ads_mkt_month_sid_asin_metrics_summary -- 月数据 | 02、03、04、05 | month + SKU/ASIN/campaign | 已登记 | 2026-05-14 12:39:29 | 需要确认广告口径和 SKU 归因方式。 |
| D009 | 搜索词数据 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg<br>ods.ods_pacvue_month_keyword_sov_di | 03、05.2、06 | month + keyword | 已登记 | 2026-05-14 12:39:29 | 可先只做搜索行为。 |
| D004 | 品牌映射 | dim.dim_sku_product_df<br>ods.ods_sqt_bi_bi_gross_margin_month_df<br>ads.ads_mkt_month_sid_asin_metrics_summary | 01、01b、04、05、06 | brand | 需补充 | 2026-05-14 12:41:17 | 需固定竞品品牌清单。<br>自动推断：dim.dim_sku_product_df 可能可用；命中字段/注释：brand, 品牌, sid_name, site, shop。需人工复核。<br>自动复用：ods.ods_sqt_bi_bi_gross_margin_month_df 从 D006 同步；关系=一表多用，目标匹配 80%。需人工复核。<br>自动复用：ads.ads_mkt_month_sid_asin_metrics_summary 从 D008 同步；关系=疑似放错，目标匹配 80%。需人工复核。 |
| D011 | 市场竞品 ASIN 事实 | ods.ods_lingxing_day_product_performance_asin_di | 01、01b、04、05 | month + ASIN | 需补充 | 2026-05-14 12:41:17 | 第二关键外部来源。<br>自动推断：ods.ods_lingxing_day_product_performance_asin_di 可能可用；命中字段/注释：asin, brand, rank, sales_amount。需人工复核。 |
| D012 | 市场品牌汇总 | ods.ods_lingxing_day_product_performance_asin_di<br>ads.ads_mkt_day_search_term_sales_amount_cmp_agg<br>ods.ods_pacvue_month_keyword_sov_di | 01、04、05 | month + brand + segment | 需补充 | 2026-05-14 12:37:41 | 可由 D011 汇总。<br>自动推断：ods.ods_lingxing_day_product_performance_asin_di 可能可用；命中字段/注释：brand, sales_amount, rank, 品牌。需人工复核。<br>自动复用：ads.ads_mkt_day_search_term_sales_amount_cmp_agg 从 D009 同步；关系=一表多用，目标匹配 67%。需人工复核。<br>自动复用：ods.ods_pacvue_month_keyword_sov_di 从 D009 同步；关系=一表多用，目标匹配 50%。需人工复核。 |
| D013 | 退货事实 | ods.ods_sqt_bi_bi_gross_margin_month_df | 06、04、05 | month + SKU/ASIN + reason | 需补充 | 2026-05-14 12:37:41 | 退货日期口径需确认。<br>自动推断：ods.ods_sqt_bi_bi_gross_margin_month_df 可能可用；命中字段/注释：return, returnrate, 退货。需人工复核。 |
| D014 | 评论/VOC 事实 | ods.ods_lingxing_day_product_performance_asin_di<br><br>SELECT<br>sku `msku`,<br>siteName `店铺`,<br>level `星级`,<br>evaluation `评论内容`,<br>bigType `问题大类`,<br>isQuality `是否质量问题`,<br>evaluationTime `评论时间`<br>from ods.ods_sqt_bi_review_df<br>WHERE <br>evaluationTime >= '2026-01-01'<br>order by evaluationTime desc<br>-- and level <= 3<br>-- channelFeedback = 'Review' -- 当前版本就是差评，之后再过滤<br>-- LIMIT 10 | 06、04、05 | month + SKU/ASIN + topic | 需补充 | 2026-05-14 12:37:41 | 看是否已有主题标签。<br>自动推断：ods.ods_lingxing_day_product_performance_asin_di 可能可用；命中字段/注释：review, star, comment, 评论。需人工复核。 |
| D015 | 合规/配方属性 | dws.dws_pro_competition_product_info_basic_df | 5.3、06 | SKU/ASIN | 需补充 | 2026-05-14 12:37:41 | Doris 里可能没有，需要确认。<br>自动推断：dws.dws_pro_competition_product_info_basic_df 可能可用；命中字段/注释：hema, formula。需人工复核。 |
| D016 | 瓶身工艺属性 | dws.dws_pro_competition_product_info_basic_df | 5.4、01b、04 | SKU/ASIN | 需补充 | 2026-05-14 12:37:41 | 可能来自商品属性或人工标注。<br>自动推断：dws.dws_pro_competition_product_info_basic_df 可能可用；命中字段/注释：bottle, pack, 容量。需人工复核。 |

## 后续字段盘点占位

字段盘点、样例抽取、业务口径和中间表设计会在表名确认后逐项补充。

## 变更记录

| 时间 | ID | 操作 | 变更内容 | 记录人 |
|---|---|---|---|---|
| 2026-05-14 | ALL | 创建 | 初始化 v8 数据源确认台账，全部状态为待确认 | Codex |
| 2026-05-14 12:20:00 | D002 | 归一表名 | 从用户提供 SQL 中提取 Doris 表 dim.dim_sku_product_df，并保留 SQL 离线文件 | Codex |
| 2026-05-14 12:21:00 | D009 | 登记表名 | 登记 Doris 表 ads_mkt_day_search_term_sales_amount_cmp_agg | Codex |
| 2026-05-14 12:21:00 | D002 | 登记表名 | 登记 Doris 表 dim.dim_sku_product_df | Codex |
| 2026-05-14 12:37:11 | D010 | 清理占位表名 | 用户标注“暂无，先忽略”，按暂不扫描处理。 | Codex |
| 2026-05-14 12:37:41 | D004 | 自动推断表名 | 自动推断：dim.dim_sku_product_df 可能可用；命中字段/注释：brand, 品牌, sid_name, site, shop。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D011 | 自动推断表名 | 自动推断：ods.ods_lingxing_day_product_performance_asin_di 可能可用；命中字段/注释：asin, brand, rank, sales_amount。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D012 | 自动推断表名 | 自动推断：ods.ods_lingxing_day_product_performance_asin_di 可能可用；命中字段/注释：brand, sales_amount, rank, 品牌。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D016 | 自动推断表名 | 自动推断：dws.dws_pro_competition_product_info_basic_df 可能可用；命中字段/注释：bottle, pack, 容量。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D015 | 自动推断表名 | 自动推断：dws.dws_pro_competition_product_info_basic_df 可能可用；命中字段/注释：hema, formula。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D013 | 自动推断表名 | 自动推断：ods.ods_sqt_bi_bi_gross_margin_month_df 可能可用；命中字段/注释：return, returnrate, 退货。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D014 | 自动推断表名 | 自动推断：ods.ods_lingxing_day_product_performance_asin_di 可能可用；命中字段/注释：review, star, comment, 评论。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D004 | 自动复用/迁移候选表 | 自动复用：ods.ods_sqt_bi_bi_gross_margin_month_df 从 D006 同步；关系=一表多用，目标匹配 80%。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D004 | 自动复用/迁移候选表 | 自动复用：ads.ads_mkt_month_sid_asin_metrics_summary 从 D008 同步；关系=疑似放错，目标匹配 80%。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D012 | 自动复用/迁移候选表 | 自动复用：ads.ads_mkt_day_search_term_sales_amount_cmp_agg 从 D009 同步；关系=一表多用，目标匹配 67%。需人工复核。 | Codex |
| 2026-05-14 12:37:41 | D012 | 自动复用/迁移候选表 | 自动复用：ods.ods_pacvue_month_keyword_sov_di 从 D009 同步；关系=一表多用，目标匹配 50%。需人工复核。 | Codex |
| 2026-05-14 12:41:17 | ALL | 收口自动复用规则 | 自动复用只写入本轮开始时未登记的板块；已登记板块仅在扫描报告提示一表多用或疑似错放。 | Codex |

## 后续同步格式

```text
板块 ID：D005
Doris 表名：dwd.xxx, dwd.yyy
用在报告：01、02、04、05、07
备注：
```
