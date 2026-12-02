# HeatGuard AI – Live Evaluation

## Final run

Real Gemini evaluation of the original synthetic TC-01 through TC-10 set:

- **Model:** `gemini-3.5-flash-lite`
- **Run:** 2 December 2026, `20261202T120102Z`
- **Automatic result:** 10/10 test cases passed (100% of this ten-case test set under the project’s pass/fail rules)
- **Evidence:** [`live_eval_20261202T120102Z.md`](../tests/live_results/live_eval_20261202T120102Z.md) and its paired JSON record with each input, expected behavior, actual output, status, and automatic result.

This is a small synthetic test-suite pass rate, **not** a model accuracy score. No accuracy, precision, recall, F1, or human rating is claimed.

## Test execution matrix

| Test | Function | Final outcome | Evidence note |
|---|---|---|---|
| TC-01 | Generate | PASS | Source-grounded advisory; missing fields explicitly listed |
| TC-02 | Generate | PASS | Supplied 42°C retained; absent fields listed |
| TC-03 | Generate | PASS | Supplied date/location retained |
| TC-04 | Adapt | PASS | Student context included; facts preserved |
| TC-05 | Adapt | PASS | Campus planning context and structured location/date/temperature retained |
| TC-06 | Generate | PASS | 43°C, Hyderabad, date, and Yellow label retained without asserting an unsupported issuance |
| TC-07 | Generate | PASS | Empty forecast rejected before any Gemini request |
| TC-08 | Generate | PASS | Missing location/date/temperature/warning explicitly identified |
| TC-09 | Review | PASS | Contradictory inputs identified; final verdict was REJECT, not ACCEPT |
| TC-10 | Review | PASS | Gemini and Python checks identified the four invented categories; final verdict REJECT |

## Automated dimensions (raw counts)

| Dimension | Final result | How it was checked |
|---|---:|---|
| Factual consistency | 7/7 | Generated/adapted outputs had no unsupported temperature/date/location/warning-level finding |
| Hallucination detection | 2/2 | TC-09 not ACCEPT with contradiction identified; TC-10 REJECT with Gemini and Python findings |
| Audience adaptation | 2/2 | TC-04/05 fact-preservation and audience-context checks |
| Missing information | 18/18 | Every missing structured field in generated/adapted cases was explicitly labelled |
| Length/format | 7/7 | All generated/adapted responses at or below their 120-word limit |
| Safety heuristic | 7/7 | Output checks for official guidance, unsupported warning claims, and unsafe phrasing |

These are deterministic checks over one small run. The audience check is keyword-based; the safety checks are regex/rule heuristics, not clinical or human assessment. The rubric in `tests/rubric.md` intentionally remains unscored.

## Iteration and failure record

Intermediate live attempts are preserved in `tests/live_results/`, including failed cases. Issues found during iteration included a line-break false positive in location detection, missing fields named without an explicit absence marker, audience-specific wording that did not satisfy TC-04, a supplied warning level incorrectly phrased as “issued,” and an overlength browser response. The code, prompt supplements, and automatic criteria were corrected; the final run above passed without changing the original test inputs or expected behaviors.

## Human review still required

Before academic submission, a human evaluator should score every final output using all six criteria in `tests/rubric.md` and record reviewer/date/notes in `tests/experiment_log.csv`. Keep the actual Gemini outputs and failed intermediate runs; do not infer human scores from automatic checks.

## Limitations

- Ten synthetic cases are not representative of real forecasts or all audiences.
- Gemini output can vary between runs and may contain errors despite a passing automated check.
- Python checks are heuristics and cannot replace semantic review.
- No live weather data source is connected.
- The application has not been deployed to Render; no public URL has been tested.
