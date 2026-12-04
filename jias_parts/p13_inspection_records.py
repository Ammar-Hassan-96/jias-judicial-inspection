# -*- coding: utf-8 -*-
"""سجل الفحوص المحفوظة: يحفظ نتيجة الفحص كاملة مع الملف المحفوظ، لتُفتح القضية بعد ذلك
بكل تبويباتها (التحليل والمعاينة والمسودة) كما تركتها. لا يغيّر أي مسار قائم."""
def init_inspection_records_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS inspection_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_no TEXT,
            title TEXT,
            inspection_type TEXT,
            source_name TEXT,
            analysis_status TEXT,
            draft_ready INTEGER DEFAULT 0,
            payload_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def init_uploaded_files_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS uploaded_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            mime_type TEXT,
            byte_size INTEGER,
            payload BLOB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

init_inspection_records_db()
init_uploaded_files_db()

def save_uploaded_file(file_bytes, filename, mime_type=""):
    """يحفظ أي ملف يرفعه المستخدم داخل الخزنة قبل أي قراءة. لا يُفقد ملف بسبب فشل قراءته."""
    digest = hashlib.sha256(file_bytes).hexdigest()
    safe_name = os.path.basename((filename or "ملف").replace("\\", "/"))
    conn = sqlite3.connect(DB_NAME)
    try:
        row = conn.execute("SELECT id FROM uploaded_files WHERE sha256=? AND filename=?", (digest, safe_name)).fetchone()
        if row:
            return {"id": row[0], "filename": safe_name, "sha256": digest, "already_saved": True}
        conn.execute("INSERT INTO uploaded_files (filename, sha256, mime_type, byte_size, payload) VALUES (?,?,?,?,?)",
                     (safe_name, digest, mime_type or "", len(file_bytes), sqlite3.Binary(file_bytes)))
        conn.commit()
        new_id = conn.execute("SELECT id FROM uploaded_files WHERE sha256=? AND filename=?", (digest, safe_name)).fetchone()[0]
    finally:
        conn.close()
    return {"id": new_id, "filename": safe_name, "sha256": digest, "already_saved": False}

@app.get("/api/uploads")
def list_uploaded_files():
    conn = sqlite3.connect(DB_NAME)
    rows = conn.execute("SELECT id, filename, mime_type, byte_size, created_at FROM uploaded_files ORDER BY id DESC LIMIT 200").fetchall()
    conn.close()
    return {"files": [{"id": r[0], "filename": r[1], "mime_type": r[2], "byte_size": r[3], "created_at": r[4]} for r in rows]}
class InspectionRecord(BaseModel):
    reference_no: str = ""
    title: str = ""
    inspection_type: str = ""
    source_name: str = ""
    result: dict = {}


def _inspection_record_row(row):
    return {
        "id": row[0], "reference_no": row[1] or "", "title": row[2] or "",
        "inspection_type": row[3] or "", "source_name": row[4] or "",
        "analysis_status": row[5] or "", "draft_ready": bool(row[6]),
        "created_at": row[7],
    }

@app.post("/api/inspections/records")
def create_inspection_record(record: InspectionRecord):
    """يحفظ نتيجة الفحص كاملة. الحفظ لا يعني اعتمادًا قضائيًا."""
    payload = json.dumps(record.result, ensure_ascii=False)
    if len(payload) > 4_000_000:
        raise HTTPException(status_code=413, detail="نتيجة الفحص أكبر من أن تُحفظ كاملة. احفظ المسودة فقط.")
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO inspection_records
        (reference_no, title, inspection_type, source_name, analysis_status, draft_ready, payload_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (record.reference_no.strip(), record.title.strip(), record.inspection_type.strip(),
          record.source_name.strip(), str(record.result.get("analysis_status") or ""),
          1 if record.result.get("draft_ready") else 0, payload))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return {"status": "success", "id": new_id, "message": "حُفظ الفحص بكامل تبويباته."}

@app.get("/api/inspections/records")
def list_inspection_records():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, reference_no, title, inspection_type, source_name, analysis_status, draft_ready, created_at
        FROM inspection_records ORDER BY id DESC LIMIT 200
    """)
    rows = cursor.fetchall()
    conn.close()
    return {"records": [_inspection_record_row(row) for row in rows]}

@app.get("/api/inspections/records/{record_id}")
def get_inspection_record(record_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, reference_no, title, inspection_type, source_name, analysis_status, draft_ready, created_at, payload_json
        FROM inspection_records WHERE id=?
    """, (record_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="الفحص المحفوظ غير موجود.")
    data = _inspection_record_row(row)
    try:
        data["result"] = json.loads(row[8])
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=500, detail="ملف الفحص المحفوظ غير صالح.") from exc
    return data

@app.delete("/api/inspections/records/{record_id}")
def delete_inspection_record(record_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM inspection_records WHERE id=?", (record_id,))
    conn.commit()
    deleted = cursor.rowcount
    conn.close()
    if not deleted:
        raise HTTPException(status_code=404, detail="الفحص المحفوظ غير موجود.")
    return {"status": "success", "message": "حُذف الفحص المحفوظ. الملفات المحفوظة الأخرى لم تتأثر."}
