# ================= المساعد: البحث في كل أقسام المنظومة، لا في المكتبة وحدها =================
# كان المساعد يبحث في الملف المفتوح والمكتبة القانونية وأعمال القضية نفسها فقط، فكان
# سؤال «إيه اللي في النماذج عن الفحص الفني؟» أو «هات تقرير ترقية فلان» بلا جواب مع أن
# البيانات محفوظة. هذا الجزء يبني مقاطع من كل قسم مع مصدره، ويترك الترتيب للمرتّب نفسه.
import assistant as _as_scope

_SCOPE_MAX_DOCS = 120          # سقف المستندات المفحوصة لكل قسم
_SCOPE_CHUNK = 700             # طول المقطع التقريبي
_SCOPE_K = 3                   # أقصى مقاطع من كل قسم


def _scope_chunks(text: str):
    """تقطيع يحترم علامات الصفحات، ثم الفقرات، ثم حدّ الطول."""
    text = (text or "").strip()
    if not text:
        return []
    parts = re.split(r"\[صفحة\s*(\d+)\]", text)
    segments = []
    if len(parts) > 1:
        segments.append((None, parts[0]))
        for i in range(1, len(parts) - 1, 2):
            segments.append((parts[i].strip(), parts[i + 1]))
    else:
        segments.append((None, text))
    out = []
    for page, body in segments:
        for block in re.split(r"\n\s*\n", body or ""):
            block = block.strip()
            if not block:
                continue
            for start in range(0, len(block), _SCOPE_CHUNK):
                piece = block[start:start + _SCOPE_CHUNK].strip()
                if len(piece) >= 40:
                    out.append((page, piece))
    return out


def _safe_rows(conn, sql, params=()):
    try:
        return conn.execute(sql, params).fetchall()
    except Exception:
        return []


def _scope_documents(conn, case_ref: str):
    """كل مستند قابل للبحث: (القسم، المصدر الظاهر، النص، مرشّح القضية)."""
    docs = []
    # 1) النماذج الاسترشادية: تُخزَّن في المكتبة بنوع يدل على أنها نموذج.
    for r in _safe_rows(conn, "SELECT id, COALESCE(title,''), COALESCE(folder_path,''), COALESCE(content,'') "
                             "FROM reference_docs WHERE is_active=1 AND is_approved=1 AND ("
                             "doc_type LIKE '%نموذج%' OR folder_path LIKE '%نموذج%' OR title LIKE '%نموذج%') "
                             "ORDER BY id DESC LIMIT " + str(_SCOPE_MAX_DOCS)):
        docs.append(("template", f"النماذج الاسترشادية — {r[1] or r[2] or 'نماذج'}", r[1], r[3], ""))
    # 2) الفحوص المحفوظة
    for r in _safe_rows(conn, "SELECT id, COALESCE(reference_no,''), COALESCE(title,''), COALESCE(inspection_type,''), "
                             "COALESCE(payload_json,'') FROM inspection_records ORDER BY id DESC LIMIT " + str(_SCOPE_MAX_DOCS)):
        body = r[4] or ""
        try:
            payload = json.loads(body or "{}")
            body = "\n".join(str(payload.get(k) or "") for k in ("draft_memo", "summary", "notes", "facts", "analysis"))
        except (ValueError, TypeError):
            pass
        docs.append(("inspection", f"فحص محفوظ #{r[0]} — {r[2] or r[3] or 'فحص'}", r[1], body, r[1]))
    # 3) المذكرات
    for r in _safe_rows(conn, "SELECT id, COALESCE(case_ref,''), COALESCE(subject,''), COALESCE(facts,''), "
                             "COALESCE(legal_basis,''), COALESCE(request,'') FROM memo_documents "
                             "ORDER BY id DESC LIMIT " + str(_SCOPE_MAX_DOCS)):
        body = "\n".join(x for x in (r[3], r[4], r[5]) if (x or "").strip())
        docs.append(("memo", f"مذكرة محفوظة #{r[0]} — {r[2] or 'مذكرة'}", r[1], body, r[1]))
    # 4) المكاتبات والطلبات
    for r in _safe_rows(conn, "SELECT id, COALESCE(work_kind,''), COALESCE(party_name,''), COALESCE(ref_no,''), "
                             "COALESCE(subject,''), COALESCE(linked_item,''), COALESCE(goal_or_demands,'') "
                             "FROM correspondence_workspaces ORDER BY id DESC LIMIT " + str(_SCOPE_MAX_DOCS)):
        body = "\n".join(x for x in (r[4], r[6]) if (x or "").strip())
        docs.append(("correspondence", f"{r[1] or 'مكاتبة'} #{r[0]} — {r[2] or ''}".strip(), r[3], body, r[5]))
    # 5) الإحصاءات الشهرية
    for r in _safe_rows(conn, "SELECT id, COALESCE(stat_month,''), COALESCE(branch,''), COALESCE(entity_name,''), "
                             "COALESCE(report_text,''), COALESCE(official_letter,'') FROM monthly_stats_history "
                             "ORDER BY id DESC LIMIT " + str(_SCOPE_MAX_DOCS)):
        body = "\n".join(x for x in (r[4], r[5]) if (x or "").strip())
        docs.append(("stats", f"إحصاء شهري {r[1]} — {r[2]} ({r[3]})", r[1], body, ""))
    # 6) تقارير الترقيات
    for r in _safe_rows(conn, "SELECT id, COALESCE(member_name,''), COALESCE(member_rank,''), "
                             "COALESCE(prosecution_name,''), COALESCE(full_report_draft,''), "
                             "COALESCE(preamble_draft,'') FROM promotion_workspaces ORDER BY id DESC LIMIT "
                             + str(_SCOPE_MAX_DOCS)):
        body = "\n".join(x for x in (r[5], r[4]) if (x or "").strip())
        docs.append(("promotion", f"تقرير ترقية: {r[1]} — {r[2]} ({r[3]})", "", body, ""))
    if case_ref:
        # عزل القضية: القسم المرتبط بقضية لا يظهر إلا لمستنداتها؛ الأقسام غير المرتبطة تبقى.
        keep = []
        for doc in docs:
            if doc[0] in ("inspection", "memo", "correspondence") and doc[4] and case_ref not in doc[4]:
                continue
            keep.append(doc)
        docs = keep
    return docs


_SECTION_NAMES = {"template": "النماذج", "inspection": "الفحوص", "memo": "المذكرات",
                  "correspondence": "المكاتبات", "stats": "الإحصاءات", "promotion": "الترقيات"}


def section_passages(conn, question: str, case_ref: str = "", limit_sections=None):
    """مقاطع من كل الأقسام مرتّبة بالصلة، وكل مقطع يحمل اسم قسمه ومصدره."""
    try:
        docs = _scope_documents(conn, case_ref or "")
    except Exception:
        return []
    pool = []
    for kind, source, _ref, body, _case in docs:
        for page, piece in _scope_chunks(body):
            pool.append((kind, source, page, piece))
    if not pool:
        return []
    scored = _as_scope.retrieval.rank([p[3] for p in pool], question, k=len(pool))
    out, per_section = [], {}
    for idx, _score in scored:
        kind, source, page, piece = pool[idx]
        if per_section.get(kind, 0) >= _SCOPE_K:
            continue
        per_section[kind] = per_section.get(kind, 0) + 1
        label = source + (f" — صفحة {page}" if page else "")
        out.append({"source": label, "text": piece, "section": kind,
                    "section_ar": _SECTION_NAMES.get(kind, kind), "scope": True})
        if limit_sections and len(per_section) > limit_sections:
            break
        if len(out) >= 8:
            break
    return out
