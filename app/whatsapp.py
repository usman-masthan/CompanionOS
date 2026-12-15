import hashlib
import hmac
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import aliased

from .coach_ai import CRISIS
from .coach_commands import command_reply, record_reply
from .coach_schedule import queue_delivery_gate
from .db import Attempt, Audit, Milestone, Programme, Settings, Task, WhatsAppDelivery, WhatsAppJob, WhatsAppVerification, now
from .google_api import GoogleError, clean_text, whatsapp_mail_text
from .google_service import digest
from .seed import insert_missing

WINDOW = timedelta(hours=24)
VERIFICATION_AGE = timedelta(hours=24)
AUTHENTICATED_MESSAGE_MAX_AGE = WINDOW
MAX_ATTEMPTS = 6
SEND_LEASE = timedelta(minutes=2)
RECEIPT_RANK = {"sent": 1, "failed": 2, "delivered": 3, "read": 4}


@dataclass(frozen=True)
class WhatsAppConfig:
    app_secret: str
    verify_token: str
    access_token: str
    phone_id: str
    owner_number: str
    version: str
    template: str
    language: str
    token_expires_at: datetime | None = None

    @classmethod
    def load(cls):
        names = ("APP_SECRET", "VERIFY_TOKEN", "ACCESS_TOKEN", "PHONE_ID", "OWNER_NUMBER")
        values = [os.environ.get(f"LIFEOS_WHATSAPP_{name}", "").strip() for name in names]
        if not any(values):
            return None
        if not all(values):
            raise ValueError("Set all five WhatsApp credentials and owner-number settings.")
        if len(values[1]) < 24:
            raise ValueError("Set a WhatsApp webhook verify token of at least 24 characters.")
        values[4] = values[4].lstrip("+")
        version = os.environ.get("LIFEOS_WHATSAPP_API_VERSION", "v23.0")
        template = os.environ.get("LIFEOS_WHATSAPP_TEMPLATE", "").strip()
        language = os.environ.get("LIFEOS_WHATSAPP_LANGUAGE", "en_US").strip()
        if not re.fullmatch(r"[1-9][0-9]{6,14}", values[4]) or not values[3].isascii() or not values[3].isdigit():
            raise ValueError("Use the Meta phone-number ID and your international WhatsApp number.")
        if not re.fullmatch(r"v[0-9]+\.[0-9]+", version):
            raise ValueError("Use a Meta Graph API version such as v23.0.")
        if template and not re.fullmatch(r"[a-z0-9_]{1,128}", template):
            raise ValueError("Use the exact name of your approved WhatsApp template.")
        expiry_text = os.environ.get("LIFEOS_WHATSAPP_TOKEN_EXPIRES_AT", "").strip()
        expires = None
        if expiry_text:
            try:
                expires = datetime.fromisoformat(expiry_text)
                if expires.utcoffset() is None:
                    raise ValueError()
            except ValueError:
                raise ValueError("Set WhatsApp token expiry to an ISO 8601 timestamp with a timezone.") from None
        return cls(*values, version, template, language, expires)


def valid_provider_id(value):
    return isinstance(value, str) and 0 < len(value) <= 255 and value.isascii() and value.isprintable()


def authentic(secret, raw, signature):
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())


class DeliveryError(Exception):
    def __init__(self, message, retryable):
        super().__init__(message)
        self.retryable = retryable


