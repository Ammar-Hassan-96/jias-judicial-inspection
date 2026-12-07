# -*- coding: utf-8 -*-
"""مراجعة أرشيف ZIP ثم إيداعه.

الأرشيف يُرفع مرة واحدة فقط: المراجعة تحفظه على القرص وتعيد ملخصًا مرقّمًا (اسم، حجم، نوع،
مقتطف قصير) بدل النص الكامل لكل مستند، والإيداع يقرأ نفس الأرشيف المحفوظ بدل رفعه مرة ثانية.
"""
import shutil

ZIP_STAGE_DIR = os.path.join(DATA_DIR, "zip_staging")
ZIP_STAGE_TTL_SECONDS = int(float(os.environ.get("JIAS_ZIP_STAGE_TTL_HOURS", "6")) * 3600)
ZIP_REVIEW_PAGE_SIZE = max(5, min(int(os.environ.get("JIAS_ZIP_REVIEW_PAGE_SIZE", "40")), 100))
ZIP_REVIEW_EXCERPT_CHARS = max(60, min(int(os.environ.get("JIAS_ZIP_REVIEW_EXCERPT", "220")), 600))
ZIP_REVIEW_MAX_MB = max(1, int(float(os.environ.get("JIAS_ZIP_REVIEW_MAX_MB", str(MAX_UPLOAD_MB)))))
ZIP_REVIEW_MAX_BYTES = ZIP_REVIEW_MAX_MB * 1024 * 1024
ZIP_STREAM_RAM_MARGIN_BYTES = 512 * 1024 * 1024   # هامش الذاكرة المطلوب فوق حجم الأرشيف
_ZIP_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")


def _zip_stage_cleanup() -> None:
    """يحذف جلسات المراجعة القديمة حتى لا تتراكم أرشيفات منسية على القرص."""
    try:
        if not os.path.isdir(ZIP_STAGE_DIR):
            return
        now = time.time()
        for name in os.listdir(ZIP_STAGE_DIR):
            path = os.path.join(ZIP_STAGE_DIR, name)
            try:
                if os.path.isdir(path) and now - os.path.getmtime(path) > ZIP_STAGE_TTL_SECONDS:
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                continue
    except Exception:
        pass


def _zip_stage_paths(token: str) -> tuple:
    if not _ZIP_TOKEN_RE.match(str(token or "")):
        raise HTTPException(status_code=404, detail="جلسة مراجعة الأرشيف غير موجودة أو انتهت. أعد اختيار الملف.")
    folder = os.path.join(ZIP_STAGE_DIR, token)
    return folder, os.path.join(folder, "archive.zip"), os.path.join(folder, "docs.jsonl"), os.path.join(folder, "meta.json")


