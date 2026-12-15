"""Weekly reviews are summaries and drafts. They never edit workspace tasks."""

from datetime import datetime, time, timedelta

from pydantic import Field
from sqlalchemy import func, select

from .coach import local_time
from .coach_ai import ShortText, StrictOutput
from .coach_models import Checkin, GoalPlan, Habit, HabitLog
from .db import Task


class ReviewEdit(StrictOutput):
    next_week: list[ShortText] = Field(min_length=1, max_length=5)


def review(db, goal, day, at, use_tasks):
    period = f"week:{day}"
    existing = db.scalar(select(GoalPlan).where(GoalPlan.goal_id == goal.id, GoalPlan.period == period))
    if existing:
        return existing
    start = day-timedelta(days=6)
    checkins = db.scalars(select(Checkin).where(Checkin.date.between(start, day))).all()
    logged = db.scalar(select(func.count()).select_from(HabitLog).join(Habit)
                       .where(Habit.goal_id == goal.id, HabitLog.date.between(start, day)))
    completed = unfinished = 0
    if use_tasks:
        first = datetime.combine(start, time.min, tzinfo=local_time(db, at).tzinfo)
        completed = db.scalar(select(func.count()).select_from(Task).where(
            Task.completed.is_(True), Task.completed_at.between(first, at),
        ))
        unfinished = db.scalar(select(func.count()).select_from(Task).where(
            Task.completed.is_(False), Task.due <= day,
        ))
    low = sum((row.energy is not None and row.energy <= 2) or row.sleep == "bad" for row in checkins)
    wins = sum(bool(row.wins) for row in checkins)
    blockers = sum(bool(row.blockers) for row in checkins)
    next_week = ["Pick one time for a short focus session.", "Keep one habit that felt manageable.",
                 "Review unfinished work before committing to new tasks."]
    if low:
        next_week[0] = "Use shorter work blocks on lower-energy days."
    plan = GoalPlan(goal_id=goal.id, period=period, content={
        "moved": f"{logged} habit check-ins and {wins} days with a recorded win."
        + (f" {completed} tasks completed." if use_tasks else ""),
        "blocked": f"{blockers} days with a recorded blocker."
        + (f" {unfinished} due tasks are still open." if use_tasks else ""),
        "pattern": (f"Lower energy or poor sleep on {low} of {len(checkins)} check-in days."
                    if checkins else "No check-ins yet. Start with one brief note next week."),
        "next_week": next_week,
    })
    db.add(plan)
    db.flush()
    return plan


def active_review(db, goal, day):
    result = db.scalar(select(GoalPlan).where(
        GoalPlan.goal_id == goal.id, GoalPlan.status == "approved", GoalPlan.period.like("week:%"),
        GoalPlan.period >= f"week:{day-timedelta(days=7)}", GoalPlan.period < f"week:{day}",
    ).order_by(GoalPlan.period.desc()).limit(1))
    return result.content["next_week"] if result else []


def review_message(plan):
    return "\n".join([
        "Weekly review", plan.content["moved"], plan.content["blocked"], plan.content["pattern"],
        "Open Coach → Goal to review, edit and approve next week’s draft.",
    ])
