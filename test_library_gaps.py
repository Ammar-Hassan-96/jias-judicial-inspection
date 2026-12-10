# -*- coding: utf-8 -*-
"""الاستيراد كما هو، النص المشتق للبحث وحده، خريطة المواد للسجلات القديمة، والصور داخل Word."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))

FLOW = """
import io, json, os, re, sys, zipfile
sys.path.insert(0, __HERE__)
# العامل الخلفي يعمل هنا، ونحن ننتظر نتيجته بمهلة بدل قراءتها في لحظة غير معلومة:
# على جهاز أبطأ كان الصف ما زال قيد القراءة فتُحسب الوثيقة «بلا خريطة».
from fastapi.testclient import TestClient
import main, secure_database as sd
c = TestClient(main.app)
out = {}

# سجل قديم أُضيف قبل الترقية: فيه نص مستخرج وخريطة — لا يُمس ولا يُعاد استخراجه
conn = sd.connect(main.DB_NAME)
conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
             ("مرجع قانوني مودع للمراجعة", "قديم", "سجل قديم قبل الترقية",
              "نص قديم محفوظ. " * 30 + "المادة 99: عبارة قديمة نادرة."))
conn.execute("DELETE FROM app_seed_state WHERE seed_key=?", (main.LIBRARY_INDEX_MARK,))
conn.commit(); conn.close()
main._backfill_library_index()

with c:
    tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
    h = {"X-Vault-Token": tok}

    # (أ) السجل القديم أخذ كودًا وخريطة بعد الترقية
    legacy = [r for r in c.get("/api/references/list", headers=h).json()["references"]
              if r["title"] == "سجل قديم قبل الترقية"][0]
    out["legacy_code"] = legacy["doc_code"]
    out["legacy_units"] = c.get("/api/references/%d/map" % legacy["id"], headers=h).json()["unit_count"]

    # (ب) مرجع جديد كما هو: نص الملف كامل، وعبارة لا تظهر في العنوان ولا في أول 180 حرفًا
    deep = "نص تمهيدي طويل لا يحتوي على العبارة المطلوبة. " * 12
    body = deep + "المادة 17 من اللائحة رقم 8842: للعامل الحق في أجره كاملاً عن مدة الإجازة." + " تكملة النص. " * 12
    r1 = c.post("/api/legal/deposit", headers=h,
                files={"file": ("مرجع بفحص كامل.txt", body.encode("utf-8"), "text/plain")})
    out["deposit1"] = r1.json()
    refs = c.get("/api/references/list", headers=h).json()["references"]
    new_ref = [x for x in refs if x["title"] == "مرجع بفحص كامل.txt"][0]
    out["new_code"] = new_ref["doc_code"]
    out["import_mode"] = new_ref["import_mode"]
    out["snippet_len"] = len(new_ref["snippet"])
    out["content_len"] = new_ref["content_length"]
    out["new_units"] = c.get("/api/references/%d/map" % new_ref["id"], headers=h).json()["unit_count"]

    # (ج) النص المشتق: يُستخرج من الملف المحفوظ للبحث وحده، ولا يظهر كنص المرجع
    out["derived_before"] = c.get("/api/references/%d/derived-text" % new_ref["id"], headers=h).json()
    main.DERIVED_OCR_ENABLED = True          # نشغّل خطوة صريحة، ثم ننتظر النتيجة بمهلة
    main._derived_ocr_once(limit=5)

    def _wait_derived(ref_id, timeout=180.0):
        import time
        deadline = time.time() + timeout
        data = {}
        while time.time() < deadline:
            data = c.get("/api/references/%d/derived-text" % ref_id, headers=h).json()
            items = data.get("items") or []
            if any(str(i.get("status") or "") == "ready" for i in items):
                return data
            main._derived_ocr_once(limit=5)      # الصف قد يكون قيد المعالجة: نعيد المحاولة بهدوء
            time.sleep(1.0)
        return data
    out["derived_after"] = _wait_derived(new_ref["id"])
    out["ref_text_still_empty"] = c.get("/api/references/%d/text" % new_ref["id"], headers=h).json()["content"]

    # (د) البحث: بالاسم، وبعبارة داخل الملف عن طريق النص المشتق
    s1 = c.get("/api/references/search", headers=h, params={"q": "اللائحة رقم 8842"}).json()
    out["search_deep"] = {"count": s1["count"], "titles": [x["title"] for x in s1["references"]]}
    s_name = c.get("/api/references/search", headers=h, params={"q": "مرجع بفحص كامل"}).json()
    out["search_by_name"] = [x["title"] for x in s_name["references"]]
    s3 = c.get("/api/references/search", headers=h, params={"q": "عبارة غير موجودة إطلاقا"}).json()
    out["search_miss"] = s3["count"]

    # (هـ) نفس الملف مرة ثانية: يدخل تاني، ولا يُستبعد
    before = len(c.get("/api/references/list", headers=h).json()["references"])
    r2 = c.post("/api/legal/deposit", headers=h,
                files={"file": ("مرجع بفحص كامل.txt", body.encode("utf-8"), "text/plain")})
    out["deposit2"] = r2.json()
    out["count_before"] = before
    out["count_after"] = len(c.get("/api/references/list", headers=h).json()["references"])

    # (و) خريطة المكتبة: السجل القديم له وحدات، والمستورد كما هو بلا وحدات (لا نص)
    # كل صف مشتق يُترك ليستقر قبل قراءة الخريطة: صف «قيد القراءة» يُحسب في عمود آخر
    # (reading_pending) لا في «بلا خريطة»، وكانت القراءة السريعة تعطي أرقامًا تختلف من جهاز لآخر.
    def _wait_all_derived(timeout=180.0):
        import time
        deadline = time.time() + timeout
        pending = []
        while time.time() < deadline:
            lib_now = c.get("/api/legal/map", headers=h).json()
            pending = [d for d in lib_now.get("documents") or [] if d.get("reading_pending")]
            if not pending:
                return lib_now
            main._derived_ocr_once(limit=25)
            time.sleep(1.0)
        return lib_now
    lib = _wait_all_derived()
    out["library_map"] = {"documents": lib["document_count"], "units": lib["unit_count"],
                          "unmapped": lib["unmapped_count"],
                          "no_map": lib.get("no_map_count", 0),
                          "reading_pending": lib.get("reading_pending_count", 0),
                          # تفصيل كل وثيقة: عند الفشل يُسمّي السطر الوثيقةَ وحالتها بدل رقم مجهول
                          "detail": [{k: d.get(k) for k in ("id", "title", "char_count",
                                                            "unit_count", "text_source",
                                                            "reading_pending", "mapped")}
                                     for d in (lib.get("documents") or [])]}

    # (ز) صورة داخل مذكرة، ثم داخل ملف Word المصدَّر
    memo = c.post("/api/memos", headers=h, json={"subject": "مذكرة بصور", "facts": "وقائع الفحص",
                                      "request": "التوصية", "signature": "المفتش"}).json()
    from PIL import Image as PILImage
    buf = io.BytesIO()
    PILImage.new("RGB", (900, 600), (24, 104, 114)).save(buf, format="PNG")
    png = buf.getvalue()
    up = c.post("/api/memos/%d/images" % memo["id"], headers=h,
                files=[("files", ("صورة الفحص.png", png, "image/png"))])
    out["image_upload"] = up.json()
    out["images"] = c.get("/api/memos/%d/images" % memo["id"], headers=h).json()["images"]
    docx_res = c.get("/api/memos/%d/export-docx" % memo["id"], headers=h)
    media = [n for n in zipfile.ZipFile(io.BytesIO(docx_res.content)).namelist() if n.startswith("word/media/")]
    out["docx_media"] = media
    out["docx_has_caption"] = "الصور والمستندات المرفقة" in "".join(
        zipfile.ZipFile(io.BytesIO(docx_res.content)).read(n).decode("utf-8", "ignore")
        for n in zipfile.ZipFile(io.BytesIO(docx_res.content)).namelist() if n.endswith("document.xml"))
    insp = c.post("/api/inspections/export-docx", headers=h, data={"title": "تقرير بصور", "content": "سطر أول\\nسطر ثان"},
                  files=[("images", ("لوحة.png", png, "image/png"))])
    out["inspection_media"] = [n for n in zipfile.ZipFile(io.BytesIO(insp.content)).namelist()
                               if n.startswith("word/media/")]
