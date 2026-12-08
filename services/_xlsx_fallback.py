"""Pure-Python stdlib fallback for reading/writing minimal .xlsx files when openpyxl is unavailable."""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape


_CELL_REF_RE = re.compile(r"^([A-Z]+)(\d+)$")


def _col_letter(idx_1based: int) -> str:
    letters: list[str] = []
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def _col_index(col: str) -> int:
    idx = 0
    for ch in col:
        idx = idx * 26 + (ord(ch) - 64)
    return idx - 1


def _sheet_xml(rows: list[list[Any]], rtl: bool = False) -> str:
    view_attr = ' rightToLeft="1"' if rtl else ""
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        f'<sheetViews><sheetView workbookViewId="0"{view_attr}/></sheetViews>',
        "<sheetData>",
    ]
    for r_idx, row in enumerate(rows, start=1):
        if not row:
            continue
        cells_xml: list[str] = []
        for c_idx, val in enumerate(row, start=1):
            if val is None or val == "":
                continue
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(val, bool):
                cells_xml.append(f'<c r="{ref}" t="b"><v>{1 if val else 0}</v></c>')
            elif isinstance(val, (int, float)):
                cells_xml.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                text = escape(str(val))
                cells_xml.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        if cells_xml:
            lines.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')
    lines.append("</sheetData></worksheet>")
    return "".join(lines)


def write_xlsx(target: str | Path | io.BytesIO, sheets: list[dict[str, Any]]) -> None:
    """Write a valid OOXML .xlsx workbook to a path or BytesIO buffer."""
    if not sheets:
        sheets = [{"title": "Sheet1", "rows": [], "rtl": False}]

    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    wb_sheets: list[str] = []
    wb_rels: list[str] = []

    for i, sh in enumerate(sheets, start=1):
        title = escape(str(sh.get("title") or f"Sheet{i}")[:31])
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        wb_sheets.append(f'<sheet name="{title}" sheetId="{i}" r:id="rId{i}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
        )

    content_types.append("</Types>")
    wb_rels.append(
        f'<Relationship Id="rId{len(sheets) + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{"".join(wb_sheets)}</sheets>'
        "</workbook>"
    )
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{"".join(wb_rels)}'
        "</Relationships>"
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
        "</styleSheet>"
    )

    if not isinstance(target, io.BytesIO):
        Path(target).parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "".join(content_types))
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        for i, sh in enumerate(sheets, start=1):
            zf.writestr(
                f"xl/worksheets/sheet{i}.xml",
                _sheet_xml(sh.get("rows") or [], bool(sh.get("rtl"))),
            )


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def read_xlsx_rows(path: str | Path) -> list[list[Any]]:
    """Read rows from the first worksheet of an .xlsx file without openpyxl."""
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root:
                if _strip_ns(si.tag) != "si":
                    continue
                parts = [el.text or "" for el in si.iter() if _strip_ns(el.tag) == "t"]
                shared_strings.append("".join(parts))

        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in names:
            candidates = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            if not candidates:
                return []
            sheet_name = candidates[0]

        ws_root = ET.fromstring(zf.read(sheet_name))
        rows_out: list[list[Any]] = []
        for row_el in ws_root.iter():
            if _strip_ns(row_el.tag) != "row":
                continue
            row_map: dict[int, Any] = {}
            max_col = -1
            for c_el in row_el:
                if _strip_ns(c_el.tag) != "c":
                    continue
                ref = c_el.attrib.get("r", "")
                m = _CELL_REF_RE.match(ref)
                c_idx = _col_index(m.group(1)) if m else (max_col + 1)
                max_col = max(max_col, c_idx)
                ctype = c_el.attrib.get("t", "")
                val: Any = None
                if ctype == "inlineStr":
                    val = "".join(el.text or "" for el in c_el.iter() if _strip_ns(el.tag) == "t")
                else:
                    v_el = next((ch for ch in c_el if _strip_ns(ch.tag) == "v"), None)
                    if v_el is not None and v_el.text is not None:
                        raw = v_el.text
                        if ctype == "s":
                            try:
                                val = shared_strings[int(raw)]
                            except (ValueError, IndexError):
                                val = raw
                        elif ctype == "b":
                            val = raw == "1"
                        elif ctype in ("str", "e"):
                            val = raw
                        else:
                            try:
                                num = float(raw)
                                val = int(num) if num.is_integer() else num
                            except ValueError:
                                val = raw
                row_map[c_idx] = val
            if max_col >= 0:
                rows_out.append([row_map.get(i) for i in range(max_col + 1)])
        return rows_out
