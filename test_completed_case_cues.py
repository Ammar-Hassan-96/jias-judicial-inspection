import unittest

import approved_map as amap
import jias_verification_gate as gate


class SourceCueExtractionTests(unittest.TestCase):
    def test_denial_request_and_exhibit_are_distinguished(self):
        source = (
            "أنكر العامل الانقطاع. وطلب الاطلاع على أصل طلب الإجازة وسجل قيده. "
            "وقدم صورة طلب الإجازة."
        )
        claims = gate.explicit_defense_and_request_clauses(source)
        self.assertTrue(any(row.startswith("أنكر العامل الانقطاع") for row in claims))
        self.assertTrue(any("أصل طلب الإجازة وسجل قيده" in row for row in claims))
        self.assertFalse(any("قدم صورة طلب الإجازة" in row for row in claims))
        flags = amap.audit_extraction(
            amap.ChunkExtractionResult(events=[], defenses_or_claims=claims), source)
        self.assertFalse(any(row["code"] in {
            "possible_explicit_defense_omitted", "possible_explicit_request_omitted"
        } for row in flags))

    def test_negated_request_is_not_backfilled(self):
        source = "لم يتضمن المحضر طلبًا بالاطلاع، وذكر العامل أن الإجازة كانت قائمة."
        self.assertEqual(gate.explicit_defense_and_request_clauses(source), [])

    def test_unrelated_negation_is_reviewed_without_being_called_a_conflict(self):
        full_source = (
            "قدمت جهة الإدارة كشف الحضور والانصراف. وقرر الرئيس المباشر أن العامل "
            "لم يحضر خلال الأيام المذكورة."
        )
        events = [
            {"summary": "قدمت جهة الإدارة كشف الحضور والانصراف.",
             "action_type": "تقديم أدلة", "date": "غير محدد", "actor": "جهة الإدارة"},
            {"summary": "قرر الرئيس المباشر أن العامل لم يحضر خلال الأيام المذكورة.",
             "action_type": "قرار", "date": "غير محدد", "actor": "الرئيس المباشر"},
        ]
        flags = gate.audit_chunk(
            amap.ChunkExtractionResult.model_validate({"events": events}), full_source)
        by_key = {(row["code"], row["location"]): row["severity"] for row in flags}
        self.assertNotIn(("possible_polarity_conflict", "events[0]"), by_key)
        self.assertEqual(by_key[("possible_speech_classified_as_decision", "events[1]")], "review")
        self.assertTrue(gate._explicit_polarity_conflict("حضر العامل.", "لم يحضر العامل."))


if __name__ == "__main__":
    unittest.main(verbosity=2)

