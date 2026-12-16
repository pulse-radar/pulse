"""Minimal Google REST client (OAuth, Drive v3, Calendar v3, Gmail v1) over httpx.

No Google SDK: only the handful of calls automatic capture needs. Tests replace the HTTP
transport with `set_transport(httpx.MockTransport(...))`.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlencode

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
DRIVE = "https://www.googleapis.com/drive/v3"
CALENDAR = "https://www.googleapis.com/calendar/v3"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"

SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
)

_transport: httpx.AsyncBaseTransport | None = None


def set_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    global _transport
    _transport = transport


class GoogleError(Exception):
    def __init__(self, status: int, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.reason = reason

    @property
    def auth_revoked(self) -> bool:
        return self.status in (400, 401) and self.reason in ("invalid_grant", "unauthorized_client", "invalid_token")


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=_transport, timeout=httpx.Timeout(20.0))


def _raise_for(resp: httpx.Response) -> None:
    if resp.status_code < 400:
        return
    reason = None
    message = resp.text[:300]
    try:
        body = resp.json()
        if isinstance(body.get("error"), str):
            reason = body["error"]
            message = body.get("error_description") or reason
        elif isinstance(body.get("error"), dict):
            err = body["error"]
            message = err.get("message", message)
            errors = err.get("errors") or []
            reason = (errors[0].get("reason") if errors else None) or err.get("status")
    except ValueError:
        pass
    raise GoogleError(resp.status_code, message, reason)


def authorization_url(client_id: str, redirect_uri: str, state: str, login_hint: str | None = None) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        # Always show the account chooser (the Google account may differ from the PULSE login)
        # and the consent screen (which is what returns a refresh token).
        "prompt": "select_account consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    if login_hint:
        params["login_hint"] = login_hint
    return f"{AUTH_URL}?{urlencode(params)}"


async def exchange_code(client_id: str, client_secret: str, redirect_uri: str, code: str) -> dict[str, Any]:
    async with _client() as c:
        resp = await c.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    _raise_for(resp)
    return resp.json()


async def refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
    async with _client() as c:
        resp = await c.post(
            TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    _raise_for(resp)
    return resp.json()


async def revoke(token: str) -> None:
    async with _client() as c:
        await c.post(REVOKE_URL, params={"token": token})


def _ms(dt_value: datetime) -> int:
    return int(dt_value.timestamp() * 1000)


def from_ms(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=UTC)
    except (TypeError, ValueError):
        return None


class GoogleApi:
    """Calls made with one person's access token."""

    def __init__(self, access_token: str) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def _get(self, url: str, params: dict | list | None = None) -> dict[str, Any]:
        async with _client() as c:
            resp = await c.get(url, params=params, headers=self._headers)
        _raise_for(resp)
        return resp.json()

    async def _get_bytes(self, url: str, params: dict | None = None, max_bytes: int = 5_000_000) -> bytes:
        async with _client() as c:
            resp = await c.get(url, params=params, headers=self._headers)
        _raise_for(resp)
        return resp.content[:max_bytes]

    async def _post(self, url: str, json_body: dict | None = None, params: dict | None = None) -> dict[str, Any]:
        async with _client() as c:
            resp = await c.post(url, json=json_body or {}, params=params, headers=self._headers)
        _raise_for(resp)
        return resp.json() if resp.content else {}

    async def userinfo(self) -> dict[str, Any]:
        return await self._get(USERINFO_URL)

    # ------------------------------------------------------------------ Drive
    async def drive_file(self, file_id: str) -> dict[str, Any]:
        return await self._get(
            f"{DRIVE}/files/{quote(file_id, safe='')}",
            {"fields": "id,name,mimeType,parents,webViewLink,trashed,modifiedTime,version", "supportsAllDrives": "true"},
        )

    async def drive_start_page_token(self) -> str:
        return (await self._get(f"{DRIVE}/changes/startPageToken", {"supportsAllDrives": "true"}))["startPageToken"]

    async def drive_changes(self, page_token: str) -> dict[str, Any]:
        return await self._get(
            f"{DRIVE}/changes",
            {
                "pageToken": page_token,
                "pageSize": "100",
                "spaces": "drive",
                "includeRemoved": "false",
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
                "fields": "nextPageToken,newStartPageToken,changes(fileId,removed,"
                "file(id,name,mimeType,parents,modifiedTime,webViewLink,trashed,version,md5Checksum,size))",
            },
        )

    async def drive_export_text(self, file_id: str, mime: str = "text/plain") -> str:
        raw = await self._get_bytes(f"{DRIVE}/files/{quote(file_id, safe='')}/export", {"mimeType": mime})
        return raw.decode("utf-8", errors="replace")

    async def drive_download(self, file_id: str, max_bytes: int) -> bytes:
        return await self._get_bytes(
            f"{DRIVE}/files/{quote(file_id, safe='')}", {"alt": "media", "supportsAllDrives": "true"}, max_bytes
        )

    async def drive_watch(self, page_token: str, channel_id: str, address: str, token: str, ttl: timedelta) -> dict:
        return await self._post(
            f"{DRIVE}/changes/watch",
            {"id": channel_id, "type": "web_hook", "address": address, "token": token,
             "expiration": _ms(datetime.now(UTC) + ttl)},
            params={"pageToken": page_token, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"},
        )

    async def drive_file_watch(self, file_id: str, channel_id: str, address: str, token: str, ttl: timedelta) -> dict:
        return await self._post(
            f"{DRIVE}/files/{quote(file_id, safe='')}/watch",
            {"id": channel_id, "type": "web_hook", "address": address, "token": token,
             "expiration": _ms(datetime.now(UTC) + ttl)},
            params={"supportsAllDrives": "true"},
        )

    async def drive_stop(self, channel_id: str, resource_id: str) -> None:
        await self._post(f"{DRIVE}/channels/stop", {"id": channel_id, "resourceId": resource_id})

    # --------------------------------------------------------------- Calendar
    async def calendar_events(self, calendar_id: str, sync_token: str | None, page_token: str | None) -> dict:
        params: dict[str, str] = {"singleEvents": "true", "showDeleted": "true", "maxResults": "250"}
        if sync_token:
            params["syncToken"] = sync_token
        if page_token:
            params["pageToken"] = page_token
        return await self._get(f"{CALENDAR}/calendars/{quote(calendar_id, safe='')}/events", params)

    async def calendar_watch(self, calendar_id: str, channel_id: str, address: str, token: str, ttl: timedelta) -> dict:
        return await self._post(
            f"{CALENDAR}/calendars/{quote(calendar_id, safe='')}/events/watch",
            {"id": channel_id, "type": "web_hook", "address": address, "token": token,
             "params": {"ttl": str(int(ttl.total_seconds()))}},
        )

    async def calendar_stop(self, channel_id: str, resource_id: str) -> None:
        await self._post(f"{CALENDAR}/channels/stop", {"id": channel_id, "resourceId": resource_id})

    # ------------------------------------------------------------------ Gmail
    async def gmail_labels(self) -> list[dict[str, Any]]:
        return (await self._get(f"{GMAIL}/labels")).get("labels", [])

    async def gmail_profile(self) -> dict[str, Any]:
        return await self._get(f"{GMAIL}/profile")

    async def gmail_watch(self, topic: str, label_id: str) -> dict[str, Any]:
        return await self._post(
            f"{GMAIL}/watch", {"topicName": topic, "labelIds": [label_id], "labelFilterBehavior": "include"}
        )

    async def gmail_stop(self) -> None:
        await self._post(f"{GMAIL}/stop")

    async def gmail_history(self, start_history_id: str, label_id: str, page_token: str | None) -> dict[str, Any]:
        params: list[tuple[str, str]] = [
            ("startHistoryId", start_history_id),
            ("labelId", label_id),
            ("historyTypes", "labelAdded"),
            ("historyTypes", "messageAdded"),
            ("maxResults", "100"),
        ]
        if page_token:
            params.append(("pageToken", page_token))
        return await self._get(f"{GMAIL}/history", params)

    async def gmail_message(self, message_id: str) -> dict[str, Any]:
        return await self._get(f"{GMAIL}/messages/{quote(message_id, safe='')}", {"format": "full"})


def b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
