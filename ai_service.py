"""HeatGuard AI - Gemini service layer.

All Gemini access lives here. The API key is read from the environment
(GEMINI_API_KEY, loaded from .env locally via python-dotenv) and is never
logged, returned to callers or sent to the browser.

Public functions:
    status(live=False)            -> connection / configuration status
    generate_advisory(case)       -> Module 1 (prompt P1)
    adapt_advisory(case, text)    -> Module 2 (prompt P2)
    review_advisory(case, text)   -> Module 3 semantic review (prompt P3)

Every function either returns validated data or raises AIServiceError with a
machine-readable ``code``. Nothing here ever falls back to mock output.
"""

import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL = "gemini-3.5-flash-lite"
NOT_PROVIDED = "Not provided"
VERDICTS = ("ACCEPT", "REVISE", "REJECT")
CLAIM_CATEGORIES = ("temperature", "date", "location", "warning_level", "other")

_ENV_LOADED = False
_client_override = None  # tests inject a fake client here


class AIServiceError(Exception):
    """Raised for any AI failure. ``code`` is stable; ``http_status`` is advisory."""

    STATUS = {
        "missing_api_key": 503, "sdk_missing": 503, "auth_error": 502,
        "model_unavailable": 502, "rate_limited": 429, "timeout": 504,
        "empty_response": 502, "malformed_response": 502, "api_error": 502,
    }

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = self.STATUS.get(code, 502)


# ---------------------------------------------------------------- config
def load_env():
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:  # python-dotenv optional in production (Render sets real env vars)
        pass


def get_api_key():
    load_env()
    return (os.environ.get("GEMINI_API_KEY") or "").strip()


def get_model():
    load_env()
    return (os.environ.get("GEMINI_MODEL") or "").strip() or DEFAULT_MODEL


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _redact(text):
    key = get_api_key()
    text = str(text)
    if key:
        text = text.replace(key, "[redacted]")
    return re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[redacted]", text)


def set_client_for_tests(client):
    """Inject a fake client (tests only). Pass None to restore."""
    global _client_override
    _client_override = client


def _get_client():
    if _client_override is not None:
        return _client_override
    key = get_api_key()
    if not key:
        raise AIServiceError("missing_api_key",
                             "GEMINI_API_KEY is not set. Add it to .env (local) or the Render environment.")
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise AIServiceError("sdk_missing", "The google-genai package is not installed. Run: pip install -r requirements.txt")
    timeout_ms = _int_env("GEMINI_TIMEOUT_SECONDS", 30) * 1000
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms))


# ---------------------------------------------------------------- errors
def _classify(exc):
    """Map an SDK/network exception to an AIServiceError (message is redacted)."""
    name = type(exc).__name__.lower()
    code = getattr(exc, "code", None)
    text = _redact(getattr(exc, "message", None) or str(exc))
    low = text.lower()
    if "timeout" in name or "timed out" in low or code in (408, 504):
        return AIServiceError("timeout", "The Gemini request timed out. Try again.")
    if code == 429 or "resource_exhausted" in low or "quota" in low or "rate limit" in low:
        return AIServiceError("rate_limited", "Gemini rate limit or quota reached. Wait a moment and try again.")
    if code in (401, 403) or "api key not valid" in low or "api_key_invalid" in low or "permission_denied" in low:
        return AIServiceError("auth_error", "Gemini rejected the API key. Check GEMINI_API_KEY.")
    if code == 404 or "not found" in low and "model" in low or "not supported" in low and "model" in low:
        return AIServiceError("model_unavailable",
                              f"Model '{get_model()}' is not available for this key. Set GEMINI_MODEL to a supported model.")
    if code == 400 and "api key" in low:
        return AIServiceError("auth_error", "Gemini rejected the API key. Check GEMINI_API_KEY.")
    return AIServiceError("api_error", "Gemini request failed: " + text[:200])


