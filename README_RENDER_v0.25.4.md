# WorkWeave v0.25.4 — Direct proposed chart

The View proposed chart action selects the proposed view and closes ancillary disclosures. If the same scenario revision is already mounted, it reuses the existing canvas and workspace; if a different revision is loaded, it replaces the scenario content without rebuilding the surrounding workspace. Navigation from another centre mounts the OD workspace once. No impact or report dialog is opened by this action. Confirmation remains separate. The browser asset version has been updated.

Verification: all four JavaScript suites passed. The Chromium browser harness passed opening pending and saved proposals from chat, reuse of the same mounted canvas/workspace (direct invocation of the action handler), no open dialogs, preview, confirmation, scrolling, report generation, PDF/DOCX export, retention scrolling and separate conversations. Uses fictional data and simulated provider responses; live Render behaviour is unverified.

Deploy by replacing the existing repository files and pushing to GitHub. Back up HR data before redeploying. Existing Render configuration remains unchanged.
