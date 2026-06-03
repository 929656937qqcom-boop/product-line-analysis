# 竞品数据表结构盘点报告

- 数据库类型：MySQL-compatible，只读账号
- 执行约束：仅执行 `SHOW` / `DESCRIBE` / `SELECT`；样例抽取 `LIMIT 10` 以内；统计查询均带 `LIMIT`
- 盘点表：`dws.dws_pro_competition_product_info_basic_df`、`dws.dws_pro_competition_product_sales_info_basic_df`

## 1. 表定位

| schema | `SHOW TABLES ... LIKE %competition%` 结果 |
|---|---|
| dws | dws_mkt_feishu_year_competition_product_data_old_df, dws_pro_competition_product_info_basic_df, dws_pro_competition_product_info_basic_old_df, dws_pro_competition_product_sales_info_basic_df |
| ods | 无 |
| dwd | 无 |
| ads | 无 |
| dim | 无 |

精确命中：

| 完整表名 | 表注释 | information_schema.TABLE_ROWS |
|---|---|---:|
| `dws.dws_pro_competition_product_info_basic_df` | 市场竞品分析-标签值宽表 | 41876 |
| `dws.dws_pro_competition_product_sales_info_basic_df` | 竞品数据-销量与销售额表 | 652150 |

## 2. 表基本信息

| 表 | 表注释 | 总行数 | 时间跨度 | 时间粒度数 | ASIN数 | ASIN+国家+品线数 | 品牌数 |
|---|---|---:|---|---:|---:|---:|---:|
| `dws.dws_pro_competition_product_info_basic_df` | 市场竞品分析-标签值宽表 | 41876 | 2023-07 ~ 2026-05 | 35 | 41755 | 41876 | 2340 |
| `dws.dws_pro_competition_product_sales_info_basic_df` | 竞品数据-销量与销售额表 | 652150 | 2023-07 ~ 2026-05 | 35 | 72590 | 90357 | 2747 |

### 2.x 分区/分桶/存储信息

通过 `SHOW CREATE TABLE` 查看，两张表均为 `ENGINE=OLAP`，均声明 `DUPLICATE KEY(s_date)`，并使用 `DISTRIBUTED BY RANDOM BUCKETS AUTO`。DDL 中未看到显式 `PARTITION BY` 子句；从字段层面看，`s_date` 是主要日期/月度键。

