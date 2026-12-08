# -*- coding: utf-8 -*-
"""عارض xlsx وpptx والنص: يُختبر من XML الملف نفسه، بلا قاعدة بيانات ولا خادم."""
import io, os, re, unittest, zipfile
from pathlib import Path
from urllib.parse import quote


def _load():
    import sys, types
    if "fastapi" not in sys.modules:
        fa = types.ModuleType("fastapi"); fr = types.ModuleType("fastapi.responses")
        class _JR:
            def __init__(self, status_code=200, content=None): self.status_code = status_code; self.content = content
        fr.JSONResponse = _JR; fa.responses = fr
        sys.modules["fastapi"] = fa; sys.modules["fastapi.responses"] = fr
    class _App:
        def get(self, *a, **k): return lambda f: f
        post = get
    class _HTTP(Exception): pass
    ns = dict(io=io, os=os, re=re, zipfile=zipfile, quote=quote, app=_App(), HTTPException=_HTTP,
              StreamingResponse=object,
              _W_NS="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}")
    exec((Path(__file__).parent / "jias_parts" / "p19_document_viewer.py").read_text(encoding="utf-8"), ns)
    return ns


def _xlsx() -> bytes:
    ct = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
    wb = ('<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
          '<sheets><sheet name="ورقة" sheetId="1" r:id="rId1"/></sheets></workbook>')
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
    sst = ('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
           '<si><t>الاسم</t></si><si><t>أحمد</t></si></sst>')
    styles = ('<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cellXfs>'
              '<xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="10"/></cellXfs></styleSheet>')
    sheet = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
             '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
             '<row r="2"><c r="A2" s="1"><v>46023</v></c><c r="B2" s="2"><v>0.255</v></c><c r="C2"><v>7</v></c></row>'
             '</sheetData></worksheet>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", ct); z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", rels); z.writestr("xl/sharedStrings.xml", sst)
        z.writestr("xl/styles.xml", styles); z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


class ViewerFormats(unittest.TestCase):
    def test_xlsx_cells_dates_percent(self):
        ns = _load()
        html = ns["_xlsx_html"](_xlsx(), {})
        for expected in ("الاسم", "أحمد", "2026-01-01", "25.50%", ">7<"):
            self.assertIn(expected, html)

    def test_text_file_encodings(self):
        ns = _load()
        self.assertIn("سطر", ns["_text_file_html"]("سطر".encode("utf-8")))
        self.assertIn("سطر", ns["_text_file_html"]("سطر".encode("cp1256")))
        self.assertEqual(ns["_text_file_html"](b"  \n"), "")

    def test_damaged_office_is_a_clear_message_not_a_crash(self):
        ns = _load()
        response = ns["_office_view_response"](1, "x.xlsx", "sheet", b"not a zip", False)
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
