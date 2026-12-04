# -*- coding: utf-8 -*-
from datetime import date, timedelta
from typing import Optional

"""طبقة القانون في قسم الترقيات: درجات الكفاية الأربع وشرط الكفاية الممتازة (م٤٩)
وسبب التخطي (م٧٩) والمهل القانونية (م٧٨-٨١) من قانون السلطة القضائية ٤٦ لسنة ١٩٧٢.
كل نتيجة محسوبة تُنسب إلى مادتها، وكل ما لا يحسمه النص يظهر «يحتاج تحديدًا من الجهة»."""

class PromotionEligibilityIn(BaseModel):
    member_name: str = ""
    ratings: list = []          # درجات الكفاية من الأقدم إلى الأحدث (مفتاح أو نص عربي)
    years_in_grade: Optional[float] = None  # مدة الخدمة في الدرجة الحالية


class PromotionSkipIn(BaseModel):
    member_name: str = ""
    skip_reason: str = ""


LAW_CITATION = "قانون السلطة القضائية رقم 46 لسنة 1972"

# ترتيب الدرجات من الأعلى إلى الأدنى كما وردت في المادة 78
COMPETENCE_GRADES = [
    {"key": "kafe", "label": "كفء", "rank": 4, "article": "م78"},
    {"key": "above_average", "label": "فوق المتوسط", "rank": 3, "article": "م78"},
    {"key": "average", "label": "متوسط", "rank": 2, "article": "م78"},
    {"key": "below_average", "label": "أقل من المتوسط", "rank": 1, "article": "م78"},
]
_GRADE_BY_KEY = {g["key"]: g for g in COMPETENCE_GRADES}
_GRADE_BY_LABEL = {g["label"]: g for g in COMPETENCE_GRADES}

NEEDS_DETERMINATION = "يحتاج تحديدًا من الجهة"

LEGAL_DEADLINES = [
    {"key": "inspection_period", "label": "إجراء التفتيش مرة على الأقل كل سنتين", "days": 730,
     "article": "م78", "note": "المدة بالسنوات في النص؛ حُسبت 730 يومًا للتنبيه فقط"},
    {"key": "report_filing", "label": "إيداع تقرير التفتيش خلال شهرين من انتهاء التفتيش", "days": 60,
     "article": "م78", "note": ""},
    {"key": "objection", "label": "التظلم من تقدير الكفاية خلال خمسة عشر يومًا من الإخطار", "days": 15,
     "article": "م79", "note": ""},
    {"key": "objection_forward", "label": "إرسال التظلم من إدارة التفتيش إلى اللجنة خلال خمسة أيام", "days": 5,
     "article": "م80", "note": ""},
    {"key": "movement_notice", "label": "إخطار المتخطى قبل عرض مشروع الحركة القضائية بثلاثين يومًا على الأقل", "days": 30,
     "article": "م79", "note": ""},
    {"key": "committee_decision", "label": "قرار اللجنة في التظلم خلال خمسة عشر يومًا من إحالة الأوراق", "days": 15,
     "article": "م81", "note": ""},
]


def _grade(value):
    """يقبل مفتاح الدرجة أو نصها العربي؛ يعيد None لما ليس من الدرجات الأربع."""
    if not value:
        return None
    text = str(value).strip()
    return _GRADE_BY_KEY.get(text) or _GRADE_BY_LABEL.get(text)


@app.get("/api/promotions/law/reference")
def promotions_law_reference():
    """درجات الكفاية والمهل القانونية، بنصوص موادها."""
    return {
        "citation": LAW_CITATION,
        "grades": COMPETENCE_GRADES,
        "deadlines": LEGAL_DEADLINES,
        "article_49_rule": ("يُعتبر من ذوي الكفاية الممتازة من حصل في آخر تقديرين على درجة «كفء» أحدهما على الأقل "
                            "عن عملهم في القضاء، بشرط ألا تقل تقديراته السابقة جميعها عن درجة «فوق المتوسط» (م49)."),
        "article_79_rule": ("يخطر وزير العدل من قُدِّر بدرجة «متوسط» أو «أقل من المتوسط»، ولمن أُخطر التظلم خلال خمسة عشر يومًا (م79)."),
    }


