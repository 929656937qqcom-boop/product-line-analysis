# 表结构扫描与板块满足度快评

生成时间：`2026-05-14 14:03:49`

说明：这是快速判断，只检查字段覆盖、注释/字段名线索和少量样例是否存在；最终业务口径后续逐步对齐。

| ID | 板块 | 源表中文名 / Doris 表 | 关联键 | 字段覆盖 | 快速判断 | 缺口提示 |
|---|---|---|---|---:|---|---|
| D002 | SKU/ASIN 主数据 | sku产品维度表<br>dim.dim_sku_product_df（建议主表 75%） | asin：可用 asin | 75% | 基本满足 | product_name、capacity |
| D003 | 产品属性维度 | 市场竞品分析-标签值宽表<br>dws.dws_pro_competition_product_info_basic_df（待验证 14%）<br>竞品数据-销量与销售额表<br>dws.dws_pro_competition_product_sales_info_basic_df（疑似冗余 0%） | asin：可用 asin<br>asin：可用 asin | 14% | 不足 | price_band、color_family、risk_combo、bottle_process_combo、color_count_band、新老品<br>未找到表：dws_mkt_feishu_year_competition_product_data_new_df |
| D004 | 品牌映射 | sku产品维度表<br>dim.dim_sku_product_df（辅助表 38%）<br>毛利月报表-by系统-财务部门-财务月报表-由财务导入<br>ods.ods_sqt_bi_bi_gross_margin_month_df（待验证 12%）<br>月_asin_指标汇总表<br>ads.ads_mkt_month_sid_asin_metrics_summary（待验证 12%） | asin：可用 asin<br>asin：缺少<br>asin：可用 asin | 25% | 不足 | brand_raw、brand_std、brand_group、Top、竞品 |
| D005 | BT 销售事实 | 竞品数据-销量与销售额表<br>dws.dws_pro_competition_product_sales_info_basic_df（辅助表 50%）<br>市场竞品分析-标签值宽表<br>dws.dws_pro_competition_product_info_basic_df（辅助表 25%） | asin：可用 asin<br>asin：可用 asin | 50% | 部分满足 | 订单数、净销售、MoM、YoY<br>未找到表：sqt_bi.profit_realtime_report_hour |
| D006 | 财务/利润事实 | 毛利月报表-by系统-财务部门-财务月报表-由财务导入<br>ods.ods_sqt_bi_bi_gross_margin_month_df（建议主表 100%） | asin：缺少 | 100% | 基本满足 |  |
| D007 | 成本/库存事实 | 毛利月报表-by系统-财务部门-财务月报表-由财务导入<br>ods.ods_sqt_bi_bi_gross_margin_month_df（辅助表 50%） | asin：缺少 | 50% | 部分满足 | 平均库存、库存金额、周转、ROIC |
| D008 | 广告/经营漏斗 | 领星-统计-产品表现-ASIN<br>ods.ods_lingxing_day_product_performance_asin_di（建议主表 89%）<br>月_asin_指标汇总表<br>ads.ads_mkt_month_sid_asin_metrics_summary（疑似冗余 0%） | asin：可用 asin、parent_asin<br>asin：可用 asin | 89% | 基本满足 | TACoS |
| D009 | 搜索词数据 | 查看市场份额-关键词SOV<br>ods.ods_pacvue_month_keyword_sov_di（辅助表 56%）<br>品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合<br>ads.ads_mkt_day_search_term_sales_amount_cmp_agg（辅助表 44%） | asin：缺少<br>asin：缺少 | 56% | 部分满足 | 搜索量、CVR、品类平均、CVR |
| D011 | 市场竞品 ASIN 事实 | 领星-统计-产品表现-ASIN<br>ods.ods_lingxing_day_product_performance_asin_di（建议主表 60%） | asin：可用 asin、parent_asin | 60% | 部分满足 | 类目、市占、图片、link |
| D012 | 市场品牌汇总 | 领星-统计-产品表现-ASIN<br>ods.ods_lingxing_day_product_performance_asin_di（建议主表 67%）<br>品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合<br>ads.ads_mkt_day_search_term_sales_amount_cmp_agg（待验证 22%）<br>查看市场份额-关键词SOV<br>ods.ods_pacvue_month_keyword_sov_di（待验证 22%） | asin：可用 asin、parent_asin<br>asin：缺少<br>asin：缺少 | 67% | 部分满足 | 销额市占、变动 |
| D013 | 退货事实 | 毛利月报表-by系统-财务部门-财务月报表-由财务导入<br>ods.ods_sqt_bi_bi_gross_margin_month_df（辅助表 50%） | asin：缺少 | 50% | 部分满足 | 退货笔数、退货原因、关联高风险 |
| D014 | 评论/VOC 事实 | 领星-统计-产品表现-ASIN<br>ods.ods_lingxing_day_product_performance_asin_di（待验证 10%）<br>review表<br>ods.ods_sqt_bi_review_df（待验证 10%） | asin：可用 asin、parent_asin<br>asin：可用 asin | 10% | 不足 | 评论文本、好评、差评、VOC、主题、主题频次、过敏、灼热 ... |
| D015 | 合规/配方属性 | 市场竞品分析-标签值宽表<br>dws.dws_pro_competition_product_info_basic_df（待验证 17%） | asin：可用 asin | 17% | 不足 | TPO、配方版本、适用市场、替换进度、合规风险 |
| D016 | 瓶身工艺属性 | 市场竞品分析-标签值宽表<br>dws.dws_pro_competition_product_info_basic_df（辅助表 40%） | asin：可用 asin | 40% | 部分满足 | 材质、包装形态、图片证据 |

## 自动推断的可复用表

