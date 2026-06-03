from __future__ import annotations

import argparse
import csv
import html
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "bottle_craft_ai_review"
DEPLOY_DIR = ROOT / "deploy" / "bt-color-gel-report"
LABELS = ["识别正确", "有瓶但漏检", "无瓶但误识别", "瓶身框错", "不确定"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate bottle detector review HTML.")
    parser.add_argument("--month", default="2026-04", help="Report month, e.g. 2026-04")
    parser.add_argument("--input", default="", help="Input bottle review csv")
    parser.add_argument("--output", default="", help="Output html path")
    parser.add_argument("--no-deploy-copy", action="store_true", help="Do not copy HTML to deploy dir")
    return parser.parse_args()


def fmt_money(value: Any) -> str:
    try:
        n = float(value or 0)
    except Exception:
        return "$0"
    if abs(n) >= 1_000_000:
        return f"${n / 1_000_000:.2f}M"
    if abs(n) >= 1_000:
        return f"${n / 1_000:.1f}K"
    return f"${n:,.0f}"


def fmt_num(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value or 0):.{digits}f}"
    except Exception:
        return "0"


def read_csv(path: Path) -> list[dict[str, str]]:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Cannot decode CSV: {path}")


def thumb_size(cache_path: Path) -> tuple[int, int]:
    if Image is None or not cache_path.exists():
        return (180, 180)
    try:
        with Image.open(cache_path) as img:
            img.thumbnail((180, 180))
            return img.size
    except Exception:
        return (180, 180)


def normalize_bbox(value: str) -> str:
    parts = [p.strip() for p in str(value or "").split(",") if p.strip()]
    if len(parts) != 4:
        return ""
    try:
        nums = [round(float(p)) for p in parts]
    except Exception:
        return ""
    return ",".join(str(n) for n in nums)