def _zip_stage_meta(token: str) -> dict:
    folder, archive_path, docs_path, meta_path = _zip_stage_paths(token)
    if not (os.path.isfile(archive_path) and os.path.isfile(docs_path) and os.path.isfile(meta_path)):
        raise HTTPException(status_code=404, detail="جلسة مراجعة الأرشيف غير موجودة أو انتهت. أعد اختيار الملف.")
    try:
        with open(meta_path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        raise HTTPException(status_code=410, detail="تعذرت قراءة جلسة مراجعة الأرشيف. أعد اختيار الملف.") from exc


def _zip_stage_drop(token: str) -> None:
    try:
        folder, _, _, _ = _zip_stage_paths(token)
    except HTTPException:
        return
    shutil.rmtree(folder, ignore_errors=True)


def _excerpt(text: str, limit: int = ZIP_REVIEW_EXCERPT_CHARS) -> str:
    lines = [line.strip() for line in str(text or "").splitlines()]
    body = [line for line in lines if line and not (line.startswith("[") and line.endswith("]"))]
    flat = re.sub(r"\s+", " ", " ".join(body or lines)).strip()
    return flat[:limit] + ("…" if len(flat) > limit else "")


def _stage_paths_new(filename: str) -> tuple:
    """مجلد جلسة مراجعة جديد باسم عشوائي، ومسار الأرشيف داخله."""
    _zip_stage_cleanup()
    token = secrets.token_hex(16)
    folder, archive_path, _, _ = _zip_stage_paths(token)
    os.makedirs(folder, exist_ok=True)
    return token, folder, archive_path


def _stage_archive_path(archive_path: str, token: str, filename: str, byte_size: int) -> dict:
    """يحصي ملفات الأرشيف من الملف المحفوظ على القرص، عضوًا عضوًا: الأرشيف كله لا يدخل الذاكرة."""
    _, _, docs_path, meta_path = _zip_stage_paths(token)
    total = 0
    folder_count = set()
    duplicate_matches = 0
    conn = sqlite3.connect(DB_NAME)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            names = zip_document_names(archive)     # فحوص الأمان: العدد والحجم ونسبة الضغط والمسارات
            if not names:
                raise HTTPException(status_code=422, detail="ملف ZIP لا يحتوي ملفات.")
            with open(docs_path, "w", encoding="utf-8") as out:
                for source in names:
                    member = safe_zip_read(archive, source)
                    digest = hashlib.sha256(member).hexdigest()
                    matches = _asis_duplicate_matches(conn, digest)
                    if matches:
                        duplicate_matches += 1
                    out.write(json.dumps({"source": source, "size": len(member),
                                          "sha256": digest, "duplicate_matches": matches},
                                         ensure_ascii=False) + "\n")
                    total += 1
                    folder_count.add(_library_folder_of(source))
                    del member
    finally:
        conn.close()
    if not total:
        raise HTTPException(status_code=422, detail="ملف ZIP لا يحتوي ملفات.")
    meta = {"filename": str(filename or ""), "byte_size": int(byte_size or 0), "total": total,
            "folder_count": len(folder_count), "duplicate_matches": duplicate_matches,
            "failures": [], "created_at": datetime.now().isoformat(timespec="seconds")}
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    return {"token": token, **meta}


def _stage_guard(folder: str, work):
    """ينفّذ التحضير، ويمسح مجلد الجلسة لو فشل، ويحوّل أخطاء الأرشيف لرسائل مفهومة."""
    try:
        return work()
    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except zipfile.BadZipFile as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=422, detail="ملف ZIP تالف أو غير مكتمل. أعد ضغط الملفات ثم حاول مجددًا.") from exc
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def stage_zip_stream(stream, filename: str) -> dict:
    """يكتب الرفع إلى قرص مؤقت قطعة قطعة، ثم يحصي ملفاته من القرص. الذاكرة ثابتة مهما كان حجم الأرشيف."""
    token, folder, archive_path = _stage_paths_new(filename)

    def work():
        written = 0
        stream.seek(0)
        with open(archive_path, "wb") as out:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                written += len(chunk)
        return _stage_archive_path(archive_path, token, filename, written)

    return _stage_guard(folder, work)


def stage_zip_archive(payload: bytes, filename: str) -> dict:
    """نفس التحضير لكن من بايتات جاهزة في الذاكرة (يبقى للاختبارات وللمسارات القديمة)."""
    token, folder, archive_path = _stage_paths_new(filename)

    def work():
        with open(archive_path, "wb") as fh:
            fh.write(payload)
        return _stage_archive_path(archive_path, token, filename, len(payload))

    return _stage_guard(folder, work)


def zip_review_page(token: str, page: int = 1, page_size: int = 0) -> dict:
    """صفحة واحدة من قائمة الملفات: الاسم والحجم والنوع والمسار، بلا أي نص."""
    meta = _zip_stage_meta(token)
    _, _, docs_path, _ = _zip_stage_paths(token)
    size = page_size or ZIP_REVIEW_PAGE_SIZE
    size = max(5, min(int(size), 100))
    total = int(meta.get("total") or 0)
    pages = max(1, math.ceil(total / size)) if total else 1
    page = max(1, min(int(page or 1), pages))
    start = (page - 1) * size
    files = []
    with open(docs_path, encoding="utf-8") as fh:
        for index, line in enumerate(fh):
            if index < start:
                continue
            if index >= start + size:
                break
            try:
                row = json.loads(line)
            except Exception:
                continue
            name = os.path.basename(str(row.get("source") or ""))
            files.append({
                "name": name,
                "source": row.get("source") or name,
                "folder": _library_folder_of(str(row.get("source") or "")),
                "type": os.path.splitext(name)[1].lower().lstrip(".") or "بلا امتداد",
                "size": int(row.get("size") or 0),
                "duplicate_matches": int(row.get("duplicate_matches") or 0),
                "excerpt": "",
                "chars": 0,
            })
    return {"token": token, "filename": meta.get("filename") or "", "total": total,
            "page": page, "page_size": size, "pages": pages, "start_index": start + 1,
            "files": files, "duplicate_matches": int(meta.get("duplicate_matches") or 0),
            "failures": meta.get("failures") or []}


