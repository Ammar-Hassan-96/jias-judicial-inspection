# -*- coding: utf-8 -*-
"""محرك إعادة حساب الإحصائيات الشهرية — كل الحساب هنا برمجيًا، لا يحسب النموذج شيئًا.

المبادئ:
- كل إجمالي أو نسبة أو انحراف عن المستهدف يُحسب هنا من الأرقام الخام.
- إذا كان النموذج قد كتب رقمًا مخالفًا للمحسوب، يُسجَّل تعارض ويُعتمد المحسوب.
- لا يُنشأ أي تقرير من بيانات افتراضية: بناء ملف Word يتم فقط من سجل محفوظ
  ناتج عن بيان إحصاء حقيقي مودع ومحلل، والعلامة المائية للاختبار إلزامية في وضع الاختبار.
"""
import io
import re
from datetime import datetime

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_DATE_RE = re.compile(r"(\d{4})[-/\.](\d{1,2})[-/\.](\d{1,2})")


def to_number(v):
    """رقم عائم أو None — يقبل الأرقام العربية والفواصل وعلامة %. لا يخمّن."""
    try:
        if v is None or isinstance(v, bool):
            return None
        if isinstance(v, str):
            v = (v.replace("%", "").replace(",", "").replace("٬", "")
                  .replace("٫", ".").strip().translate(_AR_DIGITS))
            if not v:
                return None
        return float(v)
    except Exception:
        return None


def _fmt(x):
    return int(x) if float(x).is_integer() else round(float(x), 2)


def _month_of_date(text):
    """(year, month) من تاريخ نصي، أو None."""
    m = _DATE_RE.search((text or "").translate(_AR_DIGITS))
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    return (y, mo) if 1 <= mo <= 12 else None


