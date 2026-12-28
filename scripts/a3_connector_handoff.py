#!/usr/bin/env python3
"""Validate authorized connector snapshots and build an offline Skill 03 plan.

This process consumes ordinary JSON produced by the agent after native
connector operations. It never calls MCP, reads credentials, or performs writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/scripts"))
from a3_build_delivery_input import build_from_binding
from deliver import (ACCOUNT_REGISTRY, CCE, CSE, DEST, FOLDER, validate_config)
from input_identity import STYLES
from registry_records import HEADERS, build_records, mapped_rows, missing_records, source_records
from scheduling import TIMES, allocate, ist_date, target_date
from seo_metadata import document_id, extract

SCHEMA = "a3-agent-google-handoff/v1"
FOLDER_MIME = "application/vnd.google-apps.folder"
REQUIRED_CCE = ("CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "STYLE_ID", "AUDIO_LINK", "STATUS")
REQUIRED_CSE = ("CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "CONTENT_SCRIPT", "AUDIO_DOC", "SEO_DOC", "STATUS")
BLOCKED_KEY_PARTS = ("authorization", "access_token", "refresh_token", "client_secret", "oauth", "credential", "password", "bearer", "token")


def reject_secret_fields(value):
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(part in normalized for part in BLOCKED_KEY_PARTS):
                raise ValueError("Connector handoff contains a prohibited credential field")
            reject_secret_fields(item)
    elif isinstance(value, list):
        for item in value:
            reject_secret_fields(item)


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {label}")
    return value.strip()


def timestamp(value, label):
    try:
        parsed = datetime.fromisoformat(text(value, label).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be an ISO-8601 timestamp") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include a timezone")
    return parsed


def selected_rows(table, required, label):
    if not isinstance(table, dict):
        raise ValueError(f"Missing {label} connector table")
    headers, rows = table.get("headers"), table.get("rows")
    if not isinstance(headers, list) or any(not isinstance(h, str) for h in headers):
        raise ValueError(f"{label} connector headers are invalid")
    if len(headers) != len(set(headers)) or any(headers.count(name) != 1 for name in required):
        raise ValueError(f"{label} connector headers are missing or ambiguous")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{label} connector rows are invalid")
    matrix = [headers] + [[row.get(header, "") for header in headers] for row in rows]
    _, mapped = mapped_rows(matrix, required)
    return mapped


def drive_file_id(value, label):
    value = text(value, label)
    if re.fullmatch(r"[A-Za-z0-9_-]{10,200}", value):
        return value
    try:
        url = urlsplit(value)
    except ValueError:
        raise ValueError(f"{label} is not a supported Google Drive reference") from None
    if url.scheme != "https" or url.hostname not in ("drive.google.com", "docs.google.com") or url.username or url.password:
        raise ValueError(f"{label} is not a supported Google Drive reference")
    query = parse_qs(url.query)
    if any(name.lower() in {"token", "access_token", "signature", "expires", "x-goog-signature"} for name in query):
        raise ValueError(f"{label} contains a signed or credential-bearing URL")
    match = re.fullmatch(r"/(?:file|document)/d/([A-Za-z0-9_-]{10,200})(?:/.*)?", url.path)
    found = match.group(1) if match else (query.get("id", [None])[0])
    if not isinstance(found, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", found):
        raise ValueError(f"{label} is not a supported Google Drive reference")
    return found


def normalize(envelope: dict, receipt_root: Path) -> dict:
    if not isinstance(envelope, dict) or envelope.get("schema_version") != SCHEMA:
        raise ValueError("Unsupported connector handoff schema")
    reject_secret_fields(envelope)
    snapshot_id = text(envelope.get("snapshot_id"), "connector snapshot reference")
    captured_at = timestamp(envelope.get("captured_at"), "captured_at")
    identity = envelope.get("identity")
    if not isinstance(identity, dict):
        raise ValueError("Missing authoritative content identity")
    identity = {key: text(identity.get(key), key) for key in ("content_id", "offer_id", "content_type")}

    binding = envelope.get("skill02_binding")
    if not isinstance(binding, dict):
        raise ValueError("Missing Skill 02 evidence binding")
    for key in ("content_id", "offer_id", "content_type"):
        if binding.get(key) != identity[key]:
            raise ValueError("Connector and Skill 02 identities do not match")
    delivery_input = build_from_binding(binding, receipt_root)

    source = envelope.get("source")
    if not isinstance(source, dict):
        raise ValueError("Missing connector source snapshot")
    cce, cse = source.get("cce"), source.get("cse")
    for table, expected_id, expected_tab, expected_sheet_id, label in (
        (cce, CCE, "CCE_MEDIA_REGISTRY", 1130017639, "CCE"),
        (cse, CSE, "Sheet1", 0, "CSE"),
    ):
        if not isinstance(table, dict) or (table.get("spreadsheet_id"), table.get("tab"), table.get("sheet_id")) != (expected_id, expected_tab, expected_sheet_id):
            raise ValueError(f"{label} connector source identity differs from the approved registry")
    media_rows = selected_rows(cce, REQUIRED_CCE, "CCE")
    script_rows = selected_rows(cse, REQUIRED_CSE, "CSE")
    script = source_records(media_rows, script_rows, identity)
    source_assets = []
    for row in sorted(media_rows, key=lambda item: item["STYLE_ID"]):
        if row.get("CONTENT_ID") != identity["content_id"]:
            continue
        videos = []
        for header, value in row.items():
            if header.endswith("_VID") and isinstance(value, str) and value.strip():
                videos.append({"slot": header, "drive_file_id": drive_file_id(value, header)})
        source_assets.append({
            "content_id": identity["content_id"],
            "offer_id": identity["offer_id"],
            "content_type": identity["content_type"],
            "style_id": row["STYLE_ID"],
            "narration_file_id": drive_file_id(row["AUDIO_LINK"], "AUDIO_LINK"),
            "video_refs": videos,
        })

    seo_doc = source.get("seo_document")
    if not isinstance(seo_doc, dict):
        raise ValueError("Missing linked SEO document connector result")
    seo_id = document_id(text(seo_doc.get("document_id"), "SEO document ID"))
    if seo_id != document_id(text(script.get("SEO_DOC"), "SEO_DOC source reference")):
        raise ValueError("Connector SEO document does not match the source registry")
    seo_revision = text(seo_doc.get("revision"), "SEO document revision")
    seo_text = text(seo_doc.get("text"), "SEO document text")
    seo = extract(seo_text)
    seo_hash = hashlib.sha256(seo_text.encode("utf-8")).hexdigest()

    accounts_table = envelope.get("account_registry")
    if not isinstance(accounts_table, dict) or (
        accounts_table.get("spreadsheet_id"), accounts_table.get("tab")
    ) != (ACCOUNT_REGISTRY, "Sheet1"):
        raise ValueError("Account Registry connector source identity differs from the approved registry")
    account_rows = selected_rows(accounts_table, ("PE_ACCOUNT_ID",), "Account Registry")
    accounts = envelope.get("posting_accounts")
    if (not isinstance(accounts, list) or len(accounts) != 4 or
            any(not isinstance(account, str) or not account.strip() for account in accounts) or
            len(set(accounts)) != 4):
        raise ValueError("Four distinct posting accounts must come from connector evidence")
    if any(sum(row.get("PE_ACCOUNT_ID") == account for row in account_rows) != 1 for account in accounts):
        raise ValueError("Posting account is missing or duplicated in the connector Account Registry")

    destination = envelope.get("destination")
    if not isinstance(destination, dict) or (destination.get("spreadsheet_id"), destination.get("tab"), destination.get("time_zone")) != (DEST, "Sheet1", "Asia/Kolkata"):
        raise ValueError("Destination connector source identity or timezone is invalid")
    existing_rows = selected_rows(destination, HEADERS, "Content Registry")
    folder = envelope.get("output_folder")
    if not isinstance(folder, dict) or (folder.get("id"), folder.get("mime_type"), folder.get("trashed")) != (FOLDER, FOLDER_MIME, False):
        raise ValueError("Approved output folder connector metadata is invalid")

    config = {
        "schema_version": "a3-content-delivery-config/v1",
        "policy_version": "two-working-days/v1",
        "cce_id": CCE, "cce_tab": "CCE_MEDIA_REGISTRY",
        "cse_id": CSE, "cse_tab": "Sheet1",
        "destination_id": DEST, "destination_tab": "Sheet1",
        "folder_id": FOLDER, "account_registry_id": ACCOUNT_REGISTRY,
        "account_registry_tab": "Sheet1", "timezone": "Asia/Kolkata",
        "style_times": TIMES, "max_per_account_per_day": 4,
        "accounts": accounts,
    }
    validate_config(config)
    completed = max(ist_date(style["verified_at"]) for style in delivery_input["styles"])
    target = target_date(completed)
    allocated = allocate(target, existing_rows, accounts, delivery_input)
    links = {style: f"UNVERIFIED:{style}" for style in STYLES}
    records = build_records(delivery_input, accounts, allocated, links, seo)
    missing, preserved = missing_records(existing_rows, records, ())

    return {
        "schema_version": "a3-skill03-connector-context/v1",
        "connector_snapshot": {
            "snapshot_id": snapshot_id,
            "captured_at": captured_at.isoformat(),
            "cce": {key: cce[key] for key in ("spreadsheet_id", "tab", "sheet_id")},
            "cse": {key: cse[key] for key in ("spreadsheet_id", "tab", "sheet_id")},
            "account_registry": {key: accounts_table[key] for key in ("spreadsheet_id", "tab")},
            "destination": {key: destination[key] for key in ("spreadsheet_id", "tab", "time_zone")},
            "seo_document": {"document_id": seo_id, "revision": seo_revision, "text_sha256": seo_hash},
            "source_assets": source_assets,
            "output_folder_id": FOLDER,
        },
        "delivery_input": delivery_input,
        "identity": {**identity, "content_name": identity["content_type"]},
        "posting_accounts": accounts,
        "plan": {
            "state": "PLAN_ONLY",
            "production_authorized": False,
            "operations_executed": 0,
            "target_date": target.isoformat(),
            "allocated_date": allocated.isoformat(),
            "style_times": TIMES,
            "record_count": len(records),
            "missing_count": len(missing),
            "preserved_count": len(preserved),
            "records": records,
            "next_step": "Agent must use its authorized connector for any later read or delivery operation; Python did not call a connector.",
        },
    }


def reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Connector handoff contains a duplicate JSON key")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="agent-exported connector snapshot JSON")
    parser.add_argument("--receipt-root", required=True, type=Path, help="directory with Skill 02 MP4s and evidence")
    parser.add_argument("--output", required=True, type=Path, help="private path for validated Skill 03 context JSON")
    args = parser.parse_args(argv)
    try:
        envelope = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=reject_duplicate_json_keys)
        result = normalize(envelope, args.receipt_root)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        # Prohibited credential values are never included in diagnostics.
        reason = str(exc)
        if re.search(r"(?i)(bearer\s+\S+|ya29\.[\w-]+|refresh_token|client_secret)", reason):
            reason = "Connector handoff validation failed; sensitive content was redacted"
        print(json.dumps({"state": "NEEDS_REVIEW", "reason": reason}), file=sys.stderr)
        return 1
    print(json.dumps({"state": "PASS", "snapshot_id": result["connector_snapshot"]["snapshot_id"],
                      "styles": 4, "posting_accounts": 4, "planned_records": result["plan"]["record_count"],
                      "missing_records": result["plan"]["missing_count"], "writes": 0,
                      "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
