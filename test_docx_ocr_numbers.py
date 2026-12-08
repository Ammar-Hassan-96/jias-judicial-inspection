# -*- coding: utf-8 -*-
"""قراءة صور مستند Word تمرّ بالقراءة الثانية للأرقام كما تمرّ صفحة PDF.

الصورة داخل .docx كانت تُقرأ قراءة واحدة، فتخرج أرقامًا خاطئة: 125 «١7١» و2018
«7018». هذه الاختبارات تحرس أن القراءة الثانية تُجرى على صور Word، وأن ناتجها هو
الذي يصل إلى نص المستند، وأن قواعد الاستبدال نفسها تسري على مسار الصورة.
"""
import os
import tempfile

if os.name != "nt":
    # تشغيل الاختبارات على macOS/Linux يستخدم مفتاح ملف صريح (انظر secure_database.py)
    os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp(prefix="jias_docx_test_"))

import io
import unittest
import zipfile

from PIL import Image

import main
import numeric_audit


def _png() -> bytes:
    """صورة عشوائية صغيرة تتجاوز حد الحجم الذي يقرأ البرنامج ما فوقه من صور Word."""
    import random
    random.seed(7)
    image = Image.new("RGB", (90, 90))
    image.putdata([(random.randrange(256), random.randrange(256), random.randrange(256))
                   for _ in range(90 * 90)])
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _docx_with_image() -> bytes:
    """مستند Word صغير فيه صورة واحدة بلا نص: الحالة التي يُشتكى منها."""
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p/></w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/media/image1.png", _png())
    return buffer.getvalue()


class DocxImageSecondPass(unittest.TestCase):
    def setUp(self):
        self._saved_upload = main.extract_text_from_upload
        self._saved_ocr = main._ocr_image_with_confidence
        self._saved_second = numeric_audit.second_pass_image
        main.extract_text_from_upload = lambda file_bytes, filename: ""

    def tearDown(self):
        main.extract_text_from_upload = self._saved_upload
        main._ocr_image_with_confidence = self._saved_ocr
        numeric_audit.second_pass_image = self._saved_second

    def test_image_text_goes_through_second_pass(self):
        seen = {}

        def fake_ocr(img_bytes, layer=None, page_width_pt=None):
            return "١7١ 7018", {"mean_confidence": 80.0, "word_count": 2,
                                "_digit_boxes": [("١7١", 4, 4, 40, 20), ("7018", 50, 4, 60, 20)]}

        def fake_second(img_bytes, page_no, text, boxes):
            seen["text"] = text
            seen["boxes"] = list(boxes)
            return "١٢٥ ٢٠١٨", [{"id": "p0-n1", "used": "١٢٥"}]

        main._ocr_image_with_confidence = fake_ocr
        numeric_audit.second_pass_image = fake_second
        text = main.extract_text_with_ocr(_docx_with_image(), "scan.docx")
        self.assertEqual(seen.get("text"), "١7١ 7018")
        self.assertEqual(len(seen.get("boxes") or []), 2)
        self.assertIn("١٢٥", text)
        self.assertIn("٢٠١٨", text)
        self.assertNotIn("7018", text)

    def test_second_pass_result_is_what_reaches_the_document(self):
        main._ocr_image_with_confidence = lambda img_bytes, layer=None, page_width_pt=None: (
            "8761", {"mean_confidence": 80.0, "word_count": 1,
                     "_digit_boxes": [("8761", 0, 0, 40, 20)]})
        numeric_audit.second_pass_image = lambda img_bytes, page_no, text, boxes: ("٨٦١", [])
        text = main.extract_text_with_ocr(_docx_with_image(), "scan.docx")
        self.assertIn("٨٦١", text)
        self.assertNotIn("8761", text)


class SecondPassImageRules(unittest.TestCase):
    """قواعد الاستبدال نفسها في مسار الصورة ومسار الصفحة."""

    def setUp(self):
        self._saved = numeric_audit.dr.read_digit_run

    def tearDown(self):
        numeric_audit.dr.read_digit_run = self._saved

    def _run(self, page_text, box_word, second_text, glyphs=3):
        numeric_audit.dr.read_digit_run = lambda crop: {
            "text": second_text, "glyphs": glyphs, "min_margin": 0.9}
        return numeric_audit.second_pass_image(_png(), 0, page_text,
                                               [(box_word, 2, 2, 20, 8)])

    def test_equal_digit_count_is_corrected(self):
        text, items = self._run("٨٧١", "٨٧١", "٨٦١")
        self.assertIn("٨٦١", text)
        self.assertEqual(items[0]["used"], "٨٦١")

    def test_different_digit_count_is_refused(self):
        # 8761 أربعة أرقام و861 ثلاثة: قيمة بعدد أرقام مختلف ليست تصحيحًا
        text, items = self._run("8761", "8761", "٨٦١")
        self.assertIn("8761", text)
        self.assertFalse(items[0]["replaced"])

    def test_repeated_token_is_not_rewritten(self):
        # الكلمة نفسها في موضعين: الاستبدال بالنص يأخذ أول ظهور فيغيّر خانة أخرى
        text, items = self._run("١٠ و ١٠", "١٠", "٣٠")
        self.assertIn("١٠ و ١٠", text)
        self.assertFalse(items[0]["replaced"])


if __name__ == "__main__":
    unittest.main()
