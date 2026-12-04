# -*- coding: utf-8 -*-
"""طبقة القانون في الترقيات: الدرجات الأربع وشرط م49 وسبب التخطي م79."""
import importlib.util, os, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).parent


class PromotionLaw(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["JIAS_DATA_DIR"] = cls.tmp.name
        os.environ["JIAS_KEY_STORAGE"] = "file"
        spec = importlib.util.spec_from_file_location("jias_law_app", HERE / "main.py")
        app = importlib.util.module_from_spec(spec); spec.loader.exec_module(app)
        from fastapi.testclient import TestClient
        cls.c = TestClient(app.app)
        tok = cls.c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
        cls.H = {"X-Vault-Token": tok}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_reference_has_four_grades_and_articles(self):
        r = self.c.get("/api/promotions/law/reference", headers=self.H)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual([g["label"] for g in d["grades"]], ["كفء", "فوق المتوسط", "متوسط", "أقل من المتوسط"])
        self.assertTrue(all(g["article"] == "م78" for g in d["grades"]))
        self.assertIn("م49", d["article_49_rule"])
        self.assertEqual({x["article"] for x in d["deadlines"]}, {"م78", "م79", "م80", "م81"})

    def test_excellent_competence_requires_kafe_in_last_two(self):
        ok = self.c.post("/api/promotions/law/eligibility", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["فوق المتوسط", "كفء", "كفء"], "years_in_grade": 3}).json()
        self.assertIn("مستوفٍ", ok["verdict"])
        two_only = self.c.post("/api/promotions/law/eligibility", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["فوق المتوسط", "كفء"], "years_in_grade": 3}).json()
        self.assertIn("لم يُحسم", two_only["verdict"])
        self.assertTrue(all(c["article"] == "م49" for c in ok["checks"]))
        bad = self.c.post("/api/promotions/law/eligibility", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["فوق المتوسط", "متوسط"], "years_in_grade": 3}).json()
        self.assertIn("غير مستوفٍ", bad["verdict"])

    def test_previous_below_above_average_blocks(self):
        d = self.c.post("/api/promotions/law/eligibility", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["متوسط", "كفء", "كفء"], "years_in_grade": 3}).json()
        self.assertIn("غير مستوفٍ", d["verdict"])

    def test_unknown_grade_is_blocker_not_guess(self):
        d = self.c.post("/api/promotions/law/eligibility", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["ممتاز", "كفء"], "years_in_grade": 3}).json()
        self.assertTrue(d["blockers"])
        self.assertIn("م78", d["blockers"][0]["article"])

    def test_missing_facts_are_flagged_not_filled(self):
        d = self.c.post("/api/promotions/law/eligibility", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["كفء", "كفء"], "years_in_grade": None}).json()
        self.assertIn("يحتاج تحديدًا من الجهة", d["verdict"])
        keys = " ".join(u["check"] for u in d["undetermined"])
        self.assertIn("سنتين", keys)
        self.assertIn("ربع", keys)

    def test_skip_needs_written_reason(self):
        r = self.c.post("/api/promotions/law/skip-notice", headers=self.H, json={"member_name": "أ.ب", "skip_reason": ""})
        self.assertEqual(r.status_code, 400)
        self.assertIn("م79", r.text)
        ok = self.c.post("/api/promotions/law/skip-notice", headers=self.H, json={
            "member_name": "أ.ب", "skip_reason": "لم يحل دوره"}).json()
        self.assertEqual(ok["notice_days_before_movement"], 30)
        self.assertEqual(ok["objection_days"], 15)

    def test_alerts_compute_due_dates_and_flag_missing_anchor(self):
        r = self.c.post("/api/promotions/law/records", headers=self.H, json={
            "member_name": "أ.ب", "ratings": ["كفء", "كفء"], "years_in_grade": 3,
            "inspection_end": "2026-09-30", "notice_date": "2026-10-01"})
        self.assertEqual(r.status_code, 200, r.text)
        d = self.c.get("/api/promotions/law/alerts", headers=self.H).json()
        by_key = {a["key"]: a for a in d["alerts"] if a["record_id"] == r.json()["id"]}
        self.assertEqual(by_key["report_filing"]["due"], "2026-11-29")
        self.assertEqual(by_key["report_filing"]["article"], "م78")
        self.assertEqual(by_key["objection"]["due"], "2026-10-16")
        self.assertEqual(by_key["objection"]["article"], "م79")
        self.assertIn(by_key["report_filing"]["status"], {"overdue", "due_soon", "open"})
        # مهلة الإخطار قبل الحركة لا تُحسب بعد تاريخ الإخطار: تحتاج تاريخ الحركة
        self.assertEqual(by_key["movement_notice"]["due"], "")
        self.assertEqual(by_key["movement_notice"]["status"], "undetermined")
        # سجل بلا تاريخ انتهاء تفتيش لا يُخترع له تاريخ
        r2 = self.c.post("/api/promotions/law/records", headers=self.H, json={"member_name": "ج.د", "ratings": ["كفء"]})
        d2 = self.c.get("/api/promotions/law/alerts", headers=self.H).json()
        blank = [a for a in d2["alerts"] if a["record_id"] == r2.json()["id"] and a["key"] == "report_filing"][0]
        self.assertEqual(blank["status"], "undetermined")
        self.assertEqual(blank["due"], "")

    def test_saving_same_member_updates_instead_of_duplicating(self):
        first = self.c.post("/api/promotions/law/records", headers=self.H, json={
            "member_name": "س.ع", "ratings": ["كفء", "كفء"], "inspection_end": "2026-09-30"}).json()
        second = self.c.post("/api/promotions/law/records", headers=self.H, json={
            "member_name": "س.ع", "ratings": ["كفء", "كفء"], "inspection_end": "2026-10-31"}).json()
        self.assertEqual(first["id"], second["id"])
        d = self.c.get("/api/promotions/law/alerts", headers=self.H).json()
        mine = [a for a in d["alerts"] if a["record_id"] == first["id"] and a["key"] == "report_filing"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["due"], "2026-12-30")

    def test_record_requires_member_name(self):
        r = self.c.post("/api/promotions/law/records", headers=self.H, json={"member_name": "  "})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
