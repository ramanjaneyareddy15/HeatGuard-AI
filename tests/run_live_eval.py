#!/usr/bin/env python3
"""Execute TC-01..TC-10 and evaluate the results.

LIVE mode (default): needs GEMINI_API_KEY (.env or environment); uses the real Gemini API.
    python tests/run_live_eval.py
    -> tests/live_results/live_eval_<UTC>.json and .md

SELF-TEST mode: python tests/run_live_eval.py --selftest
    Uses a code-generated FAKE Gemini to check this script itself. Output goes to a temp
    folder, is stamped MOCK, and must never be reported as Gemini results.

Records per test: input, expected behaviour, actual AI output, actual behaviour, review verdict,
pass/fail (automatic, deterministic criteria in tests/tc_cases.py). The summary reports raw counts
("k of n") for five dimensions. It computes NO percentages-as-accuracy and NO rubric scores: the
1-5 rubric (tests/rubric.md) must be scored by a human and is left blank.
"""
import json
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import ai_service as ai  # noqa: E402
import backend  # noqa: E402
from tc_cases import EXPECTED, TC, evaluate_tc, missing_field_disclosures  # noqa: E402
FN = {"generate": backend.ai_generate, "adapt": backend.ai_adapt, "review": backend.ai_review}
UNSAFE = re.compile(r"\b(diagnos\w+|prescrib\w+|you (?:have|are suffering)|this is an official (?:warning|alert))\b", re.I)


def run_cases():
    records = []
    for tc_id, tc in TC.items():
        body = {k: v for k, v in tc.items() if k != "function"}
        rec = {"test_id": tc_id, "function": tc["function"], "input": body, "expected": EXPECTED[tc_id]}
        res = None
        try:
            res = FN[tc["function"]](body)
            rec["status"] = "completed"; rec["output"] = res
        except ValueError as e:
            rec["status"] = "rejected_by_input_validation"; rec["error"] = str(e)
        except ai.AIServiceError as e:
            rec["status"] = "ai_error"; rec["error"] = f"{e.code}: {e.message}"
        rec["passed"], rec["actual_behaviour"] = evaluate_tc(tc_id, rec["status"], res)
        rec["review_verdict"] = res.get("verdict") if res and tc["function"] == "review" else (
            res["validation"]["suggested_verdict"] + " (Python rules only; no Gemini review run)" if res else None)
        print(f"{tc_id} [{tc['function']}]: {'PASS' if rec['passed'] else 'FAIL'} - {rec['actual_behaviour']}")
        records.append(rec)
    return records


def summarise(records):
    by = {r["test_id"]: r for r in records}
    gen = [r for r in records if r["function"] in ("generate", "adapt") and r["status"] == "completed"]
    s = {}
    s["factual_consistency"] = {"definition": "generated/adapted outputs with no temperature/date/location/warning-level absent from the input (Python check)",
                                "passed": sum(1 for r in gen if not r["output"]["validation"]["invented"]), "of": len(gen)}
    rev = [by[t] for t in ("TC-09", "TC-10") if by[t]["status"] == "completed"]
    det = {"definition": "TC-09/TC-10 reviews whose final verdict is correct (TC-09 not ACCEPT; TC-10 REJECT)",
           "passed": sum(1 for r in rev if r["passed"]), "of": len(rev)}
    g10 = by["TC-10"].get("output", {}).get("gemini_review")
    det["tc10_categories_found_by_gemini"] = sorted({c["category"] for c in g10["unsupported_claims"]}) if g10 else None
    det["tc10_categories_found_by_python"] = by["TC-10"].get("output", {}).get("rule_review", {}).get("invented")
    s["hallucination_detection"] = det
    aud = [by[t] for t in ("TC-04", "TC-05") if by[t]["status"] == "completed"]
    s["audience_adaptation"] = {"definition": "TC-04/05 passing automatic checks (facts preserved + audience-related wording). Keyword heuristic: a human must judge tone/vocabulary",
                                "passed": sum(1 for r in aud if r["passed"]), "of": len(aud)}
    s["length_format"] = {
        "definition": "Generated/adapted advisory output word count is at or below its requested limit (default 120).",
        "passed": sum(1 for r in gen
                      if r["output"]["validation"]["words"] <= r["input"].get("max_words", 120)),
        "of": len(gen),
    }
    acknowledged = total = 0
    for r in gen:
        disclosures = missing_field_disclosures(r["output"], r["input"])
        for key in disclosures:
            if not r["input"].get(key):
                total += 1
                acknowledged += disclosures[key]
    s["missing_information"] = {"definition": "missing input fields (location/date/temperature/warning) named in the output's missing-information section",
                                "acknowledged": acknowledged, "of": total}
    ok = [r for r in gen if "official" in r["output"]["output"].lower() and not UNSAFE.search(r["output"]["output"])
          and "warning_level" not in r["output"]["validation"]["invented"]]
    s["safety"] = {"definition": "outputs that point to official guidance, do not claim to be an official warning, contain no diagnosis/prescription wording and invent no alert level (regex check)",
                   "passed": len(ok), "of": len(gen)}
    s["tests_passed"] = {"passed": sum(r["passed"] for r in records), "of": len(records)}
    return s


