"""Digit second-pass + needs-check tests. Synthetic text only (fonts NOT used for the templates)."""
import os, sys, tempfile, unittest, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())
from PIL import Image, ImageDraw, ImageFont
import digit_reader as dr, numeric_audit as na

HELD_OUT = ["/usr/share/fonts/truetype/noto/NotoSansArabic-Light.ttf",
            "/usr/share/fonts/truetype/noto/NotoNaskhArabicUI-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoKufiArabic-Bold.ttf"]
SAMPLES = ["١٤/١٠/٢٠٢٦", "٢٣/٠٩/٢٠٢٦", "٨٦٠", "٩٤٠", "١٢٠٠", "٠٥/١٠/٢٠٢٦", "٧٥٠٠٠"]

def render(text, path, size=44):
    f = ImageFont.truetype(path, size)
    im = Image.new("L", (size * 12, size * 2), 255)
    ImageDraw.Draw(im).text((size // 2, size // 3), text, font=f, fill=0)
    return im

class DigitReaderTests(unittest.TestCase):
    def test_templates_exist(self):
        self.assertTrue(dr._load_templates())

    def test_western_and_arabic_conversion(self):
        self.assertEqual(dr.to_western("١٤/١٠/٢٠٢٦"), "14/10/2026")
        self.assertEqual(dr.to_western("۴۵۶"), "456")

    def test_held_out_fonts_accuracy(self):
        total = ok = 0
        for fp in HELD_OUT:
            if not os.path.exists(fp):
                continue
            for s in SAMPLES:
                total += 1
                got = dr.read_digit_run(render(s, fp))["text"]
                if dr.to_western(got) == dr.to_western(s):
                    ok += 1
        if total:
            print(f"\n[digit reader] exact {ok}/{total}")
            self.assertGreaterEqual(ok / total, 0.6)

    def test_classify_value(self):
        self.assertEqual(na.classify_value("14/10/2026")["kind"], "date")
        self.assertTrue(na.classify_value("14/10/2026")["date_valid"])
        self.assertFalse(na.classify_value("54/13/2026")["date_valid"])

class ConfirmApiTests(unittest.TestCase):
    def test_confirm_flow(self):
        from fastapi.testclient import TestClient
        import main
        with TestClient(main.app) as c:
            tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            H = {"X-Vault-Token": tok}
            sha = hashlib.sha256(b"synthetic").hexdigest()
            items = [{"id": "p3-n1", "page": 3, "used": "١٤/١٠/٢٠٢٦", "first_read": "x", "second_read": "y",
                      "agree": False, "replaced": True, "confirmed": False, "status": "needs_check", "kind": "date", "date_valid": True, "reason": "r", "margin": 0.1}]
            self.assertEqual(main.numeric_checks_with_confirmations(sha, items)[0]["status"], "needs_check")
            bad = c.post("/api/numeric-checks/confirm", headers=H, json={"sha256": "zz", "id": "p3-n1", "page": 3, "value": "1"})
            self.assertEqual(bad.status_code, 400)
            r = c.post("/api/numeric-checks/confirm", headers=H, json={"sha256": sha, "id": "p3-n1", "page": 3, "value": "١٤/١٠/٢٠٢٦"})
            self.assertEqual(r.status_code, 200)
            after = main.numeric_checks_with_confirmations(sha, items)[0]
            self.assertTrue(after["confirmed"]); self.assertEqual(after["status"], "confirmed_by_person")
            c.delete(f"/api/numeric-checks/{sha}/p3-n1", headers=H)
            self.assertFalse(main.numeric_checks_with_confirmations(sha, items)[0]["confirmed"])

if __name__ == "__main__":
    unittest.main()
