# HeatGuard AI – Technical Report

**Report date:** 2 December 2026  
**Project:** AI-Powered Heat Safety Advisory System  
**Status:** Gemini integration and local verification complete; Render deployment not performed.

## Overview

HeatGuard AI is a web application that drafts, adapts, and reviews heat-safety advisories from forecast information supplied by a user. It is designed to preserve supplied facts, identify absent details, separate forecast information from general precautions, and require human review. It does not retrieve live weather data; its sample cases are synthetic.

## Architecture

`static/index.html` provides the browser interface and sends JSON requests to the Python `backend.py` service. The backend validates input and invokes `ai_service.py`. That service loads the original P1 advisory-generation, P2 audience-adaptation, and P3 output-review prompt sheets with V3 system instructions, calls Gemini through Google's `google-genai` SDK, parses JSON, and validates response fields. It explicitly adds “Not provided” disclosures for absent structured fields and removes contradictory absence statements about fields that were supplied. `heatguard.py` applies deterministic checks for unsupported temperatures, dates, locations, warning claims, required sections, missing information, and requested word count.

P3 review includes the selected audience and authoritative structured fields. Its ACCEPT/REVISE/REJECT result is combined with the Python rule result by selecting the stricter verdict. Gemini errors are reported explicitly; generation/adaptation never silently substitutes mock output. The offline mock remains available only as a labelled comparison route.

## Gemini configuration and security

The API key is loaded server-side from `GEMINI_API_KEY`. Local development uses `python-dotenv` to load the project-root `.env`; deployment is intended to use Render environment variables. `GEMINI_MODEL` selects the model and defaults to `gemini-3.5-flash-lite`. Timeout, retry, authentication, rate-limit, unavailable-model, empty-response, and malformed-response handling are implemented.

The browser does not receive the API key. Error responses and status messages are designed not to expose it. `.env` is ignored and excluded from the final archive; `.env.example` contains placeholders only.

## Modules

- **P1 generation:** grounded four-section advisory with neutral draft headline, explicit missing-field disclosures, and a requested word limit.
- **P2 adaptation:** audience-specific wording and precautions for general public, students, campus administrators, campus staff, and community communication teams; structured source facts remain authoritative.
- **P3 review:** checks claims, omissions, contradictions, safety, and uncertainty; returns ACCEPT, REVISE, or REJECT and recommended corrections.

## Verification

The final live run used the actual Gemini model `gemini-3.5-flash-lite` on the ten preserved synthetic cases. The final deterministic results were 10/10 test cases passed: factual consistency 7/7, review/hallucination checks 2/2, audience adaptation 2/2, explicit missing-field disclosures 18/18, word-limit compliance 7/7, and safety heuristics 7/7. Raw inputs and actual model responses are preserved in `tests/live_results/live_eval_20261202T120102Z.json` and `.md`.

The mock-based unit/API suite discovered 87 tests: 83 passed and four opt-in live tests were skipped by default. The separate real-Gemini integration suite passed 4/4. The browser UI was also exercised against the local backend with actual Gemini responses: connection, generation, student adaptation, and review worked; the observed 80-word generation and 98-word adaptation stayed under the 120-word limit, and the final UI review verdict was ACCEPT.

These are engineering checks on one small synthetic set, not model accuracy or human evaluation scores. The rubric remains blank for human scoring.

## Limitations and responsible use

The Python checks are heuristic, Gemini responses can vary, and ten synthetic cases cannot establish performance in real-world public-health settings. No live forecast ingestion, provenance checking, or production monitoring is implemented. Outputs must be verified by a person against an authoritative forecast and official local guidance before publication.

The app is configured for Render, but it has not been deployed and no public URL has been tested. Academic identity, contribution, and human scoring information must be supplied by the team.
