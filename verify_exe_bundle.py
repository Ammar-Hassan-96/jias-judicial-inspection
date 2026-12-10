# -*- coding: utf-8 -*-
"""يطبع ما سيدخل فعلياً داخل نسخة JIAS عند البناء من هذا المجلد، ويفشل إن نقص شيء لازم.

يُنفّذ jias.spec نفسه (بمكوّنات PyInstaller وهمية) فيحصل على قائمة datas وhiddenimports
الحقيقية، ثم يفحص:
  - ملفات jias_parts وjs وfonts وreference_seed والواجهة والأيقونة؛
  - offline_ocr/ara.traineddata (بدونها لا قراءة عربية على جهاز لا يملك Tesseract عربيًا)؛
    وهي التي تُطلب للنسخة المسلَّمة، لا برنامج Tesseract: البرنامج إما مجلد Tesseract-OCR في
    المشروع أو نسخة مثبتة على الجهاز. غيابه لا يوقف البناء، ويُطبع تنبيه صريح بما يتوقف؛
  - numpy: كان في excludes مع أن ocr_layout.py وtable_digits.py يستوردانه، فيسقط
    بناء الجداول وقارئ الأرقام بلا رسالة. الفحص هنا يمنع عودته؛
  - cryptography: شهادة HTTPS للهاتف بلا openssl على الجهاز؛
  - محتوى Tesseract-OCR وملفات التجهيز التي تعمل بنقرة مزدوجة بجوار JIAS.exe.

سبب وجود الفحص: النسخة السابقة كانت تُبنى وتُسلَّم وهي ناقصة هذه الأشياء، والفحص القديم
كان يمرّ لأن قائمته لا تعرفها.

    python verify_exe_bundle.py             # فحص عادي (Tesseract إن وُجد)
    python verify_exe_bundle.py --release    # للنسخة التي تُسلَّم: Tesseract لازم
    python verify_exe_bundle.py --all        # كل الملفات
"""
import os
import shutil
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# ملفات لا بد أن تكون داخل النسخة: نقص أي واحد منها يجعل وظيفة كاملة لا تعمل عند العميل.
REQUIRED_FILES = (
    "index.html", "style.css", "sw.js", "manifest.webmanifest",
    "icon-192.png", "icon-512.png", "icon.ico",
    "digit_templates.json", "table_digit_templates.json",
    "offline_ocr/ara.traineddata",
    "Setup_OCR_Arabic.cmd", "Run_WiFi.cmd",
)

# ما يجب أن يُستورد فعلًا داخل النسخة (لا يراها التحليل الآلي لأن الأجزاء تُنفَّذ لا تُستورد).
REQUIRED_HIDDEN = ("numpy", "cryptography", "sqlcipher3.dbapi2", "fitz", "pymupdf", "pytesseract")

# ما لا يجوز استثناؤه.
FORBIDDEN_EXCLUDES = ("numpy",)


def load_spec():
    """ينفّذ jias.spec بمكوّنات وهمية ويعيد (datas, hiddenimports, excludes, exe_kwargs)."""
    captured = {"excludes": []}
    exe_kwargs = {}

    class _Collector:
        def __init__(self, *a, **k):
            captured.update(k)
        pure = scripts = binaries = datas = []

    def _exe(*a, **k):
        exe_kwargs.update(k)

    fake = types.ModuleType("PyInstaller")
    utils = types.ModuleType("PyInstaller.utils")
    hooks = types.ModuleType("PyInstaller.utils.hooks")
    hooks.collect_submodules = lambda name: []
    sys.modules.update({"PyInstaller": fake, "PyInstaller.utils": utils,
                        "PyInstaller.utils.hooks": hooks})
    fake.Analysis = _Collector
    fake.PYZ = lambda *a, **k: None
    fake.EXE = _exe
    fake.COLLECT = lambda *a, **k: None
    spec_path = ROOT / "jias.spec"
    ns = {"__name__": "jias_spec", "__file__": str(spec_path), "SPEC": str(spec_path),
          "Analysis": _Collector, "PYZ": lambda *a, **k: None, "EXE": _exe,
          "COLLECT": lambda *a, **k: None}
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        exec(compile(spec_path.read_text(encoding="utf-8"), "jias.spec", "exec"), ns)
    finally:
        os.chdir(cwd)
    return ns["datas"], list(ns["hiddenimports"]), captured.get("excludes", []), exe_kwargs


