# ================= تأكيد الأرقام والتواريخ والمبالغ (قراءة ثانية + اعتماد بشري) =================
import re as _re_nc

def _numeric_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("""CREATE TABLE IF NOT EXISTS numeric_confirmations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_sha256 TEXT NOT NULL, item_id TEXT NOT NULL, page_number INTEGER NOT NULL,
        confirmed_value TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(source_sha256, item_id))""")
    return conn

def numeric_checks_with_confirmations(sha256: str, items: list) -> list:
    if not sha256 or not items:
        return [dict(i) for i in items]
    try:
        with closing(_numeric_db()) as conn:
            rows = conn.execute("SELECT item_id, confirmed_value FROM numeric_confirmations WHERE source_sha256=?",
                                (sha256,)).fetchall()
    except Exception:
        rows = []
    done = {r[0]: r[1] for r in rows}
    out = []
    for item in items:
        row = dict(item)
        if row["id"] in done:
            row["confirmed"] = True
            row["status"] = "confirmed_by_person"
            row["confirmed_value"] = done[row["id"]]
        out.append(row)
    return out

@app.post("/api/numeric-checks/confirm")
async def confirm_numeric_check(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="بيانات التأكيد غير صالحة.") from exc
    sha = str(body.get("sha256", ""))
    item_id = str(body.get("id", ""))
    value = str(body.get("value", "")).strip()
    page = body.get("page")
    if not _re_nc.fullmatch(r"[0-9a-f]{64}", sha) or not _re_nc.fullmatch(r"p\d{1,5}-n\d{1,4}", item_id):
        raise HTTPException(status_code=400, detail="مرجع الملف أو الرقم غير صالح.")
    if not value or len(value) > 60 or not isinstance(page, int) or page < 1:
        raise HTTPException(status_code=422, detail="اكتب القيمة التي رأيتها في صورة الصفحة (حتى 60 حرفًا) ورقم الصفحة.")
    with closing(_numeric_db()) as conn, conn:
        conn.execute("""INSERT INTO numeric_confirmations (source_sha256,item_id,page_number,confirmed_value,updated_at)
            VALUES (?,?,?,?,CURRENT_TIMESTAMP)
            ON CONFLICT(source_sha256,item_id) DO UPDATE SET confirmed_value=excluded.confirmed_value,
            page_number=excluded.page_number, updated_at=CURRENT_TIMESTAMP""", (sha, item_id, page, value))
    return {"status": "confirmed_by_person", "id": item_id, "value": value, "page": page}

@app.delete("/api/numeric-checks/{sha256}/{item_id}")
async def unconfirm_numeric_check(sha256: str, item_id: str):
    if not _re_nc.fullmatch(r"[0-9a-f]{64}", sha256) or not _re_nc.fullmatch(r"p\d{1,5}-n\d{1,4}", item_id):
        raise HTTPException(status_code=400, detail="مرجع غير صالح.")
    with closing(_numeric_db()) as conn, conn:
        conn.execute("DELETE FROM numeric_confirmations WHERE source_sha256=? AND item_id=?", (sha256, item_id))
    return {"status": "needs_check", "id": item_id}
