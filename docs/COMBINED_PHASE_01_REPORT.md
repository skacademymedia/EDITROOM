# Combined Phase 01 Engineering Report

## Scope and repository

This correction preserves the three approved skill trees and existing worker and Google bindings, with documented Skill 03 reconciliation corrections for historical allocation and `CONTENT_NAME` compatibility. Repository identity is `skacademymedia/EDITROOM`, branch `main`; the checkout was clean before this correction. At start of this cycle, local `HEAD` and GitHub `main` matched at `8894240cd9b9db6fa47b52f8937d48e26a67cec5`. No changes were made to `skmedia`.

## Root cause and correction

The reported historical allocation failure came from two adjacent Skill 03 checks. `scheduling.allocate()` rejected a matching existing allocation when its pinned date was before the current target. Then `registry_records.missing_records()` treated a historical `POSTING_TIME` mismatch as a new active conflict. Both paths now preserve the existing date and report historical or consumed time discrepancies without rewriting rows. A stale journal pin without matching existing rows still fails. Active mismatches, split dates, duplicate keys, unrecognized statuses, and occupied capacity remain blocking. Tests cover the reported 09:00/13:00/17:00/21:00 historical fixture, current mismatch, consumed mismatch, and capacity conflict. New allocations still use 09:00/12:00/15:00/18:00 IST.

No current registry connector is available in this task, so the reported 16 live rows could not be read or classified by identity, date, account, status, or consumption. The historical fixture is synthetic. No production row was read or changed.

The `CONTENT_NAME` correction preserves descriptive titles on existing records that match the logical identity key (`CONTENT_ID`, `OFFER_ID`, `STYLE_ID`, `PE_ACCOUNT_ID`). New records continue to use the approved source `CONTENT_TYPE` mapping. Verified media links remain part of conflict checking; a plan-only `UNVERIFIED:` placeholder does not conflict with or replace an existing delivery link. Tests cover descriptive titles, matching delivery, identity mismatch, verified media conflict, duplicate prevention and consumed records.

## Three-skill path and source binding

The repository flow remains CCE/CSE connector snapshot -> Skill 01 decision -> Skill 02 binding and preparation -> synthetic execution receipt -> Skill 03 plan-only reconciliation. Skill 02 binding preserves source references, content/offer/style identity, local media checksums, explicit trim frames and narration identity. It emits `READY` only after all six video paths and narration path are present, verified, and approved trims are explicit. No production receipt or guessed trim was introduced.

The current tool catalog has no Google connector. Live CCE/CSE/Account Registry/Content Registry/Docs/folder reads and a real Skill 03 plan were therefore not run. The requested Drive IDs are present in the media handoff manifest, but the IDs for the remaining clips and current cross-style reuse relationships require a current authorized CCE/CSE snapshot. No local source video or narration bytes are present. Automatic Drive-to-workspace transfer is not qualified.

## Worker and security

Current read-only worker checks returned `/health` 200, anonymous `/v1/status` 401, and authenticated `/v1/status` 200 with service identity `a3-cce-edit-room`. Advertised capabilities include job status, idempotent submission, request validation and verified artifact download. No job was submitted. The status API does not expose deployed image identity, FFmpeg/libass versions, or libass-selected font hashes. Rendering remains blocked until an operator supplies the current image digest and `LIBASS_FONTSELECT` evidence matching the packaged font manifest, then confirms the image with the execution command.

The confirmed shared OAuth exposure remains OPEN. No shared Google OAuth variable was read, printed, rotated or modified. Connector use does not close the incident.

## Cloud and media handoff

The current task is connected and running on observed spec revision 66, sourced from published configuration version `cecfgver_6b33d5086724819fbfb4f6ed34fffc1c`. Its startup checks pass, including both regression suites and worker status. The published configuration enforces unrestricted egress, as explicitly authorized for Edit Room v1. The saved draft is revision 7 and also specifies unrestricted networking; it is not published, and no v1 egress change is needed. Restrict egress when preparing v2, then publish and verify that version in a fresh task.

Previously supplied test results say `S1_S1.mp4` (Drive ID `1w1x03E6nBhC_FuvnPaZEfMitDblhJhti`) was H.264 720x1280 with AAC and about 5.034667 seconds, and `OFFER_001_IDENTIFICATION.mp3` (Drive ID `17THMQmdE9P08PWtXcfjE3TYABvSeSBWW`) was mono MP3 and about 24.672 seconds; local sizes and SHA-256 matched Drive metadata in that earlier test. These remain historical observations, not a current probe, and the exact size/hash values were not supplied here. The full attachment checklist is in `docs/evidence/media-handoff.json`.

Historical evidence once observed the output folder as readable with `can_add_children=true`. Current creation permission is UNKNOWN because no current connector metadata is available.

## Verification

- Skill 01 decision validator: PASS.
- Skill 02 editorial validator: PASS.
- Six-clip synthetic preparation: PASS, `PREPARED`, 6 clips, worker calls 0, production renders 0.
- Skill 03 schema and synthetic qualification: PASS; fake API only, 4 test uploads, 16 test records, recovery/reconciliation passed, live writes 0.
- Skill 03 package tests: 69 passed, 0 failed.
- Repository tests: 31 passed, 0 failed.
- Worker checks: 3 expected HTTP outcomes passed; no worker job submitted.
- `compileall`, pinned dependency `pip check`, and `git diff --check`: PASS after correction.
- Combined test count: 100 passed, 0 failed across the Skill 03 and repository suites.
- Secret-safe checks: no secret values were read; reviewed the change diff manually because no repository secret scanner is installed.

## Owner action checklist

1. For v2, change the network policy to the approved restricted allowlist, publish it in **Settings -> Codex Cloud -> Environments -> EDITROOM -> review draft -> Save for future chats**, and verify enforced egress in a fresh task.
2. Use the authorized connector for a current read-only CCE/CSE/Account Registry/Content Registry/Docs/folder snapshot. Supply a sanitized structured handoff. This is required to classify the actual 16 existing records and identify the exact six clips per style and any approved shared narration.
3. Attach actual bytes for the union of source files needed by the test/pilot. The known handoff list has one video ID and one narration ID; do not re-download duplicates once the current snapshot establishes exact IDs and reuse. Attach files as bytes under `/workspace/attachments/` for `scripts/a3_media_probe.py`; links and Drive references are insufficient.
4. Coordinate incident response for the confirmed OAuth exposure, including owner-led exposure review and any required revocation/rotation and audit. Keep the incident open until evidenced.
5. Before Phase 02 rendering, provide operator-confirmed worker image digest and font-selection attestation: origin `https://ffmpeg.skartsacademy.com`, method `LIBASS_FONTSELECT`, exact name-to-SHA256 map from the packaged font manifest, plus current image confirmation.

## Production counts

```text
PRODUCTION_RENDER_COUNT = 0
WORKER_JOB_SUBMISSION_COUNT = 0
DRIVE_UPLOAD_COUNT = 0
REGISTRY_WRITE_COUNT = 0
SCHEDULE_ACTIVATION = NOT_ACTIVATED
```
