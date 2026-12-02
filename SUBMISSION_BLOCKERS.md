# HeatGuard AI – Remaining Submission Checklist

## Completed technical work

- Gemini integration implemented and real model availability confirmed for `gemini-3.5-flash-lite`.
- P1 generation, P2 adaptation, and P3 review exercised with real Gemini.
- Original TC-01..TC-10 inputs were run against the live API. Final deterministic result: 10/10 passed; actual outputs are in `tests/live_results/`.
- Mock-based tests, opt-in live tests, local browser UI, API behavior, and final report documents were updated.
- Render configuration is prepared but the service was not deployed.

## Project-team actions still required

1. **Academic identity:** Fill Team ID, team name, batch, faculty guide, member names, and enrollment numbers in `report/Milestone_2_Report_DRAFT.md`.
2. **Contribution statement:** Record actual task ownership and evidence; agree percentages with all members and ensure they total 100%.
3. **Deadline approval:** The supplied deadline was 22 November 2026 at 11:59 PM. Confirm late-submission/extension approval with faculty before uploading.
4. **Prompt provenance:** V1 and V2 instruction files are documented as recovered working versions; compare them with the team's saved originals before describing them as exact exports.
5. **Human evaluation:** Score every final live output with the six criteria in `tests/rubric.md`; update `tests/experiment_log.csv` only after a human reviewer completes the scoring. Do not infer ratings from automated results.
6. **Links and media:** Add verified repository and prototype links. If a demonstration reel is required, record and upload the real demo, then verify access in a private browser window. No links or team details have been fabricated.
7. **Evidence screenshots:** If required by the course, capture genuine screenshots of distinct live Gemini runs and label the correct test IDs. Existing setup/fake-client screenshots are not live-model evidence.
8. **Render deployment:** Not done. Obtain the project owner's explicit approval first. Then connect the repository, configure `GEMINI_API_KEY` as a secret and `GEMINI_MODEL` in the Render dashboard, deploy, record the real public URL, and test `/health`, generation, adaptation, and review. Never place the API key in chat or source control.
9. **Final upload:** Check the institution's required form fields, file-size limits, filenames, and late-submission rules. The updated final PDFs and source archive are separate deliverables; older draft PDFs are retained as historical files.