def _deposit_staged_zip_session(token: str, replace_old: bool = False) -> dict:
    """استيراد الأرشيف المحفوظ كما هو: لا رفع ثانٍ، ولا تخطي مكرر، ولا نص بديل."""
    meta = _zip_stage_meta(token)
    _, archive_path, docs_path, _ = _zip_stage_paths(token)
    saved = skipped = 0
    duplicates, failures = [], []
    folders = set()
    replaced = 0
    conn = sqlite3.connect(DB_NAME)
    try:
        if replace_old:
            replaced = _purge_legacy_deposits(conn)["deleted"]
        with zipfile.ZipFile(archive_path) as archive:
            with open(docs_path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        row = json.loads(line)
                    except Exception:
                        continue
                    source = str(row.get("source") or "")
                    if not source:
                        continue
                    try:
                        payload = safe_zip_read(archive, source)
                    except Exception as exc:
                        failures.append(f"{os.path.basename(source)}: {exc}")
                        continue
                    folder = _library_folder_of(source)
                    folders.add(folder)
                    _insert_library_entry(conn, folder, os.path.basename(source), payload, duplicates)
                    saved += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    _zip_stage_drop(token)
    _ensure_derived_ocr_worker()
    return _library_deposit_summary(saved, skipped, len(folders), duplicates, failures, replaced)


@app.get("/api/upload-limits")
def get_upload_limits():
    """الحدود الفعلية كما هي مفعّلة الآن، حتى تُقال للمستخدم بأرقامها لا بتخمين."""
    return {"max_upload_mb": MAX_UPLOAD_MB, "zip_max_entries": ZIP_MAX_ENTRIES,
            "zip_max_total_mb": int(ZIP_MAX_TOTAL_BYTES // (1024 * 1024)),
            "zip_review_max_mb": ZIP_REVIEW_MAX_MB, "pdf_max_pages": PDF_MAX_PAGES,
            "review_page_size": ZIP_REVIEW_PAGE_SIZE}


@app.post("/api/document-review/zip-review")
async def review_zip_archive(file: UploadFile = File(...)):
    """مراجعة أرشيف المكتبة: رفع واحد، وملخص مرقّم، ورسالة صريحة لو الأرشيف أكبر من الحد."""
    if not file or not file.filename:
        raise HTTPException(status_code=422, detail="اختر ملف ZIP أولاً.")
    if os.path.splitext(os.path.basename(file.filename))[1].lower() != ".zip":
        raise HTTPException(status_code=415, detail="اختر ملف ZIP للمراجعة.")
    stream = file.file
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    if size > ZIP_REVIEW_MAX_BYTES:
        raise HTTPException(status_code=413, detail=(
            f"أرشيف ZIP حجمه {size // (1024 * 1024)} ميجابايت، والحد الأقصى للمراجعة والرفع "
            f"{limit_text(ZIP_REVIEW_MAX_MB)}. قسّم المكتبة إلى أرشيفات أصغر (نحو 200 ملف أو 300 ميجابايت "
            "لكل أرشيف) وارفعها واحدًا بعد الآخر؛ الملفات التي رُفعت من قبل تُتخطى تلقائيًا فلن يتكرر شيء."))
    # الأرشيف يُكتب على القرص أولًا ثم يُقرأ عضوًا عضوًا، فالمطلوب من الذاكرة هامش ثابت لا ثلاثة أمثال الحجم.
    free = _available_ram_bytes()
    if free is not None and size + ZIP_STREAM_RAM_MARGIN_BYTES > free:
        raise HTTPException(status_code=413, detail=(
            f"الذاكرة المتاحة الآن ({free // (1024 * 1024)} ميجابايت) لا تكفي لمراجعة أرشيف "
            f"({size // (1024 * 1024)} ميجابايت) بأمان. أغلق البرامج الأخرى أو قسّم الأرشيف إلى أجزاء أصغر."))
    staged = await asyncio.to_thread(stage_zip_stream, stream, os.path.basename(file.filename))
    page = zip_review_page(staged["token"], 1)
    page["notice"] = ("هذه قائمة مستندات الأرشيف ومقتطف من كل مستند. النص الكامل محفوظ في المنظومة "
                      "ويبقى كل سجل بانتظار مراجعة الأصل قبل الاعتماد.")
    return page


@app.get("/api/document-review/zip-review/{token}")
def read_zip_review_page(token: str, page: int = 1, page_size: int = 0):
    return zip_review_page(token, page, page_size)


@app.delete("/api/document-review/zip-review/{token}")
def drop_zip_review(token: str):
    _zip_stage_drop(token)
    return {"status": "success", "deleted": True}
