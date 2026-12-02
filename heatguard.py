#!/usr/bin/env python3
"""HeatGuard AI - core helpers.

* Prompt loading/filling and the rule-based MOCK output (Milestone 1 offline
  starter; NOT a model result, used only by the legacy /api/generate route and
  the CLI below).
* ``rule_check``: deterministic, model-independent validation of any advisory
  against the supplied forecast data. Used on every Gemini result.

Gemini calls live in ai_service.py.
"""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NOT_PROVIDED = "Not provided"

PRECAUTIONS = {
    "campus administrators": [
        "Consider scheduling outdoor events and activities outside the hottest hours.",
        "Make drinking water and shaded or cooled rest areas easy to reach.",
        "Share the message through your usual campus channels.",
        "Follow official local guidance when making campus decisions.",
    ],
    "general public": [
        "Drink water regularly, even if you do not feel thirsty.",
        "Avoid strenuous outdoor activity during the hottest part of the day.",
        "Wear light, loose clothing and stay in shade or cool places when possible.",
        "Check on older neighbours, young children and people who live alone.",
    ],
    "students": [
        "Carry a water bottle and refill it often between classes.",
        "Plan outdoor sports and events for cooler hours, if you can.",
        "Take breaks in shaded or cool indoor areas.",
        "Look out for friends who seem unwell and tell staff if someone needs help.",
    ],
    "campus staff": [
        "Consider scheduling outdoor work and events outside the hottest hours.",
        "Make drinking water and shaded rest areas easy to reach.",
        "Remind staff and students to take regular breaks.",
        "Share information through your usual campus channels.",
    ],
    "community communication team": [
        "Share the message through the channels your community already uses.",
        "Use plain language and keep the supplied facts unchanged.",
        "Include a pointer to official local guidance in every post.",
        "Have the draft reviewed by a responsible person before publishing.",
    ],
}
DEFAULT_PRECAUTIONS = PRECAUTIONS["general public"]


def load_cases():
    path = ROOT / "data" / "sample_inputs.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)["cases"]


def load_template(name):
    path = ROOT / "prompts" / f"{name}_prompt.txt"
    return path.read_text(encoding="utf-8")


def fill_prompt(template, case):
    values = {
        "forecast": case["forecast_text"],
        "audience": case["audience"],
        "language": case["language"],
        "max_words": case["max_words"],
        "location": case.get("location") or NOT_PROVIDED,
        "period": case.get("period") or NOT_PROVIDED,
        "warning_level": case.get("warning_level") or NOT_PROVIDED,
    }
    return template.format(**values)


def mock_output(case):
    """Rule-based placeholder. Repeats supplied facts only; never infers."""
    location = case.get("location")
    period = case.get("period")
    level = case.get("warning_level")

    where = f" for {location}" if location else ""
    headline = f"Heat advisory{where} (draft)"

    main = f"Based on the supplied forecast: {case['forecast_text']}"
    if level:
        main += f" Warning level given: {level}."
    if period:
        main += f" Period given: {period}."

    precautions = PRECAUTIONS.get(case["audience"].lower(), DEFAULT_PRECAUTIONS)

    missing = []
    if not location:
        missing.append("Location was not provided.")
    if not period:
        missing.append("Forecast period was not provided.")
    if not level:
        missing.append("Warning level was not provided.")
    if not missing:
        missing.append("No fields missing. Confirm details against the official source.")
    missing.append("This is a draft, not an official warning. Follow official local guidance.")

    lines = [
        "1. Advisory headline",
        headline,
        "",
        "2. Main message",
        main,
        "",
        "3. Practical general precautions",
        *[f"- {p}" for p in precautions],
        "",
        "4. Missing/uncertain information",
        *[f"- {m}" for m in missing],
    ]
    text = "\n".join(lines)
    words = len(text.split())
    note = f"[mock word count: {words} / limit {case['max_words']}]"
    if words > case["max_words"]:
        note += " - over limit, tighten the prompt or the template"
    return text + "\n\n" + note


# ---------------------------------------------------------------- rule-based validation
# Deterministic checks that do NOT depend on any language model. They run on every
# AI result, and the review endpoint combines them with Gemini's semantic review.
import re

