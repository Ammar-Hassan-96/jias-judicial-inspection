# -*- mode: python ; coding: utf-8 -*-
"""بناء نسخة الملف الواحد (JIAS.exe) من المصدر.

يُستخدم هكذا:  pyinstaller jias.spec
الناتج: dist/JIAS.exe

لا يضيف هذا الملف أي منطق للبرنامج. هو قائمة بما يجب أن يدخل داخل الملف الواحد:
الصفحة والواجهة والخطوط وملفات الخادم وملفات الأدلة النصية.
Tesseract وOllama لا يدخلان داخل الملف: حجمهما كبير، ويوضعان بجواره في مجلدين.
"""
import glob
import os

from PyInstaller.utils.hooks import collect_submodules

BASE = os.path.abspath(os.getcwd())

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
]

# قوالب JSON في الجذر (أشكال الأرقام وغيرها) تُجمع آليًا مثل الوحدات: قالب جديد
# يُضاف بلا تعديل هذا الملف. كان digit_templates.json مكتوبًا باليد، ونسي
# table_digit_templates.json فكان سيصل للعميل بلا أشكال أرقام.
for _tpl in sorted(glob.glob(os.path.join(BASE, "*.json"))):
    datas.append((_tpl, "."))

for doc in glob.glob(os.path.join(BASE, "*.txt")):
    name = os.path.basename(doc)
    if name == "requirements.txt":
        continue
    datas.append((doc, "."))

# ملفات jias_parts تُقرأ وتُنفَّذ وقت التشغيل، فلا يراها التحليل الآلي.
# وحدات المشروع في جذر المجلد تُجمع آليًا من الملفات الموجودة نفسها (glob)، فلا تُنسى
# وحدة جديدة عند إضافتها. تُستثنى ملفات الاختبار ونقطة التشغيل.
_project_modules = sorted(
    os.path.splitext(os.path.basename(_p))[0]
    for _p in glob.glob(os.path.join(BASE, "*.py"))
    if not os.path.basename(_p).startswith("test_")
    and os.path.basename(_p) not in ("jias_exe_entry.py", "verify_exe_bundle.py")
)

hiddenimports = _project_modules + [
    "fastapi", "starlette", "pydantic", "pydantic_settings", "fitz", "docx", "pytesseract",
    "PIL", "PIL.Image", "rank_bm25", "httpx", "httpcore", "multipart", "python_multipart",
    "sqlcipher3", "sqlcipher3.dbapi2", "anyio", "h11", "click", "typing_extensions",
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
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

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
    icon=os.path.join(BASE, "icon.ico") if os.path.exists(os.path.join(BASE, "icon.ico")) else None,
)