| 目标 ID | 建议表 | 分数 | 命中线索 | 来源模块 |
|---|---|---:|---|---|
| D002 | dim.dim_sku_product_df | 100% | asin、sku、msku、warehouse_sku、product、品线、负责人、首单 | D002 |
| D002 | ads.ads_mkt_month_sid_asin_metrics_summary | 70% | asin、product、品线、负责人、首单、brand、site | D004 |
| D002 | ods.ods_sqt_bi_bi_gross_margin_month_df | 60% | sku、product、品线、负责人、brand、site | D004 |
| D002 | ods.ods_lingxing_day_product_performance_asin_di | 60% | asin、sku、msku、product、负责人、brand | D008 |
| D002 | ods.ods_sqt_bi_review_df | 60% | asin、sku、product、品线、负责人、site | D014 |
| D003 | dim.dim_sku_product_df | 75% | firsttype、secondtype、detailtype、category、tag、品线 | D002 |
| D003 | ods.ods_sqt_bi_review_df | 62% | firsttype、secondtype、detailtype、category、品线 | D014 |
| D003 | ods.ods_sqt_bi_bi_gross_margin_month_df | 50% | firsttype、secondtype、category、品线 | D004 |
| D003 | ads.ads_mkt_month_sid_asin_metrics_summary | 50% | firsttype、secondtype、detailtype、品线 | D004 |
| D003 | ods.ods_lingxing_day_product_performance_asin_di | 50% | category、tag、分类、listing_tags | D008 |
| D004 | dim.dim_sku_product_df | 100% | brand、品牌、sid_name、site、shop | D002 |
| D004 | ods.ods_sqt_bi_bi_gross_margin_month_df | 80% | brand、品牌、site、shop | D004 |
| D004 | ads.ads_mkt_month_sid_asin_metrics_summary | 80% | brand、品牌、sid_name、site | D004 |
| D004 | dws.dws_pro_competition_product_sales_info_basic_df | 40% | brand、品牌 | D003 |
| D004 | dws.dws_pro_competition_product_info_basic_df | 40% | brand、品牌 | D003 |
| D005 | ods.ods_lingxing_day_product_performance_asin_di | 70% | sales_amount、amount、volume、order、销售、销量、订单 | D008 |
| D005 | ods.ods_sqt_bi_bi_gross_margin_month_df | 60% | salesamount、amount、salescount、order、销售、订单 | D004 |
| D005 | dws.dws_pro_competition_product_sales_info_basic_df | 40% | amount、asp、销售、销量 | D003 |
| D005 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 40% | sales_amount、amount、销售、销量 | D009 |
| D005 | dim.dim_sku_product_df | 30% | order、销售、订单 | D002 |
| D006 | ods.ods_sqt_bi_bi_gross_margin_month_df | 80% | operatingprofit、grossprofit、profit、fee、cost、毛利、利润、费用 | D004 |
| D006 | ods.ods_lingxing_day_product_performance_asin_di | 60% | gross_margin、profit、margin、cost、毛利、利润 | D008 |
| D007 | ods.ods_sqt_bi_bi_gross_margin_month_df | 60% | inventory、fba、productunitcost、firstpass、成本、头程 | D004 |
| D007 | ods.ods_lingxing_day_product_performance_asin_di | 60% | inventory、stock、fba、available_inventory、purchase、库存 | D008 |
| D007 | dim.dim_sku_product_df | 30% | stock、fba、成本 | D002 |
| D008 | ods.ods_lingxing_day_product_performance_asin_di | 90% | impressions、clicks、spend、acos、cvr、sessions、page_views、广告 | D008 |
| D009 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 67% | keyword、searchword、关键词、搜索 | D009 |
| D009 | ods.ods_pacvue_month_keyword_sov_di | 67% | keyword、sov、关键词、搜索 | D009 |
| D011 | ods.ods_lingxing_day_product_performance_asin_di | 50% | asin、brand、rank、sales_amount | D008 |
| D011 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 38% | brand、sales_amount、keyword_sales_amount | D009 |
| D011 | dim.dim_sku_product_df | 25% | asin、brand | D002 |
| D011 | dws.dws_pro_competition_product_sales_info_basic_df | 25% | asin、brand | D003 |
| D011 | dws.dws_pro_competition_product_info_basic_df | 25% | asin、brand | D003 |
| D012 | ods.ods_lingxing_day_product_performance_asin_di | 67% | brand、sales_amount、rank、品牌 | D008 |
| D012 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 67% | brand、share、sales_amount、品牌 | D009 |
| D012 | ods.ods_pacvue_month_keyword_sov_di | 50% | brand、rank、品牌 | D009 |
| D012 | dim.dim_sku_product_df | 33% | brand、品牌 | D002 |
| D012 | dws.dws_pro_competition_product_sales_info_basic_df | 33% | brand、品牌 | D003 |
| D013 | ods.ods_sqt_bi_bi_gross_margin_month_df | 60% | return、returnrate、退货 | D004 |
| D013 | ods.ods_lingxing_day_product_performance_asin_di | 60% | return、退货、退款 | D008 |
| D014 | ods.ods_lingxing_day_product_performance_asin_di | 57% | review、star、comment、评论 | D008 |
| D014 | ods.ods_sqt_bi_review_df | 43% | review、star、星级 | D014 |
| D015 | dws.dws_pro_competition_product_info_basic_df | 33% | hema、formula | D003 |
| D016 | dws.dws_pro_competition_product_info_basic_df | 38% | bottle、pack、容量 | D003 |
| D016 | dim.dim_sku_product_df | 25% | pack、包装 | D002 |
| D017 | dim.dim_sku_product_df | 50% | owner、status | D002 |
| D017 | ads.ads_mkt_month_sid_asin_metrics_summary | 25% | status | D004 |
| D017 | ods.ods_lingxing_day_product_performance_asin_di | 25% | owner | D008 |
| D017 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 25% | status | D009 |
| D018 | ods.ods_lingxing_day_product_performance_asin_di | 20% | roi | D008 |

## 错放与一表多用判断

| 当前 ID | 表 | 当前匹配 | 更适合/可复用到 | 目标匹配 | 判断 | 命中线索 |
|---|---|---:|---|---:|---|---|
| D002 | dim.dim_sku_product_df | 100% | D004 · 品牌映射 | 100% | 一表多用 | brand、品牌、sid_name、site、shop |
| D003 | dws.dws_pro_competition_product_sales_info_basic_df | 38% | D002 · SKU/ASIN 主数据 | 62% | 一表多用 | asin、品线、brand |
| D003 | dws.dws_pro_competition_product_info_basic_df | 38% | D002 · SKU/ASIN 主数据 | 88% | 更适合其他模块 | asin、product、品线、brand |
| D004 | dim.dim_sku_product_df | 100% | D002 · SKU/ASIN 主数据 | 100% | 一表多用 | asin、sku、msku、warehouse_sku、product、品线、负责人、首单 |
| D004 | ods.ods_sqt_bi_bi_gross_margin_month_df | 80% | D006 · 财务/利润事实 | 100% | 一表多用 | operatingprofit、grossprofit、profit、fee、cost、毛利、利润、费用 |
| D004 | ads.ads_mkt_month_sid_asin_metrics_summary | 80% | D002 · SKU/ASIN 主数据 | 70% | 一表多用 | asin、product、品线、负责人、首单、brand、site |
| D005 | dws.dws_pro_competition_product_sales_info_basic_df | 50% | D002 · SKU/ASIN 主数据 | 62% | 一表多用 | asin、品线、brand |
| D005 | dws.dws_pro_competition_product_info_basic_df | 25% | D002 · SKU/ASIN 主数据 | 88% | 更适合其他模块 | asin、product、品线、brand |
| D006 | ods.ods_sqt_bi_bi_gross_margin_month_df | 100% | D004 · 品牌映射 | 80% | 一表多用 | brand、品牌、site、shop |
| D007 | ods.ods_sqt_bi_bi_gross_margin_month_df | 60% | D006 · 财务/利润事实 | 100% | 更适合其他模块 | operatingprofit、grossprofit、profit、fee、cost、毛利、利润、费用 |
| D008 | ods.ods_lingxing_day_product_performance_asin_di | 90% | D006 · 财务/利润事实 | 100% | 一表多用 | gross_margin、profit、margin、cost、毛利、利润 |
| D008 | ads.ads_mkt_month_sid_asin_metrics_summary | 0% | D004 · 品牌映射 | 80% | 疑似放错 | brand、品牌、sid_name、site |
| D009 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 67% | D012 · 市场品牌汇总 | 67% | 一表多用 | brand、share、sales_amount、品牌 |
| D009 | ods.ods_pacvue_month_keyword_sov_di | 67% | D012 · 市场品牌汇总 | 50% | 一表多用 | brand、rank、品牌 |
| D011 | ods.ods_lingxing_day_product_performance_asin_di | 60% | D006 · 财务/利润事实 | 100% | 更适合其他模块 | gross_margin、profit、margin、cost、毛利、利润 |
| D012 | ods.ods_lingxing_day_product_performance_asin_di | 67% | D006 · 财务/利润事实 | 100% | 一表多用 | gross_margin、profit、margin、cost、毛利、利润 |
| D012 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | 67% | D009 · 搜索词数据 | 67% | 一表多用 | keyword、searchword、关键词、搜索 |
| D012 | ods.ods_pacvue_month_keyword_sov_di | 50% | D009 · 搜索词数据 | 67% | 一表多用 | keyword、sov、关键词、搜索 |
| D013 | ods.ods_sqt_bi_bi_gross_margin_month_df | 60% | D006 · 财务/利润事实 | 100% | 更适合其他模块 | operatingprofit、grossprofit、profit、fee、cost、毛利、利润、费用 |
| D014 | ods.ods_lingxing_day_product_performance_asin_di | 57% | D006 · 财务/利润事实 | 100% | 更适合其他模块 | gross_margin、profit、margin、cost、毛利、利润 |
| D014 | ods.ods_sqt_bi_review_df | 43% | D002 · SKU/ASIN 主数据 | 75% | 一表多用 | asin、sku、product、品线、负责人、site |
| D015 | dws.dws_pro_competition_product_info_basic_df | 33% | D002 · SKU/ASIN 主数据 | 88% | 更适合其他模块 | asin、product、品线、brand |
| D016 | dws.dws_pro_competition_product_info_basic_df | 40% | D002 · SKU/ASIN 主数据 | 88% | 更适合其他模块 | asin、product、品线、brand |

## 明细

### D002 · SKU/ASIN 主数据

- 用在报告：01b、04、05、06
- 推荐粒度：SKU/ASIN
- 快速判断：基本满足，字段覆盖 75%
- 匹配字段：brand、sku、asin、image_url、link、launch_date
- 缺口字段：product_name、capacity

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| sku产品维度表 | dim.dim_sku_product_df | asin：可用 asin | 建议主表 | 75% | brand、sku、asin、image_url、link、launch_date | 10 |

#### sku产品维度表