def recompute(data, target_rate, stat_month=""):
    """يعيد حساب كل شيء ويرصد التعارضات. يعيد نسخة موثقة من data مع مفتاح verification."""
    if not isinstance(data, dict):
        data = {}
    data = dict(data)
    data.setdefault("historical_comparison", "")
    data.setdefault("matched_model_name", "")
    data.setdefault("report_text", "")
    data.setdefault("official_letter", "")
    checks = []
    contradictions = []

    def ok(cid, detail):
        checks.append({"id": cid, "ok": True, "detail": detail})

    def bad(cid, detail):
        checks.append({"id": cid, "ok": False, "detail": detail})
        contradictions.append({"id": cid, "detail": detail})

    # ---- الفترة: شهر الإحصاء صالح الصيغة ----
    if stat_month:
        if _MONTH_RE.match(stat_month):
            ok("period_month", f"شهر الإحصاء ({stat_month}) صالح الصيغة.")
        else:
            bad("period_month", f"شهر الإحصاء ({stat_month}) غير صالح؛ الصيغة المعتمدة YYYY-MM.")

    # ---- الجدول العام: إجمالي كل صف = سنوات سابقة + سنة حالية ----
    rows = data.get("general_stats")
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    remaining = []
    grand_row = None
    referred = finished = None
    for r in rows:
        cat = str(r.get("category", ""))
        p, c = to_number(r.get("prev_years")), to_number(r.get("current_year"))
        stated = to_number(r.get("total"))
        if p is not None and p < 0 or c is not None and c < 0:
            bad("negative", f"قيمة سالبة في صف «{cat}»؛ راجع مصدر الرقم في البيان.")
        if p is not None and c is not None:
            computed = _fmt(p + c)
            if stated is not None and abs(stated - computed) > 0.01:
                bad("row_total", f"إجمالي صف «{cat}» المكتوب ({_fmt(stated)}) لا يساوي المحسوب ({computed})؛ اعتُمد المحسوب.")
            r["total"] = computed
        if cat.startswith("المتبقي"):
            remaining.append(r)
        if cat.startswith("الإجمالي العام"):
            grand_row = r
        if cat.startswith("المحال"):
            referred = r
        if cat.startswith("المنتهي"):
            finished = r

    # ---- الإجمالي العام للمتبقي = مجموع صفوف المتبقي ----
    if grand_row is not None and remaining:
        ps = [to_number(x.get("prev_years")) for x in remaining]
        cs = [to_number(x.get("current_year")) for x in remaining]
        if all(v is not None for v in ps + cs):
            sp, sc = _fmt(sum(ps)), _fmt(sum(cs))
            gp, gc = to_number(grand_row.get("prev_years")), to_number(grand_row.get("current_year"))
            if gp is not None and abs(gp - sp) > 0.01 or gc is not None and abs(gc - sc) > 0.01:
                bad("grand_total", f"الإجمالي العام للمتبقي المكتوب ({gp},{gc}) لا يساوي مجموع صفوفه ({sp},{sc})؛ اعتُمد المحسوب.")
            else:
                ok("grand_total", f"الإجمالي العام للمتبقي مطابق لمجموع صفوفه ({sp + sc}).")
            grand_row["prev_years"], grand_row["current_year"] = sp, sc
            grand_row["total"] = _fmt(sp + sc)

    # ---- الاتزان: المتبقي = المحال - المنتهي (لكل عمود) ----
    if referred is not None and finished is not None and grand_row is not None:
        rp, rc = to_number(referred.get("prev_years")), to_number(referred.get("current_year"))
        fp, fc = to_number(finished.get("prev_years")), to_number(finished.get("current_year"))
        gp, gc = to_number(grand_row.get("prev_years")), to_number(grand_row.get("current_year"))
        if None not in (rp, fp, gp):
            if abs((rp - fp) - gp) > 0.01:
                bad("balance_prev", f"المتبقي عن سنوات سابقة ({_fmt(gp)}) لا يساوي المحال ({_fmt(rp)}) ناقص المنتهي ({_fmt(fp)}).")
            else:
                ok("balance_prev", "اتزان السنوات السابقة: المتبقي = المحال − المنتهي.")
        if None not in (rc, fc, gc):
            if abs((rc - fc) - gc) > 0.01:
                bad("balance_current", f"المتبقي عن السنة الحالية ({_fmt(gc)}) لا يساوي المحال ({_fmt(rc)}) ناقص المنتهي ({_fmt(fc)}).")
            else:
                ok("balance_current", "اتزان السنة الحالية: المتبقي = المحال − المنتهي.")
    data["general_stats"] = rows

    # ---- الأعضاء: النسبة والانحراف عن المستهدف 80% وفترة الالتحاق ----
    members = data.get("members")
    members = [m for m in members if isinstance(m, dict)] if isinstance(members, list) else []
    month_ym = None
    if _MONTH_RE.match(stat_month or ""):
        month_ym = (int(stat_month[:4]), int(stat_month[5:7]))
    below = 0
    for m in members:
        name = str(m.get("name", "")).strip() or "عضو بدون اسم"
        ach = to_number(m.get("achievement_rate"))
        if ach is None:
            m["deviation"] = None
            bad("member_rate_missing", f"نسبة إنجاز العضو «{name}» غير مقروءة؛ لم يُحسب انحرافها.")
            continue
        if ach < 0 or ach > 100:
            bad("member_rate_range", f"نسبة إنجاز العضو «{name}» ({_fmt(ach)}%) خارج النطاق 0–100؛ راجع مصدرها.")
        m["achievement_rate"] = _fmt(ach)
        m["deviation"] = _fmt(round(ach - float(target_rate), 2))
        if ach < float(target_rate):
            below += 1
        jd = _month_of_date(str(m.get("join_date", "")))
        if month_ym and jd and jd > month_ym:
            bad("member_join_period", f"تاريخ التحاق العضو «{name}» ({m.get('join_date')}) بعد شهر الإحصاء ({stat_month}).")
    data["members"] = members
    if members:
        ok("target_summary",
           f"{below} من {len(members)} عضوًا دون المستهدف ({_fmt(float(target_rate))}%).")

    data["verification"] = {
        "engine": "stats_engine (حساب برمجي كامل؛ النموذج لا يحسب)",
        "target_rate": _fmt(float(target_rate)),
        "checks": checks,
        "contradictions": contradictions,
        "clean": not contradictions,
    }
    return data


# ---------------- بناء تقرير Word من السجل المحفوظ فقط ----------------

def _rtl_paragraph(p, align_right=True):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    if align_right:
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    ppr = p._p.get_or_add_pPr()
    if ppr.find(qn("w:bidi")) is None:
        ppr.insert(0, OxmlElement("w:bidi"))
    for r in p.runs:
        rp = r._r.get_or_add_rPr()
        if rp.find(qn("w:rtl")) is None:
            rp.append(OxmlElement("w:rtl"))


def _rtl_table(table):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tbl_pr = table._tbl.tblPr
    if tbl_pr.find(qn("w:bidiVisual")) is None:
        tbl_pr.append(OxmlElement("w:bidiVisual"))
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                _rtl_paragraph(p, align_right=True)


def _cell_text(cell):
    return "\n".join(p.text for p in cell.paragraphs).strip()


