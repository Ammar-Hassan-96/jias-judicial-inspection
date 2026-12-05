# ================= المساعد القضائي الموحد (قراءة واقتراح فقط، محلي) =================
import assistant as _as

_ARTICLE_RE = re.compile(r"(المادة|البند|القرار)\s*(?:رقم)?\s*([0-9٠-٩]+)")
_YEAR_RE = re.compile(r"(20\d{2})")


def _first_article(text: str) -> str:
    """Article/clause label only when it really appears in the quoted chunk."""
    m = _ARTICLE_RE.search(text or "")
    return f"{m.group(1)} {m.group(2)}" if m else ""


def _year_of(text: str):
    m = _YEAR_RE.search(text or "")
    return int(m.group(1)) if m else None


def _validity_warning(question: str, effective_from: str, effective_to: str) -> str:
    """Tie the applicable text to the event date; warn when that cannot be verified."""
    qy = _year_of(question)
    if not qy:
        return ""
    fy, ty = _year_of(effective_from), _year_of(effective_to)
    if fy is None and ty is None:
        return "سريان هذا المرجع غير مسجل؛ تحقق يدويًا من نسخته السارية قبل الاعتماد."
    if fy is not None and qy < fy:
        return f"تاريخ الواقعة ({qy}) يسبق بدء سريان هذا المرجع ({fy})؛ تحقق من النص الساري وقت الواقعة."
    if ty is not None and qy > ty:
        return f"تاريخ الواقعة ({qy}) بعد انتهاء سريان هذا المرجع ({ty})؛ تحقق من النص الساري وقت الواقعة."
    return ""