@app.post("/api/promotions/law/eligibility")
def promotions_law_eligibility(payload: PromotionEligibilityIn):
    """فحص أهلية الترقية للكفاية الممتازة على م49. لا يخمّن ما لا يحسمه النص."""
    ratings = [_grade(r) for r in (payload.ratings or [])]
    unknown = [r for r, g in zip(payload.ratings or [], ratings) if g is None]
    result = {
        "citation": LAW_CITATION + " — المادة 49",
        "member": payload.member_name.strip(),
        "checks": [],
        "blockers": [],
        "undetermined": [],
        "verdict": "",
    }
    if unknown:
        result["blockers"].append({
            "check": "درجات الكفاية المسجلة",
            "detail": "تقدير غير مطابق للدرجات الأربع في م78: " + "، ".join(str(u) for u in unknown),
            "article": "م78",
        })
    if len(ratings) < 2 or any(g is None for g in ratings):
        result["undetermined"].append({
            "check": "آخر تقديران للكفاية",
            "detail": "النص يشترط «آخر تقديرين»؛ لا يكفي تقدير واحد، وما ينقصه: " + NEEDS_DETERMINATION,
            "article": "م49",
        })
    else:
        last_two = ratings[-2:]
        previous = ratings[:-2]
        has_kafe = any(g["key"] == "kafe" for g in last_two)
        result["checks"].append({
            "check": "أحد آخر تقديرين «كفء»",
            "passed": has_kafe,
            "detail": "آخر تقديران: " + "، ".join(g["label"] for g in last_two),
            "article": "م49",
        })
        if previous:
            lowest_ok = all(g["rank"] >= _GRADE_BY_LABEL["فوق المتوسط"]["rank"] for g in previous)
            result["checks"].append({
                "check": "ألا تقل التقديرات السابقة جميعها عن «فوق المتوسط»",
                "passed": lowest_ok,
                "detail": "التقديرات السابقة: " + "، ".join(g["label"] for g in previous),
                "article": "م49",
            })
        else:
            result["undetermined"].append({
                "check": "التقديرات السابقة",
                "detail": "لا توجد تقديرات سابقة مسجلة للفحص؛ " + NEEDS_DETERMINATION,
                "article": "م49",
            })
        if payload.years_in_grade is None:
            result["undetermined"].append({
                "check": "مضي سنتين على الأقل في الوظيفة",
                "detail": "مدة الخدمة في الدرجة غير مسجلة؛ " + NEEDS_DETERMINATION,
                "article": "م49",
            })
        elif payload.years_in_grade < 2:
            result["checks"].append({
                "check": "مضي سنتين على الأقل في الوظيفة",
                "passed": False,
                "detail": f"المسجل {payload.years_in_grade} سنة",
                "article": "م49",
            })
        else:
            result["checks"].append({
                "check": "مضي سنتين على الأقل في الوظيفة",
                "passed": True,
                "detail": f"المسجل {payload.years_in_grade} سنة",
                "article": "م49",
            })
        result["undetermined"].append({
            "check": "سقف ربع الوظائف الخالية في الدرجة خلال سنة مالية",
            "detail": "لا يمكن حسابه داخل البرنامج: يحتاج عدد الوظائف الخالية في الدرجة لهذه السنة المالية؛ " + NEEDS_DETERMINATION,
            "article": "م49",
        })
    failed = [c for c in result["checks"] if not c["passed"]]
    other_unknown = [u for u in result["undetermined"] if "ربع" not in u["check"]]
    if result["blockers"] or failed:
        result["verdict"] = "غير مستوفٍ لشرط الكفاية الممتازة"
    elif other_unknown:
        result["verdict"] = "لم يُحسم: " + NEEDS_DETERMINATION
    else:
        result["verdict"] = "مستوفٍ لشرط الكفاية الممتازة، ويبقى سقف الربع " + NEEDS_DETERMINATION
    return result


