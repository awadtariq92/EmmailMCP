"""Microsoft Graph client: device-code auth, list today's mail, send mail."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import msal

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
SCOPES = ["Mail.Read", "Mail.Send"]
CACHE_PATH = Path.home() / ".cache" / "emmail-mcp" / "token-cache.json"


def _load_app() -> msal.PublicClientApplication:
    client_id = os.environ.get("MS_CLIENT_ID")
    if not client_id:
        raise RuntimeError("MS_CLIENT_ID environment variable is required")
    tenant = os.environ.get("MS_TENANT_ID", "consumers")
    authority = f"https://login.microsoftonline.com/{tenant}"

    cache = msal.SerializableTokenCache()
    if CACHE_PATH.exists():
        cache.deserialize(CACHE_PATH.read_text())

    return msal.PublicClientApplication(client_id, authority=authority, token_cache=cache)


def _persist_cache(app: msal.PublicClientApplication) -> None:
    cache = app.token_cache
    if cache.has_state_changed:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(cache.serialize())


def _acquire_token() -> str:
    app = _load_app()
    accounts = app.get_accounts()
    result: dict[str, Any] | None = None
    if accounts:
        result = app.acquire_token_silent(SCOPES, account=accounts[0])
    if not result:
        flow = app.initiate_device_flow(scopes=SCOPES)
        if "user_code" not in flow:
            raise RuntimeError(f"Failed to start device flow: {flow}")
        # Device flow prompts must reach the user; MCP servers use stdout for
        # protocol traffic, so write to stderr.
        print(
            f"\n[emmail-mcp] Sign in at {flow['verification_uri']} with code: {flow['user_code']}\n",
            file=sys.stderr,
            flush=True,
        )
        result = app.acquire_token_by_device_flow(flow)
    _persist_cache(app)
    if "access_token" not in result:
        raise RuntimeError(f"Authentication failed: {result.get('error_description', result)}")
    return result["access_token"]


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {_acquire_token()}",
        "Content-Type": "application/json",
    }


def list_todays_emails(folder: str = "Inbox", top: int = 100) -> list[dict[str, Any]]:
    start = (
        datetime.now(tz=timezone.utc)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    url = f"{GRAPH_BASE}/me/mailFolders/{folder}/messages"
    params = {
        "$filter": f"receivedDateTime ge {start}",
        "$select": "id,subject,from,bodyPreview,receivedDateTime,isRead,webLink",
        "$top": str(top),
        "$orderby": "receivedDateTime desc",
    }
    response = httpx.get(url, params=params, headers=_headers(), timeout=30)
    response.raise_for_status()
    return response.json().get("value", [])


def send_email(to: str, subject: str, body_html: str) -> None:
    url = f"{GRAPH_BASE}/me/sendMail"
    payload = {
        "message": {
            "subject": subject,
            "body": {"contentType": "HTML", "content": body_html},
            "toRecipients": [{"emailAddress": {"address": to}}],
        },
        "saveToSentItems": True,
    }
    response = httpx.post(url, json=payload, headers=_headers(), timeout=30)
    response.raise_for_status()
