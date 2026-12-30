# Combined Phase 01 Engineering Report

## Scope and repository

This correction preserves the three approved skill trees and existing worker and Google bindings, with Skill 03 corrections for historical allocation, descriptive `CONTENT_NAME`, existing caption differences, and old Posting Engine test statuses. Repository identity is `skacademymedia/EDITROOM`, branch `main`; the checkout was clean before this correction. At start of this cycle, local `HEAD`, fetched `origin/main`, and GitHub `main` matched at `0f2728393ac0aa0abf3dd676c7d6c71b221415f6`. No changes were made to `skmedia`.

## Root cause and correction

The reported historical allocation failure came from two adjacent Skill 03 checks. `scheduling.allocate()` rejected a matching existing allocation when its pinned date was before the current target. Then `registry_records.missing_records()` treated a historical `POSTING_TIME` mismatch as a new active conflict. Both paths now preserve the existing date and report historical or consumed time discrepancies without rewriting rows. A stale journal pin without matching existing rows still fails. Active mismatches, current unrecognized statuses, duplicate keys, and occupied capacity remain blocking. In plan/reconcile, an unknown status on a row dated before the current planning date is reported as historical audit information; the delivery path remains strict. Tests cover the reported 09:00/13:00/17:00/21:00 historical fixture, current mismatch, consumed mismatch, and capacity conflict. New allocations still use 09:00/12:00/15:00/18:00 IST.

No current registry connector is available in this task, so the reported 16 live rows could not be read or classified by identity, date, account, status, or consumption. The historical fixture is synthetic. No production row was read or changed.

For a matching logical key (`CONTENT_ID`, `OFFER_ID`, `STYLE_ID`, `PE_ACCOUNT_ID`), the plan preserves existing `CONTENT_NAME`, caption, media link and status. Caption differences are reported under `preserved[].discrepancies` with expected and observed text, without blocking unrelated missing rows. Plan-only `UNVERIFIED:` media is explicitly marked unverified and never satisfies the media verification needed by delivery or reconciliation. Duplicate keys and verified media conflicts still fail. Historical unknown status values are reported as audit discrepancies in plan/reconcile only; delivery remains strict and `consumed_statuses` is unchanged. Tests reproduce the longer existing caption, preserve historical posting-test rows, and keep allocation, duplicate, capacity and recovery checks active.

## Three-skill path and source binding

The repository flow remains CCE/CSE connector snapshot -> Skill 01 decision -> Skill 02 binding and preparation -> synthetic execution receipt -> Skill 03 plan-only reconciliation. Skill 02 binding preserves source references, content/offer/style identity, local media checksums, explicit trim frames and narration identity. It emits `READY` only after all six video paths and narration path are present, verified, and approved trims are explicit. No production receipt or guessed trim was introduced.

The current tool catalog has no Google connector. Live CCE/CSE/Account Registry/Content Registry/Docs/folder reads and a real Skill 03 plan were therefore not run. The requested Drive IDs are present in the media handoff manifest, but the IDs for the remaining clips and current cross-style reuse relationships require a current authorized CCE/CSE snapshot. No local source video or narration bytes are present. Automatic Drive-to-workspace transfer is not qualified.

## Worker and security

Current read-only worker checks returned `/health` 200, anonymous `/v1/status` 401, and authenticated `/v1/status` 200 with service identity `a3-cce-edit-room`. Advertised capabilities include job status, idempotent submission, request validation and verified artifact download. No job was submitted. The status API does not expose deployed image identity, FFmpeg/libass versions, or libass-selected font hashes. Rendering remains blocked until an operator supplies the current image digest and `LIBASS_FONTSELECT` evidence matching the packaged font manifest, then confirms the image with the execution command.

The confirmed shared OAuth exposure remains OPEN. No shared Google OAuth variable was read, printed, rotated or modified. Connector use does not close the incident.

## Cloud and media handoff