## 3. 字段清单：`dws.dws_pro_competition_product_info_basic_df`

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率 | 备注 |
|---:|---|---|---|---|---:|---|
| 1 | `s_date` | `varchar(10)` | 日期 | 2025-11; 2024-03; 2025-07 | 100.0% | 日期；Key=DUP；可空 |
| 2 | `asin` | `varchar(50)` | 商品ASIN | B0B3XHPKY7; B094NRL2M7; B08HYW1Q9N | 100.0% | 商品ASIN；可空 |
| 3 | `source_date` | `varchar(100)` | 产品部品线分类 | 构建胶; 假指甲; 美甲灯 | 100.0% | 产品部品线分类；可空 |
| 4 | `country_code` | `varchar(100)` | 国家代码 | 德国; 英国; US | 100.0% | 国家代码；可空 |
| 5 | `first_type` | `varchar(100)` | 一级品线 | 穿戴甲; 功能胶; 眼部用品 | 89.4% | 一级品线；可空 |
| 6 | `second_type` | `varchar(100)` | 二级品线 | 固态甲片胶; 罐装胶; 美甲灯 | 89.4% | 二级品线；可空 |
| 7 | `detail_type` | `varchar(100)` | 三级品线 | 1对; 300pcs; 5色 | 89.4% | 三级品线；可空 |
| 8 | `first_category` | `varchar(100)` | 一级品类 |  | 0.0% | 一级品类；可空 |
| 9 | `second_category` | `varchar(100)` | 二级品类 |  | 0.0% | 二级品类；可空 |
| 10 | `third_category` | `varchar(100)` | 三级品类 |  | 0.0% | 三级品类；可空 |
| 11 | `image_url` | `varchar(500)` | 主图URL | https://m.media-amazon.com/images/I/71GU1KC7b8L._SX679_.jpg; https://m.media-amazon.com/images/I/71xvDcoNesL._SY355_.jpg; https://m.media-amazon.com/images/I/71Y0zbZvGuL._SY450_.jpg | 90.5% | 主图URL；可空 |
| 12 | `title` | `varchar(500)` | 商品标题 | Beetles Merry Glow Valentines Gel Polish Set - 8 Holiday Colors Gel Nail Gift B…; MAYCHAO 15ML Astral Cat Eye Gel Nail Polish 1Pc Deep Blue Glitter Cat Eye Gel P…; BORN PRETTY Cat Magnetic Eye Gel Nail Polish Jelly Glass Magnetic Gel Polish 15… | 90.5% | 商品标题；可空 |
| 13 | `brand` | `varchar(100)` | 品牌 | Gaoy; Bevimee; Mtssii | 88.5% | 品牌；可空 |
| 14 | `nail_lamp_type` | `varchar(100)` | 美甲灯-形态 | 无支架一字灯; 78瓦美甲灯; 折叠灯 | 1.6% | 美甲灯-形态；可空 |
| 15 | `nail_lamp_price_range` | `varchar(500)` | 美甲灯价格区间 | 25-30; 20-25; 35-40 | 0.7% | 美甲灯价格区间；可空 |
| 16 | `nail_lamp_bead_count` | `varchar(200)` | 美甲灯-灯珠数量 | 4 | 0.0% | 美甲灯-灯珠数量；可空 |
| 17 | `nail_lamp_is_elec` | `varchar(50)` | 美甲灯-是否蓄电 | 无支架; 大灯+打磨机; 蛋灯 | 1.9% | 美甲灯-是否蓄电；可空 |
| 18 | `nail_lamp_included_func` | `varchar(200)` | 美甲灯-附带功能 |  | 0.0% | 美甲灯-附带功能；可空 |
| 19 | `nail_lamp_color` | `varchar(100)` | 美甲灯-颜色 | 白色; 粉色 | 0.0% | 美甲灯-颜色；可空 |
| 20 | `st_lamp_category` | `varchar(100)` | st-灯-大类 | 小灯; 大灯 | 0.5% | st-灯-大类；可空 |
| 21 | `st_morphology` | `varchar(100)` | st-灯-形态 | 鼠标灯+4色; 鼠标灯+8色; 大灯+40色 | 0.5% | st-灯-形态；可空 |
| 22 | `st_color_gel_count` | `varchar(20)` | st-色胶数 | 9; 27; 25 | 0.5% | st-色胶数；可空 |
| 23 | `st_color` | `varchar(100)` | st-销售季节 | 春夏; 全年; 春季 | 0.5% | st-销售季节；可空 |
| 24 | `st_morphology_difference` | `varchar(100)` | st-甲片形态 | 甲片 | 0.0% | st-甲片形态；可空 |
| 25 | `st_gel_type2` | `varchar(100)` | st-胶体类型 | 闪片+纯色; 闪片,猫眼,螺纹,纯色,裸透; 纯色 | 0.5% | st-胶体类型；可空 |
| 26 | `st_morphology_classification` | `varchar(100)` | st-形态划分 | 鼠标灯+1色; 大灯+35色; 5-9 | 0.5% | st-形态划分；可空 |
| 27 | `st_morphology_class` | `varchar(100)` | st-形态 | 大灯+45色; 大灯+55色; 大灯+35色 | 0.1% | st-形态；可空 |
| 28 | `st_lamp_subcategory` | `varchar(100)` | st-灯-细分 | 蛋灯; 鼠标灯; 大灯 | 0.5% | st-灯-细分；可空 |
| 29 | `st_polish_machine_morphology` | `varchar(100)` | st-打磨机形态 | 打磨机 | 0.0% | st-打磨机形态；可空 |
| 30 | `st_gel_type1` | `varchar(100)` | st-套组类型 | 纯色; 混合套组; 裸透 | 0.5% | st-套组类型；可空 |
| 31 | `color_gel_is_hema_free` | `varchar(100)` | 彩胶-free | 是; 否 | 13.2% | 彩胶-free；可空 |
| 32 | `color_gel_sub_category` | `varchar(100)` | 彩胶-猫眼细分 | 陶瓷猫眼; 混合猫眼; 冰沙猫眼 | 1.8% | 彩胶-猫眼细分；可空 |
| 33 | `color_gel_net_volume` | `varchar(20)` | 彩胶-容量 | 12ML; 8ML; 0 | 7.2% | 彩胶-容量；可空 |
| 34 | `color_gel_category_class` | `varchar(100)` | 彩胶-胶体细分 | 闪-大闪片; 闪-碎钻; 螺纹 | 4.2% | 彩胶-胶体细分；可空 |
| 35 | `color_gel_category_old` | `varchar(100)` | 彩胶-胶体 | 纯色胶; 特色胶; 混合套组 | 13.2% | 彩胶-胶体；可空 |
| 36 | `color_gel_seasonal_collection` | `varchar(100)` | 彩胶-季节 | 春; 春夏; 圣诞节 | 13.2% | 彩胶-季节；可空 |
| 37 | `color_gel_color` | `varchar(100)` | 彩胶-颜色 | Green绿色; Silver银色; Brown褐色 | 13.2% | 彩胶-颜色；可空 |
| 38 | `color_gel_quantity` | `varchar(200)` | 彩胶-支数 | 36色; 8色; 10色 | 13.2% | 彩胶-支数；可空 |
| 39 | `color_gel_one_color_one_impression` | `varchar(100)` | 彩胶-是否一色一印 | 是; 否 | 13.2% | 彩胶-是否一色一印；可空 |
| 40 | `nail_brush_product_line` | `varchar(100)` | 美甲笔-二级品线 | 60支; 美甲笔2支; 10支 | 2.6% | 美甲笔-二级品线；可空 |
| 41 | `nail_brush_piece_count` | `varchar(200)` | 美甲笔-支数 | 2; 31; 11 | 2.6% | 美甲笔-支数；可空 |
| 42 | `builder_gel_category` | `varchar(100)` | 构建胶-一级品线 | 构建美甲 | 1.7% | 构建胶-一级品线；可空 |
| 43 | `builder_gel_size_and_form` | `varchar(100)` | 构建胶-支数形态 | 2色; 4色; 20色 | 1.7% | 构建胶-支数形态；可空 |
| 44 | `builder_gel_sub_category` | `varchar(100)` | 构建胶-二级品线 | 厚builder; 中等builder; 塑形捏捏胶 | 1.7% | 构建胶-二级品线；可空 |
| 45 | `builder_gel_season` | `varchar(100)` | 构建胶-季节 |  | 0.0% | 构建胶-季节；可空 |
| 46 | `builder_gel_special` | `varchar(200)` | 构建胶-特殊特性 |  | 0.0% | 构建胶-特殊特性；可空 |
| 47 | `builder_gel_color_options` | `varchar(100)` | 构建胶-色系 | 粉色; 透明+裸色+白; 白色+粉色 | 1.7% | 构建胶-色系；可空 |
| 48 | `false_nail_application_type` | `varchar(100)` | 假指甲-全贴、半贴 | 半贴; 全贴; s | 3.7% | 假指甲-全贴、半贴；可空 |
| 49 | `false_nail_pieces` | `varchar(200)` | 假指甲-数量 | 全磨砂; 半磨砂; 带色甲片 | 3.7% | 假指甲-数量；可空 |
| 50 | `false_nail_for_use` | `varchar(100)` | 假指甲-使用部位 | 15; 12; 手 | 3.7% | 假指甲-使用部位；可空 |
| 51 | `false_nail_process` | `varchar(100)` | 假指甲-甲片工艺 | 白色; 全透明; 全透明+自然色 | 3.6% | 假指甲-甲片工艺；可空 |
| 52 | `false_nail_configuration` | `varchar(100)` | 假指甲-配置 | 甲片+胶水+灯; 甲片+胶水+灯+功能胶; 甲片+胶水+灯+预处理套组 | 0.1% | 假指甲-配置；可空 |
| 53 | `false_nail_price_range` | `varchar(50)` | 假指甲-价格带 |  | 0.0% | 假指甲-价格带；可空 |
| 54 | `false_nail_set` | `varchar(100)` | 假指甲-甲片延长套组 | 甲片; 甲片延长套组 | 85.4% | 假指甲-甲片延长套组；可空 |
| 55 | `false_nail_length` | `varchar(50)` | 假指甲-长短 | xs/xxs; 0; xxxxl | 3.6% | 假指甲-长短；可空 |
| 56 | `false_nail_form` | `varchar(100)` | 假指甲-甲型 | 方; 鸭嘴; 异形甲 | 2.8% | 假指甲-甲型；可空 |
| 57 | `false_nail_pack` | `varchar(100)` | 假指甲-甲片 |  | 0.0% | 假指甲-甲片；可空 |
| 58 | `false_nail_shape` | `varchar(100)` | 假指甲-甲型 |  | 0.0% | 假指甲-甲型；可空 |
| 59 | `utility_gel_function_set` | `varchar(100)` | 功能胶-功能胶套组 | 透明橡胶底胶; 底胶+封层; 4支 | 3.6% | 功能胶-功能胶套组；可空 |
| 60 | `utility_gel_top` | `varchar(100)` | 功能胶-特色封层细分 |  | 0.0% | 功能胶-特色封层细分；可空 |
| 61 | `utility_is_hema_free` | `varchar(100)` | 功能胶-free | 是; 否 | 3.5% | 功能胶-free；可空 |
| 62 | `utility_gel_function_set_volume` | `varchar(20)` | 功能胶-容量 | 36ML; 13ML; 7.5ML | 2.9% | 功能胶-容量；可空 |
| 63 | `utility_gel_consistency` | `varchar(100)` | 功能胶-形态 | 无酸底漆; 封层; 结合剂底胶 | 3.6% | 功能胶-形态；可空 |
| 64 | `utility_gel_top_type` | `varchar(100)` | 功能胶-封层类型 |  | 0.0% | 功能胶-封层类型；可空 |
| 65 | `utility_detergent_set` | `varchar(100)` | 功能胶-干燥剂套组 |  | 0.0% | 功能胶-干燥剂套组；可空 |
| 66 | `utility_rubber_bottom_gel_color` | `varchar(100)` | 功能胶-橡胶底胶色系 |  | 0.0% | 功能胶-橡胶底胶色系；可空 |
| 67 | `utility_bottom_gel_type` | `varchar(100)` | 功能胶-底胶类型 |  | 0.0% | 功能胶-底胶类型；可空 |
| 68 | `utility_nail_application_date` | `varchar(10)` | 指甲油-上架时间 |  | 0.0% | 指甲油-上架时间；可空 |
| 69 | `nail_polish_main_line` | `varchar(100)` | 指甲油-一级品线 | 指甲油 | 13.8% | 指甲油-一级品线；可空 |
| 70 | `nail_polish_collection` | `varchar(100)` | 指甲油-品线细分 | 纯15色儿童指甲油; 1支-哑光亮油; 3色指甲油套装 | 13.8% | 指甲油-品线细分；可空 |
| 71 | `nail_polish_formula_type` | `varchar(100)` | 指甲油-胶体属性 | 闪片; 底油亮油 2 in 1; 晕染液 | 13.4% | 指甲油-胶体属性；可空 |
| 72 | `nail_polish_bottle_size` | `varchar(200)` | 指甲油-容量 | 5ml; 15ml*4; 13.5 | 0.3% | 指甲油-容量；可空 |
| 73 | `nail_polish_color_collection` | `varchar(100)` | 指甲油-颜色色系 | 混色套组; Grey 灰色; 10片装 | 13.7% | 指甲油-颜色色系；可空 |
| 74 | `nail_polish_sub_line` | `varchar(100)` | 指甲油-二级品线 | 儿童指甲油; 功能性指甲油套装（多支装）; 儿童指甲油套装（多支装） | 13.8% | 指甲油-二级品线；可空 |
| 75 | `nail_polish_seasonal_collection` | `varchar(100)` | 指甲油-季节 | 春夏; 秋冬; 秋 | 0.2% | 指甲油-季节；可空 |
| 76 | `nail_polish_quantity` | `varchar(200)` | 指甲油-数量 |  | 0.0% | 指甲油-数量；可空 |
| 77 | `press_on_nails_product_tier` | `varchar(100)` | 穿戴甲-二级品线 | 成品穿戴甲-速干; 成品穿戴甲-果冻贴; 预设计穿戴甲-纯甲片 | 18.8% | 穿戴甲-二级品线；可空 |
| 78 | `press_on_nails_nail_length` | `varchar(500)` | 穿戴甲-长度 | 超短; 超长; 短+长 | 18.8% | 穿戴甲-长度；可空 |
| 79 | `press_on_nails_target_age_group` | `varchar(100)` | 穿戴甲-人群 | 成人; 儿童 | 18.8% | 穿戴甲-人群；可空 |
| 80 | `press_on_nails_nail_shape` | `varchar(100)` | 穿戴甲-甲型 | 方圆指甲; 梯形+方圆; 0 | 18.8% | 穿戴甲-甲型；可空 |
| 81 | `press_on_nails_design_theme` | `varchar(200)` | 穿戴甲-款式 | 其他款式; 纯色; 裸色 | 18.8% | 穿戴甲-款式；可空 |
| 82 | `press_on_range_price` | `varchar(50)` | 穿戴甲-价格区间 |  | 0.0% | 穿戴甲-价格区间；可空 |
| 83 | `eyelashes_lash_length` | `varchar(200)` | 假睫毛-睫毛毛长 | 15mm; 11mm; 12-14mm | 27.0% | 假睫毛-睫毛毛长；可空 |
| 84 | `eyelashes_curl_degree` | `varchar(500)` | 假睫毛-卷翘度 | D; 细刷; 200D | 26.5% | 假睫毛-卷翘度；可空 |
| 85 | `eyelashes_style` | `varchar(100)` | 假睫毛-款式 | 朵毛; 免胶朵毛; 0 | 27.2% | 假睫毛-款式；可空 |
| 86 | `eyelashes_sub_category` | `varchar(100)` | 假睫毛-二级品线 | 睫毛膏; remover; 睫毛卸除 | 27.3% | 假睫毛-二级品线；可空 |
| 87 | `eyelashes_quantity` | `varchar(200)` | 假睫毛-数量 |  | 0.0% | 假睫毛-数量；可空 |
| 88 | `eyelashes_fluffiness` | `varchar(500)` | 假睫毛-蓬松感 | 40D+50D; 30D; 56D | 27.0% | 假睫毛-蓬松感；可空 |
| 89 | `eyelashes_density` | `varchar(500)` | 假睫毛-密度 | 40D+50D; 20D+40D+50D; 30D | 27.0% | 假睫毛-密度；可空 |
| 90 | `eyelashes_detail_category` | `varchar(100)` | 假睫毛-细分品线 | 免胶对毛; 睫毛膏; 二合一睫毛胶 | 27.2% | 假睫毛-细分品线；可空 |
| 91 | `eyelashes_band_length` | `varchar(200)` | 假睫毛-睫毛梗长 | 0.05; 0.07; B | 27.0% | 假睫毛-睫毛梗长；可空 |
| 92 | `mirror_powder_jar_count` | `varchar(200)` | 魔镜粉-数量 | 66色; 8色; 36色 | 1.3% | 魔镜粉-数量；可空 |
| 93 | `mirror_powder_color` | `varchar(100)` | 魔镜粉-颜色 | 红色; 粉色+金色; 金色 | 1.3% | 魔镜粉-颜色；可空 |
| 94 | `mirror_powder_texture` | `varchar(100)` | 魔镜粉-质地 | 魔镜液; 液体; 粉状 | 0.9% | 魔镜粉-质地；可空 |
| 95 | `mirror_powder_effect_intensity` | `varchar(500)` | 魔镜粉-镜面效果 | 金属+镭射; 极光; 金属+全息+变色龙 | 1.3% | 魔镜粉-镜面效果；可空 |
| 96 | `line_drawing_gel_product_form` | `varchar(100)` | 拉线胶-产品形态 | 16; 4; 6 | 1.2% | 拉线胶-产品形态；可空 |
| 97 | `line_drawing_gel_specialty_type` | `varchar(100)` | 拉线胶-特性类型 | 金属; 0 | 0.1% | 拉线胶-特性类型；可空 |
| 98 | `line_drawing_gel_viscosity` | `varchar(50)` | 拉线胶-粘度 | 0; 瓶装; 罐装胶 | 0.1% | 拉线胶-粘度；可空 |
| 99 | `etl_time` | `varchar(300)` | ETL处理时间 | 2025-12-25; 2026-05-14 07:35:00 | 100.0% | ETL处理时间；可空 |

