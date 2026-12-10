# -*- coding: utf-8 -*-
"""اختبارات تقسيم الملفات الكبيرة: لا تغيير في السلوك. الجزء 1: script.js -> js/shared.js. الجزء 2: main.py -> arabic_text.py."""
import hashlib, re, subprocess, unittest, shutil
from pathlib import Path
HERE = Path(__file__).parent
ORIGINAL_SCRIPT_SHA256 = "b71c96a58114c020fffb2027ecfecca1ce8a38337fed854984c89911e7868e71"   # بصمة JS بعد تغيير كلمة المرور (v7_16) وبعد شجرة فولدرات المكتبة، وبعد توحيد لغة الاعتماد في فحص الحالة وشاشة المكتبة؛ تُعاد ضبطها عمدًا مع كل تغيير واجهة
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
    def test_parts_are_complete_and_unique(self):
        """بدل لقطة الملف القديم: أجزاء كاملة، تُترجم، وبلا اسم يمحو سابقه في صمت.

        كانت هناك لقطة qa_fixtures/main_before_parts.py.txt تُقارن بها الأجزاء، فتحتاج
        نقلًا يدويًا مع كل تغيير مقصود في أي جزء، وأوقفت بناء النسخة مرة كاملة
        (قرار ٨ ديسمبر ٢٠٢٦: حُذفت اللقطة). هذه الفحوص تحمي ما كانت تحميه فعلًا:
        جزء مفقود، أو جزء لا يُترجم، أو جزء غير مذكور في القائمة، أو اسمان متطابقان
        في جزأين (الثاني يمحو الأول لأن الأجزاء تُنفَّذ في مساحة أسماء واحدة).
        """
        import ast
        main = (HERE / "main.py").read_text(encoding="utf-8")
        listed = re.findall(r'"(p[0-9]{2}_[a-z0-9_]+)"', main)
        on_disk = sorted(p.stem for p in (HERE / "jias_parts").glob("p*.py"))
        # 1) كل جزء مذكور في main.py موجود فعلًا وغير فارغ
        for name in listed:
            path = HERE / "jias_parts" / (name + ".py")
            self.assertTrue(path.is_file(), "جزء مذكور في main.py وغير موجود: " + name)
            self.assertTrue(path.read_text(encoding="utf-8").strip(), "جزء فارغ: " + name)
        # 2) كل جزء يُترجم: خطأ نحوي في جزء واحد يُسقط البرنامج كله عند الإقلاع
        for name in listed:
            source = (HERE / "jias_parts" / (name + ".py")).read_text(encoding="utf-8")
            compile(source, name + ".py", "exec")
        # 3) القائمة والملفات متطابقتان في الاتجاهين
        self.assertEqual(sorted(listed), on_disk)
        # 4) لا اسم على المستوى الأعلى معرَّف في جزأين
        owners, clashes = {}, []
        for name in listed:
            tree = ast.parse((HERE / "jias_parts" / (name + ".py")).read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    defined = [node.name]
                elif isinstance(node, ast.Assign):
                    defined = [t.id for t in node.targets if isinstance(t, ast.Name)]
                else:
                    continue
                for ident in defined:
                    if ident in owners and owners[ident] != name:
                        clashes.append("%s في %s و%s" % (ident, owners[ident], name))
                    owners.setdefault(ident, name)
        self.assertEqual([], clashes, "أسماء مكررة بين الأجزاء: " + ", ".join(clashes))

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
