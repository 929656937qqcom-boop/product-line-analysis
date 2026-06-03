# 源表访问总结

生成时间：`2026-05-14 14:03:57`

说明：基于 Doris 只读扫描结果生成。每张源表已读取表结构、字段注释和最多 10 行样例；底层关联统一按 `asin` 检查。

| 源表中文名 | Doris 表 | 用到的板块 | asin 关联 | 字段数 | 样例行 | 主要风险 |
|---|---|---|---|---:|---:|---|
| 品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | D009 搜索词数据（辅助表 44%）<br>D012 市场品牌汇总（待验证 22%） | 缺少 | 36 | 10 | 缺少 asin 关联字段 |
| 月_asin_指标汇总表 | ads.ads_mkt_month_sid_asin_metrics_summary | D004 品牌映射（待验证 12%）<br>D008 广告/经营漏斗（疑似冗余 0%） | 可用：asin | 26 | 10 | 无 |
| sku产品维度表 | dim.dim_sku_product_df | D002 SKU/ASIN 主数据（建议主表 75%）<br>D004 品牌映射（辅助表 38%） | 可用：asin | 158 | 10 | 无 |
| 市场竞品分析-标签值宽表 | dws.dws_pro_competition_product_info_basic_df | D003 产品属性维度（待验证 14%）<br>D005 BT 销售事实（辅助表 25%）<br>D015 合规/配方属性（待验证 17%）<br>D016 瓶身工艺属性（辅助表 40%） | 可用：asin | 99 | 10 | D003 存在未解析源表：dws_mkt_feishu_year_competition_product_data_new_df、D005 存在未解析源表：sqt_bi.profit_realtime_report_hour |
| 竞品数据-销量与销售额表 | dws.dws_pro_competition_product_sales_info_basic_df | D003 产品属性维度（疑似冗余 0%）<br>D005 BT 销售事实（辅助表 50%） | 可用：asin | 27 | 10 | D003 存在未解析源表：dws_mkt_feishu_year_competition_product_data_new_df、D005 存在未解析源表：sqt_bi.profit_realtime_report_hour |
| 领星-统计-产品表现-ASIN | ods.ods_lingxing_day_product_performance_asin_di | D008 广告/经营漏斗（建议主表 89%）<br>D011 市场竞品 ASIN 事实（建议主表 60%）<br>D012 市场品牌汇总（建议主表 67%）<br>D014 评论/VOC 事实（待验证 10%） | 可用：asin、parent_asin | 137 | 10 | 无 |
| 查看市场份额-关键词SOV | ods.ods_pacvue_month_keyword_sov_di | D009 搜索词数据（辅助表 56%）<br>D012 市场品牌汇总（待验证 22%） | 缺少 | 30 | 10 | 缺少 asin 关联字段 |
| 毛利月报表-by系统-财务部门-财务月报表-由财务导入 | ods.ods_sqt_bi_bi_gross_margin_month_df | D004 品牌映射（待验证 12%）<br>D006 财务/利润事实（建议主表 100%）<br>D007 成本/库存事实（辅助表 50%）<br>D013 退货事实（辅助表 50%） | 缺少 | 67 | 10 | 缺少 asin 关联字段 |
| review表 | ods.ods_sqt_bi_review_df | D014 评论/VOC 事实（待验证 10%） | 可用：asin | 43 | 10 | 无 |

## 明细

### 品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合

- Doris 表：`ads.ads_mkt_day_search_term_sales_amount_cmp_agg`
- asin 关联：缺少 asin 字段
- 字段规模：36 个字段；样例行：10 行
- 使用板块：D009 搜索词数据、D012 市场品牌汇总
- 关键维度字段：brand、brand_sales、brand_sales_share_percent、brand_sales_amount、brand_sales_amount_share_percent、oxCorgBsid、oxCdeptBsid、sales_date、brand_sales、keyword_sales、brand_sales_amount、keyword_sales_amount、status、syncTime、oxCtime、oxLtime、minDate、maxDate ...
- 主要指标字段：sales_date、brand_sales、keyword_sales、brand_sales_share_percent、brand_sales_amount、keyword_sales_amount、brand_sales_amount_share_percent、minCount、maxCount
- 风险提示：缺少 asin 关联字段

