@app.get("/api/templates/list")
async def list_guideline_templates():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, sub_category, title, content, target_doc_type, topic_tags, is_active, is_approved, "
        "COALESCE(folder_path,''), COALESCE(import_mode,'') "
        "FROM reference_docs WHERE doc_type LIKE '%نموذج استرشادي%' ORDER BY id ASC")
    rows = cursor.fetchall()
    try:
        derived = {int(d[0]): str(d[1] or "") for d in cursor.execute(
            "SELECT reference_id, text FROM reference_derived_text WHERE status='ready' "
            "AND COALESCE(text,'') <> ''").fetchall()}
        derived_status = {int(d[0]): str(d[1] or "") for d in cursor.execute(
            "SELECT reference_id, status FROM reference_derived_text ORDER BY id").fetchall()}
    except Exception:
        derived = {}
        derived_status = {}
    conn.close()

    templates = []
    for r in rows:
        text = (r[3] or "") or derived.get(int(r[0]), "")
        experimental = ie._experimental_reference(r[2], r[3])
        has_text = bool(text.strip())
        as_is = (r[9] or "") == "as-is"
        templates.append({
            "id": r[0],
            "category": r[1],
            "title": r[2],
            "snippet": text[:180],
            "content_length": len(text),
            "text_source": "stored" if (r[3] or "").strip() else ("derived" if has_text else "none"),
            "derived_status": derived_status.get(int(r[0]), ""),
            "folder_path": r[8] or "",
            "import_mode": r[9] or "",
            "target_doc_type": r[4] or r[1],
            "topic_tags": r[5] or "",
            "is_active": bool(r[6]),
            "approved": bool(r[7]),
            # نموذج بلا نص مقروء لا يصلح للتوليد: كان يظهر «مؤهل» ثم يفشل التوليد بلا سبب مفهوم.
            "eligible_for_generation": bool(r[6]) and bool(r[7]) and not experimental and has_text,
            "experimental": experimental,
            "eligibility_note": ("ملف تدريبي أو تجريبي؛ مستبعد من التوليد" if experimental else
                                 "غير نشط؛ لن يستخدم" if not r[6] else
                                 "لا نص مقروء لهذا النموذج، فلن يُستخدم في التوليد" if not has_text else
                                 "بانتظار الاعتماد" if not r[7] else
                                 ("مستورد كما هو ومعتمد تلقائيًا؛ راجع ملاءمته للمحرر" if as_is else
                                  "اعتماد بشري مسجل؛ راجع ملاءمة النموذج للمحرر"))
        })
    return {"templates": templates}

# ================= تقديم الواجهة (ملفات مسموحة فقط) =================
# لا نفتح مجلد المشروع بالكامل: قاعدة البيانات وكود السيرفر يجب ألا يكونا قابلين للتحميل من المتصفح.
# Never expose arbitrary local files (including photos/documents) through a catch-all route.
# قائمة الملفات الساكنة تُبنى من المجلد نفسه، لا تُكتب باليد: أي ملف واجهة جديد يُخدَم تلقائيًا
# بمجرد وجوده في js/ أو js/parts/، فلا يمكن أن يُنسى ملف جديد ويظهر البرنامج ناقصًا.
_STATIC_ROOT_FILES = {"index.html", "style.css", "icon-192.png", "icon-512.png",
                      "manifest.webmanifest", "sw.js"}
_STATIC_JS_DIRS = ("js", "js/parts")
_STATIC_EXTS = (".js", ".css")

def _build_allowed_static_names() -> set:
    names = set(_STATIC_ROOT_FILES)
    for folder in _STATIC_JS_DIRS:
        base = os.path.join(BASE_DIR, *folder.split("/"))
        if not os.path.isdir(base):
            continue
        for entry in sorted(os.listdir(base)):
            if entry.lower().endswith(_STATIC_EXTS) and os.path.isfile(os.path.join(base, entry)):
                names.add(f"{folder}/{entry}")
    return names

ALLOWED_STATIC_NAMES = _build_allowed_static_names()

@app.get("/")
def serve_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))

# يجب أن يظل هذا المسار في نهاية الملف دائماً (يلتقط ما لم تلتقطه مسارات /api)
@app.get("/{file_path:path}")
def serve_static(file_path: str):
    if file_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="غير موجود")
    if file_path.startswith("fonts/") and file_path.count("/") == 1 and file_path.rsplit(".", 1)[-1] in ("woff", "woff2", "css", "txt"):
        pass   # local fonts only (no internet): one flat folder, fixed file types
    elif file_path not in ALLOWED_STATIC_NAMES:
        raise HTTPException(status_code=404, detail="غير موجود")
    full = os.path.join(BASE_DIR, file_path)
    if not os.path.isfile(full):
        raise HTTPException(status_code=404, detail="غير موجود")
    return FileResponse(full)
