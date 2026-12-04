@app.get("/api/templates/list")
async def list_guideline_templates():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, sub_category, title, content, target_doc_type, topic_tags, is_active, is_approved FROM reference_docs WHERE doc_type LIKE '%نموذج استرشادي%' ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()
    
    templates = [{
        "id": r[0],
        "category": r[1],
        "title": r[2],
        "snippet": r[3][:180],
        "target_doc_type": r[4] or r[1],
        "topic_tags": r[5] or "",
        "is_active": bool(r[6]),
        "approved": bool(r[7]),
        "eligible_for_generation": bool(r[6]) and bool(r[7]) and not ie._experimental_reference(r[2], r[3]),
        "experimental": ie._experimental_reference(r[2], r[3]),
        "eligibility_note": ("ملف تدريبي أو تجريبي؛ مستبعد من التوليد" if ie._experimental_reference(r[2], r[3]) else
                             "غير نشط؛ لن يستخدم" if not r[6] else
                             "بانتظار المراجعة والاعتماد البشري" if not r[7] else
                             "اعتماد بشري مسجل؛ راجع ملاءمة النموذج للمحرر")
    } for r in rows]
    return {"templates": templates}

# ================= تقديم الواجهة (ملفات مسموحة فقط) =================
# لا نفتح مجلد المشروع بالكامل: قاعدة البيانات وكود السيرفر يجب ألا يكونا قابلين للتحميل من المتصفح.
# Never expose arbitrary local files (including photos/documents) through a catch-all route.
ALLOWED_STATIC_NAMES = {"index.html", "style.css", "icon-192.png", "icon-512.png", "manifest.webmanifest", "sw.js",
                       "js/toast.js", "js/categories.js", "js/a11y.js", "js/lan-pairing.js", "js/model-controls.js", "js/shared.js"} | {f"js/parts/{n}.js" for n in (
    "s01_vault_health_and_core", "s02_inspections_analysis", "s03_monthly_stats", "s04_promotion_reports", "s05_correspondence", "s06_search_and_saved_work", "s07_legal_and_templates_overview", "s08_legal_library_database", "s09_templates_library")}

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
