import asyncio
import json
import unittest

import httpx

import approved_map as amap


class ApprovedMapTests(unittest.TestCase):
    def test_non_arabic_model_summary_is_blocking_review_flag(self):
        source = "[صفحة 1]\nأحال المحقق الملف للمراجعة وطلب استكمال الأوراق."
        result = amap.ChunkExtractionResult(events=[{
            "summary": "The case was referred for review.", "action_type": "إحالة",
            "actor": "المحقق", "date": "غير محدد",
        }])
        flags = amap.audit_extraction(result, source)
        self.assertIn({"code": "non_arabic_event_summary", "location": "events[0]",
                       "severity": "critical"}, flags)

    def test_map_applies_source_audit_and_preserves_provenance(self):
        source = "أنكر العامل الانقطاع. وطلب الاطلاع على أصل الطلب."
        payload = {
            "message": {"content": json.dumps({
                "events": [{"summary": "أنكر العامل الانقطاع.", "action_type": "جلسة",
                            "actor": "العامل", "date": "غير محدد"}],
                "defenses_or_claims": [], "detected_violations": [], "legal_keywords": []
            }, ensure_ascii=False)},
            "done_reason": "stop", "eval_count": 120,
        }

        async def scenario():
            async def handler(_request):
                return httpx.Response(200, json=payload)

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await amap.extract_chunk(source, chunk_id="C00001", source="test",
                                                page=1, client=client)

        result = asyncio.run(scenario())
        self.assertEqual(result["source"], "test")
        self.assertEqual(result["page"], 1)
        self.assertEqual(result["source_review_status"], "needs_review")
        self.assertTrue(any("أصل الطلب" in claim
                            for claim in result["extraction"]["defenses_or_claims"]))
        self.assertFalse(any(row["code"] == "possible_explicit_defense_omitted"
                             for row in result["source_review_flags"]))

    def test_paraphrases_are_removed_and_source_wording_is_kept_exactly(self):
        source = "أنكر الموظف التغيّب وطلب الاطلاع على أصل السجل."
        payload = {
            "message": {"content": json.dumps({
                "events": [{"summary": "نفى الموظف الغياب", "action_type": "جلسة",
                            "actor": "الموظف", "date": "غير محدد"}],
                "defenses_or_claims": ["الموظف ينكر الغياب"],
                "detected_violations": [], "legal_keywords": []
            }, ensure_ascii=False)},
            "done_reason": "stop", "eval_count": 80,
        }

        async def scenario():
            async def handler(_request):
                return httpx.Response(200, json=payload)
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await amap.extract_chunk(source, chunk_id="C00002", source="case.pdf",
                                                page=1, client=client)

        result = asyncio.run(scenario())
        self.assertEqual(result["extraction"]["events"], [])
        self.assertEqual(result["extraction"]["defenses_or_claims"], [source[:-1]])
        codes = {row["code"] for row in result["source_review_flags"]}
        self.assertIn("event_summary_not_verbatim", codes)
        self.assertIn("defense_claim_not_verbatim", codes)
        self.assertEqual(result["source"], "case.pdf")
        self.assertEqual(result["page"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
