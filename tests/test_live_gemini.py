"""LIVE Gemini integration tests. Skipped unless a real key is configured and RUN_LIVE_TESTS=1.

Run on your own machine (where .env holds your key):
    RUN_LIVE_TESTS=1 python -m unittest tests/test_live_gemini.py -v      (Linux/macOS)
    $env:RUN_LIVE_TESTS=1; python -m unittest tests/test_live_gemini.py -v  (PowerShell)
These make real API calls (a handful of requests) and may be rate limited.
"""
import os
import unittest

import backend
from helpers import ai
from tc_cases import TC

ai._ENV_LOADED = False
ai.load_env()
LIVE = bool(ai.get_api_key()) and os.environ.get("RUN_LIVE_TESTS") == "1"


def body(tc):
    return {k: v for k, v in tc.items() if k != "function"}


@unittest.skipUnless(LIVE, "set RUN_LIVE_TESTS=1 and a real GEMINI_API_KEY to run live tests")
class TestLive(unittest.TestCase):
    def test_connection(self):
        st = ai.status(live=True)
        self.assertTrue(st["ok"], st["message"])

    def test_generate_preserves_facts_tc06(self):
        d = backend.ai_generate(body(TC["TC-06"]))
        self.assertFalse(d["is_mock"])
        self.assertEqual(d["validation"]["invented"], [], d["output"])
        for fact in ("43", "Hyderabad", "Yellow"):
            self.assertIn(fact.casefold(), d["output"].casefold())

    def test_adapt_students_tc04(self):
        d = backend.ai_adapt(body(TC["TC-04"]))
        self.assertEqual(d["validation"]["invented"], [], d["output"])

    def test_review_rejects_hallucination_tc10(self):
        d = backend.ai_review(body(TC["TC-10"]))
        self.assertIsNotNone(d["gemini_review"], d.get("ai_error"))
        self.assertEqual(d["verdict"], "REJECT")


if __name__ == "__main__":
    unittest.main()