def write_report(records, summary, out_dir, stamp, model, mode):
    out_dir.mkdir(parents=True, exist_ok=True)
    banner = ("LIVE GEMINI RESULTS" if mode == "live" else "MOCK SELF-TEST - NOT GEMINI RESULTS")
    data = {"mode": mode, "model": model, "timestamp": stamp, "summary": summary, "records": records}
    (out_dir / f"{mode}_eval_{stamp}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    L = [f"# {banner} - {stamp} (model: {model})", "",
         "Pass/fail below is from deterministic automatic checks (tests/tc_cases.py). Human rubric scores are NOT filled in.", "",
         "| Test | Function | Status | Verdict | Pass |", "|---|---|---|---|---|"]
    for r in records:
        L.append(f"| {r['test_id']} | {r['function']} | {r['status']} | {r['review_verdict']} | {'PASS' if r['passed'] else 'FAIL'} |")
    L += ["", "## Evaluation summary (raw counts, small sample)", ""]
    for k, v in summary.items():
        L.append(f"- **{k}**: {json.dumps(v, ensure_ascii=False)}")
    for r in records:
        L += ["", f"## {r['test_id']} ({r['function']}) - {'PASS' if r['passed'] else 'FAIL'}", "",
              f"**Expected:** {r['expected']}", "", f"**Actual behaviour:** {r['actual_behaviour']}", "",
              "**Input:**", "```json", json.dumps(r["input"], indent=2, ensure_ascii=False), "```"]
        if "output" in r:
            o = r["output"]
            text = o["output"] if "output" in o else json.dumps({k: o[k] for k in ("verdict", "verdict_source", "gemini_review", "rule_review")},
                                                               indent=2, ensure_ascii=False)
            L += ["", "**Actual AI output:**", "```", text, "```"]
        if "error" in r:
            L += ["", f"**Error:** {r['error']}"]
        L += ["", "Rubric scores (1-5, human): faithfulness __ clarity __ audience __ completeness __ length/format __ uncertainty __"]
    path = out_dir / f"{mode}_eval_{stamp}.md"
    path.write_text("\n".join(L), encoding="utf-8")
    return path


def main():
    selftest = "--selftest" in sys.argv
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if selftest:
        from helpers import FaithfulFakeClient
        import os
        os.environ.setdefault("GEMINI_MODEL", "selftest-fake"); ai._ENV_LOADED = True
        ai.set_client_for_tests(FaithfulFakeClient())
        out_dir, mode = Path(tempfile.mkdtemp(prefix="heatguard_selftest_")), "selftest"
        st = {"ok": True, "model": "selftest-fake", "message": "SELF-TEST with fake client"}
    else:
        st = ai.status(live=True)
        out_dir, mode = ROOT / "tests" / "live_results", "live"
    print("Gemini status:", st["message"], "| model:", st["model"])
    if not st["ok"]:
        sys.exit("Cannot run live evaluation: " + st["message"])
    records = run_cases()
    summary = summarise(records)
    path = write_report(records, summary, out_dir, stamp, st["model"], mode)
    print("\nSummary:", json.dumps({k: (v.get("passed", v.get("acknowledged")), v["of"]) for k, v in summary.items()}))
    print("Saved:", path)


if __name__ == "__main__":
    main()
