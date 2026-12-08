# -*- coding: utf-8 -*-
"""مراجعة أرشيف ZIP: ملخص مرقّم بدل النص كله، ورفع واحد فقط، ورسالة صريحة عند تجاوز الحد."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))

FLOW = """
import io, json, sys, zipfile
sys.path.insert(0, __HERE__)
from fastapi.testclient import TestClient
import main
c = TestClient(main.app)
out = {}

def make_zip(count, text_size, folder="المكتبة القانونية/القوانين", stored=False):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED) as z:
        for i in range(count):
            body = (f"المادة {i + 1}: نص قانوني للاختبار رقم {i + 1}. " * max(1, text_size // 45))
            z.writestr(f"{folder}/مستند-{i + 1:03d}.txt", body)
    return buf.getvalue()

with c:
    tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
    h = {"X-Vault-Token": tok}
    before = len(c.get("/api/references/list", headers=h).json()["references"])

    out["limits"] = c.get("/api/upload-limits", headers=h).json()

    # 1) مراجعة أرشيف 120 ملفًا: ملخص لا نصوص
    payload = make_zip(120, 2000)
    r = c.post("/api/document-review/zip-review", headers=h, files={"file": ("مكتبة-كبيرة.zip", payload, "application/zip")})
    review = r.json()
    out["review_status"] = r.status_code
    out["review_keys"] = sorted(review.keys())
    out["review_total"] = review.get("total")
    out["review_page"] = {"page": review.get("page"), "pages": review.get("pages"), "count": len(review.get("files") or [])}
    out["first_file"] = (review.get("files") or [{}])[0]
    out["response_bytes"] = len(r.content)
    out["has_full_text"] = any("text" in f for f in (review.get("files") or []))
    out["excerpt_len"] = max((len(f.get("excerpt") or "") for f in (review.get("files") or [])), default=0)
    token = review.get("token")

    # 2) الصفحة الثانية مختلفة
    p2 = c.get(f"/api/document-review/zip-review/{token}", headers=h, params={"page": 2}).json()
    out["page2"] = {"page": p2.get("page"), "count": len(p2.get("files") or []),
                    "first_name": (p2.get("files") or [{}])[0].get("name"),
                    "start_index": p2.get("start_index")}
    p3 = c.get(f"/api/document-review/zip-review/{token}", headers=h, params={"page": 3}).json()
    out["page3"] = {"count": len(p3.get("files") or []), "pages": p3.get("pages")}

    # 3) الإيداع من الجلسة المحفوظة: بلا ملف مرفوع، وبلا نص مستخرج
    dep = c.post("/api/legal/deposit", headers=h, data={"zip_session_id": token})
    out["deposit_status"] = dep.status_code
    out["deposit"] = dep.json()
    after = c.get("/api/references/list", headers=h).json()["references"]
    out["saved_rows"] = len(after) - before
    out["codes"] = [row["doc_code"] for row in after if row["title"].startswith("مستند-")][:3]
    out["content_lengths"] = sorted({row["content_length"] for row in after if row["title"].startswith("مستند-")})
    out["modes"] = sorted({row["import_mode"] for row in after if row["title"].startswith("مستند-")})
    out["folders"] = sorted({row["folder_path"] for row in after if row["title"].startswith("مستند-")})[:3]

    # 4) الجلسة تُستهلك بعد الإيداع
    again = c.post("/api/legal/deposit", headers=h, data={"zip_session_id": token})
    out["reuse_status"] = again.status_code
    out["reuse_detail"] = again.json().get("detail", "")

    # 5) الإيداع من الجلسة لا يحتاج تأكيدًا ثانيًا: المراجعة اختيارية والملف يدخل كما هو
    token2 = c.post("/api/document-review/zip-review", headers=h,
                    files={"file": ("أرشيف-ثان.zip", make_zip(3, 600), "application/zip")}).json()["token"]
    direct = c.post("/api/legal/deposit", headers=h, data={"zip_session_id": token2})
    out["direct_status"] = direct.status_code
    out["direct_saved"] = direct.json().get("saved_count")

    # 6) أرشيف أكبر من حد المراجعة: رسالة عربية بالحد الفعلي
    main.ZIP_REVIEW_MAX_MB = 1
    main.ZIP_REVIEW_MAX_BYTES = 1 * 1024 * 1024
    big = make_zip(60, 40000, stored=True)      # أكبر من 1 ميجابايت فعلًا بلا ضغط
    over = c.post("/api/document-review/zip-review", headers=h, files={"file": ("ضخم.zip", big, "application/zip")})
    out["over_status"] = over.status_code
    out["over_detail"] = over.json().get("detail", "")
    main.ZIP_REVIEW_MAX_MB = 1024
    main.ZIP_REVIEW_MAX_BYTES = 1024 * 1024 * 1024

    # 7) عدد ملفات فوق الحد: رسالة تذكر الحد
    many = make_zip(main.ZIP_MAX_ENTRIES + 5, 200)
    over_many = c.post("/api/document-review/zip-review", headers=h, files={"file": ("كثير.zip", many, "application/zip")})
    out["many_status"] = over_many.status_code
    out["many_detail"] = over_many.json().get("detail", "")

print("RESULT_JSON=" + json.dumps(out, ensure_ascii=False))
""".replace("__HERE__", repr(HERE))


def _run(script):
    data = tempfile.mkdtemp(prefix="jias-zip-")
    env = dict(os.environ, JIAS_DATA_DIR=data, JIAS_KEY_STORAGE="file", JIAS_AUTO_MODEL="0")
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise AssertionError("فشل تشغيل السيناريو:\n" + result.stdout[-3000:] + "\n" + result.stderr[-3000:])
    for line in result.stdout.splitlines():
        if line.startswith("RESULT_JSON="):
            return json.loads(line[len("RESULT_JSON="):])
    raise AssertionError("لا نتيجة:\n" + result.stdout[-2000:] + result.stderr[-2000:])


class ZipReviewStaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = _run(FLOW)

    def test_limits_endpoint_reports_effective_values(self):
        limits = self.data["limits"]
        self.assertEqual(limits["max_upload_mb"], 4096)
        self.assertEqual(limits["zip_max_entries"], 5000)
        self.assertEqual(limits["zip_max_total_mb"], 20000)
        self.assertGreaterEqual(limits["review_page_size"], 5)

    def test_review_returns_names_and_sizes_only(self):
        self.assertEqual(self.data["review_status"], 200)
        self.assertFalse(self.data["has_full_text"])
        self.assertEqual(self.data["review_total"], 120)
        self.assertEqual(self.data["review_page"]["count"], 40)
        self.assertEqual(self.data["excerpt_len"], 0, "لا نص في المراجعة: الملف يدخل كما هو")
        first = self.data["first_file"]
        for key in ("name", "size", "type", "folder"):
            self.assertIn(key, first)
        self.assertEqual(first["type"], "txt")
        self.assertGreater(first["size"], 0)

    def test_response_stays_small_regardless_of_archive_text(self):
        # مقطع صفحة واحدة فقط، لا نصوص 120 مستندًا
        self.assertLess(self.data["response_bytes"], 60_000)

    def test_paging_walks_the_archive(self):
        self.assertEqual(self.data["review_page"]["pages"], 3)
        self.assertEqual(self.data["page2"]["page"], 2)
        self.assertEqual(self.data["page2"]["start_index"], 41)
        self.assertEqual(self.data["page2"]["first_name"], "مستند-041.txt")
        self.assertEqual(self.data["page3"]["count"], 40)

    def test_deposit_from_session_without_second_upload(self):
        self.assertEqual(self.data["deposit_status"], 200)
        self.assertEqual(self.data["saved_rows"], 120)
        self.assertEqual(self.data["deposit"]["saved_count"], 120)
        self.assertEqual(self.data["codes"], ["", "", ""], "لا كود مُولّد في المرجع المستورد كما هو")
        self.assertEqual(self.data["content_lengths"], [0], "لا نص مستخرج مكان الملف")
        self.assertEqual(self.data["modes"], ["as-is"])

    def test_session_is_single_use(self):
        self.assertEqual(self.data["reuse_status"], 404)

    def test_deposit_needs_no_second_confirmation(self):
        self.assertEqual(self.data["direct_status"], 200)
        self.assertEqual(self.data["direct_saved"], 3)

    def test_oversized_archive_gets_an_honest_arabic_message(self):
        self.assertEqual(self.data["over_status"], 413)
        detail = self.data["over_detail"]
        self.assertIn("ميجابايت", detail)
        self.assertIn("قسّم", detail)

    def test_too_many_files_names_the_limit(self):
        self.assertEqual(self.data["many_status"], 413)
        self.assertIn("كثيرة", self.data["many_detail"])


if __name__ == "__main__":
    unittest.main()