### 3.x 字段分类归纳

| 分类 | 包含字段 | 说明 |
|---|---|---|
| 标识字段 | `asin`, `country_code`, `image_url`, `title`, `brand` | ASIN、国家、品牌、标题、图片等主标识 |
| 品线/分类维度 | `first_type`, `second_type`, `detail_type`, `first_category`, `second_category`, `third_category`, `nail_lamp_type`, `st_lamp_category`, `st_lamp_subcategory`, `color_gel_sub_category`, `color_gel_category_class`, `color_gel_category_old`, `nail_brush_product_line`, `builder_gel_category`, `builder_gel_sub_category`, `false_nail_application_type`, `utility_gel_top_type`, `utility_bottom_gel_type`, `nail_polish_main_line`, `nail_polish_formula_type`, `nail_polish_sub_line`, `eyelashes_sub_category`, `eyelashes_detail_category`, `line_drawing_gel_specialty_type` | 用于按品线/品类筛选与汇总 |
| 产品属性维度 | `nail_lamp_is_elec`, `nail_lamp_included_func`, `nail_lamp_color`, `st_morphology`, `st_color_gel_count`, `st_color`, `st_morphology_difference`, `st_gel_type2`, `st_morphology_classification`, `st_morphology_class`, `st_polish_machine_morphology`, `st_gel_type1`, `color_gel_is_hema_free`, `color_gel_net_volume`, `color_gel_color`, `color_gel_quantity`, `color_gel_one_color_one_impression`, `nail_brush_piece_count`, `builder_gel_size_and_form`, `builder_gel_special`, `builder_gel_color_options`, `false_nail_pieces`, `false_nail_for_use`, `false_nail_process`, `false_nail_configuration`, `false_nail_set`, `false_nail_length`, `false_nail_form`, `false_nail_pack`, `false_nail_shape`, `utility_gel_function_set`, `utility_gel_top`, `utility_is_hema_free`, `utility_gel_function_set_volume`, `utility_gel_consistency`, `utility_detergent_set`, `utility_rubber_bottom_gel_color`, `nail_polish_collection`, `nail_polish_bottle_size`, `nail_polish_color_collection`, `nail_polish_quantity`, `press_on_nails_product_tier`, `press_on_nails_nail_length`, `press_on_nails_target_age_group`, `press_on_nails_nail_shape`, `press_on_nails_design_theme`, `eyelashes_lash_length`, `eyelashes_curl_degree`, `eyelashes_style`, `eyelashes_quantity`, `eyelashes_fluffiness`, `eyelashes_density`, `eyelashes_band_length`, `mirror_powder_jar_count`, `mirror_powder_color`, `mirror_powder_texture`, `mirror_powder_effect_intensity`, `line_drawing_gel_product_form`, `line_drawing_gel_viscosity` | 各品线的产品标签/属性字段 |
| 价格指标 | `nail_lamp_price_range`, `false_nail_price_range`, `press_on_range_price` | 价格、价格段、ASP |
| 销售指标 | 无 | 销量、销售额、上市天数等交易相关指标 |
| 排名指标 | 无 | 榜单/BSR排名字段 |
| 评论指标 | 无 | 评分、评论量等用户反馈字段 |
| 广告指标 | `nail_lamp_bead_count` | 广告花费、ACoS等字段 |
| 时间字段 | `s_date`, `source_date`, `color_gel_seasonal_collection`, `builder_gel_season`, `utility_nail_application_date`, `nail_polish_seasonal_collection`, `etl_time` | 日期、季节、ETL时间等 |
| 其他 | 无 | 暂未归类字段 |

