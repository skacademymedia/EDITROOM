from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/scripts"))
from a3_connector_handoff import normalize
from deliver import ACCOUNT_REGISTRY, CCE, CSE, DEST, FOLDER
from registry_records import HEADERS
from test_integration import fixture_files


def connector_fixture(root: Path) -> dict:
    binding_path = fixture_files(root)
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    video_headers = [f"S{i}_S1_VID" for i in range(1, 5)] + ["S1_S2_VID", "S2_S2_VID"]
    cce_headers = ["CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "STYLE_ID", "AUDIO_LINK", "STATUS", *video_headers]
    cce_rows = [{"CONTENT_ID": "SYNTHETIC_CONTENT", "OFFER_ID": "SYNTHETIC_OFFER",
                 "CONTENT_TYPE": "IDENTIFICATION", "STYLE_ID": f"STYLE_0{i}",
                 "AUDIO_LINK": f"drive-file-audio-{i}", "STATUS": "READY",
                 **{header: f"drive-file-video-{index}"
                    for index, header in enumerate(video_headers, 1)}}
                for i in range(1, 5)]
    cse_headers = ["CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "CONTENT_SCRIPT", "AUDIO_DOC", "SEO_DOC", "STATUS"]
    cse_rows = [{"CONTENT_ID": "SYNTHETIC_CONTENT", "OFFER_ID": "SYNTHETIC_OFFER",
                 "CONTENT_TYPE": "IDENTIFICATION", "CONTENT_SCRIPT": "synthetic narration",
                 "AUDIO_DOC": "synthetic-audio-doc", "SEO_DOC": "12345678901234567890", "STATUS": "READY"}]
    accounts = [f"SYNTHETIC_ACCOUNT_{i}" for i in range(1, 5)]
    decision = json.loads((ROOT / ".agents/skills/a3-editorial-intelligence/evaluation/v5.3-reference-decision.json").read_text())
    decision["identity"]["content_id"] = "SYNTHETIC_CONTENT"
    decision["identity"]["style_id"] = "STYLE_01"
    source_bindings = [{"decision_reference": source["reference"],
                        "drive_file_id": f"drive-file-video-{index}"}
                       for index, source in enumerate(
                           [s for s in decision["identity"]["source_inputs"] if s["kind"] == "source_shot"], 1)]
    source_bindings.append({
        "decision_reference": next(s["reference"] for s in decision["identity"]["source_inputs"]
                                    if s["kind"] == "narration"),
        "drive_file_id": "drive-file-audio-1",
    })
    return {
        "schema_version": "a3-agent-google-handoff/v1",
        "snapshot_id": "synthetic-connector-snapshot-001",
        "captured_at": "2027-01-08T12:30:00+05:30",
        "identity": {"content_id": "SYNTHETIC_CONTENT", "offer_id": "SYNTHETIC_OFFER",
                     "content_type": "IDENTIFICATION"},
        "skill02_binding": binding,
        "skill02_input": {"decision": decision, "source_bindings": source_bindings},
        "source": {
            "cce": {"spreadsheet_id": CCE, "tab": "CCE_MEDIA_REGISTRY", "sheet_id": 1130017639,
                    "headers": cce_headers, "rows": cce_rows},
            "cse": {"spreadsheet_id": CSE, "tab": "Sheet1", "sheet_id": 0,
                    "headers": cse_headers, "rows": cse_rows},
            "seo_document": {"document_id": "12345678901234567890", "revision": "synthetic-rev-1",
                             "text": "SEO Metadata\nCaption\nComment Reply now\nCTA Keyword\nReply now\nHashtags\n#SyntheticTag"},
        },
        "account_registry": {"spreadsheet_id": ACCOUNT_REGISTRY, "tab": "Sheet1",
                             "headers": ["PE_ACCOUNT_ID"],
                             "rows": [{"PE_ACCOUNT_ID": account} for account in accounts]},
        "posting_accounts": accounts,
        "destination": {"spreadsheet_id": DEST, "tab": "Sheet1", "time_zone": "Asia/Kolkata",
                        "headers": list(HEADERS), "rows": []},
        "output_folder": {"id": FOLDER, "mimeType": "application/vnd.google-apps.folder",
                          "trashed": False, "capabilities": {"canAddChildren": True}},
    }


class ConnectorHandoffTests(unittest.TestCase):
    def test_connector_input_normalizes_to_skill03_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = normalize(connector_fixture(root), root)
            self.assertEqual(result["schema_version"], "a3-skill03-connector-context/v1")
            self.assertEqual(result["delivery_input"]["schema_version"], "a3-content-delivery-input/v1")
            self.assertEqual(result["identity"]["content_name"], "IDENTIFICATION")
            self.assertEqual(result["connector_snapshot"]["snapshot_id"], "synthetic-connector-snapshot-001")
            self.assertEqual(result["connector_snapshot"]["source_assets"][0]["narration_file_id"], "drive-file-audio-1")
            self.assertEqual(result["connector_snapshot"]["source_assets"][0]["video_refs"][0]["drive_file_id"], "drive-file-video-1")

    def test_skill02_input_binding_comes_from_verified_source_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            result = normalize(connector_fixture(Path(temp)), Path(temp))
            binding = result["skill02_input_binding"]
            self.assertEqual(binding["schema_version"], "a3-skill02-source-binding/v1")
            self.assertEqual(binding["state"], "NEEDS_LOCAL_MEDIA_OR_TRIM_BINDING")
            self.assertEqual(binding["content_id"], "SYNTHETIC_CONTENT")
            self.assertEqual(len(binding["source_references"]), 7)
            self.assertIsNone(binding["sources"])
            self.assertTrue(any("local_path" in missing for missing in binding["missing_requirements"]))

    def test_skill02_binding_rejects_file_outside_verified_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["skill02_input"]["source_bindings"][0]["drive_file_id"] = "drive-file-not-in-snapshot"
            with self.assertRaisesRegex(ValueError, "absent from the verified source snapshot"):
                normalize(envelope, Path(temp))

    def test_skill02_binding_rejects_video_bound_as_narration(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["skill02_input"]["source_bindings"][-1]["drive_file_id"] = "drive-file-video-1"
            with self.assertRaisesRegex(ValueError, "wrong media kind"):
                normalize(envelope, Path(temp))

    def test_skill02_binding_rejects_unreferenced_mapping(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["skill02_input"]["source_bindings"].append({
                "decision_reference": "unreferenced-extra",
                "drive_file_id": "drive-file-video-1",
            })
            with self.assertRaisesRegex(ValueError, "do not match the decision"):
                normalize(envelope, Path(temp))

    def test_skill02_binding_preserves_style_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["skill02_input"]["decision"]["identity"]["style_id"] = "STYLE_99"
            with self.assertRaisesRegex(ValueError, "style identity is missing"):
                normalize(envelope, Path(temp))

    def test_skill02_binding_becomes_ready_only_with_verified_local_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            video, narration = root / "source.mp4", root / "narration.wav"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                            "-i", "color=c=blue:s=96x160:r=30", "-t", "5", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", str(video)], check=True, timeout=30)
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                            "-i", "anullsrc=r=48000:cl=mono", "-t", "24.672", "-c:a", "pcm_s16le",
                            str(narration)], check=True, timeout=30)
            video_hash = hashlib.sha256(video.read_bytes()).hexdigest()
            narration_hash = hashlib.sha256(narration.read_bytes()).hexdigest()
            decision = envelope["skill02_input"]["decision"]
            for item in decision["identity"]["source_inputs"]:
                if item["kind"] == "source_shot":
                    item["sha256"] = video_hash
                elif item["kind"] == "narration":
                    item["sha256"] = narration_hash
            for binding in envelope["skill02_input"]["source_bindings"]:
                if "video" in binding["drive_file_id"]:
                    binding.update(local_path=str(video), trim_in_frame=0)
                else:
                    binding["local_path"] = str(narration)
            result = normalize(envelope, root)["skill02_input_binding"]
            self.assertEqual(result["state"], "READY")
            self.assertEqual(len(result["sources"]), 6)
            self.assertEqual({item["trim_in_frame"] for item in result["sources"].values()}, {0})
            self.assertTrue(all(item["trim_out_frame"] > item["trim_in_frame"]
                                for item in result["sources"].values()))
            self.assertEqual(result["narration_path"], str(narration.resolve()))

    def test_missing_explicit_trim_keeps_skill02_binding_incomplete(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            video, narration = root / "source.mp4", root / "narration.wav"
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                            "-i", "color=c=blue:s=96x160:r=30", "-t", "5", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", str(video)], check=True, timeout=30)
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                            "-i", "anullsrc=r=48000:cl=mono", "-t", "24.672", "-c:a", "pcm_s16le",
                            str(narration)], check=True, timeout=30)
            decision = envelope["skill02_input"]["decision"]
            for item in decision["identity"]["source_inputs"]:
                if item["kind"] == "source_shot":
                    item["sha256"] = hashlib.sha256(video.read_bytes()).hexdigest()
                elif item["kind"] == "narration":
                    item["sha256"] = hashlib.sha256(narration.read_bytes()).hexdigest()
            for index, binding in enumerate(envelope["skill02_input"]["source_bindings"]):
                if "video" in binding["drive_file_id"]:
                    binding["local_path"] = str(video)
                    if index != 0:
                        binding["trim_in_frame"] = 0
                else:
                    binding["local_path"] = str(narration)
            result = normalize(envelope, root)["skill02_input_binding"]
            self.assertNotEqual(result["state"], "READY")
            self.assertIsNone(result["sources"])
            self.assertTrue(any(requirement.startswith("trim_in_frame:")
                                for requirement in result["missing_requirements"]))

    def test_content_type_maps_to_content_name_for_all_style_account_records(self):
        with tempfile.TemporaryDirectory() as temp:
            result = normalize(connector_fixture(Path(temp)), Path(temp))
            records = result["plan"]["records"]
            self.assertEqual(len(records), 16)
            self.assertEqual({row["CONTENT_NAME"] for row in records}, {"IDENTIFICATION"})
            self.assertEqual({row["CONTENT_ID"] for row in records}, {"SYNTHETIC_CONTENT"})
            self.assertEqual({row["OFFER_ID"] for row in records}, {"SYNTHETIC_OFFER"})
            self.assertEqual({row["PE_ACCOUNT_ID"] for row in records}, set(result["posting_accounts"]))

    def test_sunday_is_excluded_and_two_working_days_are_counted(self):
        with tempfile.TemporaryDirectory() as temp:
            result = normalize(connector_fixture(Path(temp)), Path(temp))
            self.assertEqual(result["plan"]["target_date"], "2027-01-11")
            self.assertNotEqual(result["plan"]["allocated_date"], "2027-01-10")

    def test_authorization_required_and_no_operations_executed(self):
        with tempfile.TemporaryDirectory() as temp:
            result = normalize(connector_fixture(Path(temp)), Path(temp))
            self.assertFalse(result["plan"]["production_authorized"])
            self.assertEqual(result["plan"]["operations_executed"], 0)
            self.assertEqual(result["plan"]["state"], "PLAN_ONLY")

    def test_duplicate_connector_registry_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            first = normalize(envelope, root)["plan"]["records"][0]
            envelope["destination"]["rows"] = [first, copy.deepcopy(first)]
            with self.assertRaisesRegex(ValueError, "Duplicate destination logical key"):
                normalize(envelope, root)

    def test_partial_registry_snapshot_reconciles_only_missing_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            first = normalize(envelope, root)["plan"]["records"]
            envelope["destination"]["rows"] = first[:8]
            result = normalize(envelope, root)
            self.assertEqual(result["plan"]["missing_count"], 8)
            self.assertEqual(result["plan"]["preserved_count"], 8)

    def test_descriptive_content_name_and_existing_media_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            existing = copy.deepcopy(normalize(envelope, root)["plan"]["records"][0])
            existing["CONTENT_NAME"] = "Desk Work Neck Pain - Identification"
            existing["MEDIA_LINK"] = "https://drive.google.com/file/d/verified-existing"
            envelope["destination"]["rows"] = [existing]
            result = normalize(envelope, root)["plan"]
            self.assertEqual(result["missing_count"], 15)
            self.assertEqual(result["preserved_count"], 1)
            self.assertEqual(existing["CONTENT_NAME"], "Desk Work Neck Pain - Identification")
            self.assertEqual(existing["MEDIA_LINK"], "https://drive.google.com/file/d/verified-existing")

    def test_historical_0900_1300_1700_2100_set_is_preserved_in_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            expected = normalize(envelope, root)["plan"]["records"]
            old_times = {"STYLE_01": "09:00", "STYLE_02": "13:00",
                         "STYLE_03": "17:00", "STYLE_04": "21:00"}
            for row in expected:
                row["CONTENT_DATE"] = "2027-01-04"
                row["POSTING_TIME"] = old_times[row["STYLE_ID"]]
                row["STATUS"] = "POSTING_TEST"
            envelope["destination"]["rows"] = expected
            result = normalize(envelope, root)["plan"]
            self.assertEqual(result["allocated_date"], "2027-01-04")
            self.assertEqual(result["missing_count"], 0)
            self.assertEqual(result["preserved_count"], 16)
            self.assertEqual(result["historical_discrepancy_count"], 16)
            self.assertEqual(result["historical_status_audit_count"], 16)
            self.assertEqual({row["STATUS"] for row in envelope["destination"]["rows"]},
                             {"POSTING_TEST"})

    def test_existing_record_with_unknown_style_or_account_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            envelope = connector_fixture(root)
            row = normalize(envelope, root)["plan"]["records"][0]
            row["STYLE_ID"] = "STYLE_99"
            envelope["destination"]["rows"] = [row]
            with self.assertRaisesRegex(ValueError, "unrecognized style or account"):
                normalize(envelope, root)

    def test_secret_field_rejected_without_echoing_value(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["connector_debug"] = {"refresh_token": "SYNTHETIC-SECRET-DO-NOT-ECHO"}
            with self.assertRaisesRegex(ValueError, "prohibited credential field") as caught:
                normalize(envelope, Path(temp))
            self.assertNotIn("SYNTHETIC-SECRET-DO-NOT-ECHO", str(caught.exception))

    def test_signed_drive_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["source"]["cce"]["rows"][0]["AUDIO_LINK"] = (
                "https://drive.google.com/file/d/drive-file-audio-1/view?signature=synthetic-secret")
            with self.assertRaisesRegex(ValueError, "signed or credential-bearing"):
                normalize(envelope, Path(temp))

    def test_asia_calcutta_is_normalized_to_kolkata(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            del envelope["destination"]["time_zone"]
            envelope["destination"]["timeZone"] = "Asia/Calcutta"
            result = normalize(envelope, Path(temp))
            self.assertEqual(result["connector_snapshot"]["destination"]["time_zone"], "Asia/Kolkata")

    def test_missing_folder_metadata_is_preserved_as_unknown(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            del envelope["output_folder"]["trashed"]
            del envelope["output_folder"]["capabilities"]
            result = normalize(envelope, Path(temp))
            folder = result["connector_snapshot"]["output_folder"]
            self.assertIsNone(folder["trashed"])
            self.assertIsNone(folder["can_add_children"])

    def test_folder_capability_from_native_google_shape_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            result = normalize(connector_fixture(Path(temp)), Path(temp))
            self.assertTrue(result["connector_snapshot"]["output_folder"]["can_add_children"])

    def test_trashed_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            envelope = connector_fixture(Path(temp))
            envelope["output_folder"]["trashed"] = True
            with self.assertRaisesRegex(ValueError, "folder is trashed"):
                normalize(envelope, Path(temp))


if __name__ == "__main__":
    unittest.main()
