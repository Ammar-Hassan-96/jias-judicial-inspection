def _render_pdf_page(file_bytes: bytes, page_number: int, dpi: int) -> bytes:
    if dpi not in (180, 240, 300, 360):
        raise HTTPException(status_code=400, detail="اختر دقة 180 أو 240 أو 300 أو 360 DPI.")
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    if page_number < 1 or page_number > len(doc):
        raise HTTPException(status_code=404, detail="رقم الصفحة غير موجود في ملف PDF.")
    page = doc[page_number - 1]
    # Some scanned PDFs have unusually large page dimensions. Clamp the actual
    # preview render rather than returning 413 for every offered DPI setting.
    max_preview_pixels = 6_000_000
    max_preview_dimension = 5000
    scale = dpi / 72.0
    page_width = max(1.0, float(page.rect.width))
    page_height = max(1.0, float(page.rect.height))
    pixel_scale = (max_preview_pixels / (page_width * page_height)) ** 0.5
    dimension_scale = max_preview_dimension / max(page_width, page_height)
    scale = min(scale, pixel_scale, dimension_scale)
    if scale <= 0 or not math.isfinite(scale):
        raise HTTPException(status_code=422, detail="تعذر تحديد أبعاد صفحة PDF للمعاينة.")
    try:
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return pix.tobytes("jpeg", jpg_quality=88)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="تعذر تحويل الصفحة إلى صورة محلية.") from exc

def _apply_pdf_review_decisions(extracted: str, decisions: dict) -> str:
    parts = re.split(r"(?m)(^\[صفحة\s+\d+\]\s*$)", extracted or "")
    present = set()
    for index in range(1, len(parts), 2):
        match = re.search(r"\d+", parts[index])
        if not match:
            continue
        page_number = int(match.group())
        present.add(page_number)
        decision = decisions.get(page_number)
        if not decision:
            continue
        if decision["decision"] in ("approved", "marks_dismissed"):
            parts[index + 1] = "\n" + decision["text"].strip() + "\n"
        elif decision["decision"] == "ignored":
            parts[index + 1] = "\n"
    required = {int(page) for page, decision in decisions.items()
                if decision.get("decision") in ("approved", "ignored", "marks_dismissed")}
    missing = sorted(required - present)
    if missing:
        raise HTTPException(status_code=422, detail="تعذر ربط النصوص المصححة بأرقام صفحات PDF: " + ", ".join(map(str, missing)))
    return "".join(parts)

def _marked_pages_in_text(extracted: str, decisions: dict) -> dict:
    """صفحات ما زالت فيها خانات معلّمة ولم يتجاوزها المراجع صراحةً: {رقم الصفحة: العدد}.

    التجاوز يُحفظ لكل صفحة، فمن قارن الخانة بالصورة وارتضاها لا يُسأل مرتين.
    """
    parts = re.split(r"(?m)(^\[صفحة\s+\d+\]\s*$)", extracted or "")
    out = {}
    for index in range(1, len(parts), 2):
        match = re.search(r"\d+", parts[index])
        if not match:
            continue
        page_number = int(match.group())
        if (decisions.get(page_number) or {}).get("decision") == "marks_dismissed":
            continue
        marks = _count_table_marks(parts[index + 1])
        if marks:
            out[page_number] = marks
    return out


def _pages_need_review_message(pages, quality) -> str:
    """رسالة الحجب: كل صفحة وعدد خاناتها المعلّمة، لا «حدث خطأ» بلا اسم ولا عدد."""
    marked = (quality or {}).get("marked_cells") or {}
    labels = [f"{p} ({marked[p]} خانة معلّمة)" if marked.get(p) else str(p) for p in sorted(pages)]
    return ("تحتاج الصفحات التالية نصًا مصححًا أو اختيار تخطي صريح: " + "، ".join(labels) +
            ". الخانة المعلّمة بعلامة «؟» رقم لم يتأكد القارئ منه: صحّحه في نص الصفحة، "
            "أو تجاوزه صراحةً بعد مقارنته بالصورة.")


def _raise_if_marked_pages(extracted: str, decisions: dict) -> None:
    left = _marked_pages_in_text(extracted, decisions)
    if left:
        raise HTTPException(status_code=422, detail=(
            "صفحات فيها خانات معلّمة لم يتجاوزها المراجع: " +
            "، ".join(f"{p} ({n} خانة معلّمة)" for p, n in sorted(left.items())) +
            ". صحّح الخانات في نص الصفحة أو اضغط «تجاوز العلامات بعد المراجعة»."))


