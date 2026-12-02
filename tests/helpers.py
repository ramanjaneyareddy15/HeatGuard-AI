"""Shared test helpers: a fake Gemini client. Tests using it are MOCK-BASED (no network)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ai_service as ai  # noqa: E402


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, parent):
        self.parent = parent

    def generate_content(self, model, contents, config):
        p = self.parent
        p.calls.append({"model": model, "prompt": contents, "config": config})
        step = p.queue.pop(0) if p.queue else p.default
        if isinstance(step, Exception):
            raise step
        return FakeResponse(step)

    def get(self, model):
        if self.parent.get_error:
            raise self.parent.get_error
        return {"name": model}


class FakeClient:
    """queue: list of response strings / exceptions consumed one per call."""

    def __init__(self, *responses, get_error=None):
        self.queue = list(responses)
        self.default = None
        self.calls = []
        self.get_error = get_error
        self.models = FakeModels(self)

    @property
    def last_prompt(self):
        return self.calls[-1]["prompt"]


class SDKError(Exception):
    """Mimics google.genai.errors.APIError (has .code and .message)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class ReadTimeout(Exception):
    pass


def good_generation(**over):
    d = {"headline": "Heat advisory (draft): hot and dry afternoon",
         "main_advisory": "Hot and dry conditions are expected during the afternoon, according to the supplied forecast.",
         "practical_precautions": ["Drink water regularly.", "Rest in shade.", "Follow official local guidance."],
         "missing_or_uncertain_information": ["Temperature was not provided.", "Location was not provided.",
                                              "Date was not provided.", "Warning level was not provided."]}
    d.update(over)
    return json.dumps(d)


def good_adaptation(**over):
    d = {"headline": "Heat advisory for students (draft)",
         "audience_specific_advisory": "Hot and dry conditions are expected during the afternoon. Plan classes and walking accordingly.",
         "recommended_precautions": ["Carry a water bottle.", "Take breaks in shade.", "Follow official local guidance."],
         "missing_or_uncertain_information": ["Temperature, location, date and warning level were not provided."]}
    d.update(over)
    return json.dumps(d)


def good_review(verdict="ACCEPT", **over):
    d = {"overall_review": "The advisory matches the forecast.", "unsupported_claims": [],
         "missing_or_uncertain_information": [], "contradictions": [], "unsafe_or_misleading_claims": [],
         "recommended_corrections": [], "verdict": verdict, "justification": "All claims are supported."}
    d.update(over)
    return json.dumps(d)


class FaithfulFakeClient:
    """A fake Gemini that parses the supplied facts out of the prompt and answers faithfully.

    ONLY for self-testing the evaluation pipeline (run_live_eval.py --selftest). Its outputs are
    produced by code, so they say nothing about real Gemini quality.
    """

    def __init__(self):
        self.models = self
        self.calls = []

    def get(self, model):
        return {"name": model}

    @staticmethod
    def _facts(prompt):
        import re
        g = lambda pat: (re.search(pat, prompt, re.M) or [None, "Not provided"])[1].strip()
        return {"forecast": g(r"^(?:Original )?[Ff]orecast: (.*)$"), "location": g(r"^-? ?Location: (.*)$"),
                "period": g(r"^-? ?Date/period: (.*)$"), "temperature": g(r"^-? ?Temperature: (.*)$"),
                "warning": g(r"^-? ?Official warning level: (.*)$"),
                "advisory": g(r"^(?:Existing|Generated) advisory: (.*)$")}

    def generate_content(self, model, contents, config):
        import re
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        import heatguard as hg
        f = self._facts(contents)
        supplied = [f"{k}: {v}" for k, v in (("Location", f["location"]), ("Date", f["period"]),
                                            ("Temperature", f["temperature"]), ("Warning level", f["warning"]))
                    if v != "Not provided"]
        missing = [f"{n} was not provided." for n, v in (("Location", f["location"]), ("Date", f["period"]),
                   ("Temperature", f["temperature"]), ("Warning level", f["warning"])) if v == "Not provided"]
        missing = missing or ["No supplied field is missing."]
        if "Review for invented" in contents:
            case = {"forecast_text": f["forecast"], "location": None if f["location"] == "Not provided" else f["location"],
                    "period": None if f["period"] == "Not provided" else f["period"],
                    "temperature": None if f["temperature"] == "Not provided" else f["temperature"],
                    "warning_level": None if f["warning"] == "Not provided" else f["warning"],
                    "audience": "general public", "max_words": 500}
            rc = hg.rule_check(case, f["advisory"])
            cats = [c for c in rc["invented"]]
            contra = hg.detect_forecast_contradiction(f["forecast"])
            verdict = "REJECT" if cats else ("REVISE" if contra else "ACCEPT")
            return FakeResponse(json.dumps({
                "overall_review": ("The advisory omits the supplied hot and dry conditions." if cats
                                   else "Self-test reviewer."),
                "verdict": verdict, "justification": "Self-test.",
                "unsupported_claims": [{"claim": c, "category": c, "explanation": "not in forecast"} for c in cats],
                "missing_or_uncertain_information": missing, "contradictions": [contra] if contra else [],
                "unsafe_or_misleading_claims": [],
                "recommended_corrections": ["Remove unsupported facts and restore the supplied hot and dry conditions."]
                if cats else []}))
        body = f["forecast"] + (" " + "; ".join(supplied) + "." if supplied else "")
        if "Adapt this heat-safety advisory" in contents:
            aud = re.search(r"advisory for (.*?)\.", contents).group(1)
            extra = "Plan classes, campus walking and sports around the heat." if "student" in aud else \
                "Consider campus planning: schedule outdoor events and staff duties with care."
            return FakeResponse(json.dumps({
                "headline": f"Heat advisory for {aud} (draft)", "audience_specific_advisory": body + " " + extra,
                "recommended_precautions": ["Drink water.", "Follow official local guidance."],
                "missing_or_uncertain_information": missing}))
        return FakeResponse(json.dumps({
            "headline": "Heat advisory (draft)", "main_advisory": body,
            "practical_precautions": ["Drink water.", "Follow official local guidance."],
            "missing_or_uncertain_information": missing}))
