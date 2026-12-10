"""نقطة تشغيل JIAS.exe (نسخة المجلد الواحد).

هذا الملف لا يغيّر منطق البرنامج. وظيفته شيئان فقط:
1) أن يجد Tesseract وOllama إن كانا موضوعين بجوار ملف التشغيل.
2) أن يشغّل الخادم المحلي ويفتح المتصفح، كما يفعل run.bat.

النسخة المبنية لا تحتاج Python على الجهاز. وتحتاج Tesseract-OCR لقراءة الصفحات
الممسوحة، وOllama للتحليل التوليدي، إن أردت هاتين الوظيفتين (وحزمة اللغة العربية
في offline_ocr تكفي للعربية إن وُجد أي Tesseract).
"""
import os
import subprocess
import sys
import urllib.request

import jias_paths

OLLAMA_URL = "http://127.0.0.1:11434/api/tags"


def _base_dir() -> str:
    """مجلد ملف التشغيل نفسه (بجواره Tesseract وOllama وvoice_engine)."""
    return jias_paths.app_dir()


def _add_to_path(folder: str) -> None:
    current = os.environ.get("PATH", "")
    if folder not in current.split(os.pathsep):
        os.environ["PATH"] = folder + os.pathsep + current


def _prepare_tesseract(base: str) -> None:
    exe = os.path.join(base, "Tesseract-OCR", "tesseract.exe")
    if not os.path.exists(exe):
        return
    folder = os.path.dirname(exe)
    os.environ.setdefault("TESSERACT_CMD", exe)
    os.environ.setdefault("TESSDATA_PREFIX", os.path.join(folder, "tessdata"))
    _add_to_path(folder)


def _ollama_running() -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(OLLAMA_URL, timeout=1):
            return True
    except Exception:
        return False


def _prepare_ollama(base: str) -> None:
    # نفس ترتيب run.bat: الحزمة التي تعمل بلا إنترنت أولًا، ثم مجلد ollama العادي.
    exe = ""
    for parts in (("offline_ai", "ollama", "ollama.exe"), ("ollama", "ollama.exe")):
        candidate = os.path.join(base, *parts)
        if os.path.exists(candidate):
            exe = candidate
            break
    if not exe:
        return
    folder = os.path.dirname(exe)
    os.environ.setdefault("OLLAMA_MODELS", os.path.join(folder, "models"))
    os.environ.setdefault("OLLAMA_HOST", "127.0.0.1:11434")
    _add_to_path(folder)
    if _ollama_running():
        return
    try:
        subprocess.Popen(
            [exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        print("تعذّر تشغيل Ollama تلقائيًا. شغّله من قائمة ابدأ قبل التحليل التوليدي.")


def main() -> None:
    base = _base_dir()
    _prepare_tesseract(base)
    _prepare_ollama(base)
    # فحص النسخة المبنية: يقول ما ينقص داخل JIAS.exe أو بجواره، ويفشل إن نقص شيء لازم.
    # يُستدعى من build_exe.bat بعد البناء، فلا تُسلَّم نسخة ناقصة المكتبات.
    if "--self-check" in sys.argv[1:]:
        import build_self_check
        sys.exit(build_self_check.run())
    # تجربة الصوت والمساعد من داخل النسخة المبنية: لا Python بجوار الملف، فالفحص
    # الذي يعتمد على تشغيل سكربت Python لا يعمل عند العميل. نفس الفحص هنا.
    if "--voice-check" in sys.argv[1:]:
        import verify_voice_and_assistant
        sys.exit(verify_voice_and_assistant.main())
    import start_local
    start_local.main()


if __name__ == "__main__":
    main()
