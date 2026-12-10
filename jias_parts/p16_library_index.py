# -*- coding: utf-8 -*-
"""فهرس المكتبة القانونية: كود المستند، البحث في النص الكامل، وخريطة المواد.

كل ما هنا يخص المكتبة فقط ولا يمس أي شاشة أخرى. الترقيات كلها تعمل مرة واحدة بعلامة
محفوظة، وتضيف أعمدة/جداول دون حذف أو إعادة كتابة أي نص قائم.
"""
import re

LIBRARY_INDEX_MARK = "legal_library_index_v1"
DOC_CODE_PREFIX = "JIAS-"
_UNIT_PAGE_RE = re.compile(r"\[صفحة\s*(\d+)\]")
_UNIT_ARTICLE_RE = re.compile(r"(?:المادة|مادة)\s*[\(]?\s*(\d+)\s*[\)]?")
_AR_STOPWORDS = {
    "من", "في", "على", "عن", "إلى", "الى", "أن", "ان", "إن", "اذا", "إذا", "التي", "الذي",
    "هذا", "هذه", "ذلك", "تلك", "ما", "لا", "و", "أو", "او", "ثم", "قد", "كان", "كانت",
    "يكون", "تكون", "هو", "هي", "به", "بها", "له", "لها", "مع", "كل", "بعض", "غير", "بين",
    "كما", "حيث", "وفق", "وفقا", "وفقاً", "طبقا", "طبقاً", "المادة", "مادة", "نص", "أحكام",
    "حكم", "قانون", "قانونا", "قانوناً", "يجوز", "يجب", "دون", "عند", "لدى", "بعد", "قبل",
}


def _norm_search_text(text) -> str:
    """نص موحّد للبحث: بلا تشكيل ولا تطويل ولا علامات، مع توحيد الألف والياء والتاء."""
    cleaned = normalize_ar(str(text or ""))
    cleaned = cleaned.replace("ـ", " ")
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _next_doc_code(conn) -> str:
    row = conn.execute(
        "SELECT COALESCE(MAX(CAST(SUBSTR(doc_code, ?) AS INTEGER)), 0) "
        "FROM reference_docs WHERE doc_code LIKE ?",
        (len(DOC_CODE_PREFIX) + 1, DOC_CODE_PREFIX + "%")).fetchone()
    return f"{DOC_CODE_PREFIX}{(row[0] or 0) + 1:05d}"


def _library_search_blob(doc_code: str, title: str, folder_path: str, content: str) -> str:
    return _norm_search_text(" ".join([doc_code or "", title or "", folder_path or "", content or ""]))


