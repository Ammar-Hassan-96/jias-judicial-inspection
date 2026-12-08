@app.exception_handler(zipfile.BadZipFile)
async def _bad_zip(request: Request, exc: zipfile.BadZipFile):
    return JSONResponse(status_code=400, content={"detail": "ملف ZIP غير سليم أو ليس أرشيف ZIP صالحاً."})

# ---------------- حماية الخزنة: جلسات + حماية المسارات ----------------
SESSION_TTL_SECONDS = 12 * 60 * 60
SESSIONS = {}  # token -> وقت الانتهاء
PAIRING = lan_access.Pairing(DATA_DIR)
PUBLIC_LAN_PATHS = {"/api/lan/pair", "/api/lan/status"}

LOGIN_STATE = {"fails": 0, "locked_until": 0.0}
PUBLIC_API_PATHS = {"/api/vault/status", "/api/vault/setup-or-verify"}

def _purge_sessions():
    now = time.time()
    for t in [t for t, exp in SESSIONS.items() if exp < now]:
        SESSIONS.pop(t, None)

@app.middleware("http")
async def vault_guard(request: Request, call_next):
    path = request.url.path
    remote = not lan_access.is_local_client(request.client.host if request.client else None)
    if remote and path.startswith("/api/"):
        # A device on the network: only when LAN mode is on, and only after one-time pairing.
        if not lan_access.enabled():
            return JSONResponse(status_code=403, content={"detail": "الوصول من أجهزة أخرى غير مفعّل على هذا الجهاز."})
        if path not in PUBLIC_LAN_PATHS and not PAIRING.valid(request.headers.get("X-Device-Token", "")):
            return JSONResponse(status_code=403, content={"detail": "هذا الجهاز غير مقترن. اطلب رمز الاقتران من شاشة الحاسوب.", "code": "device_unpaired"})
    if request.method != "OPTIONS" and path.startswith("/api/") and path not in PUBLIC_API_PATHS and path not in PUBLIC_LAN_PATHS:
        _purge_sessions()
        token = request.headers.get("X-Vault-Token", "")
        if not token or token not in SESSIONS:
            return JSONResponse(status_code=401, content={"detail": "الخزنة مقفلة أو انتهت الجلسة. يرجى فتح الخزنة من جديد."})
        SESSIONS[token] = time.time() + SESSION_TTL_SECONDS
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response

# رسائل أخطاء واضحة بدل (Internal Server Error) عند تعذر الاتصال بمحرك Ollama
# ---- Automatic local model choice (see model_selector.py). Fully local; manual override always wins. ----
import model_selector, check_device, retrieval
MODEL_STATE_PATH = os.path.join(DATA_DIR, "model_choice.json")
_model_busy = {"running": False}
_env_model = os.environ.get("OLLAMA_MODEL")
if _env_model:
    MODEL_STATE = model_selector.manual(_env_model)
    MODEL_STATE["reason_ar"] = f"محدد يدويًا من إعداد التشغيل: {_env_model}"
else:
    MODEL_STATE = model_selector.load_state(MODEL_STATE_PATH)
    if MODEL_STATE and MODEL_STATE.get("model"):
        OLLAMA_MODEL = MODEL_STATE["model"]

def _run_auto_select():
    global OLLAMA_MODEL, MODEL_STATE
    if _model_busy["running"]: return
    _model_busy["running"] = True
    try:
        ram, gpu = check_device.ram_gb(), check_device.gpu_info()
        res = model_selector.select(ram, gpu, model_selector.ollama_installed(), model_selector.ollama_generate)
        model_selector.save_state(MODEL_STATE_PATH, res)
        MODEL_STATE = res; OLLAMA_MODEL = res["model"]
    finally:
        _model_busy["running"] = False

@app.on_event("startup")
def _model_startup_check():
    if _env_model or os.environ.get("JIAS_AUTO_MODEL") == "0": return
    try:
        if model_selector.needs_recheck(MODEL_STATE, check_device.ram_gb(), check_device.gpu_info()):
            import threading; threading.Thread(target=lambda: _safe(_run_auto_select), daemon=True).start()
    except Exception:
        pass

def _safe(fn):
    try: fn()
    except Exception: pass

# ---- حالة المحرك المحلي الحقيقية (يعمل؟ النموذج متسطب؟) بدل افتراض أنه جاهز ----
# المحرك المحلي: ملفات البرنامج أولًا (offline_ai كما في run.bat) ثم بجوار JIAS.exe.
_AI_BUNDLE_DIRS = tuple(
    os.path.join(base, *parts)
    for base in jias_paths.resource_dirs()
    for parts in (("offline_ai", "ollama"), ("ollama",))
)


