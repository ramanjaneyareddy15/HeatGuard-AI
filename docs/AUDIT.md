# HeatGuard AI – Pre-integration audit

Audit of `HeatGuard_AI_Gemini_Integration.zip` before any code was changed.

## Already implemented
- `backend.py`: stdlib `http.server` app. `GET /api/cases`, `POST /api/generate`, `POST /api/review`, serves `static/index.html`.
- `heatguard.py`: loads synthetic cases and the *baseline* / *structured* prompt templates, fills them, and builds a **rule-based mock advisory**.
- `backend.review_output()`: rule-based checks (numbers not in input, four sections present, word limit, "official" pointer, missing-field disclosure).
- `static/index.html`: single-page UI (case picker, form, Generate, review box). Branded "HeatGuard AI", light/dark theme.
- Prompts: `prompts/v1..v3` (V3 = system instructions), `prompts/final/P1,P2,P3` prompt sheets, baseline/structured templates.
- Test assets: 10 synthetic cases TC-01..TC-10 (`test-data/`), rubric and experiment log (`tests/`).
- Docs: README, CHANGELOG, DEPLOY_ON_RENDER, SUBMISSION_BLOCKERS, reports, Mermaid diagrams.

## Mock / rule-based today
- Advisory generation: 100 % Python template (`heatguard.mock_output`). **No Gemini call anywhere.**
- Audience adaptation: no endpoint at all (audience only swaps a canned precaution list).
- Output review: Python regex rules only; no semantic review.
- `requirements.txt` lists `google-genai` and `python-dotenv` but neither is used.

## Missing
- Gemini client / service layer, `.env` loading, `.env.example`.
- Audience-adaptation endpoint and UI; Gemini-based review; structured verdict.
- Dates / locations / warning-level checks in the rule validator; temperature field.
- AI status endpoint; automated tests (none exist as code – TC-01..TC-10 are documents only and are marked NOT EXECUTED).
- Render: empty `buildCommand`, no env-var declarations, health check on `/`.
- Docs still say "mock, not connected to Gemini".

## To modify
`backend.py`, `heatguard.py`, `static/index.html`, `requirements.txt`, `render.yaml`, `.gitignore`, README, CHANGELOG, DEPLOY_ON_RENDER, technical report, test-data execution matrix.

## To create
`ai_service.py`, `.env.example`, `tests/test_*.py` (unit + API tests with a fake Gemini client, plus opt-in live tests), `tests/run_live_eval.py`, `docs/TESTING.md`, `docs/diagrams/architecture.mmd`.

## Environment limits found while auditing
The build sandbox has no internet, no `google-genai` package and no `GEMINI_API_KEY`. Live Gemini calls therefore cannot be executed here; they must be run on the owner's machine (see TESTING.md).
