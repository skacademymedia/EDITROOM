#!/usr/bin/env python3
"""Retired credential-based readiness probe; safe after the OAuth incident."""
import json
import sys


def main() -> int:
    print(json.dumps({
        "state": "CONNECTOR_REQUIRED",
        "reason": "This probe is disabled and does not read shared Google OAuth bindings. Use Cloud status for worker/runtime state and an authorized connector handoff for Google operations.",
    }), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
