import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Annotated
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from .db import Settings, now
from .google_api import GoogleError
from .google_service import CALLBACK_PATH, STATE_AGE, STATE_COOKIE
from .security import require_owner, token_matches
from .whatsapp import authentic, event_sort_key

owner = APIRouter(prefix="/v1", dependencies=[Depends(require_owner)])
webhook = APIRouter()
MessageID = Annotated[str, Path(pattern="[A-Za-z0-9_-]{1,160}")]
Cursor = Annotated[str, Query(max_length=2048)]


class AuthorizeInput(BaseModel):
    account_id: str | None = Field(default=None, max_length=36)


def services(request: Request):
    return request.app.state.integrations


def need_google(request: Request):
    setup = services(request)
    if setup.google is None:
        raise HTTPException(503, setup.google_error or "Configure Google OAuth on your CompanionOS server first.")
    return setup.google


@owner.get("/connections")
def connections(request: Request):
    setup = services(request)
    config = setup.google.config if setup.google else None
    delivery = setup.whatsapp.config if setup.whatsapp else None
    counts = {}
    verification = {"status": "unconfigured", "verified_at": None}
    active_window = False
    if setup.whatsapp:
        with setup.whatsapp.sessions() as db:
            counts = setup.whatsapp.status_counts(db)
            active_window = setup.whatsapp.window_open(db)
            verification = setup.whatsapp.verification_status(db)
    return {
        "preview": setup.preview,
        "google": {"enabled": bool(config), "error": setup.google_error,
                   "origin": config.origin if config else None,
                   "accounts": setup.google.accounts() if setup.google else []},
        "whatsapp": {**verification, "configured": bool(delivery),
                     "enabled": verification["status"] == "connected", "error": setup.whatsapp_error,
                     "template": bool(delivery and delivery.template), "window_open": active_window,
                     "pending": counts.get("pending", 0), "waiting": counts.get("waiting", 0),
                     **{status: counts.get(status, 0) for status in (
                         "accepted", "sent", "delivered", "read", "failed", "dead_letter",
                     )}},
    }


@owner.get("/operations")
def operations(request: Request):
    setup = services(request)
    if setup.preview:
        raise HTTPException(404, "Operations monitoring is unavailable in preview.")
    return setup.operational_snapshot()


@owner.post("/whatsapp/verify")
def verify_whatsapp_connection(request: Request):
    setup = services(request)
    if setup.whatsapp is None:
        raise HTTPException(503, setup.whatsapp_error or "Configure WhatsApp on your CompanionOS server first.")
    return setup.whatsapp.verify_connection()


@owner.post("/google/authorize")
def authorize(payload: AuthorizeInput, request: Request, response: Response):
    google = need_google(request)
    if request.headers.get("origin") != google.config.origin:
        raise HTTPException(409, f"Open CompanionOS at {google.config.origin} before connecting a Google account.")
    state, url = google.begin(payload.account_id)
    response.set_cookie(
        STATE_COOKIE, state, max_age=STATE_AGE, path=CALLBACK_PATH, httponly=True,
        secure=google.config.secure, samesite="lax",
    )
    return {"url": url}


@webhook.get(CALLBACK_PATH)
def google_callback(request: Request):
    google = need_google(request)
    params = request.query_params
    state = params.get("state", "")
    cookie = request.cookies.get(STATE_COOKIE, "")
    outcome = {"google": "connected"}
    try:
        if not state or not cookie or not hmac.compare_digest(state.encode(), cookie.encode()):
            raise GoogleError(400, "This Google connection did not start in this browser. Start again from CompanionOS.")
        verifier, account_id = google.consume(state)
        code = params.get("code")
        if not code or params.get("error"):
            raise GoogleError(403, "Google authorization was cancelled or denied.")
        require_owner(request)
        google.finish(verifier, account_id, code)
    except (GoogleError, HTTPException) as error:
        outcome = {"google": "error", "message": error.detail if isinstance(error, HTTPException) else str(error)}
    response = RedirectResponse(f"/?{urlencode(outcome)}#connections", status_code=303)
    response.delete_cookie(STATE_COOKIE, path=CALLBACK_PATH, secure=google.config.secure, httponly=True, samesite="lax")
    return response


@owner.delete("/google/accounts/{account_id}", status_code=204)
def disconnect(account_id: str, request: Request):
    need_google(request).disconnect(account_id)


@owner.post("/google/accounts/{account_id}/sync", status_code=202)
def sync(account_id: str, request: Request):
    need_google(request).request_sync(account_id)
    return {"status": "queued"}


@owner.get("/google/important")
def important(request: Request, account_id: str | None = None, offset: int = Query(0, ge=0, le=100_000)):
    return need_google(request).inbox(account_id, offset)


