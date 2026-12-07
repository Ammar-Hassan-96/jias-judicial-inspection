# -*- coding: utf-8 -*-
"""اختبار قراءة Excel و PowerPoint بالمعيار وحده: لا حزم إضافية ولا ملفات جاهزة.

الحالات المطلوبة: خلايا مدموجة، أرقام مخزّنة كنص، ورقة عربية من اليمين لليسار.
"""
import io
import unittest
import zipfile

import office_text


def _xlsx(sheet_xml, shared=None, sheet_name="ورقة1", rtl=True):
    """يبني ملف xlsx صغيرًا في الذاكرة بالمعيار وحده."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml",
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                   ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets><sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>' % sheet_name)
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"'
                   ' Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"/>'
                   '</Relationships>')
        if shared is not None:
            items = "".join("<si><t>%s</t></si>" % s for s in shared)
            z.writestr("xl/sharedStrings.xml",
                       '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">%s</sst>' % items)
        z.writestr("xl/worksheets/sheet1.xml",
                   '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<sheetViews><sheetView rightToLeft="%d"/></sheetViews><sheetData>%s</sheetData></worksheet>'
                   % (1 if rtl else 0, sheet_xml))
    return buf.getvalue()


class OfficeTextTest(unittest.TestCase):
    def test_numbers_stored_as_text_are_not_lost(self):
        """رقم مخزّن كنص (t="str") كان يسقط لأن القارئ كان يقرأ الأرقام وحدها."""
        sheet = ('<row r="1"><c r="A1" t="str"><v>12000</v></c>'
                 '<c r="B1"><v>٤٥</v></c></row>')
        text = office_text.xlsx_text(_xlsx(sheet))
        self.assertIn("12000", text)
        self.assertIn("45", text, "الأرقام العربية الهندية تُوحَّد إلى ASCII")

    def test_merged_cells_keep_the_row_on_one_line(self):
        """الخلية المدموجة تُقرأ مرة واحدة في موضعها، والصف يبقى صفًا واحدًا."""
        sheet = ('<row r="1"><c r="A1" t="inlineStr"><is><t>بيان الإنجاز</t></is></c></row>'
                 '<row r="2"><c r="A2" t="inlineStr"><is><t>الدائرة</t></is></c>'
                 '<c r="B2" t="inlineStr"><is><t>عدد القضايا</t></is></c></row>'
                 '<row r="3"><c r="A3" t="inlineStr"><is><t>الأولى</t></is></c>'
                 '<c r="B3"><v>45</v></c></row>')
        text = office_text.xlsx_text(_xlsx(sheet))
        lines = [ln for ln in text.splitlines() if ln.strip()]
        row = [ln for ln in lines if "الأولى" in ln][0]
        self.assertIn("45", row, "الرقم يبقى في صف اسمه لا في سطر منفصل")
        self.assertIn("|", row, "الجدول يخرج كجدول لا كنص مرمي")

    def test_rtl_arabic_sheet_keeps_column_order(self):
        """ورقة عربية: العمود الأول يبقى أولًا في السطر، والترتيب لا ينقلب."""
        shared = ["اسم الدائرة", "عدد الأحكام", "الأولى", "٣٩"]
        sheet = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                 '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row>')
        text = office_text.xlsx_text(_xlsx(sheet, shared=shared))
        first = [ln for ln in text.splitlines() if "الأولى" in ln][0]
        self.assertLess(first.index("الأولى"), first.index("39"),
                        "اسم الدائرة قبل رقمه في السطر")

    def test_pptx_slides_come_in_order(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("ppt/presentation.xml",
                       '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
                       ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                       '<p:sldIdLst><p:sldId id="256" r:id="rId2"/><p:sldId id="257" r:id="rId3"/></p:sldIdLst>'
                       '</p:presentation>')
            z.writestr("ppt/_rels/presentation.xml.rels",
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId2" Target="slides/slide2.xml" Type="slide"/>'
                       '<Relationship Id="rId3" Target="slides/slide1.xml" Type="slide"/></Relationships>')
            for name, body in (("slide1.xml", "الشريحة الأولى"), ("slide2.xml", "الشريحة الثانية")):
                z.writestr("ppt/slides/" + name,
                           '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
                           ' xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
                           '<p:sp><p:txBody><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:txBody></p:sp>'
                           '</p:spTree></p:cSld></p:sld>' % body)
        text = office_text.pptx_text(buf.getvalue())
        self.assertLess(text.index("الشريحة الأولى"), text.index("الشريحة الثانية"),
                        "ترتيب العرض لا ترتيب الملفات داخل الأرشيف")

    def test_unknown_extension_returns_nothing_instead_of_guessing(self):
        """صيغة لا يعرفها القارئ تُرجع فراغًا، فلا يُخترع نص من ملف ثنائي."""
        self.assertEqual(office_text.office_text(b"x", "notes.rtf"), "")


if __name__ == "__main__":
    unittest.main()
