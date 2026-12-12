WORKWEAVE v0.6.0 — Flexible organisation design and master register

This cumulative update supersedes v0.5.5. No extra packages or paid software are required.
1. Stop the local server (Ctrl+C). Back up the existing WorkWeave folder, including database.
2. Extract the ZIP and copy its contents into the existing WorkWeave directory. Replace matching source files; preserve .venv and backend/workweave.sqlite3.
3. In Command Prompt, inside WorkWeave: .venv\Scripts\python.exe Start_AI.py
4. Open http://127.0.0.1:8000 and press Ctrl+F5. Confirm version 0.6.0.
5. Re-enter API keys if required (held in memory only). Test and activate the connector.

OD Studio: use the unified Ask WorkWeave assistant. Ask a basic question (local), request analysis (AI), or request a redesigned structure (AI). For ambiguous phrasing select Draft redesign from Request type. Examples: create a Data and Analytics function; centralise support functions; redesign to support international expansion; consolidate reporting layers. The model receives locally calculated structural metrics and role-level reporting data; AI proposals require current-state findings, design criteria and reasons for each changed or added role. The app validates structural changes and calculates all metrics locally. Occupied positions are preserved; new positions are vacant. No automatic restructuring, employment decisions or cost modelling. Imported-data AI requires opt-in and explicit consent; aliases do not guarantee anonymity.

Open the Redesign tab to review the saved draft, top-down charts, metrics and expandable changes. Edit the proposal if needed (manually edited changes require rationale review). Accept and record an action, owner and review date; then download the final report as standalone HTML. Open in a browser and use Print / Save as PDF. It contains three full SVG chart views, criteria, rationale, implementation requirements, risks and the decision. Very wide charts may need zoom or separate PNG/PDF chart exports for print readability. A new AI request creates a separate scenario from the current workspace, not a conversational revision of a previous draft.

Organisation Data: the single HR master register has searchable, paginated inline assignment editing. Edit cells, click Review staged edits, review the exact differences, check the approval box and confirm. Up to 100 edited records per preview. IDs and occupancy are read-only in inline editing; use an authorised updated workbook for roster changes. Workbook imports are snapshot replacements, not merges. AI-assisted data changes also require explicit confirmation. Staged edits are not committed by navigating away.

Verification: 73 backend tests; Node chart and report markup tests; JavaScript syntax checks. Chromium local navigation blocked by administrator policy in the development environment. Live API calls and complete browser interactions remain to be tested on the user's computer. No external API was called during development. Retention actions/review brief and independent Excel reconciliation remain pending.
