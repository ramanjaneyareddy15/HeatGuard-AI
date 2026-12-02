#!/usr/bin/env python3
"""HeatGuard AI - backend (Python standard library + ai_service for Gemini).

Serves static/index.html and a JSON API.

AI endpoints (real Gemini output; they NEVER fall back to mock output):
  GET  /api/ai/status[?live=1]  -> configuration / connection status
  POST /api/ai/generate         -> Module 1: advisory generation (prompt P1)
  POST /api/ai/adapt            -> Module 2: audience adaptation (prompt P2)
  POST /api/ai/review           -> Module 3: Gemini review + rule-based validation (prompt P3)

Legacy / offline endpoints (kept for compatibility):
  GET  /api/cases, GET /health
  POST /api/generate            -> filled prompt + rule-based MOCK output (is_mock = true)
  POST /api/review              -> rule-based review only

Errors are always JSON: {"error": "...", "error_code": "..."}.
"""

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import ai_service as ai
import heatguard as hg

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
AUDIENCES = ["general public", "students", "campus administrators", "campus staff",
             "community communication team"]
AUDIENCE_ALIASES = {"student": "students", "college students": "students",
                    "administrators": "campus administrators", "campus administrator": "campus administrators",
                    "public": "general public", "the general public": "general public"}
MAX_BODY = 100_000
MAX_TEXT = 8_000
VERDICT_RANK = {"ACCEPT": 0, "REVISE": 1, "REJECT": 2}


def build_case(data, require_forecast=True):
    forecast = str(data.get("forecast_text", "") or "").strip()
    if require_forecast and not forecast:
        raise ValueError("Forecast text is required. No advisory can be grounded without it.")
    if len(forecast) > MAX_TEXT:
        raise ValueError("Forecast text is too long.")
    audience = str(data.get("audience", "general public") or "general public").strip().lower()
    audience = AUDIENCE_ALIASES.get(audience, audience)
    if audience not in AUDIENCES:
        raise ValueError("Unknown audience. Choose one of: " + ", ".join(AUDIENCES) + ".")
    try:
        max_words = int(data.get("max_words", 120))
    except (TypeError, ValueError):
        raise ValueError("Maximum words must be a number.")
    if not 20 <= max_words <= 500:
        raise ValueError("Maximum words must be between 20 and 500.")

    def opt(key):
        value = data.get(key)
        value = str(value).strip() if value is not None else ""
        return value or None

    return {
        "id": "custom", "label": "Custom input", "forecast_text": forecast,
        "location": opt("location"), "period": opt("period"), "temperature": opt("temperature"),
        "warning_level": opt("warning_level"), "audience": audience,
        "language": str(data.get("language") or "English").strip(), "max_words": max_words,
    }


def review_output(case, text):
    """Backward-compatible rule-based review (see heatguard.rule_check)."""
    return hg.rule_check(case, text)


def _text_field(data, *names):
    for n in names:
        v = data.get(n)
        if isinstance(v, str) and v.strip():
            if len(v) > MAX_TEXT:
                raise ValueError("Text is too long.")
            return v.strip()
    return ""


def combine_verdicts(rules, gemini_review):
    """Final verdict = the stricter of Python rules and Gemini. Never softer than either."""
    verdicts = [rules["suggested_verdict"]]
    if gemini_review:
        verdicts.append(gemini_review["verdict"])
    return max(verdicts, key=lambda v: VERDICT_RANK[v])


def ai_generate(data):
    case = build_case(data)
    result = ai.generate_advisory(case)
    return {"output": result["text"], "advisory": result["advisory"], "is_mock": False, "source": "gemini",
            "model": result["model"], "prompt": result["prompt"], "validation": hg.rule_check(case, result["text"])}


def ai_adapt(data):
    case = build_case(data)
    advisory = _text_field(data, "advisory_text")
    if not advisory:
        raise ValueError("Provide the existing advisory to adapt.")
    result = ai.adapt_advisory(case, advisory)
    return {"output": result["text"], "advisory": result["advisory"], "is_mock": False, "source": "gemini",
            "model": result["model"], "audience": case["audience"], "prompt": result["prompt"],
            "validation": hg.rule_check(case, result["text"])}


def ai_review(data):
    case = build_case(data)
    advisory = _text_field(data, "advisory_text", "output_text")
    if not advisory:
        raise ValueError("Paste the advisory text to review.")
    rules = hg.rule_check(case, advisory)
    gemini, ai_error, model = None, None, None
    try:
        res = ai.review_advisory(case, advisory)
        gemini, model = res["review"], res["model"]
    except ai.AIServiceError as e:  # explicit, never silent: the response says Gemini review is absent
        ai_error = {"error": e.message, "error_code": e.code}
    source = "gemini+rules" if gemini else "rules_only"
    return {
        "verdict": combine_verdicts(rules, gemini), "verdict_source": source,
        "gemini_review": gemini, "ai_error": ai_error, "model": model, "is_mock": False,
        "rule_review": rules,
        "note": "Gemini review was unavailable; this verdict comes from Python rules only." if ai_error else
                "Verdict is the stricter of the Gemini review and the Python rule checks.",
    }


ROUTES = {"/api/ai/generate": ai_generate, "/api/ai/adapt": ai_adapt, "/api/ai/review": ai_review}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/health":
            return self._send(200, {"status": "ok"})
        if path == "/api/cases":
            return self._send(200, {"cases": hg.load_cases(), "audiences": AUDIENCES})
        if path == "/api/ai/status":
            return self._send(200, ai.status(live="live=1" in query))
        if path in ("/", "/index.html"):
            return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        self._send(404, {"error": "Not found", "error_code": "not_found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_BODY:
                return self._send(413, {"error": "Request too large.", "error_code": "too_large"})
            data = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("Request body must be a JSON object.")

            if path in ROUTES:
                return self._send(200, ROUTES[path](data))
            if path == "/api/generate":  # legacy offline mock
                version = data.get("prompt_version", "baseline")
                if version not in ("baseline", "structured"):
                    raise ValueError("Unknown prompt version.")
                case = build_case(data)
                prompt = hg.fill_prompt(hg.load_template(version), case)
                mock = hg.mock_output(case).split("\n\n[mock", 1)[0]
                return self._send(200, {"prompt": prompt, "output": mock, "is_mock": True,
                                        "review": review_output(case, mock)})
            if path == "/api/review":  # legacy rule-based only
                case = build_case(data)
                text = _text_field(data, "output_text", "advisory_text")
                if not text:
                    raise ValueError("Paste the output text to review.")
                return self._send(200, {"review": review_output(case, text)})
            self._send(404, {"error": "Not found", "error_code": "not_found"})
        except ai.AIServiceError as e:
            self._send(e.http_status, {"error": e.message, "error_code": e.code})
        except (ValueError, json.JSONDecodeError) as e:
            self._send(400, {"error": str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError)
                             else "Request body is not valid JSON.", "error_code": "bad_request"})
        except Exception as exc:
            print("Unhandled error:", type(exc).__name__)  # class only: never print payloads or keys
            self._send(500, {"error": "Server error.", "error_code": "server_error"})

    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))


def make_server(host="127.0.0.1", port=0):
    return ThreadingHTTPServer((host, port), Handler)


def main():
    parser = argparse.ArgumentParser(description="HeatGuard AI server")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    args = parser.parse_args()
    st = ai.status()
    print(f"Gemini: {'key configured' if st['configured'] else 'NO API KEY - AI endpoints will return errors'}; "
          f"model = {st['model']}")
    server = make_server(args.host, args.port)
    print(f"HeatGuard AI running at http://{args.host}:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
