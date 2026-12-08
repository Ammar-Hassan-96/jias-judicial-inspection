"""يتأكد أن بناء الـexe يلتقط كل ملفات المشروع، وأن الخادم يقدّم كل ملفات الواجهة.

سبب وجود هذا الاختبار: قائمة الملفات المسموح تقديمها كانت مكتوبة باليد، وقائمة
وحدات المشروع في jias.spec كانت مكتوبة باليد أيضاً. أي ملف جديد يُضاف (جزء جديد في
jias_parts أو js/parts) كان يمكن أن يوجد في المجلد ولا يصل إلى البرنامج. الآن
تُبنى القائمتان من المجلد نفسه، وهذا الاختبار يثبت ذلك.
"""
import io
import os
import re
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
if os.name != 'nt':
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')

SPEC = io.open(root / 'jias.spec', encoding='utf-8').read()


class BuildCoverage(unittest.TestCase):
    def test_spec_bundles_every_source_folder(self):
        for folder, target in (('js', 'js'), ('jias_parts', 'jias_parts'),
                               ('fonts', 'fonts'), ('reference_seed', 'reference_seed')):
            self.assertTrue((root / folder).is_dir(), folder)
            self.assertIn('os.path.join(BASE, "%s"), "%s"' % (folder, target), SPEC, folder)

    def test_spec_lists_no_part_file_by_hand(self):
        """jias_parts يُنسخ كمجلد كامل: لا توجد قائمة أسماء أجزاء داخل jias.spec."""
        self.assertNotIn('p16_library_index', SPEC)
        self.assertNotIn('p17_zip_staging', SPEC)

    def test_voice_demo_runs_beside_the_one_file_build(self):
        """سكربت التجربة يعمل بنقرة مزدوجة في النسخة الواحدة أيضًا.

        الملف الواحد لا يحمل Python ولا سكربتات .py بجواره، فسكربت يستدعي
        «python verify_voice_and_assistant.py» لا يعمل عند العميل. السكربت يجرّب
        JIAS.exe --voice-check أولًا، وهذا الاختبار يثبّت الطريقين.
        """
        demo = root / 'تجربة_الصوت_والمساعد.cmd'
        self.assertTrue(demo.is_file(), demo)
        raw = demo.read_bytes()
        self.assertIn(b'\r\n', raw)                       # أسطر Windows مثل بقية ملفات cmd
        text = raw.decode('utf-8')
        self.assertIn('JIAS.exe" --voice-check', text)
        self.assertIn('verify_voice_and_assistant.py', text)
        entry = (root / 'jias_exe_entry.py').read_text(encoding='utf-8')
        self.assertIn('"--voice-check" in sys.argv', entry)
        self.assertIn('verify_voice_and_assistant', entry)

    def test_every_root_json_is_bundled(self):
        """قوالب JSON في الجذر تُجمع بالـglob: قالب جديد لا يُنسى في النسخة الواحدة.

        سبب الاختبار: digit_templates.json كان مكتوبًا باليد في jias.spec، وtable_digit_templates.json
        أُضيف بعده فلم يدخل الحزمة. القالب الناقص لا يُظهر خطأ: قارئ الأشكال يبقى بلا أشكال.
        """
        self.assertIn('glob.glob(os.path.join(BASE, "*.json"))', SPEC)
        import digit_reader
        import table_digits
        bundled = {q.name for q in root.glob('*.json')}
        for module in (digit_reader, table_digits):
            template = Path(getattr(module, "_TPL_PATH"))
            self.assertEqual(template.parent, root, template)   # في جذر المشروع، لا مجلد فرعي
            self.assertTrue(template.is_file(), template)
            self.assertIn(template.name, bundled, template.name)

    def test_project_modules_are_globbed(self):
        self.assertIn('glob.glob(os.path.join(BASE, "*.py"))', SPEC)
        # كل وحدة تطبيق في الجذر يجب أن تدخل في القائمة المحسوبة، بما فيها وحدات
        # تُستورد وقت التشغيل فقط (لا يراها التحليل الآلي).
        modules = {p.stem for p in root.glob('*.py')
                   if not p.name.startswith('test_') and p.name != 'jias_exe_entry.py'}
        for must in ('main', 'start_local', 'vault_backup', 'secure_database',
                     'bench_models', 'migrate_vault', 'find_jias_vaults',
                     'make_digit_templates', 'reset_vault_password', 'package_zip'):
            self.assertIn(must, modules, must)

    def test_every_part_file_is_loaded_by_main(self):
        import main
        on_disk = {p.stem for p in (root / 'jias_parts').glob('*.py')}
        self.assertEqual(on_disk, set(main.PARTS))
        self.assertIn('p17_zip_staging', main.PARTS)

    def test_server_serves_every_frontend_file(self):
        from fastapi.testclient import TestClient
        import main
        with TestClient(main.app) as c:
            for sub in ('js', os.path.join('js', 'parts')):
                for f in sorted((root / sub).iterdir()):
                    if f.suffix.lower() not in ('.js', '.css'):
                        continue
                    path = '/' + str(f.relative_to(root)).replace(os.sep, '/')
                    self.assertEqual(c.get(path).status_code, 200, path)
            for path in ('/index.html', '/style.css', '/sw.js', '/manifest.webmanifest'):
                self.assertEqual(c.get(path).status_code, 200, path)
            for blocked in ('/main.py', '/jias.spec', '/jias_parts/p17_zip_staging.py',
                            '/database.db', '/requirements.txt'):
                self.assertEqual(c.get(blocked).status_code, 404, blocked)

    def test_a_new_frontend_file_would_be_served(self):
        """ملف جديد يُضاف إلى js/parts يُخدَم بعد إعادة التشغيل بلا تعديل أي قائمة."""
        import main
        new = root / 'js' / 'parts' / 's99_temp_probe.js'
        new.write_text('/*probe*/\n', encoding='utf-8')
        try:
            self.assertIn('js/parts/s99_temp_probe.js', main._build_allowed_static_names())
        finally:
            new.unlink()