def _unit_keywords(text: str, limit: int = 6) -> str:
    counts = {}
    for token in tokenize_ar(text or ""):
        if token in _AR_STOPWORDS or len(token) < 3:
            continue
        counts[token] = counts.get(token, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return "، ".join(word for word, _ in ranked)


def _unit_label(text: str, limit: int = 70) -> str:
    flat = re.sub(r"\s+", " ", str(text or "")).strip()
    flat = re.sub(r"^\[[^\]]*\]\s*", "", flat)
    return flat[:limit] + ("…" if len(flat) > limit else "")


def build_reference_units(content: str) -> list:
    """تقسيم نص المرجع إلى وحدات قابلة للفهرسة: صفحة، أو مادة، أو مقطع نصي."""
    text = str(content or "")
    if not text.strip():
        return []
    marks = [(m.start(), m.group(1)) for m in _UNIT_PAGE_RE.finditer(text)]
    kind = "page"
    if not marks:
        marks = [(m.start(), m.group(1)) for m in _UNIT_ARTICLE_RE.finditer(text)]
        kind = "article"
    spans = []
    if marks:
        if marks[0][0] > 0:
            spans.append(("0", 0, marks[0][0]))
        for index, (start, number) in enumerate(marks):
            end = marks[index + 1][0] if index + 1 < len(marks) else len(text)
            spans.append((number, start, end))
    else:
        size = 1200
        for start in range(0, len(text), size):
            spans.append((str(start // size + 1), start, min(start + size, len(text))))
        kind = "chunk"
    if not spans:
        # نص قصير أو بلا علامات: وحدة واحدة تحمل النص كله، فلا يبقى «نص بلا خريطة».
        spans = [("1", 0, len(text))]
    units = []
    for number, start, end in spans:
        body = text[start:end].strip()
        if len(body) < 20 and not (len(spans) == 1 and body):
            continue
        units.append({
            "unit_no": int(number) if str(number).isdigit() else len(units) + 1,
            "kind": kind,
            "label": _unit_label(body),
            "keywords": _unit_keywords(body),
            "char_start": start,
            "char_end": end,
            "preview": body[:400],
        })
    return units


def store_reference_units(conn, reference_id: int, content: str) -> int:
    conn.execute("DELETE FROM reference_units WHERE reference_id=?", (reference_id,))
    units = build_reference_units(content)
    for unit in units:
        conn.execute(
            "INSERT INTO reference_units (reference_id, unit_no, kind, label, keywords, char_start, char_end, preview) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (reference_id, unit["unit_no"], unit["kind"], unit["label"], unit["keywords"],
             unit["char_start"], unit["char_end"], unit["preview"]))
    return len(units)


def _init_library_index():
    conn = sqlite3.connect(DB_NAME)
    try:
        for column, ddl in (("doc_code", "TEXT DEFAULT ''"), ("search_blob", "TEXT DEFAULT ''")):
            try:
                conn.execute(f"ALTER TABLE reference_docs ADD COLUMN {column} {ddl}")
            except sqlite3.OperationalError:
                pass   # العمود موجود بالفعل
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reference_units (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_id INTEGER NOT NULL,
                unit_no INTEGER NOT NULL,
                kind TEXT DEFAULT 'page',
                label TEXT DEFAULT '',
                keywords TEXT DEFAULT '',
                char_start INTEGER DEFAULT 0,
                char_end INTEGER DEFAULT 0,
                preview TEXT DEFAULT '',
                FOREIGN KEY(reference_id) REFERENCES reference_docs(id) ON DELETE CASCADE
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reference_units_ref ON reference_units(reference_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reference_docs_code ON reference_docs(doc_code)")
        conn.commit()
    finally:
        conn.close()


_init_library_index()


def index_reference_from_best_text(ref_id: int) -> int:
    """يبني وحدات السجل من أفضل نص متاح: المخزّن أو المستخرج آليًا.

    المستورد كما هو لا نص مخزّن له، فكان يبقى بلا وحدات ولا خريطة رغم أن نصه موجود.
    """
    ref_id = int(ref_id)
    conn = sqlite3.connect(DB_NAME)
    try:
        row = conn.execute(
            "SELECT COALESCE(content,''), COALESCE(doc_code,''), COALESCE(title,''), "
            "COALESCE(folder_path,'') FROM reference_docs WHERE id=?", (ref_id,)).fetchone()
        if not row:
            return 0
        content, doc_code, title, folder_path = row
        text = content or ""
        if not text.strip():
            derived = conn.execute(
                "SELECT COALESCE(text,'') FROM reference_derived_text WHERE reference_id=? "
                "AND status='ready' AND COALESCE(text,'') <> '' ORDER BY id DESC LIMIT 1", (ref_id,)).fetchone()
            text = (derived[0] if derived else "") or ""
        if not text.strip():
            return 0
        conn.execute("UPDATE reference_docs SET search_blob=? WHERE id=?",
                     (_library_search_blob(doc_code, title, folder_path, text), ref_id))
        units = store_reference_units(conn, ref_id, text)
        conn.commit()
        return int(units)
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        return 0
    finally:
        conn.close()


def _backfill_library_index():
    """كود لكل سجل قديم، ونص بحث موحّد، وخريطة مواد — مرة واحدة، دون المساس بأي نص."""
    conn = sqlite3.connect(DB_NAME)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS app_seed_state (seed_key TEXT PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        if conn.execute("SELECT 1 FROM app_seed_state WHERE seed_key=?", (LIBRARY_INDEX_MARK,)).fetchone():
            return
        rows = conn.execute(
            "SELECT id, COALESCE(doc_code,''), title, COALESCE(folder_path,''), content FROM reference_docs ORDER BY id").fetchall()
        counter = 0
        for ref_id, doc_code, title, folder_path, content in rows:
            code = (doc_code or "").strip()
            if not code:
                counter += 1
                code = f"{DOC_CODE_PREFIX}{counter:05d}"
                conn.execute("UPDATE reference_docs SET doc_code=? WHERE id=?", (code, ref_id))
            conn.execute("UPDATE reference_docs SET search_blob=? WHERE id=?",
                         (_library_search_blob(code, title, folder_path, content), ref_id))
            store_reference_units(conn, ref_id, content)
        conn.execute("INSERT INTO app_seed_state (seed_key) VALUES (?)", (LIBRARY_INDEX_MARK,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_backfill_library_index()


def _derived_raw_texts(conn) -> dict:
    """نص مشتق خام (غير مطبَّع) لكل سجل: لأطوال النص المعروضة، لا للبحث."""
    parts = {}
    try:
        for rid, text in conn.execute(
                "SELECT reference_id, text FROM reference_derived_text WHERE status='ready' ORDER BY id").fetchall():
            parts.setdefault(int(rid), []).append(str(text or ""))
    except Exception:
        return {}
    # نص واحد بلا إضافات (حتى تتطابق الأطوال المعروضة في كل الشاشات)، والملفات المتعددة تُجمع بفاصل.
    return {rid: (texts[0] if len(texts) == 1 else "\n\n".join(t for t in texts if t.strip()))
            for rid, texts in parts.items()}


# ---------------------------- البحث في النص الكامل ----------------------------
def _match_snippet(content: str, tokens: list, width: int = 260) -> str:
    text = str(content or "")
    for token in tokens:
        for candidate in (token, token.replace("ا", "أ"), token.replace("ي", "ى")):
            index = text.find(candidate)
            if index >= 0:
                start = max(0, index - width // 3)
                end = min(len(text), start + width)
                return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")
    return text[:width] + ("…" if len(text) > width else "")


@app.get("/api/references/search")
def search_references_fulltext(q: str = "", folder: str = "", state: str = "", limit: int = 200):
    """بحث في النص الكامل المخزّن لكل مرجع، لا في العنوان وأول سطور فقط."""
    tokens = [token for token in _norm_search_text(q).split() if token]
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute(
            "SELECT id, doc_type, sub_category, title, COALESCE(folder_path,''), COALESCE(doc_code,''), "
            "content, COALESCE(search_blob,''), is_active, is_approved FROM reference_docs ORDER BY id DESC").fetchall()
        derived = _derived_search_texts(conn)     # نص مشتق للبحث فقط، من جدول منفصل
        derived_raw = _derived_raw_texts(conn)    # النص الخام: لأطوال العرض
    finally:
        conn.close()
    results = []
    for row in rows:
        if "نموذج استرشادي" in (row[1] or ""):
            continue
        if folder and not (row[4] == folder or row[4].startswith(folder + "/")):
            continue
        experimental = ie._experimental_reference(row[3], row[6])
        review_state = ("experimental" if experimental else
                        "inactive" if not row[8] else
                        "approved" if row[9] else "pending")
        if state and review_state != state:
            continue
        blob = (row[7] or _norm_search_text(" ".join([row[5], row[3], row[4], row[6]]))) + " " + derived.get(int(row[0]), "")
        if tokens and not all(token in blob for token in tokens):
            continue
        hits = sum(blob.count(token) for token in tokens) if tokens else 0
        results.append({
            "id": row[0], "doc_type": row[1], "sub_category": row[2], "title": row[3],
            "folder_path": row[4], "doc_code": row[5],
            "snippet": _match_snippet(row[6] or derived.get(int(row[0]), ""), tokens),
            # نفس طول العرض في بقية الشاشات: النص المحفوظ أو المقروء آليًا من الملف المستورد.
            "content_length": len(row[6] or "") or len(derived_raw.get(int(row[0]), "")),
            "readable_length": len(row[6] or "") or len(derived_raw.get(int(row[0]), "")),
            "text_source": ("stored" if (row[6] or "").strip() else
                            "derived" if derived.get(int(row[0])) else "none"),
            "is_active": bool(row[8]), "approved": bool(row[9]),
            "experimental": experimental, "review_state": review_state,
            "match_count": hits,
        })
    results.sort(key=lambda item: (-item["match_count"], item["title"]))
    return {"query": q, "count": len(results), "references": results[:max(1, min(limit, 500))]}


@app.get("/api/references/{ref_id}/map")
def get_reference_map(ref_id: int):
    """خريطة مواد مرجع واحد: صفحاته أو مواده بموضوعاتها المستخرجة آليًا."""
    conn = sqlite3.connect(DB_NAME)
    try:
        row = conn.execute("SELECT title, COALESCE(doc_code,''), COALESCE(folder_path,'') FROM reference_docs WHERE id=?",
                           (ref_id,)).fetchone()
        if not row:
            raise HTTPException(404, "المرجع غير موجود.")
        units = conn.execute(
            "SELECT unit_no, kind, label, keywords, char_start, char_end, preview FROM reference_units "
            "WHERE reference_id=? ORDER BY unit_no", (ref_id,)).fetchall()
    finally:
        conn.close()
    stored_chars = 0
    derived_chars = 0
    text_read_failed = False
    try:
        with closing(sqlite3.connect(DB_NAME)) as conn2:
            stored_chars = int(conn2.execute(
                "SELECT COALESCE(length(content),0) FROM reference_docs WHERE id=?", (ref_id,)).fetchone()[0] or 0)
            derived_chars = int(conn2.execute(
                "SELECT COALESCE(SUM(length(text)),0) FROM reference_derived_text "
                "WHERE reference_id=? AND status='ready'", (ref_id,)).fetchone()[0] or 0)
    except Exception:
        # قراءة فاشلة ليست «لا نص مقروء»: كان الخطأ يُبتلع فيظهر المستند كأنه فارغ.
        text_read_failed = True
    return {"id": ref_id, "title": row[0], "doc_code": row[1], "folder_path": row[2],
            "unit_count": len(units),
            "char_count": stored_chars or derived_chars,
            "text_read_failed": text_read_failed,
            "text_source": "error" if text_read_failed else ("stored" if stored_chars else ("derived" if derived_chars else "none")),
            "units": [{"unit_no": u[0], "kind": u[1], "label": u[2], "keywords": u[3],
                       "char_start": u[4], "char_end": u[5], "preview": u[6]} for u in units]}


@app.get("/api/legal/map")
def get_library_map(q: str = "", only_missing: bool = False, limit: int = 200):
    """خريطة المكتبة كلها: ما فُهرس آليًا وما بقي بلا خريطة (المواد المجهولة)."""
    tokens = [token for token in _norm_search_text(q).split() if token]
    map_sql = ("SELECT r.id, r.title, COALESCE(r.doc_code,''), COALESCE(r.folder_path,''), r.doc_type, "
               "COALESCE(r.search_blob,''), length(r.content), "
               "(SELECT COUNT(*) FROM reference_units u WHERE u.reference_id=r.id) "
               "FROM reference_docs r ORDER BY r.id DESC")
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute(map_sql).fetchall()
        derived = _derived_raw_texts(conn)
        # نص موجود بلا أي وحدة: يُبنى له وحدة الآن، أيًا كان المسار الذي أنشأ الصف.
        # كان الصف يبقى «نص بلا خريطة» إلى الأبد لأن البناء كان يحدث في مسار الحفظ وحده.
        repaired = 0
        for row in rows:
            chars = int(row[6] or 0) or len(derived.get(int(row[0]), ""))
            if chars > 0 and int(row[7] or 0) == 0 and repaired < 200:
                try:
                    if _ensure_reference_units(int(row[0])):
                        repaired += 1
                except Exception:
                    pass
        if repaired:
            rows = conn.execute(map_sql).fetchall()
        try:
            ocr_missing_ids = {int(d[0]) for d in conn.execute(
                "SELECT DISTINCT reference_id FROM reference_derived_text "
                "WHERE status='retry' AND COALESCE(note,'') LIKE '%OCR%'").fetchall()}
        except Exception:
            ocr_missing_ids = set()
        try:
            pending_ids = {int(d[0]) for d in conn.execute(
                "SELECT DISTINCT reference_id FROM reference_derived_text "
                "WHERE status IN ('pending','retry')").fetchall()}
        except Exception:
            # استعلام فاشل لا يعني «لا شيء قيد القراءة»: نعلن أن الحالة غير معروفة.
            pending_ids = None
    finally:
        conn.close()
    pending_known = pending_ids is not None
    pending_ids = pending_ids or set()
    docs, total_units, unmapped, no_map, pending, ocr_missing = [], 0, 0, 0, 0, 0
    for row in rows:
        if "نموذج استرشادي" in (row[4] or ""):
            continue
        units = row[7] or 0
        total_units += units
        stored_chars = row[6] or 0
        derived_chars = len(derived.get(int(row[0]), ""))
        # الملف المستورد كما هو ليس له نص مخزّن، لكن نصه المقروء آليًا موجود.
        # كان يظهر «0 حرف» و«بلا خريطة» ويُطلب إعادة إيداعه، وهي نصيحة لا تُغيّر شيئًا.
        chars = stored_chars or derived_chars
        text_source = "stored" if stored_chars else ("derived" if derived_chars else "none")
        if chars == 0 and int(row[0]) in ocr_missing_ids:
            ocr_missing += 1
        if chars == 0 and int(row[0]) in pending_ids:
            pending += 1
        elif chars == 0:
            unmapped += 1
        elif units == 0:
            no_map += 1
        if only_missing and units:
            continue
        if tokens and not all(token in (row[5] or "") for token in tokens):
            continue
        docs.append({"id": row[0], "title": row[1], "doc_code": row[2], "folder_path": row[3],
                     "unit_count": units, "char_count": chars, "stored_char_count": stored_chars,
                     "text_source": text_source,
                     "reading_pending": chars == 0 and int(row[0]) in pending_ids,
                     "mapped": units > 0})
    return {"pending_unknown": not pending_known,
            "document_count": len(docs), "unit_count": total_units,
            "unmapped_count": unmapped, "no_map_count": no_map, "reading_pending_count": pending,
            "ocr_missing_count": ocr_missing,
            "documents": docs[:max(1, min(limit, 500))]}


# ---------------------------- صور داخل التقارير المصدَّرة ----------------------------
def embed_images_in_doc(doc, images: list) -> int:
    """يُدرج صوراً في مستند Word: (اسم الملف، البايتات، التعليق). يتخطى ما لا يُقرأ كصورة."""
    placed = 0
    for filename, payload, caption in images:
        if not payload:
            continue
        try:
            width = height = None
            try:
                from PIL import Image as _PILImage
                with _PILImage.open(io.BytesIO(bytes(payload))) as probe:
                    width, height = probe.size
            except Exception:
                pass
            picture = doc.add_paragraph()
            picture.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.CENTER
            if width and height and (width / height) < (15.5 / 12.0):
                picture.add_run().add_picture(io.BytesIO(bytes(payload)), height=docx.shared.Cm(12.0))
            else:
                picture.add_run().add_picture(io.BytesIO(bytes(payload)), width=docx.shared.Cm(15.5))
            note = doc.add_paragraph(caption or filename)
            note.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.CENTER
            placed += 1
        except Exception:
            note = doc.add_paragraph(f"[تعذر إدراج الصورة: {filename}]")
            note.alignment = docx.enum.text.WD_ALIGN_PARAGRAPH.RIGHT
    return placed