- Doris 表：dim.dim_sku_product_df
- 底层关联键：asin（可用：asin）
- 字段数：158
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| channel | varchar(32) | 渠道/平台 |
| channel_cn | varchar(32) | 渠道 |
| brand_id | varchar(64) | 品牌id |
| brand_name | varchar(64) | 品牌名称 |
| site_id | varchar(64) | 站点id |
| site_name | varchar(64) | 站点名称 |
| country_code | varchar(64) | 国家简称 |
| country_name | varchar(64) | 国家名称 |
| currency_code | varchar(64) | 货币编码 |
| currency_name | varchar(64) | 货币名称 |
| currency_symbol | varchar(64) | 货币符号 |
| country_sku | varchar(64) | 国家简称+sku |
| shop_id | varchar(255) | 店铺id |
| shop_name_standard_short | varchar(64) | 店铺标准简称 |
| sid | varchar(64) | 店铺id |
| sid_name | varchar(64) | 店铺名称 |
| shop_status | varchar(50) | 店铺状态 |
| msku | varchar(64) | 平台sku |
| asin | varchar(64) | asin |
| warehouse_sku | varchar(64) | 仓库SKU |
| reference_sku | varchar(255) | 参考SKU |
| reference_materialCode | varchar(500) | 参考金蝶物料编码 |
| platform_listing_status_code | varchar(64) | 平台在售状态编码 |
| platform_listing_status_name | varchar(64) | 平台在售状态名称 |
| operation_listing_status | varchar(64) | 运营在售状态 |
| sku_operator_id | varchar(64) | SKU运营负责人id |
| sku_operator_name | varchar(64) | SKU运营负责人名称 |
| firstType | varchar(64) | 一级品线 |
| secondType | varchar(64) | 二级品线 |
| detailType | varchar(64) | 品线细分 |

### D003 · 产品属性维度

- 用在报告：01b、04、05
- 推荐粒度：SKU/ASIN
- 快速判断：不足，字段覆盖 14%
- 匹配字段：gel_type
- 缺口字段：price_band、color_family、risk_combo、bottle_process_combo、color_count_band、新老品

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 市场竞品分析-标签值宽表 | dws.dws_pro_competition_product_info_basic_df | asin：可用 asin | 待验证 | 14% | gel_type | 10 |
| 竞品数据-销量与销售额表 | dws.dws_pro_competition_product_sales_info_basic_df | asin：可用 asin | 疑似冗余 | 0% |  | 10 |

#### 竞品数据-销量与销售额表

- Doris 表：dws.dws_pro_competition_product_sales_info_basic_df
- 底层关联键：asin（可用：asin）
- 字段数：27
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| s_date | varchar(50) | 销售日期 |
| asin | varchar(50) | ASIN |
| source_date | varchar(100) | 品线-产品部分类 |
| country_code | varchar(10) | 国家 |
| first_type | varchar(100) | 一级品线 |
| second_type | varchar(100) | 二级品线 |
| detail_type | varchar(100) | 品线细分 |
| first_category | varchar(100) | 一级品类 |
| second_category | varchar(100) | 二级品类 |
| third_category | varchar(100) | 三级品类 |
| image_url | varchar(500) | 产品图片URL |
| title | varchar(500) | 产品标题 |
| brand | varchar(100) | 品牌 |
| amount_from_ghostseller | decimal(15,4) | 月销量-卖家精灵-全局 |
| amount_from_by | int | 月销量-by系统-全局 |
| sales_from_by | decimal(15,4) | 月销售额-by系统-全局 |
| sales_from_ghostseller | decimal(15,4) | 月销售额-卖家精灵-全局 |
| price_from_ghostseller | decimal(15,4) | 月均价-卖家精灵-全局 |
| price_from_ghostseller_r | decimal(15,4) | 月均价-卖家精灵-全局-日常价 |
| price_from_by_m | decimal(15,4) | member_price-BY系统-全局 |
| price_from_by_c | decimal(15,4) | coupon_price-BY系统-全局 |
| price_from_by_p | decimal(15,4) | price_from_by_price-BY系统-全局 |
| price_from_by_range | varchar(100) | price_from_by_price-BY系统-全局-范围 |
| asp_from_ghostseller | decimal(15,4) | 月ASP-卖家精灵-全局 |
| asp_from_by | decimal(15,4) | 月ASP-by系统-全局 |
| sales_season | varchar(50) | 销售季节 |
| days_listed | int | 上市天数 |

#### 市场竞品分析-标签值宽表

- Doris 表：dws.dws_pro_competition_product_info_basic_df
- 底层关联键：asin（可用：asin）
- 字段数：99
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| s_date | varchar(10) | 日期 |
| asin | varchar(50) | 商品ASIN |
| source_date | varchar(100) | 产品部品线分类 |
| country_code | varchar(100) | 国家代码 |
| first_type | varchar(100) | 一级品线 |
| second_type | varchar(100) | 二级品线 |
| detail_type | varchar(100) | 三级品线 |
| first_category | varchar(100) | 一级品类 |
| second_category | varchar(100) | 二级品类 |
| third_category | varchar(100) | 三级品类 |
| image_url | varchar(500) | 主图URL |
| title | varchar(500) | 商品标题 |
| brand | varchar(100) | 品牌 |
| nail_lamp_type | varchar(100) | 美甲灯-形态 |
| nail_lamp_price_range | varchar(500) | 美甲灯价格区间 |
| nail_lamp_bead_count | varchar(200) | 美甲灯-灯珠数量 |
| nail_lamp_is_elec | varchar(50) | 美甲灯-是否蓄电 |
| nail_lamp_included_func | varchar(200) | 美甲灯-附带功能 |
| nail_lamp_color | varchar(100) | 美甲灯-颜色 |
| st_lamp_category | varchar(100) | st-灯-大类 |
| st_morphology | varchar(100) | st-灯-形态 |
| st_color_gel_count | varchar(20) | st-色胶数 |
| st_color | varchar(100) | st-销售季节 |
| st_morphology_difference | varchar(100) | st-甲片形态 |
| st_gel_type2 | varchar(100) | st-胶体类型 |
| st_morphology_classification | varchar(100) | st-形态划分 |
| st_morphology_class | varchar(100) | st-形态 |
| st_lamp_subcategory | varchar(100) | st-灯-细分 |
| st_polish_machine_morphology | varchar(100) | st-打磨机形态 |
| st_gel_type1 | varchar(100) | st-套组类型 |

### D004 · 品牌映射

- 用在报告：01、01b、04、05、06
- 推荐粒度：brand
- 快速判断：不足，字段覆盖 25%
- 匹配字段：是否、BT
- 缺口字段：brand_raw、brand_std、brand_group、Top、竞品

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| sku产品维度表 | dim.dim_sku_product_df | asin：可用 asin | 辅助表 | 38% | 是否、BT、是否 | 10 |
| 毛利月报表-by系统-财务部门-财务月报表-由财务导入 | ods.ods_sqt_bi_bi_gross_margin_month_df | asin：缺少 | 待验证 | 12% | BT | 10 |
| 月_asin_指标汇总表 | ads.ads_mkt_month_sid_asin_metrics_summary | asin：可用 asin | 待验证 | 12% | BT | 10 |

#### sku产品维度表

- Doris 表：dim.dim_sku_product_df
- 底层关联键：asin（可用：asin）
- 字段数：158
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| channel | varchar(32) | 渠道/平台 |
| channel_cn | varchar(32) | 渠道 |
| brand_id | varchar(64) | 品牌id |
| brand_name | varchar(64) | 品牌名称 |
| site_id | varchar(64) | 站点id |
| site_name | varchar(64) | 站点名称 |
| country_code | varchar(64) | 国家简称 |
| country_name | varchar(64) | 国家名称 |
| currency_code | varchar(64) | 货币编码 |
| currency_name | varchar(64) | 货币名称 |
| currency_symbol | varchar(64) | 货币符号 |
| country_sku | varchar(64) | 国家简称+sku |
| shop_id | varchar(255) | 店铺id |
| shop_name_standard_short | varchar(64) | 店铺标准简称 |
| sid | varchar(64) | 店铺id |
| sid_name | varchar(64) | 店铺名称 |
| shop_status | varchar(50) | 店铺状态 |
| msku | varchar(64) | 平台sku |
| asin | varchar(64) | asin |
| warehouse_sku | varchar(64) | 仓库SKU |
| reference_sku | varchar(255) | 参考SKU |
| reference_materialCode | varchar(500) | 参考金蝶物料编码 |
| platform_listing_status_code | varchar(64) | 平台在售状态编码 |
| platform_listing_status_name | varchar(64) | 平台在售状态名称 |
| operation_listing_status | varchar(64) | 运营在售状态 |
| sku_operator_id | varchar(64) | SKU运营负责人id |
| sku_operator_name | varchar(64) | SKU运营负责人名称 |
| firstType | varchar(64) | 一级品线 |
| secondType | varchar(64) | 二级品线 |
| detailType | varchar(64) | 品线细分 |

