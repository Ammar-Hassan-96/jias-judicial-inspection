# -*- coding: utf-8 -*-
"""Wi-Fi mode on a clean Windows machine: no openssl installed, LAN must still work.

The certificate is made inside the program (cryptography library), so phone access no longer
depends on an external tool. If no certificate can be made at all, the program stays LOCAL
and prints the real reason instead of guessing.
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")


class WifiWithoutOpenssl(unittest.TestCase):
    def _run(self, break_library=False):
        import uvicorn
        import lan_access
        import main as jias_app
        import start_local

        # Make sure no cached certificate lets ensure_certificate skip the real work.
        lan_dir = Path(jias_app.DATA_DIR) / "lan"
        for name in ("cert.pem", "key.pem"):
            (lan_dir / name).unlink(missing_ok=True)

        empty_bin = tempfile.mkdtemp()  # a PATH with no openssl in it
        old_env = {k: os.environ.get(k) for k in ("JIAS_LAN", "PATH", "JIAS_LAN_PORT")}
        os.environ["JIAS_LAN"] = "1"
        os.environ["PATH"] = empty_bin
        called = {}
        orig_run = uvicorn.run
        uvicorn.run = lambda *a, **k: called.update({"args": a, "kwargs": k})
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                if break_library:
                    broken = mock.patch.object(lan_access, "_write_with_cryptography",
                                               side_effect=RuntimeError("no library"))
                    with broken:
                        start_local.main()
                else:
                    start_local.main()
        finally:
            uvicorn.run = orig_run
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        return called["kwargs"], buf.getvalue()

    def test_lan_starts_without_openssl(self):
        kwargs, out = self._run()
        self.assertEqual(kwargs.get("host"), "0.0.0.0")      # reachable from the phone
        self.assertEqual(kwargs.get("port"), 8443)
        self.assertTrue(kwargs.get("ssl_certfile"))          # HTTPS, not plain HTTP
        self.assertTrue(Path(kwargs["ssl_certfile"]).is_file())
        self.assertIn("رمز الاقتران", out)                   # the one-time code is printed

    def test_stays_local_when_no_certificate_can_be_made(self):
        kwargs, out = self._run(break_library=True)
        self.assertEqual(kwargs.get("host"), "127.0.0.1")    # LOCAL only
        self.assertEqual(kwargs.get("port"), 8000)
        self.assertNotIn("ssl_certfile", kwargs)
        self.assertIn("no library", out)                     # the library failure is named
        self.assertIn("openssl", out)                        # and the fallback failure too


if __name__ == "__main__":
    unittest.main()
