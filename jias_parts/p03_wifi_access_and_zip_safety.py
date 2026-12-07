@app.post("/api/model/override")
async def model_override(request: Request, payload: dict):
    global OLLAMA_MODEL, MODEL_STATE
    _local_only(request)
    name = str((payload or {}).get("model", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,60}", name):
        raise HTTPException(400, "اسم النموذج غير صالح.")
    MODEL_STATE = model_selector.manual(name); OLLAMA_MODEL = name
    model_selector.save_state(MODEL_STATE_PATH, MODEL_STATE)
    return await model_status()

# ---- Optional Wi-Fi access (see lan_access.py). Management calls work from THIS computer only. ----
@app.get("/api/lan/status")
def lan_status(request: Request):
    return {"lan_enabled": lan_access.enabled(), "paired": (not (request.client and not lan_access.is_local_client(request.client.host))) or PAIRING.valid(request.headers.get("X-Device-Token", ""))}

@app.post("/api/lan/pair")
def lan_pair(request: Request, payload: dict):
    if not lan_access.enabled():
        raise HTTPException(403, "الوصول من أجهزة أخرى غير مفعّل على هذا الجهاز.")
    try:
        token = PAIRING.pair(str(payload.get("code", "")), str(payload.get("device_name", "")))
    except PermissionError:
        raise HTTPException(429, "محاولات كثيرة خاطئة. انتظر 5 دقائق ثم اطلب رمزًا جديدًا من شاشة الحاسوب.")
    if not token:
        raise HTTPException(401, "رمز الاقتران خاطئ أو منتهي. اطلب رمزًا جديدًا من شاشة الحاسوب.")
    return {"status": "success", "device_token": token}

def _local_only(request: Request):
    if request.client and not lan_access.is_local_client(request.client.host):
        raise HTTPException(403, "هذا الإجراء متاح من شاشة الحاسوب نفسه فقط.")

@app.post("/api/lan/new-code")
def lan_new_code(request: Request):
    _local_only(request)
    if not lan_access.enabled():
        raise HTTPException(409, "وصول الشبكة غير مفعّل. شغّل البرنامج بالوضع JIAS_LAN=1 (انظر دليل التشغيل).")
    return {"code": PAIRING.new_code(), "valid_seconds": lan_access.CODE_TTL}

@app.get("/api/lan/devices")
def lan_devices(request: Request):
    _local_only(request)
    return {"devices": PAIRING.devices()}

@app.delete("/api/lan/devices/{device_id}")
def lan_revoke(device_id: str, request: Request):
    _local_only(request)
    return {"revoked": PAIRING.revoke(device_id)}


@app.exception_handler(httpx.ConnectError)
async def _ollama_down(request: Request, exc: httpx.ConnectError):
    return JSONResponse(status_code=503, content={"detail": "تعذر الاتصال بمحرك الذكاء الاصطناعي المحلي (Ollama). تأكد من تشغيله على الجهاز."})

@app.exception_handler(httpx.TimeoutException)
async def _ollama_timeout(request: Request, exc: httpx.TimeoutException):
    return JSONResponse(status_code=504, content={"detail": "استغرق المحرك المحلي وقتاً أطول من المسموح. جرّب تقليل حجم الأوراق أو أعد المحاولة."})

@app.exception_handler(httpx.HTTPStatusError)
async def _ollama_status(request: Request, exc: httpx.HTTPStatusError):
    code = exc.response.status_code
    if code == 404:
        msg = f"النموذج ({OLLAMA_MODEL}) غير مثبت على Ollama. نفّذ الأمر: ollama pull {OLLAMA_MODEL}"
    else:
        msg = f"المحرك المحلي أعاد خطأ ({code}). راجع نافذة Ollama."
    return JSONResponse(status_code=502, content={"detail": msg})


# Local AI response handling: bounded generation, streamed transport, validated completion.
# The web UI still displays the completed result; no partial draft is saved as complete.
OLLAMA_READ_TIMEOUT = float(os.environ.get("JIAS_AI_READ_TIMEOUT", "180"))
OLLAMA_TOTAL_TIMEOUT = float(os.environ.get("JIAS_AI_TOTAL_TIMEOUT", "1200"))
OLLAMA_MAX_OUTPUT = int(os.environ.get("JIAS_AI_MAX_OUTPUT", "2048"))
_AI_LOCK = asyncio.Lock()


from jias_support import _REASON_AR, _STAGE_AR, _async_timeout  # noqa: E402,F401

async def local_ollama_post(client, url, *, json):
    payload = dict(json)
    payload["stream"] = True
    payload.setdefault("keep_alive", "15m")
    options = dict(payload.get("options") or {})
    options.setdefault("num_predict", OLLAMA_MAX_OUTPUT)
    payload["options"] = options
    # One inference at a time on a CPU-only machine; avoid a growing queue.
    if _AI_LOCK.locked():
        raise HTTPException(status_code=409, detail="المحرك المحلي ينفذ مهمة أخرى. لا تكرر الطلب أثناء التحليل.")
    chunks = []
    final = None
    async with _AI_LOCK:
        try:
            async with _async_timeout(OLLAMA_TOTAL_TIMEOUT):
                async with client.stream(
                    "POST", url, json=payload,
                    timeout=httpx.Timeout(connect=10.0, read=OLLAMA_READ_TIMEOUT,
                                          write=30.0, pool=10.0),
                    follow_redirects=False
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            event = __import__("json").loads(line)
                        except (ValueError, TypeError):
                            raise HTTPException(status_code=502, detail="رد غير صالح من المحرك المحلي.")
                        if not isinstance(event, dict) or event.get("error"):
                            raise HTTPException(status_code=502, detail="أعاد المحرك المحلي خطأ أثناء التوليد.")
                        content = (event.get("message") or {}).get("content", "")
                        if isinstance(content, str) and content:
                            chunks.append(content)
                        if event.get("done") is True:
                            final = event
                            break
        except (TimeoutError, httpx.TimeoutException):
            raise HTTPException(status_code=504, detail="انتهت مهلة التحليل المحلي أو توقف تدفق الرد. لم تعتمد نتيجة ناقصة؛ راجع حجم المهمة وحالة المحرك.")
    if final is not None:
        safe_reason = final.get("done_reason")
        print("[AI] metrics:", {"done_reason": safe_reason if safe_reason in ("stop", "length", "load", "unload") else "other", **{k: final[k] for k in ("prompt_eval_count", "eval_count", "total_duration", "load_duration", "prompt_eval_duration", "eval_duration") if type(final.get(k)) is int}}, flush=True)
    if final is None or final.get("done_reason") not in ("stop", None):
        raise HTTPException(status_code=502, detail="لم يكتمل رد المحرك المحلي أو بلغ الحد المسموح للإجابة. لم تعتمد نتيجة ناقصة.")
    text = "".join(chunks).strip()
    if not text:
        raise HTTPException(status_code=502, detail="لم ينتج المحرك المحلي نصاً صالحاً.")
    if final.get("eval_count", 0) >= options["num_predict"] > 0:
        raise HTTPException(status_code=502, detail="بلغ الرد حد التوليد؛ لم تعتمد نتيجة قد تكون ناقصة.")
    # Preserve existing call sites' response shape, with no judicial content in logs.
    print("[AI] completed:", final.get("eval_count", "?"), "tokens", flush=True)
    return httpx.Response(200, json={"message": {"content": text}, "done": True},
                          request=httpx.Request("POST", url))

def parse_llm_json(text: str) -> dict:
    """يقرأ JSON من رد النموذج حتى لو أحاطه بعلامات ``` أو نص زائد."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.IGNORECASE).strip()
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, flags=re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    raise HTTPException(status_code=502, detail="تعذر قراءة رد النموذج المحلي (صيغة غير صالحة). أعد المحاولة.")

def _available_ram_bytes():
    """Free memory in bytes, or None when the platform does not report it."""
    try:
        if os.name == "nt":
            class _MemStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            status = _MemStatus()
            status.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullAvailPhys)
            return None
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", encoding="ascii", errors="ignore") as stream:
                for line in stream:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) * 1024
    except Exception:
        return None
    return None

async def read_upload(f: UploadFile) -> bytes:
    """Read an upload after checking its size first (never loads an oversized file).

    Starlette already spools big uploads to a temporary file on disk, so the size is
    known before any bytes are pulled into memory.
    """
    stream = f.file
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    if size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"الملف ({f.filename}) أكبر من الحد المسموح ({limit_text(MAX_UPLOAD_MB)}). يمكن رفع الحد بمتغير JIAS_MAX_UPLOAD_MB إن كان الجهاز يتحمل.")
    free = _available_ram_bytes()
    if free is not None and size * 3 > free:
        raise HTTPException(status_code=413, detail=(
            f"الذاكرة المتاحة الآن ({free // (1024*1024)} ميجابايت) لا تكفي لمعالجة الملف ({f.filename}) بأمان "
            f"({size // (1024*1024)} ميجابايت). أغلق برامج أخرى أو قسّم الملف إلى أجزاء."))
    return await asyncio.to_thread(stream.read)

ZIP_MAX_ENTRIES = int(os.environ.get("JIAS_ZIP_MAX_ENTRIES", "5000"))
ZIP_MAX_TOTAL_BYTES = int(os.environ.get("JIAS_ZIP_MAX_TOTAL_MB", "20000")) * 1024 * 1024
ZIP_ALLOWED_EXTS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"}   # للعرض فقط؛ الاستيراد يقبل أي امتداد

def _decode_zip_name(info) -> str:
    """اسم العضو كما كتبه صاحبه. الأرشيفات القديمة تكتب الأسماء بترميز cp437 فيظهر العربي مشوّهًا."""
    name = info.filename
    if info.flag_bits & 0x800:          # العلم الرسمي: الاسم UTF-8 كما هو
        return name
    for enc in ("utf-8", "cp1256"):
        try:
            fixed = name.encode("cp437").decode(enc)
        except Exception:
            continue
        if fixed != name:
            return fixed
    return name

def _zip_info(zf: "zipfile.ZipFile", name: str):
    """يبحث عن العضو بالاسم المعروض، مع الرجوع للاسم الأصلي لو كان الاسم مُعاد فكّه."""
    try:
        return zf.getinfo(name)
    except KeyError:
        for item in zf.infolist():
            if _decode_zip_name(item) == name:
                return item
        raise

def zip_document_names(zf: "zipfile.ZipFile") -> list[str]:
    infos = [item for item in zf.infolist() if not item.is_dir()]
    if len(infos) > ZIP_MAX_ENTRIES or sum(item.file_size for item in infos) > ZIP_MAX_TOTAL_BYTES:
        raise HTTPException(status_code=413, detail="ملف ZIP يحتوي ملفات كثيرة أو يتجاوز الحد الإجمالي الآمن.")
    names = []
    for item in infos:
        name = item.filename.replace("\\", "/")
        if name.startswith("__MACOSX/") or name.split("/")[-1].startswith("."):
            continue
        if name.startswith("/") or ".." in name.split("/") or ":" in name:
            raise HTTPException(status_code=400, detail="أسماء مسارات غير آمنة داخل ملف ZIP.")
        if item.flag_bits & 1:
            raise HTTPException(status_code=400, detail="ملفات ZIP المشفرة غير مدعومة هنا.")
        if item.file_size > MAX_UPLOAD_BYTES or (item.compress_size and item.file_size > item.compress_size * 120):
            raise HTTPException(status_code=413, detail="ملف مضغوط بحجم أو نسبة ضغط غير آمنة.")
        names.append(_decode_zip_name(item))     # كل ملف في أرشيف العميل يدخل كما هو، بأي امتداد
    return names

def safe_zip_read(zf: "zipfile.ZipFile", name: str) -> bytes:
    info = _zip_info(zf, name)
    if info.file_size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"الملف داخل الأرشيف ({name}) أكبر من الحد المسموح.")
    return zf.read(name)

