import base64
import hashlib
import hmac
import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app import db, main
from app.google_api import DATA_SCOPES
from app.google_service import digest

ORIGIN = "http://localhost:3000"
OWNER = "440123456789"
PHONE_ID = "12345"
APP_SECRET = "test-only-meta-app-secret"
REQUEST = {"X-LifeOS-Request": "1", "Origin": ORIGIN}


class Providers:
    def __init__(self):
        self.history = False
        self.checkpoints = []
        self.sent = []
        self.challenge = ""
        self.fail_next_send = False
        self.resolved = []

    def response(self, request):
        path = request.url.path
        query = request.url.params
        upstream = request.url.host
        if upstream == "oauth2.googleapis.com" and path == "/token":
            form = parse_qs(request.content.decode())
            if "code" in form:
                verifier = form["code_verifier"][0]
                assert base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=") == self.challenge
                key = form["code"][0]
                return httpx.Response(200, json={
                    "access_token": f"access-{key}", "refresh_token": f"refresh-{key}",
                    "scope": " ".join(DATA_SCOPES), "expires_in": 3600,
                })
            token = form["refresh_token"][0]
            self.resolved.append(token)
            return httpx.Response(200, json={"access_token": f"access-{token.removeprefix('refresh-')}", "expires_in": 3600})
        if upstream == "oauth2.googleapis.com" and path == "/revoke":
            return httpx.Response(200, json={})
        if upstream == "graph.facebook.com":
            if self.fail_next_send:
                self.fail_next_send = False
                return httpx.Response(429, json={})
            self.sent.append(json.loads(request.content))
            return httpx.Response(200, json={"messages": [{"id": f"provider-confirmed-{len(self.sent)}"}]})

        account = request.headers["authorization"].removeprefix("Bearer access-")
        if path == "/oauth2/v3/userinfo":
            return httpx.Response(200, json={
                "sub": f"sub-{account}", "email": f"{account}@example.com", "email_verified": True,
            })
        if path.endswith("/profile"):
            return httpx.Response(200, json={"historyId": "100"})
        if path.endswith("/history"):
            self.checkpoints.append((account, query["startHistoryId"]))
            change = self.history and query["startHistoryId"] == "100"
            return httpx.Response(200, json={
                "historyId": "200" if change or query["startHistoryId"] == "200" else "100",
                "history": [{"messagesAdded": [{"message": {"id": "new-mail"}}]}] if change else [],
            })
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "existing-mail"}], "nextPageToken": "sample-page"})
        if "/messages/" in path:
            item_id = path.rsplit("/", 1)[1]
            return httpx.Response(200, json={
                "id": item_id, "internalDate": "1797292800000", "labelIds": ["INBOX", "IMPORTANT"],
                "snippet": f"Excerpt for {account}", "payload": {
                    "mimeType": "text/plain",
                    "headers": [{"name": "From", "value": "Supervisor <sender@example.com>"},
                                {"name": "Subject", "value": f"{account} {item_id}"}],
                    "body": {"data": base64.urlsafe_b64encode(b"Full message text").decode()},
                },
            })
        if path.endswith("/drive/v3/files"):
            return httpx.Response(200, json={"files": [
                {"id": "file1", "name": f"Research notes for {account}", "webViewLink": "https://drive.google.com/open?id=file1"}
            ]})
        if path.endswith("/calendarList"):
            return httpx.Response(200, json={"items": [{"id": "primary", "summary": "Work", "primary": True}]})
        if path.endswith("/events"):
            return httpx.Response(200, json={"items": [
                {"id": "meeting", "summary": f"Meeting for {account}", "start": {"date": "2026-12-20"},
                 "end": {"date": "2026-12-21"}, "htmlLink": "https://calendar.google.com/calendar/"}
            ]})
        raise AssertionError(f"Unexpected test provider request: {upstream}{path}")


