# -*- coding: utf-8 -*-
"""اختبارات تقسيم الملفات الكبيرة: لا تغيير في السلوك. الجزء 1: script.js -> js/shared.js. الجزء 2: main.py -> arabic_text.py."""
import hashlib, re, subprocess, unittest, shutil
from pathlib import Path
HERE = Path(__file__).parent
ORIGINAL_SCRIPT_SHA256 = "1fe8dd67f1b9424dfd3794ff24dec410e9fb92c3d66a989290545b07c58e4ff9"   # بصمة JS بعد تغيير كلمة المرور (v7_16) وبعد شجرة فولدرات المكتبة؛ تُعاد ضبطها عمدًا مع كل تغيير واجهة
OLD_NORMALIZE = '''
_AR_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")
def normalize_ar(text):
    text = _AR_DIACRITICS.sub("", text or "")
    return (text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه"))
def tokenize_ar(text):
    text = re.sub(r"[^\\w\\s]", " ", normalize_ar(text)); tokens = []
    for w in text.split():
        if len(w) > 4 and w.startswith("ال"): w = w[2:]
        if len(w) > 2: tokens.append(w)
    return tokens
'''
def _parts_source():
    import re
    main = (HERE / "main.py").read_text(encoding="utf-8")
    names = re.findall(r'"(p[0-9]{2}_[a-z0-9_]+)"', main)
    return "".join((HERE / "jias_parts" / f"{n}.py").read_text(encoding="utf-8") for n in names)
class SplitParts(unittest.TestCase):
    def test_script_split_is_byte_identical(self):
        import json
        names = ["s01_vault_health_and_core","s02_inspections_analysis","s03_monthly_stats","s04_promotion_reports","s05_correspondence","s06_search_and_saved_work","s07_legal_and_templates_overview","s08_legal_library_database","s09_templates_library","s10_orphans"]
        joined = (HERE / "js/shared.js").read_text(encoding="utf-8") + "".join((HERE / f"js/parts/{n}.js").read_text(encoding="utf-8") for n in names)
        self.assertEqual(hashlib.sha256(joined.encode("utf-8")).hexdigest(), ORIGINAL_SCRIPT_SHA256)
    def test_shared_loads_before_script_in_page(self):
        html = (HERE / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index("js/shared.js"), html.index('js/parts/s01_vault_health_and_core.js'))
    def test_shared_defines_helpers(self):
        if not shutil.which("node"): self.skipTest("node غير متاح")
        code = "global.window=global; global.document={addEventListener(){}}; global.addEventListener=()=>{}; require('vm').runInThisContext(require('fs').readFileSync('./js/shared.js','utf8'));" \
               "if(typeof window.apiError!=='function'||typeof txt!=='function'||typeof esc!=='function')process.exit(3);" \
               "if(window.apiError({detail:'x'})!=='x')process.exit(4);process.exit(0)"
        r = subprocess.run(["node", "-e", code], cwd=HERE, capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
    def test_arabic_text_same_as_old(self):
        import arabic_text; ns = {"re": re}; exec(OLD_NORMALIZE, ns)
        for s in ["المَسؤولية القانونيّة", "إلى الأخ آمنة ", "التقادم والدعوى ٢٠٢٤ !!", "", "ال", "الحقوق والواجبات المتبادلة"]:
            self.assertEqual(arabic_text.normalize_ar(s), ns["normalize_ar"](s)); self.assertEqual(arabic_text.tokenize_ar(s), ns["tokenize_ar"](s))
    def test_main_uses_moved_functions(self):
        src = _parts_source()
        self.assertIn("from arabic_text import", src); self.assertNotIn("def normalize_ar", src); self.assertNotIn("def tokenize_ar", src)
    def test_python_parts_equal_original_main(self):
        # AST of all parts together == AST of main.py before the split (only the static-file whitelist differs on purpose)
        import ast
        _skip_assign = {"ALLOWED_STATIC_NAMES", "_STATIC_ROOT_FILES", "_STATIC_JS_DIRS", "_STATIC_EXTS"}
        def tree(src):
            t = ast.parse(src)
            t.body = [n for n in t.body
                      if not (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in _skip_assign)
                      and not (isinstance(n, ast.FunctionDef) and n.name in ("serve_static", "_build_allowed_static_names"))]
            return ast.dump(t)
        old = (HERE / "qa_fixtures/main_before_parts.py.txt").read_text(encoding="utf-8")
        self.assertEqual(tree(_parts_source()), tree(old))
    def test_every_part_file_is_loaded_and_parses(self):
        import ast, re
        main = (HERE / "main.py").read_text(encoding="utf-8")
        listed = re.findall(r'"(p[0-9]{2}_[a-z0-9_]+)"', main)
        on_disk = sorted(p.stem for p in (HERE / "jias_parts").glob("p*.py"))
        self.assertEqual(sorted(listed), on_disk)
        # مسار الملفات الساكنة (p12) يلتقط أي /api مسجل بعده، فيجب أن يبقى آخر جزء يُحمَّل
        self.assertEqual(listed[-1], "p12_templates_list_and_static_serving")
        for n in on_disk: ast.parse((HERE / "jias_parts" / f"{n}.py").read_text(encoding="utf-8"))
    def test_main_is_small(self):
        self.assertLess(len((HERE / "main.py").read_text(encoding="utf-8").splitlines()), 60)
        for p in (HERE / "jias_parts").glob("p*.py"): self.assertLess(len(p.read_text(encoding="utf-8").splitlines()), 800, p.name)
if __name__ == "__main__": unittest.main()

class FontChecks(unittest.TestCase):
    def test_font_is_local_and_licensed(self):
        css = (HERE / "style.css").read_text(encoding="utf-8"); fonts = (HERE / "fonts/fonts.css").read_text(encoding="utf-8")
        self.assertIn('"JIAS Plex"', css); self.assertNotIn("http", fonts)
        for f in ("IBMPlexSansArabic-Regular.woff", "IBMPlexSansArabic-Medium.woff", "IBMPlexSansArabic-Bold.woff", "OFL-IBMPlexSansArabic.txt"):
            self.assertTrue((HERE / "fonts" / f).is_file(), f)
        self.assertLess(sum(p.stat().st_size for p in (HERE / "fonts").glob("*.woff")), 400 * 1024)
        self.assertIn("fonts/fonts.css", (HERE / "index.html").read_text(encoding="utf-8"))
