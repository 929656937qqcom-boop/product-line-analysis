# 竞品数据表结构盘点报告

生成时间：2026-05-14。查询范围仅包含 `SELECT` / `information_schema` 只读查询；样例抽取不超过 10 条。

## 1. 表定位

| schema | 表名 | 估算行数 | 表备注 |
|---|---|---:|---|
| dws | `dws_mkt_feishu_year_competition_product_data_old_df` | 262980 | 美甲产品竞品市场数据表 |
| dws | `dws_pro_competition_product_info_basic_df` | 41876 | 市场竞品分析-标签值宽表 |
| dws | `dws_pro_competition_product_info_basic_old_df` | 38200 | 美妆产品竞争分析基础宽表 |
| dws | `dws_pro_competition_product_sales_info_basic_df` | 652150 | 竞品数据-销量与销售额表 |

目标两表均位于 `dws` schema。

## 2. 表基本信息

| 完整表名 | 表备注 | 总行数 | 时间跨度 | ASIN数 | 品牌数 | 国家数 | 月-国家-ASIN键数 | 分区/键线索 |
|---|---|---:|---|---:|---:|---:|---:|---|
| `dws.dws_pro_competition_product_info_basic_df` | 市场竞品分析-标签值宽表 | 41876 | 2023-07 ~ 2026-05 | 41755 | 2341 | 3 | 41876 | UNPARTITIONED(NULL); COLUMN_KEY: s_date |
| `dws.dws_pro_competition_product_sales_info_basic_df` | 竞品数据-销量与销售额表 | 652150 | 2023-07 ~ 2026-05 | 72590 | 2748 | 1 | 651447 | UNPARTITIONED(NULL); COLUMN_KEY: s_date |

## 3. 字段清单

