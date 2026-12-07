# ================= البحث الصوتي المحلي (بلا إنترنت، وبلا إرسال أي صوت خارج الجهاز) =================
# الصوت يصل من المتصفح كـ WAV 16kHz أحادي (يُسجَّل في المتصفح نفسه، فلا حاجة إلى ffmpeg).
# الموديل يُحمَّل عند أول استخدام، ويُفرَّغ من الذاكرة بعد فترة خمول، حتى يعمل على جهاز
# فيه OCR والمساعد أيضًا. لا شيء يُعدَّل من الصوت: الأمر يُعرض على المستخدم أولًا.
import base64
import io
import wave

import voice_commands

VOICE_MAX_SECONDS = 30          # مقطع أطول من هذا يُرفض: البحث الصوتي جملة لا محاضرة
VOICE_IDLE_UNLOAD_SECONDS = 120  # بعدها يُفرَّغ الموديل من الذاكرة
VOICE_SAMPLE_RATE = 16000

_voice_state = {"model": None, "name": "", "last_used": 0.0, "loads": 0, "last_seconds": None, "error": ""}


def voice_model_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_models")


def voice_model_path():
    """موديل مفكوك مسبقًا داخل الحزمة (يأتي مع install_vX)، أو None."""
    base = voice_model_dir()
    for name in ("faster-whisper-small-ct2", "faster-whisper-tiny-ct2"):
        path = os.path.join(base, name)
        if os.path.isdir(path):
            return path, name
    return None, ""


def voice_available():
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
             "التفتيش القضائي", "النيابة الإدارية", "حيثيات", "الحكم", "الطعن", "المذكرة", "المكاتبة",
             "تقرير الترقية", "الدرجة الممتازة", "النماذج", "نموذج الفحص الفني", "قانون السلطة القضائية",
             "المادة", "البند", "القضية", "ملف التفتيش", "الإحصاء الشهري",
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
    return words


def _decode_wav(raw: bytes):
    """يرجع (pcm float list، مدة بالثواني). يرفض ما ليس WAV واضحًا."""
    with wave.open(io.BytesIO(raw)) as w:
        if w.getnchannels() != 1:
            raise ValueError("التسجيل يجب أن يكون أحادي القناة.")
        rate, nframes = w.getframerate(), w.getnframes()
        seconds = nframes / float(rate or 1)
        if seconds <= 0.3:
            raise ValueError("التسجيل قصير جدًا.")
        if seconds > VOICE_MAX_SECONDS:
            raise ValueError(f"التسجيل أطول من {VOICE_MAX_SECONDS} ثانية.")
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
            "model": _voice_state["name"], "loads": _voice_state["loads"],
            "last_seconds": _voice_state["last_seconds"],
            "max_seconds": VOICE_MAX_SECONDS,
            "note": "التعرف على الصوت يعمل على هذا الجهاز فقط؛ لا يُرسل أي صوت إلى أي مكان."}


@app.post("/api/voice/transcribe")
async def voice_transcribe(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="بيانات غير صحيحة.") from exc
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
        frames, rate, seconds = _decode_wav(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail="تعذر قراءة التسجيل.") from exc
    _maybe_unload_voice()
    if _voice_state["model"] is None:
        try:
            _load_voice_model()
        except Exception as exc:
            _voice_state["error"] = type(exc).__name__
            raise HTTPException(status_code=503, detail="تعذر تحميل نموذج الصوت.") from exc
    prompt = "، ".join(voice_vocabulary())
    t0 = time.time()
    try:
        segments, _info = _voice_state["model"].transcribe(
            io.BytesIO(raw), language="ar", beam_size=5, vad_filter=True,
            initial_prompt=prompt, condition_on_previous_text=False)
        transcript = " ".join(s.text.strip() for s in segments).strip()
    except Exception as exc:
        _voice_state["error"] = type(exc).__name__
        raise HTTPException(status_code=500, detail="تعذر تفريغ التسجيل.") from exc
    _voice_state["last_used"] = time.time()
    _voice_state["last_seconds"] = round(time.time() - t0, 2)
    parsed = voice_commands.parse(transcript, voice_vocabulary())
    return {"transcript": transcript, "parsed": parsed, "describe": voice_commands.describe(parsed),
            "seconds": round(time.time() - t0, 2), "audio_seconds": round(seconds, 2),
            "model": _voice_state["name"], "read_only": True,
            "needs_confirm": bool(parsed.get("needs_confirm"))}
