#!/usr/bin/env python3
"""Run only read-only worker and Google readiness checks; emit sanitized results."""
from __future__ import annotations

import json
import os
import sys
import argparse
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-content-registry-delivery/scripts"))
sys.path.insert(0, str(ROOT / ".agents/skills/a3-ffmpeg-execution/scripts"))
from a3_google_auth import load_credential_pair
from google_adapter import GoogleAPI, GoogleError
from worker_client import ORIGIN, WorkerClient, WorkerError, WorkerHTTPError
from deliver import CCE, CSE, DEST, ACCOUNT_REGISTRY, FOLDER
from registry_records import mapped_rows, source_records
from seo_metadata import document_id


def http_code(url: str, token: str | None = None) -> tuple[int | None, dict | None]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=30) as response:
            raw = response.read(1024 * 1024)
            try:
                body = json.loads(raw) if raw else {}
            except (ValueError, UnicodeError):
                body = None
            return response.status, body
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError):
        return None, None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def google_api() -> GoogleAPI:
    sheets_cred, drive_cred = load_credential_pair(writable=False)
    api = GoogleAPI(writable=False)
    original = api.request

    def request(method, url, *args, **kwargs):
        host = urlsplit(url).hostname
        api.credentials = drive_cred if host in {
            "www.googleapis.com", "drive.googleapis.com", "upload.googleapis.com"
        } else sheets_cred
        return original(method, url, *args, **kwargs)

    api.request = request
    return api


def read_headers(api: GoogleAPI, spreadsheet_id: str, tab: str) -> list[str]:
    safe_tab = "'" + tab.replace("'", "''") + "'!1:1"
    path = quote(safe_tab, safe="")
    data, _ = api.request("GET", f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/{path}",
                          operation="registry headers")
    values = data.get("values", [[]])
    return [str(value) for value in (values[0] if values else [])]


def export_doc_text(api: GoogleAPI, document: str) -> tuple[bool, int]:
    """Confirm linked Docs can be read with Drive scope; never return the text."""
    doc_id = document_id(document)
    metadata = api.file(doc_id)
    if not metadata or metadata.get("mimeType") != "application/vnd.google-apps.document":
        return False, 0
    drive_credential = api.credentials
    url = (f"https://www.googleapis.com/drive/v3/files/{doc_id}/export"
           "?mimeType=text%2Fplain")
    request = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + drive_credential.token,
        "Accept": "text/plain"}, method="GET")
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=120) as response:
            body = response.read(32 * 1024 * 1024 + 1)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
        return False, 0
    if len(body) > 32 * 1024 * 1024:
        return False, 0
    return bool(body), len(body)


def drive_id(link: str) -> str | None:
    try:
        url = urlsplit(link)
    except (TypeError, ValueError):
        return None
    if url.hostname == "drive.google.com":
        parts = url.path.split("/")
        if len(parts) > 3 and parts[1] in ("file", "document", "open"):
            candidate = parts[3] if parts[1] in ("file", "document") and len(parts) > 3 else None
            if candidate:
                return candidate
        candidate = parse_qs(url.query).get("id", [None])[0]
        return candidate
    if url.hostname == "docs.google.com":
        parts = url.path.split("/")
        if len(parts) > 3 and parts[1] == "document" and parts[2] == "d":
            return parts[3]
    return None


