#!/usr/bin/env python3
"""Build the exact Skill 03 input from verified receipts and explicit evidence."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/scripts"))
from input_identity import validate_set


def build_from_binding(binding: dict, receipt_root: Path) -> dict:
    if not isinstance(binding, dict):
        raise ValueError("Authoritative binding must be a JSON object")
    for field in ("content_id", "offer_id", "content_type", "styles"):
        if field not in binding:
            raise ValueError(f"Missing authoritative binding field: {field}")
    if not isinstance(binding["styles"], list) or len(binding["styles"]) != 4:
        raise ValueError("Four explicit style evidence bindings are required")
    styles = []
    for item in binding["styles"]:
        style_id = item.get("style_id")
        if not isinstance(style_id, str) or not style_id:
            raise ValueError("Style evidence is missing STYLE_ID")
        verified_at = item.get("verified_at")
        evidence = item.get("completion_evidence")
        if not isinstance(verified_at, str) or not verified_at.strip():
            raise ValueError(f"{style_id} is missing verified completion time")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(f"{style_id} is missing completion evidence reference")
        paths = {key: item.get(key) for key in ("video", "execution_receipt", "technical_verification")}
        if any(not isinstance(v, str) or not v for v in paths.values()):
            raise ValueError(f"{style_id} must explicitly bind its video, receipt and verification")
        styles.append({"style_id": style_id, "offer_id": binding["offer_id"],
                       "content_type": binding["content_type"], **paths,
                       "verified_at": verified_at, "completion_evidence": evidence})
    candidate = {"schema_version": "a3-content-delivery-input/v1",
                 "content_id": binding["content_id"], "offer_id": binding["offer_id"],
                 "content_type": binding["content_type"], "styles": styles}
    # Validate the package contract and real file hashes before emitting JSON.
    validate_set(candidate, receipt_root)
    return candidate


def build(binding_path: Path, receipt_root: Path) -> dict:
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    return build_from_binding(binding, receipt_root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding", type=Path, required=True,
                        help="authoritative identity and completion evidence JSON")
    parser.add_argument("--receipt-root", type=Path, required=True,
                        help="directory holding MP4s, Skill 02 receipts and verification JSON")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = build(args.binding, args.receipt_root)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"state": "NEEDS_REVIEW", "reason": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps({"state": "PASS", "styles": 4, "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
