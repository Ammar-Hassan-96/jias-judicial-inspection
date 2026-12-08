# -*- coding: utf-8 -*-
"""استيراد «كما هو» + نص مشتق للبحث فقط.

قاعدة العميل: ملفه يدخل كما هو. لا تنقية، ولا قص للامتداد، ولا سطور مضافة، ولا تخطي
للمكرر، ولا نص بديل عند فشل الاستخراج. الملف نفسه هو المرجع، ويُحفظ بايتاته كما هي.

النص الذي ينتج من OCR يُخزَّن في جدول منفصل (reference_derived_text) للبحث فقط:
لا يمس المرجع ولا الملف، ولا يُستخدم للاستشهاد، ولا يظهر كأنه نص المرجع.
"""
import threading

DERIVED_OCR_ENABLED = os.environ.get("JIAS_DERIVED_OCR", "1").strip().lower() not in ("0", "false", "no", "off", "")
OCR_UNAVAILABLE_NOTE = "يحتاج قارئ OCR عربي غير متسطب على هذا الجهاز"
_OCR_ONLY_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".gif"}
DERIVED_OCR_IDLE_SECONDS = max(5, int(os.environ.get("JIAS_DERIVED_OCR_IDLE_SECONDS", "20")))
DERIVED_OCR_PAUSE_SECONDS = max(60, int(os.environ.get("JIAS_DERIVED_OCR_PAUSE_SECONDS", "600")))
_DERIVED_OCR_LOCK = threading.Lock()
_DERIVED_OCR_THREAD = None
_DERIVED_OCR_PAUSE_UNTIL = [0.0]


