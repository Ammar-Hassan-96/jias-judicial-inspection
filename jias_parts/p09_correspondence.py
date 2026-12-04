@app.post("/api/promotions/workspaces/{ws_id}/export-word")
def export_promotion_word(ws_id: int, final_report_text: str = Form(...),
                          report_revision: str = Form("")):
    with closing(sqlite3.connect(DB_NAME)) as conn:
        ws = _promotion_workspace_row(ws_id, conn)
    if ws["status"] == "معتمد نهائياً":
        final_report_text = ws["full_report_draft"] or ""
    else:
        _promotion_cases_ready(ws)
        if not report_revision or report_revision != _promotion_saved_revision(ws):
            raise HTTPException(409, "أعد إعداد مشروع التقرير أو افتح نسخته الحالية قبل التصدير.")
        final_report_text = _PROMOTION_DRAFT_NOTICE + "\n\n" + final_report_text.strip().removeprefix(
            _PROMOTION_DRAFT_NOTICE).strip()

    doc = docx.Document()
    p_title = doc.add_heading(f"تقرير الترقية السنوي - {ws['member_name']}", level=1)
    p_title.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    for line in final_report_text.split("\n"):
        p = doc.add_paragraph(line)
        p.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    # إرفاق ملحق سجل المصادر والتعديلات والاعتمادات في نهاية ملف Word
    doc.add_page_break()
    h_audit = doc.add_heading("ملحق: سجل المصادر والإحالات والتعديلات والاعتمادات", level=2)
    h_audit.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT

    sheets = json.loads(ws["sheets_data_json"] or "[]")
    if sheets:
        doc.add_heading("مصادر بيانات الكشوف", level=3)
        for sheet in sheets:
            doc.add_paragraph(f"• {sheet.get('field')}: {sheet.get('value')} — [المصدر: {sheet.get('sources')}]")

    observations = json.loads(ws["observations_json"] or "[]")
    approved = [observation for observation in observations if observation.get("status") == "approved"]
    if approved:
        doc.add_heading("إحالات المآخذ التي راجعها المستخدم", level=3)
        for observation in approved:
            doc.add_paragraph(
                f"• القضية ({observation.get('case_number')}): {observation.get('fact_and_source')}")

    logs = json.loads(ws["audit_log_json"] or "[]")
    if logs:
        doc.add_heading("سجل الإجراءات والتعديلات والاعتمادات", level=3)
        for log in logs:
            doc.add_paragraph(f"• [{log.get('timestamp')}] {log.get('action')}: {log.get('details')}")

    make_doc_rtl(doc)
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": "attachment; filename=annual_promotion_report.docx"}
    )

