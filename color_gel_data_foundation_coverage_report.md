# 彩胶月度报告数据底座覆盖度盘点报告

## 0. 查询与表访问结论

- 查询范围：仅执行 `DESCRIBE`、`SHOW TABLES`、`SELECT ... LIMIT`，样例抽取最多 10 行。
- 8 张源表均可访问；T2 定位为 `dws.dws_pro_competition_product_info_basic_df`，T3 定位为 `dws.dws_profit_month_realtime_report_di`。
- T4 `ads.ads_mkt_month_sid_asin_metrics_summary` 是指标行表：核心数值在 `metrics_code` + `metrics_value`，需要行转列。
- T4 查询 `brand_id <> BT AND brand_id IS NOT NULL LIMIT 10` 未返回记录；当前源表未验证到竞品月度指标数据。

## 1. 汇总统计

| 底座表 | 总字段数 | ✅ 直接可用 | 🔧 需加工 | ❌ 缺失 | 可覆盖率（✅+🔧） |
|---|---:|---:|---:|---:|---:|
| SKU / ASIN 主数据 | 20 | 7 | 10 | 3 | 85.0% |
| 月度销售事实表 | 11 | 9 | 2 | 0 | 100.0% |
| 市场/竞品表 | 12 | 4 | 5 | 3 | 75.0% |
| 广告/搜索漏斗表 | 12 | 2 | 9 | 1 | 91.7% |
| 成本/库存表 | 10 | 5 | 1 | 4 | 60.0% |
| VOC / 评论表 | 9 | 6 | 2 | 1 | 88.9% |
| **合计** | **74** | **33** | **29** | **12** | **83.8%** |

## 2. 逐字段明细表

