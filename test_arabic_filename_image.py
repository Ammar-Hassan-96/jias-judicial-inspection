# -*- coding: utf-8 -*-
"""An Arabic-named PDF must not crash the page-image endpoint (HTTP headers are latin-1 only)."""
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")

import tempfile

os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())

import fitz


class ArabicFilenameImage(unittest.TestCase):
    def test_page_image_with_arabic_filename(self):
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        with c:
            token = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            headers = {"X-Vault-Token": token}
            doc = fitz.open()
            page = doc.new_page()
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            import io
            img_doc = fitz.open()
            img_page = img_doc.new_page(width=page.rect.width * 2, height=page.rect.height * 2)
            img_page.insert_image(img_page.rect, stream=pix.tobytes("png"))
            pdf_bytes = img_doc.tobytes()
            r = c.post("/api/pdf-review/sessions", headers=headers,
                       files={"file": ("قضية_افتراضية_للاختبار.pdf", pdf_bytes, "application/pdf")})
            self.assertEqual(r.status_code, 200, r.text[:200])
            sid = r.json()["session_id"]
            r = c.get(f"/api/pdf-review/sessions/{sid}/pages/1/image?dpi=240", headers=headers)
            self.assertEqual(r.status_code, 200, r.text[:200])
            self.assertEqual(r.headers["content-type"], "image/jpeg")
            self.assertGreater(len(r.content), 1000)


if __name__ == "__main__":
    unittest.main()