def build_records(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    image_cache = OUTPUT_DIR / "image_cache"
    for row in rows:
        asin = (row.get("asin") or "").strip().upper()
        if not asin:
            continue
        w, h = thumb_size(image_cache / f"{asin}.jpg")
        predicted_label = row.get("suggested_label") or row.get("bottle_color_class") or ""
        records.append(
            {
                "rank": int(float(row.get("rank") or 0)),
                "asin": asin,
                "brand": row.get("brand") or "",
                "is_bt": int(float(row.get("is_bt") or 0)),
                "sales": float(row.get("sales") or 0),
                "amount": float(row.get("amount") or 0),
                "asp": float(row.get("asp") or 0),
                "segment": row.get("segment") or "",
                "price_band": row.get("price_band") or "",
                "color_family": row.get("color_family") or "",
                "color_count": row.get("color_count") or "",
                "current_bottle_craft": row.get("current_bottle_craft") or "",
                "raw_one_color": row.get("raw_one_color") or "",
                "predicted_label": predicted_label,
                "predicted_bbox": normalize_bbox(row.get("detected_bbox") or ""),
                "confidence": row.get("confidence") or "",
                "reason": row.get("reason") or "",
                "shape_score": float(row.get("bottle_shape_score") or 0),
                "shape_kind": row.get("bottle_shape_kind") or "",
                "subject_pixel_count": int(float(row.get("subject_pixel_count") or 0)),
                "image_status": row.get("image_status") or "",
                "bottle_color_class": row.get("bottle_color_class") or "",
                "dominant_color": row.get("dominant_color") or "",
                "image_url": row.get("image_url") or "",
                "product_url": row.get("product_url") or f"https://www.amazon.com/dp/{asin}",
                "title": row.get("title") or "",
                "thumb_w": w,
                "thumb_h": h,
                "sales_display": fmt_money(row.get("sales")),
                "amount_display": f"{float(row.get('amount') or 0):,.0f}",
                "asp_display": f"${float(row.get('asp') or 0):.2f}",
            }
        )
    return records


def render_html(records: list[dict[str, Any]], month: str) -> str:
    predicted_counter = Counter(r["predicted_label"] or "未识别" for r in records)
    bbox_count = sum(1 for r in records if r["predicted_bbox"])
    total_sales = sum(r["sales"] for r in records)
    records_json = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    labels_json = json.dumps(LABELS, ensure_ascii=False)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>瓶身识别纠错标注 · {html.escape(month)}</title>
  <style>
    :root {{
      --bg:#f8e7ee;
      --panel:#fffafd;
      --ink:#101828;
      --muted:#667085;
      --line:#e8cbd6;
      --brand:#c64070;
      --brand-dark:#7f2f50;
      --green:#2f9f72;
      --yellow:#b88724;
      --red:#b83b35;
      --blue:#2e6fbd;
      --shadow:0 18px 42px rgba(127,47,80,.10);
    }}
    * {{ box-sizing:border-box; }}
    body {{
      margin:0;
      background:var(--bg);
      color:var(--ink);
      font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",Arial,sans-serif;
    }}
    a {{ color:#0b61b8; text-decoration:underline; font-weight:800; }}
    .shell {{ max-width:1920px; margin:0 auto; padding:28px 34px 72px; }}
    .hero {{
      background:linear-gradient(135deg,#fff 0%,#fff6fa 100%);
      border:1px solid var(--line);
      border-radius:18px;
      padding:26px 30px;
      box-shadow:var(--shadow);
    }}
    .eyebrow {{ color:var(--brand); font-size:14px; font-weight:900; letter-spacing:.12em; text-transform:uppercase; }}
    h1 {{ margin:8px 0 8px; font-size:38px; line-height:1.12; }}
    .sub {{ color:var(--muted); max-width:1160px; font-size:18px; }}
    .cards {{ display:grid; grid-template-columns:repeat(5,minmax(160px,1fr)); gap:14px; margin-top:20px; }}
    .card {{ border:1px solid var(--line); border-radius:14px; padding:16px; background:#fff; min-height:110px; }}
    .card b {{ display:block; color:var(--muted); font-size:14px; }}
    .card strong {{ display:block; margin-top:6px; font-size:28px; line-height:1.1; }}
    .toolbar {{
      position:sticky;
      top:0;
      z-index:10;
      margin:18px 0;
      padding:14px;
      border:1px solid var(--line);
      border-radius:16px;
      background:rgba(255,250,253,.96);
      backdrop-filter: blur(10px);
      box-shadow:var(--shadow);
    }}
    .row {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; }}
    .row + .row {{ margin-top:10px; }}
    input, textarea, select {{
      border:1px solid var(--line);
      border-radius:10px;
      padding:10px 12px;
      background:#fff;
      color:var(--ink);
      font:inherit;
    }}
    input[type="search"] {{ min-width:280px; flex:1; }}
    textarea {{ width:100%; min-height:68px; resize:vertical; }}
    .btn {{
      border:1px solid var(--line);
      border-radius:999px;
      padding:9px 14px;
      background:#fff;
      color:var(--brand-dark);
      font-weight:900;
      cursor:pointer;
    }}
    .btn:hover {{ border-color:var(--brand); }}
    .btn.primary {{ background:var(--brand); color:#fff; border-color:var(--brand); }}
    .btn.green {{ color:#087647; border-color:#9bd6bd; }}
    .btn.red {{ color:#a52821; border-color:#efb2ae; }}
    .btn.blue {{ color:#0b61b8; border-color:#b9d2f0; }}
    .btn.active {{ background:var(--brand); color:#fff; border-color:var(--brand); }}
    .status {{ margin-left:auto; color:var(--muted); font-size:13px; }}
    .pager {{
      display:flex;
      flex-wrap:wrap;
      gap:10px;
      align-items:center;
      justify-content:space-between;
      margin-top:10px;
      padding-top:10px;
      border-top:1px dashed var(--line);
    }}
    .pager-summary {{ color:#667085; font-size:14px; }}
    .page-controls {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; }}
    .page-controls input {{ width:74px; text-align:center; }}
    .page-controls select {{ min-width:104px; }}
    .btn:disabled {{
      opacity:.45;
      cursor:not-allowed;
      border-color:#e5d6de;
      color:#9aa3af;
      background:#f7f3f5;
    }}
    .table-wrap {{
      overflow:auto;
      background:#fff;
      border:1px solid var(--line);
      border-radius:16px;
      box-shadow:var(--shadow);
    }}
    table {{ width:100%; min-width:1780px; border-collapse:separate; border-spacing:0; }}
    th {{
      position:sticky;
      top:0;
      z-index:2;
      background:#fff2f7;
      color:#435b78;
      border-bottom:3px solid var(--brand);
      text-align:left;
      padding:13px 12px;
      font-weight:900;
      white-space:nowrap;
    }}
    td {{ padding:12px; border-bottom:1px solid var(--line); vertical-align:top; background:#fff; }}
    tr[data-reviewed="1"] td {{ background:#fcf7fa; }}
    tr[data-label="识别正确"] td:first-child {{ box-shadow:inset 5px 0 0 var(--green); }}
    tr[data-label="有瓶但漏检"] td:first-child,
    tr[data-label="无瓶但误识别"] td:first-child,
    tr[data-label="瓶身框错"] td:first-child {{ box-shadow:inset 5px 0 0 var(--red); }}
    tr[data-label="不确定"] td:first-child {{ box-shadow:inset 5px 0 0 var(--yellow); }}
    .asin-cell {{ min-width:170px; }}
    .brand {{ color:#8b96a5; margin-top:4px; }}
    .title-cell {{ max-width:440px; min-width:360px; font-size:17px; line-height:1.55; }}
    .muted {{ color:#8b96a5; }}
    .small {{ font-size:13px; }}
    .metric {{ white-space:nowrap; }}
    .pill {{
      display:inline-flex;
      align-items:center;
      gap:6px;
      padding:4px 9px;
      border:1px solid var(--line);
      border-radius:999px;
      background:#fff;
      color:var(--brand-dark);
      font-size:13px;
      font-weight:800;
      margin:2px 3px 2px 0;
    }}
    .stage {{
      position:relative;
      display:inline-block;
      width:var(--w);
      height:var(--h);
      border:1px solid var(--line);
      border-radius:12px;
      overflow:hidden;
      background:#fff;
      user-select:none;
      vertical-align:top;
    }}
    .stage img {{ width:100%; height:100%; object-fit:contain; display:block; }}
    .box {{
      position:absolute;
      border:3px solid #f04438;
      border-radius:4px;
      pointer-events:none;
      display:none;
    }}
    .box.pred {{ border-color:#f04438; }}
    .box.corrected {{ border-color:#12b76a; box-shadow:0 0 0 2px rgba(18,183,106,.18); }}
    .box.show {{ display:block; }}
    .stage.draw-mode {{ cursor:crosshair; outline:3px solid rgba(198,64,112,.22); }}
    .image-note {{ margin-top:4px; color:#8b96a5; max-width:190px; }}
    .actions {{ min-width:360px; }}
    .actions .btn {{ margin:0 6px 8px 0; }}
    .save-line {{ display:flex; align-items:center; gap:8px; margin-top:8px; }}
    .save-state {{ color:#8b96a5; font-size:13px; }}
    .empty {{ padding:34px; color:var(--muted); }}
    .footer {{ color:#667085; margin:16px 4px; }}
    @media (max-width:900px) {{
      .shell {{ padding:18px 12px 48px; }}
      h1 {{ font-size:30px; }}
      .cards {{ grid-template-columns:1fr 1fr; }}
      .toolbar {{ position:static; }}
      input[type="search"] {{ min-width:100%; }}
    }}
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <div class="eyebrow">Bottle Detector Review · {html.escape(month)}</div>
      <h1>瓶身识别纠错标注页</h1>
      <div class="sub">本页先只校验“有没有瓶子、当前瓶身框是否正确”。人工标注会保存为结构化数据：原图、当前框、人工改框、备注和历史记录。暂不改主报告瓶身工艺口径。</div>
      <div class="cards">
        <div class="card"><b>样本数</b><strong>{len(records):,}</strong><span class="muted">来自当前识别 CSV</span></div>
        <div class="card"><b>有当前 bbox</b><strong>{bbox_count:,}</strong><span class="muted">可直接框选核对</span></div>
        <div class="card"><b>销售额覆盖</b><strong>{fmt_money(total_sales)}</strong><span class="muted">按样本销售额汇总</span></div>
        <div class="card"><b>识别标签数</b><strong>{len(predicted_counter):,}</strong><span class="muted">当前算法输出</span></div>
        <div class="card"><b>同步方式</b><strong>Netlify</strong><span class="muted">file:// 自动本地缓存</span></div>
      </div>
    </section>

    <section class="toolbar">
      <div class="row">
        <input id="reviewer" placeholder="标注人，例如 产品A / 运营B">
        <input id="search" type="search" placeholder="搜索 ASIN / 品牌 / 标题 / 标签">
        <button class="btn green" id="loadRemote">读取线上标注</button>
        <button class="btn blue" id="exportJson">导出当前标注 JSON</button>
        <span class="status" id="apiStatus">准备中</span>
      </div>
      <div class="row" id="filters"></div>
      <div class="pager" id="pager">
        <div class="pager-summary" id="pageInfo">准备分页...</div>
        <div class="page-controls">
          <button class="btn" id="prevPage">上一页</button>
          <span class="small muted">第</span>
          <input id="pageInput" type="number" min="1" value="1">
          <span class="small muted" id="pageTotal">/ 1</span>
          <button class="btn" id="nextPage">下一页</button>
          <select id="pageSize">
            <option value="30">30 条/页</option>
            <option value="50" selected>50 条/页</option>
            <option value="100">100 条/页</option>
            <option value="200">200 条/页</option>
          </select>
        </div>
      </div>
    </section>

    <section class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>ASIN / 品牌</th>
            <th>图片与框</th>
            <th>标题</th>
            <th>销售</th>
            <th>产品属性</th>
            <th>当前识别</th>
            <th>人工标注</th>
          </tr>
        </thead>
        <tbody id="tbody"></tbody>
      </table>
      <div id="empty" class="empty" style="display:none;">没有匹配当前筛选条件的样本。</div>
    </section>
    <div class="footer">输出文件：outputs/bottle_craft_ai_review/bottle_detector_review_{month.replace('-', '_')}.html；线上保存接口：/api/bottle-review-annotations。</div>
  </div>

  <script type="application/json" id="records-json">{records_json}</script>
  <script>
    const REPORT_MONTH = {json.dumps(month, ensure_ascii=False)};
    const LABELS = {labels_json};
    const records = JSON.parse(document.getElementById('records-json').textContent);
    const localKey = `bt-bottle-detector-annotations:${{REPORT_MONTH}}`;
    const reviewerKey = 'bt-bottle-detector-reviewer';
    const state = {{
      filter: '全部',
      query: '',
      page: 1,
      pageSize: 50,
      annotations: {{}},
      remoteEnabled: location.protocol.startsWith('http'),
      saving: new Map(),
      drawing: null,
    }};

    const $ = (id) => document.getElementById(id);
    const apiUrl = () => `/api/bottle-review-annotations?month=${{encodeURIComponent(REPORT_MONTH)}}`;
    const safeText = (value) => String(value ?? '').replace(/[&<>"']/g, (m) => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m]));

    function setStatus(text, bad=false) {{
      $('apiStatus').textContent = text;
      $('apiStatus').style.color = bad ? '#b42318' : '#667085';
    }}

    function bboxToStyle(bbox) {{
      if (!bbox) return null;
      const nums = String(bbox).split(',').map((v) => Number(v.trim()));
      if (nums.length !== 4 || nums.some((v) => !Number.isFinite(v))) return null;
      const [x1, y1, x2, y2] = nums;
      return {{ left:x1, top:y1, width:Math.max(1, x2-x1), height:Math.max(1, y2-y1) }};
    }}

    function applyBox(el, bbox) {{
      const b = bboxToStyle(bbox);
      if (!b) {{
        el.classList.remove('show');
        return;
      }}
      el.style.left = `${{b.left}}px`;
      el.style.top = `${{b.top}}px`;
      el.style.width = `${{b.width}}px`;
      el.style.height = `${{b.height}}px`;
      el.classList.add('show');
    }}

    function loadLocal() {{
      try {{
        const data = JSON.parse(localStorage.getItem(localKey) || '{{}}');
        if (data && typeof data === 'object') state.annotations = data;
      }} catch {{
        state.annotations = {{}};
      }}
    }}

    function saveLocal() {{
      localStorage.setItem(localKey, JSON.stringify(state.annotations));
    }}

    async function loadRemote() {{
      if (!state.remoteEnabled) {{
        setStatus('当前是 file:// 打开，仅使用本地缓存；部署到 Netlify 后可多人同步。');
        return;
      }}
      try {{
        setStatus('正在读取线上标注...');
        const res = await fetch(apiUrl(), {{ cache:'no-store' }});
        if (!res.ok) throw new Error(await res.text());
        const data = await res.json();
        state.annotations = {{ ...state.annotations, ...(data.annotations || {{}}) }};
        saveLocal();
        setStatus(`已读取线上标注 ${{data.count || 0}} 条`);
        render();
      }} catch (err) {{
        console.error(err);
        setStatus('读取线上标注失败，已保留本地缓存', true);
      }}
    }}

    function buildAnnotation(record, patch={{}}) {{
      const prev = state.annotations[record.asin] || {{}};
      return {{
        ...prev,
        report_month: REPORT_MONTH,
        asin: record.asin,
        image_url: record.image_url,
        predicted_label: record.predicted_label,
        predicted_bbox: record.predicted_bbox,
        record_rank: record.rank,
        brand: record.brand,
        title: record.title,
        sales: record.sales,
        reviewer: $('reviewer').value.trim() || localStorage.getItem(reviewerKey) || '匿名',
        ...patch,
        updated_at_local: new Date().toLocaleString('zh-CN', {{ hour12:false }}),
      }};
    }}

    async function persist(record, annotation) {{
      state.annotations[record.asin] = annotation;
      saveLocal();
      renderRow(record.asin);
      if (!state.remoteEnabled) {{
        setStatus('已保存到本地缓存；线上页面会同步到 Netlify。');
        return;
      }}
      try {{
        state.saving.set(record.asin, true);
        renderRow(record.asin);
        const res = await fetch('/api/bottle-review-annotations', {{
          method:'PUT',
          headers: {{ 'Content-Type':'application/json' }},
          body: JSON.stringify(annotation),
        }});
        if (!res.ok) throw new Error(await res.text());
        const saved = await res.json();
        state.annotations[record.asin] = {{ ...annotation, ...saved }};
        saveLocal();
        setStatus(`已同步 ${{record.asin}}`);
      }} catch (err) {{
        console.error(err);
        setStatus(`同步失败，${{record.asin}} 已保存在本地缓存`, true);
      }} finally {{
        state.saving.delete(record.asin);
        renderRow(record.asin);
      }}
    }}

    function mark(record, label) {{
      const ann = buildAnnotation(record, {{ review_label: label }});
      if (label === '瓶身框错') {{
        setStatus(`请在 ${{record.asin}} 图片上拖拽新框，然后保存。`);
      }}
      persist(record, ann);
    }}

    function updateNote(record, value) {{
      const ann = buildAnnotation(record, {{ review_note: value }});
      persist(record, ann);
    }}

    function normalizeRect(start, end, stage, record) {{
      const rect = stage.getBoundingClientRect();
      const x1 = Math.max(0, Math.min(start.x, end.x) - rect.left);
      const y1 = Math.max(0, Math.min(start.y, end.y) - rect.top);
      const x2 = Math.min(rect.width, Math.max(start.x, end.x) - rect.left);
      const y2 = Math.min(rect.height, Math.max(start.y, end.y) - rect.top);
      const sx = record.thumb_w / Math.max(1, rect.width);
      const sy = record.thumb_h / Math.max(1, rect.height);
      return [Math.round(x1*sx), Math.round(y1*sy), Math.round(x2*sx), Math.round(y2*sy)].join(',');
    }}

    function startDraw(ev, record) {{
      if (ev.button !== 0) return;
      const stage = ev.currentTarget;
      state.drawing = {{ asin:record.asin, start:{{x:ev.clientX,y:ev.clientY}}, end:{{x:ev.clientX,y:ev.clientY}} }};
      stage.classList.add('draw-mode');
      ev.preventDefault();
    }}

    function moveDraw(ev, record) {{
      if (!state.drawing || state.drawing.asin !== record.asin) return;
      const stage = ev.currentTarget;
      state.drawing.end = {{ x:ev.clientX, y:ev.clientY }};
      const bbox = normalizeRect(state.drawing.start, state.drawing.end, stage, record);
      const box = stage.querySelector('.box.corrected');
      applyBox(box, bbox);
      ev.preventDefault();
    }}

    function endDraw(ev, record) {{
      if (!state.drawing || state.drawing.asin !== record.asin) return;
      const stage = ev.currentTarget;
      const bbox = normalizeRect(state.drawing.start, {{x:ev.clientX,y:ev.clientY}}, stage, record);
      stage.classList.remove('draw-mode');
      state.drawing = null;
      const ann = buildAnnotation(record, {{ review_label:'瓶身框错', corrected_bbox:bbox }});
      persist(record, ann);
      ev.preventDefault();
    }}

    function currentRows() {{
      const q = state.query.trim().toLowerCase();
      return records.filter((r) => {{
        const ann = state.annotations[r.asin] || {{}};
        const label = ann.review_label || '';
        if (state.filter === '未标注' && label) return false;
        if (state.filter === '已标注' && !label) return false;
        if (LABELS.includes(state.filter) && label !== state.filter) return false;
        if (!q) return true;
        return [r.asin,r.brand,r.title,r.predicted_label,r.segment,r.price_band,r.color_family,r.color_count,label,ann.review_note]
          .some((v) => String(v || '').toLowerCase().includes(q));
      }});
    }}

    function pageCount(total) {{
      return Math.max(1, Math.ceil(total / state.pageSize));
    }}

    function clampPage(total) {{
      const totalPages = pageCount(total);
      state.page = Math.min(Math.max(1, state.page), totalPages);
      return totalPages;
    }}

    function currentPageRows(rows) {{
      clampPage(rows.length);
      const start = (state.page - 1) * state.pageSize;
      const end = start + state.pageSize;
      return rows.slice(start, end);
    }}

    function renderPager(rows) {{
      const total = rows.length;
      const totalPages = clampPage(total);
      const startNo = total ? (state.page - 1) * state.pageSize + 1 : 0;
      const endNo = Math.min(total, state.page * state.pageSize);
      $('pageInfo').textContent = `显示 ${{startNo}}-${{endNo}} / ${{total}} 条；当前页渲染 ${{endNo - startNo + (total ? 1 : 0)}} 条，避免一次加载全部 ${{records.length}} 条。`;
      $('pageInput').value = state.page;
      $('pageInput').max = totalPages;
      $('pageTotal').textContent = `/ ${{totalPages}}`;
      $('pageSize').value = String(state.pageSize);
      $('prevPage').disabled = state.page <= 1;
      $('nextPage').disabled = state.page >= totalPages;
    }}

    function rowHtml(record) {{
      const ann = state.annotations[record.asin] || {{}};
      const label = ann.review_label || '';
      const saving = state.saving.get(record.asin);
      const rowLabel = label || '未标注';
      const buttons = LABELS.map((l) => `<button class="btn ${{label===l?'active':''}}" data-action="mark" data-label="${{safeText(l)}}">${{safeText(l)}}</button>`).join('');
      return `
        <tr id="row-${{record.asin}}" data-reviewed="${{label ? '1' : '0'}}" data-label="${{safeText(label)}}">
          <td>${{record.rank}}</td>
          <td class="asin-cell">
            <a href="${{safeText(record.product_url)}}" target="_blank" rel="noopener">${{record.asin}}</a>
            <div class="brand">${{safeText(record.brand || '-')}}</div>
            <div class="small muted">${{record.is_bt ? 'BT' : '竞品'}}</div>
          </td>
          <td>
            <div class="stage" style="--w:${{record.thumb_w}}px;--h:${{record.thumb_h}}px" data-action="draw">
              <img src="${{safeText(record.image_url)}}" alt="${{record.asin}}" loading="lazy">
              <div class="box pred"></div>
              <div class="box corrected"></div>
            </div>
            <div class="image-note small">红框=当前框；绿框=人工改框<br>${{ann.corrected_bbox ? '人工框 ' + safeText(ann.corrected_bbox) : '可在图上拖拽修正框'}}</div>
          </td>
          <td class="title-cell">${{safeText(record.title || '-')}}</td>
          <td class="metric">
            <b>${{record.sales_display}}</b><br>
            <span class="muted">销量 ${{record.amount_display}}</span><br>
            <span class="muted">ASP ${{record.asp_display}}</span>
          </td>
          <td>
            <span class="pill">${{safeText(record.segment || '-')}}</span>
            <span class="pill">${{safeText(record.price_band || '-')}}</span>
            <span class="pill">${{safeText(record.color_count || '-')}}</span>
            <div class="small muted">当前瓶身：${{safeText(record.current_bottle_craft || '-')}}；一色一印：${{safeText(record.raw_one_color || '-')}}</div>
          </td>
          <td>
            <b>${{safeText(record.predicted_label || '-')}}</b><br>
            <span class="muted">bbox ${{safeText(record.predicted_bbox || '-')}}</span><br>
            <span class="muted">conf ${{safeText(record.confidence || '-')}} / score ${{Number(record.shape_score || 0).toFixed(2)}}</span><br>
            <span class="small muted">${{safeText(record.reason || '')}}</span>
          </td>
          <td class="actions">
            <div><b>${{safeText(rowLabel)}}</b> <span class="small muted">${{saving ? '同步中...' : (ann.updated_at || ann.updated_at_local || '')}}</span></div>
            <div class="save-line">${{buttons}}</div>
            <textarea data-action="note" placeholder="备注：例如 只看到甲片 / 瓶在左下 / 框住了甲片">${{safeText(ann.review_note || '')}}</textarea>
          </td>
        </tr>`;
    }}

    function bindRow(record) {{
      const row = document.getElementById(`row-${{record.asin}}`);
      if (!row) return;
      const pred = row.querySelector('.box.pred');
      const corrected = row.querySelector('.box.corrected');
      applyBox(pred, record.predicted_bbox);
      applyBox(corrected, (state.annotations[record.asin] || {{}}).corrected_bbox);
      row.querySelectorAll('[data-action="mark"]').forEach((btn) => {{
        btn.addEventListener('click', () => mark(record, btn.dataset.label));
      }});
      const note = row.querySelector('[data-action="note"]');
      let timer = null;
      note.addEventListener('input', () => {{
        clearTimeout(timer);
        timer = setTimeout(() => updateNote(record, note.value), 500);
      }});
      const stage = row.querySelector('[data-action="draw"]');
      stage.addEventListener('mousedown', (ev) => startDraw(ev, record));
      stage.addEventListener('mousemove', (ev) => moveDraw(ev, record));
      stage.addEventListener('mouseup', (ev) => endDraw(ev, record));
      stage.addEventListener('mouseleave', (ev) => {{
        if (state.drawing && state.drawing.asin === record.asin) endDraw(ev, record);
      }});
    }}

    function renderRow(asin) {{
      const record = records.find((r) => r.asin === asin);
      const row = document.getElementById(`row-${{asin}}`);
      if (!record || !row) return;
      row.outerHTML = rowHtml(record);
      bindRow(record);
    }}

    function renderFilters() {{
      const labels = ['全部','未标注','已标注',...LABELS];
      $('filters').innerHTML = labels.map((l) => {{
        const count = l === '全部'
          ? records.length
          : l === '未标注'
            ? records.filter((r) => !(state.annotations[r.asin] || {{}}).review_label).length
            : l === '已标注'
              ? records.filter((r) => (state.annotations[r.asin] || {{}}).review_label).length
              : records.filter((r) => (state.annotations[r.asin] || {{}}).review_label === l).length;
        return `<button class="btn ${{state.filter===l?'active':''}}" data-filter="${{safeText(l)}}">${{safeText(l)}} <span class="small">${{count}}</span></button>`;
      }}).join('');
      $('filters').querySelectorAll('[data-filter]').forEach((btn) => {{
        btn.addEventListener('click', () => {{
          state.filter = btn.dataset.filter;
          state.page = 1;
          render();
        }});
      }});
    }}

    function render() {{
      renderFilters();
      const rows = currentRows();
      renderPager(rows);
      const visibleRows = currentPageRows(rows);
      $('tbody').innerHTML = visibleRows.map(rowHtml).join('');
      $('empty').style.display = rows.length ? 'none' : 'block';
      visibleRows.forEach(bindRow);
    }}

    function exportJson() {{
      const blob = new Blob([JSON.stringify({{ report_month:REPORT_MONTH, annotations:state.annotations }}, null, 2)], {{ type:'application/json;charset=utf-8' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `bottle_review_annotations_${{REPORT_MONTH.replace('-', '_')}}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }}

    function init() {{
      $('reviewer').value = localStorage.getItem(reviewerKey) || '';
      $('reviewer').addEventListener('input', () => localStorage.setItem(reviewerKey, $('reviewer').value.trim()));
      $('search').addEventListener('input', (ev) => {{
        state.query = ev.target.value;
        state.page = 1;
        render();
      }});
      $('prevPage').addEventListener('click', () => {{
        state.page -= 1;
        render();
      }});
      $('nextPage').addEventListener('click', () => {{
        state.page += 1;
        render();
      }});
      $('pageInput').addEventListener('change', (ev) => {{
        state.page = Number(ev.target.value || 1);
        render();
      }});
      $('pageSize').addEventListener('change', (ev) => {{
        state.pageSize = Number(ev.target.value || 50);
        state.page = 1;
        render();
      }});
      $('loadRemote').addEventListener('click', loadRemote);
      $('exportJson').addEventListener('click', exportJson);
      loadLocal();
      render();
      if (state.remoteEnabled) loadRemote();
      else setStatus('当前 file:// 打开：标注会保存到本地缓存，线上版本会同步到 Netlify。');
    }}

    init();
  </script>
</body>
</html>
"""


def main() -> None:
    args = parse_args()
    month_token = args.month.replace("-", "_")
    input_path = Path(args.input) if args.input else OUTPUT_DIR / f"bottle_craft_ai_review_{month_token}.csv"
    output_path = Path(args.output) if args.output else OUTPUT_DIR / f"bottle_detector_review_{month_token}.html"
    if not input_path.exists():
        raise FileNotFoundError(input_path)

    rows = read_csv(input_path)
    records = build_records(rows)
    html_text = render_html(records, args.month)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_text, encoding="utf-8")
    print(f"wrote {output_path} ({len(records)} records)")

    if not args.no_deploy_copy:
        DEPLOY_DIR.mkdir(parents=True, exist_ok=True)
        deploy_path = DEPLOY_DIR / output_path.name
        shutil.copy2(output_path, deploy_path)
        print(f"copied {deploy_path}")


if __name__ == "__main__":
    main()
