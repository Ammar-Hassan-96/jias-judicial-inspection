# -*- coding: utf-8 -*-
"""قياس أثر توسيع البحث على كل الأقسام: هل ضاعت دقة أسئلة المكتبة؟

يقيس ثلاثة أشياء على نفس الأسئلة:
  (1) المكتبة وحدها            — ما كان يفعله المساعد قبل التوسيع
  (2) كل الأقسام في ترتيب واحد — الطريقة الساذجة (خطر المزاحمة)
  (3) المكتبة أولًا ثم الأقسام — الطريقة المنفَّذة فعلًا
المادة المرجعية من نص حقيقي: reference_seed/judicial_instructions_30_2024.txt
"""
import json
import re
import sqlite3

import assistant

_ns = {"re": re, "json": json, "assistant": assistant}
exec(open("jias_parts/p22_assistant_scope.py", encoding="utf-8").read(), _ns)
section_passages = _ns["section_passages"]
chunks_of = _ns["_scope_chunks"]
R = assistant.retrieval
SEED = "reference_seed/judicial_instructions_30_2024.txt"


def library_docs():
    text = open(SEED, encoding="utf-8").read()
    pages = re.split(r"(?=\[صفحة\s*\d+\])", text)
    docs, buf = [], ""
    for p in pages:
        buf += p
        if len(buf) > 9000:
            docs.append(buf); buf = ""
    if buf.strip():
        docs.append(buf)
    return docs


def seed_sections(conn):
    conn.executescript("""
    CREATE TABLE reference_docs (id INTEGER PRIMARY KEY, doc_type TEXT, folder_path TEXT, title TEXT,
        content TEXT, is_active INTEGER, is_approved INTEGER);
    CREATE TABLE inspection_records (id INTEGER PRIMARY KEY, reference_no TEXT, title TEXT,
        inspection_type TEXT, payload_json TEXT);
    CREATE TABLE memo_documents (id INTEGER PRIMARY KEY, case_ref TEXT, subject TEXT, facts TEXT,
        legal_basis TEXT, request TEXT);
    CREATE TABLE correspondence_workspaces (id INTEGER PRIMARY KEY, work_kind TEXT, party_name TEXT,
        ref_no TEXT, subject TEXT, linked_item TEXT, goal_or_demands TEXT);
    CREATE TABLE monthly_stats_history (id INTEGER PRIMARY KEY, stat_month TEXT, branch TEXT,
        entity_name TEXT, report_text TEXT, official_letter TEXT);
    CREATE TABLE promotion_workspaces (id INTEGER PRIMARY KEY, member_name TEXT, member_rank TEXT,
        prosecution_name TEXT, full_report_draft TEXT, preamble_draft TEXT);
    """)
    conn.execute("INSERT INTO reference_docs VALUES (1,'نموذج استرشادي','نماذج الفحوص','نموذج الفحص الفني',"
                 "'يُحرَّر نموذج الفحص الفني بذكر اسم القاضي ومحل عمله والملاحظات الفنية، وتُرفق حيثيات الفحص كاملة مع المستندات المؤيدة.',1,1)")
    conn.execute("INSERT INTO reference_docs VALUES (2,'نموذج استرشادي','نماذج الإحصائيات','نموذج الإحصاء الشهري',"
                 "'يُعد نموذج الإحصاء الشهري لكل فرع بنسبة الإنجاز وعدد القضايا المنتهية والمتأخرة، ويُرفع في الموعد المحدد.',1,1)")
    conn.execute("INSERT INTO inspection_records VALUES (7,'45/2026','فحص القاضي أحمد','فني ومسلكي',"
                 "'{\"draft_memo\":\"تبين من الفحص الفني للقاضي أحمد إهمال في تسجيل القضايا وتأخر في إصدار الأحكام، ويوصى بمتابعته.\"}')")
    conn.execute("INSERT INTO memo_documents VALUES (3,'45/2026','مذكرة في واقعة تأخر','تأخر المدعى عليه عن السداد',"
                 "'المادة 49 من قانون السلطة القضائية','إلزام المدعى عليه بالسداد')")
    conn.execute("INSERT INTO correspondence_workspaces VALUES (2,'مكاتبة','النيابة الإدارية','120','طلب بيانات عن التفتيش',"
                 "'45/2026','نطلب موافاتنا ببيانات التفتيش القضائي الخاص بالقاضي')")
    conn.execute("INSERT INTO monthly_stats_history VALUES (1,'2026-10','فرع القاهرة','التفتيش القضائي',"
                 "'بلغت نسبة الإنجاز خمسة وثمانين بالمائة','خطاب رسمي بشأن الإحصاء الشهري')")
    conn.execute("INSERT INTO promotion_workspaces VALUES (1,'أحمد محمد','قاضي أول','نيابة استئناف القاهرة',"
                 "'تقرير الترقية: يستحق الدرجة الممتازة لتجاوزه النصاب المقرر','')")
    conn.execute("INSERT INTO reference_docs VALUES (3,'قانون','المكتبة','قانون السلطة القضائية — المادة 49',"
                 "'المادة 49: يكون تعيين أعضاء النيابة الإدارية بقرار من رئيس الهيئة بعد موافقة المجلس الأعلى.',1,1)")


def questions_from(docs, n=15):
    """سؤال من نص المقطع نفسه: يقيس ثبات الترتيب عند اتساع المستودع، لا جودة إعادة الصياغة."""
    out = []
    for i, doc in enumerate(docs):
        for _page, piece in chunks_of(doc)[:3]:
            words = [w for w in re.sub(r"[^\w\s]", " ", piece).split() if len(w) > 3][:10]
            if len(words) >= 6:
                out.append((" ".join(words), i))
        if len(out) >= n:
            break
    return out[:n]


