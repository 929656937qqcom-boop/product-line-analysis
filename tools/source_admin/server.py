from __future__ import annotations

import json
import mimetypes
import os
import re
import subprocess
import sys
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[2]
APP_HTML = Path(__file__).resolve().with_name("app.html")
STATIC_ROOT = Path(__file__).resolve().parent
COLOR_GEL_SEED_PATH = STATIC_ROOT / "color-gel-dashboard-seed.json"
PRODUCT_LINE_SEED_PATH = STATIC_ROOT / "product-line-dashboard-seed.json"
STATE_PATH = ROOT / "offline" / "source_admin_state.json"
SCAN_DIR = ROOT / "offline" / "table_scans"
TRACKER_PATH = ROOT / "docs" / "data_source_dependency_tracker.md"
ASSESSMENT_PATH = ROOT / "docs" / "table_scan_assessment.md"


STATUS_ORDER = ["未登记", "已登记", "需补充", "废弃", "待确认", "候选", "已确认", "需修正"]


SEED_RECORDS = [
    {
        "id": "D001",
        "name": "月份口径",
        "reportPages": "全部",
        "grain": "month",
        "requiredFields": "本月、上月、去年同月、周期起止日期",
        "priority": "P0",
        "notes": "先确认报告月份。",
    },
    {
        "id": "D002",
        "name": "SKU/ASIN 主数据",
        "reportPages": "01b、04、05、06",
        "grain": "SKU/ASIN",
        "requiredFields": "brand、sku、asin、product_name、image_url、link、launch_date、capacity",
        "priority": "P0",
        "notes": "第一优先级。所有横切维度和产品榜单依赖该对象。",
    },
    {
        "id": "D003",
        "name": "产品属性维度",
        "reportPages": "01b、04、05",
        "grain": "SKU/ASIN",
        "requiredFields": "gel_type、price_band、color_family、risk_combo、bottle_process_combo、color_count_band、新老品",
        "priority": "P0",
        "notes": "可能需要人工标注。风险成分和瓶身工艺不能只靠标题猜。",
    },
    {
        "id": "D004",
        "name": "品牌映射",
        "reportPages": "01、01b、04、05、06",
        "grain": "brand",
        "requiredFields": "brand_raw、brand_std、brand_group、是否 BT、是否 Top 竞品",
        "priority": "P0",
        "notes": "需固定竞品品牌清单。",
    },
    {
        "id": "D005",
        "name": "BT 销售事实",
        "reportPages": "01、02、04、05、07",
        "grain": "month + SKU/ASIN",
        "requiredFields": "销额、销量、订单数、GMV、净销售、ASP、MoM、YoY",
        "priority": "P0",
        "notes": "需要和观远 BI 销售额对账。",
    },
    {
        "id": "D006",
        "name": "财务/利润事实",
        "reportPages": "01、02、04、05、07",
        "grain": "month + SKU/ASIN",
        "requiredFields": "毛利、利润率、运营渠道利润率、净贡献、扣除链项目",
        "priority": "P0",
        "notes": "利润率口径需财务确认。",
    },
    {
        "id": "D007",
        "name": "成本/库存事实",
        "reportPages": "01、02、04、05",
        "grain": "month + SKU/ASIN",
        "requiredFields": "采购、头程、物流/FBA、平均库存、库存金额、周转、ROIC",
        "priority": "P0",
        "notes": "ROIC 依赖库存金额。",
    },
    {
        "id": "D008",
        "name": "广告/经营漏斗",
        "reportPages": "02、03、04、05",
        "grain": "month + SKU/ASIN/campaign",
        "requiredFields": "曝光、点击、CTR、CVR、广告费、ACoS、TACoS、订单、净贡献",
        "priority": "P1",
        "notes": "需要确认广告口径和 SKU 归因方式。",
    },
    {
        "id": "D009",
        "name": "搜索词数据",
        "reportPages": "03、05.2、06",
        "grain": "month + keyword",
        "requiredFields": "搜索量、品牌词/品类词、SOV、BT CVR、品类平均 CVR、机会词",
        "priority": "P1",
        "notes": "可先只做搜索行为。",
    },
    {
        "id": "D010",
        "name": "复购数据",
        "reportPages": "03",
        "grain": "cohort/month + customer/SKU",
        "requiredFields": "90/180/365 天复购率、复购订单、平均复购周期、跨胶体复购",
        "priority": "P2",
        "notes": "可二期。",
    },
    {
        "id": "D011",
        "name": "市场竞品 ASIN 事实",
        "reportPages": "01、01b、04、05",
        "grain": "month + ASIN",
        "requiredFields": "品牌、类目、销额、销量、ASP、市占、排名、YoY、图片、link",
        "priority": "P0",
        "notes": "第二关键外部来源。",
    },
    {
        "id": "D012",
        "name": "市场品牌汇总",
        "reportPages": "01、04、05",
        "grain": "month + brand + segment",
        "requiredFields": "销额市占、销量 YoY、销额 YoY、ASP 变动、Top 5 排名",
        "priority": "P1",
        "notes": "可由 D011 汇总。",
    },
    {
        "id": "D013",
        "name": "退货事实",
        "reportPages": "06、04、05",
        "grain": "month + SKU/ASIN + reason",
        "requiredFields": "退货笔数、退货金额、退货率、退货原因、关联高风险 SKU",
        "priority": "P1",
        "notes": "退货日期口径需确认。",
    },
    {
        "id": "D014",
        "name": "评论/VOC 事实",
        "reportPages": "06、04、05",
        "grain": "month + SKU/ASIN + topic",
        "requiredFields": "星级、评论文本、好评/差评、VOC 主题、主题频次、过敏/灼热、固化问题",
        "priority": "P1",
        "notes": "看是否已有主题标签。",
    },
    {
        "id": "D015",
        "name": "合规/配方属性",
        "reportPages": "5.3、06",
        "grain": "SKU/ASIN",
        "requiredFields": "HEMA、TPO、配方版本、适用市场、替换进度、合规风险",
        "priority": "P1",
        "notes": "Doris 里可能没有，需要确认。",
    },
    {
        "id": "D016",
        "name": "瓶身工艺属性",
        "reportPages": "5.4、01b、04",
        "grain": "SKU/ASIN",
        "requiredFields": "是否一色一印、材质、容量、包装形态、图片证据",
        "priority": "P1",
        "notes": "可能来自商品属性或人工标注。",
    },
    {
        "id": "D017",
        "name": "Action 台账",
        "reportPages": "00、07",
        "grain": "action item",
        "requiredFields": "来源 section、owner、deadline、状态、完成日、延期原因、升级动作",
        "priority": "P2",
        "notes": "可能是人工表。",
    },
    {
        "id": "D018",
        "name": "报告结论台账",
        "reportPages": "07",
        "grain": "section + issue",
        "requiredFields": "核心问题、证据数据、next step、owner、deadline、ROI 假设",
        "priority": "P2",
        "notes": "派生表。",
    },
]


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def seed_state() -> dict:
    records = []
    for record in SEED_RECORDS:
        item = {
            "id": record["id"],
            "name": record["name"],
            "reportPages": record["reportPages"],
            "grain": record["grain"],
            "requiredFields": record["requiredFields"],
            "priority": record["priority"],
            "candidateSource": "",
            "confirmedSource": "",
            "sourceType": "",
            "tableOrReport": "",
            "timeField": "",
            "filters": "",
            "metricDefinition": "",
            "sampleLimit": "10",
            "fieldMapping": "",
            "owner": "",
            "status": "待确认",
            "updatedAt": "2026-05-14",
            "notes": record["notes"],
        }
        records.append(item)
    return {
        "metadata": {
            "version": 1,
            "createdAt": "2026-05-14",
            "updatedAt": now_text(),
        },
        "records": records,
        "changeLog": [
            {
                "time": "2026-05-14",
                "id": "ALL",
                "action": "创建",
                "summary": "初始化 v8 数据源确认台账，全部状态为待确认",
                "actor": "Codex",
            }
        ],
    }


