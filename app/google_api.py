import base64
import binascii
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from html import unescape
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE = "https://www.googleapis.com"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
CALENDAR = f"{GOOGLE}/calendar/v3"
DRIVE = f"{GOOGLE}/drive/v3"
DATA_SCOPES = {
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
}
SCOPES = " ".join(["openid", "email", *sorted(DATA_SCOPES)])


class GoogleError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        super().__init__(detail)


def http_request(client, method, url, *, missing_ok=False, **options):
    try:
        response = client.request(method, url, **options)
    except httpx.RequestError as error:
        raise GoogleError(503, "Google did not respond. CompanionOS will try again.") from error
    status = response.status_code
    if missing_ok and status == 404:
        return None
    if status == 401:
        raise GoogleError(status, "Google access expired. Reconnect this account.")
    if status == 403:
        raise GoogleError(status, "Google denied access. Check the enabled APIs and granted permissions.")
    if status == 429:
        raise GoogleError(status, "Google is rate limiting this account. Try again shortly.")
    if status >= 500:
        raise GoogleError(status, "Google is temporarily unavailable.")
    if not response.is_success:
        raise GoogleError(status, "Google could not complete this request.")
    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError as error:
        raise GoogleError(502, "Google returned an unreadable response.") from error


def clean_text(value, limit=500):
    return re.sub(r"\s+", " ", unescape(str(value or ""))).strip()[:limit]


def whatsapp_mail_text(subject, snippet):
    """Build a short notification without forwarding authentication codes or raw links."""
    auth_mail = re.search(
        r"\b(?:otp|2fa|mfa|one[- ]time|verification code|security code|sign[- ]?in code|"
        r"password reset|recovery code|login code|passcode)\b",
        f"{subject} {snippet}", re.IGNORECASE,
    )
    subject = clean_text(subject, 200)
    if auth_mail:
        subject = re.sub(r"\b[0-9]{4,10}\b", "[code]", subject)
        return subject, "Authentication details are available in Gmail."
    return subject, clean_text(re.sub(r"https?://[^\s<>]+", "[link]", snippet), 350)


def safe_google_link(url):
    try:
        parsed = urlsplit(url or "")
    except ValueError:
        return None
    if parsed.scheme == "https" and parsed.hostname in {
        "docs.google.com", "drive.google.com", "calendar.google.com",
    }:
        return parsed.geturl()
    return None