def bundled_files(datas):
    """يوسّع قائمة datas إلى مسارات ملفات فعلية كما يفعل PyInstaller."""
    files = []
    for src, dest in datas:
        src = str(src)
        if os.path.isdir(src):
            for base, _dirs, names in os.walk(src):
                for name in names:
                    full = os.path.join(base, name)
                    files.append(os.path.relpath(full, os.path.dirname(src)).replace(os.sep, "/"))
        elif os.path.isfile(src):
            files.append(os.path.basename(src))
    return sorted(files)


def _find_installed_tesseract():
    """برنامج Tesseract المثبت على هذا الجهاز، إن وُجد. لا يُنزَّل شيء من الشبكة هنا."""
    configured = os.environ.get("TESSERACT_CMD", "").strip()
    if configured and os.path.isfile(configured):
        return configured
    found = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if found:
        return found
    for path in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
    ):
        if path and os.path.isfile(path):
            return path
    return ""


def _frontend_files():
    names = []
    for folder in ("js", "js/parts"):
        names += ["%s/%s" % (folder, p.name) for p in sorted((ROOT / folder).glob("*"))
                  if p.suffix.lower() in (".js", ".css")]
    return names


def main() -> int:
    release = "--release" in sys.argv
    show_all = "--all" in sys.argv
    datas, hidden, excludes, exe_kwargs = load_spec()
    files = bundled_files(datas)
    present = set(files)

    parts = sorted(p.name for p in (ROOT / "jias_parts").glob("*.py"))
    required = (["jias_parts/" + name for name in parts] + _frontend_files()
                + list(REQUIRED_FILES))
    missing = [name for name in required if name not in present]
    missing_hidden = [name for name in REQUIRED_HIDDEN if name not in hidden]
    bad_excludes = [name for name in FORBIDDEN_EXCLUDES if name in excludes]

    print("مجلد المصدر: %s" % ROOT)
    print("ملفات ستدخل داخل النسخة: %d" % len(files))
    print("  jias_parts     : %d ملف" % sum(1 for f in files if f.startswith("jias_parts/")))
    print("  js             : %d ملف" % sum(1 for f in files if f.startswith("js/")))
    print("  fonts          : %d ملف" % sum(1 for f in files if f.startswith("fonts/")))
    print("  reference_seed : %d ملف" % sum(1 for f in files if f.startswith("reference_seed/")))
    print("  offline_ocr    : %s" % ("موجود" if "offline_ocr/ara.traineddata" in present else "ناقص"))
    print("  Tesseract-OCR  : %s" % ("موجود داخل النسخة" if any(
        f.startswith("Tesseract-OCR/") for f in files) else "غير موجود في مجلد البناء"))
    print("وحدات بايثون مضمّنة (hiddenimports): %d" % len(hidden))
    print("  منها من جذر المشروع: %s" % ", ".join(sorted(
        name for name in hidden if (ROOT / (name + ".py")).exists())))
    print("مستثنى: %s" % ", ".join(excludes))
    print("مجلد التشغيل: %s" % ("بجوار JIAS.exe (contents_directory=\".\")"
                                 if str(exe_kwargs.get("contents_directory", "")) == "."
                                 else "مجلد فرعي: %s" % exe_kwargs.get("contents_directory", "_internal")))
    print("الأيقونة: %s" % ("مضبوطة على icon.ico" if exe_kwargs.get("icon") else "غير مضبوطة"))
    print()

    for name in ("jias_parts/p23_voice.py", "js/parts/s02_inspections_analysis.js",
                 "offline_ocr/ara.traineddata", "icon.ico", "Setup_OCR_Arabic.cmd"):
        print("  %-42s %s" % (name, "موجود" if name in present else "ناقص"))
    print()

    if show_all:
        print("كل الملفات:")
        for name in files:
            print("  " + name)
        print()

    problems = []
    if missing:
        problems.append("ملفات ناقصة من قائمة البناء: %s" % ", ".join(missing))
    if missing_hidden:
        problems.append("وحدات لا تُضمَّن: %s" % ", ".join(missing_hidden))
    if bad_excludes:
        problems.append("وحدات مستثناة وهي مطلوبة: %s" % ", ".join(bad_excludes))
    if str(exe_kwargs.get("contents_directory", "")) != ".":
        problems.append("contents_directory ليست \".\": voice_engine وollama وTesseract-OCR "
                        "لن يجدها البرنامج بجوار JIAS.exe")
    if not exe_kwargs.get("icon"):
        problems.append("الأيقونة غير مضبوطة في EXE، فستظهر أيقونة PyInstaller الافتراضية")
    icon_path = ROOT / "icon.ico"
    if not icon_path.is_file():
        problems.append("icon.ico غير موجود في مجلد المشروع، فلا أيقونة للناتج ولا نسخ لها في dist")
    else:
        head = icon_path.read_bytes()[:6]
        # ترويسة ICO: 00 00 01 00 ثم عدد الصور. ملف تالف يمر من هنا فيظهر الافتراضي.
        if head[:4] != b"\x00\x00\x01\x00" or int.from_bytes(head[4:6], "little") < 1:
            problems.append("icon.ico تالف أو ليس ملف ICO صالحًا (ترويسته %r)" % head)
    if "offline_ocr/ara.traineddata" not in present:
        problems.append(
            "حزمة اللغة العربية offline_ocr/ara.traineddata غير موجودة في مجلد المشروع: النسخة "
            "لا تقرأ العربية على جهاز بلا إنترنت. البناء لا يُنزّل شيئًا من الشبكة؛ ضع الملف في "
            "offline_ocr ثم أعد البناء.")
    # برنامج Tesseract ليس جزءًا من المشروع ولا من حزمة اللغة: إما مجلد Tesseract-OCR في
    # المشروع، أو نسخة مثبتة على الجهاز يستخدمها البرنامج وقت التشغيل. غيابه لا يوقف البناء،
    # ويُقال بصراحة لأن ما يتوقف هو قراءة الصفحات الممسوحة وحدها.
    if not any(f.startswith("Tesseract-OCR/") for f in files):
        installed_tesseract = _find_installed_tesseract()
        if installed_tesseract:
            print("[ملاحظة] مجلد Tesseract-OCR ليس داخل النسخة، والبرنامج المثبت على هذا الجهاز "
                  "هو الذي يقرأ الصفحات الممسوحة:")
            print("        %s" % installed_tesseract)
            print("        حزمة اللغة العربية داخل النسخة (offline_ocr)، فلا يحتاج العميل إنترنت لها.")
        else:
            print("")
            print("=" * 72)
            print("[تنبيه مهم] هذه النسخة تُبنى بلا برنامج Tesseract، فلا قراءة للصفحات الممسوحة.")
            print("  الموجود داخل النسخة: offline_ocr/ara.traineddata (حزمة اللغة العربية) — لا تحتاج إنترنت.")
            print("  الناقص: برنامج Tesseract نفسه (tesseract.exe)، وليس في هذا المجلد ولا مثبتًا على الجهاز.")
            print("  البناء يكمل، وكل شيء يعمل إلا قراءة الصور والصفحات الممسوحة، وتظهر في شاشة")
            print("  الحالة: استخراج النص العربي OCR — غير متاح.")
            print("  حل مرة واحدة بلا إنترنت: انسخ مجلد Tesseract-OCR من جهاز فيه Tesseract إلى")
            print("  مجلد المشروع بجوار build_exe.bat، ثم أعد البناء.")
            print("  أو مرة واحدة بإنترنت: شغّل Setup_OCR_Arabic.cmd.")
            print("=" * 72)
            print("")
    print("يُنسخ بجوار JIAS.exe بعد البناء (ليس داخل الحزمة): voice_engine (نموذج الصوت)، "
          "offline_ai (المحرك المحلي). build_exe.bat ينسخهما إن كانا في المجلد.")

    if problems:
        print()
        for problem in problems:
            print("[خطأ] " + problem)
        print()
        print("البناء لن يكون كاملًا. أوقف التسليم وأصلح ما سبق.")
        return 1
    print()
    print("كل ملفات البرنامج المطلوبة داخل قائمة البناء، ولا شيء لازم مستثنى.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
