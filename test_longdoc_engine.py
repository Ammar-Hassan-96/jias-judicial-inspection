import asyncio
import sqlite3
import unittest
from unittest.mock import AsyncMock, patch

import longdoc_engine
import inspection_engine


class LongDocumentGateTests(unittest.TestCase):
    def test_synthetic_and_test_only_library_entries_are_never_used_as_law(self):
        self.assertTrue(inspection_engine._experimental_reference(
            "قاعدة_اختبار_الإجازة_ليست_قانوناً.txt",
            "بيانات اختبار اصطناعية — ليست قانونًا ولا لائحة"))
        self.assertTrue(inspection_engine._experimental_reference(
            "هيكل رسمي.txt", "بيانات اختبار اصطناعية — ليست قانونًا"))
        self.assertTrue(inspection_engine._experimental_reference(
            "مرجع تدريبي غير معتمد — متابعة إجراءات التحقيق", "محتوى مرجعي للاختبار"))
        self.assertTrue(inspection_engine._experimental_reference(
            "نموذج تجريبي غير معتمد بشأن مذكرة فني", "هيكل صياغة افتراضي"))
        self.assertFalse(inspection_engine._experimental_reference(
            "قانون العمل.pdf", "قانون العمل؛ نص تشريعي للاختبار القضائي"))
        conn=sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE reference_docs (id INTEGER,title TEXT,content TEXT,topic_tags TEXT,effective_from TEXT,effective_to TEXT,doc_type TEXT,is_active INTEGER,is_approved INTEGER)")
        conn.execute("INSERT INTO reference_docs VALUES (1,?,?,?,?,?,?,1,1)",(
            "قاعدة_اختبار_الإجازة_ليست_قانوناً.txt",
            "بيانات اختبار اصطناعية — ليست قانونًا ولا لائحة. إجازة أصل الطلب سجل القيد.",
            "إجازة طلب سجل", "", "", "قواعد اختبارية"))
        refs,warnings=inspection_engine.source_refs(
            conn,[{"id":"E1","text":"إجازة طلب سجل القيد"}],
            lambda value:value.lower(),lambda value:value.lower().split(),"")
        self.assertEqual(refs,[])
        self.assertTrue(any("استُبعد المرجع" in warning for warning in warnings))
        conn.close()

    def test_template_selector_excludes_training_and_unapproved_templates(self):
        conn=sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE reference_docs (id INTEGER,title TEXT,content TEXT,target_doc_type TEXT,topic_tags TEXT,doc_type TEXT,is_active INTEGER,is_approved INTEGER)")
        conn.executemany("INSERT INTO reference_docs VALUES (?,?,?,?,?,?,?,?)",[
            (1,"نموذج تجريبي غير معتمد بشأن مذكرة فني","هيكل افتراضي","فحص فني","تحقيق","نموذج استرشادي مودع",1,1),
            (2,"نموذج مذكرة فحص فني","عناوين للمراجعة","فحص فني","تحقيق","نموذج استرشادي مودع",1,1),
            (3,"نموذج مسودة فحص فني","مسودة بانتظار المراجعة","فحص فني","تحقيق","نموذج استرشادي مودع",1,0),
        ])
        selected=inspection_engine.select_template(
            conn,"فحص فني",lambda value:(value or "").strip().lower(),
            lambda value:(value or "").lower().split(),"فحص فني")
        self.assertEqual(selected["id"],2)
        conn.close()

    def test_readiness_does_not_count_training_items_as_usable(self):
        counts=inspection_engine.reference_readiness_counts([
            ("تعليمات قضائية", "مرجع تدريبي غير معتمد — متابعة إجراءات التحقيق", "محتوى", 1, 1),
            ("نموذج استرشادي مودع", "نموذج تجريبي غير معتمد بشأن مذكرة فني", "هيكل", 1, 1),
            ("قانون العمل", "قانون العمل", "نص تشريعي للاختبار القضائي", 1, 1),
            ("نموذج استرشادي مودع", "قالب مذكرة", "هيكل رسمي", 1, 1),
            ("قانون الإجراءات", "قانون الإجراءات", "نص مودع للمراجعة", 1, 0),
            ("نموذج استرشادي مودع", "نموذج للمراجعة", "هيكل مودع", 1, 0),
        ])
        self.assertEqual(counts, {
            "active_legal_reference_count": 1,
            "active_reference_template_count": 1,
            "pending_legal_reference_count": 1,
            "pending_reference_template_count": 1,
            "excluded_training_reference_count": 1,
            "excluded_training_template_count": 1,
        })

    def test_issue_rows_carry_literal_quote_with_source_page(self):
        quote = "أنكر العامل الانقطاع عن العمل."
        item = {"id": "E1", "text": quote, "source": "case.pdf", "page": 2,
                "dates": [], "part": 1, "action_type": "دفع", "actor": "العامل"}
        issue = {"heading": "فحص الإنكار", "evidence_ids": ["E1"], "reference_ids": [],
                 "procedural": "يلزم التحقق من الإنكار الوارد حرفيًا في الأوراق ومقابلة أصله.",
                 "substantive": "يتعين بحث أثر اللفظ الوارد في المقطع بعد مراجعة بقية المستندات.",
                 "review": "راجع أصل المحضر والصفحة المحددة وتحقق من تمام النص.",
                 "counterpoint": "قد يرد في موضع آخر ما يغير دلالة المقطع ويلزم فحصه.",
                 "opinion": "تؤجل النتيجة حتى مقابلة اللفظ الحرفي مع أصل الصفحة.",
                 "origin": "مقترح للمراجعة"}
        result = inspection_engine.compose_phase2(
            [item], [], [], None, [], [], "1", "اختبار", "فحص فني", [issue])
        quote_row = result["issue_rows"][0]["source_quotes"][0]
        self.assertEqual(quote_row, {"evidence_id": "E1", "quote": quote,
                                     "source": "case.pdf", "page": 2})

    def test_missing_legal_reference_blocks_reasoning_before_model_call(self):
        extraction = {
            "events": [{"date": "غير محدد", "action_type": "إحالة",
                        "actor": "المحقق", "summary": "أحال المحقق الملف للمراجعة."}],
            "defenses_or_claims": [], "detected_violations": [], "legal_keywords": [],
        }

        async def fake_extract(*args, **kwargs):
            return {"extraction": extraction, "source_review_flags": []}

        async def scenario():
            with patch.object(longdoc_engine.amap, "extract_chunk", new=fake_extract), \
                 patch.object(longdoc_engine, "_validated_short", new=AsyncMock(
                     side_effect=AssertionError("reasoning must not run without references"))):
                return await longdoc_engine.run(
                    [("source", "[صفحة 1]\nأحال المحقق الملف للمراجعة.")],
                    reference_no="1", title="اختبار", inspection_type="فحص",
                    incident_date="", lookup_references=lambda *_: ([], ["no reference"]),
                    lookup_template=lambda *_: None, progress=lambda *_: None,
                )

        result = asyncio.run(scenario())
        self.assertTrue(result["verification_gate_blocked"])
        self.assertFalse(result["draft_ready"])
        self.assertEqual(result["longdoc_map"]["events"], 1)
        self.assertFalse(any(item.get("stage") in {"reason", "draft"}
                             for item in result["longdoc_failures"]), result["longdoc_failures"])
        self.assertTrue(any("لم يُعثر في محتوى المكتبة القانونية المودع" in note
                            for note in result["review_notes"]))
        self.assertTrue(any("النماذج الاسترشادية المودعة" in note
                            for note in result["review_notes"]))

    def test_truncated_model_uses_exact_fallback_and_blocks_reasoning(self):
        source = "[صفحة 1]\nأحال المحقق الملف للمراجعة. أنكر العامل الواقعة وطلب الاطلاع على أصل المحضر."

        async def fail_truncated(*args, **kwargs):
            raise longdoc_engine.amap.MapRejected("generation_incomplete")

        async def scenario():
            with patch.object(longdoc_engine.amap, "extract_chunk", new=fail_truncated), \
                 patch.object(longdoc_engine, "_validated_short", new=AsyncMock(
                     side_effect=AssertionError("reasoning must not run after truncation"))):
                return await longdoc_engine.run(
                    [("case.pdf", source)], reference_no="1", title="اختبار",
                    inspection_type="فحص", incident_date="",
                    lookup_references=lambda *_: ([], ["no real references in the test library"]),
                    lookup_template=lambda *_: None, progress=lambda *_: None,
                )

        result = asyncio.run(scenario())
        self.assertTrue(result["verification_gate_blocked"])
        self.assertFalse(result["draft_ready"])
        self.assertFalse(result["longdoc_failures"])
        self.assertTrue(all(row["summary"] in source for row in result["extraction_rows"]))
        self.assertTrue(any("أنكر العامل الواقعة وطلب الاطلاع على أصل المحضر" == row["text"]
                            for row in result["defense_claim_rows"]))
        self.assertIn("model_generation_incomplete",
                      {flag["code"] for flag in result["source_review_flags"]})
        self.assertTrue(all(flag["severity"] == "review"
                            for flag in result["source_review_flags"]))

    def test_longdoc_boundary_rejects_nonliteral_model_rows_in_both_routes(self):
        source = "[صفحة 1]\nأنكر الموظف الانقطاع وطلب الاطلاع على أصل المحضر."
        extraction = {
            "events": [{"date": "غير محدد", "action_type": "دفع",
                        "actor": "الموظف", "summary": "نفى الموظف الغياب"}],
            "defenses_or_claims": ["الموظف ينكر الغياب"],
            "detected_violations": ["الانقطاع غير مشروع"], "legal_keywords": [],
        }

        async def paraphrased(*args, **kwargs):
            return {"extraction": extraction, "source_review_flags": []}

        async def scenario():
            with patch.object(longdoc_engine.amap, "extract_chunk", new=paraphrased), \
                 patch.object(longdoc_engine, "_validated_short", new=AsyncMock(
                     side_effect=AssertionError("reasoning must wait for literal source text"))):
                return await longdoc_engine.run(
                    [("case.pdf", source)], reference_no="1", title="اختبار",
                    inspection_type="فحص", incident_date="",
                    lookup_references=lambda *_: ([], ["no real references in the test library"]),
                    lookup_template=lambda *_: None, progress=lambda *_: None,
                )

        result = asyncio.run(scenario())
        self.assertTrue(result["verification_gate_blocked"])
        self.assertTrue(all(row["summary"] in source for row in result["extraction_rows"]))
        self.assertTrue(any(row["text"] == "أنكر الموظف الانقطاع وطلب الاطلاع على أصل المحضر"
                            for row in result["defense_claim_rows"]))
        codes = {flag["code"] for flag in result["source_review_flags"]}
        self.assertTrue({"event_summary_not_verbatim", "defense_claim_not_verbatim",
                         "detected_violation_not_verbatim"}.issubset(codes), codes)
        self.assertTrue(all(flag["severity"] == "review"
                            for flag in result["source_review_flags"]))

    def test_exact_fallback_runs_issue_and_draft_stages_only_with_reference(self):
        source = "[صفحة 1]\nأحال المحقق الملف للمراجعة."
        candidate = {"id":"R_TEST","title":"مرجع اختباري وهمي",
                     "text":"مرجع اصطناعي غير نافذ: أحال المحقق الملف للمراجعة.",
                     "locator":"مرجع اختباري، صفحة 1",
                     "status":"مرجع اختبار فقط، لا يجوز الاستشهاد به"}

        async def fail_truncated(*args, **kwargs):
            raise longdoc_engine.amap.MapRejected("generation_incomplete")

        async def fake_validated(client, stage, system, prompt, schema, validator,
                                 limit=1350, *, model=longdoc_engine.MODEL):
            if stage.startswith("legal_issue_"):
                payload={"issues":[{
                    "heading":"مراجعة إحالة الملف للمحقق",
                    "evidence_ids":["E1"],"reference_ids":["R_TEST"],
                    "procedural":"ورد حرفيًا إحالة الملف إلى المحقق للمراجعة، ويلزم مقابلة أصل قرار الإحالة.",
                    "substantive":"لا يثبت من هذا اللفظ وحده موضوع الواقعة أو كفاية ما اتخذ من إجراءات.",
                    "review":"راجع المستند الأصلي وحدد تاريخ الإحالة ومصدرها وموضعها في الملف.",
                    "counterpoint":"قد يوضح باقي الملف سبب الإحالة وإجراءاته، ويجب مراجعته قبل أي استنتاج.",
                    "opinion":"تظل المسألة مقترح فحص لحين مراجعة أصل المستند والمرجع المختص.",
                }]}
            else:
                payload={"paragraphs":[
                    "تضمنت الأوراق عبارة إحالة الملف إلى المحقق للمراجعة.",
                    "يلزم مقابلة أصل المستند والتحقق من الجهة والتاريخ والإجراء التالي.",
                    "لا يستخلص من العبارة وحدها ثبوت مخالفة أو تقصير.",
                ],"opinion":"تستكمل المراجعة بعد مقابلة أصل الأوراق والنصوص السارية.",
                    "proposed_action":"يعرض الملف على المراجع المختص بعد استكمال التحقق."}
            return validator(payload)

        async def scenario():
            with patch.object(longdoc_engine.amap, "extract_chunk", new=fail_truncated), \
                 patch.object(longdoc_engine, "_validated_short", new=fake_validated):
                return await longdoc_engine.run(
                    [("case.pdf", source)], reference_no="1", title="اختبار",
                    inspection_type="فحص", incident_date="",
                    lookup_references=lambda *_: ([candidate], []),
                    lookup_template=lambda *_: None, progress=lambda *_: None,
                )

        result=asyncio.run(scenario())
        self.assertTrue(result["draft_ready"])
        self.assertFalse(result["verification_gate_blocked"])
        self.assertNotIn("judicial_approval",result)
        quote=result["issue_rows"][0]["source_quotes"][0]
        self.assertEqual(quote["quote"],"أحال المحقق الملف للمراجعة.")
        self.assertIn("أحال المحقق الملف للمراجعة.",result["draft_memo"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