@pytest.fixture
def integration(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'integrations.db'}"
    engine = create_engine(url)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db, "DATABASE_URL", url)
    monkeypatch.setattr(main, "Session", sessions)
    values = {
        "LIFEOS_OWNER_TOKEN": "integration-test-owner-token-over-24",
        "LIFEOS_GOOGLE_CLIENT_ID": "oauth-test-client",
        "LIFEOS_GOOGLE_CLIENT_SECRET": "oauth-test-secret",
        "LIFEOS_GOOGLE_REDIRECT_URI": f"{ORIGIN}/v1/google/callback",
        "LIFEOS_INTEGRATION_KEY": Fernet.generate_key().decode(),
        "LIFEOS_GOOGLE_ACTIVITY_ALERTS": "0", "LIFEOS_INTEGRATION_WORKERS": "0",
        "LIFEOS_WHATSAPP_APP_SECRET": APP_SECRET,
        "LIFEOS_WHATSAPP_VERIFY_TOKEN": "test-webhook-token-for-lifeos",
        "LIFEOS_WHATSAPP_ACCESS_TOKEN": "test-whatsapp-access-token",
        "LIFEOS_WHATSAPP_PHONE_ID": PHONE_ID,
        "LIFEOS_WHATSAPP_OWNER_NUMBER": OWNER,
        "LIFEOS_WHATSAPP_TEMPLATE": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    for name in ["LIFEOS_TRUSTED_PREVIEW", "LIFEOS_DEMO", "LIFEOS_SECURE_COOKIE"]:
        monkeypatch.delenv(name, raising=False)
    command.upgrade(Config("alembic.ini"), "head")
    provider = Providers()
    with TestClient(main.app, base_url=ORIGIN) as client:
        assert client.post("/v1/session", headers=REQUEST, json={"token": values["LIFEOS_OWNER_TOKEN"]}).status_code == 200
        services = main.app.state.integrations
        with httpx.Client(transport=httpx.MockTransport(provider.response)) as mock:
            services.google.client = mock
            services.whatsapp.client = mock
            yield client, services, provider, sessions
    engine.dispose()


def connect(client, provider, key, account_id=None):
    response = client.post("/v1/google/authorize", headers=REQUEST, json={"account_id": account_id})
    assert response.status_code == 200
    url = urlsplit(response.json()["url"])
    assert url.hostname == "accounts.google.com"
    query = parse_qs(url.query)
    assert query["access_type"] == ["offline"]
    assert query["code_challenge_method"] == ["S256"]
    provider.challenge = query["code_challenge"][0]
    result = client.get("/v1/google/callback", params={
        "state": query["state"][0], "code": key,
    }, follow_redirects=False)
    assert result.status_code == 303
    assert "google=connected" in result.headers["location"]
    return query["state"][0]


def signed_message(client, text, message_id="meta-1", *, sender=OWNER, phone=PHONE_ID, valid=True):
    payload = {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "metadata": {"phone_number_id": phone}, "messages": [{
            "id": message_id, "timestamp": str(int(db.now().timestamp())),
            "from": sender, "type": "text", "text": {"body": text},
        }],
    }}]}]}
    raw = json.dumps(payload).encode()
    signature = hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest() if valid else "wrong"
    return client.post("/v1/whatsapp/webhook", content=raw, headers={"X-Hub-Signature-256": f"sha256={signature}"})


def test_google_three_accounts_and_read_only_views(integration):
    client, services, provider, sessions = integration
    assert client.post("/v1/google/authorize", headers={"X-LifeOS-Request": "1", "Origin": "http://bad.invalid"}, json={}).status_code == 409
    state = connect(client, provider, "work")
    connect(client, provider, "research")
    connect(client, provider, "personal")
    assert client.post("/v1/google/authorize", headers=REQUEST, json={}).status_code == 409
    replayed = client.get("/v1/google/callback", params={"state": state, "code": "work"}, follow_redirects=False)
    assert "google=error" in replayed.headers["location"]

    response = client.get("/v1/connections")
    accounts = response.json()["google"]["accounts"]
    assert [item["email"] for item in accounts] == ["personal@example.com", "research@example.com", "work@example.com"]
    assert "access-" not in response.text and "refresh-" not in response.text
    account = accounts[0]["id"]
    with sessions.begin() as session:
        stored = session.get(db.GoogleAccount, account)
        assert "refresh-personal" not in stored.refresh_secret
        stored.access_expires = db.now()
    mail = client.get(f"/v1/google/accounts/{account}/mail", params={"q": "from:sender@example.com"}).json()
    assert mail["items"][0]["subject"] == "personal existing-mail"
    assert mail["next_cursor"] == "sample-page"
    assert provider.resolved == ["refresh-personal"]
    detail = client.get(f"/v1/google/accounts/{account}/mail/existing-mail").json()
    assert detail["body"] == "Full message text"
    assert client.post(f"/v1/google/accounts/{account}/mail/existing-mail/save", headers=REQUEST).status_code == 204
    assert client.get("/v1/google/important").json()["items"][0]["manually_saved"] is True
    assert client.get(f"/v1/google/accounts/{account}/drive").json()["items"][0]["title"] == "Research notes for personal"
    agenda = client.get("/v1/google/agenda").json()
    assert {item["title"] for item in agenda["items"]} == {"Meeting for personal", "Meeting for research", "Meeting for work"}


