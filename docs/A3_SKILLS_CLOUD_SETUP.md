# A3 Skills Cloud Setup

## Runtime requirements

- Python 3.12 or later
- FFmpeg and FFprobe on `PATH`
- Locked Python dependencies in `requirements-a3-skills.lock`
- Four existing runtime bindings: worker URL/token and Sheets/Drive authorized-user OAuth JSON
- Existing remote FFmpeg worker at `https://ffmpeg.skartsacademy.com`

The worker token and Google credentials are direct process environment bindings in the current Cloud runtime. Keep raw values in Cloud settings only. The worker client reads the exact environment-bound URL and token; Google adapters parse and refresh existing authorized-user credentials in memory. No credential file is created.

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
.venv/bin/python scripts/a3_cloud_readiness.py
```

`a3_cloud_readiness.py` only performs worker status, registry metadata/header, Drive source metadata, selected linked Doc export, and output folder reads. It does not submit render requests, upload, write Google Sheets, or activate scheduling.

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
