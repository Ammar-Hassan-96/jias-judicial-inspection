# -*- coding: utf-8 -*-
"""يقرر من أي مجلد يقرأ Tesseract بيانات العربية، ويثبت أن الملف موجود هناك فعلًا.

سبب وجود هذا الملف: كان القرار داخل p06 فيصير من الصعب اختباره، وسقط مرة بلا رسالة
واضحة: مُرِّر إلى Tesseract مجلد لا يحوي ara.traineddata، فقال Tesseract
Failed loading language ara، وبقيت شاشة الحالة تقول «غير متاح» بلا سبب مفهوم.

القاعدة:
1) حزمة العربية التي نسلّمها في offline_ocr أولًا، دائمًا، وأيًّا كان tesseract.exe.
   ويُمرَّر المجلد الذي فيه الملف نفسه بلا نسخ، فلا يمكن أن يشير إلى مجلد فارغ.
2) النسخ إلى مجلد البيانات لا يُستعمل إلا إذا كان مسار الحزمة غير لاتيني، لأن Tesseract
   لا يقرأ مسارًا غير لاتيني.
3) بيانات تثبيت الجهاز احتياط فقط إن لم تكن الحزمة في النسخة.
"""
import os
import re
import shutil


class TessdataUnavailable(Exception):
    """لا يوجد مجلد بيانات عربية صالح: الرسالة تسمّي المسارات التي فُحصت."""


def _has_arabic(folder):
    return os.path.isfile(os.path.join(folder, "ara.traineddata"))


def _normalize_names(folder, data_dir):
    """تثبيتات ويندوز القديمة تسمّي الملف «ara .traineddata» بمسافة قبل الامتداد."""
    malformed = [n for n in os.listdir(folder) if re.fullmatch(r"ara\s+\.traineddata", n, re.IGNORECASE)]
    if not malformed:
        return ""
    target_dir = os.path.join(data_dir, "tessdata_normalized")
    os.makedirs(target_dir, exist_ok=True)
    for name in os.listdir(folder):
        if name.lower().endswith(".traineddata"):
            clean = re.sub(r"\s+(\.traineddata)$", r"\1", name, flags=re.IGNORECASE)
            shutil.copy2(os.path.join(folder, name), os.path.join(target_dir, clean))
    return target_dir


def _bundled_file(resource_dirs):
    for base in resource_dirs:
        candidate = os.path.join(base, "offline_ocr", "ara.traineddata")
        if os.path.isfile(candidate):
            return candidate
    return ""


def resolve(tesseract_path, data_dir, resource_dirs, short_path=None):
    """يعيد نص --tessdata-dir جاهزًا، أو يرفع TessdataUnavailable بالمسارات المفحوصة."""
    short_path = short_path or (lambda p: p)
    checked = []
    bundled = _bundled_file(resource_dirs)

    if bundled:
        folder = os.path.dirname(bundled)
        if not folder.isascii():
            # مسار غير لاتيني: يُنسخ إلى مجلد البيانات، ويُتحقق من النسخة قبل تمريرها.
            folder = os.path.join(data_dir, "tessdata_normalized")
            os.makedirs(folder, exist_ok=True)
            target = os.path.join(folder, "ara.traineddata")
            if not os.path.isfile(target) or os.path.getsize(target) != os.path.getsize(bundled):
                shutil.copy2(bundled, target)
            if not os.path.isfile(target):
                raise TessdataUnavailable(
                    "تعذر نسخ حزمة اللغة العربية من %s إلى %s، فلا قراءة للصفحات الممسوحة."
                    % (bundled, target))
        if _has_arabic(folder):
            return '--tessdata-dir "%s"' % short_path(folder).replace(os.sep, "/")
        checked.append(folder)

    candidates = []
    configured = (os.environ.get("TESSDATA_PREFIX") or "").strip()
    if configured and os.path.isdir(configured):
        candidates.append(configured)
        nested = os.path.join(configured, "tessdata")
        if os.path.isdir(nested):
            candidates.append(nested)
    if tesseract_path:
        adjacent = os.path.join(os.path.dirname(tesseract_path), "tessdata")
        if os.path.isdir(adjacent):
            candidates.append(adjacent)

    for folder in dict.fromkeys(candidates):
        checked.append(folder)
        usable = folder if _has_arabic(folder) else _normalize_names(folder, data_dir)
        if usable and _has_arabic(usable):
            path = short_path(usable)
            if not path.isascii():
                raise TessdataUnavailable(
                    "مسار بيانات OCR العربي غير لاتيني (%s) وTesseract لا يقرأه. انقل مجلد "
                    "البيانات إلى مسار لاتيني." % usable)
            return '--tessdata-dir "%s"' % path.replace(os.sep, "/")

    raise TessdataUnavailable(
        "حزمة اللغة العربية غير موجودة: offline_ocr/ara.traineddata مفقود من النسخة، ولا "
        "يوجد بديل عربي صالح في Tesseract المثبت على الجهاز. المسارات التي فُحصت: %s"
        % (" | ".join(checked) or "لا شيء"))
