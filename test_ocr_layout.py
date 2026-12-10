# -*- coding: utf-8 -*-
"""اختبار إعادة بناء الجداول والأعمدة من صناديق الكلمات."""
import os, unittest
from PIL import Image, ImageDraw, ImageFont
import pytesseract

import ocr_layout

_HERE = os.path.dirname(os.path.abspath(__file__))
_BUNDLED_TESSDATA = os.path.join(_HERE, "offline_ocr")
# الحزمة العربية تسافر مع البرنامج، فالاختبار يستخدمها بدل مسار شخصي.
TESSDATA = (os.environ.get("JIAS_TEST_TESSDATA")
            or (_BUNDLED_TESSDATA if os.path.isfile(os.path.join(_BUNDLED_TESSDATA, "ara.traineddata"))
                else os.path.expanduser("~/ocr/assets/tessdata")))
NASKH = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"


def _require_ocr(case):
    """الاختبار يحتاج محركًا عربيًا وخطًا عربيًا؛ غيابهما بيئة لا فشل كود."""
    if not os.path.isfile(os.path.join(TESSDATA, "ara.traineddata")):
        case.skipTest("حزمة العربية غير موجودة في " + TESSDATA)
    if not os.path.isfile(NASKH):
        case.skipTest("خط Noto Naskh العربي غير مثبت على هذا الجهاز")


def _font(size):
    return ImageFont.truetype(NASKH, size)


def _boxes_from_tesseract(img):
    data = pytesseract.image_to_data(img, lang="ara", config='--oem 1 --psm 3 --tessdata-dir "%s"' % TESSDATA,
                                     output_type=pytesseract.Output.DICT)
    boxes = []
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if not word or conf < 0:
            continue
        boxes.append({"text": word, "x0": data["left"][i], "x1": data["left"][i] + data["width"][i],
                      "y0": data["top"][i], "y1": data["top"][i] + data["height"][i]})
    return boxes


def _table_page():
    W, H, margin, colw, rh = 1500, 520, 70, 340, 90
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    f = _font(30)
    heads = ["رقم الدائرة", "عدد القضايا", "عدد الأحكام", "نسبة الإنجاز"]
    rows = [["الدائرة الأولى", "٤٥", "٣٩", "٨٦٪"], ["الدائرة الثانية", "٥٢", "٤٠", "٧٦٪"]]
    top, x0 = 120, W - margin
    for i, h in enumerate(heads):
        cx = x0 - (i + 1) * colw
        d.rectangle([cx, top, cx + colw, top + rh], outline=0, width=2)
        w = d.textlength(h, font=f)
        d.text((cx + (colw - w) / 2, top + 20), h, font=f, fill=0, direction="rtl", language="ar")
    for r, row in enumerate(rows):
        y = top + (r + 1) * rh
        for i, c in enumerate(row):
            cx = x0 - (i + 1) * colw
            d.rectangle([cx, y, cx + colw, y + rh], outline=0, width=2)
            w = d.textlength(c, font=f)
            d.text((cx + (colw - w) / 2, y + 20), c, font=f, fill=0, direction="rtl", language="ar")
    return img


def _two_column_page():
    W, H, margin, gutter = 1500, 420, 70, 60
    colw = (W - 2 * margin - gutter) // 2
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    f = _font(28)
    right = ["أسباب تأخر الأعمال بالقلم", "نقص العاملين وتقادم الأجهزة", "وضعف شبكة الاتصال"]
    left = ["توصيات اللجنة", "توفير أجهزة حديثة", "وتدريب العاملين"]
    for ci, lines in enumerate([right, left]):
        cx = W - margin - colw if ci == 0 else margin
        y = margin
        for ln in lines:
            w = d.textlength(ln, font=f)
            d.text((cx + colw - w, y), ln, font=f, fill=0, direction="rtl", language="ar")
            y += 46
    return img


def _gray(img):
    import numpy as np
    return np.array(img)