### 3.x 关键分布

**国家分布 Top20**

| 值 | 行数 |
|---|---:|
| US | 41491 |
| 英国 | 247 |
| 德国 | 138 |

**source_date/品线分布 Top20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 11455 |
| 穿戴甲 | 7859 |
| 彩胶 | 7294 |
| 指甲油 | 5761 |
| 待定分类-产品部 | 2229 |
| 假指甲 | 1740 |
| 功能胶 | 1605 |
| 美甲笔 | 1106 |
| 美甲灯 | 819 |
| 构建胶 | 730 |
| 魔镜粉 | 532 |
| 拉线胶 | 509 |
| 彩胶初学者套装 | 237 |

**一级品线 Top20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 10546 |
| 甲油胶 | 7401 |
| 指甲油 | 5637 |
| 穿戴甲 | 5496 |
| 配件 | 2675 |
| 假指甲 | 1732 |
| 功能胶 | 1411 |
| 胶水 | 855 |
| 款式创作 | 854 |
| 构建美甲 | 673 |
| 款式胶水 | 98 |
| 指甲护理 | 20 |
| 延长胶美甲 | 12 |
| D粉美甲 | 11 |
| 待定 | 9 |
| 魔镜粉 | 5 |
| 指甲相关产品 | 3 |
| 其他 | 3 |
| 非美甲 | 1 |
| 功能胶 | 1 |

