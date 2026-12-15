"""Owner-only coach endpoints. Only explicit owner actions change core records."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select

from .coach import event, local_time, lock_settings
from .coach_ai import PlanOutput
from .coach_commands import save_checkin
from .coach_goals import (QUESTIONS, answer_goal, approve_plan, change_goal_status, create_goal, get_goal,
                          get_plan, habit_progress, latest_goal, log_habit)
from .coach_models import Checkin, CoachMessage, Goal, GoalPlan
from .db import WhatsAppDelivery, WhatsAppJob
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
