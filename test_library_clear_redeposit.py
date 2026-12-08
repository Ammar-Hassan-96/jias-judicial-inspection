# -*- coding: utf-8 -*-
"""تفريغ المكتبة ثم إعادة إيداع الأرشيف: النص المقروء وخريطة المواد يعودان، ومرتين على التوالي.

الخطأ الذي يحرسه هذا الملف: صف النص المشتق كان يُقرأ كأن السجل اشتُق، فيبقى الصف «جاهز»
بلا وحدات خريطة، ويظهر الملف بعد التفريغ وإعادة الإيداع بلا نص ولا خريطة، ولا شيء يعيد بناءه.
"""
import io
import os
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

PASSWORD = "Synthetic-Pass-2026!"
CLEAR_PHRASE = "حذف المكتبة"
FILE_NAME = "مادة.txt"
BODY = ("المادة الأولى: نص. "
        "المادة الثانية: يختص التفتيش بفحص أعمال القضاة ودرجة كفايتهم في العمل. " * 4)


def _client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app), main


class ClearAndRedeposit(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.mkdtemp(prefix="jias-clear-")
        os.environ["JIAS_DATA_DIR"] = self._dir
        for mod in [m for m in list(sys.modules) if m == "main" or m.startswith("jias_parts")]:
            sys.modules.pop(mod, None)
        self.client, self.main = _client()
        self.client.__enter__()
        token = self.client.post("/api/vault/setup-or-verify", json={"password": PASSWORD}).json()["token"]
        self.h = {"X-Vault-Token": token}
        import secure_database
        self.db = secure_database

    def tearDown(self):
        try:
            self.client.__exit__(None, None, None)
        except Exception:
            pass

    def _zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("المكتبة/قوانين/" + FILE_NAME, BODY.encode("utf-8"))
        return buf.getvalue()

    def _deposit(self):
        r = self.client.post("/api/legal/deposit", headers=self.h,
                             files={"file": ("lib.zip", self._zip(), "application/zip")})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["saved_count"], 1, r.text)
        refs = self.client.get("/api/references/list", headers=self.h).json()["references"]
        found = [x for x in refs if x["title"] == FILE_NAME]
        self.assertEqual(len(found), 1, refs)
        return found[0]["id"]

    def _derive(self):
        """خطوة الاشتقاق نفسها، بلا عامل خلفي: العامل متوقف في الاختبار."""
        self.main.DERIVED_OCR_ENABLED = True
        self.main._derived_ocr_once(limit=25)

    def _counts(self, ref_id):
        conn = self.db.connect(self.main.DB_NAME)
        try:
            units = conn.execute("SELECT COUNT(*) FROM reference_units WHERE reference_id=?",
                                 (ref_id,)).fetchone()[0]
            texts = conn.execute("SELECT COALESCE(text,'') FROM reference_derived_text "
                                 "WHERE reference_id=? AND status='ready'", (ref_id,)).fetchall()
        finally:
            conn.close()
        return int(units or 0), sum(len(t[0] or "") for t in texts)

    def _clear(self):
        r = self.client.post("/api/legal/clear-library", headers=self.h,
                             data={"confirm_text": CLEAR_PHRASE})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["deleted_references"], 1, r.text)

    def _record_with_ready_text_and_no_units(self):
        """الحالة التي يتركها التفريغ: ملف محفوظ، وصف نص «جاهز»، وبلا وحدات خريطة."""
        conn = self.db.connect(self.main.DB_NAME)
        try:
            cur = conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content, folder_path, "
                "doc_code, import_mode) VALUES ('مرجع قانوني مودع للمراجعة','قوانين',?,'','قوانين','','as-is')",
                (FILE_NAME,))
            ref_id = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO reference_sources (reference_id, filename, mime_type, sha256, file_bytes, "
                "folder_path) VALUES (?,?,'text/plain',?,?,'قوانين')",
                (ref_id, FILE_NAME, "0" * 64, BODY.encode("utf-8")))
            conn.execute(
                "INSERT INTO reference_derived_text (reference_id, source_id, filename, text, search_text, "
                "status, updated_at) VALUES (?,0,?,?,?,'ready','')",
                (ref_id, FILE_NAME, BODY, self.main._norm_search_text(BODY)))
            conn.commit()
        finally:
            conn.close()
        return ref_id

    def test_text_and_map_come_back_after_clear_and_redeposit_twice(self):
        # شاشة المكتبة تُفتح قبل التفريغ كما في الاستخدام العادي: تستهلك مهلة إعادة الإدراج،
        # فلا يصح أن يعتمد عودة النص على تلك المهلة.
        self.client.get("/api/references/list", headers=self.h)
        for cycle in (1, 2):
            ref_id = self._deposit()
            self._derive()
            units, chars = self._counts(ref_id)
            self.assertGreater(units, 0, f"دورة {cycle}: صف نص جاهز بلا وحدات خريطة")
            self.assertGreater(chars, 0, f"دورة {cycle}: لا نص مقروء للملف المودع")
            items = self.client.get("/api/references/%d/derived-text" % ref_id, headers=self.h).json()["items"]
            self.assertTrue(items, f"دورة {cycle}: لا صف نص مشتق")
            self.assertEqual(items[0]["status"], "ready", items)
            self.assertGreater(items[0]["chars"], 0, items)
            library = self.client.get("/api/legal/map", headers=self.h).json()
            self.assertEqual(library["no_map_count"], 0, f"دورة {cycle}: سجل بنص بلا خريطة مواد")
            self._clear()
            self.assertEqual(
                self.client.get("/api/legal/clear-preview", headers=self.h).json()["references"], 0)

    def test_derive_step_rebuilds_a_ready_row_without_units(self):
        ref_id = self._record_with_ready_text_and_no_units()
        self.assertEqual(self._counts(ref_id)[0], 0, "التهيئة: لا وحدات قبل خطوة الاشتقاق")
        self._derive()
        self.assertGreater(self._counts(ref_id)[0], 0, "خطوة الاشتقاق اعتبرت الصف الجاهز مشتقًا وسكتت")

    def test_derived_text_endpoint_rebuilds_missing_units(self):
        ref_id = self._record_with_ready_text_and_no_units()
        body = self.client.get("/api/references/%d/derived-text" % ref_id, headers=self.h).json()
        self.assertTrue(body["items"], body)
        self.assertEqual(body["items"][0]["status"], "ready", body)
        self.assertGreater(self._counts(ref_id)[0], 0, "الحالة عُرضت كما هي بلا إصلاح")

    def test_derived_text_endpoint_queues_a_record_that_has_no_row(self):
        # ملف محفوظ بلا أي صف نص مشتق: يُدخل الطابور بدل أن يبقى بلا نص إلى الأبد
        conn = self.db.connect(self.main.DB_NAME)
        try:
            cur = conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content, folder_path, "
                "doc_code, import_mode) VALUES ('مرجع قانوني مودع للمراجعة','قوانين',?,'','قوانين','','as-is')",
                (FILE_NAME,))
            ref_id = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO reference_sources (reference_id, filename, mime_type, sha256, file_bytes, "
                "folder_path) VALUES (?,?,'text/plain',?,?,'قوانين')",
                (ref_id, FILE_NAME, "1" * 64, BODY.encode("utf-8")))
            conn.commit()
        finally:
            conn.close()
        items = self.client.get("/api/references/%d/derived-text" % ref_id, headers=self.h).json()["items"]
        self.assertTrue(items, "لم يُدخل السجل في طابور النص المشتق")
        self.assertEqual(items[0]["status"], "pending", items)


if __name__ == "__main__":
    unittest.main(verbosity=2)