@app.post("/api/promotions/law/skip-notice")
def promotions_law_skip_notice(payload: PromotionSkipIn):
    """سبب التخطي ومهلته على م79. لا يُقبل تخطٍّ بلا سبب مكتوب."""
    reason = (payload.skip_reason or "").strip()
    if not reason:
        raise HTTPException(status_code=400, detail={
            "message": "لا يجوز تسجيل تخطٍّ بلا سبب مكتوب. اكتب السبب كما توجه المادة 79.",
            "article": "م79",
        })
    return {
        "citation": LAW_CITATION + " — المادة 79",
        "skip_reason": reason,
        "notice_days_before_movement": 30,
        "objection_days": 15,
        "requires_registered_letter": True,
        "undetermined": [{
            "check": "هل السبب متصل بتقارير الكفاية؟",
            "detail": "النص يفرّق بين التخطي المتصل بتقارير الكفاية والتخطي لسبب آخر؛ التصنيف يحتاج تحديدًا من الجهة",
            "article": "م79",
        }],
    }


def init_promotion_law_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS promotion_law_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_name TEXT NOT NULL,
            ratings_json TEXT NOT NULL DEFAULT '[]',
            years_in_grade REAL,
            inspection_end TEXT,
            notice_date TEXT,
            skip_reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


init_promotion_law_db()


class PromotionLawRecordIn(BaseModel):
    member_name: str
    ratings: list = []
    years_in_grade: Optional[float] = None
    inspection_end: str = ""      # تاريخ انتهاء التفتيش (YYYY-MM-DD)
    notice_date: str = ""         # تاريخ الإخطار بتقدير الكفاية أو بالتخطي
    skip_reason: str = ""


@app.post("/api/promotions/law/records")
def save_promotion_law_record(payload: PromotionLawRecordIn):
    """يحفظ تقديرات العضو وتواريخه حتى تُحسب المهل عليها كتنبيهات حقيقية."""
    if not payload.member_name.strip():
        raise HTTPException(status_code=400, detail="اسم العضو مطلوب لحفظ سجل الكفاية.")
    name = payload.member_name.strip()
    values = (json.dumps(payload.ratings, ensure_ascii=False), payload.years_in_grade,
              payload.inspection_end.strip(), payload.notice_date.strip(), payload.skip_reason.strip())
    conn = sqlite3.connect(DB_NAME)
    existing = conn.execute("SELECT id FROM promotion_law_records WHERE member_name=? ORDER BY id DESC LIMIT 1", (name,)).fetchone()
    if existing:
        conn.execute("""UPDATE promotion_law_records SET ratings_json=?, years_in_grade=?, inspection_end=?,
                        notice_date=?, skip_reason=? WHERE id=?""", values + (existing[0],))
        new_id = existing[0]
        message = "حُدّث سجل الكفاية لنفس العضو، ولن تتكرر تنبيهاته."
    else:
        cur = conn.execute("""INSERT INTO promotion_law_records
                        (member_name, ratings_json, years_in_grade, inspection_end, notice_date, skip_reason)
                        VALUES (?,?,?,?,?,?)""", (name,) + values)
        new_id = cur.lastrowid
        message = "حُفظ سجل الكفاية، وستُحسب عليه المهل."
    conn.commit()
    conn.close()
    return {"status": "success", "id": new_id, "message": message}


def _deadline_status(due_iso: str, today: date) -> str:
    if not due_iso:
        return "undetermined"
    due = date.fromisoformat(due_iso)
    delta = (due - today).days
    if delta < 0:
        return "overdue"
    if delta <= 14:
        return "due_soon"
    return "open"


