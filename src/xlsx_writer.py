"""
Zero-dependency OpenXML (.xlsx) Workbook Writer
===============================================
Produces genuine, formatted Microsoft Excel .xlsx files using only Python stdlib
(zipfile + xml.sax.saxutils). Supports multiple sheets, custom fonts, fills,
borders, currency/percent/integer formats, freeze panes, auto-filters, merged
title banners, live Excel formulas, and conditional status styling.
"""

from __future__ import annotations

import datetime as dt
import math
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape


def col_letter(idx_1based: int) -> str:
    """Convert 1-based column index to Excel column letters (e.g. 1 -> A, 27 -> AA)."""
    res = []
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res.append(chr(65 + rem))
    return "".join(reversed(res))


# Style ID mapping (matches _build_styles_xml below)
STYLE_DEFAULT = 0
STYLE_TITLE = 1
STYLE_SUBTITLE = 2
STYLE_HEADER = 3
STYLE_TEXT = 4
STYLE_TEXT_ALT = 5
STYLE_INT = 6
STYLE_INT_ALT = 7
STYLE_GBP = 8
STYLE_GBP_ALT = 9
STYLE_GBP_DEC = 10
STYLE_GBP_DEC_ALT = 11
STYLE_PCT = 12
STYLE_PCT_ALT = 13
STYLE_TOTAL_TEXT = 14
STYLE_TOTAL_INT = 15
STYLE_TOTAL_GBP = 16
STYLE_TOTAL_PCT = 17
STYLE_BADGE_GREEN = 18
STYLE_BADGE_AMBER = 19
STYLE_BADGE_RED = 20
STYLE_NOTICE = 21
STYLE_KPI_LABEL = 22
STYLE_KPI_GBP = 23
STYLE_KPI_PCT = 24
STYLE_KPI_INT = 25
STYLE_SECTION = 26


def _build_styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="5">
    <numFmt numFmtId="164" formatCode="#,##0"/>
    <numFmt numFmtId="165" formatCode="&quot;£&quot;#,##0;(&quot;£&quot;#,##0);&quot;-&quot;"/>
    <numFmt numFmtId="166" formatCode="&quot;£&quot;#,##0.00;(&quot;£&quot;#,##0.00);&quot;-&quot;"/>
    <numFmt numFmtId="167" formatCode="0.0%"/>
    <numFmt numFmtId="168" formatCode="0.00"/>
  </numFmts>
  <fonts count="10">
    <font><sz val="10"/><color rgb="FF1E293B"/><name val="Calibri"/></font>
    <font><b/><sz val="15"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><i/><sz val="9.5"/><color rgb="FFE2E8F0"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF0F172A"/><name val="Calibri"/></font>
    <font><b/><sz val="9.5"/><color rgb="FF166534"/><name val="Calibri"/></font>
    <font><b/><sz val="9.5"/><color rgb="FF92400E"/><name val="Calibri"/></font>
    <font><b/><sz val="9.5"/><color rgb="FF991B1B"/><name val="Calibri"/></font>
    <font><b/><sz val="13"/><color rgb="FF0F2942"/><name val="Calibri"/></font>
    <font><b/><sz val="9.5"/><color rgb="FF475569"/><name val="Calibri"/></font>
  </fonts>
  <fills count="10">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF0F2942"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E4976"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE2E8F0"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFDCFCE7"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEE2E2"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEFF6FF"/></patternFill></fill>
  </fills>
  <borders count="4">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFCBD5E1"/></left>
      <right style="thin"><color rgb="FFCBD5E1"/></right>
      <top style="thin"><color rgb="FFCBD5E1"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left/><right/>
      <top style="thin"><color rgb="FF0F2942"/></top>
      <bottom style="medium"><color rgb="FF0F2942"/></bottom>
      <diagonal/>
    </border>
    <border>
      <left style="medium"><color rgb="FF1E4976"/></left>
      <right style="thin"><color rgb="FFCBD5E1"/></right>
      <top style="thin"><color rgb="FFCBD5E1"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="27">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" indent="1"/></xf>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" indent="1"/></xf>
    <xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="167" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="167" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="5" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="164" fontId="4" fillId="5" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="4" fillId="5" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="167" fontId="4" fillId="5" borderId="2" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="5" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="6" fillId="7" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="7" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="6" fillId="7" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="9" fillId="9" borderId="3" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="165" fontId="8" fillId="9" borderId="3" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="167" fontId="8" fillId="9" borderId="3" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="164" fontId="8" fillId="9" borderId="3" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="9" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" indent="1"/></xf>
  </cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


