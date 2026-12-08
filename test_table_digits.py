# -*- coding: utf-8 -*-
"""اختبار قارئ أرقام الخلايا: التوحيد، وعلامة النسبة، وحارس الخلايا، والتعليم بدل التخمين.

الاختبارات هنا لا تحتاج خطوطًا ولا Tesseract: تبني أشكالها بنفسها، فتعمل على أي جهاز.
"""
import unittest

import numpy as np
from PIL import Image, ImageDraw

import table_digits as td


def _ink(shape, box):
    a = np.full(shape, 255, dtype=np.uint8)
    ImageDraw.Draw(Image.fromarray(a)).rectangle(box, fill=0)
    return Image.fromarray(a)


class DigitTextTest(unittest.TestCase):
    def test_arabic_indic_folds_both_ways(self):
        self.assertEqual(td.to_ascii_digits("٤٥٪"), "45٪")
        self.assertEqual(td.to_arabic_digits("45"), "٤٥")

    def test_numbers_in_keeps_separators_and_drops_padding_zeros(self):
        self.assertEqual(td.numbers_in("١٢٣٤"), ["1234"])
        self.assertEqual(td.numbers_in("٠٢٩"), ["29"], "صفر بادئ من القراءة لا قيمة له")
        self.assertEqual(td.numbers_in("٥٢٠٫٥٠"), ["520.50"])
        self.assertEqual(td.numbers_in("105 = 5 + 100"), ["105", "5", "100"])

    def test_zero_alone_is_kept(self):
        self.assertEqual(td.numbers_in("٠"), ["0"])


class ShapeRuleTest(unittest.TestCase):
    def test_a_thin_tall_stroke_that_matches_no_digit_is_a_mark(self):
        """علامة النسبة خط رفيع بطول الأرقام لا يشبه أي رقم؛ هذا ما يفصلها عن ٦."""
        comp = [0, 0, 10, 50, 300]      # x0, y0, x1, y1, pixels
        self.assertTrue(td._is_mark(comp, maxh=52, dist=0.32))

    def test_a_small_blob_that_matches_its_digit_is_not_a_mark(self):
        """الصفر ٠ نقطة صغيرة أيضًا، لكنها تطابق شكلها جيدًا فلا تُحذف."""
        comp = [0, 40, 18, 58, 120]
        self.assertFalse(td._is_mark(comp, maxh=64, dist=0.12))

    def test_a_wide_component_is_not_a_mark_even_at_high_distance(self):
        comp = [0, 0, 59, 58, 800]      # رقم انكسر والتصق بجاره
        self.assertFalse(td._is_mark(comp, maxh=58, dist=0.36))


