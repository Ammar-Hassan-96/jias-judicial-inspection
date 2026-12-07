# -*- coding: utf-8 -*-
"""المكتبة القانونية: رفع ZIP بفولدراته، شجرة الفولدرات، النص الكامل، والقديم محفوظ في فرعه."""
import json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))

# 1) ترحيل السجلات القديمة: كل سجل قديم يروح فرع «المكتبة السابقة» بفولدر باسم تصنيفه القديم
MIGRATE = """
import os, sys
sys.path.insert(0, __HERE__)
import main, secure_database as sd
conn = sd.connect(main.DB_NAME)
rows = [
    ("نص قانوني", "القوانين", "قانون السلطة القضائية 46 لسنة 1972"),
    ("مرجع قانوني مودع للمراجعة", "", "مرجع قديم بلا تصنيف"),
    ("نموذج استرشادي مودع للمراجعة", "نماذج الفحوص", "نموذج فحص"),
]
for doc_type, sub, title in rows:
    conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
                 (doc_type, sub, title, "نص تجريبي"))
conn.execute("DELETE FROM app_seed_state WHERE seed_key=?", (main._LEGACY_LIBRARY_BRANCH_MARK,))
conn.commit(); conn.close()
main._assign_legacy_library_branch()
conn = sd.connect(main.DB_NAME)
for title, folder in conn.execute("SELECT title, COALESCE(folder_path,'') FROM reference_docs ORDER BY id"):
    print("%s|%s" % (title, folder))
conn.close()
""".replace("__HERE__", repr(HERE))

# 2) الرفع والاستعراض: ZIP بفولدرات متداخلة، النص الكامل، وتخطي المكرر، وفحوص أمان ZIP
FLOW = """
import io, json, sys, zipfile
sys.path.insert(0, __HERE__)
from fastapi.testclient import TestClient
import main
c = TestClient(main.app)
out = {}
with c:
    tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Library-2026!"}).json()["token"]
    h = {"X-Vault-Token": tok}
    out["baseline"] = len(c.get("/api/references/list", headers=h).json()["references"])   # المرجع المزروع مع البرنامج قبل أي رفع
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        # الفولدر الأعلى اسمه نفس اسم المكتبة: يُشال وتُرفع محتوياته للجذر
        z.writestr("المكتبة القانونية/القوانين/قانون السلطة القضائية 46 لسنة 1972.txt", "المادة الأولى: يسري هذا القانون على القضاة. " * 20)
        z.writestr("المكتبة القانونية/القوانين/قانون الإجراءات الجنائية.txt", "مادة تجريبية في الإجراءات. " * 20)
        z.writestr("المكتبة القانونية/التعليمات/تعليمات التفتيش/تعليمات 2019.txt", "تعليمات التفتيش القضائي. " * 20)
        z.writestr("ملف في جذر المكتبة.txt", "ملف في جذر الأرشيف. " * 20)
    payload = buf.getvalue()
    r = c.post("/api/legal/deposit", headers=h, files={"file": ("library.zip", payload, "application/zip")})
    out["deposit_status"] = r.status_code
    out["deposit"] = r.json()
    refs = c.get("/api/references/list", headers=h).json()["references"]
    out["refs"] = [{"title": x["title"], "folder": x["folder_path"], "snippet_len": len(x["snippet"]),
                    "content_length": x["content_length"]} for x in refs]
    long_ref = max(refs, key=lambda x: x["content_length"])
    out["full_text"] = c.get("/api/references/%d/text" % long_ref["id"], headers=h).json()["content"]
    other = io.BytesIO()
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("أرشيف 2025/أحكام/حكم 12 لسنة 2025.txt", "منطوق الحكم. " * 10)
    c.post("/api/legal/deposit", headers=h, files={"file": ("other.zip", other.getvalue(), "application/zip")})
    out["other_ref"] = [{"title": x["title"], "folder": x["folder_path"]}
                        for x in c.get("/api/references/list", headers=h).json()["references"]
                        if x["title"] == "حكم 12 لسنة 2025"]
    again = c.post("/api/legal/deposit", headers=h, files={"file": ("library.zip", payload, "application/zip")})
    out["repeat"] = again.json()
    single = c.post("/api/legal/deposit", headers=h, files={"file": ("مرجع مفرد.txt", "نص المرجع المفرد. ".encode("utf-8"), "text/plain")})
    out["single"] = single.json()
    single_refs = [x for x in c.get("/api/references/list", headers=h).json()["references"] if x["title"] == "مرجع مفرد"]
    out["single_ref"] = [{"folder": x["folder_path"], "content_length": x["content_length"]} for x in single_refs]
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../خارج المكتبة.txt", "نص")
    out["traversal_status"] = c.post("/api/legal/deposit", headers=h, files={"file": ("bad.zip", bad.getvalue(), "application/zip")}).status_code
    huge = io.BytesIO()
    with zipfile.ZipFile(huge, "w") as z:
        for i in range(501):
            z.writestr("مجلد/ملف-%d.txt" % i, "نص")
    out["too_many_status"] = c.post("/api/legal/deposit", headers=h, files={"file": ("huge.zip", huge.getvalue(), "application/zip")}).status_code
    out["count_after_rejects"] = len(c.get("/api/references/list", headers=h).json()["references"])
print("RESULT_JSON=" + json.dumps(out, ensure_ascii=False))
""".replace("__HERE__", repr(HERE))


