"""Aggregate integration health without exposing credentials or job contents."""

import logging
from datetime import timedelta
from threading import Lock
from time import monotonic

from sqlalchemy import func, select

from .db import GoogleAccount, WhatsAppJob, now

log = logging.getLogger("lifeos.operations")
CHECK_INTERVAL = 30
REMINDER_INTERVAL = 15 * 60
WEBHOOK_BUCKETS = 5


class Operations:
    def __init__(self, sessions):
        self.sessions = sessions
        self.webhook_buckets = {}
        self.webhook_lock = Lock()
        self.last_alert = {}

    def webhook_counts(self, status=None):
        # Fixed-size, process-local minute buckets keep inbound rejection handling cheap.
        minute = int(monotonic() // 60)
        with self.webhook_lock:
            self.webhook_buckets = {
                key: counts for key, counts in self.webhook_buckets.items() if key > minute - WEBHOOK_BUCKETS
            }
            if status is not None:
                bucket = self.webhook_buckets.setdefault(minute, [0, 0])
                bucket[int(status >= 500)] += 1
            rejected = sum(counts[0] for counts in self.webhook_buckets.values())
            errors = sum(counts[1] for counts in self.webhook_buckets.values())
        return {"rejected": rejected, "server_errors": errors}

    def snapshot(self, whatsapp_config):
        at = now()
        due = (WhatsAppJob.status == "pending") & (WhatsAppJob.next_attempt <= at)
        waiting = WhatsAppJob.status == "waiting"
        with self.sessions() as db:
            jobs = dict(db.execute(select(
                func.count().filter(WhatsAppJob.status == "dead_letter").label("dead_letter"),
                func.count().filter(WhatsAppJob.status == "pending").label("pending"),
                func.count().filter(due).label("due"),
                func.count().filter(waiting).label("waiting"),
                func.count().filter(WhatsAppJob.status == "sending").label("sending"),
                func.count().filter(WhatsAppJob.status == "sending", WhatsAppJob.next_attempt <= at)
                    .label("stale_sending"),
                func.min(WhatsAppJob.next_attempt).filter(due).label("oldest_due_at"),
                func.min(WhatsAppJob.created_at).filter(waiting).label("oldest_waiting_at"),
            ).select_from(WhatsAppJob)).mappings().one())
            google = dict(db.execute(select(
                func.count().label("accounts"),
                func.count().filter(GoogleAccount.reconnect.is_(True)).label("reconnect"),
                func.count().filter(GoogleAccount.reconnect.is_(False), GoogleAccount.access_expires <= at)
                    .label("access_expired"),
                func.count().filter(GoogleAccount.reconnect.is_(False),
                                    GoogleAccount.access_expires <= at - timedelta(minutes=2))
                    .label("access_expiry_overdue"),
            ).select_from(GoogleAccount)).mappings().one())

        for status in ("due", "waiting"):
            oldest = jobs.pop(f"oldest_{status}_at")
            jobs[f"oldest_{status}_seconds"] = int((at - oldest).total_seconds()) if oldest else None

        webhook = self.webhook_counts()
        alerts = {}

        def flag(condition, code, level="warning"):
            if condition:
                alerts[code] = level

        flag(jobs["dead_letter"], "whatsapp_dead_letter", "critical")
        flag(jobs["due"] >= 12 or (jobs["oldest_due_seconds"] or 0) >= 60 or jobs["stale_sending"]
             or (jobs["oldest_waiting_seconds"] or 0) >= 86400, "whatsapp_backlog")
        flag(webhook["server_errors"], "whatsapp_webhook_errors", "critical")
        flag(webhook["rejected"] >= 5, "whatsapp_webhook_rejections")
        flag(google["reconnect"], "google_reconnect_required", "critical")
        flag(google["access_expiry_overdue"], "google_token_expiry")

        meta_status = "not_configured"
        if whatsapp_config is not None:
            meta_expiry = whatsapp_config.token_expires_at
            if meta_expiry is None:
                meta_status = "unknown"
                flag(True, "whatsapp_token_expiry_unknown")
            elif meta_expiry <= at:
                meta_status = "expired"
                flag(True, "whatsapp_token_expired", "critical")
            elif meta_expiry <= at + timedelta(days=1):
                meta_status = "expiring"
                flag(True, "whatsapp_token_expiring")
            else:
                meta_status = "current"

        return {"jobs": jobs, "webhook": webhook, "google": google, "whatsapp_token": meta_status, "alerts": alerts}

    def check_alerts(self, whatsapp_config):
        alerts = self.snapshot(whatsapp_config)["alerts"]
        tick = monotonic()
        for code, level in alerts.items():
            previous = self.last_alert.get(code)
            if previous is None or tick - previous >= REMINDER_INTERVAL:
                log.warning("lifeos_ops alert=%s state=firing severity=%s", code, level)
                self.last_alert[code] = tick
        for code in self.last_alert.keys() - alerts.keys():
            log.warning("lifeos_ops alert=%s state=resolved", code)
            del self.last_alert[code]
