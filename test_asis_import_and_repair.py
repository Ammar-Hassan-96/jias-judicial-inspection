"""اختبارات الاستيراد «كما هو» وإصلاح السجلات القديمة من الملفات المحفوظة."""
import hashlib
import io
import os
import secure_database as sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
if os.name != "nt":
    os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DERIVED_OCR", "0")

PASSWORD = "ThisIsOnlyATest_123"


def _client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app), main


class AsIsImport(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.mkdtemp(prefix="jias-asis-")
        os.environ["JIAS_DATA_DIR"] = self._dir
        for mod in [m for m in list(sys.modules) if m == "main" or m.startswith("jias_parts")]:
            sys.modules.pop(mod, None)
        self.client, self.main = _client()
        self.client.__enter__()
        token = self.client.post("/api/vault/setup-or-verify", json={"password": PASSWORD}).json()["token"]
        self.h = {"X-Vault-Token": token}

    def tearDown(self):
        try:
            self.client.__exit__(None, None, None)
        except Exception:
            pass

    def _zip(self, files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, body in files.items():
                zf.writestr(name, body)
        return buf.getvalue()

    def test_zip_import_is_as_is(self):
        payload = self._zip({
            "المكتبة/قوانين/مستند-001.docx": b"docx-bytes",
            "المكتبة/قوانين/مستند-002.rtf": b"rtf-bytes",
            "المكتبة/أحكام/مستند-001.docx": b"docx-bytes",
        })
        r = self.client.post("/api/legal/deposit", headers=self.h,
                             files={"file": ("lib.zip", payload, "application/zip")})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["saved_count"], 3, "كل ملف يدخل، ولا يُستبعد المكرر")
        conn = sqlite3.connect(self.main.DB_NAME)
        rows = conn.execute("SELECT title, content, folder_path, COALESCE(doc_code,''), COALESCE(import_mode,'') "
                            "FROM reference_docs WHERE folder_path LIKE 'المكتبة/%' ORDER BY id").fetchall()
        conn.close()
        self.assertEqual([r[0] for r in rows], ["مستند-001.docx", "مستند-002.rtf", "مستند-001.docx"])
        self.assertEqual([r[1] for r in rows], ["", "", ""], "لا نص مستخرج ولا سطور مضافة")
        self.assertEqual(rows[0][2], "المكتبة/قوانين")
        self.assertEqual(rows[2][2], "المكتبة/أحكام")
        self.assertEqual([r[3] for r in rows], ["", "", ""], "لا كود مُولّد في المرجع")
        self.assertEqual([r[4] for r in rows], ["as-is"] * 3)

    def test_single_file_keeps_extension_and_bytes(self):
        r = self.client.post("/api/legal/deposit", headers=self.h,
                             files={"file": ("نموذج مذكرة.doc", b"raw-doc-bytes", "application/msword")})
        self.assertEqual(r.status_code, 200, r.text)
        conn = sqlite3.connect(self.main.DB_NAME)
        title, content = conn.execute("SELECT title, content FROM reference_docs "
                                      "WHERE title = 'نموذج مذكرة.doc'").fetchone()
        stored = conn.execute("SELECT s.filename, s.file_bytes FROM reference_sources s "
                              "JOIN reference_docs d ON d.id = s.reference_id "
                              "WHERE d.title = 'نموذج مذكرة.doc'").fetchone()
        conn.close()
        self.assertEqual(title, "نموذج مذكرة.doc")
        self.assertEqual(content, "")
        self.assertEqual(stored[0], "نموذج مذكرة.doc")
        self.assertEqual(bytes(stored[1]), b"raw-doc-bytes")

    def test_templates_are_not_scrubbed_and_not_merged(self):
        payload = self._zip({
            "نماذج/مذكرة.docx": "رقم القضية 1234 واسم العضو فلان".encode("utf-8"),
            "نماذج/تقرير.docx": "تقرير بسيط".encode("utf-8"),
        })
        r = self.client.post("/api/templates/upload", headers=self.h,
                             data={"category": "مذكرات", "target_doc_type": "مذكرة دفاع"},
                             files={"file": ("t.zip", payload, "application/zip")})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["saved_count"], 2, "سجل لكل ملف، لا دمج")
        conn = sqlite3.connect(self.main.DB_NAME)
        rows = conn.execute("SELECT title, content, doc_type FROM reference_docs "
                            "WHERE doc_type LIKE '%نموذج استرشادي%' ORDER BY id").fetchall()
        conn.close()
        self.assertEqual([row[0] for row in rows], ["مذكرة.docx", "تقرير.docx"])
        self.assertEqual([row[1] for row in rows], ["", ""], "لا تنقية نصوص ولا نص مستخرج")
        self.assertIn("نموذج استرشادي", rows[0][2])

    def test_clear_library_needs_the_exact_phrase(self):
        r = self.client.post("/api/legal/clear-library", headers=self.h, data={"confirm_text": "نعم"})
        self.assertEqual(r.status_code, 400)

    def test_clear_library_removes_only_the_library_and_backs_up_first(self):
        conn = sqlite3.connect(self.main.DB_NAME)
        conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) "
                     "VALUES ('مرجع قانوني مودع للمراجعة','','كتاب','')")
        ref_id = conn.execute("SELECT id FROM reference_docs ORDER BY id DESC LIMIT 1").fetchone()[0]
        conn.execute("INSERT INTO reference_sources (reference_id, filename, mime_type, sha256, file_bytes, folder_path) "
                     "VALUES (?,?,?,?,?,?)", (ref_id, "كتاب.pdf", "application/pdf", "abc", b"bytes", "قوانين"))
        conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) "
                     "VALUES ('نموذج استرشادي مودع للمراجعة','','نموذج','')")
        conn.execute("INSERT INTO memo_documents (subject) VALUES ('مذكرة محفوظة')")
        conn.commit()
        conn.close()

        preview = self.client.get("/api/legal/clear-preview", headers=self.h).json()
        self.assertEqual(preview["references"], 1)
        self.assertEqual(preview["files"], 1)
        self.assertEqual(preview["templates"], 1)

        r = self.client.post("/api/legal/clear-library", headers=self.h,
                             data={"confirm_text": "حذف المكتبة"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["deleted_references"], 1)
        self.assertEqual(body["deleted_files"], 1)
        self.assertTrue(os.path.isfile(body["backup"]), "نسخة احتياطية قبل الحذف")
        self.assertGreater(os.path.getsize(body["backup"]), 0)

        conn = sqlite3.connect(self.main.DB_NAME)
        library = conn.execute("SELECT COUNT(*) FROM reference_docs WHERE doc_type = 'مرجع قانوني مودع للمراجعة'").fetchone()[0]
        seeded = conn.execute("SELECT COUNT(*) FROM reference_docs WHERE doc_type = 'تعليمات قضائية'").fetchone()[0]
        templates = conn.execute("SELECT COUNT(*) FROM reference_docs WHERE doc_type LIKE '%نموذج استرشادي%'").fetchone()[0]
        memos = conn.execute("SELECT COUNT(*) FROM memo_documents").fetchone()[0]
        sources = conn.execute("SELECT COUNT(*) FROM reference_sources").fetchone()[0]
        conn.close()
        self.assertEqual(library, 0)
        self.assertEqual(seeded, 1, "المرجع المبني داخل البرنامج يبقى")
        self.assertEqual(templates, 1, "النماذج لا تُمس")
        self.assertEqual(memos, 1, "المذكرات لا تُمس")
        self.assertEqual(sources, 1, "ملف المرجع المبني فقط")


if __name__ == "__main__":
    unittest.main(verbosity=2)
