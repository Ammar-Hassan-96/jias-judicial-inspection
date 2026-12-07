# -*- coding: utf-8 -*-
"""بوابة الخانات المعلّمة: الصفحة التي فيها «؟» تُعرض على إنسان، والاعتماد الجماعي لا يتجاوزها.

الاختبارات هنا تعمل على دوال main بعد تجميع الأجزاء، فلا تحتاج OCR ولا شبكة.
"""
import unittest

import main


class MarkCountingTest(unittest.TestCase):
    def test_a_question_mark_in_prose_is_not_a_failed_cell(self):
        self.assertEqual(main._count_table_marks("هل انتهى العمل؟"), 0)

    def test_marks_inside_table_rows_are_counted(self):
        text = "| الدائرة الأولى | 45 | 39 | 86 ؟ |\n| الثانية | 52 | 40 | 76٪ |"
        self.assertEqual(main._count_table_marks(text), 1)

    def test_empty_text_counts_zero(self):
        self.assertEqual(main._count_table_marks(""), 0)
        self.assertEqual(main._count_table_marks(None), 0)


class MarkedPagesTest(unittest.TestCase):
    TEXT = ("[صفحة 1]\n| أ | ب |\n| 1 | 2 ؟ |\n\n"
            "[صفحة 2]\n| ج | د |\n| 3 | 4 |\n\n"
            "[صفحة 3]\n| هـ | و |\n| 5 ؟ | 6 ؟ |")

    def test_marked_pages_are_listed_with_their_counts(self):
        self.assertEqual(main._marked_pages_in_text(self.TEXT, {}), {1: 1, 3: 2})

    def test_a_dismissed_page_is_not_asked_about_again(self):
        decisions = {1: {"decision": "marks_dismissed", "text": ""},
                     3: {"decision": "marks_dismissed", "text": ""}}
        self.assertEqual(main._marked_pages_in_text(self.TEXT, decisions), {})

    def test_dismissal_keeps_the_text_in_the_deposit(self):
        out = main._apply_pdf_review_decisions(
            "[صفحة 1]\nنص قديم\n", {1: {"decision": "marks_dismissed", "text": "| 86 ؟ |"}})
        self.assertIn("86 ؟", out)

    def test_a_clean_page_is_never_flagged(self):
        clean = "[صفحة 2]\n| ج | د |\n| 3 | 4 |"
        self.assertEqual(main._marked_pages_in_text(clean, {}), {})


if __name__ == "__main__":
    unittest.main()