def _run(script):
    data = tempfile.mkdtemp(prefix="jias-lib-")
    env = dict(os.environ, JIAS_DATA_DIR=data, JIAS_KEY_STORAGE="file", JIAS_AUTO_MODEL="0")
    try:
        result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
    finally:
        shutil.rmtree(data, ignore_errors=True)
    return result


class LegacyLibraryBranch(unittest.TestCase):
    def test_old_records_move_to_clear_default_branch(self):
        result = _run(MIGRATE)
        self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1500:])
        rows = dict(line.split("|", 1) for line in result.stdout.splitlines() if "|" in line)
        self.assertEqual(rows["قانون السلطة القضائية 46 لسنة 1972"], "المكتبة السابقة / القوانين")
        self.assertEqual(rows["مرجع قديم بلا تصنيف"], "المكتبة السابقة")
        self.assertEqual(rows["نموذج فحص"], "")   # النماذج الاسترشادية ليست من شجرة المكتبة


class LibraryFolders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = _run(FLOW)
        assert cls.result.returncode == 0, (cls.result.stdout + cls.result.stderr)[-2000:]
        line = [l for l in cls.result.stdout.splitlines() if l.startswith("RESULT_JSON=")][0]
        cls.out = json.loads(line.split("=", 1)[1])

    def test_zip_keeps_folder_structure_and_file_names(self):
        self.assertEqual(self.out["deposit_status"], 200, self.out["deposit"])
        by_title = {ref["title"]: ref for ref in self.out["refs"]}
        self.assertEqual(by_title["قانون السلطة القضائية 46 لسنة 1972"]["folder"], "القوانين")
        self.assertEqual(by_title["تعليمات 2019"]["folder"], "التعليمات/تعليمات التفتيش")
        self.assertEqual(by_title["ملف في جذر المكتبة"]["folder"], "")
        self.assertEqual(self.out["deposit"]["saved_count"], 4)
        self.assertEqual(self.out["deposit"]["folder_count"], 3)

    def test_titles_drop_the_file_extension(self):
        titles = {ref["title"] for ref in self.out["refs"]}
        self.assertIn("قانون الإجراءات الجنائية", titles)
        self.assertFalse([t for t in titles if t.endswith(".txt")], titles)

    def test_archive_top_folder_with_other_name_is_kept(self):
        self.assertEqual(self.out["other_ref"], [{"title": "حكم 12 لسنة 2025", "folder": "أرشيف 2025/أحكام"}])

    def test_full_text_is_reachable_and_not_truncated(self):
        snippet = [r for r in self.out["refs"] if r["title"] == "قانون السلطة القضائية 46 لسنة 1972"][0]
        self.assertLessEqual(snippet["snippet_len"], 180)          # القائمة تعرض مقتطفًا فقط
        self.assertGreater(snippet["content_length"], 180)          # والنص الكامل محفوظ كاملًا
        self.assertGreater(len(self.out["full_text"]), 180)
        self.assertIn("المادة الأولى", self.out["full_text"])

    def test_repeat_upload_is_skipped_not_duplicated(self):
        self.assertEqual(self.out["repeat"]["saved_count"], 0)
        self.assertEqual(self.out["repeat"]["skipped_count"], 4)

    def test_single_file_lands_at_library_root(self):
        self.assertEqual(self.out["single"]["saved_count"], 1)
        self.assertEqual(self.out["single_ref"][0]["folder"], "")

    def test_zip_safety_checks_still_apply(self):
        self.assertEqual(self.out["traversal_status"], 400)
        self.assertEqual(self.out["too_many_status"], 413)
        # 4 من الأرشيف + المرجع المفرد + المرجع المزروع مع البرنامج، ولا شيء من الملفين المرفوضين
        self.assertEqual(self.out["count_after_rejects"], self.out["baseline"] + 6)   # + ملف أرشيف «أرشيف 2025»


if __name__ == "__main__":
    unittest.main()
