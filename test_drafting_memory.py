# -*- coding: utf-8 -*-
"""Drafting memory: style only, no case facts, no training. Synthetic only."""
import os, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("JIAS_KEY_STORAGE", "file")
os.environ.setdefault("JIAS_DATA_DIR", tempfile.mkdtemp())
import drafting_memory as dm, project_review as pr

class Rules(unittest.TestCase):
    def test_private_things_are_rejected(self):
        for bad in ("القضية 4521 لسنة كذا", "قرر المهندس سامح راضي أن", "قال الشاهد «لم أحضر»", "عقد مع John Smith", "تاريخ 14/10/2026",
                    "كلمة " * 30):
            rej, _ = dm.check_entry(bad, "x")
            self.assertTrue(rej, bad)

    def test_generic_style_is_accepted(self):
        rej, warn = dm.check_entry("ينبغي أن يتم", "يلزم")
        self.assertEqual((rej, warn), ([], []))

    def test_overlap_with_open_case_needs_confirmation(self):
        src = "تقدم مسؤول المخازن بطلب لصرف المستحقات المتأخرة للعامل"
        rej, warn = dm.check_entry("طلب لصرف المستحقات المتأخرة", "طلب", src)
        self.assertEqual(rej, []); self.assertTrue(warn)

    def test_apply_and_prompt(self):
        rules = [{"id": 1, "kind": "replace", "before": "ينبغي", "after": "يلزم", "note": "", "enabled": True},
                 {"id": 2, "kind": "replace", "before": "ربما", "after": "يحتمل", "note": "", "enabled": False},
                 {"id": 3, "kind": "style", "before": "", "after": "", "note": "ابدأ الرأي بعبارة يرى الفاحص", "enabled": True}]
        text, applied = dm.apply_rules("ينبغي فحص السجل ربما", rules)
        self.assertEqual(text, "يلزم فحص السجل ربما"); self.assertEqual(applied[0]["count"], 1)
        p = dm.prompt_text(rules)
        self.assertIn("يلزم", p); self.assertNotIn("يحتمل", p); self.assertIn("يرى الفاحص", p)
        self.assertIn("ليست وقائع", p)

    def test_suggest_from_edit_skips_private_edits(self):
        orig = "ينبغي فحص السجل بتاريخ 14/10/2026 لدى المهندس سامح راضي ثم الرد"
        edit = "يلزم فحص السجل بتاريخ 15/10/2026 لدى المهندس منير حسن ثم الرد"
        good, rejected = dm.suggest_from_edit(orig, edit)
        self.assertTrue(any(g["before"] == "ينبغي" and g["after"] == "يلزم" for g in good))
        self.assertTrue(all("2026" not in g["before"] + g["after"] for g in good))
        self.assertGreaterEqual(rejected, 1)

    def test_no_training_or_network_code(self):
        for f in ("drafting_memory.py", "jias_parts/p11_drafting_memory.py"):
            src = (HERE / f).read_text(encoding="utf-8")
            for word in ("httpx", "ollama", "fine_tune", "requests", "urllib", "socket"):
                self.assertNotIn(word, src.lower().replace("«", ""), f + " " + word)

class Api(unittest.TestCase):
    def test_full_flow_and_persistence(self):
        from fastapi.testclient import TestClient
        import main
        with TestClient(main.app) as c:
            tok = c.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]
            H = {"X-Vault-Token": tok}
            self.assertEqual(c.post("/api/drafting-memory", headers=H, json={"kind": "replace", "before": "القضية 4521", "after": "x"}).status_code, 422)
            r = c.post("/api/drafting-memory", headers=H, json={"kind": "replace", "before": "ينبغي", "after": "يلزم"})
            self.assertEqual(r.status_code, 200); rid = r.json()["id"]
            self.assertEqual(c.post("/api/drafting-memory", headers=H, json={"kind": "style", "note": "ابدأ الرأي بعبارة يرى الفاحص"}).status_code, 200)
            self.assertEqual(c.post("/api/drafting-memory", headers=H, json={"kind": "replace", "before": "طلب لصرف المستحقات المتأخرة", "after": "طلب",
                             "source_text": "تقدم بطلب لصرف المستحقات المتأخرة للعامل"}).status_code, 409)
            self.assertEqual(len(c.get("/api/drafting-memory", headers=H).json()["rules"]), 2)
            out = c.post("/api/drafting-memory/apply", headers=H, json={"text": "ينبغي الفحص"}).json()
            self.assertEqual(out["text"], "يلزم الفحص")
            self.assertIn("يلزم", main.drafting_memory_instruction())
            rep = pr.build_report({"extracted_text": "x", "draft_memo": "التحليل غير مكتمل"}, None, None, main.drafting_memory_rules())
            self.assertIsInstance(rep["notes"], list)
            memo = {"extracted_text": "نص", "draft_memo": "ينبغي أن يفحص الفاحص السجل كاملا قبل الرد على الطلب المقدم من العامل", "issue_rows": [], "extraction_rows": []}
            rep = pr.build_report(memo, None, None, main.drafting_memory_rules())
            self.assertTrue(any("صحّحتها سابقًا" in n["note"] for n in rep["notes"]))
            c.post(f"/api/drafting-memory/{rid}/toggle", headers=H, json={"enabled": False})
            self.assertEqual(c.post("/api/drafting-memory/apply", headers=H, json={"text": "ينبغي الفحص"}).json()["text"], "ينبغي الفحص")
            self.assertNotIn("استعمل «يلزم»", main.drafting_memory_instruction())
        with TestClient(main.app) as c2:   # new session: the rules are still stored (restart / update safe)
            self.assertTrue(len(main.drafting_memory_rules()) >= 2)
            c2.delete(f"/api/drafting-memory/{rid}", headers={"X-Vault-Token": c2.post("/api/vault/setup-or-verify", json={"password": "Synthetic-Pass-2026!"}).json()["token"]})
            self.assertEqual(len(main.drafting_memory_rules()), 1)

    def test_page_has_panel(self):
        from fastapi.testclient import TestClient
        import main
        with TestClient(main.app) as c:
            self.assertIn("drafting-memory-panel", c.get("/").text)

if __name__ == "__main__": unittest.main()
