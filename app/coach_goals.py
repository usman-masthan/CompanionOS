"""Owner-directed goal, draft and habit lifecycle."""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from .coach import cancel_coach_queue, crisis_response, current_tasks, event
from .coach_ai import DEFAULT_PLAN, PlanOutput
from .coach_models import Goal, GoalPlan, Habit, HabitLog
from .db import now
from .seed import insert_missing

QUESTIONS = (
    "What routine would make this goal easier to work on?",
    "What usually gets in the way?",
    "How much time can you realistically set aside?",
    "What would tell you the 30 days went well?",
)


def latest_goal(db):
    return db.scalar(select(Goal).order_by(Goal.id.desc()).limit(1))


def active_goal(db):
    return db.scalar(select(Goal).where(Goal.status == "active").order_by(Goal.id.desc()).limit(1))


def get_goal(db, goal_id):
    item = db.get(Goal, goal_id)
    if item is None:
        raise HTTPException(404, "Goal not found.")
    return item


def get_plan(db, plan_id):
    item = db.get(GoalPlan, plan_id)
    if item is None:
        raise HTTPException(404, "Plan not found.")
    return item


def create_goal(db, settings, day, title):
    care = crisis_response(db, settings, day, title)
    if care is not None:
        return {"care": care}
    existing = latest_goal(db)
    if existing and existing.status != "ended":
        raise HTTPException(409, "End the current goal before starting a new one.")
    goal = Goal(title=title)
    db.add(goal)
    db.flush()
    event(db, day, "goal_created", goal_id=goal.id)
    return {"goal": goal, "question": QUESTIONS[0]}


def answer_goal(db, coach, settings, day, goal_id, question_number, answer):
    item = get_goal(db, goal_id)
    care = crisis_response(db, settings, day, answer)
    if care is not None:
        return {"care": care}
    if item.status != "draft" or question_number != len(item.answers) + 1 or question_number > len(QUESTIONS):
        raise HTTPException(409, "Reload the goal before answering the next question.")
    item.answers = [*item.answers, answer]
    if question_number < len(QUESTIONS):
        return {"goal": item, "question": QUESTIONS[question_number]}
    generated = coach.generate(db, settings, day, "plan", PlanOutput, item, current_tasks(db, day))
    draft = GoalPlan(goal_id=item.id, period="initial", content=generated.model_dump() if generated else DEFAULT_PLAN)
    db.add(draft)
    db.flush()
    event(db, day, "plan_drafted", plan_id=draft.id)
    return {"goal": item, "plan": draft}


def approve_plan(db, day, item):
    goal = get_goal(db, item.goal_id)
    if item.status == "approved":
        return item
    if item.status != "draft" or goal.status == "ended":
        raise HTTPException(409, "This plan is no longer available for approval.")
    if item.period == "initial":
        if goal.status != "draft":
            raise HTTPException(409, "This goal already has an active plan.")
        db.add_all(Habit(goal_id=goal.id, title=title) for title in dict.fromkeys(item.content["habits"]))
        goal.status = "active"
        goal.started_on = day
    item.status = "approved"
    item.decided_at = now()
    event(db, day, "plan_approved", plan_id=item.id)
    return item


def change_goal_status(db, day, goal_id, action):
    item = get_goal(db, goal_id)
    allowed = {"pause": ("active", "paused"), "resume": ("paused", "active")}
    if action == "end":
        if item.status != "ended":
            item.status = "ended"
            item.ended_on = day
    elif item.status == allowed[action][0]:
        item.status = allowed[action][1]
    elif item.status != allowed[action][1]:
        raise HTTPException(409, "This goal cannot make that transition.")
    if action in {"pause", "end"}:
        cancel_coach_queue(db)
    event(db, day, f"goal_{action}", goal_id=item.id)
    return item


def log_habit(db, day, habit_id):
    item = db.get(Habit, habit_id)
    if not item:
        raise HTTPException(404, "Habit not found.")
    if get_goal(db, item.goal_id).status != "active":
        raise HTTPException(409, "Resume the goal before recording a habit.")
    if insert_missing(db, HabitLog, {"habit_id": habit_id, "date": day}):
        event(db, day, "habit_logged", habit_id=habit_id)
    return item


def habit_progress(db, goal, day):
    if not goal:
        return []
    habits = db.scalars(select(Habit).where(Habit.goal_id == goal.id).order_by(Habit.id)).all()
    if not habits:
        return []
    logs = {}
    for habit_id, logged in db.execute(select(HabitLog.habit_id, HabitLog.date)
                                       .where(HabitLog.habit_id.in_([habit.id for habit in habits]))
                                       .order_by(HabitLog.date)):
        logs.setdefault(habit_id, []).append(logged)
    result = []
    monday = day - timedelta(days=day.weekday())
    for habit in habits:
        dates = logs.get(habit.id, [])
        best = run = 0
        previous = None
        for logged in dates:
            run = run + 1 if previous and logged - previous == timedelta(days=1) else 1
            best = max(best, run)
            previous = logged
        result.append({"id": habit.id, "title": habit.title, "today": day in dates, "best_streak": best,
                       "this_week": sum(monday <= logged <= day for logged in dates), "total": len(dates)})
    return result
