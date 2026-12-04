# -*- coding: utf-8 -*-
"""Witness/service/adjournment checklist: extraction and the never-settled-alone rule."""
import os
import sys
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")

import tempfile
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())

import witness_checks as wc


def item(i, text, dates=()):
    return {"id": f"E{i}", "text": text, "dates": list(dates), "page": i}


FULL = [
    item(1, "قرر عضو التحقيق استدعاء الشاهد الأول لسماع أقواله في الواقعة.", [date(2026, 3, 1)]),
    item(2, "تأجلت الجلسة لعدم حضور الشاهد رغم استدعائه.", [date(2026, 3, 20)]),
    item(3, "تأجلت الجلسة مرة أخرى للسبب ذاته.", [date(2026, 4, 10)]),
    item(4, "تم التصرف في القضية دون سماع الشاهد.", [date(2026, 5, 2)]),
]
WITH_SERVICE = FULL + [
    item(5, "أعلن الشاهد بموعد الجلسة بقلم المحضرين وثبت محضر إعلانه.", [date(2026, 3, 2)]),
    item(6, "جدد الاستدعاء وقرر ضبط وإحضار الشاهد بعد تخلفه.", [date(2026, 3, 21)]),
]


class ChecklistTests(unittest.TestCase):
    def test_full_scenario_alert_is_never_settled_alone(self):
        out = wc.extract_checklist(FULL)
        self.assertEqual(len(out["alerts"]), 1)
        a = out["alerts"][0]
        self.assertEqual(a["kind"], "witness_not_heard")
        self.assertIn("ليس مأخذًا ثابتًا", a["title"])
        self.assertIn("صحة إعلان الشاهد", a["detail"])
        self.assertIn("الأدلة البديلة", a["detail"])
        self.assertIn("لا إثبات إعلان موثق", a["detail"])       # ينقص الأوراق
        self.assertIn("متابعة تنفيذ الاستدعاء", a["detail"])
        self.assertIn("احتمالات للتحقق لا وقائع ثابتة", a["counterpoint"])
        ids = {e["id"] for e in a["evidence"]}
        self.assertEqual(ids, {"E1", "E2", "E4"})

    def test_service_and_followup_remove_missing_bits_but_alert_stays(self):
        out = wc.extract_checklist(WITH_SERVICE)
        a = out["alerts"][0]
        self.assertNotIn("ما ينقص الأوراق المدخلة", a["detail"])
        self.assertIn("ليس مأخذًا ثابتًا", a["title"])  # يبقى سؤال تحقق حتى مع الإعلان

    def test_date_order_contradiction_flagged(self):
        bad = [FULL[0],
               item(2, "تم التصرف في القضية دون سماع الشاهد.", [date(2026, 2, 1)]),
               item(3, "تأجلت الجلسة لعدم حضور الشاهد.", [date(2026, 3, 20)])]
        out = wc.extract_checklist(bad)
        self.assertIn("يسبق آخر استدعاء", out["alerts"][0]["detail"])

    def test_no_witnesses_no_alert_all_undocumented(self):
        out = wc.extract_checklist([item(1, "محضر فحص مستندات مالية ودفاتر حسابات فقط.")])
        self.assertEqual(out["alerts"], [])
        for row in out["checklist"]:
            self.assertEqual(row["status"], "غير موثق في الأوراق المدخلة")
        self.assertIn("لا تثبت مسؤولية", out["notice"])

    def test_checklist_covers_all_six_axes_plus_followup(self):
        out = wc.extract_checklist(WITH_SERVICE)
        keys = [r["key"] for r in out["checklist"]]
        self.assertEqual(keys, ["witnesses", "summons", "service", "absences",
                                "adjournments", "dispositions", "followups"])
        adj = next(r for r in out["checklist"] if r["key"] == "adjournments")
        self.assertIn("2 تاريخًا مميزًا", adj["note"])


class RealFileRetest(unittest.TestCase):
    """إعادة اختبار ملاحظة «شاهد لم يحضر» على نص ملفه الحقيقي المعتمد في المراجعة."""

    def test_real_file_never_yields_settled_objection(self):
        try:
            import main
            conn = main.sqlite3.connect(main.DB_NAME)
            rows = conn.execute(
                "SELECT page_number, reviewed_text FROM pdf_page_reviews "
                "WHERE decision='approved' AND length(reviewed_text) > 30 ORDER BY page_number").fetchall()
            conn.close()
        except Exception as exc:
            raise unittest.SkipTest(f"no sandbox review DB: {exc}")
        if len(rows) < 5:
            raise unittest.SkipTest("not enough approved pages in sandbox DB")
        items = [{"id": f"P{p}", "text": t, "dates": [], "page": p} for p, t in rows]
        out = wc.extract_checklist(items)
        # أياً كان ما رُصد: لا عبارة مأخذ ثابت، والتنبيه يبقى سؤال تحقق
        for a in out["alerts"]:
            self.assertIn("ليس مأخذًا ثابتًا", a["title"])
            self.assertIn("يلزم التحقق", a["detail"])
        self.assertEqual(len(out["checklist"]), 7)
        print("\n[real-file] alerts:", len(out["alerts"]),
              "| documented rows:", sum(1 for r in out["checklist"] if r["status"].startswith("موثق")))


if __name__ == "__main__":
    unittest.main()
