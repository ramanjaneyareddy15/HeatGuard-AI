# HeatGuard AI – Test Plan and Results

## Verification layers

| Layer | Command / evidence | What it verifies | Result (2 Dec 2026) |
|---|---|---|---|
| Mock-based unit/API tests | `python -m unittest discover -s tests -p "test_*.py" -v` | Prompt construction, response schemas, error mapping, deterministic rules, verdict combination, and HTTP behavior using fake Gemini clients | 87 discovered: 83 passed; 4 live tests skipped by default |
| Live Gemini integration tests | `RUN_LIVE_TESTS=1 python -m unittest discover -s tests -p "test_live_gemini.py" -v` | Connection, P1 generation, P2 student adaptation, and P3 review using the configured Gemini account | 4/4 passed |
| Full live test cases | `python tests/run_live_eval.py` | Original TC-01..TC-10 against real Gemini, plus automatic checks for facts, missing data, safety, audience context, and word limit | 10/10 passed; final artifacts below |
| Browser + live Gemini | Integrated browser session at local `backend.py` | Connection button, Generate, Adapt, Review, displayed output, selected audience, missing-field disclosure, and word-limit rendering | Passed; actual final review verdict ACCEPT |
| Packaged Playwright browser script | `python tests/browser_check.py` | UI wiring and loading/error states with fake Gemini | Not rerun: Playwright is not installed in this environment. This is separate from the live integrated-browser run above. |

## Final live run

- Model: `gemini-3.5-flash-lite`
- Result: 10 of 10 original test cases passed under deterministic criteria in `tests/tc_cases.py`.
- Evidence: `tests/live_results/live_eval_20261202T120102Z.json` (structured records and actual outputs) and `tests/live_results/live_eval_20261202T120102Z.md` (readable report).
- Four model-driven live tests separately passed. TC-07 was correctly rejected by input validation before any model request.
- The final browser run produced an 80-word generated advisory and a 98-word student adaptation (120-word limit); the Gemini + Python review returned ACCEPT.

Earlier live runs, including intermediate failures, remain in `tests/live_results/` as an honest record of iteration. The final run is the result to cite; earlier attempts must not be presented as the final result.

## Run locally

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
$env:RUN_LIVE_TESTS = "1"
python -m unittest discover -s tests -p "test_live_gemini.py" -v
python tests/run_live_eval.py
python tests/run_live_eval.py --selftest
```

`--selftest` uses a code-generated fake client, writes to a temporary directory, and is not Gemini evidence. The live test command makes real API requests. The live evaluation saves actual responses under `tests/live_results/`. A real configured key is loaded from the project-root `.env` or process environment; credentials are never included in output.

## Coverage

The test cases cover:

- TC-01–03: ordinary generation and preservation of supplied facts.
- TC-04–05: student and campus-administrator adaptations, audience context, and structured facts.
- TC-06: warning-level label versus an unsupported claim that the alert was issued.
- TC-07: empty forecast rejected before Gemini is called.
- TC-08: explicit disclosure of absent date, location, temperature, and warning level.
- TC-09: conflicting source forecasts reviewed without returning ACCEPT.
- TC-10: invented temperature/date/location/alert rejected; omitted source details considered.
- Validation of response JSON, timeouts, missing/invalid keys, model errors, rate limits, retries, and no mock fallback.

## Interpreting results and limitations

Mock-based tests prove HeatGuard code paths, not Gemini quality. The 10-case result is a small synthetic sample and is not a model accuracy, precision, recall, or F1 score. The Python checks are heuristics and may miss semantic inventions or raise false positives. A person must verify every output against the authoritative forecast and official local guidance.

Human rubric scores remain blank until a human evaluator scores the actual outputs in `tests/rubric.md`.
