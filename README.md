# A3 CCE Edit Room

This repository installs the approved A3 CCE Edit Room workflow for editorial planning, safe FFmpeg execution preparation, and delivery planning. It does not authorize production renders or delivery.

## Three-skill workflow

1. `a3-editorial-intelligence` creates and validates an `a3-editorial-decision/v1` decision under the locked V5.3 standard.
2. `a3-ffmpeg-execution` validates a READY decision and prepares a render plan locally. Rendering uses the existing remote worker only when separately authorized and when the required worker image and libass font-selection evidence is supplied.
3. `a3-content-registry-delivery` accepts verified Skill 02 receipts, plans four-style delivery and schedules synthetic or authorized records under the package rules.

Repository adapters under `scripts/` validate contract handoffs. Google operations use the agent's authorized native connector and a structured JSON boundary; Python does not read shared Google OAuth variables. `scripts/a3_build_delivery_input.py` requires explicit `CONTENT_ID`, `OFFER_ID`, `CONTENT_TYPE`, all four style receipts, technical verification files, timezone-aware verified completion timestamps, and evidence references. It does not infer timestamps.

## Installation

Requirements: Python 3.12 or later, FFmpeg, and FFprobe. The workflow uses the existing remote FFmpeg worker; no local rendering service, Docker, Redis, database, GPU or ASR model is required.

```sh
cd /workspace/EDITROOM
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements-a3-skills.lock
command -v ffmpeg
command -v ffprobe
```

The lock file pins the lightweight dependencies used by the packages: `jsonschema`, `Pillow`, `google-auth`, `requests`, `tzdata`, and their runtime dependencies. Fonts and licenses are bundled in Skill 02 and checked against `font-manifest.json`.

## Cloud variables and authentication

The worker client uses these direct Cloud bindings:

- `EDIT_ROOM_WORKER_URL`: literal `https://ffmpeg.skartsacademy.com`
- `EDIT_ROOM_WORKER_TOKEN`: raw worker token; client builds `Authorization: Bearer …`

The Cloud runtime still has pre-existing Google OAuth bindings, but repository scripts must not read them. The earlier OAuth exposure remains a confirmed incident and requires coordinated owner remediation; connector use does not resolve it. Never place credentials, authorization headers, or signed URLs in files or reports. See `docs/CONNECTOR_HANDOFF.md`.

## Tests and read-only verification

```sh
.venv/bin/python .agents/skills/a3-editorial-intelligence/scripts/validate_decision.py .agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json
.venv/bin/python .agents/skills/a3-ffmpeg-execution/scripts/editorial_validation.py .agents/skills/a3-ffmpeg-execution/examples/v5.3-reference-decision.json
.venv/bin/python tests/qualify_skill02_synthetic.py
.venv/bin/python .agents/skills/a3-content-registry-delivery/tests/validate_schema.py
.venv/bin/python .agents/skills/a3-content-registry-delivery/tests/qualify_synthetic.py
.venv/bin/python -m unittest discover -s .agents/skills/a3-content-registry-delivery/tests -p 'test_*.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
.venv/bin/python -m compileall -q scripts tests .agents/skills
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -p 'test_connector_handoff.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_media_materialization.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_security_entrypoints.py' -v
```

The legacy credential-based readiness and delivery wrappers fail closed. Historical worker and Google read checks are preserved as evidence; do not rerun credential-based wrappers. The connector handoff tests use synthetic connector snapshots only.

## Integration entry points

- `scripts/a3_build_delivery_input.py --binding <authoritative.json> --receipt-root <verified-run> --output <delivery-input.json>`: explicitly adapt Skill 02 receipts for Skill 03.
- `scripts/a3_connector_handoff.py --input <connector-handoff.json> --receipt-root <verified-run> --output <context.json>`: validate a native-connector JSON snapshot and produce a plan-only Skill 03 context without invoking a connector or reading Google credentials.
- `scripts/a3_media_probe.py --kind video|narration --path <local-file>`: verify actual local media bytes, FFprobe streams, duration, byte size and SHA-256.

`a3_delivery_cli.py` is disabled and fails closed. The connector handoff only produces `PLAN_ONLY` output and cannot upload or write registry rows. Future delivery operations require the authorized connector and a separate exact-scope owner approval.

## Recovery and boundaries

Use the Skill 02 execution and recovery reference to reconcile a job before any retry. Preserve execution receipts and artifact hashes. Use Skill 03 reconciliation after an uncertain delivery outcome; do not repeat writes blindly, reset consumed statuses, or publish directly to social platforms.

This phase keeps production counts at zero: renders `0`, Drive writes `0`, registry writes `0`, and schedules `NOT_ACTIVATED`.

## Cloud setup and publication

The Cloud environment must mount `skacademymedia/EDITROOM` at `/workspace/EDITROOM`. Restricted egress needs the worker hostname, Google API hosts used by the connector, and package download hosts for a fresh install. Save and publish setup changes through Cloud environment settings, then start a fresh task and repeat startup, worker, connector and synthetic checks. A published configuration version and a successful fresh task are separate evidence.

See `docs/COMBINED_PHASE_01_REPORT.md`, `docs/COMBINED_PHASE_01_CHECKPOINT.md`, `docs/A3_SKILLS_CLOUD_SETUP.md`, and `docs/PHASE_02_READINESS_HANDOFF.md` for evidence, remaining external actions, and next-phase boundaries.
