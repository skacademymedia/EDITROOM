#!/usr/bin/env python3
"""Validate authorized connector snapshots and build an offline Skill 03 plan.

This process consumes ordinary JSON produced by the agent after native
connector operations. It never calls MCP, reads credentials, or performs writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/scripts"))
from a3_build_delivery_input import build_from_binding
from deliver import (ACCOUNT_REGISTRY, CCE, CSE, DEST, FOLDER, validate_config)
from input_identity import STYLES
from registry_records import HEADERS, build_records, mapped_rows, missing_records, source_records
from scheduling import IST, TIMES, allocate, ist_date, target_date
from seo_metadata import document_id, extract
sys.path.insert(0, str(ROOT / ".agents/skills/a3-editorial-intelligence/scripts"))
from validate_decision import validate as validate_editorial_decision
from a3_media_probe import materialize_probe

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


def normalized_timezone(value):
    value = text(value, "destination timezone")
    aliases = {"Asia/Calcutta": "Asia/Kolkata"}
    canonical = aliases.get(value, value)
    if canonical != "Asia/Kolkata":
        raise ValueError("Destination connector timezone is not the approved Asia/Kolkata zone")
    return canonical


def build_skill02_input_binding(decision, source_bindings, verified_drive_ids_by_style, identity):
    """Bind an approved Skill 01 decision to source-snapshot file identities.

    Local paths and trim offsets are emitted only when supplied and verified.
    Drive IDs alone never become local paths or an executable Skill 02 map.
    """
    if not isinstance(decision, dict):
        raise ValueError("Skill 02 input needs an explicit Skill 01 decision")
    problems = validate_editorial_decision(decision)
    if problems:
        raise ValueError("Skill 02 input editorial decision failed package validation")
    decision_identity = decision["identity"]
    if decision_identity.get("content_id") != identity["content_id"]:
        raise ValueError("Skill 01 decision content identity differs from the verified source snapshot")
    if decision_identity.get("style_id") is None:
        raise ValueError("Skill 01 decision has no style identity")
    verified_sources = verified_drive_ids_by_style.get(decision_identity["style_id"])
    if not verified_sources:
        raise ValueError("Skill 01 style identity is missing from the verified CCE source snapshot")
    if not isinstance(source_bindings, list):
        raise ValueError("Skill 02 source bindings must be an explicit list")
    refs = {}
    for item in source_bindings:
        if not isinstance(item, dict):
            raise ValueError("Skill 02 source binding entry is invalid")
        reference = text(item.get("decision_reference"), "decision source reference")
        drive_file_id(item.get("drive_file_id"), "source Drive file ID")
        if reference in refs:
            raise ValueError("Skill 02 source binding is duplicate")
        refs[reference] = item

    decision_sources = decision_identity["source_inputs"]
    needed = [item for item in decision_sources if item["kind"] in ("source_shot", "narration")]
    if len([item for item in needed if item["kind"] == "narration"]) != 1:
        raise ValueError("Skill 02 input requires exactly one narration source reference")
    if set(refs) != {item["reference"] for item in needed}:
        raise ValueError("Skill 02 source bindings do not match the decision's media references")
    shot_by_ref = {shot["source_ref"]: shot for shot in decision["shots"]}
    def frame_at(seconds):
        return math.floor(seconds * 30 + 0.5)
    shot_bounds = [frame_at(shot["start_s"]) for shot in decision["shots"]]
    shot_bounds.append(math.ceil(decision["narration"]["duration_s"] * 30 - 1e-8))
    shot_frames = {shot["shot_id"]: shot_bounds[index + 1] - shot_bounds[index]
                   for index, shot in enumerate(decision["shots"])}
    mapped = {}
    sources = {}
    missing = []
    for source in needed:
        reference = source["reference"]
        item = refs.get(reference)
        if item is None:
            raise ValueError("Skill 02 source reference is not mapped to verified connector evidence")
        file_id = drive_file_id(item.get("drive_file_id"), "source Drive file ID")
        source_kind = "video" if source["kind"] == "source_shot" else "narration"
        if file_id not in verified_sources[source_kind]:
            raise ValueError("Skill 02 source binding is absent from the verified source snapshot or has the wrong media kind")
        path = item.get("local_path")
        trim = item.get("trim_in_frame")
        entry = {"decision_reference": reference, "drive_file_id": file_id}
        expected_hash = source.get("sha256")
        kind = source_kind
        if path is not None:
            probe = materialize_probe(Path(text(path, "local media path")), kind)
            if expected_hash and probe["sha256"] != expected_hash:
                raise ValueError("Local media hash does not match the approved Skill 01 source identity")
            if kind == "narration" and abs(probe["duration_seconds"] - decision["narration"]["duration_s"]) > 0.05:
                raise ValueError("Local narration duration does not match the approved Skill 01 decision")
            entry.update({"local_path": probe["local_path"], "sha256": probe["sha256"],
                          "size_bytes": probe["size_bytes"], "duration_seconds": probe["duration_seconds"]})
        else:
            missing.append(f"{kind}_local_path:{reference}")
        if source["kind"] == "source_shot":
            if trim is not None and (isinstance(trim, bool) or not isinstance(trim, int) or trim < 0):
                raise ValueError("trim_in_frame must be an explicit nonnegative integer")
            if trim is None:
                missing.append(f"trim_in_frame:{reference}")
            entry["shot_id"] = shot_by_ref.get(reference, {}).get("shot_id")
            if entry["shot_id"] is None:
                raise ValueError("Decision source reference is not used by an approved shot")
            if trim is not None:
                trim_out = trim + shot_frames[entry["shot_id"]]
                entry["trim_out_frame"] = trim_out
                if path is not None and trim_out / 30 > probe["duration_seconds"] + 0.0005:
                    raise ValueError("Selected trim exceeds the actual local source duration")
            if path is not None and trim is not None:
                sources[entry["shot_id"]] = {"path": entry["local_path"],
                                              "trim_in_frame": trim,
                                              "trim_out_frame": entry["trim_out_frame"]}
        else:
            if path is not None:
                entry["narration_path"] = entry.pop("local_path")
        mapped[reference] = entry

    narration_reference = next(source["reference"] for source in needed if source["kind"] == "narration")
    narration = mapped[narration_reference]
    ready = not missing and len(sources) == 6 and bool(narration.get("narration_path"))
    return {
        "schema_version": "a3-skill02-source-binding/v1",
        "state": "READY" if ready else "NEEDS_LOCAL_MEDIA_OR_TRIM_BINDING",
        "content_id": identity["content_id"],
        "offer_id": identity["offer_id"],
        "content_type": identity["content_type"],
        "style_id": decision_identity["style_id"],
        "decision": decision,
        "source_references": mapped,
        "sources": sources if ready else None,
        "narration_path": narration.get("narration_path"),
        "missing_requirements": missing,
    }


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
        if any(row.get(row_key) != identity[identity_key] for identity_key, row_key in (
            ("content_id", "CONTENT_ID"), ("offer_id", "OFFER_ID"), ("content_type", "CONTENT_TYPE")
        )):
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
    if not isinstance(destination, dict) or (destination.get("spreadsheet_id"), destination.get("tab")) != (DEST, "Sheet1"):
        raise ValueError("Destination connector source identity is invalid")
    destination_timezone_value = destination.get("time_zone", destination.get("timeZone"))
    properties = destination.get("properties")
    if destination_timezone_value is None and isinstance(properties, dict):
        destination_timezone_value = properties.get("timeZone")
    destination_timezone = normalized_timezone(destination_timezone_value)
    existing_rows = selected_rows(destination, HEADERS, "Content Registry")
    existing_content_rows = [row for row in existing_rows
                             if row.get("CONTENT_ID") == identity["content_id"]
                             and row.get("OFFER_ID") == identity["offer_id"]]
    if any(row.get("STYLE_ID") not in STYLES or row.get("PE_ACCOUNT_ID") not in accounts
           for row in existing_content_rows):
        raise ValueError("Existing content set contains an unrecognized style or account")
    folder = envelope.get("output_folder")
    if not isinstance(folder, dict) or (
        folder.get("id"), folder.get("mime_type", folder.get("mimeType"))
    ) != (FOLDER, FOLDER_MIME):
        raise ValueError("Approved output folder connector metadata is invalid")
    trashed = folder.get("trashed")
    if trashed is not None and not isinstance(trashed, bool):
        raise ValueError("Output folder trashed metadata must be boolean or unknown")
    if trashed is True:
        raise ValueError("Approved output folder is trashed")
    capabilities = folder.get("capabilities")
    if capabilities is not None and not isinstance(capabilities, dict):
        raise ValueError("Output folder capabilities metadata is invalid")
    can_add_children = folder.get("can_add_children")
    if "can_add_children" not in folder and isinstance(capabilities, dict):
        can_add_children = capabilities.get("canAddChildren")
    if can_add_children is not None and not isinstance(can_add_children, bool):
        raise ValueError("Output folder permission state must be boolean or unknown")

    verified_drive_ids_by_style = {}
    for asset in source_assets:
        verified = verified_drive_ids_by_style.setdefault(asset["style_id"], {"video": set(), "narration": set()})
        verified["narration"].add(asset["narration_file_id"])
        verified["video"].update(video["drive_file_id"] for video in asset["video_refs"])
    skill02_input = envelope.get("skill02_input")
    if skill02_input is None:
        skill02_binding = {
            "schema_version": "a3-skill02-source-binding/v1",
            "state": "NEEDS_EDITORIAL_DECISION_AND_SOURCE_BINDINGS",
            "content_id": identity["content_id"],
            "offer_id": identity["offer_id"],
            "content_type": identity["content_type"],
            "decision": None,
            "sources": None,
            "narration_path": None,
        }
    elif not isinstance(skill02_input, dict):
        raise ValueError("Skill 02 input binding must be an object")
    else:
        skill02_binding = build_skill02_input_binding(
            skill02_input.get("decision"), skill02_input.get("source_bindings"),
            verified_drive_ids_by_style, identity,
        )

    config = {
        "schema_version": "a3-content-delivery-config/v1",
        "policy_version": "two-working-days/v1",
        "cce_id": CCE, "cce_tab": "CCE_MEDIA_REGISTRY",
        "cse_id": CSE, "cse_tab": "Sheet1",
        "destination_id": DEST, "destination_tab": "Sheet1",
        "folder_id": FOLDER, "account_registry_id": ACCOUNT_REGISTRY,
        "account_registry_tab": "Sheet1", "timezone": destination_timezone,
        "style_times": TIMES, "max_per_account_per_day": 4,
        "accounts": accounts,
    }
    validate_config(config)
    completed = max(ist_date(style["verified_at"]) for style in delivery_input["styles"])
    target = target_date(completed)
    allocated = allocate(target, existing_rows, accounts, delivery_input)
    links = {style: f"UNVERIFIED:{style}" for style in STYLES}
    records = build_records(delivery_input, accounts, allocated, links, seo)
    missing, preserved = missing_records(existing_rows, records, (),
                                         historical_before=captured_at.astimezone(IST).date(),
                                         audit_historical_statuses=True)

    return {
        "schema_version": "a3-skill03-connector-context/v1",
        "connector_snapshot": {
            "snapshot_id": snapshot_id,
            "captured_at": captured_at.isoformat(),
            "cce": {key: cce[key] for key in ("spreadsheet_id", "tab", "sheet_id")},
            "cse": {key: cse[key] for key in ("spreadsheet_id", "tab", "sheet_id")},
            "account_registry": {key: accounts_table[key] for key in ("spreadsheet_id", "tab")},
            "destination": {"spreadsheet_id": destination["spreadsheet_id"], "tab": destination["tab"],
                            "time_zone": destination_timezone},
            "seo_document": {"document_id": seo_id, "revision": seo_revision, "text_sha256": seo_hash},
            "source_assets": source_assets,
            "output_folder": {"id": FOLDER, "mime_type": FOLDER_MIME,
                              "trashed": trashed, "can_add_children": can_add_children},
        },
        "delivery_input": delivery_input,
        "skill02_input_binding": skill02_binding,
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
            "historical_discrepancy_count": sum(bool(row.get("discrepancies")) for row in preserved),
            "caption_discrepancy_count": sum(
                d["field"] == "CAPTION" for row in preserved for d in row["discrepancies"]),
            "historical_status_audit_count": sum(
                d.get("classification") == "historical_status_audit"
                for row in preserved for d in row["discrepancies"]),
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
