# -*- coding: utf-8 -*-
"""محرر المذكرات: مذكرة مبنية على أجزائها (موضوع، وقائع، سند قانوني، طلب، توقيع)
لا مربع نص واحد، حتى تُنتج ورقة بصيغة ما يُرسل فعلاً من مكتب التفتيش."""


class MemoIn(BaseModel):
    case_ref: str = ""
    subject: str
    facts: str = ""
    legal_basis: str = ""
    request: str = ""
    signature: str = ""


def init_memo_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memo_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_ref TEXT DEFAULT '',
            subject TEXT NOT NULL,
            facts TEXT DEFAULT '',
            legal_basis TEXT DEFAULT '',
            request TEXT DEFAULT '',
            signature TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS memo_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            memo_id INTEGER NOT NULL,
            filename TEXT DEFAULT '',
            mime_type TEXT DEFAULT '',
            sha256 TEXT DEFAULT '',
            file_bytes BLOB,
            caption TEXT DEFAULT '',
            position INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(memo_id) REFERENCES memo_documents(id) ON DELETE CASCADE
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_memo_images_memo ON memo_images(memo_id)")
    conn.commit()
    conn.close()


init_memo_db()


MEMO_IMAGE_MAX_BYTES = 12 * 1024 * 1024


def _memo_image_row(row):
    return {"id": row[0], "memo_id": row[1], "filename": row[2] or "", "mime_type": row[3] or "",
            "caption": row[5] or "", "position": row[6] or 0, "byte_size": row[7] or 0}


@app.post("/api/memos/{memo_id}/images")
async def add_memo_images(memo_id: int, files: list[UploadFile] = File(...), caption: str = Form("")):
    """إرفاق صور بالمذكرة: تُخزَّن داخل قاعدة البيانات نفسها وتُطبع في ملف Word عند التصدير."""
    conn = sqlite3.connect(DB_NAME)
    try:
        if not conn.execute("SELECT 1 FROM memo_documents WHERE id=?", (memo_id,)).fetchone():
            raise HTTPException(status_code=404, detail="المذكرة غير موجودة.")
        start = conn.execute("SELECT COALESCE(MAX(position), 0) FROM memo_images WHERE memo_id=?",
                             (memo_id,)).fetchone()[0]
        saved = 0
        for upload in files:
            payload = await upload.read()
            if not payload:
                continue
            if len(payload) > MEMO_IMAGE_MAX_BYTES:
                raise HTTPException(status_code=413, detail="حجم الصورة أكبر من 12 ميجابايت.")
            filename = os.path.basename(str(upload.filename or "صورة"))
            mime_type = mimetypes.guess_type(filename)[0] or (upload.content_type or "")
            if not mime_type.startswith("image/"):
                raise HTTPException(status_code=422, detail=f"الملف {filename} ليس صورة.")
            start += 1
            conn.execute(
                "INSERT INTO memo_images (memo_id, filename, mime_type, sha256, file_bytes, caption, position) "
                "VALUES (?,?,?,?,?,?,?)",
                (memo_id, filename, mime_type, hashlib.sha256(payload).hexdigest(), payload, caption.strip(), start))
            saved += 1
        conn.commit()
    finally:
        conn.close()
    return {"status": "success", "saved": saved, "message": f"أُرفقت {saved} صورة بالمذكرة وستظهر في ملف Word."}


@app.get("/api/memos/{memo_id}/images")
def list_memo_images(memo_id: int):
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute(
            "SELECT id, memo_id, filename, mime_type, sha256, caption, position, length(file_bytes) "
            "FROM memo_images WHERE memo_id=? ORDER BY position, id", (memo_id,)).fetchall()
    finally:
        conn.close()
    return {"images": [_memo_image_row(r) for r in rows]}


@app.get("/api/memo-images/{image_id}/raw")
def get_memo_image(image_id: int):
    conn = sqlite3.connect(DB_NAME)
    try:
        row = conn.execute("SELECT file_bytes, mime_type, filename FROM memo_images WHERE id=?",
                           (image_id,)).fetchone()
    finally:
        conn.close()
    if not row or not row[0]:
        raise HTTPException(status_code=404, detail="الصورة غير موجودة.")
    return StreamingResponse(io.BytesIO(bytes(row[0])), media_type=row[1] or "application/octet-stream",
                             headers={"Content-Disposition": f'inline; filename="image_{image_id}"'})


@app.delete("/api/memo-images/{image_id}")
def delete_memo_image(image_id: int):
    conn = sqlite3.connect(DB_NAME)
    try:
        cur = conn.execute("DELETE FROM memo_images WHERE id=?", (image_id,))
        conn.commit()
        deleted = cur.rowcount > 0
    finally:
        conn.close()
    if not deleted:
        raise HTTPException(status_code=404, detail="الصورة غير موجودة.")
    return {"status": "success", "deleted": True}


