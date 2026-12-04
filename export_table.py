#!/usr/bin/env python3
"""Export the public RMU rules Q&A table; uses only the Python standard library."""
import argparse
import csv
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

SOURCE = "https://qingflow.com/appView/g79clgn1kk02/shareView/g79clh9dkk02"
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def fetch_pages(source=SOURCE):
    parsed = urlparse(source)
    match = re.fullmatch(r'/appView/[^/]+/shareView/([^/]+)/?', parsed.path)
    if parsed.scheme != 'https' or parsed.netloc != 'qingflow.com' or not match:
        raise ValueError('Expected an HTTPS qingflow.com shared view URL')
    view = match.group(1)
    pages = []
    seen = set()
    while True:
        body = {"filter": {"pageNum": len(pages) + 1, "pageSize": 50,
                           "type": 8, "queryKey": None, "sorts": []}}
        request = Request(
            f"https://qingflow.com/api/view/{view}/apply/filter",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "qfVersion": "mysql",
                     "Referer": source})
        with urlopen(request, timeout=30) as response:
            page = json.load(response)
        if page.get("code") != 0:
            raise RuntimeError(f"Request failed: {page.get('message', page)}")
        data = page["data"]
        ids = [row["applyId"] for row in data["list"]]
        if len(set(ids)) != len(ids) or seen.intersection(ids):
            raise RuntimeError("Duplicate records; retry after the table stops changing")
        seen.update(ids)
        pages.append(page)
        if len(seen) >= data["total"]:
            return pages
        if not ids:
            raise RuntimeError("Pagination ended before reaching the reported total")


def table(pages):
    records = [row for page in pages for row in page["data"]["list"]]
    totals = {page["data"]["total"] for page in pages}
    if totals != {len(records)} or len({r["applyId"] for r in records}) != len(records):
        raise ValueError("Row count/uniqueness check failed; export again")
    fields = {}
    for record in records:
        for answer in record["answers"]:
            fields.setdefault(answer["queId"], answer["queTitle"].strip())
    headers = list(fields.values())
    time_headers = [name for name in ('申请时间', '更新时间') if name not in headers]
    rows = []
    for record in records:
        answers = {a["queId"]: a for a in record["answers"]}
        row = []
        for qid in fields:
            answer = answers.get(qid, {})
            values = []
            for value in answer.get("values", []):
                # Preserve attachment URLs, and full multiline question/answer text.
                text = value.get("value") if answer.get("queType") == 13 else value.get("dataValue")
                if text is None:
                    text = value.get("value", "")
                values.append(str(text or ""))
            row.append("\n".join(values))
        for name in time_headers:
            if name == '申请时间':
                value = record.get('applyBaseInfo', {}).get('applyTime') or ''
                row.append(value.replace('T', ' '))
            else:
                value = record.get('lastUpdateTime')
                row.append(datetime.fromtimestamp(int(value) / 1000, ZoneInfo('Asia/Hong_Kong')).strftime('%Y-%m-%d %H:%M:%S') if value else '')
        rows.append(row)
    return headers + time_headers, rows


def column(index):
    result = ""
    while index:
        index, digit = divmod(index - 1, 26)
        result = chr(65 + digit) + result
    return result


def write_xlsx(path, headers, rows):
    def clean(value):
        return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value))

    all_rows = [headers] + rows
    xml_rows = []
    for index, row in enumerate(all_rows, 1):
        cells = ''.join(
            f'<c r="{column(j)}{index}" t="inlineStr" s="{1 if index == 1 else 0}">'
            f'<is><t xml:space="preserve">{clean(value)}</t></is></c>'
            for j, value in enumerate(row, 1))
        xml_rows.append(f'<row r="{index}">{cells}</row>')
    last = f"{column(len(headers))}{len(all_rows)}"
    widths = [10, 10, 25, 20, 30, 30, 80, 35, 80, 35, 23, 23]
    cols = ''.join(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
                   for i, width in enumerate(widths[:len(headers)], 1))
    sheet = (f'<worksheet xmlns="{NS}"><dimension ref="A1:{last}"/>'
             '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" '
             'topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
             f'<cols>{cols}</cols><sheetData>{"".join(xml_rows)}</sheetData>'
             f'<autoFilter ref="A1:{last}"/></worksheet>')
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', '<?xml version="1.0"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>')
        archive.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        archive.writestr('xl/workbook.xml', f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="规则答疑" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        archive.writestr('xl/styles.xml', f'<styleSheet xmlns="{NS}">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
            '<cellXfs count="2"><xf fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
            '<xf fontId="1" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        archive.writestr('xl/worksheets/sheet1.xml', sheet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-json', nargs='+', type=Path, help='Export saved API responses instead of fetching')
    parser.add_argument('--output-dir', type=Path, default=Path(__file__).resolve().parent / 'data')
    parser.add_argument('--source', default=SOURCE, help='Qingflow shared view URL')
    args = parser.parse_args()
    pages = [json.loads(p.read_text()) for p in args.input_json] if args.input_json else fetch_pages(args.source)
    headers, rows = table(pages)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stem = args.output_dir / 'RMU2027规则答疑'
    with stem.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        # Quote every field so multiline content stays inside its cell.
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
        writer.writerow(headers)
        writer.writerows(rows)
    write_xlsx(stem.with_suffix('.xlsx'), headers, rows)
    raw = {'source': args.source, 'exported_at': datetime.now().astimezone().isoformat(), 'pages': pages}
    stem.with_suffix('.json').write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Exported {len(rows)} unique records, {len(headers)} columns to {args.output_dir}')


if __name__ == '__main__':
    main()
