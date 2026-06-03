from __future__ import annotations

import csv
import glob
import os
import re
from pathlib import Path


AS_OF_MONTH = "2026-04"
EXPORT_DIR = Path("exports")
STANDARD_COUNTS = {"1", "2", "6", "8", "20", "24", "25", "32", "36", "39", "55", "60", "100"}


def norm(text: str | None) -> str:
    return (text or "").lower().replace("—", "-").replace("–", "-")


def infer_segment(title: str) -> tuple[str, str, str]:
    text = norm(title)
    rules = [
        ("猫眼", "cat eye / magnetic", [r"\bcat\s*eye\b", r"\bcateye\b", r"\bmagnetic\b"]),
        (
            "温变",
            "thermal / temperature / color changing",
            [
                r"\bthermal\b",
                r"\btemperature\b",
                r"\bcolor\s*chang(?:e|ing)\b",
                r"\bcolour\s*chang(?:e|ing)\b",
                r"\bmood\b",
            ],
        ),
        ("夜光", "glow / luminous", [r"\bglow\b", r"\bluminous\b", r"\bglow\s*in\s*the\s*dark\b"]),
        (
            "透色",
            "jelly / sheer / translucent / transparent / milky",
            [r"\bjelly\b", r"\bsheer\b", r"\btranslucent\b", r"\btransparent\b", r"\bmilky\b"],
        ),
        (
            "闪粉",
            "glitter / sparkle / shimmer / holographic / reflective / chrome",
            [
                r"\bglitter\b",
                r"\bspark(?:le|ly|les)?\b",
                r"\bshimmer(?:y)?\b",
                r"\bholographic\b",
                r"\breflective\b",
                r"\bflash\b",
                r"\bdiamond\b",
                r"\bchrome\b",
                r"\bmirror\b",
                r"\bmetallic\b",
                r"\bsequin\b",
            ],
        ),
        ("纯色", "solid color / classic color", [r"\bsolid\s+colou?r\b", r"\bclassic\s+colou?r\b"]),
    ]
    hits: list[tuple[str, str]] = []
    for value, signal, patterns in rules:
        if any(re.search(pattern, text) for pattern in patterns):
            hits.append((value, signal))
    if not hits:
        return "", "", ""
    return hits[0][0], "；".join(signal for _, signal in hits), "需复核" if len(hits) > 1 else "高"


def infer_count(title: str) -> tuple[str, str, str, str]:
    text = norm(title)
    values: list[tuple[str, str]] = []
    for match in re.finditer(r"\b(\d{1,3})\s*(?:colors?|colou?rs?)\b", text):
        values.append((match.group(1), match.group(0)))
    if not values:
        for match in re.finditer(r"\b(\d{1,3})\s*(?:pcs?|pieces?|pack)\b", text):
            values.append((match.group(1), match.group(0)))
    if not values:
        return "", "", "", ""
    raw = values[0][0]
    standard = f"{raw}色" if raw in STANDARD_COUNTS else ""
    confidence = "高" if len(values) == 1 and standard else ("需扩枚举" if not standard else "需复核")
    return standard, f"{raw}色", "；".join(signal for _, signal in values), confidence