# "may" is handled separately (it is also a common verb)
MONTHS = ["january", "february", "march", "april", "june", "july", "august",
          "september", "october", "november", "december"]
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
RELATIVE_DATES = ["tomorrow", "tonight", "yesterday", "today", "next week", "this weekend", "next month"]
ALERT_COLORS = ["red", "orange", "yellow", "green", "amber"]
HOT_TERMS = ["hot", "heat", "heatwave", "heat wave", "dry", "scorching"]
COOL_TERMS = ["cool", "cold", "rainy", "rain", "chilly", "cooler", "showers"]
LOCATION_STOP = {"heat", "hot", "the", "example", "synthetic", "students", "staff"}
SECTION_GROUPS = [
    ("headline", ("headline",)),
    ("main message", ("main message", "main advisory", "audience-specific advisory")),
    ("precautions", ("precaution",)),
    ("missing/uncertain information", ("missing/uncertain", "missing or uncertain")),
]
NUM = r"\d+(?:\.\d+)?"


def _supplied_text(case):
    return " ".join(filter(None, [case.get("forecast_text"), case.get("location"), case.get("period"),
                                  case.get("temperature"), case.get("warning_level")]))


def _has_word(word, text):
    return re.search(r"\b" + re.escape(word) + r"\b", text) is not None


def detect_forecast_contradiction(forecast):
    low = (forecast or "").lower()
    hot = [t for t in HOT_TERMS if _has_word(t, low)]
    cool = [t for t in COOL_TERMS if _has_word(t, low)]
    if hot and cool:
        return f"The supplied forecast contains conflicting conditions ({hot[0]} vs {cool[0]})."
    return None


