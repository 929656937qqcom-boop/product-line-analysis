# 品线分析项目

这是多品线竞品分析和彩胶经营分析项目。仓库只保留源码、配置、测试、Netlify 函数和可运行的静态 seed；数据库、批量导出、生成报表和部署产物不进入 Git。

## 仓库内容

- `scripts/`：Python/Node 数据抽取、SQLite 中间表构建、分析和报告生成脚本
- `tests/`：Python 单元测试
- `tools/source_admin/`：本地后台页面和静态 seed
- `netlify/functions/`：Netlify Functions API
- `docs/`：项目口径、数据源和部署说明
- `data/manual/`：必要的手工映射输入
- `product_line_config.yaml`、`product_dimension_standard.yaml`、`bt_metric_definitions.json`：核心配置

## 不进 Git 的内容

- `bt_analysis_v1.db*`：本地 SQLite 派生数据库，当前超过 1GB
- `outputs/`、`exports/`、`offline/`：批量输出、导出文件、离线扫描结果
- `deploy/bt-color-gel-report/`：发布时生成的静态站点产物
- 根目录 `bt_color_gel_*.html`、`m1_m2_results*.json`、`color_gel_*.csv/json/html/md` 等分析快照
- `node_modules/`、`.npm-cache/`、`.netlify/`
- `.env`、`.env.*` 中的真实密钥
- 本地安装日志，例如 `winget-*.log`

这些文件可以由脚本重新生成，或通过安全网盘、内网共享、对象存储、Git LFS 单独传输。

## 环境要求

- Git
- Python 3.12 或更高版本
- Node.js 20 或更高版本
- npm

Windows PowerShell 如果不能直接运行 `npm`，请使用 `npm.cmd`。

## 首次安装

```powershell
git clone <你的 GitHub 仓库地址>
cd <仓库目录>

py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

npm.cmd install
```

## 环境变量

复制示例文件后填写真实只读数据库信息。不要提交真实密码。

```powershell
Copy-Item .env.example .env.local
Copy-Item .env.netlify.example .env.netlify.local
```

常用变量：

```powershell
$env:DB_HOST="your_doris_host"
$env:DB_PORT="19330"
$env:DB_USER="readonly_user"
$env:DB_PASSWORD="your_password"
$env:DB_SCHEMAS="ods,dwd,dim,ads,dws,sqt_bi"
```

Netlify 部署时，把同名变量配置到 Netlify Site 的 Environment variables。

## 本地启动后台页面

不连数据库也能打开页面，页面会使用 `tools/source_admin/product-line-dashboard-seed.json` 和 `tools/source_admin/color-gel-dashboard-seed.json`。

```powershell
.\.venv\Scripts\python.exe tools\source_admin\server.py 8765
```

浏览器打开：

```text
http://127.0.0.1:8765/
```

使用 Netlify 本地函数：

```powershell
npm.cmd run netlify:dev
```

## 生成分析报告

### 连接 Doris 重新拉取数据

先配置 `DB_HOST`、`DB_PORT`、`DB_USER`、`DB_PASSWORD`，再运行相关构建脚本。

常用基础链路：

```powershell
.\.venv\Scripts\python.exe scripts\build_bt_analysis_v1_config_driven.py
.\.venv\Scripts\python.exe scripts\build_product_line_analysis_report.py
```

彩胶 v8 对齐版报告依赖多个中间快照和 CSV。仓库不提交这些派生结果；如需完整复现当前报告，请先恢复 `bt_analysis_v1.db`，或按项目文档中的数据刷新链路重新生成对应中间文件。

### 使用已有 SQLite 数据库离线生成

把 `bt_analysis_v1.db` 放到项目根目录，然后运行离线报告脚本：

```powershell
.\.venv\Scripts\python.exe scripts\build_product_line_analysis_report.py
```

`bt_analysis_v1.db` 不作为普通 Git 文件提交。跨电脑迁移时请通过安全网盘、内网共享、对象存储或 Git LFS 单独传输。

## 验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
npm.cmd run build
```

当前本机验证结果：

- Python 单元测试：30 个通过
- Node build：通过，静态项目无构建步骤

## 发布

发布脚本保留在 `deploy/` 和 `scripts/netlify_protected_deploy.ps1`。发布产物输出到 `deploy/bt-color-gel-report/`，该目录被忽略，不提交到 Git。
