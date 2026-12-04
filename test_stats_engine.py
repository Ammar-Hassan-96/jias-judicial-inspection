# -*- coding: utf-8 -*-
"""Statistics engine: programmatic recomputation, 80% target, contradictions, Word path.

كل البيانات هنا اصطناعية للاختبار فقط (أسماء وأرقام مختلقة معلّمة)، ولا تصل إلى المستخدم.
"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())

import stats_engine as se

# بيانات اصطناعية معلّمة — ليست من ملف العميل
SYNTH_GENERAL = [
    {"category": "المحال", "prev_years": 100, "current_year": 50, "total": 150},
    {"category": "المنتهي", "prev_years": 60, "current_year": 30, "total": 90},
    {"category": "المتبقي - تحقيق", "prev_years": 20, "current_year": 10, "total": 999},  # خطأ مقصود
    {"category": "المتبقي - مكتب فني", "prev_years": 20, "current_year": 10, "total": 30},
    {"category": "الإجمالي العام للمتبقي", "prev_years": 40, "current_year": 20, "total": 60},
]
SYNTH_MEMBERS = [
    {"name": "عضو اصطناعي أول", "rank": "وكيل", "join_date": "2020-01-15",
     "pending_cases": 12, "achievement_rate": "٨٥٫٥", "prev_status": "", "recommended_action": ""},
    {"name": "عضو اصطناعي ثانٍ", "rank": "رئيس نيابة", "join_date": "2019-06-01",
     "pending_cases": 30, "achievement_rate": 70, "prev_status": "", "recommended_action": ""},
]


class RecomputeTests(unittest.TestCase):
    def test_wrong_stated_total_flagged_and_computed_wins(self):
        out = se.recompute({"general_stats": [dict(r) for r in SYNTH_GENERAL], "members": []}, 80.0,
                           stat_month="2026-10")
        row = next(r for r in out["general_stats"] if r["category"] == "المتبقي - تحقيق")
        self.assertEqual(row["total"], 30)  # المحسوب، لا المكتوب 999
        ids = [c["id"] for c in out["verification"]["contradictions"]]
        self.assertIn("row_total", ids)
        self.assertFalse(out["verification"]["clean"])

    def test_grand_total_and_balance_pass_on_consistent_data(self):
        rows = [dict(r) for r in SYNTH_GENERAL]
        rows[2]["total"] = 30  # صحّح الخطأ المقصود
        out = se.recompute({"general_stats": rows, "members": []}, 80.0, stat_month="2026-10")
        grand = next(r for r in out["general_stats"] if r["category"].startswith("الإجمالي العام"))
        self.assertEqual(grand["total"], 60)
        ok_ids = [c["id"] for c in out["verification"]["checks"] if c["ok"]]
        self.assertIn("grand_total", ok_ids)
        self.assertIn("balance_prev", ok_ids)    # 100-60 = 40
        self.assertIn("balance_current", ok_ids)  # 50-30 = 20

    def test_balance_mismatch_flagged(self):
        rows = [dict(r) for r in SYNTH_GENERAL]
        rows[2]["total"] = 30
        rows[4] = {"category": "الإجمالي العام للمتبقي", "prev_years": 41, "current_year": 20, "total": 61}
        # اجعل مجموع صفوف المتبقي يطابق الإجمالي حتى لا يصححه فحص grand_total
        rows[2]["prev_years"] = 21
        rows[2]["total"] = 31
        out = se.recompute({"general_stats": rows, "members": []}, 80.0, stat_month="2026-10")
        ids = [c["id"] for c in out["verification"]["contradictions"]]
        self.assertIn("balance_prev", ids)

    def test_deviation_from_target_and_arabic_digits(self):
        out = se.recompute({"general_stats": [], "members": [dict(m) for m in SYNTH_MEMBERS]}, 80.0,
                           stat_month="2026-10")
        m1, m2 = out["members"]
        self.assertEqual(m1["achievement_rate"], 85.5)   # ٨٥٫٥ عربية
        self.assertEqual(m1["deviation"], 5.5)
        self.assertEqual(m2["deviation"], -10.0)
        summary = next(c for c in out["verification"]["checks"] if c["id"] == "target_summary")
        self.assertIn("1 من 2", summary["detail"])

    def test_period_and_range_checks(self):
        members = [{"name": "عضو اصطناعي", "join_date": "2027-01-01", "achievement_rate": 120}]
        out = se.recompute({"general_stats": [], "members": members}, 80.0, stat_month="2026-10")
        ids = [c["id"] for c in out["verification"]["contradictions"]]
        self.assertIn("member_join_period", ids)
        self.assertIn("member_rate_range", ids)
        bad_month = se.recompute({"general_stats": [], "members": []}, 80.0, stat_month="أكتوبر")
        self.assertIn("period_month", [c["id"] for c in bad_month["verification"]["contradictions"]])

    def test_negative_and_missing_rate(self):
        rows = [{"category": "المحال", "prev_years": -5, "current_year": 3}]
        members = [{"name": "عضو اصطناعي بلا نسبة", "join_date": "", "achievement_rate": None}]
        out = se.recompute({"general_stats": rows, "members": members}, 80.0, stat_month="2026-10")
        ids = [c["id"] for c in out["verification"]["contradictions"]]
        self.assertIn("negative", ids)
        self.assertIn("member_rate_missing", ids)
        self.assertIsNone(out["members"][0]["deviation"])


class DocxBuilderTests(unittest.TestCase):
    def _record(self):
        data = se.recompute({"general_stats": [dict(r) for r in SYNTH_GENERAL],
                             "members": [dict(m) for m in SYNTH_MEMBERS],
                             "report_text": "مسودة تحليل اصطناعية للاختبار.",
                             "official_letter": "مكاتبة اصطناعية للاختبار."},
                            80.0, stat_month="2026-10")
        return {"stat_month": "2026-10", "branch": "فرع اصطناعي", "entity_name": "جهة اصطناعية",
                "target_rate": 80.0, "general_stats": data["general_stats"], "members": data["members"],
                "report_text": data["report_text"], "official_letter": data["official_letter"],
                "verification": data["verification"]}

    def test_docx_contains_computed_numbers_and_watermark(self):
        import docx
        from docx.oxml.ns import qn
        buf = se.build_report_docx(self._record(), watermark="بيانات اصطناعية للاختبار — ليست تقريرًا حقيقيًا")
        doc = docx.Document(io.BytesIO(buf.read()))
        all_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("بيانات اصطناعية للاختبار", all_text)
        self.assertIn("محسوبة برمجيًا", all_text)
        self.assertIn("مسودة", all_text)
        # الجدول العام: خلية الإجمالي لصف تحقيق = 30 المحسوبة، لا 999 المكتوبة
        gen = doc.tables[0]
        row = next(r for r in gen.rows if "تحقيق" in r.cells[0].text)
        self.assertEqual(row.cells[3].text.strip(), "30")
        # جدول الأعضاء: الانحراف المحسوب +5.5
        mem = doc.tables[1]
        mrow = next(r for r in mem.rows if "أول" in r.cells[0].text)
        self.assertEqual(mrow.cells[4].text.strip(), "5.5")
        # RTL حقيقي: الجداول bidiVisual والفقرات bidi
        for t in doc.tables:
            self.assertIsNotNone(t._tbl.tblPr.find(qn("w:bidiVisual")))
        self.assertTrue(any(p._p.pPr is not None and p._p.pPr.find(qn("w:bidi")) is not None
                            for p in doc.paragraphs))

    def test_docx_verification_section_lists_contradiction(self):
        import docx
        buf = se.build_report_docx(self._record())
        doc = docx.Document(io.BytesIO(buf.read()))
        all_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("999", all_text)   # التعارض يذكر القيمة المكتوبة
        self.assertIn("✗", all_text)


class ReportEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import main
        cls.main = main
        cls.c = TestClient(main.app)
        cls.c.__enter__()
        token = cls.c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
        cls.h = {"X-Vault-Token": token}

    @classmethod
    def tearDownClass(cls):
        cls.c.__exit__(None, None, None)

    def test_blocked_without_saved_real_statement(self):
        r = self.c.post("/api/monthly-stats/report-docx", headers=self.h,
                        data={"stat_month": "2026-10", "entity_name": "جهة لم تودع شيئًا"})
        self.assertEqual(r.status_code, 404)
        self.assertIn("لا يُنشأ تقرير من بيانات افتراضية", r.json()["detail"])

    def test_report_from_saved_record(self):
        self.c.post("/api/monthly-stats/save", headers=self.h, data={
            "stat_month": "2026-10", "branch": "فرع اصطناعي", "entity_name": "جهة اصطناعية للاختبار",
            "target_rate": "80", "general_stats_json": __import__("json").dumps(SYNTH_GENERAL, ensure_ascii=False),
            "members_stats_json": __import__("json").dumps(SYNTH_MEMBERS, ensure_ascii=False),
            "applied_model": "", "report_text": "مسودة اصطناعية", "official_letter": "مكاتبة اصطناعية"})
        r = self.c.post("/api/monthly-stats/report-docx", headers=self.h,
                        data={"stat_month": "2026-10", "entity_name": "جهة اصطناعية للاختبار"})
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertIn("wordprocessingml", r.headers["content-type"])
        import docx
        doc = docx.Document(io.BytesIO(r.content))
        gen = doc.tables[0]
        row = next(x for x in gen.rows if "تحقيق" in x.cells[0].text)
        self.assertEqual(row.cells[3].text.strip(), "30")  # المحسوب لا المكتوب
        all_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertNotIn("اصطناعية للاختبار — ليست تقريرًا حقيقيًا", all_text)  # بلا علامة مائية في مسار التطبيق
        self.assertIn("التحقق البرمجي", all_text)


if __name__ == "__main__":
    unittest.main()
