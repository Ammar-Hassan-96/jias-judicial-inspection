# -*- coding: utf-8 -*-
"""قياس دقة التعرف على الصوت على هذا الجهاز.

يشغّل كل نموذج موجود في مجلد voice_models على تسجيلات معروفة النص، ويطبع
نسبة الخطأ (WER/CER) والزمن، ويكتب التقرير في ملف نصي بجوار السكربت.

الغرض: معرفة هل النموذج الأكبر (medium) يستحق حجمه فعلاً على جهاز المستخدم،
بدلاً من الحكم بالتخمين. النص المرجعي في qa_fixtures/voice/refs.json.

التشغيل: انقر مزدوجاً على «قياس_دقة_الصوت.cmd»، أو:
    python measure_voice_accuracy.py
    python measure_voice_accuracy.py --limit 3          # أول 3 تسجيلات فقط
    python measure_voice_accuracy.py --no-prompt        # بدون تمرير مفردات المنظومة
"""
import argparse
import io
import json
import os
import re
import sys
import time

# وحدة تحكم ويندوز الافتراضية لا تطبع العربية؛ هذا يجعل الطباعة لا تنكسر لو شُغّل الملف بنقرة مزدوجة.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "qa_fixtures", "voice")
MODELS = os.path.join(HERE, "voice_models")

# نفس مفردات المنظومة التي يمررها التطبيق للمحرك (p23_voice.voice_vocabulary).
# التطبيق يضيف بعدها عناوين المكتبة من قاعدة البيانات؛ هنا الكلمات الأساسية فقط.
VOCABULARY = ["القضية", "المذكرة", "المكاتبة", "الملف", "القاضي", "التفتيش", "النيابة",
              "الحكم", "الطعن", "المادة", "البند", "الإحصاء", "الترقية", "النموذج",
              "الحيثيات", "الفحص", "الطلب", "الشكوى", "التفتيش القضائي", "النيابة الإدارية",
              "تقرير الترقية", "الدرجة الممتازة", "النماذج", "نموذج الفحص الفني",
              "قانون السلطة القضائية", "ملف التفتيش", "الإحصاء الشهري"]

DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640\u06D6-\u06ED]")


def normalize(text):
    """توحيد النص قبل المقارنة: بلا تشكيل، أ/إ/آ←ا، ى←ي، ة←ه، بلا ترقيم، أرقام عربية←لاتينية."""
    s = DIAC.sub("", text or "")
    s = s.translate(str.maketrans("أإآٱ", "اااا")).replace("ى", "ي").replace("ة", "ه")
    s = s.replace("ؤ", "و").replace("ئ", "ي").replace("ء", "")
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"[٠-٩]", lambda m: str(ord(m.group()) - 0x0660), s)
    s = re.sub(r"[۰-۹]", lambda m: str(ord(m.group()) - 0x06F0), s)
    return " ".join(s.split())


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def wer(ref, hyp):
    r = normalize(ref).split()
    h = normalize(hyp).split()
    return edit_distance(r, h) / max(1, len(r))


def cer(ref, hyp):
    r = normalize(ref).replace(" ", "")
    h = normalize(hyp).replace(" ", "")
    return edit_distance(r, h) / max(1, len(r))


def load_refs(samples):
    path = os.path.join(samples, "refs.json")
    if not os.path.exists(path):
        raise SystemExit("لم أجد %s — ضع التسجيلات وملف refs.json في هذا المجلد." % path)
    with io.open(path, encoding="utf-8") as f:
        items = json.load(f)
    missing = [it["file"] for it in items if not os.path.exists(os.path.join(samples, it["file"]))]
    if missing:
        raise SystemExit("تسجيلات ناقصة: " + ", ".join(missing))
    return items


def find_models(models_dir):
    if not os.path.isdir(models_dir):
        raise SystemExit("لم أجد مجلد النماذج: %s" % models_dir)
    found = []
    for name in sorted(os.listdir(models_dir)):
        full = os.path.join(models_dir, name)
        if os.path.isdir(full) and name.startswith("faster-whisper"):
            found.append((name, full))
    if not found:
        raise SystemExit("لا يوجد نموذج في %s — شغّل تحديث البرنامج (install) مرة واحدة." % models_dir)
    return found


def measure(model_dir, items, use_prompt, limit):
    from faster_whisper import WhisperModel
    t0 = time.time()
    model = WhisperModel(model_dir, device="cpu", compute_type="int8")
    load_sec = round(time.time() - t0, 1)
    prompt = "، ".join(VOCABULARY) if use_prompt else None
    rows = []
    for it in items[:limit] if limit else items:
        t1 = time.time()
        segments, _info = model.transcribe(
            os.path.join(SAMPLES, it["file"]), language="ar", beam_size=5,
            vad_filter=True, initial_prompt=prompt, condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
        rows.append({"file": it["file"], "ref": it["ref"], "hyp": text,
                     "sec": round(time.time() - t1, 1)})
    del model
    return load_sec, rows


def report_line(name, rows, load_sec):
    w = sum(wer(r["ref"], r["hyp"]) for r in rows) / len(rows)
    c = sum(cer(r["ref"], r["hyp"]) for r in rows) / len(rows)
    sec = sum(r["sec"] for r in rows)
    return ("%-34s | WER %5.1f%% | CER %5.1f%% | زمن %5.1fs للـ%d تسجيل | تحميل %ss"
            % (name, w * 100, c * 100, sec, len(rows), load_sec)), w, c


def main():
    global SAMPLES
    ap = argparse.ArgumentParser(description="قياس دقة التعرف على الصوت")
    ap.add_argument("--samples", default=SAMPLES)
    ap.add_argument("--models", default=MODELS)
    ap.add_argument("--limit", type=int, default=0, help="أول كم تسجيل فقط")
    ap.add_argument("--no-prompt", action="store_true", help="بدون تمرير مفردات المنظومة")
    ap.add_argument("--out", default=os.path.join(HERE, "voice_accuracy_report.txt"))
    args = ap.parse_args()

    SAMPLES = args.samples
    items = load_refs(args.samples)
    models = find_models(args.models)
    lines = ["قياس دقة التعرف على الصوت — %s" % time.strftime("%Y-%m-%d %H:%M"),
             "التسجيلات: %d | مفردات المنظومة: %s" % (len(items), "لا" if args.no_prompt else "نعم"),
             ""]
    summary = []
    for name, path in models:
        print("أشغّل %s ..." % name)
        try:
            load_sec, rows = measure(path, items, not args.no_prompt, args.limit)
        except Exception as exc:
            msg = "%-34s | تعذر التشغيل: %s: %s" % (name, type(exc).__name__, exc)
            print(msg)
            lines.append(msg)
            continue
        line, w, c = report_line(name, rows, load_sec)
        print(line)
        lines.append(line)
        summary.append((name, w, c))
        worst = sorted(rows, key=lambda r: -wer(r["ref"], r["hyp"]))[:2]
        for r in worst:
            lines.append("   أسوأ: %s" % r["file"])
            lines.append("     الأصل : %s" % r["ref"])
            lines.append("     المسموع: %s" % r["hyp"])
    if len(summary) > 1:
        best = min(summary, key=lambda s: s[1])
        lines += ["", "الأفضل: %s (WER %.1f%%)" % (best[0], best[1] * 100)]
    with io.open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("")
    print("التقرير في: %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
