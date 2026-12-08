# -*- coding: utf-8 -*-
"""بناء حزمة الصوت العربية (مرة واحدة) كملف ZIP منفصل عن تحديثات البرنامج.

نموذج التعرف على الصوت حجمه مئات الميجابايت، ولو ركب مع كل تحديث لصار كل إصلاح
صغير تحميلًا ثقيلًا. هذه الحزمة تُنزَّل مرة واحدة، وبعدها تبقى تحديثات install_vX خفيفة.
تعمل على جهاز التطوير نفسه، بلا إنترنت.
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(ROOT, "voice_models", "faster-whisper-small-ct2")
ENGINE_DIR = os.path.join(ROOT, "voice_engine")   # whisper.cpp: exe + ggml model، بلا بايثون
SETUP = "Setup_Voice_Arabic.cmd"
README = "خطوات_تركيب_الصوت.txt"
TARGET = "JIAS_Voice_Arabic_Setup.zip"

STEPS = """حزمة الصوت العربية — تُثبَّت مرة واحدة فقط
=========================================

هذه الحزمة منفصلة عن تحديثات البرنامج. تُفك داخل مجلد البرنامج نفسه
(نفس المكان الذي فيه run.bat)، فيظهر مجلد voice_engine جواره، ثم يُشغَّل
Setup_Voice_Arabic.cmd مرة واحدة.

محتوى الحزمة: whisper-cli.exe ومعه ملفات dll، ونموذج ggml للعربية، وعيّنة
اختبار قصيرة. لا تحتاج بايثون ولا إنترنت ولا أي تثبيت على الجهاز.

بعد التثبيت يعمل البحث الصوتي بلا إنترنت، ولا يخرج أي صوت من الجهاز.

لو لم تُثبَّت هذه الحزمة، يظل البرنامج يعمل كاملًا، ويظهر زر الصوت معطّلًا
مع سطر يوضح أن الحزمة مطلوبة. لا يتعطل شيء آخر.

تحديثات install_vX بعد ذلك لا تحتاج إعادة تنزيل هذه الحزمة.
"""


def build_engine_bundle():
    """حزمة whisper.cpp: ملف تنفيذي ونموذج ggml، لا تحتاج أي حزمة بايثون على جهاز العميل."""
    if not os.path.isdir(ENGINE_DIR):
        return 1
    with zipfile.ZipFile(TARGET, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as z:
        for base, dirs, files in os.walk(ENGINE_DIR):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                full = os.path.join(base, name)
                z.write(full, os.path.relpath(full, ROOT))
        # عيّنة قصيرة داخل الحزمة: Setup_Voice_Arabic.cmd يشغّل عليها اختباره، فلا يعتمد على ملف خارجها.
        sample = os.path.join(ROOT, "qa_fixtures", "voice", "08.wav")
        if os.path.exists(sample):
            z.write(sample, os.path.join("voice_engine", "selftest.wav"))
        if os.path.exists(os.path.join(ROOT, SETUP)):
            z.write(os.path.join(ROOT, SETUP), SETUP)
        z.writestr(README, STEPS)
    print("تم بناء %s — %.0f ميجابايت" % (TARGET, os.path.getsize(TARGET) / (1024 * 1024)))
    return 0


def main():
    if os.path.isdir(ENGINE_DIR):
        return build_engine_bundle()
    if not os.path.isdir(MODEL_DIR):
        print("نموذج الصوت غير موجود في voice_models/faster-whisper-small-ct2")
        return 1
    with zipfile.ZipFile(TARGET, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as z:
        for base, dirs, files in os.walk(MODEL_DIR):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                full = os.path.join(base, name)
                z.write(full, os.path.relpath(full, ROOT))
        if os.path.exists(os.path.join(ROOT, SETUP)):
            z.write(os.path.join(ROOT, SETUP), SETUP)
        z.writestr(README, STEPS)
    print("تم بناء %s — %.0f ميجابايت" % (TARGET, os.path.getsize(TARGET) / (1024 * 1024)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