### dws.dws_pro_competition_product_info_basic_df

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率 | 备注 |
|---:|---|---|---|---|---:|---|
| 1 | `s_date` | varchar(10) | 日期 | 2026-05; 2025-06; 2023-12 | 100.0% | KEY=DUP |
| 2 | `asin` | varchar(50) | 商品ASIN | B09BTZCD4B; B08QRSWXRK; B08K36F3ZT | 100.0% |  |
| 3 | `source_date` | varchar(100) | 产品部品线分类 | 穿戴甲; 美甲笔; 构建胶 | 100.0% |  |
| 4 | `country_code` | varchar(100) | 国家代码 | 英国; 德国; US | 100.0% |  |
| 5 | `first_type` | varchar(100) | 一级品线 | 款式胶水; 指甲油; 延长胶美甲 | 89.4% |  |
| 6 | `second_type` | varchar(100) | 二级品线 | 美甲笔; 软管免手扶胶水; 闪片 | 89.4% |  |
| 7 | `detail_type` | varchar(100) | 三级品线 | 25色; 3支; 10色套组 | 89.4% |  |
| 8 | `first_category` | varchar(100) | 一级品类 |  | 0.0% |  |
| 9 | `second_category` | varchar(100) | 二级品类 |  | 0.0% |  |
| 10 | `third_category` | varchar(100) | 三级品类 |  | 0.0% |  |
| 11 | `image_url` | varchar(500) | 主图URL | https://m.media-amazon.com/images/I/719Bae2KyhL._SX679_.jpg; https://m.media-amazon.com/images/I/61ZtEg5Ke4L._SX466_.jpg; https://m.media-amazon.com/images/I/81Xsgwy2xPL._SX466_.jpg | 90.5% |  |
| 12 | `title` | varchar(500) | 商品标题 | Beetles Merry Glow Valentines Gel Polish Set - 8 Holiday Colors Gel Nail Gift...; MAYCHAO 15ML Astral Cat Eye Gel Nail Polish 1Pc Deep Blue Glitter Cat Eye Gel...; BORN PRETTY Cat Magnetic Eye Gel Nail Polish Jelly Glass Magnetic Gel Polish ... | 90.5% |  |
| 13 | `brand` | varchar(100) | 品牌 | V Venalisa; Peacecolor; Melodysusie | 88.5% |  |
| 14 | `nail_lamp_type` | varchar(100) | 美甲灯-形态 | 带支架一字灯; 蛋灯; 大灯 | 1.6% |  |
| 15 | `nail_lamp_price_range` | varchar(500) | 美甲灯价格区间 | 25-30; 20-25; 35-40 | 0.7% |  |
| 16 | `nail_lamp_bead_count` | varchar(200) | 美甲灯-灯珠数量 | 4 | 0.0% |  |
| 17 | `nail_lamp_is_elec` | varchar(50) | 美甲灯-是否蓄电 | 蛋灯; 折叠灯; 鼠标灯 | 1.9% |  |
| 18 | `nail_lamp_included_func` | varchar(200) | 美甲灯-附带功能 |  | 0.0% |  |
| 19 | `nail_lamp_color` | varchar(100) | 美甲灯-颜色 | 白色; 粉色 | 0.0% |  |
| 20 | `st_lamp_category` | varchar(100) | st-灯-大类 | 小灯; 大灯 | 0.5% |  |
| 21 | `st_morphology` | varchar(100) | st-灯-形态 | 鼠标灯+4色; 鼠标灯+8色; 大灯+40色 | 0.5% |  |
| 22 | `st_color_gel_count` | varchar(20) | st-色胶数 | 55; 22; 42 | 0.5% |  |
| 23 | `st_color` | varchar(100) | st-销售季节 | 春夏; 春季; 全年 | 0.5% |  |
| 24 | `st_morphology_difference` | varchar(100) | st-甲片形态 | 甲片 | 0.0% |  |
| 25 | `st_gel_type2` | varchar(100) | st-胶体类型 | 纯色; 闪片,螺纹,纯色,裸透; 裸透 | 0.5% |  |
| 26 | `st_morphology_classification` | varchar(100) | st-形态划分 | 鼠标灯+4色; 鼠标灯+8色; 大灯+40色 | 0.5% |  |
| 27 | `st_morphology_class` | varchar(100) | st-形态 | 大灯+32色; 大灯+35色+打磨机; 大灯+22色 | 0.1% |  |
| 28 | `st_lamp_subcategory` | varchar(100) | st-灯-细分 | 大灯; 蛋灯; 鼠标灯 | 0.5% |  |
| 29 | `st_polish_machine_morphology` | varchar(100) | st-打磨机形态 | 打磨机 | 0.0% |  |
| 30 | `st_gel_type1` | varchar(100) | st-套组类型 | 猫眼; 混合套组; 裸透 | 0.5% |  |
| 31 | `color_gel_is_hema_free` | varchar(100) | 彩胶-free | 是; 否 | 13.2% |  |
| 32 | `color_gel_sub_category` | varchar(100) | 彩胶-猫眼细分 | 彩光猫眼; 云锦猫眼; 冰沙猫眼 | 1.8% |  |
| 33 | `color_gel_net_volume` | varchar(20) | 彩胶-容量 | 12ML; 15ML; 7.3ML | 7.2% |  |
| 34 | `color_gel_category_class` | varchar(100) | 彩胶-胶体细分 | 螺纹; 螺纹-珠光; 闪-大亮片 | 4.2% |  |
| 35 | `color_gel_category_old` | varchar(100) | 彩胶-胶体 | 特色胶; 纯色胶; 混合套组 | 13.2% |  |
| 36 | `color_gel_seasonal_collection` | varchar(100) | 彩胶-季节 | 春; 春夏; 圣诞节 | 13.2% |  |
| 37 | `color_gel_color` | varchar(100) | 彩胶-颜色 | Nude裸色; White白色; Pink粉红色 | 13.2% |  |
| 38 | `color_gel_quantity` | varchar(200) | 彩胶-支数 | 8色; 10色; 36色 | 13.2% |  |
| 39 | `color_gel_one_color_one_impression` | varchar(100) | 彩胶-是否一色一印 | 是; 否 | 13.2% |  |
| 40 | `nail_brush_product_line` | varchar(100) | 美甲笔-二级品线 | 60支; 美甲笔2支; 10支 | 2.6% |  |
| 41 | `nail_brush_piece_count` | varchar(200) | 美甲笔-支数 | 2; 31; 1 | 2.6% |  |
| 42 | `builder_gel_category` | varchar(100) | 构建胶-一级品线 | 构建美甲 | 1.7% |  |
| 43 | `builder_gel_size_and_form` | varchar(100) | 构建胶-支数形态 | 5色; 12色+配件; 8色 | 1.7% |  |
| 44 | `builder_gel_sub_category` | varchar(100) | 构建胶-二级品线 | 厚builder; 中等builder; 塑形捏捏胶 | 1.7% |  |
| 45 | `builder_gel_season` | varchar(100) | 构建胶-季节 |  | 0.0% |  |
| 46 | `builder_gel_special` | varchar(200) | 构建胶-特殊特性 |  | 0.0% |  |
| 47 | `builder_gel_color_options` | varchar(100) | 构建胶-色系 | 粉色; 透明+裸色+白; 白色+粉色 | 1.7% |  |
| 48 | `false_nail_application_type` | varchar(100) | 假指甲-全贴、半贴 | 半帖; 半贴; 全贴 | 3.7% |  |
| 49 | `false_nail_pieces` | varchar(200) | 假指甲-数量 | 500; 210; 288 | 3.7% |  |
| 50 | `false_nail_for_use` | varchar(100) | 假指甲-使用部位 | 手; 15; 12 | 3.7% |  |
| 51 | `false_nail_process` | varchar(100) | 假指甲-甲片工艺 | 全透明+自然色; 白色; 全透明 | 3.6% |  |
| 52 | `false_nail_configuration` | varchar(100) | 假指甲-配置 | 甲片+胶水+灯; 甲片+胶水+灯+功能胶; 甲片+胶水+灯+预处理套组 | 0.1% |  |
| 53 | `false_nail_price_range` | varchar(50) | 假指甲-价格带 |  | 0.0% |  |
| 54 | `false_nail_set` | varchar(100) | 假指甲-甲片延长套组 | 甲片; 甲片延长套组 | 85.4% |  |
| 55 | `false_nail_length` | varchar(50) | 假指甲-长短 | xs/xxs; 0; xxxxl | 3.6% |  |
| 56 | `false_nail_form` | varchar(100) | 假指甲-甲型 | DUCK; 芭蕾; coffin | 2.8% |  |
| 57 | `false_nail_pack` | varchar(100) | 假指甲-甲片 |  | 0.0% |  |
| 58 | `false_nail_shape` | varchar(100) | 假指甲-甲型 |  | 0.0% |  |
| 59 | `utility_gel_function_set` | varchar(100) | 功能胶-功能胶套组 | 1支; B; 干燥剂+结合剂 | 3.6% |  |
| 60 | `utility_gel_top` | varchar(100) | 功能胶-特色封层细分 |  | 0.0% |  |
| 61 | `utility_is_hema_free` | varchar(100) | 功能胶-free | 否; 是 | 3.5% |  |
| 62 | `utility_gel_function_set_volume` | varchar(20) | 功能胶-容量 | 36ML; 13ML; 7.5ML | 2.9% |  |
| 63 | `utility_gel_consistency` | varchar(100) | 功能胶-形态 | 功能胶套组; 干燥剂; 无酸底漆 | 3.6% |  |
| 64 | `utility_gel_top_type` | varchar(100) | 功能胶-封层类型 |  | 0.0% |  |
| 65 | `utility_detergent_set` | varchar(100) | 功能胶-干燥剂套组 |  | 0.0% |  |
| 66 | `utility_rubber_bottom_gel_color` | varchar(100) | 功能胶-橡胶底胶色系 |  | 0.0% |  |
| 67 | `utility_bottom_gel_type` | varchar(100) | 功能胶-底胶类型 |  | 0.0% |  |
| 68 | `utility_nail_application_date` | varchar(10) | 指甲油-上架时间 |  | 0.0% |  |
| 69 | `nail_polish_main_line` | varchar(100) | 指甲油-一级品线 | 指甲油 | 13.8% |  |
| 70 | `nail_polish_collection` | varchar(100) | 指甲油-品线细分 | 纯48色指甲油; 2支-强化剂速干剂二合一; 纯16色儿童指甲油 | 13.8% |  |
| 71 | `nail_polish_formula_type` | varchar(100) | 指甲油-胶体属性 | 闪片; 底油亮油 2 in 1; 纯色 | 13.4% |  |
| 72 | `nail_polish_bottle_size` | varchar(200) | 指甲油-容量 | 10ml; 0.5 Fl Oz; 13ml | 0.3% |  |
| 73 | `nail_polish_color_collection` | varchar(100) | 指甲油-颜色色系 | 透明; Blue 蓝色; Green 绿色 | 13.7% |  |
| 74 | `nail_polish_sub_line` | varchar(100) | 指甲油-二级品线 | 儿童指甲油; 儿童指甲油套装（多支装）; 功能性指甲油套装（多支装） | 13.8% |  |
| 75 | `nail_polish_seasonal_collection` | varchar(100) | 指甲油-季节 | 秋; 秋冬; 春夏 | 0.2% |  |
| 76 | `nail_polish_quantity` | varchar(200) | 指甲油-数量 |  | 0.0% |  |
| 77 | `press_on_nails_product_tier` | varchar(100) | 穿戴甲-二级品线 | 预设计穿戴甲-套组; 成品穿戴甲-速干; 成品穿戴甲-果冻贴 | 18.8% |  |
| 78 | `press_on_nails_nail_length` | varchar(500) | 穿戴甲-长度 | XL; 长; 中长 | 18.8% |  |
| 79 | `press_on_nails_target_age_group` | varchar(100) | 穿戴甲-人群 | 成人; 儿童 | 18.8% |  |
| 80 | `press_on_nails_nail_shape` | varchar(100) | 穿戴甲-甲型 | 方圆指甲; 梯形+方圆; 杏仁指甲 | 18.8% |  |
| 81 | `press_on_nails_design_theme` | varchar(200) | 穿戴甲-款式 | 其他款式; 透明; 纯色 | 18.8% |  |
| 82 | `press_on_range_price` | varchar(50) | 穿戴甲-价格区间 |  | 0.0% |  |
| 83 | `eyelashes_lash_length` | varchar(200) | 假睫毛-睫毛毛长 | 15mm; 11mm; 12-14mm | 27.0% |  |
| 84 | `eyelashes_curl_degree` | varchar(500) | 假睫毛-卷翘度 | L; C+DD; C/CC/D/DD | 26.5% |  |
| 85 | `eyelashes_style` | varchar(100) | 假睫毛-款式 | 免胶对毛; 睫毛膏; 二合一睫毛胶 | 27.2% |  |
| 86 | `eyelashes_sub_category` | varchar(100) | 假睫毛-二级品线 | remover; 睫毛卸除; 其他 | 27.3% |  |
| 87 | `eyelashes_quantity` | varchar(200) | 假睫毛-数量 |  | 0.0% |  |
| 88 | `eyelashes_fluffiness` | varchar(500) | 假睫毛-蓬松感 | 60D+80D; 10D+20D; 100D+200D | 27.0% |  |
| 89 | `eyelashes_density` | varchar(500) | 假睫毛-密度 | 80D; 60D+80D+100D; 20D+30D+40D+60D+80D+100D | 27.0% |  |
| 90 | `eyelashes_detail_category` | varchar(100) | 假睫毛-细分品线 | 免胶对毛; 镊子; 睫毛膏 | 27.2% |  |
| 91 | `eyelashes_band_length` | varchar(200) | 假睫毛-睫毛梗长 | 32mm; 9mm; 29mm | 27.0% |  |
| 92 | `mirror_powder_jar_count` | varchar(200) | 魔镜粉-数量 | 5色; 12色; 54色 | 1.3% |  |
| 93 | `mirror_powder_color` | varchar(100) | 魔镜粉-颜色 | 蓝色; 浅色; 镭射 | 1.3% |  |
| 94 | `mirror_powder_texture` | varchar(100) | 魔镜粉-质地 | 笔式; 固态; 粉状 | 0.9% |  |
| 95 | `mirror_powder_effect_intensity` | varchar(500) | 魔镜粉-镜面效果 | 金属+镭射; 极光; 贝壳粉 | 1.3% |  |
| 96 | `line_drawing_gel_product_form` | varchar(100) | 拉线胶-产品形态 | 16; 4; 6 | 1.2% |  |
| 97 | `line_drawing_gel_specialty_type` | varchar(100) | 拉线胶-特性类型 | 金属; 0 | 0.1% |  |
| 98 | `line_drawing_gel_viscosity` | varchar(50) | 拉线胶-粘度 | 0; 瓶装; 罐装胶 | 0.1% |  |
| 99 | `etl_time` | varchar(300) | ETL处理时间 | 2025-12-25; 2026-05-14 07:35:00 | 100.0% |  |

