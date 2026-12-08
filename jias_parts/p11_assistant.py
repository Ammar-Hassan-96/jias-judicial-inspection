# ================= المساعد القضائي الموحد (قراءة واقتراح فقط، محلي) =================
import assistant as _as
import article_lookup
import reference_quality

_ERR_LOG.setLevel(_logging.WARNING)   # حالة المحرك تُسجَّل أيضًا، لا الأخطاء وحدها

_ARTICLE_RE = re.compile(r"(المادة|البند|القرار)\s*(?:رقم)?\s*([0-9٠-٩]+)")
_YEAR_RE = re.compile(r"(20\d{2})")

MAX_CHUNKS_PER_DOC = 200     # مستند ضخم لا يحتكر كل المقاطع ولا يختفي منها
MAX_DOCS_IN_POOL = 60        # المستندات التي تُقطَّع للبحث الموضوعي (الأقرب لسؤال المستخدم)
MAX_ARTICLE_DOCS = 60        # مراجع تُفحص عند السؤال عن مادة بعينها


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


def _library_source(r, page_no=None) -> str:
    source = f"مكتبة قانونية: {r[3]}"
    if r[1] and r[1] != "مرجع قانوني مودع للمراجعة":
        source += f" — {r[1]}"
    if r[2]:
        source += f" ({r[2]})"
    if page_no:
        source += f" — صفحة {page_no}"
    return source


def _library_passage(r, text: str, page_no, question: str, label: str = "") -> dict:
    passage = {"source": _library_source(r, page_no), "text": text[:900], "library": True}
    if page_no:
        passage["page"] = page_no
    article = label or _first_article(text) or _first_article(r[3])
    if article:
        passage["article"] = article
    warning = _validity_warning(question, r[5], r[6])
    if warning:
        passage["warning"] = warning
    return passage


_DOC_COLUMNS = ("SELECT id, doc_type, sub_category, title, content, effective_from, effective_to, "
                "COALESCE(search_blob,'') FROM reference_docs ")


def _derived_texts(conn) -> dict:
    """نص مشتق جاهز للسجلات المستوردة كما هي: الملف الأصلي هو المرجع، ونصه للقراءة والبحث."""
    out = {}
    try:
        rows = conn.execute(
            "SELECT reference_id, text FROM reference_derived_text "
            "WHERE status='ready' AND COALESCE(text,'') <> '' ORDER BY id").fetchall()
    except Exception:
        return out
    for reference_id, text in rows:
        key = int(reference_id)
        out[key] = (out.get(key, "") + "\n" + str(text or "")).strip()
    return out


def _with_derived_text(rows, derived):
    """يضع النص المشتق مكان النص الفارغ فقط؛ السجل الذي له نص محفوظ لا يُمس."""
    if not derived:
        return rows
    out = []
    for r in rows:
        if not str(r[4] or "").strip():
            text = derived.get(int(r[0]))
            if text:
                r = tuple(r)
                r = r[:4] + (text,) + r[5:]
        out.append(r)
    return out


def _docs_with_article(conn, number: str):
    """المراجع المعتمدة التي تحمل نص المادة المطلوبة برقمها (فحص في قاعدة البيانات لا في الترتيب)."""
    n = str(number)
    forms = [f"%مادة ({n})%", f"%مادة({n})%", f"%مادة {n}%", f"%مادة رقم {n}%",
             f"%المادة ({n})%", f"%المادة {n}%", f"%المادة رقم {n}%", f"%مادة ({n} %"]
    where = " OR ".join(["content LIKE ?"] * len(forms))
    base = (_DOC_COLUMNS + "WHERE is_active=1 AND is_approved=1 AND "
            + reference_quality.sql_not_citable())
    rows = conn.execute(base + " AND (" + where + ") ORDER BY id DESC LIMIT "
                       + str(MAX_ARTICLE_DOCS), forms).fetchall()
    # السجلات المستوردة كما هي نصها في الجدول المشتق، فتُفحص بنفس صيغ رقم المادة.
    try:
        derived_ids = [int(x[0]) for x in conn.execute(
            "SELECT DISTINCT reference_id FROM reference_derived_text WHERE status='ready' AND ("
            + " OR ".join(["text LIKE ?"] * len(forms)) + ")", forms).fetchall()]
    except Exception:
        derived_ids = []
    if derived_ids:
        known = {int(r[0]) for r in rows}
        marks = ", ".join("?" for _ in derived_ids)
        extra_rows = conn.execute(base + f" AND id IN ({marks}) ORDER BY id DESC LIMIT "
                                  + str(MAX_ARTICLE_DOCS), derived_ids).fetchall()
        rows = rows + [r for r in extra_rows if int(r[0]) not in known]
    return _with_derived_text(rows, _derived_texts(conn))


