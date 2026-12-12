WORKWEAVE v0.9.0 | WORKSPACE EXPERIENCE & CONVERSATION LIBRARY
Cumulative local update. No additional dependencies, paid services or API calls required.

INSTALL (Windows)
1. Stop the running server (Ctrl+C). Back up the entire existing WorkWeave folder, including backend/workweave.sqlite3 if present.
2. Extract this ZIP. Copy its contents into your existing WorkWeave project root and replace matching files. Keep .venv and the database. The ZIP contains no database and no credentials.
3. Open Command Prompt in that project folder, then run:
   .venv\Scripts\python.exe Start_AI.py
4. Open http://127.0.0.1:8000 and press Ctrl+F5. Sidebar should say V0.9.0.

WHAT CHANGED
- Laptop-first shell, collapsible navigation, separate OD and retention launch cards, shared visual styling and keyboard focus indicators.
- Separate saved conversation libraries for OD Studio, Retention Diagnosis Centre and Ask WorkWeave. New chat starts a blank thread; a conversation is created on the first message. Select prior chats, rename, delete, copy responses, or restore a question for a fresh response (send explicitly). Recent same-scope questions can be included in advisory requests with consent. Existing AI routing and approval rules are retained.
- Conversations are stored as plain text in the local SQLite database; restored answers are text, not executable HTML. Live results retain their existing rich layout. Linked redesigns reopen via the saved scenario button; saving an AI retention review from a conversation links the review to that thread. Deleting the thread does not delete these independent records.
- Prior data snapshots appear as read-only conversation archives. A new chat is needed for changed data. Optimistic revision checks prevent accidental overwrites by multiple tabs. Each conversation supports up to 200 turns; existing question limit remains 500 characters. Recognisable secret key patterns are redacted in stored conversation text and rejected in the routed agent question endpoint. This is a limited pattern-based check, not a comprehensive secret detection system.
- Connector status remains visible. No API attached is displayed for disconnected AI-dependent tasks; basic local calculations still work. No automatic API calls or retries. API keys continue to be held in server memory only and are not persisted.

ACCEPTANCE CHECKLIST (use fictional sample)
A. Overview: launch each module using its own card; collapse and expand navigation.
B. In OD Studio, ask How many people work in Marketing? Expect 18 employees and no API usage.
C. Switch to Diagnostics & strategy; the same conversation should remain. Select New chat, ask another question, then select the previous conversation.
D. Refresh the browser; revisit OD Studio and reopen the saved conversation. Rename, copy a response and delete a test conversation. Ask again restores the question in the composer and does not send anything automatically.
E. Open Retention Diagnosis Centre; it should have its own history. Ask Which departments have retention alerts? Expect a local response.
F. Without an API attached ask for a strategic analysis. Expect a clear No API attached response, not a fabricated recommendation.
G. With an authorised, verified connector, ask for a redesign or retention strategy. Approve the provider call. Reopen its saved conversation and use the linked scenario or review button. This may consume API credits. Never use real employee identifiers for the demonstration.
H. On a backed-up fictional workspace only, upload changed HR data; previous conversations should appear as earlier-data read-only threads. Old reports and scenarios remain independent records.

TESTING
107 backend unit/API tests passed (100 original + 7 conversation tests). Node syntax checks and existing chart tests passed, including chart layout, overlays, navigation, retention trends and heatmaps. Browser DOM smoke test timed out; real interactive behaviour and live provider calls remain unverified. No API credits were used in development.

LIMITATIONS
Local single-user prototype only. The conversation library is not encrypted independently of the SQLite database; treat the database and backups as confidential and delete test chats as needed. Existing session-only chats from earlier versions cannot be recovered. Saved responses are plain text on reload, not full original visual cards. Context sharing remains limited to recent questions and existing scenario evidence, not full assistant-message memory. Existing provider restrictions and user consent remain unchanged. The current release focuses on interface and persistence; independent Excel verification, executive report overhaul, full security audit, impact evaluation and secure deployment remain future work.