| 字段组 | 字段样例 |
|---|---|
| brand | brand: AIBRIT、AILLSA、AIMEILI<br>brand_sales: 64.00、122.00、498.00<br>brand_sales_share_percent: 0.01545、0.01594、0.00694 |
| date/month | sales_date: 2025-10-14<br>brand_sales: 64.00、122.00、498.00<br>keyword_sales: 4143.00、4016.00、9226.00 |
| keyword | searchWord: gel liner nail polish、painting gel for nail art、nail art polish<br>brand_sales: 64.00、122.00、498.00<br>keyword_sales: 4143.00、4016.00、9226.00 |

### 月_asin_指标汇总表

- Doris 表：`ads.ads_mkt_month_sid_asin_metrics_summary`
- asin 关联：可用：asin
- 字段规模：26 个字段；样例行：10 行
- 使用板块：D004 品牌映射、D008 广告/经营漏斗
- 关键维度字段：asin、brand_id、brand_name、site_id、site_name、sid、sid_name、time_day、year_month、platform_listing_status、product_status、etl_time
- 主要指标字段：country_code、country_name
- 风险提示：无

| 字段组 | 字段样例 |
|---|---|
| asin | asin: B0BQ6KDVP2、B0C2YFDK49、B0C2Y9TH1V |
| brand | brand_id: BT<br>brand_name: beetles |
| site/shop | site_id: AU、NA、UK<br>site_name: 澳洲、北美、英国<br>sid: 119、102、104 |
| date/month | time_day: 2023-01-01 00:00:00<br>year_month: 1<br>platform_listing_status: 字段删除 |

### sku产品维度表

- Doris 表：`dim.dim_sku_product_df`
- asin 关联：可用：asin
- 字段规模：158 个字段；样例行：10 行
- 使用板块：D002 SKU/ASIN 主数据、D004 品牌映射
- 关键维度字段：asin、valid、country_sku、msku、warehouse_sku、brand_id、brand_name、site_id、site_name、shop_id、shop_name_standard_short、sid、sid_name、shop_status、valid、shop_status、platform_listing_status_code、platform_listing_status_name ...
- 主要指标字段：country_code、country_name、country_sku、sales_season、first_order_time、amazon_first_order_time、first_inStock_time、outer_count、standard_carton_qty、filling_qty、total_nail_piece_qty、product_cost_usd、quoted_cost、min_po_qty、min_package_qty、cost_planning、kit_filling_qty
- 风险提示：无

| 字段组 | 字段样例 |
|---|---|
| asin | asin: B0D6976J1W、B0D2MCCM83、B0CFXMZ33K<br>valid: 0 |
| sku/msku | country_sku: AEBT-NT134AE、AEBT-CL1014AE-4、AEBT-NR001AE<br>msku: BT-NT134AE、BT-CL1014AE-4、BT-NR001AE<br>warehouse_sku: BT-NT134、BT-CL1014、BT-NR001 |
| brand | brand_id: BT<br>brand_name: beetles |
| site/shop | site_id: AE<br>site_name: 阿拉伯联合酋长国<br>shop_id: 73846847687B7E50 |
| date/month | shop_status: enable<br>platform_listing_status_code: 0、1<br>platform_listing_status_name: 停售、在售 |
| order | first_order_time: 2025-11-30 00:00:00、2025-08-18 00:00:00、2025-10-11 00:00:00<br>amazon_first_order_time: 2025-11-19 22:22:51、2025-11-30 07:12:27、2025-08-18 20:45:38 |

### 市场竞品分析-标签值宽表

