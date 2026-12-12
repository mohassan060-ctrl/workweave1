WORKWEAVE v0.12.2 — SIMPLIFIED OD CONTROLS AND FIXED AI CHAT

Includes the v0.12.1 labelled, collapsible left-hand chart controls: department, conditional subdepartment, hierarchy levels, role search, one zoom group, expandable view settings and exports. The chart remains the main workspace. Structural Impact remains available only for actual structural changes.

On desktop viewports at least 851px wide and 520px high, Current Structure and OD Redesign use a viewport-height workspace. The right AI panel, header and composer stay in place while the chart, controls and chat transcript scroll independently. This also applies in full-screen mode. The conversation follows new messages when at the bottom; reading earlier messages is not forcibly interrupted by response repaints. Sending a message or changing conversation brings the latest messages into view. On smaller screens the stacked layout remains scrollable for accessibility.

No database changes, new dependencies or cloud services. Keep your existing database and .venv. See README_LOCAL_DEPLOYMENT.txt.

Validation: 134 Python tests passed; JavaScript syntax check passed; Chromium interaction checks (in-page bridge to local backend) passed for independent scrolling, fixed panel and composer in both OD tabs, draft and fullscreen, at 1366x768 and 1024x600, plus Structural Impact and assistant visibility. Physical Windows touchpad gestures and live provider calls were not retested.
