WorkWeave v0.9.4 — Focused retrieval and chart clarity
Cumulative local upgrade. Back up the existing WorkWeave folder and database, stop the server, and replace matching files. Preserve .venv and the database. Start with .venv\Scripts\python.exe Start_AI.py, then refresh the browser with Ctrl+F5.

Changes:
- Retention retrieval respects explicit department/subdepartment filters, or narrows an unfiltered question to a uniquely named department. Multiple named departments keep the wider scope. The AI receives publishable scoped subdepartment evidence, historical filter dates, coverage and local retention methodology. A narrowed scope is reported in the response limitations and retained with saved advice. Local calculations and mandatory consent are unchanged.
- Proposed chart: blue new vacant positions, amber moved reporting relationships with dashed amber links, teal other role changes, muted unchanged context. Diagnostic overlays can change fills but change borders remain visible. Interactive chart image exports reflect the displayed SVG; separate executive report styling is unchanged.
- Retention overview displays the target and historical trend first. Additional charts are available under Explore more charts. The remaining application layout is unchanged pending approval of the broader UX proposal.

Validation: 127 automated backend tests passed, including simulated provider retrieval, plus JS chart and retention markup checks. No live provider credentials or full interactive browser verification. No new dependencies. The retrieval system is local structured/lexical, not a semantic document library. No local AI strategy substitutes.
