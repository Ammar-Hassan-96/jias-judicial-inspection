# -*- coding: utf-8 -*-
"""تغيير كلمة مرور الدخول من داخل البرنامج: الحالية ثم الجديدة مرتين. بيانات اصطناعية فقط."""
import os, sys, subprocess, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")

CODE = r"""
import sys;sys.path.insert(0,%r)
from fastapi.testclient import TestClient
import main
c=TestClient(main.app)
with c:
    t=c.post('/api/vault/setup-or-verify',json={'password':'Old-Password-2026'}).json()['token']
    h={'X-Vault-Token':t}
    def p(label,payload):
        r=c.post('/api/vault/change-password',headers=h,json=payload)
        print(label,r.status_code,((r.json() or {}).get('detail') or '')[:50])
    p('WRONG_CURRENT',{'current_password':'Not-The-Pass','new_password':'Fresh-Password-1','confirm_password':'Fresh-Password-1'})
    p('MISMATCH',{'current_password':'Old-Password-2026','new_password':'Fresh-Password-1','confirm_password':'Fresh-Password-2'})
    p('SHORT',{'current_password':'Old-Password-2026','new_password':'short','confirm_password':'short'})
    p('SAME',{'current_password':'Old-Password-2026','new_password':'Old-Password-2026','confirm_password':'Old-Password-2026'})
    print('STILL_OLD',c.post('/api/vault/setup-or-verify',json={'password':'Old-Password-2026'}).status_code)
    p('OK',{'current_password':'Old-Password-2026','new_password':'Fresh-Password-1','confirm_password':'Fresh-Password-1'})
    print('OLD_AFTER',c.post('/api/vault/setup-or-verify',json={'password':'Old-Password-2026'}).status_code)
    nt=c.post('/api/vault/setup-or-verify',json={'password':'Fresh-Password-1'})
    print('NEW_LOGIN',nt.status_code)
    tok=nt.json().get('token','')
    r=c.post('/api/items',headers={'X-Vault-Token':tok},json={'category':'فحص','reference_no':'T-2','title':'حالة بعد التغيير','branch':'ب','content':'نص'})
    print('DATA_OK',r.status_code)
    print('NO_TOKEN',c.post('/api/vault/change-password',json={'current_password':'Fresh-Password-1','new_password':'Another-Pass-9','confirm_password':'Another-Pass-9'}).status_code)
""" % str(HERE)

class ChangePassword(unittest.TestCase):
    def test_change_password_flow(self):
        data = tempfile.mkdtemp()
        env = dict(os.environ, JIAS_DATA_DIR=data, JIAS_KEY_STORAGE="file")
        out = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, cwd=HERE)
        text = out.stdout
        self.assertIn("WRONG_CURRENT 401", text, out.stderr[-800:])
        self.assertIn("MISMATCH 400", text)
        self.assertIn("SHORT 400", text)
        self.assertIn("SAME 400", text)
        self.assertIn("STILL_OLD 200", text)
        self.assertIn("OK 200", text)
        self.assertIn("OLD_AFTER 401", text)
        self.assertIn("NEW_LOGIN 200", text)
        self.assertIn("DATA_OK 200", text)
        self.assertIn("NO_TOKEN 401", text)

if __name__ == "__main__":
    unittest.main()
