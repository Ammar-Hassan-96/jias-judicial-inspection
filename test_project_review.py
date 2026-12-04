# -*- coding: utf-8 -*-
"""Project review: planted mistakes must be found; clean text must not be flagged for them. Synthetic only."""
import os, sys, tempfile, unittest, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())
import project_review as pr

SOURCE = ("تقدم العامل سامي بشكوى بتاريخ 14/10/2026 ضد مسؤول المخازن بشأن تأخر صرف المستحقات.\n"
          "وتمسك مسؤول المخازن بأن الصرف تم بموجب إذن الاستلام رقم 4521 وانكر وجود أي تأخير.\n"
          "وطلب العامل الاطلاع على سجل الصرف الخاص بالشهر الماضي.")
CLEAN = ("أولًا: الوقائع\n"
         "تقدم العامل سامي بشكوى بتاريخ 14/10/2026 ضد مسؤول المخازن بشأن تأخر صرف المستحقات.\n\n"
         "ثانيًا: الفحص\n"
         "تمسك مسؤول المخازن بأن الصرف تم بموجب إذن الاستلام رقم 4521 وانكر وجود أي تأخير، ويلزم فحص إذن الاستلام.\n\n"
         "طلب العامل الاطلاع على سجل الصرف الخاص بالشهر الماضي ويلزم تمكينه من الاطلاع على السجل.")
def base(memo):
    return {"extracted_text": SOURCE, "draft_memo": memo, "reference_rows": [], "analysis_status": "final",
            "issue_rows": [{"heading": "تأخر الصرف", "evidence_ids": ["E1"], "reference_ids": [], "substantive": "تحليل", "counterpoint": "رد"}],
            "extraction_rows": [{"id": "E1", "summary": "x"}], "draft_ready": True}

def cats(rep, cat): return [n for n in rep["notes"] if n["category"] == cat]

class Review(unittest.TestCase):
    def test_clean_memo_has_no_fact_date_article_or_defense_flags(self):
        rep = pr.build_report(base(CLEAN))
        for c in ("الوقائع", "الإجراءات", "المراجع القانونية", "الردود على الدفوع", "سلامة الصياغة"):
            self.assertEqual([n["note"] for n in cats(rep, c) if n["severity"] != pr.INFO], [], c)

    def test_planted_mistakes_are_found(self):
        bad = (CLEAN + "\n\nثبت يقينًا أن المسؤول اختلس مبلغ 987654 جنيهًا من الخزينة الرئيسية بتاريخ 03/01/2026.\n\n"
               "وفقًا للمادة 77 من اللائحة تُوقع عقوبة الفصل على المسؤول فورًا.\n\n"
               "طلب العامل الاطلاع على سجل الصرف الخاص بالشهر الماضي ويلزم تمكينه من الاطلاع على السجل.")
        r = base(bad); r["numeric_check_summary"] = {"pending_check": 3}
        rep = pr.build_report(r)
        self.assertTrue(any("03/01/2026" in n["note"] for n in cats(rep, "الإجراءات")), "date")
        self.assertTrue(any("987654" in n["note"] for n in cats(rep, "الإجراءات")), "number")
        self.assertTrue(any("77" in n["note"] for n in cats(rep, "المراجع القانونية")), "article")
        self.assertTrue(cats(rep, "الوقائع"), "unsupported fact")
        self.assertTrue(any("يقين" in n["note"] for n in cats(rep, "سلامة الصياغة")), "absolute")
        self.assertTrue(any("مكررة" in n["note"] for n in cats(rep, "سلامة الصياغة")), "duplicate")
        self.assertTrue(any("لم يؤكده" in n["note"] for n in cats(rep, "اتساق النتيجة")), "pending numbers")

    def test_unanswered_defense_found(self):
        memo = "أولًا: الوقائع\nتقدم العامل سامي بشكوى بتاريخ 14/10/2026 ضد مسؤول المخازن بشأن تأخر صرف المستحقات."
        r = base(memo); r["issue_rows"][0]["counterpoint"] = ""; r["issue_rows"][0]["substantive"] = "تحليل"
        rep = pr.build_report(r)
        self.assertTrue(cats(rep, "الردود على الدفوع"))

    def test_blocked_memo_is_flagged_not_reviewed(self):
        rep = pr.build_report(base("التحليل غير مكتمل — حُجب إصدار مشروع المذكرة؛ راجع المقاطع."))
        self.assertTrue(any("محجوبة" in n["note"] for n in rep["notes"]))
        self.assertFalse(rep["approved"])

    def test_ai_notes_need_a_real_quote(self):
        r = base(CLEAN)
        raw = {"notes": [
            {"category": "الوقائع", "quote": "تقدم العامل سامي بشكوى بتاريخ", "problem": "لم يذكر الشكوى صراحة جهة الاختصاص"},
            {"category": "الوقائع", "quote": "اختلس المبلغ كاملا من الخزينة", "problem": "اقتباس من خيال النموذج"},
            {"category": "غير موجود", "quote": "تقدم العامل سامي بشكوى", "problem": "تصنيف غير معروف"}]}
        kept, dropped = pr.accept_ai_notes(raw, r)
        self.assertEqual((len(kept), dropped), (1, 2))
        self.assertTrue(kept[0]["from_ai"])

class Endpoint(unittest.TestCase):
    def test_endpoint_without_and_with_model(self):
        from fastapi.testclient import TestClient
        import main
        with TestClient(main.app) as c:
            tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            H = {"X-Vault-Token": tok}
            self.assertEqual(c.post("/api/project-review", headers=H, json={"result": "x"}).status_code, 422)
            async def down(client, url, *, json): raise RuntimeError("no model")
            real = main.local_ollama_post; main.local_ollama_post = down
            try:
                rep = c.post("/api/project-review", headers=H, json={"result": base(CLEAN), "use_ai": True}).json()
                self.assertFalse(rep["ai"]["ran"]); self.assertIn("notes", rep)
                async def fake(client, url, *, json):
                    return {"message": {"content": __import__("json").dumps({"notes": [{"category": "التسبيب", "quote": "ويلزم فحص إذن الاستلام", "problem": "التسبيب مختصر جدا"}]}, ensure_ascii=False)}}
                main.local_ollama_post = fake
                rep = c.post("/api/project-review", headers=H, json={"result": base(CLEAN), "use_ai": True}).json()
                self.assertTrue(rep["ai"]["ran"]); self.assertTrue(any(n.get("from_ai") for n in rep["notes"]))
            finally:
                main.local_ollama_post = real
            page = c.get("/").text
            self.assertIn("project-review-btn", page); self.assertIn("مراجعة المشروع بالذكاء الاصطناعي", page)

if __name__ == "__main__": unittest.main()