def message_summary(data):
    headers = {item["name"].lower(): item.get("value", "") for item in data.get("payload", {}).get("headers", [])}
    labels = set(data.get("labelIds", []))
    return {
        "message_id": data["id"],
        "subject": clean_text(headers.get("subject")) or "(No subject)",
        "sender": clean_text(headers.get("from")) or "(Unknown sender)",
        "snippet": clean_text(data.get("snippet"), 1000),
        "received": datetime.fromtimestamp(int(data.get("internalDate", 0)) / 1000, tz=UTC),
        "important": bool(labels & {"IMPORTANT", "STARRED"}),
        "incoming": not bool(labels & {"SENT", "DRAFT", "SPAM", "TRASH"}),
        "unread": "UNREAD" in labels,
    }


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head"}:
            self.hidden += 1
        if tag in {"br", "p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "head"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def message_body(part):
    plain = []
    html_parts = []
    stack = [part]
    while stack:
        current = stack.pop()
        stack.extend(reversed(current.get("parts", [])))
        kind = current.get("mimeType", "")
        raw = current.get("body", {}).get("data")
        if not raw or current.get("filename") or kind not in {"text/plain", "text/html"}:
            continue
        try:
            charset = re.search(
                r"charset\s*=\s*[\"']?([\w.-]+)",
                next((header.get("value", "") for header in current.get("headers", [])
                      if header.get("name", "").lower() == "content-type"), ""),
                re.IGNORECASE,
            )
            encoded = raw[:160_000]
            text = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            try:
                text = text.decode(charset[1] if charset else "utf-8", "replace")
            except LookupError:
                text = text.decode("utf-8", "replace")
        except (binascii.Error, ValueError):
            continue
        if kind == "text/plain":
            plain.append(text)
        else:
            parser = PlainHTML()
            parser.feed(text)
            html_parts.append("".join(parser.parts))
    return "\n\n".join(plain or html_parts).strip()[:80_000]


class GoogleAPI:
    def __init__(self, client, token):
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}"}

    def get(self, root, path, params=None, *, missing_ok=False):
        return http_request(
            self.client, "GET", f"{root}/{path}", params=params,
            headers=self.headers, missing_ok=missing_ok,
        )

    def profile(self):
        return self.get(GMAIL, "profile")

    def message(self, message_id, *, full=False):
        params = {"format": "full"}
        if not full:
            params["fields"] = "id,labelIds,snippet,internalDate,payload(headers(name,value))"
        data = self.get(GMAIL, f"messages/{quote(message_id, safe='')}", params, missing_ok=True)
        if data is None:
            return None
        item = message_summary(data)
        if full:
            item["body"] = message_body(data.get("payload", {})) or item["snippet"]
        return item

    def messages(self, ids):
        ids = list(dict.fromkeys(ids))
        if not ids:
            return []
        with ThreadPoolExecutor(max_workers=min(5, len(ids))) as workers:
            return [item for item in workers.map(self.message, ids) if item is not None]

    def mail_page(self, query="", cursor=""):
        params = {"maxResults": 20}
        if query:
            params["q"] = query
            if re.search(r"\bin:(?:anywhere|spam|trash)\b", query, re.IGNORECASE):
                params["includeSpamTrash"] = "true"
        if cursor:
            params["pageToken"] = cursor
        result = self.get(GMAIL, "messages", params)
        items = self.messages([message["id"] for message in result.get("messages", [])])
        return {"items": items, "next_cursor": result.get("nextPageToken")}

    def history(self, history_id, cursor):
        params = {
            "startHistoryId": history_id, "maxResults": 20,
            "historyTypes": ["messageAdded", "labelAdded"],
        }
        if cursor:
            params["pageToken"] = cursor
        return self.get(GMAIL, "history", params, missing_ok=True)

    def files(self, query="", cursor=""):
        params = {
            "q": "trashed = false", "pageSize": 30, "orderBy": "modifiedTime desc",
            "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
            "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,webViewLink)",
        }
        if query:
            escaped = query.replace("\\", "\\\\").replace("'", "\\'")
            params["q"] += f" and name contains '{escaped}'"
        if cursor:
            params["pageToken"] = cursor
        result = self.get(DRIVE, "files", params)
        return {
            "items": [
                {"id": item["id"], "title": item.get("name", "(Untitled file)"),
                 "kind": item.get("mimeType", ""), "modified": item.get("modifiedTime"),
                 "url": safe_google_link(item.get("webViewLink"))}
                for item in result.get("files", [])
            ],
            "next_cursor": result.get("nextPageToken"),
        }

    def drive_checkpoint(self):
        return self.get(DRIVE, "changes/startPageToken").get("startPageToken")

    def drive_changes(self, token):
        return self.get(DRIVE, "changes", {
            "pageToken": token, "pageSize": 50, "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
            "fields": "nextPageToken,newStartPageToken,changes(fileId,removed,time,file(name,trashed))",
        }, missing_ok=True)

    def calendars(self, cursor=""):
        params = {
            "maxResults": 100, "minAccessRole": "reader",
            "fields": "nextPageToken,items(id,summary,summaryOverride,primary,selected,timeZone)",
        }
        if cursor:
            params["pageToken"] = cursor
        response = self.get(CALENDAR, "users/me/calendarList", params)
        return {
            "items": [
                {"id": row["id"], "title": row.get("summaryOverride") or row.get("summary") or "Calendar",
                 "primary": row.get("primary", False), "selected": row.get("selected", False),
                 "timezone": row.get("timeZone", "UTC")}
                for row in response.get("items", [])
            ],
            "next_cursor": response.get("nextPageToken"),
        }

    def events(self, calendar_id="primary", days=30, cursor="", *, starts=None):
        starts = starts or datetime.now(UTC)
        params = {
            "timeMin": starts.isoformat(),
            "timeMax": (starts + timedelta(days=days)).isoformat(),
            "singleEvents": "true", "orderBy": "startTime", "maxResults": 50,
            "fields": "nextPageToken,items(id,summary,status,start,end,htmlLink,location)",
        }
        if cursor:
            params["pageToken"] = cursor
        result = self.get(CALENDAR, f"calendars/{quote(calendar_id, safe='')}/events", params)
        return {
            "items": [
                {"id": item["id"], "title": item.get("summary") or "(Untitled event)",
                 "start": item.get("start", {}).get("dateTime") or item.get("start", {}).get("date"),
                 "end": item.get("end", {}).get("dateTime") or item.get("end", {}).get("date"),
                 "location": item.get("location", ""), "url": safe_google_link(item.get("htmlLink"))}
                for item in result.get("items", []) if item.get("status") != "cancelled"
            ],
            "next_cursor": result.get("nextPageToken"),
        }
