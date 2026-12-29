from __future__ import annotations

import hashlib
import json
import copy
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-editorial-intelligence/scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-ffmpeg-execution/scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/tests"))

from a3_build_delivery_input import build
from a3_google_auth import CredentialBindingError, load_credential_pair
from worker_client import ORIGIN, WorkerClient
from audio_timeline import compile_timeline
from execute_render import validate_source_mapping
from test_delivery import FakeGoogle, config as skill03_config
from deliver import FOLDER, run as skill03_run
from drive_delivery import logical_key
from input_identity import validate_set
from validate_decision import validate as validate_editorial


def fixture_files(root: Path):
    checks = {name: {"status": "PASS"} for name in (
        "audio_codec", "audio_signal", "av_duration", "black_frames", "container",
        "frame_continuity", "frame_timestamps", "full_decode", "streams", "video_profile")}
    checks["audio_codec"]["detail"] = "aac"
    checks["video_profile"]["detail"] = {"codec": "h264", "width": 1080, "height": 1920, "fps": "30"}
    styles = []
    for n in range(1, 5):
        style = f"STYLE_0{n}"
        video = f"{style}.mp4"
        raw = (f"synthetic-video-fixture-{n}" * 8).encode()
        (root / video).write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        receipt_name, verification_name = f"{style}-receipt.json", f"{style}-verification.json"
        (root / receipt_name).write_text(json.dumps({
            "schema_version": "a3-execution-receipt/v1", "content_id": "SYNTHETIC_CONTENT",
            "style_id": style, "state": "SUCCEEDED", "technical_verification": "PASS",
            "artifact_sha256": digest, "artifact_size_bytes": len(raw)}), encoding="utf-8")
        (root / verification_name).write_text(json.dumps({
            "status": "PASS", "sha256": digest, "size_bytes": len(raw), "checks": checks}), encoding="utf-8")
        styles.append({"style_id": style, "video": video, "execution_receipt": receipt_name,
                       "technical_verification": verification_name,
                       "verified_at": "2027-01-08T12:00:00+05:30",
                       "completion_evidence": f"synthetic fixture evidence for {style}"})
    binding = {"content_id": "SYNTHETIC_CONTENT", "offer_id": "SYNTHETIC_OFFER",
               "content_type": "IDENTIFICATION", "styles": styles}
    binding_path = root / "binding.json"
    binding_path.write_text(json.dumps(binding), encoding="utf-8")
    return binding_path


class CaptureResponse:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, *_): return b'{"ok":true}'


class CaptureOpener:
    def __init__(self): self.request = None
    def open(self, request, timeout):
        self.request = request
        return CaptureResponse()


