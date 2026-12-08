# -*- coding: utf-8 -*-
"""فحص النسخة المبنية نفسها: يقول ما ينقص داخل JIAS.exe أو بجواره، ويفشل إن نقص شيء لازم.

سبب وجوده: verify_exe_bundle.py يفحص قائمة البناء في مجلد المصدر، ولا يستطيع أن يثبت
أن المكتبات وصلت فعلًا إلى الملف المبني. الفحص هنا يعمل داخل النسخة المبنية:
    JIAS.exe --self-check
فيستورد المكتبات فعليًا (numpy وSQLCipher وPyMuPDF وغيرها)، ويفتح كل أجزاء البرنامج،
ويتأكد أن ملف العربية لقراءة الصور وملفات الواجهة داخل النسخة.

كل الرسائل بالإنجليزية عن قصد: نافذة cmd على جهاز لم يُجهَّز بعد قد لا تعرض العربية.
"""
from __future__ import annotations

import os
import tempfile

# مكتبات لا بد منها لتشغيل البرنامج كاملًا. الاسم الذي يُطبع هو ما يفهمه من يقرأ الشاشة.
REQUIRED_MODULES = (
    ("fastapi", "web server"),
    ("uvicorn", "web server"),
    ("pydantic", "validation"),
    ("fitz", "PDF reading (PyMuPDF)"),
    ("docx", "Word reading and export"),
    ("PIL", "images (Pillow)"),
    ("pytesseract", "OCR bridge"),
    ("rank_bm25", "search ranking"),
    ("httpx", "local AI calls"),
    ("numpy", "table layout and digit reader"),
    ("sqlcipher3.dbapi2", "encrypted vault (SQLCipher)"),
    ("cryptography", "HTTPS certificate for phone access"),
    ("ocr_layout", "table structure"),
    ("table_digits", "digit second reader"),
    ("numeric_audit", "numeric checks"),
    ("inspection_engine", "inspection rules"),
    ("longdoc_engine", "long documents"),
    ("lan_access", "phone access over Wi-Fi"),
)

# ملفات لا بد أن تكون داخل النسخة (نسبية إلى مجلد ملفات البرنامج).
REQUIRED_FILES = (
    "index.html",
    "style.css",
    "js/parts/s02_inspections_analysis.js",
    "jias_parts/p23_voice.py",
    "fonts/IBMPlexSansArabic-Regular.woff",
    "reference_seed/judicial_instructions_30_2024.pdf",
    "offline_ocr/ara.traineddata",
    "digit_templates.json",
    "table_digit_templates.json",
)

# ما يُفحص بجوار البرنامج: نقصه لا يمنع التشغيل، لكنه يُقال بصراحة.
OPTIONAL_BESIDE = (
    ("Tesseract-OCR/tesseract.exe", "reading scanned pages"),
    ("voice_engine/whisper-cli.exe", "voice search and dictation"),
    ("ollama/ollama.exe", "local AI analysis"),
    ("offline_ai/ollama/ollama.exe", "local AI analysis, offline bundle"),
)


def _find(relative: str) -> str:
    import jias_paths
    for base in jias_paths.resource_dirs():
        full = os.path.join(base, *relative.split("/"))
        if os.path.exists(full):
            return full
    return ""


def run() -> int:
    problems = 0
    print("JIAS self-check")
    print("program folder : %s" % _program_folder())
    print("data folder    : %s" % _data_folder_note())
    print("")

    # خزنة مؤقتة: الفحص لا يلمس بيانات المستخدم ولا ينشئ له خزنة.
    os.environ.setdefault("JIAS_AUTO_MODEL", "0")
    os.environ["JIAS_DATA_DIR"] = tempfile.mkdtemp(prefix="jias-selfcheck-")

    print("-- libraries --")
    for name, why in REQUIRED_MODULES:
        try:
            __import__(name)
            print("   OK      %-18s %s" % (name, why))
        except Exception as exc:                      # noqa: BLE001 - نطبع السبب كما هو
            problems += 1
            print("   MISSING %-18s %s (%s: %s)" % (name, why, type(exc).__name__, exc))

    print("")
    print("-- every program part loads --")
    try:
        import main
        if main.PART_ERRORS:
            problems += 1
            print("   FAIL    parts not loaded: %s" % ", ".join(sorted(main.PART_ERRORS)))
            for name, reason in sorted(main.PART_ERRORS.items()):
                print("           %s: %s" % (name, reason))
        else:
            print("   OK      all %d parts loaded" % len(main.PARTS))
    except Exception as exc:                          # noqa: BLE001
        problems += 1
        print("   FAIL    the program does not start: %s: %s" % (type(exc).__name__, exc))

    print("")
    print("-- files inside the build --")
    for relative in REQUIRED_FILES:
        if _find(relative):
            print("   OK      %s" % relative)
        else:
            problems += 1
            print("   MISSING %s" % relative)

    print("")
    print("-- files beside the program --")
    for relative, why in OPTIONAL_BESIDE:
        found = _find(relative)
        print("   %-7s %-38s %s" % ("FOUND" if found else "absent", relative, why))

    print("")
    if problems:
        print("SELF-CHECK FAILED: %d problem(s). Do not ship this build." % problems)
        return 1
    print("SELF-CHECK PASSED: every required library and file is inside this build.")
    return 0


def _program_folder() -> str:
    import jias_paths
    return jias_paths.app_dir()


def _data_folder_note() -> str:
    """مكان الخزنة كما سيستخدمه البرنامج فعلًا (نفس القاعدة التي يعمل بها p01)."""
    import jias_paths
    return jias_paths.data_dir()


if __name__ == "__main__":
    raise SystemExit(run())
