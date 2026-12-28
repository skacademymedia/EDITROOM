# A3 Skills Cloud Setup

## Runtime requirements

- Python 3.12 or later
- FFmpeg and FFprobe on `PATH`
- Locked Python dependencies in `requirements-a3-skills.lock`
- Existing worker URL/token bindings
- Existing remote FFmpeg worker at `https://ffmpeg.skartsacademy.com`

The worker token is a direct process environment binding; keep its raw value in Cloud settings only. Google reads and any future authorized delivery must use the agent's native connector. The current task has no Google connector tool available, so the JSON handoff can be tested synthetically but live connector operations are blocked. Do not read shared Google OAuth variables.

The prior OAuth exposure is a confirmed security incident. Coordinated owner remediation remains required; changing to connectors does not resolve the incident. See `docs/CONNECTOR_HANDOFF.md`.

## Fresh install

The saved Cloud install script creates `/workspace/EDITROOM/.venv`, installs the checked-in lock, confirms Python, FFmpeg, FFprobe, and all three skill entry files, validates the Skill 01 V5.3 reference, and runs `pip check`.

Equivalent local commands:

```sh
cd /workspace/EDITROOM
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements-a3-skills.lock
command -v ffmpeg
command -v ffprobe
```

## Start and qualify

```sh
cd /workspace/EDITROOM
.venv/bin/python .agents/skills/a3-editorial-intelligence/scripts/validate_decision.py .agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json
.venv/bin/python .agents/skills/a3-ffmpeg-execution/scripts/editorial_validation.py .agents/skills/a3-ffmpeg-execution/examples/v5.3-reference-decision.json
.venv/bin/python tests/qualify_skill02_synthetic.py
.venv/bin/python .agents/skills/a3-content-registry-delivery/tests/validate_schema.py
.venv/bin/python .agents/skills/a3-content-registry-delivery/tests/qualify_synthetic.py
.venv/bin/python -m unittest discover -s .agents/skills/a3-content-registry-delivery/tests -p 'test_*.py' -v
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
.venv/bin/python -m compileall -q scripts tests .agents/skills
.venv/bin/python -m pip check
```

The legacy credential-based readiness script is disabled. Use Cloud status for runtime binding readiness and the authorized native connector for live Google operations. Do not invoke the retired script.

## Restricted outbound domains

Current implementation paths require:

- `ffmpeg.skartsacademy.com` for worker health and authenticated status
- `sheets.googleapis.com` for registry metadata and read-only values
- `docs.googleapis.com` for direct packaged Skill 03 Docs reads
- `www.googleapis.com` for Drive metadata and read-only export
- `drive.googleapis.com` and `upload.googleapis.com` for approved Drive API behavior
- `oauth2.googleapis.com` for OAuth token refresh
- `pypi.org` and `files.pythonhosted.org` for locked dependencies on a fresh install

TLS verification stays enabled. Worker requests reject redirects. The readiness test confirms the configured worker origin equals the approved origin before using the token.

## Worker font evidence

The packaged worker contract requires a separate operator-confirmed file containing:

- `origin`: `https://ffmpeg.skartsacademy.com`
- `method`: `LIBASS_FONTSELECT`
- `worker_image_id`: `sha256:<64 lowercase hex digits>`
- `font_sha256`: exact selected hashes for `Poppins SemiBold`, `Poppins Bold`, and `Dancing Script SemiBold`

The font hashes must equal `assets/font-manifest.json`. The operator must confirm the same current image ID with `--confirmed-worker-image`. A successful status request does not establish font selection or image identity.

## Recovery

Use `a3-ffmpeg-execution/references/EXECUTION_AND_RECOVERY.md` to reconcile an interrupted worker job before retrying. Use Skill 03 `reconcile` for uncertain Drive or sheet writes. Preserve state receipts and hashes. Never automatically repeat an uncertain mutation.

## Publication boundary

Saving the setup draft does not publish it. The environment owner must publish the prepared EDITROOM configuration and start a fresh task to verify restoration. Fresh-task status is recorded separately in `docs/evidence/fresh-task-verification.json`.