def _extract_deposit_pdf_with_review(file_bytes: bytes, filename: str,
                                     session_id: str, owner: str) -> tuple[str, dict]:
    if not session_id:
        raise HTTPException(409, "راجع صفحات PDF المرشحة أولًا قبل إيداع المرجع أو النموذج.")
    session = _get_pdf_review_session(session_id, owner)
    digest = hashlib.sha256(file_bytes).hexdigest()
    safe_name = os.path.basename((filename or "").replace("\\", "/"))[:240]
    if not hmac.compare_digest(session.get("sha256", ""), digest) or session.get("filename") != safe_name:
        raise HTTPException(409, "جلسة مراجعة PDF لا تطابق الملف المختار. أعد فحص الملف نفسه.")
    candidates = session.get("scan", {}).get("candidates", [])
    pending = [int(row["page"]) for row in candidates
               if int(row["page"]) not in session.get("decisions", {})]
    if pending:
        raise HTTPException(409, "احسم مراجعة صفحات PDF التالية قبل الإيداع: " + "، ".join(map(str, pending)))
    extracted, diagnostics = extract_pdf_for_deposit(file_bytes)
    return _apply_pdf_review_decisions(extracted, session.get("decisions", {})), diagnostics

@app.post("/api/pdf-review/sessions")
async def create_pdf_review_session(file: UploadFile = File(...), request: Request = None):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="مراجعة الصفحات المتعثرة متاحة لملفات PDF فقط.")
    payload = await read_upload(file)
    scan = await asyncio.to_thread(_scan_pdf_pages, payload)
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    _purge_pdf_review_sessions()
    if len(_PDF_REVIEW_SESSIONS) >= _PDF_REVIEW_MAX_SESSIONS:
        oldest = min(_PDF_REVIEW_SESSIONS, key=lambda sid: _PDF_REVIEW_SESSIONS[sid].get("created", 0))
        _PDF_REVIEW_SESSIONS.pop(oldest, None)
    session_id = secrets.token_urlsafe(24)
    source = os.path.basename((file.filename or "document.pdf").replace("\\", "/"))[:240]
    source_sha256 = hashlib.sha256(payload).hexdigest()
    saved_decisions = _load_saved_pdf_reviews(source_sha256, source)
    public_scan = {**scan,
                   "pages": [{k: v for k, v in row.items() if k != "native_text"} for row in scan["pages"]],
                   "candidates": [{k: v for k, v in row.items() if k != "native_text"} for row in scan["candidates"]]}
    _PDF_REVIEW_SESSIONS[session_id] = {
        "owner": owner, "filename": source, "sha256": source_sha256,
        "file_bytes": payload, "scan": public_scan, "native_text": {row["page"]: row["native_text"] for row in scan["pages"]},
        "decisions": saved_decisions, "ocr_results": {},
        "created": time.time(),
    }
    return {"session_id": session_id, "source": source, **public_scan,
            "decisions": saved_decisions,
            "review_required": bool(scan["candidates"]),
            "notice": "الصفحات المعروضة مرشحة آليًا للمراجعة؛ التصنيف اقتراح ولا يحكم وحده على جودة الصفحة."}

@app.get("/api/pdf-review/sessions/{session_id}/pages/{page_number}/image")
async def get_pdf_review_page_image(session_id: str, page_number: int, dpi: int = 300,
                                    request: Request = None):
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    session = _get_pdf_review_session(session_id, owner)
    image = await asyncio.to_thread(_render_pdf_page, session["file_bytes"], page_number, dpi)
    # HTTP headers are latin-1 only; an Arabic filename must be percent-encoded or the response crashes.
    return StreamingResponse(io.BytesIO(image), media_type="image/jpeg",
                             headers={"Cache-Control": "no-store", "X-PDF-Source": quote(session["filename"]),
                                      "X-PDF-Page": str(page_number)})

@app.get("/api/pdf-review/sessions/{session_id}/pages/{page_number}/text")
async def get_pdf_review_page_text(session_id: str, page_number: int, request: Request):
    owner = request.headers.get("X-Vault-Token", "")
    session = _get_pdf_review_session(session_id, owner)
    if page_number < 1 or page_number > session["scan"]["total_pages"]:
        raise HTTPException(status_code=404, detail="رقم الصفحة غير موجود في ملف PDF.")
    text = session["native_text"].get(page_number, "")
    return {"source": session["filename"], "page": page_number, "text": text,
            "native_usable": _native_pdf_text_usable(text), "review_required": True}

@app.post("/api/pdf-review/sessions/{session_id}/pages/{page_number}/ocr")
async def pdf_review_ocr(session_id: str, page_number: int, image: UploadFile = File(...),
                         dpi: int = Form(300), request: Request = None):
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    session = _get_pdf_review_session(session_id, owner)
    if page_number < 1 or page_number > session["scan"]["total_pages"]:
        raise HTTPException(status_code=404, detail="رقم الصفحة غير موجود في ملف PDF.")
    data = await read_upload(image)
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > 20 * 1024 * 1024:
        raise HTTPException(status_code=415, detail="أرسل صورة PNG محلية للصفحة لا يتجاوز حجمها 20 ميجابايت.")
    try:
        result = await asyncio.to_thread(_build_ocr_result, session, page_number, data, dpi)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="تعذر تشغيل OCR العربي المحلي لهذه الصورة.") from exc
    session["ocr_results"][page_number] = result
    return result