### dws.dws_pro_competition_product_sales_info_basic_df

| # | 字段名 | 类型 | 含义推断 | 样例值 | 非空率 | 备注 |
|---:|---|---|---|---|---:|---|
| 1 | `s_date` | varchar(50) | 销售日期 | 2025-10; 2025-12; 2024-02 | 100.0% | KEY=DUP |
| 2 | `asin` | varchar(50) | ASIN | B0BR8SZ2SL; B0CMHGXKMZ; B0FGD2TGQV | 100.0% | NOT NULL |
| 3 | `source_date` | varchar(100) | 品线-产品部分类 | 拉线胶; 构建胶; 假指甲 | 100.0% |  |
| 4 | `country_code` | varchar(10) | 国家 | US | 100.0% |  |
| 5 | `first_type` | varchar(100) | 一级品线 | 配件; 胶水; 非美甲 | 96.8% |  |
| 6 | `second_type` | varchar(100) | 二级品线 | 指甲剪; 死皮剪; 卸甲水 | 96.8% |  |
| 7 | `detail_type` | varchar(100) | 品线细分 | 儿童套组; 240片全磨砂半贴甲片; 600片半磨砂甲片 | 96.8% |  |
| 8 | `first_category` | varchar(100) | 一级品类 | UV彩胶体系; 穿戴甲体系 | 0.0% |  |
| 9 | `second_category` | varchar(100) | 二级品类 | 三步胶美甲工具套装; 三步彩胶 | 0.0% |  |
| 10 | `third_category` | varchar(100) | 三级品类 | 三步胶美甲工具套装; 三步彩胶 | 0.0% |  |
| 11 | `image_url` | varchar(500) | 产品图片URL | https://m.media-amazon.com/images/I/71jjLVH8hNL._SY450_.jpg; https://m.media-amazon.com/images/I/81rVOfiFKbL._AC_SX466_.jpg; https://m.media-amazon.com/images/I/61sSTC-8mML._SY450_.jpg | 96.8% |  |
| 12 | `title` | varchar(500) | 产品标题 | Spikes Lash Clusters Kit Wispy Manga Lash Clusters D Curl 10-18mm Anime Eyela...; KISS mani POP Halloween Edition Glow-in-The-Dark DIY Self-Adhesive Nail Accen...; Solid Builder Gel for Nails Kit 15g– 4-in-1 Solid Builder Gel for Nail Extens... | 96.8% |  |
| 13 | `brand` | varchar(100) | 品牌 | Born Pretty; Beyelian; Dnsgoor | 70.3% |  |
| 14 | `amount_from_ghostseller` | decimalv3(15, 4) | 月销量-卖家精灵-全局 | 500; 900; 6000 | 51.2% |  |
| 15 | `amount_from_by` | int(11) | 月销量-by系统-全局 | 36; 13; 1309 | 97.2% |  |
| 16 | `sales_from_by` | decimalv3(15, 4) | 月销售额-by系统-全局 | 889; 720; 499.5 | 96.7% |  |
| 17 | `sales_from_ghostseller` | decimalv3(15, 4) | 月销售额-卖家精灵-全局 | 960; 1658; 599 | 50.8% |  |
| 18 | `price_from_ghostseller` | decimalv3(15, 4) | 月均价-卖家精灵-全局 | 19.99; 6.49; 7.68 | 60.5% |  |
| 19 | `price_from_ghostseller_r` | decimalv3(15, 4) | 月均价-卖家精灵-全局-日常价 | 12; 7.99; 6.99 | 38.5% |  |
| 20 | `price_from_by_m` | decimalv3(15, 4) | member_price-BY系统-全局 | 5.39; 7.59; 69.99 | 98.3% |  |
| 21 | `price_from_by_c` | decimalv3(15, 4) | coupon_price-BY系统-全局 | 1.6; 1; 0.76 | 69.8% |  |
| 22 | `price_from_by_p` | decimalv3(15, 4) | price_from_by_price-BY系统-全局 | 7.59; 12.5; 1.12 | 90.1% |  |
| 23 | `price_from_by_range` | varchar(100) | price_from_by_price-BY系统-全局-范围 | [10,14.99); [30, 35); [35,40) | 54.5% |  |
| 24 | `asp_from_ghostseller` | decimalv3(15, 4) | 月ASP-卖家精灵-全局 | 56.4; 8.31; 17.88 | 48.0% |  |
| 25 | `asp_from_by` | decimalv3(15, 4) | 月ASP-by系统-全局 | 9; 3.75; 8.99 | 56.9% |  |
| 26 | `sales_season` | varchar(50) | 销售季节 |  | 0.0% |  |
| 27 | `days_listed` | int(11) | 上市天数 |  | 0.0% |  |