class WorksheetBuilder:
    def __init__(self, name: str) -> None:
        # Excel sheet name max 31 chars, no []:*?/\
        clean = "".join(ch for ch in name if ch not in "[]:*?/\\")[:31]
        self.name = clean or "Sheet"
        self.rows: Dict[int, Dict[int, Tuple[Any, int, bool]]] = {}  # row -> col -> (val, style, is_formula)
        self.row_heights: Dict[int, float] = {}
        self.col_widths: Dict[int, float] = {}
        self.merges: List[Tuple[int, int, int, int]] = []  # (r1, c1, r2, c2) 1-based
        self.freeze_row: Optional[int] = None
        self.auto_filter_ref: Optional[str] = None
        self.show_gridlines: bool = True

    def set_cell(self, row: int, col: int, value: Any, style: int = STYLE_DEFAULT, is_formula: bool = False) -> None:
        self.rows.setdefault(row, {})[col] = (value, style, is_formula)

    def merge(self, r1: int, c1: int, r2: int, c2: int) -> None:
        self.merges.append((r1, c1, r2, c2))

    def set_row_height(self, row: int, height: float) -> None:
        self.row_heights[row] = height

    def set_col_width(self, col: int, width: float) -> None:
        self.col_widths[col] = max(self.col_widths.get(col, 0), width)

    def add_banner(self, title: str, subtitle: str, n_cols: int, notice: Optional[str] = None) -> int:
        end_col = max(n_cols, 4)
        self.set_cell(1, 1, title, STYLE_TITLE)
        for c in range(2, end_col + 1):
            self.set_cell(1, c, "", STYLE_TITLE)
        self.merge(1, 1, 1, end_col)
        self.set_row_height(1, 28)

        self.set_cell(2, 1, subtitle, STYLE_SUBTITLE)
        for c in range(2, end_col + 1):
            self.set_cell(2, c, "", STYLE_SUBTITLE)
        self.merge(2, 1, 2, end_col)
        self.set_row_height(2, 19)

        if notice:
            self.set_cell(3, 1, notice, STYLE_NOTICE)
            for c in range(2, end_col + 1):
                self.set_cell(3, c, "", STYLE_NOTICE)
            self.merge(3, 1, 3, end_col)
            self.set_row_height(3, 21)
            return 5
        return 4

    def add_table(
        self,
        start_row: int,
        headers: Sequence[str],
        data_rows: Sequence[Sequence[Any]],
        col_formats: Optional[Sequence[str]] = None,
        start_col: int = 1,
        total_row: Optional[Sequence[Tuple[Any, bool]]] = None,
        status_col_indices: Optional[Dict[int, Dict[str, int]]] = None,
        enable_filter: bool = False,
        freeze_header: bool = False,
    ) -> int:
        """
        col_formats: list of 'text' | 'int' | 'gbp' | 'gbp_dec' | 'pct'
        total_row: optional list of (val_or_formula, is_formula)
        status_col_indices: {0based_col_idx: {substring: style_id}}
        Returns next empty row index.
        """
        n_cols = len(headers)
        fmts = list(col_formats) if col_formats else ["text"] * n_cols

        # Header row
        self.set_row_height(start_row, 24)
        for i, h in enumerate(headers):
            c = start_col + i
            self.set_cell(start_row, c, h, STYLE_HEADER)
            self.set_col_width(c, max(11, min(36, len(str(h)) + 4)))

        r = start_row + 1
        for row_idx, vals in enumerate(data_rows):
            alt = (row_idx % 2 == 1)
            self.set_row_height(r, 18.5)
            for i, v in enumerate(vals):
                c = start_col + i
                fmt = fmts[i] if i < len(fmts) else "text"
                style = {
                    "text": STYLE_TEXT_ALT if alt else STYLE_TEXT,
                    "int": STYLE_INT_ALT if alt else STYLE_INT,
                    "gbp": STYLE_GBP_ALT if alt else STYLE_GBP,
                    "gbp_dec": STYLE_GBP_DEC_ALT if alt else STYLE_GBP_DEC,
                    "pct": STYLE_PCT_ALT if alt else STYLE_PCT,
                }.get(fmt, STYLE_TEXT)
                if status_col_indices and i in status_col_indices and isinstance(v, str):
                    for key, s_id in status_col_indices[i].items():
                        if key.lower() in v.lower():
                            style = s_id
                            break
                self.set_cell(r, c, v, style)
                # Track reasonable column width
                s_len = len(str(v)) if v is not None else 0
                if fmt in ("gbp", "gbp_dec"):
                    est = max(13, min(20, s_len + 4))
                elif fmt == "pct":
                    est = 11
                elif fmt == "int":
                    est = max(10, s_len + 3)
                else:
                    est = min(40, s_len + 3)
                self.set_col_width(c, est)
            r += 1

        if enable_filter and data_rows:
            self.auto_filter_ref = f"{col_letter(start_col)}{start_row}:{col_letter(start_col + n_cols - 1)}{r - 1}"
        if freeze_header:
            self.freeze_row = start_row

        if total_row is not None:
            self.set_row_height(r, 21)
            for i, (val, is_f) in enumerate(total_row):
                c = start_col + i
                fmt = fmts[i] if i < len(fmts) else "text"
                style = {
                    "text": STYLE_TOTAL_TEXT,
                    "int": STYLE_TOTAL_INT,
                    "gbp": STYLE_TOTAL_GBP,
                    "gbp_dec": STYLE_TOTAL_GBP,
                    "pct": STYLE_TOTAL_PCT,
                }.get(fmt, STYLE_TOTAL_TEXT)
                self.set_cell(r, c, val, style, is_formula=is_f)
            r += 1

        return r

    def to_xml(self) -> str:
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
        ]
        # sheetViews
        parts.append("<sheetViews><sheetView workbookViewId=\"0\" showGridLines=\"{}\">".format("1" if self.show_gridlines else "0"))
        if self.freeze_row:
            parts.append(
                f'<pane ySplit="{self.freeze_row}" topLeftCell="A{self.freeze_row + 1}" '
                f'activePane="bottomLeft" state="frozen"/>'
            )
        parts.append("</sheetView></sheetViews>")
        parts.append('<sheetFormatPr defaultRowHeight="17"/>')

        if self.col_widths:
            parts.append("<cols>")
            for c_idx in sorted(self.col_widths):
                w = round(max(8.0, min(48.0, self.col_widths[c_idx])), 1)
                parts.append(f'<col min="{c_idx}" max="{c_idx}" width="{w}" customWidth="1"/>')
            parts.append("</cols>")

        parts.append("<sheetData>")
        for r_idx in sorted(self.rows):
            ht = self.row_heights.get(r_idx)
            ht_attr = f' ht="{ht}" customHeight="1"' if ht else ""
            parts.append(f'<row r="{r_idx}"{ht_attr}>')
            row_map = self.rows[r_idx]
            for c_idx in sorted(row_map):
                val, style, is_formula = row_map[c_idx]
                ref = f"{col_letter(c_idx)}{r_idx}"
                if is_formula:
                    parts.append(f'<c r="{ref}" s="{style}"><f>{escape(str(val))}</f></c>')
                elif val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
                    parts.append(f'<c r="{ref}" s="{style}"/>')
                elif isinstance(val, bool):
                    parts.append(f'<c r="{ref}" s="{style}" t="b"><v>{1 if val else 0}</v></c>')
                elif isinstance(val, (int, float)):
                    parts.append(f'<c r="{ref}" s="{style}"><v>{val}</v></c>')
                elif isinstance(val, (dt.date, dt.datetime)):
                    parts.append(
                        f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{escape(val.strftime("%Y-%m-%d"))}</t></is></c>'
                    )
                else:
                    txt = escape(str(val))
                    parts.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{txt}</t></is></c>')
            parts.append("</row>")
        parts.append("</sheetData>")

        if self.auto_filter_ref:
            parts.append(f'<autoFilter ref="{self.auto_filter_ref}"/>')

        if self.merges:
            parts.append(f'<mergeCells count="{len(self.merges)}">')
            for r1, c1, r2, c2 in self.merges:
                parts.append(f'<mergeCell ref="{col_letter(c1)}{r1}:{col_letter(c2)}{r2}"/>')
            parts.append("</mergeCells>")

        parts.append('<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>')
        parts.append("</worksheet>")
        return "".join(parts)