**二级品线 Top20**

| 值 | 行数 |
|---|---:|
| 彩胶 | 7074 |
| 假睫毛 | 6585 |
| 指甲油 | 4157 |
| 甲片 | 1915 |
| 美甲笔 | 1852 |
| 速干 | 1547 |
| 果冻胶 | 1466 |
| 纯朵毛 | 946 |
| 美甲灯 | 820 |
| 成品穿戴甲-果冻贴 | 700 |
| 穿戴甲 | 699 |
| 朵毛套组 | 645 |
| 魔镜粉 | 568 |
| 睫毛工具 | 526 |
| 指甲油套组 | 489 |
| 快干胶 | 421 |
| 封层 | 400 |
| 构建胶 | 396 |
| 功能胶套组 | 395 |
| 纯对毛 | 394 |

**细分品线 Top20**

| 值 | 行数 |
|---|---:|
| 1色 | 9028 |
| 假睫毛 | 6585 |
| 6色 | 2073 |
| 24 | 1884 |
| 30 | 1289 |
| 1支 | 851 |
| 穿戴甲 | 666 |
| 2色 | 505 |
| 多功能彩绘笔 | 330 |
| 涂鸦笔 | 310 |
| 睫毛精华液 | 281 |
| 亚克力笔 | 275 |
| 朵毛 | 267 |
| 20色 | 257 |
| 280pcs | 237 |
| 12色 | 229 |
| 2支 | 222 |
| 32 | 214 |
| 24pcs | 212 |
| 拉线笔 | 185 |

**品牌分布 Top20**

| 值 | 行数 |
|---|---:|
| Beetles Gel Polish | 2102 |
| Glamermaid | 955 |
| Sally Hansen | 881 |
| Modelones | 745 |
| Opi | 692 |
| Gaoy | 672 |
| Double Rhythm | 671 |
| Kiss | 641 |
| Essie | 596 |
| Born Pretty | 472 |
| Vavalash | 464 |
| Ardell | 377 |
| Rarjsm | 374 |
| B&qaugen | 374 |
| Una Gella | 334 |
| Melodysusie | 299 |
| Dazzle Dry | 296 |
| Btartbox | 290 |
| Canni | 276 |
| Saviland | 274 |