#### 毛利月报表-by系统-财务部门-财务月报表-由财务导入

- Doris 表：ods.ods_sqt_bi_bi_gross_margin_month_df
- 底层关联键：asin（缺少 asin 字段）
- 字段数：67
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| id | varchar(32) |  |
| firstType | varchar(50) | 一级品线 |
| secondType | varchar(50) | 二级品线 |
| skuPersonName | varchar(50) | sku负责人 |
| brand | varchar(255) | 品牌 |
| salesMarket | varchar(255) | 销售市场 |
| shop | varchar(255) | 店铺 |
| sku | varchar(255) | sku |
| descriptions | varchar(255) | 描述 |
| damagedCount | int | 损坏数量 |
| destroyedCount | int | 销毁数量 |
| removeCount | int | 移除数量 |
| amazonSalesCount | int | 亚马逊销售数量 |
| orderReplacementCount | int | 订单换货数量 |
| channelDeliveryCount | int | 多渠道发货数量 |
| salesCount | int | 销售数量 |
| salesAmount | decimal(11,4) | 销售金额 |
| amazonReturnSoldCount | int | 亚马逊退货可售数量 |
| amazonReturnNoSoldCount | int | 亚马逊退货不可售数量 |
| returnCount | int | 退货数量 |
| returnAmount | decimal(11,4) | 退货金额 |
| totalCount | int | 数量合计 |
| salesAmountTotal | decimal(11,4) | 销售金额合计 |
| returnRate | decimal(11,4) | 退货率(%) |
| fbaInventoryCredit | decimal(11,4) | FBA inventory credit |
| shippingCredits | decimal(11,4) | shipping credits |
| giftWrapCredits | decimal(11,4) | gift wrap credits&A-to-z Guarantee claims |
| promotionalRebates | decimal(11,4) | promotional rebates |
| totalRevenue | decimal(11,4) | 收入总计 |
| sellingFees | decimal(11,4) | selling fees |

#### 月_asin_指标汇总表

- Doris 表：ads.ads_mkt_month_sid_asin_metrics_summary
- 底层关联键：asin（可用：asin）
- 字段数：26
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| time_day | datetime |  |
| year_month | varchar(255) |  |
| channel | varchar(32) | 渠道/平台 |
| brand_id | varchar(64) | 品牌id |
| brand_name | varchar(64) | 品牌名称 |
| site_id | varchar(64) | 站点id |
| site_name | varchar(64) | 站点名称 |
| country_code | varchar(64) | 国家/地区简称 |
| country_name | varchar(64) | 国家/地区名称 |
| sid | varchar(64) | 店铺id |
| sid_name | varchar(64) | 店铺名称 |
| asin | varchar(64) | asin |
| platform_listing_status | varchar(64) | 平台在售状态 |
| firstType | varchar(64) | 一级品线 |
| secondType | varchar(64) | 二级品线 |
| detailType | varchar(64) | 品线细分 |
| firstTypePrincipal_id | varchar(64) | 一级品线负责人id |
| firstTypePrincipal_name | varchar(64) | 一级品线负责人名称 |
| secondTypePrincipal_id | varchar(64) | 二级品线负责人id |
| secondTypePrincipal_name | varchar(64) | 二级品线负责人名称 |
| product_status | varchar(255) | 产品状态：首单时间90天内为新品 |
| metrics_name | varchar(255) | 指标名称 |
| metrics_code | varchar(255) | 指标编码 |
| metrics_value | decimal(38,8) | 指标值 |
| unit | varchar(255) | 单位 |
| etl_time | datetime |  |

### D005 · BT 销售事实

- 用在报告：01、02、04、05、07
- 推荐粒度：month + SKU/ASIN
- 快速判断：部分满足，字段覆盖 50%
- 匹配字段：销额、销量、GMV、ASP
- 缺口字段：订单数、净销售、MoM、YoY

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 竞品数据-销量与销售额表 | dws.dws_pro_competition_product_sales_info_basic_df | asin：可用 asin | 辅助表 | 50% | 销额、销量、GMV、ASP | 10 |
| 市场竞品分析-标签值宽表 | dws.dws_pro_competition_product_info_basic_df | asin：可用 asin | 辅助表 | 25% | 销量、ASP | 10 |

#### 竞品数据-销量与销售额表

- Doris 表：dws.dws_pro_competition_product_sales_info_basic_df
- 底层关联键：asin（可用：asin）
- 字段数：27
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| s_date | varchar(50) | 销售日期 |
| asin | varchar(50) | ASIN |
| source_date | varchar(100) | 品线-产品部分类 |
| country_code | varchar(10) | 国家 |
| first_type | varchar(100) | 一级品线 |
| second_type | varchar(100) | 二级品线 |
| detail_type | varchar(100) | 品线细分 |
| first_category | varchar(100) | 一级品类 |
| second_category | varchar(100) | 二级品类 |
| third_category | varchar(100) | 三级品类 |
| image_url | varchar(500) | 产品图片URL |
| title | varchar(500) | 产品标题 |
| brand | varchar(100) | 品牌 |
| amount_from_ghostseller | decimal(15,4) | 月销量-卖家精灵-全局 |
| amount_from_by | int | 月销量-by系统-全局 |
| sales_from_by | decimal(15,4) | 月销售额-by系统-全局 |
| sales_from_ghostseller | decimal(15,4) | 月销售额-卖家精灵-全局 |
| price_from_ghostseller | decimal(15,4) | 月均价-卖家精灵-全局 |
| price_from_ghostseller_r | decimal(15,4) | 月均价-卖家精灵-全局-日常价 |
| price_from_by_m | decimal(15,4) | member_price-BY系统-全局 |
| price_from_by_c | decimal(15,4) | coupon_price-BY系统-全局 |
| price_from_by_p | decimal(15,4) | price_from_by_price-BY系统-全局 |
| price_from_by_range | varchar(100) | price_from_by_price-BY系统-全局-范围 |
| asp_from_ghostseller | decimal(15,4) | 月ASP-卖家精灵-全局 |
| asp_from_by | decimal(15,4) | 月ASP-by系统-全局 |
| sales_season | varchar(50) | 销售季节 |
| days_listed | int | 上市天数 |

#### 市场竞品分析-标签值宽表

- Doris 表：dws.dws_pro_competition_product_info_basic_df
- 底层关联键：asin（可用：asin）
- 字段数：99
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| s_date | varchar(10) | 日期 |
| asin | varchar(50) | 商品ASIN |
| source_date | varchar(100) | 产品部品线分类 |
| country_code | varchar(100) | 国家代码 |
| first_type | varchar(100) | 一级品线 |
| second_type | varchar(100) | 二级品线 |
| detail_type | varchar(100) | 三级品线 |
| first_category | varchar(100) | 一级品类 |
| second_category | varchar(100) | 二级品类 |
| third_category | varchar(100) | 三级品类 |
| image_url | varchar(500) | 主图URL |
| title | varchar(500) | 商品标题 |
| brand | varchar(100) | 品牌 |
| nail_lamp_type | varchar(100) | 美甲灯-形态 |
| nail_lamp_price_range | varchar(500) | 美甲灯价格区间 |
| nail_lamp_bead_count | varchar(200) | 美甲灯-灯珠数量 |
| nail_lamp_is_elec | varchar(50) | 美甲灯-是否蓄电 |
| nail_lamp_included_func | varchar(200) | 美甲灯-附带功能 |
| nail_lamp_color | varchar(100) | 美甲灯-颜色 |
| st_lamp_category | varchar(100) | st-灯-大类 |
| st_morphology | varchar(100) | st-灯-形态 |
| st_color_gel_count | varchar(20) | st-色胶数 |
| st_color | varchar(100) | st-销售季节 |
| st_morphology_difference | varchar(100) | st-甲片形态 |
| st_gel_type2 | varchar(100) | st-胶体类型 |
| st_morphology_classification | varchar(100) | st-形态划分 |
| st_morphology_class | varchar(100) | st-形态 |
| st_lamp_subcategory | varchar(100) | st-灯-细分 |
| st_polish_machine_morphology | varchar(100) | st-打磨机形态 |
| st_gel_type1 | varchar(100) | st-套组类型 |

### D006 · 财务/利润事实

- 用在报告：01、02、04、05、07
- 推荐粒度：month + SKU/ASIN
- 快速判断：基本满足，字段覆盖 100%
- 匹配字段：毛利、利润率、运营渠道利润率、净贡献、扣除链项目
- 缺口字段：无

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 毛利月报表-by系统-财务部门-财务月报表-由财务导入 | ods.ods_sqt_bi_bi_gross_margin_month_df | asin：缺少 | 建议主表 | 100% | 毛利、利润率、运营渠道利润率、净贡献、扣除链项目 | 10 |

