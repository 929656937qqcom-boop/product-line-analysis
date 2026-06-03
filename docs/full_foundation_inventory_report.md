# 全量数据底座盘点报告

生成时间：2026-05-15 09:53:42（Asia/Shanghai）。

查询约束：仅执行 `SHOW` / `DESCRIBE` / `SELECT ... LIMIT`；样例抽取 5 条；基础分布最多 10 条，指标码分布最多 30 条。

## 1. 表访问总览

| 编号 | 请求表 | 定位结果 | 行数 | 字段数 | 时间范围 | 品线/类目覆盖摘要 |
|---|---|---|---:|---:|---|---|
| T1 | `dim.dim_sku_product_df` | ✅ `dim.dim_sku_product_df` | 24527 | 158 | listing_time=2018-09-29T00:48:14~2026-05-14T11:14:39; first_order_time=2018-08-18T00:00:00~2026-05-13T00:00:00; amazon_first_order_time=2018-08-18T19:34:13~2... | firstType: 彩胶=11601, 假指甲=2536, 功能胶=2523; secondType: 混合套组=3818, 纯色=3712, 特色胶=2296 |
| T2 | `dws_pro_competition_product_info_basic_df` | ✅ `dws.dws_pro_competition_product_info_basic_df` | 41890 | 99 | s_date=2023-07~2026-05; etl_time=2025-12-25~2026-05-15 07:35:00 | source_date: 假睫毛=11455, 穿戴甲=7859, 彩胶=7294; first_type: 假睫毛=10546, 甲油胶=7401, 指甲油=5637 |
| T3 | `dws_pro_competition_product_sales_info_basic_df` | ✅ `dws.dws_pro_competition_product_sales_info_basic_df` | 651862 | 27 | s_date=2023-07~2026-05 | source_date: 待定分类-产品部=296192, 穿戴甲=91368, 彩胶=82063; first_type: 假睫毛=172562, 穿戴甲=113553, 甲油胶=88154 |
| T4 | `dws_profit_month_realtime_report_di` | ✅ `dws.dws_profit_month_realtime_report_di` | 443788 | 108 | statistical_time=2022-01-01~2026-05-01; create_time=2026-03-20T18:52:51~2026-05-15T04:05:32; etl_time=2026-04-28T14:52:11~2026-05-15T04:06:24 | firstType: 彩胶=201354, 功能胶=55404, 假指甲=43757; secondType: 混合套组=76485, 纯色=59846, 特色胶=34588 |
| T5 | `ods.ods_sqt_bi_bi_gross_margin_month_df` | ✅ `ods.ods_sqt_bi_bi_gross_margin_month_df` | 161259 | 67 | oxCtime=2025-03-31T19:19:02~2026-04-16T16:49:41; oxLtime=2025-03-31T19:19:02~2026-04-16T16:49:41; month=2021-12~2026-03; etl_time=2026-05-15T02:30:00~2026-05... | firstType: 甲油胶=56207, 彩胶=36548, 假指甲=13014; secondType: 彩胶=53384, 混合套组=13844, 纯色=10197 |
| T6 | `ads.ads_mkt_month_sid_asin_metrics_summary` | ✅ `ads.ads_mkt_month_sid_asin_metrics_summary` | 25146316 | 26 | time_day=2022-01-01T00:00:00~2026-05-01T00:00:00; etl_time=2026-05-15T09:02:06~2026-05-15T09:02:35 | firstType: (空)=15536976, 彩胶=5363228, 假指甲=749788; secondType: (空)=15536976, 混合套组=2151864, 纯色=1766362 |
| T7 | `ads.ads_mkt_day_search_term_sales_amount_cmp_agg` | ✅ `ads.ads_mkt_day_search_term_sales_amount_cmp_agg` | 1385030 | 36 | sales_date=2025-10-14~2026-05-14; syncTime=~; oxCtime=2024-08-05T13:28:52~2025-10-16T21:29:13; oxLtime=2024-08-08T14:57:19~2025-05-22T15:00:22 |  |
| T8 | `ods.ods_pacvue_month_keyword_sov_di` | ✅ `ods.ods_pacvue_month_keyword_sov_di` | 55988 | 30 | start_date=2025-01-01~2026-04-01; end_date=2025-01-31~2026-04-30; crawl_time=2025-12-23T18:08:29~2026-05-05T08:30:22 | sov_category: NAIL POLISH=55988 |
| T9 | `ods.ods_sqt_bi_review_df` | ✅ `ods.ods_sqt_bi_review_df` | 73684 | 43 | dateStart=2024-01-01~2026-05-04; dateEnd=2024-01-07~2026-05-10; evaluationTime=2024-01-01~2026-05-10; oxCtime=2024-10-22T16:01:26~2026-05-09T17:14:11 | firstType: 彩胶=26132, 功能胶=15672, 假指甲=8591; secondType: 混合套组=12021, 纯色=6960, 功能胶套组=5644 |
| T10a | `ods.ods_sqt_bi_bi_channel_link_basic_option_df` | ✅ `ods.ods_sqt_bi_bi_channel_link_basic_option_df` | 7 | 12 | oxCtime=2026-04-17T19:37:27~2026-04-17T19:37:27; oxLtime=2026-04-20T09:53:03~2026-05-11T18:13:21; etl_time=2026-05-15T02:30:00~2026-05-15T02:30:00 |  |
| T10b | `ods.ods_sqt_bi_bi_channel_link_df` | ✅ `ods.ods_sqt_bi_bi_channel_link_df` | 774 | 22 | release_date=2026-03-30~2026-05-21; oxCtime=2026-04-17T19:45:10~2026-05-12T16:57:02; oxLtime=2026-04-17T20:00:00~2026-05-13T10:22:10; etl_time=2026-05-15T02:... |  |
| T10c | `ods.ods_sqt_bi_bi_channel_link_msku_df` | ✅ `ods.ods_sqt_bi_bi_channel_link_msku_df` | 1408 | 13 | oxCtime=~; oxLtime=~; etl_time=2026-05-15T02:30:00~2026-05-15T02:30:00 | first_type: 彩胶=534, 穿戴甲=384, 假指甲=116; second_type: 混合套组=282, 穿戴甲款式=267, 纯色=133 |
| T10d | `ods.ods_sqt_bi_bi_channel_link_project_df` | ✅ `ods.ods_sqt_bi_bi_channel_link_project_df` | 23 | 11 | oxCtime=2026-04-17T19:39:55~2026-05-06T17:40:11; oxLtime=2026-04-20T16:13:03~2026-05-09T16:33:42; etl_time=2026-05-15T02:30:00~2026-05-15T02:30:00 |  |

## 2. 逐表字段清单

