# -*- coding: utf-8 -*-
# القراءة البصرية لصفحة مراجعة عبر النموذج المحلي: وحدة مستقلة عن بقية مراجعة PDF،
# مأخوذة من p07 ليبقى كل جزء داخل حدّه، وتُحمَّل بعده فترى دوال المراجعة المشتركة.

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
