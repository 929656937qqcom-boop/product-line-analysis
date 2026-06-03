import argparse
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font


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
        raise ValueError(f"No JSON in output: {raw[:200]}")
    return json.loads(raw[start:])


def cell_text(value):
    if value is None:
        return ""
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(cell_text(item) for item in value)
    if isinstance(value, dict):
        if "text" in value:
            return str(value.get("text") or "")
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def cell_link(value):
    if isinstance(value, dict) and value.get("link"):
        return value["link"]
    if isinstance(value, list):
        for item in value:
            link = cell_link(item)
            if link:
                return link
    return None


def run_cli(cli_path: str, workspace: Path, args: list[str]):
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
        timeout=90,
    )
    raw = result.stdout + result.stderr
    if result.returncode != 0:
        raise RuntimeError(raw)
    return extract_json(raw)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", required=True)
    parser.add_argument("--spreadsheet-token", required=True)
    parser.add_argument("--sheet-id", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--workspace", default=".")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    info = run_cli(
        args.cli,
        workspace,
        ["sheets", "+info", "--spreadsheet-token", args.spreadsheet_token, "--as", "user"],
    )
    (out_dir / "product_line_tag_sheets_info.raw.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    sheets = info["data"]["sheets"]["sheets"]
    target_sheet = next((sheet for sheet in sheets if sheet["sheet_id"] == args.sheet_id), None)
    if not target_sheet:
        raise ValueError(f"Sheet id not found: {args.sheet_id}")

    manifest_rows = []
    header_rows = []
    for sheet in sheets:
        sheet_id = sheet["sheet_id"]
        title = sheet["title"]
        col_count = int(sheet["grid_properties"]["column_count"])
        row_count = int(sheet["grid_properties"]["row_count"])
        hidden = bool(sheet.get("hidden"))
        last_col = col_name(col_count)
        header = run_cli(
            args.cli,
            workspace,
            [
                "sheets",
                "+read",
                "--spreadsheet-token",
                args.spreadsheet_token,
                "--range",
                f"{sheet_id}!A1:{last_col}1",
                "--as",
                "user",
            ],
        )
        values = header.get("data", {}).get("valueRange", {}).get("values", []) or []
        first_row = values[0] if values else []
        headers = [cell_text(first_row[i]) if i < len(first_row) else "" for i in range(col_count)]
        non_empty_headers = [field for field in headers if field]
        manifest_rows.append(
            {
                "sheet_id": sheet_id,
                "sheet_title": title,
                "hidden": hidden,
                "row_count": row_count,
                "column_count": col_count,
                "non_empty_header_count": len(non_empty_headers),
                "headers": non_empty_headers,
            }
        )
        for index, field in enumerate(headers, start=1):
            if field:
                header_rows.append(
                    {
                        "sheet_title": title,
                        "sheet_id": sheet_id,
                        "column_index": index,
                        "column_letter": col_name(index),
                        "field_name": field,
                        "hidden_sheet": hidden,
                    }
                )

    manifest = {
        "spreadsheet_token": args.spreadsheet_token,
        "spreadsheet_title": info["data"]["spreadsheet"]["spreadsheet"]["title"],
        "target_sheet_id": args.sheet_id,
        "target_sheet_title": target_sheet["title"],
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "sheets": manifest_rows,
    }
    (out_dir / "product_line_tag_sheets_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    headers_df = pd.DataFrame(header_rows)
    headers_df.to_csv(out_dir / "product_line_tag_sheets_headers.csv", index=False, encoding="utf-8-sig")
    headers_df.to_excel(out_dir / "product_line_tag_sheets_headers.xlsx", index=False)

    row_count = int(target_sheet["grid_properties"]["row_count"])
    col_count = int(target_sheet["grid_properties"]["column_count"])
    last_col = col_name(col_count)
    target_raw = run_cli(
        args.cli,
        workspace,
        [
            "sheets",
            "+read",
            "--spreadsheet-token",
            args.spreadsheet_token,
            "--range",
            f"{args.sheet_id}!A1:{last_col}{row_count}",
            "--as",
            "user",
        ],
    )
    (out_dir / f"sheet_{args.sheet_id}.raw.json").write_text(
        json.dumps(target_raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    values = target_raw["data"]["valueRange"].get("values") or []
    rows = []
    links = []
    clean_header = []
    if values:
        header = [cell_text(item) for item in values[0]]
        last = 0
        for index, field in enumerate(header):
            if field:
                last = index + 1
        if last == 0:
            last = len(header)
        header = header[:last]
        seen = {}
        for index, field in enumerate(header, start=1):
            name = field.strip() if field else f"unnamed_{col_name(index)}"
            seen[name] = seen.get(name, 0) + 1
            if seen[name] > 1:
                name = f"{name}_{seen[name]}"
            clean_header.append(name)

        for source_row in values[1:]:
            text_row = [cell_text(source_row[i]) if i < len(source_row) else "" for i in range(last)]
            link_row = [cell_link(source_row[i]) if i < len(source_row) else None for i in range(last)]
            if any(value != "" for value in text_row):
                rows.append(dict(zip(clean_header, text_row)))
                links.append(link_row)

    target_slug = f"{target_sheet['title']}_{args.sheet_id}"
    csv_path = out_dir / f"{target_slug}.csv"
    xlsx_path = out_dir / f"{target_slug}.xlsx"
    data_df = pd.DataFrame(rows, columns=clean_header)
    data_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    data_df.to_excel(xlsx_path, index=False)

    workbook = load_workbook(xlsx_path)
    worksheet = workbook.active
    worksheet.freeze_panes = "A2"
    for cell in worksheet[1]:
        cell.font = Font(bold=True)
    if not data_df.empty:
        for row_index, link_row in enumerate(links, start=2):
            for col_index, link in enumerate(link_row[: len(clean_header)], start=1):
                if link:
                    cell = worksheet.cell(row=row_index, column=col_index)
                    cell.hyperlink = link
                    cell.style = "Hyperlink"
    workbook.save(xlsx_path)

    summary_lines = [
        "# 品线标签汇总表读取摘要",
        "",
        f"- 文档标题：{manifest['spreadsheet_title']}",
        f"- Spreadsheet token：{args.spreadsheet_token}",
        f"- 指定 sheet：{target_sheet['title']} / {args.sheet_id}",
        f"- 导出时间：{manifest['exported_at']}",
        "",
        "## Sheet 清单",
        "",
        "| sheet | sheet_id | 隐藏 | 行数 | 列数 | 表头字段 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for row in manifest_rows:
        fields = " / ".join(row["headers"][:12])
        if len(row["headers"]) > 12:
            fields += " / ..."
        summary_lines.append(
            f"| {row['sheet_title']} | {row['sheet_id']} | {'是' if row['hidden'] else '否'} | {row['row_count']} | {row['column_count']} | {fields} |"
        )
    summary_lines += [
        "",
        f"## {target_sheet['title']} Sheet 字段",
        "",
    ]
    for index, field in enumerate(clean_header, start=1):
        summary_lines.append(f"- {col_name(index)}：{field}")
    summary_lines += [
        "",
        f"## {target_sheet['title']} Sheet 数据概况",
        "",
        f"- 有效数据行：{len(data_df)}",
    ]
    for field in ["品线", "品线细分", "容量", "品牌"]:
        if field in data_df.columns:
            top_values = (
                data_df[field].fillna("").replace("", "未填").value_counts().head(15).to_dict()
            )
            summary_lines.append(
                f"- {field} Top：" + "；".join([f"{key} {value}" for key, value in top_values.items()])
            )
    summary_lines += [
        "",
        "## 输出文件",
        "",
        f"- `{csv_path}`",
        f"- `{xlsx_path}`",
        f"- `{out_dir / 'product_line_tag_sheets_headers.csv'}`",
        f"- `{out_dir / 'product_line_tag_sheets_headers.xlsx'}`",
        f"- `{out_dir / 'product_line_tag_sheets_manifest.json'}`",
    ]
    summary_path = out_dir / "product_line_tag_read_summary.md"
    summary_path.write_text("\n".join(summary_lines), encoding="utf-8")

    print(
        json.dumps(
            {
                "output_dir": str(out_dir),
                "spreadsheet_title": manifest["spreadsheet_title"],
                "target_sheet_title": target_sheet["title"],
                "target_sheet_id": args.sheet_id,
                "target_rows": len(data_df),
                "target_columns": len(clean_header),
                "target_fields": clean_header,
                "sheet_count": len(manifest_rows),
                "files": [
                    str(csv_path),
                    str(xlsx_path),
                    str(summary_path),
                    str(out_dir / "product_line_tag_sheets_headers.xlsx"),
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
