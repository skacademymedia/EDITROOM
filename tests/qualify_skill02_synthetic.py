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
        timeline = plan["timeline"]
        if [shot["source_ref"] for shot in timeline["shots"]] != [shot["source_ref"] for shot in decision["shots"]]:
            raise SystemExit("Synthetic Skill 02 changed the ordered source identities")
        if timeline["total_frames"] != timeline["shots"][-1]["end_frame"]:
            raise SystemExit("Synthetic Skill 02 frame allocation drifted")
        if abs(timeline["duration_s"] - decision["narration"]["duration_s"]) > 1/30:
            raise SystemExit("Synthetic Skill 02 timeline is not aligned to narration duration")
        for shot, prepared in zip(timeline["shots"], plan["prepared"]):
            if shot["trim_out_frame"] != shot["trim_in_frame"] + shot["frame_count"]:
                raise SystemExit("Synthetic Skill 02 trim-out does not match its frame allocation")
            if abs(prepared["source_probe"]["fps"] - 30) > 0.001:
                raise SystemExit("Synthetic Skill 02 source frame rate is unexpected")
            if shot["trim_out_frame"] / 30 > prepared["source_probe"]["duration_s"] + 0.0005:
                raise SystemExit("Synthetic Skill 02 trim exceeds the measured source duration")
            active = [motion for motion in shot["motions"] if motion["action"] != "HOLD"]
            if active and any(motion["focus_normalized"] != shot["anchor"] for motion in active):
                raise SystemExit("Synthetic Skill 02 zoom anchor is not stable")
        ass = (work / "captions.ass").read_text(encoding="utf-8")
        if ass.count("Dialogue:") < len(decision["typography"]):
            raise SystemExit("Synthetic Skill 02 caption cue count differs from the decision")
        segments = {segment["id"]: segment["window"] for segment in decision["narration"]["segments"]}
        for cue in decision["typography"]:
            window = segments[cue["cue_id"]]
            start = round(window["start_s"] * 100)
            end = round(window["end_s"] * 100)
            def ass_time(cs):
                hours, rest = divmod(cs, 360000)
                minutes, rest = divmod(rest, 6000)
                seconds, centiseconds = divmod(rest, 100)
                return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"
            if f",{ass_time(start)},{ass_time(end)}," not in ass:
                raise SystemExit("Synthetic Skill 02 caption timing differs from the editorial window")
        print(json.dumps({"status": "PASS", "state": receipt["state"],
                          "prepared_clip_count": len(plan["prepared"]),
                          "timeline_frames": timeline["total_frames"],
                          "caption_cues": len(decision["typography"]),
                          "worker_calls": 0, "production_render_count": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