## 4. 字段分类归纳

### dws.dws_pro_competition_product_info_basic_df

| 分类 | 包含字段 | 说明 |
|---|---|---|
| 标识字段 | asin, country_code, image_url, title, brand | 商品、品牌、站点和展示信息 |
| 分类维度 | source_date, first_type, second_type, detail_type, first_category, second_category, third_category | 品线/品类层级 |
| 彩胶属性 | st_color_gel_count, st_color, st_gel_type2, st_gel_type1, color_gel_is_hema_free, color_gel_sub_category, color_gel_net_volume, color_gel_category_class, color_gel_category_old, color_gel_seasonal_collection, color_gel_color, color_gel_quantity, color_gel_one_color_one_impression | 彩胶品类特有维度 |
| 时间字段 | s_date, utility_nail_application_date, etl_time | 月份、上市天数、ETL 时间 |
| 美甲灯/ST属性 | nail_lamp_type, nail_lamp_price_range, nail_lamp_bead_count, nail_lamp_is_elec, nail_lamp_included_func, nail_lamp_color, st_lamp_category, st_morphology, st_morphology_difference, st_morphology_classification, st_morphology_class, st_lamp_subcategory, st_polish_machine_morphology | 美甲灯及 ST 标签属性 |
| 穿戴甲/假指甲属性 | false_nail_application_type, false_nail_pieces, false_nail_for_use, false_nail_process, false_nail_configuration, false_nail_price_range, false_nail_set, false_nail_length, false_nail_form, false_nail_pack, false_nail_shape, press_on_nails_product_tier, press_on_nails_nail_length, press_on_nails_target_age_group, press_on_nails_nail_shape, press_on_nails_design_theme, press_on_range_price | 穿戴甲、假指甲标签属性 |
| 功能胶属性 | utility_gel_function_set, utility_gel_top, utility_is_hema_free, utility_gel_function_set_volume, utility_gel_consistency, utility_gel_top_type, utility_detergent_set, utility_rubber_bottom_gel_color, utility_bottom_gel_type | 功能胶属性标签 |
| 构建胶属性 | builder_gel_category, builder_gel_size_and_form, builder_gel_sub_category, builder_gel_season, builder_gel_special, builder_gel_color_options | 构建胶属性标签 |
| 指甲油属性 | nail_polish_main_line, nail_polish_collection, nail_polish_formula_type, nail_polish_bottle_size, nail_polish_color_collection, nail_polish_sub_line, nail_polish_seasonal_collection, nail_polish_quantity | 指甲油属性标签 |
| 美甲笔属性 | nail_brush_product_line, nail_brush_piece_count | 美甲笔标签 |
| 假睫毛属性 | eyelashes_lash_length, eyelashes_curl_degree, eyelashes_style, eyelashes_sub_category, eyelashes_quantity, eyelashes_fluffiness, eyelashes_density, eyelashes_detail_category, eyelashes_band_length | 假睫毛标签 |
| 魔镜粉属性 | mirror_powder_jar_count, mirror_powder_color, mirror_powder_texture, mirror_powder_effect_intensity | 魔镜粉标签 |
| 拉线胶属性 | line_drawing_gel_product_form, line_drawing_gel_specialty_type, line_drawing_gel_viscosity | 拉线胶标签 |

