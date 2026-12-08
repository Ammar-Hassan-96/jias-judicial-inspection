# ================= البحث الصوتي المحلي (بلا إنترنت، وبلا إرسال أي صوت خارج الجهاز) =================
# الصوت يصل من المتصفح كـ WAV 16kHz أحادي (يُسجَّل في المتصفح نفسه، فلا حاجة إلى ffmpeg).
# الموديل يُحمَّل عند أول استخدام، ويُفرَّغ من الذاكرة بعد فترة خمول، حتى يعمل على جهاز
# فيه OCR والمساعد أيضًا. لا شيء يُعدَّل من الصوت: الأمر يُعرض على المستخدم أولًا.
import array
import base64
import io
import os
import shutil
import re
import subprocess
import tempfile
import wave

import voice_commands

VOICE_MAX_SECONDS = 30          # مقطع أطول من هذا يُرفض: البحث الصوتي جملة لا محاضرة
VOICE_DICTATE_MAX_SECONDS = 60  # الإملاء جملة كاملة داخل خانة، فيُسمح بمقطع أطول من أمر البحث
VOICE_IDLE_UNLOAD_SECONDS = 120  # بعدها يُفرَّغ الموديل من الذاكرة
VOICE_SAMPLE_RATE = 16000
# لا نثق بالمحرك وحده في «لا يوجد كلام»: نقيس الصوت نفسه قبل تشغيله.
# 32768 هو أعلى مستوى في 16 بت؛ وما دون 300 ضجيج خلفية لا كلام.
VOICE_SILENCE_PEAK = 300
VOICE_SILENCE_FRACTION = 0.02
_FILE_ECHO = re.compile(r"\.(?:docx?|pdf|xlsx?|pptx?|txt|rtf|jpe?g|png|gif|zip)\b", re.I)

# محرك خارجي جاهز (whisper.cpp): ملف تنفيذي ونموذج ggml في مجلد voice_engine.
# لا يحتاج أي حزمة بايثون ولا أي بناء على جهاز المستخدم، ولهذا هو المسار المفضّل:
# بايثون 3.15 على ويندوز ليس لكل مكتباته ملفات جاهزة، فتثبيت faster-whisper يفشل بالبناء من المصدر.
VOICE_ENGINE_DIR = "voice_engine"
VOICE_CLI_NAMES = ("whisper-cli.exe", "whisper-cli", "main.exe", "main")
# الأقوى أولًا: من يضع نموذجًا أدق في المجلد يحصل عليه تلقائيًا، بلا تعديل كود.
# (كان small أولًا، فمن يضيف large-v3-turbo بجانبه يظل يستخدم small ولا يدري.)
VOICE_CLI_MODELS = ("ggml-large-v3-turbo-q5_0.bin", "ggml-large-v3-turbo-q8_0.bin",
                    "ggml-medium-q5_0.bin", "ggml-medium-q8_0.bin",
                    "ggml-small-q5_1.bin", "ggml-small.bin",
                    "ggml-base.bin", "ggml-tiny.bin")

_voice_state = {"model": None, "name": "", "last_used": 0.0, "loads": 0, "last_seconds": None, "error": ""}


def voice_engine_dir():
    """مجلد المحرك: حيث يوجد فعلًا، داخل الحزمة أو بجوار JIAS.exe في النسخة المبنية."""
    for base in jias_paths.resource_dirs():
        folder = os.path.join(base, VOICE_ENGINE_DIR)
        if os.path.isdir(folder):
            return folder
    return os.path.join(jias_paths.resource_dirs()[0], VOICE_ENGINE_DIR)


def voice_cli():
    """(exe, model) للمحرك الجاهز إن وُجد، وإلا ("", "")."""
    base = voice_engine_dir()
    exe = ""
    for name in VOICE_CLI_NAMES:
        if os.path.isfile(os.path.join(base, name)):
            exe = os.path.join(base, name)
            break
    model = ""
    for name in VOICE_CLI_MODELS:
        if os.path.isfile(os.path.join(base, name)):
            model = os.path.join(base, name)
            break
    if exe and model:
        return exe, model
    return "", ""


def voice_engine_name():
    exe, model = voice_cli()
    if exe:
        return "whisper.cpp — %s" % os.path.basename(model)
    return ""


