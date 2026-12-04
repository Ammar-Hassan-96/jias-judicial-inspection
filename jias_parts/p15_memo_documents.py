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
    conn.commit()
    conn.close()


init_memo_db()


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
    cur = conn.execute("DELETE FROM memo_documents WHERE id=?", (memo_id,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    if not deleted:
        raise HTTPException(status_code=404, detail="المذكرة غير موجودة.")
    return {"status": "success", "deleted": True}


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
