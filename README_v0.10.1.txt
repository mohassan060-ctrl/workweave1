WORKWEAVE v0.10.1 — ADAPTIVE CONVERSATION AND CONTEXTUAL CHART ACTIONS

Install: stop WorkWeave (Ctrl+C), back up the project, extract this cumulative ZIP over existing files, retaining your database and .venv. Run .venv\Scripts\python.exe Start_AI.py, open http://127.0.0.1:8000 and press Ctrl+F5. No new dependencies. Reconnect your provider if necessary (keys are process-memory only).

ADVISORY EXPERIENCE
- The advisory prompt requests a natural Markdown answer suited to the user's question, rather than a mandatory four-section response. Optional additional findings, actions and limitations are included only when populated. Empty and duplicate entries are suppressed. Common Markdown paragraphs, headings, bold, italics, inline code and lists render using escaped text, not arbitrary HTML.
- Retrieval labels and reference guidance appear under collapsed Sources & context; new saved advisory turns store these separately from the answer. Prior historical turns are retained as originally saved. Copy and subsequent conversation context use the advisory answer rather than UI labels and retrieval telemetry.
- Retention's structured action metadata remains available for saving management review drafts. Recommendations require external AI; no local generated strategies.

OD CHART ACTION
- Only a specific chart_change object from the provider, with a supported operation, target, instruction and relevant destination, enables Apply to chart. Vague options, preparatory steps, definitions, clarification questions, and plain narrative fallback without structured change metadata do not qualify. This is a conservative model-driven classification plus schema and basic specificity checks, not a guarantee that every AI judgement is correct.
- The displayed instruction is saved with the conversation and is the primary brief for the confirmed draft request. A bare yes is not actionable without a current eligible recommendation. Old saved chart offers lacking concrete change metadata are disabled. Clicking Apply or replying yes to an eligible recommendation uses the existing consent, validated scenario and revision workflow. Explicit direct redesign commands continue to work under the existing rules. The actual patch is generated and validated after confirmation; the live organisation is not modified.

TESTING
134 Python backend tests passed, including new advisory eligibility, legacy offer rejection, adaptive Markdown and retention gating. Node advisory rendering, chart and retention chart tests passed. Live model authentication, real model judgement and native browser interaction were not tested in this release. Try the exact CoE question, an unresolved clarification, a concrete recommendation, then yes. Existing custom agent prompts are preserved; the new task-level format and guardrail apply independently. Knowledge Centre and deployment are unchanged; academic documents remain separate.
