"""Offline smoke tests for the five-file review build; no real judicial content."""
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))

import unittest
if os.name != 'nt':
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')

def run():
    from fastapi.testclient import TestClient
    import main
    assert main._ollama_url.hostname in ("127.0.0.1", "localhost", "::1")
    assert Path(main.DB_NAME).resolve().parent == Path(os.environ["JIAS_DATA_DIR"]).resolve()
    with TestClient(main.app) as c:
        page=c.get('/')
        assert page.status_code == 200
        assert 'id="memo-results"' in page.text and 'id="memo-search-btn"' in page.text
        assert 'id="install-vault-btn"' in page.text and 'id="install-app-btn"' in page.text
        for path in ('/style.css', '/js/parts/s01_vault_health_and_core.js', '/icon-192.png'):
            assert c.get(path).status_code == 200, path
        for path in ('/manifest.webmanifest', '/sw.js', '/icon-512.png'):
            assert c.get(path).status_code == 200, path
        for path in ('/main.py', '/database.db', '/requirements.txt', '/source_badge.png', '/..%2Fmain.py'):
            assert c.get(path).status_code == 404, path
        assert c.get('/api/search').status_code == 401
        assert c.post('/api/vault/setup-or-verify', json={'password':'short'}).status_code == 400
        login=c.post('/api/vault/setup-or-verify',json={'password':'Synthetic-Pass-2026!'})
        assert login.status_code == 200,login.text
        token=login.json()['token']
        h={'X-Vault-Token': token}
        health=c.get('/api/system/health',headers=h)
        assert health.status_code==200 and health.json()['database_encrypted'] is True, health.text
        assert health.json()['active_legal_reference_count']==1, health.json()
        assert health.json()['active_reference_template_count']==0, health.json()
        # الخزنة الجديدة تبدأ بالمرجع المعتمد الوحيد (تعليمات النيابة الإدارية 30/2024)، ولا شيء غير ذلك معلّقًا
        assert health.json()['pending_legal_reference_count']==0, health.json()
        assert health.json()['pending_reference_template_count']==0, health.json()
        assert c.get('/api/search',headers=h).status_code == 200
        saved=c.post('/api/items',headers=h,json={'category':'فحص تجريبي','title':'قضية افتراضية','content':'نص للاختبار'})
        assert saved.status_code == 200,saved.text
        r=c.get('/api/search',params={'q':'افتراضية'},headers=h)
        assert r.status_code == 200 and len(r.json()['results']) >=1,r.text
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            z.writestr('valid.txt','مادة اختبار غير سرية')
        res=c.post('/api/references/upload-batch',headers=h,
            data={'doc_type':'نموذج استرشادي تجريبي','title':'نموذج افتراضي'},
            files={'file':('samples.zip',data.getvalue(),'application/zip')})
        assert res.status_code==200,res.text
        health=c.get('/api/system/health',headers=h)
        assert health.json()['active_reference_template_count']==0, health.json()
        assert health.json()['excluded_training_template_count']==1, health.json()
        listed=c.get('/api/templates/list',headers=h)
        assert listed.status_code==200 and listed.json()['templates'][0]['eligible_for_generation'] is False, listed.text
        reference_list=c.get('/api/references/list',headers=h)
        assert reference_list.status_code==200, reference_list.text
        training_record=reference_list.json()['references'][0]
        assert training_record['eligible_for_analysis'] is False
        assert training_record['eligible_for_generation'] is False
        assert 'مستبعد' in training_record['eligibility_note']
        review=c.get(f"/api/references/{training_record['id']}/review",headers=h)
        assert review.status_code==200 and review.json()['experimental'] is True, review.text
        denied=c.post(f"/api/references/{training_record['id']}/approval",headers=h,
            json={'approved':True,'confirm_reviewed':True})
        assert denied.status_code==409, denied.text
        ordinary=c.post('/api/references/upload-batch',headers=h,
            data={'doc_type':'مرجع قانوني مودع للمراجعة','title':'نص للتحقق من بوابة المراجعة',
                  'raw_text':'المادة الأولى: ينظم هذا المستند إجراءات القيد والنظر في الطلب.'})
        assert ordinary.status_code==200, ordinary.text
        refs=c.get('/api/references/list',headers=h).json()['references']
        pending=next(x for x in refs if x['title']=='نص للتحقق من بوابة المراجعة')
        assert pending['eligible_for_analysis'] is False and pending['approved'] is False
        assert c.get(f"/api/references/{pending['id']}/review",headers=h).status_code==200
        missing_confirmation=c.post(f"/api/references/{pending['id']}/approval",headers=h,
            json={'approved':True,'confirm_reviewed':False})
        assert missing_confirmation.status_code==400
        approved=c.post(f"/api/references/{pending['id']}/approval",headers=h,
            json={'approved':True,'confirm_reviewed':True})
        assert approved.status_code==200, approved.text
        health=c.get('/api/system/health',headers=h)
        # المرجع المضمّن المعتمد + المرجع الذي اعتمدناه الآن = 2
        assert health.json()['active_legal_reference_count']==2, health.json()
        assert c.get('/api/references/list',headers=h).status_code==200
        r=c.post('/api/inspections/export-docx',headers=h,data={'title':'فحص تجريبي','content':'نص مذكرات عربي'})
        assert r.status_code==200 and r.content[:2]==b'PK', r.text[:200] if not r.content.startswith(b'PK') else 'not docx'
        assert c.post('/api/vault/lock',headers=h).status_code == 200
        assert c.get('/api/search',headers=h).status_code == 401
    print('PASS: 15 offline API, auth, health, import, export and static access checks')

class SmokeTests(unittest.TestCase):
    def test_full_smoke(self):
        # Separate process: main.py reads its data folder once at import time.
        import subprocess
        result = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                                capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout[-1500:] + result.stderr[-1500:])
        self.assertIn("PASS", result.stdout)


if __name__=='__main__':
    # Always isolate the test so it can NEVER write to a user's real vault.
    with tempfile.TemporaryDirectory(prefix='JIAS_SMOKE_') as folder:
        os.environ['JIAS_DATA_DIR'] = folder
        run()
