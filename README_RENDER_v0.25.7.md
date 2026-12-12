# WorkWeave v0.25.7 — Draft-first organisational redesign

Based on v0.25.6. Explicit structural instructions now route directly to the redesign preview workflow, without an initial advisory round or a demand for separate strategic rationale. This includes compound requests, new functions/units, changed reporting lines, transfers, role changes and incremental edits. Non-draft questions and protected workflows retain their respective routes. Existing data, occupied roles and unrelated branches should be retained; unspecified staffing decisions are provisional, not confirmed. Human review is required before applying a draft. Invalid graph changes are rejected.

A bounded repair attempt handles clarification-only responses to feasible draft instructions. The original chart stability and read-only View proposed chart behaviour are retained. Draft suggestions do not automatically implement changes, allocate real employees to vacancies or launch impact reports.

## Verification

- `backend/test_catalogue_draft_first.py`: 167 cases passed (the original 166 prompts and exact Sales prompt). 43 use operation-specific mocked structural responses; 124 are route/no-write cases. These are local tests, not 167 live AI calls. Results: `backend/catalogue_draft_first_results.csv`.
- 31 focused regression tests passed (`test_draft_first`, `test_v0250`, `test_v0221`, `test_scope_guardrails`, `test_pending_od`, `test_design_session`). JS syntax checks passed. The wider suite had one pre-existing failure in `test_advanced_od.AdvancedODTests.test_advice_context_and_scope`, reproduced on the unmodified v0.25.6 baseline; it expects an AI call for a query now handled locally.
- Live provider output quality and hosted Render deployment are not verified. The 124 route/no-write cases do not establish that every requested operation can be completed by a live model.

## Deploy

Back up/export HR data, replace files in the existing repository and commit/push. Keep the existing Render configuration and persistent database. After deployment, hard-refresh the browser (Ctrl+F5). No test database or credentials are included in the ZIP.
