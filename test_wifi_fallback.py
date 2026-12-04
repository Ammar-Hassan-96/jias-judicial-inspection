# -*- coding: utf-8 -*-
"""Wi-Fi mode with a genuinely missing openssl must NOT crash: it starts LOCAL only."""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")


class WifiFallback(unittest.TestCase):
    def test_missing_openssl_falls_back_to_local(self):
        import uvicorn
        import lan_access
        import main as jias_app
        import start_local

        # Make sure no cached certificate lets ensure_certificate skip openssl.
        lan_dir = Path(jias_app.DATA_DIR) / "lan"
        for name in ("cert.pem", "key.pem"):
            (lan_dir / name).unlink(missing_ok=True)

        empty_bin = tempfile.mkdtemp()  # a PATH with no openssl in it
        old_env = {k: os.environ.get(k) for k in ("JIAS_LAN", "PATH")}
        os.environ["JIAS_LAN"] = "1"
        os.environ["PATH"] = empty_bin
        called = {}
        orig_run = uvicorn.run
        uvicorn.run = lambda *a, **k: called.update({"args": a, "kwargs": k})
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                start_local.main()
        finally:
            uvicorn.run = orig_run
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        out = buf.getvalue()
        self.assertIn("openssl", out)  # the plain fallback message was shown
        self.assertEqual(called["kwargs"].get("host"), "127.0.0.1")  # LOCAL only
        self.assertEqual(called["kwargs"].get("port"), 8000)
        self.assertNotIn("ssl_certfile", called["kwargs"])


if __name__ == "__main__":
    unittest.main()

class RunScriptsDoNotForceModel(unittest.TestCase):
    def test_run_scripts_do_not_force_ollama_model(self):
        # A forced OLLAMA_MODEL wins at every start, blocks the auto button, and undoes any in-app pick.
        for script in ("run.bat", "run.sh"):
            text = (HERE / script).read_text(encoding="utf-8")
            for line in text.splitlines():
                code = line.split("rem ", 1)[0].split("#", 1)[0]
                self.assertNotIn("OLLAMA_MODEL=qwen", code, f"{script} forces a model: {line}")
                self.assertNotIn("OLLAMA_MODEL:-qwen", code, f"{script} forces a model: {line}")