**包含 Beetles/自有品牌线索**

| 品牌 | 行数 |
|---|---:|
| Beetles Gel Polish | 2102 |

## 3. 字段清单：`dws.dws_pro_competition_product_sales_info_basic_df`

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率 | 备注 |
|---:|---|---|---|---|---:|---|
| 1 | `s_date` | `varchar(50)` | 销售日期 | 2026-03; 2025-09; 2025-06 | 100.0% | 销售日期；Key=DUP；可空 |
| 2 | `asin` | `varchar(50)` | ASIN | B07K7284TH; B0BQR82TDL; B0CPT7XJKN | 100.0% | ASIN；非空 |
| 3 | `source_date` | `varchar(100)` | 品线-产品部分类 | 穿戴甲; 美甲笔; 功能胶 | 100.0% | 品线-产品部分类；可空 |
| 4 | `country_code` | `varchar(10)` | 国家 | US | 100.0% | 国家；可空 |
| 5 | `first_type` | `varchar(100)` | 一级品线 | 配件; 胶水; 指甲护理 | 96.8% | 一级品线；可空 |
| 6 | `second_type` | `varchar(100)` | 二级品线 | 朵毛套组; 磁性对毛; UV | 96.8% | 二级品线；可空 |
| 7 | `detail_type` | `varchar(100)` | 品线细分 | 216片全透甲片; 穿戴甲; 28 | 96.8% | 品线细分；可空 |
| 8 | `first_category` | `varchar(100)` | 一级品类 | 穿戴甲体系; UV彩胶体系 | 0.0% | 一级品类；可空 |
| 9 | `second_category` | `varchar(100)` | 二级品类 | 三步彩胶; 三步胶美甲工具套装 | 0.0% | 二级品类；可空 |
| 10 | `third_category` | `varchar(100)` | 三级品类 | 三步胶美甲工具套装; 三步彩胶 | 0.0% | 三级品类；可空 |
| 11 | `image_url` | `varchar(500)` | 产品图片URL | https://m.media-amazon.com/images/I/71-mP6NIMjL._SX569_.jpg; https://m.media-amazon.com/images/I/6103Fx-i0IL._SX466_.jpg; https://m.media-amazon.com/images/I/71BQK01LCeL._SY355_.jpg | 96.8% | 产品图片URL；可空 |
| 12 | `title` | `varchar(500)` | 产品标题 | KISS Lash Couture Rebel Collection, False Eyelashes, Main Character', 12 mm, In…; Aprés Gel-X® Sculpted Coffin Short Tip Box | 500pc Gel-X Tips, 11 Sizes 00-9, P…; DIY Lash Extension Kit Natural Lash Clusters 30D+40D Mix 9-16 mm D lndividual L… | 96.8% | 产品标题；可空 |
| 13 | `brand` | `varchar(100)` | 品牌 | Opi; Double Rhythm; Nicyvfv | 70.3% | 品牌；可空 |
| 14 | `amount_from_ghostseller` | `decimalv3(15, 4)` | 月销量-卖家精灵-全局 | 8000; 900; 500 | 51.2% | 月销量-卖家精灵-全局；可空 |
| 15 | `amount_from_by` | `int(11)` | 月销量-by系统-全局 | 5000; 74; 113 | 97.2% | 月销量-by系统-全局；可空 |
| 16 | `sales_from_by` | `decimalv3(15, 4)` | 月销售额-by系统-全局 | 499.5; 9990; 4800 | 96.7% | 月销售额-by系统-全局；可空 |
| 17 | `sales_from_ghostseller` | `decimalv3(15, 4)` | 月销售额-卖家精灵-全局 | 95; 3029; 5 | 50.8% | 月销售额-卖家精灵-全局；可空 |
| 18 | `price_from_ghostseller` | `decimalv3(15, 4)` | 月均价-卖家精灵-全局 | 10; 14.56; 5.94 | 60.5% | 月均价-卖家精灵-全局；可空 |
| 19 | `price_from_ghostseller_r` | `decimalv3(15, 4)` | 月均价-卖家精灵-全局-日常价 | 9; 3.75; 8.99 | 38.5% | 月均价-卖家精灵-全局-日常价；可空 |
| 20 | `price_from_by_m` | `decimalv3(15, 4)` | member_price-BY系统-全局 | 4.79; 12.99; 52.99 | 98.3% | member_price-BY系统-全局；可空 |
| 21 | `price_from_by_c` | `decimalv3(15, 4)` | coupon_price-BY系统-全局 | 4.66; 0.85; 1.9 | 69.8% | coupon_price-BY系统-全局；可空 |
| 22 | `price_from_by_p` | `decimalv3(15, 4)` | price_from_by_price-BY系统-全局 | 4.19; 12.59; 7.58 | 90.1% | price_from_by_price-BY系统-全局；可空 |
| 23 | `price_from_by_range` | `varchar(100)` | price_from_by_price-BY系统-全局-范围 | [26, +∞); [35,39.99); [25,30) | 54.5% | price_from_by_price-BY系统-全局-范围；可空 |
| 24 | `asp_from_ghostseller` | `decimalv3(15, 4)` | 月ASP-卖家精灵-全局 | 14.99; 18; 29.99 | 48.0% | 月ASP-卖家精灵-全局；可空 |
| 25 | `asp_from_by` | `decimalv3(15, 4)` | 月ASP-by系统-全局 | 27.99; 13.99; 9.48 | 56.9% | 月ASP-by系统-全局；可空 |
| 26 | `sales_season` | `varchar(50)` | 销售季节 |  | 0.0% | 销售季节；可空 |
| 27 | `days_listed` | `int(11)` | 上市天数 |  | 0.0% | 上市天数；可空 |

