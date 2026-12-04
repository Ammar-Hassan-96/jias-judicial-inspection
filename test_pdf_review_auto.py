# -*- coding: utf-8 -*-
"""Auto review flow: server-side ocr-auto per page + approve-green batch approval."""
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")

import io
import tempfile

os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())

import fitz
from PIL import Image, ImageDraw, ImageFont, features

SOURCE = "حضر الموظف إلى التحقيق وأنكر التهمة المنسوبة إليه وطلب الاطلاع على أصل الطلب."
ARABIC_FONTS = ["/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
                "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def _font(size):
    for path in ARABIC_FONTS:
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    raise unittest.SkipTest("no Arabic-capable font available")


def _scan_pdf():
    img = Image.new("RGB", (1654, 600), "white")
    draw = ImageDraw.Draw(img)
    draw.text((1600, 250), SOURCE, font=_font(54), fill="black", anchor="rm",
              direction="rtl" if features.check("raqm") else None)
    out = io.BytesIO()
    img.save(out, "PNG")
    doc = fitz.open()
    page = doc.new_page(width=595, height=300)
    page.insert_image(page.rect, stream=out.getvalue())
    return doc.tobytes()


class PdfReviewAutoTests(unittest.TestCase):
    def test_ocr_auto_and_approve_green(self):
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        with c:
            token = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            headers = {"X-Vault-Token": token}
            r = c.post("/api/pdf-review/sessions", headers=headers,
                       files={"file": ("قضية_افتراضية.pdf", _scan_pdf(), "application/pdf")})
            self.assertEqual(r.status_code, 200, r.text[:300])
            sid = r.json()["session_id"]

            r = c.post(f"/api/pdf-review/sessions/{sid}/pages/1/ocr-auto", headers=headers)
            self.assertEqual(r.status_code, 200, r.text[:300])
            result = r.json()
            self.assertIn(result["color"], ("green", "yellow", "red"))
            self.assertIn("numeric_check", result)
            self.assertIn("confidence_gate_passed", result)
            self.assertTrue(result["text"].strip(), "clean fixture scan should read some text")

            if result["color"] == "green":
                r = c.post(f"/api/pdf-review/sessions/{sid}/approve-green", headers=headers)
                self.assertEqual(r.status_code, 200, r.text[:300])
                self.assertEqual(r.json()["approved"], [1])
                # Idempotent: a second call approves nothing again.
                r = c.post(f"/api/pdf-review/sessions/{sid}/approve-green", headers=headers)
                self.assertEqual(r.json()["count"], 0)

            r = c.post(f"/api/pdf-review/sessions/{sid}/pages/99/ocr-auto", headers=headers)
            self.assertEqual(r.status_code, 404)


class ApproveYellowTests(unittest.TestCase):
    """Bulk yellow approval: only yellow pages with shown text are approved, at the user's click."""
    def _session(self, main, token):
        sid = "test-yellow-session"
        main._PDF_REVIEW_SESSIONS[sid] = {
            "owner": token, "created": __import__("time").time(),
            "file_bytes": b"%PDF-fake", "filename": "قضية_اختبار.pdf",
            "sha256": "abc123", "scan": {"total_pages": 5},
            "native_text": {}, "ocr_results": {
                1: {"color": "yellow", "text": "نص أصفر مقروء للصفحة 1", "page": 1},
                2: {"color": "yellow", "text": "نص أصفر مقروء للصفحة 2", "page": 2},
                3: {"color": "green", "text": "نص أخضر", "page": 3},
                4: {"color": "red", "text": "", "page": 4},
                5: {"color": "yellow", "text": "", "page": 5},
            },
            "decisions": {2: {"decision": "approved", "text": "قرار فردي سابق"}},
        }
        return sid

    def test_approve_yellow_only_shown_yellow_pages(self):
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        with c:
            token = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            headers = {"X-Vault-Token": token}
            sid = self._session(main, token)
            r = c.post(f"/api/pdf-review/sessions/{sid}/approve-yellow", headers=headers)
            self.assertEqual(r.status_code, 200, r.text[:300])
            # صفحة 1 فقط: 2 لها قرار فردي سابق، 3 خضراء، 4 حمراء، 5 بلا نص معروض
            self.assertEqual(r.json()["approved"], [1])
            sess = main._PDF_REVIEW_SESSIONS[sid]
            self.assertEqual(sess["decisions"][1]["bulk"], "user_click_reviewed_yellow")
            self.assertNotIn(3, sess["decisions"])
            self.assertNotIn(4, sess["decisions"])
            self.assertNotIn(5, sess["decisions"])
            # idempotent
            r = c.post(f"/api/pdf-review/sessions/{sid}/approve-yellow", headers=headers)
            self.assertEqual(r.json()["count"], 0)
            # per-page path still works after the bulk click
            r = c.post(f"/api/pdf-review/sessions/{sid}/pages/1/decision", headers=headers,
                       json={"decision": "pending", "text": ""})
            self.assertEqual(r.status_code, 200)
            self.assertNotIn(1, main._PDF_REVIEW_SESSIONS[sid]["decisions"])

    def test_approve_yellow_requires_owner(self):
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        with c:
            token = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            sid = self._session(main, token)
            r = c.post(f"/api/pdf-review/sessions/{sid}/approve-yellow",
                       headers={"X-Vault-Token": "wrong-token"})
            self.assertEqual(r.status_code, 401)


if __name__ == "__main__":
    unittest.main()
