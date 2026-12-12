WORKWEAVE v0.7.0 — AGENTIC OD WORKSPACE
Cumulative upgrade from v0.6.1. No extra packages, no new database dependency.

WINDOWS INSTALLATION
1. Stop WorkWeave (Ctrl+C). Back up your existing entire WorkWeave directory.
2. Extract the ZIP and copy its contents into the existing directory, replacing matching files. Keep .venv and backend/workweave.sqlite3. The ZIP does not contain a live database or keys.
3. Open CMD in WorkWeave and run:
   .venv\Scripts\python.exe Start_AI.py
4. Open http://127.0.0.1:8000 and press Ctrl+F5. Sidebar shows V0.7.0.
5. AI connectors are memory-only; re-enter the key after restarting. Claude may charge; Gemini is free only on eligible projects/models within quota.

OFFLINE ACCEPTANCE TEST
- Load fictional sample only if you are comfortable replacing the current workspace.
- OD Studio: verify the right-hand assistant, width slider, hide/show and full screen. On narrow displays the panel stacks.
- Structure: choose Management span, Department, Hierarchy level, Vacancies or Department retention. Use Minimap, role search, pan, wheel zoom and right-click inspector. Retention is a historical department-level proxy, not a role-level measurement; small/invalid groups are not shown in the overlay.
- Ask 'How many people work in Marketing?' Expected 18 from the sample, no API usage.
- Redesign: use Guided sample (free). Verify the current and proposed charts, revision 1, change cards, metrics and original workspace preservation.
- Select a proposed role, use Move under in the inspector or enable Drag roles to new manager. Confirm the draft change. If necessary enable Show full proposed organisation. Invalid moves (cycles, missing managers or moving the top role) are rejected.
- Accept role changes or revert all changes for a role using its change card. Dependencies can prevent reverting a new role that still has reports. Review flags reset after structural edits. Undo/redo restores a saved draft state (up to 20 undo snapshots); revision numbers always increase.
- Accept a final draft and download its standalone HTML report. Open and use Print / Save as PDF. Chart image/PDF exports are retained. No API needed for reports.

LIVE AI ACCEPTANCE TEST (OPTIONAL; MAY CONSUME CREDITS)
- Connect an eligible model. Use fictional data initially. Uploaded-data AI requires authorised opt-in and pseudonymous titles/unit labels. Never paste personal data or secrets into prompts.
- Open OD Studio, use Design principles to specify constraints, ask for a new design. Confirm external AI usage. Review the validated scenario.
- In the same Redesign tab choose 'Revise active draft' (or automatic for supported follow-up verbs) and ask 'Keep Finance unchanged and revise the Marketing reporting structure.' This modifies the active draft, preserves original baseline and saves revision history. The agent receives the current proposed roles and recent redesign instructions, not unlimited conversational memory. Prior findings need re-review after edits. General advice still uses current workspace evidence.
- Use 'New redesign' to explicitly start an independent scenario. Basic questions remain local first.

IMPLEMENTATION LIMITS
- 85 Python backend tests pass (including 6 new revision tests). Node syntax, chart, navigation, report and overlay tests pass. Live browser smoke test blocked by Chromium administrator policy; real pointer interactions, fullscreen and live provider authentication remain to be verified on your computer.
- Manual / AI redesign changes preserve occupied positions; new positions are vacant. No cost modelling or employee dismissal decisions. Approval never updates the employee master automatically.
- Individual review is at role level, not field level; reverting is subject to dependency validation. Chart editing supports reparenting individual positions, not multi-select drag. Shared zoom selector and optional matching-role navigation; continuous synchronized pan is not implemented. Minimap is a click-to-navigate overview, not a live viewport rectangle.
- Chat transcripts remain browser-session-only, while scenario revisions and design principles are stored in SQLite. Revision snapshots are bounded. Direct Word/Excel/PDF management report generation and persistent conversation library remain future work. Existing HTML report includes revision trail and design principles and can be printed to PDF.
- Custom principles are advisory prompt constraints, not guaranteed hard policy enforcement; mandatory structural rules remain enforced in code. No paid software or API calls used during development.
