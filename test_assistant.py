# -*- coding: utf-8 -*-
"""Unified assistant: Arabic commands, sourced answers, read-only. Synthetic only."""
import os, sys, tempfile, unittest, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())
import assistant as A

TEXT = ("[صفحة 1]\nتقدم العامل سامي بشكوى بتاريخ 14/10/2026 ضد مسؤول المخازن بشأن تأخر صرف المستحقات.\n"
        "[صفحة 2]\nوتمسك مسؤول المخازن بأن الصرف تم بموجب إذن الاستلام وانكر وجود أي تأخير.\n"
        "وطلب العامل الاطلاع على سجل الصرف الخاص بالشهر الماضي.")
CTX = {"extracted_text": TEXT, "draft_memo": "ينبغي فحص إذن الاستلام وسجل الصرف قبل الرد على الطلب المقدم",
       "numeric_checks": [{"page": 1, "used": "١٤/١٠/٢٠٢٦", "first_read": "x", "confirmed": False}],
       "timeline_rows": [{"date": "14/10/2026", "event": "شكوى", "source": "[E1]"}], "issue_rows": [], "extraction_rows": []}

class Intents(unittest.TestCase):
    def test_arabic_commands(self):
        cases = {"راجع المشروع": "review", "من فضلك راجعي المشروع": "review", "طبّق تفضيلاتي": "apply_memory",
                 "ما الأرقام التي تحتاج تأكيدًا؟": "numbers", "اعرض التسلسل الزمني": "timeline",
                 "ما الدفوع الواردة؟": "defenses", "ابحث عن شكوى المخازن": "search", "ماذا طلب العامل؟": "ask"}
        for q, want in cases.items():
            self.assertEqual(A.detect_intent(q), want, q)

class Handlers(unittest.TestCase):
    rules = [{"id": 1, "kind": "replace", "before": "ينبغي", "after": "يلزم", "note": "", "enabled": True}]
    def test_commands_use_open_file(self):
        r = A.answer_command("numbers", "", CTX); self.assertIn("1 رقم", r["answer"]); self.assertEqual(r["sources"][0]["source"], "صفحة 1")
        r = A.answer_command("timeline", "", CTX); self.assertIn("14/10/2026", r["sources"][0]["text"])
        r = A.answer_command("defenses", "", CTX); self.assertTrue(any("تمسك" in s["text"] or "طلب" in s["text"] for s in r["sources"]))
        r = A.answer_command("review", "", CTX, None, self.rules); self.assertEqual(r["kind"], "review"); self.assertIn("report", r)
        r = A.answer_command("apply_memory", "", CTX, None, self.rules)
        self.assertEqual(r["kind"], "proposal"); self.assertTrue(r["proposed_text"].startswith("يلزم"))
    def test_no_open_file_is_said_plainly(self):
        self.assertIn("لا يوجد", A.answer_command("review", "", {})["answer"])
        self.assertIn("لا توجد", A.answer_command("numbers", "", {})["answer"])
    def test_passages_carry_page_labels(self):
        hits = A.top_passages("ماذا طلب العامل الاطلاع سجل الصرف", A.chunks_from_context(CTX))
        self.assertTrue(hits); self.assertIn("صفحة 2", hits[0]["source"])
    def test_model_answer_needs_real_quotes(self):
        p = [{"source": "s", "text": "وطلب العامل الاطلاع على سجل الصرف الخاص بالشهر الماضي"}]
        ok = A.accept_model_answer({"answer": "طلب الاطلاع على السجل", "quotes": ["الاطلاع على سجل الصرف"]}, p)
        bad = A.accept_model_answer({"answer": "اختلس المبلغ", "quotes": ["اعترف باختلاس المبلغ كاملا"]}, p)
        self.assertTrue(ok); self.assertIsNone(bad)

class Endpoint(unittest.TestCase):
    def test_endpoint(self):
        from fastapi.testclient import TestClient
        import httpx, main
        with TestClient(main.app) as c:
            tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            H = {"X-Vault-Token": tok}
            self.assertEqual(c.post("/api/assistant", headers=H, json={"question": ""}).status_code, 422)
            self.assertEqual(c.post("/api/assistant", json={"question": "x"}).status_code in (401, 403, 423), True)
            real_post, real_state = main.local_ollama_post, main.local_ai_state

            async def offline():
                return {"online": False, "installed": [], "model": main.OLLAMA_MODEL, "model_installed": False,
                        "bundle_present": False, "error": "ConnectError"}

            async def online():
                return {"online": True, "installed": [main.OLLAMA_MODEL], "model": main.OLLAMA_MODEL,
                        "model_installed": True, "bundle_present": True, "error": ""}

            def reply(payload):
                async def _fake(client, url, *, json):
                    body = {"message": {"content": __import__("json").dumps(payload, ensure_ascii=False)}}
                    return httpx.Response(200, json=body, request=httpx.Request("POST", url))
                return _fake

            try:
                main.local_ai_state = offline
                r = c.post("/api/assistant", headers=H, json={"question": "ماذا طلب العامل؟", "section": "section-inspections", "context": CTX}).json()
                self.assertEqual(r["kind"], "search_only"); self.assertTrue(r["read_only"]); self.assertTrue(r["sources"])
                self.assertIn("لا يوجد محرك", r["model_note"])
                main.local_ai_state = online
                main.local_ollama_post = reply({"answer": "طلب العامل الاطلاع على السجل", "quotes": ["الاطلاع على سجل الصرف"]})
                r = c.post("/api/assistant", headers=H, json={"question": "ماذا طلب العامل؟", "context": CTX}).json()
                self.assertEqual(r["kind"], "answer"); self.assertTrue(r["quotes"])
                main.local_ollama_post = reply({"answer": "اختلس", "quotes": ["اعترف باختلاس المبلغ كاملا"]})
                r = c.post("/api/assistant", headers=H, json={"question": "ماذا طلب العامل؟", "context": CTX}).json()
                self.assertEqual(r["kind"], "search_only"); self.assertIn("رفضت", r["model_note"])
            finally:
                main.local_ollama_post = real_post
                main.local_ai_state = real_state
            r = c.post("/api/assistant", headers=H, json={"question": "راجع المشروع", "context": CTX}).json()
            self.assertEqual(r["intent"], "review")
            self.assertIn("jias-assistant", c.get("/js/model-controls.js").text)

if __name__ == "__main__": unittest.main()