#### 毛利月报表-by系统-财务部门-财务月报表-由财务导入

- Doris 表：ods.ods_sqt_bi_bi_gross_margin_month_df
- 底层关联键：asin（缺少 asin 字段）
- 字段数：67
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| id | varchar(32) |  |
| firstType | varchar(50) | 一级品线 |
| secondType | varchar(50) | 二级品线 |
| skuPersonName | varchar(50) | sku负责人 |
| brand | varchar(255) | 品牌 |
| salesMarket | varchar(255) | 销售市场 |
| shop | varchar(255) | 店铺 |
| sku | varchar(255) | sku |
| descriptions | varchar(255) | 描述 |
| damagedCount | int | 损坏数量 |
| destroyedCount | int | 销毁数量 |
| removeCount | int | 移除数量 |
| amazonSalesCount | int | 亚马逊销售数量 |
| orderReplacementCount | int | 订单换货数量 |
| channelDeliveryCount | int | 多渠道发货数量 |
| salesCount | int | 销售数量 |
| salesAmount | decimal(11,4) | 销售金额 |
| amazonReturnSoldCount | int | 亚马逊退货可售数量 |
| amazonReturnNoSoldCount | int | 亚马逊退货不可售数量 |
| returnCount | int | 退货数量 |
| returnAmount | decimal(11,4) | 退货金额 |
| totalCount | int | 数量合计 |
| salesAmountTotal | decimal(11,4) | 销售金额合计 |
| returnRate | decimal(11,4) | 退货率(%) |
| fbaInventoryCredit | decimal(11,4) | FBA inventory credit |
| shippingCredits | decimal(11,4) | shipping credits |
| giftWrapCredits | decimal(11,4) | gift wrap credits&A-to-z Guarantee claims |
| promotionalRebates | decimal(11,4) | promotional rebates |
| totalRevenue | decimal(11,4) | 收入总计 |
| sellingFees | decimal(11,4) | selling fees |

### D007 · 成本/库存事实

- 用在报告：01、02、04、05
- 推荐粒度：month + SKU/ASIN
- 快速判断：部分满足，字段覆盖 50%
- 匹配字段：采购、头程、物流、FBA
- 缺口字段：平均库存、库存金额、周转、ROIC

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 毛利月报表-by系统-财务部门-财务月报表-由财务导入 | ods.ods_sqt_bi_bi_gross_margin_month_df | asin：缺少 | 辅助表 | 50% | 采购、头程、物流、FBA | 10 |

#### 毛利月报表-by系统-财务部门-财务月报表-由财务导入

- Doris 表：ods.ods_sqt_bi_bi_gross_margin_month_df
- 底层关联键：asin（缺少 asin 字段）
- 字段数：67
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| id | varchar(32) |  |
| firstType | varchar(50) | 一级品线 |
| secondType | varchar(50) | 二级品线 |
| skuPersonName | varchar(50) | sku负责人 |
| brand | varchar(255) | 品牌 |
| salesMarket | varchar(255) | 销售市场 |
| shop | varchar(255) | 店铺 |
| sku | varchar(255) | sku |
| descriptions | varchar(255) | 描述 |
| damagedCount | int | 损坏数量 |
| destroyedCount | int | 销毁数量 |
| removeCount | int | 移除数量 |
| amazonSalesCount | int | 亚马逊销售数量 |
| orderReplacementCount | int | 订单换货数量 |
| channelDeliveryCount | int | 多渠道发货数量 |
| salesCount | int | 销售数量 |
| salesAmount | decimal(11,4) | 销售金额 |
| amazonReturnSoldCount | int | 亚马逊退货可售数量 |
| amazonReturnNoSoldCount | int | 亚马逊退货不可售数量 |
| returnCount | int | 退货数量 |
| returnAmount | decimal(11,4) | 退货金额 |
| totalCount | int | 数量合计 |
| salesAmountTotal | decimal(11,4) | 销售金额合计 |
| returnRate | decimal(11,4) | 退货率(%) |
| fbaInventoryCredit | decimal(11,4) | FBA inventory credit |
| shippingCredits | decimal(11,4) | shipping credits |
| giftWrapCredits | decimal(11,4) | gift wrap credits&A-to-z Guarantee claims |
| promotionalRebates | decimal(11,4) | promotional rebates |
| totalRevenue | decimal(11,4) | 收入总计 |
| sellingFees | decimal(11,4) | selling fees |

### D008 · 广告/经营漏斗

- 用在报告：02、03、04、05
- 推荐粒度：month + SKU/ASIN/campaign
- 快速判断：基本满足，字段覆盖 89%
- 匹配字段：曝光、点击、CTR、CVR、广告费、ACoS、订单、净贡献
- 缺口字段：TACoS

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 领星-统计-产品表现-ASIN | ods.ods_lingxing_day_product_performance_asin_di | asin：可用 asin、parent_asin | 建议主表 | 89% | 曝光、点击、CTR、CVR、广告费、ACoS、订单、净贡献 | 10 |
| 月_asin_指标汇总表 | ads.ads_mkt_month_sid_asin_metrics_summary | asin：可用 asin | 疑似冗余 | 0% |  | 10 |

#### 领星-统计-产品表现-ASIN

- Doris 表：ods.ods_lingxing_day_product_performance_asin_di
- 底层关联键：asin（可用：asin、parent_asin）
- 字段数：137
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| stat_date | date | 日期 |
| adv_type | varchar(32) | 广告类型 |
| store | varchar(64) | 店铺 |
| country | varchar(32) | 国家 |
| asin | varchar(32) | ASIN |
| parent_asin | varchar(32) | 父ASIN |
| sku | varchar(64) | SKU |
| seller_sku | varchar(64) | MSKU |
| spu | varchar(64) | SPU |
| product_name | varchar(255) | 品名 |
| item_name | varchar(1000) | 标题 |
| style_name | varchar(500) | 款名 |
| model | varchar(500) | 型号 |
| brands | varchar(500) | 品牌 |
| category_level_1 | varchar(128) | 一级分类 |
| category_level_2 | varchar(128) | 二级分类 |
| category_level_3 | varchar(128) | 三级分类 |
| listing_tags | text | listing标签 |
| auto_tags | text | 自动标签 |
| owner | varchar(64) | 负责人 |
| developer_names | text | 开发人 |
| product_create_time | datetime | 创建时间 |
| volume | int | 销量 |
| order_items | int | 订单量 |
| amount | decimal(10,2) | 销售额 |
| net_amount | decimal(10,2) | 净销售额 |
| sale_price_total | decimal(10,2) | 售价(总价) |
| avg_custom_price | decimal(10,2) | 销售均价 |
| avg_volume | int | 平均销量 |
| promotion_volume | int | 促销销量 |

#### 月_asin_指标汇总表

- Doris 表：ads.ads_mkt_month_sid_asin_metrics_summary
- 底层关联键：asin（可用：asin）
- 字段数：26
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| time_day | datetime |  |
| year_month | varchar(255) |  |
| channel | varchar(32) | 渠道/平台 |
| brand_id | varchar(64) | 品牌id |
| brand_name | varchar(64) | 品牌名称 |
| site_id | varchar(64) | 站点id |
| site_name | varchar(64) | 站点名称 |
| country_code | varchar(64) | 国家/地区简称 |
| country_name | varchar(64) | 国家/地区名称 |
| sid | varchar(64) | 店铺id |
| sid_name | varchar(64) | 店铺名称 |
| asin | varchar(64) | asin |
| platform_listing_status | varchar(64) | 平台在售状态 |
| firstType | varchar(64) | 一级品线 |
| secondType | varchar(64) | 二级品线 |
| detailType | varchar(64) | 品线细分 |
| firstTypePrincipal_id | varchar(64) | 一级品线负责人id |
| firstTypePrincipal_name | varchar(64) | 一级品线负责人名称 |
| secondTypePrincipal_id | varchar(64) | 二级品线负责人id |
| secondTypePrincipal_name | varchar(64) | 二级品线负责人名称 |
| product_status | varchar(255) | 产品状态：首单时间90天内为新品 |
| metrics_name | varchar(255) | 指标名称 |
| metrics_code | varchar(255) | 指标编码 |
| metrics_value | decimal(38,8) | 指标值 |
| unit | varchar(255) | 单位 |
| etl_time | datetime |  |