# ================= مسارات قسم المكاتبات والطلبات =================
def _ensure_correspondence_outgoing_columns(conn):
    """رقم الصادر وتاريخ الإصدار: عمودان لازمان لأي مكاتبة رسمية. يُضافان لقواعد موجودة بأمان."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(correspondence_workspaces)").fetchall()}
    for name, ddl in (("out_no", "ALTER TABLE correspondence_workspaces ADD COLUMN out_no TEXT DEFAULT ''"),
                      ("out_date", "ALTER TABLE correspondence_workspaces ADD COLUMN out_date TEXT DEFAULT ''")):
        if name not in cols:
            conn.execute(ddl)
    conn.commit()


def init_correspondence_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS correspondence_workspaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            work_kind TEXT NOT NULL,            -- 'مكاتبة' أو 'طلب'
            party_name TEXT NOT NULL,           -- الجهة المخاطبة (للمكاتبة) أو اسم مقدم الطلب وصفته (للطلب)
            sub_entity TEXT DEFAULT '',         -- الجهة التابع لها مقدم الطلب أو نوع المكاتبة
            ref_no TEXT DEFAULT '',             -- رقم المكاتبة الواردة أو رقم قيد الطلب
            ref_date TEXT DEFAULT '',           -- التاريخ
            subject TEXT NOT NULL,              -- الموضوع
            linked_item TEXT DEFAULT '',        -- القضية أو الفحص أو التقرير المرتبط
            goal_or_demands TEXT DEFAULT '',    -- المطلوب تحقيقه أو طلبات مقدم الطلب
            template_id INTEGER DEFAULT 0,
            extracted_data_json TEXT DEFAULT '[]',
            conflicts_json TEXT DEFAULT '[]',
            analysis_json TEXT DEFAULT '{}',
            chosen_action TEXT DEFAULT '',
            draft_text TEXT DEFAULT '',
            audit_log_json TEXT DEFAULT '[]',
            status TEXT DEFAULT 'قيد الإعداد',
            out_no TEXT DEFAULT '',
            out_date TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    _ensure_correspondence_outgoing_columns(conn)
    conn.commit()
    conn.close()

init_correspondence_db()

@app.get("/api/correspondence/workspaces")
def list_correspondence_workspaces(q: str = "", work_kind: str = "", status: str = ""):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    query = "SELECT id, work_kind, party_name, sub_entity, ref_no, ref_date, subject, linked_item, status, created_at FROM correspondence_workspaces WHERE 1=1"
    params = []
    if q.strip():
        like_q = f"%{q.strip()}%"
        query += " AND (party_name LIKE ? OR subject LIKE ? OR ref_no LIKE ? OR ref_date LIKE ? OR linked_item LIKE ?)"
        params.extend([like_q, like_q, like_q, like_q, like_q])
    if work_kind.strip():
        query += " AND work_kind = ?"
        params.append(work_kind.strip())
    if status.strip():
        query += " AND status = ?"
        params.append(status.strip())
    query += " ORDER BY id DESC"
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return {
        "items": [
            {
                "id": r[0], "work_kind": r[1], "party_name": r[2], "sub_entity": r[3],
                "ref_no": r[4], "ref_date": r[5], "subject": r[6], "linked_item": r[7],
                "status": r[8], "created_at": r[9]
            } for r in rows
        ]
    }

@app.get("/api/correspondence/workspaces/{ws_id}")
def get_correspondence_workspace(ws_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM correspondence_workspaces WHERE id=?", (ws_id,))
    r = cursor.fetchone()
    cols = [d[0] for d in cursor.description]
    row = dict(zip(cols, r)) if r else {}
    conn.close()
    if not r:
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")
    return {
        "id": r[0], "work_kind": r[1], "party_name": r[2], "sub_entity": r[3],
        "ref_no": r[4], "ref_date": r[5], "subject": r[6], "linked_item": r[7],
        "goal_or_demands": r[8], "template_id": r[9],
        "extracted_data": json.loads(r[10] or "[]"),
        "conflicts": json.loads(r[11] or "[]"),
        "analysis": json.loads(r[12] or "{}"),
        "chosen_action": r[13] or "",
        "draft_text": r[14] or "",
        "audit_log": json.loads(r[15] or "[]"),
        "status": r[16],
        "out_no": row.get("out_no", "") or "",
        "out_date": row.get("out_date", "") or ""
    }

@app.post("/api/correspondence/workspaces")
def save_correspondence_base(
    ws_id: int = Form(0),
    work_kind: str = Form(...),
    party_name: str = Form(...),
    sub_entity: str = Form(""),
    ref_no: str = Form(""),
    ref_date: str = Form(""),
    out_no: str = Form(""),
    out_date: str = Form(""),
    subject: str = Form(...),
    linked_item: str = Form(""),
    goal_or_demands: str = Form(""),
    template_id: int = Form(0)
):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    if ws_id > 0:
        cursor.execute("SELECT audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
        row = cursor.fetchone()
        logs = json.loads(row[0] or "[]") if row else []
        append_audit_log(logs, f"تحديث بيانات ({work_kind})", f"الموضوع: {subject} | الطرف/الجهة: {party_name}")
        cursor.execute("""
            UPDATE correspondence_workspaces
            SET party_name=?, sub_entity=?, ref_no=?, ref_date=?, out_no=?, out_date=?, subject=?, linked_item=?, goal_or_demands=?, template_id=?, audit_log_json=?
            WHERE id=?
        """, (party_name, sub_entity, ref_no, ref_date, out_no, out_date, subject, linked_item, goal_or_demands, template_id, json.dumps(logs, ensure_ascii=False), ws_id))
    else:
        logs = append_audit_log([], f"إنشاء مساحة عمل ({work_kind})", f"الموضوع: {subject} | الطرف/الجهة: {party_name}")
        cursor.execute("""
            INSERT INTO correspondence_workspaces
            (work_kind, party_name, sub_entity, ref_no, ref_date, out_no, out_date, subject, linked_item, goal_or_demands, template_id, audit_log_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (work_kind, party_name, sub_entity, ref_no, ref_date, out_no, out_date, subject, linked_item, goal_or_demands, template_id, json.dumps(logs, ensure_ascii=False)))
        ws_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return {"status": "success", "workspace_id": ws_id}