def source_checks(api: GoogleAPI) -> dict:
    cce_fields = ("CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "STYLE_ID", "AUDIO_LINK", "STATUS",
                  "S1_S1_VID", "S1_S2_VID", "S2_S1_VID", "S2_S2_VID",
                  "S3_S1_VID", "S3_S2_VID", "S4_S1_VID", "S4_S2_VID")
    cse_fields = ("CONTENT_ID", "OFFER_ID", "CONTENT_TYPE", "CONTENT_SCRIPT", "AUDIO_DOC", "SEO_DOC", "STATUS")
    _, _, media_raw = api.select_table(CCE, "CCE_MEDIA_REGISTRY", cce_fields)
    _, _, script_raw = api.select_table(CSE, "Sheet1", cse_fields)
    _, media = mapped_rows(media_raw, cce_fields)
    _, scripts = mapped_rows(script_raw, cse_fields)
    account_fields = ("PE_ACCOUNT_ID",)
    _, _, account_raw = api.select_table(ACCOUNT_REGISTRY, "Sheet1", account_fields)
    _, account_rows = mapped_rows(account_raw, account_fields)
    live_accounts = sorted({str(row.get("PE_ACCOUNT_ID")).strip() for row in account_rows
                            if isinstance(row.get("PE_ACCOUNT_ID"), str) and row.get("PE_ACCOUNT_ID").strip()})
    by_key = {}
    for row in scripts:
        if row.get("CONTENT_ID"):
            by_key.setdefault((row.get("CONTENT_ID"), row.get("OFFER_ID"), row.get("CONTENT_TYPE")), []).append(row)
    candidate_keys = {(row.get("CONTENT_ID"), row.get("OFFER_ID"), row.get("CONTENT_TYPE"))
                      for row in media if row.get("CONTENT_ID")}
    complete = []
    for cid, oid, kind in candidate_keys:
        try:
            script = source_records(media, scripts, {"content_id": cid, "offer_id": oid, "content_type": kind})
        except ValueError:
            continue
        if script.get("AUDIO_DOC") and script.get("SEO_DOC"):
            complete.append((cid, script))
    linked_media = {str(row.get(field)).strip() for row in media for field in cce_fields[6:]
                    if isinstance(row.get(field), str) and row.get(field).strip()}
    linked_media_ids = {fid for link in linked_media if (fid := drive_id(link))}
    linked_audio = {str(row.get("AUDIO_LINK")).strip() for row in media
                    if isinstance(row.get("AUDIO_LINK"), str) and row.get("AUDIO_LINK").strip()}
    linked_audio_ids = {fid for link in linked_audio if (fid := drive_id(link))}
    metadata_ok = 0
    metadata_failed = 0
    for fid in sorted(linked_media_ids):
        try:
            if api.file(fid):
                metadata_ok += 1
            else:
                metadata_failed += 1
        except GoogleError:
            metadata_failed += 1
    audio_metadata_ok = 0
    audio_metadata_failed = 0
    for fid in sorted(linked_audio_ids):
        try:
            if api.file(fid):
                audio_metadata_ok += 1
            else:
                audio_metadata_failed += 1
        except GoogleError:
            audio_metadata_failed += 1
    doc_checks = {"audio_doc_readable": False, "seo_doc_readable": False,
                  "audio_doc_bytes": 0, "seo_doc_bytes": 0}
    if complete:
        script = complete[0][1]
        for field, out_key in (("AUDIO_DOC", "audio_doc"), ("SEO_DOC", "seo_doc")):
            try:
                ok, size = export_doc_text(api, str(script[field]))
            except (ValueError, GoogleError):
                ok, size = False, 0
            doc_checks[out_key + "_readable"] = ok
            doc_checks[out_key + "_bytes"] = size
    audio_links = sum(bool(row.get("AUDIO_LINK")) for row in media)
    return {"media_rows": len(media), "script_rows": len(scripts),
            "complete_content_offer_type_joins": len(complete),
            "populated_source_video_links": len(linked_media),
            "google_drive_video_ids": len(linked_media_ids),
            "source_video_metadata_readable": metadata_ok,
            "source_video_metadata_failed": metadata_failed,
            "populated_audio_links": len(linked_audio),
            "google_drive_audio_ids": len(linked_audio_ids),
            "source_audio_metadata_readable": audio_metadata_ok,
            "source_audio_metadata_failed": audio_metadata_failed,
            "live_account_registry_ids": len(live_accounts),
            "populated_audio_link_rows": audio_links, **doc_checks}


def worker_checks() -> dict:
    url = os.environ.get("EDIT_ROOM_WORKER_URL", "")
    token = os.environ.get("EDIT_ROOM_WORKER_TOKEN", "")
    exact_url = url in (ORIGIN, ORIGIN + "/")
    public_health, _ = http_code(ORIGIN + "/health")
    anonymous_status, _ = http_code(ORIGIN + "/v1/status")
    authenticated_status = None
    identity_ok = False
    capability_names = []
    image_evidence = False
    font_evidence = False
    if exact_url and token:
        try:
            client = WorkerClient.from_env()
            status = client.status()
            authenticated_status = 200
            candidate_values = [status.get(k) for k in ("service", "service_id", "service_identity", "name")]
            identity_ok = "a3-cce-edit-room" in candidate_values
            capabilities = status.get("capabilities", [])
            capability_names = sorted(item for item in capabilities if isinstance(item, str)) if isinstance(capabilities, list) else []
            image_evidence = any("image" in key.lower() for key in status if isinstance(key, str))
            font_evidence = any("font" in key.lower() for key in status if isinstance(key, str))
        except WorkerHTTPError as exc:
            authenticated_status = exc.status
        except (WorkerError, ValueError):
            authenticated_status = None
    return {"configured_origin_exact": exact_url, "public_health_http": public_health,
            "anonymous_status_http": anonymous_status, "authenticated_status_http": authenticated_status,
            "service_identity_match": identity_ok, "capability_names": capability_names,
            "skill02_capabilities_compatible": {
                "render_request_validation", "bounded_asset_upload", "idempotent_job_submission",
                "job_status", "verified_artifact_download"
            }.issubset(set(capability_names)),
            "worker_image_evidence_present": image_evidence,
            "font_selection_evidence_present": font_evidence}


