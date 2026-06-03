import argparse
import json
import os
import re
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd


STANDARD_TOKEN = "XvujsetRmhxPk0tt1T6ccVAcnId"
PRODUCT_TAG_TOKEN = "FxgRs3ePWhzuwxtUfeDcNNfdnef"

STANDARD_SHEETS = {
    "03_用户行为结构": "3Cvuye",
    "04_形态细分维度": "4BCaji",
    "05_横切维度": "5HMOhc",
}

PRODUCT_LINE_ALIASES = {
    "彩胶": "彩胶",
    "功能胶": "功能胶",
    "胶水": "胶水",
    "ST": "彩胶工具套装(ST)",
    "假指甲": "假指甲(NT+FN)",
    "穿戴甲": "穿戴甲",
    "指甲油": "指甲油",
    "睫毛": "假睫毛",
    "3C（美甲灯、打磨机）": "美甲灯/打磨机",
    "构建美甲": "构建胶(BG)",
    "延长胶美甲": "延长胶美甲",
    "D粉美甲": "魔镜粉",
    "美甲笔": "美甲笔",
}

FIELD_ALIASES = {
    "胶体细分": ["胶体细分", "胶体类型", "品线", "品线细分", "产品形态", "形态细分"],
    "形态细分": ["形态细分", "产品形态", "品线", "品线细分", "三级品线", "二级品线"],
    "功能细分": ["功能细分", "功能类型", "功能胶类型", "品线", "品线细分"],
    "价格段（同AMZ）": ["价格段（同AMZ）", "价格段", "标准价格段", "AMZ价格段"],
    "价格段": ["价格段（同AMZ）", "价格段", "标准价格段", "AMZ价格段"],
    "颜色色系": ["颜色色系", "颜色族", "颜色", "色系", "标准颜色族"],
    "合规&安全标准": ["合规&安全标准", "合规状态", "HEMA状态", "风险成分", "HEMA", "TPO"],
    "瓶身工艺": ["瓶身工艺", "一色一印", "是否一色一印", "瓶身"],
    "支数结构": ["支数结构", "颜色支数", "支数", "色数", "颜色数"],
    "胶体类型": ["胶体类型", "胶体细分", "品线", "品线细分"],
}

FIELD_ALIASES["形态细分"] = ["形态细分", "二级品线", "一级品线", "品线", "产品形态", "品线细分"]
FIELD_ALIASES["功能细分"] = ["功能细分", "形态", "功能类型", "功能胶类型", "品线", "品线细分"]
FIELD_ALIASES["胶体/功能结构"] = ["胶体/功能结构", "细分形态", "特殊胶体", "特殊特性"]
FIELD_ALIASES["支数"] = ["支数", "支数形态", "支数结构"]
FIELD_ALIASES["支数&配件结构"] = ["支数&配件结构", "支数形态", "支数结构", "支数"]
FIELD_ALIASES["颜色"] = ["颜色", "色系", "颜色色系"]

NON_PRODUCT_TAG_FIELDS = {"价格段（同AMZ）", "价格段"}

DERIVED_FIELD_MAP = {
    ("彩胶", "胶体细分"): ["一级分类", "二级分类", "特色胶细分"],
    ("彩胶", "胶体类型"): ["一级分类", "二级分类", "特色胶细分"],
}

LINE_FILTER_COLUMNS = ["一级品线", "二级品线", "品线", "一级分类", "二级分类"]


def col_name(index: int) -> str:
    name = ""
    while index > 0:
        index -= 1
        name = chr(65 + index % 26) + name
        index //= 26
    return name


def extract_json(raw: str):
    start = raw.find("{")
    if start < 0:
        start = raw.find("[")
    if start < 0:
        raise ValueError(f"No JSON in output: {raw[:300]}")
    decoder = json.JSONDecoder()
    payload, _ = decoder.raw_decode(raw[start:])
    return payload


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "".join(cell_text(item) for item in value).strip()
    if isinstance(value, dict):
        if "text" in value:
            return str(value.get("text") or "").strip()
        if "value" in value:
            return cell_text(value.get("value"))
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value).strip()


def norm_text(value: str) -> str:
    value = cell_text(value)
    value = value.replace("（", "(").replace("）", ")")
    value = value.replace("＆", "&").replace("－", "-").replace("—", "-")
    value = re.sub(r"\s+", "", value)
    value = re.sub(r"[·•,，;；:：/／\\|_]+", "", value)
    return value.lower()