- Doris 表：`dws.dws_pro_competition_product_info_basic_df`
- asin 关联：可用：asin
- 字段规模：99 个字段；样例行：10 行
- 使用板块：D003 产品属性维度、D005 BT 销售事实、D015 合规/配方属性、D016 瓶身工艺属性
- 关键维度字段：asin、brand、s_date、source_date、utility_nail_application_date、etl_time
- 主要指标字段：country_code、nail_lamp_bead_count、st_color_gel_count、st_color、color_gel_quantity、color_gel_one_color_one_impression、nail_brush_piece_count、nail_polish_quantity、eyelashes_quantity、mirror_powder_jar_count
- 风险提示：D003 存在未解析源表：dws_mkt_feishu_year_competition_product_data_new_df、D005 存在未解析源表：sqt_bi.profit_realtime_report_hour

| 字段组 | 字段样例 |
|---|---|
| asin | asin: B0BR5B9896、B0C4NZBH17、B0B8TNG4NJ |
| brand | brand: Aillsa |
| date/month | s_date: 2023-07、2023-08、2023-09<br>source_date: 功能胶 |

### 竞品数据-销量与销售额表

- Doris 表：`dws.dws_pro_competition_product_sales_info_basic_df`
- asin 关联：可用：asin
- 字段规模：27 个字段；样例行：10 行
- 使用板块：D003 产品属性维度、D005 BT 销售事实
- 关键维度字段：asin、brand、s_date、source_date
- 主要指标字段：s_date、country_code、amount_from_ghostseller、amount_from_by、sales_from_by、sales_from_ghostseller、sales_season
- 风险提示：D003 存在未解析源表：dws_mkt_feishu_year_competition_product_data_new_df、D005 存在未解析源表：sqt_bi.profit_realtime_report_hour

| 字段组 | 字段样例 |
|---|---|
| asin | asin: B09CWJVN1Z、B0B83WJ282、B0B2R8NG46 |
| brand | brand: Gelixir、Generic、Beetles Gel Polish |
| date/month | s_date: 2023-07<br>source_date: 功能胶 |

### 领星-统计-产品表现-ASIN

- Doris 表：`ods.ods_lingxing_day_product_performance_asin_di`
- asin 关联：可用：asin、parent_asin
- 字段规模：137 个字段；样例行：10 行
- 使用板块：D008 广告/经营漏斗、D011 市场竞品 ASIN 事实、D012 市场品牌汇总、D014 评论/VOC 事实
- 关键维度字段：asin、parent_asin、sku、seller_sku、brands、store、stat_date、product_create_time、month_stock_sales_ratio、out_stock_date、crawl_time、order_items、promotion_order_items、order_chain_ratio、order_yoy_ratio、predict_gross_profit、predict_gross_margin、ad_order_quantity ...
- 主要指标字段：country、volume、order_items、amount、net_amount、avg_custom_price、avg_volume、promotion_volume、promotion_order_items、promotion_amount、promotion_discount、volume_chain_ratio、amount_chain_ratio、order_chain_ratio、volume_yoy_ratio、amount_yoy_ratio、order_yoy_ratio、afn_total_inbound
- 风险提示：无

| 字段组 | 字段样例 |
|---|---|
| asin | asin: B0BX77172B、B0C331YXYM、B0C332J6JY<br>parent_asin: B0BX77172B、B09HNLGYX9、B0C5VZCXBD |
| sku/msku | sku: 30205X004MYL84X、3A02040501X002GBLYZ9、3A02040501X002CUIOST<br>seller_sku: BT-BC001USF、144RW01KIT、144pcs Iris Kit |
| site/shop | store: Risute-CA、Risute-MX、Risute-US |
| date/month | stat_date: 2025-09-01<br>product_create_time: 2025-10-30 07:40:48、2025-10-30 07:09:37、2023-04-20 12:20:13 |
| order | order_items: 0<br>promotion_order_items: 0<br>order_chain_ratio: 0.0000 |

### 查看市场份额-关键词SOV

