"""Privacy tests: the app never calls out to the internet. Only installing packages needs internet."""
import os
if os.name != 'nt':
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')
import re
import socket
import unittest
from pathlib import Path

import offline_guard

HERE = Path(__file__).resolve().parent
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "www.w3.org", "schemas.openxmlformats.org"}
# w3.org and schemas.openxmlformats.org only appear inside XML/SVG/DOCX namespace names, never fetched


class StaticAuditTests(unittest.TestCase):
    def test_no_external_urls_in_app_code_or_pages(self):
        pattern = re.compile(r"https?://([A-Za-z0-9.\-\[\]:]+)")
        found = {}
        for path in list(HERE.glob("*.py")) + list(HERE.glob("js/*.js")) + list(HERE.glob("js/parts/*.js")) + list(HERE.glob("jias_parts/*.py")) + [HERE / n for n in ("index.html", "style.css", "sw.js", "manifest.webmanifest")]:
            if path.name.startswith("test_"):
                continue
            for host in pattern.findall(path.read_text(encoding="utf-8", errors="ignore")):
                host = host.split(":")[0]
                if host not in ALLOWED_HOSTS and not host.startswith("{") and host != "":
                    found.setdefault(path.name, set()).add(host)
        self.assertEqual(found, {}, "outside web addresses found in the program")

    def test_ai_address_must_be_this_computer(self):
        import subprocess, sys
        code = "import main"
        env = dict(os.environ, OLLAMA_URL="http://example.com:11434/api/chat", JIAS_DATA_DIR=str(HERE / ".tmp_offline"))
        r = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("OLLAMA_URL must point to local Ollama", r.stderr)


class RuntimeBlockTests(unittest.TestCase):
    def test_guard_blocks_outside_connection(self):
        offline_guard.install(); before = len(offline_guard.ATTEMPTS)
        s = socket.socket()
        with self.assertRaises(OSError):
            s.connect(("93.184.216.34", 80))
        s.close()
        self.assertEqual(len(offline_guard.ATTEMPTS), before + 1)
        del offline_guard.ATTEMPTS[before:]

    def test_full_review_flow_makes_no_outside_connection(self):
        import io, tempfile, importlib.util
        import fitz
        from fastapi.testclient import TestClient
        import test_upgrade as T
        offline_guard.install(); before = len(offline_guard.ATTEMPTS)
        with tempfile.TemporaryDirectory() as d:
            os.environ["JIAS_DATA_DIR"] = d
            spec = importlib.util.spec_from_file_location("jias_offline_app", HERE / "main.py")
            app = importlib.util.module_from_spec(spec); spec.loader.exec_module(app)
            c = TestClient(app.app)
            tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]; H = {"X-Vault-Token": tok}
            c.get("/api/system/health", headers=H)
            doc = fitz.open(); p = doc.new_page(width=595, height=300); p.insert_image(p.rect, stream=T._scan_png())
            c.post("/api/inspections/analyze", headers=H, data={"inspection_type": "فحص فني (شكوى)", "incident_date": "2026-01-01"},
                   files=[("file", ("scan.pdf", doc.tobytes(), "application/pdf"))])
            c.post("/api/inspections/export-docx", headers=H, data={"title": "t", "content": "x"})
            c.post("/api/references/upload-batch", headers=H, data={"doc_type": "نص قانوني", "sub_category": "x"}, files=[("file", ("a.txt", "مادة 1".encode(), "text/plain"))])
        # فحص حالة Ollama محليًا يسمح بحل اسم localhost فقط؛ أي اتصال خارجي يبقى مرفوضًا
        leftover = [a for a in offline_guard.ATTEMPTS[before:]
                    if not (a[0] == "dns" and str(a[1]).strip("b'\"") in ("localhost", "127.0.0.1", "::1"))]
        self.assertEqual(leftover, [])


if __name__ == "__main__":
    unittest.main()


class DeviceCheckTests(unittest.TestCase):
    def test_recommendations(self):
        import check_device as cd
        self.assertEqual(cd.recommend(8, {})["recommended_model"], "qwen2.5:3b")
        self.assertEqual(cd.recommend(4, {})["recommended_model"], "qwen2.5:1.5b")
        self.assertEqual(cd.recommend(16, {})["recommended_model"], "qwen2.5:7b")
        self.assertEqual(cd.recommend(8, {"name": "RTX", "vram_gb": 12})["recommended_model"], "qwen2.5:7b")
        self.assertGreater(cd.ram_gb(), 0)