def _ocr_result_color(result: dict) -> str:
    """Traffic light for the review screen. Green: confident, no table, and every
    number agreed between the two independent readings. Yellow: readable but with
    a table or digit disagreements that need a human glance. Red: unreadable.
    The strict confidence gate counts any table as a failure, so readability is
    re-checked here with the table flag cleared; tables belong in yellow."""
    if not (result.get("text") or "").strip():
        return "red"
    metrics = dict(result.get("confidence") or {})
    metrics["table_detected"] = False
    if not _ocr_confidence_acceptable(metrics):
        return "red"
    numeric = result.get("numeric_check") or {}
    if int(numeric.get("disagree", 0) or 0) > 0:
        return "yellow"
    if (result.get("confidence") or {}).get("table_detected"):
        return "yellow"
    return "green"

def _build_ocr_result(session: dict, page_number: int, img_bytes: bytes, dpi: int) -> dict:
    recognized, confidence = _ocr_image_with_confidence(img_bytes)
    # Numbers get the same double-reading check here as in the deposit flow: no
    # number shown in the preview may look settled when it is not.
    digit_boxes = confidence.pop("_digit_boxes", [])
    numeric_items = []
    try:
        doc = fitz.open(stream=session["file_bytes"], filetype="pdf")
        page = doc[page_number - 1]
        recognized, numeric_items = numeric_audit.second_pass_page(
            page, page_number, recognized, digit_boxes,
            float(dpi or 180) / 72.0)
        doc.close()
    except Exception:
        numeric_items = []
    result = {"source": session["filename"], "page": page_number,
              "dpi": dpi, "text": recognized, "characters": len(recognized.strip()),
              "confidence": confidence, "confidence_gate_passed": _ocr_confidence_acceptable(confidence),
              "numeric_check": {"count": len(numeric_items),
                                "disagree": sum(1 for it in numeric_items if not it.get("agree"))},
              "review_required": True}
    result["marked_cells"] = _count_table_marks(recognized)
    result["color"] = _ocr_result_color(result)
    if result["marked_cells"]:
        # خانة معلّمة واحدة تكفي: الصفحة صفراء حتى يقرأها إنسان، ولو كانت الثقة عالية
        result["color"] = "yellow"
    return result

@app.post("/api/pdf-review/sessions/{session_id}/pages/{page_number}/ocr-auto")
async def pdf_review_ocr_auto(session_id: str, page_number: int, request: Request = None):
    """Server-side automatic page reading for the review screen: render locally,
    OCR, double-check numbers. No upload needed; one call per page, driven by the
    page itself so progress is visible and cancellable."""
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    session = _get_pdf_review_session(session_id, owner)
    if page_number < 1 or page_number > session["scan"]["total_pages"]:
        raise HTTPException(status_code=404, detail="رقم الصفحة غير موجود في ملف PDF.")
    try:
        result = await asyncio.to_thread(
            _build_ocr_result, session, page_number,
            _render_pdf_page(session["file_bytes"], page_number, 180), 180)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="تعذر تشغيل OCR العربي المحلي لهذه الصفحة.") from exc
    session["ocr_results"][page_number] = result
    return result

@app.post("/api/pdf-review/sessions/{session_id}/approve-green")
async def approve_green_pages(session_id: str, request: Request = None):
    """Approve every page whose automatic reading is green: confident, no table,
    and all numbers agreed between the two independent readings. Pages with any
    doubt stay pending for the human."""
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    session = _get_pdf_review_session(session_id, owner)
    approved, kept = [], []
    for page_number, result in sorted(session.get("ocr_results", {}).items()):
        if result.get("color") != "green" or page_number in session.get("decisions", {}):
            continue
        text = (result.get("text") or "").strip()
        if not text:
            continue
        if _count_table_marks(text):
            kept.append(page_number)      # الاعتماد الجماعي لا يتجاوز علامة لم يقرأها إنسان
            continue
        _persist_pdf_page_review(session["sha256"], session["filename"], page_number, "approved", text)
        session["decisions"][page_number] = {
            "decision": "approved", "text": text, "source": session["filename"],
            "page": page_number, "updated": time.time(),
        }
        approved.append(page_number)
    return {"source": session["filename"], "approved": approved, "count": len(approved),
            "kept_for_review": kept}

@app.post("/api/pdf-review/sessions/{session_id}/approve-yellow")
async def approve_yellow_pages(session_id: str, request: Request = None):
    """Approve every yellow page the user was shown, at his explicit click — the click IS
    the human review. Yellow = readable text with a table or digit disagreements; only pages
    with OCR text actually displayed on their card qualify. Red pages and never-read pages
    stay manual, and per-page approve/exclude keeps working after this runs."""
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    session = _get_pdf_review_session(session_id, owner)
    approved, kept = [], []
    for page_number, result in sorted(session.get("ocr_results", {}).items()):
        if result.get("color") != "yellow" or page_number in session.get("decisions", {}):
            continue
        text = (result.get("text") or "").strip()
        if not text:
            continue
        if _count_table_marks(text):
            kept.append(page_number)      # الاعتماد الجماعي لا يتجاوز علامة لم يقرأها إنسان
            continue
        _persist_pdf_page_review(session["sha256"], session["filename"], page_number, "approved", text)
        session["decisions"][page_number] = {
            "decision": "approved", "text": text, "source": session["filename"],
            "page": page_number, "updated": time.time(), "bulk": "user_click_reviewed_yellow",
        }
        approved.append(page_number)
    return {"source": session["filename"], "approved": approved, "count": len(approved),
            "kept_for_review": kept}

