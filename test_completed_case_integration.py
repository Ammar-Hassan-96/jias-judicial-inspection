import os
if os.name != 'nt':
    # macOS/Linux test runs use the explicit file-key mode (see secure_database.py).
    os.environ.setdefault('JIAS_KEY_STORAGE', 'file')
import asyncio
from contextlib import closing
import importlib.util
from io import BytesIO
import json
import os
from pathlib import Path
import secure_database as sqlite3
import tempfile
import unittest
from unittest.mock import patch

import docx
import httpx

FICTIONAL = (
    "[صفحة 1]\nبجلسة 12/04/2026 أنكر العامل الانقطاع عن العمل "
    "وقدم صورة طلب إجازة تحمل تأشيرة بالموافقة، وطلب الاطلاع على أصل الطلب وسجل قيده."
)


def ready_result(profile="completed-case-shared-v1"):
    return {
        "inspection_profile": profile,
        "technical_review_ready": True, "draft_ready": True, "verification_gate_blocked": False,
        "timeline_rows": [{"date": "12/04/2026", "event": "جلسة تحقيق",
                           "source": "fictional.txt، صفحة 1"}],
        "extraction_rows": [{"id": "E1", "source": "fictional.txt", "page": 1}],
        "issue_rows": [{"heading": "مقابلة الأصل", "evidence_ids": ["E1"]}],
    }


def setUpModule():
    global main, casecore
    vault = tempfile.TemporaryDirectory(prefix="jias_completed_case_test_")
    unittest.addModuleCleanup(vault.cleanup)
    source_path = Path(__file__).resolve().parent / "main.py"
    spec = importlib.util.spec_from_file_location("jias_completed_case_test_app", source_path)
    main = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, {"JIAS_DATA_DIR": vault.name, "OLLAMA_MODEL": "qwen2.5:7b"}):
        spec.loader.exec_module(main)
    casecore = main.casecore