class LayoutReconstructionTest(unittest.TestCase):
    def test_ruled_table_becomes_a_grid(self):
        _require_ocr(self)
        img = _table_page()
        boxes = _boxes_from_tesseract(img)
        self.assertTrue(boxes, "OCR produced no words; check the Arabic tessdata path")
        blocks = ocr_layout.build_blocks(_gray(img), boxes)
        tables = [b for b in blocks if b["type"] == "table"]
        self.assertEqual(len(tables), 1, "a ruled table must come out as a table, not text")
        grid = tables[0]["rows"]
        self.assertGreaterEqual(len(grid), 3, "header plus two rows")
        self.assertTrue(all(len(r) == 4 for r in grid), "four columns, no merged dump")
        self.assertIn("الدائرة", " ".join(" ".join(r) for r in grid))
        self.assertTrue(ocr_layout.render_markdown(blocks).startswith("|"))

    def test_two_columns_keep_reading_order(self):
        _require_ocr(self)
        img = _two_column_page()
        boxes = _boxes_from_tesseract(img)
        blocks = ocr_layout.build_blocks(_gray(img), boxes)
        text_blocks = [b for b in blocks if b["type"] == "text"]
        self.assertEqual(len(text_blocks), 1)
        self.assertGreaterEqual(text_blocks[0]["columns"], 2, "gutter not detected")
        joined = " ".join(text_blocks[0]["lines"])
        self.assertLess(joined.find("أسباب"), joined.find("توصيات"), "right column must come first")

    def test_quality_router_binarises_faded_pages_only(self):
        clean = {"contrast": 0.85, "noise": 1.0, "ink": 0.03, "gradient": 0.01}
        faded = {"contrast": 0.30, "noise": 1.0, "ink": 0.01, "gradient": 0.02}
        uneven = {"contrast": 0.70, "noise": 1.0, "ink": 0.03, "gradient": 0.22}
        self.assertEqual(ocr_layout.choose_preprocess(clean), "none")
        self.assertEqual(ocr_layout.choose_preprocess(faded), "bin")
        self.assertEqual(ocr_layout.choose_preprocess(uneven), "bin")


if __name__ == "__main__":
    unittest.main()


class GridExplainsPageTest(unittest.TestCase):
    """شبكة تُقرأ طاولة فقط إذا كانت تُفسّر الصفحة؛ الإطار الزخرفي ليس جدولًا."""

    @staticmethod
    def _boxes(count, inside):
        boxes = []
        for i in range(inside):
            boxes.append({"x0": 200 + i, "y0": 200 + i, "x1": 260 + i, "y1": 220 + i})
        for i in range(count - inside):
            boxes.append({"x0": 30, "y0": 30 + i, "x1": 90, "y1": 50 + i})
        return boxes

    def test_real_table_passes(self):
        xs = [100, 400, 700, 1000]
        ys = [150, 300, 450, 600, 750]
        self.assertTrue(ocr_layout.grid_explains_page(self._boxes(20, 18), xs, ys))

    def test_decorative_frame_rejected(self):
        xs = [100, 400, 700, 1000]
        ys = [150, 300, 450, 600, 750]
        # إطار يضم ثلاث كلمات من عشرين: بقية الصفحة خارج الشبكة
        self.assertFalse(ocr_layout.grid_explains_page(self._boxes(20, 3), xs, ys))

    def test_two_row_band_rejected(self):
        xs = [100, 400, 700]
        ys = [150, 300, 450]          # دورتان: تُقرأ نصًا لا طاولة
        self.assertFalse(ocr_layout.grid_explains_page(self._boxes(20, 20), xs, ys))

    def test_no_boxes_rejected(self):
        self.assertFalse(ocr_layout.grid_explains_page([], [100, 400, 700], [1, 2, 3, 4]))

    def test_build_blocks_falls_back_to_text(self):
        img = Image.new("L", (1000, 1400), 255)
        draw = ImageDraw.Draw(img)
        draw.rectangle([100, 150, 1000, 750], outline=0, width=3)   # إطار فقط
        boxes = [{"x0": 30, "y0": 900 + i * 30, "x1": 90, "y1": 920 + i * 30, "text": "كلمة"}
                 for i in range(8)]
        blocks = ocr_layout.build_blocks(img, boxes)
        self.assertEqual([b["type"] for b in blocks], ["text"])