def google_checks() -> dict:
    api = google_api()
    resources = {"CCE": (CCE, "CCE_MEDIA_REGISTRY"), "CSE": (CSE, "Sheet1"),
                 "CONTENT_REGISTRY": (DEST, "Sheet1"), "ACCOUNT_REGISTRY": (ACCOUNT_REGISTRY, "Sheet1")}
    result = {}
    for label, (sid, expected_tab) in resources.items():
        url = (f"https://sheets.googleapis.com/v4/spreadsheets/{sid}"
               "?fields=spreadsheetId,properties(title,locale,timeZone),sheets(properties(sheetId,title))")
        metadata, _ = api.request("GET", url, operation=f"{label} metadata")
        tabs = [sheet.get("properties", {}).get("title", "") for sheet in metadata.get("sheets", [])]
        selected = expected_tab if expected_tab in tabs else None
        headers = read_headers(api, sid, selected) if selected else []
        sheet_id = next((sheet.get("properties", {}).get("sheetId") for sheet in metadata.get("sheets", [])
                         if sheet.get("properties", {}).get("title") == selected), None)
        result[label] = {"spreadsheet_title_present": bool(metadata.get("properties", {}).get("title")),
                         "expected_tab": expected_tab, "selected_tab": selected, "tabs": tabs,
                         "sheet_id": sheet_id, "header_count": len(headers), "header_names": headers}
    folder = api.file(FOLDER)
    result["OUTPUT_FOLDER"] = {"readable": bool(folder),
                               "is_folder": bool(folder and folder.get("mimeType") == "application/vnd.google-apps.folder"),
                               "can_add_children": bool(folder and folder.get("capabilities", {}).get("canAddChildren"))}
    result["SOURCE_DISCOVERY"] = source_checks(api)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write sanitized evidence JSON")
    args = parser.parse_args()
    output = {"worker": {}, "google": {}, "production_operations": 0}
    try:
        output["worker"] = worker_checks()
    except Exception:
        output["worker"] = {"check": "ERROR", "detail": "sanitized worker check failure"}
    try:
        output["google"] = google_checks()
    except GoogleError as exc:
        output["google"] = {"check": "ERROR", "operation": exc.operation, "http_status": exc.status}
    except Exception as exc:
        # Error type is sufficient to classify failures without exposing paths,
        # credential contents, request headers or server bodies.
        output["google"] = {"check": "ERROR", "error_type": type(exc).__name__}
    worker = output["worker"]
    worker_ok = (worker.get("configured_origin_exact") and worker.get("public_health_http") == 200
                 and worker.get("anonymous_status_http") == 401
                 and worker.get("authenticated_status_http") == 200
                 and worker.get("service_identity_match")
                 and worker.get("skill02_capabilities_compatible"))
    google = output["google"]
    google_ok = (all(isinstance(google.get(k), dict) and google[k].get("header_count", 0) > 0
                     for k in ("CCE", "CSE", "CONTENT_REGISTRY", "ACCOUNT_REGISTRY"))
                 and google.get("OUTPUT_FOLDER", {}).get("readable")
                 and google.get("SOURCE_DISCOVERY", {}).get("complete_content_offer_type_joins", 0) > 0
                 and google.get("SOURCE_DISCOVERY", {}).get("audio_doc_readable")
                 and google.get("SOURCE_DISCOVERY", {}).get("seo_doc_readable")
                 and google.get("SOURCE_DISCOVERY", {}).get("live_account_registry_ids") == 4)
    output["worker_status"] = "PASS" if worker_ok else "PENDING"
    output["google_status"] = "PASS" if google_ok else "PENDING"
    output["google_scope_check"] = {
        "requested_scopes": [],
        "granted_scopes_from_refresh_response": "not returned by OAuth endpoint",
        "effective_read_permissions": "established only by successful read-only API calls"
    }
    rendered = json.dumps(output, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if worker_ok and google_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
