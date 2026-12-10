# -*- mode: python ; coding: utf-8 -*-
"""بناء JIAS.exe من المصدر: مجلد واحد فيه البرنامج وكل مكتباته وملفاته.

يُستخدم هكذا:  build_exe.bat      (أو: pyinstaller jias.spec)
الناتج: مجلد dist\\JIAS وفيه JIAS.exe وكل ما يحتاجه.

ما تغيّر عن النسخة السابقة، وسببه:
1) ONE_FILE = False: النسخة مجلد واحد. الملف الواحد يفك نفسه في %TEMP% عند كل تشغيل،
   والمكتبات وحدها نحو 185 ميجابايت، فيتأخر الإقلاع على جهاز بذاكرة 8 جيجابايت.
2) contents_directory=".": ملفات البناء توضع في نفس مجلد JIAS.exe لا في مجلد _internal.
   وبهذا يصبح مجلد البرنامج وقت التشغيل هو نفسه المجلد الذي يرى فيه الكود __file__،
   فيجد voice_engine وollama وTesseract-OCR بجوار JIAS.exe بلا تعديل كود.
3) offline_ocr: كان خارج الحزمة، فمن لا يملك Tesseract عربيًا لا يقرأ صفحة ممسوحة.
4) Tesseract-OCR وملفات التجهيز: تدخل النسخة إن كانت في مجلد البناء، فيعمل OCR على
   جهاز بلا إنترنت وبلا تثبيت شيء.
5) numpy: كان في excludes مع أن ocr_layout.py وtable_digits.py يستوردانه في أول سطر،
   فيسقط بناء الجداول وقارئ الأرقام الثاني بلا أي رسالة. والآن يدخل مع hiddenimports.
6) cryptography: تُستورد بالاسم داخل lan_access.py وقت الحاجة، فلا يراها التحليل الآلي،
   وهي التي تصنع شهادة HTTPS للهاتف بلا openssl على الجهاز.
"""
import glob
import os

from PyInstaller.utils.hooks import collect_submodules

ONE_FILE = False          # True = ملف واحد. لا نوصي به لهذا الحجم (نموذج الصوت 574 ميجابايت).

# مجلد المشروع من موضع هذا الملف نفسه، لا من مجلد التشغيل الحالي.
BASE = os.path.dirname(os.path.abspath(SPEC))

datas = [
    (os.path.join(BASE, "index.html"), "."),
    (os.path.join(BASE, "style.css"), "."),
    (os.path.join(BASE, "manifest.webmanifest"), "."),
    (os.path.join(BASE, "sw.js"), "."),
    (os.path.join(BASE, "icon-192.png"), "."),
    (os.path.join(BASE, "icon-512.png"), "."),
    (os.path.join(BASE, "icon.ico"), "."),
    (os.path.join(BASE, "js"), "js"),
    (os.path.join(BASE, "fonts"), "fonts"),
    (os.path.join(BASE, "jias_parts"), "jias_parts"),
    (os.path.join(BASE, "reference_seed"), "reference_seed"),
    # العربية لقراءة الصفحات الممسوحة: تُنسخ إلى الخزنة عند أول استخدام.
    (os.path.join(BASE, "offline_ocr"), "offline_ocr"),
]

# Tesseract نفسه: نحو 150 ميجابايت. يدخل النسخة إن كان مجهزًا في مجلد البناء.
if os.path.isfile(os.path.join(BASE, "Tesseract-OCR", "tesseract.exe")):
    datas.append((os.path.join(BASE, "Tesseract-OCR"), "Tesseract-OCR"))

# أدوات تعمل بنقرة مزدوجة بجوار JIAS.exe بلا Python: تجهيز القراءة العربية، والتشغيل للهاتف.
for _tool in ("Setup_OCR_Arabic.cmd", "Run_WiFi.cmd"):
    if os.path.isfile(os.path.join(BASE, _tool)):
        datas.append((os.path.join(BASE, _tool), "."))

# قوالب JSON في الجذر (أشكال الأرقام وغيرها) تُجمع آليًا: قالب جديد يُضاف بلا تعديل هذا الملف.
for _tpl in sorted(glob.glob(os.path.join(BASE, "*.json"))):
    datas.append((_tpl, "."))

# الأدلة النصية.
for _doc in glob.glob(os.path.join(BASE, "*.txt")):
    if os.path.basename(_doc) != "requirements.txt":
        datas.append((_doc, "."))

# ملفات jias_parts تُقرأ وتُنفَّذ وقت التشغيل، فلا يراها التحليل الآلي.
# وحدات المشروع في جذر المجلد تُجمع آليًا من الملفات الموجودة نفسها (glob)، فلا تُنسى وحدة جديدة.
_project_modules = sorted(
    os.path.splitext(os.path.basename(_p))[0]
    for _p in glob.glob(os.path.join(BASE, "*.py"))
    if not os.path.basename(_p).startswith("test_")
    and os.path.basename(_p) not in ("jias_exe_entry.py", "verify_exe_bundle.py")
)

hiddenimports = _project_modules + [
    "fastapi", "starlette", "pydantic", "pydantic_settings",
    "fitz", "pymupdf", "docx", "pytesseract",
    "PIL", "PIL.Image", "rank_bm25", "httpx", "httpcore",
    "multipart", "python_multipart",
    "sqlcipher3", "sqlcipher3.dbapi2", "sqlcipher3._sqlite3",
    "numpy",                        # ocr_layout.py وtable_digits.py يحتاجانه في أول سطر
    "cryptography",                 # شهادة HTTPS للهاتف، تُستورد داخل دالة وقت الحاجة
    "cryptography.hazmat.primitives.asymmetric.rsa",
    "cryptography.hazmat.primitives.serialization",
    "anyio", "h11", "click", "typing_extensions",
    "uvicorn.logging", "uvicorn.loops", "uvicorn.loops.auto", "uvicorn.loops.asyncio",
    "uvicorn.protocols", "uvicorn.protocols.http", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl", "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto", "uvicorn.lifespan", "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
]

# الوحدات الفرعية لمكتبات الويب والتحقق: تُجمع كلها لأن بعضها يُستورد بالاسم وقت التشغيل.
for _pkg in ("fastapi", "starlette", "uvicorn", "pydantic"):
    hiddenimports += collect_submodules(_pkg)

a = Analysis(
    [os.path.join(BASE, "jias_exe_entry.py")],
    pathex=[BASE],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # numpy كان هنا فسقط بناء الجداول وقارئ الأرقام. الباقي لا يستخدمه البرنامج.
    excludes=["tkinter", "matplotlib", "pandas", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

_icon = os.path.join(BASE, "icon.ico") if os.path.exists(os.path.join(BASE, "icon.ico")) else None
print("[ICON] exe icon = %s | exists = %s" % (_icon, bool(_icon) and os.path.exists(_icon)))
if not _icon:
    raise SystemExit("[STOP] icon.ico is not next to this spec: the exe would wear the PyInstaller icon.")

if ONE_FILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="JIAS",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=True,
        disable_windowed_traceback=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=_icon,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="JIAS",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=True,
        disable_windowed_traceback=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=_icon,
        contents_directory=".",      # كل شيء بجوار JIAS.exe، لا في مجلد _internal
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="JIAS")
