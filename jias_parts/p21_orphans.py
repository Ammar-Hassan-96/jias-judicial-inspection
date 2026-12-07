# -*- coding: utf-8 -*-
"""سجلات يتيمة: صفوف بقيت بعد حذف سجلها الأصلي.

كانت القيود المعلنة في المخطط لا تعمل (PRAGMA foreign_keys كان مغلقًا)، فكل حذف سابق
كان يترك خلفه نصًا مشتقًا أو صورًا أو وحدات خريطة بلا سجل. هذه المسارات تعرض العدد
والمساحة المتوقعة، ولا تحذف شيئًا إلا بضغطة صريحة من المستخدم.
"""

ORPHAN_LINKS = (
    # (جدول الابن، العمود، جدول الأب، عمود الأب، تعبير الحجم بالبايت)
    ("memo_images", "memo_id", "memo_documents", "id", "COALESCE(LENGTH(file_bytes),0)"),
    ("reference_sources", "reference_id", "reference_docs", "id", "COALESCE(LENGTH(file_bytes),0)"),
    ("reference_derived_text", "reference_id", "reference_docs", "id",
     "COALESCE(LENGTH(text),0)+COALESCE(LENGTH(search_text),0)"),
    ("reference_units", "reference_id", "reference_docs", "id", "COALESCE(LENGTH(preview),0)"),
)


def _orphan_where(child, col, parent, pcol) -> str:
    return f"{col} IS NOT NULL AND {col} <> 0 AND {col} NOT IN (SELECT {pcol} FROM {parent})"


def scan_orphans(conn) -> list:
    """عدد الصفوف اليتيمة وحجمها التقديري لكل علاقة أبوة."""
    found = []
    for child, col, parent, pcol, size_expr in ORPHAN_LINKS:
        try:
            where = _orphan_where(child, col, parent, pcol)
            row = conn.execute(
                f"SELECT COUNT(*), COALESCE(SUM({size_expr}),0) FROM {child} WHERE {where}").fetchone()
        except Exception:
            continue          # جدول غير موجود في خزنة قديمة: لا نُفشل الشاشة بسببه
        count, size = int(row[0] or 0), int(row[1] or 0)
        if count:
            found.append({"table": child, "column": col, "parent": parent,
                          "rows": count, "bytes": size})
    return found


def delete_orphans(conn) -> dict:
    """يحذف الصفوف اليتيمة فقط. لا يمسّ أي صف له سجل أصلي."""
    deleted, freed = 0, 0
    for child, col, parent, pcol, size_expr in ORPHAN_LINKS:
        try:
            where = _orphan_where(child, col, parent, pcol)
            size = conn.execute(
                f"SELECT COALESCE(SUM({size_expr}),0) FROM {child} WHERE {where}").fetchone()[0]
            cur = conn.execute(f"DELETE FROM {child} WHERE {where}")
            deleted += int(cur.rowcount or 0)
            freed += int(size or 0)
        except Exception:
            continue
    return {"deleted_rows": deleted, "freed_bytes": freed}


def _deleted_phrase(count: int) -> str:
    """صيغة عربية سليمة للعدد مع الصفة: صف واحد يتيم، صفّان يتيمان، ٥ صفوف يتيمة، ١٢ صفًا يتيمًا."""
    if count == 1:
        return "صف واحد يتيم"
    if count == 2:
        return "صفّان يتيمان"
    if 3 <= count <= 10:
        return f"{count} صفوف يتيمة"
    return f"{count} صفًا يتيمًا"


def _size_phrase(size: int) -> str:
    if size < 1024:
        return f"{size} بايت"
    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024))} كيلوبايت"
    return f"{round(size / (1024 * 1024), 1)} ميجابايت"


def _db_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


@app.get("/api/system/orphans")
def system_orphans():
    """كم صفًا يتيمًا في الخزنة، وكم مساحة يشغل، دون أي حذف."""
    tables = []
    with closing(sqlite3.connect(DB_NAME)) as conn:
        tables = scan_orphans(conn)
    total_rows = sum(item["rows"] for item in tables)
    total_bytes = sum(item["bytes"] for item in tables)
    return {"tables": tables, "total_rows": total_rows, "total_bytes": total_bytes,
            "database_bytes": _db_size(DB_NAME)}


@app.post("/api/system/orphans/clean")
def clean_system_orphans(confirm: bool = Form(False)):
    """تنظيف السجلات اليتيمة — لا يعمل إلا بتأكيد صريح من المستخدم."""
    if not confirm:
        raise HTTPException(status_code=400, detail="التنظيف يحتاج تأكيدًا صريحًا قبل التنفيذ.")
    before = _db_size(DB_NAME)
    with closing(sqlite3.connect(DB_NAME)) as conn, conn:
        result = delete_orphans(conn)
    # VACUUM لا يعمل داخل معاملة؛ لذلك يُنفَّذ على اتصال مستقل بعد الحذف، وهو ما يُعيد المساحة للملف فعلًا.
    try:
        with closing(sqlite3.connect(DB_NAME)) as vacuum_conn:
            vacuum_conn.execute("VACUUM")
    except Exception:
        pass
    after = _db_size(DB_NAME)
    return {"status": "success", "deleted_rows": result["deleted_rows"],
            "freed_bytes": result["freed_bytes"], "database_before": before,
            "database_after": after, "reclaimed_bytes": max(0, before - after),
            "message": (f"حُذف {_deleted_phrase(result['deleted_rows'])} "
                        f"(نحو {_size_phrase(result['freed_bytes'])} من البيانات)."
                        if result["deleted_rows"] else "لا توجد سجلات يتيمة.")}