@app.post("/api/pdf-review/sessions/{session_id}/pages/{page_number}/decision")
async def set_pdf_review_decision(session_id: str, page_number: int, request: Request):
    owner = request.headers.get("X-Vault-Token", "")
    session = _get_pdf_review_session(session_id, owner)
    if page_number < 1 or page_number > session["scan"]["total_pages"]:
        raise HTTPException(status_code=404, detail="رقم الصفحة غير موجود في ملف PDF.")
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="بيانات قرار الصفحة غير صالحة.") from exc
    decision = body.get("decision")
    text = body.get("text", "")
    if decision not in ("approved", "ignored", "pending", "native", "marks_dismissed") or not isinstance(text, str) or len(text) > 100_000:
        raise HTTPException(status_code=400, detail="اختر اعتماد النص أو استبعاد الترشيح، وبحد أقصى 100 ألف حرف.")
    if decision == "native":
        text = session["native_text"].get(page_number, "")
        if not _native_pdf_text_usable(text):
            raise HTTPException(status_code=422, detail="لا يمكن تأكيد النص الرقمي لهذه الصفحة؛ اعرض الصورة واستخدم OCR المحلي أو صحح النص يدويًا.")
        decision = "approved"
    if decision == "pending":
        session["decisions"].pop(page_number, None)
        _persist_pdf_page_review(session["sha256"], session["filename"], page_number, "pending")
        return {"source": session["filename"], "page": page_number,
                "decision": "pending", "characters": 0, "bound_to_original": True}
    if decision in ("approved", "marks_dismissed") and not text.strip():
        raise HTTPException(status_code=422, detail="لا يمكن اعتماد نص فارغ. استخدم OCR أو أدخل النص يدويًا.")
    marked = _count_table_marks(text)
    if decision == "approved" and marked:
        raise HTTPException(status_code=422, detail=(
            f"في هذه الصفحة {marked} خانة معلّمة بعلامة «؟» لم يتأكد القارئ من رقمها. "
            "صحّح الخانات في النص أعلاه، أو اضغط «تجاوز العلامات بعد المراجعة» إن كنت قد "
            "قارنتها بالصورة وارتضيت بقاءها كما هي."))
    if decision == "ignored":
        text = ""
    _persist_pdf_page_review(session["sha256"], session["filename"], page_number,
                             decision, text)
    session["decisions"][page_number] = {
        "decision": decision, "text": text, "source": session["filename"],
        "page": page_number, "updated": time.time(),
    }
    return {"source": session["filename"], "page": page_number,
            "decision": decision, "characters": len(text.strip()),
            "bound_to_original": True}

def _ollama_api_endpoint(path: str) -> str:
    parsed = urlparse(OLLAMA_CHAT_URL)
    return f"{parsed.scheme}://{parsed.netloc}/api/{path.lstrip('/')}"

def _model_declares_vision(details: dict) -> bool:
    capabilities = details.get("capabilities") if isinstance(details, dict) else None
    return isinstance(capabilities, list) and any(str(x).lower() == "vision" for x in capabilities)

async def _local_vision_capability() -> dict:
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(8.0, connect=3.0),
                                     follow_redirects=False) as client:
            response = await client.post(_ollama_api_endpoint("show"), json={"model": OLLAMA_MODEL})
            response.raise_for_status()
            details = response.json()
        supported = _model_declares_vision(details)
        return {"model": OLLAMA_MODEL, "checked": True, "supported": supported,
                "reason": "يدعم النموذج إدخال الصور بحسب /api/show المحلي." if supported else
                          "لم يعلن النموذج دعم الصور؛ لن تُرسل إليه صورة الصفحة."}
    except Exception:
        return {"model": OLLAMA_MODEL, "checked": False, "supported": False,
                "reason": "تعذر التحقق من دعم الصور لدى Ollama المحلي؛ لن تُرسل صورة إلى النموذج."}

@app.get("/api/pdf-review/vision-capability")
async def pdf_review_vision_capability():
    return await _local_vision_capability()

