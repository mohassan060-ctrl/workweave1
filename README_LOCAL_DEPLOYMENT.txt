WORKWEAVE v0.15.0 — LOCAL DEPLOYMENT PACKAGE

This local-only release builds on v0.11.0 and retains the previous application features. Cloud scripts, dependencies, authentication and Firestore adapter are excluded. The strict local host/origin checks are retained. No Firebase billing or account is needed. External AI provider charges may apply separately. Use fictional HR data for the capstone.

Existing Windows installation:
1. Stop WorkWeave with Ctrl+C in its running terminal.
2. Back up the entire existing WorkWeave folder, including backend\workweave.sqlite3.
3. Extract this ZIP's contents directly into your existing WorkWeave folder, replacing matching application files. Keep .venv and backend\workweave.sqlite3. The ZIP contains neither, and does not delete existing files.
4. In Windows Command Prompt, run:
   cd /d "C:\Users\LENOVO\Desktop\IBA\Gen AI\Part 2\WorkWeave"
   .venv\Scripts\python.exe Start_AI.py
5. Open http://127.0.0.1:8000 and press Ctrl+F5. Reconnect the Claude or Gemini connector if needed; keys are process-memory only.

Fresh installation (Python 3.12 recommended):
Extract into a new folder, open Command Prompt in that folder, then run:
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   .venv\Scripts\python.exe Start_AI.py
Open http://127.0.0.1:8000. Load the fictional sample via HR Data. Do not expose the local server publicly: this edition is a single-user local prototype without cloud sign-in.