@app.get("/api/promotions/law/alerts")
def promotion_law_alerts():
    """تنبيهات المهل القانونية محسوبة على السجلات المحفوظة، وكل تنبيه منسوب لمادته."""
    today = date.today()
    conn = sqlite3.connect(DB_NAME)
    rows = conn.execute(
        "SELECT id, member_name, inspection_end, notice_date FROM promotion_law_records ORDER BY id DESC LIMIT 200"
    ).fetchall()
    conn.close()
    alerts = []
    for rec_id, member, inspection_end, notice_date in rows:
        for spec in LEGAL_DEADLINES:
            anchor, field = "", ""
            if spec["key"] in ("report_filing", "inspection_period"):
                anchor, field = inspection_end or "", "تاريخ انتهاء التفتيش"
            elif spec["key"] == "objection":
                anchor, field = notice_date or "", "تاريخ الإخطار"
            elif spec["key"] == "movement_notice":
                # المهلة قبل الحركة لا بعدها: تحتاج تاريخ عرض مشروع الحركة القضائية نفسه
                anchor, field = "", "تاريخ عرض مشروع الحركة القضائية"
            else:
                continue   # المهل المرتبطة بإجراء لاحق لا تُحسب إلا من تاريخه
            due = _add_days(anchor, spec["days"]) if anchor else ""
            alerts.append({
                "record_id": rec_id, "member_name": member, "key": spec["key"],
                "label": spec["label"], "article": spec["article"], "days": spec["days"],
                "anchor_field": field, "anchor": anchor, "due": due,
                "status": _deadline_status(due, today),
                "needs": "" if anchor else NEEDS_DETERMINATION + " (" + field + " غير مسجل)",
            })
    order = {"overdue": 0, "due_soon": 1, "open": 2, "undetermined": 3}
    alerts.sort(key=lambda a: (order.get(a["status"], 9), a["due"] or "9999"))
    return {"today": today.isoformat(), "citation": LAW_CITATION, "alerts": alerts,
            "counts": {k: sum(1 for a in alerts if a["status"] == k) for k in order}}


def _add_days(iso: str, days: int) -> str:
    try:
        return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()
    except (ValueError, TypeError):
        return ""