### T1: dim.dim_sku_product_df
- 状态：✅ 可访问
- 行数：24527
- 时间范围：listing_time: 2018-09-29T00:48:14 ~ 2026-05-14T11:14:39; first_order_time: 2018-08-18T00:00:00 ~ 2026-05-13T00:00:00; amazon_first_order_time: 2018-08-18T19:34:13 ~ 2026-05-14T18:10:35; first_inStock_time: 2021-11-30T00:00:00 ~ 2026-05-12T00:00:00
- 品线/类目覆盖：firstType: 彩胶=11601, 假指甲=2536, 功能胶=2523, 穿戴甲=2042, 构建美甲=1099; secondType: 混合套组=3818, 纯色=3712, 特色胶=2296, 透色=1516, UV穿戴甲=978; detailType: 1色=5557, 6色=4570, 20色=1587, 甲片延长套组=549, 36色=486; firstTypePrincipal_id: (空)=24527

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `channel` | `varchar(32)` | 市场/站点/渠道 | AMAZON | 样本5/5 |
| 2 | `channel_cn` | `varchar(32)` | 市场/站点/渠道 | 亚马逊 | 样本5/5 |
| 3 | `brand_id` | `varchar(64)` | 品牌 | BT | 样本5/5 |
| 4 | `brand_name` | `varchar(64)` | 品牌 | beetles | 样本5/5 |
| 5 | `site_id` | `varchar(64)` | 市场/站点/渠道 | AU | 样本5/5 |
| 6 | `site_name` | `varchar(64)` | 市场/站点/渠道 | 澳洲 | 样本5/5 |
| 7 | `country_code` | `varchar(64)` | 市场/站点/渠道 | AU | 样本5/5 |
| 8 | `country_name` | `varchar(64)` | 市场/站点/渠道 | 澳大利亚 | 样本5/5 |
| 9 | `currency_code` | `varchar(64)` | 待确认 | AUD | 样本5/5 |
| 10 | `currency_name` | `varchar(64)` | 产品/名称 | 澳元 | 样本5/5 |
| 11 | `currency_symbol` | `varchar(64)` | 待确认 | A$ | 样本5/5 |
| 12 | `country_sku` | `varchar(64)` | SKU / MSKU 编码 | AUBT-NG062AU; AUCL569AU-3; AUBT-LG024AU | 样本5/5 |
| 13 | `shop_id` | `varchar(255)` | 待确认 | 7F24510A35F949BE | 样本5/5 |
| 14 | `shop_name_standard_short` | `varchar(64)` | 产品/名称 | AMZ-GC-BT-AU | 样本5/5 |
| 15 | `sid` | `varchar(64)` | 待确认 | 119 | 样本5/5 |
| 16 | `sid_name` | `varchar(64)` | 产品/名称 | beetles-AU | 样本5/5 |
| 17 | `shop_status` | `varchar(50)` | 待确认 | enable | 样本5/5 |
| 18 | `msku` | `varchar(64)` | SKU / MSKU 编码 | BT-NG062AU; CL569AU-3; BT-LG024AU | 样本5/5 |
| 19 | `asin` | `varchar(64)` | Amazon ASIN | B0DDTG5DWS; B0BGPRP6XP; B0BYP2HJSP | 样本5/5 |
| 20 | `warehouse_sku` | `varchar(64)` | SKU / MSKU 编码 | BT-NG062; CL569; BT-LG024 | 样本5/5 |
| 21 | `reference_sku` | `varchar(255)` | SKU / MSKU 编码 | BT-NG062US; CL569-3; BT-LG024US | 样本5/5 |
| 22 | `reference_materialCode` | `varchar(500)` | 待确认 | 30209X004DAAJOL; 3A01011804X004VSN32Z; 3030100065 | 样本5/5 |
| 23 | `platform_listing_status_code` | `varchar(64)` | 待确认 | 1; 0 | 样本5/5 |
| 24 | `platform_listing_status_name` | `varchar(64)` | 产品/名称 | 在售; 停售 | 样本5/5 |
| 25 | `operation_listing_status` | `varchar(64)` | 待确认 | 在售 | 样本5/5 |
| 26 | `sku_operator_id` | `varchar(64)` | SKU / MSKU 编码 |  | 样本0/5 |
| 27 | `sku_operator_name` | `varchar(64)` | SKU / MSKU 编码 | 杨楷娜 | 样本5/5 |
| 28 | `firstType` | `varchar(64)` | 品线/类目 | 功能胶; 彩胶; 款式创作 | 样本5/5 |
| 29 | `secondType` | `varchar(64)` | 品线/类目 | 胶水; 透色; 拉线胶 | 样本5/5 |
| 30 | `detailType` | `varchar(64)` | 品线/类目 | UV胶水2支; 6色; 12色 | 样本5/5 |
| 31 | `firstTypePrincipal_id` | `varchar(64)` | 品线/类目 |  | 样本0/5 |
| 32 | `firstTypePrincipal_name` | `varchar(64)` | 产品/名称 | 杨楷娜 | 样本5/5 |
| 33 | `secondTypePrincipal_id` | `varchar(64)` | 品线/类目 |  | 样本0/5 |
| 34 | `secondTypePrincipal_name` | `varchar(64)` | 产品/名称 | 杨楷娜 | 样本5/5 |
| 35 | `operation_supervisor_id` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 36 | `operation_supervisor_name` | `varchar(64)` | 产品/名称 | 练水香 | 样本5/5 |
| 37 | `product_line_supervisor_id` | `varchar(64)` | 产品/名称 |  | 样本0/5 |
| 38 | `product_line_supervisor_name` | `varchar(64)` | 产品/名称 | 刘颖怡 | 样本5/5 |
| 39 | `operation_group` | `varchar(500)` | 待确认 | 4组 | 样本5/5 |
| 40 | `color_detail` | `varchar(500)` | 待确认 | Nude裸色 | 样本1/5 |
| 41 | `product_line_status` | `varchar(500)` | 产品/名称 | 成熟品线 | 样本5/5 |
| 42 | `sales_season` | `varchar(500)` | 销售额/金额 | 全年; 秋冬 | 样本5/5 |
| 43 | `listing_time` | `datetime` | 日期/月份 | 2025-04-22T17:27:37; 2026-02-05T19:08:27; 2025-11-26T17:17:41 | 样本5/5 |
| 44 | `first_order_time` | `datetime` | 日期/月份 | 2025-08-10T00:00:00; 2026-04-02T00:00:00; 2025-12-09T00:00:00 | 样本4/5 |
| 45 | `amazon_first_order_time` | `datetime` | 日期/月份 | 2025-08-10T03:56:15; 2026-04-02T14:17:23; 2026-04-02T09:05:18 | 样本4/5 |
| 46 | `first_inStock_time` | `datetime` | 日期/月份 | 2025-08-07T00:00:00; 2026-03-30T00:00:00; 2026-03-31T00:00:00 | 样本4/5 |
| 47 | `product_grade` | `varchar(500)` | 产品/名称 | 爆品; 常规品 | 样本4/5 |
| 48 | `main_image_url` | `varchar(1000)` | 图片 URL | https://m.media-amazon.com/images/I/61tbVzfGFeL._SL75_.jpg; https://m.media-amazon.com/images/I/71OWT2rg-oL._SL75_.jpg; https://m.media-amazon.com/images/I/81AF8EWz6VL._SL75_.jpg | 样本5/5 |
| 49 | `onepage_url` | `varchar(1000)` | 链接 | {"link":"https://rjzqx6aulm.feishu.cn/wiki/V3lAwi9vyiWpdnk8Y7IcUqX4... | 样本1/5 |
| 50 | `onepage_name` | `text` | 产品/名称 |  | 样本0/5 |
| 51 | `product_planner` | `varchar(64)` | 产品/名称 | 蔡燕靖; 王苑鑫; 胡伊琪 | 样本5/5 |
| 52 | `buyer_id` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 53 | `buyer` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 54 | `ad_owner_id` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 55 | `ad_owner` | `varchar(64)` | 待确认 | 张武 | 样本5/5 |
| 56 | `strategy_owner_id` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 57 | `strategy_owner` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 58 | `designer_id` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 59 | `designer` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 60 | `photographer_id` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 61 | `photographer` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 62 | `merged_msku` | `varchar(500)` | SKU / MSKU 编码 | BT-NG062AU; CL569AU-3; BT-LG024AU | 样本5/5 |
| 63 | `product_status` | `varchar(500)` | 产品/名称 | 老品; 新品 | 样本4/5 |
| 64 | `product_line_group` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 65 | `valid` | `int` | 待确认 | 1; 0 | 样本5/5 |
| 66 | `fnSku` | `varchar(500)` | 待确认 | X001AAZG6R; X001CO6NSL; X001C4DNYD | 样本5/5 |
| 67 | `net_weight_g` | `decimal(16,4)` | 待确认 | 0.0000 | 样本5/5 |
| 68 | `net_weight_unit_code` | `varchar(500)` | 待确认 | 10097 | 样本5/5 |
| 69 | `net_weight_unit_name` | `varchar(500)` | 产品/名称 | 克 | 样本5/5 |
| 70 | `gross_weight_g` | `decimal(16,4)` | 待确认 | 97.6400; 258.0000; 344.7300 | 样本5/5 |
| 71 | `length_cm` | `decimal(16,4)` | 待确认 | 6.8000; 11.1000; 28.6000 | 样本5/5 |
| 72 | `width_cm` | `decimal(16,4)` | 待确认 | 9.7000; 1.8500; 8.4800 | 样本5/5 |
| 73 | `height_cm` | `decimal(16,4)` | 待确认 | 1.7000; 17.6000; 2.1800 | 样本5/5 |
| 74 | `outer_count` | `decimal(16,4)` | 数量/计数 | 1.0000 | 样本5/5 |
| 75 | `outer_length_cm` | `decimal(16,4)` | 待确认 | 37.0000; 36.7000; 36.5000 | 样本5/5 |
| 76 | `outer_width_cm` | `decimal(16,4)` | 待确认 | 27.5000; 36.2000; 30.0000 | 样本5/5 |
| 77 | `outer_height_cm` | `decimal(16,4)` | 待确认 | 21.3000; 26.8000; 26.0000 | 样本5/5 |
| 78 | `logistics_outer_length_cm` | `decimal(16,4)` | 待确认 | 37.0000; 36.7000; 36.5000 | 样本5/5 |
| 79 | `logistics_outer_width_cm` | `decimal(16,4)` | 待确认 | 28.1000; 36.8000; 30.6000 | 样本5/5 |
| 80 | `logistics_outer_height_cm` | `decimal(16,4)` | 待确认 | 22.5000; 28.0000; 27.2000 | 样本5/5 |
| 81 | `standard_carton_qty` | `int` | 数量/计数 | 150; 78; 40 | 样本5/5 |
| 82 | `carton_weight_kg` | `decimal(16,4)` | 待确认 | 15.0792; 20.7542; 14.3013 | 样本5/5 |
| 83 | `carton_size_cm` | `varchar(500)` | 待确认 | 37.00*28.10*22.50; 36.70*36.80*28.00; 36.50*30.60*27.20 | 样本5/5 |
| 84 | `materialCode` | `varchar(500)` | 待确认 | 30209X001AAZG6R; 3A01011804X001CO6NSL; 3A01011502X001C4DNYD | 样本5/5 |
| 85 | `materialName` | `varchar(500)` | 待确认 | 胶水BT-NG062AU全年02; 彩胶CL569AU-3全年06; 拉线胶BT-LG024AU全年12 | 样本5/5 |
| 86 | `filling_qty` | `int` | 数量/计数 | 2; 6; 12 | 样本5/5 |
| 87 | `latest_bom` | `varchar(500)` | 合规/配方 | 30209X001AAZG6R多级_V1.1; 3A01011804X001CO6NSL多级_V1.0; 3A01011502X001C4DNYD多级_V1.0 | 样本5/5 |
| 88 | `single_level_bom` | `varchar(500)` | 评分/星级 | 3A0205040600003单级_V1.0 | 样本1/5 |
| 89 | `multi_level_bom` | `varchar(500)` | 评分/星级 | 30209X001AAZG6R多级_V1.1; 3A01011804X001CO6NSL多级_V1.0; 3A01011502X001C4DNYD多级_V1.0 | 样本4/5 |
| 90 | `assembly_factory_code` | `varchar(500)` | 待确认 | 167129; 100676 | 样本5/5 |
| 91 | `assembly_factory_name` | `varchar(500)` | 产品/名称 | 广东本研新材料科技有限公司; 河源然生新材料有限公司 | 样本5/5 |
| 92 | `nail_lamp_code` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 93 | `nail_lamp_name` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 94 | `nail_lamp_model` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 95 | `is_has_battery` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 96 | `total_nail_piece_qty` | `decimal(16,4)` | 数量/计数 | 0.0000 | 样本5/5 |
| 97 | `listing_currency` | `varchar(50)` | 待确认 | AUD | 样本5/5 |
| 98 | `listing_price_usd` | `decimal(10,2)` | 待确认 | 29.99; 39.99; 35.99 | 样本4/5 |
| 99 | `product_cost_usd` | `decimal(10,2)` | 产品/名称 |  | 样本0/5 |
| 100 | `planning_level` | `varchar(500)` | 评分/星级 | P-1; P-3 | 样本5/5 |
| 101 | `inspection_method` | `varchar(500)` | 待确认 | 商检 | 样本3/5 |
| 102 | `color_selector` | `varchar(64)` | 待确认 | 2025年1月提出删除需求 | 样本5/5 |
| 103 | `tester` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 104 | `product_engineer` | `varchar(64)` | 产品/名称 | 聂冬瑜; 肖苑婷; 许雅诗 | 样本4/5 |
| 105 | `standard_price_usd` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 106 | `unified_quotation_cny` | `decimal(16,4)` | 待确认 | 0.9016; 2.5139; 4.4124 | 样本5/5 |
| 107 | `quoted_cost` | `decimal(16,4)` | 成本/费用 | 5.0100; 13.9700; 24.5200 | 样本5/5 |
| 108 | `insurance_value` | `decimal(16,4)` | 待确认 | 0.7307; 2.0376; 3.5763 | 样本5/5 |
| 109 | `t_label_code` | `varchar(64)` | 待确认 | - | 样本5/5 |
| 110 | `product_initiation_attachment` | `varchar(1000)` | 产品/名称 |  | 样本0/5 |
| 111 | `product_initiation_attachment_name` | `varchar(2000)` | 产品/名称 |  | 样本0/5 |
| 112 | `product_initiation_attachment_creator` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 113 | `product_initiation_attachment_image` | `varchar(1000)` | 产品/名称 |  | 样本0/5 |
| 114 | `ko_doc` | `varchar(1000)` | 待确认 |  | 样本0/5 |
| 115 | `ko_doc_name` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 116 | `ko_doc_creator` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 117 | `tr_doc` | `varchar(1000)` | 待确认 |  | 样本0/5 |
| 118 | `tr_doc_name` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 119 | `tr_doc_creator` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 120 | `work_instruction` | `varchar(1000)` | 待确认 |  | 样本0/5 |
| 121 | `work_instruction_name` | `varchar(1000)` | 产品/名称 |  | 样本0/5 |
| 122 | `work_instruction_creator` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 123 | `color_concept_document_buyer` | `varchar(1000)` | 待确认 |  | 样本0/5 |
| 124 | `color_concept_document_buyer_name` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 125 | `color_concept_document_buyer_creator` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 126 | `final_version` | `text` | 合规/配方 |  | 样本0/5 |
| 127 | `final_version_name` | `varchar(2000)` | 产品/名称 |  | 样本0/5 |
| 128 | `final_version_creator` | `varchar(500)` | 合规/配方 |  | 样本0/5 |
| 129 | `customs_name_cn` | `varchar(500)` | 产品/名称 | 甲片胶水; 6色彩胶套组; 12色甲油胶 | 样本5/5 |
| 130 | `customs_name_en` | `varchar(500)` | 产品/名称 | Nail Glue; 6 Colors Gel Nail Polish set; Gel Art Polish Set | 样本5/5 |
| 131 | `product_property` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 132 | `hs_code` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 133 | `customs_display` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 134 | `customs_declared_name` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 135 | `fixed_lead_tim_unit` | `varchar(500)` | 待确认 | 1 | 样本5/5 |
| 136 | `fixed_lead_time` | `decimal(32,6)` | 日期/月份 | 3.000000; 20.000000 | 样本5/5 |
| 137 | `min_po_qty` | `decimal(32,6)` | 数量/计数 | 200.000000; 0.000000 | 样本5/5 |
| 138 | `min_package_qty` | `decimal(32,6)` | 数量/计数 | 0.000000 | 样本5/5 |
| 139 | `remarks` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 140 | `product_level` | `varchar(500)` | 产品/名称 | A-2 | 样本4/5 |
| 141 | `product_details` | `varchar(2000)` | 产品/名称 | "10ml胶水*2 玻璃瓶"; 彩胶7.5ml*6; 5ml拉线胶*12 | 样本5/5 |
| 142 | `first_category` | `varchar(500)` | 品线/类目 | UV功能胶体系; UV彩胶体系 | 样本5/5 |
| 143 | `second_category` | `varchar(500)` | 品线/类目 | 甲片UV胶类; 三步彩胶; 延长建构UV胶类 | 样本5/5 |
| 144 | `third_category` | `varchar(500)` | 品线/类目 | 通用粘甲片胶; 透色胶; 闪粉拉线胶套组 | 样本5/5 |
| 145 | `product_common_name` | `varchar(500)` | 产品/名称 | 稀版粘甲片胶; 6色彩胶; 12色拉线胶 | 样本5/5 |
| 146 | `contains_HEMA` | `varchar(32)` | 合规/配方 | 是 | 样本5/5 |
| 147 | `is_professional_line` | `varchar(32)` | 品线/类目 | 否 | 样本5/5 |
| 148 | `quarter_tag` | `varchar(32)` | 待确认 | 2025Q3; 2026Q2; 2025Q4 | 样本4/5 |
| 149 | `new_product_tag` | `varchar(32)` | 产品/名称 | 老品; 推广期新品 | 样本4/5 |
| 150 | `planned_sale_price` | `decimal(16,4)` | 待确认 |  | 样本0/5 |
| 151 | `moq` | `varchar(512)` | 待确认 | 200; 120 | 样本5/5 |
| 152 | `factory_information` | `varchar(1000)` | 待确认 | 本研：灌装+料体 本天成组装 5.19已录入价格; 彩胶：本研+灌装 组装：本天成; 拉线胶：本研+灌装 本天成组装 | 样本5/5 |
| 153 | `has_t_mark` | `varchar(16)` | 待确认 | 否 | 样本5/5 |
| 154 | `cost_planning` | `decimal(10,2)` | 成本/费用 |  | 样本0/5 |
| 155 | `alternate_supplier_id` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 156 | `alternate_supplier_name` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 157 | `kit_filling_qty` | `decimal(16,4)` | 数量/计数 | 0.0100; 0.0450; 0.0576 | 样本5/5 |
| 158 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T04:05:08 | 样本5/5 |

### T2: dws.dws_pro_competition_product_info_basic_df
- 状态：✅ 可访问
- 行数：41890
- 时间范围：s_date: 2023-07 ~ 2026-05; etl_time: 2025-12-25 ~ 2026-05-15 07:35:00
- 品线/类目覆盖：source_date: 假睫毛=11455, 穿戴甲=7859, 彩胶=7294, 指甲油=5761, 待定分类-产品部=2229; first_type: 假睫毛=10546, 甲油胶=7401, 指甲油=5637, 穿戴甲=5496, (空)=3328; second_type: 彩胶=7074, 假睫毛=6585, 指甲油=4157, (空)=3328, 甲片=1915; detail_type: 1色=9028, 假睫毛=6585, (空)=3498, 6色=2073, 24=1884

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `s_date` | `varchar(10)` | 日期/月份 | 2023-07; 2023-08 | 样本5/5 |
| 2 | `asin` | `varchar(50)` | Amazon ASIN | B0BR3Z46DN; B0B9B2VP73; B088CQMKN8 | 样本5/5 |
| 3 | `source_date` | `varchar(100)` | 日期/月份 | 功能胶 | 样本5/5 |
| 4 | `country_code` | `varchar(100)` | 市场/站点/渠道 | US | 样本5/5 |
| 5 | `first_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 6 | `second_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 7 | `detail_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 8 | `first_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 9 | `second_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 10 | `third_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 11 | `image_url` | `varchar(500)` | 图片 URL |  | 样本0/5 |
| 12 | `title` | `varchar(500)` | 产品/名称 |  | 样本0/5 |
| 13 | `brand` | `varchar(100)` | 品牌 |  | 样本0/5 |
| 14 | `nail_lamp_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 15 | `nail_lamp_price_range` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 16 | `nail_lamp_bead_count` | `varchar(200)` | 数量/计数 |  | 样本0/5 |
| 17 | `nail_lamp_is_elec` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 18 | `nail_lamp_included_func` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 19 | `nail_lamp_color` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 20 | `st_lamp_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 21 | `st_morphology` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 22 | `st_color_gel_count` | `varchar(20)` | 数量/计数 |  | 样本0/5 |
| 23 | `st_color` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 24 | `st_morphology_difference` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 25 | `st_gel_type2` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 26 | `st_morphology_classification` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 27 | `st_morphology_class` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 28 | `st_lamp_subcategory` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 29 | `st_polish_machine_morphology` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 30 | `st_gel_type1` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 31 | `color_gel_is_hema_free` | `varchar(100)` | 合规/配方 |  | 样本0/5 |
| 32 | `color_gel_sub_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 33 | `color_gel_net_volume` | `varchar(20)` | 数量/计数 |  | 样本0/5 |
| 34 | `color_gel_category_class` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 35 | `color_gel_category_old` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 36 | `color_gel_seasonal_collection` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 37 | `color_gel_color` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 38 | `color_gel_quantity` | `varchar(200)` | 数量/计数 |  | 样本0/5 |
| 39 | `color_gel_one_color_one_impression` | `varchar(100)` | 曝光 |  | 样本0/5 |
| 40 | `nail_brush_product_line` | `varchar(100)` | 产品/名称 |  | 样本0/5 |
| 41 | `nail_brush_piece_count` | `varchar(200)` | 数量/计数 |  | 样本0/5 |
| 42 | `builder_gel_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 43 | `builder_gel_size_and_form` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 44 | `builder_gel_sub_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 45 | `builder_gel_season` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 46 | `builder_gel_special` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 47 | `builder_gel_color_options` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 48 | `false_nail_application_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 49 | `false_nail_pieces` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 50 | `false_nail_for_use` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 51 | `false_nail_process` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 52 | `false_nail_configuration` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 53 | `false_nail_price_range` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 54 | `false_nail_set` | `varchar(100)` | 待确认 | 甲片延长套组 | 样本5/5 |
| 55 | `false_nail_length` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 56 | `false_nail_form` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 57 | `false_nail_pack` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 58 | `false_nail_shape` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 59 | `utility_gel_function_set` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 60 | `utility_gel_top` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 61 | `utility_is_hema_free` | `varchar(100)` | 合规/配方 |  | 样本0/5 |
| 62 | `utility_gel_function_set_volume` | `varchar(20)` | 数量/计数 |  | 样本0/5 |
| 63 | `utility_gel_consistency` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 64 | `utility_gel_top_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 65 | `utility_detergent_set` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 66 | `utility_rubber_bottom_gel_color` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 67 | `utility_bottom_gel_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 68 | `utility_nail_application_date` | `varchar(10)` | 日期/月份 |  | 样本0/5 |
| 69 | `nail_polish_main_line` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 70 | `nail_polish_collection` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 71 | `nail_polish_formula_type` | `varchar(100)` | 合规/配方 |  | 样本0/5 |
| 72 | `nail_polish_bottle_size` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 73 | `nail_polish_color_collection` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 74 | `nail_polish_sub_line` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 75 | `nail_polish_seasonal_collection` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 76 | `nail_polish_quantity` | `varchar(200)` | 数量/计数 |  | 样本0/5 |
| 77 | `press_on_nails_product_tier` | `varchar(100)` | 产品/名称 |  | 样本0/5 |
| 78 | `press_on_nails_nail_length` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 79 | `press_on_nails_target_age_group` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 80 | `press_on_nails_nail_shape` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 81 | `press_on_nails_design_theme` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 82 | `press_on_range_price` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 83 | `eyelashes_lash_length` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 84 | `eyelashes_curl_degree` | `varchar(500)` | 链接 |  | 样本0/5 |
| 85 | `eyelashes_style` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 86 | `eyelashes_sub_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 87 | `eyelashes_quantity` | `varchar(200)` | 数量/计数 |  | 样本0/5 |
| 88 | `eyelashes_fluffiness` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 89 | `eyelashes_density` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 90 | `eyelashes_detail_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 91 | `eyelashes_band_length` | `varchar(200)` | 待确认 |  | 样本0/5 |
| 92 | `mirror_powder_jar_count` | `varchar(200)` | 数量/计数 |  | 样本0/5 |
| 93 | `mirror_powder_color` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 94 | `mirror_powder_texture` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 95 | `mirror_powder_effect_intensity` | `varchar(500)` | 待确认 |  | 样本0/5 |
| 96 | `line_drawing_gel_product_form` | `varchar(100)` | 产品/名称 |  | 样本0/5 |
| 97 | `line_drawing_gel_specialty_type` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 98 | `line_drawing_gel_viscosity` | `varchar(50)` | 品线/类目 |  | 样本0/5 |
| 99 | `etl_time` | `varchar(300)` | 日期/月份 | 2025-12-25 | 样本5/5 |

### T3: dws.dws_pro_competition_product_sales_info_basic_df
- 状态：✅ 可访问
- 行数：651862
- 时间范围：s_date: 2023-07 ~ 2026-05
- 品线/类目覆盖：source_date: 待定分类-产品部=296192, 穿戴甲=91368, 彩胶=82063, 假睫毛=64307, 指甲油=39182; first_type: 假睫毛=172562, 穿戴甲=113553, 甲油胶=88154, 指甲油=83275, 配件=55523; second_type: 假睫毛=136820, 彩胶=81255, 指甲油=62807, 成品穿戴甲-果冻贴=27766, 甲片=26195; detail_type: 假睫毛=136830, 1色=122954, 24=42715, 30=26166, 6色=25518

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `s_date` | `varchar(50)` | 日期/月份 | 2025-10 | 样本5/5 |
| 2 | `asin` | `varchar(50)` | Amazon ASIN | B004KRYPZ0; B0BZS3XSJZ; B0CTHNXNG6 | 样本5/5 |
| 3 | `source_date` | `varchar(100)` | 日期/月份 | 待定分类-产品部 | 样本5/5 |
| 4 | `country_code` | `varchar(10)` | 市场/站点/渠道 | US | 样本5/5 |
| 5 | `first_type` | `varchar(100)` | 品线/类目 | 指甲油; 指甲相关产品; 假睫毛 | 样本5/5 |
| 6 | `second_type` | `varchar(100)` | 品线/类目 | 指甲油; 指甲相关产品; 假睫毛 | 样本5/5 |
| 7 | `detail_type` | `varchar(100)` | 品线/类目 | 1色; 指甲相关产品; 假睫毛 | 样本5/5 |
| 8 | `first_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 9 | `second_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 10 | `third_category` | `varchar(100)` | 品线/类目 |  | 样本0/5 |
| 11 | `image_url` | `varchar(500)` | 图片 URL | https://m.media-amazon.com/images/I/71WKz9svlEL._SY606_.jpg; https://m.media-amazon.com/images/I/61KU4q8qb+L._AC_SX425_.jpg; https://m.media-amazon.com/images/I/819J+ldpqaL._SX466_.jpg | 样本5/5 |
| 12 | `title` | `varchar(500)` | 产品/名称 | Sally Hansen Insta-Dri Fast Dry Nail Color, Expresso 0.31 oz; 400 Pieces Nail Cotton Pads,1 Pull-Down Pump Dispenser Bottle,Super...; VAVALASH 320 Fans Premade Fans Eyelash Extensions 8D 10D 12D 14D 16... | 样本5/5 |
| 13 | `brand` | `varchar(100)` | 品牌 | Sally Hansen; Ilnp Cosmetics, Inc. | 样本2/5 |
| 14 | `amount_from_ghostseller` | `decimal(15,4)` | 销售额/金额 |  | 样本0/5 |
| 15 | `amount_from_by` | `int` | 销售额/金额 | 0; 300; 50 | 样本5/5 |
| 16 | `sales_from_by` | `decimal(15,4)` | 销售额/金额 | 0.0000; 2097.0000; 499.5000 | 样本5/5 |
| 17 | `sales_from_ghostseller` | `decimal(15,4)` | 销售额/金额 |  | 样本0/5 |
| 18 | `price_from_ghostseller` | `decimal(15,4)` | 待确认 |  | 样本0/5 |
| 19 | `price_from_ghostseller_r` | `decimal(15,4)` | 待确认 |  | 样本0/5 |
| 20 | `price_from_by_m` | `decimal(15,4)` | 待确认 | -1.0000; 0.0000 | 样本5/5 |
| 21 | `price_from_by_c` | `decimal(15,4)` | 待确认 | -1.0000; 0.0000 | 样本5/5 |
| 22 | `price_from_by_p` | `decimal(15,4)` | 待确认 | -1.0000; 6.9900; 9.9000 | 样本5/5 |
| 23 | `price_from_by_range` | `varchar(100)` | 待确认 |  | 样本0/5 |
| 24 | `asp_from_ghostseller` | `decimal(15,4)` | 待确认 |  | 样本0/5 |
| 25 | `asp_from_by` | `decimal(15,4)` | 待确认 | 6.9900; 9.9900 | 样本2/5 |
| 26 | `sales_season` | `varchar(50)` | 销售额/金额 |  | 样本0/5 |
| 27 | `days_listed` | `int` | 待确认 |  | 样本0/5 |

### T4: dws.dws_profit_month_realtime_report_di
- 状态：✅ 可访问
- 行数：443788
- 时间范围：statistical_time: 2022-01-01 ~ 2026-05-01; create_time: 2026-03-20T18:52:51 ~ 2026-05-15T04:05:32; etl_time: 2026-04-28T14:52:11 ~ 2026-05-15T04:06:24
- 品线/类目覆盖：firstType: 彩胶=201354, 功能胶=55404, 假指甲=43757, (空)=23548, 彩胶初学者套装=23143; secondType: 混合套组=76485, 纯色=59846, 特色胶=34588, 透色=30272, (空)=23548; detailType: 1色=86924, 6色=86273, 20色=32588, (空)=23548, 甲片延长套组=12022

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `statistical_time` | `date` | 日期/月份 | 2026-01-01 | 样本5/5 |
| 2 | `siteName` | `varchar(64)` | 市场/站点/渠道 | beetles-AU | 样本2/5 |
| 3 | `sku` | `varchar(64)` | SKU / MSKU 编码 | BT-CL667; BT-ST269US; CL038 | 样本5/5 |
| 4 | `asin` | `varchar(100)` | Amazon ASIN | B0BXWTHMG6; B0BXWYN32F | 样本2/5 |
| 5 | `newSidName` | `varchar(100)` | 待确认 | 0; AMZ-GC-BT-AU | 样本3/5 |
| 6 | `country` | `varchar(64)` | 市场/站点/渠道 | 澳洲 | 样本2/5 |
| 7 | `country_code` | `varchar(16)` | 市场/站点/渠道 | AU | 样本2/5 |
| 8 | `sku_index` | `varchar(64)` | SKU / MSKU 编码 | BT-CL667; BT-ST269US; CL038 | 样本5/5 |
| 9 | `website_code` | `varchar(16)` | 市场/站点/渠道 | AU | 样本2/5 |
| 10 | `channel` | `varchar(32)` | 市场/站点/渠道 | 亚马逊 | 样本5/5 |
| 11 | `firstSkuPrincipal` | `varchar(64)` | 待确认 | 杨楷娜 | 样本2/5 |
| 12 | `firstType` | `varchar(64)` | 品线/类目 | 彩胶 | 样本2/5 |
| 13 | `secondType` | `varchar(64)` | 品线/类目 | 特色胶 | 样本2/5 |
| 14 | `detailType` | `varchar(64)` | 品线/类目 | 1色; 6色 | 样本2/5 |
| 15 | `new_product_tag` | `varchar(32)` | 产品/名称 | 老品 | 样本2/5 |
| 16 | `sales_volume` | `int` | 销售额/金额 | 0; 1 | 样本5/5 |
| 17 | `sales_revenue` | `decimal(30,8)` | 销售额/金额 | 0E-8; 20.00755577 | 样本5/5 |
| 18 | `sales_return` | `decimal(30,8)` | 销售额/金额 | 0E-8 | 样本5/5 |
| 19 | `after_quantity` | `int` | 数量/计数 | 0 | 样本5/5 |
| 20 | `fba_returns_saleable_quantity` | `decimal(30,8)` | 数量/计数 | 0E-8 | 样本5/5 |
| 21 | `fba_returns_unsaleable_quantity` | `decimal(30,8)` | 数量/计数 | 0E-8 | 样本5/5 |
| 22 | `shipping_price_amount` | `decimal(30,8)` | 销售额/金额 | 0E-8 | 样本5/5 |
| 23 | `shipping_revenue_refund` | `decimal(30,8)` | 销售额/金额 | 0E-8 | 样本5/5 |
| 24 | `gift_wrap_income` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 25 | `gift_wrap_refund` | `decimal(30,8)` | 退款/退货 | 0E-8 | 样本5/5 |
| 26 | `promotion_discount` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 27 | `promotion_discount_refund` | `decimal(30,8)` | 退款/退货 | 0E-8 | 样本5/5 |
| 28 | `total_income` | `decimal(30,8)` | 待确认 | 0E-8; 20.00755577 | 样本5/5 |
| 29 | `product_cost` | `decimal(30,8)` | 产品/名称 | 0E-8; -2.64000000 | 样本5/5 |
| 30 | `product_cost_unit` | `decimal(30,8)` | 产品/名称 | 0E-8; 12.75360000; 2.64000000 | 样本5/5 |
| 31 | `inbound_shipping_cost` | `decimal(30,8)` | 成本/费用 | 0E-8; -0.71000000 | 样本5/5 |
| 32 | `inbound_shipping_cost_unit` | `decimal(30,8)` | 成本/费用 | 0E-8; 3.75360000; 0.71000000 | 样本5/5 |
| 33 | `total_cost` | `decimal(30,8)` | 成本/费用 | 0E-8; -8.95398361 | 样本5/5 |
| 34 | `gross_profit` | `decimal(30,8)` | 利润/毛利 | 0E-8; 11.05357216 | 样本5/5 |
| 35 | `gross_profit_rate` | `decimal(30,8)` | 利润/毛利 | 0E-8; 0.55246989 | 样本5/5 |
| 36 | `commission` | `decimal(30,8)` | 待确认 | 0E-8; -2.60098225 | 样本5/5 |
| 37 | `commission_refund` | `decimal(30,8)` | 退款/退货 | 0E-8 | 样本5/5 |
| 38 | `logistics_transaction_fee` | `decimal(30,8)` | 成本/费用 | 0E-8; -5.60398361 | 样本5/5 |
| 39 | `fba_transaction_fee_refunds` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 40 | `fba_transaction_customer_return_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 41 | `storage_fee` | `decimal(30,8)` | 成本/费用 |  | 样本0/5 |
| 42 | `storage_fee_lx` | `decimal(30,8)` | 成本/费用 | 0E-8; -0.02669088 | 样本5/5 |
| 43 | `long_term_storage_shared_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 44 | `fba_storage_shared_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 45 | `fba_storage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8; -0.02669088 | 样本5/5 |
| 46 | `long_term_storage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 47 | `fba_inbound_defect_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 48 | `removal_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 49 | `inbound_convenience_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 50 | `advanced_service_fee` | `decimal(30,8)` | 成本/费用 |  | 样本0/5 |
| 51 | `shared_ads_cc_cost` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 52 | `platform_clearing_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 53 | `platform_total_fee` | `decimal(30,8)` | 成本/费用 | 0E-8; -0.02669088; -2.60098225 | 样本5/5 |
| 54 | `internal_promo_fee` | `decimal(30,8)` | 成本/费用 |  | 样本0/5 |
| 55 | `sp_fee_without_sov` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 56 | `sp_fee_with_sov` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 57 | `sd_fee_without_sov` | `decimal(30,8)` | 成本/费用 | 0E-8; -1.45000000 | 样本5/5 |
| 58 | `sd_fee_with_sov` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 59 | `sb_sbv_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 60 | `external_promo_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 61 | `external_promo_fee_97` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 62 | `external_promo_google_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 63 | `external_promo_facebook_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 64 | `external_promo_tiktok_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 65 | `kol_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 66 | `levanta_commission` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 67 | `levanta_usage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 68 | `wayward_associates_commission` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 69 | `wayward_attributton_commission` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 70 | `wayward_creator_commission` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 71 | `wayward_associates_usage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 72 | `wayward_attributton_usage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 73 | `deal_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 74 | `awd_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 75 | `awd_process_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 76 | `awd_transportation_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 77 | `awd_storage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 78 | `star_storage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 79 | `fba_removal_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 80 | `fba_disposal_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 81 | `tax_and_adjustments` | `decimal(30,8)` | 待确认 | 0E-8; -2.00075558 | 样本5/5 |
| 82 | `fba_inventory_credit` | `decimal(30,8)` | 库存 | 0E-8 | 样本5/5 |
| 83 | `pre_promotion_profit` | `decimal(30,8)` | 利润/毛利 | 0E-8; -0.02669088; 6.45183433 | 样本5/5 |
| 84 | `pre_promotion_profit_rate` | `decimal(30,8)` | 利润/毛利 | 0E-8; 0.32246989 | 样本5/5 |
| 85 | `coupon_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 86 | `total_promo_fee` | `decimal(30,8)` | 成本/费用 | 0E-8; -1.45000000 | 样本5/5 |
| 87 | `third_party_storage_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 88 | `other_adjustments_fee` | `decimal(30,8)` | 成本/费用 |  | 样本0/5 |
| 89 | `inventory_placement_fee` | `decimal(30,8)` | 成本/费用 |  | 样本0/5 |
| 90 | `operation_bonus_profit` | `decimal(30,8)` | 利润/毛利 | 0E-8; -1.45000000; -0.02669088 | 样本5/5 |
| 91 | `operation_bonus_rate` | `decimal(30,8)` | 待确认 | 0E-8; 0.32246989 | 样本5/5 |
| 92 | `order_count` | `decimal(30,8)` | 数量/计数 | 0E-8; 1.00000000 | 样本5/5 |
| 93 | `inventory_credit_quantity` | `decimal(30,8)` | 数量/计数 | 0E-8 | 样本5/5 |
| 94 | `inventory_credit_cost` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 95 | `disposal_quantity` | `decimal(30,8)` | 数量/计数 | 0E-8 | 样本5/5 |
| 96 | `disposal_cost` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 97 | `liquidation_revenue` | `decimal(30,8)` | 销售额/金额 | 0E-8 | 样本5/5 |
| 98 | `liquidation_adjustment_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 99 | `other_transaction_fees` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 100 | `liquidation_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 101 | `subscription_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 102 | `other_service_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 103 | `vine_fee` | `decimal(30,8)` | 成本/费用 | 0E-8 | 样本5/5 |
| 104 | `total_on_site_ad_spend` | `decimal(30,8)` | 市场/站点/渠道 | 0E-8; -1.45000000 | 样本5/5 |
| 105 | `pacvue_saas` | `decimal(16,12)` | 待确认 | 0E-12 | 样本5/5 |
| 106 | `transparency_initiative` | `decimal(30,8)` | 待确认 | 0E-8 | 样本5/5 |
| 107 | `create_time` | `datetime` | 日期/月份 | 2026-03-22T16:23:49; 2026-03-22T14:00:36; 2026-03-22T16:17:43 | 样本5/5 |
| 108 | `etl_time` | `datetime` | 日期/月份 | 2026-04-28T14:52:11 | 样本5/5 |

### T5: ods.ods_sqt_bi_bi_gross_margin_month_df
- 状态：✅ 可访问
- 行数：161259
- 时间范围：oxCtime: 2025-03-31T19:19:02 ~ 2026-04-16T16:49:41; oxLtime: 2025-03-31T19:19:02 ~ 2026-04-16T16:49:41; month: 2021-12 ~ 2026-03; etl_time: 2026-05-15T02:30:00 ~ 2026-05-15T02:30:00
- 品线/类目覆盖：firstType: 甲油胶=56207, 彩胶=36548, 假指甲=13014, 功能胶=11770, 款式创作=6913; secondType: 彩胶=53384, 混合套组=13844, 纯色=10197, 特色胶=6671, 甲片=6478; firstCategory: UV彩胶体系=70861, (空)=51167, UV功能胶体系=12336, 甲片延长体系=8391, 蘸粉亚克力体系=4700; secondCategory: 三步彩胶=63904, (空)=55034, 手部全贴=7669, 三步胶美甲工具套装=6316, 延长建构UV胶类=5959

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `id` | `varchar(32)` | 待确认 | 000400A49264A367; 00040C99ADA79C66; 00040FE4078D2996 | 样本5/5 |
| 2 | `firstType` | `varchar(50)` | 品线/类目 | 延长胶美甲; 配件; 彩胶 | 样本5/5 |
| 3 | `secondType` | `varchar(50)` | 品线/类目 | 延长胶; 美甲笔; 纯色 | 样本5/5 |
| 4 | `skuPersonName` | `varchar(50)` | 待确认 | 蔡东璇; 刘颖怡; 黄浩梅 | 样本5/5 |
| 5 | `brand` | `varchar(255)` | 品牌 | BT; TP | 样本5/5 |
| 6 | `salesMarket` | `varchar(255)` | 市场/站点/渠道 | US; TPNAILS-亚洲; beetles-欧洲 | 样本5/5 |
| 7 | `shop` | `varchar(255)` | 待确认 | beetles-US; TPNAILS-JP; beetles-DE | 样本5/5 |
| 8 | `sku` | `varchar(255)` | SKU / MSKU 编码 | BT-PG206US; BT-NB018JPN-TP; BT-CL589EU | 样本5/5 |
| 9 | `descriptions` | `varchar(255)` | 待确认 | USBT-PG206US; JPBT-NB018JPN-TP; DEBT-CL589EU | 样本5/5 |
| 10 | `damagedCount` | `int` | 待确认 | 0 | 样本5/5 |
| 11 | `destroyedCount` | `int` | 待确认 | 0 | 样本5/5 |
| 12 | `removeCount` | `int` | 待确认 | 0 | 样本5/5 |
| 13 | `amazonSalesCount` | `int` | 销售额/金额 | 18; 0; 30 | 样本5/5 |
| 14 | `orderReplacementCount` | `int` | 订单 | 0 | 样本5/5 |
| 15 | `channelDeliveryCount` | `int` | 市场/站点/渠道 | 0 | 样本5/5 |
| 16 | `salesCount` | `int` | 销售额/金额 | 18; 0; 30 | 样本5/5 |
| 17 | `salesAmount` | `decimal(11,4)` | 销售额/金额 | 494.8200; 0.0000; 505.1200 | 样本5/5 |
| 18 | `amazonReturnSoldCount` | `int` | 退款/退货 | 1; 0 | 样本5/5 |
| 19 | `amazonReturnNoSoldCount` | `int` | 退款/退货 | 0 | 样本5/5 |
| 20 | `returnCount` | `int` | 退款/退货 | 1; 0 | 样本5/5 |
| 21 | `returnAmount` | `decimal(11,4)` | 销售额/金额 | -29.9900; 0.0000; -16.8400 | 样本5/5 |
| 22 | `totalCount` | `int` | 待确认 | 17; 0; 30 | 样本5/5 |
| 23 | `salesAmountTotal` | `decimal(11,4)` | 销售额/金额 | 464.8300; 0.0000; 488.2800 | 样本5/5 |
| 24 | `returnRate` | `decimal(11,4)` | 退款/退货 | 0.0556; 0.0000 | 样本5/5 |
| 25 | `fbaInventoryCredit` | `decimal(11,4)` | 库存 | 0.0100; 0.0000 | 样本5/5 |
| 26 | `shippingCredits` | `decimal(11,4)` | 待确认 | 3.5300; 0.0000; 27.3700 | 样本5/5 |
| 27 | `giftWrapCredits` | `decimal(11,4)` | 待确认 | 0.0000 | 样本5/5 |
| 28 | `promotionalRebates` | `decimal(11,4)` | 待确认 | -3.0000; 0.0000; -25.0400 | 样本5/5 |
| 29 | `totalRevenue` | `decimal(11,4)` | 销售额/金额 | 465.3700; 0.0000; 490.6100 | 样本5/5 |
| 30 | `sellingFees` | `decimal(11,4)` | 成本/费用 | 70.2000; 0.0000; 89.2700 | 样本5/5 |
| 31 | `fbaFees` | `decimal(11,4)` | 成本/费用 | 110.0900; 0.0000; 111.4000 | 样本5/5 |
| 32 | `damageRepair` | `decimal(11,4)` | 待确认 | 0.0000 | 样本5/5 |
| 33 | `subscriptionFee` | `decimal(11,4)` | 成本/费用 | 2.3400; 0.9700; 0.0000 | 样本5/5 |
| 34 | `transportService` | `decimal(11,4)` | 待确认 | 0.0000 | 样本5/5 |
| 35 | `warehousingFee` | `decimal(11,4)` | 成本/费用 | 0.0000 | 样本5/5 |
| 36 | `removalFee` | `decimal(11,4)` | 成本/费用 | 2.9300; 0.0000 | 样本5/5 |
| 37 | `generalStorageFree` | `decimal(11,4)` | 待确认 | 29.5600; 2.7500; 0.0000 | 样本5/5 |
| 38 | `adjustmentTerm` | `int` | 关键词/搜索词 | 0 | 样本5/5 |
| 39 | `instantDeathFee` | `decimal(11,4)` | 成本/费用 | 0.1400; 0.0000 | 样本5/5 |
| 40 | `couponFee` | `decimal(11,4)` | 成本/费用 | 0.1700; 0.0000 | 样本5/5 |
| 41 | `inSitePromotionFee` | `decimal(11,4)` | 市场/站点/渠道 | 2.3561; 0.0000 | 样本5/5 |
| 42 | `offSitePromotionFee` | `decimal(11,4)` | 市场/站点/渠道 | 0.1268; 0.0000 | 样本5/5 |
| 43 | `productUnitCost` | `decimal(11,4)` | 产品/名称 | 3.6932; 1.6589; 0.5823 | 样本5/5 |
| 44 | `firstPassUnitCost` | `decimal(11,4)` | 成本/费用 | 1.1546; 0.1466; 0.3480 | 样本5/5 |
| 45 | `damageCost` | `decimal(11,4)` | 成本/费用 | 0.0000 | 样本5/5 |
| 46 | `destructionCost` | `decimal(11,4)` | 成本/费用 | 0.0000 | 样本5/5 |
| 47 | `multiChannelDeliveryCost` | `decimal(11,4)` | 市场/站点/渠道 | 0.0000 | 样本5/5 |
| 48 | `productTotalCost` | `decimal(11,4)` | 产品/名称 | 62.7837; 0.0000; 11.5404 | 样本5/5 |
| 49 | `firstPassTotalCost` | `decimal(11,4)` | 成本/费用 | 19.6278; 0.0000; 2.2188 | 样本5/5 |
| 50 | `amazonTkSkuCost` | `decimal(11,4)` | 成本/费用 | 0.0000 | 样本5/5 |
| 51 | `thirdPartyStorageFee` | `decimal(11,4)` | 成本/费用 | 0.0000 | 样本5/5 |
| 52 | `otherFree` | `decimal(11,4)` | 待确认 | 0.0000 | 样本5/5 |
| 53 | `operatingProfit` | `decimal(11,4)` | 利润/毛利 | 165.0456; -7.2600; 0.0000 | 样本5/5 |
| 54 | `grossProfit` | `decimal(11,4)` | 利润/毛利 | 0.3547; 0.0000; 0.5656 | 样本5/5 |
| 55 | `oxCtime` | `datetime` | 待确认 | 2025-03-31T19:22:07; 2026-02-14T14:56:16; 2026-01-13T13:57:16 | 样本5/5 |
| 56 | `oxCuname` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 57 | `oxCuid` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 58 | `oxLtime` | `datetime` | 待确认 | 2025-03-31T19:22:07; 2026-02-14T14:56:16; 2026-01-13T13:57:16 | 样本5/5 |
| 59 | `oxLuname` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 60 | `oxLuid` | `varchar(50)` | 待确认 |  | 样本0/5 |
| 61 | `deleted` | `varchar(10)` | 待确认 | 0 | 样本5/5 |
| 62 | `month` | `varchar(7)` | 日期/月份 | 2024-05; 2026-01; 2025-12 | 样本5/5 |
| 63 | `firstCategory` | `varchar(50)` | 品线/类目 | UV功能胶体系 | 样本1/5 |
| 64 | `secondCategory` | `varchar(50)` | 品线/类目 | 延长建构UV胶类 | 样本1/5 |
| 65 | `thirdCategory` | `varchar(50)` | 品线/类目 | 延长胶鼠标灯工具套组 | 样本1/5 |
| 66 | `productCommonName` | `varchar(150)` | 产品/名称 | 12色延长胶; 多功能彩绘美甲笔套组 | 样本2/5 |
| 67 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T02:30:00 | 样本5/5 |

### T6: ads.ads_mkt_month_sid_asin_metrics_summary
- 状态：✅ 可访问
- 行数：25146316
- 时间范围：time_day: 2022-01-01T00:00:00 ~ 2026-05-01T00:00:00; etl_time: 2026-05-15T09:02:06 ~ 2026-05-15T09:02:35
- 品线/类目覆盖：firstType: (空)=15536976, 彩胶=5363228, 假指甲=749788, 功能胶=730496, 穿戴甲=604370; secondType: (空)=15536976, 混合套组=2151864, 纯色=1766362, 特色胶=902486, 透色=538486; detailType: (空)=15536976, 1色=2474914, 6色=2136888, 20色=926042, 甲片延长套组=262106; firstTypePrincipal_id: (空)=25146316

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `time_day` | `datetime` | 日期/月份 | 2024-01-01T00:00:00 | 样本5/5 |
| 2 | `year_month` | `varchar(255)` | 日期/月份 | 1 | 样本5/5 |
| 3 | `channel` | `varchar(32)` | 市场/站点/渠道 | AMAZON | 样本5/5 |
| 4 | `brand_id` | `varchar(64)` | 品牌 | BT | 样本5/5 |
| 5 | `brand_name` | `varchar(64)` | 品牌 | beetles | 样本5/5 |
| 6 | `site_id` | `varchar(64)` | 市场/站点/渠道 | EU; NA | 样本5/5 |
| 7 | `site_name` | `varchar(64)` | 市场/站点/渠道 | 欧洲; 北美 | 样本5/5 |
| 8 | `country_code` | `varchar(64)` | 市场/站点/渠道 | BE; SE; CA | 样本5/5 |
| 9 | `country_name` | `varchar(64)` | 市场/站点/渠道 | 比利时; 瑞典; 加拿大 | 样本5/5 |
| 10 | `sid` | `varchar(64)` | 待确认 | 120; 110; 102 | 样本5/5 |
| 11 | `sid_name` | `varchar(64)` | 产品/名称 | beetles-BE; beetles-SE; beetles-CA | 样本5/5 |
| 12 | `asin` | `varchar(64)` | Amazon ASIN | B094NNV2PD; B0C4GDLFS3; B0CHBB9S4J | 样本5/5 |
| 13 | `platform_listing_status` | `varchar(64)` | 待确认 | 字段删除 | 样本5/5 |
| 14 | `firstType` | `varchar(64)` | 品线/类目 | 彩胶; 功能胶; 穿戴甲 | 样本5/5 |
| 15 | `secondType` | `varchar(64)` | 品线/类目 | 混合套组; 功能胶套组; 一步胶 | 样本5/5 |
| 16 | `detailType` | `varchar(64)` | 品线/类目 | 20色; 底胶+封层; 封层2支 | 样本5/5 |
| 17 | `firstTypePrincipal_id` | `varchar(64)` | 品线/类目 |  | 样本0/5 |
| 18 | `firstTypePrincipal_name` | `varchar(64)` | 产品/名称 | 黄浩梅; 潘希琳; 黄梓绵 | 样本5/5 |
| 19 | `secondTypePrincipal_id` | `varchar(64)` | 品线/类目 |  | 样本0/5 |
| 20 | `secondTypePrincipal_name` | `varchar(64)` | 产品/名称 | 黄浩梅; 潘希琳; 阳静 | 样本5/5 |
| 21 | `product_status` | `varchar(255)` | 产品/名称 | 老品 | 样本5/5 |
| 22 | `metrics_name` | `varchar(255)` | 产品/名称 | 月_亚马逊_店铺_asin_广告_广告花费 | 样本5/5 |
| 23 | `metrics_code` | `varchar(255)` | 待确认 | ato_month_amz_sid_asin_ad_AdSpend | 样本5/5 |
| 24 | `metrics_value` | `decimal(38,8)` | 待确认 | 0E-8 | 样本5/5 |
| 25 | `unit` | `varchar(255)` | 待确认 | USD | 样本5/5 |
| 26 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T09:02:06 | 样本5/5 |

指标码/指标名分布（Top 30）：

- `ato_month_amz_sid_asin_ad_OrderCount / 月_亚马逊_店铺_asin_广告_订单量`: 967166
- `ato_month_amz_sid_asin_ad_Clicks / 月_亚马逊_店铺_asin_广告_点击次数`: 967166
- `ato_month_amz_sid_asin_ad_SalesAmount / 月_亚马逊_店铺_asin_广告_销售额`: 967166
- `com_month_amz_sid_asin_ad_AdAvgOrderValue / 月_亚马逊_店铺_asin_广告_广告订单均价`: 967166
- `ato_month_amz_sid_asin_ad_DirectOrderCount / 月_亚马逊_店铺_asin_广告_直接订单量`: 967166
- `ato_month_amz_sid_asin_ad_AdOrderCount / 月_亚马逊_店铺_asin_广告_广告订单量`: 967166
- `ato_month_amz_sid_asin_ad_AdSpend / 月_亚马逊_店铺_asin_广告_广告花费`: 967166
- `com_month_amz_sid_asin_ad_Clicks/Session / 月_亚马逊_店铺_asin_广告_点击/session`: 967166
- `com_month_amz_sid_asin_ad_CTR / 月_亚马逊_店铺_asin_广告_CTR`: 967166
- `com_month_amz_sid_asin_ad_CPC / 月_亚马逊_店铺_asin_广告_CPC`: 967166
- `com_month_amz_sid_asin_ad_ACOAS / 月_亚马逊_店铺_asin_广告_ACOAS`: 967166
- `com_month_amz_sid_asin_ad_ROAS / 月_亚马逊_店铺_asin_广告_ROAS`: 967166
- `com_month_amz_sid_asin_ad_CVR / 月_亚马逊_店铺_asin_广告_总CVR`: 967166
- `ato_month_amz_sid_asin_ad_OtherSalesAmount / 月_亚马逊_店铺_asin_广告_Other销售额`: 967166
- `ato_month_amz_sid_asin_ad_Impressions / 月_亚马逊_店铺_asin_广告_展示次数`: 967166
- `ato_month_amz_sid_asin_ad_DirectSalesAmount / 月_亚马逊_店铺_asin_广告_直接销售额`: 967166
- `com_month_amz_sid_asin_ad_ASP / 月_亚马逊_店铺_asin_广告_ASP`: 967166
- `ato_month_amz_sid_asin_ad_Sales / 月_亚马逊_店铺_asin_广告_销量`: 967166
- `ato_month_amz_sid_asin_ad_AdSalesAmount / 月_亚马逊_店铺_asin_广告_广告销售额`: 967166
- `com_month_amz_sid_asin_ad_ACOS / 月_亚马逊_店铺_asin_广告_ACOS`: 967166
- `com_month_amz_sid_asin_ad_CPA / 月_亚马逊_店铺_asin_广告_CPA`: 967166
- `ato_month_amz_sid_asin_ad_SessionsTotal / 月_亚马逊_店铺_asin_广告_sessionsTotal`: 967166
- `com_month_amz_sid_asin_ad_DOSalesAmount / 月_亚马逊_店铺_asin_广告_直接+Other销售额`: 967166
- `com_month_amz_sid_asin_ad_AdCVR / 月_亚马逊_店铺_asin_广告_广告CVR`: 967166
- `com_month_amz_sid_asin_ad_ASOAS / 月_亚马逊_店铺_asin_广告_ASOAS`: 967166
- `com_month_amz_sid_asin_ad_DOACOAS / 月_亚马逊_店铺_asin_广告_ASOAS（直+other）`: 967166

### T7: ads.ads_mkt_day_search_term_sales_amount_cmp_agg
- 状态：✅ 可访问
- 行数：1385030
- 时间范围：sales_date: 2025-10-14 ~ 2026-05-14; syncTime:  ~ ; oxCtime: 2024-08-05T13:28:52 ~ 2025-10-16T21:29:13; oxLtime: 2024-08-08T14:57:19 ~ 2025-05-22T15:00:22
- 品线/类目覆盖：未识别品线/类目字段

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `sales_date` | `date` | 日期/月份 | 2025-10-14 | 样本5/5 |
| 2 | `brand` | `varchar(255)` | 品牌 | AIBRIT; AILLSA; AIMEILI | 样本5/5 |
| 3 | `searchWord` | `varchar(255)` | 关键词/搜索词 | black nail polish gel; base gel polish; kit para uñas de gel | 样本5/5 |
| 4 | `brand_sales` | `decimal(20,2)` | 品牌 | 64.00; 46.00; 31.00 | 样本5/5 |
| 5 | `keyword_sales` | `decimal(20,2)` | 销售额/金额 | 8075.00; 12331.00; 12010.00 | 样本5/5 |
| 6 | `brand_sales_share_percent` | `decimal(10,5)` | 品牌 | 0.00793; 0.00373; 0.00258 | 样本5/5 |
| 7 | `brand_sales_amount` | `decimal(20,2)` | 品牌 | 519.04; 367.54; 495.69 | 样本5/5 |
| 8 | `keyword_sales_amount` | `decimal(20,2)` | 销售额/金额 | 73629.71; 99913.82; 211353.87 | 样本5/5 |
| 9 | `brand_sales_amount_share_percent` | `decimal(10,5)` | 品牌 | 0.00705; 0.00368; 0.00235 | 样本5/5 |
| 10 | `oneTag` | `varchar(255)` | 待确认 | 彩胶; 功能胶; 初学者套组 | 样本5/5 |
| 11 | `twoTag` | `varchar(255)` | 待确认 | 彩胶; 底胶; 彩胶初学者套装 | 样本5/5 |
| 12 | `threeTag` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 13 | `fourTag` | `varchar(255)` | 待确认 | black; 普通底胶 | 样本3/5 |
| 14 | `fiveTag` | `varchar(255)` | 待确认 | 无匹配节点 | 样本3/5 |
| 15 | `sixTag` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 16 | `chargePerson` | `varchar(255)` | 待确认 | 1 | 样本5/5 |
| 17 | `status` | `varchar(50)` | 待确认 | 64 | 样本5/5 |
| 18 | `syncTime` | `datetime` | 待确认 |  | 样本0/5 |
| 19 | `oxCtime` | `datetime` | 待确认 | 2024-08-05T13:28:52 | 样本5/5 |
| 20 | `oxLtime` | `datetime` | 待确认 | 2025-05-06T10:51:14; 2025-05-06T10:35:16; 2025-05-06T11:18:07 | 样本3/5 |
| 21 | `oxCuname` | `varchar(255)` | 待确认 | 曾利云 | 样本3/5 |
| 22 | `oxCuid` | `varchar(255)` | 待确认 | DB14289DC60A712B | 样本3/5 |
| 23 | `oxLuid` | `varchar(255)` | 待确认 | DB14289DC60A712B | 样本3/5 |
| 24 | `oxLuname` | `varchar(255)` | 待确认 | 曾利云 | 样本3/5 |
| 25 | `deleted` | `tinyint` | 待确认 | 0 | 样本5/5 |
| 26 | `oxCorgId` | `varchar(255)` | 待确认 | C064CA139F6AEDF4 | 样本3/5 |
| 27 | `oxCorgBsid` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 28 | `oxCdeptId` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 29 | `oxCdeptBsid` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 30 | `oxCorgName` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 31 | `oxCdeptName` | `varchar(255)` | 待确认 |  | 样本0/5 |
| 32 | `minDate` | `date` | 待确认 | 2022-09-04; 2022-09-25; 2023-03-19 | 样本5/5 |
| 33 | `maxDate` | `date` | 待确认 | 2026-04-19; 2026-04-26 | 样本5/5 |
| 34 | `minCount` | `int` | 待确认 | 667; 83; 529 | 样本5/5 |
| 35 | `maxCount` | `int` | 待确认 | 3752; 30880; 688 | 样本5/5 |
| 36 | `etl_time` | `date` | 日期/月份 | 2026-05-14 | 样本5/5 |

### T8: ods.ods_pacvue_month_keyword_sov_di
- 状态：✅ 可访问
- 行数：55988
- 时间范围：start_date: 2025-01-01 ~ 2026-04-01; end_date: 2025-01-31 ~ 2026-04-30; crawl_time: 2025-12-23T18:08:29 ~ 2026-05-05T08:30:22
- 品线/类目覆盖：sov_category: NAIL POLISH=55988

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `start_date` | `date` | 日期/月份 | 2025-05-01 | 样本5/5 |
| 2 | `end_date` | `date` | 日期/月份 | 2025-05-31 | 样本5/5 |
| 3 | `keyword` | `varchar(500)` | 关键词/搜索词 | 3d gel nail art; 3d gel nail art sculpture | 样本5/5 |
| 4 | `sov_category` | `varchar(200)` | 份额 | NAIL POLISH | 样本5/5 |
| 5 | `market` | `varchar(200)` | 市场/站点/渠道 | US | 样本5/5 |
| 6 | `brand` | `varchar(100)` | 品牌 | MAGIC ARMOR; beetles Gel Polish; UNA GELLA | 样本5/5 |
| 7 | `mobile_total_sov` | `decimal(9,4)` | 份额 | 0.0261; 0.0334; 0.0431 | 样本5/5 |
| 8 | `mobile_paid_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0189; 0.0538 | 样本5/5 |
| 9 | `mobile_sp_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0069; 0.0888 | 样本5/5 |
| 10 | `mobile_top_search_sp_sov` | `decimal(9,4)` | 关键词/搜索词 | 0.0000; 0.2712 | 样本5/5 |
| 11 | `mobile_rest_search_sp_sov` | `decimal(9,4)` | 关键词/搜索词 | 0.0000; 0.0087; 0.0420 | 样本5/5 |
| 12 | `mobile_sb_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0373; 0.0019 | 样本5/5 |
| 13 | `mobile_top_sb_sov` | `decimal(9,4)` | 份额 | 0.0000 | 样本5/5 |
| 14 | `mobile_sbp_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0412; 0.0021 | 样本5/5 |
| 15 | `mobile_top_sbp_sov` | `decimal(9,4)` | 份额 | 0.0000 | 样本5/5 |
| 16 | `mobile_sbv_sov` | `decimal(9,4)` | 份额 | 0.0000 | 样本5/5 |
| 17 | `mobile_top_sbv_sov` | `decimal(9,4)` | 份额 | 0.0000 | 样本5/5 |
| 18 | `mobile_ads_frequency` | `decimal(9,4)` | 待确认 | 0.0000; 0.2680; 0.6701 | 样本5/5 |
| 19 | `mobile_organic_sov` | `decimal(9,4)` | 份额 | 0.0425; 0.0364; 0.0437 | 样本5/5 |
| 20 | `rank` | `int` | 排名 | 25000; 327210 | 样本5/5 |
| 21 | `mobile_top5_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.1278; 0.0990 | 样本5/5 |
| 22 | `mobile_top10_sov` | `decimal(9,4)` | 份额 | 0.0093; 0.1010; 0.0668 | 样本5/5 |
| 23 | `mobile_top15_sov` | `decimal(9,4)` | 份额 | 0.0429; 0.0702; 0.0563 | 样本5/5 |
| 24 | `mobile_top5_sp_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0080; 0.1334 | 样本5/5 |
| 25 | `mobile_top10_sp_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0069; 0.0889 | 样本5/5 |
| 26 | `mobile_top15_sp_sov` | `decimal(9,4)` | 份额 | 0.0000; 0.0069; 0.0888 | 样本5/5 |
| 27 | `mobile_top5_organic_sov` | `decimal(9,4)` | 份额 | 0.0021; 0.2000; 0.0000 | 样本5/5 |
| 28 | `mobile_top10_organic_sov` | `decimal(9,4)` | 份额 | 0.0727; 0.1000; 0.0180 | 样本5/5 |
| 29 | `mobile_top15_organic_sov` | `decimal(9,4)` | 份额 | 0.0623; 0.0672; 0.0523 | 样本5/5 |
| 30 | `crawl_time` | `datetime` | 日期/月份 | 2025-12-24T11:20:55 | 样本5/5 |

### T9: ods.ods_sqt_bi_review_df
- 状态：✅ 可访问
- 行数：73684
- 时间范围：dateStart: 2024-01-01 ~ 2026-05-04; dateEnd: 2024-01-07 ~ 2026-05-10; evaluationTime: 2024-01-01 ~ 2026-05-10; oxCtime: 2024-10-22T16:01:26 ~ 2026-05-09T17:14:11
- 品线/类目覆盖：firstType: 彩胶=26132, 功能胶=15672, 假指甲=8591, 彩胶初学者套装=6082, 穿戴甲=4064; secondType: 混合套组=12021, 纯色=6960, 功能胶套组=5644, 胶水=4161, 特色胶=3664; detailType: 6色=10903, 1色=9758, 20色=6237, 甲片延长套组=3085, 底胶+封层=2656; firstCategory: UV彩胶体系=33382, UV功能胶体系=18390, 甲片延长体系=9182, 穿戴甲体系=4064, 指甲油体系=2356

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `id` | `varchar(32)` | 待确认 | 0004C4CC0A0D82CC; 0004F3D44C405E24; 001444AA7A6CC9CB | 样本5/5 |
| 2 | `years` | `int` | 待确认 | 2026; 2024; 2025 | 样本5/5 |
| 3 | `months` | `int` | 待确认 | 2; 6; 3 | 样本5/5 |
| 4 | `weeks` | `int` | 待确认 | 1; 3; 5 | 样本5/5 |
| 5 | `dateStart` | `date` | 评分/星级 | 2026-02-02; 2024-06-17; 2026-03-30 | 样本5/5 |
| 6 | `dateEnd` | `date` | 待确认 | 2026-02-08; 2024-06-23; 2026-04-05 | 样本5/5 |
| 7 | `country` | `varchar(32)` | 市场/站点/渠道 | 美国 | 样本5/5 |
| 8 | `siteName` | `varchar(32)` | 市场/站点/渠道 | beetles-US | 样本5/5 |
| 9 | `asin` | `varchar(64)` | Amazon ASIN | B0C6PZ9V26; B0CM6MWY4Y; B0CL4KRRS9 | 样本5/5 |
| 10 | `sku` | `varchar(64)` | SKU / MSKU 编码 | BT-CL730US; BT-DT015US; BT-FK050US | 样本5/5 |
| 11 | `firstType` | `varchar(64)` | 品线/类目 | 彩胶; 穿戴甲; 功能胶 | 样本5/5 |
| 12 | `secondType` | `varchar(64)` | 品线/类目 | 混合套组; UV穿戴甲; 功能胶套组 | 样本5/5 |
| 13 | `detailType` | `varchar(64)` | 品线/类目 | 6色; 150片; 蛋白结合剂+蛋白干燥剂 | 样本5/5 |
| 14 | `skuPrincipal` | `varchar(64)` | 待确认 | 谢晓敏暂接-1; 莫斯敏; 廖积秋 | 样本5/5 |
| 15 | `level` | `varchar(64)` | 评分/星级 | 5; 4 | 样本5/5 |
| 16 | `productTitle` | `varchar(640)` | 产品/名称 | beetles Nude Gel Polish - Nude Symphony 6 Colors Polish Set, Neutra...; Beetles Pre-French Tips Gel Nail Tips for Dark Skins- 4 in 1 150 PC...; Beetles Gel Polish 9 in 1 Nail Glue with New Formula, 0.5 Fl Oz Sup... | 样本3/5 |
| 17 | `reviewTitle` | `varchar(255)` | 产品/名称 | Love These!; I love these nails so thick & nail salon quality I will be order so...; Me gustó el deshidratador | 样本5/5 |
| 18 | `customer` | `varchar(640)` | 待确认 | Shawna Becker; Ieisha Small; Katiushka | 样本5/5 |
| 19 | `evaluationTime` | `varchar(32)` | 评论 | 2026-02-02; 2024-06-19; 2026-03-30 | 样本5/5 |
| 20 | `evaluation` | `text` | 评论 | I love this brand.  Very good quality for the price.  I have severa...; Me encantó el deshidratador de uñas, realmente me funcionó muy bien...; Love this product! Would totally buy agian. There is no need to wip... | 样本4/5 |
| 21 | `evaluationUrl` | `varchar(640)` | 链接 | https://www.amazon.com/gp/customer-reviews/R2R8YF6GB0WXPZ/ref=cm_cr...; https://www.amazon.com/gp/customer-reviews/R47S3I76EA4OA/ref=cm_cr_...; https://www.amazon.com/gp/customer-reviews/RCGYXEULY617S/ref=cm_cr_... | 样本3/5 |
| 22 | `evaluationPictureUrl` | `varchar(1280)` | 图片 URL | https://m.media-amazon.com/images/I/61-gzkIR6+L._SY88.jpg | 样本1/5 |
| 23 | `qty` | `int` | 数量/计数 | 1 | 样本5/5 |
| 24 | `bigType` | `varchar(255)` | 品线/类目 |  | 样本0/5 |
| 25 | `smallType` | `varchar(255)` | 品线/类目 |  | 样本0/5 |
| 26 | `isQuality` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 27 | `fileName` | `varchar(255)` | 待确认 | 2026.2.2-2.8review.xlsx; review总数据.xlsx; 20260330-0405review(1).xlsx | 样本5/5 |
| 28 | `oxCtime` | `datetime` | 待确认 |  | 样本0/5 |
| 29 | `oxCuname` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 30 | `oxCuid` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 31 | `oxLtime` | `datetime` | 待确认 |  | 样本0/5 |
| 32 | `oxLuid` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 33 | `oxLuname` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 34 | `deleted` | `tinyint` | 待确认 | 0 | 样本5/5 |
| 35 | `oxCorgId` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 36 | `oxCorgName` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 37 | `oxCdeptId` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 38 | `oxCdeptName` | `varchar(64)` | 待确认 |  | 样本0/5 |
| 39 | `firstCategory` | `varchar(255)` | 品线/类目 | UV彩胶体系; 穿戴甲体系; 护理卸除体系 | 样本5/5 |
| 40 | `secondCategory` | `varchar(255)` | 品线/类目 | 三步彩胶; 手部穿戴甲; 预处理用品 | 样本5/5 |
| 41 | `thirdCategory` | `varchar(255)` | 品线/类目 | 胶体混合套组; 预设计穿戴甲; 甲面处理类套组 | 样本5/5 |
| 42 | `productCommonName` | `varchar(255)` | 产品/名称 | 6色彩胶; 法式款-预设计穿戴甲; 蛋白干燥剂+蛋白结合剂 | 样本5/5 |
| 43 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T02:30:00 | 样本5/5 |

### T10a: ods.ods_sqt_bi_bi_channel_link_basic_option_df
- 状态：✅ 可访问
- 行数：7
- 时间范围：oxCtime: 2026-04-17T19:37:27 ~ 2026-04-17T19:37:27; oxLtime: 2026-04-20T09:53:03 ~ 2026-05-11T18:13:21; etl_time: 2026-05-15T02:30:00 ~ 2026-05-15T02:30:00
- 品线/类目覆盖：未识别品线/类目字段

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `id` | `int` | 待确认 | 17; 18; 20 | 样本5/5 |
| 2 | `field_name` | `varchar(50)` | 产品/名称 | 渠道类型; 渠道名称; 内容主题 | 样本5/5 |
| 3 | `channel_type` | `varchar(50)` | 市场/站点/渠道 | 社媒; 社群; KOL | 样本3/5 |
| 4 | `basic_option_value` | `varchar(500)` | 待确认 | 社媒;社群;KOL; Instagram;facebook;youtube;tiktok;pinterest; 技巧干货;款式教程;产品展示;促销宣传;品牌宣传;节日祝贺;转载kol;giveaway | 样本5/5 |
| 5 | `oxCtime` | `datetime` | 待确认 | 2026-04-17T19:37:27 | 样本5/5 |
| 6 | `oxCuid` | `varchar(32)` | 待确认 | 6994BA0C7259DE59 | 样本5/5 |
| 7 | `oxCuname` | `varchar(32)` | 待确认 | 陈景涛 | 样本5/5 |
| 8 | `oxLtime` | `datetime` | 待确认 | 2026-05-11T18:13:21 | 样本5/5 |
| 9 | `oxLuid` | `varchar(32)` | 待确认 | 96445171FFEF36D8 | 样本5/5 |
| 10 | `oxLuname` | `varchar(32)` | 待确认 | 蔡端榕 | 样本5/5 |
| 11 | `deleted` | `tinyint` | 待确认 | 0 | 样本5/5 |
| 12 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T02:30:00 | 样本5/5 |

### T10b: ods.ods_sqt_bi_bi_channel_link_df
- 状态：✅ 可访问
- 行数：774
- 时间范围：release_date: 2026-03-30 ~ 2026-05-21; oxCtime: 2026-04-17T19:45:10 ~ 2026-05-12T16:57:02; oxLtime: 2026-04-17T20:00:00 ~ 2026-05-13T10:22:10; etl_time: 2026-05-15T02:30:00 ~ 2026-05-15T02:30:00
- 品线/类目覆盖：未识别品线/类目字段

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `id` | `int` | 待确认 | 17; 18; 20 | 样本5/5 |
| 2 | `code` | `varchar(32)` | 待确认 | KO20260417029; KO20260420001; KO20260422001 | 样本5/5 |
| 3 | `release_date` | `date` | 日期/月份 | 2026-05-21; 2026-04-22; 2026-04-01 | 样本5/5 |
| 4 | `channel_type` | `varchar(50)` | 市场/站点/渠道 | 私域; 社媒; KOL | 样本5/5 |
| 5 | `channel_name` | `varchar(50)` | 市场/站点/渠道 | 社交群聊; Instagram; tiktok | 样本5/5 |
| 6 | `project_id` | `int` | 待确认 | 7; 25 | 样本5/5 |
| 7 | `manager` | `varchar(50)` | 待确认 | 陈景涛; 李伊芸; 何嘉怡 | 样本5/5 |
| 8 | `post_link` | `varchar(255)` | 链接 | http://www.xxx1.com; https://www.facebook.com/groups/beetlesbeautyartist; https://www.tiktok.com/@skibidylily/video/7623474269745433869 | 样本5/5 |
| 9 | `content_source` | `tinyint` | 待确认 | 0 | 样本2/5 |
| 10 | `cooperation_requirements` | `varchar(255)` | 待确认 | 推广帖;社媒挂链;商用授权;社媒转发授权; 推广帖;TKS挂车;商用授权;社媒转发授权 | 样本3/5 |
| 11 | `content_form` | `tinyint` | 待确认 | 0; 1 | 样本5/5 |
| 12 | `marketing_funnel_level` | `varchar(50)` | 市场/站点/渠道 | Loyalty/Advocacy; Interest; Awareness | 样本5/5 |
| 13 | `content_themes` | `varchar(255)` | 待确认 | 私域4; 款式教程; 品牌宣传; 促销宣传; 开箱;口播 | 样本5/5 |
| 14 | `is_high_quality_content` | `tinyint` | 待确认 | 1 | 样本2/5 |
| 15 | `oxCtime` | `datetime` | 待确认 | 2026-04-17T20:21:52; 2026-04-20T10:15:49; 2026-04-22T14:46:53 | 样本5/5 |
| 16 | `oxCuid` | `varchar(32)` | 待确认 | 6994BA0C7259DE59; 05C4894A36822B24; 96445171FFEF36D8 | 样本5/5 |
| 17 | `oxCuname` | `varchar(32)` | 待确认 | 陈景涛; 陈静珊; 蔡端榕 | 样本5/5 |
| 18 | `oxLtime` | `datetime` | 待确认 | 2026-04-17T20:21:52; 2026-04-20T10:15:49; 2026-04-29T16:13:52 | 样本5/5 |
| 19 | `oxLuid` | `varchar(32)` | 待确认 | 6994BA0C7259DE59; 96445171FFEF36D8 | 样本5/5 |
| 20 | `oxLuname` | `varchar(32)` | 待确认 | 陈景涛; 蔡端榕 | 样本5/5 |
| 21 | `deleted` | `tinyint` | 待确认 | 1; 0 | 样本5/5 |
| 22 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T02:30:00 | 样本5/5 |

### T10c: ods.ods_sqt_bi_bi_channel_link_msku_df
- 状态：✅ 可访问
- 行数：1408
- 时间范围：oxCtime:  ~ ; oxLtime:  ~ ; etl_time: 2026-05-15T02:30:00 ~ 2026-05-15T02:30:00
- 品线/类目覆盖：first_type: 彩胶=534, 穿戴甲=384, 假指甲=116, 彩胶初学者套装=111, 配件=95; second_type: 混合套组=282, 穿戴甲款式=267, 纯色=133, 特色胶=116, UV穿戴甲=115

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `id` | `int` | 待确认 | 52; 62; 68 | 样本5/5 |
| 2 | `channel_link_id` | `int` | 市场/站点/渠道 | 15; 24; 30 | 样本5/5 |
| 3 | `msku` | `varchar(50)` | SKU / MSKU 编码 | BT-ST316US; BT-SBG001US; BT-CLH1591US | 样本5/5 |
| 4 | `first_type` | `varchar(50)` | 品线/类目 | 彩胶初学者套装; 构建美甲; 彩胶 | 样本5/5 |
| 5 | `second_type` | `varchar(50)` | 品线/类目 | 鼠标灯套装; 捏捏胶; 纯色 | 样本5/5 |
| 6 | `oxCtime` | `datetime` | 待确认 |  | 样本0/5 |
| 7 | `oxCuid` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 8 | `oxCuname` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 9 | `oxLtime` | `datetime` | 待确认 |  | 样本0/5 |
| 10 | `oxLuid` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 11 | `oxLuname` | `varchar(32)` | 待确认 |  | 样本0/5 |
| 12 | `deleted` | `tinyint` | 待确认 | 1 | 样本5/5 |
| 13 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T02:30:00 | 样本5/5 |

### T10d: ods.ods_sqt_bi_bi_channel_link_project_df
- 状态：✅ 可访问
- 行数：23
- 时间范围：oxCtime: 2026-04-17T19:39:55 ~ 2026-05-06T17:40:11; oxLtime: 2026-04-20T16:13:03 ~ 2026-05-09T16:33:42; etl_time: 2026-05-15T02:30:00 ~ 2026-05-15T02:30:00
- 品线/类目覆盖：未识别品线/类目字段

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率估计 |
|---:|---|---|---|---|---|
| 1 | `id` | `int` | 待确认 | 10; 17; 18 | 样本5/5 |
| 2 | `project_name` | `varchar(50)` | 产品/名称 | ST; 2026美甲灯; 款式创作 | 样本5/5 |
| 3 | `status` | `tinyint` | 待确认 | 0; 1 | 样本5/5 |
| 4 | `oxCtime` | `datetime` | 待确认 | 2026-04-20T16:13:03; 2026-04-20T16:15:12; 2026-05-06T17:40:11 | 样本5/5 |
| 5 | `oxCuid` | `varchar(32)` | 待确认 | 96445171FFEF36D8; 6DD4F129806FA259 | 样本5/5 |
| 6 | `oxCuname` | `varchar(32)` | 待确认 | 蔡端榕; 薛小满 | 样本5/5 |
| 7 | `oxLtime` | `datetime` | 待确认 | 2026-04-29T16:05:24; 2026-05-09T16:33:42; 2026-05-06T17:40:11 | 样本5/5 |
| 8 | `oxLuid` | `varchar(32)` | 待确认 | 96445171FFEF36D8; 6DD4F129806FA259 | 样本5/5 |
| 9 | `oxLuname` | `varchar(32)` | 待确认 | 蔡端榕; 薛小满 | 样本5/5 |
| 10 | `deleted` | `tinyint` | 待确认 | 1; 0 | 样本5/5 |
| 11 | `etl_time` | `datetime` | 日期/月份 | 2026-05-15T02:30:00 | 样本5/5 |

## 3. 底座覆盖度比对

| 底座 | 字段# | 需求字段 | 状态 | 匹配源表.字段 | 加工说明 |
|---|---|---|---|---|---|
| ❶ SKU/ASIN主数据 | 1.1 | SKU（内部编码） | ✅ 直接可用 | `T1 dim.dim_sku_product_df.msku`<br>`T1 dim.dim_sku_product_df.country_sku`<br>`T1 dim.dim_sku_product_df.warehouse_sku`<br>`T1 dim.dim_sku_product_df.reference_sku`<br>`T1 dim.dim_sku_product_df.sku_operator_id`<br>`T1 dim.dim_sku_product_df.sku_operator_name`<br>`T1 dim.dim_sku_product_df.merged_msku`<br>`T1 dim.dim_sku_product_df.fnSku` | T1 提供内部 SKU；竞品侧通常无内部 SKU。 |
| ❶ SKU/ASIN主数据 | 1.2 | ASIN | 🔄 多源可选 | `T1 dim.dim_sku_product_df.asin`<br>`T2 dws.dws_pro_competition_product_info_basic_df.asin` | BT 用 T1/T2；竞品用 T2。 |
| ❶ SKU/ASIN主数据 | 1.3 | 产品名 / Title | 🔄 多源可选 | `T1 dim.dim_sku_product_df.materialName`<br>`T1 dim.dim_sku_product_df.product_details`<br>`T1 dim.dim_sku_product_df.onepage_name`<br>`T1 dim.dim_sku_product_df.brand_name`<br>`T1 dim.dim_sku_product_df.site_name`<br>`T1 dim.dim_sku_product_df.country_name`<br>`T1 dim.dim_sku_product_df.currency_name`<br>`T1 dim.dim_sku_product_df.shop_name_standard_short` | T2.title 偏 Amazon 标题；T1 偏内部物料/产品名。 |
| ❶ SKU/ASIN主数据 | 1.4 | 品牌 | 🔄 多源可选 | `T1 dim.dim_sku_product_df.brand_name`<br>`T1 dim.dim_sku_product_df.brand_id`<br>`T2 dws.dws_pro_competition_product_info_basic_df.brand` | BT 和竞品均有品牌字段。 |
| ❶ SKU/ASIN主数据 | 1.5 | 胶体细分（8类） | 🔧 需加工 | `T1 dim.dim_sku_product_df.firstType`<br>`T1 dim.dim_sku_product_df.secondType`<br>`T1 dim.dim_sku_product_df.detailType`<br>`T1 dim.dim_sku_product_df.firstTypePrincipal_id`<br>`T1 dim.dim_sku_product_df.firstTypePrincipal_name`<br>`T1 dim.dim_sku_product_df.secondTypePrincipal_id`<br>`T1 dim.dim_sku_product_df.secondTypePrincipal_name`<br>`T2 dws.dws_pro_competition_product_info_basic_df.first_type` | 需映射到 8 类胶体口径。 |
| ❶ SKU/ASIN主数据 | 1.6 | 颜色族（10族） | 🔧 需加工 | `T1 dim.dim_sku_product_df.color_detail`<br>`T1 dim.dim_sku_product_df.color_selector`<br>`T1 dim.dim_sku_product_df.color_concept_document_buyer`<br>`T1 dim.dim_sku_product_df.color_concept_document_buyer_name`<br>`T1 dim.dim_sku_product_df.color_concept_document_buyer_creator`<br>`T2 dws.dws_pro_competition_product_info_basic_df.color_gel_color`<br>`T2 dws.dws_pro_competition_product_info_basic_df.nail_lamp_color`<br>`T2 dws.dws_pro_competition_product_info_basic_df.st_color_gel_count` | 需归一到 10 个颜色族。 |
| ❶ SKU/ASIN主数据 | 1.7 | 颜色支数 | 🔧 需加工 | `T1 dim.dim_sku_product_df.detailType`<br>`T1 dim.dim_sku_product_df.product_details`<br>`T2 dws.dws_pro_competition_product_info_basic_df.color_gel_quantity`<br>`T2 dws.dws_pro_competition_product_info_basic_df.detail_type`<br>`T2 dws.dws_pro_competition_product_info_basic_df.nail_polish_quantity`<br>`T2 dws.dws_pro_competition_product_info_basic_df.eyelashes_quantity` | 需解析支数并归档。 |
| ❶ SKU/ASIN主数据 | 1.8 | 价格段 | 🔧 需加工 | `T1 dim.dim_sku_product_df.listing_price_usd`<br>`T1 dim.dim_sku_product_df.standard_price_usd`<br>`T1 dim.dim_sku_product_df.planned_sale_price`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.price_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.price_from_ghostseller_r`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.price_from_by_m`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.price_from_by_c`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.price_from_by_p` | 用价格/ASP 分桶；竞品主数据未必有静态价格。 |
| ❶ SKU/ASIN主数据 | 1.9 | 容量 | 🔧 需加工 | `T1 dim.dim_sku_product_df.filling_qty`<br>`T1 dim.dim_sku_product_df.kit_filling_qty`<br>`T1 dim.dim_sku_product_df.product_details`<br>`T2 dws.dws_pro_competition_product_info_basic_df.color_gel_net_volume`<br>`T2 dws.dws_pro_competition_product_info_basic_df.utility_gel_function_set_volume` | T2 彩胶容量较直接；T1 可能需要从规格文本解析。 |
| ❶ SKU/ASIN主数据 | 1.10 | 是否 HEMA | 🔧 需加工 | `T1 dim.dim_sku_product_df.contains_HEMA`<br>`T2 dws.dws_pro_competition_product_info_basic_df.color_gel_is_hema_free`<br>`T2 dws.dws_pro_competition_product_info_basic_df.utility_is_hema_free` | T1 为是否含 HEMA；T2 为 HEMA-free，需统一方向。 |
| ❶ SKU/ASIN主数据 | 1.11 | 是否 TPO | ❌ 缺失 |  | 未命中 TPO 字段时需外部合规表补充。 |
| ❶ SKU/ASIN主数据 | 1.12 | 是否一色一印 | 🔧 需加工 | `T1 dim.dim_sku_product_df.has_t_mark`<br>`T2 dws.dws_pro_competition_product_info_basic_df.color_gel_one_color_one_impression` | T2 彩胶字段较明确；T1 近似字段需业务确认。 |
| ❶ SKU/ASIN主数据 | 1.13 | 上市日期 | 🔧 需加工 | `T1 dim.dim_sku_product_df.listing_time`<br>`T1 dim.dim_sku_product_df.first_order_time`<br>`T1 dim.dim_sku_product_df.amazon_first_order_time`<br>`T1 dim.dim_sku_product_df.platform_listing_status_code`<br>`T1 dim.dim_sku_product_df.platform_listing_status_name`<br>`T1 dim.dim_sku_product_df.operation_listing_status`<br>`T1 dim.dim_sku_product_df.listing_currency`<br>`T1 dim.dim_sku_product_df.listing_price_usd` | 需明确按上架、首单还是采集时间作为上市日期。 |
| ❶ SKU/ASIN主数据 | 1.14 | 新老品标识 | ✅ 直接可用 | `T1 dim.dim_sku_product_df.new_product_tag`<br>`T1 dim.dim_sku_product_df.product_status`<br>`T1 dim.dim_sku_product_df.shop_status`<br>`T1 dim.dim_sku_product_df.platform_listing_status_code`<br>`T1 dim.dim_sku_product_df.platform_listing_status_name`<br>`T1 dim.dim_sku_product_df.operation_listing_status`<br>`T1 dim.dim_sku_product_df.product_line_status` | T1 内部口径。 |
| ❶ SKU/ASIN主数据 | 1.15 | 图片 URL | 🔄 多源可选 | `T1 dim.dim_sku_product_df.main_image_url`<br>`T1 dim.dim_sku_product_df.product_initiation_attachment_image`<br>`T2 dws.dws_pro_competition_product_info_basic_df.image_url` | T2 可覆盖竞品；T1 可覆盖 BT 内部。 |
| ❶ SKU/ASIN主数据 | 1.16 | 产品链接 | 🔧 需加工 | `T1 dim.dim_sku_product_df.onepage_url` | 已有 URL/ASIN，可按市场生成 Amazon 链接，需校验国家域名。 |
| ❶ SKU/ASIN主数据 | 1.17 | 配方版本 | 🔧 需加工 | `T1 dim.dim_sku_product_df.latest_bom`<br>`T1 dim.dim_sku_product_df.single_level_bom`<br>`T1 dim.dim_sku_product_df.multi_level_bom`<br>`T1 dim.dim_sku_product_df.final_version`<br>`T1 dim.dim_sku_product_df.final_version_name`<br>`T1 dim.dim_sku_product_df.final_version_creator` | BOM/终版字段是否等同配方版本需研发确认。 |
| ❶ SKU/ASIN主数据 | 1.18 | HEMA/TPO 替换进度 | ❌ 缺失 |  | HEMA/TPO 成分字段不等于替换进度；未见进度字段时需项目进度表。 |
| ❶ SKU/ASIN主数据 | 1.19 | 适用市场 | 🔄 多源可选 | `T1 dim.dim_sku_product_df.country_code`<br>`T1 dim.dim_sku_product_df.site_id`<br>`T1 dim.dim_sku_product_df.site_name`<br>`T1 dim.dim_sku_product_df.country_name`<br>`T1 dim.dim_sku_product_df.country_sku`<br>`T2 dws.dws_pro_competition_product_info_basic_df.country_code` | 按 country/site 统一 US/EU 等市场口径。 |
| ❶ SKU/ASIN主数据 | 1.20 | 法规风险等级 | ❌ 缺失 |  | 未命中风险等级字段时需合规系统补充。 |
| ❶ SKU/ASIN主数据 | 1.21 | SKU↔ASIN 映射关系 | 🔧 需加工 | `T1 dim.dim_sku_product_df.asin`<br>`T1 dim.dim_sku_product_df.msku`<br>`T1 dim.dim_sku_product_df.country_sku`<br>`T1 dim.dim_sku_product_df.warehouse_sku`<br>`T1 dim.dim_sku_product_df.reference_sku`<br>`T1 dim.dim_sku_product_df.sku_operator_id`<br>`T1 dim.dim_sku_product_df.sku_operator_name`<br>`T1 dim.dim_sku_product_df.merged_msku` | T1 可构造 SKU-ASIN 映射；与 T2 通过 ASIN 关联。 |
| ❷ 月度销售事实 | 2.1 | 月份 | ✅ 直接可用 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.s_date`<br>`T4 dws.dws_profit_month_realtime_report_di.statistical_time` | 需统一为 YYYY-MM。 |
| ❷ 月度销售事实 | 2.2 | SKU / ASIN | 🔄 多源可选 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.asin`<br>`T4 dws.dws_profit_month_realtime_report_di.sku`<br>`T4 dws.dws_profit_month_realtime_report_di.asin`<br>`T4 dws.dws_profit_month_realtime_report_di.sku_index`<br>`T4 dws.dws_profit_month_realtime_report_di.firstSkuPrincipal`<br>`T1 dim.dim_sku_product_df.asin`<br>`T1 dim.dim_sku_product_df.msku`<br>`T1 dim.dim_sku_product_df.country_sku` | 成本表若只有 SKU，需要 T1 补 ASIN。 |
| ❷ 月度销售事实 | 2.3 | 销额 | 🔄 多源可选 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.amount_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.amount_from_by`<br>`T4 dws.dws_profit_month_realtime_report_di.sales_revenue`<br>`T4 dws.dws_profit_month_realtime_report_di.shipping_price_amount` | T3 是竞品销售宽表；T4 是 BT 利润口径。 |
| ❷ 月度销售事实 | 2.4 | 销量 | 🔄 多源可选 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_by`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_season`<br>`T4 dws.dws_profit_month_realtime_report_di.sales_volume`<br>`T4 dws.dws_profit_month_realtime_report_di.sales_revenue`<br>`T4 dws.dws_profit_month_realtime_report_di.sales_return` | 需区分 sales 数量与 sales 金额指标名。 |
| ❷ 月度销售事实 | 2.5 | ASP（均价） | 🔧 需加工 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.asp_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.asp_from_by` | 优先直接 ASP；否则销额/销量计算。 |
| ❷ 月度销售事实 | 2.6 | 订单数 | ✅ 直接可用 | `T4 dws.dws_profit_month_realtime_report_di.order_count` | 月度订单字段。 |
| ❷ 月度销售事实 | 2.7 | GMV（总交易额） | 🔧 需加工 | `T4 dws.dws_profit_month_realtime_report_di.sales_revenue`<br>`T4 dws.dws_profit_month_realtime_report_di.total_income` | 需确认 GMV 是退款前销售额还是平台总交易额。 |
| ❷ 月度销售事实 | 2.8 | 退款/退货金额 | ✅ 直接可用 | `T4 dws.dws_profit_month_realtime_report_di.sales_return`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_returns_saleable_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_returns_unsaleable_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.shipping_revenue_refund`<br>`T4 dws.dws_profit_month_realtime_report_di.gift_wrap_refund`<br>`T4 dws.dws_profit_month_realtime_report_di.promotion_discount_refund`<br>`T4 dws.dws_profit_month_realtime_report_di.commission_refund`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_transaction_fee_refunds` | 若有多项退款字段需合并。 |
| ❷ 月度销售事实 | 2.9 | 净销售额（NCM） | ✅ 直接可用 | `T4 dws.dws_profit_month_realtime_report_di.total_income` | 需与财务 NCM 口径复核。 |
| ❷ 月度销售事实 | 2.10 | 毛利 | 🔄 多源可选 | `T4 dws.dws_profit_month_realtime_report_di.gross_profit`<br>`T4 dws.dws_profit_month_realtime_report_di.gross_profit_rate`<br>`T4 dws.dws_profit_month_realtime_report_di.pre_promotion_profit`<br>`T4 dws.dws_profit_month_realtime_report_di.pre_promotion_profit_rate`<br>`T4 dws.dws_profit_month_realtime_report_di.operation_bonus_profit`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.operatingProfit`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.grossProfit` | T3/T4/T5 均可能有利润口径，优先财务表。 |
| ❷ 月度销售事实 | 2.11 | 利润率 | 🔧 需加工 | `T4 dws.dws_profit_month_realtime_report_di.gross_profit_rate`<br>`T4 dws.dws_profit_month_realtime_report_di.pre_promotion_profit_rate`<br>`T4 dws.dws_profit_month_realtime_report_di.operation_bonus_rate`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.returnRate` | 可直接取率或按毛利/销额计算。 |
| ❷ 月度销售事实 | 2.12 | 广告费 | 🔄 多源可选 | `T4 dws.dws_profit_month_realtime_report_di.total_on_site_ad_spend`<br>`T4 dws.dws_profit_month_realtime_report_di.advanced_service_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.shared_ads_cc_cost`<br>`T4 dws.dws_profit_month_realtime_report_di.tax_and_adjustments`<br>`T4 dws.dws_profit_month_realtime_report_di.other_adjustments_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.liquidation_adjustment_fee`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_AdSpend' -> metrics_value` | 需统一广告费口径，避免自然销售指标混入。 |
| ❷ 月度销售事实 | 2.13 | FBA/物流费 | 🔄 多源可选 | `T4 dws.dws_profit_month_realtime_report_di.fba_returns_saleable_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_returns_unsaleable_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.shipping_price_amount`<br>`T4 dws.dws_profit_month_realtime_report_di.shipping_revenue_refund`<br>`T4 dws.dws_profit_month_realtime_report_di.inbound_shipping_cost`<br>`T4 dws.dws_profit_month_realtime_report_di.inbound_shipping_cost_unit`<br>`T4 dws.dws_profit_month_realtime_report_di.logistics_transaction_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_transaction_fee_refunds` | 建议财务表优先。 |
| ❷ 月度销售事实 | 2.14 | 仓储费 | ✅ 直接可用 | `T4 dws.dws_profit_month_realtime_report_di.storage_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.storage_fee_lx`<br>`T4 dws.dws_profit_month_realtime_report_di.long_term_storage_shared_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_storage_shared_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_storage_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.long_term_storage_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.awd_storage_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.star_storage_fee` | 仓储相关费用字段。 |
| ❸ 市场/竞品 | 3.1 | 月份 | ✅ 直接可用 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.time_day`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.year_month`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.s_date` | 需统一为 YYYY-MM。 |
| ❸ 市场/竞品 | 3.2 | 细分类目 | 🔄 多源可选 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.firstType`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.secondType`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.detailType`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.firstTypePrincipal_id`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.firstTypePrincipal_name`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.secondTypePrincipal_id`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.secondTypePrincipal_name`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.first_type` | 需统一市场细分层级。 |
| ❸ 市场/竞品 | 3.3 | 品牌 | 🔄 多源可选 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.brand_name`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.brand_id`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.brand`<br>`T2 dws.dws_pro_competition_product_info_basic_df.brand` | 校验 T6 是否真覆盖竞品品牌。 |
| ❸ 市场/竞品 | 3.4 | ASIN | 🔄 多源可选 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.asin`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.asin`<br>`T2 dws.dws_pro_competition_product_info_basic_df.asin` | ASIN 作为市场事实主键之一。 |
| ❸ 市场/竞品 | 3.5 | 市场销额 | 🔧 需加工 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.amount_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.amount_from_by`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_SalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_OtherSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_DirectSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_AdSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_DOSalesAmount' -> metrics_value` | T6 若为指标行表需按 metrics_code 透视；T3 可作竞品月销售。 |
| ❸ 市场/竞品 | 3.6 | 市场销量 | 🔧 需加工 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_by`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_season`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_SalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_Sales' -> metrics_value` | T6 若为指标行表需按 metrics_code 透视；T3 可作竞品月销售。 |
| ❸ 市场/竞品 | 3.7 | 市占率 | 🔧 需加工 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.amount_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.amount_from_by`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_by`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_ghostseller`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_SalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_OtherSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_DirectSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_Sales' -> metrics_value` | 无直接字段时需按品牌/ASIN 销额除以市场总额计算。 |
| ❸ 市场/竞品 | 3.8 | YoY 增长率 | 🔧 需加工 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.s_date`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.source_date`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_by`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.sales_season` | 历史月销售可计算 YoY，但需同口径完整历史。 |
| ❸ 市场/竞品 | 3.9 | ASP | 🔧 需加工 | `T3 dws.dws_pro_competition_product_sales_info_basic_df.asp_from_ghostseller`<br>`T3 dws.dws_pro_competition_product_sales_info_basic_df.asp_from_by` | 可直接取 ASP 或按销额/销量计算。 |
| ❸ 市场/竞品 | 3.10 | Top 排名 / BSR | ✅ 直接可用 | `T2 dws.dws_pro_competition_product_info_basic_df.utility_gel_top`<br>`T2 dws.dws_pro_competition_product_info_basic_df.utility_gel_top_type` | 若未命中，需 BSR/排名源补充。 |
| ❸ 市场/竞品 | 3.11 | 图片 URL | 🔧 需加工 | `T2 dws.dws_pro_competition_product_info_basic_df.image_url`<br>`T1 dim.dim_sku_product_df.main_image_url`<br>`T1 dim.dim_sku_product_df.product_initiation_attachment_image` | 市场表本身若无图，按 ASIN 关联主数据。 |
| ❸ 市场/竞品 | 3.12 | 产品链接 | 🔧 需加工 | `T1 dim.dim_sku_product_df.onepage_url`<br>`T2 dws.dws_pro_competition_product_info_basic_df.asin`<br>`T1 dim.dim_sku_product_df.asin`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.asin` | 按 ASIN + 市场生成 Amazon 链接。 |
| ❹ 广告/搜索漏斗 | 4.1 | 曝光量（Impressions） | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_Impressions' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.2 | 点击量（Clicks） | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_Clicks' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_Clicks/Session' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.3 | CTR | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_CTR' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.4 | CPC | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_CPC' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.5 | 广告花费 | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_AdSpend' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.6 | ACoS | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_ACOS' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.7 | TACoS | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_SalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_AdSpend' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_OtherSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_DirectSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_AdSalesAmount' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_DOSalesAmount' -> metrics_value`<br>`T4 dws.dws_profit_month_realtime_report_di.total_on_site_ad_spend`<br>`T4 dws.dws_profit_month_realtime_report_di.sales_revenue` | 可用广告费/销售额计算 TACoS。 |
| ❹ 广告/搜索漏斗 | 4.8 | 关键词 | 🔄 多源可选 | `T7 ads.ads_mkt_day_search_term_sales_amount_cmp_agg.searchWord`<br>`T7 ads.ads_mkt_day_search_term_sales_amount_cmp_agg.keyword_sales`<br>`T7 ads.ads_mkt_day_search_term_sales_amount_cmp_agg.keyword_sales_amount`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.keyword` | T7 搜索词销售，T8 Pacvue 关键词 SOV。 |
| ❹ 广告/搜索漏斗 | 4.9 | 搜索量 | ❌ 缺失 |  | 需确认 T7 min/max/count 是否为销量，不等同搜索量。 |
| ❹ 广告/搜索漏斗 | 4.10 | SOV（搜索份额） | ✅ 直接可用 | `T8 ods.ods_pacvue_month_keyword_sov_di.sov_category`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_total_sov`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_paid_sov`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_sp_sov`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_top_search_sp_sov`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_rest_search_sp_sov`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_sb_sov`<br>`T8 ods.ods_pacvue_month_keyword_sov_di.mobile_top_sb_sov` | Pacvue SOV 字段。 |
| ❹ 广告/搜索漏斗 | 4.11 | CVR | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_CVR' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_AdCVR' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❹ 广告/搜索漏斗 | 4.12 | Session（页面访问） | 🔧 需加工 | `T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='com_month_amz_sid_asin_ad_Clicks/Session' -> metrics_value`<br>`T6 ads.ads_mkt_month_sid_asin_metrics_summary.metrics_code='ato_month_amz_sid_asin_ad_SessionsTotal' -> metrics_value` | T6 为指标行表，需按 metrics_code 透视为宽表。 |
| ❺ 成本/库存 | 5.1 | SKU / ASIN | 🔄 多源可选 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.sku`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.skuPersonName`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.amazonTkSkuCost`<br>`T4 dws.dws_profit_month_realtime_report_di.sku`<br>`T4 dws.dws_profit_month_realtime_report_di.asin`<br>`T4 dws.dws_profit_month_realtime_report_di.sku_index`<br>`T4 dws.dws_profit_month_realtime_report_di.firstSkuPrincipal`<br>`T1 dim.dim_sku_product_df.asin` | 成本表若只有 SKU，需要 T1 补 ASIN。 |
| ❺ 成本/库存 | 5.2 | 月份 | ✅ 直接可用 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.month`<br>`T4 dws.dws_profit_month_realtime_report_di.statistical_time` | 需统一为 YYYY-MM。 |
| ❺ 成本/库存 | 5.3 | 采购成本 | ✅ 直接可用 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.productUnitCost`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.productTotalCost`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.firstPassUnitCost` | 单位/总采购成本需确认取哪个。 |
| ❺ 成本/库存 | 5.4 | 头程费用 | ✅ 直接可用 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.firstPassUnitCost`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.firstPassTotalCost` | 头程字段。 |
| ❺ 成本/库存 | 5.5 | FBA/物流费 | ✅ 直接可用 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.fbaFees`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.fbaInventoryCredit`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_returns_saleable_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_returns_unsaleable_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_transaction_fee_refunds`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_transaction_customer_return_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_storage_shared_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_storage_fee` | FBA 费用字段。 |
| ❺ 成本/库存 | 5.6 | 仓储费 | ✅ 直接可用 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.warehousingFee`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.generalStorageFree`<br>`T5 ods.ods_sqt_bi_bi_gross_margin_month_df.thirdPartyStorageFee`<br>`T4 dws.dws_profit_month_realtime_report_di.storage_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.storage_fee_lx`<br>`T4 dws.dws_profit_month_realtime_report_di.long_term_storage_shared_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_storage_shared_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_storage_fee` | 仓储费字段。 |
| ❺ 成本/库存 | 5.7 | 平均库存 | 🔧 需加工 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.fbaInventoryCredit`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_inventory_credit`<br>`T4 dws.dws_profit_month_realtime_report_di.inventory_placement_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.inventory_credit_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.inventory_credit_cost` | 若只有期末/可售库存，需月均计算。 |
| ❺ 成本/库存 | 5.8 | 库存金额 | 🔧 需加工 | `T5 ods.ods_sqt_bi_bi_gross_margin_month_df.fbaInventoryCredit`<br>`T4 dws.dws_profit_month_realtime_report_di.fba_inventory_credit`<br>`T4 dws.dws_profit_month_realtime_report_di.inventory_placement_fee`<br>`T4 dws.dws_profit_month_realtime_report_di.inventory_credit_quantity`<br>`T4 dws.dws_profit_month_realtime_report_di.inventory_credit_cost` | 库存金额通常需数量 * 成本。 |
| ❺ 成本/库存 | 5.9 | 周转次数 | ❌ 缺失 |  | 可由销量/平均库存计算。 |
| ❺ 成本/库存 | 5.10 | ROIC | ❌ 缺失 |  | 未命中 ROIC 则需投入资本口径补充。 |
| ❻ VOC/评论 | 6.1 | ASIN | ✅ 直接可用 | `T9 ods.ods_sqt_bi_review_df.asin` | 评论表 ASIN。 |
| ❻ VOC/评论 | 6.2 | 评论日期 | ✅ 直接可用 | `T9 ods.ods_sqt_bi_review_df.evaluationTime`<br>`T9 ods.ods_sqt_bi_review_df.dateStart`<br>`T9 ods.ods_sqt_bi_review_df.dateEnd`<br>`T9 ods.ods_sqt_bi_review_df.oxCtime`<br>`T9 ods.ods_sqt_bi_review_df.oxLtime`<br>`T9 ods.ods_sqt_bi_review_df.etl_time` | 评论发布时间。 |
| ❻ VOC/评论 | 6.3 | 星级 | ✅ 直接可用 | `T9 ods.ods_sqt_bi_review_df.level`<br>`T9 ods.ods_sqt_bi_review_df.dateStart` | 星级/评分字段。 |
| ❻ VOC/评论 | 6.4 | 评论文本 | ✅ 直接可用 | `T9 ods.ods_sqt_bi_review_df.evaluation`<br>`T9 ods.ods_sqt_bi_review_df.reviewTitle`<br>`T9 ods.ods_sqt_bi_review_df.evaluationTime`<br>`T9 ods.ods_sqt_bi_review_df.evaluationUrl`<br>`T9 ods.ods_sqt_bi_review_df.evaluationPictureUrl` | 评论正文。 |
| ❻ VOC/评论 | 6.5 | VOC 主题标签 | 🔧 需加工 | `T9 ods.ods_sqt_bi_review_df.bigType`<br>`T9 ods.ods_sqt_bi_review_df.firstType`<br>`T9 ods.ods_sqt_bi_review_df.secondType`<br>`T9 ods.ods_sqt_bi_review_df.detailType`<br>`T9 ods.ods_sqt_bi_review_df.smallType` | 若已有问题大类可映射；否则需 NLP/规则打标。 |
| ❻ VOC/评论 | 6.6 | 过敏/灼热标记 | 🔧 需加工 | `T9 ods.ods_sqt_bi_review_df.evaluation`<br>`T9 ods.ods_sqt_bi_review_df.bigType`<br>`T9 ods.ods_sqt_bi_review_df.evaluationTime`<br>`T9 ods.ods_sqt_bi_review_df.evaluationUrl`<br>`T9 ods.ods_sqt_bi_review_df.evaluationPictureUrl` | 从评论文本/主题中识别过敏、灼热。 |
| ❻ VOC/评论 | 6.7 | 固化问题标记 | 🔧 需加工 | `T9 ods.ods_sqt_bi_review_df.evaluation`<br>`T9 ods.ods_sqt_bi_review_df.bigType`<br>`T9 ods.ods_sqt_bi_review_df.evaluationTime`<br>`T9 ods.ods_sqt_bi_review_df.evaluationUrl`<br>`T9 ods.ods_sqt_bi_review_df.evaluationPictureUrl` | 从评论文本/主题中识别固化问题。 |
| ❻ VOC/评论 | 6.8 | 关联 SKU | 🔧 需加工 | `T9 ods.ods_sqt_bi_review_df.sku`<br>`T9 ods.ods_sqt_bi_review_df.skuPrincipal`<br>`T1 dim.dim_sku_product_df.msku`<br>`T1 dim.dim_sku_product_df.country_sku`<br>`T1 dim.dim_sku_product_df.warehouse_sku`<br>`T1 dim.dim_sku_product_df.reference_sku`<br>`T1 dim.dim_sku_product_df.sku_operator_id`<br>`T1 dim.dim_sku_product_df.sku_operator_name` | 评论表若只有 SKU/ASIN 需关联 T1 映射。 |
| ❻ VOC/评论 | 6.9 | 是否竞品评论 | 🔧 需加工 | `T9 ods.ods_sqt_bi_review_df.asin`<br>`T2 dws.dws_pro_competition_product_info_basic_df.brand`<br>`T2 dws.dws_pro_competition_product_info_basic_df.asin` | 按 ASIN 是否在 BT SKU 主数据中识别竞品。 |

## 4. 额外分析

### A. T1 与 T2 关联性

- T1 是否有 ASIN：True; T2 是否有 ASIN：True
- ASIN 交集：T1 distinct ASIN=5142，T2 distinct ASIN=2071，overlap=2071。
- T1 有而 T2 没有的字段（前 80 个）：`channel`, `channel_cn`, `brand_id`, `brand_name`, `site_id`, `site_name`, `country_name`, `currency_code`, `currency_name`, `currency_symbol`, `country_sku`, `shop_id`, `shop_name_standard_short`, `sid`, `sid_name`, `shop_status`, `msku`, `warehouse_sku`, `reference_sku`, `reference_materialCode`, `platform_listing_status_code`, `platform_listing_status_name`, `operation_listing_status`, `sku_operator_id`, `sku_operator_name`, `firstType`, `secondType`, `detailType`, `firstTypePrincipal_id`, `firstTypePrincipal_name`, `secondTypePrincipal_id`, `secondTypePrincipal_name`, `operation_supervisor_id`, `operation_supervisor_name`, `product_line_supervisor_id`, `product_line_supervisor_name`, `operation_group`, `color_detail`, `product_line_status`, `sales_season`, `listing_time`, `first_order_time`, `amazon_first_order_time`, `first_inStock_time`, `product_grade`, `main_image_url`, `onepage_url`, `onepage_name`, `product_planner`, `buyer_id`, `buyer`, `ad_owner_id`, `ad_owner`, `strategy...`

### B. T4 与 T5 关系

- T4：时间字段 `statistical_time, create_time, etl_time`；SKU/ASIN 字段 `sku, asin, sku_index, firstSkuPrincipal`；费用/利润/库存指标 `country, country_code, sales_volume, sales_revenue, sales_return, shipping_price_amount, shipping_revenue_refund, promotion_discount, promotion_discount_refund, product_cost, product_cost_unit, inbound_shipping_cost, inbound_shipping_cost_unit, total_cost, gross_profit, gross_profit_rate, logistics_transaction_fee, fba_transaction_fee_refunds`。
- T5：时间字段 `oxCtime, oxLtime, month, etl_time`；SKU/ASIN 字段 `skuPersonName, sku, amazonTkSkuCost`；费用/利润/库存指标 `salesMarket, damagedCount, destroyedCount, removeCount, amazonSalesCount, orderReplacementCount, channelDeliveryCount, salesCount, salesAmount, amazonReturnSoldCount, amazonReturnNoSoldCount, returnCount, returnAmount, totalCount, salesAmountTotal, returnRate, fbaInventoryCredit, totalRevenue`。
- 结论：T4 偏实时利润/月报口径；T5 偏月度毛利、成本和费用拆分。实际建模建议以 T5 做成本费用明细，以 T4 做利润口径校验或补充。

### C. T6 与 T3 关系

- T6：时间字段 `time_day, year_month, etl_time`；SKU/ASIN 字段 `asin`；品牌字段 `brand_id, brand_name`；指标字段 `country_code, country_name`。
- T3：时间字段 `s_date, source_date, days_listed`；SKU/ASIN 字段 `asin`；品牌字段 `brand`；指标字段 `country_code, amount_from_ghostseller, amount_from_by, sales_from_by, sales_from_ghostseller, sales_season`。
- 结论：T3 是明确的竞品+BT 月度销售宽表；T6 更像月度 ASIN 指标汇总/指标行表，若存在 `metrics_code` 需先透视后才能与 T3 统一口径。

### D. 多品线通用性评估

| 表 | 品线/类目字段 | 覆盖样例 | 通用性判断 |
|---|---|---|---|
| T1 `dim.dim_sku_product_df` | `firstType, secondType, detailType, firstTypePrincipal_id, firstTypePrincipal_name, secondTypePrincipal_id, secondTypePrincipal_name, product_line_supervisor_id, product_line_supervisor_name, product_line_status` | firstType: 彩胶=11601, 假指甲=2536, 功能胶=2523; secondType: 混合套组=3818, 纯色=3712, 特色胶=2296 | 多品线，但需验证是否仅 BT 数据 |
| T2 `dws.dws_pro_competition_product_info_basic_df` | `source_date, first_type, second_type, detail_type, first_category, second_category, third_category, st_lamp_category, st_morphology_classification, st_morphology_class` | source_date: 假睫毛=11455, 穿戴甲=7859, 彩胶=7294; first_type: 假睫毛=10546, 甲油胶=7401, 指甲油=5637 | 多品线 |
| T3 `dws.dws_pro_competition_product_sales_info_basic_df` | `source_date, first_type, second_type, detail_type, first_category, second_category, third_category` | source_date: 待定分类-产品部=296192, 穿戴甲=91368, 彩胶=82063; first_type: 假睫毛=172562, 穿戴甲=113553, 甲油胶=88154 | 多品线 |
| T4 `dws.dws_profit_month_realtime_report_di` | `firstType, secondType, detailType` | firstType: 彩胶=201354, 功能胶=55404, 假指甲=43757; secondType: 混合套组=76485, 纯色=59846, 特色胶=34588 | 多品线，但需验证是否仅 BT 数据 |
| T5 `ods.ods_sqt_bi_bi_gross_margin_month_df` | `firstType, secondType, firstCategory, secondCategory, thirdCategory` | firstType: 甲油胶=56207, 彩胶=36548, 假指甲=13014; secondType: 彩胶=53384, 混合套组=13844, 纯色=10197 | 多品线，但需验证是否仅 BT 数据 |
| T6 `ads.ads_mkt_month_sid_asin_metrics_summary` | `firstType, secondType, detailType, firstTypePrincipal_id, firstTypePrincipal_name, secondTypePrincipal_id, secondTypePrincipal_name` | firstType: (空)=15536976, 彩胶=5363228, 假指甲=749788; secondType: (空)=15536976, 混合套组=2151864, 纯色=1766362 | 多品线 |
| T7 `ads.ads_mkt_day_search_term_sales_amount_cmp_agg` | `` |  | 未见品线字段 |
| T8 `ods.ods_pacvue_month_keyword_sov_di` | `sov_category` | sov_category: NAIL POLISH=55988 | 多品线 |
| T9 `ods.ods_sqt_bi_review_df` | `firstType, secondType, detailType, firstCategory, secondCategory, thirdCategory` | firstType: 彩胶=26132, 功能胶=15672, 假指甲=8591; secondType: 混合套组=12021, 纯色=6960, 功能胶套组=5644 | 多品线，但需验证是否仅 BT 数据 |
| T10a `ods.ods_sqt_bi_bi_channel_link_basic_option_df` | `` |  | 未见品线字段，但需验证是否仅 BT 数据 |
| T10b `ods.ods_sqt_bi_bi_channel_link_df` | `` |  | 未见品线字段，但需验证是否仅 BT 数据 |
| T10c `ods.ods_sqt_bi_bi_channel_link_msku_df` | `` | first_type: 彩胶=534, 穿戴甲=384, 假指甲=116; second_type: 混合套组=282, 穿戴甲款式=267, 纯色=133 | 未见品线字段，但需验证是否仅 BT 数据 |
| T10d `ods.ods_sqt_bi_bi_channel_link_project_df` | `` |  | 未见品线字段，但需验证是否仅 BT 数据 |

## 5. 覆盖度总览

| 底座 | 总字段数 | ✅直接可用/🔄多源 | 🔧需加工 | ❌缺失 | 覆盖率 | 主要缺口 |
|---|---:|---:|---:|---:|---:|---|
| **❶ SKU/ASIN主数据** | 21 | 7 | 11 | 3 | 85.7% | 是否 TPO, HEMA/TPO 替换进度, 法规风险等级 |
| **❷ 月度销售事实** | 14 | 11 | 3 | 0 | 100.0% |  |
| **❸ 市场/竞品** | 12 | 5 | 7 | 0 | 100.0% |  |
| **❹ 广告/搜索漏斗** | 12 | 2 | 9 | 1 | 91.7% | 搜索量 |
| **❺ 成本/库存** | 10 | 6 | 2 | 2 | 80.0% | 周转次数, ROIC |
| **❻ VOC/评论** | 9 | 4 | 5 | 0 | 100.0% |  |
| **合计** | 78 | 35 | 37 | 6 | 92.3% |  |

### 关键缺口 Top5

1. 1.18 HEMA/TPO 替换进度：成分字段不能代表替换项目状态，需合规/研发项目进度表。
1. 1.20 法规风险等级：未发现 risk/compliance 等明确字段。
1. 4.9 搜索量：T7/T8 有关键词与 SOV，但未发现稳定 search volume 字段。
1. 1.11 是否 TPO：未发现明确 TPO 成分字段，需合规或研发属性补充。
1. 5.10 ROIC：未发现直接 ROIC 字段，且投入资本口径缺失。

### 快速胜利 Top5

1. SKU-ASIN 映射：T1 同时具备 SKU/MSKU 与 ASIN，可直接生成 BT 映射表。
1. 广告指标透视：T6 若 metrics_code 覆盖曝光、点击、花费、CTR/CPC/ACoS/CVR/Session，可行转列形成广告漏斗。
1. 月度销售事实：T3 提供竞品销额/销量/ASP，T4/T5 提供 BT 订单、退货、毛利和费用，可先合成初版。
1. 关键词 SOV：T8 的 Pacvue SOV 字段可直接接入关键词层。
1. 评论 VOC 初标：T9 评论文本、星级、评论时间和问题分类可先做规则/NLP 主题标签。

### 多品线通用性结论

- T2/T3 天然是多品线、竞品+BT 表，适合作为市场/竞品和产品属性的跨品线底座。
- T6/T7/T8 是市场、搜索、SOV 类数据，字段形态较通用，但 T6 需确认 BT 与竞品覆盖，T7/T8 主要偏关键词粒度。
- T1/T4/T5/T9/T10 系列更偏内部 BT 运营/财务/VOC/渠道数据；可跨品线复用字段结构，但竞品数据需要靠 T2/T3/T6/T8 补充。