| 底座 | 字段# | 必备字段 | 状态 | 匹配源表.字段 | 样例值 | 加工说明 |
|---|---|---|---|---|---|---|
| 底座❶ SKU / ASIN 主数据 | 1.1 | SKU | ✅ 直接可用 | T1 dim.dim_sku_product_df.msku / country_sku / warehouse_sku | FR004 | BT 内部 SKU 可直接取；竞品 T2 无内部 SKU，可置空或生成外部商品键 |
| 底座❶ SKU / ASIN 主数据 | 1.2 | ASIN | ✅ 直接可用 | T1.asin; T2.asin | B08NPQNQJ7 | BT 与竞品均有 ASIN |
| 底座❶ SKU / ASIN 主数据 | 1.3 | 产品名 | ✅ 直接可用 | T1.materialName / onepage_name / product_details; T2.title | 甲片BT-NT134AE全年01 | T1 更偏内部物料名；如需 Amazon 标题，T2.title 或外部抓取补强 |
| 底座❶ SKU / ASIN 主数据 | 1.4 | 品牌 | ✅ 直接可用 | T1.brand_name; T2.brand | beetles / Maychao | BT 与竞品品牌字段均存在 |
| 底座❶ SKU / ASIN 主数据 | 1.5 | 胶体细分 | 🔧 需加工 | T1.firstType / secondType / detailType; T2.color_gel_category_class / color_gel_sub_category | 彩胶 / 混合套组 / 猫眼 | 需映射到 8 类：纯色、猫眼、闪粉、螺纹、夜光、温变、透色、混合套 |
| 底座❶ SKU / ASIN 主数据 | 1.6 | 颜色族 | 🔧 需加工 | T1.color_detail; T2.color_gel_color | Purple紫色 / Green绿色 | 需归一到 Pink/White/Nude/Blue/Red/Purple/Green/Black/Brown/Other |
| 底座❶ SKU / ASIN 主数据 | 1.7 | 颜色支数 | 🔧 需加工 | T1.detailType / product_details; T2.color_gel_quantity | 6色 / 20色 | 解析数字并归并为 1色、6色、12色、20色、30+色 |
| 底座❶ SKU / ASIN 主数据 | 1.8 | 价格段 | 🔧 需加工 | T1.listing_price_usd; T4.com_month_amz_sid_asin_ad_ASP | 184.71 | 需按阈值分箱；竞品主数据未见彩胶价格字段，可用月度 ASP 或第三方价格补齐 |
| 底座❶ SKU / ASIN 主数据 | 1.9 | 容量 | 🔧 需加工 | T1.product_details / filling_qty / kit_filling_qty; T2.color_gel_net_volume | 彩胶5ml*20 | T1 多为规格文本，需正则解析 ml/支数；T2 有容量字段但样例存在空值 |
| 底座❶ SKU / ASIN 主数据 | 1.10 | 是否 HEMA | 🔧 需加工 | T1.contains_HEMA; T2.color_gel_is_hema_free | 是 / 否 | T1 是直接“是否含 HEMA”；T2 是 HEMA-free，需取反并统一口径 |
| 底座❶ SKU / ASIN 主数据 | 1.11 | 是否 TPO | ❌ 缺失 | 未发现明确 TPO 字段 |  | 建议从合规/研发系统导出或人工维护 |
| 底座❶ SKU / ASIN 主数据 | 1.12 | 是否一色一印 | 🔧 需加工 | T2.color_gel_one_color_one_impression; T1.has_t_mark 待确认 | 否 | 竞品字段直接；BT 表未见明确同义字段，has_t_mark 语义需业务确认 |
| 底座❶ SKU / ASIN 主数据 | 1.13 | 上市日期 | 🔧 需加工 | T1.listing_time / first_order_time / amazon_first_order_time; T2.utility_nail_application_date | 2021-01-19 10:36:21 | BT 可取 listing_time；竞品彩胶上市日期未见稳定字段 |
| 底座❶ SKU / ASIN 主数据 | 1.14 | 新老品标识 | ✅ 直接可用 | T1.new_product_tag / product_status | 老品 | T1 直接提供新品/老品状态 |
| 底座❶ SKU / ASIN 主数据 | 1.15 | 图片 URL | ✅ 直接可用 | T1.main_image_url; T2.image_url | https://m.media-amazon.com/images/I/711WoSlu21S._SL75_.jpg | T2 字段存在但部分彩胶样例为空 |
| 底座❶ SKU / ASIN 主数据 | 1.16 | 产品链接 | 🔧 需加工 | T1.onepage_url; T1/T2.asin + country_code/site_id | B08NPQNQJ7 | onepage_url 多为空；建议按市场域名 + /dp/{asin} 生成 Amazon 链接 |
| 底座❶ SKU / ASIN 主数据 | 1.17 | 配方版本 | 🔧 需加工 | T1.latest_bom / single_level_bom / multi_level_bom / final_version | 3A01010201X002CP5AN1多级_V1.0 | 字段更像 BOM/终版资料，作为配方版本前需研发确认口径 |
| 底座❶ SKU / ASIN 主数据 | 1.18 | 替换进度 | ❌ 缺失 | 未发现 HEMA/TPO 替换进度字段 |  | 建议合规项目表或研发变更台账补充 |
| 底座❶ SKU / ASIN 主数据 | 1.19 | 适用市场 | ✅ 直接可用 | T1.country_code / site_id; T2.country_code | US / EU | 可作为 US/EU/CA 等市场口径 |
| 底座❶ SKU / ASIN 主数据 | 1.20 | 法规风险等级 | ❌ 缺失 | 未发现风险等级字段 |  | 建议合规系统输出或人工风险评级 |
| 底座❷ 月度销售事实表 | 2.1 | 月份 | ✅ 直接可用 | T3.statistical_time | 2025-05-01 | 按月字段，可格式化为 YYYY-MM |
| 底座❷ 月度销售事实表 | 2.2 | SKU / ASIN | ✅ 直接可用 | T3.sku; T3.asin | BT-CL1004EU / B0CGZ4WKXG | 可关联底座❶ |
| 底座❷ 月度销售事实表 | 2.3 | 销额 | ✅ 直接可用 | T3.sales_revenue | 33.67474308 | 月度销售额字段直接存在 |
| 底座❷ 月度销售事实表 | 2.4 | 销量 | ✅ 直接可用 | T3.sales_volume | 1 | 月度销量字段直接存在 |
| 底座❷ 月度销售事实表 | 2.5 | ASP | 🔧 需加工 | T3.sales_revenue / T3.sales_volume | 33.67474308 / 1 | sales_revenue ÷ sales_volume，需处理销量为 0 |
| 底座❷ 月度销售事实表 | 2.6 | 订单数 | ✅ 直接可用 | T3.order_count | 1.00000000 | 月度订单数量直接存在 |
| 底座❷ 月度销售事实表 | 2.7 | GMV | 🔧 需加工 | T3.sales_revenue / sales_return / total_income | 33.67474308 | 需确认 GMV 是否为退款前商品销售额；可用 sales_revenue + 退货还原或按业务口径取 sales_revenue |
| 底座❷ 月度销售事实表 | 2.8 | 退款/退货金额 | ✅ 直接可用 | T3.sales_return / shipping_revenue_refund / promotion_discount_refund | 0E-8 | 退货相关字段存在，是否合并多退款项需口径确认 |
| 底座❷ 月度销售事实表 | 2.9 | 净销售额（NCM） | ✅ 直接可用 | T3.total_income | 33.67474308 | 可作为扣减/调整后的收入口径，需与财务 NCM 定义复核 |
| 底座❷ 月度销售事实表 | 2.10 | 毛利 | ✅ 直接可用 | T3.gross_profit | 22.38023192 | 字段直接存在 |
| 底座❷ 月度销售事实表 | 2.11 | 利润率 | ✅ 直接可用 | T3.gross_profit_rate | 0.66460078 | 字段直接存在；也可 gross_profit ÷ sales_revenue 复算校验 |
| 底座❸ 市场/竞品表 | 3.1 | 月份 | ✅ 直接可用 | T4.time_day / year_month | 2023-01-01 | 建议使用 time_day 派生 YYYY-MM，year_month 样例仅为 1 |
| 底座❸ 市场/竞品表 | 3.2 | 细分类目 | ✅ 直接可用 | T4.firstType / secondType / detailType | 彩胶 / 纯色 / 6色 | 市场细分字段直接存在 |
| 底座❸ 市场/竞品表 | 3.3 | 品牌 | ✅ 直接可用 | T4.brand_id / brand_name | BT / beetles | 字段存在；但查询未发现 brand_id 非 BT 的行，竞品覆盖不足 |
| 底座❸ 市场/竞品表 | 3.4 | ASIN | ✅ 直接可用 | T4.asin | B08H5F38W4 | ASIN 字段直接存在 |
| 底座❸ 市场/竞品表 | 3.5 | 市场销额 | 🔧 需加工 | T4.metrics_code=ato_month_amz_sid_asin_ad_SalesAmount -> metrics_value | 128.70000000 | T4 是指标行表，需透视；当前指标名为店铺/ASIN/广告口径，不是完整市场口径 |
| 底座❸ 市场/竞品表 | 3.6 | 市场销量 | 🔧 需加工 | T4.metrics_code=ato_month_amz_sid_asin_ad_Sales -> metrics_value | 字段存在于指标代码 | 需按 metrics_code 透视；市场/竞品口径需另校验 |
| 底座❸ 市场/竞品表 | 3.7 | 市占率 | ❌ 缺失 | 未发现 share/市占相关 metrics_code |  | 需第三方市场数据或由品牌销额/总市场销额计算 |
| 底座❸ 市场/竞品表 | 3.8 | YoY 增长率 | ❌ 缺失 | 未发现 YoY/同比字段 |  | 可由同口径历史月份销售额自算，但需先有完整市场销额 |
| 底座❸ 市场/竞品表 | 3.9 | ASP | 🔧 需加工 | T4.metrics_code=com_month_amz_sid_asin_ad_ASP -> metrics_value | USD | 需透视 T4 指标行 |
| 底座❸ 市场/竞品表 | 3.10 | Top 排名 | ❌ 缺失 | 未发现 rank/top metrics_code |  | 需 BSR/类目排名/第三方市场工具补充 |
| 底座❸ 市场/竞品表 | 3.11 | 图片 URL | 🔧 需加工 | T1.main_image_url; T2.image_url | https://m.media-amazon.com/images/I/711WoSlu21S._SL75_.jpg | T4 无图片，需按 ASIN 关联主数据/竞品信息 |
| 底座❸ 市场/竞品表 | 3.12 | 产品链接 | 🔧 需加工 | T4.asin + country/site; T1.onepage_url | B08H5F38W4 | T4 无链接，需用 ASIN 构造 Amazon URL |
| 底座❹ 广告/搜索漏斗表 | 4.1 | 曝光量（Impressions） | 🔧 需加工 | T4.metrics_code=ato_month_amz_sid_asin_ad_Impressions | 次 | T4 指标行需透视为宽表 |
| 底座❹ 广告/搜索漏斗表 | 4.2 | 点击量（Clicks） | 🔧 需加工 | T4.metrics_code=ato_month_amz_sid_asin_ad_Clicks | 次 | T4 指标行需透视为宽表 |
| 底座❹ 广告/搜索漏斗表 | 4.3 | CTR | 🔧 需加工 | T4.metrics_code=com_month_amz_sid_asin_ad_CTR | % | 可直接透视或 Clicks ÷ Impressions 复算 |
| 底座❹ 广告/搜索漏斗表 | 4.4 | CPC | 🔧 需加工 | T4.metrics_code=com_month_amz_sid_asin_ad_CPC | USD | 可直接透视或 AdSpend ÷ Clicks 复算 |
| 底座❹ 广告/搜索漏斗表 | 4.5 | 广告花费 | 🔧 需加工 | T4.metrics_code=ato_month_amz_sid_asin_ad_AdSpend; T3.total_on_site_ad_spend | USD | T4 按 ASIN 指标透视；T3 可作月度汇总校验 |
| 底座❹ 广告/搜索漏斗表 | 4.6 | ACoS | 🔧 需加工 | T4.metrics_code=com_month_amz_sid_asin_ad_ACOS | % | T4 指标行需透视 |
| 底座❹ 广告/搜索漏斗表 | 4.7 | TACoS | 🔧 需加工 | T4.AdSpend / T4.SalesAmount 或 T3.total_on_site_ad_spend / T3.sales_revenue | 0E-8 / 33.67474308 | 未发现 TACOS 直接指标，需计算 |
| 底座❹ 广告/搜索漏斗表 | 4.8 | 关键词 | ✅ 直接可用 | T5.searchWord; T6.keyword | chrome gel polish | 搜索词/关键词字段直接存在 |
| 底座❹ 广告/搜索漏斗表 | 4.9 | 搜索量 | ❌ 缺失 | 未发现明确 search volume 字段 |  | T5 有 keyword_sales、minCount/maxCount，但语义不是搜索量；建议接 Amazon SQP/Brand Analytics/Pacvue |
| 底座❹ 广告/搜索漏斗表 | 4.10 | SOV（搜索份额） | ✅ 直接可用 | T6.mobile_total_sov / mobile_paid_sov / mobile_organic_sov | 0.0289 | Pacvue SOV 字段直接存在 |
| 底座❹ 广告/搜索漏斗表 | 4.11 | CVR | 🔧 需加工 | T4.metrics_code=com_month_amz_sid_asin_ad_CVR 或 com_month_amz_sid_asin_ad_AdCVR | % | 需选择总 CVR 或广告 CVR 口径并透视 |
| 底座❹ 广告/搜索漏斗表 | 4.12 | Session（页面访问） | 🔧 需加工 | T4.metrics_code=ato_month_amz_sid_asin_ad_SessionsTotal | 次 | T4 指标行需透视 |
| 底座❺ 成本/库存表 | 5.1 | SKU / ASIN | 🔧 需加工 | T7.sku; T1.msku/asin | BT-CL512-EU | T7 有 SKU 无 ASIN，需关联 T1 映射 ASIN |
| 底座❺ 成本/库存表 | 5.2 | 月份 | ✅ 直接可用 | T7.month | 2024-11 | 月字段直接存在 |
| 底座❺ 成本/库存表 | 5.3 | 采购成本 | ✅ 直接可用 | T7.productUnitCost / productTotalCost | 1.6696 | 单位与总采购成本均存在 |
| 底座❺ 成本/库存表 | 5.4 | 头程费用 | ✅ 直接可用 | T7.firstPassUnitCost / firstPassTotalCost | 0.2436 | 单位与总头程费用均存在 |
| 底座❺ 成本/库存表 | 5.5 | FBA/物流费 | ✅ 直接可用 | T7.fbaFees | 82.8000 | FBA 费用直接存在 |
| 底座❺ 成本/库存表 | 5.6 | 仓储费 | ✅ 直接可用 | T7.warehousingFee / generalStorageFree / thirdPartyStorageFee | 2.8900 | 可按费用科目合并仓储费 |
| 底座❺ 成本/库存表 | 5.7 | 平均库存 | ❌ 缺失 | 未发现月均库存数量字段 |  | 需 FBA/ERP/WMS 月度库存快照 |
| 底座❺ 成本/库存表 | 5.8 | 库存金额 | ❌ 缺失 | 未发现月均库存金额字段 |  | 可由月均库存 × 单位成本计算，但前提是补齐库存数量 |
| 底座❺ 成本/库存表 | 5.9 | 周转次数 | ❌ 缺失 | 未发现库存周转字段 |  | 可由销量/平均库存加工，但平均库存缺失 |
| 底座❺ 成本/库存表 | 5.10 | ROIC | ❌ 缺失 | 未发现投入资本/ROIC 字段 |  | 需库存资本或投入资本口径后计算 |
| 底座❻ VOC / 评论表 | 6.1 | ASIN | ✅ 直接可用 | T8.asin | B0F18RZN9H | 评论表直接提供 ASIN |
| 底座❻ VOC / 评论表 | 6.2 | 评论日期 | ✅ 直接可用 | T8.evaluationTime / dateStart / dateEnd | 2025-12-11 | evaluationTime 为评论时间字符串，建议转 date |
| 底座❻ VOC / 评论表 | 6.3 | 星级 | ✅ 直接可用 | T8.level | 5 | 1-5 星评分字段存在 |
| 底座❻ VOC / 评论表 | 6.4 | 评论文本 | ✅ 直接可用 | T8.evaluation | Good Gel Nail polish variation... | 评论正文直接存在 |
| 底座❻ VOC / 评论表 | 6.5 | VOC 主题标签 | ✅ 直接可用 | T8.bigType / smallType | 色差 / 灼烧 皮疹 水泡 | 已有人工/规则标签字段 |
| 底座❻ VOC / 评论表 | 6.6 | 过敏/灼热标记 | 🔧 需加工 | T8.smallType / bigType / evaluation | 灼烧 皮疹 水泡 | 按 smallType/evaluation 关键词生成布尔标记 |
| 底座❻ VOC / 评论表 | 6.7 | 固化问题标记 | 🔧 需加工 | T8.smallType / bigType / evaluation | 固化类关键词 | 按“不干、固化、起皱、peel”等词典或 NLP 分类 |
| 底座❻ VOC / 评论表 | 6.8 | 关联 SKU | ✅ 直接可用 | T8.sku | BT-CL1358US | 评论表直接提供 SKU |
| 底座❻ VOC / 评论表 | 6.9 | 竞品评论标记 | ❌ 缺失 | 未发现 brand/source/competitor 标记字段 |  | 当前 T8 看起来为 BT 评论；竞品评论需单独采集或在爬虫源头打标 |