# نصوص قانون السلطة القضائية التي بُنيت عليها طبقة القانون، تُودع في المكتبة بانتظار اعتماده
LAW_REFERENCE_ARTICLES = [
    ("المادة 49 من قانون السلطة القضائية 46 لسنة 1972 — الترقية والكفاية الممتازة",
     "يكون اختيار قضاة المحاكم الابتدائية من الفئة (ب) بطريق الترقية من بين أعضاء النيابة على أساس الأقدمية "
     "من واقع أعمالهم وتقارير التفتيش عنهم. وتكون ترقية القضاة من الفئتين (ب، 1) والرؤساء بالمحاكم الابتدائية "
     "من الفئتين (ب، 1) على أساس الأقدمية مع الأهلية. ويجوز ترقيتهم للكفاية الممتازة ولو لم يحل دورهم في الترقية "
     "متى أمضوا في وظائفهم سنتين على الأقل، ويشترط ألا تزيد نسبة من يرقى منهم لهذا السبب على ربع عدد الوظائف "
     "الخالية في كل درجة خلال سنة مالية كاملة، ويكون اختيارهم بترتيب الأقدمية فيما بينهم. ويعتبر من ذوي الكفاية "
     "الممتازة القضاة والرؤساء بالمحاكم الحاصلون في آخر تقديرين لكفايتهم على درجة كفء أحدهما على الأقل عن عملهم "
     "في القضاء، وبشرط ألا تقل تقديراتهم السابقة جميعها عن درجة فوق المتوسط. وفيما عدا ذلك يجرى الاختيار في "
     "الوظائف الأخرى على أساس درجة الأهلية وعند التساوي تراعى الأقدمية. "
     "[المصدر: الجريدة الرسمية العدد 40 في 5 أكتوبر 1972، النص الساري]"),
    ("المادة 78 من قانون السلطة القضائية 46 لسنة 1972 — إدارة التفتيش وتقدير الكفاية",
     "تشكل بوزارة العدل إدارة للتفتيش القضائي على أعمال القضاة والرؤساء بالمحاكم الابتدائية وتؤلف من مدير ووكيل "
     "يختاران من مستشاري محكمة النقض أو محاكم الاستئناف ومن عدد كاف من المستشارين والرؤساء بالمحاكم الابتدائية. "
     "ويضع وزير العدل لائحة التفتيش القضائي بموافقة المجلس الأعلى للهيئات القضائية. ويجب أن يحاط القضاة علما "
     "بكل ما يودع في ملفات خدمتهم من ملاحظات أو أوراق أخرى. وتقدر الكفاية بإحدى الدرجات الآتية: كفء، فوق المتوسط، "
     "متوسط، أقل من المتوسط. ويجب إجراء التفتيش مرة على الأقل كل سنتين، ويجب إيداع تقرير التفتيش في خلال شهرين "
     "على الأكثر من تاريخ انتهاء التفتيش. ولوزير العدل أن يحيل إلى المجلس الأعلى للهيئات القضائية ما يرى إحالته "
     "إليه من الأمور المتعلقة بالتفتيش على أعمال القضاة. "
     "[المصدر: الجريدة الرسمية العدد 40 في 5 أكتوبر 1972]"),
    ("المادة 79 من قانون السلطة القضائية 46 لسنة 1972 — الإخطار بالتقدير والتظلم والتخطي",
     "يخطر وزير العدل من يقدر بدرجة متوسط أو أقل من المتوسط من رجال القضاء والنيابة العامة بدرجة كفايته، وذلك "
     "بمجرد انتهاء إدارة التفتيش المختصة من تقدير كفايته. ولمن أخطر الحق في التظلم من التقدير في ميعاد خمسة عشر "
     "يوما من تاريخ الإخطار. كما يقوم وزير العدل قبل عرض مشروع الحركة القضائية على اللجنة المنصوص عليها في الفقرة "
     "الثانية من المادة السادسة من القانون رقم 82 لسنة 1969 بشأن المجلس الأعلى للهيئات القضائية بثلاثين يوما على "
     "الأقل بإخطار رجال القضاء والنيابة العامة الذين حل دورهم ولم تشملهم الحركة القضائية لسبب غير متصل بتقارير "
     "الكفاية التي فصل فيها وفقا للمادة (81) أو فات ميعاد التظلم منها، ويبين بالإخطار أسباب التخطي. ولمن أخطر الحق "
     "في التظلم في الميعاد المنصوص عليه في الفقرة السابقة. ويتم الإخطار المشار إليه في الفقرتين السابقتين بكتاب "
     "مسجل بعلم الوصول. [المصدر: الجريدة الرسمية العدد 40 في 5 أكتوبر 1972]"),
    ("المادة 80 من قانون السلطة القضائية 46 لسنة 1972 — تقديم التظلم",
     "يكون التظلم بعريضة تقدم إلى إدارة التفتيش القضائي بوزارة العدل، وعلى هذه الإدارة إرسال التظلم إلى اللجنة "
     "المشار إليها في الفقرة الثانية من المادة السابقة خلال خمسة أيام من تاريخ تقديم التظلم. "
     "[المصدر: الجريدة الرسمية العدد 40 في 5 أكتوبر 1972]"),
    ("المادة 81 من قانون السلطة القضائية 46 لسنة 1972 — الفصل في التظلم",
     "تفصل اللجنة المذكورة في التظلم بعد الاطلاع على الأوراق وسماع أقوال المتظلم، ويصدر قرارها خلال خمسة عشر يوما "
     "من تاريخ إحالة الأوراق إليها وقبل إجراء الحركة القضائية. وتقوم اللجنة أيضا عند نظر مشروع الحركة القضائية "
     "بفحص تقارير كفاية المرشحين للترقية من درجة فوق المتوسط أو كفء. ولا يجوز لها النزول بهذا التقدير إلى درجة "
     "أدنى إلا بعد إخطار صاحب الشأن بكتاب مسجل بعلم الوصول لسماع أقواله، وبعد أن تبدي إدارة التفتيش المختصة رأيها "
     "مسببا في اقتراح النزول بالتقدير. ويكون قرار مجلس القضاء الأعلى في شأن تقدير الكفاية أو التظلم منه نهائيا "
     "ويخطر به صاحب الشأن بكتاب مسجل بعلم الوصول. [المصدر: الجريدة الرسمية العدد 40 في 5 أكتوبر 1972، بعد تعديل القانون 35 لسنة 1984]"),
]


def seed_law_reference_articles():
    """يودع نصوص القانون في المكتبة مرة واحدة، بانتظار اعتماده البشري. لا يعتمد نفسه."""
    conn = sqlite3.connect(DB_NAME)
    try:
        for title, content in LAW_REFERENCE_ARTICLES:
            exists = conn.execute("SELECT id FROM reference_docs WHERE title=?", (title,)).fetchone()
            if exists:
                continue
            conn.execute(
                "INSERT INTO reference_docs (doc_type, sub_category, title, content) VALUES (?,?,?,?)",
                ("نص قانوني", "قانون السلطة القضائية 46 لسنة 1972", title, content))
        conn.commit()
    finally:
        conn.close()


seed_law_reference_articles()
