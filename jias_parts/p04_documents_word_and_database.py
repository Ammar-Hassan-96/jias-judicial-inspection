def trim_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n[... تم اقتطاع باقي النص لتجاوز الحد المسموح لسعة المحرك المحلي ...]"

# ---------------- Word: اتجاه عربي صحيح (RTL) ----------------
def make_doc_rtl(doc):
    try:
        normal = doc.styles["Normal"]
        normal.font.name = "Traditional Arabic"
        normal.font.size = Pt(14)
        rpr = normal.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        rfonts.set(qn("w:cs"), "Traditional Arabic")
        rfonts.set(qn("w:ascii"), "Traditional Arabic")
        rfonts.set(qn("w:hAnsi"), "Traditional Arabic")
        szcs = OxmlElement("w:szCs")
        szcs.set(qn("w:val"), "28")
        rpr.append(szcs)
    except Exception:
        pass
    for p in doc.paragraphs:
        p.alignment = None  # في الفقرة RTL يكون الافتراضي هو اليمين
        ppr = p._p.get_or_add_pPr()
        if ppr.find(qn("w:bidi")) is None:
            ppr.insert(0, OxmlElement("w:bidi"))
        for r in p.runs:
            rp = r._r.get_or_add_rPr()
            if rp.find(qn("w:rtl")) is None:
                rp.append(OxmlElement("w:rtl"))

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # 1. جدول الخزنة
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vault (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            password TEXT NOT NULL
        )
    """)
    
    # 2. جدول أعمال المنظومة
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS work_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            reference_no TEXT,
            title TEXT NOT NULL,
            branch TEXT,
            content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 3. جدول المراجع والنماذج (الفهرس الذكي)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reference_docs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_type TEXT NOT NULL,
            sub_category TEXT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            topic_tags TEXT DEFAULT '',
            effective_from TEXT DEFAULT '',
            effective_to TEXT DEFAULT '',
            target_doc_type TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            is_approved INTEGER DEFAULT 0,
            folder_path TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Preserve uploaded originals inside the encrypted SQLCipher vault. The extracted
    # text remains the searchable/indexed representation; one record may have many
    # source files (for example, a reviewed ZIP batch).
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reference_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
            sha256 TEXT NOT NULL,
            file_bytes BLOB NOT NULL,
            folder_path TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(reference_id) REFERENCES reference_docs(id) ON DELETE CASCADE
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_reference_sources_ref ON reference_sources(reference_id)")

    # Human-reviewed PDF page text is bound to the exact encrypted-vault source hash.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pdf_page_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_sha256 TEXT NOT NULL,
            source_name TEXT NOT NULL,
            page_number INTEGER NOT NULL CHECK(page_number > 0),
            decision TEXT NOT NULL CHECK(decision IN ('approved','ignored')),
            reviewed_text TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(source_sha256, source_name, page_number)
        )
    """)
    
    # ترقية تلقائية للأعمدة الجديدة في حال وجود قاعدة بيانات قديمة
    new_columns = [
        ("topic_tags", "TEXT DEFAULT ''"),
        ("effective_from", "TEXT DEFAULT ''"),
        ("effective_to", "TEXT DEFAULT ''"),
        ("target_doc_type", "TEXT DEFAULT ''"),
        ("is_active", "INTEGER DEFAULT 1"),
        ("is_approved", "INTEGER DEFAULT 0"),
        # مسار الفولدر داخل المكتبة كما كان في الأرشيف المرفوع (فارغ = جذر المكتبة)
        ("folder_path", "TEXT DEFAULT ''")
    ]
    for col_name, col_type in new_columns:
        try:
            cursor.execute(f"ALTER TABLE reference_docs ADD COLUMN {col_name} {col_type}")
        except sqlite3.OperationalError:
            pass  # العمود موجود بالفعل
    # مسار الفولدر للملف الأصلي المحفوظ، ليبقى لمكتبة ZIP ترتيبها كما في الأرشيف
    try:
        cursor.execute("ALTER TABLE reference_sources ADD COLUMN folder_path TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # العمود موجود بالفعل
            
    conn.commit()
    conn.close()

init_db()

# إزالة طبقة قانون الترقيات (أُلغيت بطلب الجهة): تُحذف السجلات الخمسة التي كان البرنامج يودعها بنفسه
# فقط، ويُطابق العنوان وبصمة المحتوى معًا. أي مرجع أودعه المستخدم — ولو بنفس النوع والتصنيف — يبقى كما هو.
# وتعمل مرة واحدة فقط، بعلامة محفوظة في قاعدة البيانات.
_REMOVED_LAW_LAYER_SEED = [
    ("المادة 49 من قانون السلطة القضائية 46 لسنة 1972 — الترقية والكفاية الممتازة",
     "aa3a5b7af03997799c28564f7a57e3b33bcf1b91128e30f89a9305540f0f85df"),
    ("المادة 78 من قانون السلطة القضائية 46 لسنة 1972 — إدارة التفتيش وتقدير الكفاية",
     "879eb472aa6278a3315d1f1d2231c340e1cecce7ac87841cf378ab749f251099"),
    ("المادة 79 من قانون السلطة القضائية 46 لسنة 1972 — الإخطار بالتقدير والتظلم والتخطي",
     "e3a7280421f52e5c8c8f1fb64eb914469367bc899663af4af2d196e358e8f39d"),
    ("المادة 80 من قانون السلطة القضائية 46 لسنة 1972 — تقديم التظلم",
     "2792eb26ace39825226a8cf14c539d97ff8c445385ed17f9d005a32ee60a64ff"),
    ("المادة 81 من قانون السلطة القضائية 46 لسنة 1972 — الفصل في التظلم",
     "4980e57cb5bb17fffdc116836637220d936e80ca5cd4639203feb53b5deb68bf"),
]
_REMOVED_LAW_LAYER_MARK = "removed_promotion_law_layer_v1"
_REMOVED_LAW_LAYER_SUB = "قانون السلطة القضائية 46 لسنة 1972"


def _remove_promotion_law_layer():
    conn = sqlite3.connect(DB_NAME)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS app_seed_state (seed_key TEXT PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        if conn.execute("SELECT 1 FROM app_seed_state WHERE seed_key=?", (_REMOVED_LAW_LAYER_MARK,)).fetchone():
            return
        for title, digest in _REMOVED_LAW_LAYER_SEED:
            row = conn.execute(
                "SELECT id, content FROM reference_docs WHERE title=? AND doc_type='نص قانوني' AND sub_category=?",
                (title, _REMOVED_LAW_LAYER_SUB)).fetchone()
            if not row:
                continue
            if hashlib.sha256((row[1] or "").encode("utf-8")).hexdigest() != digest:
                continue   # النص تغيّر عن الذي ودّعه البرنامج: ليس سجلنا، فلا يُمس
            conn.execute("DELETE FROM reference_docs WHERE id=?", (row[0],))
        conn.execute("DROP TABLE IF EXISTS promotion_law_records")
        conn.execute("INSERT INTO app_seed_state (seed_key) VALUES (?)", (_REMOVED_LAW_LAYER_MARK,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_remove_promotion_law_layer()

def _insert_reference_sources(conn, reference_id: int, sources: list[dict]) -> None:
    for source in sources:
        payload = bytes(source.get("file_bytes") or b"")
        if not payload:
            continue
        filename = str(source.get("filename") or "ملف المصدر").replace("\\", "/").split("/")[-1]
        folder_path = str(source.get("folder_path") or "").replace("\\", "/").strip("/").strip()
        mime_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        conn.execute(
            "INSERT INTO reference_sources (reference_id, filename, mime_type, sha256, file_bytes, folder_path) VALUES (?, ?, ?, ?, ?, ?)",
            (reference_id, filename, mime_type, hashlib.sha256(payload).hexdigest(), payload, folder_path),
        )

class VaultAuth(BaseModel):
    password: str

class ReferenceApprovalRequest(BaseModel):
    approved: bool
    confirm_reviewed: bool

class ReferenceContentUpdateRequest(BaseModel):
    content: str
    confirm_source_reviewed: bool

class WorkItemCreate(BaseModel):
    category: str
    reference_no: str = ""
    title: str
    branch: str = ""
    content: str = ""

# --- دوال استخراج النصوص والاسترجاع الذكي المحلي (RAG) ---
def extract_text_from_upload(file_bytes: bytes, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    try:
        if ext == ".pdf":
            return extract_text_from_pdf_checked(file_bytes)[0]
        elif ext in (".xlsx", ".xlsm", ".pptx"):
            import office_text
            import xml.etree.ElementTree as _ET
            try:
                return office_text.office_text(file_bytes, filename)
            except (zipfile.BadZipFile, _ET.ParseError) as exc:
                kind = "PowerPoint" if ext == ".pptx" else "Excel"
                raise HTTPException(status_code=422, detail=(
                    f"تعذّر فتح ملف {kind} ({os.path.basename(filename)}): الملف تالف أو غير مكتمل. "
                    "افتحه في برنامجه واحفظه من جديد ثم أعد الرفع.")) from exc
        elif ext == ".docx":
            # المستند كامل من XML: يشمل ما لا تعرضه d.paragraphs (جداول، صناديق نص، رؤوس وتذييلات)
            try:
                full = _docx_xml_text(file_bytes)
            except Exception:
                full = ""
            if len(full.strip()) >= 40:
                return full
            d = docx.Document(io.BytesIO(file_bytes))
            parts = [p.text for p in d.paragraphs if p.text.strip()]
            for table in d.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            return "\n".join(parts)
        elif ext == ".txt":
            raw = file_bytes
            for enc in ("utf-8-sig", "cp1256", "utf-8"):
                try:
                    return raw.decode(enc)
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", errors="ignore")
    except HTTPException:
        raise
    except Exception:
        return ""
    return ""

from arabic_text import normalize_ar, tokenize_ar  # moved to arabic_text.py (no behavior change)

def retrieve_smart_context(conn, query_text: str, target_doc_type: str, incident_date: str = "") -> dict:
    cursor = conn.cursor()
    
    # 1. جلب النصوص القانونية والمآخذ السارية
    cursor.execute("""
        SELECT id, doc_type, sub_category, title, content, topic_tags, effective_from, effective_to 
        FROM reference_docs 
        WHERE doc_type NOT LIKE '%نموذج استرشادي%' AND is_active = 1 AND is_approved = 1
    """)
    legal_docs = [row for row in cursor.fetchall()
                  if not ie._experimental_reference(row[3], row[4])]

    chunks = []
    temporal_alerts = []

    for r_id, doc_type, sub_cat, title, content, tags, eff_from, eff_to in legal_docs:
        # الفلترة والتحقق الزمني (إذا توفر تاريخ للواقعة)
        if incident_date:
            if eff_from and incident_date < eff_from:
                temporal_alerts.append(f"⚠️ تم استبعاد ({title}) لأنه صدر بتاريخ {eff_from} وهو لاحق لتاريخ الواقعة ({incident_date}).")
                continue
            if eff_to and incident_date > eff_to:
                temporal_alerts.append(f"⚠️ تم استبعاد ({title}) لانتهاء العمل به في {eff_to} قبل تاريخ الواقعة ({incident_date}).")
                continue

        paragraphs = [p.strip() for p in content.split("\n\n") if len(p.strip()) > 35]
        if not paragraphs:
            paragraphs = [content[i:i+1200] for i in range(0, len(content), 1000)]
        # تقسيم الفقرات الطويلة حتى لا تلتهم سعة المحرك المحلي
        split_paragraphs = []
        for p in paragraphs:
            if len(p) > 1500:
                split_paragraphs.extend(p[i:i+1400] for i in range(0, len(p), 1200))
            else:
                split_paragraphs.append(p)
        paragraphs = split_paragraphs

        for p in paragraphs:
            # دمج الكلمات المفتاحية (Tags) لرفع دقة مطابقة الموضوع
            enriched_text = f"{tags} {title} {p}"
            chunks.append({
                "type": sub_cat or doc_type,
                "title": title,
                "eff_from": eff_from or "سارٍ",
                "text": p,
                "search_blob": enriched_text
            })

    legal_context_parts = []
    if chunks:
        # استرجاع محلي محسّن من المكتبة المعتمدة فقط (retrieval.py): BM25 + مقاطع الحروف، أعلى 4 مقاطع بحدّ صلة
        hits = retrieval.rank([c["search_blob"] for c in chunks], f"{target_doc_type} {query_text[:1500]}", k=4)
        for idx, _score in hits:
            c = chunks[idx]
            legal_context_parts.append(
                f"• [المصدر: {c['type']} | {c['title']} | السريان: {c['eff_from']}]\n{c['text']}"
            )

    # 2. اختيار النموذج الاسترشادي المطابق لنوع المحرر المطلوب بدقة
    cursor.execute("""
        SELECT title, content FROM reference_docs 
        WHERE doc_type LIKE '%نموذج استرشادي%' AND is_active = 1 AND is_approved = 1
        AND (target_doc_type LIKE ? OR sub_category LIKE ? OR title LIKE ?)
        ORDER BY id DESC
    """, (f"%{target_doc_type}%", f"%{target_doc_type}%", f"%{target_doc_type}%"))

    matched_template = next(
        (row for row in cursor.fetchall()
         if not ie._experimental_reference(row[0], row[1])),
        None)

    template_structure = (
        f"=== الهيكل النمطي وأسلوب الصياغة من النموذج ({matched_template[0]}) ===\n{matched_template[1][:1200]}"
        if matched_template else "لم يُعثر في النماذج الاسترشادية المودعة بالمنظومة على نموذج مطابق؛ اعرض هيكلاً عاماً للمراجعة ولا تدّعِ اتباع نموذج معتمد."
    )

    return {
        "legal_basis": "\n\n".join(legal_context_parts) if legal_context_parts else "لم يُعثر في محتوى المكتبة القانونية المودع بالمنظومة على سند مطابق؛ لا يعني ذلك انتفاء مرجع خارجها. لا تختلق نصوصاً أو أرقام مواد أو تدّعِ ثبوت مأخذ قانوني.",
        "template_structure": template_structure,
        "temporal_alerts": "\n".join(temporal_alerts)
    }

# --- مسارات الخزنة ---
@app.get("/api/vault/status")
def check_vault_status():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT password FROM vault LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    return {"is_configured": bool(row)}

PBKDF2_ITERATIONS = 200_000

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt}${dk.hex()}"

def check_password(password: str, stored: str) -> bool:
    if stored.startswith("pbkdf2$"):
        try:
            _, iters, salt, hexhash = stored.split("$")
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters))
            return hmac.compare_digest(dk.hex(), hexhash)
        except Exception:
            return False
    # كلمة مرور قديمة محفوظة كنص صريح (يتم ترقيتها تلقائياً عند أول دخول ناجح)
    return hmac.compare_digest(password.encode("utf-8"), stored.encode("utf-8"))

def new_session_token() -> str:
    _purge_sessions()
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = time.time() + SESSION_TTL_SECONDS
    return token

@app.post("/api/vault/setup-or-verify")
def verify_vault(auth: VaultAuth, request: Request):
    now = time.time()
    remote = bool(request.client and not lan_access.is_local_client(request.client.host))
    if LOGIN_STATE["locked_until"] > now:
        wait = int(LOGIN_STATE["locked_until"] - now) + 1
        raise HTTPException(status_code=429, detail=f"محاولات كثيرة خاطئة. انتظر {wait} ثانية ثم أعد المحاولة.")

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, password FROM vault LIMIT 1")
    row = cursor.fetchone()

    if not row:
        if remote:
            conn.close()
            raise HTTPException(status_code=403, detail="إنشاء الخزنة لأول مرة يتم من شاشة الحاسوب نفسه فقط.")
        if len(auth.password) < 10:
            conn.close()
            raise HTTPException(status_code=400, detail="كلمة المرور الجديدة يجب ألا تقل عن 10 أحرف.")
        cursor.execute("INSERT INTO vault (password) VALUES (?)", (hash_password(auth.password),))
        conn.commit()
        conn.close()
        LOGIN_STATE.update({"fails": 0, "locked_until": 0.0})
        return {"status": "success", "message": "تم إنشاء كلمة المرور بنجاح", "token": new_session_token()}

    vault_id, saved_pass = row
    if check_password(auth.password, saved_pass):
        if not saved_pass.startswith("pbkdf2$"):
            cursor.execute("UPDATE vault SET password=? WHERE id=?", (hash_password(auth.password), vault_id))
            conn.commit()
        conn.close()
        LOGIN_STATE.update({"fails": 0, "locked_until": 0.0})
        return {"status": "success", "message": "تم فتح الخزنة بنجاح", "token": new_session_token()}

    conn.close()
    LOGIN_STATE["fails"] += 1
    if LOGIN_STATE["fails"] >= 5:
        # Stronger on the network: a 5 minute stop for devices on Wi-Fi, 30 seconds on this computer.
        LOGIN_STATE.update({"fails": 0, "locked_until": time.time() + (300 if remote else 30)})
    raise HTTPException(status_code=401, detail="كلمة المرور غير صحيحة")

@app.post("/api/vault/lock")
def lock_vault(request: Request):
    SESSIONS.pop(request.headers.get("X-Vault-Token", ""), None)
    return {"status": "success"}


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str

MIN_PASSWORD_LENGTH = 10

@app.post("/api/vault/change-password")
def change_vault_password(payload: PasswordChangeRequest, request: Request):
    """تغيير كلمة مرور الدخول من داخل البرنامج: الحالية ثم الجديدة مرتين.
    الخزنة مشفرة بمفتاح منفصل محفوظ على الجهاز، فالتغيير لا يمس البيانات ولا يحتاج إعادة تشفير."""
    now = time.time()
    if LOGIN_STATE["locked_until"] > now:
        wait = int(LOGIN_STATE["locked_until"] - now) + 1
        raise HTTPException(status_code=429, detail=f"محاولات كثيرة خاطئة. انتظر {wait} ثانية ثم أعد المحاولة.")
    token = request.headers.get("X-Vault-Token", "")
    conn = sqlite3.connect(DB_NAME)
    try:
        row = conn.execute("SELECT id, password FROM vault LIMIT 1").fetchone()
        if not row:
            raise HTTPException(status_code=409, detail="لا توجد كلمة مرور محفوظة في هذه الخزنة.")
        vault_id, saved = row
        if not check_password(payload.current_password or "", saved):
            LOGIN_STATE["fails"] += 1
            if LOGIN_STATE["fails"] >= 5:
                LOGIN_STATE.update({"fails": 0, "locked_until": now + 30})
            raise HTTPException(status_code=401, detail="كلمة المرور الحالية غير صحيحة. لم يتغير شيء.")
        fresh = payload.new_password or ""
        if fresh != (payload.confirm_password or ""):
            raise HTTPException(status_code=400, detail="كلمتا المرور الجديدتان غير متطابقتين. لم يتغير شيء.")
        if len(fresh) < MIN_PASSWORD_LENGTH:
            raise HTTPException(status_code=400, detail="كلمة المرور الجديدة يجب ألا تقل عن 10 أحرف. لم يتغير شيء.")
        if check_password(fresh, saved):
            raise HTTPException(status_code=400, detail="كلمة المرور الجديدة مطابقة للحالية. اختر كلمة مختلفة.")
        conn.execute("UPDATE vault SET password=? WHERE id=?", (hash_password(fresh), vault_id))
        conn.commit()
    finally:
        conn.close()
    LOGIN_STATE.update({"fails": 0, "locked_until": 0.0})
    for other in [t for t in list(SESSIONS) if t != token]:
        SESSIONS.pop(other, None)
    return {"status": "success", "message": "تم تغيير كلمة المرور. استخدم الكلمة الجديدة في الدخول القادم."}

@app.get("/api/system/health")
async def system_health():
    """Local readiness only; a missing local model never blocks the non-AI UI."""
    database_encrypted = False
    try:
        with closing(sqlite3.connect(DB_NAME)) as conn:
            cipher_row = conn.execute("PRAGMA cipher_version").fetchone()
        database_encrypted = bool(cipher_row and cipher_row[0])
    except Exception:
        database_encrypted = False

    # عدّادات المكتبة تُحسب من نفس صفوف شجرة المكتبة وبنفس تعريفها، فلا تقول جملة الحالة
    # «لا يوجد مرجع مؤهل» بينما القائمة تعرض سجلات معتمدة.
    reference_count = template_count = 0
    excluded_reference_count = excluded_template_count = 0
    pending_reference_count = pending_template_count = 0
    library_total = library_eligible = library_unapproved = library_inactive = 0
    imported_reference_count = human_approved_reference_count = 0
    library_counts_error = ""
    try:
        with closing(sqlite3.connect(DB_NAME)) as conn:
            documents = conn.execute(
                "SELECT COALESCE(doc_type,''), COALESCE(title,''), COALESCE(content,''), "
                "COALESCE(is_active,0), COALESCE(is_approved,0), COALESCE(import_mode,'') "
                "FROM reference_docs").fetchall()
        library_total = 0
        active_documents = [row for row in documents if row[3]]
        reference_counts = ie.reference_readiness_counts(active_documents)
        reference_count = reference_counts["active_legal_reference_count"]
        template_count = reference_counts["active_reference_template_count"]
        excluded_reference_count = reference_counts["excluded_training_reference_count"]
        excluded_template_count = reference_counts["excluded_training_template_count"]
        pending_reference_count = reference_counts["pending_legal_reference_count"]
        pending_template_count = reference_counts["pending_reference_template_count"]
        for doc_type, title, content, active, approved, import_mode in documents:
            if 'نموذج استرشادي' in doc_type:
                continue
            # «المراجع القانونية» لا تشمل النماذج الاسترشادية: كانت تُحسب معها فيظهر «المكتبة فيها 7 سجل»
            # بينما المكتبة القانونية نفسها لا تعرض إلا غير النماذج.
            library_total += 1
            if not active:
                library_inactive += 1
                continue
            if ie._experimental_reference(title, content):
                continue
            if approved:
                library_eligible += 1
                # المستورد كما هو يُعتمد آليًا من لحظة الاستيراد (قرار العميل)؛ فلا يوصف بأنه «اعتماد بشري».
                if (import_mode or "") == "as-is":
                    imported_reference_count += 1
                else:
                    human_approved_reference_count += 1
            else:
                library_unapproved += 1
    except Exception as exc:
        library_counts_error = f"{type(exc).__name__}: {exc}"

    ocr_ready = False
    ocr_languages = []
    try:
        pytesseract, _ = _prepare_tesseract()
        # بمجلد بيانات البرنامج نفسه لا بمجلد تثبيت الجهاز: ذاك قد يكون بلا عربية،
        # فتظهر القراءة «غير متاحة» وهي تعمل من الحزمة التي سلّمناها.
        ocr_languages = pytesseract.get_languages(config=_OCR_TESSDATA_CONFIG)
        ocr_ready = "ara" in ocr_languages
    except Exception:
        pass

    ollama_online = False
    model_installed = False
    installed_models = []
    checked_urls = []
    async def _probe_tags(base_url):
        async with httpx.AsyncClient(trust_env=False, timeout=6.0) as client:
            response = await client.get(base_url.rstrip("/") + "/api/tags")
        if response.status_code == 200:
            return [item.get("name", "") for item in response.json().get("models", []) if isinstance(item, dict)]
        return None
    _candidates = []
    _env_host = (os.environ.get("OLLAMA_HOST") or "").strip()
    if _env_host:
        _candidates.append(_env_host if _env_host.startswith("http") else "http://" + _env_host)
    _candidates += ["http://127.0.0.1:11434", "http://localhost:11434"]
    for _base_url in dict.fromkeys(_candidates):
        checked_urls.append(_base_url)
        try:
            _names = await _probe_tags(_base_url)
        except Exception:
            _names = None
        if _names is not None:
            ollama_online = True
            installed_models = _names
            break
    def _model_base(name):
        return (name or "").split(":", 1)[0]
    def _model_tag(name):
        return (name or "").split(":", 1)[1] if ":" in (name or "") else "latest"
    _wanted_base = _model_base(OLLAMA_MODEL)
    _wanted_tag = _model_tag(OLLAMA_MODEL)
    model_installed = any(
        _model_base(name) == _wanted_base and _model_tag(name) == _wanted_tag
        for name in installed_models
    )
    model_alternatives = [name for name in installed_models if _model_base(name) == _wanted_base]
    if model_installed:
        model_status = "ready"
    elif ollama_online:
        model_status = "model_missing"
    else:
        model_status = "service_down"

    return {
        "database_encrypted": database_encrypted,
        "database_encryption": ("SQLCipher + Windows DPAPI" if os.name == "nt" else "SQLCipher + key file (JIAS_KEY_STORAGE=file)"),
        "ocr_arabic_ready": ocr_ready,
        "ollama_local_online": ollama_online,
        "fully_local": _ollama_url.hostname in ("127.0.0.1", "localhost", "::1"),
        "lan_mode": lan_access.enabled(),
        "configured_model": OLLAMA_MODEL,
        "model_mode": (MODEL_STATE or {}).get("mode", "default"),
        "model_reason": (MODEL_STATE or {}).get("reason_ar", ""),
        "configured_model_installed": model_installed,
        "model_status": model_status,
        "installed_models": installed_models[:40],
        "model_alternatives": model_alternatives[:10],
        "ollama_checked_urls": checked_urls,
        "active_legal_reference_count": reference_count,
        "library_reference_total": library_total,
        "library_reference_eligible": library_eligible,
        "library_reference_unapproved": library_unapproved,
        "library_reference_inactive": library_inactive,
        "library_counts_error": library_counts_error,
        "active_reference_template_count": template_count,
        "excluded_training_reference_count": excluded_reference_count,
        "excluded_training_template_count": excluded_template_count,
        "pending_legal_reference_count": pending_reference_count,
        "pending_reference_template_count": pending_template_count,
        "imported_reference_count": imported_reference_count,
        "human_approved_reference_count": human_approved_reference_count,
        "all_processing_local": True,
    }

# --- مسارات البحث وإدارة ملفات العمل ---
@app.post("/api/items")
def create_work_item(item: WorkItemCreate):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO work_items (category, reference_no, title, branch, content)
        VALUES (?, ?, ?, ?, ?)
    """, (item.category, item.reference_no, item.title, item.branch, item.content))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    return {"status": "success", "id": new_id, "message": "تم حفظ العمل بنجاح"}

@app.delete("/api/items/{item_id}")
def delete_work_item(item_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM work_items WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return {"status": "success", "message": "تم حذف الملف بنجاح"}


# --- مسارات المكتبة القانونية والنماذج الاسترشادية (PDF / DOCX / ZIP) ---
def _pdf_review_prefix(filename: str, diagnostics: dict) -> str:
    note = pdf_diagnostic_message(diagnostics)
    if not note:
        return f"[ملف المصدر: {os.path.basename(filename)}]\n[حالة الاستخراج: نص مستخرج؛ يلزم مقابلة الأصل قبل الاعتماد]\n\n"
    return (f"[ملف المصدر: {os.path.basename(filename)}]\n"
            f"[حالة الاستخراج: جزئي؛ {note}]\n"
            "[لا تعتمد هذا المرجع قبل مراجعة الصفحات المذكورة في ملفه الأصلي]\n\n")

@app.post("/api/document-review/word-preview")
async def preview_word_deposit(file: UploadFile = File(...)):
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    if os.path.splitext(filename)[1].lower() != ".docx":
        raise HTTPException(415, "المعاينة القابلة للتصحيح هنا لملفات Word DOCX؛ PDF له لوحة مراجعة صفحة بصفحة.")
    payload = await read_upload(file)
    text, _ = await asyncio.to_thread(extract_document_for_deposit, payload, filename)
    if not text.strip():
        raise HTTPException(422, "لم يُستخرج نص من مستند Word. تحقق من سلامته ثم حاول مجددًا.")
    return {"source": filename, "text": text, "review_required": True,
            "notice": "راجع النص أو صححه قبل الإيداع؛ سيبقى السجل بانتظار الاعتماد البشري."}


@app.post("/api/document-review/preview")
async def preview_documents_for_review(files: list[UploadFile] = File(...)):
    """Extract uploaded documents for a user to compare and correct before analysis."""
    if not files or len(files) > 15:
        raise HTTPException(400, "اختر من ملف واحد إلى 15 ملفًا للمراجعة.")
    documents = []
    for upload in files:
        filename = os.path.basename((upload.filename or "").replace("\\", "/"))
        payload = await read_upload(upload)
        saved = save_uploaded_file(payload, filename, upload.content_type or "")
        try:
            text = await extract_text_with_ocr_async(payload, filename)
        except HTTPException as exc:
            if not filename.lower().endswith(".pdf"):
                raise
            documents.append({"filename": filename, "text": "", "needs_page_review": True,
                              "saved_file_id": saved.get("id"),
                              "notice": "لم أستطع قراءة كل صفحات هذا الملف قراءة موثوقة. الملف محفوظ ولم يُفقد؛ راجع صفحاته واحدة واحدة واعتمد نصها أو استبعدها ثم أعد التحليل.",
                              "detail": str(exc.detail or "")})
            continue
        if not text.strip():
            raise HTTPException(422, f"لم يُستخرج نص من {filename}. تحقق من الأصل أو استخدم نسخة أوضح.")
        documents.append({"filename": filename, "text": text,
                          "notice": "قابل النص بالأصل وصحح أي خطأ قبل التحليل."})
    return {"documents": documents}


@app.post("/api/document-review/zip-preview")
async def preview_zip_documents_for_review(file: UploadFile = File(...)):
    """Extract ZIP members locally so each one can be corrected before deposit."""
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    if os.path.splitext(filename)[1].lower() != ".zip":
        raise HTTPException(415, "اختر ملف ZIP للمعاينة.")
    payload = await read_upload(file)
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = zip_document_names(archive)
            if not names:
                raise HTTPException(422, "ملف ZIP لا يحتوي مستندات مدعومة.")
            documents = []
            for name in names:
                inner = safe_zip_read(archive, name)
                extracted, diagnostics = await asyncio.to_thread(
                    extract_document_for_deposit, inner, name)
                if not extracted.strip():
                    raise HTTPException(422, f"لم يُستخرج نص قابل للمراجعة من {os.path.basename(name)}.")
                clean_name = os.path.basename(name)
                prefix = (_pdf_review_prefix(clean_name, diagnostics)
                          if os.path.splitext(clean_name)[1].lower() == ".pdf"
                          else f"[ملف المصدر: {clean_name}؛ يلزم مراجعة الأصل قبل الاعتماد]\n\n")
                documents.append({"source": name, "filename": clean_name,
                                  "text": prefix + extracted.strip()})
    except zipfile.BadZipFile as exc:
        raise HTTPException(422, "ملف ZIP تالف أو غير مكتمل.") from exc
    return {"documents": documents, "review_required": True}


def _reviewed_upload_texts(files, reviewed_texts_json: str, review_confirmed: bool) -> list[str] | None:
    """Validate per-file corrected text and explicit human comparison confirmation."""
    if not reviewed_texts_json:
        return None
    if not review_confirmed:
        raise HTTPException(400, "أكد مقابلة النص المستخرج بأصل كل ملف قبل المتابعة.")
    try:
        rows = json.loads(reviewed_texts_json)
    except (TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "بيانات النصوص التي تمت مراجعتها غير صالحة.") from exc
    if not isinstance(rows, list) or len(rows) != len(files):
        raise HTTPException(400, "عدد النصوص المراجعة لا يطابق عدد الملفات المرفقة.")
    texts = []
    for upload, row in zip(files, rows):
        filename = os.path.basename((upload.filename or "").replace("\\", "/"))
        if (not isinstance(row, dict) or row.get("filename") != filename
                or not isinstance(row.get("text"), str) or not row["text"].strip()
                or len(row["text"]) > 1_000_000):
            raise HTTPException(400, f"النص المراجع للملف {filename} غير صالح أو غير مطابق.")
        texts.append(row["text"].strip())
    return texts


def _reviewed_zip_documents(archive: zipfile.ZipFile, reviewed_texts_json: str,
                            review_confirmed: bool) -> list[dict]:
    if not review_confirmed or not reviewed_texts_json:
        raise HTTPException(400, "راجع نص كل مستند داخل ZIP وقابله بالأصل ثم أكد ذلك قبل الإيداع.")
    try:
        rows = json.loads(reviewed_texts_json)
    except (TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "بيانات مراجعة مستندات ZIP غير صالحة.") from exc
    expected = zip_document_names(archive)
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise HTTPException(400, "عدد النصوص المراجعة لا يطابق المستندات داخل ZIP.")
    documents = []
    for source, row in zip(expected, rows):
        if (not isinstance(row, dict) or row.get("source") != source
                or not isinstance(row.get("text"), str) or not row["text"].strip()
                or len(row["text"]) > 1_000_000):
            raise HTTPException(400, f"النص المراجع للمستند {os.path.basename(source)} غير صالح أو غير مطابق.")
        documents.append({"source": source, "text": row["text"].strip()})
    return documents

async def _deposit_zip_documents(archive: zipfile.ZipFile, reviewed_texts_json: str,
                                 review_confirmed: bool) -> list[dict]:
    if reviewed_texts_json or review_confirmed:
        if not reviewed_texts_json or not review_confirmed:
            raise HTTPException(400, "بيانات مراجعة ZIP غير مكتملة.")
        return [dict(row, file_bytes=safe_zip_read(archive, row["source"]))
                for row in _reviewed_zip_documents(archive, reviewed_texts_json, review_confirmed)]

    # Fast deposit path: retain each original member and queue its best-effort extracted
    # text for human review. Extraction defects are recorded instead of blocking storage.
    documents = []
    for source in zip_document_names(archive):
        payload = safe_zip_read(archive, source)
        filename = os.path.basename(source)
        ext = os.path.splitext(filename)[1].lower()
        try:
            text, diagnostics = await asyncio.to_thread(extract_document_for_deposit, payload, filename)
            prefix = (_pdf_review_prefix(filename, diagnostics) if ext == ".pdf"
                      else f"[ملف المصدر: {filename}؛ يلزم مراجعة الأصل قبل الاعتماد]\n\n")
            if not text.strip():
                text = "[لم ينتج استخراج آلي نصًا؛ راجع الملف الأصلي يدويًا]"
        except HTTPException as exc:
            text = f"[تعذر استخراج النص آليًا: {exc.detail}؛ راجع الملف الأصلي يدويًا]"
            prefix = f"[ملف المصدر: {filename}]\n[حالة الاستخراج: تعذر؛ يلزم مراجعة الأصل]\n\n"
        documents.append({"source": source, "text": prefix + text.strip(), "file_bytes": payload})
    if not documents:
        raise HTTPException(status_code=422, detail="ملف ZIP لا يحتوي مستندات مدعومة للإيداع.")
    return documents