## 3. 关键缺口清单

| 缺失字段 | 建议补充来源/方式 | 优先级 |
|---|---|---|
| 1.11 是否 TPO | 合规/研发系统导出成分清单，或人工维护 SKU-ASIN 级 TPO 标记 | P0 |
| 1.18 替换进度 | HEMA/TPO 替换项目台账、研发变更单、合规项目表 | P0 |
| 1.20 法规风险等级 | 合规规则引擎或人工评级：成分、市场、替换状态综合打分 | P0 |
| 3.7 市占率 | 第三方市场数据、Amazon Brand Analytics/SQP、Pacvue，或品牌销额/市场总销额计算 | P1 |
| 3.8 YoY 增长率 | 同口径历史月销售额自算；前提是补齐完整市场/竞品销额 | P1 |
| 3.10 Top 排名 | BSR/关键词排名/类目排名来源，如 Keepa、Helium 10、Pacvue 或自采集 | P1 |
| 4.9 搜索量 | Amazon Search Query Performance、Brand Analytics、Pacvue/第三方关键词工具 | P1 |
| 5.7 平均库存 | FBA 库存报表、ERP/WMS 月度库存快照 | P1 |
| 5.8 库存金额 | 平均库存 × 单位成本；需先补库存数量 | P1 |
| 5.9 周转次数 | 销量或 COGS ÷ 平均库存；需先补库存数量/金额 | P2 |
| 5.10 ROIC | 经营利润与投入资本口径；需库存资本、应收/应付或财务口径 | P2 |
| 6.9 竞品评论标记 | 竞品评论抓取表、评论采集源头 brand/source 打标，或 ASIN 关联竞品主数据 | P1 |

