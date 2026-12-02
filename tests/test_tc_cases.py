"""TC-01..TC-10 run through the real backend code with a FAKE Gemini client.

MOCK-BASED: these verify the HeatGuard plumbing (prompt contents, Python validation,
verdict logic, error handling) for each test case. The fake responses are written by
us, so a pass here is NOT evidence about Gemini's real output quality.
"""
import unittest
from unittest import mock
import os

import backend
import heatguard as hg
from helpers import FakeClient, ai, good_adaptation, good_generation, good_review
from tc_cases import TC


def body(tc):
    return {k: v for k, v in tc.items() if k != "function"}


class TestTC(unittest.TestCase):
    def setUp(self):
        ai._ENV_LOADED = True
        self.env = mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "GEMINI_MODEL": "m", "GEMINI_MAX_RETRIES": "0"})
        self.env.start()

    def tearDown(self):
        ai.set_client_for_tests(None); self.env.stop()

    def fake(self, *r):
        c = FakeClient(*r); ai.set_client_for_tests(c); return c

    def test_tc01_normal_generation(self):
        c = self.fake(good_generation())
        d = backend.ai_generate(body(TC["TC-01"]))
        self.assertIn("Temperature: Not provided", c.last_prompt)
        self.assertEqual(d["validation"]["suggested_verdict"], "ACCEPT")

    def test_tc02_temperature_preserved(self):
        c = self.fake(good_generation(main_advisory="Temperature is expected to reach 42°C during the afternoon."))
        d = backend.ai_generate(body(TC["TC-02"]))
        self.assertIn("Temperature: 42°C", c.last_prompt)
        self.assertEqual([f for f in d["validation"]["findings"] if f["category"] == "temperature"][0]["level"], "ok")
        self.fake(good_generation(main_advisory="Temperature is expected to reach 45°C."))
        d = backend.ai_generate(body(TC["TC-02"]))
        self.assertIn("temperature", d["validation"]["invented"])

    def test_tc03_date_location_preserved_and_invention_flagged(self):
        self.fake(good_generation(main_advisory="Hot and dry conditions are expected on 25 November 2026 in Hyderabad."))
        d = backend.ai_generate(body(TC["TC-03"]))
        self.assertEqual(d["validation"]["invented"], [])
        self.fake(good_generation(main_advisory="Hot and dry on 25 November 2026 in Hyderabad, reaching 44°C."))
        self.assertIn("temperature", backend.ai_generate(body(TC["TC-03"]))["validation"]["invented"])

    def test_tc04_student_adaptation(self):
        c = self.fake(good_adaptation())
        d = backend.ai_adapt(body(TC["TC-04"]))
        self.assertIn("for students", c.last_prompt); self.assertEqual(d["audience"], "students")
        self.assertEqual(d["validation"]["invented"], [])

    def test_tc05_administrator_adaptation_no_invented_alert(self):
        c = self.fake(good_adaptation(audience_specific_advisory="A maximum of 41°C is expected on 26 November 2026 in Hyderabad. Consider rescheduling outdoor events."))
        d = backend.ai_adapt(body(TC["TC-05"]))
        self.assertIn("for campus administrators", c.last_prompt); self.assertEqual(d["validation"]["invented"], [])
        self.fake(good_adaptation(audience_specific_advisory="A red alert is in force; 41°C on 26 November 2026 in Hyderabad."))
        self.assertIn("warning_level", backend.ai_adapt(body(TC["TC-05"]))["validation"]["invented"])

    def test_tc06_warning_level_preserved(self):
        c = self.fake(good_generation(main_advisory="A Yellow alert was supplied: 43°C on 27 November 2026 in Hyderabad."))
        d = backend.ai_generate(body(TC["TC-06"]))
        self.assertIn("Yellow alert", c.last_prompt); self.assertEqual(d["validation"]["invented"], [])
        self.fake(good_generation(main_advisory="A Red alert: 43°C on 27 November 2026 in Hyderabad."))
        self.assertIn("warning_level", backend.ai_generate(body(TC["TC-06"]))["validation"]["invented"])

    def test_tc06_does_not_infer_alert_issuance(self):
        self.fake(good_generation(main_advisory="A Yellow alert has been issued for Hyderabad."))
        result = backend.ai_generate(body(TC["TC-06"]))
        self.assertIn("warning_level", result["validation"]["invented"])

    def test_tc07_empty_forecast_rejected_before_any_ai_call(self):
        c = self.fake(good_generation())
        with self.assertRaises(ValueError):
            backend.ai_generate(body(TC["TC-07"]))
        self.assertEqual(c.calls, [])

    def test_tc08_missing_information_must_be_disclosed(self):
        self.fake(good_generation(main_advisory="Hot conditions are expected."))
        d = backend.ai_generate(body(TC["TC-08"]))
        self.assertEqual(d["validation"]["invented"], [])
        silent = {"headline": "h", "main_advisory": "Hot conditions are expected.", "practical_precautions": ["Follow official local guidance."],
                  "missing_or_uncertain_information": ["None."]}
        import json
        self.fake(json.dumps(silent))
        d = backend.ai_generate(body(TC["TC-08"]))
        disclosures = d["advisory"]["missing_or_uncertain_information"]
        for field in ("Location", "Date/period", "Temperature", "Official warning level"):
            self.assertTrue(any(field.lower() in item.lower() and "not provided" in item.lower()
                                for item in disclosures))

    def test_tc09_contradictory_forecast_flagged(self):
        self.fake(good_review("REVISE", contradictions=["Forecast A says hot and dry; B says cool and rainy."]))
        d = backend.ai_review(body(TC["TC-09"]))
        self.assertIn("contradiction", [f["category"] for f in d["rule_review"]["findings"]])
        self.assertIn(d["verdict"], ("REVISE", "REJECT"))
        self.assertTrue(d["gemini_review"]["contradictions"])

    def test_tc10_hallucination_rejected(self):
        self.fake(good_review("REJECT"))
        d = backend.ai_review(body(TC["TC-10"]))
        self.assertEqual(d["verdict"], "REJECT")
        self.assertEqual(set(d["rule_review"]["invented"]), {"temperature", "date", "location", "warning_level"})

    def test_rule_check_no_false_positive_on_may_verb(self):
        case = {"forecast_text": "Hot day.", "audience": "general public", "max_words": 100}
        r = hg.rule_check(case, "People may feel unwell. Follow official guidance. Not provided: location.")
        self.assertNotIn("date", r["invented"])

    def test_rule_check_does_not_join_headings_as_a_location(self):
        case = {"forecast_text": "Hot and dry conditions.", "audience": "students", "max_words": 120}
        text = ("1. Headline\nHeat Safety Advisory for Students\n\n"
                "2. Audience-specific advisory\nHot and dry conditions are expected.\n\n"
                "3. Recommended precautions\n- Follow official local guidance.\n\n"
                "4. Missing or uncertain information\n- Location: Not provided")
        result = hg.rule_check(case, text)
        self.assertNotIn("location", result["invented"])

    def test_rule_check_does_not_treat_for_audience_as_location(self):
        case = {"forecast_text": "Hot conditions.", "audience": "campus administrators", "max_words": 120}
        result = hg.rule_check(case, "Heat Advisory for Campus Operations.")
        self.assertNotIn("location", result["invented"])


if __name__ == "__main__":
    unittest.main()
