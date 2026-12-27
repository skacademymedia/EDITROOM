#!/usr/bin/env python3
"""Exercise Skill 02 preparation locally with synthetic media, no worker call."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/a3-ffmpeg-execution"
DECISION = ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="a3-skill02-synthetic-") as temp:
        root = Path(temp)
        decision = json.loads(DECISION.read_text(encoding="utf-8"))
        decision["identity"]["content_id"] = "SYNTHETIC_CONTENT"
        decision["identity"]["style_id"] = "STYLE_01"
        sources = {}
        by_ref = {item["reference"]: item for item in decision["identity"]["source_inputs"]}
        for index, shot in enumerate(decision["shots"], 1):
            path = root / f"source-{index}.mp4"
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                f"testsrc2=size=720x1280:rate=30:duration=5", "-an", "-c:v", "libx264",
                "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p", "-t", "5", str(path)
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            by_ref[shot["source_ref"]]["sha256"] = digest
            sources[shot["shot_id"]] = {"path": str(path), "trim_in_frame": 0}

        narration = root / "narration.wav"
        duration = str(decision["narration"]["duration_s"])
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
            "anullsrc=r=48000:cl=stereo", "-t", duration, "-c:a", "pcm_s16le", str(narration)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for item in decision["identity"]["source_inputs"]:
            if item["kind"] == "narration":
                item["sha256"] = hashlib.sha256(narration.read_bytes()).hexdigest()
        decision_path, sources_path, work = root / "decision.json", root / "sources.json", root / "work"
        decision_path.write_text(json.dumps(decision), encoding="utf-8")
        sources_path.write_text(json.dumps(sources), encoding="utf-8")
        result = subprocess.run([
            str(ROOT / ".venv/bin/python"), str(SKILL / "scripts/execute_render.py"), "prepare",
            "--decision", str(decision_path), "--sources", str(sources_path),
            "--narration", str(narration), "--work", str(work),
        ], cwd=ROOT, text=True, capture_output=True, check=False)
        if result.returncode:
            raise SystemExit(f"Skill 02 preparation failed ({result.returncode}): "
                             + (result.stderr + result.stdout)[-1200:])
        receipt = json.loads((work / "execution-receipt.json").read_text(encoding="utf-8"))
        plan = json.loads((work / "prepared-plan.json").read_text(encoding="utf-8"))
        if receipt.get("state") != "PREPARED" or len(plan.get("prepared", [])) != 6:
            raise SystemExit("Synthetic Skill 02 preparation did not produce six prepared clips")
        print(json.dumps({"status": "PASS", "state": receipt["state"],
                          "prepared_clip_count": len(plan["prepared"]),
                          "worker_calls": 0, "production_render_count": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