## 4. 加工字段清单

| 加工目标 | 原始字段 → 目标字段逻辑 | 是否需要关联其他表 |
|---|---|---|
| 胶体细分 | T1.firstType/secondType/detailType; T2.color_gel_category_class/sub_category -> 8 类标准枚举 | 不需要，主数据内加工 |
| 颜色族 | color_detail / color_gel_color -> 10 色族英文枚举 | 不需要，词典映射 |
| 颜色支数 | detailType/product_details/color_gel_quantity -> 数字 -> 档位 | 不需要，正则解析 |
| 价格段 | listing_price_usd 或月度 ASP -> 6 个价格段 | 竞品可能需关联市场/价格数据 |
| 容量 | product_details/color_gel_net_volume -> 标准 ml/套组规格 | 不需要，正则解析 |
| 是否 HEMA | contains_HEMA 直接；color_gel_is_hema_free 取反 -> 是否含 HEMA | 不需要 |
| 是否一色一印 | T2.color_gel_one_color_one_impression 直接；T1.has_t_mark 需业务确认 | 可能需人工/研发确认 |
| 上市日期 | T1.listing_time 优先，first_order_time/amazon_first_order_time 作备用 | 竞品需外部数据 |
| 产品链接 | ASIN + country_code/site_id -> Amazon 域名 /dp/{asin} | 需要市场域名映射表 |
| 配方版本 | latest_bom/final_version/single_level_bom/multi_level_bom -> 配方/BOM 版本字段 | 需研发确认语义 |
| ASP | sales_revenue ÷ sales_volume | 不需要 |
| GMV | 按财务口径由 sales_revenue、sales_return、total_income 还原退款前金额 | 需财务口径确认 |
| T4 市场/广告指标 | metrics_code 行转列：SalesAmount/Sales/ASP/Impressions/Clicks/CTR/CPC/AdSpend/ACOS/CVR/SessionsTotal | 不需要，但需透视 |
| TACoS | AdSpend ÷ 总销售额，可用 T4 或 T3 字段计算 | 可关联 T3 校验 |
| 图片 URL | T4 ASIN -> T1/T2 图片字段 | 需要 ASIN 关联 |
| 成本表 ASIN | T7.sku -> T1.msku/warehouse_sku/reference_sku -> ASIN | 需要 SKU-ASIN 映射 |
| 仓储费 | warehousingFee + generalStorageFree + thirdPartyStorageFee 等科目合并 | 不需要 |
| VOC 布尔标签 | smallType/bigType/evaluation -> 过敏灼热、固化问题等布尔字段 | 可用词典或 NLP |

## 5. 本地证据文件

- `db_snapshot_monthly_color_gel.json`：8 张表 DESCRIBE 与 SELECT LIMIT 5 样例。
- `db_targeted_samples_monthly_color_gel.json`：彩胶/关键词/SOV/评论定向样例。
- `db_metric_discovery_monthly_color_gel.json`：T4 指标代码枚举与彩胶样例。
