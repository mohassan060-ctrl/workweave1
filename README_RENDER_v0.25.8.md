# WorkWeave v0.25.8 — User-authorised structural constraints

Based on v0.25.7. Fixes the reported `Exact position count constraint violated` error on the Sales redesign request. The model's global constraint metadata is no longer authoritative. Provider-returned constraints are stripped before schema validation, and the backend attaches only limits supported by the user's current structural instructions or design principles. Counts within departments and units are not global position targets. Existing occupied roles remain protected; new roles are vacant. Explicit global limits remain enforced, including during revisions, and a revised explicit target can supersede the old one. The active draft remains reversible and independent of the live structure. No UI navigation changes in this release.

## Verification
- 167 catalogue prompts passed with simulated provider responses, including the exact Sales request. All structural responses in the catalogue were deliberately given false global constraints; 44 cases contain operation fixtures, 123 cover routing/no-write. The Sales fixture adds 3 department heads and 6 unit heads while retaining 140 occupied positions, giving 149 total positions. Case 92 verifies a genuine global span cap of 8.
- 11 targeted constraint tests passed, including false exact count 140, malformed metadata, explicit count enforcement, prior constraint handling, revised limits and circular reporting safety.
- 35 focused regression tests passed. Full discovery run timed out and is not certified. Local mock tests do not establish live AI semantic correctness for every prompt. Common explicit global numerical limits are parsed conservatively; unusual phrasings and local limits remain instructions to the AI rather than automatically enforced global constraints.

## Deploy
Back up/export HR data. Replace the existing repository files, commit/push, and redeploy on Render. Preserve the persistent database and configured environment variables. Hard-refresh after deployment. Retry the original Sales prompt. No local database, test cache or credentials are bundled.