def test_mail_history_saves_importance_and_sends_only_new_mail(integration):
    client, services, provider, sessions = integration
    connect(client, provider, "work")
    account = services.google.accounts()[0]["id"]
    services.google.sync(account)
    assert len(services.google.inbox()["items"]) == 1
    assert services.whatsapp.due() == []
    provider.history = True
    for _ in range(2):
        assert client.post(f"/v1/google/accounts/{account}/sync", headers=REQUEST).status_code == 202
        services.google.sync(account)
    assert provider.checkpoints[-2:] == [("work", "100"), ("work", "200")]
    [alert] = services.whatsapp.due()
    services.whatsapp.deliver(alert)
    with sessions() as session:
        job = session.get(db.WhatsAppJob, alert)
        assert job.status == "waiting"
        assert "new-mail" in job.message and "Excerpt for work" in job.message
    assert provider.sent == []

    assert signed_message(client, "Important mail").status_code == 200
    for job_id in services.whatsapp.due():
        services.whatsapp.deliver(job_id)
    assert len(provider.sent) == 2
    assert {item["to"] for item in provider.sent} == {OWNER}
    assert "Excerpt for work" in provider.sent[1]["text"]["body"]
    assert len(services.google.inbox()["items"]) == 2
    assert client.delete(f"/v1/google/accounts/{account}", headers=REQUEST).status_code == 204
    assert services.google.inbox()["items"] == []


def test_whatsapp_webhook_rejects_invalid_senders_and_retries_reply_only(integration):
    client, services, provider, sessions = integration
    verify = client.get("/v1/whatsapp/webhook", params={
        "hub.mode": "subscribe", "hub.challenge": "1234", "hub.verify_token": "test-webhook-token-for-lifeos",
    })
    assert verify.text == "1234"
    assert signed_message(client, "Add task Unauthorized", valid=False).status_code == 403
    assert signed_message(client, "Add task Unauthorized", sender="1110000000").status_code == 200
    assert signed_message(client, "Add task Unauthorized", phone="100").status_code == 200
    assert services.whatsapp.due() == []

    for _ in range(2):
        assert signed_message(client, "Add task Submit research draft", message_id="unique-command").status_code == 200
    provider.fail_next_send = True
    [reply] = services.whatsapp.due()
    assert reply == digest("whatsapp:unique-command")
    services.whatsapp.deliver(reply)
    with sessions.begin() as session:
        job = session.get(db.WhatsAppJob, reply)
        assert job.attempts == 1 and job.command is None
        job.next_attempt = db.now()
    services.whatsapp.deliver(reply)
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.Task)) == 1
        assert session.get(db.WhatsAppJob, reply).status == "accepted"
    assert provider.sent[0]["text"]["body"] == "Task saved: Submit research draft"


def test_whatsapp_template_delivers_outside_conversation(integration):
    from dataclasses import replace

    client, services, provider, sessions = integration
    verify = client.get("/v1/whatsapp/webhook", params={
        "hub.mode": "subscribe", "hub.challenge": "1234", "hub.verify_token": "incorrect",
    })
    assert verify.status_code == 403
    services.whatsapp.config = replace(services.whatsapp.config, template="lifeos_notification", language="en_US")
    connect(client, provider, "research")
    account = services.google.accounts()[0]["id"]
    services.google.sync(account)
    provider.history = True
    services.google.request_sync(account)
    services.google.sync(account)
    [job_id] = services.whatsapp.due()
    services.whatsapp.deliver(job_id)
    assert provider.sent[0]["type"] == "template"
    assert provider.sent[0]["template"]["name"] == "lifeos_notification"
    summary = provider.sent[0]["template"]["components"][0]["parameters"][0]["text"]
    assert "research@example.com" in summary and "Excerpt for research" in summary
    assert "\n" not in summary
    with sessions() as session:
        assert session.get(db.WhatsAppJob, job_id).status == "accepted"


def test_whatsapp_mail_redacts_authentication_details():
    from app.google_api import whatsapp_mail_text

    title, text = whatsapp_mail_text("123456 is your Google verification code", "Visit https://example.com and enter 123456")
    assert "123456" not in title and "123456" not in text
    assert "Gmail" in text
    title, text = whatsapp_mail_text("Supervisor feedback", "Read the notes at https://example.com/document")
    assert title == "Supervisor feedback"
    assert "https://" not in text and "Read the notes" in text
