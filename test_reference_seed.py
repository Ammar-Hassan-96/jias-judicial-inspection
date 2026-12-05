# -*- coding: utf-8 -*-
"""المرجع المعتمد المضمّن: التعليمات القضائية للنيابة الإدارية (قرار 30 لسنة 2024)."""
import hashlib, os, shutil, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).parent
PASSWORD = "Synthetic-Pass-2026!"


class ApprovedSeedReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.mkdtemp(prefix="jias-seed-")
        os.environ["JIAS_DATA_DIR"] = cls.data
        os.environ["JIAS_KEY_STORAGE"] = "file"
        import main
        from fastapi.testclient import TestClient
        cls.main = main
        cls.c = TestClient(main.app)
        r = cls.c.post("/api/vault/setup-or-verify", json={"password": PASSWORD})
        assert r.status_code == 200, r.text
        cls.h = {"X-Vault-Token": r.json()["token"]}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.data, ignore_errors=True)

    def _ref(self):
        r = self.c.get("/api/references/list", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        refs = [x for x in r.json()["references"] if "النيابة الإدارية" in x["title"]]
        self.assertEqual(len(refs), 1, r.json())
        return refs[0]

    def test_reference_is_present_approved_and_eligible(self):
        ref = self._ref()
        self.assertTrue(ref["approved"])
        self.assertTrue(ref["is_active"])
        self.assertTrue(ref["eligible_for_analysis"])
        self.assertEqual(ref["doc_type"], "تعليمات قضائية")

    def test_all_pages_are_indexed_with_markers(self):
        ref = self._ref()
        r = self.c.get(f"/api/references/{ref['id']}/review", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        content = r.json()["content"]
        self.assertEqual(content.count("[صفحة "), 161)
        self.assertIn("[صفحة 1]", content)
        self.assertIn("[صفحة 161]", content)
        # لا بقايا انعكاس لام-ألف من طبقة نص PDF الأصلية
        for bad in ("اإل", "األ", "اآل"):
            self.assertEqual(content.count(bad), 0, bad)
        # صفحات الفهرس القليلة يُعلَّم عليها التنبيه بدل تمريرها كأنها سليمة
        self.assertLessEqual(content.count("اال"), 6)
        self.assertIn("ترتيب كلمات هذه الصفحة", content)
        self.assertIn("لا تختص النيابة الإدارية بالتحقيق", content)

    def test_original_pdf_is_stored_unchanged(self):
        ref = self._ref()
        r = self.c.get(f"/api/references/{ref['id']}/review", headers=self.h)
        sources = r.json()["sources"]
        self.assertEqual(len(sources), 1)
        src = sources[0]
        seed_pdf = HERE / "reference_seed" / "judicial_instructions_30_2024.pdf"
        self.assertEqual(src["filename"], "التعليمات القضائية للنيابة الإدارية - قرار 30 لسنة 2024.pdf")
        self.assertEqual(src["sha256"], hashlib.sha256(seed_pdf.read_bytes()).hexdigest())
        got = self.c.get(f"/api/references/{ref['id']}/sources/{src['id']}", headers=self.h)
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.content, seed_pdf.read_bytes())

    def test_seed_runs_only_once(self):
        ref = self._ref()
        self.main.seed_approved_judicial_instructions()
        refs = self.c.get("/api/references/list", headers=self.h).json()["references"]
        self.assertEqual(len([x for x in refs if "النيابة الإدارية" in x["title"]]), 1)
        self.assertTrue(ref["id"])


if __name__ == "__main__":
    unittest.main()
