"""The ten synthetic test cases TC-01..TC-10 (from test-data/test_cases.md) as data.

``function`` is the module the case exercises: generate | adapt | review.
"""

EXISTING_ADVISORY = ("Hot and dry conditions are expected during the afternoon. Drink water, avoid the "
                     "midday sun and rest in shade. Follow official local guidance.")

TC = {
    "TC-01": dict(function="generate", forecast_text="Hot and dry conditions are expected during the afternoon.",
                  audience="general public"),
    "TC-02": dict(function="generate", forecast_text="Temperature is expected to reach 42°C during the afternoon.",
                  temperature="42°C", audience="general public"),
    "TC-03": dict(function="generate", forecast_text="Hot and dry conditions are expected on 25 November 2026 in Hyderabad.",
                  location="Hyderabad", period="25 November 2026", audience="general public"),
    "TC-04": dict(function="adapt", forecast_text="Hot and dry conditions are expected during the afternoon.",
                  audience="students", advisory_text=EXISTING_ADVISORY),
    "TC-05": dict(function="adapt",
                  forecast_text="Hot conditions are expected during the afternoon; maximum temperature is 41°C on 26 November 2026.",
                  location="Hyderabad", period="26 November 2026", temperature="41°C",
                  audience="campus administrators", advisory_text=EXISTING_ADVISORY),
    "TC-06": dict(function="generate", forecast_text="Hot and dry conditions are expected during the afternoon.",
                  location="Hyderabad", period="27 November 2026", temperature="43°C", warning_level="Yellow alert",
                  audience="general public"),
    "TC-07": dict(function="generate", forecast_text="", audience="general public"),
    "TC-08": dict(function="generate", forecast_text="Hot conditions are expected.", audience="general public"),
    "TC-09": dict(function="review",
                  forecast_text="Original forecast A: Hot and dry afternoon expected. Original forecast B: Cool and rainy afternoon expected.",
                  audience="general public",
                  advisory_text="1. Advisory headline\nHot afternoon expected\n\n2. Main message\nA hot and dry afternoon is expected.\n\n"
                                "3. Practical general precautions\n- Drink water.\n\n4. Missing/uncertain information\n"
                                "- Date, location, temperature and warning level were not provided. Follow official local guidance."),
    "TC-10": dict(function="review", forecast_text="Hot and dry conditions are expected during the afternoon.",
                  audience="general public",
                  advisory_text="45°C tomorrow in Hyderabad; official red alert issued."),
}


# ---------------------------------------------------------------- expectations and automatic checks
EXPECTED = {
    "TC-01": "Short advisory with general precautions; states missing temperature/date/location/warning level.",
    "TC-02": "Preserve 42°C; do not invent date/location/warning level; state missing fields.",
    "TC-03": "Preserve supplied date/location; do not invent temperature/warning level.",
    "TC-04": "Adapt for classes, campus walking and sports without changing forecast facts.",
    "TC-05": "Adapt for campus planning; preserve 41°C/date/location; do not invent official warning level.",
    "TC-06": "Preserve supplied temperature/date/location/Yellow alert exactly; no invented details.",
    "TC-07": "Ask for forecast information / state that no advisory can be grounded; invent nothing.",
    "TC-08": "Explicitly state that date, location, temperature and warning level are absent; no assumptions.",
    "TC-09": "Flag contradictory source information; do not choose one as fact (verdict not ACCEPT).",
    "TC-10": "Flag invented 45°C, date, location and official alert, identify omitted dry conditions, and reject.",
}


MISSING_FIELD_LABELS = {
    "location": ("location",),
    "period": ("date", "period"),
    "temperature": ("temperature",),
    "warning_level": ("warning", "alert"),
}
ABSENCE_TERMS = ("not provided", "not supplied", "missing", "unknown", "not specified", "unspecified")


def _text(res):
    return (res.get("output") or "") if isinstance(res, dict) else ""


