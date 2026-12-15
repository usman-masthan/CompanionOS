"""Deterministic Google and Meta doubles. Every unexpected upstream call fails closed."""
from __future__ import annotations

from urllib.parse import parse_qs

import httpx

from app.google_api import DATA_SCOPES

BASE_HISTORY = "100"


class ProviderMock:
    def __init__(self):
        self.calls = []
        self.sent = []
        self.history = {}
        self.history_checkpoint = BASE_HISTORY
        self.missing_scopes = False
        self.meta_status = 200
        self.meta_phone = "456789"
        self.drive_delta = False
        self.calendar_title = "Research review"
        self.fail_calendars = set()

    def handle(self, request):
        host = request.url.host
        path = request.url.path
        params = request.url.params
        self.calls.append((request.method, host, path))
        if host == "oauth2.googleapis.com" and path == "/token":
            data = parse_qs(request.content.decode())
            key = data.get("code", [""])[0] or data["refresh_token"][0].removeprefix("refresh-")
            scopes = sorted(DATA_SCOPES)
            if self.missing_scopes:
                scopes.pop()
            return httpx.Response(200, json={
                "access_token": f"audit-access-{key}", "refresh_token": f"refresh-{key}",
                "scope": " ".join(scopes), "expires_in": 3600,
            })
        if host == "oauth2.googleapis.com" and path == "/revoke":
            return httpx.Response(200, json={})
        if host == "graph.facebook.com":
            if request.method == "GET":
                assert request.url.params["fields"] == "id"
                assert request.headers["Authorization"].startswith("Bearer ")
                return httpx.Response(200, json={"id": self.meta_phone})
            import json

            self.sent.append(json.loads(request.content))
            if self.meta_status != 200:
                return httpx.Response(self.meta_status, json={"error": "simulated"})
            provider_id = "dummy-provider-acceptance" if len(self.sent) == 1 else f"dummy-provider-{len(self.sent)}"
            return httpx.Response(200, json={"messages": [{"id": provider_id}]})

        identity = request.headers["Authorization"].removeprefix("Bearer audit-access-")
        if host == "www.googleapis.com" and path == "/oauth2/v3/userinfo":
            return httpx.Response(200, json={
                "sub": f"audit-{identity}", "email": f"{identity}@example.test", "email_verified": True,
            })
        if host == "gmail.googleapis.com":
            if path.endswith("/profile"):
                return httpx.Response(200, json={"historyId": self.history_checkpoint})
            if path.endswith("/history"):
                key = (params.get("startHistoryId"), params.get("pageToken", ""))
                result = self.history.get(key, {"historyId": params["startHistoryId"]})
                if result == "timeout":
                    raise httpx.ReadTimeout("Simulated provider timeout", request=request)
                if result == "expired":
                    return httpx.Response(404, json={})
                return httpx.Response(200, json=result)
            if path.endswith("/messages"):
                ids = ["audit-old"] if "is:important" in params.get("q", "") else ["audit-old", "audit-plain"]
                if params.get("pageToken"):
                    ids = ["audit-second-page"]
                return httpx.Response(200, json={
                    "messages": [{"id": key} for key in ids],
                    **({"nextPageToken": "page-two"} if not params.get("pageToken") and "is:important" not in params.get("q", "") else {}),
                })
            key = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={
                "id": key, "internalDate": "1797350400000",
                "labelIds": ["INBOX"] if key == "audit-plain" else ["INBOX", "IMPORTANT", "UNREAD"],
                "snippet": "Please review the dummy research notes.",
                "payload": {"mimeType": "text/plain", "body": {"data": "QXVkaXQgZml4dHVyZSBtYWlsIGJvZHku"}, "headers": [
                    {"name": "Subject", "value": f"Audit message {key}"},
                    {"name": "From", "value": "Test sender <sender@example.test>"},
                ]},
            })
        if host == "www.googleapis.com" and path.endswith("/drive/v3/files"):
            return httpx.Response(200, json={
                "files": [{"id": "audit-file", "name": "Audit research draft",
                           "mimeType": "application/vnd.google-apps.document",
                           "webViewLink": "https://docs.google.com/document/d/audit-file/edit"}],
            })
        if host == "www.googleapis.com" and path.endswith("/changes/startPageToken"):
            return httpx.Response(200, json={"startPageToken": "drive-base"})
        if host == "www.googleapis.com" and path.endswith("/drive/v3/changes"):
            changes = [
                {"fileId": "audit-file", "file": {"name": "Audit research draft"}},
                {"fileId": "audit-file", "file": {"name": "Audit research draft, revised"}},
            ] if self.drive_delta else []
            return httpx.Response(200, json={"changes": changes, "newStartPageToken": "drive-next"})
        if host == "www.googleapis.com" and path.endswith("/calendarList"):
            return httpx.Response(200, json={"items": [
                {"id": "primary", "summary": "Audit primary calendar", "primary": True},
                {"id": "other", "summary": "Audit shared calendar", "selected": True},
            ]})
        if host == "www.googleapis.com" and path.endswith("/events"):
            calendar_id = path.split("/")[-2]
            if calendar_id in self.fail_calendars:
                return httpx.Response(403, json={})
            start = params.get("timeMin", "2026-12-15")[:10]
            return httpx.Response(200, json={"items": [{
                "id": f"event-{calendar_id}", "summary": self.calendar_title,
                "start": {"date": start}, "end": {"date": start},
            }]})
        raise AssertionError("Unexpected upstream request. The audit permits only mocked providers.")
