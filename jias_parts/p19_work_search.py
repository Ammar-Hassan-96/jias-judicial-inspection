# -*- coding: utf-8 -*-
"""بحث موحّد في كل أعمال المنظومة المحفوظة.

كان البحث (وقائمة «ملفات العمل المحفوظة» وقائمة «المذكرات المحفوظة») يقرأ جدول
work_items وحده، فكانت الفحوص المحفوظة والمذكرات والمكاتبات وتقارير الترقيات
لا تظهر أبدًا مع أنها محفوظة. هذا الجزء يجمعها من جداولها الحقيقية في نتيجة واحدة،
ويحمّل قبل p12 لأن p12 يلتقط ما لم تلتقطه مسارات /api.
"""
@app.get("/api/search")
def search_work_items(q: str = ""):
    """بحث واحد يقرأ من كل مكان تُحفظ فيه أعمال المنظومة فعليًا.

    كان يقرأ جدول work_items وحده، فكانت المذكرات والمكاتبات وتقارير الترقيات
    والفحوص المحفوظة لا تظهر في البحث ولا في قائمة الملفات المحفوظة، مع أنها موجودة.
    """
    term = (q or "").strip()
    results = []
    conn = sqlite3.connect(DB_NAME)
    try:
        def rows(sql):
            try:
                return conn.execute(sql).fetchall()
            except Exception:
                return []

        def add(source, source_id, category, reference_no, title, branch, content, created_at, delete_url=""):
            results.append({
                "id": f"{source}-{source_id}", "source": source, "source_id": source_id,
                "category": category, "reference_no": reference_no or "", "title": title or "",
                "branch": branch or "", "content": content or "", "created_at": created_at or "",
                "delete_url": delete_url,
            })

        for r in rows("SELECT id, category, reference_no, title, branch, content, created_at "
                      "FROM work_items ORDER BY id DESC LIMIT 500"):
            add("work", r[0], r[1], r[2], r[3], r[4], r[5], r[6], f"/api/items/{r[0]}")
        for r in rows("SELECT id, reference_no, title, inspection_type, analysis_status, draft_ready, "
                      "created_at, payload_json FROM inspection_records ORDER BY id DESC LIMIT 500"):
            body = ""
            try:
                payload = json.loads(r[7] or "{}")
                body = str(payload.get("draft_memo") or payload.get("summary") or payload.get("notes") or "")
            except (ValueError, TypeError):
                body = ""
            add("inspection", r[0], "inspection", r[1], r[2], r[3],
                body or f"حالة التحليل: {r[4] or 'غير محددة'}", r[6],
                f"/api/inspections/records/{r[0]}")
        for r in rows("SELECT id, case_ref, subject, facts, legal_basis, request, created_at "
                      "FROM memo_documents ORDER BY id DESC LIMIT 500"):
            body = "\n".join(part for part in (r[3], r[4], r[5]) if (part or "").strip())
            add("memo", r[0], "memo", r[1], r[2], "", body, r[6], f"/api/memos/{r[0]}")
        for r in rows("SELECT id, work_kind, party_name, ref_no, subject, status, created_at "
                      "FROM correspondence_workspaces ORDER BY id DESC LIMIT 500"):
            add("correspondence", r[0], "correspondence", r[3],
                f"{r[1] or 'مكاتبة'}: {r[4] or ''}", r[2], f"الحالة: {r[5] or ''}", r[6])
        for r in rows("SELECT id, stat_month, branch, entity_name, target_rate, report_text, "
                      "official_letter, created_at FROM monthly_stats_history ORDER BY id DESC LIMIT 500"):
            body = "\n".join(part for part in (r[5], r[6]) if (part or "").strip())
            add("monthly_stats", r[0], "monthly_stats", r[1],
                f"إحصاء شهري: {r[1]} - {r[3] or ''}", r[2],
                body or f"النسبة المستهدفة: {r[4]}%", r[7])
        for r in rows("SELECT id, member_name, member_rank, prosecution_name, period_start, "
                      "period_end, status, created_at FROM promotion_workspaces ORDER BY id DESC LIMIT 500"):
            add("promotion", r[0], "promotion", "", f"تقرير ترقية: {r[1] or ''}", r[3],
                f"الدرجة: {r[2] or ''} | الفترة: {r[4] or ''} إلى {r[5] or ''} | الحالة: {r[6] or ''}", r[7])
    finally:
        conn.close()

    if term:
        needle = term.lower()
        results = [item for item in results if needle in " ".join(
            str(item[key]) for key in ("category", "reference_no", "title", "branch", "content")).lower()]
    results.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return {"query": term, "count": len(results), "results": results}
