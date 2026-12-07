# -*- coding: utf-8 -*-
"""أوامر البحث الصوتي: الفهم، والأرقام المنطوقة، وتصحيح المصطلحات، والتأكيد قبل أي تعديل."""
import voice_commands as v

VOC = ["التفتيش القضائي", "النيابة الإدارية", "حيثيات", "تقرير الترقية", "الدرجة الممتازة",
       "نموذج الفحص الفني", "المكاتبة", "المذكرة", "قانون السلطة القضائية"]


def test_search_action():
    p = v.parse("ابحث عن حيثيات الحكم في الطعن", VOC)
    assert p["action"] == "search", p
    assert "حيثيات" in p["query"], p
    assert p["needs_confirm"] is False


def test_spoken_numbers_become_digits():
    assert v.numbers_to_digits("المادة تسعة وأربعين") == "المادة 49"
    assert v.numbers_to_digits("القضية رقم خمسة وأربعين") == "القضية رقم 45"
    assert v.numbers_to_digits("مية وتسعتاشر") == "119"


def test_article_number_is_extracted():
    p = v.parse("ابحث عن المادة تسعة وأربعين من قانون السلطة القضائية", VOC)
    assert p["number"] == "49", p


def test_add_and_edit_always_need_confirmation():
    for text in ("ضيف مذكرة في القضية رقم 45", "عدل تاريخ المكاتبة"):
        p = v.parse(text, VOC)
        assert p["needs_confirm"] is True, (text, p)
        assert "لن يُنفّذ شيء قبل موافقتك" in v.describe(p)


def test_unknown_speech_becomes_a_question_not_an_action():
    p = v.parse("التفتيش القضائي والنيابة الإدارية", VOC)
    assert p["action"] == "ask", p
    assert p["needs_confirm"] is False


def test_misheard_term_is_corrected_and_shown():
    # «النمازك» سمعها المحرك بدل «النماذج»، و«الفحس» بدل «الفحص»
    text, changes = v.correct_terms("النمازك عن نموزك الفحس الفني", VOC + ["النماذج", "الفحص الفني"])
    assert changes, text
    assert any(c["used"] in ("النماذج", "الفحص الفني") for c in changes), changes


def test_correction_never_touches_short_or_numeric_words():
    text, changes = v.correct_terms("رقم 45 في 2026", VOC)
    assert text == "رقم 45 في 2026" and not changes, (text, changes)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok")
