"""Coach domain logic and the private boundary around AI requests."""

import os
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select, update

from .coach_ai import CARE, CRISIS, estimate_cost, redacted, validated
from .coach_models import Checkin, CoachAction, CoachMessage, CoachSettings, GoalPlan
from .db import Settings, Task, WhatsAppJob, now
from .seed import insert_missing


def local_time(db, at=None):
    return (at or now()).astimezone(ZoneInfo(db.get(Settings, 1).timezone))


def lock_settings(db):
    insert_missing(db, CoachSettings, {"id": 1})
    # Serialize mutations, budget checks and scheduling on both database backends.
    return db.scalar(update(CoachSettings).where(CoachSettings.id == 1)
                     .values(revision=CoachSettings.revision + 1).returning(CoachSettings))


def event(db, day, kind, **details):
    db.add(CoachAction(day=day, kind=kind, details=details))


def cancel_coach_queue(db, *, nudges_only=False):
    jobs = update(WhatsAppJob).where(WhatsAppJob.kind == "coach", WhatsAppJob.status.in_(("pending", "waiting")))
    if nudges_only:
        jobs = jobs.where(WhatsAppJob.id.in_(select(CoachMessage.job_id).where(CoachMessage.kind == "nudge")))
    db.execute(jobs.values(status="cancelled", message=""))


def crisis_response(db, settings, day, text):
    if not CRISIS.search(text):
        return None
    already_paused = settings.crisis_hold
    settings.crisis_hold = True
    settings.paused = True
    cancel_coach_queue(db)
    if already_paused:
        return ""
    db.add(CoachMessage(key=f"care:{settings.revision}", day=day, kind="care", body=CARE))
    event(db, day, "crisis_hold")
    return CARE


def current_tasks(db, day):
    return db.scalars(select(Task).where(Task.completed.is_(False), Task.due <= day)
                      .order_by(Task.due, case({"high": 0, "medium": 1, "low": 2}, value=Task.priority),
                                Task.created_at, Task.id).limit(30)).all()


def summary_context(db, settings, day, goal, tasks, lighter):
    data = {"tone": settings.tone, "lighter": lighter}
    if settings.use_tasks:
        # Identifiers, titles and notes stay local. Only bounded task metadata crosses the AI boundary.
        data["tasks"] = [
            {"due": row.due.isoformat(), "priority": row.priority, "category": row.category}
            for row in tasks[:6] if row.due
        ]
    if settings.use_goal and goal:
        plan = db.scalar(select(GoalPlan).where(GoalPlan.goal_id == goal.id, GoalPlan.period == "initial",
                                               GoalPlan.status == "approved"))
        data["goal"] = redacted(goal.title)
        data["answers"] = [redacted(answer, 90) for answer in goal.answers[:4]]
        if plan:
            data["plan_themes"] = [redacted(theme, 80) for theme in plan.content["themes"]]
    if settings.use_checkins:
        rows = db.scalars(select(Checkin).where(Checkin.date <= day, Checkin.date >= day - timedelta(days=6))
                          .order_by(Checkin.date.desc()).limit(3))
        data["checkins"] = [{"energy": row.energy, "sleep": row.sleep, "win": bool(row.wins),
                              "blocker": bool(row.blockers)} for row in rows]
    return data


def daily_cap():
    try:
        return max(0, min(30, int(os.getenv("LLM_DAILY_CALL_CAP") or "4")))
    except ValueError:
        return 4


class Coach:
    def __init__(self, sessions, provider, whatsapp=False):
        self.sessions = sessions
        self.provider = provider
        self.whatsapp = whatsapp

    def generate(self, db, settings, day, purpose, schema, goal=None, tasks=(), lighter=False):
        if settings.paused:
            return None
        used = db.scalar(select(func.count()).select_from(CoachAction).where(
            CoachAction.kind == "ai_call", CoachAction.day == day,
        ))
        if used >= daily_cap():
            return None
        inputs = outputs = 0
        result = None
        try:
            raw, inputs, outputs = self.provider.generate(
                purpose, summary_context(db, settings, day, goal, tasks, lighter), schema,
            )
            result = validated(raw, schema)
        except Exception:
            # Never interpolate provider messages or request data into logs.
            pass
        event(db, day, "ai_call", provider=self.provider.name, purpose=purpose,
              outcome="ok" if result else "fallback", input_tokens=inputs, output_tokens=outputs,
              estimated_usd=estimate_cost(self.provider.name, inputs, outputs))
        return result
