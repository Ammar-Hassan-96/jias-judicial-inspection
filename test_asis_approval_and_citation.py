# -*- coding: utf-8 -*-
"""الاستيراد كما هو يدخل معتمدًا، والمساعد يقرأ نصه المشتق، والنماذج والمستندات الفاشلة لا تُستشهد."""
import io
import os
import secure_database as sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
if os.name != "nt":
    os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DERIVED_OCR", "0")

PASSWORD = "Synthetic-Pass-2026!"
ARTICLE_BODY = ("مقدمة لا تحتوي على المطلوب. " * 12 +
                "المادة 17 من اللائحة رقم 8842: للعامل الحق في أجره كاملاً عن مدة الإجازة. " +
                "تكملة. " * 12)


class AsIsApprovalAndCitation(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.mkdtemp(prefix="jias-approve-")
        os.environ["JIAS_DATA_DIR"] = self._dir
        for mod in [m for m in list(sys.modules) if m == "main" or m.startswith("jias_parts")]:
            sys.modules.pop(mod, None)
        from fastapi.testclient import TestClient
        import main
        self.main = main
        self.client = TestClient(main.app)
        self.client.__enter__()
        token = self.client.post("/api/vault/setup-or-verify", json={"password": PASSWORD}).json()["token"]
        self.h = {"X-Vault-Token": token}

    def tearDown(self):
        try:
            self.client.__exit__(None, None, None)
        except Exception:
            pass

    def _ref(self, title):
        refs = self.client.get("/api/references/list", headers=self.h).json()["references"]
        return [r for r in refs if r["title"] == title]

    def _offline(self):
        async def state():
            return {"online": False, "installed": [], "model": self.main.OLLAMA_MODEL,
                    "model_installed": False, "bundle_present": False, "error": "ConnectError"}
        return state

    def _ask(self, question):
        real = self.main.local_ai_state
        self.main.local_ai_state = self._offline()
        try:
            return self.client.post("/api/assistant", headers=self.h,
                                    json={"question": question}).json()
        finally:
            self.main.local_ai_state = real

    def test_as_is_reference_is_approved_on_arrival(self):
        r = self.client.post("/api/legal/deposit", headers=self.h,
                             files={"file": ("قانون السلطة القضائية.txt", ARTICLE_BODY.encode("utf-8"), "text/plain")})
        self.assertEqual(r.status_code, 200, r.text)
        row = self._ref("قانون السلطة القضائية.txt")[0]
        self.assertEqual(row["import_mode"], "as-is")
        self.assertTrue(row["approved"], "المستورد كما هو يدخل معتمدًا بلا زر اعتماد")
        self.assertTrue(row["is_active"])
        self.assertTrue(row["eligible_for_analysis"])

    def test_template_is_approved_on_arrival_but_never_cited_as_law(self):
        """قرار صاحب البرنامج (٨ ديسمبر ٢٠٢٦): النموذج يُعتمد فور وصوله، ويبقى خارج الاستشهاد كقانون."""
        r = self.client.post("/api/templates/upload", headers=self.h,
                             data={"category": "مذكرات", "target_doc_type": "مذكرة دفاع"},
                             files={"file": ("نموذج مذكرة.docx", b"docx-bytes", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
        self.assertEqual(r.status_code, 200, r.text)
        row = self._ref("نموذج مذكرة.docx")[0]
        self.assertTrue(row["approved"], "النموذج يُعتمد فور وصوله بلا زر اعتماد")
        self.assertTrue(row["eligible_for_generation"], "النموذج يدخل التوليد كقالب")
        self.assertFalse(row["eligible_for_analysis"], "النموذج لا يدخل التحليل القانوني")
        self.assertIn("النماذج الاسترشادية", row["eligibility_note"])
        self.assertNotIn("اعتماد بشري مسجل", row["eligibility_note"])

    def test_stub_document_is_never_cited_even_when_approved(self):
        conn = sqlite3.connect(self.main.DB_NAME)
        conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content, is_active, is_approved) "
                     "VALUES ('مرجع قانوني مودع للمراجعة','','مرجع فشل استخراجه',"
                     "'[تعذر استخراج النص آليًا: ملف تالف؛ راجع الملف الأصلي يدويًا]',1,1)")
        conn.commit()
        conn.close()
        body = self._ask("ما نص المادة 17 من اللائحة رقم 8842؟")
        titles = [s.get("source", "") for s in body.get("sources", [])]
        self.assertFalse([t for t in titles if "مرجع فشل استخراجه" in t], titles)

    def test_assistant_cites_the_derived_text_of_an_as_is_reference(self):
        r = self.client.post("/api/legal/deposit", headers=self.h,
                             files={"file": ("لائحة 8842.txt", ARTICLE_BODY.encode("utf-8"), "text/plain")})
        self.assertEqual(r.status_code, 200, r.text)
        ref = self._ref("لائحة 8842.txt")[0]
        self.main.DERIVED_OCR_ENABLED = True          # العامل الخلفي متوقف في الاختبار
        self.main._derived_ocr_once(limit=10)
        body = self._ask("ما نص المادة 17 من اللائحة رقم 8842؟")
        sources = body.get("sources", [])
        hit = [s for s in sources if "لائحة 8842" in s.get("source", "")]
        self.assertTrue(hit, sources)
        self.assertIn("المادة 17", " ".join(s.get("text", "") for s in hit))
        # طول النص المعروض = طول النص المستخرج من الملف، لا صفر
        self.assertGreater(self._ref("لائحة 8842.txt")[0]["content_length"], 180)


if __name__ == "__main__":
    unittest.main(verbosity=2)