@app.post("/api/assistant")
async def judicial_assistant(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="بيانات غير صحيحة.") from exc
    question = str(body.get("question", "")).strip()
    ctx = body.get("context") if isinstance(body.get("context"), dict) else {}
    section = str(body.get("section", ""))[:60]
    if not question or len(question) > 1500:
        raise HTTPException(status_code=422, detail="اكتب سؤالًا أو أمرًا (حتى 1500 حرف).")
    if len(json.dumps(ctx, ensure_ascii=False)) > 3_000_000:
        raise HTTPException(status_code=413, detail="سياق الملف أكبر من المسموح.")
    # Case isolation: saved work is only ever searched within the open case.
    case_ref = str(ctx.get("case_ref") or ctx.get("reference_no") or "").strip()[:80]
    intent = _as.detect_intent(question)
    rules = drafting_memory_rules()
    done = _as.answer_command(intent, question, ctx, None, rules)
    if done:
        done.update(intent=intent, section=section, read_only=True)
        return done
    passages = _as.top_passages(question, _as.chunks_from_context(ctx))
    notes = []
    with closing(sqlite3.connect(DB_NAME)) as conn:
        if case_ref:
            rows = conn.execute(
                "SELECT id, category, reference_no, title, content FROM work_items "
                "WHERE reference_no = ? OR title LIKE ? OR content LIKE ? ORDER BY id DESC LIMIT 60",
                (case_ref, f"%{case_ref}%", f"%{case_ref}%")).fetchall()
        else:
            rows = []
            notes.append("لم يُحدد مرجع للملف المفتوح، فلم يُبحث في الأعمال المحفوظة منعًا لخلط القضايا؛ النتائج من الملف المفتوح والمكتبة فقط.")
        lib_rows = conn.execute(
            "SELECT id, doc_type, sub_category, title, content, effective_from, effective_to "
            "FROM reference_docs WHERE is_active=1 AND is_approved=1 ORDER BY id DESC LIMIT 400").fetchall()
    if intent == "search" or not passages:
        blobs = [f"{r[3]} {r[2]} {r[1]} {r[4]}" for r in rows]
        for i, _ in _as.retrieval.rank(blobs, re.sub(r"^(?:ابحث(?: لي)?(?: عن)?)\s*", "", question), k=4):
            r = rows[i]
            passages.append({"source": f"عمل محفوظ لنفس القضية #{r[0]} — {r[3] or r[1]}",
                             "text": (r[4] or "")[:400]})
    # The legal library and approved forms are always searched, alongside the open file.
    lib_chunks = []
    # التقطيع يحترم علامات الصفحات [صفحة N]، ويغطي المرجع كله لا أول صفحاته فقط،
    # حتى يُنسب كل مقطع إلى صفحته (المصدر ورقم الصفحة مع كل معلومة).
    for r in lib_rows:
        content = r[4] or ""
        page_parts = re.split(r"\[صفحة\s*(\d+)\]", content)
        segments = []
        if len(page_parts) > 1:
            segments.append((None, page_parts[0]))
            for idx in range(1, len(page_parts) - 1, 2):
                segments.append((page_parts[idx].strip(), page_parts[idx + 1]))
        else:
            segments.append((None, content))
        for page_no, body in segments:
            blocks = [b.strip() for b in re.split(r"\n\s*\n", body) if len(b.strip()) >= 40]
            if not blocks and body.strip():
                blocks = [body.strip()]
            for block in blocks:
                lib_chunks.append((r, block, page_no))
        if len(lib_chunks) > 1200:
            break
    if lib_chunks:
        for i, _ in _as.retrieval.rank([f"{c[0][3]} {c[1]}" for c in lib_chunks], question, k=3):
            r, chunk, page_no = lib_chunks[i]
            source = f"مكتبة قانونية: {r[3]}"
            if r[1] and r[1] != "مرجع قانوني مودع للمراجعة":
                source += f" — {r[1]}"
            if r[2]:
                source += f" ({r[2]})"
            if page_no:
                source += f" — صفحة {page_no}"
            passage = {"source": source, "text": chunk[:600], "library": True}
            if page_no:
                passage["page"] = page_no
            article = _first_article(chunk) or _first_article(r[3])   # العنوان يحمل رقم المادة غالبًا
            if article:
                passage["article"] = article
            warning = _validity_warning(question, r[5], r[6])
            if warning:
                passage["warning"] = warning
            passages.append(passage)
    if not passages:
        return {"kind": "text", "intent": intent, "section": section, "read_only": True, "sources": [], "notes": notes,
                "answer": "لم أجد في الملف المفتوح ولا في المكتبة القانونية ولا في الأعمال المحفوظة ما يجيب. " + _as.HELP}
    answer, model_note = None, "لم يعمل النموذج المحلي؛ هذه أقرب مقاطع المصدر بلا استنتاج."
    if intent == "ask":
        try:
            ptxt = "\n".join(f"[{i+1}] ({p['source']}) {p['text']}" for i, p in enumerate(passages))
            async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(240.0, connect=5.0), follow_redirects=False) as client:
                raw = await local_ollama_post(client, OLLAMA_CHAT_URL, json={
                    "model": OLLAMA_MODEL, "format": _as.ASK_SCHEMA,
                    "messages": [{"role": "system", "content": _as.ASK_INSTRUCTION},
                                 {"role": "user", "content": "السؤال: " + question + "\nالمقاطع:\n" + ptxt}],
                    "options": {"temperature": 0, "num_ctx": min(NUM_CTX, 8192), "num_predict": 700}})
            content = (raw.get("message", {}).get("content") or "").strip()
            answer = _as.accept_model_answer(json.loads(content) if content else {}, passages)
            model_note = "جواب النموذج المحلي مقبول لأن اقتباساته موجودة حرفيًا في المقاطع." if answer else "رفضت جواب النموذج لأن اقتباساته غير موجودة في المقاطع؛ هذه أقرب مقاطع المصدر."
        except Exception:
            pass
    return {"kind": "answer" if answer else "passages", "intent": intent, "section": section, "read_only": True,
            "answer": (answer["answer"] if answer else "أقرب مقاطع المصدر لسؤالك:"), "quotes": (answer or {}).get("quotes", []),
            "model_note": model_note, "sources": passages, "notes": notes}
