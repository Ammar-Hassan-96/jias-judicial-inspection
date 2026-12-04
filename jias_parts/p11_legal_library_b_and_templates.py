@app.post("/api/legal/update-check")
async def analyze_legal_update(
    ref_id: int = Form(...),
    new_title: str = Form(...),
    new_content: str = Form(...),
    effective_from: str = Form("")
):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT sub_category, title, content, topic_tags, is_active, is_approved FROM reference_docs WHERE id=?", (ref_id,))
    old_ref = cursor.fetchone()
    if not old_ref:
        conn.close()
        raise HTTPException(status_code=404, detail="المرجع السابق غير موجود.")
    if not old_ref[4] or not old_ref[5]:
        conn.close()
        raise HTTPException(409, "لا يمكن إنشاء تحديث قانوني قبل تفعيل المرجع السابق ومراجعته واعتماده بشريًا.")
    if ie._experimental_reference(old_ref[1], old_ref[2]):
        conn.close()
        raise HTTPException(409, "لا يمكن تسجيل تعديل تشريعي على مرجع تدريبي أو غير معتمد.")

    # حفظ الإصدار الجديد كمرجع مرتبط
    eff_from = (effective_from or "").strip()
    cursor.execute("""
        INSERT INTO reference_docs (doc_type, sub_category, title, content, topic_tags, effective_from)
        VALUES ('مرجع قانوني مودع للتحديث', ?, ?, ?, ?, ?)
    """, (old_ref[0], f"تعديل: {new_title} (يعقب: {old_ref[1]})", new_content, old_ref[3] or "", eff_from))
    note = ""
    if eff_from:
        note = f" تاريخ السريان المدخل: {eff_from}. لم يتغير مدى سريان المرجع السابق؛ لا يُستخدم التعديل في الاستدلال حتى مراجعته واعتماده."
    else:
        note = " لم يُحدَّد تاريخ سريان؛ لا يُستخدم التعديل في الاستدلال حتى مراجعة النص وتحديد سريانه واعتماده."
    conn.commit()
    conn.close()

    return {
        "status": "success",
        "comparison": f"أُودع التعديل الجديد ({new_title}) بانتظار المراجعة والاعتماد، وبقي المرجع السابق ({old_ref[1]}) كما هو دون تغيير.{note}"
    }

# ================= مسارات النماذج الاسترشادية المحدثة =================
@app.post("/api/templates/upload")
async def upload_guideline_template(
    category: str = Form(...),
    target_doc_type: str = Form(""),
    topic_tags: str = Form(""),
    raw_text: str = Form(""),
    file: UploadFile = File(None),
    reviewed_text: str = Form(""),
    reviewed_zip_texts_json: str = Form(""),
    review_confirmed: bool = Form(False),
    pdf_review_session_id: str = Form(""),
    request: Request = None
):
    parts = [raw_text.strip()] if raw_text.strip() else []
    source_files = []
    failures = []
    if file and file.filename:
        file_bytes = await read_upload(file)
        ext = os.path.splitext(file.filename)[1].lower()
        if ext == ".zip":
            try:
                with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                    documents = await _deposit_zip_documents(zf, reviewed_zip_texts_json, review_confirmed)
                    for document in documents:
                        source_files.append({
                            "filename": document["source"],
                            "file_bytes": document["file_bytes"],
                        })
                        parts.append(
                            f"\n\n--- نموذج: {os.path.basename(document['source'])} ---\n{document['text']}")
            except zipfile.BadZipFile as exc:
                raise HTTPException(status_code=422, detail="ملف ZIP تالف أو غير مكتمل. أعد ضغط الملفات ثم حاول مجددًا.") from exc
        else:
            if ext == ".pdf" and pdf_review_session_id.strip():
                owner = request.headers.get("X-Vault-Token", "") if request else ""
                text, diagnostics = await asyncio.to_thread(
                    _extract_deposit_pdf_with_review, file_bytes, file.filename,
                    pdf_review_session_id, owner)
            elif ext == ".pdf":
                text, diagnostics = await asyncio.to_thread(extract_pdf_for_deposit, file_bytes)
            elif ext == ".docx" and reviewed_text.strip():
                text, diagnostics = reviewed_text.strip(), {}
            else:
                text, diagnostics = await asyncio.to_thread(
                    extract_document_for_deposit, file_bytes, file.filename)
            source_files.append({"filename": file.filename, "file_bytes": file_bytes})
            prefix = _pdf_review_prefix(file.filename, diagnostics) if ext == ".pdf" else f"[ملف المصدر: {os.path.basename(file.filename)}]\n\n"
            parts.append(f"\n\n--- ملف: {os.path.basename(file.filename)} ---\n" + prefix + text)

    extracted = "\n\n".join(part for part in parts if part.strip()).strip()

    if not extracted:
        detail = "لم يتم العثور على نص قابل للمراجعة داخل الملفات. " + ("؛ ".join(failures[:8]) if failures else "اختر ملفًا صالحًا أو الصق النص.")
        raise HTTPException(status_code=422, detail=detail)

    # تنقية البيانات الخاصة واستبدالها بفراغات نمطية
    sanitized_text = extracted
    sanitized_text = re.sub(
        r'(رقم\s+القضية|اسم\s+العضو|تاريخ\s+الواقعة|السيد\s+الأستاذ)[^\n]*',
        lambda m: m.group(1) + ': «................»',
        sanitized_text
    )
    sanitized_text = re.sub(r'\b\d{14}\b', '«........»', sanitized_text)  # أرقام قومية

    doc_role = target_doc_type.strip() or category
    conn = sqlite3.connect(DB_NAME)
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO reference_docs (doc_type, sub_category, title, content, topic_tags, target_doc_type)
            VALUES ('نموذج استرشادي مودع للمراجعة', ?, ?, ?, ?, ?)
        """, (category, f"نموذج: {doc_role}", sanitized_text, topic_tags, doc_role))
        _insert_reference_sources(conn, cursor.lastrowid, source_files)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    message = "تم إيداع النموذج للمراجعة البشرية، وربطه بنوع المحرر وتنقية البيانات الخاصة. لم يُعتمد تلقائيًا."
    if failures:
        message += f" تعذر استخراج {len(failures)} ملف؛ راجع تفاصيل الملفات الفاشلة."
    return {"status": "success", "message": message, "sanitized": sanitized_text[:400],
            "failed_count": len(failures), "failures": failures[:20]}