class IntegrationTests(unittest.TestCase):
    def test_editorial_v53_reference_is_ready(self):
        reference = json.loads((ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json").read_text())
        self.assertEqual(validate_editorial(reference), [])

    def test_skill02_rejects_missing_trim_binding(self):
        reference = json.loads((ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json").read_text())
        mapping = {shot["shot_id"]: {"path": f"/synthetic/{shot['shot_id']}.mp4"}
                   for shot in reference["shots"]}
        with self.assertRaisesRegex(ValueError, "explicit nonnegative trim_in_frame"):
            validate_source_mapping(reference, mapping)

    def test_skill02_frame_ranges_and_trim_out_are_explicit_and_ordered(self):
        reference = json.loads((ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json").read_text())
        mapping = {shot["shot_id"]: {"path": f"/synthetic/{shot['shot_id']}.mp4",
                                      "trim_in_frame": 0}
                   for shot in reference["shots"]}
        trims = validate_source_mapping(reference, mapping)
        timeline = compile_timeline(reference, {"duration_s": reference["narration"]["duration_s"]},
                                    trim_in_frames=trims)
        self.assertEqual([shot["source_ref"] for shot in timeline["shots"]],
                         [shot["source_ref"] for shot in reference["shots"]])
        self.assertEqual(timeline["total_frames"], timeline["shots"][-1]["end_frame"])
        for shot in timeline["shots"]:
            self.assertEqual(shot["trim_out_frame"], shot["trim_in_frame"] + shot["frame_count"])
        self.assertLessEqual(abs(timeline["duration_s"] - reference["narration"]["duration_s"]), 1 / 30)

    def test_skill02_frame_allocation_rejects_missing_or_invalid_trim_maps(self):
        reference = json.loads((ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json").read_text())
        with self.assertRaisesRegex(ValueError, "Explicit trim-in frame binding"):
            compile_timeline(reference, {"duration_s": reference["narration"]["duration_s"]},
                             trim_in_frames={})
        invalid = {shot["shot_id"]: 0 for shot in reference["shots"]}
        invalid[reference["shots"][0]["shot_id"]] = True
        with self.assertRaisesRegex(ValueError, "Invalid source trim"):
            compile_timeline(reference, {"duration_s": reference["narration"]["duration_s"]},
                             trim_in_frames=invalid)

    def test_synthetic_skill02_evidence_builds_skill03_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            binding_path = fixture_files(root)
            result = build(binding_path, root)
            self.assertEqual(result["schema_version"], "a3-content-delivery-input/v1")
            self.assertEqual([item["style_id"] for item in result["styles"]],
                             ["STYLE_01", "STYLE_02", "STYLE_03", "STYLE_04"])
            self.assertEqual(len({(root / item["video"]).read_bytes() for item in result["styles"]}), 4)

    def test_synthetic_skill01_receipts_reach_skill03_plan_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            binding_path = fixture_files(root)
            decision = json.loads((ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json").read_text())
            self.assertEqual(validate_editorial(decision), [])
            data = validate_set(build(binding_path, root), root)
            config = skill03_config()
            config["accounts"] = ["SYNTHETIC_1", "SYNTHETIC_2", "SYNTHETIC_3", "SYNTHETIC_4"]
            api = FakeGoogle(data)
            api.accounts = config["accounts"]
            for style in data["styles"]:
                file_id = "synthetic-existing-" + style["style_id"]
                source_video = root / style["video"]
                digest = hashlib.sha256(source_video.read_bytes()).hexdigest()
                api.files[file_id] = {
                    "id": file_id, "mimeType": "video/mp4", "parents": [FOLDER],
                    "size": str(source_video.stat().st_size), "sha256Checksum": digest,
                    "appProperties": {"a3_key": logical_key(data, style["style_id"]),
                                      "a3_sha256": digest},
                }
            plan = skill03_run("plan", data, config, root / "journal.json", api,
                               datetime(2027, 1, 8, 8, tzinfo=timezone.utc))
            self.assertEqual(plan["mode"], "plan")
            self.assertEqual(len(plan["records"]), 16)
            self.assertEqual({row["CTA"] for row in plan["records"]}, {"NECK"})
            self.assertEqual({row["CAPTION"] for row in plan["records"]}, {"Comment NECK"})
            self.assertEqual((api.uploads, api.appends), (0, 0))
            api.rows = copy.deepcopy(plan["records"])
            for row in api.rows:
                row["CONTENT_NAME"] = "Desk Work Neck Pain - Identification"
            preserved_plan = skill03_run("plan", data, config, root / "journal.json", api,
                                         datetime(2027, 1, 8, 8, tzinfo=timezone.utc))
            self.assertEqual(preserved_plan["missing_count"], 0)
            self.assertEqual(len(preserved_plan["preserved"]), 16)
            self.assertEqual({row["CONTENT_NAME"] for row in api.rows},
                             {"Desk Work Neck Pain - Identification"})
            self.assertEqual((api.uploads, api.appends), (0, 0))

    def test_incomplete_completion_evidence_is_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = fixture_files(root)
            data = json.loads(path.read_text())
            del data["styles"][0]["completion_evidence"]
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "completion evidence"):
                build(path, root)

    def test_worker_client_formats_bearer_header_without_logging(self):
        opener = CaptureOpener()
        client = WorkerClient(ORIGIN, "synthetic-token-value-1234567890", opener=opener)
        client.health()
        self.assertEqual(opener.request.get_header("Authorization"), "Bearer synthetic-token-value-1234567890")
        self.assertNotIn("synthetic-token-value", repr(client))

    def test_google_binding_errors_do_not_include_values(self):
        secret = "synthetic-secret-that-must-not-appear"
        with self.assertRaises(CredentialBindingError) as caught:
            load_credential_pair(environ={"GOOGLE_SHEETS_OAUTH": secret, "GOOGLE_DRIVE_OAUTH": secret})
        self.assertNotIn(secret, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