def _doc_chunks(r):
    """تقطيع مستند واحد يحترم علامات الصفحات، بحدّ أقصى لكل مستند."""
    content = r[4] or ""
    page_parts = re.split(r"\[صفحة\s*(\d+)\]", content)
    segments = []
    if len(page_parts) > 1:
        segments.append((None, page_parts[0]))
        for idx in range(1, len(page_parts) - 1, 2):
            segments.append((page_parts[idx].strip(), page_parts[idx + 1]))
    else:
        segments.append((None, content))
    out = []
    for page_no, body in segments:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", body) if len(b.strip()) >= 40]
        if not blocks and body.strip():
            blocks = [body.strip()]
        for block in blocks:
            out.append((page_no, block))
            if len(out) >= MAX_CHUNKS_PER_DOC:
                return out
    return out


def _relevant_docs(rows, question: str):
    """أقرب المستندات لسؤال موضوعي (بحث عادي): بالكلمات المشتركة في نص البحث الموحّد."""
    if len(rows) <= MAX_DOCS_IN_POOL:
        return rows
    words = [t for t in _as.retrieval.tokens(question) if not t.isdigit()]
    if not words:
        return rows[:MAX_DOCS_IN_POOL]
    scored = []
    for index, r in enumerate(rows):
        blob = r[7] or r[3] or ""
        scored.append((sum(1 for w in words if w in blob), -index, index))
    scored.sort(reverse=True)
    return [rows[i] for _, _, i in scored[:MAX_DOCS_IN_POOL]]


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
            notes.append("مفيش ملف قضية محدد، فمش ببحث في الأعمال المحفوظة منعًا لخلط القضايا. "
                         "اختار الملف من القائمة فوق، أو شغّل الفحص الأول.")
        lib_rows = conn.execute(
            "SELECT id, doc_type, sub_category, title, content, effective_from, effective_to, "
            "COALESCE(search_blob,'') FROM reference_docs WHERE is_active=1 AND is_approved=1 AND "
            + reference_quality.sql_not_citable() + " ORDER BY id DESC LIMIT 400").fetchall()
        lib_rows = _with_derived_text(lib_rows, _derived_texts(conn))
        # ملف لم ينته قراءة نصه بعد لا يدخل البحث. كان ذلك يحدث في صمت فيظن المستخدم أن الملف غير موجود؛
        # يُقال الآن صراحةً، والبطاقة نفسها تعرض حالة القراءة.
        try:
            _reading = conn.execute(
                "SELECT COUNT(*) FROM reference_derived_text WHERE status IN ('pending','retry')").fetchone()
        except Exception:
            _reading = None
        if _reading and int(_reading[0] or 0):
            notes.append(f"{int(_reading[0])} ملف في المكتبة قيد قراءة نصه الآن، فلم يدخل هذا البحث؛ "
                         "سيظهر في الأجوبة بعد انتهاء قراءته.")
        # السؤال عن مادة بعينها: نص المادة نفسها أولًا، قبل أي ترتيب أو تقطيع.
        article_number = _as.retrieval.article_number(question)
        article_passages = []
        if article_number:
            for r in _docs_with_article(conn, article_number):
                found = article_lookup.find_article(r[4] or "", article_number)
                if found:
                    article_passages.append(_library_passage(r, found["text"], found["page"], question, found["label"]))
                    if len(article_passages) >= 3:
                        break
    if intent == "search" or not passages:
        blobs = [f"{r[3]} {r[2]} {r[1]} {r[4]}" for r in rows]
        for i, _ in _as.retrieval.rank(blobs, re.sub(r"^(?:ابحث(?: لي)?(?: عن)?)\s*", "", question), k=4):
            r = rows[i]
            passages.append({"source": f"عمل محفوظ لنفس القضية #{r[0]} — {r[3] or r[1]}",
                             "text": (r[4] or "")[:400]})
    # المكتبة القانونية: تُبحث دائمًا، مع الملف المفتوح.
    # التقطيع يحترم علامات الصفحات [صفحة N]، ويغطي كل مستند بعدل: حدّ لكل مستند بدل
    # حدّ كلي كان يستبعد المستندات الكبيرة أو يمنع بقية المكتبة من الظهور.
    lib_chunks = []
    for r in ([] if article_passages else _relevant_docs(lib_rows, question)):
        for page_no, block in _doc_chunks(r):
            lib_chunks.append((r, block, page_no))
    if lib_chunks:
        for i, _ in _as.retrieval.rank([f"{c[0][3]} {c[1]}" for c in lib_chunks], question, k=3):
            r, chunk, page_no = lib_chunks[i]
            passages.append(_library_passage(r, chunk, page_no, question))
    # بقية أقسام المنظومة: النماذج والفحوص والمذكرات والمكاتبات والإحصاءات والترقيات.
    # كان المساعد لا يراها أصلًا، فيسأل عن نموذج أو تقرير ترقية محفوظ ولا يجد شيئًا.
    _scope_fn = globals().get("section_passages")
    if _scope_fn:
        # اتصال خاص: اتصال هذا المسار يُغلق قبل هذه النقطة، وبحث الأقسام يحتاج قراءة.
        try:
            with closing(sqlite3.connect(DB_NAME)) as _scope_conn:
                passages.extend(_scope_fn(_scope_conn, question, case_ref))
        except Exception as _scope_exc:
            # فشل صامت هنا يعني جوابًا يبدو كاملًا وهو من المكتبة وحدها؛ يُقال للمستخدم صراحةً.
            _ERR_LOG.warning("assistant scope search failed: %s", type(_scope_exc).__name__)
            notes.append("تعذر البحث في بقية الأقسام (النماذج والفحوص والمذكرات والمكاتبات والإحصاءات "
                         "والترقيات). ما ظهر لك من المكتبة والملف المفتوح فقط.")
    passages = article_passages + passages
    # لا يُعرض المقطع نفسه مرتين (نص المادة يأتي مرة واحدة)
    seen, unique = set(), []
    for passage in passages:
        key = (passage.get("source"), (passage.get("text") or "")[:80])
        if key in seen:
            continue
        seen.add(key)
        unique.append(passage)
    passages = unique
    if not passages:
        return {"kind": "text", "intent": intent, "section": section, "read_only": True, "sources": [], "notes": notes,
                "answer": "لم أجد في الملف المفتوح ولا في المكتبة القانونية ولا في الأعمال المحفوظة ما يجيب. " + _as.HELP}
    answer, model_note = None, ""
    model_state = await local_ai_state()
    if intent == "ask":
        unavailable = ai_state_note(model_state)
        if unavailable:
            model_note = unavailable
            _ERR_LOG.warning("AI unavailable: online=%s model_installed=%s bundle=%s model=%s err=%s",
                             model_state["online"], model_state["model_installed"],
                             model_state["bundle_present"], model_state["model"], model_state["error"])
        else:
            try:
                ptxt = "\n".join(f"[{i+1}] ({p['source']}) {p['text']}" for i, p in enumerate(passages))
                async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(240.0, connect=5.0), follow_redirects=False) as client:
                    raw = await local_ollama_post(client, OLLAMA_CHAT_URL, json={
                        "model": OLLAMA_MODEL, "format": _as.ASK_SCHEMA,
                        "messages": [{"role": "system", "content": _as.ASK_INSTRUCTION},
                                     {"role": "user", "content": "السؤال: " + question + "\nالمقاطع:\n" + ptxt}],
                        "options": {"temperature": 0, "num_ctx": min(NUM_CTX, 8192), "num_predict": 700}})
                # local_ollama_post يعيد httpx.Response؛ قراءة .json() هي عقدها.
                payload = raw.json()
                content = (payload.get("message", {}).get("content") or "").strip()
                try:
                    parsed = parse_llm_json(content) if content else {}
                except HTTPException as exc:
                    raise ValueError(str(exc.detail)) from exc
                answer = _as.accept_model_answer(parsed, passages)
                model_note = ("جواب النموذج المحلي مقبول لأن اقتباساته موجودة حرفيًا في المقاطع." if answer else
                              "رفضت جواب النموذج لأن اقتباساته غير موجودة حرفيًا في المقاطع. هذه أقرب المقاطع.")
            except HTTPException as exc:
                reason = str(getattr(exc, "detail", "") or "")
                busy = exc.status_code == 409
                timed_out = exc.status_code == 504
                model_note = ai_state_note(model_state, busy=busy, timeout=timed_out,
                                           error="" if (busy or timed_out) else reason)
                _ERR_LOG.warning("AI call failed: status=%s detail=%s", exc.status_code, reason)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                model_note = ai_state_note(dict(model_state, online=False))
                _ERR_LOG.warning("AI connect failed: %s", type(exc).__name__)
            except (asyncio.TimeoutError, httpx.TimeoutException) as exc:
                model_note = ai_state_note(model_state, timeout=True)
                _ERR_LOG.warning("AI timeout: %s", type(exc).__name__)
            except ValueError as exc:
                model_note = "المحرك رد برد غير مفهوم. أعد السؤال، وإن تكرر أعد تشغيل البرنامج."
                _ERR_LOG.warning("AI unreadable reply: %s", type(exc).__name__)
            except Exception as exc:
                model_note = ai_state_note(model_state, error=type(exc).__name__)
                _ERR_LOG.warning("AI failed: %s: %s", type(exc).__name__, exc)
    search_only = not answer
    return {"kind": "answer" if answer else "search_only", "intent": intent, "section": section, "read_only": True,
            "answer": (answer["answer"] if answer else "مقاطع بحث فقط، ليست جوابًا:"),
            "quotes": (answer or {}).get("quotes", []), "model_note": model_note,
            "model_state": {k: model_state.get(k) for k in ("online", "model_installed", "bundle_present", "model")},
            "search_only": search_only, "sources": passages, "notes": notes}