def ensure_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    state = seed_state()
    write_state(state)
    return state


def write_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state.setdefault("metadata", {})["updatedAt"] = now_text()
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def status_sort_key(status: str) -> int:
    try:
        return STATUS_ORDER.index(status)
    except ValueError:
        return len(STATUS_ORDER)


PLACEHOLDER_MARKERS = (
    "暂无",
    "先忽略",
    "忽略",
    "先不做",
    "不用",
    "不需要",
    "二期",
    "待定",
    "none",
    "null",
    "n/a",
    "na",
    "ignore",
    "skip",
)


def is_placeholder_text(text: str) -> bool:
    value = (text or "").strip()
    if not value:
        return True
    table_like = re.findall(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?", value)
    lower = value.lower()
    compact = re.sub(r"[\s,;，；。/\\|_-]+", "", lower)
    if compact in {"", "无", "暂无", "none", "null", "na"}:
        return True
    return any(marker in lower for marker in PLACEHOLDER_MARKERS) and not table_like


def source_text_for_record(record: dict) -> str:
    for key in ("tableOrReport", "confirmedSource", "candidateSource"):
        value = (record.get(key) or "").strip()
        if value and not is_placeholder_text(value):
            return value
    return ""


def table_names(record: dict) -> str:
    return source_text_for_record(record)


def display_status(record: dict) -> str:
    if record.get("status") in {"需补充", "废弃"}:
        return record["status"]
    return "已登记" if table_names(record).strip() else "未登记"


def run_scan() -> dict:
    required_env = ["DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD"]
    missing = [key for key in required_env if not os.environ.get(key)]
    if missing:
        return {
            "ok": False,
            "error": "缺少数据库环境变量：" + ", ".join(missing),
        }
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "analyze_registered_tables.py")],
        cwd=str(ROOT),
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=240,
    )
    if proc.returncode != 0:
        return {
            "ok": False,
            "error": proc.stderr.strip() or proc.stdout.strip() or f"scan failed: {proc.returncode}",
        }
    try:
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        payload = {"ok": True, "stdout": proc.stdout.strip()}
    summary_proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "summarize_scanned_tables.py")],
        cwd=str(ROOT),
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=60,
    )
    if summary_proc.returncode != 0:
        payload["summaryError"] = (
            summary_proc.stderr.strip()
            or summary_proc.stdout.strip()
            or f"summary failed: {summary_proc.returncode}"
        )
    else:
        try:
            payload["tableSummary"] = json.loads(summary_proc.stdout.strip().splitlines()[-1])
        except Exception:
            payload["tableSummary"] = {"ok": True, "stdout": summary_proc.stdout.strip()}
    sync_tracker(ensure_state())
    return payload