def ai_bundle_present() -> bool:
    """هل ملفات المحرك المحلي نفسها موجودة مع البرنامج (نسخة تعمل بلا إنترنت)؟"""
    return any(os.path.isfile(os.path.join(folder, "ollama.exe")) for folder in _AI_BUNDLE_DIRS)


def _model_matches(installed, wanted) -> bool:
    want = str(wanted or "").strip()
    if not want:
        return False
    for name in installed or []:
        if name == want or name.startswith(want + ":") or want.startswith(name + ":"):
            return True
    return False


async def local_ai_state() -> dict:
    """حالة المحرك المحلي الآن، بلا أي إرسال لنص المستخدم: فحص قائمة النماذج فقط."""
    base = OLLAMA_CHAT_URL.rsplit("/api/", 1)[0]
    state = {"online": False, "installed": [], "model": OLLAMA_MODEL, "model_installed": False,
             "bundle_present": ai_bundle_present(), "error": ""}
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(3.0, connect=1.5)) as client:
            response = await client.get(base + "/api/tags")
        if response.status_code == 200:
            state["online"] = True
            state["installed"] = [item.get("name", "") for item in response.json().get("models", [])
                                  if isinstance(item, dict)]
        else:
            state["error"] = f"HTTP {response.status_code}"
    except Exception as exc:
        state["error"] = type(exc).__name__
    state["model_installed"] = _model_matches(state["installed"], state["model"])
    return state


def ai_state_note(state: dict, *, busy: bool = False, timeout: bool = False, error: str = "") -> str:
    """رسالة عربية واحدة تقول الحالة الحقيقية وما يفعله المستخدم، بدل «لم يعمل النموذج المحلي»."""
    if not state.get("online"):
        if state.get("bundle_present"):
            return ("المحرك المحلي موجود مع البرنامج لكنه غير مفتوح الآن. اقفل البرنامج وافتحه مرة أخرى من run.bat، "
                    "وإن تكرر شغّل Setup_AI_Offline مرة واحدة.")
        return ("لا يوجد محرك ذكاء محلي على هذا الجهاز، فالبرنامج يبحث ويعرض المقاطع فقط ولا يكتب جوابًا. "
                "انقل فولدر offline_ai إلى جوار البرنامج ثم شغّل Setup_AI_Offline مرة واحدة.")
    if not state.get("model_installed"):
        return (f"المحرك يعمل لكن النموذج ({state.get('model')}) غير مسطّب عليه. "
                "شغّل Setup_AI_Offline مرة واحدة وسيُسطَّب من الملفات المرفقة بلا إنترنت.")
    if busy:
        return "المحرك مشغول بطلب آخر الآن. انتظر قليلًا ثم أعد السؤال."
    if timeout:
        return ("المحرك استغرق وقتًا أطول من المسموح ولم يُرجع جوابًا. أعد المحاولة، "
                "وإن كان الجهاز بطيئًا فأغلق البرامج الأخرى.")
    if error:
        return ("المحرك رجع خطأ ولم يُكمل الجواب. اقفل البرنامج وافتحه مرة أخرى، "
                "وإن تكرر أرسل ملف jias-errors.log من فولدر الخزنة للدعم.")
    return ""


@app.get("/api/model/status")
async def model_status():
    ram, gpu = check_device.ram_gb(), check_device.gpu_info()
    ai = await local_ai_state()
    # reason_ar يظل سبب اختيار النموذج؛ engine_note يقول الحقيقة عن المحرك نفسه.
    reason = (MODEL_STATE or {}).get("reason_ar", "")
    if not reason:
        reason = "لم يُجرَ الفحص التلقائي بعد؛ النموذج الافتراضي qwen2.5:3b."
    return {"model": OLLAMA_MODEL, "mode": (MODEL_STATE or {}).get("mode", "default"),
            "reason_ar": reason, "engine_note": ai_state_note(ai),
            "ollama_online": ai["online"], "model_installed": ai["model_installed"],
            "ai_bundle_present": ai["bundle_present"], "installed_models": ai["installed"],
            "tried": (MODEL_STATE or {}).get("tried", []), "notes": (MODEL_STATE or {}).get("notes", []),
            "ram_gb": round(ram, 1), "gpu": gpu or None, "busy": _model_busy["running"],
            "recommended": check_device.recommend(ram, gpu)["recommended_model"]}

@app.post("/api/model/auto")
async def model_auto(request: Request):
    _local_only(request)
    if _env_model:
        raise HTTPException(409, "النموذج محدد من إعداد التشغيل (OLLAMA_MODEL). أزل الإعداد ليعمل الاختيار التلقائي.")
    try:
        _run_auto_select()
    except Exception:
        raise HTTPException(503, "تعذر الفحص: تأكد أن Ollama يعمل على هذا الجهاز وأن النموذج مثبّت.")
    return await model_status()