@app.post("/api/memos")
def create_memo(memo: MemoIn):
    """يحفظ مذكرة بأجزائها. الموضوع إلزامي، والباقي يُحفظ كما هو دون اختلاق."""
    if not (memo.subject or "").strip():
        raise HTTPException(status_code=400, detail="موضوع المذكرة مطلوب.")
    conn = sqlite3.connect(DB_NAME)
    cur = conn.execute(
        "INSERT INTO memo_documents (case_ref, subject, facts, legal_basis, request, signature) VALUES (?,?,?,?,?,?)",
        (memo.case_ref.strip(), memo.subject.strip(), memo.facts.strip(), memo.legal_basis.strip(),
         memo.request.strip(), memo.signature.strip()))
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return {"status": "success", "id": new_id, "message": "حُفظت المذكرة بأجزائها."}


def _memo_row(row):
    return {"id": row[0], "case_ref": row[1] or "", "subject": row[2] or "", "facts": row[3] or "",
            "legal_basis": row[4] or "", "request": row[5] or "", "signature": row[6] or "", "created_at": row[7]}


@app.get("/api/memos")
def list_memos():
    conn = sqlite3.connect(DB_NAME)
    rows = conn.execute("""SELECT id, case_ref, subject, facts, legal_basis, request, signature, created_at
                           FROM memo_documents ORDER BY id DESC LIMIT 200""").fetchall()
    conn.close()
    return {"memos": [_memo_row(r) for r in rows]}


@app.get("/api/memos/{memo_id}")
def get_memo(memo_id: int):
    conn = sqlite3.connect(DB_NAME)
    row = conn.execute("""SELECT id, case_ref, subject, facts, legal_basis, request, signature, created_at
                          FROM memo_documents WHERE id=?""", (memo_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="المذكرة غير موجودة.")
    return {"memo": _memo_row(row)}


@app.delete("/api/memos/{memo_id}")
def delete_memo(memo_id: int):
    conn = sqlite3.connect(DB_NAME)
    # صور المذكرة تُحذف معها: كانت تبقى في القاعدة ببايتاتها بعد حذف المذكرة.
    conn.execute("DELETE FROM memo_images WHERE memo_id=?", (memo_id,))
    cur = conn.execute("DELETE FROM memo_documents WHERE id=?", (memo_id,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    if not deleted:
        raise HTTPException(status_code=404, detail="المذكرة غير موجودة.")
    return {"status": "success", "deleted": True}


def _append_memo_images_to_doc(doc, memo_id: int) -> int:
    """يضع صور المذكرة داخل الورقة بنفس ترتيب إرفاقها، بعرض لا يتجاوز عرض الصفحة."""
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute("SELECT filename, file_bytes, caption FROM memo_images WHERE memo_id=? "
                            "ORDER BY position, id", (memo_id,)).fetchall()
    finally:
        conn.close()
    if not rows:
        return 0
    head = doc.add_paragraph()
    run = head.add_run("الصور والمستندات المرفقة")
    run.bold = True
    head.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    placed = 0
    for filename, payload, caption in rows:
        if not payload:
            continue
        try:
            width, height = None, None
            try:
                from PIL import Image as _PILImage
                with _PILImage.open(io.BytesIO(bytes(payload))) as probe:
                    width, height = probe.size
            except Exception:
                pass
            picture = doc.add_paragraph()
            picture.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.CENTER
            max_w, max_h = docx.shared.Cm(15.5), docx.shared.Cm(12.0)
            if width and height and (width / height) < (15.5 / 12.0):
                picture.add_run().add_picture(io.BytesIO(bytes(payload)), height=max_h)
            else:
                picture.add_run().add_picture(io.BytesIO(bytes(payload)), width=max_w)
            note = doc.add_paragraph(caption or filename)
            note.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.CENTER
            placed += 1
        except Exception:
            note = doc.add_paragraph(f"[تعذر إدراج الصورة: {filename}]")
            note.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    return placed


@app.get("/api/memos/{memo_id}/export-docx")
def export_memo_word(memo_id: int):
    """تصدير المذكرة بأجزائها إلى Word: كل جزء بعنوانه، بترتيب الورقة الرسمية."""
    conn = sqlite3.connect(DB_NAME)
    row = conn.execute("""SELECT id, case_ref, subject, facts, legal_basis, request, signature, created_at
                          FROM memo_documents WHERE id=?""", (memo_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="المذكرة غير موجودة.")
    memo = _memo_row(row)
    doc = docx.Document()
    title = doc.add_heading(memo["subject"], level=1)
    title.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    if memo["case_ref"]:
        p = doc.add_paragraph("رقم القضية / الفحص: " + memo["case_ref"])
        p.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    for label, value in (("الوقائع", memo["facts"]), ("السند القانوني", memo["legal_basis"]),
                         ("الطلب / التوصية", memo["request"])):
        if not value:
            continue
        head = doc.add_paragraph()
        run = head.add_run(label)
        run.bold = True
        head.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
        for line in value.split("\n"):
            body = doc.add_paragraph(line)
            body.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    if memo["signature"]:
        sig = doc.add_paragraph("التوقيع: " + memo["signature"])
        sig.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    _append_memo_images_to_doc(doc, memo_id)
    make_doc_rtl(doc)
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    safe = "memo_" + str(memo_id) + ".docx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename={safe}"}
    )