### 3.x 字段分类归纳

| 分类 | 包含字段 | 说明 |
|---|---|---|
| 标识字段 | `asin`, `country_code`, `image_url`, `title`, `brand` | ASIN、国家、品牌、标题、图片等主标识 |
| 品线/分类维度 | `first_type`, `second_type`, `detail_type`, `first_category`, `second_category`, `third_category` | 用于按品线/品类筛选与汇总 |
| 产品属性维度 | 无 | 各品线的产品标签/属性字段 |
| 价格指标 | `price_from_ghostseller`, `price_from_ghostseller_r`, `price_from_by_m`, `price_from_by_c`, `price_from_by_p`, `price_from_by_range`, `asp_from_ghostseller`, `asp_from_by` | 价格、价格段、ASP |
| 销售指标 | `amount_from_ghostseller`, `amount_from_by`, `sales_from_by`, `sales_from_ghostseller`, `days_listed` | 销量、销售额、上市天数等交易相关指标 |
| 排名指标 | 无 | 榜单/BSR排名字段 |
| 评论指标 | 无 | 评分、评论量等用户反馈字段 |
| 广告指标 | 无 | 广告花费、ACoS等字段 |
| 时间字段 | `s_date`, `source_date`, `sales_season` | 日期、季节、ETL时间等 |
| 其他 | 无 | 暂未归类字段 |

### 3.x 关键分布

**国家分布 Top20**

| 值 | 行数 |
|---|---:|
| US | 652150 |

**source_date/品线分布 Top20**

| 值 | 行数 |
|---|---:|
| 待定分类-产品部 | 296142 |
| 穿戴甲 | 91376 |
| 彩胶 | 82084 |
| 假睫毛 | 64307 |
| 指甲油 | 39182 |
| 功能胶 | 31092 |
| 假指甲 | 20682 |
| 美甲灯 | 5973 |
| 美甲笔 | 5831 |
| 构建胶 | 4862 |
| 拉线胶 | 4639 |
| 魔镜粉 | 3427 |
| 彩胶初学者套装 | 2553 |

**一级品线 Top20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 172662 |
| 穿戴甲 | 113583 |
| 甲油胶 | 88184 |
| 指甲油 | 83291 |
| 配件 | 55862 |
| 款式创作 | 32912 |
| 功能胶 | 29404 |
| 假指甲 | 22096 |
| 构建美甲 | 10129 |
| D粉美甲 | 7287 |
| 胶水 | 4293 |
| 指甲护理 | 2941 |
| 延长胶美甲 | 2680 |
| 款式胶水 | 1808 |
| 亚克力 | 1604 |
| 待定 | 1344 |
| 凝胶甲片 | 226 |
| 非美甲 | 200 |
| 其他 | 187 |
| 除尘刷 | 153 |

**二级品线 Top20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 136906 |
| 彩胶 | 81276 |
| 指甲油 | 62817 |
| 成品穿戴甲-果冻贴 | 27768 |
| 甲片 | 26204 |
| 速干 | 26132 |
| 果冻胶 | 24900 |
| 美甲笔 | 16254 |
| 穿戴甲 | 12800 |
| 贴纸 | 12022 |
| 纯朵毛 | 8864 |
| 钻饰 | 8741 |
| 功能胶套组 | 7237 |
| 成品穿戴甲-速干 | 7123 |
| 魔镜粉 | 6465 |
| D粉 | 6375 |
| 指甲油套组 | 6372 |
| 封层 | 6206 |
| 彩胶+指甲油 | 6178 |
| 打磨机 | 6088 |

**细分品线 Top20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 136916 |
| 1色 | 122978 |
| 24 | 42725 |
| 30 | 26179 |
| 6色 | 25525 |
| 1支 | 12720 |
| 穿戴甲 | 12238 |
| 美甲贴纸 | 11924 |
| 2色 | 10037 |
| 钻饰 | 8667 |
| 1pcs | 8604 |
| 1 | 5859 |
| 1色D粉 | 4812 |
| 32 | 4788 |
| 24pcs | 3305 |
| 20色 | 3172 |
| 12色 | 3170 |
| 底胶+封层 | 3126 |
| 睫毛精华液 | 3075 |
| 亚克力笔 | 3003 |

**品牌分布 Top20**

| 值 | 行数 |
|---|---:|
| Beetles Gel Polish | 27992 |
| Sally Hansen | 13186 |
| Gaoy | 11613 |
| Modelones | 10614 |
| Opi | 10425 |
| Essie | 9162 |
| Kiss | 8236 |
| Double Rhythm | 7874 |
| Veyes Inc | 6857 |
| Daisy Dnd | 6594 |
| Rarjsm | 6316 |
| Ardell | 5871 |
| Born Pretty | 5739 |
| Vavalash | 5202 |
| Glamermaid | 4815 |
| Btartbox | 4455 |
| Canni | 4426 |
| Ilnp Cosmetics, Inc. | 4363 |
| Sns Healthy Natural Nails | 3985 |
| Impress | 3962 |

**BY价格段 Top20**

