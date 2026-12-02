# HeatGuard AI – Final Project Report

**Project:** HeatGuard AI – AI-Powered Heat Safety Advisory System  
**Problem pool:** G15 – Heat-Wave Public-Health Advisory Generator  
**Report date:** 2 December 2026  
**Submission status:** Technical integration and test evidence complete; academic and deployment details remain for the project team.

> This report supersedes the earlier draft implementation description. Do not treat the older `Milestone_2_Report_DRAFT.pdf` as the final report; the updated final PDF is `HeatGuard_AI_Final_Report.pdf`.

## 1. Academic details to complete

- Team ID and team name: **[TO BE COMPLETED BY TEAM]**
- Batch and faculty guide: **[TO BE COMPLETED BY TEAM]**
- Member names and enrollment numbers: **[TO BE COMPLETED BY TEAM]**
- Contributions and percentages: **[TO BE AGREED BY TEAM; total must be 100%]**
- Repository, prototype, and demonstration links: **[ADD VERIFIED LINKS]**

No names, contributions, faculty information, links, or human evaluation scores have been invented.

## 2. Objective and scope

HeatGuard AI helps a user turn supplied heat-forecast information into a concise, audience-appropriate public-health draft. It aims to preserve source facts, make absent or uncertain details explicit, provide general heat-safety precautions, and support a separate review of generated text.

Generated output is not an official warning or medical advice. A person must verify the source and follow official local weather and public-health guidance. The current application accepts user-supplied forecasts; it does not fetch live weather data.

## 3. System architecture

The browser UI in `static/index.html` sends JSON to `backend.py`. The backend validates requests and calls `ai_service.py`, which loads P1/P2/P3 and V3 instructions, sends requests through Google's `google-genai` SDK, validates JSON responses, and makes absent structured fields explicit. Python checks in `heatguard.py` inspect factual details, structure, missing information, and length. For review requests, the final verdict is the stricter of Gemini's verdict and the Python rule result.

The Gemini key is read from the project-root `.env` for local development or from the deployment environment. It is not sent to frontend JavaScript or returned in API output. `.env` is ignored; `.env.example` contains placeholders.

## 4. AI modules

1. **P1 – Advisory generation:** Uses the supplied forecast and structured fields to create a four-section draft. It must not invent facts, must explicitly disclose fields marked “Not provided,” use a neutral draft headline, and respect the requested word limit.
2. **P2 – Audience adaptation:** Adapts the supplied advisory for the selected audience while keeping the forecast facts intact. Supported audiences include the general public, students, campus administrators, campus staff, and community communication teams.
3. **P3 – Output review:** Returns ACCEPT, REVISE, or REJECT and identifies unsupported claims, contradictions, omissions, uncertainty, unsafe wording, and suggested corrections. Python validation cannot be overridden by a more lenient Gemini verdict.

The original P1/P2/P3 prompt sheets and V1/V2/V3 instruction files are preserved. Supplementary runtime instructions clarify authoritative structured fields, explicit missing-field wording, audience context, warning-level versus issuance claims, neutral headlines, and total word limits.

## 5. Technologies

- Python 3; standard-library `http.server` backend
- Google Gemini API using `google-genai`
- `python-dotenv` for local `.env` loading
- HTML, CSS, and JavaScript frontend
- Python `unittest` for mock-based, API, and opt-in live tests
- Render Blueprint configuration (`render.yaml`); deployment not yet performed

## 6. Testing methodology and results

The original synthetic TC-01..TC-10 test inputs and expected behaviors were retained. The final live evaluation used `gemini-3.5-flash-lite` on 2 December 2026. **All 10 cases passed the project's deterministic criteria in the final run.** The exact actual Gemini outputs, expected behaviors, review verdicts, and results are in:

- `tests/live_results/live_eval_20261202T120102Z.json`
- `tests/live_results/live_eval_20261202T120102Z.md`

Final raw-count checks: factual consistency 7/7; contradiction/hallucination review 2/2; audience adaptation 2/2; missing-field disclosure 18/18; length limit 7/7; safety heuristic 7/7. These are counts on one small synthetic set, not accuracy or human scores.

The default automated suite discovered 87 tests: 83 mock-based tests passed and 4 opt-in live tests were skipped. Those live tests were separately run against Gemini and passed 4/4. The evaluation runner's fake-client self-test also passed 10/10; it is explicitly marked as a self-test and is not included as Gemini evidence.

The local browser UI was tested with live Gemini for connection status, generation, student adaptation, and review. The final browser run generated an 80-word advisory and a 98-word adaptation under a 120-word limit; the combined review verdict was ACCEPT. The measured checks are in `docs/evidence/browser/live_browser_check_20261202.json`.

No numeric human rubric scores are reported. The report's raw responses and all interim live runs (including failures) remain preserved under `tests/live_results/`.

## 7. Iteration findings

Live runs surfaced and led to fixes for a line-break false positive in location detection, missing fields that were named but not explicitly labelled absent, an adaptation that lacked the TC-04 student context, a warning-level label incorrectly described as an issued alert, an audience phrase misread as a location, and a response exceeding its requested word limit. Test criteria were strengthened to detect these cases; the original TC inputs and expected behaviors were not weakened.

## 8. Limitations and future work

- The test set contains ten synthetic cases and does not represent every climate, location, language, audience, or forecast format.
- Gemini output can vary; automated checks are not a guarantee of factual correctness.
- Rule-based checks are heuristic and may produce false positives or miss paraphrased claims.
- No live weather data source, location lookup, or forecast provenance integration is implemented.
- Human rubric scoring, broader multilingual evaluation, accessibility testing, and production monitoring remain future work.

## 9. Deployment status

`render.yaml` specifies the Python service, `python backend.py` start command, `/health` check, model, and secret-key setting. The app has **not** been deployed to Render, and no public URL has been tested. Deployment requires the project owner to authorize it, connect a repository, set `GEMINI_API_KEY` as a secret in the Render dashboard, and then test all three modules at the actual URL. Never share the key in chat or commit it.

## 10. Human and administrative completion checklist

- Complete the academic details in Section 1 and obtain agreement on contributions.
- Verify reconstructed V1/V2 prompt wording against the team's original saved prompts.
- Have a human reviewer score each final live output with `tests/rubric.md`; keep scores blank until that work is actually done.
- Add verified repository/prototype/video links and any required genuine screenshots of live runs.
- Confirm late-submission permission and faculty requirements.
- If deployment is approved, follow `DEPLOY_ON_RENDER.md` and record the real public URL and test evidence.
