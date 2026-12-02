"""Unit tests for ai_service.py. MOCK-BASED: a fake Gemini client replaces the network.

These prove our error handling, validation and prompt-building. They do NOT prove
that real Gemini behaves well - see tests/test_live_gemini.py for that.
"""
import os
import unittest
from unittest import mock

from helpers import (FakeClient, ReadTimeout, SDKError, ai, good_adaptation, good_generation, good_review)
from tc_cases import TC

KEY = "test-only-gemini-key-not-valid"


class Base(unittest.TestCase):
    def setUp(self):
        ai._ENV_LOADED = True  # do not read a developer's real .env during tests
        self.env = mock.patch.dict(os.environ, {"GEMINI_API_KEY": KEY, "GEMINI_MODEL": "test-model",
                                                "GEMINI_MAX_RETRIES": "0"})
        self.env.start()

    def tearDown(self):
        ai.set_client_for_tests(None)
        self.env.stop()

    def use(self, *responses, **kw):
        c = FakeClient(*responses, **kw)
        ai.set_client_for_tests(c)
        return c

    case = {"forecast_text": "Hot and dry conditions are expected during the afternoon.", "audience": "general public",
            "language": "English", "max_words": 120}


class TestConfig(Base):
    def test_missing_api_key(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            with self.assertRaises(ai.AIServiceError) as cm:
                ai.generate_advisory(self.case)
        self.assertEqual(cm.exception.code, "missing_api_key")
        self.assertEqual(cm.exception.http_status, 503)

    def test_model_read_from_env_and_default(self):
        self.assertEqual(ai.get_model(), "test-model")
        with mock.patch.dict(os.environ, {"GEMINI_MODEL": ""}):
            self.assertEqual(ai.get_model(), ai.DEFAULT_MODEL)

    def test_status_without_key(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            st = ai.status()
        self.assertFalse(st["configured"]); self.assertFalse(st["ok"])

    def test_status_configured_and_live(self):
        self.use()
        self.assertTrue(ai.status()["ok"])
        live = ai.status(live=True)
        self.assertTrue(live["ok"]); self.assertTrue(live["live_check"])

    def test_status_live_unsupported_model(self):
        self.use(get_error=SDKError(404, "models/test-model is not found"))
        st = ai.status(live=True)
        self.assertFalse(st["ok"]); self.assertEqual(st["error_code"], "model_unavailable")

    def test_status_never_contains_key(self):
        self.use()
        self.assertNotIn(KEY, repr(ai.status(live=True)))


class TestErrors(Base):
    def check(self, exc, code):
        self.use(exc)
        with self.assertRaises(ai.AIServiceError) as cm:
            ai.generate_advisory(self.case)
        self.assertEqual(cm.exception.code, code)
        self.assertNotIn(KEY, cm.exception.message)

    def test_invalid_key(self): self.check(SDKError(400, "API key not valid. Please pass a valid API key."), "auth_error")
    def test_forbidden(self): self.check(SDKError(403, "PERMISSION_DENIED"), "auth_error")
    def test_unsupported_model(self): self.check(SDKError(404, "models/test-model is not found for API version"), "model_unavailable")
    def test_rate_limit(self): self.check(SDKError(429, "RESOURCE_EXHAUSTED quota"), "rate_limited")
    def test_timeout_class(self): self.check(ReadTimeout("read operation timed out"), "timeout")
    def test_server_error(self): self.check(SDKError(500, "internal"), "api_error")

    def test_error_message_redacts_key(self):
        self.use(SDKError(500, f"boom with {KEY} inside"))
        with self.assertRaises(ai.AIServiceError) as cm:
            ai.generate_advisory(self.case)
        self.assertNotIn(KEY, cm.exception.message)

    def test_retry_then_success(self):
        with mock.patch.dict(os.environ, {"GEMINI_MAX_RETRIES": "1"}), mock.patch("ai_service.time.sleep"):
            c = self.use(SDKError(429, "RESOURCE_EXHAUSTED"), good_generation())
            out = ai.generate_advisory(self.case)
        self.assertEqual(len(c.calls), 2); self.assertIn("headline", out["advisory"])

    def test_no_retry_on_auth_error(self):
        with mock.patch.dict(os.environ, {"GEMINI_MAX_RETRIES": "2"}):
            c = self.use(SDKError(403, "PERMISSION_DENIED"), good_generation())
            with self.assertRaises(ai.AIServiceError):
                ai.generate_advisory(self.case)
        self.assertEqual(len(c.calls), 1)


class TestResponseValidation(Base):
    def expect(self, resp, code, fn=None):
        self.use(resp)
        with self.assertRaises(ai.AIServiceError) as cm:
            (fn or ai.generate_advisory)(self.case) if fn is None else fn()
        self.assertEqual(cm.exception.code, code)

    def test_empty_response(self): self.expect("", "empty_response")
    def test_whitespace_response(self): self.expect("   \n", "empty_response")
    def test_none_response(self): self.expect(None, "empty_response")
    def test_not_json(self): self.expect("Sorry, here is an advisory in prose.", "malformed_response")
    def test_json_array(self): self.expect("[1,2]", "malformed_response")
    def test_missing_key(self): self.expect('{"headline": "x"}', "malformed_response")
    def test_wrong_type(self):
        self.expect(good_generation(practical_precautions="drink water"), "malformed_response")

    def test_fenced_json_accepted(self):
        self.use("```json\n" + good_generation() + "\n```")
        self.assertIn("headline", ai.generate_advisory(self.case)["advisory"])

    def test_review_bad_verdict(self):
        self.use(good_review(verdict="MAYBE"))
        with self.assertRaises(ai.AIServiceError) as cm:
            ai.review_advisory(self.case, "x")
        self.assertEqual(cm.exception.code, "malformed_response")

    def test_review_normalises_verdict_and_claims(self):
        self.use(good_review(verdict="reject", unsupported_claims=["45C invented", {"claim": "red alert", "category": "bogus"}]))
        r = ai.review_advisory(self.case, "x")["review"]
        self.assertEqual(r["verdict"], "REJECT")
        self.assertEqual([c["category"] for c in r["unsupported_claims"]], ["other", "other"])


class TestPrompts(Base):
    def test_generation_uses_p1_v3_and_all_fields(self):
        c = self.use(good_generation())
        case = {**self.case, "location": "Hyderabad", "period": "27 November 2026", "temperature": "43°C",
                "warning_level": "Yellow alert"}
        ai.generate_advisory(case)
        p = c.last_prompt
        self.assertIn("Generate a heat-wave public-health advisory", p)  # text of the P1 sheet
        for fact in ("Hyderabad", "27 November 2026", "43°C", "Yellow alert", "general public"):
            self.assertIn(fact, p)
        self.assertIn("Structured fields are authoritative", p)
        self.assertIn("Use a neutral headline", p)
        self.assertIn("within 120 words", p)
        self.assertIn("HeatGuard AI", c.calls[0]["config"].system_instruction
                      if hasattr(c.calls[0]["config"], "system_instruction") else c.calls[0]["config"]["system_instruction"])
        self.assertEqual(c.calls[0]["model"], "test-model")

    def test_missing_fields_marked_not_provided(self):
        c = self.use(good_generation())
        ai.generate_advisory(self.case)
        self.assertIn("Temperature: Not provided", c.last_prompt)
        self.assertIn("Official warning level: Not provided", c.last_prompt)

    def test_adaptation_uses_p2(self):
        c = self.use(good_adaptation())
        ai.adapt_advisory({**self.case, "audience": "students"}, "Existing advisory text.")
        self.assertIn("Adapt this heat-safety advisory for students", c.last_prompt)
        self.assertIn("classes, walking across campus, and sports", c.last_prompt)
        self.assertIn("Existing advisory text.", c.last_prompt)

    def test_missing_fields_are_explicit_in_generation_and_adaptation(self):
        missing = ["Location", "Date/period", "Temperature", "Official warning level"]
        self.use(good_generation(missing_or_uncertain_information=missing))
        generated = ai.generate_advisory(self.case)["advisory"]["missing_or_uncertain_information"]
        for label in ("Location", "Date/period", "Temperature", "Official warning level"):
            self.assertTrue(any(label.lower() in item.lower() and "not provided" in item.lower()
                                for item in generated))

        self.use(good_adaptation(missing_or_uncertain_information=missing))
        adapted = ai.adapt_advisory(self.case, "Existing advisory.")["advisory"]["missing_or_uncertain_information"]
        for label in ("Location", "Date/period", "Temperature", "Official warning level"):
            self.assertTrue(any(label.lower() in item.lower() and "not provided" in item.lower()
                                for item in adapted))

    def test_provided_fields_are_removed_from_missing_information(self):
        response = good_generation(missing_or_uncertain_information=[
            "Location: Hyderabad was not mentioned in the original forecast text."
        ])
        self.use(response)
        case = {**self.case, "location": "Hyderabad"}
        result = ai.generate_advisory(case)["advisory"]["missing_or_uncertain_information"]
        self.assertFalse(any("location" in item.lower() for item in result))

    def test_adaptation_requires_advisory(self):
        with self.assertRaises(ValueError):
            ai.adapt_advisory(self.case, "  ")

    def test_review_uses_p3(self):
        c = self.use(good_review())
        ai.review_advisory(self.case, "Some advisory")
        self.assertIn("Original forecast:", c.last_prompt)
        self.assertIn("Requested audience (user-selected): general public", c.last_prompt)
        self.assertIn("Some advisory", c.last_prompt)
        self.assertIn("ACCEPT", c.last_prompt)

    def test_no_placeholders_left(self):
        for name in ("P1", "P2", "P3"):
            tpl = ai.load_prompt_template(name)
            self.assertIn("{", tpl)  # sanity: template does contain placeholders
        c = self.use(good_generation())
        ai.generate_advisory(self.case)
        self.assertNotRegex(c.last_prompt.split("Respond with ONLY")[0], r"\{[a-z_]+\}")


if __name__ == "__main__":
    unittest.main()
