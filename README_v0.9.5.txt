WORKWEAVE v0.9.5 — CONVERSATIONAL OD CANVAS AND MASKED RETRIEVAL

Install
1. Stop the existing local server (Ctrl+C). Back up your WorkWeave folder.
2. Extract this cumulative update into the existing project folder and replace matching files.
3. Keep backend/workweave.sqlite3 and .venv. Neither is included in this ZIP. Existing settings, HR records, scenarios, and conversations are retained. No new libraries are required if v0.9.1 reporting dependencies are installed.
4. Run .venv\Scripts\python.exe Start_AI.py and open http://127.0.0.1:8000. Press Ctrl+F5. Confirm V0.9.5 on the sidebar and terminal.

CONNECTOR CHECK
Keys are process-memory only, so re-add the connector after restarting. Add connector -> Find available models -> Save model -> Test connection -> Use connector. With the connector active, click Test agent response. This sends a short general HR advisory request (no uploaded HR records or saved business context). It uses one provider request and may incur charges. An HTTP 401 is an authentication failure, not a JSON parser failure. Recheck your active API key at the provider; do not share it in a chat. A token-limit, safety, empty-text or format error is separately reported. Select a compatible text model. No automatic retry or switching. AI features remain visible when disconnected; basic queries and greetings work locally. Active connector status is not proof of successful advisory generation until tested.

OD STUDIO — WALKTHROUGH
Open OD Studio -> Full screen · chart + AI. You can stay in this focus mode while the chart changes. Click Exit chart + AI or press Esc to exit. The focused canvas shows the current chart or the proposed chart rather than every analytical panel. Return to the standard workspace for diagnostics, review, approval and exports.
Ask: Where can I add a Centre of Excellence in my organisation?
The agent retrieves relevant role relationships, business context and HR guidance and gives advice. An exploratory answer offers Apply to chart. No draft is generated yet.
Reply Yes (or click Apply to chart). The agent uses the saved recommendation and current data, generates a structured patch, validates it, and displays the draft chart. The original remains untouched.
Continue: Move the new Centre of Excellence under the COO. If a role does not exist, clarify the intended manager or create an authorised vacant position in the draft. Direct revision requests use the same draft, while exploratory follow-ups provide advice and ask before applying.
Ask Why? or Tell me more. Recent questions and up to three recent assistant responses can be included as masked context. Clear history inclusion to omit these excerpts. Saved drafts retain revision history and undo/redo. Use Redesign's management decision controls for final acceptance; even acceptance does not overwrite the live HR register.

PRIVACY AND RETRIEVAL
Both OD and Retention Diagnosis Centre use governed local retrieval and a real external model for complex reasoning. Uploaded organisational data requires authorisation under Agent settings. Known direct identifiers in allowed context are replaced with request-local tokens; real uploaded position references are aliased. The mapping stays local in memory and exact known position references are resolved before validating a draft. Synthetic position IDs in the built-in fictional sample are already pseudonymous and kept for compatibility. Employee names/IDs in advisory responses can be restored locally in OD/general views when the model echoes a known token; retention does not resolve private employee identities. Raw employee fields and raw exit text are excluded from structured external evidence. Known email/phone patterns are redacted; unknown or novel PII, indirect identification via job title/department, and sensitive free text cannot be guaranteed to be detected. Treat pseudonymised data as confidential. Do not include secrets, national IDs, payroll or unnecessary private data. No external embedding service is used.

RETENTION
Ask about a department or use the filters. The agent retrieves publishable aggregate retention, historical trends, separation composition, approved business context, local HR guidance and recent masked conversation context. The AI generates business-aligned advice. Narrative-only replies are displayed as advisory text but do not create structured intervention actions. Save structured strategies into a diagnostic review and approve interventions separately.

QA
131 Python backend tests passed in the development runtime, including four new end-to-end workflow/provider/masking tests. Three old assertions were updated to reflect the intentional change from immediate redesign to advice first, reversible masking instead of rejecting known names, and narrative-only retention advice. Both JavaScript chart tests and syntax checks passed. Providers were simulated: real authentication and generation must be tested on your computer. A live local HTTP server was reachable; the browser test was blocked by Chromium's administrator policy, so full screen, click-to-apply, and conversation interaction require acceptance testing on Windows. No public deployment or comprehensive privacy/security certification is claimed. Capstone materials remain separate.
