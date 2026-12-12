WORKWEAVE v0.9.1 | Executive reporting and analytical reconciliation

Windows upgrade (local single-user application)
1. Stop the server with Ctrl+C. Back up the existing project and its SQLite database.
2. Extract this cumulative update into the existing WorkWeave folder. Replace matching application files, retain .venv and database.
3. Open Command Prompt inside the WorkWeave folder and run:
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   .venv\Scripts\python.exe Start_AI.py
4. Open http://127.0.0.1:8000 and press Ctrl+F5.
New free libraries: reportlab, python-docx and Pillow. No extra API call is needed for report generation.

OD Studio: select a saved scenario and record the management acceptance (action, owner, review date). Download the final PDF or Word report in the scenario detail. Excel evidence is available before acceptance as well. The reports contain original/proposed/changes-only charts, branch detail, criteria, metrics, rationale, risk and decision history.
Retention Diagnosis Centre: select or save a review in the Reports tab. Export PDF, Word or Excel from that saved evidence. Evidence-only reports are allowed and do not invent AI findings. Save real AI strategy output and review the intervention plan before finalising the management report.
Organisation Data: download the calculation verification workbook using the current settings, open in Excel and recalculate. Inspect all CHECK results and save the recalculated file. Formula values are not cached by WorkWeave; agreement has not yet been independently confirmed. Coverage is current/scenario role depth and span, counts, flags and selected retention rows, not historical or weighted-summary verification.

Test result: 111 automated Python tests passed, Node syntax and chart tests passed. Generated sample PDF and DOCX exports were rendered for layout checks. Very large hierarchies may still be scaled in static documents; use branch charts or the on-screen canvas. Live Claude/Gemini requests and actual Windows browser interactions have not been tested here. Report generation is offline. This is not a public-hosting-ready multiuser application.

Academic evaluation files and course submission documents are intentionally not included in the application. Keep them in a separate folder.