def split_enum(text: str) -> list[str]:
    text = cell_text(text)
    if not text:
        return []
    text = text.replace("\r", "\n")
    parts = re.split(r"\n+|；|;|、|(?<!Nude)/(?!(?:Pink|TPO))", text)
    values = []
    for part in parts:
        part = re.sub(r"^\s*[-*•]\s*", "", part.strip())
        part = re.sub(r"^\s*\d+[.、]\s+", "", part)
        if part and part not in {"穷举：", "穷举", "-"}:
            values.append(part)
    return values


def run_cli(cli_path: str, workspace: Path, args: list[str], timeout: int = 120):
    env = os.environ.copy()
    env["LARK_CLI_NO_PROXY"] = "1"
    env["HTTPS_PROXY"] = ""
    env["HTTP_PROXY"] = ""
    env["ALL_PROXY"] = ""
    result = subprocess.run(
        [cli_path] + args,
        cwd=str(workspace),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    raw = result.stdout + result.stderr
    if result.returncode != 0:
        raise RuntimeError(raw)
    return extract_json(raw)


def read_range(cli_path: str, workspace: Path, token: str, sheet_id: str, a1_range: str):
    args = [
        "sheets",
        "+read",
        "--spreadsheet-token",
        token,
        "--range",
        f"{sheet_id}!{a1_range}",
        "--as",
        "user",
        "--value-render-option",
        "ToString",
    ]
    try:
        return run_cli(cli_path, workspace, args, timeout=180)
    except RuntimeError:
        args = [item for item in args if item not in {"--value-render-option", "ToString"}]
        return run_cli(cli_path, workspace, args, timeout=180)


def values_from_payload(payload) -> list[list[str]]:
    values = payload.get("data", {}).get("valueRange", {}).get("values", []) or []
    return [[cell_text(cell) for cell in row] for row in values]


def read_sheet_all(cli_path: str, workspace: Path, token: str, sheet: dict, max_cells: int = 80000):
    sheet_id = sheet["sheet_id"]
    row_count = int(sheet["grid_properties"]["row_count"])
    col_count = int(sheet["grid_properties"]["column_count"])
    if row_count <= 0 or col_count <= 0:
        return []
    rows_per_chunk = max(1, max_cells // max(1, col_count))
    last_col = col_name(col_count)
    all_rows = []
    for start in range(1, row_count + 1, rows_per_chunk):
        end = min(row_count, start + rows_per_chunk - 1)
        payload = read_range(cli_path, workspace, token, sheet_id, f"A{start}:{last_col}{end}")
        chunk = values_from_payload(payload)
        for row in chunk:
            padded = row + [""] * (col_count - len(row))
            all_rows.append(padded[:col_count])
    while all_rows and not any(cell_text(cell) for cell in all_rows[-1]):
        all_rows.pop()
    return all_rows


def parse_importrange_formula(rows: list[list[str]]) -> dict | None:
    for row in rows[:5]:
        for cell in row[:3]:
            text = cell_text(cell)
            if "IMPORTRANGE" not in text.upper():
                continue
            match = re.search(
                r'IMPORTRANGE\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)',
                text,
                flags=re.IGNORECASE,
            )
            if not match:
                continue
            url = match.group(1)
            range_ref = match.group(2)
            if "!" in range_ref:
                sheet_part, cell_part = range_ref.split("!", 1)
                sheet_title = sheet_part.strip().strip("'")
            else:
                sheet_title = ""
                cell_part = range_ref
            return {"url": url, "sheet_title": sheet_title, "cell_range": cell_part}
    return None


def resolve_spreadsheet_token(cli_path: str, workspace: Path, url: str) -> str:
    sheet_match = re.search(r"/sheets/([A-Za-z0-9]+)", url)
    if sheet_match:
        return sheet_match.group(1)
    wiki_match = re.search(r"/wiki/([A-Za-z0-9]+)", url)
    if wiki_match:
        payload = run_cli(
            cli_path,
            workspace,
            ["wiki", "+node-get", "--node-token", url, "--as", "user"],
        )
        data = payload.get("data", {})
        if data.get("obj_type") != "sheet":
            raise ValueError(f"IMPORTRANGE source is not a sheet: {url}")
        return data["obj_token"]
    raise ValueError(f"Unsupported IMPORTRANGE source: {url}")


def col_index(name: str) -> int:
    total = 0
    for ch in name.upper():
        total = total * 26 + ord(ch) - 64
    return total


def range_to_a1(cell_range: str, source_sheet: dict) -> str:
    cell_range = cell_range.replace("$", "").strip()
    row_count = int(source_sheet["grid_properties"]["row_count"])
    col_count = int(source_sheet["grid_properties"]["column_count"])
    full_last_col = col_name(col_count)
    if re.match(r"^[A-Za-z]+:[A-Za-z]+$", cell_range):
        start_col, end_col = cell_range.split(":", 1)
        return f"{start_col}1:{end_col}{row_count}"
    row_range = re.match(r"^(\d+):(\d+)$", cell_range)
    if row_range:
        start_row, end_row = int(row_range.group(1)), int(row_range.group(2))
        return f"A{start_row}:{full_last_col}{end_row}"
    if re.match(r"^[A-Za-z]+\d+:[A-Za-z]+\d+$", cell_range):
        return cell_range
    return f"A1:{full_last_col}{row_count}"


def read_sheet_range_chunks(
    cli_path: str,
    workspace: Path,
    token: str,
    sheet_id: str,
    range_a1: str,
    max_cells: int = 80000,
) -> list[list[str]]:
    match = re.match(r"^([A-Za-z]+)(\d+):([A-Za-z]+)(\d+)$", range_a1)
    if not match:
        return values_from_payload(read_range(cli_path, workspace, token, sheet_id, range_a1))
    start_col, start_row, end_col, end_row = match.group(1), int(match.group(2)), match.group(3), int(match.group(4))
    col_count = max(1, col_index(end_col) - col_index(start_col) + 1)
    rows_per_chunk = max(1, max_cells // col_count)
    rows = []
    for row_start in range(start_row, end_row + 1, rows_per_chunk):
        row_end = min(end_row, row_start + rows_per_chunk - 1)
        payload = read_range(cli_path, workspace, token, sheet_id, f"{start_col}{row_start}:{end_col}{row_end}")
        rows.extend(values_from_payload(payload))
    while rows and not any(cell_text(cell) for cell in rows[-1]):
        rows.pop()
    return rows


def read_importrange_source(cli_path: str, workspace: Path, rows: list[list[str]]) -> tuple[list[list[str]], dict | None]:
    spec = parse_importrange_formula(rows)
    if not spec:
        return rows, None
    token = resolve_spreadsheet_token(cli_path, workspace, spec["url"])
    spreadsheet, sheets, _ = get_sheets_info(cli_path, workspace, token)
    source_sheet = None
    if spec["sheet_title"]:
        source_sheet = next((sheet for sheet in sheets if sheet["title"] == spec["sheet_title"]), None)
    if source_sheet is None:
        source_sheet = sheets[0]
    range_a1 = range_to_a1(spec["cell_range"], source_sheet)
    source_rows = read_sheet_range_chunks(cli_path, workspace, token, source_sheet["sheet_id"], range_a1)
    return source_rows, {
        "source_spreadsheet_title": spreadsheet["title"],
        "source_spreadsheet_token": token,
        "source_sheet_title": source_sheet["title"],
        "source_sheet_id": source_sheet["sheet_id"],
        "source_range": range_a1,
    }


def get_sheets_info(cli_path: str, workspace: Path, token: str):
    payload = run_cli(
        cli_path,
        workspace,
        ["sheets", "+info", "--spreadsheet-token", token, "--as", "user"],
    )
    info = payload["data"]
    spreadsheet = info["spreadsheet"]["spreadsheet"]
    sheets = info["sheets"]["sheets"]
    return spreadsheet, sheets, payload


def find_header_row(rows: list[list[str]]):
    best_index = None
    best_score = -1
    for idx, row in enumerate(rows[:30]):
        normalized = [norm_text(cell) for cell in row]
        non_empty = sum(1 for cell in row if cell_text(cell))
        score = non_empty
        if "asin" in normalized:
            score += 100
        if any("品线" in cell_text(cell) for cell in row):
            score += 10
        if score > best_score and non_empty >= 2:
            best_score = score
            best_index = idx
    if best_index is None:
        return 0, []
    header = [cell_text(cell) for cell in rows[best_index]]
    last = 0
    for i, value in enumerate(header, start=1):
        if value:
            last = i
    return best_index, header[:last]


def dataframe_from_rows(rows: list[list[str]]) -> tuple[pd.DataFrame, int, list[str]]:
    header_index, headers = find_header_row(rows)
    if not headers:
        return pd.DataFrame(), header_index, []
    seen = {}
    clean_headers = []
    for idx, header in enumerate(headers, start=1):
        name = header or f"空列_{col_name(idx)}"
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name = f"{name}_{seen[name]}"
        clean_headers.append(name)
    data = []
    for row in rows[header_index + 1 :]:
        values = [cell_text(row[i]) if i < len(row) else "" for i in range(len(clean_headers))]
        if any(values):
            data.append(values)
    df = pd.DataFrame(data, columns=clean_headers)
    return df, header_index, clean_headers


def parse_standard_04(rows: list[list[str]]) -> pd.DataFrame:
    header_idx = None
    for idx, row in enumerate(rows):
        if "品线" in row and any("04" in cell_text(cell) for cell in row):
            header_idx = idx
            break
    if header_idx is None:
        header_idx = 3
    parsed = []
    for row in rows[header_idx + 1 :]:
        line = cell_text(row[0]) if len(row) > 0 else ""
        dim_name = cell_text(row[1]) if len(row) > 1 else ""
        enum_text = cell_text(row[3]) if len(row) > 3 else ""
        if not line or line.startswith("说明") or line.startswith("穷举"):
            continue
        if dim_name and enum_text:
            parsed.append(
                {
                    "品线": line,
                    "维度层级": "04主属维度",
                    "维度名": dim_name,
                    "枚举文本": enum_text,
                    "标准枚举": " / ".join(split_enum(enum_text)),
                    "枚举数量": len(split_enum(enum_text)),
                }
            )
    return pd.DataFrame(parsed)


def parse_standard_05(rows: list[list[str]]) -> pd.DataFrame:
    header_idx = None
    for idx, row in enumerate(rows):
        if cell_text(row[0]) == "品线" and any(cell_text(cell).startswith("5.") for cell in row):
            header_idx = idx
            break
    if header_idx is None:
        header_idx = 3
    parsed = []
    idx = header_idx + 1
    while idx < len(rows):
        row = rows[idx]
        line = cell_text(row[0]) if row else ""
        if not line or line.startswith("穷举") or line.startswith("说明"):
            idx += 1
            continue
        enum_row = rows[idx + 1] if idx + 1 < len(rows) and cell_text(rows[idx + 1][0]).startswith("穷举") else []
        for col in range(1, min(7, len(row))):
            dim_name = cell_text(row[col])
            if not dim_name:
                continue
            enum_text = cell_text(enum_row[col]) if enum_row and col < len(enum_row) else ""
            values = split_enum(enum_text)
            parsed.append(
                {
                    "品线": line,
                    "维度层级": f"05横切维度_{col}",
                    "维度名": dim_name,
                    "枚举文本": enum_text,
                    "标准枚举": " / ".join(values),
                    "枚举数量": len(values),
                }
            )
        idx += 2 if enum_row else 1
    return pd.DataFrame(parsed)


def matched_column(required_field: str, columns: list[str]) -> str | None:
    candidates = [required_field] + FIELD_ALIASES.get(required_field, [])
    norm_to_col = {norm_text(col): col for col in columns}
    for cand in candidates:
        if norm_text(cand) in norm_to_col:
            return norm_to_col[norm_text(cand)]
    for cand in candidates:
        cand_norm = norm_text(cand)
        for col in columns:
            col_norm = norm_text(col)
            if cand_norm and (cand_norm in col_norm or col_norm in cand_norm):
                return col
    return None


def asin_column(columns: list[str]) -> str | None:
    for col in columns:
        if norm_text(col) == "asin":
            return col
    for col in columns:
        if "asin" in norm_text(col):
            return col
    return None


def value_conformity(value: str, allowed_values: list[str]) -> tuple[bool, str]:
    value = cell_text(value)
    if not value:
        return True, ""
    if not allowed_values:
        return True, "未配置枚举，跳过值域校验"
    value_norm = norm_text(value)
    allowed_norms = {norm_text(v): v for v in allowed_values}
    if value_norm in allowed_norms:
        return True, allowed_norms[value_norm]
    return False, ""


def value_suggestion(
    sheet_title: str,
    target_line: str,
    field: str,
    actual_col: str,
    value: str,
    allowed_values: list[str],
) -> tuple[str, str, str]:
    """Return suggested standard value, action, and issue class for common deterministic cases."""
    value_norm = norm_text(value)
    allowed_norms = {norm_text(v): v for v in allowed_values}

    direct_maps = {
        "brown棕色": "Brown褐色",
        "bule蓝色": "Blue蓝色",
        "sliver银色": "Silver银色",
        "yellow黄色": "Yellow黄色",
    }
    if field in {"颜色色系", "颜色"} and value_norm in direct_maps:
        suggested = direct_maps[value_norm]
        if norm_text(suggested) in allowed_norms:
            return allowed_norms[norm_text(suggested)], "同义/错拼写法统一到标准枚举", "同义写法"

    if field == "瓶身工艺":
        craft_maps = {
            "是": "一色一印",
            "否": "普通瓶身",
        }
        if value_norm in craft_maps:
            suggested = craft_maps[value_norm]
            if norm_text(suggested) in allowed_norms:
                return suggested, "按是否一色一印映射到标准瓶身工艺", "可确定映射"

    if field == "合规&安全标准" and "hema" in norm_text(actual_col):
        if value_norm in {"是", "yes", "true", "1"}:
            return "无HEMA，TPO待确认", "当前字段只覆盖HEMA，需补TPO后映射到四象限标准", "字段粒度不足"
        if value_norm in {"否", "no", "false", "0"}:
            return "含HEMA，TPO待确认", "当前字段只覆盖HEMA，需补TPO后映射到四象限标准", "字段粒度不足"

    if target_line == "美甲灯" and field == "形态细分":
        lamp_maps = {
            "五指大灯": "大灯(主战场)",
            "四指灯": "大灯(主战场)",
            "大灯": "大灯(主战场)",
            "高位灯": "高位灯",
            "一字灯": "一字灯",
            "mini灯": "mini灯·蛋灯",
            "迷你灯": "mini灯·蛋灯",
            "蛋灯": "mini灯·蛋灯",
        }
        if value_norm in lamp_maps:
            suggested = lamp_maps[value_norm]
            if norm_text(suggested) in allowed_norms:
                return suggested, "按美甲灯形态收敛到标准枚举", "可确定映射"

    return "", "确认是否新增枚举，或映射到现有标准值", "需人工确认"


def derived_columns(target_line: str, required_field: str, columns: list[str]) -> list[str]:
    candidates = DERIVED_FIELD_MAP.get((target_line, required_field), [])
    found = []
    norm_to_col = {norm_text(col): col for col in columns}
    for candidate in candidates:
        col = norm_to_col.get(norm_text(candidate))
        if col:
            found.append(col)
    return found


def scoped_rows_for_line(asin_rows: pd.DataFrame, target_line: str, columns: list[str]) -> pd.DataFrame:
    if target_line not in {"美甲灯", "打磨机"} or asin_rows.empty:
        return asin_rows
    candidate_cols = [col for col in columns if col in LINE_FILTER_COLUMNS]
    if not candidate_cols:
        return asin_rows
    mask = pd.Series(False, index=asin_rows.index)
    for col in candidate_cols:
        values = asin_rows[col].astype(str)
        mask = mask | values.str.contains(target_line, na=False)
    return asin_rows[mask]


def build_requirements(std04: pd.DataFrame, std05: pd.DataFrame) -> dict[str, list[dict]]:
    reqs = defaultdict(list)
    for _, row in pd.concat([std04, std05], ignore_index=True).iterrows():
        line = row["品线"]
        reqs[line].append(
            {
                "维度层级": row["维度层级"],
                "维度名": row["维度名"],
                "标准枚举": split_enum(row.get("枚举文本", "")),
            }
        )
    return reqs


def audit_sheet(sheet_title: str, sheet_id: str, df: pd.DataFrame, reqs_by_line: dict[str, list[dict]]):
    std_line = PRODUCT_LINE_ALIASES.get(sheet_title, sheet_title)
    if std_line == "美甲灯/打磨机":
        std_lines = ["美甲灯", "打磨机"]
    else:
        std_lines = [std_line]
    columns = list(df.columns)
    asin_col = asin_column(columns)
    rows = []
    missing_columns = []
    value_issues = []
    asin_actions = []
    value_variants = []
    field_mappings = []
    if df.empty:
        return {
            "summary": {
                "子表": sheet_title,
                "sheet_id": sheet_id,
                "标准品线": std_line,
                "数据行数": 0,
                "ASIN行数": 0,
                "字段数": len(columns),
                "匹配状态": "空表或未识别表头",
            },
            "missing_columns": [],
            "value_issues": [],
            "asin_actions": [],
            "value_variants": [],
            "field_mappings": [],
        }
    asin_rows = df[df[asin_col].astype(str).str.strip().ne("")] if asin_col else df.iloc[0:0]
    for target_line in std_lines:
        target_asin_rows = scoped_rows_for_line(asin_rows, target_line, columns)
        requirements = reqs_by_line.get(target_line, [])
        for req in requirements:
            field = req["维度名"]
            if field in NON_PRODUCT_TAG_FIELDS:
                field_mappings.append(
                    {
                        "子表": sheet_title,
                        "标准品线": target_line,
                        "维度层级": req["维度层级"],
                        "标准字段": field,
                        "实际字段列": "",
                        "匹配方式": "非产品标签字段",
                        "说明": "价格段来自价格/销售口径，不要求产品标签子表补值",
                    }
                )
                continue
            col = matched_column(field, columns)
            if not col:
                derived = derived_columns(target_line, field, columns)
                if derived:
                    field_mappings.append(
                        {
                            "子表": sheet_title,
                            "标准品线": target_line,
                            "维度层级": req["维度层级"],
                            "标准字段": field,
                            "实际字段列": " + ".join(derived),
                            "匹配方式": "多字段派生",
                            "说明": "不需要新增单列，但需要在下游标准化层明确派生规则",
                        }
                    )
                    continue
                missing_columns.append(
                    {
                        "子表": sheet_title,
                        "标准品线": target_line,
                        "缺失维度层级": req["维度层级"],
                        "缺失字段": field,
                        "标准枚举": " / ".join(req["标准枚举"]),
                        "影响ASIN数": int(len(target_asin_rows)),
                        "建议动作": "新增字段列，并按ASIN补充标准枚举值",
                    }
                )
                for _, data_row in target_asin_rows.iterrows():
                    asin_actions.append(
                        {
                            "子表": sheet_title,
                            "标准品线": target_line,
                            "ASIN": data_row.get(asin_col, ""),
                            "问题类型": "缺失字段列",
                            "字段": field,
                            "当前值": "",
                            "建议值": "",
                            "标准枚举": " / ".join(req["标准枚举"]),
                            "建议动作": "补充该字段列和值",
                        }
                    )
                continue
            field_mappings.append(
                {
                    "子表": sheet_title,
                    "标准品线": target_line,
                    "维度层级": req["维度层级"],
                    "标准字段": field,
                    "实际字段列": col,
                    "匹配方式": "字段匹配",
                    "说明": "",
                }
            )
            empty_mask = target_asin_rows[col].astype(str).str.strip().eq("")
            for _, data_row in target_asin_rows[empty_mask].iterrows():
                asin_actions.append(
                    {
                        "子表": sheet_title,
                        "标准品线": target_line,
                        "ASIN": data_row.get(asin_col, ""),
                        "问题类型": "字段值为空",
                        "字段": field,
                        "当前值": "",
                        "建议值": "",
                        "标准枚举": " / ".join(req["标准枚举"]),
                        "建议动作": "按标准枚举补值",
                    }
                )
            distinct_values = sorted({cell_text(v) for v in target_asin_rows[col].tolist() if cell_text(v)})
            for value in distinct_values:
                ok, canonical = value_conformity(value, req["标准枚举"])
                if not ok:
                    count = int((target_asin_rows[col].astype(str).str.strip() == value).sum())
                    suggested_value, suggested_action, issue_class = value_suggestion(
                        sheet_title, target_line, field, col, value, req["标准枚举"]
                    )
                    value_issues.append(
                        {
                            "子表": sheet_title,
                            "标准品线": target_line,
                            "字段": field,
                            "实际字段列": col,
                            "异常值": value,
                            "建议值": suggested_value,
                            "问题归类": issue_class,
                            "出现ASIN数": count,
                            "标准枚举": " / ".join(req["标准枚举"]),
                            "建议动作": suggested_action,
                        }
                    )
                    for _, data_row in target_asin_rows[target_asin_rows[col].astype(str).str.strip() == value].iterrows():
                        asin_actions.append(
                            {
                                "子表": sheet_title,
                                "标准品线": target_line,
                                "ASIN": data_row.get(asin_col, ""),
                                "问题类型": "值不在标准枚举",
                                "字段": field,
                                "当前值": value,
                                "建议值": suggested_value,
                                "标准枚举": " / ".join(req["标准枚举"]),
                                "建议动作": suggested_action,
                            }
                        )
                elif canonical and canonical != value:
                    count = int((target_asin_rows[col].astype(str).str.strip() == value).sum())
                    value_variants.append(
                        {
                            "子表": sheet_title,
                            "标准品线": target_line,
                            "字段": field,
                            "实际字段列": col,
                            "当前写法": value,
                            "建议统一为": canonical,
                            "影响ASIN数": count,
                            "建议动作": "同义写法统一",
                        }
                    )
    total_reqs = sum(len(reqs_by_line.get(line, [])) for line in std_lines)
    matched_reqs = len([row for row in field_mappings if row["匹配方式"] in {"字段匹配", "多字段派生", "非产品标签字段"}])
    rows.append(
        {
            "子表": sheet_title,
            "sheet_id": sheet_id,
            "标准品线": std_line,
            "数据行数": int(len(df)),
            "ASIN行数": int(len(asin_rows)),
            "字段数": len(columns),
            "要求字段数": total_reqs,
            "已匹配字段数": matched_reqs,
            "缺失字段数": len(missing_columns),
            "异常枚举值数": len(value_issues),
            "ASIN级待处理项": len(asin_actions),
            "匹配状态": "需拆分校验" if std_line == "美甲灯/打磨机" else "已校验",
        }
    )
    return {
        "summary": rows[0],
        "missing_columns": missing_columns,
        "value_issues": value_issues,
        "asin_actions": asin_actions,
        "value_variants": value_variants,
        "field_mappings": field_mappings,
    }


def write_excel(path: Path, sheets: dict[str, pd.DataFrame]):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            safe_name = name[:31]
            df.to_excel(writer, sheet_name=safe_name, index=False)
            ws = writer.book[safe_name]
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.font = cell.font.copy(bold=True)
            for col_cells in ws.columns:
                max_len = max(len(str(c.value)) if c.value is not None else 0 for c in col_cells[:200])
                ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 2, 10), 45)


def safe_int(value) -> int:
    try:
        if pd.isna(value):
            return 0
        return int(value)
    except Exception:
        return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cli",
        default=r"C:\Users\it\Documents\Codex\2026-05-26\cli-https-rjzqx6aulm-feishu-cn-wiki\node_modules\@larksuite\cli\bin\lark-cli.exe",
    )
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--output-dir", default="exports/feishu_product_line_tag_audit")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    out_dir = (workspace / args.output_dir).resolve()
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    std_spreadsheet, std_sheets, std_info = get_sheets_info(args.cli, workspace, STANDARD_TOKEN)
    product_spreadsheet, product_sheets, product_info = get_sheets_info(args.cli, workspace, PRODUCT_TAG_TOKEN)
    (raw_dir / "standard_sheet_info.json").write_text(json.dumps(std_info, ensure_ascii=False, indent=2), encoding="utf-8")
    (raw_dir / "product_tag_sheet_info.json").write_text(json.dumps(product_info, ensure_ascii=False, indent=2), encoding="utf-8")

    standard_rows = {}
    for title, sheet_id in STANDARD_SHEETS.items():
        sheet = next(item for item in std_sheets if item["sheet_id"] == sheet_id)
        rows = read_sheet_all(args.cli, workspace, STANDARD_TOKEN, sheet)
        standard_rows[title] = rows
        pd.DataFrame(rows).to_csv(raw_dir / f"{title}.csv", index=False, header=False, encoding="utf-8-sig")

    std04 = parse_standard_04(standard_rows["04_形态细分维度"])
    std05 = parse_standard_05(standard_rows["05_横切维度"])
    reqs_by_line = build_requirements(std04, std05)

    product_manifest_rows = []
    summary_rows = []
    missing_column_rows = []
    value_issue_rows = []
    asin_action_rows = []
    variant_rows = []
    field_mapping_rows = []
    export_sheets = {}

    for sheet in product_sheets:
        sheet_id = sheet["sheet_id"]
        title = sheet["title"]
        rows = read_sheet_all(args.cli, workspace, PRODUCT_TAG_TOKEN, sheet)
        import_source = None
        source_rows, source_info = read_importrange_source(args.cli, workspace, rows)
        if source_info:
            import_source = source_info
            rows = source_rows
        pd.DataFrame(rows).to_csv(raw_dir / f"{title}_{sheet_id}.csv", index=False, header=False, encoding="utf-8-sig")
        df, header_index, headers = dataframe_from_rows(rows)
        export_sheets[title[:25]] = df.head(5000)
        manifest_row = {
            "子表": title,
            "sheet_id": sheet_id,
            "hidden": bool(sheet.get("hidden")),
            "行数": len(rows),
            "识别表头行": header_index + 1,
            "识别字段": " / ".join(headers),
            "数据行数": len(df),
            "是否追溯IMPORTRANGE": "是" if import_source else "否",
        }
        if import_source:
            manifest_row.update(import_source)
        product_manifest_rows.append(manifest_row)
        audit = audit_sheet(title, sheet_id, df, reqs_by_line)
        summary_rows.append(audit["summary"])
        missing_column_rows.extend(audit["missing_columns"])
        value_issue_rows.extend(audit["value_issues"])
        asin_action_rows.extend(audit["asin_actions"])
        variant_rows.extend(audit["value_variants"])
        field_mapping_rows.extend(audit["field_mappings"])

    summary_df = pd.DataFrame(summary_rows)
    missing_df = pd.DataFrame(missing_column_rows)
    value_issue_df = pd.DataFrame(value_issue_rows)
    asin_action_df = pd.DataFrame(asin_action_rows)
    variant_df = pd.DataFrame(variant_rows)
    field_mapping_df = pd.DataFrame(field_mapping_rows)
    manifest_df = pd.DataFrame(product_manifest_rows)

    csv_files = {
        "子表字段情况.csv": summary_df,
        "缺失列清单.csv": missing_df,
        "标签值异常清单.csv": value_issue_df,
        "ASIN补充改动清单.csv": asin_action_df,
        "多对一统一候选.csv": variant_df,
        "字段匹配清单.csv": field_mapping_df,
        "标准要求_04.csv": std04,
        "标准要求_05.csv": std05,
        "旧品线子表读取情况.csv": manifest_df,
    }
    for filename, df in csv_files.items():
        df.to_csv(out_dir / filename, index=False, encoding="utf-8-sig")

    excel_path = out_dir / "品线标签字段枚举对照总结.xlsx"
    write_excel(
        excel_path,
        {
            "子表字段情况": summary_df,
            "缺失列清单": missing_df,
            "标签值异常清单": value_issue_df,
            "ASIN补充改动清单": asin_action_df.head(200000),
            "多对一统一候选": variant_df,
            "字段匹配清单": field_mapping_df,
            "标准要求_04": std04,
            "标准要求_05": std05,
            "旧品线子表读取情况": manifest_df,
        },
    )

    total_asin_actions = len(asin_action_df)
    md_lines = [
        "# 品线标签字段与枚举对照审计",
        "",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 标准表：{std_spreadsheet['title']} ({STANDARD_TOKEN})",
        f"- 子表来源：{product_spreadsheet['title']} ({PRODUCT_TAG_TOKEN})",
        "- 说明：03_用户行为结构是报告模块结构，本次只做结构留档；ASIN 标签字段校验使用 04_形态细分维度 + 05_横切维度。",
        "",
        "## 总体结果",
        "",
        f"- 已读取子表：{len(product_manifest_rows)} 张",
        f"- 子表缺失字段记录：{len(missing_df)} 条",
        f"- 标签值异常记录：{len(value_issue_df)} 条",
        f"- ASIN 级待补充/改动项：{total_asin_actions} 条",
        f"- 多对一统一候选：{len(variant_df)} 条",
        f"- 字段匹配/派生/非产品标签字段：{len(field_mapping_df)} 条",
        "",
        "## 子表概览",
        "",
        "| 子表 | 标准品线 | ASIN行数 | 要求字段 | 已匹配 | 缺失字段 | 异常枚举值 | ASIN待处理项 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in summary_df.iterrows():
        md_lines.append(
            f"| {row.get('子表','')} | {row.get('标准品线','')} | {safe_int(row.get('ASIN行数',0))} | "
            f"{safe_int(row.get('要求字段数',0))} | {safe_int(row.get('已匹配字段数',0))} | "
            f"{safe_int(row.get('缺失字段数',0))} | {safe_int(row.get('异常枚举值数',0))} | {safe_int(row.get('ASIN级待处理项',0))} |"
        )
    md_lines += [
        "",
        "## 优先处理建议",
        "",
        "1. 先处理 `缺失列清单` 中影响 ASIN 数大的字段，优先补齐字段列。",
        "2. 再处理 `标签值异常清单`，判断是录入错写、旧枚举未收敛，还是标准枚举需要新增。",
        "3. `ASIN补充改动清单` 是可分发给产品同事逐条补值的工作清单。",
        "4. `多对一统一候选` 只作为同义写法候选，落库前需要人工确认。",
        "",
        "## 输出文件",
        "",
        f"- Excel 汇总：`{excel_path}`",
        f"- ASIN 明细 CSV：`{out_dir / 'ASIN补充改动清单.csv'}`",
        f"- 标签值异常 CSV：`{out_dir / '标签值异常清单.csv'}`",
        f"- 字段匹配 CSV：`{out_dir / '字段匹配清单.csv'}`",
        f"- 原始读取目录：`{raw_dir}`",
    ]
    md_path = out_dir / "品线标签字段枚举对照总结.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    print(
        json.dumps(
            {
                "output_dir": str(out_dir),
                "excel": str(excel_path),
                "summary_md": str(md_path),
                "subtable_count": len(product_manifest_rows),
                "missing_column_rows": len(missing_df),
                "value_issue_rows": len(value_issue_df),
                "asin_action_rows": total_asin_actions,
                "variant_rows": len(variant_df),
                "field_mapping_rows": len(field_mapping_df),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