class RefineTableTest(unittest.TestCase):
    def setUp(self):
        self.gray = np.full((400, 400), 255, dtype=np.uint8)
        self.xs = [0, 100, 200, 300]
        self.ys = [0, 100, 200, 300]

    def test_words_are_never_sent_to_the_digit_reader(self):
        rows = [["الدائرة الأولى", "45"], ["مصرف 2", "118"]]
        out = td.refine_table(self.gray, rows, self.xs, self.ys)
        self.assertEqual(out[0][0], "الدائرة الأولى", "خلية فيها كلام تبقى كما هي")

    def test_an_unresolved_number_is_marked_not_guessed(self):
        """خلية رقمية لم يحسمها القارئ تُعلَّم، ولا يُكتب فيها رقم مخمَّن."""
        original = td.read_cell
        td.read_cell = lambda gray, box, expected_count=None: {
            "numbers": ["9"], "confident": False, "source": "unsure", "percent": False, "formula": False}
        try:
            out = td.refine_table(self.gray, [["", "12"]], self.xs, self.ys)
        finally:
            td.read_cell = original
        # العلامة صارت موضعًا في marked لا محرفًا في النص: النص يُخزَّن ويُصدَّر،
        # والموضع هو ما يقرأه عدّاد المراجعة ويرسمه العرض
        self.assertIn((0, 1), out.marked, "الرقم غير المحسوم يُعلَّم بموضعه")
        self.assertNotIn(td.MARK, out[0][1], "لا علامة في نص الخلية")
        self.assertNotEqual(out[0][1].strip(), "9", "لا يُكتب رقم لم يُحسم")

    def test_a_confident_reading_replaces_the_cell(self):
        original = td.read_cell
        td.read_cell = lambda gray, box, expected_count=None: {
            "numbers": ["45"], "confident": True, "source": "both", "percent": False, "formula": False}
        try:
            out = td.refine_table(self.gray, [["", "٤٥"]], self.xs, self.ys)
        finally:
            td.read_cell = original
        self.assertEqual(out[0][1], "45", "الرقم المحسوم يُوحَّد ويُكتب")

    def test_a_word_in_a_numeric_column_is_a_failure_not_text(self):
        """«آم» في عمود نسبة: العمود رقمي، فالخلية فشل وتذهب لقارئ الأرقام لا تُترك نصًا."""
        seen = []
        original = td.read_cell

        def stub(gray, box, expected_count=None):
            seen.append(box)
            return {"numbers": ["86"], "confident": True, "source": "both", "percent": True, "formula": False}

        td.read_cell = stub
        try:
            rows = [["الدائرة", "النسبة"], ["س", "٧٦٪"], ["آم", "ص"], ["ع", "٩٧٪"]]
            out = td.refine_table(self.gray, rows, [0, 100, 200], [0, 100, 200, 300, 400])
        finally:
            td.read_cell = original
        self.assertEqual(out[2][1], "86٪", "الخلية الحرفية في عمود رقمي تُقرأ رقمًا")
        self.assertTrue(seen, "قارئ الأرقام هو من نودي عليه")

    def test_a_percent_cell_goes_to_the_digit_reader_even_as_text(self):
        """خلية فيها علامة نسبة تُقرأ رقمًا ولو خرجت القراءة الأولى حروفًا."""
        original = td.read_cell
        td.read_cell = lambda gray, box, expected_count=None: {
            "numbers": ["52"], "confident": True, "source": "both", "percent": True, "formula": False}
        try:
            out = td.refine_table(self.gray, [["نص", "٪٥٢"]], [0, 100, 200], [0, 100])
        finally:
            td.read_cell = original
        self.assertEqual(out[0][1], "52٪")

    def test_a_formula_in_a_numeric_column_is_left_to_the_general_reader(self):
        """خلية معادلة «105 = 5 + 100» قرأها القارئ العام؛ لا يُمرَّر عليها قارئ الأرقام."""
        original = td.read_cell
        td.read_cell = lambda gray, box, expected_count=None: {
            "numbers": ["105"], "confident": True, "source": "both", "percent": False, "formula": True}
        try:
            rows = [["الدائرة", "المجموع"], ["س", "105 = 5 + 100"], ["ص", "٩٧"]]
            out = td.refine_table(self.gray, rows, [0, 100, 200], [0, 100, 200, 300])
        finally:
            td.read_cell = original
        self.assertEqual(out[1][1], "105 = 5 + 100")

    def test_a_mid_height_stroke_is_a_digit_not_a_percent(self):
        """قطعة بطول ثلثي الأرقام ليست علامة نسبة: ١٣٢ قُرئت «13٪» لأن هذا الشرط كان واسعًا."""
        comp = [0, 0, 10, 35, 300]      # h=35 من أقصى ارتفاع 52
        self.assertFalse(td._is_mark(comp, 52, 0.30))

    def test_marks_are_counted_only_inside_table_rows(self):
        """علامة «؟» في جملة عربية عادية ليست فشل قراءة؛ تُحسب داخل صفوف الجداول فقط."""
        text = "| الدائرة الأولى | 45 | 39 | 86 ؟ |\n| الثانية | 52 | 40 | 76٪ |\nهل انتهى؟"
        self.assertEqual(td.count_marks(text), 1)
        self.assertEqual(td.count_marks("سؤال في نص عادي؟"), 0)
        self.assertEqual(td.count_marks("| أ | ب ؟ | ج ؟ |"), 2)
        self.assertEqual(td.count_marks(""), 0)


class TemplateFileTest(unittest.TestCase):
    def test_templates_load_for_both_scripts(self):
        grid, pools = td._load_templates()
        self.assertEqual(grid, 24)
        # عشرة أرقام × ثلاثة خطوط × مقاسين
        self.assertEqual(len(pools["arabic"]), 60)
        self.assertEqual(len(pools["ascii"]), 60)

    def test_a_blank_cell_returns_nothing_instead_of_raising(self):
        blank = Image.new("L", (60, 60), 255)
        nums, dist, percent = td.template_read(blank)
        self.assertEqual(nums, [])
        self.assertFalse(percent)


if __name__ == "__main__":
    unittest.main()
