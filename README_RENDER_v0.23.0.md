# WorkWeave v0.23.0 — Render update

Update your existing repository and Docker web service; no Netlify site or new service is needed. Export your HR records and preserve any important reports before redeploying. Free Render storage is ephemeral, so an export may not preserve every draft or conversation.

1. Extract this archive into the existing `workweave1` repository, replacing matching application files.
2. Commit and push using GitHub Desktop. Allow the existing Render service to deploy the commit.
3. Keep the current `WW_CLOUD`, `WW_DB_PATH`, `WW_FRONTEND_ORIGIN` and `WW_ACCESS_KEY` values unchanged. Do not create a Blueprint from the included legacy render.yaml (it describes a paid service).
4. Open your existing site and sign in. In Settings, open AI Connectors and configure your provider. The AI processing permission is on the same screen; enable masked uploaded-data processing only if you are authorised to do so.

## API persistence

For persistence across Free Render redeployments, set `WW_AI_PROVIDER`, `WW_AI_MODEL` and `WW_AI_KEY` in the existing service's Environment settings, with the actual provider/model/key. Never commit credentials. The encrypted connector vault uses retained disk storage when available; on ephemeral storage it can disappear. A persistent disk is necessary to retain the SQLite database and vault reliably. Do not change your access key casually because it is the default vault encryption secret. An optional separate `WW_CONNECTOR_VAULT_KEY` is supported.

## Verification

28 targeted Python tests and 13 subtests passed, four JavaScript suites passed. A Chromium offline test using the real frontend and FastAPI test backend with a simulated Claude response verified an unconfirmed proposal in the chart, confirmation, report images, and PDF/DOCX downloads without page errors. This is not live provider or deployed Render testing. The full 166-prompt catalogue is not certified. Masking is best-effort pseudonymisation, not guaranteed anonymity; do not send confidential free text or unapproved data.

## Quick acceptance test after deploying

Load the fictional sample. Connect the provider. Ask WorkWeave to analyse the organisation, then request a new Communications department under the CEO. Check Proposed before confirmation, confirm the draft, then open Generate report in OD Redesign and download PDF and Word. Confirm Original is unchanged. Test a manual node edit and a follow-up AI request referring to it. Repeat with authorised uploaded data only after validating the sample.
