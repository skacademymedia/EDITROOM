#!/usr/bin/env python3
"""Fail-closed compatibility entry point; it never reads Google bindings."""
import json
import sys


def main() -> int:
    print(json.dumps({
        "state": "CONNECTOR_HANDOFF_REQUIRED",
        "reason": "This entry point does not access shared Google OAuth bindings. Use scripts/a3_connector_handoff.py for offline, validated planning.",
        "writes": 0,
    }), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
