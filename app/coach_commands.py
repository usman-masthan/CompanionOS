"""Explicit owner commands and supportive crisis handling for WhatsApp."""

import re
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from .coach import cancel_coach_queue, crisis_response, event, local_time, lock_settings
from .coach_ai import CARE, CRISIS, redacted
from .coach_models import CoachMessage, Suggestion
from .coach_schedule import checkin_for
from .coach_suggestions import decision, expire, label, task_for
from .db import Audit, now

CHECKIN = re.compile(r"(energy|sleep)\s+(\S+)", re.I)
REFLECTION = re.compile(r"(win|blocker):\s*(.*)", re.I | re.S)
NUMBERED = re.compile(r"(done|approve|reject)\s+([0-9]{1,9})", re.I)
SIMPLE = {"suggestions", "later", "skip", "pause coach", "resume coach", "coach tone gentle", "coach tone direct"}


def save_checkin(db, prefs, day, fields):
    care = crisis_response(db, prefs, day, " ".join(fields.get(key) or "" for key in ("wins", "blockers")))
    if care is not None:
        return {"care": care}
    row = checkin_for(db, day)
    for field, value in fields.items():
        setattr(row, field, value)
    event(db, day, "checkin_recorded", fields=sorted(fields))
    return {"checkin": row}


def pause(db, prefs, day, enabled):
    prefs.paused = enabled
    if enabled:
        cancel_coach_queue(db)
    else:
        prefs.crisis_hold = False
    event(db, day, "coach_paused" if enabled else "coach_resumed")


def record_reply(db, job):
    if not job.message:
        return
    text = job.command.strip()
    words = " ".join(text.lower().split())
    if job.message == CARE:
        care = db.scalar(select(CoachMessage).where(CoachMessage.kind == "care")
                         .order_by(CoachMessage.created_at.desc()).limit(1))
        if care:
            care.job_id = job.id
    elif words in SIMPLE or CHECKIN.fullmatch(words) or REFLECTION.fullmatch(text) or NUMBERED.fullmatch(words):
        day = local_time(db).date()
        key = f"reply:{job.id}"
        db.add(CoachMessage(key=key, day=day, kind="owner_reply", body=job.message, job_id=job.id))
        event(db, day, "message_created", message_key=key, kind_name="owner_reply")


def command_reply(db, text):
    words = " ".join(text.lower().split())
    checkin, reflection, numbered = CHECKIN.fullmatch(words), REFLECTION.fullmatch(text), NUMBERED.fullmatch(words)
    if not (CRISIS.search(text) or checkin or reflection or numbered or words in SIMPLE):
        return None
    prefs = lock_settings(db)
    day = local_time(db).date()
    care = crisis_response(db, prefs, day, text)
    if care is not None:
        return care
    try:
        if checkin:
            field, raw = checkin.groups()
            if field == "energy" and raw in {"1","2","3","4","5"}:
                save_checkin(db, prefs, day, {field: int(raw)})
                return f"Recorded energy {raw}."
            if field == "sleep" and raw in {"good","ok","bad"}:
                save_checkin(db, prefs, day, {field: raw})
                return f"Recorded sleep as {raw}."
            return "Use Energy 1–5 or Sleep good, ok, or bad."
        if reflection:
            field, value = reflection.groups()
            if not value.strip():
                return "Add a short note after Win: or Blocker:."
            plural = "wins" if field.lower() == "win" else "blockers"
            save_checkin(db, prefs, day, {plural: value.strip()[:300]})
            return f"Recorded your {field.lower()} for today."
        if numbered:
            choice, identifier = numbered[1], int(numbered[2])
            if choice != "done":
                item = decision(db, day, identifier, choice)
                return f"Suggestion {item.id} is {item.status}."
            record = db.get(CoachMessage, f"{day}:morning")
            if not record or not 1 <= identifier <= len(record.task_ids):
                return "Choose a task number from today's morning brief."
            task = task_for(db, record.task_ids[identifier-1])
            if not task.completed:
                task.completed, task.completed_at = True, now()
                db.add(Audit(action="task.completed", record_id=task.id))
                event(db, day, "owner_completed_task", task_id=task.id)
            return f"Task {identifier} marked complete."
        if words == "suggestions":
            expire(db)
            rows = db.scalars(select(Suggestion).where(Suggestion.status == "pending")
                              .order_by(Suggestion.id).limit(4)).all()
            return "\n".join([f"{row.id}. {redacted(label(row), 120)}. {redacted(row.reason, 80)}"
                              for row in rows] + ["Reply Approve N or Reject N."]) if rows else "No pending coach suggestions."
        if words in {"later","skip"}:
            row = checkin_for(db, day)
            if words == "skip":
                row.skip_nudges = True
            else:
                row.nudge_after = now()+timedelta(hours=2)
            cancel_coach_queue(db, nudges_only=True)
            event(db, day, "nudge_skipped" if words == "skip" else "nudge_deferred")
            return "Skipped nudges for today." if words == "skip" else "Nudges deferred for two hours."
        if words.startswith("coach tone "):
            prefs.tone = words.split()[-1]
            event(db, day, "coach_tone_changed", tone=prefs.tone)
            return f"Coach tone set to {prefs.tone}."
        pause(db, prefs, day, words == "pause coach")
        return "Coach paused." if prefs.paused else "Coach resumed."
    except HTTPException as exc:
        return exc.detail
