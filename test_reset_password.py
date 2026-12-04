# -*- coding: utf-8 -*-
"""Forgotten-password reset keeps the saved data. Synthetic data only."""
import os, sys, subprocess, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")

class Reset(unittest.TestCase):
    def test_reset_keeps_data_and_allows_new_password(self):
        data = tempfile.mkdtemp()
        env = dict(os.environ, JIAS_DATA_DIR=data, JIAS_KEY_STORAGE="file")
        code = ("import sys;sys.path.insert(0,%r);from fastapi.testclient import TestClient;import main\n"
                "c=TestClient(main.app)\nwith c:\n"
                " t=c.post('/api/vault/setup-or-verify',json={'password':'Old-Forgotten-Pass-1'}).json()['token']\n"
                " r=c.post('/api/items',headers={'X-Vault-Token':t},json={'category':'فحص','reference_no':'T-1','title':'حالة اختبار','branch':'ب','content':'نص اختبار'})\n"
                " print('ADD',r.status_code)\n") % str(HERE)
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, cwd=HERE)
        self.assertIn("ADD 200", out.stdout, out.stderr[-500:])
        # wrong answer changes nothing
        r = subprocess.run([sys.executable, "reset_vault_password.py"], env=env, input="no\n", capture_output=True, text=True, cwd=HERE)
        self.assertEqual(r.returncode, 1)
        r = subprocess.run([sys.executable, "reset_vault_password.py"], env=env, input="YES\n", capture_output=True, text=True, cwd=HERE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(list((Path(data) / "backups").glob("JIAS_before_password_reset_*.zip")))
        code2 = ("import sys;sys.path.insert(0,%r);from fastapi.testclient import TestClient;import main\n"
                 "c=TestClient(main.app)\nwith c:\n"
                 " print('CONF',c.get('/api/vault/status').json()['is_configured'])\n"
                 " t=c.post('/api/vault/setup-or-verify',json={'password':'Brand-New-Pass-2'}).json()['token']\n"
                 " bad=c.post('/api/vault/setup-or-verify',json={'password':'Old-Forgotten-Pass-1'})\n"
                 " print('OLD_REJECTED',bad.status_code)\n"
                 " print('ITEMS',[x['title'] for x in c.get('/api/search?q=',headers={'X-Vault-Token':t}).json()['results']])\n"
                 " print('STATUS_AFTER',c.get('/api/vault/status').json()['is_configured'])\n") % str(HERE)
        out2 = subprocess.run([sys.executable, "-c", code2], env=env, capture_output=True, text=True, cwd=HERE)
        self.assertIn("CONF False", out2.stdout, out2.stderr[-500:])
        self.assertIn("OLD_REJECTED 401", out2.stdout)
        self.assertIn("حالة اختبار", out2.stdout)
        self.assertIn("STATUS_AFTER True", out2.stdout)
if __name__ == "__main__": unittest.main()
