# -*- coding: utf-8 -*-
"""صفحة فيها حبر لم تقع عليه الكلمات المقروءة تُعلَّم ناقصة؛ الصفحة السليمة لا تُعلَّم."""
import os, unittest

os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", "/tmp/jias_test_incomplete")

import main  # noqa: E402


class IncompletePageTest(unittest.TestCase):
    def test_patchy_page_is_flagged(self):
        # صفحة 147 نفسها بعد إضاءة غير متساوية وضجيج نسخ: 12 كلمة من 157
        self.assertTrue(main._page_text_maybe_incomplete(
            {"word_count": 12, "dark_ratio": 0.0185, "ink_coverage": 0.008}))

    def test_healthy_pages_are_not_flagged(self):
        # الحبر داخل الكلمات على صفحات المسح السليمة: 0.109 إلى 0.792
        for ink in (0.109, 0.298, 0.400, 0.490, 0.712, 0.719, 0.761, 0.792):
            self.assertFalse(main._page_text_maybe_incomplete(
                {"word_count": 157, "dark_ratio": 0.0444, "ink_coverage": ink}), ink)

    def test_blank_page_is_not_flagged(self):
        self.assertFalse(main._page_text_maybe_incomplete(
            {"word_count": 0, "dark_ratio": 0.02, "ink_coverage": 0.0}))
        self.assertFalse(main._page_text_maybe_incomplete(
            {"word_count": 5, "dark_ratio": 0.0, "ink_coverage": 0.0}))


if __name__ == "__main__":
    unittest.main()


class AcceptanceGateTest(unittest.TestCase):
    """بوابة القبول: الصفحة السليمة تمرّ، والساقطة تُرفض."""

    HEALTHY = {"mean_confidence": 82.9, "confident_word_ratio": 0.9, "word_count": 157,
               "dark_ratio": 0.0456, "ink_coverage": 0.505}

    def test_healthy_page_accepted(self):
        self.assertTrue(main._ocr_confidence_acceptable(dict(self.HEALTHY)))

    def test_title_page_and_form_accepted(self):
        # صفحة العنوان 0.298 ونموذج 140 نحو 0.48: كانتا تُعلَّمان غير مقروءتين
        self.assertTrue(main._ocr_confidence_acceptable(dict(self.HEALTHY, ink_coverage=0.298, word_count=18)))
        self.assertTrue(main._ocr_confidence_acceptable(dict(self.HEALTHY, ink_coverage=0.483, word_count=109)))

    def test_patchy_page_rejected(self):
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 76.5, "confident_word_ratio": 0.4, "word_count": 12,
             "dark_ratio": 0.0185, "ink_coverage": 0.008}))

    def test_unbuilt_real_table_rejected(self):
        self.assertFalse(main._ocr_confidence_acceptable(
            dict(self.HEALTHY, grid_is_table=True, table_reconstructed=False)))

    def test_decorative_grid_is_not_a_table(self):
        # إطار صفحة: الشبكة لا تُفسّرها، فلا تُشترط طاولة مبنية
        self.assertTrue(main._ocr_confidence_acceptable(dict(self.HEALTHY, grid_is_table=False)))

    def test_low_confidence_rejected(self):
        self.assertFalse(main._ocr_confidence_acceptable(dict(self.HEALTHY, mean_confidence=40.0)))