class WhatsAppService:
    def __init__(self, config, sessions, client, google):
        self.config = config
        self.sessions = sessions
        self.client = client
        self.google = google

    @property
    def verification_key(self):
        return digest(f"{self.config.version}:{self.config.phone_id}:{self.config.access_token}")

    def verification_status(self, db):
        result = db.get(WhatsAppVerification, self.verification_key)
        status = "unverified"
        if result:
            if result.verified_at is None:
                status = "failed"
            elif result.verified_at + VERIFICATION_AGE <= now():
                status = "expired"
            else:
                status = "connected"
        return {"status": status, "verified_at": result.verified_at if result else None}

    def verify_connection(self):
        checked = now()
        verified = False
        try:
            response = self.client.get(
                f"https://graph.facebook.com/{self.config.version}/{self.config.phone_id}",
                params={"fields": "id"},
                headers={"Authorization": f"Bearer {self.config.access_token}"},
            )
            verified = response.is_success and response.json().get("id") == self.config.phone_id
        except (httpx.RequestError, ValueError, AttributeError):
            pass
        values = {"fingerprint": self.verification_key, "checked_at": checked,
                  "verified_at": checked if verified else None}
        with self.sessions.begin() as db:
            insert_missing(db, WhatsAppVerification, [values])
            db.execute(update(WhatsAppVerification).where(
                WhatsAppVerification.fingerprint == values["fingerprint"],
                WhatsAppVerification.checked_at < checked,
            ).values(checked_at=checked, verified_at=values["verified_at"]))
            return self.verification_status(db)

    def accept(self, payload):
        if payload.get("object") != "whatsapp_business_account":
            return
        received = []
        receipts = []
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                if change.get("field") != "messages" or value.get("metadata", {}).get("phone_number_id") != self.config.phone_id:
                    continue
                for receipt in value.get("statuses", []):
                    if not isinstance(receipt, dict) or receipt.get("recipient_id") != self.config.owner_number:
                        continue
                    provider_id, status = receipt.get("id"), receipt.get("status")
                    if not valid_provider_id(provider_id) or not isinstance(status, str) or status not in RECEIPT_RANK:
                        continue
                    try:
                        stamp = datetime.fromtimestamp(int(str(receipt.get("timestamp"))), tz=UTC)
                    except (ValueError, OverflowError, OSError):
                        continue
                    receipts.append((provider_id, status, stamp))
                for item in value.get("messages", []):
                    if item.get("from") != self.config.owner_number or item.get("type") != "text":
                        continue
                    body = item.get("text", {}).get("body", "").strip()
                    if not body or not item.get("id"):
                        continue
                    try:
                        stamp = datetime.fromtimestamp(int(item.get("timestamp", "")), tz=UTC)
                    except (ValueError, OverflowError, OSError):
                        continue
                    if not (now() - AUTHENTICATED_MESSAGE_MAX_AGE <= stamp <= now() + timedelta(seconds=60)):
                        continue
                    signal = CRISIS.search(body)
                    received.append({
                        "id": digest(f"whatsapp:{item['id']}"), "kind": "command",
                        "command": signal.group() if signal else body[:1000],
                        "message": "", "received_at": stamp,
                    })
        if received or receipts:
            with self.sessions.begin() as db:
                # Consistent lock order also covers concurrent, overlapping batches.
                self.record_receipts(db, receipts)
                if received:
                    insert_missing(db, WhatsAppJob, received)
                    db.execute(update(WhatsAppJob).where(
                        WhatsAppJob.kind.in_(("alert", "coach")), WhatsAppJob.status == "waiting",
                    ).values(status="pending", next_attempt=now()))

    @staticmethod
    def record_receipts(db, receipts):
        insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
        current_rank = case(RECEIPT_RANK, value=WhatsAppDelivery.status, else_=0)
        # Delivered/read prove receipt even if a stale failure arrives later.
        for provider_id, status, stamp in sorted(receipts):
            query = insert(WhatsAppDelivery).values(provider_id=provider_id, status=status, recorded_at=stamp)
            db.execute(query.on_conflict_do_update(
                index_elements=[WhatsAppDelivery.provider_id],
                set_={"status": status, "recorded_at": stamp},
                where=or_(current_rank < RECEIPT_RANK[status],
                          (WhatsAppDelivery.status == status) & (WhatsAppDelivery.recorded_at < stamp)),
            ))

    @staticmethod
    def status_counts(db):
        status = func.coalesce(WhatsAppDelivery.status, WhatsAppJob.status)
        return dict(db.execute(select(status, func.count()).select_from(WhatsAppJob)
                               .outerjoin(WhatsAppDelivery, WhatsAppDelivery.provider_id == WhatsAppJob.provider_message_id)
                               .group_by(status)).all())

    def send(self, message, *, template=False):
        payload = {"messaging_product": "whatsapp", "to": self.config.owner_number}
        if template:
            payload.update(type="template", template={
                "name": self.config.template, "language": {"code": self.config.language},
                "components": [{"type": "body", "parameters": [
                    {"type": "text", "text": clean_text(message, 800)},
                ]}],
            })
        else:
            payload.update(type="text", text={"body": message[:4000], "preview_url": False})
        try:
            result = self.client.post(
                f"https://graph.facebook.com/{self.config.version}/{self.config.phone_id}/messages",
                json=payload, headers={"Authorization": f"Bearer {self.config.access_token}"},
            )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as error:
            raise DeliveryError("Could not open a WhatsApp connection.", True) from error
        except httpx.RequestError as error:
            raise DeliveryError("WhatsApp submission outcome is unknown.", False) from error
        if not result.is_success:
            raise DeliveryError(
                "WhatsApp submission outcome is unknown." if result.status_code >= 500
                else f"WhatsApp rejected the message (HTTP {result.status_code}).",
                result.status_code == 429,
            )
        try:
            confirmed = result.json().get("messages", [{}])[0].get("id")
        except (ValueError, IndexError, AttributeError, TypeError, KeyError):
            confirmed = None
        if not valid_provider_id(confirmed):
            raise DeliveryError("WhatsApp did not confirm that it accepted the message.", False)
        return confirmed

    @staticmethod
    def ready(at):
        # Owner commands share one ordered stream. Alerts have no dependency on it.
        earlier = aliased(WhatsAppJob)
        has_predecessor = select(earlier.id).where(
            earlier.kind == "command", earlier.status.in_(("pending", "sending")),
            or_(earlier.created_at < WhatsAppJob.created_at,
                (earlier.created_at == WhatsAppJob.created_at) & (earlier.id < WhatsAppJob.id)),
        ).correlate(WhatsAppJob).exists()
        return (WhatsAppJob.status == "pending", WhatsAppJob.next_attempt <= at,
                or_(WhatsAppJob.kind != "command", ~has_predecessor))

    def due(self):
        at = now()
        with self.sessions.begin() as db:
            db.execute(update(WhatsAppJob).where(
                WhatsAppJob.status == "sending", WhatsAppJob.next_attempt <= at,
            ).values(status="dead_letter", last_error="Worker interrupted. Submission outcome is unknown."))
            return db.scalars(select(WhatsAppJob.id).where(*self.ready(at))
                              .order_by(WhatsAppJob.kind != "command", WhatsAppJob.created_at, WhatsAppJob.id)
                              .limit(12)).all()

    def window_open(self, db):
        stamp = db.scalar(select(func.max(WhatsAppJob.received_at)))
        return bool(stamp and stamp > now() - WINDOW)

    def claim(self, job_id):
        at = now()
        lease = at + SEND_LEASE
        with self.sessions.begin() as db:
            item = db.scalar(update(WhatsAppJob).where(
                WhatsAppJob.id == job_id, *self.ready(at),
            ).values(status="sending", next_attempt=lease).returning(WhatsAppJob))
            if not item:
                return None
            if item.kind == "coach":
                blocked = queue_delivery_gate(db, item.id, at)
                if blocked:
                    item.status = blocked
                    if blocked == "pending":
                        item.next_attempt = at + timedelta(minutes=5)
                    else:
                        item.message = ""
                    return None
            open_window = self.window_open(db)
            if item.kind == "command" and (not open_window or item.received_at <= at - WINDOW):
                item.status = "expired"
                item.command = None
            elif not open_window and not self.config.template:
                item.status = "waiting"
            else:
                item.attempts += 1
                return lease, not open_window
        return None

    def prepare(self, job_id, lease):
        with self.sessions.begin() as db:
            item = db.scalar(select(WhatsAppJob).where(
                WhatsAppJob.id == job_id, WhatsAppJob.status == "sending",
                WhatsAppJob.next_attempt == lease, WhatsAppJob.next_attempt > now(),
            ).with_for_update())
            if not item:
                return None
            if item.command:
                item.message = self.reply(db, item.command)
                record_reply(db, item)
                # Commit the action and reply together. Delivery retries reuse the reply.
                item.command = None
                if not item.message:
                    item.status = "cancelled"
            return item.message

    def finish(self, job_id, lease, error=None, *, provider_id=None):
        with self.sessions.begin() as db:
            item = db.scalar(select(WhatsAppJob).where(
                WhatsAppJob.id == job_id, WhatsAppJob.status == "sending",
                WhatsAppJob.next_attempt == lease,
            ).with_for_update())
            if not item:
                return
            if error:
                item.last_error = str(error)
                if error.retryable and item.attempts < MAX_ATTEMPTS:
                    item.status = "pending"
                    item.next_attempt = now() + timedelta(seconds=min(900, 15 * 2 ** item.attempts))
                else:
                    item.status = "dead_letter"
            else:
                item.message = ""
                item.status = "accepted"
                item.provider_message_id = provider_id
                item.last_error = None

    def deliver(self, job_id):
        claim = self.claim(job_id)
        if not claim:
            return
        lease, template = claim
        try:
            message = self.prepare(job_id, lease)
        except Exception:
            self.finish(job_id, lease, DeliveryError("Could not prepare WhatsApp message.", True))
            return
        if not message or now() >= lease:
            self.finish(job_id, lease, DeliveryError("No message was submitted.", False))
            return
        try:
            provider_id = self.send(message, template=template)
        except DeliveryError as error:
            self.finish(job_id, lease, error)
        else:
            self.finish(job_id, lease, provider_id=provider_id)

    def reply(self, db, command):
        words = command.strip()
        coach_reply = command_reply(db, words)
        if coach_reply is not None:
            return coach_reply
        normalized = " ".join(words.lower().rstrip("?!").split())
        if normalized in {"help", "commands", "hi", "hello"}:
            return ("CompanionOS commands\nSummary · Tasks · Important mail · Find mail <query> · Calendar · Find files <name>\n"
                    "Add task <title> · Completed DevOps Day 13 · Completed MLOps Day 8\n"
                    "Coach: Energy 3 · Sleep ok · Done 1 · Later · Skip · Win: … · Blocker: … · Pause coach · Resume coach\n"
                    "Coach tone gentle|direct · Suggestions · Approve N · Reject N")
        if normalized in {"summary", "today", "what's due this week", "what is due this week"}:
            return self.summary(db)
        if normalized in {"tasks", "my tasks", "what are my tasks"}:
            return self.tasks(db)
        if normalized in {"mail", "important mail", "important emails", "show my important mail"}:
            return self.important()
        if normalized in {"calendar", "agenda", "my calendar", "what's on my calendar", "what is on my calendar"}:
            return self.agenda(db)
        if match := re.fullmatch(r"(?:find mail|search mail)\s+(.+)", words, re.IGNORECASE):
            return self.find_mail(match[1][:160])
        if match := re.fullmatch(r"(?:find files|files|find a file)\s+(.+)", words, re.IGNORECASE):
            return self.files(match[1][:150])
        if match := re.fullmatch(r"(?:add|create) task\s+(.+)", words, re.IGNORECASE):
            title = clean_text(match[1], 160)
            if not title:
                return "Include a task title after Add task."
            task = Task(title=title, category="personal", priority="medium")
            db.add(task)
            db.flush()
            db.add(Audit(action="task.created", record_id=task.id))
            return f"Task saved: {task.title}"
        if match := re.fullmatch(r"(?:completed|log)\s+(devops|mlops)\s+day\s+([0-9]{1,3})\.?", words, re.IGNORECASE):
            return self.log_day(db, match[1].lower(), int(match[2]))
        return "I didn’t recognise that command. Send Help to see what you can ask CompanionOS to do."

    def summary(self, db):
        today = now().astimezone(ZoneInfo(db.get(Settings, 1).timezone)).date()
        upcoming = db.scalars(select(Milestone).where(
            Milestone.completed.is_(False), Milestone.due <= today + timedelta(days=7),
        ).order_by(Milestone.due).limit(5))
        messages = self.google.inbox()["items"] if self.google else []
        deadlines = "\n".join(f"• {item.title} — {item.due:%d %b}" for item in upcoming)
        mail = "No saved important mail."
        if messages:
            subject, _ = whatsapp_mail_text(messages[0]["subject"], messages[0]["snippet"])
            mail = f"Latest important mail: {subject}"
        return f"CompanionOS summary\n{self.tasks(db)}\n\nFYP due or overdue this week\n{deadlines or 'No milestones due.'}\n\n{mail}"

    def tasks(self, db):
        tasks = db.scalars(select(Task).where(Task.completed.is_(False)).order_by(
            Task.due.asc().nulls_last(), Task.created_at,
        ).limit(8))
        lines = [f"• {item.title}" + (f" — {item.due:%d %b}" if item.due else "") for item in tasks]
        return "\n".join(["Open tasks", *lines]) if lines else "No open tasks."

    def important(self):
        items = self.google.inbox()["items"][:5] if self.google else []
        if not items:
            return "No saved important mail. Connect your Google accounts in CompanionOS to import it."
        lines = []
        for row in items:
            subject, _ = whatsapp_mail_text(row["subject"], row["snippet"])
            lines.append(f"• {subject} — {row['sender']} ({row['account_email']})")
        return "\n".join(["Important mail", *lines])

    def per_account(self, fetch):
        accounts = self.google.accounts() if self.google else []
        if not accounts:
            return [], 0
        def load(account):
            try:
                rows = fetch(self.google.api(account["id"]))
                return [(account["email"], item) for item in rows]
            except GoogleError:
                return None
        with ThreadPoolExecutor(max_workers=len(accounts)) as workers:
            results = list(workers.map(load, accounts))
        return [row for group in results if group is not None for row in group], results.count(None)

    def find_mail(self, query):
        rows, missing = self.per_account(lambda api: api.mail_page(query)["items"])
        rows.sort(key=lambda pair: pair[1]["received"], reverse=True)
        lines = []
        for email, row in rows[:5]:
            subject, summary = whatsapp_mail_text(row["subject"], row["snippet"])
            lines.append(f"• {subject} — {row['sender']} ({email})\n{summary[:180]}")
        return "\n".join(["Gmail results", *(lines or ["No matching messages found."]), *(
            [f"{missing} Google account(s) were unavailable."] if missing else []
        )])

    def agenda(self, db):
        zone = ZoneInfo(db.get(Settings, 1).timezone)
        starts = now().astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
        rows, missing = self.per_account(lambda api: api.events(days=7, starts=starts)["items"])
        rows.sort(key=lambda pair: event_sort_key(pair[1], zone))
        lines = [f"• {event_time(row, zone)} — {row['title']} ({email})" for email, row in rows[:8]]
        return "\n".join(["Calendar for the next seven days", *(lines or ["No events found."]), *(
            [f"{missing} Google account(s) were unavailable."] if missing else []
        )])

    def files(self, query):
        rows, missing = self.per_account(lambda api: api.files(query)["items"])
        lines = [f"• {row['title']} ({email})" + (f"\n{row['url']}" if row["url"] else "")
                 for email, row in rows[:8]]
        return "\n".join(["Drive results", *(lines or ["No matching files found."]), *(
            [f"{missing} Google account(s) were unavailable."] if missing else []
        )])

    def log_day(self, db, programme, day):
        track = db.get(Programme, programme, with_for_update=True)
        if not track or not 1 <= day <= track.total:
            return "Enter a challenge day within the programme."
        completed = db.scalar(select(Attempt).where(
            Attempt.programme == programme, Attempt.challenge_number == day, Attempt.status == "completed",
        ).limit(1))
        if completed:
            return f"{programme.upper()} Day {day} is already complete."
        item = Attempt(programme=programme, challenge_number=day, status="completed", duration_minutes=0)
        db.add(item)
        db.flush()
        db.add(Audit(action="challenge.logged", record_id=item.id))
        return f"Saved {programme.upper()} Day {day} as completed."


def event_sort_key(event, timezone):
    start = event.get("start")
    if not start:
        return datetime.max.replace(tzinfo=UTC)
    date = datetime.fromisoformat(start)
    return date if date.tzinfo is not None else date.replace(tzinfo=timezone)


def event_time(event, timezone):
    start = event.get("start")
    if not start:
        return "Time unavailable"
    date = event_sort_key(event, timezone).astimezone(timezone)
    return date.strftime("%a %d %b" if len(start) == 10 else "%a %d %b %H:%M")