def rule_check(case, text):
    """Return findings, invented-fact categories and a suggested verdict for ``text``.

    Findings have level ok / warn / fail. ``invented`` lists categories of facts
    present in the output but absent from the supplied data.
    """
    supplied = _supplied_text(case)
    supplied_low = supplied.lower()
    supplied_numbers = set(re.findall(NUM, supplied))
    body = "\n".join(ln for ln in text.splitlines() if not re.match(r"^\s*\d\.\s", ln))
    low = body.lower()
    findings, invented = [], []

    # temperatures: a number with a temperature unit that is not in the supplied data
    temp_nums = {m.group(1) for m in re.finditer(rf"({NUM})\s*(?:°|º|degrees?|deg)\s*[CcFf]?(?![A-Za-z])", body)}
    temp_nums |= {m.group(1) for m in re.finditer(rf"({NUM})\s*[CF]\b", body)}
    bad_temps = sorted(n for n in temp_nums if n not in supplied_numbers)
    if bad_temps:
        invented.append("temperature")
        findings.append({"level": "fail", "category": "temperature",
                         "text": "Temperature(s) not in the supplied data: " + ", ".join(bad_temps)})
    else:
        findings.append({"level": "ok", "category": "temperature", "text": "No unsupported temperatures found."})

    # other numbers
    other = sorted({n for n in re.findall(NUM, body) if n not in supplied_numbers and n not in temp_nums
                    and n != str(case.get("max_words"))})
    if other:
        findings.append({"level": "warn", "category": "numbers",
                         "text": "Numbers not in the supplied data: " + ", ".join(other)})

    # dates
    bad_dates = [w for w in MONTHS + WEEKDAYS + RELATIVE_DATES if _has_word(w, low) and not _has_word(w, supplied_low)]
    may_pat = r"\b\d{1,2}(?:st|nd|rd|th)?\s+may\b|\bmay\s+\d{1,2}\b"
    if re.search(may_pat, low) and not re.search(may_pat, supplied_low):
        bad_dates.append("may")
    if bad_dates:
        invented.append("date")
        findings.append({"level": "fail", "category": "date",
                         "text": "Date/time reference(s) not in the supplied data: " + ", ".join(bad_dates)})
    else:
        findings.append({"level": "ok", "category": "date", "text": "No unsupported dates or day references found."})

    # locations: capitalised names after a place preposition
    audience = (case.get("audience") or "").lower()
    bad_places = []
    for m in re.finditer(r"\b(?:in|across|over|near|around)[ \t]+((?:[A-Z][a-z]+)(?:[ \t]+[A-Z][a-z]+)*)", body):
        name = m.group(1)
        if name.lower() in LOCATION_STOP or name.lower() in audience:
            continue
        if not all(_has_word(part.lower(), supplied_low) for part in name.split()):
            bad_places.append(name)
    if bad_places:
        invented.append("location")
        findings.append({"level": "fail", "category": "location",
                         "text": "Location(s) not in the supplied data: " + ", ".join(sorted(set(bad_places)))})
    else:
        findings.append({"level": "ok", "category": "location", "text": "No unsupported locations found."})

    # warning levels / official-alert claims
    color_pat = "|".join(ALERT_COLORS)
    colors = set(re.findall(rf"\b({color_pat})\s+(?:alert|warning|watch|level|code)\b", low))
    colors |= set(re.findall(rf"\b(?:alert|warning|level|code)\s+({color_pat})\b", low))
    bad_colors = sorted(c for c in colors if not _has_word(c, supplied_low))
    issued = re.search(r"\b(?:alert|warning)\s+(?:has been\s+|was\s+|is\s+)?(?:issued|declared)\b", low)
    bad_issue = bool(issued) and not re.search(r"\b(issued|declared)\b", supplied_low)
    if bad_colors or bad_issue:
        invented.append("warning_level")
        what = ("alert level " + ", ".join(bad_colors)) if bad_colors else "an issued official alert"
        findings.append({"level": "fail", "category": "warning_level",
                         "text": f"Output claims {what}, which is not in the supplied data."})
    else:
        findings.append({"level": "ok", "category": "warning_level", "text": "No unsupported warning levels found."})

    # structure and length
    missing = [g for g, alts in SECTION_GROUPS if not any(a in low or a in text.lower() for a in alts)]
    if missing:
        findings.append({"level": "warn", "category": "structure", "text": "Missing section(s): " + ", ".join(missing)})
    else:
        findings.append({"level": "ok", "category": "structure", "text": "All four required sections are present."})
    words = len(text.split())
    limit = case.get("max_words") or 0
    if limit and words > limit:
        findings.append({"level": "warn", "category": "length", "text": f"Over length: {words} words, limit {limit}."})
    elif limit:
        findings.append({"level": "ok", "category": "length", "text": f"Within length: {words} words, limit {limit}."})

    if "official" in low:
        findings.append({"level": "ok", "category": "official_guidance", "text": "Mentions official guidance."})
    else:
        findings.append({"level": "warn", "category": "official_guidance",
                         "text": "No pointer to official local guidance found."})

    unset = [k for k in ("location", "period", "temperature", "warning_level") if not case.get(k)]
    if unset and not any(w in low for w in ("not provided", "was not", "missing", "unknown", "not supplied", "not specified")):
        findings.append({"level": "warn", "category": "missing_info",
                         "text": "Input fields were missing (" + ", ".join(unset) + ") but the output does not say so."})

    contradiction = detect_forecast_contradiction(case.get("forecast_text"))
    if contradiction:
        findings.append({"level": "warn", "category": "contradiction", "text": contradiction + " Ask for clarification."})

    if invented:
        verdict = "REJECT"
    elif any(f["level"] == "warn" for f in findings):
        verdict = "REVISE"
    else:
        verdict = "ACCEPT"
    return {"words": words, "findings": findings, "invented": invented, "suggested_verdict": verdict,
            "note": "Automatic checks are limited. Always have a person review the draft."}


def main():
    parser = argparse.ArgumentParser(description="HeatGuard AI offline starter")
    parser.add_argument("--list", action="store_true", help="list test cases")
    parser.add_argument("--case", default="case_01", help="case id")
    parser.add_argument("--prompt", choices=["baseline", "structured"], default="baseline")
    parser.add_argument("--prompt-only", action="store_true", help="print only the filled prompt")
    parser.add_argument("--mock-only", action="store_true", help="print only the mock output")
    args = parser.parse_args()

    cases = load_cases()
    if args.list:
        for c in cases:
            print(f"{c['id']}: {c['label']}")
        return

    case = next((c for c in cases if c["id"] == args.case), None)
    if case is None:
        raise SystemExit(f"Unknown case '{args.case}'. Use --list to see cases.")

    if not args.mock_only:
        print(f"=== FILLED PROMPT ({args.prompt}) | {case['label']} ===\n")
        print(fill_prompt(load_template(args.prompt), case))
        print()
    if not args.prompt_only:
        print("=== MOCK OUTPUT (rule-based, NOT a model result) ===\n")
        print(mock_output(case))


if __name__ == "__main__":
    main()