### D009 · 搜索词数据

- 用在报告：03、05.2、06
- 推荐粒度：month + keyword
- 快速判断：部分满足，字段覆盖 56%
- 匹配字段：品牌词、品类词、SOV、BT、机会词
- 缺口字段：搜索量、CVR、品类平均、CVR

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 查看市场份额-关键词SOV | ods.ods_pacvue_month_keyword_sov_di | asin：缺少 | 辅助表 | 56% | 品牌词、品类词、SOV、BT、机会词 | 10 |
| 品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | asin：缺少 | 辅助表 | 44% | 品牌词、品类词、BT、机会词 | 10 |

#### 品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合

- Doris 表：ads.ads_mkt_day_search_term_sales_amount_cmp_agg
- 底层关联键：asin（缺少 asin 字段）
- 字段数：36
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| sales_date | date | 销售日期 |
| brand | varchar(255) | 品牌 |
| searchWord | varchar(255) | 搜索关键词 |
| brand_sales | decimal(20,2) | 品牌在对应关键词和日期下的销量 |
| keyword_sales | decimal(20,2) | 该关键词在对应日期的总销量 |
| brand_sales_share_percent | decimal(10,5) | 品牌销量占关键词总销量的比重 |
| brand_sales_amount | decimal(20,2) | 品牌在对应关键词和日期下的销售额 |
| keyword_sales_amount | decimal(20,2) | 该关键词在对应日期的总销售额 |
| brand_sales_amount_share_percent | decimal(10,5) | 品牌销售额占关键词总销售额的比重 |
| oneTag | varchar(255) | 一级标签 |
| twoTag | varchar(255) | 二级标签 |
| threeTag | varchar(255) | 三级标签 |
| fourTag | varchar(255) | 四级标签 |
| fiveTag | varchar(255) | 五级标签 |
| sixTag | varchar(255) | 六级标签 |
| chargePerson | varchar(255) | 负责人 |
| status | varchar(50) | 状态 |
| syncTime | datetime | 同步时间 |
| oxCtime | datetime | 创建时间 |
| oxLtime | datetime | 最后修改时间 |
| oxCuname | varchar(255) | 创建人姓名 |
| oxCuid | varchar(255) | 创建人ID |
| oxLuid | varchar(255) | 最后修改人ID |
| oxLuname | varchar(255) | 最后修改人姓名 |
| deleted | tinyint |  |
| oxCorgId | varchar(255) |  |
| oxCorgBsid | varchar(255) |  |
| oxCdeptId | varchar(255) |  |
| oxCdeptBsid | varchar(255) |  |
| oxCorgName | varchar(255) |  |

#### 查看市场份额-关键词SOV

- Doris 表：ods.ods_pacvue_month_keyword_sov_di
- 底层关联键：asin（缺少 asin 字段）
- 字段数：30
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| start_date | date | 开始时间 |
| end_date | date | 结束时间 |
| keyword | varchar(500) | 关键词 |
| sov_category | varchar(200) | sov类别 |
| market | varchar(200) | 市场 |
| brand | varchar(100) | 品牌 |
| mobile_total_sov | decimal(9,4) | 移动端总体市场份额 |
| mobile_paid_sov | decimal(9,4) | 移动端广告位市场份额 |
| mobile_sp_sov | decimal(9,4) | 移动端SP市场份额 |
| mobile_top_search_sp_sov | decimal(9,4) | 移动端顶部搜索SOV |
| mobile_rest_search_sp_sov | decimal(9,4) | 移动端其余位置搜索SOV |
| mobile_sb_sov | decimal(9,4) | 移动端SB市场份额 |
| mobile_top_sb_sov | decimal(9,4) | 移动端顶部SB SOV |
| mobile_sbp_sov | decimal(9,4) | 移动端SBP SOV |
| mobile_top_sbp_sov | decimal(9,4) | 移动端顶部SBP SOV |
| mobile_sbv_sov | decimal(9,4) | 移动端SBV SOV |
| mobile_top_sbv_sov | decimal(9,4) | 移动端顶部SBV SOV |
| mobile_ads_frequency | decimal(9,4) | 移动端广告频率 |
| mobile_organic_sov | decimal(9,4) | 移动端自然位市场份额 |
| rank | int | 排名 |
| mobile_top5_sov | decimal(9,4) | 移动端前5名产品的SOV |
| mobile_top10_sov | decimal(9,4) | 移动端前10名产品的SOV |
| mobile_top15_sov | decimal(9,4) | 移动端前15名产品的SOV |
| mobile_top5_sp_sov | decimal(9,4) | 移动端前5名SP SOV |
| mobile_top10_sp_sov | decimal(9,4) | 移动端前10名SP SOV |
| mobile_top15_sp_sov | decimal(9,4) | 移动端前15名SP SOV |
| mobile_top5_organic_sov | decimal(9,4) | 移动端排名前5的自然SOV |
| mobile_top10_organic_sov | decimal(9,4) | 移动端排名前10的自然SOV |
| mobile_top15_organic_sov | decimal(9,4) | 移动端排名前15的自然SOV |
| crawl_time | datetime | 抓取时间 |

### D011 · 市场竞品 ASIN 事实

- 用在报告：01、01b、04、05
- 推荐粒度：month + ASIN
- 快速判断：部分满足，字段覆盖 60%
- 匹配字段：品牌、销额、销量、ASP、排名、YoY
- 缺口字段：类目、市占、图片、link

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 领星-统计-产品表现-ASIN | ods.ods_lingxing_day_product_performance_asin_di | asin：可用 asin、parent_asin | 建议主表 | 60% | 品牌、销额、销量、ASP、排名、YoY | 10 |

#### 领星-统计-产品表现-ASIN

- Doris 表：ods.ods_lingxing_day_product_performance_asin_di
- 底层关联键：asin（可用：asin、parent_asin）
- 字段数：137
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| stat_date | date | 日期 |
| adv_type | varchar(32) | 广告类型 |
| store | varchar(64) | 店铺 |
| country | varchar(32) | 国家 |
| asin | varchar(32) | ASIN |
| parent_asin | varchar(32) | 父ASIN |
| sku | varchar(64) | SKU |
| seller_sku | varchar(64) | MSKU |
| spu | varchar(64) | SPU |
| product_name | varchar(255) | 品名 |
| item_name | varchar(1000) | 标题 |
| style_name | varchar(500) | 款名 |
| model | varchar(500) | 型号 |
| brands | varchar(500) | 品牌 |
| category_level_1 | varchar(128) | 一级分类 |
| category_level_2 | varchar(128) | 二级分类 |
| category_level_3 | varchar(128) | 三级分类 |
| listing_tags | text | listing标签 |
| auto_tags | text | 自动标签 |
| owner | varchar(64) | 负责人 |
| developer_names | text | 开发人 |
| product_create_time | datetime | 创建时间 |
| volume | int | 销量 |
| order_items | int | 订单量 |
| amount | decimal(10,2) | 销售额 |
| net_amount | decimal(10,2) | 净销售额 |
| sale_price_total | decimal(10,2) | 售价(总价) |
| avg_custom_price | decimal(10,2) | 销售均价 |
| avg_volume | int | 平均销量 |
| promotion_volume | int | 促销销量 |

### D012 · 市场品牌汇总

- 用在报告：01、04、05
- 推荐粒度：month + brand + segment
- 快速判断：部分满足，字段覆盖 67%
- 匹配字段：销量、YoY、销额、ASP、Top、排名
- 缺口字段：销额市占、变动

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 领星-统计-产品表现-ASIN | ods.ods_lingxing_day_product_performance_asin_di | asin：可用 asin、parent_asin | 建议主表 | 67% | 销量、YoY、销额、YoY、ASP、排名 | 10 |
| 品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合 | ads.ads_mkt_day_search_term_sales_amount_cmp_agg | asin：缺少 | 待验证 | 22% | 销量、销额 | 10 |
| 查看市场份额-关键词SOV | ods.ods_pacvue_month_keyword_sov_di | asin：缺少 | 待验证 | 22% | Top、排名 | 10 |

#### 领星-统计-产品表现-ASIN

