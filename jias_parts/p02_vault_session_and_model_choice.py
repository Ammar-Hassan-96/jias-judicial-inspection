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

@app.get("/api/model/status")
def model_status():
    ram, gpu = check_device.ram_gb(), check_device.gpu_info()
    return {"model": OLLAMA_MODEL, "mode": (MODEL_STATE or {}).get("mode", "default"),
            "reason_ar": (MODEL_STATE or {}).get("reason_ar", "لم يُجرَ الفحص التلقائي بعد؛ النموذج الافتراضي qwen2.5:3b."),
            "tried": (MODEL_STATE or {}).get("tried", []), "notes": (MODEL_STATE or {}).get("notes", []),
            "ram_gb": round(ram, 1), "gpu": gpu or None, "busy": _model_busy["running"],
            "recommended": check_device.recommend(ram, gpu)["recommended_model"]}

@app.post("/api/model/auto")
def model_auto(request: Request):
    _local_only(request)
    if _env_model:
        raise HTTPException(409, "النموذج محدد من إعداد التشغيل (OLLAMA_MODEL). أزل الإعداد ليعمل الاختيار التلقائي.")
    try:
        _run_auto_select()
    except Exception:
        raise HTTPException(503, "تعذر الفحص: تأكد أن Ollama يعمل على هذا الجهاز وأن النموذج مثبّت.")
    return model_status()

