# WorkWeave v0.25.0 — Integrated Redesign and Impact Engine

Use the existing Render Docker service and existing environment settings. Export HR data and preserve any required scenario/report records before redeployment; free Render storage is ephemeral. Extract this ZIP into the existing repository, replacing matching application files, commit and push. No new service is required. Keep API secrets in Render environment variables (WW_AI_PROVIDER, WW_AI_MODEL, WW_AI_KEY); never commit secrets.

## Release changes
- Verified impact evidence for pending and confirmed redesigns, including position additions/removals and functional reporting.
- Scenario fingerprints and revision-linked report generation; stale report generation/export is blocked after a scenario changes.
- Proposed-chart impact preview and confirmed scenario report integration.
- Prior v0.24.0 structural operations retained.

## Verification and limitations
Fresh packaging checks: 18 targeted Python tests (13 subtests) and four JavaScript test suites passed. Tests use simulated provider responses, not live credentials. The bundled backend/catalogue_results.csv records the prior local catalogue run: all 166 prompts submitted, 42 structural fixture pipelines tested, including 31 partial or assumption-based cases. This is not complete functional acceptance. Independent empty organisational entities, arbitrary entity nesting, occupied-position redeployment and payroll-constrained optimisation remain incomplete. Live provider and deployed Render behaviour require verification. Masking is best-effort pseudonymisation. The ZIP excludes the local database, caches and credentials.

Run the targeted checks from backend: python -m pytest -q test_v0250.py test_v0240.py test_pending_od.py test_focused_reports.py. Run each test_*.js with Node. The catalogue runner takes three arguments: backend directory, catalogue_prompts.md path, output CSV path.
