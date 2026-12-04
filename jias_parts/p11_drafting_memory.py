# ================= الذاكرة الصياغية المحلية (أسلوب وتصحيحات عبارات؛ لا وقائع ولا تدريب) =================
import drafting_memory as _dm

def _dm_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("""CREATE TABLE IF NOT EXISTS drafting_memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL CHECK(kind IN ('replace','style')),
        before_text TEXT NOT NULL DEFAULT '', after_text TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
        enabled INTEGER NOT NULL DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    return conn

def drafting_memory_rules() -> list:
    try:
        with closing(_dm_db()) as conn:
            rows = conn.execute("SELECT id,kind,before_text,after_text,note,enabled FROM drafting_memory ORDER BY id").fetchall()
    except Exception:
        return []
    return [{"id": r[0], "kind": r[1], "before": r[2], "after": r[3], "note": r[4], "enabled": bool(r[5])} for r in rows]

def drafting_memory_instruction() -> str:
    return _dm.prompt_text(drafting_memory_rules())

async def _dm_json(request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="البيانات غير صالحة.") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="البيانات غير صالحة.")
    return body

@app.get("/api/drafting-memory")
def list_drafting_memory():
    return {"rules": drafting_memory_rules(),
            "notice": "تُحفظ عبارات الأسلوب فقط. لا وقائع ولا أسماء ولا أرقام ولا تواريخ، ولا يُعاد تدريب النموذج."}

@app.post("/api/drafting-memory")
async def add_drafting_memory(request: Request):
    body = await _dm_json(request)
    kind = body.get("kind")
    before, after, note = (str(body.get(k, "")).strip() for k in ("before", "after", "note"))
    source_text = str(body.get("source_text", ""))[:200000]
    if kind == "replace":
        if not before or not after or before == after:
            raise HTTPException(status_code=422, detail="اكتب العبارة القديمة والعبارة المعتمدة وهما مختلفتان.")
        note = ""
        a, b = before, after
    elif kind == "style":
        if not note:
            raise HTTPException(status_code=422, detail="اكتب قاعدة الأسلوب.")
        before = after = ""
        a, b = note, ""
    else:
        raise HTTPException(status_code=400, detail="نوع غير معروف.")
    reject, warn = _dm.check_entry(a, b, source_text)
    if reject:
        raise HTTPException(status_code=422, detail="لم تُحفظ: " + " ".join(reject))
    if warn and not body.get("confirm_general"):
        raise HTTPException(status_code=409, detail=" ".join(warn) + " أكد أنها عامة ثم أعد الحفظ.")
    with closing(_dm_db()) as conn, conn:
        cur = conn.execute("INSERT INTO drafting_memory (kind,before_text,after_text,note) VALUES (?,?,?,?)", (kind, before, after, note))
    return {"id": cur.lastrowid, "kind": kind, "before": before, "after": after, "note": note, "enabled": True}

@app.delete("/api/drafting-memory/{rule_id}")
def delete_drafting_memory(rule_id: int):
    with closing(_dm_db()) as conn, conn:
        conn.execute("DELETE FROM drafting_memory WHERE id=?", (rule_id,))
    return {"deleted": rule_id}

@app.post("/api/drafting-memory/{rule_id}/toggle")
async def toggle_drafting_memory(rule_id: int, request: Request):
    body = await _dm_json(request)
    with closing(_dm_db()) as conn, conn:
        conn.execute("UPDATE drafting_memory SET enabled=? WHERE id=?", (1 if body.get("enabled") else 0, rule_id))
    return {"id": rule_id, "enabled": bool(body.get("enabled"))}

@app.post("/api/drafting-memory/apply")
async def apply_drafting_memory(request: Request):
    body = await _dm_json(request)
    text = str(body.get("text", ""))
    if len(text) > 300000:
        raise HTTPException(status_code=413, detail="النص أطول من المسموح.")
    new_text, applied = _dm.apply_rules(text, drafting_memory_rules())
    return {"text": new_text, "applied": applied}

@app.post("/api/drafting-memory/suggest")
async def suggest_drafting_memory(request: Request):
    body = await _dm_json(request)
    good, rejected = _dm.suggest_from_edit(str(body.get("original", ""))[:100000], str(body.get("edited", ""))[:100000],
                                           str(body.get("source_text", ""))[:200000])
    return {"suggestions": good, "rejected_private_or_long": rejected}