def infer_color(title: str) -> tuple[str, str, str]:
    text = norm(title)
    patterns = [
        ("Nude/Pink裸粉组合", "nude pink / pink nude", [r"\bnude\s*[/&+,-]?\s*pink\b", r"\bpink\s*[/&+,-]?\s*nude\b"]),
        ("Pink粉红色", "pink / rose / barbie", [r"\bpink\b", r"\brose\b", r"\bbarbie\b"]),
        ("White白色", "white", [r"\bwhite\b"]),
        ("Nude裸色", "nude / beige / neutral", [r"\bnude\b", r"\bbeige\b", r"\bneutral\b"]),
        ("Blue蓝色", "blue / teal / navy / turquoise", [r"\bblue\b", r"\bteal\b", r"\bnavy\b", r"\bturquoise\b"]),
        ("Red红色", "red / cherry / maroon / burgundy", [r"\bred\b", r"\bcherry\b", r"\bmaroon\b", r"\bburgundy\b"]),
        ("Pastel粉彩", "pastel / soft", [r"\bpastel\b", r"\bsoft\b"]),
        ("Green绿色", "green / olive / emerald", [r"\bgreen\b", r"\bolive\b", r"\bemerald\b"]),
        ("Purple紫色", "purple / lavender / lilac / violet", [r"\bpurple\b", r"\blavender\b", r"\blilac\b", r"\bviolet\b"]),
        ("Silver银色", "silver", [r"\bsilver\b"]),
        ("Black黑色", "black", [r"\bblack\b"]),
        ("Brown褐色", "brown / coffee / chocolate", [r"\bbrown\b", r"\bcoffee\b", r"\bchocolate\b"]),
        ("Yellow黄色", "yellow / butter", [r"\byellow\b", r"\bbutter\b"]),
        ("Neon霓虹", "neon", [r"\bneon\b"]),
        ("Gold金色", "gold / golden", [r"\bgold\b", r"\bgolden\b"]),
        ("Orange橙色", "orange / coral", [r"\borange\b", r"\bcoral\b"]),
        ("Grey灰色", "grey / gray", [r"\bgrey\b", r"\bgray\b"]),
    ]
    hits: list[tuple[str, str]] = []
    for value, signal, regexes in patterns:
        if any(re.search(pattern, text) for pattern in regexes):
            hits.append((value, signal))
    if not hits:
        return "", "", ""

    values: list[str] = []
    for value, _ in hits:
        if value not in values:
            values.append(value)
    if "Nude/Pink裸粉组合" in values:
        values = [value for value in values if value not in {"Nude裸色", "Pink粉红色"}]

    if len(values) >= 3:
        suggested = "混合色系"
        confidence = "高"
    elif len(values) == 2:
        suggested = " / ".join(values)
        confidence = "需复核"
    else:
        suggested = values[0]
        confidence = "高"
    return suggested, "；".join(signal for _, signal in hits), confidence


def infer_compliance(title: str) -> tuple[str, str, str]:
    text = norm(title)
    if re.search(r"\bhema\s*[- ]?free\b|\bno\s+hema\b|\bwithout\s+hema\b|\bnon\s+hema\b", text):
        return "无HEMA / TPO缺失", "HEMA free / no HEMA / without HEMA", "高"
    return "", "", ""


def infer_bottle(title: str) -> tuple[str, str, str]:
    text = norm(title)
    if re.search(r"\bone\s+colou?r\s+one\s+(?:print|impression)\b|\bone\s+bottle\s+one\s+colou?r\b", text):
        return "一色一印", "one color one print / one bottle one color", "需复核"
    return "", "", ""


def latest_missing_file() -> Path:
    candidates = glob.glob(str(EXPORT_DIR / f"color_gel_attribute_missing_asin_detail_{AS_OF_MONTH}*.csv"))
    if not candidates:
        raise FileNotFoundError(f"No missing detail CSV found for {AS_OF_MONTH}")
    return Path(max(candidates, key=os.path.getmtime))


