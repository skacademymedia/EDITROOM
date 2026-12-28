#!/usr/bin/env python3
"""Verify actual local video/narration bytes using FFprobe and SHA-256."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit


def materialize_probe(path: Path, expected: str) -> dict:
    raw = str(path)
    if urlsplit(raw).scheme or raw.startswith("file:"):
        raise ValueError("Media input must be a local filesystem path, not a URI or connector reference")
    try:
        local = path.resolve(strict=True)
    except FileNotFoundError:
        raise FileNotFoundError("Local media bytes are missing; connector metadata is not a downloaded file") from None
    if not local.is_file():
        raise ValueError("Local media path is not a regular file")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("FFprobe is unavailable in this runtime")
    command = [ffprobe, "-v", "error", "-show_entries",
               "format=duration:stream=index,codec_type,codec_name,width,height,sample_rate,channels",
               "-of", "json", str(local)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("FFprobe could not inspect the local media file") from None
    if result.returncode != 0:
        raise ValueError("FFprobe rejected the local media file")
    try:
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        duration = float(data.get("format", {}).get("duration"))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("FFprobe returned incomplete media information") from None
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Local media duration is missing or invalid")
    expected_type = "video" if expected == "video" else "audio"
    selected = [stream for stream in streams if stream.get("codec_type") == expected_type]
    if not selected:
        raise ValueError(f"Local media has no {expected_type} stream")
    digest = hashlib.sha256()
    with local.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return {
        "kind": expected,
        "local_path": str(local),
        "size_bytes": local.stat().st_size,
        "sha256": digest.hexdigest(),
        "duration_seconds": duration,
        "streams": [{key: item.get(key) for key in
                     ("index", "codec_type", "codec_name", "width", "height", "sample_rate", "channels")
                     if item.get(key) is not None} for item in streams],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("video", "narration"), required=True)
    parser.add_argument("--path", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = materialize_probe(args.path, args.kind)
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(json.dumps({"state": "NEEDS_MEDIA", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps({"state": "PASS", **result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
