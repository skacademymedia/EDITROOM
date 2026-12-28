# Engineering conventions

- Keep the three approved skills under `.agents/skills/` intact. Add integration code in repository-level `scripts/`; do not change editorial decisions, execution safety, delivery authorization, or scheduling rules to make checks pass.
- Preserve package manifests, font files, font hashes, licenses, schemas, and relative paths. If a package defect requires a fix, document it and add a regression test before changing the package.
- Never put worker tokens, OAuth JSON, refresh or access tokens, private keys, production media, or sensitive logs in Git. Check environment variable names and binding state only; do not print values.
- Following the confirmed OAuth exposure, do not read shared Google OAuth variables. Use native authorized connector operations and the repository's structured JSON handoff. Never dump environment variables, credentials or signed URLs. Keep the incident open until the owner completes coordinated remediation.
- Keep Google and worker TLS verification enabled. Worker requests must use the exact approved origin and must reject redirects. Do not forward worker credentials to another host.
- Run package validators, package tests, repository integration tests, Python compilation, `pip check`, and `git diff --check` for relevant changes. State exact commands and distinguish skipped or externally blocked checks from passing checks.
- No production render, Drive upload, registry write, social publication, or recurring schedule activation without separate explicit authorization. Synthetic fixtures may use fake adapters and must not contact production write endpoints.
- Preserve local user work. Never force-push, rewrite published history, or remove an unpushed checkout as a cleanup shortcut.