| 值 | 行数 |
|---|---:|
| [5,9.99) | 104079 |
| [5,10) | 62905 |
| [5, 10) | 32120 |
| [10,14.99) | 16342 |
| [10,15) | 14929 |
| [15,19.99) | 12567 |
| [5,7.99) | 9849 |
| [8,10.99) | 9755 |
| [15,20) | 8888 |
| [11,13.99) | 8075 |
| [0,5) | 5909 |
| [0,4.99) | 5217 |
| [10, 15) | 4663 |
| [25,29.99) | 3647 |
| [20,24.99) | 3620 |
| [15, 20) | 3444 |
| [14,16.99) | 3394 |
| [5,8) | 3334 |
| [8,10) | 3225 |
| [0, 5) | 2833 |

**包含 Beetles/自有品牌线索**

| 品牌 | 行数 |
|---|---:|
| Beetles Gel Polish | 27992 |

## 4. 两表关联关系

共同字段共 13 个：`s_date`, `asin`, `source_date`, `country_code`, `first_type`, `second_type`, `detail_type`, `first_category`, `second_category`, `third_category`, `image_url`, `title`, `brand`

| 指标 | 数量 |
|---|---:|
| 两表共同 ASIN 数 | 41120 |
| 两表共同 ASIN+国家 数 | 41116 |
| 属性表 ASIN+国家 数 | 41876 |
| 销售表 ASIN+国家 数 | 72590 |
| 两表共同 ASIN+国家+source_date 数 | 41057 |
| 属性表 ASIN+国家+source_date 数 | 41876 |
| 销售表 ASIN+国家+source_date 数 | 90357 |

推荐 JOIN 键：

- 明细分析优先：`asin + country_code + source_date`，其中 `source_date` 实际是“品线/产品部分类”而不是日期。
- 时间序列销售分析：销售表按 `s_date` 月度展开；属性表的 `s_date` 更像属性快照日期，和销售月份不一定一一匹配。建议先用属性表最新快照或按 `asin + country_code + source_date` 去重后，再关联销售月度事实。
- 可组合视角：按品牌/品线/类目/价格段/属性标签拆解销量、销售额、ASP；识别 Beetles 自有品牌与竞品在相同品线下的表现。

## 5. 与彩胶月报底座的覆盖度初判

| 底座需求 | 覆盖情况 | 说明 |
|---|---|---|
| SKU/ASIN 主数据（产品属性） | 部分覆盖 | 有 ASIN、品牌、标题、图片、品线、彩胶等属性；未见 SKU 字段。 |
| 市场/竞品销额、销量、市占 | 部分覆盖 | 销售表有销量/销售额，可按品线聚合估算份额；未见直接市占字段。 |
| 竞品 ASP / 价格段 | 覆盖 | 有 `price_from_*`、`asp_from_*`、`price_from_by_range`。 |
| 竞品 Top 排名 | 不覆盖 | 未发现 BSR/rank/top 排名字段。 |
| 竞品评论/评分 | 不覆盖 | 未发现 rating/review/comment 字段。 |
| 大盘市场销额/销量 | 部分覆盖 | 可基于表内全部 ASIN 聚合；是否等于完整大盘需业务确认采集范围。 |
| BT 自有产品数据 | 部分覆盖 | 品牌分布中存在 Beetles/Beetles Gel Polish 等；但不是内部经营明细。 |

## 6. 多品线复用评估

- 品线隔离方式：同一张表内通过 `source_date`、`first_type`、`second_type`、`detail_type` 等字段筛选；不是每个品线独立表。
- 表中已有品线：`source_date` Top 值包括 假睫毛, 穿戴甲, 彩胶, 指甲油, 待定分类-产品部, 假指甲, 功能胶, 美甲笔, 美甲灯, 构建胶, 魔镜粉, 拉线胶, 彩胶初学者套装；`first_type` Top 值包括 假睫毛, 甲油胶, 指甲油, 穿戴甲, 配件, 假指甲, 功能胶, 胶水, 款式创作, 构建美甲, 款式胶水, 指甲护理, 延长胶美甲, D粉美甲, 待定, 魔镜粉, 指甲相关产品, 其他, 非美甲, 功能胶；`second_type` Top 值包括 彩胶, 假睫毛, 指甲油, 甲片, 美甲笔, 速干, 果冻胶, 纯朵毛, 美甲灯, 成品穿戴甲-果冻贴, 穿戴甲, 朵毛套组, 魔镜粉, 睫毛工具, 指甲油套组, 快干胶, 封层, 构建胶, 功能胶套组, 纯对毛。
- 维度字段通用性：混合模式。基础字段通用（ASIN、国家、品牌、品线、标题、图片）；属性字段大量采用品线专属前缀，如 `color_gel_*`、`nail_lamp_*`、`builder_gel_*`、`false_nail_*`、`eyelashes_*` 等。
- 对后续 10+ 品线复用的判断：销售事实表结构较通用；产品属性表是“宽表 + 品线专属字段”，适合快速做单品线分析，但跨品线通用维度需要先做字段映射层。
- 复用建议：报告底座以 `asin + country_code + source_date + s_date` 建销售事实层，以 `asin + country_code + source_date` 建产品属性快照层；再新增一张“品线属性字典/映射表”，把各品线专属字段映射成通用的 `attribute_name/attribute_value` 或报告指标口径。

## 7. 重要注意点

- `source_date` 字段名容易误导，字段注释和样例显示它是“品线/产品部分类”，不是日期。
- 两表都有 `s_date`，销售表注释为“销售日期”，属性表注释为“日期”；关联时不要默认两者表示相同口径。
- 属性表含大量彩胶/美甲相关特有字段，对非美甲品线复用前要做字段治理。
- 未发现广告、评论评分、排名字段；这些需求需要补接其他表或外部数据源。