def build_report_docx(record, watermark=None):
    """يبني تقرير Word من سجل محفوظ حقيقي. watermark للاختبار فقط ولا يمرره مسار التطبيق أبدًا.

    record: {stat_month, branch, entity_name, target_rate, general_stats, members,
             report_text, official_letter, verification}
    يعيد BytesIO جاهزًا للقراءة.
    """
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    doc = docx.Document()
    style = doc.styles["Normal"]
    style.font.name = "Traditional Arabic"
    style.font.size = Pt(14)

    if watermark:
        p = doc.add_paragraph()
        run = p.add_run(watermark)
        run.bold = True
        run.font.color.rgb = RGBColor(0xB0, 0x00, 0x00)
        run.font.size = Pt(16)
        _rtl_paragraph(p)

    h = doc.add_heading(
        f"تقرير فحص الإحصائية الشهرية — {record.get('entity_name', '')} — شهر {record.get('stat_month', '')}", level=1)
    h.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    p = doc.add_paragraph(
        f"الجهة: {record.get('entity_name', '')} — الفرع: {record.get('branch', '')} — "
        f"النسبة المستهدفة: {_fmt(to_number(record.get('target_rate')) or 0)}% — "
        "كل الأرقام في هذا التقرير محسوبة برمجيًا من بيان الإحصاء المودع، لا من تقدير النموذج.")
    _rtl_paragraph(p)

    # الجدول العام
    rows = record.get("general_stats") or []
    if rows:
        doc.add_heading("أولًا: الموقف العام للقضايا", level=2).alignment = WD_ALIGN_PARAGRAPH.RIGHT
        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        hdr = table.rows[0].cells
        for i, t in enumerate(["البند", "سنوات سابقة", "السنة الحالية", "الإجمالي (محسوب)"]):
            hdr[i].text = t
        for r in rows:
            cells = table.add_row().cells
            cells[0].text = str(r.get("category", ""))
            cells[1].text = str(r.get("prev_years", ""))
            cells[2].text = str(r.get("current_year", ""))
            cells[3].text = str(r.get("total", ""))
        _rtl_table(table)

    # جدول الأعضاء
    members = record.get("members") or []
    if members:
        doc.add_heading("ثانيًا: نسب إنجاز الأعضاء والانحراف عن المستهدف", level=2).alignment = WD_ALIGN_PARAGRAPH.RIGHT
        table = doc.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        hdr = table.rows[0].cells
        for i, t in enumerate(["العضو", "الدرجة", "المتبقي", "نسبة الإنجاز %", "الانحراف عن المستهدف"]):
            hdr[i].text = t
        for m in members:
            cells = table.add_row().cells
            cells[0].text = str(m.get("name", ""))
            cells[1].text = str(m.get("rank", ""))
            cells[2].text = str(m.get("pending_cases", ""))
            cells[3].text = str(m.get("achievement_rate", ""))
            dev = m.get("deviation")
            cells[4].text = "" if dev is None else str(dev)
        _rtl_table(table)

    # نتيجة التحقق البرمجي
    ver = record.get("verification") or {}
    doc.add_heading("ثالثًا: نتيجة التحقق البرمجي من الأرقام", level=2).alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if ver.get("clean"):
        _rtl_paragraph(doc.add_paragraph("كل الفحوص البرمجية سليمة؛ لا تعارض في الإجماليات ولا النسب ولا الفترات."))
    for c in ver.get("checks", []):
        mark = "✓" if c.get("ok") else "✗"
        p = doc.add_paragraph(f"{mark} {c.get('detail', '')}")
        _rtl_paragraph(p)
        if not c.get("ok"):
            for r in p.runs:
                r.font.color.rgb = RGBColor(0xB0, 0x00, 0x00)

    # مسودة التحليل النصية — معلّمة صراحة أنها مسودة نموذج تُراجع
    report_text = (record.get("report_text") or "").strip()
    if report_text:
        doc.add_heading("رابعًا: مسودة التحليل (نص النموذج — تُراجع قبل الاعتماد ولا تُعتمد آليًا)",
                        level=2).alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for line in report_text.split("\n"):
            _rtl_paragraph(doc.add_paragraph(line))

    letter = (record.get("official_letter") or "").strip()
    if letter:
        doc.add_page_break()
        doc.add_heading("المكاتبة الرسمية (مسودة للمراجعة)", level=2).alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for line in letter.split("\n"):
            _rtl_paragraph(doc.add_paragraph(line))

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer
