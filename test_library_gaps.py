# -*- coding: utf-8 -*-
"""الخمسة المطلوبة: منع تكرار المستند، كود المستند، البحث في النص الكامل، الصور داخل Word، وخريطة المواد."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))

FLOW = """
import io, json, re, sys, zipfile
sys.path.insert(0, __HERE__)
from fastapi.testclient import TestClient
import main, secure_database as sd
c = TestClient(main.app)
out = {}

# سجل قديم أُضيف قبل الترقية: بلا كود وبلا خريطة — الترقية لازم تكمله تلقائيًا
conn = sd.connect(main.DB_NAME)
conn.execute("INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
             ("مرجع قانوني مودع للمراجعة", "قديم", "سجل قديم قبل الترقية",
              "نص قديم محفوظ. " * 30 + "المادة 99: عبارة قديمة نادرة."))
conn.execute("DELETE FROM app_seed_state WHERE seed_key=?", (main.LIBRARY_INDEX_MARK,))
conn.commit(); conn.close()
main._backfill_library_index()

with c:
    tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Gaps-2026!"}).json()["token"]
    h = {"X-Vault-Token": tok}

    # (أ) السجل القديم أخذ كودًا وخريطة بعد الترقية
    legacy = [r for r in c.get("/api/references/list", headers=h).json()["references"]
              if r["title"] == "سجل قديم قبل الترقية"][0]
    out["legacy_code"] = legacy["doc_code"]
    out["legacy_units"] = c.get("/api/references/%d/map" % legacy["id"], headers=h).json()["unit_count"]

    # (ب) مرجع جديد بنص طويل: العبارة المميزة بعد الحرف 180 بكثير
    deep = "نص تمهيدي طويل لا يحتوي على العبارة المطلوبة. " * 12
    body = deep + "المادة 17 من اللائحة رقم 8842: للعامل الحق في أجره كاملاً عن مدة الإجازة." + " تكملة النص. " * 12
    r1 = c.post("/api/legal/deposit", headers=h,
                files={"file": ("مرجع بفحص كامل.txt", body.encode("utf-8"), "text/plain")})
    out["deposit1"] = r1.json()
    refs = c.get("/api/references/list", headers=h).json()["references"]
    new_ref = [x for x in refs if x["title"] == "مرجع بفحص كامل"][0]
    out["new_code"] = new_ref["doc_code"]
    out["code_format_ok"] = bool(re.match(r"^JIAS-[0-9]{5}$", new_ref["doc_code"] or ""))
    out["snippet_len"] = len(new_ref["snippet"])
    out["content_len"] = new_ref["content_length"]

    # (ج) نفس المستند مرة ثانية: لا سجل جديد، ورسالة تذكر الكود الموجود
    before = len(refs)
    r2 = c.post("/api/legal/deposit", headers=h,
                files={"file": ("مرجع بفحص كامل.txt", body.encode("utf-8"), "text/plain")})
    out["deposit2"] = r2.json()
    out["count_before"] = before
    out["count_after"] = len(c.get("/api/references/list", headers=h).json()["references"])

    # (د) البحث في النص الكامل: عبارة لا تظهر في العنوان ولا في أول 180 حرفًا
    s1 = c.get("/api/references/search", headers=h, params={"q": "اللائحة رقم 8842"}).json()
    out["search_deep"] = {"count": s1["count"],
                          "titles": [x["title"] for x in s1["references"]],
                          "snippet": s1["references"][0]["snippet"] if s1["references"] else ""}
    s2 = c.get("/api/references/search", headers=h, params={"q": new_ref["doc_code"]}).json()
    out["search_by_code"] = [x["title"] for x in s2["references"]]
    s3 = c.get("/api/references/search", headers=h, params={"q": "عبارة غير موجودة إطلاقا"}).json()
    out["search_miss"] = s3["count"]

    # (هـ) خريطة المواد: وحدات مستخرجة من النص المخزّن
    m = c.get("/api/references/%d/map" % new_ref["id"], headers=h).json()
    out["units"] = m["unit_count"]
    out["unit_kinds"] = sorted({u["kind"] for u in m["units"]})
    out["unit_keywords"] = [u["keywords"] for u in m["units"]][:3]
    lib = c.get("/api/legal/map", headers=h).json()
    out["library_map"] = {"documents": lib["document_count"], "units": lib["unit_count"],
                          "unmapped": lib["unmapped_count"]}

    # (و) صورة داخل مذكرة، ثم داخل ملف Word المصدَّر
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
    env = dict(os.environ, JIAS_DATA_DIR=data, JIAS_KEY_STORAGE="file", JIAS_AUTO_MODEL="0")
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

    def test_new_document_gets_code(self):
        self.assertTrue(self.data["code_format_ok"], self.data["new_code"])

    def test_duplicate_document_is_refused(self):
        self.assertEqual(self.data["deposit2"]["saved_count"], 0)
        self.assertEqual(self.data["deposit2"]["skipped_count"], 1)
        self.assertEqual(self.data["count_after"], self.data["count_before"])
        dup = self.data["deposit2"]["duplicates"][0]
        self.assertEqual(dup["existing_code"], self.data["new_code"])
        self.assertIn(self.data["new_code"], self.data["deposit2"]["message"])

    def test_full_text_search_finds_deep_phrase(self):
        self.assertEqual(self.data["search_deep"]["count"], 1)
        self.assertEqual(self.data["search_deep"]["titles"], ["مرجع بفحص كامل"])
        self.assertIn("اللائحة رقم 8842", self.data["search_deep"]["snippet"])
        self.assertGreater(self.data["content_len"], 180)   # العبارة بعد أول 180 حرفًا
        self.assertGreater(self.data["content_len"], 180)

    def test_search_by_document_code(self):
        self.assertIn("مرجع بفحص كامل", self.data["search_by_code"])

    def test_search_miss_returns_nothing(self):
        self.assertEqual(self.data["search_miss"], 0)

    def test_topic_map_units(self):
        self.assertGreater(self.data["units"], 0)
        self.assertTrue(set(self.data["unit_kinds"]) & {"page", "article", "chunk"})
        self.assertTrue(any(k.strip() for k in self.data["unit_keywords"]))
        self.assertGreaterEqual(self.data["library_map"]["documents"], 2)
        self.assertGreater(self.data["library_map"]["units"], 0)
        self.assertEqual(self.data["library_map"]["unmapped"], 0)

    def test_memo_image_lands_inside_exported_word(self):
        self.assertEqual(self.data["image_upload"]["saved"], 1)
        self.assertEqual(len(self.data["images"]), 1)
        self.assertTrue(self.data["docx_media"], "لا صورة داخل ملف Word")
        self.assertTrue(self.data["docx_has_caption"])

    def test_report_export_embeds_images(self):
        self.assertTrue(self.data["inspection_media"], "لا صورة داخل تقرير Word")


if __name__ == "__main__":
    unittest.main()