- Doris 表：ods.ods_lingxing_day_product_performance_asin_di
- 底层关联键：asin（可用：asin、parent_asin）
- 字段数：137
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| stat_date | date | 日期 |
| adv_type | varchar(32) | 广告类型 |
| store | varchar(64) | 店铺 |
| country | varchar(32) | 国家 |
| asin | varchar(32) | ASIN |
| parent_asin | varchar(32) | 父ASIN |
| sku | varchar(64) | SKU |
| seller_sku | varchar(64) | MSKU |
| spu | varchar(64) | SPU |
| product_name | varchar(255) | 品名 |
| item_name | varchar(1000) | 标题 |
| style_name | varchar(500) | 款名 |
| model | varchar(500) | 型号 |
| brands | varchar(500) | 品牌 |
| category_level_1 | varchar(128) | 一级分类 |
| category_level_2 | varchar(128) | 二级分类 |
| category_level_3 | varchar(128) | 三级分类 |
| listing_tags | text | listing标签 |
| auto_tags | text | 自动标签 |
| owner | varchar(64) | 负责人 |
| developer_names | text | 开发人 |
| product_create_time | datetime | 创建时间 |
| volume | int | 销量 |
| order_items | int | 订单量 |
| amount | decimal(10,2) | 销售额 |
| net_amount | decimal(10,2) | 净销售额 |
| sale_price_total | decimal(10,2) | 售价(总价) |
| avg_custom_price | decimal(10,2) | 销售均价 |
| avg_volume | int | 平均销量 |
| promotion_volume | int | 促销销量 |

#### 品牌搜索词销售分析表-基于ads_mkt_day_search_term_sales_amount_cmp的聚合分析结果,brand和搜索词聚合

- Doris 表：ads.ads_mkt_day_search_term_sales_amount_cmp_agg
- 底层关联键：asin（缺少 asin 字段）
- 字段数：36
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| sales_date | date | 销售日期 |
| brand | varchar(255) | 品牌 |
| searchWord | varchar(255) | 搜索关键词 |
| brand_sales | decimal(20,2) | 品牌在对应关键词和日期下的销量 |
| keyword_sales | decimal(20,2) | 该关键词在对应日期的总销量 |
| brand_sales_share_percent | decimal(10,5) | 品牌销量占关键词总销量的比重 |
| brand_sales_amount | decimal(20,2) | 品牌在对应关键词和日期下的销售额 |
| keyword_sales_amount | decimal(20,2) | 该关键词在对应日期的总销售额 |
| brand_sales_amount_share_percent | decimal(10,5) | 品牌销售额占关键词总销售额的比重 |
| oneTag | varchar(255) | 一级标签 |
| twoTag | varchar(255) | 二级标签 |
| threeTag | varchar(255) | 三级标签 |
| fourTag | varchar(255) | 四级标签 |
| fiveTag | varchar(255) | 五级标签 |
| sixTag | varchar(255) | 六级标签 |
| chargePerson | varchar(255) | 负责人 |
| status | varchar(50) | 状态 |
| syncTime | datetime | 同步时间 |
| oxCtime | datetime | 创建时间 |
| oxLtime | datetime | 最后修改时间 |
| oxCuname | varchar(255) | 创建人姓名 |
| oxCuid | varchar(255) | 创建人ID |
| oxLuid | varchar(255) | 最后修改人ID |
| oxLuname | varchar(255) | 最后修改人姓名 |
| deleted | tinyint |  |
| oxCorgId | varchar(255) |  |
| oxCorgBsid | varchar(255) |  |
| oxCdeptId | varchar(255) |  |
| oxCdeptBsid | varchar(255) |  |
| oxCorgName | varchar(255) |  |

#### 查看市场份额-关键词SOV

- Doris 表：ods.ods_pacvue_month_keyword_sov_di
- 底层关联键：asin（缺少 asin 字段）
- 字段数：30
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| start_date | date | 开始时间 |
| end_date | date | 结束时间 |
| keyword | varchar(500) | 关键词 |
| sov_category | varchar(200) | sov类别 |
| market | varchar(200) | 市场 |
| brand | varchar(100) | 品牌 |
| mobile_total_sov | decimal(9,4) | 移动端总体市场份额 |
| mobile_paid_sov | decimal(9,4) | 移动端广告位市场份额 |
| mobile_sp_sov | decimal(9,4) | 移动端SP市场份额 |
| mobile_top_search_sp_sov | decimal(9,4) | 移动端顶部搜索SOV |
| mobile_rest_search_sp_sov | decimal(9,4) | 移动端其余位置搜索SOV |
| mobile_sb_sov | decimal(9,4) | 移动端SB市场份额 |
| mobile_top_sb_sov | decimal(9,4) | 移动端顶部SB SOV |
| mobile_sbp_sov | decimal(9,4) | 移动端SBP SOV |
| mobile_top_sbp_sov | decimal(9,4) | 移动端顶部SBP SOV |
| mobile_sbv_sov | decimal(9,4) | 移动端SBV SOV |
| mobile_top_sbv_sov | decimal(9,4) | 移动端顶部SBV SOV |
| mobile_ads_frequency | decimal(9,4) | 移动端广告频率 |
| mobile_organic_sov | decimal(9,4) | 移动端自然位市场份额 |
| rank | int | 排名 |
| mobile_top5_sov | decimal(9,4) | 移动端前5名产品的SOV |
| mobile_top10_sov | decimal(9,4) | 移动端前10名产品的SOV |
| mobile_top15_sov | decimal(9,4) | 移动端前15名产品的SOV |
| mobile_top5_sp_sov | decimal(9,4) | 移动端前5名SP SOV |
| mobile_top10_sp_sov | decimal(9,4) | 移动端前10名SP SOV |
| mobile_top15_sp_sov | decimal(9,4) | 移动端前15名SP SOV |
| mobile_top5_organic_sov | decimal(9,4) | 移动端排名前5的自然SOV |
| mobile_top10_organic_sov | decimal(9,4) | 移动端排名前10的自然SOV |
| mobile_top15_organic_sov | decimal(9,4) | 移动端排名前15的自然SOV |
| crawl_time | datetime | 抓取时间 |

### D013 · 退货事实

- 用在报告：06、04、05
- 推荐粒度：month + SKU/ASIN + reason
- 快速判断：部分满足，字段覆盖 50%
- 匹配字段：退货金额、退货率、SKU
- 缺口字段：退货笔数、退货原因、关联高风险

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 毛利月报表-by系统-财务部门-财务月报表-由财务导入 | ods.ods_sqt_bi_bi_gross_margin_month_df | asin：缺少 | 辅助表 | 50% | 退货金额、退货率、SKU | 10 |

#### 毛利月报表-by系统-财务部门-财务月报表-由财务导入

- Doris 表：ods.ods_sqt_bi_bi_gross_margin_month_df
- 底层关联键：asin（缺少 asin 字段）
- 字段数：67
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| id | varchar(32) |  |
| firstType | varchar(50) | 一级品线 |
| secondType | varchar(50) | 二级品线 |
| skuPersonName | varchar(50) | sku负责人 |
| brand | varchar(255) | 品牌 |
| salesMarket | varchar(255) | 销售市场 |
| shop | varchar(255) | 店铺 |
| sku | varchar(255) | sku |
| descriptions | varchar(255) | 描述 |
| damagedCount | int | 损坏数量 |
| destroyedCount | int | 销毁数量 |
| removeCount | int | 移除数量 |
| amazonSalesCount | int | 亚马逊销售数量 |
| orderReplacementCount | int | 订单换货数量 |
| channelDeliveryCount | int | 多渠道发货数量 |
| salesCount | int | 销售数量 |
| salesAmount | decimal(11,4) | 销售金额 |
| amazonReturnSoldCount | int | 亚马逊退货可售数量 |
| amazonReturnNoSoldCount | int | 亚马逊退货不可售数量 |
| returnCount | int | 退货数量 |
| returnAmount | decimal(11,4) | 退货金额 |
| totalCount | int | 数量合计 |
| salesAmountTotal | decimal(11,4) | 销售金额合计 |
| returnRate | decimal(11,4) | 退货率(%) |
| fbaInventoryCredit | decimal(11,4) | FBA inventory credit |
| shippingCredits | decimal(11,4) | shipping credits |
| giftWrapCredits | decimal(11,4) | gift wrap credits&A-to-z Guarantee claims |
| promotionalRebates | decimal(11,4) | promotional rebates |
| totalRevenue | decimal(11,4) | 收入总计 |
| sellingFees | decimal(11,4) | selling fees |

### D014 · 评论/VOC 事实

- 用在报告：06、04、05
- 推荐粒度：month + SKU/ASIN + topic
- 快速判断：不足，字段覆盖 10%
- 匹配字段：星级
- 缺口字段：评论文本、好评、差评、VOC、主题、主题频次、过敏、灼热、固化问题

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 领星-统计-产品表现-ASIN | ods.ods_lingxing_day_product_performance_asin_di | asin：可用 asin、parent_asin | 待验证 | 10% | 星级 | 10 |
| review表 | ods.ods_sqt_bi_review_df | asin：可用 asin | 待验证 | 10% | 星级 | 10 |