def _transcribe_with_cli(exe, model_path, frames, rate, prompt=""):
    """يشغّل whisper.cpp كعملية مستقلة: تُحمَّل عند الطلب وتخرج من الذاكرة بمجرد انتهائها."""
    threads = max(1, min(4, os.cpu_count() or 2))
    work = tempfile.mkdtemp(prefix="jias-voice-")
    try:
        wav_path = os.path.join(work, "in.wav")
        with wave.open(wav_path, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(frames)
        # بلا أي حرف عربي في سطر الأوامر: main() في ويندوز يستقبل argv بصفحة ترميز ANSI،
        # فكان البرومبت العربي يصل «؟؟؟؟؟.docx» ويعيده النموذج في خرجه عند الصمت.
        # ولهذا لا نمرّر --prompt إطلاقًا، ونأخذ النص من ملف -otxt بترميز UTF-8 صارم.
        cmd = [exe, "-m", model_path, "-f", wav_path, "-l", "ar", "-t", str(threads),
               "-bs", "5", "-nt", "-np", "-otxt", "-sns", "-nth", "0.8"]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000        # بلا نافذة سوداء تظهر وتختفي
        # المهلة تتبع طول المقطع لا رقمًا ثابتًا: turbo على جهاز بأربعة أنوية يعمل
        # بأبطأ من ستة أضعاف الزمن الحقيقي، ومقطع الإملاء المسموح به 60 ثانية يحتاج
        # مئات الثواني. الرقم الثابت 180 كان يقطع أطول مقطع يسمح به البرنامج نفسه.
        audio_seconds = len(frames) / 2.0 / float(rate or VOICE_SAMPLE_RATE)
        budget = int(max(120, 60 + 6 * audio_seconds))
        proc = subprocess.run(cmd, capture_output=True, timeout=budget, **kwargs)
        # whisper.cpp يكتب ملف -otxt باسم «in.wav.txt» (امتداد الملف الأصلي + txt)،
        # وكنا نبحث عن «in.txt» فلا نجده ونقرأ الخرج القياسي بدلًا منه. الخرج القياسي
        # يعمل اليوم لأن -np يترك رسائل التشخيص على stderr، لكن أي سطر يخرج على stdout
        # يدخل خانة المستخدم. نبحث بالاسمين، والملف أولًا لأنه الخرج المقصود.
        text = ""
        for out_path in (wav_path + ".txt", os.path.splitext(wav_path)[0] + ".txt"):
            if os.path.isfile(out_path):
                with open(out_path, "r", encoding="utf-8", errors="strict") as fh:
                    text = fh.read()
                break
        if not text.strip() and proc.stdout:
            text = proc.stdout.decode("utf-8", errors="strict")
        if proc.returncode != 0 and not text.strip():
            err = (proc.stderr or b"").decode("utf-8", "replace").strip()[-300:]
            raise RuntimeError("whisper-cli: %s" % err)
        return " ".join(line.strip() for line in text.splitlines() if line.strip()).strip()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def pcm_levels(frames: bytes) -> dict:
    """مستوى الصوت الفعلي: القمة، ومتوسط المربعات، ونسبة العينات المسموعة."""
    samples = array.array("h")
    samples.frombytes(frames[:len(frames) - (len(frames) % 2)])
    if not samples:
        return {"peak": 0, "rms": 0.0, "loud_fraction": 0.0}
    peak = max(max(samples), -min(samples))
    subset = samples[::4]
    rms = (sum(float(v) * v for v in subset) / max(1, len(subset))) ** 0.5
    gate = max(peak * 0.10, VOICE_SILENCE_PEAK)
    loud = sum(1 for v in subset if abs(v) >= gate)
    return {"peak": int(peak), "rms": round(rms, 1),
            "loud_fraction": round(loud / max(1, len(subset)), 3)}


def looks_like_silence(levels: dict) -> bool:
    return levels["peak"] < VOICE_SILENCE_PEAK or levels["loud_fraction"] < VOICE_SILENCE_FRACTION


_AR_LETTERS = re.compile(r"[\u0621-\u064a\u066e-\u06d3]")


def looks_like_echo_or_noise(text: str) -> bool:
    """خرج ليس كلامًا: اسم ملف (صدى برومبت المكتبة)، أو رموز بدل حروف، أو لا حروف عربية."""
    t = (text or "").strip()
    if not t:
        return True
    if _FILE_ECHO.search(t):          # «الفحص الفني.docx» ليس كلامًا قاله، بل اسم ملف من المكتبة
        return True
    return len(_AR_LETTERS.findall(t)) < 3


def voice_model_dir():
    for base in jias_paths.resource_dirs():
        folder = os.path.join(base, "voice_models")
        if os.path.isdir(folder):
            return folder
    return os.path.join(jias_paths.resource_dirs()[0], "voice_models")


def voice_model_path():
    """موديل مفكوك مسبقًا داخل الحزمة (يأتي مع install_vX)، أو None."""
    base = voice_model_dir()
    for name in ("faster-whisper-small-ct2", "faster-whisper-tiny-ct2"):
        path = os.path.join(base, name)
        if os.path.isdir(path):
            return path, name
    return None, ""


def voice_available():
    if voice_cli()[0]:
        return True, ""
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        return False, "محرك التعرف على الصوت غير مثبت على هذا الجهاز."
    path, _name = voice_model_path()
    if not path:
        return False, "ملف نموذج الصوت غير موجود. شغّل تحديث البرنامج (install) مرة واحدة."
    return True, ""


def voice_vocabulary(conn=None):
    """مفردات المنظومة نفسها: عناوين المكتبة والنماذج وأرقام القضايا.
    تمريرها للمحرك كـ prompt يرفع دقة المصطلحات القانونية بفارق كبير (قياس: 12/24 ← 16/24)."""
    # كلمات أساسية + عبارات: التصحيح يعمل كلمة بكلمة، فالعبارة وحدها لا تكفي.
    words = ["القضية", "المذكرة", "المكاتبة", "الملف", "القاضي", "التفتيش", "النيابة", "الحكم", "الطعن",
             "المادة", "البند", "الإحصاء", "الترقية", "النموذج", "الحيثيات", "الفحص", "الطلب", "الشكوى",
             "التفتيش القضائي", "النيابة الإدارية",
             "تقرير الترقية", "الدرجة الممتازة", "النماذج", "نموذج الفحص الفني", "قانون السلطة القضائية",
             "ملف التفتيش", "الإحصاء الشهري",
             # أفعال الأوامر نفسها: بلا تمريرها كان «عدل تاريخ المكاتبة» يُسمع «عد التريخ المكاتبة»
             # فيُقرأ سؤالًا لا أمر تعديل (قياس على 8 تسجيلات: صار يُسمع صحيحًا بعد إضافتها).
             "عدل", "احذف", "أضف", "افتح", "ابحث", "هات", "تاريخ", "رقم"]
    try:
        with closing(sqlite3.connect(DB_NAME)) as c:
            for (title,) in c.execute("SELECT title FROM reference_docs WHERE is_active=1 AND is_approved=1 "
                                      "ORDER BY id DESC LIMIT 40"):
                if title and len(title) < 60:
                    words.append(str(title))
                    # الكلمات المفردة أيضًا: التصحيح يعمل كلمة بكلمة، لا على العبارة كلها.
                    words.extend(w for w in str(title).split() if len(w) >= 4)
    except Exception:
        pass
    # بلا تكرار: البادئة تُمرَّر كـ prompt لسياق نصّي محدود (448 رمزًا)، والتكرار يأكل منه بلا فائدة.
    seen, unique = set(), []
    for w in words:
        if w and w not in seen:
            seen.add(w)
            unique.append(w)
    return unique


def _decode_wav(raw: bytes, max_seconds: int = VOICE_MAX_SECONDS):
    """يرجع (pcm float list، مدة بالثواني). يرفض ما ليس WAV واضحًا."""
    with wave.open(io.BytesIO(raw)) as w:
        if w.getnchannels() != 1:
            raise ValueError("التسجيل يجب أن يكون أحادي القناة.")
        rate, nframes = w.getframerate(), w.getnframes()
        seconds = nframes / float(rate or 1)
        if seconds <= 0.3:
            raise ValueError("التسجيل قصير جدًا.")
        if seconds > max_seconds:
            raise ValueError(f"التسجيل أطول من {max_seconds} ثانية.")
        frames = w.readframes(nframes)
    return frames, rate, seconds


def _load_voice_model():
    path, name = voice_model_path()
    if not path:
        raise RuntimeError("نموذج الصوت غير موجود على الجهاز.")
    from faster_whisper import WhisperModel
    device, compute = "cpu", "int8"
    try:                                  # كرت الشاشة إن وُجد، وإلا المعالج كما هو
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            device, compute = "cuda", "float16"
    except Exception:
        pass
    threads = max(1, min(8, (os.cpu_count() or 4) - 1))
    _voice_state["model"] = WhisperModel(path, device=device, compute_type=compute, cpu_threads=threads)
    _voice_state["name"] = name
    _voice_state["loads"] += 1


def _maybe_unload_voice():
    if _voice_state["model"] is None:
        return
    if time.time() - _voice_state["last_used"] < VOICE_IDLE_UNLOAD_SECONDS:
        return
    _voice_state["model"] = None
    _voice_state["name"] = ""
    try:
        import gc
        gc.collect()
    except Exception:
        pass


@app.get("/api/voice/status")
def voice_status():
    ok, why = voice_available()
    _maybe_unload_voice()
    return {"available": ok, "reason": why, "loaded": _voice_state["model"] is not None,
            "engine": voice_engine_name(), "model": _voice_state["name"], "loads": _voice_state["loads"],
            "last_seconds": _voice_state["last_seconds"],
            "max_seconds": VOICE_MAX_SECONDS, "dictate_max_seconds": VOICE_DICTATE_MAX_SECONDS,
            "note": "التعرف على الصوت يعمل على هذا الجهاز فقط؛ لا يُرسل أي صوت إلى أي مكان."}


@app.post("/api/voice/transcribe")
async def voice_transcribe(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="بيانات غير صحيحة.") from exc
    mode = str(body.get("mode", "") or "").strip().lower()
    audio_b64 = str(body.get("audio", "") or "")
    if not audio_b64:
        raise HTTPException(status_code=422, detail="لا يوجد تسجيل.")
    if len(audio_b64) > 8_000_000:
        raise HTTPException(status_code=413, detail="التسجيل أكبر من المسموح.")
    ok, why = voice_available()
    if not ok:
        raise HTTPException(status_code=503, detail=why)
    try:
        raw = base64.b64decode(audio_b64.split(",")[-1])
        frames, rate, seconds = _decode_wav(raw, VOICE_DICTATE_MAX_SECONDS if mode == "dictate" else VOICE_MAX_SECONDS)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail="تعذر قراءة التسجيل.") from exc
    levels = pcm_levels(frames)
    if looks_like_silence(levels):
        raise HTTPException(status_code=422,
                            detail="لم أسمع كلامًا واضحًا. أعد التسجيل بصوت أوضح، ولم يُكتب شيء.")
    exe, model_file = voice_cli()
    t0 = time.time()
    try:
        if exe:
            transcript = _transcribe_with_cli(exe, model_file, frames, rate)
            _voice_state["name"] = voice_engine_name()
            _voice_state["loads"] += 1
        else:
            _maybe_unload_voice()
            if _voice_state["model"] is None:
                try:
                    _load_voice_model()
                except Exception as exc:
                    _voice_state["error"] = type(exc).__name__
                    raise HTTPException(status_code=503, detail="تعذر تحميل نموذج الصوت.") from exc
            segments, _info = _voice_state["model"].transcribe(
                io.BytesIO(raw), language="ar", beam_size=5, vad_filter=True,
                initial_prompt="، ".join(voice_vocabulary()), condition_on_previous_text=False)
            transcript = " ".join(s.text.strip() for s in segments).strip()
    except HTTPException:
        raise
    except subprocess.TimeoutExpired:
        # رسالة صادقة بدل «تعذر تفريغ التسجيل»: السبب طول المقطع على هذا الجهاز،
        # والعملية تُقتل وتُنظَّف، فلم يُكتب شيء ويستطيع أن يحاول بجملة أقصر.
        _voice_state["error"] = "TimeoutExpired"
        raise HTTPException(status_code=504,
                            detail="المقطع طويل على هذا الجهاز: لم ينته التحويل في الوقت المتوقع. لم يُكتب شيء. جرّب جملة أقصر.")
    except Exception as exc:
        _voice_state["error"] = type(exc).__name__
        raise HTTPException(status_code=500, detail="تعذر تفريغ التسجيل.") from exc
    _voice_state["last_used"] = time.time()
    _voice_state["last_seconds"] = round(time.time() - t0, 2)
    if looks_like_echo_or_noise(transcript):
        raise HTTPException(status_code=422,
                            detail="لم أسمع كلامًا واضحًا. أعد التسجيل بصوت أوضح، ولم يُكتب شيء.")
    if mode == "dictate":
        # الإملاء لا يُفسَّر كأمر ولا تُصحَّح مصطلحاته: ما سُمع يُكتب كما سُمع،
        # وأوامر الإضافة والتعديل مكانها لوحة المساعد وحدها.
        return {"transcript": transcript, "mode": "dictate", "read_only": True,
                "seconds": round(time.time() - t0, 2), "audio_seconds": round(seconds, 2),
                "model": _voice_state["name"], "max_seconds": VOICE_DICTATE_MAX_SECONDS}
    parsed = voice_commands.parse(transcript, voice_vocabulary())
    return {"transcript": transcript, "parsed": parsed, "describe": voice_commands.describe(parsed),
            "seconds": round(time.time() - t0, 2), "audio_seconds": round(seconds, 2),
            "model": _voice_state["name"], "read_only": True,
            "needs_confirm": bool(parsed.get("needs_confirm"))}