# اقتراح النموذج الأقرب للمكاتبة مع بيان السبب
@app.post("/api/correspondence/suggest-template")
async def suggest_correspondence_template(subject: str = Form(...), target_entity: str = Form(""), letter_type: str = Form("")):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, title, content FROM reference_docs WHERE doc_type LIKE '%نموذج استرشادي%' AND is_active=1 AND is_approved=1 AND (sub_category LIKE '%مكاتبات%' OR sub_category LIKE '%طلبات%' OR target_doc_type LIKE '%مكاتبة%')")
    models = [row for row in cursor.fetchall()
              if not ie._experimental_reference(row[1], row[2])]
    conn.close()

    if not models:
        return {"suggested_id": 0, "reason": "لم تُرفع نماذج مكاتبات مخصصة بعد؛ سيعتمد النظام القالب العام للمكاتبات القضائية والإدارية."}

    models_list_text = "\n".join([f"- ID={m[0]} | العنوان: {m[1]} | مقتطف: {m[2][:400]}" for m in models])
    prompt = f"""اختر النموذج الاسترشادي الأقرب للمكاتبة التالية:
الجهة المخاطبة: {target_entity} | نوع المكاتبة: {letter_type} | الموضوع: {subject}

النماذج المتاحة:
{models_list_text}

أخرج JSON فقط:
{{"suggested_id": 0, "reason": "بيان سبب اختيار هذا النموذج وملاءمته لموضوع المكاتبة والجهة المخاطبة"}}"""

    async with httpx.AsyncClient(trust_env=False, timeout=90.0) as client:
        res = await local_ollama_post(client,
            OLLAMA_CHAT_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.1, "num_ctx": NUM_CTX}
            }
        )
        return parse_llm_json(res.json()["message"]["content"])

# إيداع وتفريغ المستندات (للمكاتبات والطلبات) مع ربط المصادر وكشف التعارضات
@app.post("/api/correspondence/workspaces/{ws_id}/extract-documents")
async def extract_correspondence_documents(ws_id: int, files: list[UploadFile] = File(...),
                                           reviewed_texts_json: str = Form(""),
                                           review_confirmed: bool = Form(False)):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT work_kind, party_name, subject, goal_or_demands, audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    if not ws:
        conn.close()
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")

    reviewed_texts = _reviewed_upload_texts(files, reviewed_texts_json, review_confirmed)
    docs_texts = []
    for idx, f in enumerate(files, start=1):
        b = await read_upload(f)
        txt = (reviewed_texts[idx-1] if reviewed_texts is not None
               else await extract_text_with_ocr_async(b, f.filename))
        docs_texts.append(f"=== مستند ({idx}): {f.filename} ===\n{txt}")

    combined_text = "\n\n".join(docs_texts)
    logs = json.loads(ws[4] or "[]")
    append_audit_log(logs, "إيداع وتفريغ المستندات", f"تم إيداع ({len(files)}) مستند: {', '.join([f.filename for f in files])}")

    extra_req_instructions = (
        "استخلص بدقة: بيانات مقدم الطلب وصفته، الوقائع التي يستند إليها، الأسباب المؤيدة لطلبه، المستندات المقدمة، الطلبات الختامية، والقرارات أو الإجراءات السابقة."
        if ws[0] == "طلب" else
        "استخلص كافة البيانات والوقائع والأرقام والتواريخ اللازمة لإعداد المكاتبة."
    )

    prompt = f"""قم بتفريغ المستندات المودعة في مساحة عمل ({ws[0]}) حول الموضوع: ({ws[2]}).
{extra_req_instructions}
قواعد صارمة:
1. سجل كل بيان مرة واحدة في unified_records، واربطه باسم المستند ورقم الصفحة/الورقة في حقل sources.
2. إذا تعارضت البيانات أو نقصت أو تعذرت قراءة جزء، أعرضها في conflicts دون ترجيح أو استكمال غير مستند للأوراق.

أخرج JSON فقط:
{{
  "unified_records": [
    {{"field": "اسم البيان", "value": "القيمة المستخلصة", "sources": "اسم المستند ورقم الصفحة"}}
  ],
  "conflicts": [
    {{"issue": "بيان ناقص أو متعارض أو غير مقروء", "details": "التفاصيل والمصادر للمراجعة"}}
  ],
  "raw_combined_summary": "ملخص منظم لمحتوى الأوراق المودعة"
}}

المستندات:
{combined_text[:16000]}"""

    async with httpx.AsyncClient(trust_env=False, timeout=180.0) as client:
        res = await local_ollama_post(client,
            OLLAMA_CHAT_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.1, "num_ctx": NUM_CTX}
            }
        )
        parsed = parse_llm_json(res.json()["message"]["content"])

    records = parsed.get("unified_records", [])
    conflicts = parsed.get("conflicts", [])
    analysis_obj = {"raw_combined_summary": parsed.get("raw_combined_summary", "")}

    cursor.execute("""
        UPDATE correspondence_workspaces
        SET extracted_data_json=?, conflicts_json=?, analysis_json=?, audit_log_json=?
        WHERE id=?
    """, (json.dumps(records, ensure_ascii=False), json.dumps(conflicts, ensure_ascii=False), json.dumps(analysis_obj, ensure_ascii=False), json.dumps(logs, ensure_ascii=False), ws_id))
    conn.commit()
    conn.close()
    return {"unified_records": records, "conflicts": conflicts}

