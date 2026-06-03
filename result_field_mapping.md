# 结果字段映射与口径检查表

生成口径：本地 SQLite `bt_analysis_v1.db`；当前 HTML 报告使用 `as_of_month=2026-04`。

## 重点口径提醒

- `sales` 是销售额，来自 `sales_from_by`。
- `amount` 是销量，来自 `amount_from_by`。
- `brand_raw` 保留源表原始品牌；`brand` 是修复后品牌，品牌榜和 BT 识别使用修复后字段。
- `avg_asp` / `bt_avg_asp` 是行级 ASP 简单均值，排除 `asp <= 0`，不是销量加权 ASP。
- 当前完整月口径是 `2026-04`，未使用未结束的 `2026-05`。
- `market_share_pct` 的分母是对应品线最新完整月 `total_sales`，不是 Top10 合计。

## 映射明细

| 模块 | 字段/指标 | 来源字段/表 | 逻辑/公式 | 落地位置 | 使用位置 | 检查备注 |
|---|---|---|---|---|---|---|
| 源表 | raw_info | dws.dws_pro_competition_product_info_basic_df | SELECT * 全量落本地；保留线上原始字段文本值 | raw_info | mid_product_master | 只读源表，不做修复 |
| 源表 | raw_sales | dws.dws_pro_competition_product_sales_info_basic_df | SELECT * 全量落本地；保留线上原始字段文本值 | raw_sales | mid_monthly_sales | 只读源表，不做修复 |
| 核心字段配置 | s_date | s_date | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 核心字段配置 | asin | asin | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 核心字段配置 | source_date | source_date | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 核心字段配置 | country_code | country_code | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 核心字段配置 | brand | brand | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 核心字段配置 | title | title | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 核心字段配置 | image_url | image_url | 由 product_line_config.yaml.global.core_fields 映射 | mid_* | 所有查询 |  |
| 全局口径配置 | sales_amount_field | amount_from_by | 由 product_line_config.yaml.global 读取，不在 SQL 中硬编码 | mid_monthly_sales | M1/M2 |  |
| 全局口径配置 | sales_revenue_field | sales_from_by | 由 product_line_config.yaml.global 读取，不在 SQL 中硬编码 | mid_monthly_sales | M1/M2 |  |
| 全局口径配置 | asp_field | asp_from_by | 由 product_line_config.yaml.global 读取，不在 SQL 中硬编码 | mid_monthly_sales | M1/M2 |  |
| 全局口径配置 | price_field | price_from_by_p | 由 product_line_config.yaml.global 读取，不在 SQL 中硬编码 | mid_monthly_sales | M1/M2 |  |
| 全局口径配置 | price_range_field | price_from_by_range | 由 product_line_config.yaml.global 读取，不在 SQL 中硬编码 | mid_monthly_sales | M1/M2 |  |
| 全局口径配置 | country_filter | US | 由 product_line_config.yaml.global 读取，不在 SQL 中硬编码 | mid_monthly_sales | M1/M2 |  |
| BT 识别 | is_bt | 修复后的 brand | LOWER(TRIM(brand)) IN ('beetles gel polish','btartbox','btartboxnails') | mid_product_master, mid_monthly_sales | bt_sales / bt_amount / bt_avg_asp / bt_asin_count | BT 判断基于修复后的 brand |
| 品牌修复 | brand_raw | brand | 保存源表原始 brand，不参与品牌榜聚合 | mid_product_master, mid_monthly_sales | 修复审计 / HTML 修复明细 |  |
| 品牌修复 | brand | brand_raw + title；规则数=20 | only_when_brand_missing=true 时，仅 brand_raw 为空才按标题前缀/包含规则修复；否则保留原始 brand | mid_product_master, mid_monthly_sales | 品牌榜 / Top ASIN / BT 识别 | 规则在 product_line_config.yaml.global.brand_repair.rules |
| 派生字段 | product_url | asin | 'https://www.amazon.com/dp/' \|\| asin | mid_product_master；JSON Top ASIN | HTML 商品链接 |  |
| 派生字段 | price_range_clean | price_from_by_range | 提取前两个数字，格式化为 [lo,hi)；无法提取返回 NULL | mid_product_master, mid_monthly_sales | price_range 维度 | 价格段覆盖率不是 100%，报告需提示 |
| 中间表 | mid_product_master | raw_info + raw_sales 最新价格段 | 每个 ASIN 取最新 s_date；优先 US；附加 brand_raw / brand / is_bt / product_url / price_range_clean | mid_product_master | 维度聚合、商品信息 |  |
| 中间表 | mid_monthly_sales | raw_sales | 筛 country_code=US；销售额/销量/ASP/价格字段 CAST REAL；附加 brand_raw / brand / is_bt / price_range_clean | mid_monthly_sales | 事实表、Top ASIN、新 ASIN |  |
| 中间表 | mid_monthly_summary | mid_monthly_sales LEFT JOIN mid_product_master | 按月 × 品线 × 维度聚合；启用品线维度来自配置；另有 _cross_pl 跨品线汇总 | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | total_sales | mid_monthly_sales | SUM(ms.sales) | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | bt_sales | mid_monthly_sales | SUM(CASE WHEN ms.is_bt=1 THEN ms.sales ELSE 0 END) | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | total_amount | mid_monthly_sales | SUM(ms.amount) | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | bt_amount | mid_monthly_sales | SUM(CASE WHEN ms.is_bt=1 THEN ms.amount ELSE 0 END) | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | asin_count | mid_monthly_sales | COUNT(DISTINCT ms.asin) | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | bt_asin_count | mid_monthly_sales | COUNT(DISTINCT CASE WHEN ms.is_bt=1 THEN ms.asin END) | mid_monthly_summary | M1/M2 |  |
| 聚合字段 | avg_asp | mid_monthly_sales | AVG(CASE WHEN ms.asp > 0 THEN ms.asp END) | mid_monthly_summary | M1/M2 | ASP 为行级简单均值，不按销量加权 |
| 聚合字段 | bt_avg_asp | mid_monthly_sales | AVG(CASE WHEN ms.is_bt=1 AND ms.asp > 0 THEN ms.asp END) | mid_monthly_summary | M1/M2 | ASP 为行级简单均值，不按销量加权 |
| 维度标签 | dimension_name=_total / dimension_value=_all | 配置 summary_labels | 品线整体汇总 | mid_monthly_summary | M1.2 / M1.3 / M1.4 |  |
| 维度标签 | product_line_name=_cross_pl | 配置 summary_labels | 跨品线月度汇总，按 source_date 聚合 | mid_monthly_summary | M1.1 |  |
| 品线维度配置 | color_gel.gel_type | info.color_gel_category_old | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | color_gel.gel_subtype | info.color_gel_category_class | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | color_gel.color_family | info.color_gel_color | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | color_gel.color_count | info.color_gel_quantity | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | color_gel.hema_free | info.color_gel_is_hema_free | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | color_gel.one_color_print | info.color_gel_one_color_one_impression | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | color_gel.price_range | sales.price_range_clean | source_date_filter=彩胶；enabled=True | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | press_on_nails.product_tier | info.press_on_nails_product_tier | source_date_filter=穿戴甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | press_on_nails.nail_length | info.press_on_nails_nail_length | source_date_filter=穿戴甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | press_on_nails.nail_shape | info.press_on_nails_nail_shape | source_date_filter=穿戴甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | press_on_nails.design_theme | info.press_on_nails_design_theme | source_date_filter=穿戴甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | press_on_nails.target_age | info.press_on_nails_target_age_group | source_date_filter=穿戴甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | press_on_nails.price_range | sales.price_range_clean | source_date_filter=穿戴甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | eyelashes.style | info.eyelashes_style | source_date_filter=假睫毛；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | eyelashes.sub_category | info.eyelashes_sub_category | source_date_filter=假睫毛；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | eyelashes.lash_length | info.eyelashes_lash_length | source_date_filter=假睫毛；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | eyelashes.curl_degree | info.eyelashes_curl_degree | source_date_filter=假睫毛；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | eyelashes.price_range | sales.price_range_clean | source_date_filter=假睫毛；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_polish.main_line | info.nail_polish_main_line | source_date_filter=指甲油；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_polish.sub_line | info.nail_polish_sub_line | source_date_filter=指甲油；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_polish.formula_type | info.nail_polish_formula_type | source_date_filter=指甲油；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_polish.color_collection | info.nail_polish_color_collection | source_date_filter=指甲油；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_polish.price_range | sales.price_range_clean | source_date_filter=指甲油；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | utility_gel.function_set | info.utility_gel_consistency | source_date_filter=功能胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | utility_gel.hema_free | info.utility_is_hema_free | source_date_filter=功能胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | utility_gel.price_range | sales.price_range_clean | source_date_filter=功能胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | false_nails.application_type | info.false_nail_application_type | source_date_filter=假指甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | false_nails.pieces | info.false_nail_pieces | source_date_filter=假指甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | false_nails.nail_form | info.false_nail_form | source_date_filter=假指甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | false_nails.process | info.false_nail_process | source_date_filter=假指甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | false_nails.price_range | sales.price_range_clean | source_date_filter=假指甲；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | builder_gel.sub_category | info.builder_gel_sub_category | source_date_filter=构建胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | builder_gel.size_form | info.builder_gel_size_and_form | source_date_filter=构建胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | builder_gel.color_options | info.builder_gel_color_options | source_date_filter=构建胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | builder_gel.price_range | sales.price_range_clean | source_date_filter=构建胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_lamp.lamp_type | info.nail_lamp_type | source_date_filter=美甲灯；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_lamp.price_range | sales.price_range_clean | source_date_filter=美甲灯；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_brush.piece_count | info.nail_brush_piece_count | source_date_filter=美甲笔；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | nail_brush.price_range | sales.price_range_clean | source_date_filter=美甲笔；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | mirror_powder.color | info.mirror_powder_color | source_date_filter=魔镜粉；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | mirror_powder.texture | info.mirror_powder_texture | source_date_filter=魔镜粉；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | mirror_powder.price_range | sales.price_range_clean | source_date_filter=魔镜粉；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | line_drawing_gel.product_form | info.line_drawing_gel_product_form | source_date_filter=拉线胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| 品线维度配置 | line_drawing_gel.price_range | sales.price_range_clean | source_date_filter=拉线胶；enabled=False | mid_monthly_summary | 维度分析 / M3-M5 |  |
| JSON 输出 | M1_1_market_trend | mid_monthly_summary / mid_monthly_sales | _cross_pl + _total：每月各 source_date total_sales / total_amount | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M1_2_bt_share | mid_monthly_summary / mid_monthly_sales | 目标品线 _total：total_sales / bt_sales / bt_share_pct / total_amount / bt_amount / bt_amount_share_pct | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M1_3_asp_comparison | mid_monthly_summary / mid_monthly_sales | 目标品线 _total：avg_asp / bt_avg_asp / asp_premium_pct | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M1_4_recent_13m | mid_monthly_summary / mid_monthly_sales | 目标品线 _total：截至 as_of_month 最近 13 个月 total_sales / bt_sales / total_amount / bt_amount | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M2_1_top10_brands | mid_monthly_summary / mid_monthly_sales | 目标品线 brand 维度：最新完整月 Top10 品牌，market_share_pct=品牌销售额/品线 total_sales | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M2_2_top10_asins | mid_monthly_summary / mid_monthly_sales | 目标品线最新完整月 ASIN 按 sales 排序 Top10，带 brand_raw / brand / title / image / product_url | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M2_3_brand_asp | mid_monthly_summary / mid_monthly_sales | 目标品线 brand 维度 Top10 品牌 ASP 对比 | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| JSON 输出 | M2_4_new_asins | mid_monthly_summary / mid_monthly_sales | 目标品线最新完整月出现、此前月份未出现的 ASIN Top20 | m1_m2_results_*.json | HTML 报告 | 当前报告 as_of_month=2026-04 |
| 展示计算字段 | bt_share_pct | JSON 字段 | bt_sales * 100 / total_sales | HTML 生成脚本 | HTML 报告 |  |
| 展示计算字段 | bt_amount_share_pct | JSON 字段 | bt_amount * 100 / total_amount | HTML 生成脚本 | HTML 报告 |  |
| 展示计算字段 | asp_premium_pct | JSON 字段 | (bt_avg_asp - avg_asp) * 100 / avg_asp | HTML 生成脚本 | HTML 报告 |  |
| 展示计算字段 | market_share_pct | JSON 字段 | brand total_sales * 100 / product-line total_sales | HTML 生成脚本 | HTML 报告 |  |
| 展示计算字段 | Top10内占比 | JSON 字段 | ASIN sales * 100 / SUM(Top10 ASIN sales) | HTML 生成脚本 | HTML 报告 |  |
| 展示计算字段 | 环比 | JSON 字段 | latest month metric vs previous month metric | HTML 生成脚本 | HTML 报告 |  |
| 展示计算字段 | 同比 | JSON 字段 | latest month metric vs same month previous year | HTML 生成脚本 | HTML 报告 |  |
| 报告口径 | as_of_month | 脚本参数 | 当前使用 2026-04，避免使用未结束的 2026-05 | m1_m2_results_*_asof_2026_04.json | HTML 报告 | 如需更保守可切 2026-03 |
| 当前数据库字段 | mid_monthly_sales columns | SQLite PRAGMA | s_date, asin, source_date, country_code, brand_raw, brand, title, image_url, amount, sales, asp, price, price_range_raw, price_range_clean, is_bt | bt_analysis_v1.db | 底表核对 |  |
| 当前数据库字段 | mid_monthly_summary columns | SQLite PRAGMA | s_date, source_date, product_line_name, dimension_name, dimension_value, total_sales, bt_sales, total_amount, bt_amount, asin_count, bt_asin_count, avg_asp, bt_avg_asp | bt_analysis_v1.db | 聚合核对 |  |