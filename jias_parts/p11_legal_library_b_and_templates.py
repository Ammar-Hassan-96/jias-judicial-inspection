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
    """إيداع النماذج كما هي: كل ملف سجل مستقل ببايتاته، بلا تنقية نصوص وبلا نص مستخرج."""
    doc_role = target_doc_type.strip() or category
    entries = []      # (اسم الملف، مسار الفولدر، البايتات)
    failures = []
    if file and file.filename:
        filename = os.path.basename(str(file.filename or "").replace("\\", "/"))
        if os.path.splitext(filename)[1].lower() == ".zip":
            # الأرشيف يُكتب على القرص ثم يُقرأ عضوًا عضوًا: لا يُحمّل كله في الذاكرة.
            stream = file.file
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(0)
            if size > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail=(
                    f"الملف ({filename}) أكبر من الحد المسموح ({limit_text(MAX_UPLOAD_MB)})."))
            os.makedirs(ZIP_STAGE_DIR, exist_ok=True)
            temp_path = os.path.join(ZIP_STAGE_DIR, "templates-" + secrets.token_hex(8) + ".zip")
            try:
                with open(temp_path, "wb") as out:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                with zipfile.ZipFile(temp_path) as zf:
                    names = zip_document_names(zf)     # فحوص الأمان فقط
                    for source in names:
                        entries.append((os.path.basename(source), _library_folder_of(source),
                                        safe_zip_read(zf, source)))
            except zipfile.BadZipFile as exc:
                raise HTTPException(status_code=422, detail="ملف ZIP تالف أو غير مكتمل. أعد ضغط الملفات ثم حاول مجددًا.") from exc
            finally:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
        else:
            file_bytes = await read_upload(file)
            entries.append((filename, "", file_bytes))

    conn = sqlite3.connect(DB_NAME)
    saved = 0
    duplicates = []
    try:
        if raw_text.strip():
            # النموذج يُعتمد فور وصوله (قرار صاحب البرنامج، ٨ ديسمبر ٢٠٢٦)؛ ولا يُستشهد به كنص قانوني
            conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content, topic_tags, target_doc_type, "
                "is_approved) VALUES ('نموذج استرشادي مودع للمراجعة', ?, ?, ?, ?, ?, 1)",
                (category, f"نموذج: {doc_role}", raw_text.strip(), topic_tags, doc_role))
            saved += 1
        for filename, folder, payload in entries:
            entry = _asis_insert_document(
                conn, folder=folder, filename=filename, payload=payload,
                doc_type="نموذج استرشادي مودع للمراجعة", sub_category=category,
                title=filename, content="",
                extra={"topic_tags": topic_tags, "target_doc_type": doc_role})
            if entry["duplicate_matches"]:
                duplicates.append({"filename": filename, "matches": entry["duplicate_matches"],
                                   "existing_id": entry["id"]})
            saved += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if not saved:
        raise HTTPException(status_code=422, detail="اختر ملفًا أو الصق نصًا لإيداع النموذج.")
    _ensure_derived_ocr_worker()
    message = (f"تم استيراد {_ar_items(saved, 'نموذج واحد', 'نموذجين', 'نماذج', 'نموذجًا')} "
               "كما هي بلا تعديل، وربطها بنوع المحرر. الاستيراد معتمد فور وصوله، والمساعد يقدر يشتغل "
               "عليه الآن ويسمّيه في مصادره «النماذج الاسترشادية». النموذج لا يُستشهد به كنص قانوني؛ "
               "الاستشهاد بالقانون من المكتبة وحدها.")
    if duplicates:
        message += f" ومنها {_ar_items(len(duplicates), 'ملف واحد', 'ملفين', 'ملفات', 'ملفًا')} مطابق لموجود مسبقًا، وأُضيفت كلها."
    return {"status": "success", "message": message, "sanitized": "",
            "saved_count": saved, "duplicates": duplicates[:20],
            "failed_count": len(failures), "failures": failures[:20]}