The current task is connected and running on observed spec revision 73, sourced from published configuration version `cecfgver_6b3459704d50819fae4e371c3b12601a`. Unrestricted egress is enforced, as authorized for Edit Room v1. Current read-only worker checks passed: health 200, anonymous status 401, authenticated status 200, identity `a3-cce-edit-room`. The current tool catalog has no Google connector, so no fresh Google read was possible in this task.

Previously supplied test results say `S1_S1.mp4` (Drive ID `1w1x03E6nBhC_FuvnPaZEfMitDblhJhti`) was H.264 720x1280 with AAC and about 5.034667 seconds, and `OFFER_001_IDENTIFICATION.mp3` (Drive ID `17THMQmdE9P08PWtXcfjE3TYABvSeSBWW`) was mono MP3 and about 24.672 seconds; local sizes and SHA-256 matched Drive metadata in that earlier test. These remain historical observations, not a current probe, and the exact size/hash values were not supplied here. The full attachment checklist is in `docs/evidence/media-handoff.json`.

Historical evidence once observed the output folder as readable with `can_add_children=true`. Current creation permission is UNKNOWN because no current connector metadata is available.

## Verification

- Skill 01 decision validator: PASS.
- Skill 02 editorial validator: PASS.
- Six-clip synthetic preparation: PASS, `PREPARED`, 6 clips, worker calls 0, production renders 0.
- Skill 03 schema and synthetic qualification: PASS; fake API only, 4 test uploads, 16 test records, recovery/reconciliation passed, live writes 0.
- Skill 03 package tests: 76 passed, 0 failed.
- Repository tests: 36 passed, 0 failed.
- Connector handoff tests: 22 passed, 0 failed.
- Media materialization tests: 3 passed, 0 failed.
- Security entrypoint tests: 2 passed, 0 failed.
- Worker checks: 3 expected HTTP outcomes passed; no worker job submitted.
- `compileall`, pinned dependency `pip check`, and `git diff --check`: PASS after correction.
- Combined Skill 03 and repository test count: 112 passed, 0 failed.
- Skill 02 synthetic preparation: `PREPARED`, 6 clips, 741 timeline frames, 11 caption cues, worker calls 0.
- Secret-safe checks: no secret values were read; reviewed the change diff manually because no repository secret scanner is installed.

## Owner action checklist

1. For v2, change the network policy to the approved restricted allowlist, publish it in **Settings -> Codex Cloud -> Environments -> EDITROOM -> review draft -> Save for future chats**, and verify enforced egress in a fresh task.
2. The original Phase 01 fresh-task criterion requires read-only Google registry/document/Drive access. Run that read-only connector acceptance when an authorized Google connector is available; current task exposes none.
3. For Phase 02, supply a current authorized source snapshot and the actual source video/narration bytes, then provide six evidence-based `trim_in_frame` values. No live trim values were inferred in this task.
4. Coordinate incident response for the confirmed OAuth exposure, including owner-led exposure review and any required revocation/rotation and audit. Keep the incident open until evidenced.
5. Before Phase 02 rendering, provide operator-confirmed worker image digest and font-selection attestation: origin `https://ffmpeg.skartsacademy.com`, method `LIBASS_FONTSELECT`, exact name-to-SHA256 map from the packaged font manifest, plus current image confirmation.

Phase 01 engineering acceptance and its remaining live connector criterion, Phase 02 real-input prerequisites, and production authorization prerequisites are separated in [`COMBINED_PHASE_01_ACCEPTANCE.md`](COMBINED_PHASE_01_ACCEPTANCE.md).

## Production counts

```text
PRODUCTION_RENDER_COUNT = 0
WORKER_JOB_SUBMISSION_COUNT = 0
DRIVE_UPLOAD_COUNT = 0
REGISTRY_WRITE_COUNT = 0
SCHEDULE_ACTIVATION = NOT_ACTIVATED
```
