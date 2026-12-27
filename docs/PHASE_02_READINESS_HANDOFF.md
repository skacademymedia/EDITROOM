# Combined Phase 02 Readiness Handoff

The EDITROOM repository contains all three approved skills, a pinned lightweight runtime, read-only worker/Google readiness tooling, and a verified Skill 02-to-Skill 03 adapter.

Before any production pilot:

1. Verify the current remote EDITROOM commit and publish the Cloud configuration.
2. Start a fresh Cloud task and rerun `docs/A3_SKILLS_CLOUD_SETUP.md` checks.
3. Obtain authorized worker image identity and `LIBASS_FONTSELECT` evidence with the exact three packaged font hashes. Do not infer these from HTTP status or local font presence.
4. Select a specific source content set and style using current CCE/CSE rows, linked docs, and verified source media. Preserve source hashes.
5. Prepare the Skill 01 decision, obtain required editorial review, and retain DRAFT/BLOCKED when evidence is incomplete.
6. Prepare and verify Skill 02 output. The actual completion time and evidence reference must come from the verified execution evidence.
7. Obtain separate scoped owner authorization for any worker render, Drive write, or registry append. Reconcile before repeating uncertain writes.

Current expected counts remain render `0`, Drive write `0`, registry write `0`, schedule activation `NOT_ACTIVATED`.