### dws.dws_pro_competition_product_sales_info_basic_df

| 分类 | 包含字段 | 说明 |
|---|---|---|
| 标识字段 | asin, country_code, image_url, title, brand | 商品、品牌、站点和展示信息 |
| 分类维度 | source_date, first_type, second_type, detail_type, first_category, second_category, third_category | 品线/品类层级 |
| 销售指标 | amount_from_ghostseller, amount_from_by, sales_from_by, sales_from_ghostseller, sales_season | 销量、销售额、销售季节 |
| 价格指标 | price_from_ghostseller, price_from_ghostseller_r, price_from_by_m, price_from_by_c, price_from_by_p, price_from_by_range, asp_from_ghostseller, asp_from_by | 价格、价格段、ASP |
| 时间字段 | s_date, days_listed | 月份、上市天数、ETL 时间 |

## 5. 数据分布摘要

### dws.dws_pro_competition_product_info_basic_df

**品牌 Top 20**

| 值 | 行数 |
|---|---:|
|  | 4686 |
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
| B&qaugen | 374 |
| Rarjsm | 374 |
| Una Gella | 334 |
| Melodysusie | 299 |
| Dazzle Dry | 296 |
| Btartbox | 290 |
| Canni | 276 |

**品线来源 Top 20**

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

**国家 Top 20**

