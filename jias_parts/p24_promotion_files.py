# ================= ملفات مساحة العمل: الأصل محفوظ داخل الخزنة =================
# البايتات تُحفظ في صف داخل قاعدة الخزنة (مثل reference_sources تمامًا)، لا في مجلد خارجها:
# النسخة الاحتياطية تنسخ قاعدة البيانات وحدها، فملف في مجلد جانبي كان سيضيع منها بلا إنذار.
def _init_promotion_files_table() -> None:
    with closing(sqlite3.connect(DB_NAME)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS promotion_workspace_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workspace_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
                sha256 TEXT NOT NULL,
                byte_size INTEGER NOT NULL,
                file_bytes BLOB NOT NULL,
                kind TEXT NOT NULL DEFAULT 'sheet',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_promotion_files_ws ON promotion_workspace_files(workspace_id)")


def _promotion_file_rows(ws_id: int) -> list:
    with closing(sqlite3.connect(DB_NAME)) as conn:
        return conn.execute(
            "SELECT id, filename, mime_type, sha256, byte_size, kind, created_at "
            "FROM promotion_workspace_files WHERE workspace_id=? ORDER BY id", (int(ws_id),)).fetchall()


def _promotion_file_name(filename: str, kind: str = "sheet") -> str:
    return os.path.basename(str(filename or "").replace("\\", "/")) or ("ملف-" + kind)


def _promotion_file_mime(filename: str) -> str:
    import mimetypes
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"


def _store_promotion_file(cursor, ws_id: int, filename: str, payload: bytes, kind: str = "sheet") -> int:
    """يُدخل الملف في نفس معاملة الحفظ: لا صف بلا ملف ولا ملف بلا صف."""
    name = _promotion_file_name(filename, kind)
    cursor.execute(
        "INSERT INTO promotion_workspace_files "
        "(workspace_id, filename, mime_type, sha256, byte_size, file_bytes, kind) "
        "VALUES (?,?,?,?,?,?,?)",
        (int(ws_id), name, _promotion_file_mime(name), hashlib.sha256(payload).hexdigest(),
         len(payload), sqlite3.Binary(payload), kind))
    return int(cursor.lastrowid)


@app.get("/api/promotions/workspaces/{ws_id}/files")
def list_promotion_files(ws_id: int):
    return {"files": [{"id": r[0], "filename": r[1], "mime_type": r[2], "sha256": r[3],
                       "byte_size": r[4], "kind": r[5], "created_at": str(r[6] or "")}
                      for r in _promotion_file_rows(ws_id)]}


@app.get("/api/promotions/workspaces/{ws_id}/files/{file_id}")
def open_promotion_file(ws_id: int, file_id: int):
    """يفتح الملف المحفوظ: PDF والصور داخل المتصفح، وغيرهما تنزيل بالاسم الأصلي."""
    with closing(sqlite3.connect(DB_NAME)) as conn:
        row = conn.execute(
            "SELECT filename, mime_type, file_bytes FROM promotion_workspace_files "
            "WHERE id=? AND workspace_id=?", (int(file_id), int(ws_id))).fetchone()
    if not row:
        raise HTTPException(404, "الملف غير محفوظ لهذه المساحة.")
    name = _promotion_file_name(row[0], "file")
    mime = row[1] or "application/octet-stream"
    disposition = "inline" if mime == "application/pdf" or mime.startswith("image/") else "attachment"
    headers = {"Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name, safe='')}",
               "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    return StreamingResponse(io.BytesIO(bytes(row[2])), media_type=mime, headers=headers)


@app.post("/api/promotions/workspaces/{ws_id}/files/{file_id}")
async def replace_promotion_file(ws_id: int, file_id: int, file: UploadFile = File(...)):
    """يستبدل بايتات الملف في مكانه. لا تاريخ نسخ: الملف القديم يذهب."""
    payload = await read_upload(file)
    name = _promotion_file_name(file.filename, "file")
    with closing(sqlite3.connect(DB_NAME)) as conn:
        cursor = conn.cursor()
        row = cursor.execute("SELECT audit_log_json FROM promotion_workspaces WHERE id=?", (int(ws_id),)).fetchone()
        if not row:
            raise HTTPException(404, "مساحة العمل غير موجودة.")
        exists = cursor.execute("SELECT filename FROM promotion_workspace_files WHERE id=? AND workspace_id=?",
                                (int(file_id), int(ws_id))).fetchone()
        if not exists:
            raise HTTPException(404, "الملف غير محفوظ لهذه المساحة.")
        audit_log = json.loads(row[0] or "[]")
        append_audit_log(audit_log, "استبدال ملف محفوظ", f"من: {exists[0]} | إلى: {name}")
        cursor.execute(
            "UPDATE promotion_workspace_files SET filename=?, mime_type=?, sha256=?, byte_size=?, file_bytes=? "
            "WHERE id=? AND workspace_id=?",
            (name, _promotion_file_mime(name), hashlib.sha256(payload).hexdigest(), len(payload),
             sqlite3.Binary(payload), int(file_id), int(ws_id)))
        cursor.execute("UPDATE promotion_workspaces SET audit_log_json=? WHERE id=? AND audit_log_json IS ?",
                       (json.dumps(audit_log, ensure_ascii=False), int(ws_id), row[0]))
        if cursor.rowcount != 1:
            conn.close()
            raise HTTPException(409, "تغيّرت مساحة العمل أثناء الاستبدال. أعد فتحها وحاول مرة أخرى.")
        conn.commit()
    return {"status": "success", "filename": name}


@app.delete("/api/promotions/workspaces/{ws_id}/files/{file_id}")
def delete_promotion_file(ws_id: int, file_id: int):
    with closing(sqlite3.connect(DB_NAME)) as conn, conn:
        cursor = conn.execute("DELETE FROM promotion_workspace_files WHERE id=? AND workspace_id=?",
                              (int(file_id), int(ws_id)))
    if cursor.rowcount != 1:
        raise HTTPException(404, "الملف غير موجود.")
    return {"status": "success"}


@app.delete("/api/promotions/workspaces/{ws_id}")
def delete_promotion_workspace(ws_id: int):
    """حذف مساحة عمل بملفاتها في معاملة واحدة. التقرير المعتمد نهائيًا لا يُحذف من هنا."""
    with closing(sqlite3.connect(DB_NAME)) as conn, conn:
        row = conn.execute("SELECT status FROM promotion_workspaces WHERE id=?", (int(ws_id),)).fetchone()
        if not row:
            raise HTTPException(404, "مساحة العمل غير موجودة.")
        if str(row[0] or "") == "معتمد نهائياً":
            raise HTTPException(409, "هذا التقرير معتمد نهائيًا؛ لا يُحذف من هذه الشاشة.")
        conn.execute("DELETE FROM promotion_workspace_files WHERE workspace_id=?", (int(ws_id),))
        conn.execute("DELETE FROM promotion_workspaces WHERE id=?", (int(ws_id),))
    return {"status": "success"}


_init_promotion_files_table()