# ---------------------------------------------------------------- core call
def call_gemini(system_instruction, prompt, json_mode=True, temperature=0.2):
    """Send one prompt; return response text. Retries once on transient errors."""
    client = _get_client()
    model = get_model()
    retries = max(0, _int_env("GEMINI_MAX_RETRIES", 1))
    last = None
    for attempt in range(retries + 1):
        try:
            try:
                from google.genai import types
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                    response_mime_type="application/json" if json_mode else "text/plain",
                )
            except ImportError:  # only reachable with an injected fake client
                config = {"system_instruction": system_instruction, "temperature": temperature,
                          "response_mime_type": "application/json" if json_mode else "text/plain"}
            response = client.models.generate_content(model=model, contents=prompt, config=config)
            text = getattr(response, "text", None)
        except AIServiceError:
            raise
        except Exception as exc:  # SDK, httpx and socket errors all land here
            last = _classify(exc)
            if last.code in ("rate_limited", "timeout", "api_error") and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise last
        if not text or not text.strip():
            raise AIServiceError("empty_response", "Gemini returned an empty response (it may have been blocked).")
        return text.strip()
    raise last  # pragma: no cover


def parse_json(text):
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise AIServiceError("malformed_response", "Gemini did not return valid JSON.")
        try:
            data = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError:
            raise AIServiceError("malformed_response", "Gemini did not return valid JSON.")
    if not isinstance(data, dict):
        raise AIServiceError("malformed_response", "Gemini JSON was not an object.")
    return data


# ---------------------------------------------------------------- status
def status(live=False):
    """Configuration status; with live=True also pings Gemini (one cheap call)."""
    key_set = bool(get_api_key()) or _client_override is not None
    info = {"configured": key_set, "model": get_model(), "provider": "Google Gemini (google-genai SDK)",
            "live_check": None, "ok": False, "message": ""}
    if not key_set:
        info["message"] = "GEMINI_API_KEY is not set."
        return info
    if not live:
        info.update(ok=True, message="API key configured (connection not tested).")
        return info
    try:
        client = _get_client()
        client.models.get(model=get_model()) if hasattr(client.models, "get") else None
        info.update(ok=True, live_check=True, message="Connected to Gemini; model is available.")
    except AIServiceError as e:
        info.update(live_check=False, message=e.message, error_code=e.code)
    except Exception as exc:
        err = _classify(exc)
        info.update(live_check=False, message=err.message, error_code=err.code)
    return info


# ---------------------------------------------------------------- prompts
def load_system_instructions():
    return (ROOT / "prompts" / "v3" / "system_instructions_v3.txt").read_text(encoding="utf-8")


def load_prompt_template(name):
    """Return the 'User template:' body of prompts/final/<name>_*.txt."""
    path = next((ROOT / "prompts" / "final").glob(f"{name}_*.txt"))
    raw = path.read_text(encoding="utf-8")
    body = raw.split("User template:", 1)[1].split("\nVariables:", 1)[0]
    return body.strip()


def _fill(template, values):
    for key, val in values.items():
        template = template.replace("{" + key + "}", str(val))
    return template


def _field(case, key):
    return case.get(key) or NOT_PROVIDED


def _facts_block(case):
    return (
        "Supplied structured fields (authoritative):\n"
        f"- Location: {_field(case, 'location')}\n"
        f"- Date/period: {_field(case, 'period')}\n"
        f"- Temperature: {_field(case, 'temperature')}\n"
        f"- Official warning level: {_field(case, 'warning_level')}\n"
    )


STRUCTURED_FACT_RULES = (
    "\nStructured fields are authoritative and supplement the forecast text. Include every supplied "
    "structured fact where relevant; do not describe a supplied value as missing merely because it does "
    "not appear in the free-text forecast. Only fields marked 'Not provided' are absent. A supplied warning "
    "level is only a level label: do not say an alert was issued, is active, or is in effect unless the "
    "source explicitly states that. Use a neutral headline such as 'Heat Safety Information (draft)'; "
    "do not title the output 'Heat Advisory', 'Heat Alert', or 'Warning'."
)


def word_limit_rules(case):
    return (
        f"\nKeep the complete rendered four-section advisory, including all headings, bullets, and "
        f"missing-information entries, within {case['max_words']} words. Use concise wording and avoid repetition."
    )


ADVISORY_JSON = (
    '\n\nRespond with ONLY a JSON object, no markdown, with exactly these keys: '
    '"headline" (string), "{main}" (string), "{prec}" (array of 3-5 short strings), '
    '"missing_or_uncertain_information" (array of strings; list every field that is "Not provided"). '
    "Do not add any fact that is not in the supplied data. Do not present this as an official warning."
)