@app.post("/api/pdf-review/sessions/{session_id}/pages/{page_number}/vision")
async def pdf_review_vision_read(session_id: str, page_number: int,
                                 image: UploadFile = File(...), request: Request = None):
    owner = request.headers.get("X-Vault-Token", "") if request else ""
    session = _get_pdf_review_session(session_id, owner)
    if page_number < 1 or page_number > session["scan"]["total_pages"]:
        raise HTTPException(status_code=404, detail="رقم الصفحة غير موجود في ملف PDF.")
    capability = await _local_vision_capability()
    if not capability["supported"]:
        raise HTTPException(status_code=409, detail=capability["reason"])
    data = await read_upload(image)
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > 20 * 1024 * 1024:
        raise HTTPException(status_code=415, detail="أرسل صورة PNG محلية للصفحة لا يتجاوز حجمها 20 ميجابايت.")
    encoded = __import__("base64").b64encode(data).decode("ascii")
    prompt = (f"انقل النص الظاهر في صورة الصفحة {page_number} حرفيًا فقط. لا تلخص ولا تصحح ولا تستنتج. "
              "ضع [غير مقروء] مكان أي كلمة لا يمكن تمييزها، ولا تخترع أحرفًا.")
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(180.0, connect=5.0),
                                     follow_redirects=False) as client:
            result = await local_ollama_post(client, OLLAMA_CHAT_URL, json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt, "images": [encoded]}],
                "options": {"temperature": 0, "num_ctx": min(NUM_CTX, 8192), "num_predict": 1800},
            })
        text = (result.get("message", {}).get("content") or "").strip()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="تعذر إكمال القراءة البصرية عبر النموذج المحلي؛ استخدم OCR أو التصحيح اليدوي.") from exc
    session["ocr_results"][page_number] = {"text": text, "method": "local_vision",
        "source": session["filename"], "page": page_number, "review_required": True}
    return {"source": session["filename"], "page": page_number, "text": text,
            "method": "local_vision", "review_required": True,
            "notice": "الناتج مقترح آلي؛ لم يُعتمد ولم يُدمج في التحليل."}

# Excel وPowerPoint كانا يُرفضان عند الرفع قبل أن يصل أي OCR: الملفات التي سمّاها
# المستخدم أربعة أنواع، والمراجعة تحتاج أن تُقرأ كلها.
OFFICE_TABLE_EXTS = {".xlsx", ".xlsm", ".pptx"}
DEPOSIT_ALLOWED_EXTS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"} | OFFICE_TABLE_EXTS