def _init_derived_text_table() -> None:
    """جدول النص المشتق: للبحث وحده، منفصل تمامًا عن reference_docs.content."""
    conn = sqlite3.connect(DB_NAME)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reference_derived_text (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reference_id INTEGER NOT NULL,
                source_id INTEGER DEFAULT 0,
                filename TEXT DEFAULT '',
                text TEXT DEFAULT '',
                search_text TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                note TEXT DEFAULT '',
                updated_at TEXT DEFAULT ''
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_derived_ref ON reference_derived_text(reference_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_derived_status ON reference_derived_text(status)")
        conn.commit()
    finally:
        conn.close()


def _init_import_mode_column() -> None:
    """عمود يميّز السجل المستورد «كما هو» عن السجلات القديمة التي فيها نص مستخرج وعلامات."""
    conn = sqlite3.connect(DB_NAME)
    try:
        try:
            conn.execute("ALTER TABLE reference_docs ADD COLUMN import_mode TEXT DEFAULT ''")
        except sqlite3.OperationalError as exc:
            reason = str(exc).lower()
            # متوقع فقط: العمود موجود بالفعل، أو الجدول لم يُنشأ بعد في أول تشغيل.
            # أي سبب آخر يظهر هنا فورًا بدل أن يتحول لاستعلام مكسور بعد ثلاث شاشات.
            if "duplicate column" not in reason and "no such table" not in reason:
                raise
        conn.commit()
    finally:
        conn.close()


_LEGACY_MARKERS = ("[ملف المصدر:", "[تعذر استخراج النص", "[لم ينتج استخراج آلي")


def _legacy_deposit_rows(conn) -> list:
    """السجلات المودعة بالطريقة القديمة: نص مستخرج بعلامات، أو كود مُولّد، أو مسار مفلطح."""
    rows = conn.execute(
        "SELECT id, title, COALESCE(doc_code,''), COALESCE(folder_path,''), "
        "COALESCE(import_mode,''), substr(COALESCE(content,''), 1, 160) FROM reference_docs ORDER BY id").fetchall()
    out = []
    for row in rows:
        if (row[4] or "") == "as-is":
            continue
        head = row[5] or ""
        if any(marker in head for marker in _LEGACY_MARKERS) or (row[2] or "").startswith("JIAS-"):
            out.append({"id": row[0], "title": row[1], "doc_code": row[2], "folder_path": row[3]})
    return out


def _purge_legacy_deposits(conn) -> dict:
    """يحذف السجلات القديمة وملفاتها المحفوظة فقط. لا يمس أي سجل مستورد كما هو."""
    rows = _legacy_deposit_rows(conn)
    ids = [row["id"] for row in rows]
    for ref_id in ids:
        conn.execute("DELETE FROM reference_sources WHERE reference_id = ?", (ref_id,))
        for table in ("reference_units", "reference_derived_text"):
            try:
                conn.execute(f"DELETE FROM {table} WHERE reference_id = ?", (ref_id,))
            except sqlite3.OperationalError:
                pass
        conn.execute("DELETE FROM reference_docs WHERE id = ?", (ref_id,))
    return {"deleted": len(ids), "ids": ids}


@app.get("/api/legal/legacy-deposits")
def legacy_deposits_preview():
    """معاينة ما سيُحذف لو أراد استبدال السجلات القديمة بالسجلات كما هي."""
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = _legacy_deposit_rows(conn)
    finally:
        conn.close()
    return {"count": len(rows), "sample": rows[:20]}


@app.post("/api/legal/purge-legacy")
def purge_legacy_deposits(confirm: bool = Form(False)):
    if not confirm:
        raise HTTPException(status_code=400, detail="أكّد حذف السجلات القديمة قبل التنفيذ.")
    conn = sqlite3.connect(DB_NAME)
    try:
        result = _purge_legacy_deposits(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"status": "success", "deleted": result["deleted"],
            "message": f"حُذف {result['deleted']} سجلًا قديمًا وملفاته المحفوظة. المكتبة الآن للسجلات المستوردة كما هي."}


def _derived_queue(conn, reference_id: int, source_id: int, filename: str) -> None:
    conn.execute(
        "INSERT INTO reference_derived_text (reference_id, source_id, filename, status, updated_at) "
        "VALUES (?, ?, ?, 'pending', ?)",
        (reference_id, source_id, str(filename or ""), datetime.now().isoformat(timespec="seconds")),
    )


def _asis_duplicate_matches(conn, digest: str) -> int:
    """عدد النسخ المطابقة الموجودة بالفعل. رقم للعرض فقط: لا يمنع الإضافة ولا يستبعد ملفًا."""
    try:
        row = conn.execute("SELECT COUNT(*) FROM reference_sources WHERE sha256=?", (digest,)).fetchone()
        return int(row[0] or 0) if row else 0
    except Exception:
        return 0


def _asis_insert_document(conn, *, folder: str, filename: str, payload: bytes,
                          doc_type: str, sub_category: str = "", title: str = "",
                          content: str = "", doc_code: str = "", extra: dict | None = None) -> dict:
    """يسجل ملفًا واحدًا كما هو: بايتاته واسمه ومساره، بلا أي تعديل أو اشتقاق للنص."""
    payload = bytes(payload or b"")
    if not payload:
        raise HTTPException(status_code=422, detail="الملف فارغ ولا يمكن حفظه.")
    filename = str(filename or "").replace("\\", "/").split("/")[-1]
    folder = str(folder or "").replace("\\", "/").strip("/").strip()
    digest = hashlib.sha256(payload).hexdigest()
    matches = _asis_duplicate_matches(conn, digest)
    title = str(title or filename or "ملف")
    extra = dict(extra or {})
    extra.setdefault("import_mode", "as-is")
    # ملفه هو المرجع وعلى مسؤوليته: يدخل معتمدًا من لحظة الرفع، بلا زر اعتماد.
    # النماذج الاسترشادية كذلك تُعتمد فور وصولها بقرار صاحب البرنامج (٨ ديسمبر ٢٠٢٦)؛
    # اعتمادها لا يجعلها نصًا قانونيًا، فهي تبقى خارج ما يُستشهد به كقانون وتظهر باسم «النماذج الاسترشادية».
    extra.setdefault("is_approved", 1)
    extra.setdefault("is_active", 1)
    columns = ["doc_type", "sub_category", "title", "content", "folder_path", "doc_code", "search_blob"]
    values = [doc_type, sub_category or "", title, str(content or ""), folder, str(doc_code or ""),
              _norm_search_text(" ".join([str(doc_code or ""), title, folder]))]
    for column, value in extra.items():
        columns.append(column)
        values.append(value)
    placeholders = ", ".join("?" for _ in columns)
    cursor = conn.execute(
        f"INSERT INTO reference_docs ({', '.join(columns)}) VALUES ({placeholders})", values)
    reference_id = cursor.lastrowid
    _insert_reference_sources(conn, reference_id, [{
        "filename": filename, "file_bytes": payload, "folder_path": folder}])
    row = conn.execute(
        "SELECT id FROM reference_sources WHERE reference_id=? ORDER BY id DESC LIMIT 1",
        (reference_id,)).fetchone()
    source_id = int(row[0]) if row else 0
    _derived_queue(conn, reference_id, source_id, filename)
    return {"id": reference_id, "source_id": source_id, "duplicate_matches": matches,
            "filename": filename, "folder": folder}


def _is_guideline_template(doc_type) -> bool:
    """نموذج استرشادي أم مرجع قانوني: الفرق يحدد الاعتماد التلقائي وطريقة الاستشهاد."""
    return "نموذج استرشادي" in str(doc_type or "")


def _reference_eligibility_note(doc_type, is_active, is_approved, import_mode, experimental) -> str:
    """حالة السجل بكلمات: ماذا يُسمح به الآن ولماذا. النموذج يُعتمد تلقائيًا ولا يُستشهد به كقانون."""
    if experimental:
        return "سجل تدريبي أو تجريبي؛ مستبعد من الاستخدام الآلي"
    if not is_active:
        return "غير نشط؛ لن يدخل في الاسترجاع"
    if _is_guideline_template(doc_type):
        # النموذج يُعتمد فور وصوله، ولا يُوصف أبدًا بأنه «الملف هو المرجع»: هو قالب لا نص قانوني
        return ("معتمد تلقائيًا عند الرفع؛ يظهر في مصادر المساعد باسم «النماذج الاسترشادية» ولا يُستشهد به كقانون"
                if is_approved else "بانتظار اعتماد النموذج")
    if import_mode == "as-is":
        return "مستورد كما هو؛ الملف نفسه هو المرجع"
    if not is_approved:
        return "بانتظار مراجعة واعتماد بشري"
    return "اعتماد بشري مسجل؛ يلزم التحقق من المصدر والسريان"


def _reference_deposit_message(saved_count: int, templates: int) -> str:
    """رسالة إيداع المرجع أو النموذج: تقول حالته بعد الرفع بالضبط، لا ما يُفترض أن يحدث.

    النموذج الاسترشادي يُعتمد فور وصوله (قرار صاحب البرنامج، ٨ ديسمبر ٢٠٢٦)، ويظهر في مصادر
    المساعد باسم «النماذج الاسترشادية»، ولا يُستشهد به كنص قانوني.
    """
    if templates and templates == saved_count:
        return (f"تم استيراد {saved_count} نموذج استرشادي كما هي، بلا تعديل في أي ملف. "
                "الاستيراد معتمد فور وصوله، والمساعد يقدر يشتغل عليه الآن ويسمّيه في مصادره «النماذج الاسترشادية». "
                "النموذج لا يُستشهد به كنص قانوني؛ الاستشهاد بالقانون من المكتبة وحدها.")
    if templates:
        return (f"تم استيراد {saved_count} سجلًا: منها {templates} نموذج استرشادي معتمد فور وصوله، "
                f"و{saved_count - templates} مرجع في قائمة المراجعة البشرية. "
                "النماذج تظهر في مصادر المساعد باسم «النماذج الاسترشادية»، ولا تُستشهد كنص قانوني.")
    return f"تم إيداع {saved_count} مرجع/نموذج في قائمة المراجعة البشرية. لم يُعتمد تلقائيًا."


_DERIVED_REQUEUE_LOCK = threading.Lock()
_DERIVED_REQUEUE_LAST = [0.0]
_DERIVED_REQUEUED_IDS = set()      # كل سجل يُعاد إدخاله مرة واحدة في تشغيل البرنامج
_DERIVED_REINDEX_LOCK = threading.Lock()
_DERIVED_REINDEX_TRIED = set()     # سجلات جُرّبت لها إعادة بناء الوحدات في هذا التشغيل


def _derived_ready_text(conn, reference_id: int) -> str:
    """أفضل نص مشتق جاهز لسجل، أو نص فارغ. قراءة فقط."""
    try:
        row = conn.execute(
            "SELECT COALESCE(text,'') FROM reference_derived_text WHERE reference_id=? "
            "AND status='ready' AND COALESCE(text,'') <> '' ORDER BY id DESC LIMIT 1",
            (int(reference_id),)).fetchone()
    except Exception:
        return ""
    return str(row[0] or "") if row else ""


def _reference_unit_count(conn, reference_id: int) -> int:
    """عدد وحدات خريطة السجل. صفر يعني أن نصه لم يُفهرس بعد، ولو كان له صف نص مشتق."""
    try:
        row = conn.execute("SELECT COUNT(*) FROM reference_units WHERE reference_id=?",
                           (int(reference_id),)).fetchone()
    except Exception:
        return 0
    return int(row[0] or 0)


def _derived_is_complete(conn, reference_id: int) -> bool:
    """الاشتقاق مكتمل حين يوجد نص جاهز وتحته وحدات خريطة.

    صف النص المشتق وحده ليس دليلًا على أن السجل اشتُق: بعد تفريغ المكتبة أو تعثّر
    الفهرسة يبقى صف «جاهز» بلا وحدات، وكان يُقرأ كأن العمل تم فلا يُعاد شيء أبدًا.
    """
    return bool(_derived_ready_text(conn, reference_id)) and _reference_unit_count(conn, reference_id) > 0


def _ensure_reference_units(reference_id: int) -> int:
    """يبني وحدات السجل من أفضل نص متاح (المخزّن أو المشتق الجاهز)، ويرجّع عددها."""
    ref_id = int(reference_id)
    if ref_id <= 0:
        return 0
    try:
        return int(index_reference_from_best_text(ref_id) or 0)
    except Exception:
        return 0


def _requeue_missing_derived(conn=None) -> int:
    """يُعيد الطابور للسجلات المستوردة كما هي التي لم يصل نصها بعد، فيُستخرج نصها بلا أي طلب من المستخدم.

    فحص الوحدات لا يحتاج قارئ OCR ولا ينتظر مهلة إعادة الإدراج: نص جاهز بلا وحدات
    يُعاد بناء خريطته هنا، وإلا بقي السجل بلا خريطة إلى أن يُفتح البرنامج من جديد.
    """
    own = conn is None
    if own:
        conn = sqlite3.connect(DB_NAME)
    try:
        queued = _requeue_derived_queue(conn) if DERIVED_OCR_ENABLED else 0
        try:
            _index_records_without_units(conn=conn)
        except Exception:
            pass
    finally:
        if own:
            conn.close()
    if queued:
        _ensure_derived_ocr_worker()
    return queued


def _requeue_derived_queue(conn=None) -> int:
    """إدراج السجلات التي لم يصل نصها في طابور القراءة، مرة كل ٣٠ ثانية على الأكثر."""
    now = time.time()
    with _DERIVED_REQUEUE_LOCK:
        if now - _DERIVED_REQUEUE_LAST[0] < 30:
            return 0
        _DERIVED_REQUEUE_LAST[0] = now
    own = conn is None
    if own:
        conn = sqlite3.connect(DB_NAME)
    queued = 0
    ready_without_units = []
    try:
        rows = conn.execute(
            "SELECT id FROM reference_docs WHERE COALESCE(content,'')='' "
            "AND COALESCE(import_mode,'')='as-is' ORDER BY id").fetchall()
        for (ref_id,) in rows:
            ref_id = int(ref_id)
            row = conn.execute(
                "SELECT status FROM reference_derived_text WHERE reference_id=? ORDER BY id DESC LIMIT 1",
                (ref_id,)).fetchone()
            status = str(row[0] or "") if row else ""
            if status == "ready":
                # نص جاهز بلا وحدات = لم يُشتق. وحداته تُبنى من النص المحفوظ بعد إغلاق هذا الاتصال.
                if not _derived_is_complete(conn, ref_id):
                    ready_without_units.append(ref_id)
                continue
            if status == "pending":
                continue
            if status in ("failed", "no_text", "unsupported", "no_file") and ref_id in _DERIVED_REQUEUED_IDS:
                continue
            _DERIVED_REQUEUED_IDS.add(ref_id)
            source = conn.execute(
                "SELECT id, filename FROM reference_sources WHERE reference_id=? ORDER BY id DESC LIMIT 1",
                (ref_id,)).fetchone()
            conn.execute("DELETE FROM reference_derived_text WHERE reference_id=? AND COALESCE(text,'')=''",
                         (ref_id,))
            _derived_queue(conn, ref_id, int(source[0]) if source else 0,
                           str(source[1]) if source else "")
            queued += 1
        if queued:
            conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
    finally:
        if own:
            conn.close()
    for ref_id in ready_without_units:
        _ensure_reference_units(ref_id)
    return queued


def _index_records_without_units(limit: int = 60, conn=None) -> int:
    """سجلات لها نص ولا وحدات لها (استيراد قديم): تُفهرس بلا انتظار أي زر.

    تُقبل وصلة مفتوحة من المستدعي: فتح وصلة SQLCipher جديدة يكلّف نحو عُشر الثانية،
    ولا معنى لأن يدفعها المستخدم في كل فتح للمكتبة.
    """
    own = conn is None
    if own:
        conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute(
            "SELECT r.id FROM reference_docs r WHERE "
            "(COALESCE(r.content,'') <> '' OR EXISTS (SELECT 1 FROM reference_derived_text d "
            "WHERE d.reference_id=r.id AND d.status='ready' AND COALESCE(d.text,'') <> '')) "
            "AND NOT EXISTS (SELECT 1 FROM reference_units u WHERE u.reference_id=r.id) "
            "ORDER BY r.id LIMIT ?", (max(1, int(limit)),)).fetchall()
    except Exception:
        return 0
    finally:
        if own:
            conn.close()
    done = 0
    for (ref_id,) in rows:
        if index_reference_from_best_text(int(ref_id)):
            done += 1
    return done


def _derived_text_for_reference(reference_id: int) -> dict:
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute(
            "SELECT filename, status, note, length(text) FROM reference_derived_text "
            "WHERE reference_id=? ORDER BY id", (reference_id,)).fetchall()
    finally:
        conn.close()
    return {"reference_id": reference_id, "items": [
        {"filename": r[0], "status": r[1], "note": r[2], "chars": int(r[3] or 0)} for r in rows]}


def _derived_search_texts(conn) -> dict:
    """خريطة reference_id -> نص البحث المشتق، للبحث فقط."""
    out = {}
    try:
        rows = conn.execute(
            "SELECT reference_id, search_text FROM reference_derived_text "
            "WHERE status='ready' AND COALESCE(search_text,'') <> ''").fetchall()
    except Exception:
        return out
    for reference_id, text in rows:
        out[int(reference_id)] = out.get(int(reference_id), "") + " " + str(text or "")
    return out


# حالات تعني أن الملف لا نص له: لا اعتماد تلقائي ولا استشهاد به
_DERIVED_FAILED_STATES = ("failed", "no_text", "unsupported", "no_file")


def _index_text_on_connection(conn, reference_id: int, text: str) -> int:
    """يبني وحدات السجل ونص بحثه على نفس الوصلة التي كُتب عليها النص.

    النص ووحداته يُحفظان معًا أو لا يُحفظان: لا لحظة يظهر فيها الصف «جاهزًا» بلا خريطة.
    """
    ref_id = int(reference_id)
    if not str(text or "").strip():
        return 0
    row = conn.execute(
        "SELECT COALESCE(doc_code,''), COALESCE(title,''), COALESCE(folder_path,'') "
        "FROM reference_docs WHERE id=?", (ref_id,)).fetchone()
    if not row:
        return 0
    conn.execute("UPDATE reference_docs SET search_blob=? WHERE id=?",
                 (_library_search_blob(row[0], row[1], row[2], text), ref_id))
    return int(store_reference_units(conn, ref_id, text) or 0)


def _derived_mark(row_id: int, status: str, note: str = "", text: str = "") -> None:
    """يحدّث نص السجل المشتق، ويسقط الاعتماد التلقائي لأي ملف لم يُستخرج نصه.

    المستورد كما هو يدخل معتمدًا، لكن ملفًا بلا نص مستخرج لا يُعتمد ولا يُستشهد به؛
    فإن فشل الاستخراج سقط الاعتماد، وإن نجح بعد إعادة المحاولة عاد.
    """
    conn = sqlite3.connect(DB_NAME)
    reference_id = 0
    previous = ""
    try:
        row = conn.execute(
            "SELECT reference_id, status FROM reference_derived_text WHERE id=?", (row_id,)).fetchone()
        previous = str(row[1] or "") if row else ""
        reference_id = int(row[0]) if row else 0
        conn.execute(
            "UPDATE reference_derived_text SET status=?, note=?, text=?, search_text=?, updated_at=? WHERE id=?",
            (status, str(note or "")[:400], str(text or ""),
             _norm_search_text(text) if text else "",
             datetime.now().isoformat(timespec="seconds"), row_id))
        if reference_id:
            if status in _DERIVED_FAILED_STATES:
                conn.execute(
                    "UPDATE reference_docs SET is_approved=0 WHERE id=? AND COALESCE(import_mode,'')='as-is'",
                    (reference_id,))
            elif status == "ready" and previous in _DERIVED_FAILED_STATES:
                conn.execute(
                    "UPDATE reference_docs SET is_approved=1 WHERE id=? AND COALESCE(import_mode,'')='as-is'",
                    (reference_id,))
            if status == "ready":
                # الوحدات تُبنى قبل الحفظ وعلى نفس الوصلة: الفهرسة على وصلة ثانية كانت تقرأ
                # الصف قبل حفظه فتجد نصًا فارغًا وترجع بلا وحدات، ويبقى الصف «جاهزًا» بلا خريطة.
                _index_text_on_connection(conn, reference_id, text)
        conn.commit()
    finally:
        conn.close()


def _derived_ocr_once(limit: int = 1) -> int:
    """يعالج عنصرًا واحدًا من الطابور: يقرأ الملف المحفوظ ويخزّن نصه المشتق فقط."""
    if not DERIVED_OCR_ENABLED:
        return 0
    if time.time() < _DERIVED_OCR_PAUSE_UNTIL[0]:
        return 0
    conn = sqlite3.connect(DB_NAME)
    try:
        rows = conn.execute(
            "SELECT d.id, d.reference_id, d.filename, s.file_bytes "
            "FROM reference_derived_text d LEFT JOIN reference_sources s ON s.id = d.source_id "
            "WHERE d.status IN ('pending','retry') ORDER BY d.id LIMIT ?", (max(1, int(limit)),)).fetchall()
        try:
            # نص جاهز بلا وحدات: يُعاد بناء وحداته من النص المحفوظ، بلا قراءة ملف ولا OCR.
            stale = [int(r[0]) for r in conn.execute(
                "SELECT DISTINCT d.reference_id FROM reference_derived_text d "
                "WHERE d.status='ready' AND COALESCE(d.text,'') <> '' "
                "AND NOT EXISTS (SELECT 1 FROM reference_units u WHERE u.reference_id=d.reference_id) "
                "ORDER BY d.id LIMIT ?", (max(1, int(limit)),)).fetchall()]
        except Exception:
            stale = []
    finally:
        conn.close()
    rebuilt = 0
    for ref_id in stale:
        with _DERIVED_REINDEX_LOCK:
            if ref_id in _DERIVED_REINDEX_TRIED:
                continue        # جُرّبت في هذا التشغيل: لا دوران بلا نهاية على نص أقصر من وحدة
            _DERIVED_REINDEX_TRIED.add(ref_id)
        if _ensure_reference_units(ref_id):
            rebuilt += 1
    if not rows:
        return rebuilt
    handled = 0
    ocr_skipped = 0
    ocr_down = False
    for row_id, reference_id, filename, payload in rows:
        handled += 1
        ext = os.path.splitext(str(filename or ""))[1].lower()
        if not payload:
            _derived_mark(row_id, "no_file", "الملف الأصلي غير موجود في المخزن")
            continue
        if ocr_down and ext in _OCR_ONLY_EXTS:
            # صور فقط: لا فائدة من إعادة المحاولة في هذه الجولة، والباقي يكمل
            _derived_mark(row_id, "retry", OCR_UNAVAILABLE_NOTE)
            ocr_skipped += 1
            continue
        if ext not in DEPOSIT_ALLOWED_EXTS:
            _derived_mark(row_id, "unsupported", f"لا يمكن استخراج نص من صيغة {ext or 'بلا امتداد'}")
            continue
        try:
            text, _diagnostics = extract_document_for_deposit(bytes(payload), filename)
        except HTTPException as exc:
            if exc.status_code == 503:
                # قارئ OCR غير متاح: نتخطى هذا الملف ونكمل الباقي. التوقف عند أول ملف
                # كان يحجب نص كل الملفات النصية التي بعده في الطابور.
                _derived_mark(row_id, "retry", OCR_UNAVAILABLE_NOTE)
                ocr_skipped += 1
                ocr_down = True
                continue
            _derived_mark(row_id, "failed", str(exc.detail))
            continue
        except Exception as exc:
            _derived_mark(row_id, "failed", f"{type(exc).__name__}: {exc}")
            continue
        if not str(text or "").strip():
            _derived_mark(row_id, "no_text", "لم ينتج استخراج آلي نصًا")
            continue
        _derived_mark(row_id, "ready", "", text)
    if ocr_skipped and ocr_skipped == handled:
        # لا شيء غير الصور في هذه الجولة: نمنح الطابور راحة بدل الدوران بلا نهاية
        _DERIVED_OCR_PAUSE_UNTIL[0] = time.time() + DERIVED_OCR_PAUSE_SECONDS
    return handled + rebuilt


def _derived_ocr_loop() -> None:
    while True:
        try:
            # دفعة لا ملف واحد: ملف ممسوح في أول الطابور كان يحجب كل ما بعده
            if _derived_ocr_once(limit=25) == 0:
                time.sleep(DERIVED_OCR_IDLE_SECONDS)
        except Exception:
            time.sleep(DERIVED_OCR_IDLE_SECONDS)


def _ensure_derived_ocr_worker() -> None:
    """يشغّل عامل OCR خلفيًا مرة واحدة، بلا إنترنت وبلا تعطيل الاستخدام."""
    global _DERIVED_OCR_THREAD
    if not DERIVED_OCR_ENABLED:
        return
    with _DERIVED_OCR_LOCK:
        if _DERIVED_OCR_THREAD is not None and _DERIVED_OCR_THREAD.is_alive():
            return
        worker = threading.Thread(target=_derived_ocr_loop, name="jias-derived-ocr", daemon=True)
        worker.start()
        _DERIVED_OCR_THREAD = worker


def _queue_derived_for_reference(reference_id: int) -> bool:
    """يضع سجلًا مستوردًا كما هو، بلا نص وبلا صف مشتق، في الطابور مرة واحدة في التشغيل."""
    ref_id = int(reference_id)
    if ref_id <= 0 or ref_id in _DERIVED_REQUEUED_IDS:
        return False
    conn = sqlite3.connect(DB_NAME)
    try:
        doc = conn.execute(
            "SELECT COALESCE(content,''), COALESCE(import_mode,'') FROM reference_docs WHERE id=?",
            (ref_id,)).fetchone()
        if not doc or str(doc[0] or "").strip() or str(doc[1] or "") != "as-is":
            return False
        source = conn.execute(
            "SELECT id, filename FROM reference_sources WHERE reference_id=? ORDER BY id DESC LIMIT 1",
            (ref_id,)).fetchone()
        if not source:
            return False
        _DERIVED_REQUEUED_IDS.add(ref_id)
        _derived_queue(conn, ref_id, int(source[0]), str(source[1] or ""))
        conn.commit()
    finally:
        conn.close()
    _ensure_derived_ocr_worker()
    return True


def _heal_derived_reference(reference_id: int) -> None:
    """يصلح حالة الاشتقاق قبل عرضها، فلا تُعرض حالة كاذبة ولا يبقى سجل بلا نص.

    نص جاهز بلا وحدات يُعاد بناء خريطته؛ وسجل مستورد كما هو بلا صف نص أصلًا
    (بعد تفريغ المكتبة وإعادة الإيداع) يُدخل الطابور مرة واحدة.
    """
    ref_id = int(reference_id)
    if ref_id <= 0:
        return
    conn = sqlite3.connect(DB_NAME)
    try:
        text = _derived_ready_text(conn, ref_id)
        units = _reference_unit_count(conn, ref_id)
        rows = conn.execute("SELECT COUNT(*) FROM reference_derived_text WHERE reference_id=?",
                            (ref_id,)).fetchone()
        doc = conn.execute(
            "SELECT COALESCE(content,''), COALESCE(import_mode,''), "
            "(SELECT COUNT(*) FROM reference_sources s WHERE s.reference_id=r.id) "
            "FROM reference_docs r WHERE r.id=?", (ref_id,)).fetchone()
    finally:
        conn.close()
    if text:
        if units == 0:
            _ensure_reference_units(ref_id)
        return
    if not doc or str(doc[0] or "").strip() or str(doc[1] or "") != "as-is":
        return
    if int(rows[0] or 0) or not int(doc[2] or 0):
        return
    _queue_derived_for_reference(ref_id)


@app.get("/api/references/{ref_id}/derived-text")
def get_derived_text(ref_id: int):
    """حالة النص المشتق لسجل: للبحث فقط، وليس نص المرجع.

    الحالة تُصلَح قبل عرضها: صف جاهز بلا وحدات يُعاد بناء وحداته، وسجل بلا صف يُدخل الطابور.
    """
    _heal_derived_reference(ref_id)
    return _derived_text_for_reference(ref_id)


_init_derived_text_table()
_init_import_mode_column()


# ================= تفريغ المكتبة بأمان (قبل إعادة الاستيراد كما هو) =================
CLEAR_LIBRARY_PHRASE = "حذف المكتبة"
_LIBRARY_SCOPE = "doc_type = 'مرجع قانوني مودع للمراجعة'"   # المودَع فقط؛ لا يمس المرجع المبني داخل البرنامج ولا النماذج"


def _library_counts(conn, include_templates: bool = False) -> dict:
    where = "" if include_templates else f"WHERE {_LIBRARY_SCOPE}"
    references = conn.execute(f"SELECT COUNT(*) FROM reference_docs {where}").fetchone()[0]
    files = conn.execute(
        f"SELECT COUNT(*) FROM reference_sources WHERE reference_id IN "
        f"(SELECT id FROM reference_docs {where})").fetchone()[0]
    templates = conn.execute(
        "SELECT COUNT(*) FROM reference_docs WHERE doc_type LIKE '%نموذج استرشادي%'").fetchone()[0]
    # كل ما يظهر في شجرة المكتبة: المستورد + المرجع المبني داخل البرنامج.
    # الرقم هنا كان 3 وفي شاشة المكتبة 4، بلا سطر يشرح الفرق.
    total_references = conn.execute(
        "SELECT COUNT(*) FROM reference_docs WHERE doc_type NOT LIKE '%نموذج استرشادي%'").fetchone()[0]
    return {"references": int(references), "files": int(files), "templates": int(templates),
            "total_references": int(total_references),
            "built_in_references": int(total_references) - int(references)}


def _open_library_conn():
    """اتصال قاعدة بيانات ينتظر قفلًا قصيرًا بدل ما يرمي استثناء فورًا."""
    conn = sqlite3.connect(DB_NAME, timeout=8)
    try:
        conn.execute("PRAGMA busy_timeout = 8000")
    except Exception:
        pass
    return conn


@app.get("/api/legal/clear-preview")
def clear_library_preview():
    """ما سيُحذف بالضبط قبل أي حذف، وما لن يُمس. لا يفشل: يرجّع الحالة والسبب."""
    counts = {"references": 0, "files": 0, "templates": 0}
    ok = True
    note = ""
    try:
        conn = _open_library_conn()
        try:
            counts = _library_counts(conn)
        finally:
            conn.close()
    except Exception as exc:
        ok = False
        note = f"{type(exc).__name__}: {exc}"[:300]
    return {**counts, "ok": ok, "note": note,
            "phrase": CLEAR_LIBRARY_PHRASE,
            "keeps": ["المرجع المبني داخل البرنامج (التعليمات القضائية)", "النماذج الاسترشادية",
                      "القضايا وسجلات الفحص", "المذكرات وصورها",
                      "المراسلات", "الإحصاءات الشهرية", "النسخ الاحتياطية"]}


@app.post("/api/legal/clear-library")
def clear_library(confirm_text: str = Form("")):
    """يحذف سجلات المكتبة وملفاتها المحفوظة فورًا، بلا نسخة احتياطية (طلب العميل الصريح).

    لا يعمل إلا بعبارة التأكيد الحرفية، ولا يمس أي جدول خارج المكتبة.
    لا خيار هنا للنماذج أو غيرها: ما خارج المكتبة لا يُحذف بأي حال.
    """
    if (confirm_text or "").strip() != CLEAR_LIBRARY_PHRASE:
        raise HTTPException(status_code=400, detail=f'اكتب عبارة التأكيد بالحرف: «{CLEAR_LIBRARY_PHRASE}».')
    conn = _open_library_conn()
    try:
        ids = [row[0] for row in conn.execute(
            f"SELECT id FROM reference_docs WHERE {_LIBRARY_SCOPE}").fetchall()]
        if not ids:
            return {"status": "success", "deleted_references": 0, "deleted_files": 0,
                    "message": "المكتبة فارغة أصلًا؛ لم يُحذف شيء."}
        files = conn.execute(
            "SELECT COUNT(*) FROM reference_sources WHERE reference_id IN "
            f"(SELECT id FROM reference_docs WHERE {_LIBRARY_SCOPE})").fetchone()[0]
        for ref_id in ids:
            conn.execute("DELETE FROM reference_sources WHERE reference_id = ?", (ref_id,))
            for table in ("reference_units", "reference_derived_text"):
                try:
                    conn.execute(f"DELETE FROM {table} WHERE reference_id = ?", (ref_id,))
                except sqlite3.OperationalError:
                    pass
            conn.execute("DELETE FROM reference_docs WHERE id = ?", (ref_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"status": "success",
            "deleted_references": len(ids),
            "deleted_files": int(files or 0),
            "message": (f"حُذف {len(ids)} سجلًا و{int(files or 0)} ملفًا محفوظًا من المكتبة فقط. "
                        "بقيت القضايا والفحوص والمذكرات والمراسلات والإحصاءات والنماذج كما هي.")}
