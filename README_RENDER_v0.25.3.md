# WorkWeave v0.25.3 — redesign scrolling and chart stability

The redesign canvas is a single vertical scrolling workspace. Mouse wheel scrolls the workspace by default; drag pans, Ctrl/Cmd + wheel zooms, Shift + wheel pans. Chart settings can opt into wheel zoom or pan. Options below the chart no longer shrink the chart; opening a proposal returns to the chart. Static assets have updated cache-busting identifiers. Scenario-specific report summary changes from v0.25.2 retained.

Local verification: Chromium with mock AI and sample HR dataset: pending/saved chart preview, scrolling directly over chart, opening rationale, management decision and scenario library options, canvas size stable, confirmation, impact, PDF/Word downloads, retention scrolling and independent chat histories. No browser errors in this test. Four JS test suites and 14 Python tests (13 subtests) passed. Real provider, actual uploaded dataset and Render browser have not been tested.

Deploy to existing Render service by replacing repository files and pushing. Export HR data before redeploying; Free Render storage is temporary. No environment changes needed.
