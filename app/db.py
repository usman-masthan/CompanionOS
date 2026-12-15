import os
from datetime import UTC, date as Date, datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, JSON, ForeignKey, String, Text, TypeDecorator, create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now() -> datetime:
    return datetime.now(UTC)


def uid() -> str:
    return str(uuid4())


def database_url() -> str | URL:
    if url := os.environ.get("LIFEOS_DATABASE_URL"):
        return url
    if host := os.environ.get("LIFEOS_DATABASE_HOST"):
        return URL.create(
            "postgresql+psycopg", username="lifeos",
            password=os.environ["LIFEOS_DB_PASSWORD"], host=host, database="lifeos",
        )
    return "sqlite:///lifeos.db"


DATABASE_URL = database_url()
engine = create_engine(DATABASE_URL, pool_pre_ping=True, hide_parameters=True)
Session = sessionmaker(engine, expire_on_commit=False)


class UTCDateTime(TypeDecorator):
    """Store UTC timestamps consistently in PostgreSQL and SQLite."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


class Base(DeclarativeBase):
    pass


class Settings(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(80), default="Personal workspace")
    timezone: Mapped[str] = mapped_column(String(80), default="Asia/Colombo")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(8))
    due: Mapped[Date | None] = mapped_column(index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    completed: Mapped[bool] = mapped_column(default=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)


class Milestone(Base):
    __tablename__ = "milestones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    title: Mapped[str] = mapped_column(String(160))
    due: Mapped[Date] = mapped_column(index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    completed: Mapped[bool] = mapped_column(default=False)


class Programme(Base):
    __tablename__ = "learning_programmes"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    total: Mapped[int]


class Attempt(Base):
    __tablename__ = "challenge_attempts"
    __table_args__ = (CheckConstraint("challenge_number > 0"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    programme: Mapped[str] = mapped_column(ForeignKey("learning_programmes.id"), index=True)
    challenge_number: Mapped[int]
    status: Mapped[str] = mapped_column(String(12))
    duration_minutes: Mapped[int]
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)


class Activity(Base):
    __tablename__ = "activity_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    title: Mapped[str] = mapped_column(String(160))
    date: Mapped[Date] = mapped_column(index=True)
    duration_minutes: Mapped[int]
    notes: Mapped[str] = mapped_column(Text, default="")


class Audit(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    action: Mapped[str] = mapped_column(String(32))
    record_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)


class GoogleAccount(Base):
    __tablename__ = "google_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    subject: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    refresh_secret: Mapped[str] = mapped_column(Text)
    access_secret: Mapped[str] = mapped_column(Text)
    access_expires: Mapped[datetime] = mapped_column(UTCDateTime())
    cursors: Mapped[dict] = mapped_column(JSON, default=dict)
    next_poll: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    last_poll: Mapped[datetime | None] = mapped_column(UTCDateTime())
    error: Mapped[str | None] = mapped_column(String(300))
    reconnect: Mapped[bool] = mapped_column(default=False)


class GoogleOAuthState(Base):
    __tablename__ = "google_oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    verifier: Mapped[str] = mapped_column(String(100))
    account_id: Mapped[str | None] = mapped_column(String(36))
    expires: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class SavedMail(Base):
    __tablename__ = "google_saved_mail"

    account_id: Mapped[str] = mapped_column(ForeignKey("google_accounts.id", ondelete="CASCADE"), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    subject: Mapped[str] = mapped_column(String(500))
    sender: Mapped[str] = mapped_column(String(500))
    snippet: Mapped[str] = mapped_column(Text)
    received: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    manually_saved: Mapped[bool] = mapped_column(default=False)


class WhatsAppJob(Base):
    __tablename__ = "whatsapp_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey("google_accounts.id", ondelete="CASCADE"), index=True,
    )
    message: Mapped[str] = mapped_column(Text)
    command: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=now)
    received_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    next_attempt: Mapped[datetime] = mapped_column(UTCDateTime(), default=now, index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    last_error: Mapped[str | None] = mapped_column(String(255))
    provider_message_id: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)


class WhatsAppVerification(Base):
    __tablename__ = "whatsapp_verification"

    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime())
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class WhatsAppDelivery(Base):
    __tablename__ = "whatsapp_delivery"

    provider_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    status: Mapped[str] = mapped_column(String(16))
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime())