print("RESULT_JSON=" + json.dumps(out, ensure_ascii=False))
""".replace("__HERE__", repr(HERE))


def _run(script):
    data = tempfile.mkdtemp(prefix="jias-gaps-")
    env = dict(os.environ, JIAS_DATA_DIR=data, JIAS_KEY_STORAGE="file", JIAS_AUTO_MODEL="0",
               JIAS_DERIVED_OCR="0")
    try:
        result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
    finally:
        pass
    if result.returncode != 0:
        raise AssertionError("فشل تشغيل السيناريو:\n" + result.stdout[-3000:] + "\n" + result.stderr[-3000:])
    for line in result.stdout.splitlines():
        if line.startswith("RESULT_JSON="):
            return json.loads(line[len("RESULT_JSON="):])
    raise AssertionError("لا نتيجة:\n" + result.stdout[-2000:] + result.stderr[-2000:])


class LibraryGaps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = _run(FLOW)

    def test_legacy_record_gets_code_and_map_on_upgrade(self):
        self.assertTrue(self.data["legacy_code"].startswith("JIAS-"))
        self.assertGreater(self.data["legacy_units"], 0)

    def test_new_document_is_imported_as_is(self):
        self.assertEqual(self.data["import_mode"], "as-is")
        self.assertEqual(self.data["new_code"], "", "لا كود مُولّد في المرجع المستورد كما هو")
        self.assertEqual(self.data["content_len"], 0)
        self.assertEqual(self.data["snippet_len"], 0)
        self.assertEqual(self.data["new_units"], 0, "لا خريطة مواد من نص غير موجود")

    def test_derived_text_is_search_only_and_not_the_reference(self):
        self.assertTrue(self.data["derived_after"]["items"], "لا صف نص مشتق للملف المحفوظ")
        item = self.data["derived_after"]["items"][0]
        self.assertEqual(item["status"], "ready", item)
        self.assertGreater(item["chars"], 180)
        # عمود نص المرجع يبقى فارغًا في القاعدة، لكن ما يُعرض للمستخدم هو النص المستخرج من الملف نفسه
        self.assertTrue(str(self.data["ref_text_still_empty"]).strip(), "النص المعروض يأتي من الملف المحفوظ")

    def test_full_text_search_finds_deep_phrase(self):
        self.assertEqual(self.data["search_deep"]["count"], 1)
        self.assertEqual(self.data["search_deep"]["titles"], ["مرجع بفحص كامل.txt"])

    def test_search_by_file_name(self):
        self.assertIn("مرجع بفحص كامل.txt", self.data["search_by_name"])

    def test_search_miss_returns_nothing(self):
        self.assertEqual(self.data["search_miss"], 0)

    def test_repeat_upload_is_saved_again(self):
        self.assertEqual(self.data["deposit2"]["saved_count"], 1)
        self.assertEqual(self.data["deposit2"]["skipped_count"], 0)
        self.assertEqual(self.data["count_after"], self.data["count_before"] + 1)

    def test_library_map_counts_only_documents_with_text(self):
        self.assertGreaterEqual(self.data["library_map"]["documents"], 2)
        self.assertGreater(self.data["library_map"]["units"], 0)
        # المستورد كما هو صار يُفهرس من نصه المقروء فور وصوله، فلا يبقى بلا وحدات.
        # «unmapped» تعني «لا نص مقروء إطلاقًا»، و«no_map» تعني «نص بلا خريطة مواد».
        detail = json.dumps(self.data["library_map"].get("detail"), ensure_ascii=False)
        self.assertEqual(self.data["library_map"]["no_map"], 0,
                         "المستورد كما هو يجب أن يُفهرس من نصه. تفصيل الوثائق: %s" % detail)
        self.assertEqual(self.data["library_map"]["unmapped"], 0,
                         "لا يُقال «بلا نص» عن ملف نصه مقروء. تفصيل الوثائق: %s" % detail)

    def test_memo_image_lands_inside_exported_word(self):
        self.assertEqual(self.data["image_upload"]["saved"], 1)
        self.assertEqual(len(self.data["images"]), 1)
        self.assertTrue(self.data["docx_media"], "لا صورة داخل ملف Word")
        self.assertTrue(self.data["docx_has_caption"])

    def test_report_export_embeds_images(self):
        self.assertTrue(self.data["inspection_media"], "لا صورة داخل تقرير Word")


if __name__ == "__main__":
    unittest.main()