def seed_many(conn, count=300):
    """أقسام بحجم واقعي: مئات المذكرات والفحوص، حتى تكون المزاحمة حقيقية لا شكلية."""
    names = ["أحمد", "محمد", "مصطفى", "إبراهيم", "خالد", "سامي", "هشام", "طارق", "عمرو", "ياسر"]
    subjects = ["تأخر في إصدار الأحكام", "إهمال في تسجيل القضايا", "شكوى من متقاضٍ", "طلب بيانات",
                "مخالفة مسلكية", "مراجعة إحصاء شهري", "تقرير ترقية سنوي", "استعجال رد"]
    for i in range(count):
        nm = names[i % len(names)]
        sub = subjects[i % len(subjects)]
        ref = f"{100 + i}/2026"
        kind = i % 6
        if kind == 0:
            conn.execute("INSERT INTO memo_documents VALUES (?,?,?,?,?,?)",
                         (100 + i, ref, f"مذكرة {sub} — {nm}",
                          f"تبين أن {nm} تأخر في مباشرة التحقيق رقم {i} رغم توجيهاته المتكررة.",
                          "المادة 49 من قانون السلطة القضائية", "طلب اتخاذ اللازم قانونًا"))
        elif kind == 1:
            conn.execute("INSERT INTO inspection_records VALUES (?,?,?,?,?)",
                         (100 + i, ref, f"فحص {nm} — {sub}", "فني",
                          json.dumps({"draft_memo": f"تبين من الفحص أن {nm} أهمل في {sub} ويلزم توجيه ملاحظة مكتوبة."}, ensure_ascii=False)))
        elif kind == 2:
            conn.execute("INSERT INTO correspondence_workspaces VALUES (?,?,?,?,?,?,?)",
                         (100 + i, "مكاتبة", f"جهة {i % 20}", ref, f"مكاتبة بشأن {sub}", ref,
                          f"نطلب موافاتنا بما يلزم عن {sub}"))
        elif kind == 3:
            conn.execute("INSERT INTO monthly_stats_history VALUES (?,?,?,?,?,?)",
                         (100 + i, f"2026-{1 + i % 12:02d}", f"فرع {i % 15}", "النيابة الإدارية",
                          f"نسبة الإنجاز {50 + i % 50}% عن {sub}", ""))
        elif kind == 4:
            conn.execute("INSERT INTO promotion_workspaces VALUES (?,?,?,?,?,?)",
                         (100 + i, f"{nm} {i}", "قاضي أول", f"نيابة {i % 12}",
                          f"تقرير ترقية {nm}: يستحق الدرجة الممتازة، وقد روعي في التقدير {sub}.", ""))
        else:
            conn.execute("INSERT INTO reference_docs VALUES (?,?,?,?,?,?,?)",
                         (100 + i, "نموذج استرشادي", "نماذج المكاتبات", f"نموذج مكاتبة — {sub}",
                          f"نموذج استرشادي لمكاتبة بشأن {sub} موجه إلى الجهة المختصة، مع بيان المرفقات.", 1, 1))


def main():
    docs = library_docs()
    lib_chunks = []
    for i, doc in enumerate(docs):
        for _p, piece in chunks_of(doc):
            lib_chunks.append((i, piece))
    qs = questions_from(docs)
    conn = sqlite3.connect(":memory:")
    seed_sections(conn)
    seed_many(conn)
    sec = []
    for kind, source, _ref, body, _case in _ns["_scope_documents"](conn, ""):
        for _p, piece in chunks_of(body):
            sec.append((kind, piece))
    base1 = base3 = merged1 = merged3 = appended3 = 0
    for q, gold in qs:
        order = [i for i, _ in R.rank([c[1] for c in lib_chunks], q, k=3)]
        base1 += bool(order[:1]) and lib_chunks[order[0]][0] == gold
        base3 += any(lib_chunks[i][0] == gold for i in order)
        pool = [("lib", c[1], c[0]) for c in lib_chunks] + [("sec", c[1], None) for c in sec]
        morder = [i for i, _ in R.rank([p[1] for p in pool], q, k=3)]
        merged1 += bool(morder[:1]) and pool[morder[0]][2] == gold
        merged3 += any(pool[i][2] == gold for i in morder)
        appended3 += any(lib_chunks[i][0] == gold for i in order)
    n = len(qs)
    sec_qs = [("نموذج الفحص الفني وحيثياته", "template"), ("الدرجة الممتازة في تقرير الترقية", "promotion"),
              ("نسبة الإنجاز في الإحصاء الشهري", "stats"), ("طلب بيانات من النيابة الإدارية", "correspondence"),
              ("إهمال في تسجيل القضايا وتأخر في إصدار الأحكام", "inspection"),
              ("مذكرة إلزام المدعى عليه بالسداد", "memo")]
    hit = 0
    for q, kind in sec_qs:
        got = section_passages(conn, q, "")
        hit += any(p["section"] == kind for p in got)
    print(f"أسئلة المكتبة: {n}")
    print(f"  المكتبة وحدها           : الأول {base1}/{n} | ضمن أول 3 {base3}/{n}")
    print(f"  كل الأقسام في ترتيب واحد: الأول {merged1}/{n} | ضمن أول 3 {merged3}/{n}")
    print(f"  المكتبة ثم الأقسام      : ضمن أول 3 {appended3}/{n}")
    print(f"أسئلة الأقسام: {hit}/{len(sec_qs)} وجدت قسمها الصحيح")
    print(f"حجم مقاطع المكتبة: {len(lib_chunks)} | مقاطع الأقسام: {len(sec)}")
    return base3, merged3, appended3, hit, n


if __name__ == "__main__":
    main()
