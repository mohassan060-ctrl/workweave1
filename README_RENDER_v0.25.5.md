# WorkWeave v0.25.5 — Home dashboard and direct proposed chart

Home shows current workspace counts, occupied positions by department, structural metrics and department-level retention alerts. Employee count opens the master register; department count opens Current Structure; department rows open the selected branch; retention count opens the all-department overview and alert rows open the relevant department. Counts use the current uploaded dataset. No new sections.

Includes v0.25.4 direct proposed-chart behavior: reuse the mounted canvas for the same scenario, show the proposed structure without automatically opening impact or report dialogs, and keep confirmation separate.

Verification: Chromium offline browser harness with actual frontend and test backend, fictional HR data and simulated AI provider, passed Home drill-downs, pending/saved chart opening, chart reuse, scrolling, impact, AI-written report exports, separate conversations and retention scrolling; no browser errors. Live Render/provider behavior remains unverified. Four JavaScript test suites passed.

Export HR data before replacing the existing repository files and pushing to GitHub. No Render configuration change required. Refresh with Ctrl+F5 after deployment.