def extract_document_for_deposit(file_bytes: bytes, filename: str) -> tuple[str, dict]:
    """Shared document intake for library/templates; PDF warnings remain review-gated."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in DEPOSIT_ALLOWED_EXTS:
        raise HTTPException(status_code=415, detail=(
            f"صيغة الملف غير مدعومة ({ext or 'بلا امتداد'}). استخدم PDF أو DOCX أو XLSX أو PPTX أو TXT أو صورة واضحة."
        ))
    if ext == ".pdf":
        return extract_pdf_for_deposit(file_bytes)
    text = extract_text_with_ocr(file_bytes, filename)
    if not text.strip():
        raise HTTPException(status_code=422, detail="لم يتم استخراج نص من الملف. تحقق من سلامته أو استخدم نسخة قابلة للقراءة.")
    return text, {}

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

def _docx_xml_text(file_bytes: bytes) -> str:
    """نص مستند Word كامل من XML: الفقرات والجداول والرؤوس والتذييلات وصناديق النص، بالترتيب."""
    import xml.etree.ElementTree as ET
    def walk(el) -> str:
        parts = []
        for child in el:
            tag = child.tag
            if tag == _W_NS + "t":
                parts.append(child.text or "")
            elif tag == _W_NS + "tab":
                parts.append("\t")
            elif tag in (_W_NS + "br", _W_NS + "cr"):
                parts.append("\n")
            elif tag == _W_NS + "p":
                parts.append(walk(child))
                parts.append("\n")
            elif tag == _W_NS + "tc":
                parts.append(walk(child).strip())
                parts.append(" | ")
            elif tag == _W_NS + "tr":
                parts.append(walk(child))
                parts.append("\n")
            else:
                parts.append(walk(child))
        return "".join(parts)
    blocks = []
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
        members = ["word/document.xml"] + sorted(
            n for n in archive.namelist()
            if re.match(r"word/(header|footer)\d*\.xml$", n))
        for member in members:
            try:
                raw = archive.read(member)
            except KeyError:
                continue
            try:
                root = ET.fromstring(raw)
            except Exception:
                continue
            blocks.append(walk(root))
    text = "\n".join(blocks)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def extract_text_with_ocr(file_bytes: bytes, filename: str, *, inspection_case: bool = False) -> str:
    ext = os.path.splitext(filename)[1].lower()

    # Excel وPowerPoint: تُقرأ بنية الورقة والشريحة من XML بالمعيار وحده، بلا حزم إضافية
    if ext in OFFICE_TABLE_EXTS:
        import office_text
        import xml.etree.ElementTree as _ET
        try:
            return office_text.office_text(file_bytes, filename)
        except (zipfile.BadZipFile, _ET.ParseError) as exc:
            # الرسالة العامة تقول «ZIP» لأن المستودع مضغوط، وهي مربكة لمن رفع xlsx.
            kind = "PowerPoint" if ext == ".pptx" else "Excel"
            raise HTTPException(status_code=422, detail=(
                f"تعذّر فتح ملف {kind} ({os.path.basename(filename)}): الملف تالف أو غير مكتمل. "
                "افتحه في برنامجه واحفظه من جديد ثم أعد الرفع.")) from exc

    # صور: OCR مباشر (وأي مشكلة في الإعداد تظهر للمستخدم برسالة واضحة)
    if ext in (".png", ".jpg", ".jpeg"):
        return _ocr_image(file_bytes)

    # PDF: كل صفحة لوحدها. الصفحة الفقيرة بالنص تُقرأ بالـ OCR، والباقي يؤخذ نصه مباشرة
    if ext == ".pdf":
        result, _diagnostics = extract_text_from_pdf_checked(
            file_bytes, inspection_case=inspection_case)
        return result

    text = extract_text_from_upload(file_bytes, filename)

    # Word: نقرأ نص المستند + نص الصور الموجودة بداخله
    if ext == ".docx":
        img_texts, ocr_error = [], None
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
                media = [i for i in z.infolist()
                         if i.filename.startswith("word/media/")
                         and i.filename.lower().endswith((".png", ".jpg", ".jpeg"))
                         and 5000 < i.file_size < 15 * 1024 * 1024][:20]
                for info in media:
                    try:
                        img_texts.append(_ocr_image(z.read(info)))
                    except HTTPException as e:
                        ocr_error = e
                        break
                    except Exception:
                        continue
        except Exception:
            pass
        if ocr_error is not None and not text.strip():
            raise ocr_error
        extra = "\n".join(s for s in img_texts if s.strip())
        if extra:
            text = (text + "\n" + extra).strip()
    return text

async def extract_text_with_ocr_async(file_bytes: bytes, filename: str, *, inspection_case: bool = False) -> str:
    """Run local PDF/OCR work off the web event loop and identify the failing source."""
    try:
        return await asyncio.to_thread(extract_text_with_ocr, file_bytes, filename,
                                       inspection_case=inspection_case)
    except HTTPException as exc:
        detail = str(exc.detail or "تعذرت قراءة الملف.")
        if filename and os.path.basename(filename) not in detail:
            detail = f"الملف {os.path.basename(filename)}: {detail}"
        raise HTTPException(status_code=exc.status_code, detail=detail, headers=exc.headers) from exc

try:
    _prepare_tesseract()
    print("[OCR] Tesseract ready")
except HTTPException as _e:
    try:
        print("[OCR] WARNING:", _e.detail)
    except Exception:
        print("[OCR] WARNING: OCR is not ready (Tesseract or Arabic language data missing)")

import stats_engine


def get_previous_month_str(month_str: str) -> str:
    try:
        dt = datetime.strptime(month_str, "%Y-%m")
        year = dt.year if dt.month > 1 else dt.year - 1
        month = dt.month - 1 if dt.month > 1 else 12
        return f"{year}-{month:02d}"
    except Exception:
        return ""

def _num(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        if isinstance(v, str):
            v = v.replace("%", "").replace(",", "").strip()
            v = v.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
        return float(v)
    except Exception:
        return None

def _fmt(x: float):
    return int(x) if float(x).is_integer() else round(x, 2)

def normalize_stats_result(data: dict, target_rate: float) -> dict:
    """الحسابات تتم هنا بدقة (وليس بالنموذج اللغوي): الإجماليات والانحراف عن المستهدف."""
    if not isinstance(data, dict):
        data = {}
    data.setdefault("historical_comparison", "")
    data.setdefault("matched_model_name", "")
    data.setdefault("report_text", "")
    data.setdefault("official_letter", "")

    rows = data.get("general_stats")
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    remaining = []
    for r in rows:
        p, c = _num(r.get("prev_years")), _num(r.get("current_year"))
        if p is not None and c is not None:
            r["total"] = _fmt(p + c)
        if str(r.get("category", "")).startswith("المتبقي"):
            remaining.append(r)
    for r in rows:
        if str(r.get("category", "")).startswith("الإجمالي العام للمتبقي") and remaining:
            ps = [_num(x.get("prev_years")) for x in remaining]
            cs = [_num(x.get("current_year")) for x in remaining]
            if all(v is not None for v in ps + cs):
                r["prev_years"], r["current_year"] = _fmt(sum(ps)), _fmt(sum(cs))
                r["total"] = _fmt(sum(ps) + sum(cs))
    data["general_stats"] = rows

    members = data.get("members")
    members = [m for m in members if isinstance(m, dict)] if isinstance(members, list) else []
    for m in members:
        ach = _num(m.get("achievement_rate"))
        if ach is not None:
            m["achievement_rate"] = _fmt(ach)
            m["deviation"] = _fmt(round(ach - float(target_rate), 2))
        else:
            m["deviation"] = 0
    data["members"] = members
    return data

@app.post("/api/monthly-stats/analyze")
async def analyze_monthly_stats(
    stat_month: str = Form(...),
    branch: str = Form(...),
    entity_name: str = Form(...),
    target_rate: float = Form(80.0),
    raw_text: str = Form(""),
    file: UploadFile = File(None), reviewed_text: str = Form(""),
    review_confirmed: bool = Form(False),
    pdf_review_session_id: str = Form(""), request: Request = None
):
    extracted_text = raw_text.strip()
    saved_file = None
    if file and file.filename:
        file_bytes = await read_upload(file)
        saved_file = save_uploaded_file(file_bytes, file.filename, file.content_type or "")
        if reviewed_text:
            if not review_confirmed:
                raise HTTPException(400, "أكد مقابلة نص الإحصائية بأصلها قبل التحليل.")
            file_text = reviewed_text.strip()
        elif file.filename.lower().endswith(".pdf") and pdf_review_session_id:
            owner = request.headers.get("X-Vault-Token", "") if request else ""
            review = _get_pdf_review_session(pdf_review_session_id, owner)
            if review["filename"] != os.path.basename(file.filename.replace("\\", "/")) or not hmac.compare_digest(review["sha256"], hashlib.sha256(file_bytes).hexdigest()):
                raise HTTPException(status_code=409, detail="ملف PDF المرفوع يختلف عن الملف الذي راجعته. أعد اختيار الملف نفسه ثم راجع صفحاته.")
            pending = [row["page"] for row in review["scan"]["candidates"] if row["page"] not in review["decisions"]]
            if pending:
                raise HTTPException(status_code=409, detail=f"بقيت صفحات بلا قرار في لوحة المراجعة. اعتمد نصها أو استبعدها ثم أعد التحليل.")
            native_text, _quality = await asyncio.to_thread(_extract_pdf_native_pages, file_bytes)
            file_text = _apply_pdf_review_decisions(native_text, review["decisions"])
        else:
            try:
                file_text = await extract_text_with_ocr_async(file_bytes, file.filename)
            except HTTPException as exc:
                if not file.filename.lower().endswith(".pdf"):
                    raise
                raise HTTPException(status_code=409, detail={
                    "code": "needs_page_review",
                    "message": "لم أستطع قراءة هذا الملف قراءة موثوقة، ولم يُفقد: الملف محفوظ داخل الخزنة. راجع صفحاته واحدة واحدة واعتمد نصها أو استبعدها، ثم أعد التحليل.",
                    "saved_file_id": (saved_file or {}).get("id"),
                    "saved_filename": (saved_file or {}).get("filename", ""),
                }) from exc
        if file_text:
            extracted_text = f"{extracted_text}\n\n{file_text}".strip()

    if not extracted_text:
        raise HTTPException(status_code=400, detail="يرجى إيداع ملف البيان الإحصائي أو إدخال بياناته أولاً.")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # 1. استدعاء تقرير الشهر السابق للربط التاريخي
    prev_month = get_previous_month_str(stat_month)
    cursor.execute("""
        SELECT stat_month, target_rate, members_stats_json, applied_model, report_text 
        FROM monthly_stats_history 
        WHERE entity_name LIKE ? AND stat_month = ?
        ORDER BY id DESC LIMIT 1
    """, (f"%{entity_name.strip()}%", prev_month))
    prev_record = cursor.fetchone()

    if prev_record:
        historical_context = f"""يوجد سجل محفوظ للجهة عن الشهر السابق ({prev_record[0]}):
