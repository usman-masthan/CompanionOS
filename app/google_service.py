import base64
import hashlib
import os
import secrets
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select

from .db import Audit, GoogleAccount, GoogleOAuthState, SavedMail, Settings, WhatsAppJob, now, uid
from .google_api import AUTH_URL, DATA_SCOPES, GOOGLE, SCOPES, TOKEN_URL, GoogleAPI, GoogleError, clean_text, http_request, whatsapp_mail_text
from .seed import insert_missing

STATE_COOKIE = "lifeos_google_state"
CALLBACK_PATH = "/v1/google/callback"
STATE_AGE = 600
MAX_ACCOUNTS = 3


@dataclass(frozen=True)
class GoogleConfig:
    client_id: str
    client_secret: str
    redirect: str
    cipher: Fernet
    interval: int
    alert_activity: bool

    @classmethod
    def load(cls):
        names = (
            "LIFEOS_GOOGLE_CLIENT_ID", "LIFEOS_GOOGLE_CLIENT_SECRET",
            "LIFEOS_GOOGLE_REDIRECT_URI", "LIFEOS_INTEGRATION_KEY",
        )
        values = [os.environ.get(name, "").strip() for name in names]
        if not any(values[:3]):
            return None
        if not all(values):
            raise ValueError("Set the Google client ID, client secret, redirect URI, and integration key.")
        redirect = urlsplit(values[2])
        is_loopback = redirect.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            redirect.path != CALLBACK_PATH or redirect.query or redirect.fragment or redirect.username
            or not redirect.hostname or redirect.scheme not in {"https", "http"}
            or (redirect.scheme == "http" and not is_loopback)
        ):
            raise ValueError("The Google redirect URI must point to /v1/google/callback on HTTPS or localhost.")
        if redirect.scheme == "https" and os.environ.get("LIFEOS_SECURE_COOKIE") != "1":
            raise ValueError("Set LIFEOS_SECURE_COOKIE=1 for an HTTPS Google callback.")
        try:
            cipher = Fernet(values[3].encode())
            interval = int(os.environ.get("LIFEOS_GOOGLE_POLL_SECONDS", "60"))
        except ValueError:
            raise ValueError("Check the integration key and Google polling interval.") from None
        if not 30 <= interval <= 3600:
            raise ValueError("Set the Google polling interval between 30 and 3600 seconds.")
        return cls(*values[:3], cipher, interval, os.environ.get("LIFEOS_GOOGLE_ACTIVITY_ALERTS", "1") == "1")

    @property
    def origin(self):
        url = urlsplit(self.redirect)
        return f"{url.scheme}://{url.netloc}"

    @property
    def secure(self):
        return self.redirect.startswith("https://")

    def encrypt(self, value):
        return self.cipher.encrypt(value.encode()).decode()

    def decrypt(self, value):
        try:
            return self.cipher.decrypt(value.encode()).decode()
        except InvalidToken:
            raise GoogleError(409, "Saved Google credentials cannot be opened. Restore the key or reconnect.") from None


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def account_summary(account):
    return {
        "id": account.id, "email": account.email, "last_sync": account.last_poll,
        "error": account.error, "reconnect": account.reconnect,
        "backfill_complete": bool(account.cursors.get("backfill_complete")),
    }


def important_values(account_id, message, manual=False):
    return {
        "account_id": account_id, "message_id": message["message_id"], "subject": message["subject"],
        "sender": message["sender"], "snippet": message["snippet"], "received": message["received"],
        "manually_saved": manual,
    }


def enqueue_alert(db, account_id, key, message):
    insert_missing(db, WhatsAppJob, {
        "id": digest(f"alert:{account_id}:{key}"), "account_id": account_id,
        "kind": "alert", "message": message[:1024],
    })


