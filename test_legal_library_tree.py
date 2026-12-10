# -*- coding: utf-8 -*-
"""المكتبة القانونية: رفع ZIP بفولدراته، شجرة الفولدرات، والملف الأصلي كما هو، والقديم محفوظ في فرعه."""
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

# 2) الرفع والاستعراض: ZIP بفولدرات متداخلة، الملف الأصلي كما هو، وفحوص أمان ZIP
FLOW = """
import hashlib, io, json, os, sys, zipfile
sys.path.insert(0, __HERE__)
# الاستخراج يعمل في عامل خلفي. ننتظر نتيجته بمهلة بدل قراءتها فورًا: القراءة الفورية
# كانت تسبق العامل على جهاز أبطأ فيخرج النص فارغًا ويظهر كأن الملف بلا نص.
# وبعض ملفات الاختبار الأخرى تُعطّل الاستخراج في بيئة العملية (JIAS_DERIVED_OCR=0)، وبيئة
# الأب تُورَّث لهذه العملية، فيبقى الصف «pending» إلى الأبد. نُثبّت التشغيل هنا صراحةً.
os.environ["JIAS_DERIVED_OCR"] = "1"
from fastapi.testclient import TestClient
import main
main.DERIVED_OCR_ENABLED = True
c = TestClient(main.app)
out = {}

LAW_BYTES = ("المادة الأولى: يسري هذا القانون على القضاة. " * 20).encode("utf-8")

with c:
    tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
    h = {"X-Vault-Token": tok}
    out["baseline"] = len(c.get("/api/references/list", headers=h).json()["references"])   # المرجع المزروع مع البرنامج قبل أي رفع
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        # الفولدر الأعلى اسمه نفس اسم المكتبة: يُشال وتُرفع محتوياته للجذر
        z.writestr("المكتبة القانونية/القوانين/قانون السلطة القضائية 46 لسنة 1972.txt", LAW_BYTES)
        z.writestr("المكتبة القانونية/القوانين/قانون الإجراءات الجنائية.txt", "مادة تجريبية في الإجراءات. " * 20)
        z.writestr("المكتبة القانونية/التعليمات/تعليمات التفتيش/تعليمات 2019.txt", "تعليمات التفتيش القضائي. " * 20)
        z.writestr("المكتبة القانونية/ملفات/نموذج قديم.docm", "امتداد غير شائع لكنه ملفه")
        z.writestr("ملف في جذر المكتبة.txt", "ملف في جذر الأرشيف. " * 20)
    payload = buf.getvalue()
    r = c.post("/api/legal/deposit", headers=h, files={"file": ("library.zip", payload, "application/zip")})
    out["deposit_status"] = r.status_code
    out["deposit"] = r.json()
    refs = c.get("/api/references/list", headers=h).json()["references"]
    out["refs"] = [{"id": x["id"], "title": x["title"], "folder": x["folder_path"], "snippet_len": len(x["snippet"]),
                    "content_length": x["content_length"], "doc_code": x["doc_code"],
                    "import_mode": x["import_mode"],
                    # المحتوى المخزَّن في صف المرجع نفسه، لا الطول المعروض (الذي يجمع النص المشتق)
                    "stored_content_len": len(c.get("/api/references/%d/review" % x["id"],
                                                    headers=h).json().get("content") or "")}
                   for x in refs]
    law = [x for x in refs if x["title"] == "قانون السلطة القضائية 46 لسنة 1972.txt"][0]
    review = c.get("/api/references/%d/review" % law["id"], headers=h).json()
    src = review["sources"][0]
    out["stored"] = {"filename": src["filename"], "sha256": src["sha256"],
                     "bytes_sha256": hashlib.sha256(
                         c.get("/api/references/%d/sources/%d" % (law["id"], src["id"]), headers=h).content
                     ).hexdigest(),
                     "upload_sha256": hashlib.sha256(LAW_BYTES).hexdigest()}
    def _wait_text(ref_id, timeout=240.0):
        # يُشغّل الاستخراج صراحةً حتى حالة نهائية، لا ينام على أمل أن يحدث
        import time
        deadline = time.time() + timeout
        terminal = ("ready", "failed", "no_text", "unsupported", "no_file")
        text = ""
        while time.time() < deadline:
            text = c.get("/api/references/%d/text" % ref_id, headers=h).json().get("content") or ""
            if text.strip():
                return text
            main._derived_ocr_once(limit=50)
            state = c.get("/api/references/%d/derived-text" % ref_id, headers=h).json()
            statuses = [str(i.get("status") or "") for i in (state.get("items") or [])]
            if statuses and all(s in terminal for s in statuses):
                return c.get("/api/references/%d/text" % ref_id, headers=h).json().get("content") or ""
            time.sleep(0.2)
        return text
    out["full_text"] = _wait_text(law["id"])
    if not out["full_text"].strip():
        # عند الفشل نحمل حالة الاستخراج نفسها: الحالة والملاحظة تُسمّي السبب بدل نص فارغ
        out["derived_state"] = c.get("/api/references/%d/derived-text" % law["id"], headers=h).json()
    other = io.BytesIO()
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("أرشيف 2025/أحكام/حكم 12 لسنة 2025.txt", "منطوق الحكم. " * 10)
    c.post("/api/legal/deposit", headers=h, files={"file": ("other.zip", other.getvalue(), "application/zip")})
    out["other_ref"] = [{"title": x["title"], "folder": x["folder_path"]}
                        for x in c.get("/api/references/list", headers=h).json()["references"]
                        if x["title"] == "حكم 12 لسنة 2025.txt"]
    again = c.post("/api/legal/deposit", headers=h, files={"file": ("library.zip", payload, "application/zip")})
    out["repeat"] = again.json()
    single = c.post("/api/legal/deposit", headers=h, files={"file": ("مرجع مفرد.txt", "نص المرجع المفرد. ".encode("utf-8"), "text/plain")})
    out["single"] = single.json()
    single_refs = [x for x in c.get("/api/references/list", headers=h).json()["references"] if x["title"] == "مرجع مفرد.txt"]
    out["single_ref"] = [{"folder": x["folder_path"], "content_length": x["content_length"]} for x in single_refs]
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../خارج المكتبة.txt", "نص")
    out["traversal_status"] = c.post("/api/legal/deposit", headers=h, files={"file": ("bad.zip", bad.getvalue(), "application/zip")}).status_code
    huge = io.BytesIO()
    with zipfile.ZipFile(huge, "w") as z:
        for i in range(5001):        # الحد الافتراضي 5000 ملف؛ 5001 تتجاوزه فيُرفض الأرشيف كله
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
        self.assertEqual(by_title["قانون السلطة القضائية 46 لسنة 1972.txt"]["folder"], "القوانين")
        self.assertEqual(by_title["تعليمات 2019.txt"]["folder"], "التعليمات/تعليمات التفتيش")
        self.assertEqual(by_title["ملف في جذر المكتبة.txt"]["folder"], "")
        self.assertEqual(self.out["deposit"]["saved_count"], 5)
        self.assertEqual(self.out["deposit"]["folder_count"], 4)   # الجذر + القوانين + التعليمات/تعليمات التفتيش + ملفات

    def test_file_name_is_kept_exactly_with_its_extension(self):
        titles = {ref["title"] for ref in self.out["refs"]}
        self.assertIn("قانون الإجراءات الجنائية.txt", titles)
        self.assertIn("نموذج قديم.docm", titles, "كل امتداد يدخل كما هو")
        for ref in self.out["refs"]:
            if ref["folder"].startswith("المكتبة") or ref["folder"] in ("القوانين", "التعليمات/تعليمات التفتيش", "ملفات"):
                self.assertRegex(ref["title"], r"\.[A-Za-z0-9]+$", titles)

    def test_no_generated_code_and_no_extracted_text(self):
        """المستورد كما هو: لا كود مُولّد، ولا نص يُكتب في صف المرجع.

        كان الفحص يقرأ `content_length`، وهو يجمع النص المخزَّن مع النص المشتق. فكان يمر
        فقط لأن الاستخراج الخلفي لم يكن قد انتهى بعد، ويسقط على جهاز أسرع أو أبطأ بلا
        علاقة بالثابت المطلوب. الثابت الحقيقي: صف المرجع لا يُكتب فيه نص؛ النص المشتق
        يعيش في جدول reference_derived_text (وهو ما يفحصه test_original_file_is_stored_byte_for_byte).
        """
        for ref in self.out["refs"]:
            if ref["import_mode"] == "as-is":
                self.assertEqual(ref["doc_code"], "", "لا كود مُولّد في المرجع المستورد كما هو")
                self.assertEqual(ref["stored_content_len"], 0,
                                 "الملف المستورد كما هو لا يُكتب فيه نص: النص المشتق في جدول منفصل")

    def test_original_file_is_stored_byte_for_byte(self):
        stored = self.out["stored"]
        self.assertEqual(stored["filename"], "قانون السلطة القضائية 46 لسنة 1972.txt")
        self.assertEqual(stored["sha256"], stored["upload_sha256"])
        self.assertEqual(stored["bytes_sha256"], stored["upload_sha256"], "الملف المحفوظ هو نفسه المرفوع")
        # النص المعروض هو نص الملف نفسه مستخرجًا آليًا (الملف محفوظ بايتاته كما هي)
        self.assertIn("المادة الأولى", self.out["full_text"],
                      "النص الكامل يظهر من الملف المحفوظ. حالة الاستخراج: %s"
                      % json.dumps(self.out.get("derived_state"), ensure_ascii=False))

    def test_archive_top_folder_with_other_name_is_kept(self):
        self.assertEqual(self.out["other_ref"], [{"title": "حكم 12 لسنة 2025.txt", "folder": "أرشيف 2025/أحكام"}])

    def test_repeat_upload_is_saved_again_not_skipped(self):
        self.assertEqual(self.out["repeat"]["saved_count"], 5)
        self.assertEqual(self.out["repeat"]["skipped_count"], 0, "المكرر مشكلة العميل، ولا يُستبعد ملف")

    def test_single_file_lands_at_library_root(self):
        self.assertEqual(self.out["single"]["saved_count"], 1)
        self.assertEqual(self.out["single_ref"][0]["folder"], "")
        self.assertEqual(self.out["single_ref"][0]["content_length"], 0)

    def test_zip_safety_checks_still_apply(self):
        self.assertEqual(self.out["traversal_status"], 400)
        self.assertEqual(self.out["too_many_status"], 413)
        # 5 من الأرشيف + 5 في الرفع الثاني + المفرد + أرشيف «أرشيف 2025»، ولا شيء من الملفين المرفوضين
        self.assertEqual(self.out["count_after_rejects"], self.out["baseline"] + 12)


if __name__ == "__main__":
    unittest.main()
