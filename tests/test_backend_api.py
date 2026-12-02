"""HTTP-level tests of backend.py against a real local server. MOCK-BASED for Gemini (fake client)."""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import backend
from helpers import FakeClient, SDKError, ai, good_adaptation, good_generation, good_review

KEY = "test-only-gemini-key-not-valid"


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = backend.make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close()

    def setUp(self):
        ai._ENV_LOADED = True
        self.env = mock.patch.dict(os.environ, {"GEMINI_API_KEY": KEY, "GEMINI_MODEL": "test-model", "GEMINI_MAX_RETRIES": "0"})
        self.env.start()

    def tearDown(self):
        ai.set_client_for_tests(None); self.env.stop()

    def use(self, *r, **kw):
        c = FakeClient(*r, **kw); ai.set_client_for_tests(c); return c

    def call(self, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method="POST" if data is not None else "GET",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                text = r.read().decode(); return r.status, text, json.loads(text) if "json" in r.headers["Content-Type"] else None
        except urllib.error.HTTPError as e:
            text = e.read().decode(); return e.code, text, json.loads(text)

    base_body = {"forecast_text": "Hot and dry conditions are expected during the afternoon.", "audience": "general public"}


class TestPages(ApiTest):
    def test_homepage_and_health(self):
        s, text, _ = self.call("/")
        self.assertEqual(s, 200); self.assertIn("HeatGuard", text)
        for needle in ("/api/ai/generate", "/api/ai/adapt", "/api/ai/review", "/api/ai/status"):
            self.assertIn(needle, text, f"frontend must call {needle}")
        self.assertEqual(self.call("/health")[0], 200)

    def test_frontend_has_no_secrets(self):
        _, text, _ = self.call("/")
        self.assertNotIn(KEY, text); self.assertNotIn("GEMINI_API_KEY", text)

    def test_cases_endpoint(self):
        s, _, d = self.call("/api/cases")
        self.assertEqual(s, 200); self.assertIn("campus administrators", d["audiences"]); self.assertEqual(len(d["cases"]), 5)

    def test_404(self):
        self.assertEqual(self.call("/nope")[0], 404)
        self.assertEqual(self.call("/api/nope", {})[0], 404)


class TestStatus(ApiTest):
    def test_status_configured_no_key_leak(self):
        self.use()
        s, text, d = self.call("/api/ai/status?live=1")
        self.assertEqual(s, 200); self.assertTrue(d["ok"]); self.assertNotIn(KEY, text)

    def test_status_missing_key(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            s, _, d = self.call("/api/ai/status")
        self.assertEqual(s, 200); self.assertFalse(d["ok"])


class TestGenerate(ApiTest):
    def test_generate_returns_gemini_output_not_mock(self):
        c = self.use(good_generation())
        s, _, d = self.call("/api/ai/generate", self.base_body)
        self.assertEqual(s, 200)
        self.assertFalse(d["is_mock"]); self.assertEqual(d["source"], "gemini"); self.assertEqual(d["model"], "test-model")
        self.assertIn("1. Advisory headline", d["output"]); self.assertEqual(len(c.calls), 1)
        self.assertIn("findings", d["validation"])

    def test_generate_flags_hallucinated_output(self):
        self.use(good_generation(main_advisory="45°C is expected tomorrow in Hyderabad."))
        _, _, d = self.call("/api/ai/generate", self.base_body)
        self.assertEqual(d["validation"]["suggested_verdict"], "REJECT")

    def test_missing_key_gives_503_not_mock(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            s, _, d = self.call("/api/ai/generate", self.base_body)
        self.assertEqual(s, 503); self.assertEqual(d["error_code"], "missing_api_key"); self.assertNotIn("output", d)

    def test_gemini_failure_not_silently_mocked(self):
        for exc, status, code in [(SDKError(429, "RESOURCE_EXHAUSTED"), 429, "rate_limited"),
                                  (SDKError(400, "API key not valid"), 502, "auth_error"),
                                  (SDKError(404, "model not found"), 502, "model_unavailable")]:
            self.use(exc)
            s, _, d = self.call("/api/ai/generate", self.base_body)
            self.assertEqual((s, d["error_code"]), (status, code)); self.assertNotIn("output", d)

    def test_empty_and_malformed_ai_response(self):
        self.use(""); s, _, d = self.call("/api/ai/generate", self.base_body)
        self.assertEqual((s, d["error_code"]), (502, "empty_response"))
        self.use("not json"); s, _, d = self.call("/api/ai/generate", self.base_body)
        self.assertEqual((s, d["error_code"]), (502, "malformed_response"))

    def test_input_validation(self):
        self.use(good_generation())
        for body, frag in [({"forecast_text": ""}, "Forecast text is required"),
                           ({"forecast_text": "   "}, "Forecast text is required"),
                           ({**self.base_body, "audience": "aliens"}, "Unknown audience"),
                           ({**self.base_body, "max_words": "abc"}, "number"),
                           ({**self.base_body, "max_words": 5}, "between 20 and 500")]:
            s, _, d = self.call("/api/ai/generate", body)
            self.assertEqual(s, 400, body); self.assertIn(frag, d["error"])
        s, _, d = self.call("/api/ai/generate", raw=b"{not json")
        self.assertEqual(s, 400); self.assertEqual(d["error"], "Request body is not valid JSON.")
        self.assertEqual(self.call("/api/ai/generate", raw=b"[1]")[0], 400)


class TestAdapt(ApiTest):
    body = {**ApiTest.base_body, "advisory_text": "Hot afternoon. Drink water. Follow official local guidance."}

    def test_students(self):
        c = self.use(good_adaptation())
        s, _, d = self.call("/api/ai/adapt", {**self.body, "audience": "students"})
        self.assertEqual(s, 200); self.assertFalse(d["is_mock"]); self.assertEqual(d["audience"], "students")
        self.assertIn("for students", c.last_prompt)

    def test_administrators_and_alias(self):
        c = self.use(good_adaptation())
        s, _, d = self.call("/api/ai/adapt", {**self.body, "audience": "Campus Administrators"})
        self.assertEqual(s, 200); self.assertIn("for campus administrators", c.last_prompt)
        self.use(good_adaptation())
        _, _, d = self.call("/api/ai/adapt", {**self.body, "audience": "administrators"})
        self.assertEqual(d["audience"], "campus administrators")

    def test_requires_advisory(self):
        s, _, d = self.call("/api/ai/adapt", self.base_body)
        self.assertEqual(s, 400); self.assertIn("existing advisory", d["error"])


class TestReview(ApiTest):
    forecast = "Hot and dry conditions are expected during the afternoon."
    bad = "45°C tomorrow in Hyderabad; official red alert issued."

    def test_gemini_and_rules_combined_reject(self):
        self.use(good_review("REJECT", unsupported_claims=[{"claim": "45°C", "category": "temperature", "explanation": "invented"}]))
        s, _, d = self.call("/api/ai/review", {"forecast_text": self.forecast, "advisory_text": self.bad})
        self.assertEqual(s, 200); self.assertEqual(d["verdict"], "REJECT"); self.assertEqual(d["verdict_source"], "gemini+rules")
        self.assertEqual(d["gemini_review"]["unsupported_claims"][0]["category"], "temperature")

    def test_rules_override_lenient_gemini(self):
        """Gemini must not be the only judge: if it says ACCEPT but Python finds invented facts, result is REJECT."""
        self.use(good_review("ACCEPT"))
        _, _, d = self.call("/api/ai/review", {"forecast_text": self.forecast, "advisory_text": self.bad})
        self.assertEqual(d["gemini_review"]["verdict"], "ACCEPT"); self.assertEqual(d["verdict"], "REJECT")

    def test_gemini_stricter_than_rules(self):
        self.use(good_review("REVISE"))
        good = ("1. Advisory headline\nHot afternoon\n\n2. Main message\nHot and dry conditions are expected during the afternoon.\n\n"
                "3. Practical general precautions\n- Drink water.\n- Follow official local guidance.\n\n"
                "4. Missing/uncertain information\n- Temperature, date, location and warning level were not provided.")
        _, _, d = self.call("/api/ai/review", {"forecast_text": self.forecast, "advisory_text": good})
        self.assertEqual(d["rule_review"]["suggested_verdict"], "ACCEPT"); self.assertEqual(d["verdict"], "REVISE")

    def test_gemini_down_is_explicit_rules_only(self):
        self.use(SDKError(429, "RESOURCE_EXHAUSTED"))
        s, _, d = self.call("/api/ai/review", {"forecast_text": self.forecast, "advisory_text": self.bad})
        self.assertEqual(s, 200); self.assertEqual(d["verdict_source"], "rules_only")
        self.assertEqual(d["ai_error"]["error_code"], "rate_limited"); self.assertIsNone(d["gemini_review"])
        self.assertEqual(d["verdict"], "REJECT")

    def test_malformed_review_reported(self):
        self.use("garbage")
        _, _, d = self.call("/api/ai/review", {"forecast_text": self.forecast, "advisory_text": self.bad})
        self.assertEqual(d["ai_error"]["error_code"], "malformed_response")

    def test_requires_text(self):
        s, _, d = self.call("/api/ai/review", {"forecast_text": self.forecast})
        self.assertEqual(s, 400)


class TestLegacy(ApiTest):
    def test_legacy_generate_is_labelled_mock(self):
        s, _, d = self.call("/api/generate", self.base_body)
        self.assertEqual(s, 200); self.assertTrue(d["is_mock"])

    def test_legacy_review(self):
        s, _, d = self.call("/api/review", {**self.base_body, "output_text": "45°C tomorrow"})
        self.assertEqual(s, 200); self.assertIn("findings", d["review"])


if __name__ == "__main__":
    unittest.main()