class MissingPartSafety(unittest.TestCase):
    """نسخة ناقصة جزءًا: لا تُغلَّف للتسليم، وإن وصلت العميل لا تُسقط البرنامج.

    السبب: وصلت العميل نسخة فيها main.py يطلب jias_parts/p23_voice.py والمجلد لا
    يحويه، فتوقف البرنامج عند الإقلاع (FileNotFoundError) وتعطّل العمل كله.
    """

    def _copy_without_voice(self, tmp):
        import shutil
        app = Path(tmp) / 'app'
        app.mkdir()
        shutil.copytree(root / 'jias_parts', app / 'jias_parts')
        shutil.copy2(root / 'main.py', app / 'main.py')
        (app / 'jias_parts' / 'p23_voice.py').unlink()
        return app

    def test_package_zip_names_every_missing_part(self):
        import tempfile
        import package_zip
        self.assertEqual(package_zip.missing_parts(str(root)), [])
        with tempfile.TemporaryDirectory() as tmp:
            app = self._copy_without_voice(tmp)
            self.assertEqual(package_zip.missing_parts(str(app)), ['p23_voice'])

    def test_package_zip_refuses_to_build_an_incomplete_copy(self):
        import tempfile
        import package_zip
        with tempfile.TemporaryDirectory() as tmp:
            app = self._copy_without_voice(tmp)
            target = os.path.join(tmp, 'out.zip')
            with self.assertRaises(SystemExit):
                package_zip.pack(str(app), target)
            self.assertFalse(os.path.exists(target))

    def test_startup_survives_a_missing_voice_part(self):
        """البرنامج يقلع بلا p23_voice.py، ويقول سببًا واحدًا واضحًا بدل أن يموت."""
        import shutil
        import subprocess
        import tempfile
        ignore = shutil.ignore_patterns('.git', '__pycache__', 'offline_wheels', 'voice_models',
                                        'dist', 'build', 'screenshots', 'qa_fixtures', '.venv',
                                        'runtime', 'ollama', 'offline_ai', 'Tesseract-OCR', '*.log')
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / 'app'
            shutil.copytree(root, app, ignore=ignore)
            (app / 'jias_parts' / 'p23_voice.py').unlink()
            env = dict(os.environ)
            env.setdefault('JIAS_KEY_STORAGE', 'file')
            env['JIAS_AUTO_MODEL'] = '0'
            env['JIAS_DATA_DIR'] = os.path.join(tmp, 'data')   # خزنة جديدة: لا قاعدة قديمة تشوّش النتيجة
            code = ("import main; print('APP:', bool(main.app)); "
                    "print('MISSING:', sorted(main.PART_ERRORS))")
            out = subprocess.run([sys.executable, '-c', code], cwd=str(app), env=env,
                                 capture_output=True, text=True, timeout=600)
            self.assertEqual(out.returncode, 0, (out.stdout + out.stderr)[-3000:])
            self.assertIn('APP: True', out.stdout)
            self.assertIn("'p23_voice'", out.stdout)
            self.assertIn('نسخة ناقصة', out.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