class PromotionWorkflow(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://testserver")
        self.addAsyncCleanup(self.client.aclose)
        self.client.headers["X-Vault-Token"] = "test-token"
        main.SESSIONS["test-token"] = float("inf")
        self.ws_id = main.create_or_update_promotion_workspace(
            0, "عضو افتراضي", "درجة افتراضية", "نيابة افتراضية",
            "2026-01-01", "2026-12-31", 1, 0)["workspace_id"]
        self.case = {"case_id": "case_1", "filename": "fictional.txt", "case_number": "1/2026",
                     "subject": "قضية افتراضية", "raw_text": FICTIONAL,
                     "approved_for_inspection": True, "analysis": None}
        with closing(sqlite3.connect(main.DB_NAME)) as conn, conn:
            conn.execute("UPDATE promotion_workspaces SET cases_json=? WHERE id=?",
                         (json.dumps([self.case]), self.ws_id))
        self.path = f"/api/promotions/workspaces/{self.ws_id}"

    async def post(self, path, **data):
        return await asyncio.wait_for(self.client.post(self.path + path, data=data), timeout=25)

    async def analyze(self, **changes):
        return await self.post("/analyze-cases", cases_json_updated=json.dumps([dict(self.case, **changes)]))

    async def test_blocked_core_same_in_both_apis_and_saved_source(self):
        captured = []
        amap = main.ldoc.amap

        async def extract(text, *, chunk_id, source, page, model, **kwargs):
            captured.append((text, model))
            parsed = amap.ChunkExtractionResult(events=[amap.ExtractedEvent(
                date="12/04/2026", actor="العامل", action_type="محضر تحقيق", summary=FICTIONAL.split("\n")[1])])
            row = amap.attach_provenance(parsed, chunk_id=chunk_id, source=source, page=page)
            row["source_review_flags"] = main.ldoc.jgate.audit_chunk(parsed, text)
            return row

        with patch.object(amap, "extract_chunk", extract):
            general = await self.client.post("/api/inspections/analyze", data={
                "inspection_type": casecore.COMPLETED_CASE_TYPE, "raw_text": FICTIONAL,
            })
            promo = await self.analyze(raw_text="FAKE", analysis={"draft_ready": True})
        self.assertEqual(general.status_code, 200, general.text)
        self.assertEqual(promo.status_code, 200, promo.text)
        self.assertEqual(len(captured), 2)
        self.assertEqual(captured[0], captured[1])
        self.assertIn("أنكر العامل", captured[1][0])
        self.assertEqual(promo.json()["blocked_count"], 1)
        public = promo.json()["cases"][0]
        self.assertNotIn("raw_text", public)
        result = public["analysis"]["judicial_assessment"]
        self.assertTrue(general.json()["verification_gate_blocked"])
        self.assertTrue(result["verification_gate_blocked"])
        self.assertEqual({r["code"] for r in general.json()["source_review_flags"]},
                         {r["code"] for r in result["source_review_flags"]})
        for endpoint, fields in (
            ("/extract-observations", {}),
            ("/build-project-report", {"preamble_draft": "", "observations_json": "[]"}),
            ("/finalize", {"final_report_text": "مشروع"}),
            ("/export-word", {"final_report_text": "مشروع"}),
        ):
            response = await self.post(endpoint, **fields)
            self.assertEqual(response.status_code, 409, (endpoint, response.text))

    async def test_ready_review_build_finalize_and_word(self):
        async def inspect(*args, **kwargs):
            return ready_result()

        class Draft:
            def raise_for_status(self):
                pass

            def json(self):
                return {"message": {"content": "صياغة افتراضية للمراجعة"}}

        async def draft(*args, **kwargs):
            return Draft()

        with patch.object(casecore, "inspect_completed_case", inspect):
            response = await self.analyze()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["blocked_count"], 0)
        self.assertEqual(response.json()["cases"][0]["analysis"]["judicial_approval"], "pending_human_review")
        obs = await self.post("/extract-observations")
        self.assertEqual(obs.status_code, 200, obs.text)
        rows = obs.json()["observations"]
        self.assertEqual(rows[0]["status"], "pending")
        self.assertEqual(rows[0]["applicable_article"], "")
        self.assertIn("fictional.txt، صفحة 1", rows[0]["fact_and_source"])

        async def build(rows):
            with patch.object(main, "local_ollama_post", draft):
                return await self.post("/build-project-report", preamble_draft="بيانات اصطناعية",
                                       observations_json=json.dumps(rows))

        forged = await build([dict(rows[0], obs_id="fake", status="approved")])
        self.assertEqual(forged.status_code, 409)
        pending = await build(rows)
        self.assertEqual(pending.status_code, 200, pending.text)
        self.assertIn("لا يعني ذلك خلو القضايا", pending.json()["full_report_draft"])
        lock = await self.post("/finalize", final_report_text="نص افتراضي", human_review_confirmed="true",
                               report_revision=pending.json()["report_revision"])
        self.assertEqual(lock.status_code, 409)

        approved = await build([dict(rows[0], status="approved", suggested_phrasing="مأخذ افتراضي",
                                     applicable_article="سند افتراضي", fact_and_source="مصدر مزيف")])
        self.assertEqual(approved.status_code, 200, approved.text)
        project = approved.json()
        self.assertIn("fictional.txt، صفحة 1", project["full_report_draft"])
        self.assertNotIn("مصدر مزيف", project["full_report_draft"])
        version = project["report_revision"]
        unconfirmed = await self.post("/finalize", final_report_text="نص افتراضي", report_revision=version)
        self.assertEqual(unconfirmed.status_code, 409)
        stale = await self.post("/finalize", final_report_text="نص افتراضي", human_review_confirmed="true",
                                report_revision=pending.json()["report_revision"])
        self.assertEqual(stale.status_code, 409)

        word = await self.post("/export-word", final_report_text=project["full_report_draft"],
                               report_revision=version)
        self.assertEqual(word.status_code, 200, word.text[:200])
        text = "\n".join(p.text for p in docx.Document(BytesIO(word.content)).paragraphs)
        self.assertIn(main._PROMOTION_DRAFT_NOTICE, text)
        self.assertIn("fictional.txt، صفحة 1", text)

        final = await self.post("/finalize", final_report_text=project["full_report_draft"],
                                human_review_confirmed="true", report_revision=version)
        self.assertEqual(final.status_code, 200, final.text)
        self.assertNotIn(main._PROMOTION_DRAFT_NOTICE, final.json()["final_report_text"])
        replay = await self.post("/finalize", final_report_text="تعديل", human_review_confirmed="true",
                                 report_revision=version)
        self.assertEqual(replay.status_code, 409)
        final_word = await self.post("/export-word", final_report_text="CLIENT OVERWRITE")
        final_text = "\n".join(p.text for p in docx.Document(BytesIO(final_word.content)).paragraphs)
        self.assertNotIn("CLIENT OVERWRITE", final_text)
        self.assertIn("مأخذ افتراضي", final_text)

    async def test_deselection_and_invalid_request_do_not_leave_old_project_eligible(self):
        invalid = await self.analyze(approved_for_inspection="true")
        self.assertEqual(invalid.status_code, 400, invalid.text)
        valid = await self.analyze(approved_for_inspection=False)
        self.assertEqual(valid.status_code, 200, valid.text)
        self.assertEqual(valid.json()["selected_count"], 0)
        blocked = await self.post("/extract-observations")
        self.assertEqual(blocked.status_code, 409, blocked.text)

    async def test_registration_starts_unselected_and_source_is_kept_server_side(self):
        class Metadata:
            def json(self):
                return {"message": {"content": '{"case_number":"2/2026"}'}}

        async def identify(*args, **kwargs):
            return Metadata()

        with patch.object(main, "local_ollama_post", identify), patch.object(
                main, "extract_text_with_ocr", return_value=FICTIONAL):
            response = await self.client.post(
                self.path + "/register-cases", data={"cases_quota": "2"},
                files={"files": ("new.txt", b"fictional", "text/plain")})
        self.assertEqual(response.status_code, 200, response.text)
        last = response.json()["cases"][-1]
        self.assertFalse(last["approved_for_inspection"])
        self.assertNotIn("raw_text", last)
        with closing(sqlite3.connect(main.DB_NAME)) as conn:
            raw = conn.execute("SELECT cases_json FROM promotion_workspaces WHERE id=?",
                               (self.ws_id,)).fetchone()[0]
        self.assertEqual(json.loads(raw)[-1]["raw_text"], FICTIONAL)

    async def test_vault_and_static_shell(self):
        unauthenticated = await self.client.get(self.path, headers={"X-Vault-Token": ""})
        self.assertEqual(unauthenticated.status_code, 401)
        page = await self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="promo-human-review"', page.text)
        detail = await self.client.get(self.path)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertNotIn("raw_text", detail.json()["cases"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)


