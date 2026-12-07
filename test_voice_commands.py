# -*- coding: utf-8 -*-
"""أوامر البحث الصوتي: الفهم، والأرقام المنطوقة، وتصحيح المصطلحات، والتأكيد قبل أي تعديل."""
import unittest

import voice_commands as v

VOC = ["التفتيش القضائي", "النيابة الإدارية", "حيثيات", "تقرير الترقية", "الدرجة الممتازة",
       "نموذج الفحص الفني", "المكاتبة", "المذكرة", "قانون السلطة القضائية"]


class VoiceCommands(unittest.TestCase):
    def test_search_action(self):
        p = v.parse("ابحث عن حيثيات الحكم في الطعن", VOC)
        self.assertEqual(p["action"], "search", p)
        self.assertIn("حيثيات", p["query"])
        self.assertFalse(p["needs_confirm"])

    def test_spoken_numbers_become_digits(self):
        self.assertEqual(v.numbers_to_digits("المادة تسعة وأربعين"), "المادة 49")
        self.assertEqual(v.numbers_to_digits("القضية رقم خمسة وأربعين"), "القضية رقم 45")
        self.assertEqual(v.numbers_to_digits("مية وتسعتاشر"), "119")

    def test_article_number_is_extracted(self):
        p = v.parse("ابحث عن المادة تسعة وأربعين من قانون السلطة القضائية", VOC)
        self.assertEqual(p["number"], "49", p)

    def test_add_and_edit_always_need_confirmation(self):
        for text in ("ضيف مذكرة في القضية رقم 45", "عدل تاريخ المكاتبة"):
            p = v.parse(text, VOC)
            self.assertTrue(p["needs_confirm"], (text, p))
            self.assertIn("لن يُنفّذ شيء قبل موافقتك", v.describe(p))

    def test_unknown_speech_becomes_a_question_not_an_action(self):
        p = v.parse("التفتيش القضائي والنيابة الإدارية", VOC)
        self.assertEqual(p["action"], "ask", p)
        self.assertFalse(p["needs_confirm"])

    def test_misheard_term_is_corrected_and_shown(self):
        # «النمازك» سمعها المحرك بدل «النماذج»
        text, changes = v.correct_terms("النمازك عن نموزك الفحس الفني", VOC + ["النماذج", "الفحص الفني"])
        self.assertTrue(changes, text)
        self.assertTrue(any(c["used"] in ("النماذج", "الفحص الفني") for c in changes), changes)

    def test_correction_never_touches_short_or_numeric_words(self):
        text, changes = v.correct_terms("رقم 45 في 2026", VOC)
        self.assertEqual(text, "رقم 45 في 2026")
        self.assertFalse(changes)


if __name__ == "__main__":
    unittest.main()
