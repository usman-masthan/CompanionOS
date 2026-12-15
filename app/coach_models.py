"""Persistent state for the single-owner coach."""

from datetime import date as Date, datetime

from sqlalchemy import ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, UTCDateTime, now


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    answers: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    started_on: Mapped[Date | None]
    ended_on: Mapped[Date | None]


class GoalPlan(Base):
    __tablename__ = "goal_plans"
    __table_args__ = (UniqueConstraint("goal_id", "period"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    period: Mapped[str] = mapped_column(String(16))
    content: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class Habit(Base):
    __tablename__ = "habits"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))


class HabitLog(Base):
    __tablename__ = "habit_logs"
    __table_args__ = (UniqueConstraint("habit_id", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(ForeignKey("habits.id", ondelete="CASCADE"))
    date: Mapped[Date]


class Checkin(Base):
    __tablename__ = "checkins"

    date: Mapped[Date] = mapped_column(primary_key=True)
    energy: Mapped[int | None]
    sleep: Mapped[str | None] = mapped_column(String(8))
    wins: Mapped[str] = mapped_column(Text, default="")
    blockers: Mapped[str] = mapped_column(Text, default="")
    nudge_after: Mapped[datetime | None] = mapped_column(UTCDateTime())
    skip_nudges: Mapped[bool] = mapped_column(default=False)


class CoachMessage(Base):
    __tablename__ = "coach_messages"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    day: Mapped[Date] = mapped_column(index=True)
    body: Mapped[str] = mapped_column(Text)
    task_ids: Mapped[list] = mapped_column(JSON, default=list)
    job_id: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)


class Suggestion(Base):
    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    undo_data: Mapped[dict | None] = mapped_column(JSON)
    undone_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class CoachSettings(Base):
    __tablename__ = "coach_settings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    tone: Mapped[str] = mapped_column(String(8), default="gentle")
    quiet_start: Mapped[str] = mapped_column(String(5), default="21:00")
    quiet_end: Mapped[str] = mapped_column(String(5), default="07:00")
    nudge_cap: Mapped[int] = mapped_column(default=1)
    paused: Mapped[bool] = mapped_column(default=False)
    crisis_hold: Mapped[bool] = mapped_column(default=False)
    morning: Mapped[str] = mapped_column(String(5), default="08:00")
    evening: Mapped[str] = mapped_column(String(5), default="19:00")
    use_tasks: Mapped[bool] = mapped_column(default=True)
    use_goal: Mapped[bool] = mapped_column(default=False)
    use_checkins: Mapped[bool] = mapped_column(default=False)
    revision: Mapped[int] = mapped_column(default=0)


class CoachAction(Base):
    __tablename__ = "coach_action_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    day: Mapped[Date] = mapped_column(index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
