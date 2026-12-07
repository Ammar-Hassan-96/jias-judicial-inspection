# -*- coding: utf-8 -*-
"""المساعد يبحث في كل الأقسام: النماذج والفحوص والمذكرات والمكاتبات والإحصاءات والترقيات.
وأهم شرط: عزل القضية — مذكرة قضية أخرى لا تظهر في مقاطع قضية مفتوحة."""
import json
import re
import sqlite3
import unittest

import assistant

_ns = {"re": re, "json": json, "assistant": assistant}
exec(open("jias_parts/p22_assistant_scope.py", encoding="utf-8").read(), _ns)
section_passages = _ns["section_passages"]


class AssistantScope(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.executescript("""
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
        self.conn.execute("INSERT INTO reference_docs VALUES (1,'نموذج استرشادي','نماذج الفحوص','نموذج الفحص الفني',"
                          "'يُحرَّر نموذج الفحص الفني بذكر اسم القاضي ومحل العمل والملاحظات الفنية، وتُرفق حيثيات الفحص كاملة.',1,1)")
        self.conn.execute("INSERT INTO inspection_records VALUES (7,'45/2026','فحص القاضي أحمد','فني ومسلكي',"
                          "'{\"draft_memo\":\"تبين من الفحص الفني للقاضي أحمد إهمال في تسجيل القضايا وتأخر في إصدار الأحكام.\"}')")
        self.conn.execute("INSERT INTO memo_documents VALUES (3,'45/2026','مذكرة في واقعة تأخر','تأخر المدعى عليه عن السداد',"
                          "'المادة 49 من قانون السلطة القضائية','إلزام المدعى عليه بالسداد')")
        self.conn.execute("INSERT INTO memo_documents VALUES (4,'99/2026','مذكرة قضية أخرى','واقعة غير متعلقة',"
                          "'مادة أخرى','طلب آخر')")
        self.conn.execute("INSERT INTO correspondence_workspaces VALUES (2,'مكاتبة','النيابة الإدارية','120','طلب بيانات عن التفتيش',"
                          "'45/2026','نطلب موافاتنا ببيانات التفتيش القضائي الخاص بالقاضي')")
        self.conn.execute("INSERT INTO monthly_stats_history VALUES (1,'2026-10','فرع القاهرة','التفتيش القضائي',"
                          "'بلغت نسبة الإنجاز خمسة وثمانين بالمائة','خطاب رسمي بشأن الإحصاء الشهري')")
        self.conn.execute("INSERT INTO promotion_workspaces VALUES (1,'أحمد محمد','قاضي أول','نيابة استئناف القاهرة',"
                          "'تقرير الترقية: يستحق الدرجة الممتازة لتجاوزه النصاب','')")

    def tearDown(self):
        self.conn.close()

    def test_templates_are_searchable(self):
        got = section_passages(self.conn, "نموذج الفحص الفني", "")
        self.assertTrue(any(p["section"] == "template" for p in got), got)
        self.assertTrue(any("نموذج الفحص" in p["source"] for p in got), got)

    def test_promotion_and_stats_and_correspondence(self):
        for question, section in (("الدرجة الممتازة في تقرير الترقية", "promotion"),
                                  ("نسبة الإنجاز في الإحصاء الشهري", "stats"),
                                  ("طلب بيانات من النيابة الإدارية", "correspondence")):
            got = section_passages(self.conn, question, "")
            self.assertTrue(any(p["section"] == section for p in got), (section, got))

    def test_case_isolation_keeps_other_cases_out(self):
        got = section_passages(self.conn, "مذكرة في واقعة تأخر", "45/2026")
        self.assertTrue(got, "لا مقاطع للقضية المفتوحة")
        self.assertFalse(any("قضية أخرى" in p["source"] for p in got), got)

    def test_every_passage_carries_its_section(self):
        for p in section_passages(self.conn, "التفتيش القضائي", ""):
            self.assertTrue(p.get("source") and p.get("section") and p.get("text"), p)

    def test_no_section_tables_is_not_an_error(self):
        conn = sqlite3.connect(":memory:")
        self.assertEqual(section_passages(conn, "أي سؤال", ""), [])
        conn.close()


if __name__ == "__main__":
    unittest.main()