def load_scan_summaries() -> dict:
    scans = []
    if SCAN_DIR.exists():
        for path in sorted(SCAN_DIR.glob("D*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                scans.append({"id": path.stem, "error": str(exc)})
                continue
            assessment = payload.get("assessment", {})
            scans.append(
                {
                    "id": payload.get("id") or path.stem,
                    "name": payload.get("name", ""),
                    "generatedAt": payload.get("generatedAt", ""),
                    "sourceText": payload.get("sourceText", ""),
                    "tokens": payload.get("tokens", []),
                    "unresolvedTables": payload.get("unresolvedTables", []),
                    "coverage": assessment.get("coverage", 0),
                    "judgment": assessment.get("judgment", "未扫描"),
                    "matchedFields": assessment.get("matchedFields", []),
                    "missingFields": assessment.get("missingFields", []),
                    "tableAssessments": assessment.get("tableAssessments", []),
                }
            )
    return {"scans": scans, "relations": load_relation_findings()}


def load_color_gel_dashboard() -> dict:
    payload = json.loads(COLOR_GEL_SEED_PATH.read_text(encoding="utf-8"))
    payload["sourceMode"] = "offline"
    payload["sourceLabel"] = "离线数据"
    payload.setdefault("notes", []).append("本地 Python server 返回静态种子；Netlify 环境由 /api/color-gel-dashboard 执行只读刷新。")
    return payload


def load_product_line_dashboard() -> dict:
    payload = json.loads(PRODUCT_LINE_SEED_PATH.read_text(encoding="utf-8"))
    payload["sourceMode"] = "offline"
    payload["sourceLabel"] = "离线数据"
    payload.setdefault("notes", []).append("本地 Python server 返回多品线静态种子；Netlify 环境由 /api/product-line-dashboard 执行只读刷新。")
    return payload


def load_relation_findings() -> list[dict]:
    if not ASSESSMENT_PATH.exists():
        return []
    lines = ASSESSMENT_PATH.read_text(encoding="utf-8").splitlines()
    in_section = False
    rows = []
    for line in lines:
        if line.startswith("## 错放与一表多用判断"):
            in_section = True
            continue
        if in_section and line.startswith("## "):
            break
        if not in_section or not line.startswith("| D"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            continue
        rows.append(
            {
                "sourceId": cells[0],
                "table": cells[1],
                "currentScore": cells[2],
                "target": cells[3],
                "targetScore": cells[4],
                "relation": cells[5],
                "hits": cells[6],
            }
        )
    return rows


def normalize_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("\n", "<br>").replace("|", "\\|")


def render_tracker_markdown(state: dict) -> str:
    records = sorted(
        [r for r in state.get("records", []) if r.get("id") != "D001"],
        key=lambda r: (status_sort_key(display_status(r)), r.get("id", "")),
    )
    lines = [
        "# Doris 表登记台账",
        "",
        "创建日期：2026-05-14",
        "",
        "用途：记录 v8 报告每个板块当前对应的 Doris 表。后续字段盘点、业务口径和中间表设计会基于这些表继续展开。",
        "",
        "## 状态定义",
        "",
        "| 状态 | 含义 |",
        "|---|---|",
        "| 未登记 | 还没有提供 Doris 表名 |",
        "| 已登记 | 已提供至少一个 Doris 表名 |",
        "| 需补充 | 表名已知但还需要补充其他关联表 |",
        "| 废弃 | 确认不再使用该板块或该表 |",
        "",
        "## 表登记表",
        "",
        "| ID | 板块 / 数据对象 | Doris 表名 | 用在报告哪里 | 推荐粒度 | 状态 | 更新时间 | 备注 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for record in records:
        row = [
            record.get("id", ""),
            record.get("name", ""),
            table_names(record),
            record.get("reportPages", ""),
            record.get("grain", ""),
            display_status(record),
            record.get("updatedAt", ""),
            record.get("notes", ""),
        ]
        lines.append("| " + " | ".join(normalize_cell(cell) for cell in row) + " |")

    lines.extend(
        [
            "",
            "## 后续字段盘点占位",
            "",
            "字段盘点、样例抽取、业务口径和中间表设计会在表名确认后逐项补充。",
        ]
    )

    lines.extend(
        [
            "",
            "## 变更记录",
            "",
            "| 时间 | ID | 操作 | 变更内容 | 记录人 |",
            "|---|---|---|---|---|",
        ]
    )
    for item in state.get("changeLog", []):
        row = [
            item.get("time", ""),
            item.get("id", ""),
            item.get("action", ""),
            item.get("summary", ""),
            item.get("actor", ""),
        ]
        lines.append("| " + " | ".join(normalize_cell(cell) for cell in row) + " |")

    lines.extend(
        [
            "",
            "## 后续同步格式",
            "",
            "```text",
            "板块 ID：D005",
            "Doris 表名：dwd.xxx, dwd.yyy",
            "用在报告：01、02、04、05、07",
            "备注：",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def sync_tracker(state: dict) -> None:
    TRACKER_PATH.parent.mkdir(parents=True, exist_ok=True)
    TRACKER_PATH.write_text(render_tracker_markdown(state), encoding="utf-8")


def json_response(handler: BaseHTTPRequestHandler, payload: dict, status: int = 200) -> None:
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def text_response(handler: BaseHTTPRequestHandler, body: str, content_type: str = "text/plain; charset=utf-8") -> None:
    data = body.encode("utf-8")
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def file_response(handler: BaseHTTPRequestHandler, path: Path) -> None:
    data = path.read_bytes()
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if content_type.startswith("text/") or content_type == "application/json":
        content_type = f"{content_type}; charset=utf-8"
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def static_path_for(request_path: str) -> Path | None:
    if "/" in request_path.strip("/"):
        return None
    candidate = (STATIC_ROOT / request_path.strip("/")).resolve()
    try:
        candidate.relative_to(STATIC_ROOT.resolve())
    except ValueError:
        return None
    if candidate.is_file():
        return candidate
    return None


def read_body(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length).decode("utf-8") if length else "{}"
    return json.loads(raw or "{}")


class SourceAdminHandler(BaseHTTPRequestHandler):
    server_version = "SourceAdmin/0.1"

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write("[%s] %s\n" % (now_text(), fmt % args))

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            text_response(self, APP_HTML.read_text(encoding="utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/state":
            json_response(self, ensure_state())
            return
        if path == "/api/tracker":
            state = ensure_state()
            json_response(self, {"markdown": render_tracker_markdown(state)})
            return
        if path == "/api/dashboard":
            json_response(self, load_scan_summaries())
            return
        if path == "/api/color-gel-dashboard":
            json_response(self, load_color_gel_dashboard())
            return
        if path == "/api/product-line-dashboard":
            json_response(self, load_product_line_dashboard())
            return
        static_path = static_path_for(path)
        if static_path:
            file_response(self, static_path)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/state":
            payload = read_body(self)
            if not isinstance(payload.get("records"), list):
                json_response(self, {"error": "records must be a list"}, 400)
                return
            write_state(payload)
            json_response(self, {"ok": True, "statePath": str(STATE_PATH)})
            return
        if path == "/api/sync-tracker":
            state = ensure_state()
            sync_tracker(state)
            json_response(self, {"ok": True, "trackerPath": str(TRACKER_PATH)})
            return
        if path == "/api/run-scan":
            payload = run_scan()
            json_response(self, payload, 200 if payload.get("ok") else 500)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


def parse_args(argv: list[str]) -> tuple[str, int]:
    host = "127.0.0.1"
    port = 8765
    if len(argv) > 1:
        port = int(argv[1])
    if len(argv) > 2:
        host = argv[2]
    if not re.fullmatch(r"[0-9.]+|localhost", host):
        raise SystemExit("Host must be localhost, 127.0.0.1, or an IPv4 address")
    return host, port


def main(argv: list[str]) -> int:
    host, port = parse_args(argv)
    ensure_state()
    server = ThreadingHTTPServer((host, port), SourceAdminHandler)
    print(f"Source admin running at http://{host}:{port}/")
    print(f"State file: {STATE_PATH}")
    print(f"Tracker file: {TRACKER_PATH}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