# المسار الأول - خطوة 3: تحليل الغرض من المكاتبة واستخلاص عناصر التحرير
@app.post("/api/correspondence/workspaces/{ws_id}/analyze-letter-purpose")
async def analyze_letter_purpose(ws_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT party_name, sub_entity, ref_no, subject, goal_or_demands, extracted_data_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    conn.close()
    if not ws:
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")

    prompt = f"""حلل موضوع المكاتبة والمستندات المرتبطة بها وحدد العناصر اللازمة لتحريرها بدقة:
- الجهة المخاطبة: {ws[0]}
- نوع المكاتبة: {ws[1]}
- رقم وتاريخ المكاتبة الواردة/السابقة: {ws[2]}
- الموضوع: {ws[3]}
- المطلوب تحقيقه: {ws[4]}
- البيانات المستخلصة من المستندات: {ws[5]}

حسب نوع المكاتبة ({ws[1]}):
- إن كانت طلب بيانات: حدد بدقة البيانات المطلوب موافاة الجهة بها.
- إن كانت استعجال رد: استخرج تاريخ المكاتبة السابقة وموضوعها وما لم يرد بشأنه إفادة.
- إن كانت رداً على مكاتبة واردة: استخلص مضمونها والنقاط المطلوب الإجابة عنها.
- إن كانت إخطاراً بقرار أو نتيجة: حدد منطوق القرار أو النتيجة الواجب إبلاغها وفق المستند المعتمد.

اكتب العناصر في نقاط واضحة ومباشرة ليراجعها المستخدم قبل صياغة المكاتبة."""

    async with httpx.AsyncClient(trust_env=False, timeout=120.0) as client:
        res = await local_ollama_post(client,
            OLLAMA_CHAT_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": 0.1, "num_ctx": NUM_CTX}
            }
        )
        return {"purpose_elements": res.json()["message"]["content"].strip()}

