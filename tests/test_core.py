from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db, main

TOKEN = "test-only-owner-token-at-least-24-characters"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_engine(url)
    monkeypatch.setattr(db, "DATABASE_URL", url)
    monkeypatch.setattr(main, "Session", sessionmaker(engine, expire_on_commit=False))
    monkeypatch.setenv("LIFEOS_OWNER_TOKEN", TOKEN)
    monkeypatch.delenv("LIFEOS_TRUSTED_PREVIEW", raising=False)
    monkeypatch.delenv("LIFEOS_DEMO", raising=False)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(main.app) as browser:
        yield browser
    engine.dispose()


def test_private_workspace_and_session(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/v1/dashboard").status_code == 401
    assert client.get("/v1/export").status_code == 401
    assert client.post("/v1/session", json={"token": TOKEN}).status_code == 403
    assert client.post("/v1/session", headers={"X-LifeOS-Request": "1"}, json={"token": "wrong"}).status_code == 401

    session = client.post("/v1/session", headers={"X-LifeOS-Request": "1"}, json={"token": TOKEN})
    assert session.status_code == 200
    assert "HttpOnly" in session.headers["set-cookie"]
    assert client.get("/v1/dashboard").status_code == 200
    assert client.post("/v1/tasks", headers={"Sec-Fetch-Site": "cross-site", "X-LifeOS-Request": "1"},
                       json={"title": "Cross-site request"}).status_code == 403
    assert client.delete("/v1/session", headers={"X-LifeOS-Request": "1"}).status_code == 204
    assert client.get("/v1/dashboard").status_code == 401


def test_tasks_and_seeded_milestones(client):
    milestones = client.get("/v1/research/milestones", headers=AUTH).json()
    assert len(milestones) == 6
    assert (milestones[0]["title"], milestones[0]["due"]) == ("Proof of Concept", "2026-12-17")
    assert milestones[-1]["due"] == "2027-04-01"

    assert client.post("/v1/tasks", headers=AUTH, json={"title": "  "}).status_code == 422
    new_task = client.post("/v1/tasks", headers=AUTH, json={"title": "Draft baseline", "due": "2026-12-16"})
    assert new_task.status_code == 201
    path = f"/v1/tasks/{new_task.json()['id']}"
    assert client.patch(path, headers=AUTH, json={"title": None}).status_code == 422
    edited = client.patch(path, headers=AUTH, json={"priority": "high", "due": None}).json()
    assert edited["title"] == "Draft baseline" and edited["due"] is None
    assert edited["priority"] == "high"
    first = client.post(f"{path}/complete", headers=AUTH).json()
    second = client.post(f"{path}/complete", headers=AUTH).json()
    assert first == second and first["completed"] is True
    assert client.post(f"{path}/reopen", headers=AUTH).json()["completed"] is False


def test_learning_progress_and_replayed_attempts(client):
    path = "/v1/learning/challenges/log"
    payload = {"programme": "devops", "challenge_number": 1, "event_id": str(uuid4()), "duration_minutes": 75}
    first = client.post(path, headers=AUTH, json=payload)
    replay = client.post(path, headers=AUTH, json=payload)
    assert first.status_code == 201 and replay.json() == first.json()
    assert client.post(path, headers=AUTH, json={**payload, "challenge_number": 2}).status_code == 409
    for programme, day, status in [("devops", 1, "completed"), ("devops", 2, "failed"), ("mlops", 2, "completed")]:
        result = client.post(path, headers=AUTH, json={"programme": programme, "challenge_number": day, "status": status})
        assert result.status_code == 201
    devops, mlops = client.get("/v1/learning/programmes", headers=AUTH).json()
    assert (devops["completed_days"], devops["next_day"], len(devops["history"])) == ([1], 2, 3)
    assert (mlops["completed_days"], mlops["next_day"]) == ([2], 1)


def test_activity_timezone_and_export(client):
    for path, title in [("/v1/research/logs", "Read baseline paper"), ("/v1/habits/log", "Quran reading"),
                        ("/v1/fitness/workouts", "Walk")]:
        activity = client.post(path, headers=AUTH, json={"title": title, "date": "2026-12-14", "duration_minutes": 30})
        assert activity.status_code == 201

    assert client.put("/v1/settings", headers=AUTH, json={"name": "My workspace", "timezone": "Mars"}).status_code == 422
    edit = client.put("/v1/settings", headers=AUTH, json={"name": "My workspace", "timezone": "Europe/London"})
    assert edit.status_code == 200
    response = client.get("/v1/export", headers=AUTH)
    data = response.json()
    assert response.headers["Content-Disposition"] == 'attachment; filename="lifeos-export.json"'
    assert data["settings"]["timezone"] == "Europe/London"
    assert len(data["activity"]) == 3
    assert len(data["audit_events"]) == 4
