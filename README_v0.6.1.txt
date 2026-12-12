WORKWEAVE v0.6.1 — Advanced OD Studio
Cumulative update from v0.6.0; preserves your existing SQLite database and .venv.

INSTALL
1. Stop WorkWeave using Ctrl+C in the server Command Prompt.
2. Back up the WorkWeave project directory. Extract this ZIP, then copy its contents (backend, sample_data, launcher and requirements) into the existing project folder. Replace matching files. Keep .venv and backend/workweave.sqlite3. The ZIP does not contain a database or API key.
3. From the existing project directory run:
   .venv\Scripts\python.exe Start_AI.py
4. Open http://127.0.0.1:8000 and Ctrl+F5. Sidebar: V0.6.1.

WHAT'S NEW
- OD Studio tabs: Current structure, Diagnostics & strategy, Redesign & scenarios.
- One chat transcript shared between the OD tabs. Chat UI also used in Retention and standalone Ask WorkWeave. Session-only transcript, no disk persistence. New chat clears it; reload clears it. Recent user questions (up to six, same scope/settings) can be shared with external advisory requests only with explicit consent; turn off checkbox if not wanted. Local questions still use deterministic calculation. Prior assistant answers are not sent, and redesign requests create independent baseline scenarios, not conversational revisions.
- Diagnostics: filters for department/subdepartment; actual full-manager spans, absolute hierarchy levels, median/max/mean span, manager share, narrow/wide bands, single-report managers, cross-department reporting, department review indicators, documented priorities, business context and evidence gaps. Documentation coverage is NOT a strategic alignment score. No inferred cost or performance claims.
- New scenarios snapshot the saved business context. Existing scenarios have no recorded strategy context unless already present. Current/proposed impact includes layer and span distributions, management share, changed spans/reporting lines/levels, new/resolved flags, vacant positions, priority coverage and affected departments. Report export includes these measures and original design criteria and rationale. Accepting a scenario never writes to the live employee master.
- The same agent and connector consent policies remain in force. Uploaded workbooks must be pseudonymous and authorised for sharing. For uploaded data, free-text per-role business priorities are omitted from cloud redesign; explicitly authorised business context in Agent settings can provide strategy guidance. No API calls for diagnostics or reports.

ACCEPTANCE TESTS ON YOUR PC
1. Load fictional sample only if safe to replace the current workspace. Open OD Studio, ask 'How many people work in Marketing?' Expect 18 and no API usage.
2. Open Diagnostics & strategy. Select Marketing; 18 occupied positions. Check that chat history remains visible across tabs. Change department/subdepartment, inspect charts and priority documentation. Use Agent settings to enter strategic context (no personal data).
3. Open Redesign & scenarios; click Guided sample (free), inspect the before/after chart, advanced impact, risks and implementation details. Accept only when satisfied; record action/owner/review date and download report. Open HTML then Print/Save as PDF. No API calls.
4. With active verified Claude or Gemini connector, ask 'Analyse our organisation and propose a new structure to support international expansion.' Confirm API usage only if desired. Check draft, evidence, criteria and rationale; verify current data unchanged. Use Draft redesign selector if automatic intent is ambiguous.
5. Test an unrelated question, New chat, and optional advisory follow-up. Check retention chat and existing connector features.

VALIDATION
79 Python backend unit/integration tests passed, including six new tests. Node chart tests and syntax check passed. Chromium local navigation blocked by administrator restrictions, so interactive browser testing and live API authentication remain unverified. No extra libraries or paid services required. No live provider calls made.