#### 领星-统计-产品表现-ASIN

- Doris 表：ods.ods_lingxing_day_product_performance_asin_di
- 底层关联键：asin（可用：asin、parent_asin）
- 字段数：137
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| stat_date | date | 日期 |
| adv_type | varchar(32) | 广告类型 |
| store | varchar(64) | 店铺 |
| country | varchar(32) | 国家 |
| asin | varchar(32) | ASIN |
| parent_asin | varchar(32) | 父ASIN |
| sku | varchar(64) | SKU |
| seller_sku | varchar(64) | MSKU |
| spu | varchar(64) | SPU |
| product_name | varchar(255) | 品名 |
| item_name | varchar(1000) | 标题 |
| style_name | varchar(500) | 款名 |
| model | varchar(500) | 型号 |
| brands | varchar(500) | 品牌 |
| category_level_1 | varchar(128) | 一级分类 |
| category_level_2 | varchar(128) | 二级分类 |
| category_level_3 | varchar(128) | 三级分类 |
| listing_tags | text | listing标签 |
| auto_tags | text | 自动标签 |
| owner | varchar(64) | 负责人 |
| developer_names | text | 开发人 |
| product_create_time | datetime | 创建时间 |
| volume | int | 销量 |
| order_items | int | 订单量 |
| amount | decimal(10,2) | 销售额 |
| net_amount | decimal(10,2) | 净销售额 |
| sale_price_total | decimal(10,2) | 售价(总价) |
| avg_custom_price | decimal(10,2) | 销售均价 |
| avg_volume | int | 平均销量 |
| promotion_volume | int | 促销销量 |

#### review表

- Doris 表：ods.ods_sqt_bi_review_df
- 底层关联键：asin（可用：asin）
- 字段数：43
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| id | varchar(32) | ID |
| years | int | 年 |
| months | int | 月 |
| weeks | int | 周 |
| dateStart | date | 日期范围开始 |
| dateEnd | date | 日期范围结束 |
| country | varchar(32) | 国家 |
| siteName | varchar(32) | 店铺 |
| asin | varchar(64) | asin |
| sku | varchar(64) | sku |
| firstType | varchar(64) | 一级品线 |
| secondType | varchar(64) | 二级品线 |
| detailType | varchar(64) | 品线细分 |
| skuPrincipal | varchar(64) | SKU负责人 |
| level | varchar(64) | 星级 |
| productTitle | varchar(640) | 商品标题 |
| reviewTitle | varchar(255) | Review标题 |
| customer | varchar(640) | 买家信息 |
| evaluationTime | varchar(32) | 评价时间 |
| evaluation | text | 评价内容 |
| evaluationUrl | varchar(640) | 评价链接 |
| evaluationPictureUrl | varchar(1280) | 评价图片/视频链接 |
| qty | int | 数量 |
| bigType | varchar(255) | 问题大类 |
| smallType | varchar(255) | 问题小类 |
| isQuality | varchar(32) | 是否质量问题 |
| fileName | varchar(255) | 文件名 |
| oxCtime | datetime | 创建时间 |
| oxCuname | varchar(32) | 创建人 |
| oxCuid | varchar(32) | 创建人ID |

### D015 · 合规/配方属性

- 用在报告：5.3、06
- 推荐粒度：SKU/ASIN
- 快速判断：不足，字段覆盖 17%
- 匹配字段：HEMA
- 缺口字段：TPO、配方版本、适用市场、替换进度、合规风险

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 市场竞品分析-标签值宽表 | dws.dws_pro_competition_product_info_basic_df | asin：可用 asin | 待验证 | 17% | HEMA | 10 |

#### 市场竞品分析-标签值宽表

- Doris 表：dws.dws_pro_competition_product_info_basic_df
- 底层关联键：asin（可用：asin）
- 字段数：99
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| s_date | varchar(10) | 日期 |
| asin | varchar(50) | 商品ASIN |
| source_date | varchar(100) | 产品部品线分类 |
| country_code | varchar(100) | 国家代码 |
| first_type | varchar(100) | 一级品线 |
| second_type | varchar(100) | 二级品线 |
| detail_type | varchar(100) | 三级品线 |
| first_category | varchar(100) | 一级品类 |
| second_category | varchar(100) | 二级品类 |
| third_category | varchar(100) | 三级品类 |
| image_url | varchar(500) | 主图URL |
| title | varchar(500) | 商品标题 |
| brand | varchar(100) | 品牌 |
| nail_lamp_type | varchar(100) | 美甲灯-形态 |
| nail_lamp_price_range | varchar(500) | 美甲灯价格区间 |
| nail_lamp_bead_count | varchar(200) | 美甲灯-灯珠数量 |
| nail_lamp_is_elec | varchar(50) | 美甲灯-是否蓄电 |
| nail_lamp_included_func | varchar(200) | 美甲灯-附带功能 |
| nail_lamp_color | varchar(100) | 美甲灯-颜色 |
| st_lamp_category | varchar(100) | st-灯-大类 |
| st_morphology | varchar(100) | st-灯-形态 |
| st_color_gel_count | varchar(20) | st-色胶数 |
| st_color | varchar(100) | st-销售季节 |
| st_morphology_difference | varchar(100) | st-甲片形态 |
| st_gel_type2 | varchar(100) | st-胶体类型 |
| st_morphology_classification | varchar(100) | st-形态划分 |
| st_morphology_class | varchar(100) | st-形态 |
| st_lamp_subcategory | varchar(100) | st-灯-细分 |
| st_polish_machine_morphology | varchar(100) | st-打磨机形态 |
| st_gel_type1 | varchar(100) | st-套组类型 |

### D016 · 瓶身工艺属性

- 用在报告：5.4、01b、04
- 推荐粒度：SKU/ASIN
- 快速判断：部分满足，字段覆盖 40%
- 匹配字段：是否一色一印、容量
- 缺口字段：材质、包装形态、图片证据

| 源表中文名 | 候选表 | 关联键 | 角色判断 | 覆盖度 | 命中字段 | 样例行数 |
|---|---|---|---|---:|---|---:|
| 市场竞品分析-标签值宽表 | dws.dws_pro_competition_product_info_basic_df | asin：可用 asin | 辅助表 | 40% | 是否一色一印、容量 | 10 |

#### 市场竞品分析-标签值宽表

- Doris 表：dws.dws_pro_competition_product_info_basic_df
- 底层关联键：asin（可用：asin）
- 字段数：99
- 样例行数：10

| 字段 | 类型 | 注释 |
|---|---|---|
| s_date | varchar(10) | 日期 |
| asin | varchar(50) | 商品ASIN |
| source_date | varchar(100) | 产品部品线分类 |
| country_code | varchar(100) | 国家代码 |
| first_type | varchar(100) | 一级品线 |
| second_type | varchar(100) | 二级品线 |
| detail_type | varchar(100) | 三级品线 |
| first_category | varchar(100) | 一级品类 |
| second_category | varchar(100) | 二级品类 |
| third_category | varchar(100) | 三级品类 |
| image_url | varchar(500) | 主图URL |
| title | varchar(500) | 商品标题 |
| brand | varchar(100) | 品牌 |
| nail_lamp_type | varchar(100) | 美甲灯-形态 |
| nail_lamp_price_range | varchar(500) | 美甲灯价格区间 |
| nail_lamp_bead_count | varchar(200) | 美甲灯-灯珠数量 |
| nail_lamp_is_elec | varchar(50) | 美甲灯-是否蓄电 |
| nail_lamp_included_func | varchar(200) | 美甲灯-附带功能 |
| nail_lamp_color | varchar(100) | 美甲灯-颜色 |
| st_lamp_category | varchar(100) | st-灯-大类 |
| st_morphology | varchar(100) | st-灯-形态 |
| st_color_gel_count | varchar(20) | st-色胶数 |
| st_color | varchar(100) | st-销售季节 |
| st_morphology_difference | varchar(100) | st-甲片形态 |
| st_gel_type2 | varchar(100) | st-胶体类型 |
| st_morphology_classification | varchar(100) | st-形态划分 |
| st_morphology_class | varchar(100) | st-形态 |
| st_lamp_subcategory | varchar(100) | st-灯-细分 |
| st_polish_machine_morphology | varchar(100) | st-打磨机形态 |
| st_gel_type1 | varchar(100) | st-套组类型 |
