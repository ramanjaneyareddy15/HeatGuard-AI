# CHANGELOG – HeatGuard AI

## 2026-12-02 – Final live integration and evaluation
- Verified the configured `gemini-3.5-flash-lite` model with real connection, generation, adaptation, and review requests. The opt-in live test suite passed 4/4.
- Ran the original TC-01..TC-10 dataset against real Gemini. Final deterministic evaluation: 10/10 passed; JSON and Markdown outputs are stored in `tests/live_results/live_eval_20261202T120102Z.*`. Earlier live attempts, including failures, are retained.
- Ran the browser UI against the local backend and real Gemini: connection, generation, student adaptation, and output review worked; final review returned ACCEPT. Recorded measured output lengths and checks in `docs/evidence/browser/live_browser_check_20261202.json`.
- Fixed a location-rule false positive across section headings and audience headlines; now only flags supported location-preposition patterns.
- Added explicit missing-field normalization, authoritative structured-field prompt guidance, audience-specific adaptation context, warning-issuance safeguards, neutral draft headlines, and strict word-limit checks.
- Updated automated tests and evaluation criteria to check missing-field disclosure, audience context, structured fact preservation, omitted forecast facts, and the requested output length.
- Regenerated the final project and technical-report PDFs from the updated Markdown sources and prepared `HeatGuard_AI_Final_Submission.zip` with credentials, caches, and obsolete draft PDFs excluded.
- Render remains un-deployed; no public URL has been tested. Human rubric scores and academic team details remain for the project team.

## 2026-12-02 – Verification pass
- Browser verification in real Chromium (`tests/browser_check.py`, 31/31 checks; screenshots in `docs/evidence/browser/`). Fixed UI bug: editing the advisory text now clears the stale "Gemini output" tag, title and validation panel.
- `tests/run_live_eval.py` now records input, expected, actual output, actual behaviour, verdict and automatic PASS/FAIL for TC-01..TC-10 and computes five evaluation dimensions as raw counts; `--selftest` mode (fake client, stamped MOCK). Added `tests/test_eval_checks.py` (negative tests of the pass/fail criteria), `docs/EVALUATION.md`.
- 73 mock-based tests pass. **Still not run: live Gemini tests and live TC-01..TC-10 evaluation (no key/network in the build environment). Render not deployed.**

## 2026-12-02 – Gemini integration
- Added `ai_service.py`: google-genai client, `.env` loading, model from `GEMINI_MODEL`, timeouts, one retry on transient errors, error classification (missing key, auth, unsupported model, rate limit, timeout, empty / malformed response), key redaction, JSON response validation.
- Module 1 (advisory generation, prompt P1), Module 2 (audience adaptation, prompt P2) and Module 3 (output review, prompt P3) now call Gemini, with the V3 system instructions. The P1/P2/P3 sheets in `prompts/final/` are unchanged and are read at runtime.
- `heatguard.py`: new `rule_check()` – Python validation of temperatures, dates, locations, warning levels, structure, length, official-guidance pointer, missing-field disclosure and contradictory forecasts. Mock output kept for the legacy route only.
- `backend.py`: new `GET /api/ai/status`, `POST /api/ai/generate`, `/api/ai/adapt`, `/api/ai/review`, `GET /health`; consistent JSON errors with `error_code`; new "campus administrators" audience; optional `temperature` field. AI endpoints never fall back to mock output. Review verdict = stricter of Gemini and Python rules.
- `static/index.html`: connection status + test button, Generate AI Advisory, Adapt, Review (verdict badge, claims, corrections), copy buttons, loading and error states. Offline mock kept under a collapsed section and labelled.
- Added `.env.example`, 65 mock-based automated tests, opt-in live tests and `tests/run_live_eval.py`, `docs/AUDIT.md`, `docs/TESTING.md`, `docs/diagrams/architecture.mmd`.
- `render.yaml`: build command, `/health` check, environment variables (key not stored).
- Not done / unverified: live Gemini calls (no network or key in the build environment), live weather API (documented as future work), regenerated PDF reports (the `.pdf` drafts still describe the old mock prototype).

## 2026-11-26 – Milestone 2 preparation (draft)
- Added a structured prompts directory for V1, V2 and V3.
- Added three final prompt sheets: advisory generation, audience adaptation and output review.
- Prepared a 10-case synthetic test dataset, including edge and invalid cases.
- Transferred the nine qualitative run observations available in the conversation into the experiment log; numeric rubric scores intentionally left blank because they were not recorded.
- Added four Mermaid diagrams for the required design views.
- Added draft Milestone 2 report and supporting technical report.

## Milestone 1 baseline
- Offline Python starter, prompt templates, five synthetic sample cases, evaluation rubric and mock local web interface were present in the supplied ZIP.
