WORKWEAVE v0.12.1 — SIMPLIFIED OD CHART CONTROLS

Local-only cumulative update from v0.12.0. No new dependencies.
Current Structure and OD Redesign use labelled controls inside the left side of the chart frame, the central chart canvas and a resizable AI conversation on the right.
Always available: department, subdepartment when applicable, visible levels, role search and one zoom control (minus, plus, fit and percentage). Draft undo/redo when applicable.
Expandable: view settings (layout, colour, mouse-wheel mode, minimap, navigation guidance and existing current-structure reset/top-role actions); current-structure insights; download as PNG, JPG or PDF. Hide or reopen the entire panel using its arrow button. The chart + AI full-screen and hide AI actions remain in the workspace header. The original/proposed/compare toggle and Structural Impact remain above the redesign canvas. Impact is enabled only for a real structural change.
The original chart navigation implementation and export handlers are unchanged; actual touchpad hardware and live AI provider calls have not been retested. Browser checks used Chromium with a local backend bridge. Python regression: 134 tests passed (4 subtests passed). Chart, retention chart and advisory JavaScript checks passed.

Installation: stop the app, back up the existing folder and extract this ZIP into it, replacing application files. Keep .venv and backend/workweave.sqlite3. Run .venv\Scripts\python.exe Start_AI.py and refresh http://127.0.0.1:8000 using Ctrl+F5. See README_LOCAL_DEPLOYMENT.txt for fresh installs. No Firebase billing required. External AI charges may still apply.