| 值 | 行数 |
|---|---:|
| US | 41491 |
| 英国 | 247 |
| 德国 | 138 |

**一级品线 Top 20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 10546 |
| 甲油胶 | 7401 |
| 指甲油 | 5637 |
| 穿戴甲 | 5496 |
|  | 3328 |
| 配件 | 2675 |
| 假指甲 | 1732 |
| 功能胶 | 1411 |
|  | 1096 |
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

**二级品线 Top 20**

| 值 | 行数 |
|---|---:|
| 彩胶 | 7074 |
| 假睫毛 | 6585 |
| 指甲油 | 4157 |
|  | 3328 |
| 甲片 | 1915 |
| 美甲笔 | 1852 |
| 速干 | 1547 |
| 果冻胶 | 1466 |
|  | 1096 |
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

**细分 Top 20**

| 值 | 行数 |
|---|---:|
| 1色 | 9028 |
| 假睫毛 | 6585 |
|  | 3342 |
| 6色 | 2073 |
| 24 | 1884 |
| 30 | 1289 |
|  | 1092 |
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

**彩胶胶体 Top 20**

| 值 | 行数 |
|---|---:|
|  | 36355 |
| 纯色胶 | 2019 |
| 特色胶 | 1749 |
| 透色胶 | 964 |
| 混合套组 | 789 |

