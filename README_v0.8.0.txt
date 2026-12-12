WORKWEAVE v0.8.0 | ADVANCED RETENTION DIAGNOSIS CENTRE
=====================================================
Cumulative upgrade from v0.7.0. No new Python packages. Keep your current .venv and SQLite database. Stop the server (Ctrl+C), back up the whole project, then extract/copy these files over the existing WorkWeave directory. Do not overwrite the database (not included). Start with:
  .venv\Scripts\python.exe Start_AI.py
Open http://127.0.0.1:8000 and press Ctrl+F5. Sidebar should show V0.8.0.

OD STUDIO REMAINS SEPARATE
The existing design workspace, charts, draft revisions, approvals and connector settings are retained. Retention uses its own tabs, conversation and review records. The two modules share workforce data and the central agent. Existing OD retention context remains read-only.

DEMO (NO API NEEDED)
1. Open Retention Diagnosis Centre. If you have the fictional sample already loaded, historical example records are generated automatically for it. Otherwise use Organisation Data > Load fictional sample (replaces workspace; back up real data first). The sample historical workbook is also included in sample_data and can be downloaded in Organisation Data. It is fictional, not actual HR history.
2. Overview: review current retention, turnover, assessed leavers, alerts, coverage, retention bars, departure counts, concentration, turnover/headcount scatter, period line and bar charts, quarterly heatmap, separation composition and exit-reason/segment charts. Department and subdepartment controls apply to all views. Date filters apply to historical data only. Current snapshot has no supplied date. Select a parent department before selecting a subdepartment. Use a threshold appropriate to the reporting period; historical rates are not annualised.
3. Diagnosis: review observations, feedback, missing data and subdepartment reconciliation. Click Ask agent to investigate to populate the message composer. Simple supported questions are local. For a complex diagnosis, use your existing connector, explicitly consent and enable uploaded-data sharing in Agent settings if necessary. Only coded aggregate evidence is sent. No API key or external call is needed for the offline demo.
4. Ask for a diagnosis and recommended interventions. The latest AI analysis for the same evidence/filter combination can be included in a saved review. Create review & draft actions. Without AI, local flagged-unit investigation suggestions are used.
5. Interventions: select a review, edit the draft action, owner, review date, success measure and status. Add actions if desired. Confirm to save. Approved/in-progress/completed actions require all three fields. Reviews retain their evidence snapshot and revision audit; edits do not update the current HR master or OD scenarios.
6. Reports: select the saved review. Download standalone HTML (open in browser and Print / Save as PDF), editable Word document (text-based) or Excel evidence workbook (values and action records). No AI request is needed to export. Draft actions are distinguished from approved records.

DATA
Organisation Data remains the master-data workspace. Download HR master template (existing fictional employee master and current retention sheets, with optional blank history sheets) or fictional historical example. A full replacement workbook uses preview and explicit confirmation, replacing previous history. Importing a workbook without historical sheets removes previous history; existing saved review snapshots remain.
Retention History: period_start, period_end, department, sub_department (optional), opening_headcount, closing_headcount, leavers. Do not mix overlapping periods for the same unit. Missing/invalid headcounts or leavers yield no rate. Quarterly heatmaps require complete contiguous records with matching boundary headcounts. Parent and subdepartment totals are not added together.
Separations: employee_id (pseudonymous, duplicate-check only), department, sub_department, hire_date, separation_date, separation_type, separation_reason, employment_type, grade, location, feedback_theme. Do not enter personal names or identifiable notes. Employee IDs discarded after import. Standard separation types and reasons are listed in workbook Instructions. Unknown coded reasons mapped to Other / unknown. Historical event counts do not establish turnover rates for segments without matching denominators. Small groups and small categories are suppressed; free-text feedback not shared with external AI. Separate current feedback remains visible locally when appropriate.

LIMITATIONS
Retention = 100 minus turnover (leavers / average headcount * 100), a proxy, not true cohort retention. No predictive attrition or causal claims. Current snapshot is undated; history may not cover all departments. Sample history is illustrative 2025 data. Charts show selected evidence rather than forecasting. Retention action plans and source data are local; no enterprise authentication/hosting. Word report is textual; HTML includes charts and browser PDF printing. Excel evidence exports calculated values, not independently verified Excel formulas. Chat session is not persistent; saved reviews are. API connection and real browser interaction need user verification. Existing local-only security controls remain. Cloud API costs depend on provider; no automatic paid calls.

TESTS
From project root:
  cd backend
  ..\.venv\Scripts\python.exe -m unittest discover -q
94 backend tests passed in development, plus JavaScript syntax and Node chart tests (Node not needed to run app). Full browser and live provider tests were not run in this environment.