- Doris 表：`ods.ods_pacvue_month_keyword_sov_di`
- asin 关联：缺少 asin 字段
- 字段规模：30 个字段；样例行：10 行
- 使用板块：D009 搜索词数据、D012 市场品牌汇总
- 关键维度字段：brand、start_date、end_date、crawl_time、keyword、mobile_top_search_sp_sov、mobile_rest_search_sp_sov
- 主要指标字段：sov_category、mobile_total_sov、mobile_paid_sov、mobile_sp_sov、mobile_top_search_sp_sov、mobile_rest_search_sp_sov、mobile_sb_sov、mobile_top_sb_sov、mobile_sbp_sov、mobile_top_sbp_sov、mobile_sbv_sov、mobile_top_sbv_sov、mobile_organic_sov、rank、mobile_top5_sov、mobile_top10_sov、mobile_top15_sov、mobile_top5_sp_sov
- 风险提示：缺少 asin 关联字段

| 字段组 | 字段样例 |
|---|---|
| brand | brand: MAGIC ARMOR、beetles Gel Polish、UNA GELLA |
| date/month | start_date: 2025-05-01<br>end_date: 2025-05-31<br>crawl_time: 2025-12-24 11:20:55、2025-12-24 11:20:54 |
| keyword | keyword: 3d gel nail art、3d gel nail art sculpture、3d nail gel<br>mobile_top_search_sp_sov: 0.0000、0.2712、0.0059<br>mobile_rest_search_sp_sov: 0.0000、0.0087、0.0420 |

### 毛利月报表-by系统-财务部门-财务月报表-由财务导入

- Doris 表：`ods.ods_sqt_bi_bi_gross_margin_month_df`
- asin 关联：缺少 asin 字段
- 字段规模：67 个字段；样例行：10 行
- 使用板块：D004 品牌映射、D006 财务/利润事实、D007 成本/库存事实、D013 退货事实
- 关键维度字段：sku、brand、shop、inSitePromotionFee、offSitePromotionFee、oxCtime、oxLtime、month、etl_time、adjustmentTerm、orderReplacementCount
- 主要指标字段：salesMarket、damagedCount、destroyedCount、removeCount、amazonSalesCount、orderReplacementCount、channelDeliveryCount、salesCount、salesAmount、amazonReturnSoldCount、amazonReturnNoSoldCount、returnCount、returnAmount、totalCount、salesAmountTotal、returnRate、fbaInventoryCredit、totalRevenue
- 风险提示：缺少 asin 关联字段

| 字段组 | 字段样例 |
|---|---|
| sku/msku | sku: BT-PG206US、BT-NB018JPN-TP、BT-CL589EU |
| brand | brand: BT、TP |
| site/shop | shop: beetles-US、TPNAILS-JP、beetles-DE<br>inSitePromotionFee: 2.3561、0.0000、5.7668<br>offSitePromotionFee: 0.1268、0.0000、0.0637 |
| date/month | oxCtime: 2025-03-31 19:22:07、2026-02-14 14:56:16、2026-01-13 13:57:16<br>oxLtime: 2025-03-31 19:22:07、2026-02-14 14:56:16、2026-01-13 13:57:16<br>month: 2024-05、2026-01、2025-12 |
| keyword | adjustmentTerm: 0 |
| order | orderReplacementCount: 0、2 |

### review表

- Doris 表：`ods.ods_sqt_bi_review_df`
- asin 关联：可用：asin
- 字段规模：43 个字段；样例行：10 行
- 使用板块：D014 评论/VOC 事实
- 关键维度字段：asin、sku、siteName、months、weeks、dateStart、dateEnd、evaluationTime、oxCtime、oxLtime、etl_time
- 主要指标字段：country、qty
- 风险提示：无

| 字段组 | 字段样例 |
|---|---|
| asin | asin: B0DT3PBMB6、B0BN12BGFV、B0DTTJ1JYC |
| sku/msku | sku: BT-PP005US、BT-FN098US、BT-CL1341US |
| site/shop | siteName: beetles-US、beetles-UK |
| date/month | months: 12、5、11<br>weeks: 3、5、4<br>dateStart: 2025-12-15、2024-05-20、2025-11-17 |
