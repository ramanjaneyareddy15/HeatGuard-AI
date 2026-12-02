# HeatGuard AI – AI-Powered Heat Safety Advisory System

HeatGuard AI drafts, adapts, and reviews heat-safety advisories using only forecast information supplied by a user. Outputs are drafts for human review, not official warnings or medical advice. The app does not fetch live weather data.

## Current verification status

- Gemini API integration is implemented using Google's `google-genai` SDK.
- Live connection and all three modules were verified on 2 December 2026 using `gemini-3.5-flash-lite`.
- The final live evaluation passed TC-01 through TC-10 (10/10 under deterministic project checks). Raw responses and evaluation details are in `tests/live_results/`.
- The default automated suite reports 83 passing mock-based tests and 4 opt-in live tests skipped. Those 4 live tests separately passed with the configured local key.
- The browser UI was exercised with live Gemini for generation, student adaptation, and review. Render deployment has not been performed.

## Features

1. **Advisory generation (P1)** – generates a four-section, fact-grounded draft and explicitly labels missing structured fields.
2. **Audience adaptation (P2)** – adapts language and precautions for the general public, students, campus administrators, campus staff, and community communication teams without changing supplied facts.
3. **Output review (P3)** – checks unsupported claims, omissions, uncertainty, contradictions, and safety; returns ACCEPT, REVISE, or REJECT. The final verdict is the stricter of Gemini's review and Python rules.

AI endpoints never fall back to mock output. The original offline mock remains available only as a clearly labelled comparison feature.

## Run locally (PowerShell)

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
python backend.py
```

In `.env`, set `GEMINI_API_KEY` to your own key and optionally set `GEMINI_MODEL` (default: `gemini-3.5-flash-lite`). Keep `.env` local; it is ignored by Git. Never paste the key into chat or put it in frontend code. Open `http://127.0.0.1:8000` and use **Test connection**.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/ai/status[?live=1]` | Configuration status / live model check |
| POST | `/api/ai/generate` | Module 1: P1 advisory generation |
| POST | `/api/ai/adapt` | Module 2: P2 audience adaptation |
| POST | `/api/ai/review` | Module 3: P3 review plus Python checks |
| GET | `/health`, `/api/cases` | Health check and synthetic sample cases |
| POST | `/api/generate`, `/api/review` | Legacy offline mock / rule-only review |

Common input fields: `forecast_text` (required), `location`, `period`, `temperature`, `warning_level`, `audience`, `language`, and `max_words` (20–500). API errors are explicit JSON responses and do not contain credentials.

## Tests and genuine evaluation

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
$env:RUN_LIVE_TESTS = "1"
python -m unittest discover -s tests -p "test_live_gemini.py" -v
python tests/run_live_eval.py
```

The first command uses fake Gemini responses for unit/API tests; the live tests and evaluation make real API requests. TC-07 is expected to be rejected before an AI call. Human rubric scores are intentionally blank; see `tests/rubric.md`. Detailed methodology and results: `docs/TESTING.md` and `docs/EVALUATION.md`.

## Deployment

`render.yaml` is prepared for Render, but the service has **not** been deployed or verified at a public URL. See `DEPLOY_ON_RENDER.md`; set `GEMINI_API_KEY` as a secret in the Render dashboard and do not add it to the repository.

## Project structure

- `backend.py`, `ai_service.py`, `heatguard.py` – HTTP API, Gemini service, and deterministic checks
- `static/` – browser UI
- `prompts/` – original prompt templates, P1/P2/P3 sheets, and V1/V2/V3 instructions
- `data/`, `test-data/`, `tests/` – synthetic examples, original cases, automated tests, and live results
- `docs/`, `report/`, `supporting-document/` – diagrams, evidence, and project reports

## Final submission notes

The final report and technical report PDFs are supplied alongside their Markdown sources. `HeatGuard_AI_Final_Submission.zip` is the source-and-evidence archive; it excludes `.env`, caches, and obsolete draft PDFs. Team/member/faculty details, human rubric scores, public repository/prototype links, and deployment evidence must be completed by the project team; none have been invented.
