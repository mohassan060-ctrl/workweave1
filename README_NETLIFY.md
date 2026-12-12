# WorkWeave v0.22.0 — Netlify deployment

This repository contains the Netlify frontend and a separately hosted FastAPI backend. It is a private single-workspace deployment, not a multi-tenant SaaS. Netlify alone cannot run this Python/SQLite application. No production database or credentials are included.

## 1. Create a private Git repository
Extract this archive and push its contents (including dotfiles) into a new private GitHub repository. Do not upload a real SQLite database or secrets to Git. The repository root must contain `netlify.toml`, `render.yaml`, and `Dockerfile`.

## 2. Reserve the Netlify site name
In Netlify, create a project from the repository and choose its permanent site name. Copy its HTTPS origin (for example `https://your-workweave.netlify.app`, no path). The first build may fail until the backend URL is supplied; that is intentional.

## 3. Deploy the backend on Render
In Render, create a Blueprint from the same private repository. The supplied `render.yaml` provisions a Docker web service, a persistent 1 GB disk, a generated access key and an HTTPS health check. The starter service and persistent disk are paid resources; review pricing before approving. Supply `WW_FRONTEND_ORIGIN` as the exact Netlify HTTPS origin from step 2. Confirm `WW_CLOUD=1`, `WW_DB_PATH=/var/data/workweave.sqlite3`, and `WW_ACCESS_KEY` (generated, at least 32 characters). Use a strong random key, never a memorable password. Copy the HTTPS backend URL after deployment and check its `/health` endpoint. The service uses one worker and one database. Do not enable multiple replicas with SQLite. Use the service environment settings to retrieve/rotate the private access key. Never put it in Netlify variables or frontend code.

## 4. Complete Netlify build
In Netlify project environment variables, add `WW_API_BASE` with the backend HTTPS origin (e.g. `https://your-service.onrender.com`, no path). This value is public, not a secret. Trigger a new deploy. Build command `node deploy/build.mjs` and publish directory `public` are already in `netlify.toml`. No npm install is required. The build intentionally rejects missing or non-HTTPS API URLs. Only the frontend is published. Do not drag and drop the full source ZIP into Netlify Drop.

## 5. Use the application
Open the Netlify site, enter the private access key from Render, then load the fictional sample or import an authorised workbook. Configure the existing AI provider in Settings if desired, or set `WW_AI_PROVIDER`, `WW_AI_MODEL`, `WW_AI_KEY` in the backend environment. API keys entered via Settings are process-memory only and may need reconnecting after restart. The browser sends the workspace access key only to the configured HTTPS backend; the key is kept in browser memory, not in local storage or URLs. Refresh/sign out requires entering the key again. All authenticated users share the same database, so do not distribute the key broadly. Rotate it at the backend to revoke access. The public health endpoint discloses only service status.

## 6. Reports
OD Structure → Generate report: Organisational Health Report, with span flags and selected reporting-branch images. OD Redesign → select/create a scenario → Generate report: affected current/proposed chart graphics and executive redesign narrative. OD Diagnostics has no report button. Retention → Generate report: retention executive report. All use editable drafts and Word/PDF exports; AI drafting/revision requires existing consent safeguards. The initial AI drafting evidence is pseudonymised and restricted; subsequent free-text edits can still contain confidential details and require review. No new navigation section is added.

## Important limitations
This package was built and tested locally, not deployed to an actual Netlify or Render account. Verify the live HTTPS/CORS flow, login, downloads, charts, scrollbars and live AI calls using fictional data before uploading actual HR data. Hosting, access key management, backups, data residency, privacy compliance and provider contracts are your responsibility. Cloud hosting means the database is on the backend host, not on your PC. Do not use this single-workspace shared-key version for multiple organisations or sensitive production data without a security review, named user accounts, role-based access, stronger operational controls and a backup/restore process. Render's disk keeps SQLite data across restarts; arrange regular encrypted backups. Local database migration is not automatic; transfer only via a secure administrative process or import an authorised workbook. No real HR records or keys are bundled.

## Local verification
`WW_API_BASE=https://example.invalid node deploy/build.mjs` creates a test static build (not a live endpoint). For ordinary local operation, use the existing Start_AI.py with cloud mode unset.
