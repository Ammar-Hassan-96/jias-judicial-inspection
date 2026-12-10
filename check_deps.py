# -*- coding: utf-8 -*-
"""يسمّي المكتبة الناقصة بالاسم، ويعطي أمر pip الذي يصلحها.

سبب وجود هذا الملف: build_exe.bat كان يستورد إحدى عشرة مكتبة في سطر واحد، وأي
فشل يُطبع معه «[STOP] A library is missing on this computer» بلا اسم. توقف البناء
عند صاحب المشروع مرتين بهذه الرسالة، ولم يكن يستطيع أن يعرف أي مكتبة ينقصه ولا
ما يفعله. الآن تُستورد كل مكتبة وحدها، ويُطبع كل ناقص باسم حزمته في pip، ثم أمر
واحد جاهز للنسخ.

الخرج إنجليزي ASCII لأن cmd.exe يقرأه بترميز وحدة التحكم، والأسماء نفسها إنجليزية.

الاستخدام:
    python check_deps.py      رمز الخروج 0 إن كانت كلها موجودة، و1 إن نقص شيء.
"""
import contextlib
import importlib
import io
import sys
import warnings

# (اسم الاستيراد، اسم الحزمة في pip) — الاثنان يختلفان في أربع مكتبات.
REQUIRED = (
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("fitz", "PyMuPDF"),
    ("docx", "python-docx"),
    ("httpx", "httpx"),
    ("pytesseract", "pytesseract"),
    ("PIL", "Pillow"),
    ("rank_bm25", "rank-bm25"),
    ("sqlcipher3", "sqlcipher3"),
    ("numpy", "numpy"),
    ("cryptography", "cryptography"),
)


def _ascii(text):
    """رسالة خطأ المكتبة قد تحمل مسارًا أو حرفًا عربيًا؛ لا نكسر به نافذة cmd."""
    return str(text).encode("ascii", "replace").decode("ascii")


def missing(required=REQUIRED):
    """[(module, package, reason)] لكل مكتبة لا تُستورد، بترتيب REQUIRED.

    نلتقط أي خطأ لا ImportError وحده: المكتبة الموجودة والمعطوبة على ويندوز ترمي
    OSError «DLL load failed»، وهي أيضًا ناقصة من نظر المستخدم.
    """
    out = []
    for module, package in required:
        try:
            # مكتبة تُطبع تحذيرها وقت الاستيراد (fitz في PyMuPDF يكتب على stdout لا
            # stderr) لا نُظهر تحذيرها هنا: تقرير المكتبات يجب أن يبقى سطرين واضحين،
            # والسبب الحقيقي إن وُجد يصلنا من نص الاستثناء نفسه لا من طباعة المكتبة.
            with warnings.catch_warnings(), contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(io.StringIO()):
                warnings.simplefilter("ignore")
                importlib.import_module(module)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:
            out.append((module, package, _ascii("%s: %s" % (type(exc).__name__, exc))))
    return out


def pip_command(packages):
    """الأمر الذي يثبّت الحزم الناقصة على نفس مفسّر بايثون الذي شغّل هذا الملف."""
    return '"%s" -m pip install %s' % (sys.executable, " ".join(packages))


def main():
    bad = missing()
    if not bad:
        print("[OK] the %d libraries this program needs are all here." % len(REQUIRED))
        return 0
    print("[STOP] %d of the %d libraries this program needs are missing or broken:" % (len(bad), len(REQUIRED)))
    for module, package, reason in bad:
        print("   - pip package %s  (import name %s)" % (package, module))
        print("       reason: %s" % reason)
    print("")
    print("The exact command that fixes them (run it in this folder):")
    print("  " + pip_command([package for _, package, _ in bad]))
    print("")
    print("Or double-click Install_Requirements.cmd in this folder, then run this file again.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
