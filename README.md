# A3 CCE Edit Room

This repository installs the approved A3 CCE Edit Room workflow for editorial planning, safe FFmpeg execution preparation, and delivery planning. It does not authorize production renders or delivery.

## Three-skill workflow

1. `a3-editorial-intelligence` creates and validates an `a3-editorial-decision/v1` decision under the locked V5.3 standard.
2. `a3-ffmpeg-execution` validates a READY decision and prepares a render plan locally. Rendering uses the existing remote worker only when separately authorized and when the required worker image and libass font-selection evidence is supplied.
3. `a3-content-registry-delivery` accepts verified Skill 02 receipts, plans four-style delivery and schedules synthetic or authorized records under the package rules.

Repository adapters under `scripts/` validate contract handoffs and load existing Google credential bindings in memory. `scripts/a3_build_delivery_input.py` requires explicit `CONTENT_ID`, `OFFER_ID`, `CONTENT_TYPE`, all four style receipts, technical verification files, timezone-aware verified completion timestamps, and evidence references. It does not infer timestamps.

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

Existing environment bindings are consumed directly by the Python process:

- `EDIT_ROOM_WORKER_URL`: literal `https://ffmpeg.skartsacademy.com`
- `EDIT_ROOM_WORKER_TOKEN`: raw worker token; client builds `Authorization: Bearer …`
- `GOOGLE_SHEETS_OAUTH`: authorized-user OAuth JSON
- `GOOGLE_DRIVE_OAUTH`: authorized-user OAuth JSON

Keep credential values in Cloud secret settings. Never place them in input JSON, command arguments, repository files, logs, or reports. The adapter refreshes existing Google credentials in memory without writing credential files or asking the refresh token for wider scopes. It verifies effective access through read-only API operations. Google Docs text is read through Drive export under the existing Drive read grant.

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
.venv/bin/python scripts/a3_cloud_readiness.py
```

The readiness command checks worker health, anonymous and authenticated status, service identity, Google registry metadata and headers, a count-only CCE/CSE join, selected linked Docs reads, source-file metadata and output-folder read access. It does not submit a render, upload, write a registry, or activate a schedule. The readiness report is sanitized.

## Integration entry points

- `scripts/a3_cloud_readiness.py`: read-only worker and registry qualification.
- `scripts/a3_build_delivery_input.py --binding <authoritative.json> --receipt-root <verified-run> --output <delivery-input.json>`: explicitly adapt Skill 02 receipts for Skill 03.
- `scripts/a3_delivery_cli.py plan --input … --config … --state …`: use the packaged Skill 03 CLI while loading the existing Sheets and Drive OAuth bindings.
- `scripts/a3_delivery_cli.py reconcile …`: read-only reconciliation.

The packaged delivery CLI supports `plan`, `deliver`, and `reconcile`. `deliver` can create Drive files and registry rows and is outside this phase. Do not call it without a separate explicit owner approval.

## Recovery and boundaries

Use the Skill 02 execution and recovery reference to reconcile a job before any retry. Preserve execution receipts and artifact hashes. Use Skill 03 reconciliation after an uncertain delivery outcome; do not repeat writes blindly, reset consumed statuses, or publish directly to social platforms.

This phase keeps production counts at zero: renders `0`, Drive writes `0`, registry writes `0`, and schedules `NOT_ACTIVATED`.

## Cloud setup and publication

The Cloud environment must mount `skacademymedia/EDITROOM` at `/workspace/EDITROOM`. Restricted egress needs the worker hostname, Google API hosts used by the adapter, and package download hosts for a fresh install. Save and publish setup changes through Cloud environment settings, then start a fresh task and repeat the startup and readiness checks. A published configuration version and a successful fresh task are separate evidence.

See `docs/COMBINED_PHASE_01_REPORT.md`, `docs/COMBINED_PHASE_01_CHECKPOINT.md`, `docs/A3_SKILLS_CLOUD_SETUP.md`, and `docs/PHASE_02_READINESS_HANDOFF.md` for evidence, remaining external actions, and next-phase boundaries.
