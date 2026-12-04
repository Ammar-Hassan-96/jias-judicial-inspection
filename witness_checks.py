# -*- coding: utf-8 -*-
"""فحص الشهود والاستدعاءات وإثبات الإعلان والغياب والتأجيلات ومذكرات التصرف.

استخراج برمجي كامل (بلا نموذج): كل بند في قائمة الفحص مربوط بمعرّفات الدليل
ومواضعه، وأي ملاحظة «شاهد لم يحضر ثم صُرف دون سماعه» تُعرض كسؤال تحقق،
ولا تُعتبر وحدها مأخذًا ثابتًا أبدًا — يلزم أصل الاستدعاء وإجراءات المتابعة
وسبب العدول وأثر الشهادة.
"""
import re

def _mk(patterns):
    return [re.compile(p) for p in patterns]

_WITNESS = _mk([r"شاهد|شهود|شهادة"])
_SUMMON = _mk([r"استدع[ىاءي]|تكليف\s+بالحضور|قرار\s+استدعاء|استدعيت"])
_SERVICE = _mk([r"إعلان|أعلن|اعلن|قلم\s+المحضرين|محضر\s+إعلان|بالبريد|تسليم\s+التكليف"])
_ABSENCE = _mk([r"لم\s+يحضر|عدم\s+حضور|تخلف|غاب|غياب"])
_ADJOURN = _mk([r"تأجل|تأجيل|أجل|توالت\s+التأجيلات|أرجئ"])
_DISPOSITION = _mk([r"تم\s+التصرف|جرى\s+التصرف|التصرف\s+في\s+القضية|حفظ\s+القضية|حفظت|أحال\s+القضية|أحيلت"])
_NO_HEARING = _mk([r"دون\s+سماع|لم\s+يسمع|بغير\s+سماع|قبل\s+سماع"])
_FOLLOWUP = _mk([r"جدد\s+الاستدعاء|أعيد\s+الاستدعاء|إعادة\s+الاستدعاء|ضبط\s+وإحضار|غرامة|تغريم|متابعة\s+التنفيذ|نفذ\s+القرار"])

def _hits(item, pats):
    return any(p.search(item.get("text") or "") for p in pats)

def _loc(item):
    try:
        from inspection_engine import locator
        return locator(item)
    except Exception:
        return item.get("page") and f"صفحة {item['page']}" or ""


