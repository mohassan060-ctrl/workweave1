# WorkWeave v0.25.6 — Direct chart stability

View proposed chart is read-only. A new AI proposal stays in its conversation until the user opens it. Reopening the same scenario preserves the workspace and SVG, and switching between Original and Proposed does not redraw either chart. Older outstanding chart fetches are ignored after navigation. Chat history restoration does not automatically navigate. No impact or report dialog opens automatically. Confirmation is explicit.

Both chart viewports measured 850 × 719 pixels at 1440 × 900 in the local Chromium test. Desktop scrollbar space is reserved consistently. Both views retain pan, zoom and navigation controls; the existing affected-branch preview and whole-organisation scope remain available. Cloud script version references are updated to 0256.

Verification: local actual frontend and test backend with fictional data and simulated provider. See backend/browser_direct_chart_regression.py and backend/browser_redesign_scroll_regression.py. Live Render and live AI provider verification are outstanding.

Export your HR data before redeployment. Replace files in the existing GitHub repository, commit and push. Keep existing Render configuration; refresh after deployment with Ctrl+F5.
