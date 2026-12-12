WORKWEAVE 0.15.0 — ENTERPRISE UI/UX FOUNDATION

This release updates the existing v0.14.4 local application. It does not replace its data model, AI engine or validated draft-editing workflow.

Design: navy sidebar, blue controls, slate text, light neutral surfaces, consistent focus rings, revised home launchpad, updated SVG navigation icons, workspace breadcrumbs, persisted sidebar preference, responsive home layout and reduced-motion support. Existing charts and analytical workspaces retain their layout and controls; teal accents have been shifted towards blue. Red and amber warning colours are retained. No new fonts or dependencies are required.

Existing functionality: conversational library, OD draft revision history, manual chart editing, context-aware AI requests, retention reviews and report downloads remain in place. No Firebase or cloud authentication has been added. This remains a single-user local application.

Upgrade: follow README_LOCAL_DEPLOYMENT.txt. Preserve your SQLite database and virtual environment; this archive includes neither. Refresh with Ctrl+F5. No database migration is introduced by this release.

Verification: JavaScript syntax and existing JavaScript regression scripts passed. Browser end-to-end verification was blocked by the execution environment's localhost access policy. Live provider responses and physical-device layouts were not verified.
