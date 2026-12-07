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

# ================= مسارات المكتبة القانونية =================
# شاشة الرفع بقت: اختيار الملف ← معاينة ← رفع. مفيش تصنيف ولا عنوان ولا تواريخ سريان ولا نص يدوي.
# والمكتبة شجرة فولدرات: ملفات ZIP بتنزل بفولدراتها وأسماء ملفاتها كما هي داخل الأرشيف.

def _ar_items(count: int, one: str, two: str, few: str, many: str) -> str:
    """صياغة عدد عربية مقروءة: ملف واحد، ملفين، 4 ملفات، 12 ملفًا."""
    if count == 1:
        return one
    if count == 2:
        return two
    if 3 <= count <= 10:
        return f"{count} {few}"
    return f"{count} {many}"


LEGAL_LIBRARY_ROOT_NAME = "المكتبة القانونية"


def _library_title(filename: str) -> str:
    """عنوان السجل = اسم الملف بدون امتداده؛ واسم الملف الأصلي بامتداده يبقى في المصدر المحفوظ."""
    stem = os.path.splitext(str(filename or ""))[0].strip()
    return stem or str(filename or "")


def _collapse_library_root_folder(entries: list) -> list:
    """لو الأرشيف كله داخل فولدر واحد اسمه نفس اسم المكتبة، يُشال ويُنقل ما داخله للجذر."""
    tops = {entry[0].split("/")[0] for entry in entries if entry[0]}
    if len(tops) != 1 or next(iter(tops)).strip() != LEGAL_LIBRARY_ROOT_NAME:
        return entries
    collapsed = []
    for folder, filename, text, payload in entries:
        inner = folder.split("/", 1)[1] if folder and "/" in folder else ""
        collapsed.append((inner, filename, text, payload))
    return collapsed


def _library_folder_of(source_name: str) -> str:
    """المسار النسبي لفولدر الملف داخل الأرشيف بعد تنقية الفواصل والمسافات."""
    parts = [part.strip() for part in str(source_name or "").replace("\\", "/").split("/")[:-1]
             if part.strip() and part.strip() not in (".", "..")]
    return "/".join(parts)


def _library_top_folder(folder_path: str) -> str:
    return (folder_path or "").split("/")[0].strip()


def _insert_library_entry(conn, folder: str, filename: str, text: str, payload: bytes, duplicates: list) -> bool:
    """يسجل مستندًا واحدًا: بصمة التكرار أولًا، ثم الكود، ثم النص وفهرسه. يرجع True لو أُضيف."""
    digest = hashlib.sha256(payload).hexdigest()
    already = conn.execute(
        "SELECT r.id, r.title, COALESCE(r.folder_path,''), COALESCE(r.doc_code,'') "
        "FROM reference_sources s JOIN reference_docs r ON r.id = s.reference_id "
        "WHERE s.sha256=? ORDER BY r.id LIMIT 1", (digest,)).fetchone()
    if already:
        duplicates.append({"filename": filename, "existing_id": already[0],
                           "existing_title": already[1], "existing_folder": already[2],
                           "existing_code": already[3]})
        return False
    title = _library_title(filename)
    code = _next_doc_code(conn)
    cursor = conn.execute(
        "INSERT INTO reference_docs (doc_type, sub_category, title, content, folder_path, doc_code, search_blob) "
        "VALUES ('مرجع قانوني مودع للمراجعة', ?, ?, ?, ?, ?, ?)",
        (_library_top_folder(folder), title, str(text or ""), folder, code,
         _library_search_blob(code, title, folder, str(text or ""))))
    _insert_reference_sources(conn, cursor.lastrowid, [{
        "filename": filename, "file_bytes": payload, "folder_path": folder}])
    store_reference_units(conn, cursor.lastrowid, str(text or ""))
    return True


