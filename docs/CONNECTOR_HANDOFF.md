# Authorized connector handoff

## Current boundary

The Python handoff consumes a validated JSON snapshot produced by the agent after native connector operations. It does not call an MCP server, invent MCP methods, open Google OAuth bindings, read tokens, or write to Google. The current task's tool catalog does not expose a Google connector, so live connector reads and delivery calls cannot be demonstrated here.

Use the native authorized connector in the agent layer when available. The agent exports only the required structured rows, document text/revision and file metadata into the handoff envelope. It must omit access tokens, OAuth JSON, authorization headers, signed URLs and unrelated sheet data. The Python process validates the envelope, source identity, header mapping, four account IDs, linked SEO document, four Skill 02 receipts and actual local MP4 hashes, then returns an offline Skill 03 plan. `CONTENT_TYPE` is preserved and explicitly mapped to `CONTENT_NAME` by the approved Skill 03 record builder.

The envelope schema is `a3-agent-google-handoff/v1`. Its input shape is exercised by `tests/test_connector_handoff.py`. The adapter accepts CCE, CSE, Account Registry and Content Registry rows as header-keyed objects, with their verified spreadsheet IDs, tab names, CCE gid and destination timezone. It requires a connector snapshot reference and timezone-aware capture time. It rejects prohibited credential fields without echoing their values.

Run the handoff after the agent has created the JSON snapshot and Skill 02 evidence files:

```sh
.venv/bin/python scripts/a3_connector_handoff.py \
  --input /path/to/private/connector-handoff.json \
  --receipt-root /path/to/private/verified-run \
  --output /path/to/private/skill03-context.json
```

The output is `a3-skill03-connector-context/v1` and `PLAN_ONLY`. It validates the 4 style identities, 4 live account IDs, 16 account/style records, IST working-day allocation, Sunday exclusion, existing-record duplicate keys, preservation, and missing-record reconciliation. It executes zero connector operations. An agent must use the authorized connector for any later reads/writes; a separate exact-scope owner authorization remains required before production delivery. Reconciliation uses a new connector snapshot and the same content/offer/style/account identity, so uncertain operations are inspected before retry.

When the envelope includes a validated Skill 01 decision and explicit `source_bindings` under `skill02_input`, the adapter now emits `skill02_input_binding`. It verifies that the decision's style exists in the CCE snapshot and every decision reference maps to a Drive file ID in that style's verified source set. Local file paths and `trim_in_frame` are accepted only as explicit bindings; local paths are FFprobe-checked and hashed against the decision. If those facts are missing, the binding remains `NEEDS_LOCAL_MEDIA_OR_TRIM_BINDING`, with no executable `sources` map. The decision and its DRAFT/BLOCKED/READY state are preserved.

The legacy `a3_delivery_cli.py` and `a3_cloud_readiness.py` entrypoints now fail closed. They do not read the shared Google OAuth bindings. Existing Skill 03 package code and rules are preserved, but those credential-based wrappers are not used by this handoff.

## Local media transfer

Connector metadata and file references are not local bytes. The current task exposes no Google connector/download tool, and no source video or narration files are attached. The supported transfer available here is an owner-provided file attachment: the owner must select an authorized Drive source video and its corresponding narration audio, download those bytes using the authorized Google Drive connector, and attach both files to the task. `download_file` can then materialize the Sediment attachment IDs in the workspace without signed URLs or credential extraction.

Probe the materialized files:

```sh
.venv/bin/python scripts/a3_media_probe.py --kind video --path /workspace/attachments/<video-file>
.venv/bin/python scripts/a3_media_probe.py --kind narration --path /workspace/attachments/<narration-file>
```

The probe requires an actual regular local file and reports byte size, SHA-256, FFprobe streams and duration. It rejects URIs and missing paths. No actual Drive media bytes were available in this task, so real source video/narration materialization remains pending.

### Owner-assisted Phase 01 test inputs

The owner supplied these authorized Drive references for the next local media probe. Only the names and IDs are known from the handoff; MIME type, byte size, checksum, duration, and local path remain unverified until the owner provides the files:

| Role | Expected filename | Drive file ID | Metadata state |
| --- | --- | --- | --- |
| Source video | `S1_S1.mp4` | `1w1x03E6nBhC_FuvnPaZEfMitDblhJhti` | Unverified |
| Narration | `OFFER_001_IDENTIFICATION.mp3` | `17THMQmdE9P08PWtXcfjE3TYABvSeSBWW` | Unverified |

For the owner-assisted test, download each file using the authorized Google Drive connector and attach the resulting bytes to the task. Automatic Drive transfer is not required or qualified. Once attached, materialize the Sediment attachment IDs with the workspace's `download_file` capability and run `a3_media_probe.py`; do not pass Drive IDs or links to the probe.

## Automatic transfer capability

The workspace's `download_file` capability can automatically copy a Sediment attachment into the execution workspace when given its `file_...` attachment ID. It does not accept Google Drive file IDs, Drive metadata, or signed URLs. This task has no native Google Drive connector/download tool, so automatic Drive-to-workspace byte transfer is unavailable here. The supported owner path is to download through the authorized Google Drive connector and attach the resulting video and narration files to the task; the agent can then use `download_file` on those attachments and run the media probe.

## OAuth incident

The prior shared OAuth exposure is treated as a confirmed security incident. The new handoff does not read shared OAuth variables and does not resolve that incident. Coordinated owner security remediation is still required, including appropriate exposure review, revocation/rotation and audit under the owner's incident process. Do not put credentials or signed links in handoff files or reports.
