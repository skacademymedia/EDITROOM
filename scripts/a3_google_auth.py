"""Load the existing Cloud Google OAuth bindings without writing credentials."""
from __future__ import annotations

import json
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

SHEETS_READ = "https://www.googleapis.com/auth/spreadsheets.readonly"
SHEETS_WRITE = "https://www.googleapis.com/auth/spreadsheets"
DOCS_READ = "https://www.googleapis.com/auth/documents.readonly"
DRIVE_READ = "https://www.googleapis.com/auth/drive.readonly"
DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"


class CredentialBindingError(RuntimeError):
    """Sanitized credential binding or refresh failure."""


def load_credentials(writable: bool = False, environ=None) -> Credentials:
    env = os.environ if environ is None else environ
    names = ("GOOGLE_SHEETS_OAUTH", "GOOGLE_DRIVE_OAUTH")
    values = []
    for name in names:
        value = env.get(name, "")
        if not value:
            raise CredentialBindingError(f"Missing direct runtime binding: {name}")
        try:
            payload = json.loads(value)
        except (TypeError, ValueError):
            raise CredentialBindingError(f"{name} is not JSON in the supported direct binding") from None
        if not isinstance(payload, dict) or payload.get("type") != "authorized_user":
            raise CredentialBindingError(f"{name} must contain authorized-user OAuth JSON")
        values.append(payload)
    # Require both configured credentials to be usable, even when their OAuth
    # refresh tokens happen to refer to the same user.
    credentials = []
    for payload in values:
        try:
            # Do not ask a refresh token for scopes beyond its existing grant.
            # API read probes below establish which permissions are actually usable.
            item = Credentials.from_authorized_user_info(payload)
            item.refresh(Request())
            if not item.token:
                raise ValueError
            credentials.append(item)
        except Exception:
            raise CredentialBindingError("Google authorized-user credential refresh failed") from None
    # Sheets and Drive are separate bindings. The registry adapter uses one
    # token per request; downstream calls select the matching credential.
    return credentials[0]


def load_credential_pair(writable: bool = False, environ=None) -> tuple[Credentials, Credentials]:
    env = os.environ if environ is None else environ
    result = []
    for name in ("GOOGLE_SHEETS_OAUTH", "GOOGLE_DRIVE_OAUTH"):
        value = env.get(name, "")
        if not value:
            raise CredentialBindingError(f"Missing direct runtime binding: {name}")
        try:
            payload = json.loads(value)
        except (TypeError, ValueError):
            raise CredentialBindingError(f"{name} is not JSON in the supported direct binding") from None
        if not isinstance(payload, dict) or payload.get("type") != "authorized_user":
            raise CredentialBindingError(f"{name} must contain authorized-user OAuth JSON")
        try:
            # Preserve the user's existing grant. Never request broader scopes
            # as a side effect of a read or write adapter invocation.
            credential = Credentials.from_authorized_user_info(payload)
            credential.refresh(Request())
            if not credential.token:
                raise ValueError
        except Exception:
            raise CredentialBindingError(f"Google credential refresh failed for {name}") from None
        result.append(credential)
    return tuple(result)
