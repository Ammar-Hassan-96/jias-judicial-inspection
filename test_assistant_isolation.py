# -*- coding: utf-8 -*-
"""Assistant: per-case isolation, library search, source+article citations, validity warnings."""
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")

import tempfile
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())

import sqlite3 as _plain_sqlite3  # only for type checks; the vault DB is opened via main's secure_database


class AssistantIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import main
        cls.main = main
        cls.c = TestClient(main.app)
        cls.c.__enter__()
        token = cls.c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
        cls.h = {"X-Vault-Token": token}
        conn = main.sqlite3.connect(main.DB_NAME)
        conn.execute("INSERT INTO work_items (category, reference_no, title, content) VALUES (?,?,?,?)",
                     ("فحص", "77/2026", "قضية تزوير محرر", "محضر فحص أوراق قضية التزوير الخاصة بالمتهم الأول"))
        conn.execute("INSERT INTO work_items (category, reference_no, title, content) VALUES (?,?,?,?)",
                     ("فحص", "99/2025", "قضية اختلاس", "محضر فحص قضية الاختلاس البنكي الكبرى"))
        conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content, topic_tags, effective_from, effective_to, is_active, is_approved) "
                     "VALUES (?,?,?,?,?,?,?,1,1)",
                     ("تعليمات قضائية", "تفتيش فني", "تعليمات التفتيش الفني",
                      "المادة 12 من التعليمات: يلزم مطابقة الأرقام الواردة في المحضر بأصولها قبل الاعتماد النهائي للتقرير.",
                      "", "2020", ""))
        conn.commit()
        conn.close()

    @classmethod
    def tearDownClass(cls):
        cls.c.__exit__(None, None, None)

    def ask(self, question, ctx):
        r = self.c.post("/api/assistant", headers=self.h, json={"question": question, "section": "section-inspections", "context": ctx})
        self.assertEqual(r.status_code, 200, r.text[:300])
        return r.json()

    def test_saved_work_isolated_to_open_case(self):
        d = self.ask("ابحث عن محضر الفحص", {"case_ref": "77/2026", "extracted_text": ""})
        saved = [s for s in d["sources"] if s["source"].startswith("عمل محفوظ")]
        self.assertTrue(saved, "expected at least one saved-work hit for the open case")
        blob = " ".join(s["source"] + " " + s["text"] for s in d["sources"])
        self.assertNotIn("اختلاس", blob, "cross-case result leaked into the answer")

    def test_no_case_ref_skips_saved_work_with_note(self):
        d = self.ask("ابحث عن محضر الفحص", {"extracted_text": ""})
        saved = [s for s in d["sources"] if s["source"].startswith("عمل محفوظ")]
        self.assertEqual(saved, [], "saved work must not be searched without a case reference")
        self.assertTrue(any("خلط القضايا" in n for n in d.get("notes", [])))

    def test_library_hit_with_article_and_validity_warning(self):
        d = self.ask("ما نص المادة الخاصة بمطابقة الأرقام في المحضر عام 2015؟", {"case_ref": "77/2026", "extracted_text": ""})
        lib = [s for s in d["sources"] if s["source"].startswith("مكتبة قانونية")]
        self.assertTrue(lib, "expected a legal-library passage")
        self.assertEqual(lib[0].get("article"), "المادة 12")
        self.assertIn("2015", lib[0].get("warning", ""))
        self.assertIn("2020", lib[0].get("warning", ""))

    def test_library_hit_without_dates_warns_only_when_question_has_date(self):
        d = self.ask("ما نص المادة الخاصة بمطابقة الأرقام في المحضر؟", {"case_ref": "77/2026", "extracted_text": ""})
        lib = [s for s in d["sources"] if s["source"].startswith("مكتبة قانونية")]
        self.assertTrue(lib)
        self.assertNotIn("warning", lib[0])

    def test_case_page_source_kept(self):
        ctx = {"case_ref": "77/2026",
               "extracted_text": "[صفحة 3]\nقرر الشاهد الأول أنه حضر جلسة التحقيق ولم يوقع على المحضر نهائيا إطلاقا"}
        d = self.ask("ماذا قرر الشاهد عن التوقيع على المحضر؟", ctx)
        self.assertTrue(any("صفحة 3" in s["source"] for s in d["sources"]), d["sources"])


if __name__ == "__main__":
    unittest.main()
