"""Run the packaged delivery CLI with the two existing Cloud OAuth bindings."""
from __future__ import annotations

import sys
from pathlib import Path
import urllib.error
import urllib.request
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SKILL_SCRIPTS = ROOT / ".agents/skills/a3-content-registry-delivery/scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from a3_google_auth import load_credential_pair
import google_adapter

_writable = len(sys.argv) > 1 and sys.argv[1] == "deliver"
_sheets_credential, _drive_credential = load_credential_pair(writable=_writable)
_original_request = google_adapter.GoogleAPI.request


def _request_with_bound_credential(self, method, url, *args, **kwargs):
    from urllib.parse import urlsplit

    host = urlsplit(url).hostname
    self.credentials = _drive_credential if host in {
        "www.googleapis.com", "drive.googleapis.com", "upload.googleapis.com"
    } else _sheets_credential
    return _original_request(self, method, url, *args, **kwargs)


google_adapter.GoogleAPI.request = _request_with_bound_credential


def _document_from_drive_export(self, document_id):
    """Read Google Docs text through the existing Drive read-only grant."""
    from google_adapter import resource_id, GoogleError

    safe_id = resource_id(document_id)
    metadata, _ = self.request(
        "GET", f"https://www.googleapis.com/drive/v3/files/{safe_id}"
        "?fields=id,mimeType,modifiedTime,version,trashed&supportsAllDrives=true",
        operation="linked document metadata")
    if metadata.get("mimeType") != "application/vnd.google-apps.document" or metadata.get("trashed"):
        raise ValueError("Linked SEO document is inaccessible or not a Google Doc")
    url = ("https://www.googleapis.com/drive/v3/files/" + safe_id
           + "/export?mimeType=" + quote("text/plain", safe=""))
    request = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + _drive_credential.token,
        "Accept": "text/plain"}, method="GET")
    opener = urllib.request.build_opener(google_adapter.NoRedirect())
    try:
        with opener.open(request, timeout=120) as response:
            raw = response.read(32 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        raise GoogleError("linked document export", exc.code) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise GoogleError("linked document export") from None
    if len(raw) > 32 * 1024 * 1024:
        raise GoogleError("linked document export")
    revision = metadata.get("version") or metadata.get("modifiedTime") or safe_id
    return raw.decode("utf-8"), str(revision)


google_adapter.GoogleAPI.document = _document_from_drive_export

import deliver

if __name__ == "__main__":
    raise SystemExit(deliver.main() or 0)
