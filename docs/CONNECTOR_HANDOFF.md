# Authorized connector handoff

## Current boundary

The Python handoff consumes a validated JSON snapshot produced by the agent after native connector operations. It does not call an MCP server, invent MCP methods, open Google OAuth bindings, read tokens, or write to Google. The current task's tool catalog does not expose a Google connector, so live connector reads and delivery calls cannot be demonstrated here.

Use the native authorized connector in the agent layer when available. The agent exports only the required structured rows, document text/revision and file metadata into the handoff envelope. It must omit access tokens, OAuth JSON, authorization headers, signed URLs and unrelated sheet data. The Python process validates the envelope, source identity, header mapping, four account IDs, linked SEO document, four Skill 02 receipts and actual local MP4 hashes, then returns an offline Skill 03 plan. `CONTENT_TYPE` is preserved and explicitly mapped to `CONTENT_NAME` by the approved Skill 03 record builder.

The envelope schema is `a3-agent-google-handoff/v1`. Its input shape is exercised by `tests/test_connector_handoff.py`. The adapter accepts CCE, CSE, Account Registry and Content Registry rows as header-keyed objects, with their verified spreadsheet IDs, tab names, CCE gid and destination timezone. It requires a connector snapshot reference and timezone-aware capture time. It rejects prohibited credential fields without echoing their values. New records use the approved `CONTENT_TYPE` to `CONTENT_NAME` mapping. Reconciliation matches on the logical identity key (`CONTENT_ID`, `OFFER_ID`, `STYLE_ID`, `PE_ACCOUNT_ID`), preserves an existing descriptive `CONTENT_NAME`, and checks `MEDIA_LINK` when a verified link is available. Plan-only `UNVERIFIED:` links do not overwrite or conflict with a matching existing delivery.

For Skill 03 reconciliation, existing matching rows pin the existing allocation date. Historical or consumed rows with a different posting time are reported in `preserved[].discrepancies` and are never rewritten. A current active time mismatch, duplicate logical key, split date, unknown status or capacity conflict remains a review failure. The rule only relaxes comparison of `POSTING_TIME` for rows whose date is before the current local day or whose status is in the configured consumed-status set.

Run the handoff after the agent has created the JSON snapshot and Skill 02 evidence files:

```sh
.venv/bin/python scripts/a3_connector_handoff.py \
  --input /path/to/private/connector-handoff.json \
  --receipt-root /path/to/private/verified-run \
  --output /path/to/private/skill03-context.json
```

The output is `a3-skill03-connector-context/v1` and `PLAN_ONLY`. It validates the 4 style identities, 4 live account IDs, 16 account/style records, IST working-day allocation, Sunday exclusion, existing-record duplicate keys, preservation, and missing-record reconciliation. It executes zero connector operations. An agent must use the authorized connector for any later reads/writes; a separate exact-scope owner authorization remains required before production delivery. Reconciliation uses a new connector snapshot and the same content/offer/style/account identity, so uncertain operations are inspected before retry.

When the envelope includes a validated Skill 01 decision and explicit `source_bindings` under `skill02_input`, the adapter now emits `skill02_input_binding`. It verifies that the decision's style exists in the CCE snapshot and every decision reference maps to a Drive file ID in that style's verified source set. Local file paths and `trim_in_frame` are accepted only as explicit bindings; local paths are FFprobe-checked and hashed against the decision. The adapter computes an exclusive `trim_out_frame` from the audio-aligned shot frame count and rejects a range beyond the measured local source duration. If any local path or trim input is missing, the binding remains `NEEDS_LOCAL_MEDIA_OR_TRIM_BINDING`, with no executable `sources` map. The decision and its DRAFT/BLOCKED/READY state are preserved.

The legacy `a3_delivery_cli.py` and `a3_cloud_readiness.py` entrypoints now fail closed. They do not read the shared Google OAuth bindings. Existing Skill 03 package code and rules are preserved, but those credential-based wrappers are not used by this handoff.

## Local media transfer

Connector metadata and file references are not local bytes. The current task exposes no Google connector/download tool, and no source video or narration files are attached. The supported transfer available here is an owner-provided file attachment: the owner must select an authorized Drive source video and its corresponding narration audio, download those bytes using the authorized Google Drive connector, and attach both files to the task. `download_file` can then materialize the Sediment attachment IDs in the workspace without signed URLs or credential extraction.

Probe the materialized files:

```sh
.venv/bin/python scripts/a3_media_probe.py --kind video --path /workspace/attachments/<video-file>
.venv/bin/python scripts/a3_media_probe.py --kind narration --path /workspace/attachments/<narration-file>
```

The probe requires an actual regular local file and reports byte size, SHA-256, FFprobe streams and duration. It rejects URIs and missing paths. No actual Drive media bytes were available in this task, so real source video/narration materialization remains pending.

### Consolidated owner-assisted attachment checklist

The owner supplied these authorized Drive references. A previous test reported video and narration stream metadata, but this task has no local files and no exact byte sizes or SHA-256 values. Current style/source binding and current metadata still require a fresh CCE/CSE snapshot:

| Role | Expected filename | Drive file ID | Metadata state |
| --- | --- | --- | --- |
| Candidate source video | `S1_S1.mp4` | `1w1x03E6nBhC_FuvnPaZEfMitDblhJhti` | Prior test reported H.264 720x1280, AAC, about 5.034667 s; current local probe and style binding pending |
| Candidate narration | `OFFER_001_IDENTIFICATION.mp3` | `17THMQmdE9P08PWtXcfjE3TYABvSeSBWW` | Prior test reported mono MP3, about 24.672 s; matching offer and current local probe pending |

The selected style requires six ordered source clips and its matching narration. One listed video is not evidence of a complete six-clip input. Resolve and attach the exact six Drive IDs from the current matching style snapshot. For a future four-style pilot, deduplicate the union of video IDs across all four current style rows and attach each byte file once; attach a narration once only when the current source identities establish that it is shared. Historical evidence counts 24 source-video IDs registry-wide, but does not identify the current pilot's four-style union.

For the owner-assisted test, download each file using the authorized Google Drive connector and attach the resulting bytes to the task. Automatic Drive transfer is not required or qualified. Once attached, materialize the Sediment attachment IDs with the workspace's `download_file` capability and run `a3_media_probe.py`; do not pass Drive IDs or links to the probe.

## Automatic transfer capability

The workspace's `download_file` capability can automatically copy a Sediment attachment into the execution workspace when given its `file_...` attachment ID. It does not accept Google Drive file IDs, Drive metadata, or signed URLs. This task has no native Google Drive connector/download tool, so automatic Drive-to-workspace byte transfer is unavailable here. The supported owner path is to download through the authorized Google Drive connector and attach the resulting video and narration files to the task; the agent can then use `download_file` on those attachments and run the media probe.

## OAuth incident

The prior shared OAuth exposure is treated as a confirmed security incident. The new handoff does not read shared OAuth variables and does not resolve that incident. Coordinated owner security remediation is still required, including appropriate exposure review, revocation/rotation and audit under the owner's incident process. Do not put credentials or signed links in handoff files or reports.
