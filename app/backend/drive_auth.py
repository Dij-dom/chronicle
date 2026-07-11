"""
Google Drive OAuth (readonly) + file fetch, so Chronicle can pull real
documents directly from a person's Drive instead of only accepting manual
uploads. Tokens are stored per phone number (db.py) -- each person connects
their own Google account, isolated from everyone else's.
"""

import json
import os
from typing import Optional

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from db import get_conn

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
REDIRECT_URI = "http://localhost:8000/api/auth/google/callback"

# Sync is scoped to one folder the person explicitly creates, not their whole
# Drive -- a fresh/temp account can accumulate unrelated files (Colab
# notebooks, auto-saved docs, etc.) that shouldn't get pulled into the
# person's decision history just because they happen to be present.
DRIVE_FOLDER_NAME = "Chronicle"

_folder_id_cache: dict[str, str] = {}  # phone_number -> folder id

# state -> (code_verifier, phone_number), so the callback (which only gets
# state + code back from Google) knows which person's credentials to save,
# and the callback's fresh Flow instance can complete the same PKCE exchange
# the login route's Flow instance started. In-memory is fine: login and
# callback happen within one server run.
_pending_flows: dict[str, tuple[str, str]] = {}


def _client_config() -> dict:
    return {
        "web": {
            "client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }


def build_flow(state: Optional[str] = None, code_verifier: Optional[str] = None) -> Flow:
    return Flow.from_client_config(
        _client_config(),
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
        state=state,
        code_verifier=code_verifier,
    )


def start_auth_flow(phone_number: str) -> str:
    flow = build_flow()
    auth_url, state = flow.authorization_url(access_type="offline", prompt="consent")
    _pending_flows[state] = (flow.code_verifier, phone_number)
    return auth_url


def complete_auth_flow(state: str, code: str) -> str:
    """Completes the exchange, saves credentials, and returns the phone_number that initiated it."""
    code_verifier, phone_number = _pending_flows.pop(state, (None, None))
    flow = build_flow(state=state, code_verifier=code_verifier)
    flow.fetch_token(code=code)
    save_credentials(phone_number, flow.credentials)
    return phone_number


def save_credentials(phone_number: str, creds: Credentials) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO drive_tokens (phone_number, token_json) VALUES (?, ?) "
            "ON CONFLICT(phone_number) DO UPDATE SET token_json = excluded.token_json",
            (phone_number, creds.to_json()),
        )


def load_credentials(phone_number: str) -> Optional[Credentials]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT token_json FROM drive_tokens WHERE phone_number = ?", (phone_number,)
        ).fetchone()
        if not row:
            return None
        return Credentials.from_authorized_user_info(json.loads(row["token_json"]), SCOPES)


def is_connected(phone_number: str) -> bool:
    return load_credentials(phone_number) is not None


def _find_chronicle_folder_id(phone_number: str, service) -> Optional[str]:
    if phone_number in _folder_id_cache:
        return _folder_id_cache[phone_number]
    resp = (
        service.files()
        .list(
            pageSize=1,
            fields="files(id)",
            q=(
                "mimeType = 'application/vnd.google-apps.folder' "
                f"and name = '{DRIVE_FOLDER_NAME}' and trashed = false"
            ),
        )
        .execute()
    )
    files = resp.get("files", [])
    if files:
        _folder_id_cache[phone_number] = files[0]["id"]
        return _folder_id_cache[phone_number]
    return None


def list_files(phone_number: str, limit: int = 15) -> list[dict]:
    """
    Only lists files inside the "Chronicle" folder in the person's own Drive
    -- if that folder doesn't exist yet, returns [] rather than falling back
    to scanning the whole Drive, so an unscoped account can't silently pull
    in unrelated files.
    """
    service = build("drive", "v3", credentials=load_credentials(phone_number))
    folder_id = _find_chronicle_folder_id(phone_number, service)
    if not folder_id:
        return []

    resp = (
        service.files()
        .list(
            pageSize=limit,
            fields="files(id, name, mimeType)",
            q=(
                f"'{folder_id}' in parents "
                "and mimeType != 'application/vnd.google-apps.folder' and trashed = false"
            ),
            orderBy="modifiedTime desc",
        )
        .execute()
    )
    return resp.get("files", [])


# Google-native docs have no raw bytes -- they must be exported to a real format first.
GOOGLE_EXPORT_MIME = {
    "application/vnd.google-apps.document": "application/pdf",
    "application/vnd.google-apps.spreadsheet": "text/csv",
}


def fetch_file(phone_number: str, file_id: str, mime_type: str) -> tuple[bytes, str]:
    service = build("drive", "v3", credentials=load_credentials(phone_number))

    if mime_type in GOOGLE_EXPORT_MIME:
        export_mime = GOOGLE_EXPORT_MIME[mime_type]
        data = service.files().export(fileId=file_id, mimeType=export_mime).execute()
        return data, export_mime

    data = service.files().get_media(fileId=file_id).execute()
    return data, mime_type