def _library_deposit_summary(saved: int, skipped: int, folder_count: int, duplicates: list, failures: list) -> dict:
    """رسالة واحدة موحّدة لنتيجة الإيداع، سواء جاء الملف مرفوعًا أو من جلسة مراجعة محفوظة."""
    if saved:
        message = (f"تم رفع {_ar_items(saved, 'ملف واحد', 'ملفين', 'ملفات', 'ملفًا')} "
                   f"داخل {_ar_items(folder_count, 'فولدر واحد', 'فولدرين', 'فولدرات', 'فولدرًا')} "
                   "إلى المكتبة كما هي في الأرشيف. الملفات بانتظار المراجعة والاعتماد البشري، ولم تُعتمد قانونيًا تلقائيًا.")
    else:
        message = "لم يُرفع أي ملف جديد: كل الملفات موجودة بالفعل في المكتبة."
    if skipped and duplicates:
        first = duplicates[0]
        if skipped == 1:
            counted = "ملف واحد مكرر"
        elif skipped == 2:
            counted = "ملفين مكررين"
        elif skipped <= 10:
            counted = f"{skipped} ملفات مكررة"
        else:
            counted = f"{skipped} ملفًا مكررًا"
        message += (f" وتُخطّي {counted}: موجود بالفعل في المكتبة بالكود "
                    f"{first['existing_code'] or '—'} ({first['existing_title']}).")
    if failures:
        message += f" تعذر استخراج {len(failures)} ملف؛ راجع تفاصيل الملفات الفاشلة."
    return {"status": "success", "message": message,
            "saved_count": saved, "skipped_count": skipped, "folder_count": folder_count,
            "duplicates": duplicates[:20], "failed_count": len(failures), "failures": failures[:20]}


@app.post("/api/legal/deposit")
async def deposit_legal_reference(
    file: UploadFile = File(None),
    reviewed_text: str = Form(""),
    reviewed_zip_texts_json: str = Form(""),
    review_confirmed: bool = Form(False),
    pdf_review_session_id: str = Form(""),
    zip_session_id: str = Form(""),
    request: Request = None
):
    # الأرشيف الذي رُوجع مرة واحدة: يُودع من النسخة المحفوظة، بلا رفع ثانٍ
    if zip_session_id.strip():
        return await asyncio.to_thread(_deposit_staged_zip_session, zip_session_id.strip(), review_confirmed)
    if not file or not file.filename:
        raise HTTPException(status_code=422, detail="اختر ملف المكتبة أولاً (PDF أو Word أو ZIP أو صورة).")

    file_bytes = await read_upload(file)
    ext = os.path.splitext(file.filename)[1].lower()
    failures = []
    entries = []   # (مسار الفولدر، اسم الملف، النص، الملف الأصلي)

    if ext == ".zip":
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                documents = await _deposit_zip_documents(zf, reviewed_zip_texts_json, review_confirmed)
        except zipfile.BadZipFile as exc:
            raise HTTPException(status_code=422, detail="ملف ZIP تالف أو غير مكتمل. أعد ضغط الملفات ثم حاول مجددًا.") from exc
        for document in documents:
            folder = _library_folder_of(document["source"])
            entries.append((folder, os.path.basename(document["source"]),
                            document["text"], document["file_bytes"]))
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
        prefix = (_pdf_review_prefix(file.filename, diagnostics) if ext == ".pdf"
                  else f"[ملف المصدر: {os.path.basename(file.filename)}؛ يلزم مراجعة الأصل قبل الاعتماد]\n\n")
        entries.append(("", os.path.basename(file.filename), prefix + text, file_bytes))

    entries = _collapse_library_root_folder(entries)
    if not entries:
        raise HTTPException(status_code=422, detail="لم يتم العثور على ملفات مدعومة في الرفع.")
    if not any(str(entry[2] or "").strip() for entry in entries):
        detail = "لم يتم استخراج نص قابل للمراجعة من الملف."
        if failures:
            detail += " " + "؛ ".join(failures[:8])
        raise HTTPException(status_code=422, detail=detail)

    saved = skipped = 0
    duplicates = []
    conn = sqlite3.connect(DB_NAME)
    try:
        for folder, filename, text, payload in entries:
            if _insert_library_entry(conn, folder, filename, text, payload, duplicates):
                saved += 1
            else:
                skipped += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    folder_count = len({entry[0] for entry in entries})
    return _library_deposit_summary(saved, skipped, folder_count, duplicates, failures)