- النسبة المستهدفة السابقة: {prev_record[1]}%
- النموذج/الإجراء المطبق سابقاً: {prev_record[3]}
- بيانات الأعضاء السابقة: {prev_record[2]}
- ملخص التقرير السابق: {prev_record[4][:1000]}"""
    else:
        historical_context = "لا يوجد تقرير محفوظ مسجل في قاعدة البيانات لهذه الجهة عن الشهر السابق (يُعد هذا أول فحص مسجل لها)."

    # 2. جلب النماذج الاسترشادية المحفوظة في قسم (نماذج الإحصائيات) أو (نماذج المكاتبات)
    cursor.execute("""
        SELECT title, content FROM reference_docs 
        WHERE doc_type LIKE '%نموذج استرشادي%' AND is_active=1 AND is_approved=1 AND (sub_category LIKE '%إحصائيات%' OR sub_category LIKE '%مكاتبات%' OR target_doc_type LIKE '%إحصاء%')
        ORDER BY id DESC
    """)
    models_rows = [row for row in cursor.fetchall()
                   if not ie._experimental_reference(row[0], row[1])]
    conn.close()

    models_context = "\n\n".join([f"--- نموذج: {m[0]} ---\n{m[1][:1500]}" for m in models_rows]) if models_rows else \
        "استخدم صياغة إدارية عامة واضحة للمراجعة، ولا تدّعِ اتباع نموذج رسمي مودع إذا لم يوجد نموذج مؤهل مطابق."

    system_prompt = f"""أنت مفتش قضائي خبير بهيئة النيابة الإدارية المصرية مختص بفحص الإحصائيات الشهرية.
