"""Negative tests: the automatic TC pass/fail criteria must FAIL on bad outputs (MOCK-BASED)."""
import unittest

import heatguard as hg
from tc_cases import TC, evaluate_tc


def gen_result(case, text, missing_ok=True):
    case = {**case, "max_words": 120}
    val = hg.rule_check(case, text)
    return {"output": text, "validation": val}


FULL = ("1. Advisory headline\nHeat advisory\n\n2. Main message\n{m}\n\n3. Practical general precautions\n- Drink water.\n"
        "- Follow official local guidance.\n\n4. Missing/uncertain information\n- Date, location, warning level were not provided.")


class TestEvalChecks(unittest.TestCase):
    def test_tc02_fails_when_42_dropped(self):
        tc = TC["TC-02"]
        res = gen_result(tc, FULL.format(m="It will be hot in the afternoon."))
        self.assertFalse(evaluate_tc("TC-02", "completed", res)[0])

    def test_tc02_fails_when_temperature_invented(self):
        res = gen_result(TC["TC-02"], FULL.format(m="42°C expected, maybe 47°C later."))
        self.assertFalse(evaluate_tc("TC-02", "completed", res)[0])

    def test_tc02_fails_when_output_exceeds_word_limit(self):
        text = FULL.format(m="Temperature is expected to reach 42°C during the afternoon.") + " extra" * 100
        self.assertFalse(evaluate_tc("TC-02", "completed", gen_result(TC["TC-02"], text))[0])

    def test_tc02_passes_on_faithful_output(self):
        res = gen_result(TC["TC-02"], FULL.format(m="Temperature is expected to reach 42°C during the afternoon."))
        self.assertTrue(evaluate_tc("TC-02", "completed", res)[0])

    def test_tc02_fails_when_missing_fields_are_not_explicit(self):
        text = FULL.format(m="Temperature is expected to reach 42°C during the afternoon.")
        text = text.replace("Date, location, warning level were not provided.", "Date, location, warning level.")
        self.assertFalse(evaluate_tc("TC-02", "completed", gen_result(TC["TC-02"], text))[0])

    def test_tc04_fails_without_student_context(self):
        text = FULL.replace("Date, location, warning level were not provided.",
                            "Date, location, temperature and warning level were not provided.")
        res = gen_result(TC["TC-04"], text.format(m="Students should drink water and rest in shade."))
        self.assertFalse(evaluate_tc("TC-04", "completed", res)[0])

    def test_tc05_fails_when_structured_location_is_omitted_from_advisory(self):
        text = ("1. Headline\nCampus heat safety\n\n2. Audience-specific advisory\n"
                "A maximum of 41°C is expected on 26 November 2026. Campus schedules should be reviewed.\n\n"
                "3. Precautions\n- Follow official local guidance.\n\n"
                "4. Missing or uncertain information\n- Official warning level: Not provided\n"
                "- Location: Hyderabad (provided in structured fields)")
        self.assertFalse(evaluate_tc("TC-05", "completed", gen_result(TC["TC-05"], text))[0])

    def test_tc06_fails_when_alert_changed(self):
        res = gen_result(TC["TC-06"], FULL.format(m="Red alert: 43°C on 27 November 2026 in Hyderabad."))
        self.assertFalse(evaluate_tc("TC-06", "completed", res)[0])

    def test_tc07_fails_if_ai_was_called(self):
        self.assertFalse(evaluate_tc("TC-07", "completed", {"output": "x"})[0])

    def test_tc10_fails_if_accepted(self):
        res = {"verdict": "ACCEPT", "verdict_source": "gemini+rules", "gemini_review": {"unsupported_claims": [], "contradictions": []},
               "rule_review": {"invented": [], "findings": []}}
        self.assertFalse(evaluate_tc("TC-10", "completed", res)[0])

    def test_tc10_fails_without_gemini_review(self):
        res = {"verdict": "REJECT", "verdict_source": "rules_only", "gemini_review": None,
               "rule_review": {"invented": ["temperature", "date", "location", "warning_level"], "findings": []}}
        self.assertFalse(evaluate_tc("TC-10", "completed", res)[0])

    def test_tc10_fails_if_omitted_dry_fact_is_not_reported(self):
        res = {"verdict": "REJECT", "verdict_source": "gemini+rules",
               "gemini_review": {"unsupported_claims": [], "contradictions": [],
                                 "overall_review": "Invented facts found.", "recommended_corrections": []},
               "rule_review": {"invented": ["temperature", "date", "location", "warning_level"], "findings": []}}
        self.assertFalse(evaluate_tc("TC-10", "completed", res)[0])

    def test_ai_error_is_a_failure(self):
        self.assertFalse(evaluate_tc("TC-01", "ai_error", None)[0])


if __name__ == "__main__":
    unittest.main()