def build_generation_prompt(case):
    values = {
        "forecast_text": case["forecast_text"],
        "location_or_not_provided": _field(case, "location"),
        "date_or_period_or_not_provided": _field(case, "period"),
        "temperature_or_not_provided": _field(case, "temperature"),
        "warning_level_or_not_provided": _field(case, "warning_level"),
        "audience": case["audience"], "language": case["language"], "max_words": case["max_words"],
    }
    return (_fill(load_prompt_template("P1"), values) + "\n" + _facts_block(case) +
            STRUCTURED_FACT_RULES + word_limit_rules(case) +
            ADVISORY_JSON.format(
        main="main_advisory", prec="practical_precautions")
    )


def build_adaptation_prompt(case, advisory_text):
    values = {"audience": case["audience"], "forecast_text": case["forecast_text"],
              "advisory_text": advisory_text, "language": case["language"], "max_words": case["max_words"]}
    audience_context = {
        "students": "Address student life with practical suggestions for classes, walking across campus, "
                    "and sports or outdoor activities in concise wording. Do not invent school policies or events.",
        "campus administrators": "Address campus planning with practical considerations for outdoor schedules, "
                                 "drinking water, and shaded or cooled rest areas.",
    }.get(case["audience"])
    extra = f"\nAudience-specific context: {audience_context}" if audience_context else ""
    return (_fill(load_prompt_template("P2"), values) + "\n" + _facts_block(case) +
            STRUCTURED_FACT_RULES + word_limit_rules(case) + extra +
            ADVISORY_JSON.format(main="audience_specific_advisory", prec="recommended_precautions"))


REVIEW_JSON = (
    '\n\nRespond with ONLY a JSON object, no markdown, with exactly these keys: '
    '"overall_review" (string), '
    '"unsupported_claims" (array of objects {"claim": string, "category": one of '
    '"temperature"|"date"|"location"|"warning_level"|"other", "explanation": string}), '
    '"missing_or_uncertain_information" (array of strings), '
    '"contradictions" (array of strings: contradictions inside the forecast or between forecast and advisory), '
    '"unsafe_or_misleading_claims" (array of strings), '
    '"recommended_corrections" (array of strings), '
    '"verdict" (exactly "ACCEPT", "REVISE" or "REJECT"), "justification" (string). '
    "REJECT if the advisory invents a temperature, date, location or warning level, or states something "
    "unsafe. REVISE for omissions or fixable problems. ACCEPT only if every claim is supported. "
    "The verdict value must be exactly one bare uppercase token: ACCEPT, REVISE, or REJECT."
)
REVIEW_CONTEXT = (
    "\nTreat the user-selected audience as authoritative; do not call it an unsupported assumption. "
    "The phrase 'heat advisory' in a clearly labeled draft is not by itself proof that an official warning "
    "was issued; flag official status only when the text claims an official issuance or unsupported level."
)


def build_review_prompt(case, advisory_text):
    values = {"forecast_text": case["forecast_text"], "advisory_text": advisory_text}
    return (_fill(load_prompt_template("P3"), values) + "\n" + _facts_block(case) +
            f"\nRequested audience (user-selected): {case['audience']}\n" + REVIEW_JSON + REVIEW_CONTEXT)


# ---------------------------------------------------------------- validation
def _str_list(data, key, required=True):
    val = data.get(key)
    if val is None and not required:
        return []
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise AIServiceError("malformed_response", f"Gemini response field '{key}' must be a list of strings.")
    return [x.strip() for x in val if x.strip()]


def _text(data, key):
    val = data.get(key)
    if not isinstance(val, str) or not val.strip():
        raise AIServiceError("malformed_response", f"Gemini response is missing '{key}'.")
    return val.strip()


def validate_advisory(data, main_key, prec_key):
    return {
        "headline": _text(data, "headline"),
        main_key: _text(data, main_key),
        prec_key: _str_list(data, prec_key),
        "missing_or_uncertain_information": _str_list(data, "missing_or_uncertain_information"),
    }


def ensure_missing_fields_disclosed(advisory, case):
    """Make every absent structured field explicitly visible in the uncertainty section."""
    fields = (
        ("location", "Location", ("location",)),
        ("period", "Date/period", ("date", "period")),
        ("temperature", "Temperature", ("temperature",)),
        ("warning_level", "Official warning level", ("warning", "alert")),
    )
    absence_terms = ("not provided", "not supplied", "missing", "unknown", "not specified", "unspecified")
    stale_absence_terms = absence_terms + ("not mentioned", "not stated", "not included", "not available")
    entries = []
    for item in advisory["missing_or_uncertain_information"]:
        lower = item.lower()
        incorrectly_missing = any(
            case.get(key) and any(term in lower for term in terms)
            and any(marker in lower for marker in stale_absence_terms)
            for key, _, terms in fields
        )
        if not incorrectly_missing:
            entries.append(item)
    for key, label, terms in fields:
        if case.get(key):
            continue
        disclosed = any(
            any(term in item.lower() for term in terms)
            and any(marker in item.lower() for marker in absence_terms)
            for item in entries
        )
        if not disclosed:
            entries.append(f"{label}: Not provided.")
    return {**advisory, "missing_or_uncertain_information": entries}


