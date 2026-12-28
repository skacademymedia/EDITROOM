from __future__ import annotations

import copy
import json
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
    video_headers = [f"S{i}_S1_VID" for i in range(1, 5)]
    cce_headers = ["CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "STYLE_ID", "AUDIO_LINK", "STATUS", *video_headers]
    cce_rows = [{"CONTENT_ID": "SYNTHETIC_CONTENT", "OFFER_ID": "SYNTHETIC_OFFER",
                 "CONTENT_TYPE": "IDENTIFICATION", "STYLE_ID": f"STYLE_0{i}",
                 "AUDIO_LINK": f"drive-file-audio-{i}", "STATUS": "READY",
                 **{header: (f"drive-file-video-{i}" if header == f"S{i}_S1_VID" else "")
                    for header in video_headers}}
                for i in range(1, 5)]
    cse_headers = ["CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "CONTENT_SCRIPT", "AUDIO_DOC", "SEO_DOC", "STATUS"]
    cse_rows = [{"CONTENT_ID": "SYNTHETIC_CONTENT", "OFFER_ID": "SYNTHETIC_OFFER",
                 "CONTENT_TYPE": "IDENTIFICATION", "CONTENT_SCRIPT": "synthetic narration",
                 "AUDIO_DOC": "synthetic-audio-doc", "SEO_DOC": "12345678901234567890", "STATUS": "READY"}]
    accounts = [f"SYNTHETIC_ACCOUNT_{i}" for i in range(1, 5)]
    return {
        "schema_version": "a3-agent-google-handoff/v1",
        "snapshot_id": "synthetic-connector-snapshot-001",
        "captured_at": "2027-01-08T12:30:00+05:30",
        "identity": {"content_id": "SYNTHETIC_CONTENT", "offer_id": "SYNTHETIC_OFFER",
                     "content_type": "IDENTIFICATION"},
        "skill02_binding": binding,
        "source": {
            "cce": {"spreadsheet_id": CCE, "tab": "CCE_MEDIA_REGISTRY", "sheet_id": 1130017639,
                    "headers": cce_headers, "rows": cce_rows},
            "cse": {"spreadsheet_id": CSE, "tab": "Sheet1", "sheet_id": 0,
                    "headers": cse_headers, "rows": cse_rows},
            "seo_document": {"document_id": "12345678901234567890", "revision": "synthetic-rev-1",
                             "text": "CTA: Reply now\n#SyntheticTag"},
        },
        "account_registry": {"spreadsheet_id": ACCOUNT_REGISTRY, "tab": "Sheet1",
                             "headers": ["PE_ACCOUNT_ID"],
                             "rows": [{"PE_ACCOUNT_ID": account} for account in accounts]},
        "posting_accounts": accounts,
        "destination": {"spreadsheet_id": DEST, "tab": "Sheet1", "time_zone": "Asia/Kolkata",
                        "headers": list(HEADERS), "rows": []},
        "output_folder": {"id": FOLDER, "mime_type": "application/vnd.google-apps.folder",
                          "trashed": False, "can_add_children": True},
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


if __name__ == "__main__":
    unittest.main()