class WorkbookBuilder:
    def __init__(self) -> None:
        self.sheets: List[WorksheetBuilder] = []

    def add_sheet(self, name: str) -> WorksheetBuilder:
        ws = WorksheetBuilder(name)
        self.sheets.append(ws)
        return ws

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        n = len(self.sheets)

        content_types = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
        ]
        for i in range(1, n + 1):
            content_types.append(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
        content_types.append("</Types>")

        root_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        )

        wb_xml = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
            "<sheets>",
        ]
        wb_rels = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
        ]
        for i, ws in enumerate(self.sheets, start=1):
            wb_xml.append(f'<sheet name="{escape(ws.name)}" sheetId="{i}" r:id="rId{i}"/>')
            wb_rels.append(
                f'<Relationship Id="rId{i}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{i}.xml"/>'
            )
        wb_xml.append("</sheets></workbook>")
        wb_rels.append(
            f'<Relationship Id="rId{n + 1}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>"
        )

        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", "".join(content_types))
            zf.writestr("_rels/.rels", root_rels)
            zf.writestr("xl/workbook.xml", "".join(wb_xml))
            zf.writestr("xl/_rels/workbook.xml.rels", "".join(wb_rels))
            zf.writestr("xl/styles.xml", _build_styles_xml())
            for i, ws in enumerate(self.sheets, start=1):
                zf.writestr(f"xl/worksheets/sheet{i}.xml", ws.to_xml())
