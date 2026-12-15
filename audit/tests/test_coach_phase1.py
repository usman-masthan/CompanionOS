"""Coach acceptance contracts with synthetic records and mocked providers."""

from datetime import timedelta

from sqlalchemy import func, select

from app import db
from app.coach_models import CoachAction, Goal, Habit, HabitLog
from test_contracts_and_recovery import REQUEST, lab


def setup_goal(client, *, approve=True):
    response = client.post("/v1/coach/goal", headers=REQUEST, json={"title": "Build a consistent research routine"})
    assert response.status_code == 201, response.text
    goal = response.json()["goal"]
    for index, text in enumerate(("Make time on weekdays", "Meetings", "Thirty minutes", "Steady progress"), 1):
        result = client.post(f"/v1/coach/goal/{goal['id']}/answer", headers=REQUEST,
                             json={"question": index, "answer": text})
        assert result.status_code == 200, result.text
    plan = result.json()["plan"]
    if approve:
        response = client.post(f"/v1/coach/plan/{plan['id']}/approve", headers=REQUEST)
        assert response.status_code == 200, response.text
    return goal, plan


def test_coach_goal_answers_edit_approve_habits_and_history(lab):
    client, _, provider, sessions = lab
    goal, plan = setup_goal(client, approve=False)
    assert len(plan["content"]["themes"]) == 4 and len(plan["content"]["habits"]) in range(3, 6)
    with sessions() as session:
        assert session.get(Goal, goal["id"]).status == "draft"
        assert session.scalar(select(func.count()).select_from(Habit)) == 0
    proposed = plan["content"]
    proposed["themes"][0] = "Use a small repeatable routine"
    entry = f"/v1/coach/plan/{plan['id']}"
    assert client.put(entry, headers=REQUEST, json=proposed).status_code == 200
    assert client.post(entry + "/approve", headers=REQUEST).status_code == 200
    assert client.post(entry + "/approve", headers=REQUEST).status_code == 200
    state = client.get("/v1/coach/goal").json()
    assert state["goal"]["status"] == "active"
    assert state["plans"][0]["content"] == proposed
    assert len(state["habits"]) == len(proposed["habits"])
    habit = state["habits"][0]["id"]
    day = db.now().date()
    with sessions.begin() as session:
        session.add_all(HabitLog(habit_id=habit, date=day-timedelta(days=offset)) for offset in (4, 3))
    path = f"/v1/coach/habits/{habit}/log"
    assert client.post(path, headers=REQUEST).status_code == 200
    assert client.post(path, headers=REQUEST).status_code == 200
    status = client.get("/v1/coach/goal").json()["habits"][0]
    assert status["best_streak"] == 2 and status["today"] and status["total"] == 3
    for action in ("pause", "resume", "end"):
        assert client.post(f"/v1/coach/goal/{goal['id']}/{action}", headers=REQUEST).status_code == 200
    assert client.get("/v1/coach/goal").json()["history"][0]["status"] == "ended"
    assert not provider.calls


def test_coach_goal_rejects_oversized_requests_and_saves_one_care_event(lab):
    client, _, _, sessions = lab
    assert client.post("/v1/coach/goal", headers=REQUEST, json={"title": "x" * 301}).status_code == 422
    body = {"title": "I want to die"}
    assert "someone you trust" in client.post("/v1/coach/goal", headers=REQUEST, json=body).json()["care"]
    assert client.post("/v1/coach/goal", headers=REQUEST, json=body).json()["care"] == ""
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Goal)) == 0
        assert session.scalar(select(func.count()).select_from(CoachAction).where(CoachAction.kind=="crisis_hold")) == 1
    client.cookies.clear()
    assert client.get("/v1/coach/goal").status_code == 401
