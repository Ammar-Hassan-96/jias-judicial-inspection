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


class ShortPageGateTest(unittest.TestCase):
    """الصفحة القصيرة تُقاس بعدد كلماتها الواثقة، لا بنسبة الكلمات."""

    def test_divider_page_passes(self):
        # صفحة 137: الباب الحادي عشر، 14 كلمة، ثقة 75.8، نسبة 0.786 (11 كلمة واثقة)
        self.assertTrue(main._ocr_confidence_acceptable(
            {"mean_confidence": 75.8, "confident_word_ratio": 0.786, "word_count": 14,
             "dark_ratio": 0.0252, "ink_coverage": 0.272}))

    def test_last_page_passes(self):
        self.assertTrue(main._ocr_confidence_acceptable(
            {"mean_confidence": 85.5, "confident_word_ratio": 1.0, "word_count": 4,
             "dark_ratio": 0.0201, "ink_coverage": 0.105}))

    def test_two_word_read_fails(self):
        # قراءة قصيرة رديئة بنسبة كاملة لا تمرّ: كلمتان واثقتان أقل من الحد
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 80.0, "confident_word_ratio": 1.0, "word_count": 2,
             "dark_ratio": 0.02, "ink_coverage": 0.2}))

    def test_short_low_confidence_fails(self):
        # قراءة توقيع في المسح: 4 كلمات بثقة 59.5
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 59.5, "confident_word_ratio": 0.5, "word_count": 4,
             "dark_ratio": 0.0517, "ink_coverage": 0.156}))

    def test_blank_page_fails(self):
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 0.0, "confident_word_ratio": 0.0, "word_count": 0,
             "dark_ratio": 0.0167, "ink_coverage": 0.0}))

    def test_long_page_with_few_confident_words_needs_ratio(self):
        # 60 كلمة بنسبة 0.7: أقل من مئة كلمة واثقة، فالنسبة تحكم وترفض
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 80.0, "confident_word_ratio": 0.7, "word_count": 60,
             "dark_ratio": 0.05, "ink_coverage": 0.5}))


class LongPageGateTest(unittest.TestCase):
    """صفحة طويلة بكلمات واثقة كثيرة تُقرأ ولو أسقطت كلمات رديئة نسبتها."""

    def test_toc_page_passes(self):
        # صفحة 6 (فهرس): 164 كلمة، نسبة 0.793، ثقة 74.7
        self.assertTrue(main._ocr_confidence_acceptable(
            {"mean_confidence": 74.7, "confident_word_ratio": 0.793, "word_count": 164,
             "dark_ratio": 0.1285, "ink_coverage": 0.203}))

    def test_few_confident_words_still_fail(self):
        # 60 كلمة ونسبة 0.7: أقل من مئة كلمة واثقة
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 80.0, "confident_word_ratio": 0.7, "word_count": 60,
             "dark_ratio": 0.05, "ink_coverage": 0.5}))

    def test_many_words_but_low_confidence_fail(self):
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 69.0, "confident_word_ratio": 0.9, "word_count": 300,
             "dark_ratio": 0.05, "ink_coverage": 0.5}))


class TokenFilterTest(unittest.TestCase):
    """الثقة تُحسب على الكلمات لا على نقاط الحقول."""

    @staticmethod
    def _page(tokens, size=(1200, 700)):
        from PIL import Image, ImageDraw
        img = Image.new("L", size, 255)
        draw = ImageDraw.Draw(img)
        y = 40
        for text, conf in tokens:
            draw.text((60, y), text, fill=0)
            y += 60
        return img

    def test_dot_tokens_are_not_words(self):
        import io
        img = self._page([("................", 30), ("................", 25)])
        buf = io.BytesIO(); img.save(buf, format="PNG")
        text, metrics = main._ocr_image_with_confidence(buf.getvalue())
        self.assertEqual(int(metrics.get("word_count") or 0), 0)

    def test_token_rule(self):
        # كلمة فيها حرف عربي أو لاتيني تُحسب؛ النقاط والشرطات والأرقام وحدها لا
        self.assertTrue(main._has_letter("نيابة"))
        self.assertTrue(main._has_letter("Abc"))
        self.assertFalse(main._has_letter("................"))
        self.assertFalse(main._has_letter("-—/()"))
        self.assertFalse(main._has_letter("٢٠٢٤"))


class SparseFormGateTest(unittest.TestCase):
    """نموذج متناثر النص يُحكم بحبره، لا بثقة نقاطه؛ والقراءة الرديئة تبقى مردودة."""

    def test_sparse_forms_pass(self):
        for words, ratio, conf, ink in ((14, 0.571, 55.5, 0.181),
                                        (21, 0.619, 64.3, 0.167),
                                        (58, 0.810, 72.9, 0.260)):
            self.assertTrue(main._ocr_confidence_acceptable(
                {"mean_confidence": conf, "confident_word_ratio": ratio, "word_count": words,
                 "dark_ratio": 0.03, "ink_coverage": ink}), words)

    def test_patchy_page_still_rejected(self):
        # 12 كلمة، 5 واثقة، لكن الحبر لم يُقرأ: 0.008
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 76.5, "confident_word_ratio": 0.4, "word_count": 12,
             "dark_ratio": 0.0185, "ink_coverage": 0.008}))

    def test_signature_read_still_rejected(self):
        # توقيع: 4 كلمات، حبر 0.156 (يشبه النموذج)، ثقة 59.5، كلمتان واثقتان
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 59.5, "confident_word_ratio": 0.5, "word_count": 4,
             "dark_ratio": 0.0517, "ink_coverage": 0.156}))

    def test_ink_without_confident_words_rejected(self):
        # حبر سليم لكن ثلاث كلمات واثقة فقط: ليس نموذجًا مقروءًا
        self.assertFalse(main._ocr_confidence_acceptable(
            {"mean_confidence": 60.0, "confident_word_ratio": 0.3, "word_count": 10,
             "dark_ratio": 0.03, "ink_coverage": 0.2}))
