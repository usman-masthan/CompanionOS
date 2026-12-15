"""Owner-only coach endpoints. Only explicit owner actions change core records."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select, update

from .coach import event, local_time, lock_settings
from .coach_ai import PlanOutput
from .coach_commands import pause, save_checkin
from .coach_goals import (QUESTIONS, answer_goal, approve_plan, change_goal_status, create_goal, get_goal,
                          get_plan, habit_progress, latest_goal, log_habit)
from .coach_models import (Checkin, CoachAction, CoachMessage, CoachSettings, Goal, GoalPlan, Habit, HabitLog, Suggestion)
from .coach_review import ReviewEdit
from .coach_suggestions import AllowedAction, Reason, decision, label, propose
from .db import Task, WhatsAppDelivery, WhatsAppJob, now
from .security import require_owner

router = APIRouter(prefix="/v1/coach", dependencies=[Depends(require_owner)])
GoalText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewGoal(Input):
    title: GoalText


class Answer(Input):
    question: int = Field(ge=1, le=len(QUESTIONS), strict=True)
    answer: GoalText


def service(request):
    coach = request.app.state.integrations.coach
    if coach is None:
        raise HTTPException(503, "The coach is unavailable in preview.")
    return coach


def encoded(result):
    return jsonable_encoder(result)


@router.get("/goal")
def goals(request: Request, goal_id: int | None = None):
    with service(request).sessions() as db:
        goal = get_goal(db, goal_id) if goal_id else latest_goal(db)
        day = local_time(db).date()
        plans = db.scalars(select(GoalPlan).where(GoalPlan.goal_id == goal.id).order_by(
            GoalPlan.id.desc())).all() if goal else []
        question = QUESTIONS[len(goal.answers)] if goal and goal.status == "draft" and len(goal.answers) < len(QUESTIONS) else None
        history = db.scalars(select(Goal).order_by(Goal.id.desc()).limit(50)).all()
        return encoded({"goal": goal, "plans": plans, "question": question,
                        "habits": habit_progress(db, goal, day), "history": history})


@router.post("/goal", status_code=201)
def new_goal(body: NewGoal, request: Request):
    with service(request).sessions.begin() as db:
        settings = lock_settings(db)
        return encoded(create_goal(db, settings, local_time(db).date(), body.title))


@router.post("/goal/{goal_id}/answer")
def answer(goal_id: int, body: Answer, request: Request):
    coach = service(request)
    with coach.sessions.begin() as db:
        settings = lock_settings(db)
        return encoded(answer_goal(db, coach, settings, local_time(db).date(), goal_id, body.question, body.answer))


@router.post("/goal/{goal_id}/{action}")
def goal_action(goal_id: int, action: Literal["pause", "resume", "end"], request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        return encoded(change_goal_status(db, local_time(db).date(), goal_id, action))


@router.put("/plan/{plan_id}")
def edit_plan(plan_id: int, body: PlanOutput, request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        item = get_plan(db, plan_id)
        if item.status != "draft" or item.period != "initial" or get_goal(db, item.goal_id).status == "ended":
            raise HTTPException(409, "Only a current draft can be edited.")
        item.content = body.model_dump()
        event(db, local_time(db).date(), "plan_edited", plan_id=item.id)
        return encoded(item)


@router.post("/plan/{plan_id}/approve")
def plan_approval(plan_id: int, request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        return encoded(approve_plan(db, local_time(db).date(), get_plan(db, plan_id)))


@router.post("/habits/{habit_id}/log")
def habit_log(habit_id: int, request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        return encoded(log_habit(db, local_time(db).date(), habit_id))


class CheckinInput(Input):
    energy: int | None = Field(default=None, ge=1, le=5, strict=True)
    sleep: Literal["good", "ok", "bad"] | None = None
    wins: str = Field(default="", max_length=300)
    blockers: str = Field(default="", max_length=300)


@router.get("/today")
def today(request: Request):
    with service(request).sessions() as db:
        day = local_time(db).date()
        goal = latest_goal(db)
        messages = db.scalars(select(CoachMessage).order_by(CoachMessage.created_at.desc()).limit(20)).all()
        recent = []
        for message in messages:
            row = encoded(message)
            job = db.get(WhatsAppJob, message.job_id) if message.job_id else None
            receipt = db.get(WhatsAppDelivery, job.provider_message_id) if job and job.provider_message_id else None
            row["delivery"] = receipt.status if receipt else job.status if job else "in_app"
            row.pop("job_id")
            recent.append(row)
        return encoded({"day": day, "checkin": db.get(Checkin, day), "messages": recent,
                        "habits": habit_progress(db, goal, day),
                        "goal_active": bool(goal and goal.status == "active")})


@router.put("/checkin")
def checkin(body: CheckinInput, request: Request):
    with service(request).sessions.begin() as db:
        settings = lock_settings(db)
        return encoded(save_checkin(db, settings, local_time(db).date(), body.model_dump(exclude_unset=True)))


@router.put("/review/{plan_id}")
def edit_review(plan_id: int, body: ReviewEdit, request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        item = get_plan(db, plan_id)
        if not item.period.startswith("week:") or item.status != "draft" or get_goal(db, item.goal_id).status == "ended":
            raise HTTPException(409, "Only a current weekly draft can be edited.")
        item.content = {**item.content, "next_week": body.next_week}
        event(db, local_time(db).date(), "review_edited", plan_id=item.id)
        return encoded(item)


class ProposeInput(Input):
    action: AllowedAction
    reason: Reason


def suggestion_view(row, at):
    result = encoded(row)
    result["label"] = label(row)
    if row.status == "pending" and (at-row.created_at).total_seconds() >= 48*3600:
        result["status"] = "expired"
    result.pop("undo_data", None)
    return result


@router.get("/suggestions")
def suggestions(request: Request):
    with service(request).sessions() as db:
        rows = db.scalars(select(Suggestion).order_by(Suggestion.id.desc()).limit(100))
        today = local_time(db).date()
        tasks = db.scalars(select(Task).where(Task.completed.is_(False)).order_by(Task.due.asc().nulls_last()
                          ).limit(100))
        return encoded({"suggestions": [suggestion_view(row, now()) for row in rows],
                        "tasks": [{"id": task.id, "title": task.title} for task in tasks], "day": today})


@router.post("/suggestions", status_code=201)
def new_suggestion(body: ProposeInput, request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        day = local_time(db).date()
        return suggestion_view(propose(db, day, body.action, body.reason), now())


@router.post("/suggestions/{suggestion_id}/{choice}")
def decide_suggestion(suggestion_id: int, choice: Literal["approve", "reject", "undo"], request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        return suggestion_view(decision(db, local_time(db).date(), suggestion_id, choice), now())


Clock = Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")]


class Preferences(Input):
    tone: Literal["gentle", "direct"] = "gentle"
    quiet_start: Clock = "21:00"
    quiet_end: Clock = "07:00"
    morning: Clock = "08:00"
    evening: Clock = "19:00"
    nudge_cap: int = Field(default=1, ge=0, le=4, strict=True)
    paused: bool = Field(default=False, strict=True)
    use_tasks: bool = Field(default=True, strict=True)
    use_goal: bool = Field(default=False, strict=True)
    use_checkins: bool = Field(default=False, strict=True)


def preference_view(row):
    if row:
        return {**{key: getattr(row, key) for key in Preferences.model_fields}, "crisis_hold": row.crisis_hold}
    return {**Preferences().model_dump(), "crisis_hold": False}


@router.get("/settings")
def coach_preferences(request: Request):
    with service(request).sessions() as db:
        return preference_view(db.get(CoachSettings, 1))


@router.put("/settings")
def save_preferences(body: Preferences, request: Request):
    if body.morning >= body.evening:
        raise HTTPException(422, "Morning must be earlier than evening in your workspace time zone.")
    with service(request).sessions.begin() as db:
        row = lock_settings(db)
        day = local_time(db).date()
        if row.paused != body.paused:
            pause(db, row, day, body.paused)
        for key, value in body.model_dump(exclude={"paused"}).items():
            setattr(row, key, value)
        event(db, day, "settings_changed")
        return preference_view(row)


@router.get("/activity")
def coach_activity(request: Request, offset: int = Query(0, ge=0)):
    with service(request).sessions() as db:
        actions = db.scalars(select(CoachAction).order_by(CoachAction.id.desc()).offset(offset).limit(51)).all()
        return encoded({"events": actions[:50], "next_offset": offset+50 if len(actions)>50 else None})


@router.get("/export")
def coach_export(request: Request):
    with service(request).sessions() as db:
        data = {model.__tablename__: db.scalars(select(model)).all() for model in
                (Goal, GoalPlan, Habit, HabitLog, Checkin, CoachMessage, Suggestion, CoachAction)}
        data["coach_settings"] = preference_view(db.get(CoachSettings, 1))
        return JSONResponse(encoded(data), headers={
            "Content-Disposition": 'attachment; filename="companionos-coach-export.json"',
        })


class DeleteCoachData(Input):
    confirmation: Literal["DELETE COACH DATA"]


@router.delete("/activity", status_code=204)
def erase_coach_activity(body: DeleteCoachData, request: Request):
    with service(request).sessions.begin() as db:
        lock_settings(db)
        job_ids = select(CoachMessage.job_id).where(CoachMessage.job_id.is_not(None))
        provider_ids = select(WhatsAppJob.provider_message_id).where(
            WhatsAppJob.id.in_(job_ids), WhatsAppJob.provider_message_id.is_not(None),
        )
        db.execute(delete(WhatsAppDelivery).where(WhatsAppDelivery.provider_id.in_(provider_ids)))
        db.execute(delete(WhatsAppJob).where(WhatsAppJob.id.in_(job_ids), WhatsAppJob.kind == "coach"))
        # Keep the inbound deduplication ID so a delayed provider replay cannot reapply a command.
        db.execute(update(WhatsAppJob).where(WhatsAppJob.id.in_(job_ids)).values(
            status="cancelled", message="", command=None,
        ))
        # Explicit dependency order also works when SQLite foreign-key cascades are disabled.
        for model in (HabitLog, Habit, GoalPlan, Goal, Checkin, CoachMessage, Suggestion, CoachAction, CoachSettings):
            db.execute(delete(model))
