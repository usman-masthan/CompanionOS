"""Validate, apply and safely undo the only four actions the coach can propose."""

from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, ValidationError
from sqlalchemy import select, update

from .coach import event
from .coach_goals import active_goal, get_goal
from .coach_models import Habit, HabitLog, Suggestion
from .db import Audit, Task, now

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Identifier = Annotated[str, Field(min_length=1, max_length=36)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MoveDue(Action):
    kind: Literal["move_due"]
    task_id: Identifier
    due: date


class Priority(Action):
    kind: Literal["priority"]
    task_id: Identifier
    priority: Literal["high", "medium", "low"]


class Split(Action):
    kind: Literal["split"]
    task_id: Identifier
    steps: list[Text] = Field(min_length=2, max_length=5)


class AddHabit(Action):
    kind: Literal["add_habit"]
    title: Text


AllowedAction = Annotated[MoveDue | Priority | Split | AddHabit, Field(discriminator="kind")]
actions = TypeAdapter(AllowedAction)


def task_for(db, task_id):
    row = db.get(Task, task_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Task not found.")
    return row


def expire(db, at=None):
    at = at or now()
    db.execute(update(Suggestion).where(
        Suggestion.status == "pending", Suggestion.created_at <= at-timedelta(hours=48),
    ).values(status="expired", decided_at=at))


def propose(db, day, action, reason):
    payload = action.model_dump(mode="json")
    if isinstance(action, AddHabit):
        goal = active_goal(db)
        if not goal:
            raise HTTPException(409, "Approve and activate a goal before adding a habit.")
        payload["goal_id"] = goal.id
    else:
        task = task_for(db, action.task_id)
        if task.completed:
            raise HTTPException(409, "This task is already complete.")
        payload["task_title"] = task.title
        if isinstance(action, MoveDue):
            payload["before"] = task.due.isoformat() if task.due else None
        elif isinstance(action, Priority):
            payload["before"] = task.priority
    row = Suggestion(kind=action.kind, payload=payload, reason=reason)
    db.add(row)
    db.flush()
    event(db, day, "suggestion_created", suggestion_id=row.id)
    return row


def label(row):
    info = row.payload
    if row.kind == "move_due":
        return f"Move {info['task_title']} to {info['due']}"
    if row.kind == "priority":
        return f"Set {info['task_title']} to {info['priority']} priority"
    if row.kind == "split":
        return f"Split {info['task_title']} into steps: {', '.join(info['steps'])}"
    if row.kind == "add_habit":
        return f"Add the habit {info['title']}"
    return "Unsupported suggestion"


def decision(db, day, identifier, choice):
    expire(db)
    row = db.get(Suggestion, identifier, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Suggestion not found.")
    if choice == "undo":
        return undo(db, day, row)
    if row.status != "pending":
        return row
    if choice == "approve":
        row.undo_data = apply(db, row)
        row.status = "approved"
    else:
        row.status = "rejected"
    row.decided_at = now()
    event(db, day, f"suggestion_{row.status}", suggestion_id=row.id)
    return row


def apply(db, row):
    values = {key: value for key, value in row.payload.items() if key not in {"goal_id","task_title","before"}}
    try:
        action = actions.validate_python(values)
    except ValidationError:
        raise HTTPException(409, "This action is outside the coach allowlist.") from None
    if action.kind != row.kind:
        raise HTTPException(409, "This action is outside the coach allowlist.")
    if isinstance(action, AddHabit):
        goal = get_goal(db, row.payload.get("goal_id"))
        if goal.status != "active":
            raise HTTPException(409, "The goal is no longer active.")
        habit = Habit(goal_id=goal.id, title=action.title)
        db.add(habit)
        db.flush()
        return {"id": habit.id, "title": habit.title}
    task = task_for(db, action.task_id)
    if task.completed:
        raise HTTPException(409, "The task is already complete.")
    if isinstance(action, Split):
        children = [Task(title=step, due=task.due, priority=task.priority, category=task.category)
                    for step in action.steps]
        db.add_all(children)
        db.flush()
        db.add_all(Audit(action="task.created", record_id=child.id) for child in children)
        return {"children": [{"id": t.id, "title": t.title, "priority": t.priority, "category": t.category,
                              "due": t.due.isoformat() if t.due else None} for t in children]}
    field = "due" if isinstance(action, MoveDue) else "priority"
    value = getattr(action, field)
    before = getattr(task, field)
    if isinstance(before, date):
        before = before.isoformat()
    if before != row.payload["before"]:
        raise HTTPException(409, "This task changed after the suggestion was drafted.")
    setattr(task, field, value)
    db.add(Audit(action="task.updated", record_id=task.id))
    return {"task_id": task.id, "before": before, "after": values[field]}


def undo(db, day, row):
    if row.undone_at:
        return row
    if row.status != "approved" or not row.undo_data:
        raise HTTPException(409, "Only an approved suggestion can be undone.")
    data = row.undo_data
    if row.kind == "add_habit":
        habit = db.get(Habit, data["id"], with_for_update=True)
        if habit is None or habit.title != data["title"] or db.scalar(
            select(HabitLog.id).where(HabitLog.habit_id == habit.id).limit(1),
        ):
            raise HTTPException(409, "This habit changed or already has progress.")
        db.delete(habit)
    elif row.kind == "split":
        for child in data["children"]:
            task = task_for(db, child["id"])
            due = task.due.isoformat() if task.due else None
            if (task.title, task.category, task.priority, due, task.completed, task.notes) != (
                child["title"], child["category"], child["priority"], child["due"], False, "",
            ):
                raise HTTPException(409, "A task step changed after it was created.")
            db.delete(task)
            db.add(Audit(action="task.removed", record_id=task.id))
    elif row.kind in {"move_due", "priority"}:
        task = task_for(db, data["task_id"])
        field = "due" if row.kind == "move_due" else "priority"
        current = getattr(task, field)
        if isinstance(current, date):
            current = current.isoformat()
        if current != data["after"]:
            raise HTTPException(409, "The task changed after approval.")
        before = date.fromisoformat(data["before"]) if field == "due" and data["before"] else data["before"]
        setattr(task, field, before)
        db.add(Audit(action="task.updated", record_id=task.id))
    else:
        raise HTTPException(409, "This action is outside the coach allowlist.")
    row.undone_at = now()
    event(db, day, "suggestion_undone", suggestion_id=row.id)
    return row
