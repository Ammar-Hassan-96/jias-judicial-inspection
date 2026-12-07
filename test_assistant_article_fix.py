# -*- coding: utf-8 -*-
"""المادة برقمها: الأرقام تصل إلى الترتيب، والمادة المطلوبة تُقدَّم، والنماذج والمستندات
التي تعذّر استخراج نصها لا تُستشهد. بيانات اصطناعية فقط."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())

import article_lookup  # noqa: E402
import reference_quality  # noqa: E402
import retrieval as R  # noqa: E402


class Tokens(unittest.TestCase):
    def test_article_number_reaches_the_ranker(self):
        self.assertIn("16", R.tokens("المادة رقم 16 من التعليمات القضائية"))
        self.assertEqual(R.article_number("المادة رقم 16 من التعليمات القضائية"), "16")
        self.assertEqual(R.article_number("مادة (16)"), "16")
        self.assertIsNone(R.article_number("ما حكم التقادم؟"))

    def test_arabic_indic_digits(self):
        self.assertEqual(R.article_number("المادة ١٦ من التعليمات"), "16")

    def test_article_is_not_confused_with_a_longer_number(self):
        blobs = ["مادة (160): نص آخر تمامًا", "مادة (16): على أعضاء النيابة احترام مواعيد العمل", "مقدمة عامة"]
        order = [i for i, _ in R.rank(blobs, "المادة رقم 16 من التعليمات القضائية", k=3)]
        self.assertEqual(order[0], 1)


class ArticleLookup(unittest.TestCase):
    def test_finds_the_article_its_page_and_its_end(self):
        text = ("[صفحة 11]\nمادة (15): نص المادة الخامسة عشرة.\n"
                "[صفحة 12]\nمادة (16): على أعضاء النيابة احترام مواعيد العمل الرسمية.\n"
                "مادة (17): نص المادة السابعة عشرة.")
        found = article_lookup.find_article(text, "16")
        self.assertIn("احترام مواعيد العمل", found["text"])
        self.assertEqual(found["page"], "12")
        self.assertEqual(found["label"], "المادة 16")
        self.assertNotIn("السابعة عشرة", found["text"])

    def test_missing_article_returns_none(self):
        self.assertIsNone(article_lookup.find_article("مادة (1): نص", "99"))


class Quality(unittest.TestCase):
    def test_placeholder_and_failed_extraction_are_not_citable(self):
        self.assertFalse(reference_quality.is_citable("نموذج استرشادي مودع للمراجعة", "أي نص"))
        self.assertFalse(reference_quality.is_citable("مرجع قانوني مودع للمراجعة", "[تعذر استخراج النص آليًا: سبب]"))
        self.assertTrue(reference_quality.is_citable("تعليمات قضائية", "مادة (16): نص"))


class Endpoint(unittest.TestCase):
    def test_article_question_returns_the_article_and_nothing_else(self):
        from fastapi.testclient import TestClient
        import main

        conn = main.sqlite3.connect(main.DB_NAME)
        try:
            conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content, is_active, is_approved) "
                "VALUES (?,?,?,?,1,1)",
                ("تعليمات قضائية", "قرار اختبار", "تعليمات اختبار 812",
                 "[صفحة 12]\nمادة (812): على عضو النيابة احترام مواعيد العمل الرسمية وتخصيص الوقت.\n\n"
                 "[صفحة 13]\nمادة (813): نص المادة التالية."))
            conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content, is_active, is_approved) "
                "VALUES (?,?,?,?,1,1)",
                ("نموذج استرشادي مودع للمراجعة", "نماذج الفحوص", "نموذج: نماذج الفحوص 812",
                 "النيابة الإدارية — النموذج الاسترشادي\nرقم القضية: ...... المادة: 812 ......\nيعتمد"))
            conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content, is_active, is_approved) "
                "VALUES (?,?,?,?,1,1)",
                ("مرجع قانوني مودع للمراجعة", "قوانين", "قانون قديم 812",
                 "[تعذر استخراج النص آليًا: حزمة اللغة العربية غير مثبتة؛ راجع الملف الأصلي يدويًا] المادة 812"))
            conn.commit()
        finally:
            conn.close()

        with TestClient(main.app) as c:
            token = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            result = c.post("/api/assistant", headers={"X-Vault-Token": token},
                            json={"question": "المادة رقم 812 من التعليمات القضائية", "context": {}}).json()
        self.assertEqual(result["kind"], "search_only")
        self.assertTrue(result["sources"])
        first = result["sources"][0]
        self.assertIn("احترام مواعيد العمل", first["text"])
        self.assertEqual(first.get("article"), "المادة 812")
        self.assertEqual(first.get("page"), "12")
        titles = " ".join(source["source"] for source in result["sources"])
        self.assertNotIn("نموذج استرشادي", titles)
        self.assertNotIn("قانون قديم", titles)


if __name__ == "__main__":
    unittest.main()
