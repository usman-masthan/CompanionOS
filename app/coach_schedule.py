"""Time-zone-aware coach delivery using the existing durable WhatsApp outbox."""

from datetime import timedelta

from sqlalchemy import select

from .coach import current_tasks, event, local_time, lock_settings
from .coach_ai import BriefOutput, redacted
from .coach_goals import active_goal, habit_progress
from .coach_models import Checkin, CoachMessage, CoachSettings, Suggestion
from .coach_review import active_review, review, review_message
from .coach_suggestions import MoveDue, expire, label, propose
from .db import WhatsAppJob, now
from .google_service import digest
from .seed import insert_missing


def clock_minute(text):
    hour, minute = map(int, text.split(":"))
    return hour * 60 + minute


def in_quiet_hours(stamp, settings):
    minute = stamp.hour*60 + stamp.minute
    start, end = clock_minute(settings.quiet_start), clock_minute(settings.quiet_end)
    if start == end:
        return False
    return start <= minute < end if start < end else minute >= start or minute < end


def queue_delivery_gate(db, job_id, at):
    prefs = db.get(CoachSettings, 1)
    if not prefs or prefs.paused or not active_goal(db):
        return "cancelled"
    if in_quiet_hours(local_time(db, at), prefs):
        return "pending"
    record = db.scalar(select(CoachMessage).where(CoachMessage.job_id == job_id))
    if record and record.kind == "nudge" and record.day != local_time(db, at).date():
        return "expired"
    return None


def publish(db, coach, key, day, kind, text, tasks=()):
    job = digest(f"coach:{key}") if coach.whatsapp else None
    created = insert_missing(db, CoachMessage, {
        "key": key, "day": day, "kind": kind, "body": text,
        "task_ids": [task.id for task in tasks], "job_id": job,
    })
    if not created:
        return False
    if job:
        insert_missing(db, WhatsAppJob, {"id": job, "kind": "coach", "message": text})
    event(db, day, "message_created", message_key=key, kind_name=kind)
    return True


def checkin_for(db, day):
    insert_missing(db, Checkin, {"date": day})
    return db.get(Checkin, day)


def morning_brief(db, coach, prefs, goal, day, key):
    recent = db.scalar(select(Checkin).where(Checkin.date.between(day-timedelta(days=1), day))
                       .order_by(Checkin.date.desc()).limit(1))
    lighter = bool(recent and (recent.sleep == "bad" or recent.energy in (1, 2)))
    tasks = current_tasks(db, day) if prefs.use_tasks else []
    generated = coach.generate(db, prefs, day, "brief", BriefOutput, goal, tasks, lighter)
    lighter = lighter or bool(generated and generated.emphasis == "small_step")
    top = tasks[:1 if lighter else 3]
    heading = "Good morning. One small step is enough today." if lighter else (
        "Morning brief. Start with the first task." if prefs.tone == "direct" else
        "Good morning. Choose a manageable start.")
    parts = [heading, f"Goal: {redacted(goal.title, 80)}"]
    for index, task in enumerate(top, 1):
        reason = "Closing this loop makes room for your goal" if task.due < day else "This makes time for your goal today"
        parts.append(f"{index}. {redacted(task.title, 65)} — {reason}.")
    if not top:
        parts.append("No due tasks in this brief. You can start with a habit.")
    habits = habit_progress(db, goal, day)[:2 if lighter else 5]
    if habits:
        parts.append("Today's habits: " + ", ".join(redacted(item["title"], 24) for item in habits))
    next_week = active_review(db, goal, day)
    if next_week:
        parts.append("This week's focus: " + redacted(next_week[0], 55))
    parts.append("Reply Energy 1–5 and Sleep good, ok, or bad.")
    publish(db, coach, key, day, "morning", "\n".join(parts), top)


def evening_brief(db, coach, prefs, day, key):
    wording = "Evening check-in. What moved forward?" if prefs.tone == "direct" else (
        "Take a moment to notice what moved forward today. Small progress counts.")
    parts = [wording, "Reply Win: … or Blocker: … . It's okay to leave either blank."]
    tasks = current_tasks(db, day) if prefs.use_tasks else []
    for task in tasks[:1]:
        prior = db.scalars(select(Suggestion).where(Suggestion.kind == "move_due",
                                                   Suggestion.status == "pending")).all()
        suggestion = next((row for row in prior if row.payload.get("task_id") == task.id), None)
        if not suggestion:
            suggestion = propose(db, day, MoveDue(kind="move_due", task_id=task.id, due=day+timedelta(days=1)),
                                 "Give an unfinished task a clear next opportunity.")
        parts.append(f"Suggestion {suggestion.id}: {redacted(label(suggestion), 180)}. "
                     f"Reply Approve {suggestion.id} or Reject {suggestion.id}.")
    publish(db, coach, key, day, "evening", "\n".join(parts))


def make_nudge(db, coach, prefs, goal, day, at, morning, minute, id_prefix):
    if prefs.nudge_cap == 0 or minute < morning + 120:
        return
    checkin = db.get(Checkin, day)
    if checkin and (checkin.skip_nudges or checkin.nudge_after and checkin.nudge_after > at
                    or checkin.energy in (1, 2) or checkin.sleep == "bad"):
        return
    sent = db.scalars(select(CoachMessage).where(CoachMessage.day == day, CoachMessage.kind == "nudge")
                      .order_by(CoachMessage.created_at.desc()).limit(prefs.nudge_cap)).all()
    if len(sent) >= prefs.nudge_cap or sent and at-sent[0].created_at < timedelta(minutes=90):
        return
    tasks = current_tasks(db, day) if prefs.use_tasks else []
    if not tasks:
        return
    text = f"One next step: {redacted(tasks[0].title, 100)}." if prefs.tone == "direct" else (
        f"If you have room for it, try one small step on {redacted(tasks[0].title, 100)}.")
    publish(db, coach, f"{id_prefix}:nudge:{len(sent)+1}", day, "nudge", text + " Reply Later or Skip.")


def schedule(coach, at=None):
    at = at or now()
    with coach.sessions.begin() as db:
        goal = active_goal(db)
        if not goal:
            return
        prefs = lock_settings(db)
        goal = active_goal(db)
        if not goal or prefs.paused:
            return
        local = local_time(db, at)
        day = local.date()
        expire(db, at)
        if in_quiet_hours(local, prefs):
            return
        minute = local.hour*60 + local.minute
        morning, evening = clock_minute(prefs.morning), clock_minute(prefs.evening)
        prefix = day.isoformat()
        morning_key, evening_key = f"{prefix}:morning", f"{prefix}:evening"
        if morning <= minute < evening:
            if db.get(CoachMessage, morning_key) is None:
                morning_brief(db, coach, prefs, goal, day, morning_key)
            elif minute < evening-60:
                make_nudge(db, coach, prefs, goal, day, at, morning, minute, prefix)
        if minute >= evening and db.get(CoachMessage, evening_key) is None:
            evening_brief(db, coach, prefs, day, evening_key)
        weekly_key = f"{prefix}:weekly"
        if local.weekday() == 6 and minute >= evening and db.get(CoachMessage, weekly_key) is None:
            draft = review(db, goal, day, at, prefs.use_tasks)
            publish(db, coach, weekly_key, day, "weekly", review_message(draft))