def build_rows(base_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with base_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        source_cols = reader.fieldnames or []
        output_rows: list[dict[str, str]] = []
        for row in reader:
            title = row.get("标题", "")
            seg, seg_signal, seg_conf = infer_segment(title)
            count_std, count_raw, count_signal, count_conf = infer_count(title)
            color, color_signal, color_conf = infer_color(title)
            comp, comp_signal, comp_conf = infer_compliance(title)
            bottle, bottle_signal, bottle_conf = infer_bottle(title)
            missing_std = row.get("缺损标准字段名", "")

            inferred_fields: list[str] = []
            if "s04_segment_name" in missing_std and seg:
                inferred_fields.append("胶体类型")
            if "s05_color_count_standard" in missing_std and (count_std or count_raw):
                inferred_fields.append("颜色支数")
            if "s05_color_family_standard" in missing_std and color:
                inferred_fields.append("颜色族")
            if "s05_compliance_standard" in missing_std and comp:
                inferred_fields.append("HEMA状态")
            if "s05_bottle_craft_standard" in missing_std and bottle:
                inferred_fields.append("瓶身工艺")

            if not inferred_fields:
                conclusion = "标题暂不可补"
            else:
                missing_count = int(float(row.get("缺损字段数") or 0))
                conclusion = "标题可完全预填" if len(inferred_fields) >= missing_count else "标题可部分预填"

            output_row = dict(row)
            output_row.update(
                {
                    "标题可提炼字段": "、".join(inferred_fields),
                    "标题提炼结论": conclusion,
                    "标题推断胶体类型": seg,
                    "胶体类型命中词": seg_signal,
                    "胶体类型置信度": seg_conf,
                    "标题推断颜色支数_标准枚举": count_std,
                    "标题推断颜色支数_原始值": count_raw,
                    "颜色支数命中词": count_signal,
                    "颜色支数置信度": count_conf,
                    "标题推断颜色族": color,
                    "颜色族命中词": color_signal,
                    "颜色族置信度": color_conf,
                    "标题推断HEMA状态": comp,
                    "HEMA命中词": comp_signal,
                    "HEMA置信度": comp_conf,
                    "标题推断瓶身工艺": bottle,
                    "瓶身工艺命中词": bottle_signal,
                    "瓶身工艺置信度": bottle_conf,
                    "标题提炼备注": "仅作预填候选，需业务确认后回填数据库",
                }
            )
            output_rows.append(output_row)
    return source_cols, output_rows


def write_csv(columns: list[str], rows: list[dict[str, str]], output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(source_columns: list[str], columns: list[str], rows: list[dict[str, str]], output_path: Path, input_path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "title_inference"
    worksheet.append(columns)
    for row in rows:
        worksheet.append([row.get(column, "") for column in columns])

    header_fill = PatternFill("solid", fgColor="FCE4EC")
    inference_fill = PatternFill("solid", fgColor="E8F5E9")
    thin = Side(style="thin", color="E5C9D4")
    border = Border(bottom=thin)
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="24364B")
        cell.fill = inference_fill if cell.column > len(source_columns) else header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    fixed_widths = {
        "A": 12,
        "B": 14,
        "C": 16,
        "D": 16,
        "E": 8,
        "F": 12,
        "G": 10,
        "H": 10,
        "I": 36,
        "J": 10,
        "K": 38,
        "L": 16,
        "M": 18,
        "N": 16,
        "O": 16,
        "P": 16,
        "Q": 16,
        "R": 16,
        "S": 16,
        "T": 16,
        "U": 18,
        "V": 90,
        "W": 28,
        "X": 28,
        "Y": 28,
    }
    for index, _ in enumerate(columns, start=1):
        letter = get_column_letter(index)
        if letter in fixed_widths:
            worksheet.column_dimensions[letter].width = fixed_widths[letter]
        elif index > len(source_columns):
            worksheet.column_dimensions[letter].width = 22
        else:
            worksheet.column_dimensions[letter].width = 16

    for row_cells in worksheet.iter_rows(min_row=2):
        for cell in row_cells:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = border

    summary = workbook.create_sheet("summary")
    summary.append(["口径", "数值"])
    total = len(rows)
    any_prefill = sum(1 for row in rows if row["标题可提炼字段"])
    full_prefill = sum(1 for row in rows if row["标题提炼结论"] == "标题可完全预填")
    partial_prefill = sum(1 for row in rows if row["标题提炼结论"] == "标题可部分预填")
    summary_rows = [
        ("补标ASIN总数", total),
        ("标题可预填任一字段ASIN数", any_prefill),
        ("标题可预填任一字段占比", f"{any_prefill / total:.2%}" if total else ""),
        ("标题可完全预填ASIN数", full_prefill),
        ("标题可完全预填占比", f"{full_prefill / total:.2%}" if total else ""),
        ("标题可部分预填ASIN数", partial_prefill),
        ("输入文件", str(input_path)),
    ]
    for item in summary_rows:
        summary.append(list(item))
    for cell in summary[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
    summary.column_dimensions["A"].width = 30
    summary.column_dimensions["B"].width = 90

    workbook.save(output_path)


def main() -> None:
    base_path = latest_missing_file()
    source_columns, rows = build_rows(base_path)
    inference_columns = [
        "标题可提炼字段",
        "标题提炼结论",
        "标题推断胶体类型",
        "胶体类型命中词",
        "胶体类型置信度",
        "标题推断颜色支数_标准枚举",
        "标题推断颜色支数_原始值",
        "颜色支数命中词",
        "颜色支数置信度",
        "标题推断颜色族",
        "颜色族命中词",
        "颜色族置信度",
        "标题推断HEMA状态",
        "HEMA命中词",
        "HEMA置信度",
        "标题推断瓶身工艺",
        "瓶身工艺命中词",
        "瓶身工艺置信度",
        "标题提炼备注",
    ]
    columns = source_columns + inference_columns
    csv_path = EXPORT_DIR / f"color_gel_title_inference_readable_{AS_OF_MONTH}.csv"
    xlsx_path = EXPORT_DIR / f"color_gel_title_inference_readable_{AS_OF_MONTH}.xlsx"
    write_csv(columns, rows, csv_path)
    write_xlsx(source_columns, columns, rows, xlsx_path, base_path)
    print(f"input={base_path}")
    print(f"rows={len(rows)}")
    print(f"csv={csv_path}")
    print(f"xlsx={xlsx_path}")


if __name__ == "__main__":
    main()