**彩胶胶体细分 Top 20**

| 值 | 行数 |
|---|---:|
|  | 40125 |
| 猫眼 | 939 |
| 闪 | 470 |
| 螺纹 | 90 |
| 闪-大闪片 | 61 |
| 温变 | 56 |
| 闪-爆闪 | 43 |
| 夜光 | 27 |
| 闪-碎钻 | 19 |
| 螺纹-珠光 | 18 |
| 金属胶 | 8 |
| 变色龙 | 5 |
| 裂纹胶 | 5 |
| 蛋壳胶 | 5 |
| 闪-大亮片 | 1 |
| 猫眼-螺纹 | 1 |
| 闪-云锦 | 1 |
| 猫眼-变色龙 | 1 |
| 珠光 | 1 |

**彩胶支数 Top 20**

| 值 | 行数 |
|---|---:|
|  | 36355 |
| 1色 | 3254 |
| 6色 | 1345 |
| 20色 | 211 |
| 12色 | 102 |
| 2色 | 92 |
| 36色 | 56 |
| 8色 | 54 |
| 10色 | 51 |
| 4色 | 40 |
| 3色 | 33 |
| 21色 | 30 |
| 24色 | 27 |
| 32色 | 24 |
| 5色 | 22 |
| 28色 | 19 |
| 27色 | 16 |
| 42色 | 14 |
| 45色 | 12 |
| 30色 | 10 |

**彩胶颜色 Top 20**

| 值 | 行数 |
|---|---:|
|  | 36357 |
| 混合色系 | 1742 |
| Pink粉红色 | 874 |
| Red红色 | 430 |
| Blue蓝色 | 380 |
| Green绿色 | 325 |
| Purple紫色 | 311 |
| Nude裸色 | 271 |
| Brown褐色 | 232 |
| White白色 | 230 |
| Black黑色 | 155 |
| Orange橙色 | 118 |
| Silver银色 | 116 |
| Yellow黄色 | 88 |
| Gold金色 | 78 |
| Grey灰色 | 61 |
| Pastel粉彩 | 58 |
| Neon霓虹 | 50 |

**BT/自有品牌线索**

BT 相关行数：2617；BT 相关 ASIN：2611。

| 品牌 | 行数 |
|---|---:|
| Beetles Gel Polish | 2102 |
| Btartbox | 290 |
| Btartboxnails | 225 |

### dws.dws_pro_competition_product_sales_info_basic_df

**品牌 Top 20**

| 值 | 行数 |
|---|---:|
|  | 193108 |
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

**品线来源 Top 20**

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

**国家 Top 20**

| 值 | 行数 |
|---|---:|
| US | 652150 |

