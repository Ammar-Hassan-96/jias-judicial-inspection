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


def _insert_library_entry(conn, folder: str, filename: str, payload: bytes, duplicates: list) -> bool:
    """يسجل مستندًا واحدًا كما هو: بايتاته واسمه ومساره، بلا نص مستخرج وبلا استبعاد مكرر.

    القاعدة: ملف العميل يدخل كما هو. النسخة المطابقة لملف موجود تُضاف أيضًا، ويُسجَّل
    عددها للعرض في ملخص الإيداع فقط.
    """
    filename = str(filename or "").replace("\\", "/").split("/")[-1]
    entry = _asis_insert_document(
        conn, folder=folder, filename=filename, payload=payload,
        doc_type="مرجع قانوني مودع للمراجعة", sub_category=_library_top_folder(folder),
        title=filename, content="", doc_code="")
    if entry["duplicate_matches"]:
        duplicates.append({"filename": filename, "matches": entry["duplicate_matches"],
                           "existing_id": entry["id"], "existing_title": filename,
                           "existing_folder": folder, "existing_code": ""})
    return True


def _library_deposit_summary(saved: int, skipped: int, folder_count: int, duplicates: list,
                             failures: list, replaced: int = 0) -> dict:
    """رسالة واحدة موحّدة لنتيجة الإيداع، سواء جاء الملف مرفوعًا أو من جلسة مراجعة محفوظة."""
    message = (f"تم استيراد {_ar_items(saved, 'ملف واحد', 'ملفين', 'ملفات', 'ملفًا')} "
               f"داخل {_ar_items(folder_count, 'فولدر واحد', 'فولدرين', 'فولدرات', 'فولدرًا')} "
               "إلى المكتبة كما هي في الأرشيف، بلا تعديل في أي ملف. الاستيراد معتمد فور وصوله، والمساعد يقدر يشتغل عليه الآن.")
    if duplicates:
        message += f" ومنها {_ar_items(len(duplicates), 'ملف واحد', 'ملفين', 'ملفات', 'ملفًا')} مطابق لملف موجود مسبقًا، وأُضيفت كلها كما طلبت."
    if replaced:
        message += f" وحُذف {_ar_items(replaced, 'سجل قديم واحد', 'سجلين قديمين', 'سجلات قديمة', 'سجلًا قديمًا')} قبل الاستيراد."
    if failures:
        message += f" تعذر استخراج نص {len(failures)} ملف للبحث؛ الملفات نفسها محفوظة وتفتح عادةً."
    return {"status": "success", "message": message,
            "saved_count": saved, "skipped_count": skipped, "folder_count": folder_count,
            "duplicates": duplicates[:20], "failed_count": len(failures), "failures": failures[:20],
            "replaced_count": replaced}


@app.post("/api/legal/deposit")
async def deposit_legal_reference(
    file: UploadFile = File(None),
    reviewed_text: str = Form(""),
    reviewed_zip_texts_json: str = Form(""),
    review_confirmed: bool = Form(False),
    pdf_review_session_id: str = Form(""),
    zip_session_id: str = Form(""),
    replace_old: bool = Form(False),
    request: Request = None
):
    """إيداع المكتبة كما هي: الملف يدخل بايتاته واسمه ومساره، بلا نص ولا تعديل ولا استبعاد."""
    # الأرشيف الذي رُفع مرة واحدة: يُستورد من النسخة المحفوظة، بلا رفع ثانٍ
    if zip_session_id.strip():
        return await asyncio.to_thread(_deposit_staged_zip_session, zip_session_id.strip(), replace_old)
    if not file or not file.filename:
        raise HTTPException(status_code=422, detail="اختر ملف المكتبة أولاً (ZIP أو أي ملف).")

    filename = os.path.basename(str(file.filename or "").replace("\\", "/"))
    ext = os.path.splitext(filename)[1].lower()
    failures = []
    duplicates = []
    saved = skipped = 0
    replaced = 0
    folders = set()

    if ext == ".zip":
        # الأرشيف يُكتب على القرص ثم يُقرأ عضوًا عضوًا: لا يُحمّل كله في الذاكرة.
        stream = file.file
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(0)
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=(
                f"الملف ({filename}) أكبر من الحد المسموح ({limit_text(MAX_UPLOAD_MB)}). "
                "يمكن رفع الحد بمتغير JIAS_MAX_UPLOAD_MB إن كان الجهاز يتحمل."))
        temp_path = os.path.join(ZIP_STAGE_DIR, "deposit-" + secrets.token_hex(8) + ".zip")
        os.makedirs(ZIP_STAGE_DIR, exist_ok=True)
        try:
            with open(temp_path, "wb") as out:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            conn = sqlite3.connect(DB_NAME)
            try:
                if replace_old:
                    replaced = _purge_legacy_deposits(conn)["deleted"]
                with zipfile.ZipFile(temp_path) as zf:
                    names = zip_document_names(zf)     # فحوص الأمان: العدد والحجم ونسبة الضغط والمسارات
                    if not names:
                        raise HTTPException(status_code=422, detail="لم يتم العثور على ملفات في الرفع.")
                    planned = _collapse_library_root_folder(
                        [(_library_folder_of(source), os.path.basename(source), "", b"") for source in names])
                    for (folder, name, _text, _empty), source in zip(planned, names):
                        payload = safe_zip_read(zf, source)
                        _insert_library_entry(conn, folder, name, payload, duplicates)
                        folders.add(folder)
                        saved += 1
                        del payload
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        except zipfile.BadZipFile as exc:
            raise HTTPException(status_code=422, detail="ملف ZIP تالف أو غير مكتمل. أعد ضغط الملفات ثم حاول مجددًا.") from exc
        finally:
            try:
                os.remove(temp_path)
            except OSError:
                pass
    else:
        file_bytes = await read_upload(file)
        entries = _collapse_library_root_folder([("", filename, "", file_bytes)])
        if not entries:
            raise HTTPException(status_code=422, detail="لم يتم العثور على ملفات في الرفع.")
        conn = sqlite3.connect(DB_NAME)
        try:
            if replace_old:
                replaced = _purge_legacy_deposits(conn)["deleted"]
            for folder, name, _text, payload in entries:
                _insert_library_entry(conn, folder, name, payload, duplicates)
                folders.add(folder)
                saved += 1
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    _ensure_derived_ocr_worker()
    folder_count = len(folders)
    return _library_deposit_summary(saved, skipped, folder_count, duplicates, failures, replaced)