@owner.get("/google/accounts/{account_id}/mail")
def mail(account_id: str, request: Request, q: str = Query("", max_length=400), cursor: Cursor = ""):
    return need_google(request).api(account_id).mail_page(q, cursor)


@owner.get("/google/accounts/{account_id}/mail/{message_id}")
def message(account_id: str, message_id: MessageID, request: Request):
    item = need_google(request).api(account_id).message(message_id, full=True)
    if item is None:
        raise HTTPException(404, "This message is no longer available in Gmail.")
    return item


@owner.post("/google/accounts/{account_id}/mail/{message_id}/save", status_code=204)
def save(account_id: str, message_id: MessageID, request: Request):
    need_google(request).save(account_id, message_id)


@owner.get("/google/accounts/{account_id}/drive")
def drive(account_id: str, request: Request, q: str = Query("", max_length=180), cursor: Cursor = ""):
    return need_google(request).api(account_id).files(q, cursor)


@owner.get("/google/accounts/{account_id}/calendars")
def calendars(account_id: str, request: Request, cursor: Cursor = ""):
    return need_google(request).api(account_id).calendars(cursor)


@owner.get("/google/accounts/{account_id}/events")
def events(account_id: str, request: Request, calendar_id: str = Query("primary", max_length=400),
           days: int = Query(30, ge=1, le=90), cursor: Cursor = "", anchor: datetime | None = None):
    google = need_google(request)
    with google.sessions() as db:
        zone = ZoneInfo(db.get(Settings, 1).timezone)
    if anchor is not None and anchor.tzinfo is None:
        raise HTTPException(422, "The calendar anchor must have a timezone.")
    starts = anchor or now().astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
    return {**google.api(account_id).events(calendar_id, days, cursor, starts=starts), "anchor": starts}


@owner.get("/google/agenda")
def agenda(request: Request, days: int = Query(30, ge=1, le=90)):
    google = need_google(request)
    accounts = google.accounts()
    if not accounts:
        return {"items": [], "unavailable": [], "more": False}
    with google.sessions() as db:
        zone = ZoneInfo(db.get(Settings, 1).timezone)
    starts = now().astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)

    def load(account):
        try:
            api = google.api(account["id"])
            page = api.calendars()
            selected = [row for row in page["items"] if row["primary"] or row["selected"]]
            selected.sort(key=lambda entry: not entry["primary"])
            if not selected:
                selected = [{"id": "primary", "title": "Primary"}]
            items = []
            more = len(selected) > 8 or bool(page["next_cursor"])
            unavailable = []
            for calendar in selected[:8]:
                try:
                    result = api.events(calendar["id"], days, starts=starts)
                except GoogleError:
                    unavailable.append(f"{account['email']} · {calendar['title']}")
                    continue
                items.extend({**item, "account_email": account["email"], "calendar": calendar["title"]}
                             for item in result["items"])
                more |= bool(result["next_cursor"])
            return items, unavailable, more
        except GoogleError:
            return [], [account["email"]], False

    with ThreadPoolExecutor(max_workers=len(accounts)) as workers:
        results = list(workers.map(load, accounts))
    items = [item for rows, _, _ in results for item in rows]
    items.sort(key=lambda row: event_sort_key(row, zone))
    return {"items": items[:150], "unavailable": [
        label for _, unavailable, _ in results for label in unavailable
    ], "more": len(items) > 150 or any(more for _, _, more in results)}


@webhook.get("/v1/whatsapp/webhook")
def verify_whatsapp(request: Request):
    service = services(request).whatsapp
    params = request.query_params
    if (
        service is None or params.get("hub.mode") != "subscribe"
        or not token_matches(params.get("hub.verify_token", ""), service.config.verify_token)
        or not params.get("hub.challenge", "").isascii() or not params.get("hub.challenge", "").isdigit()
    ):
        raise HTTPException(403, "Webhook verification failed.")
    return PlainTextResponse(params["hub.challenge"])


@webhook.post("/v1/whatsapp/webhook")
async def receive_whatsapp(request: Request):
    from starlette.concurrency import run_in_threadpool

    service = services(request).whatsapp
    if service is None:
        raise HTTPException(503, "The WhatsApp connection is unavailable.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 1024 * 1024:
            raise HTTPException(413, "Webhook payload is too large.")
        raw.extend(chunk)
    if not authentic(service.config.app_secret, raw, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(403, "The webhook signature is invalid.")
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError()
        await run_in_threadpool(service.accept, payload)
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, "The webhook payload is invalid.") from None
    return {"status": "ok"}
