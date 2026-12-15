"""Isolated product, provider-contract and recovery checks with synthetic records."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
import hashlib
import hmac
import json
import os
from uuid import uuid4
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema

from app import db, main
from app.google_api import message_body, message_summary, safe_google_link, whatsapp_mail_text
from harness import HEADERS, OWNER_TOKEN, server
from provider_mock import ProviderMock

ORIGIN = "http://localhost:3000"
REQUEST = {"Origin": ORIGIN, "X-LifeOS-Request": "1"}
PHONE = "456789"
OWNER = "440123456789"
DUMMY_SIGNATURE_KEY = "audit-test-value"


@pytest.fixture
def lab(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'audit.db'}"
    pg_url = os.environ.get("LIFEOS_AUDIT_EPHEMERAL_PG")
    if pg_url:
        parsed = make_url(pg_url)
        if parsed.host != "127.0.0.1" or parsed.database != "lifeos_audit_disposable":
            raise ValueError("PostgreSQL checks require the isolated audit runner.")
        bootstrap = create_engine(parsed, hide_parameters=True)
        schema = f"audit_{uuid4().hex}"
        with bootstrap.begin() as connection:
            connection.execute(CreateSchema(schema))
        bootstrap.dispose()
        url = parsed.update_query_dict({"options": f"-csearch_path={schema}"})
    engine = create_engine(url, hide_parameters=True)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db, "DATABASE_URL", url)
    monkeypatch.setattr(main, "Session", sessions)
    for key in ("LIFEOS_TRUSTED_PREVIEW", "LIFEOS_DEMO", "LIFEOS_SECURE_COOKIE"):
        monkeypatch.delenv(key, raising=False)
    settings = {
        "LIFEOS_OWNER_TOKEN": OWNER_TOKEN, "LIFEOS_INTEGRATION_WORKERS": "0",
        "LIFEOS_GOOGLE_CLIENT_ID": "audit-client",
        "LIFEOS_GOOGLE_CLIENT_SECRET": "dummy-oauth-settings",
        "LIFEOS_GOOGLE_REDIRECT_URI": f"{ORIGIN}/v1/google/callback",
        "LIFEOS_INTEGRATION_KEY": Fernet.generate_key().decode(),
        "LIFEOS_GOOGLE_ACTIVITY_ALERTS": "0",
        "LIFEOS_WHATSAPP_APP_SECRET": DUMMY_SIGNATURE_KEY,
        "LIFEOS_WHATSAPP_VERIFY_TOKEN": "audit-test-verify-token-value",
        "LIFEOS_WHATSAPP_ACCESS_TOKEN": "audit-test-access-value",
        "LIFEOS_WHATSAPP_PHONE_ID": PHONE, "LIFEOS_WHATSAPP_OWNER_NUMBER": OWNER,
        "LIFEOS_WHATSAPP_TEMPLATE": "",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    command.upgrade(Config("alembic.ini"), "head")
    mock = ProviderMock()
    with TestClient(main.app, base_url=ORIGIN) as client:
        assert client.post("/v1/session", headers=REQUEST, json={"token": OWNER_TOKEN}).status_code == 200
        services = main.app.state.integrations
        with httpx.Client(transport=httpx.MockTransport(mock.handle)) as provider:
            services.google.client = provider
            services.whatsapp.client = provider
            yield client, services, mock, sessions
    engine.dispose()


def callback(client, name, *, account=None):
    started = client.post("/v1/google/authorize", headers=REQUEST, json={"account_id": account})
    assert started.status_code == 200
    request = urlsplit(started.json()["url"])
    fields = parse_qs(request.query)
    assert request.hostname == "accounts.google.com"
    assert fields["code_challenge_method"] == ["S256"]
    assert fields["redirect_uri"] == [f"{ORIGIN}/v1/google/callback"]
    assert all("/auth/" not in scope or "readonly" in scope for scope in fields["scope"][0].split())
    return client.get("/v1/google/callback", params={"code": name, "state": fields["state"][0]}, follow_redirects=False)


def connect(client, name):
    response = callback(client, name)
    assert response.status_code == 303
    assert "google=connected" in response.headers["location"]
    accounts = client.get("/v1/connections").json()["google"]["accounts"]
    return next(account["id"] for account in accounts if account["email"] == f"{name}@example.test")


def notify(client, message, identifier, *, phone=PHONE, owner=OWNER, stamp=None):
    packet = {
        "object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
            "metadata": {"phone_number_id": phone},
            "messages": [{"id": identifier, "from": owner, "type": "text",
                          "timestamp": str(int((stamp or db.now()).timestamp())), "text": {"body": message}}],
        }}]}],
    }
    raw = json.dumps(packet).encode()
    digest = hmac.new(DUMMY_SIGNATURE_KEY.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/v1/whatsapp/webhook", content=raw, headers={"X-Hub-Signature-256": f"sha256={digest}"})


@pytest.mark.parametrize("payload", [
    {"title": "  "}, {"title": "Task", "category": "unknown"}, {"title": "Task", "priority": "urgent"},
    {"title": "Task", "due": "2027-02-31"}, {"title": "Task", "unsupported": True},
])
def test_invalid_task_input_does_not_write(lab, payload):
    client, _, _, sessions = lab
    result = client.post("/v1/tasks", json=payload, headers=REQUEST)
    assert result.status_code == 422
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.Task)) == 0
        assert session.scalar(select(func.count()).select_from(db.Audit)) == 0


def test_record_boundary_accepts_maximum_and_rejects_larger_values(lab):
    client, _, _, _ = lab
    accepted = client.post("/v1/tasks", headers=REQUEST, json={"title": "x" * 160, "notes": "y" * 5000})
    assert accepted.status_code == 201
    assert client.post("/v1/tasks", headers=REQUEST, json={"title": "x" * 161}).status_code == 422
    assert client.post("/v1/tasks", headers=REQUEST, json={"title": "x", "notes": "y" * 5001}).status_code == 422
    assert client.patch("/v1/tasks/does-not-exist", headers=REQUEST, json={"title": "No task"}).status_code == 404
    assert client.get("/v1/tasks").headers["cache-control"] == "no-store"


def test_anonymous_access_and_wrong_origin_are_rejected(lab):
    client, services, providers, _ = lab
    account_id = connect(client, "audit")
    with TestClient(main.app, base_url=ORIGIN) as anonymous:
        for path in (
            "/v1/dashboard", "/v1/tasks", "/v1/export", "/v1/connections", "/v1/google/important",
            f"/v1/google/accounts/{account_id}/drive", "/download/lifeos-source.zip",
        ):
            assert anonymous.get(path).status_code == 401, path
    before = len(providers.calls)
    assert client.post("/v1/google/authorize", headers={**REQUEST, "Origin": "http://invalid.example.test"}, json={}).status_code == 409
    assert len(providers.calls) == before
    assert services.google.accounts()[0]["email"] == "audit@example.test"


def test_incomplete_oauth_permissions_leave_no_account(lab):
    client, services, provider, _ = lab
    provider.missing_scopes = True
    response = callback(client, "audit")
    assert response.status_code == 303
    summary = parse_qs(urlsplit(response.headers["location"]).query)
    assert summary["google"] == ["error"]
    assert "Grant CompanionOS access" in summary["message"][0]
    assert services.google.accounts() == []
    assert [call[2] for call in provider.calls] == ["/token"]


def test_reconnection_binds_to_original_google_identity(lab):
    client, services, _, _ = lab
    linked = connect(client, "original")
    response = callback(client, "different", account=linked)
    message = parse_qs(urlsplit(response.headers["location"]).query)
    assert message["google"] == ["error"]
    assert "original Google account" in message["message"][0]
    assert [row["email"] for row in services.google.accounts()] == ["original@example.test"]


def test_mail_history_timeout_preserves_checkpoint_and_retries_without_duplicate(lab):
    client, services, provider, sessions = lab
    account = connect(client, "audit")
    services.google.sync(account)
    assert [row["message_id"] for row in services.google.inbox()["items"]] == ["audit-old"]

    provider.history[("100", "")] = {
        "historyId": "200", "nextPageToken": "second",
        "history": [{"messagesAdded": [{"message": {"id": "audit-new-a"}}]}],
    }
    provider.history[("100", "second")] = "timeout"
    services.google.request_sync(account)
    services.google.sync(account)
    services.google.request_sync(account)
    services.google.sync(account)

    with sessions() as session:
        state = session.get(db.GoogleAccount, account)
        assert state.cursors["history"] == "100"
        assert state.cursors["history_page"] == "second"
        assert state.next_poll > db.now()
        assert "did not respond" in state.error
    assert len(services.whatsapp.due()) == 1

    provider.history[("100", "second")] = {
        "historyId": "200", "history": [{"messagesAdded": [
            {"message": {"id": "audit-new-a"}}, {"message": {"id": "audit-new-b"}},
        ]}],
    }
    services.google.request_sync(account)
    services.google.sync(account)
    assert len(services.whatsapp.due()) == 2
    with sessions() as session:
        state = session.get(db.GoogleAccount, account)
        assert state.cursors["history"] == "200" and state.cursors["history_page"] == ""
        assert state.error is None
    assert provider.sent == []


def test_expired_history_resets_baseline_without_sending_old_mail(lab):
    client, services, provider, sessions = lab
    account = connect(client, "audit")
    provider.history[("100", "")] = "expired"
    provider.history_checkpoint = "300"
    services.google.sync(account)
    with sessions() as session:
        assert session.get(db.GoogleAccount, account).cursors["history"] == "300"
    assert services.whatsapp.due() == []
    assert services.google.inbox()["items"][0]["message_id"] == "audit-old"


def test_drive_deduplicates_change_page_and_calendar_queues_update(lab):
    client, services, provider, sessions = lab
    account = connect(client, "audit")
    services.google.config = replace(services.google.config, alert_activity=True)
    services.google.sync(account)
    assert services.whatsapp.due() == []
    with sessions.begin() as session:
        item = session.get(db.GoogleAccount, account)
        item.cursors = {**item.cursors, "activity_after": 0}
    provider.drive_delta = True
    provider.calendar_title = "Research review moved"
    services.google.request_sync(account)
    services.google.sync(account)
    with sessions() as session:
        messages = session.scalars(select(db.WhatsAppJob.message)).all()
    assert len(messages) == 2
    assert any("1 file(s)" in message and "revised" in message for message in messages)
    assert any("calendar event updated" in message and "Research review moved" in message for message in messages)
    assert provider.sent == []


def test_agenda_provides_partial_result_when_one_calendar_is_unavailable(lab):
    client, _, provider, _ = lab
    account = connect(client, "audit")
    provider.fail_calendars.add("other")
    response = client.get("/v1/google/agenda")
    assert response.status_code == 200
    data = response.json()
    assert [item["id"] for item in data["items"]] == ["event-primary"]
    assert data["unavailable"] == ["audit@example.test · Audit shared calendar"]
    assert client.get(f"/v1/google/accounts/{account}/events", params={"anchor": "2026-12-15T08:00:00"}).status_code == 422


def test_plain_mail_contract_uses_untrusted_content_as_data():
    # Input is harmless text and markup. No active content is sent to a browser or provider.
    encoded = "PHA-QXVkaXQgPHN0cm9uZz50ZXh0PC9zdHJvbmc-PC9wPg"
    body = message_body({"mimeType": "text/html", "body": {"data": encoded}})
    assert body == "Audit text"
    fixture = message_summary({"id": "test", "labelIds": ["TRASH"]})
    assert not fixture["incoming"] and not fixture["important"]
    assert safe_google_link("https://example.test/file") is None
    assert safe_google_link("https://drive.google.com/open?id=audit") is not None
    title, summary = whatsapp_mail_text("Your verification code is 123456", "Code 123456")
    assert "123456" not in title + summary


def test_webhook_shape_and_size_validation(lab):
    client, services, _, _ = lab
    raw = json.dumps(["a list instead of an object"]).encode()
    digest = hmac.new(DUMMY_SIGNATURE_KEY.encode(), raw, hashlib.sha256).hexdigest()
    assert client.post("/v1/whatsapp/webhook", content=raw,
                       headers={"X-Hub-Signature-256": f"sha256={digest}"}).status_code == 400
    assert client.post("/v1/whatsapp/webhook", content=b" " * (1024 * 1024 + 1)).status_code == 413
    assert services.whatsapp.due() == []


def test_old_non_owner_and_unsupported_commands_do_not_modify_records(lab):
    client, services, providers, sessions = lab
    assert notify(client, "Add task Old", "old", stamp=db.now() - timedelta(hours=25)).status_code == 200
    assert notify(client, "Add task Other", "other", owner="441234567890").status_code == 200
    assert notify(client, "Add task Other phone", "other-phone", phone="7890").status_code == 200
    assert services.whatsapp.due() == []
    assert notify(client, "Please move everything on my calendar", "unknown-command").status_code == 200
    [job_id] = services.whatsapp.due()
    services.whatsapp.deliver(job_id)
    assert "Send Help" in providers.sent[0]["text"]["body"]
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.Task)) == 0


def test_replayed_learning_event_under_concurrency_creates_one_attempt(lab):
    client, _, _, sessions = lab
    payload = {"programme": "devops", "challenge_number": 31, "event_id": "14000286-f83c-433a-8a34-c7f0c5fe91e3"}
    with ThreadPoolExecutor(max_workers=8) as workers:
        results = list(workers.map(
            lambda _: client.post("/v1/learning/challenges/log", headers=REQUEST, json=payload), range(12),
        ))
    assert {result.status_code for result in results} == {201}
    assert len({result.json()["id"] for result in results}) == 1
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.Attempt)) == 1
        assert session.scalar(select(func.count()).select_from(db.Audit)) == 1


def test_retry_after_mock_meta_timeout_does_not_repeat_a_command(lab, monkeypatch):
    client, services, providers, sessions = lab
    assert notify(client, "Add task Audit replay", "retry-command").status_code == 200
    [job_id] = services.whatsapp.due()
    original = services.whatsapp.client.post

    def timeout(*args, **kwargs):
        raise httpx.ConnectTimeout("Mock connection timeout")

    monkeypatch.setattr(services.whatsapp.client, "post", timeout)
    services.whatsapp.deliver(job_id)
    with sessions.begin() as session:
        item = session.get(db.WhatsAppJob, job_id)
        assert item.status == "pending" and item.attempts == 1 and item.command is None
        assert item.next_attempt > db.now()
        item.next_attempt = db.now()
    monkeypatch.setattr(services.whatsapp.client, "post", original)
    services.whatsapp.deliver(job_id)
    assert len(providers.sent) == 1
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.Task)) == 1
        assert session.get(db.WhatsAppJob, job_id).status == "accepted"


def test_exhausted_delivery_becomes_terminal(lab):
    client, services, providers, sessions = lab
    providers.meta_status = 429
    assert notify(client, "Tasks", "max-retries").status_code == 200
    [job_id] = services.whatsapp.due()
    for _ in range(6):
        services.whatsapp.deliver(job_id)
        with sessions.begin() as session:
            session.get(db.WhatsAppJob, job_id).next_attempt = db.now()
    with sessions() as session:
        item = session.get(db.WhatsAppJob, job_id)
        assert item.attempts == 6 and item.status == "dead_letter"
    assert services.whatsapp.due() == []


def test_worker_stays_alive_after_a_mock_operation_crash(lab):
    _, services, _, _ = lab
    calls = []

    async def scenario():
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()

        def operation():
            calls.append(len(calls))
            if len(calls) == 1:
                raise RuntimeError("Synthetic processable-job failure")
            loop.call_soon_threadsafe(stop.set)

        await services.work(operation, stop, 0.001)

    asyncio.run(scenario())
    assert calls == [0, 1]


def test_committed_task_survives_crash_and_same_database_restart(tmp_path):
    database = tmp_path / "crash-safe.db"
    with server(database, abort_on_exit=True) as (old_process, origin, _):
        with httpx.Client(base_url=origin, headers=HEADERS, trust_env=False) as client:
            response = client.post("/v1/tasks", json={"title": "Audit durable task", "due": str(date(2027, 1, 1))})
            assert response.status_code == 201
            task_id = response.json()["id"]
    assert old_process.returncode < 0, "The test-owned process should have been stopped abruptly."
    with server(database) as (_, origin, _):
        with httpx.Client(base_url=origin, headers=HEADERS, trust_env=False) as client:
            assert any(item["id"] == task_id for item in client.get("/v1/tasks").json())
            exported = client.get("/v1/export").json()
            assert any(row["action"] == "task.created" and row["record_id"] == task_id
                       for row in exported["audit_events"])


def test_known_gap_whatsapp_readiness_is_not_implied_by_configuration(lab):
    client, _, providers, _ = lab
    status = client.get("/v1/connections").json()["whatsapp"]
    assert providers.calls == []
    assert status["status"] == "unverified"
    assert status["verified_at"] is None


def test_known_gap_sync_declines_to_queue_disconnected_account(lab):
    client, services, _, sessions = lab
    account = connect(client, "audit")
    with sessions.begin() as session:
        row = session.get(db.GoogleAccount, account)
        row.reconnect = True
        row.next_poll = db.now() - timedelta(seconds=1)
    response = client.post(f"/v1/google/accounts/{account}/sync", headers=REQUEST)
    assert account not in services.google.due_accounts()
    assert response.status_code in {400, 409, 422}


def test_known_gap_worker_isolates_exception_to_one_job(lab, monkeypatch):
    _, services, _, _ = lab
    handled = []
    monkeypatch.setattr(services.whatsapp, "due", lambda: ["first", "next"])

    def deliver(job):
        if job == "first":
            raise RuntimeError("Synthetic one-job exception")
        handled.append(job)

    monkeypatch.setattr(services.whatsapp, "deliver", deliver)
    services.deliver_whatsapp()
    assert handled == ["next"]


def test_google_mail_text_remains_alert_data_not_a_whatsapp_command(lab, monkeypatch):
    client, services, provider, sessions = lab
    original = services.google.client
    account = connect(client, "audit")
    provider.history[("100", "")] = {
        "historyId": "200", "history": [{"messagesAdded": [{"message": {"id": "audit-new"}}]}],
    }

    def provider_response(request):
        response = provider.handle(request)
        if request.url.path.endswith("/messages/audit-new"):
            payload = response.json()
            payload["snippet"] = "Add task Synthetic mail excerpt"
            return httpx.Response(200, json=payload)
        return response

    with httpx.Client(transport=httpx.MockTransport(provider_response)) as external:
        monkeypatch.setattr(services.google, "client", external)
        services.google.sync(account)
    monkeypatch.setattr(services.google, "client", original)
    with sessions() as session:
        job = session.scalar(select(db.WhatsAppJob))
        assert job.kind == "alert" and job.command is None
        assert "Synthetic mail excerpt" in job.message
        assert session.scalar(select(func.count()).select_from(db.Task)) == 0


def test_whatsapp_verification_transitions(lab):
    client, services, provider, sessions = lab
    def status():
        return client.get("/v1/connections").json()["whatsapp"]

    assert status()["status"] == "unverified"
    provider.meta_phone = "987"
    assert client.post("/v1/whatsapp/verify", headers=REQUEST).json()["status"] == "failed"
    assert not status()["enabled"]
    provider.meta_phone = PHONE
    result = client.post("/v1/whatsapp/verify", headers=REQUEST).json()
    assert result["status"] == "connected" and result["verified_at"]
    assert status()["enabled"]
    original = services.whatsapp.config
    services.whatsapp.config = replace(original, access_token="different-test-setting")
    assert status()["status"] == "unverified"
    services.whatsapp.config = original
    with sessions.begin() as session:
        session.get(db.WhatsAppVerification, services.whatsapp.verification_key).verified_at = db.now() - timedelta(hours=25)
    assert status()["status"] == "expired"
    assert not status()["enabled"]
    assert [call[0] for call in provider.calls] == ["GET", "GET"]
    assert provider.sent == []


def test_ambiguous_whatsapp_submit_is_never_retried(lab, monkeypatch):
    client, services, _, sessions = lab
    notify(client, "Add task Ambiguous result", "ambiguous")
    [job_id] = services.whatsapp.due()
    calls = []

    def lost_response(*args, **kwargs):
        calls.append(1)
        raise httpx.ReadTimeout("Response lost after submission")

    monkeypatch.setattr(services.whatsapp.client, "post", lost_response)
    services.deliver_whatsapp()
    services.whatsapp.deliver(job_id)
    with sessions() as session:
        assert session.get(db.WhatsAppJob, job_id).status == "dead_letter"
        assert session.scalar(select(func.count()).select_from(db.Task)) == 1
    assert calls == [1]


def test_pending_command_backoff_does_not_hold_unrelated_alert(lab):
    client, services, _, sessions = lab
    notify(client, "Add task First command", "first-backoff")
    [first] = services.whatsapp.due()
    notify(client, "Tasks", "second-backoff")
    with sessions.begin() as session:
        session.get(db.WhatsAppJob, first).next_attempt = db.now() + timedelta(minutes=5)
        session.add(db.WhatsAppJob(id="independent", kind="alert", message="Independent alert"))
    assert services.whatsapp.due() == ["independent"]


def test_whatsapp_concurrent_claim_and_restart_never_resubmit(lab):
    from app.whatsapp import WhatsAppService

    client, services, provider, sessions = lab
    notify(client, "Add task Single claim", "one-claim")
    [first] = services.whatsapp.due()
    with ThreadPoolExecutor(max_workers=8) as workers:
        list(workers.map(services.whatsapp.deliver, [first] * 12))
    assert len(provider.sent) == 1
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.Task)) == 1
    notify(client, "Tasks", "abandoned-claim")
    [abandoned] = services.whatsapp.due()
    assert services.whatsapp.claim(abandoned)
    with sessions.begin() as session:
        session.get(db.WhatsAppJob, abandoned).next_attempt = db.now() - timedelta(seconds=1)
    restarted = WhatsAppService(services.whatsapp.config, sessions, services.whatsapp.client, services.google)
    assert restarted.due() == []
    restarted.deliver(abandoned)
    with sessions() as session:
        assert session.get(db.WhatsAppJob, abandoned).status == "dead_letter"
    assert len(provider.sent) == 1


def test_whatsapp_poison_command_retries_then_releases_next_command(lab, monkeypatch):
    client, services, provider, sessions = lab
    notify(client, "Tasks", "poison-command")
    [first] = services.whatsapp.due()
    notify(client, "Help", "surviving-command")
    original = services.whatsapp.reply

    def reply(session, command):
        if command == "Tasks":
            raise RuntimeError("Mock reply failure")
        return original(session, command)

    monkeypatch.setattr(services.whatsapp, "reply", reply)
    for attempt in range(1, 7):
        assert services.whatsapp.due() == [first]
        services.deliver_whatsapp()
        with sessions.begin() as session:
            job = session.get(db.WhatsAppJob, first)
            assert job.attempts == attempt
            if attempt < 6:
                assert job.next_attempt > db.now()
                job.next_attempt = db.now()
            else:
                assert job.status == "dead_letter"
    services.deliver_whatsapp()
    assert len(provider.sent) == 1 and "CompanionOS commands" in provider.sent[0]["text"]["body"]


def delivery_webhook(client, status, *, provider_id="dummy-provider-acceptance", owner=OWNER,
                     valid=True, stamp=None):
    packet = {
        "object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
            "metadata": {"phone_number_id": PHONE}, "statuses": [{
                "id": provider_id, "recipient_id": owner, "status": status,
                "timestamp": str(int((stamp or db.now()).timestamp())),
            }],
        }}]}],
    }
    raw = json.dumps(packet).encode()
    signature = hmac.new(DUMMY_SIGNATURE_KEY.encode(), raw, hashlib.sha256).hexdigest() if valid else "bad"
    return client.post("/v1/whatsapp/webhook", content=raw, headers={"X-Hub-Signature-256": f"sha256={signature}"})


def test_api_acceptance_and_signed_receipts_are_distinct(lab):
    client, services, _, sessions = lab
    notify(client, "Help", "receipt-command")
    [job_id] = services.whatsapp.due()
    services.whatsapp.deliver(job_id)
    with sessions() as session:
        assert session.get(db.WhatsAppJob, job_id).status == "accepted"

    def count(status):
        return client.get("/v1/connections").json()["whatsapp"][status]

    assert count("accepted") == 1 and count("delivered") == 0
    assert delivery_webhook(client, "delivered", valid=False).status_code == 403
    assert delivery_webhook(client, "delivered", owner="441234567890").status_code == 200
    assert count("accepted") == 1
    stamp = db.now()
    for status in ("sent", "delivered", "read"):
        assert delivery_webhook(client, status, stamp=stamp).status_code == 200
        assert delivery_webhook(client, status, stamp=stamp).status_code == 200
        assert count(status) == 1
    for status in ("sent", "delivered", "failed"):
        assert delivery_webhook(client, status, stamp=stamp + timedelta(seconds=1)).status_code == 200
    assert count("read") == 1 and count("delivered") == 0
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(db.WhatsAppDelivery)) == 1


def test_early_whatsapp_failed_receipt_is_attached_when_ack_arrives(lab):
    client, services, _, _ = lab
    stamp = db.now()
    assert delivery_webhook(client, "failed", stamp=stamp).status_code == 200
    notify(client, "Help", "early-receipt")
    services.deliver_whatsapp()
    assert delivery_webhook(client, "sent", stamp=stamp - timedelta(seconds=5)).status_code == 200
    status = client.get("/v1/connections").json()["whatsapp"]
    assert status["failed"] == 1 and status["accepted"] == 0


def test_dashboard_is_compact_and_history_remains_paginated_and_exportable(lab):
    client, _, _, sessions = lab
    with sessions.begin() as session:
        session.add_all([
            db.Task(title=f"Synthetic page {index:02}", category="research", priority="medium", due=date(2025, 1, 1),
                    completed=(index == 11), notes="n" * 3000)
            for index in range(36)
        ])
        session.add_all([db.Attempt(programme="devops", challenge_number=1, status="completed",
                                   duration_minutes=0, notes="x" * 3000) for _ in range(36)])
        session.add_all([db.Activity(title="Synthetic note", kind="research", date=date(2025, 1, 1),
                                    duration_minutes=0, notes="z" * 3000) for _ in range(36)])
    response = client.get("/v1/dashboard")
    result = response.json()
    assert len(response.content) < 12_000
    assert result["task_counts"] == {"open": 35, "open_due": 35, "due": 36, "done_due": 1}
    assert len(result["tasks"]) == 5 and "notes" not in result["tasks"][0]
    assert "activity" not in result and all("history" not in programme for programme in result["programmes"])
    first = client.get("/v1/tasks?limit=25&category=research").json()
    second = client.get(f"/v1/tasks?limit=25&category=research&offset={first['next_offset']}").json()
    assert first["next_offset"] == 25 and second["next_offset"] is None
    assert len({item["id"] for item in first["items"] + second["items"]}) == 36
    assert "notes" in first["items"][0] and "created_at" not in first["items"][0]
    assert client.get("/v1/tasks?limit=1&status=completed").json()["items"][0]["completed"]
    assert client.get("/v1/tasks?limit=101").status_code == 422
    assert client.get("/v1/tasks?offset=-1").status_code == 422
    assert client.get("/v1/activity?limit=25&kind=research").json()["next_offset"] == 25
    assert client.get("/v1/learning/attempts?limit=25&programme=devops").json()["next_offset"] == 25
    assert client.get("/v1/research/milestones?limit=2").json()["next_offset"] == 2
    search = client.get("/v1/search", params={"q": "Synthetic page 35"}).json()
    assert search[0]["title"] == "Synthetic page 35"
    assert client.get("/v1/search", params={"q": "%"}).json() == []
    exported = client.get("/v1/export").json()
    assert len(exported["tasks"]) == 36 and len(exported["activity"]) == 36
    assert len(next(item for item in exported["programmes"] if item["id"] == "devops")["history"]) == 36


def test_operations_monitors_synthetic_queue_webhooks_and_token_expiry(lab, monkeypatch, caplog):
    client, services, provider, sessions = lab
    account = connect(client, "audit-ops")
    with sessions.begin() as session:
        row = session.get(db.GoogleAccount, account)
        row.access_expires = db.now() - timedelta(minutes=3)
        session.add_all([
            db.WhatsAppJob(id="fixture-dead", kind="alert", message="private fixture body", status="dead_letter"),
            db.WhatsAppJob(id="fixture-due", kind="alert", message="private fixture body",
                           next_attempt=db.now() - timedelta(minutes=2)),
        ])
    services.whatsapp.config = replace(services.whatsapp.config, token_expires_at=db.now() + timedelta(hours=2))
    assert delivery_webhook(client, "read", valid=False).status_code == 403
    assert client.get("/v1/operations").json()["webhook"] == {"rejected": 1, "server_errors": 0}
    for _ in range(4):
        assert delivery_webhook(client, "read", valid=False).status_code == 403

    from app.whatsapp import WhatsAppConfig
    monkeypatch.setenv("LIFEOS_WHATSAPP_TOKEN_EXPIRES_AT", (db.now() + timedelta(hours=2)).isoformat())
    assert WhatsAppConfig.load().token_expires_at is not None
    monkeypatch.setenv("LIFEOS_WHATSAPP_TOKEN_EXPIRES_AT", "2027-01-01T00:00:00")
    with pytest.raises(ValueError, match="with a timezone"):
        WhatsAppConfig.load()

    def provider_ingress_unavailable(*args, **kwargs):
        from sqlalchemy.exc import SQLAlchemyError
        raise SQLAlchemyError("Synthetic write failure")

    monkeypatch.setattr(services.whatsapp, "accept", provider_ingress_unavailable)
    assert delivery_webhook(client, "read").status_code == 503
    response = client.get("/v1/operations")
    snapshot = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert snapshot["jobs"]["dead_letter"] == snapshot["jobs"]["due"] == 1
    assert snapshot["jobs"]["oldest_due_seconds"] >= 60
    assert snapshot["google"]["access_expiry_overdue"] == 1
    assert snapshot["whatsapp_token"] == "expiring"
    assert snapshot["webhook"] == {"rejected": 5, "server_errors": 1}
    assert snapshot["alerts"] == {
        "whatsapp_dead_letter": "critical", "whatsapp_backlog": "warning", "google_token_expiry": "warning",
        "whatsapp_token_expiring": "warning", "whatsapp_webhook_errors": "critical",
        "whatsapp_webhook_rejections": "warning",
    }
    assert "private fixture body" not in response.text and "audit-ops@example.test" not in response.text
    assert "fixture-dead" not in response.text
    client.cookies.clear()
    assert client.get("/v1/operations").status_code == 401

    caplog.clear()
    services.check_operations()
    services.check_operations()
    assert caplog.text.count("alert=whatsapp_dead_letter state=firing") == 1
    assert caplog.text.count("alert=whatsapp_webhook_errors state=firing") == 1
    with sessions.begin() as session:
        session.get(db.GoogleAccount, account).reconnect = True
    services.whatsapp.config = replace(services.whatsapp.config, token_expires_at=db.now() - timedelta(minutes=1))
    services.check_operations()
    assert "alert=google_token_expiry state=resolved" in caplog.text
    assert "alert=google_reconnect_required state=firing" in caplog.text
    assert "alert=whatsapp_token_expired state=firing" in caplog.text
    assert not provider.sent


def test_operations_webhook_counts_age_out_without_external_requests(monkeypatch):
    from app import operations

    tick = 600
    monkeypatch.setattr(operations, "monotonic", lambda: tick)
    monitor = operations.Operations(None)
    monitor.webhook_counts(403)
    tick += 240
    monitor.webhook_counts(503)
    assert monitor.webhook_counts() == {"rejected": 1, "server_errors": 1}
    tick += 60
    assert monitor.webhook_counts() == {"rejected": 0, "server_errors": 1}
