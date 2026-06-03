# Netlify 云端复用数仓 DWD 需求表

目标：云端看板不再维护一套固定板块清单，而是通过 Netlify Functions 读取 Doris/数仓中的 DWD 需求表，再叠加页面上的表名登记、备注和扫描结果。

当前输入口径：使用者只提供 Doris 源表名。系统扫描后自动补源表中文名/用途名，并统一按 `asin` 作为底层数据关联键检查每张源表是否具备关联字段。

## 已落地

- 静态页面沿用 `tools/source_admin/app.html`。
- Netlify 发布目录：`tools/source_admin`。
- Netlify Functions：
  - `/api/state`：读取 `DWD_REQUIREMENTS_TABLE`，合并 Netlify Blobs 中的登记状态。
  - `/api/run-scan`：按只读规则扫描已登记 Doris 源表结构、注释和 `LIMIT 10` 样例，并生成源表中文名、`asin` 关联检查。
  - `/api/dashboard`：读取最近一次云端扫描摘要。
  - `/api/sync-tracker`：把登记台账写入 Netlify Blobs。
- 持久化：Netlify Blobs store `color-gel-source-admin`。

## Netlify 环境变量

必须配置：

```text
DB_HOST
DB_PORT
DB_USER
DB_PASSWORD
DB_SCHEMAS
DWD_REQUIREMENTS_TABLE
```

建议配置：

```text
DB_SAMPLE_LIMIT=10
DWD_REQUIREMENTS_LIMIT=500
```

`DWD_REQUIREMENTS_TABLE` 示例：

```text
dwd.dwd_report_data_requirement_df
```

## 安全约束

- Doris 账号只放在 Netlify 环境变量，不进入前端代码。
- 前端只访问 `/api/*`，不会拿到数据库密码。
- 扫描函数只执行 `SHOW`、`DESCRIBE`、`SHOW FULL COLUMNS`、`SELECT ... LIMIT 10`。
- 页面登记状态和扫描摘要写入 Netlify Blobs，不写线上数仓表。

## 当前待确认

当前只读账号可见的 `dwd` 下没有表名包含 `require`、`demand`、`需求`、`req` 的候选表。需要确认真实的 `DWD_REQUIREMENTS_TABLE` 表名。