# المسار الأول - خطوة 4: إعداد مشروع المكاتبة
@app.post("/api/correspondence/workspaces/{ws_id}/generate-letter-draft")
async def generate_correspondence_letter_draft(
    ws_id: int,
    purpose_elements: str = Form(...),
    custom_instructions: str = Form("")
):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT party_name, sub_entity, ref_no, subject, linked_item, extracted_data_json, template_id, audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    if not ws:
        conn.close()
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")

    template_text = ""
    if ws[6]:
        try:
            t = _require_usable_template(conn, ws[6])
            template_text = f"نموذج استرشادي مودع للمراجعة ({t[1]}):\n{t[2][:2500]}"
        except HTTPException:
            conn.close()
            raise

    logs = json.loads(ws[7] or "[]")
    append_audit_log(logs, "إعداد مشروع المكاتبة", "تم توليد مسودة المكاتبة وفق العناصر المعتمدة والنموذج الاسترشادي.")

    prompt = f"""صغ مشروع مكاتبة رسمية قضائية/إدارية متكاملة بالمعطيات التالية:
- الجهة المخاطبة: {ws[0]}
- نوع المكاتبة: {ws[1]}
- المرجع الوارد/السابق: {ws[2]}
- الموضوع: {ws[3]}
- الملف المرتبط: {ws[4]}
- البيانات المستندة للأوراق: {ws[5]}
- العناصر المعتمدة للتحرير: {purpose_elements}
- تعليمات إضافية: {custom_instructions}

{template_text}

ضوابط الصياغة:
- مراعاة الصفة الرسمية للجهة المخاطبة، ووضوح المطلوب، والإشارة للمكاتبات السابقة، وعدم تضمين أي وقائع أو قرارات غير ثابتة بالمستندات، وعدم نقل وقائع من نماذج أخرى."""

    async with httpx.AsyncClient(trust_env=False, timeout=180.0) as client:
        res = await local_ollama_post(client,
            OLLAMA_CHAT_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": 0.2, "num_ctx": NUM_CTX}
            }
        )
        draft = res.json()["message"]["content"].strip()

    cursor.execute("UPDATE correspondence_workspaces SET draft_text=?, status='يحتاج مراجعة', audit_log_json=? WHERE id=?",
                   (draft, json.dumps(logs, ensure_ascii=False), ws_id))
    conn.commit()
    conn.close()
    return {"draft_text": draft}

# المسار الثاني - خطوة 3 و 4: فحص الطلب وتحليل أسانيده في ضوء المكتبة القانونية
@app.post("/api/correspondence/workspaces/{ws_id}/examine-request")
async def examine_correspondence_request(ws_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT party_name, sub_entity, ref_date, ref_no, subject, goal_or_demands, extracted_data_json, audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    if not ws:
        conn.close()
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")

    smart_ctx = retrieve_smart_context(conn, f"{ws[4]} {ws[5]} {ws[6]}", "فحص طلب", ws[2] or "")
    legal_context = smart_ctx["legal_basis"]
    logs = json.loads(ws[7] or "[]")
    append_audit_log(logs, "فحص الطلب وتحليل أسانيده", "تم فحص عناصر الطلب ومطابقتها بالمستندات والمكتبة القانونية.")

    prompt = f"""أنت عضو تفتيش قضائي تفحص الطلب المقدم وتُعد ملخص الفحص الأولي دون افتراض اختصاص أو استحقاق تلقائي:
- مقدم الطلب وصفته: {ws[0]} (الجهة: {ws[1]})
- التاريخ ورقم القيد: {ws[2]} | {ws[3]}
- موضوع الطلب: {ws[4]}
- المطلوب: {ws[5]}
- البيانات المستخلصة من الأوراق: {ws[6]}

المراجع السارية المحفوظة في المكتبة القانونية:
{legal_context}

أخرج نتيجة الفحص بصيغة JSON فقط:
{{
  "request_nature": "تحديد طبيعة الطلب وهل يمكن إعداد مشروع رد بشأنه الآن أم يستلزم استيفاء بيانات/مستندات سابقة",
  "facts_vs_claims": "تمييز الوقائع الثابتة بالمستندات ومصادرها عن أقوال مقدم الطلب المرسلة",
  "legal_basis": "التعليمات واللوائح والقرارات المنطبقة من المكتبة القانونية مع مراعاة سريانها الزمني",
  "preliminary_summary": "ملخص نتيجة الفحص الأولي: عناصر الطلب، ما ثبت بشأنها، أوجه النقص/التعارض، والمسائل التي تتطلب تقديراً أو قراراً من المستخدم",
  "suggested_actions_text": "بيان الإجراءات الممكنة والمقترحة بحسب ما أسفرت عنه الأوراق دون اتخاذ قرار نهائي"
}}"""

    async with httpx.AsyncClient(trust_env=False, timeout=180.0) as client:
        res = await local_ollama_post(client,
            OLLAMA_CHAT_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.1, "num_ctx": NUM_CTX}
            }
        )
        exam = parse_llm_json(res.json()["message"]["content"])

    cursor.execute("UPDATE correspondence_workspaces SET analysis_json=?, audit_log_json=? WHERE id=?",
                   (json.dumps(exam, ensure_ascii=False), json.dumps(logs, ensure_ascii=False), ws_id))
    conn.commit()
    conn.close()
    return exam