def extract_checklist(items):
    """items: قائمة أدلة الفحص [{id, text, dates, ...}] كما يبنيها محرك الفحص.
    يعيد قائمة فحص إجرائية: لكل بند حالة وأدلة ومواضع وما يلزم التحقق منه."""
    items = [e for e in items if isinstance(e, dict) and (e.get("text") or "").strip()]
    by = lambda pred: [e for e in items if pred(e)]

    witnesses = by(lambda e: _hits(e, _WITNESS))
    summons = by(lambda e: _hits(e, _SUMMON) and _hits(e, _WITNESS))
    service = by(lambda e: _hits(e, _SERVICE))
    absences = by(lambda e: _hits(e, _ABSENCE) and _hits(e, _WITNESS))
    adjourns = by(lambda e: _hits(e, _ADJOURN))
    dispositions = by(lambda e: _hits(e, _DISPOSITION))
    no_hearing = by(lambda e: _hits(e, _NO_HEARING) and _hits(e, _WITNESS))
    followups = by(lambda e: _hits(e, _FOLLOWUP))

    def ev(rows):
        return [{"id": e["id"], "dates": e.get("dates") or [], "locator": _loc(e),
                 "excerpt": (e.get("text") or "")[:220]} for e in rows]

    rows = []
    def row(key, title, found, missing_note, extra=""):
        rows.append({
            "key": key, "title": title,
            "status": "موثق بالأوراق المدخلة" if found else "غير موثق في الأوراق المدخلة",
            "evidence": ev(found),
            "note": extra if found else missing_note,
        })

    row("witnesses", "الشهود: من ذُكر وهل سُمعت أقوالهم", witnesses,
        "لم يرد ذكر شهود في الأوراق المدخلة؛ إن وُجدوا في الأصل فأدخل صفحاتهم.",
        f"ورد ذكر شهود في {len(witnesses)} مقطعًا؛ تحقق من سماع كل منهم فعلًا.")
    row("summons", "قرارات الاستدعاء", summons,
        "لا قرار استدعاء موثق في المدخل؛ تحقق من أصل الاستدعاء إن وُجد.",
        f"{len(summons)} قرار/إشارة استدعاء؛ قابل كل قرار بأصله.")
    row("service", "إثبات الإعلان (التكليف بالحضور)", service,
        "لا يوجد إثبات إعلان في الأوراق المدخلة؛ الغياب بلا إعلان موثق لا يُبنى عليه.",
        f"ورد إثبات إعلان في {len(service)} مقطعًا؛ قابل محضر الإعلان بأصله.")
    row("absences", "الغياب وعدم الحضور", absences,
        "لا غياب موثق في المدخل.",
        f"{len(absences)} إشارة عدم حضور؛ تحقق من سبب كل تخلف ومن صحة إعلانه قبله.")
    adj_dates = sorted({d for e in adjourns for d in (e.get("dates") or [])})
    row("adjournments", "التأجيلات وتواريخها وأسبابها", adjourns,
        "لا تأجيلات موثقة في المدخل.",
        f"{len(adjourns)} إشارة تأجيل" + (f" عبر {len(adj_dates)} تاريخًا مميزًا" if adj_dates else "")
        + "؛ تحقق من عدد الجلسات وأسباب كل تأجيل من محاضرها.")
    row("dispositions", "مذكرات التصرف", dispositions,
        "لا تصرف موثق في المدخل.",
        f"{len(dispositions)} إشارة تصرف؛ تحقق مما إذا كان دون سماع شاهد ومن كفاية أسبابه.")
    row("followups", "متابعة تنفيذ الاستدعاء بين التأجيلات", followups,
        "لا يظهر في المدخل ما يفيد متابعة تنفيذ الاستدعاء (تجديد، ضبط وإحضار، غرامة)؛ هذا هو ما يقاس عليه مدى الجدية.",
        f"{len(followups)} إشارة متابعة تنفيذ؛ قابلها بمحاضر الجلسات.")

    # الربط الحذر: شاهد استُدعي ولم يحضر ثم صُرف دون سماعه — سؤال تحقق، لا مأخذ ثابت
    alerts = []
    if summons and absences and dispositions and (no_hearing or True):
        disp_dates = sorted({d for e in dispositions for d in (e.get("dates") or [])})
        sum_dates = sorted({d for e in summons for d in (e.get("dates") or [])})
        contradiction = ""
        if disp_dates and sum_dates and min(disp_dates) < max(sum_dates):
            contradiction = (" تنبيه ترتيب زمني: تاريخ تصرف (" + str(min(disp_dates)) +
                             ") يسبق آخر استدعاء موثق (" + str(max(sum_dates)) + ")؛ قابل التواريخ بأصلها.")
        missing_bits = []
        if not service:
            missing_bits.append("لا إثبات إعلان موثق")
        if not followups:
            missing_bits.append("لا ما يفيد متابعة تنفيذ الاستدعاء بين التأجيلات")
        missing_txt = (" ما ينقص الأوراق المدخلة: " + "؛ ".join(missing_bits) + ".") if missing_bits else ""
        alerts.append({
            "kind": "witness_not_heard",
            "title": "استدعاء شاهد لم يحضر ثم تصرف — يتطلب تحققًا، وليس مأخذًا ثابتًا بذاته",
            "detail": ("رُصد استدعاء شاهد مع عدم حضور ثم تصرف في القضية"
                       + (" دون سماع" if no_hearing else "")
                       + ". لا يُعتبر ذلك وحده مأخذًا ثابتًا: يلزم التحقق من أصل الاستدعاء،"
                         " وصحة إعلان الشاهد، وإجراءات متابعة التنفيذ، وسبب العدول عن سماعه،"
                         " وأثر شهادته ومدى كفاية الأدلة البديلة."
                       + missing_txt + contradiction),
            "evidence": ev(summons + absences + dispositions + no_hearing),
            "counterpoint": "قد يكون عدم السماع مبررًا إذا ثبت عدم إنتاج الشهادة أو كفاية الأدلة الأخرى أو مانع معتبر؛ احتمالات للتحقق لا وقائع ثابتة.",
        })
    return {"checklist": rows, "alerts": alerts,
            "notice": "استخراج برمجي من الأوراق المدخلة فقط؛ كل بند يحتاج مقابلة الأصل، ولا تثبت مسؤولية ولا مأخذ آليًا."}
