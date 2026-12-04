@app.post("/api/correspondence/workspaces/{ws_id}/export-word")
def export_correspondence_word(ws_id: int, final_text: str = Form(...)):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT work_kind, subject, extracted_data_json, audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    conn.close()

    doc = docx.Document()
    p_title = doc.add_heading(f"{ws[0] if ws else 'محرر'}: {ws[1] if ws else ''}", level=1)
    p_title.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    for line in final_text.split("\n"):
        p = doc.add_paragraph(line)
        p.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    doc.add_page_break()
    h_audit = doc.add_heading("سجل المصادر والمستندات والمراجعة", level=2)
    h_audit.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    if ws:
        extracted = json.loads(ws[2] or "[]")
        for item in extracted:
            p = doc.add_paragraph(f"• {item.get('field')}: {item.get('value')} — [المصدر: {item.get('sources')}]")
            p.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

        logs = json.loads(ws[3] or "[]")
        for lg in logs:
            p = doc.add_paragraph(f"• [{lg.get('timestamp')}] {lg.get('action')}: {lg.get('details')}")
            p.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    make_doc_rtl(doc)
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": "attachment; filename=correspondence_document.docx"}
    )

# ================= مسارات المكتبة القانونية المحدثة =================
@app.post("/api/legal/deposit")
async def deposit_legal_reference(
    doc_type: str = Form(...),
    title: str = Form(...),
    topic_tags: str = Form(""),
    effective_from: str = Form(""),
    effective_to: str = Form(""),
    raw_text: str = Form(""),
    file: UploadFile = File(None),
    reviewed_text: str = Form(""),
    reviewed_zip_texts_json: str = Form(""),
    review_confirmed: bool = Form(False),
    pdf_review_session_id: str = Form(""),
    request: Request = None
):
    extracted_parts = [raw_text.strip()] if raw_text.strip() else []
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
                        extracted_parts.append(
                            f"--- مستند: {os.path.basename(document['source'])} ---\n{document['text']}")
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
            prefix = (_pdf_review_prefix(file.filename, diagnostics) if ext == ".pdf"
                      else f"[ملف المصدر: {os.path.basename(file.filename)}؛ يلزم مراجعة الأصل قبل الاعتماد]\n\n")
            extracted_parts.append(f"--- مستند: {os.path.basename(file.filename)} ---\n{prefix}{text}")

    extracted_text = "\n\n".join(part for part in extracted_parts if part.strip()).strip()
    if not extracted_text.strip():
        detail = "لم يتم استخراج نص قابل للمراجعة من الملف أو الإدخال اليدوي."
        if failures:
            detail += " " + "؛ ".join(failures[:8])
        raise HTTPException(status_code=422, detail=detail)

    # Depositing is not legal approval: records stay pending the existing human review gate.
    conn = sqlite3.connect(DB_NAME)
    try:
        cursor = conn.execute("""
            INSERT INTO reference_docs (doc_type, sub_category, title, content, topic_tags, effective_from, effective_to)
            VALUES ('مرجع قانوني مودع للمراجعة', ?, ?, ?, ?, ?, ?)
        """, (doc_type, title, extracted_text, topic_tags, effective_from, effective_to))
        _insert_reference_sources(conn, cursor.lastrowid, source_files)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    message = f"تم إيداع المرجع ({title}) في قائمة المراجعة. لم يُعتمد قانونيًا أو يُستخدم في التحليل تلقائيًا."
    if failures:
        message += f" تعذر استخراج {len(failures)} ملف؛ راجع تفاصيل الملفات الفاشلة."
    return {"status": "success", "message": message,
            "failed_count": len(failures), "failures": failures[:20]}