def validate_review(data):
    verdict = str(data.get("verdict", "")).strip().upper()
    if verdict not in VERDICTS:
        raise AIServiceError("malformed_response", "Gemini review verdict must be ACCEPT, REVISE or REJECT.")
    claims = data.get("unsupported_claims")
    if not isinstance(claims, list):
        raise AIServiceError("malformed_response", "Gemini review field 'unsupported_claims' must be a list.")
    clean_claims = []
    for c in claims:
        if isinstance(c, str):
            c = {"claim": c, "category": "other", "explanation": ""}
        if not isinstance(c, dict) or not str(c.get("claim", "")).strip():
            raise AIServiceError("malformed_response", "Gemini review has an invalid unsupported_claims entry.")
        cat = str(c.get("category", "other")).strip().lower()
        clean_claims.append({"claim": str(c["claim"]).strip(),
                             "category": cat if cat in CLAIM_CATEGORIES else "other",
                             "explanation": str(c.get("explanation", "")).strip()})
    return {
        "overall_review": _text(data, "overall_review"),
        "unsupported_claims": clean_claims,
        "missing_or_uncertain_information": _str_list(data, "missing_or_uncertain_information"),
        "contradictions": _str_list(data, "contradictions", required=False),
        "unsafe_or_misleading_claims": _str_list(data, "unsafe_or_misleading_claims", required=False),
        "recommended_corrections": _str_list(data, "recommended_corrections"),
        "verdict": verdict,
        "justification": _text(data, "justification"),
    }


# ---------------------------------------------------------------- rendering
def advisory_to_text(adv, kind="generate"):
    if kind == "generate":
        heads = ("1. Advisory headline", "2. Main message", "3. Practical general precautions",
                 "4. Missing/uncertain information")
        main, prec = adv["main_advisory"], adv["practical_precautions"]
    else:
        heads = ("1. Headline", "2. Audience-specific advisory", "3. Recommended precautions",
                 "4. Missing or uncertain information")
        main, prec = adv["audience_specific_advisory"], adv["recommended_precautions"]
    return "\n".join([
        heads[0], adv["headline"], "",
        heads[1], main, "",
        heads[2], *[f"- {p}" for p in prec], "",
        heads[3], *[f"- {m}" for m in adv["missing_or_uncertain_information"]],
    ])


# ---------------------------------------------------------------- modules
def generate_advisory(case):
    """Module 1. Returns {"advisory": dict, "text": str, "model": str, "prompt": str}."""
    prompt = build_generation_prompt(case)
    raw = call_gemini(load_system_instructions(), prompt)
    adv = ensure_missing_fields_disclosed(
        validate_advisory(parse_json(raw), "main_advisory", "practical_precautions"), case)
    return {"advisory": adv, "text": advisory_to_text(adv, "generate"), "model": get_model(), "prompt": prompt}


def adapt_advisory(case, advisory_text):
    """Module 2. Returns {"advisory": dict, "text": str, "model": str, "prompt": str}."""
    if not advisory_text or not advisory_text.strip():
        raise ValueError("An existing advisory is required for adaptation.")
    prompt = build_adaptation_prompt(case, advisory_text.strip())
    raw = call_gemini(load_system_instructions(), prompt)
    adv = ensure_missing_fields_disclosed(
        validate_advisory(parse_json(raw), "audience_specific_advisory", "recommended_precautions"), case)
    return {"advisory": adv, "text": advisory_to_text(adv, "adapt"), "model": get_model(), "prompt": prompt}


def review_advisory(case, advisory_text):
    """Module 3 (Gemini half). Returns {"review": dict, "model": str, "prompt": str}."""
    if not advisory_text or not advisory_text.strip():
        raise ValueError("Advisory text to review is required.")
    prompt = build_review_prompt(case, advisory_text.strip())
    raw = call_gemini(load_system_instructions(), prompt, temperature=0.0)
    return {"review": validate_review(parse_json(raw)), "model": get_model(), "prompt": prompt}