# المسار الثاني - خطوة 6: إعداد مشروع الرد أو المذكرة بشأن الطلب
@app.post("/api/correspondence/workspaces/{ws_id}/generate-request-draft")
async def generate_correspondence_request_draft(
    ws_id: int,
    chosen_action: str = Form(...),
    template_id: int = Form(0),
    user_decision_notes: str = Form("")
):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT party_name, sub_entity, ref_date, ref_no, subject, goal_or_demands, extracted_data_json, analysis_json, audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    if not ws:
        conn.close()
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")

    template_text = ""
    if template_id:
        try:
            t = _require_usable_template(conn, template_id)
            template_text = f"نموذج استرشادي مودع للمراجعة ({t[1]}):\n{t[2][:2500]}"
        except HTTPException:
            conn.close()
            raise

    logs = json.loads(ws[8] or "[]")
    append_audit_log(logs, "إعداد مشروع الرد أو المذكرة", f"الإجراء المحدد: {chosen_action}")

    prompt = f"""أعد ({chosen_action}) بشأن الطلب التالي وفق الصياغة القضائية/الإدارية المعتمدة:
- مقدم الطلب وصفته: {ws[0]} ({ws[1]})
- التاريخ والقيد: {ws[2]} | {ws[3]}
- موضوع الطلب: {ws[4]}
- طلبات مقدم الطلب: {ws[5]}
- البيانات المستخلصة من المستندات: {ws[6]}
- نتيجة الفحص والأسانيد: {ws[7]}
- توجيه المستخدم والنتيجة المعتمدة: {user_decision_notes}

{template_text}

راعِ في الصياغة: بيان موضوع الطلب، عرض الوقائع الثابتة، إيراد المستندات والقرارات والأساس القانوني، معالجة جميع عناصر الطلب، وتحديد الإجراء أو النتيجة المعتمدة من المستخدم بدقة."""

    async with httpx.AsyncClient(trust_env=False, timeout=180.0) as client:
        res = await local_ollama_post(client,
            OLLAMA_CHAT_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": 0.2, "num_ctx": NUM_CTX}
            }
        )
        draft = res.json()["message"]["content"].strip()

    cursor.execute("""
        UPDATE correspondence_workspaces
        SET chosen_action=?, template_id=?, draft_text=?, status='يحتاج مراجعة', audit_log_json=?
        WHERE id=?
    """, (chosen_action, template_id, draft, json.dumps(logs, ensure_ascii=False), ws_id))
    conn.commit()
    conn.close()
    return {"draft_text": draft}

# الاعتماد النهائي والحفظ في المنظومة + التصدير بصيغة Word
@app.post("/api/correspondence/workspaces/{ws_id}/finalize")
def finalize_correspondence_item(ws_id: int, final_text: str = Form(...)):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT work_kind, party_name, ref_no, ref_date, subject, audit_log_json FROM correspondence_workspaces WHERE id=?", (ws_id,))
    ws = cursor.fetchone()
    if not ws:
        conn.close()
        raise HTTPException(status_code=404, detail="مساحة العمل غير موجودة.")

    logs = json.loads(ws[5] or "[]")
    append_audit_log(logs, f"الاعتماد النهائي ({ws[0]})", f"تم اعتماد {ws[0]} نهائياً وحفظها في السجل.")

    cursor.execute("UPDATE correspondence_workspaces SET draft_text=?, status='معتمد نهائياً', audit_log_json=? WHERE id=?",
                   (final_text, json.dumps(logs, ensure_ascii=False), ws_id))

    cursor.execute("""
        INSERT INTO work_items (category, reference_no, title, branch, content)
        VALUES (?, ?, ?, ?, ?)
    """, (ws[0], f"{ws[2]} {ws[3]}".strip(), f"{ws[0]}: {ws[4]} - ({ws[1]})", ws[0], final_text))

    conn.commit()
    conn.close()
    return {"status": "success", "message": f"تم اعتماد ({ws[0]}) وحفظها مع المستندات وسجل المراجعة في المنظومة بنجاح."}