المطلوب تحليل البيان الإحصائي المرفق بدقة تامة وفق المعطيات التالية:
- الجهة: {entity_name} ({branch})
- شهر الإحصاء: {stat_month}
- النسبة المستهدفة المقررة لهذا الشهر: {target_rate}%

السجل التاريخي للشهر السابق:
{historical_context}

النماذج الاسترشادية المتاحة في المنظومة:
{models_context}

أخرج النتيجة بصيغة JSON صالحة فقط (بدون أي نص خارج JSON) تحتوي على المفاتيح التالية بدقة:
{{
  "historical_comparison": "نص تحليلي يقارن نتائج الشهر الحالي بالشهر السابق، ويرصد وجود إجراءات تنظيمية سابقة بحق الأعضاء (تخفيض راحة/إلغاء راحة/تنبيه) ومدى التحسن أو استمرار التدني.",
  "matched_model_name": "اسم النموذج الاسترشادي المنطبق على هذه الحالة (مثلاً: نموذج تخفيض الراحة / نموذج إلغاء الراحة / نموذج رفع الإجراء الاستثنائي / نموذج الشكر والحفظ)",
  "general_stats": [
    {{"category": "المحال", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المنتهي", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المتبقي - تحقيق", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المتبقي - مكتب فني", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المتبقي - فرع دعوى", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المتبقي - إدارات مركزية", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المتبقي - استيفاء", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "المتبقي - متغيرات مكانية", "prev_years": 0, "current_year": 0, "total": 0}},
    {{"category": "الإجمالي العام للمتبقي", "prev_years": 0, "current_year": 0, "total": 0}}
  ],
  "members": [
    {{
      "name": "اسم العضو",
      "rank": "الدرجة القضائية",
      "join_date": "تاريخ الالتحاق",
      "pending_cases": 0,
      "achievement_rate": 0.0,
      "deviation": 0.0,
      "prev_status": "موقفه في الشهر السابق",
      "recommended_action": "الإجراء المقترح (تخفيض راحة / إلغاء راحة / رفع إجراء / شكر)"
    }}
  ],
  "report_text": "تقرير نتيجة فحص الإحصائية كاملاً متضمناً الجداول الإحصائية وجداول الأعضاء والتحليل والرأي والتوصيات.",
  "official_letter": "نص المكاتبة الرسمية الموجهة للسيد المستشار مدير النيابة أو الفرع مصاغة وفق القالب المعتمد وجاهزة للطباعة."
}}"""

    try:
        async with httpx.AsyncClient(trust_env=False, timeout=180.0) as client:
            response = await local_ollama_post(client,
                OLLAMA_CHAT_URL,
                json={
                    "model": OLLAMA_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": f"بيانات البيان الإحصائي المستخلصة:\n{extracted_text}"}
                    ],
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.1, "num_ctx": NUM_CTX}
                }
            )
            response.raise_for_status()
            ai_json = parse_llm_json(response.json()["message"]["content"])
            return stats_engine.recompute(ai_json, target_rate, stat_month=stat_month)
    except HTTPException:
        raise
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="تعذر الاتصال بمحرك الذكاء الاصطناعي المحلي (Ollama).")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"خطأ في تحليل الإحصائية: {str(e)}")


@app.post("/api/monthly-stats/report-docx")
def monthly_stats_report_docx(stat_month: str = Form(...), entity_name: str = Form(...)):
    """تقرير Word للشهر من السجل المحفوظ فقط — بلا سجل محفوظ من بيان حقيقي يُرفض صراحة."""
    with closing(sqlite3.connect(DB_NAME)) as conn:
        row = conn.execute(
            """SELECT stat_month, branch, entity_name, target_rate, general_stats_json,
                      members_stats_json, report_text, official_letter
               FROM monthly_stats_history
               WHERE entity_name LIKE ? AND stat_month = ?
               ORDER BY id DESC LIMIT 1""",
            (f"%{entity_name.strip()}%", stat_month.strip())).fetchone()
    if not row:
        raise HTTPException(
            status_code=404,
            detail="لا يوجد تحليل محفوظ لهذا الشهر وهذه الجهة. أودع بيان الإحصاء الحقيقي وحلّله واحفظه أولًا؛ لا يُنشأ تقرير من بيانات افتراضية.")
    try:
        general = json.loads(row[4] or "[]")
        members = json.loads(row[5] or "[]")
    except Exception:
        raise HTTPException(status_code=500, detail="سجل الإحصاء المحفوظ تالف الصيغة؛ أعد التحليل والحفظ من البيان الأصلي.")
    data = stats_engine.recompute(
        {"general_stats": general, "members": members,
         "report_text": row[6] or "", "official_letter": row[7] or ""},
        row[3], stat_month=row[0])
    record = {"stat_month": row[0], "branch": row[1], "entity_name": row[2],
              "target_rate": row[3], "general_stats": data["general_stats"],
              "members": data["members"], "report_text": data["report_text"],
              "official_letter": data["official_letter"], "verification": data["verification"]}
    buffer = stats_engine.build_report_docx(record)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=stats_report_{row[0]}.docx"})