class GoogleService:
    def __init__(self, config, sessions, client, alerts=False):
        self.config = config
        self.sessions = sessions
        self.client = client
        self.alerts = alerts

    def accounts(self):
        with self.sessions() as db:
            return [account_summary(account) for account in db.scalars(
                select(GoogleAccount).order_by(GoogleAccount.email)
            )]

    def begin(self, reconnect_id):
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        with self.sessions.begin() as db:
            db.execute(delete(GoogleOAuthState).where(GoogleOAuthState.expires < now()))
            accounts = db.scalars(select(GoogleAccount.id)).all()
            if reconnect_id and reconnect_id not in accounts:
                raise GoogleError(404, "This Google account is no longer connected.")
            if not reconnect_id and len(accounts) >= MAX_ACCOUNTS:
                raise GoogleError(409, "Three Google accounts are connected. Disconnect one to add another.")
            db.add(GoogleOAuthState(
                state_hash=digest(state), verifier=verifier, account_id=reconnect_id,
                expires=now() + timedelta(seconds=STATE_AGE),
            ))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        parameters = {
            'client_id': self.config.client_id, 'redirect_uri': self.config.redirect,
            'response_type': 'code', 'scope': SCOPES, 'access_type': 'offline',
            'prompt': 'consent select_account', 'state': state,
            'code_challenge': challenge, 'code_challenge_method': 'S256',
        }
        return state, f"{AUTH_URL}?{urlencode(parameters)}"

    def consume(self, state):
        with self.sessions.begin() as db:
            row = db.execute(delete(GoogleOAuthState).where(
                GoogleOAuthState.state_hash == digest(state), GoogleOAuthState.expires > now()
            ).returning(GoogleOAuthState.verifier, GoogleOAuthState.account_id)).first()
        if row is None:
            raise GoogleError(400, "This Google authorization expired. Start again from CompanionOS.")
        return row

    def request_token(self, form):
        try:
            return http_request(self.client, "POST", TOKEN_URL, data={
                "client_id": self.config.client_id, "client_secret": self.config.client_secret, **form,
            })
        except GoogleError as error:
            if error.status in {400, 401}:
                raise GoogleError(401, "Google authorization expired or was revoked. Connect the account again.") from None
            raise

    def finish(self, verifier, reconnect_id, code):
        grant = self.request_token({
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "redirect_uri": self.config.redirect,
        })
        if not DATA_SCOPES.issubset(set(grant.get("scope", "").split())):
            raise GoogleError(403, "Grant CompanionOS access to Gmail, Drive, and Calendar to complete the connection.")
        access = grant.get("access_token")
        if not access:
            raise GoogleError(502, "Google did not issue an access token.")
        identity = http_request(self.client, "GET", f"{GOOGLE}/oauth2/v3/userinfo", headers={
            "Authorization": f"Bearer {access}"
        })
        if not identity.get("email_verified") or not identity.get("email") or not identity.get("sub"):
            raise GoogleError(403, "Google did not return a verified email address.")
        history = GoogleAPI(self.client, access).profile()["historyId"]
        with self.sessions.begin() as db:
            db.get(Settings, 1, with_for_update=True)
            existing = db.scalar(select(GoogleAccount).where(GoogleAccount.subject == identity["sub"]))
            if reconnect_id and (existing is None or existing.id != reconnect_id):
                raise GoogleError(409, "Select the original Google account when reconnecting.")
            if existing is None:
                if len(db.scalars(select(GoogleAccount.id)).all()) >= MAX_ACCOUNTS:
                    raise GoogleError(409, "Three Google accounts are already connected.")
                if not grant.get("refresh_token"):
                    raise GoogleError(403, "Google did not grant offline access. Connect again and approve the consent screen.")
                existing = GoogleAccount(id=uid(), subject=identity["sub"], email=identity["email"],
                                         cursors={"history": history})
                db.add(existing)
            elif not grant.get("refresh_token") and existing.reconnect:
                raise GoogleError(403, "Google did not issue a new refresh token. Review the consent screen and reconnect.")
            existing.email = identity["email"]
            self.store_grant(existing, grant)
            existing.error = None
            existing.reconnect = False
            existing.next_poll = now()
            db.add(Audit(action="google.connected", record_id=existing.id))

    def store_grant(self, account, grant):
        account.access_secret = self.config.encrypt(grant["access_token"])
        account.access_expires = now() + timedelta(seconds=int(grant.get("expires_in", 3600)))
        if grant.get("refresh_token"):
            account.refresh_secret = self.config.encrypt(grant["refresh_token"])

    def _account(self, db, account_id, *, lock=False):
        account = db.get(GoogleAccount, account_id, with_for_update=lock)
        if account is None:
            raise GoogleError(404, "This Google account is no longer connected.")
        return account

    def record_error(self, account_id, error):
        with self.sessions.begin() as db:
            account = db.get(GoogleAccount, account_id, with_for_update=True)
            if account is not None:
                account.error = str(error)[:300]
                account.reconnect = getattr(error, "status", None) == 401
                account.next_poll = now() + timedelta(seconds=max(120, self.config.interval))

    def api(self, account_id):
        try:
            with self.sessions.begin() as db:
                account = self._account(db, account_id, lock=True)
                if account.reconnect:
                    raise GoogleError(401, "Reconnect this account to restore Google access.")
                if account.access_expires <= now() + timedelta(seconds=60):
                    grant = self.request_token({
                        "grant_type": "refresh_token",
                        "refresh_token": self.config.decrypt(account.refresh_secret),
                    })
                    if not grant.get("access_token"):
                        raise GoogleError(502, "Google did not refresh this connection.")
                    self.store_grant(account, grant)
                token = self.config.decrypt(account.access_secret)
        except GoogleError as error:
            if error.status == 401:
                self.record_error(account_id, error)
            raise
        return GoogleAPI(self.client, token)

    def disconnect(self, account_id):
        with self.sessions.begin() as db:
            account = self._account(db, account_id, lock=True)
            # Remove queued summaries and saved content even on SQLite demo deployments.
            db.execute(delete(WhatsAppJob).where(WhatsAppJob.account_id == account.id))
            db.execute(delete(SavedMail).where(SavedMail.account_id == account.id))
            refresh = self.config.decrypt(account.refresh_secret)
            try:
                http_request(self.client, "POST", "https://oauth2.googleapis.com/revoke", data={"token": refresh})
            except GoogleError as error:
                if error.status != 400:
                    raise
            db.delete(account)
            db.add(Audit(action="google.disconnected", record_id=account.id))

    def inbox(self, account_id=None, offset=0):
        with self.sessions() as db:
            query = select(SavedMail, GoogleAccount.email).join(GoogleAccount)
            if account_id:
                query = query.where(SavedMail.account_id == account_id)
            rows = db.execute(query.order_by(SavedMail.received.desc(), SavedMail.message_id).offset(offset).limit(31)).all()
            return {"items": [{
                "account_id": row.account_id, "account_email": email, "message_id": row.message_id,
                "subject": row.subject, "sender": row.sender, "snippet": row.snippet,
                "received": row.received, "manually_saved": row.manually_saved,
            } for row, email in rows[:30]], "next_offset": offset + 30 if len(rows) > 30 else None}

    def save(self, account_id, message_id):
        item = self.api(account_id).message(message_id)
        if item is None:
            raise GoogleError(404, "This message is no longer available in Gmail.")
        with self.sessions.begin() as db:
            self._account(db, account_id, lock=True)
            insert_missing(db, SavedMail, important_values(account_id, item, manual=True))
            db.get(SavedMail, (account_id, message_id)).manually_saved = True

    def request_sync(self, account_id):
        with self.sessions.begin() as db:
            account = self._account(db, account_id, lock=True)
            if account.reconnect:
                raise GoogleError(409, "Reconnect this Google account before requesting a sync.")
            account.next_poll = now()

    def due_accounts(self):
        with self.sessions() as db:
            return list(db.scalars(select(GoogleAccount.id).where(
                GoogleAccount.next_poll <= now(), GoogleAccount.reconnect.is_(False),
            ).order_by(GoogleAccount.next_poll).limit(MAX_ACCOUNTS)))

    def sync(self, account_id):
        try:
            google = self.api(account_id)
            with self.sessions.begin() as db:
                account = db.scalar(select(GoogleAccount).where(
                    GoogleAccount.id == account_id, GoogleAccount.next_poll <= now(),
                ).with_for_update(skip_locked=True))
                if not account or account.reconnect:
                    return
                cursors = dict(account.cursors)
                checkpoint = cursors.get("history")
                if not checkpoint:
                    cursors["history"] = google.profile()["historyId"]
                    cursors["history_page"] = ""
                else:
                    self.sync_mail_history(db, account, google, cursors)
                if not cursors.get("backfill_complete"):
                    result = google.mail_page("{is:important is:starred}", cursors.get("backfill_page", ""))
                    rows = [important_values(account.id, item) for item in result["items"] if item["important"]]
                    if rows:
                        insert_missing(db, SavedMail, rows)
                    cursors["backfill_page"] = result["next_cursor"] or ""
                    cursors["backfill_complete"] = not result["next_cursor"]
                account.last_poll = now()
                busy = cursors.get("history_page") or not cursors.get("backfill_complete")
                account.next_poll = now() + timedelta(seconds=10 if busy else self.config.interval)
                account.error = None
                account.cursors = cursors
            if self.alerts and self.config.alert_activity:
                self.sync_activity(account_id, google)
        except GoogleError as error:
            if error.status != 404:
                self.record_error(account_id, error)

    def sync_mail_history(self, db, account, google, cursors):
        history = google.history(cursors["history"], cursors.get("history_page", ""))
        if history is None:
            cursors.update(history=google.profile()["historyId"], history_page="", backfill_page="", backfill_complete=False)
            return
        added, marked = set(), set()
        for entry in history.get("history", []):
            added.update(change["message"]["id"] for change in entry.get("messagesAdded", []))
            marked.update(change["message"]["id"] for change in entry.get("labelsAdded", [])
                          if {"IMPORTANT", "STARRED"}.intersection(change.get("labelIds", [])))
        items = google.messages(sorted(added | marked))
        important = [important_values(account.id, item) for item in items if item["important"]]
        if important:
            insert_missing(db, SavedMail, important)
        if self.alerts:
            for item in items:
                if item["message_id"] in added and item["incoming"]:
                    subject, summary = whatsapp_mail_text(item["subject"], item["snippet"])
                    message = f"New Gmail message for {account.email}\n{subject}\nFrom {item['sender']}\n{summary}"
                    enqueue_alert(db, account.id, f"gmail:{item['message_id']}", message)
        cursors["history_page"] = history.get("nextPageToken", "")
        if not cursors["history_page"]:
            cursors["history"] = history["historyId"]

    def sync_activity(self, account_id, google):
        # Mail checkpoints commit independently of failures in Drive or Calendar.
        with self.sessions.begin() as db:
            account = self._account(db, account_id, lock=True)
            cursors = dict(account.cursors)
            if float(cursors.get("activity_after", 0)) > now().timestamp():
                return
            errors = []
            for check in (self.sync_drive, self.sync_calendar):
                try:
                    check(db, account, google, cursors)
                except GoogleError as error:
                    errors.append(str(error))
            cursors["activity_after"] = (now() + timedelta(minutes=5)).timestamp()
            account.cursors = cursors
            if errors:
                account.error = f"Mail synced. Other Google activity: {errors[0]}"[:300]

    def sync_drive(self, db, account, google, cursors):
        token = cursors.get("drive")
        if not token:
            cursors["drive"] = google.drive_checkpoint()
            return
        result = google.drive_changes(token)
        if result is None:
            cursors["drive"] = google.drive_checkpoint()
            return
        # One update per Drive file, even if Google reports multiple changes to it.
        files = {row["fileId"]: clean_text(row.get("file", {}).get("name"), 110)
                 for row in result.get("changes", []) if row.get("fileId")}
        if files:
            titles = "; ".join(title for title in list(files.values())[:3] if title)
            description = f"Google Drive changed for {account.email}: {len(files)} file(s)."
            enqueue_alert(db, account.id, f"drive:{token}", f"{description} {titles}".strip())
        cursors["drive"] = result.get("nextPageToken") or result.get("newStartPageToken") or token

    def sync_calendar(self, db, account, google, cursors):
        day = now().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = google.events(days=14, starts=day)["items"]
        current = {row["id"]: digest(f"{row['title']}|{row['start']}|{row['end']}|{row['location']}") for row in rows}
        previous = cursors.get("calendar")
        if previous is not None:
            for row in rows:
                changed = row["id"] in previous and previous[row["id"]] != current[row["id"]]
                if changed:
                    enqueue_alert(db, account.id, f"calendar:{row['id']}:{current[row['id']]}",
                                  f"Upcoming calendar event updated for {account.email}: {clean_text(row['title'], 180)} — {row['start']}")
                elif row["id"] not in previous and row["start"] and row["start"][:10] < cursors.get("calendar_end", ""):
                    enqueue_alert(db, account.id, f"calendar:{row['id']}:{current[row['id']]}",
                                  f"New upcoming calendar event for {account.email}: {clean_text(row['title'], 180)} — {row['start']}")
        cursors["calendar"] = current
        cursors["calendar_end"] = (day + timedelta(days=14)).date().isoformat()