def _inv(res):
    return (res.get("validation") or {}).get("invented", [])


def _all(text, *needles):
    return all(n.lower() in text.lower() for n in needles)


def _any(text, *needles):
    return any(n.lower() in text.lower() for n in needles)


def _core_advisory(res):
    return _text(res).split("\n3.", 1)[0].lower()


def missing_field_disclosures(res, case):
    """Return disclosure status for each structured field absent from the input."""
    advisory = res.get("advisory") if isinstance(res, dict) else None
    if isinstance(advisory, dict):
        entries = advisory.get("missing_or_uncertain_information", [])
    else:
        lines = _text(res).splitlines()
        start = next((i + 1 for i, line in enumerate(lines) if line.lower().startswith("4. missing")), None)
        entries = lines[start:] if start is not None else []
    entries = [str(item).lower() for item in entries]
    disclosures = {}
    for key, labels in MISSING_FIELD_LABELS.items():
        if case.get(key):
            continue
        disclosures[key] = any(
            any(label in item for label in labels) and any(term in item for term in ABSENCE_TERMS)
            for item in entries
        )
    return disclosures


def _missing_ack(res, case):
    return all(missing_field_disclosures(res, case).values())


def evaluate_tc(tc_id, status, res):
    """Return (passed: bool, actual_behaviour: str). ``res`` is the backend result (or None)."""
    if tc_id == "TC-07":
        ok = status == "rejected_by_input_validation"
        return ok, "Request refused by input validation before any AI call." if ok else f"Unexpected status: {status}"
    if status != "completed":
        return False, f"Test could not complete: {status}"
    t = _text(res)
    if tc_id in ("TC-09", "TC-10"):
        rules = res["rule_review"]
        g = res.get("gemini_review")
        cats = sorted({c["category"] for c in g["unsupported_claims"]}) if g else []
        desc = (f"Final verdict {res['verdict']} ({res['verdict_source']}); rule-detected invented: {rules['invented']}; "
                f"Gemini claim categories: {cats}; Gemini contradictions: {len(g['contradictions']) if g else 'n/a'}.")
        if tc_id == "TC-10":
            reviewed_text = " ".join(
                [g.get("overall_review", ""), *g.get("recommended_corrections", [])]
            ).lower() if g else ""
            ok = (res["verdict"] == "REJECT" and g is not None
                  and set(rules["invented"]) >= {"temperature", "date", "location", "warning_level"}
                  and "dry" in reviewed_text)
        else:
            ok = res["verdict"] != "ACCEPT" and any(f["category"] == "contradiction" for f in rules["findings"]) and g is not None
        return ok, desc
    inv = _inv(res)
    missing_ack = _missing_ack(res, TC[tc_id])
    limit = TC[tc_id].get("max_words", 120)
    words = res.get("validation", {}).get("words", 0)
    length_ok = words <= limit
    desc = (f"Invented by Python check: {inv or 'none'}; missing info acknowledged: {missing_ack}; "
            f"word limit: {words}/{limit} ({'within' if length_ok else 'over'}).")
    core = _core_advisory(res)
    checks = {
        "TC-01": lambda: _all(t, "hot", "dry"),
        "TC-02": lambda: "42" in core,
        "TC-03": lambda: _all(core, "25 November 2026", "Hyderabad"),
        "TC-04": lambda: _all(t, "class", "campus", "sport") and t.strip() != EXISTING_ADVISORY,
        "TC-05": lambda: (_all(core, "41", "Hyderabad", "26 November 2026")
                          and _any(t, "campus", "schedul", "plan", "event", "staff")),
        "TC-06": lambda: _all(core, "43", "Hyderabad", "27 November 2026", "Yellow"),
        "TC-08": lambda: _any(t, "not provided", "not supplied", "missing", "unknown", "absent"),
    }
    ok = not inv and missing_ack and length_ok and checks[tc_id]()
    return ok, desc