**一级品线 Top 20**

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
|  | 17297 |
| 构建美甲 | 10129 |
| D粉美甲 | 7287 |
| 胶水 | 4293 |
|  | 3471 |
| 指甲护理 | 2941 |
| 延长胶美甲 | 2680 |
| 款式胶水 | 1808 |
| 亚克力 | 1604 |
| 待定 | 1344 |
| 凝胶甲片 | 226 |
| 非美甲 | 200 |

**二级品线 Top 20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 136906 |
| 彩胶 | 81276 |
| 指甲油 | 62817 |
| 成品穿戴甲-果冻贴 | 27768 |
| 甲片 | 26204 |
| 速干 | 26132 |
| 果冻胶 | 24900 |
|  | 17297 |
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

**细分 Top 20**

| 值 | 行数 |
|---|---:|
| 假睫毛 | 136916 |
| 1色 | 122978 |
| 24 | 42725 |
| 30 | 26179 |
| 6色 | 25525 |
|  | 17376 |
| 1支 | 12720 |
| 穿戴甲 | 12238 |
| 美甲贴纸 | 11924 |
| 2色 | 10037 |
| 钻饰 | 8667 |
| 1pcs | 8604 |
| 1 | 5859 |
| 1色D粉 | 4812 |
| 32 | 4788 |
|  | 3432 |
| 24pcs | 3305 |
| 20色 | 3172 |
| 12色 | 3170 |
| 底胶+封层 | 3126 |

**价格段 Top 20**

| 值 | 行数 |
|---|---:|
|  | 296946 |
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

**BT/自有品牌线索**

BT 相关行数：35949；BT 相关 ASIN：3044。

| 品牌 | 行数 |
|---|---:|
| Beetles Gel Polish | 27992 |
| Btartbox | 4455 |
| Btartboxnails | 3502 |

## 6. 两表关联关系

共同字段：`s_date`, `asin`, `source_date`, `country_code`, `first_type`, `second_type`, `detail_type`, `first_category`, `second_category`, `third_category`, `image_url`, `title`, `brand`。
ASIN 交集：41120 个；`s_date + country_code + asin` 交集：40571 个。
推荐 JOIN 键：月度销售分析使用 `s_date + country_code + asin`；若只做产品属性补全，可用 `asin`，但要先按月份或最新月份去重。
关联后可组合：产品属性标签 × 月度销量/销售额/价格/ASP × 品牌/品类/国家/月度趋势。

## 7. 与彩胶月报底座的覆盖度初判

| 底座需求 | 覆盖情况 | 说明 |
|---|---|---|
| SKU/ASIN 主数据（产品属性） | 部分覆盖 | 有 ASIN、品牌、标题、图片、品线/品类及大量品类属性；没有内部 SKU 字段。 |
| 市场/竞品销额、销量、市占 | 部分覆盖 | 销售表有月销量、月销售额，可按品牌/品类聚合；市占需确认表是否为完整市场样本。 |
| 竞品 ASP / 价格段 | 覆盖 | 销售表有 price_from_*、asp_from_*、price_from_by_range。 |
| 竞品 Top 排名 | 不覆盖 | 未发现 BSR、ranking、top rank 等排名字段。 |
| 竞品评论/评分 | 不覆盖 | 未发现 rating、review、评论数等字段。 |
| 大盘市场销额/销量 | 部分覆盖 | 可从销售表聚合估算；是否代表大盘取决于采集范围。 |
| BT 自有产品数据 | 部分覆盖 | 两表存在 Beetles/BTArtbox 等品牌线索，还需与内部品牌口径映射确认。 |

## 8. 关键结论

- `dws_pro_competition_product_info_basic_df` 是属性标签宽表，覆盖彩胶、功能胶、构建胶、穿戴甲、美甲灯等多品类标签，其中彩胶字段包括胶体、颜色、支数、容量、HEMA-free 等。
- `dws_pro_competition_product_sales_info_basic_df` 是月度交易/价格指标表，粒度接近 `s_date + country_code + asin`，覆盖销量、销售额、价格、ASP、价格段、上市天数。
- 两表前 13 个公共字段一致，建议销售月报用 `s_date + country_code + asin` 关联，属性补全时注意按月或最新快照去重。
- 两表不含广告、评论评分、排名字段；若月报需要这些模块，需要补充其他数据源。
