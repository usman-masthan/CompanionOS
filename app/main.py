import os
from contextlib import asynccontextmanager
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, literal, select, text, union_all
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as DBSession

from .coach_routes import router as coach_api
from .db import Activity, Attempt, Audit, Milestone, Programme, Session, Settings, Task, now
from .google_api import GoogleError
from .integration_routes import owner as connection_api, webhook as integration_webhooks
from .integrations import integration_lifespan
from .schemas import ActivityInput, AttemptInput, Category, Login, MilestoneInput, SettingsInput, TaskInput, TaskPatch
from .security import COOKIE, require_owner, set_session, token_matches
from .seed import insert_missing, seed

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.owner_token = os.environ.get("LIFEOS_OWNER_TOKEN", "")
    app.state.trusted_preview = os.environ.get("LIFEOS_TRUSTED_PREVIEW") == "1"
    app.state.demo = os.environ.get("LIFEOS_DEMO") == "1"
    if not app.state.trusted_preview and len(app.state.owner_token) < 24:
        raise RuntimeError("Set LIFEOS_OWNER_TOKEN to a private token of at least 24 characters.")
    with Session.begin() as db:
        seed(db, demo=app.state.demo)
    async with integration_lifespan(app, Session):
        yield


app = FastAPI(title="CompanionOS", version="0.2.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def secure_requests(request: Request, call_next):
    whatsapp_callback = request.url.path == "/v1/whatsapp/webhook"
    observe_callback = whatsapp_callback and request.method in {"GET", "POST"}
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and not whatsapp_callback
        and (
            request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
            or not (
                request.headers.get("x-lifeos-request") == "1"
                or request.headers.get("authorization", "").lower().startswith("bearer ")
            )
        )
    ):
        return JSONResponse({"detail": "This request must originate in CompanionOS."}, status_code=403)
    try:
        response = await call_next(request)
    except Exception:
        if observe_callback:
            request.app.state.integrations.operations.webhook_counts(500)
        raise
    if observe_callback and response.status_code >= 400:
        request.app.state.integrations.operations.webhook_counts(response.status_code)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'self'"
    )
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_request, error):
    issue = error.errors()[0]
    field = str(issue["loc"][-1]).replace("_", " ")
    return JSONResponse({"detail": f"{field.capitalize()}. {issue['msg']}"}, status_code=422)


@app.exception_handler(GoogleError)
async def google_error(_request, error):
    status = error.status if error.status in {400, 403, 404, 409, 429} else 502
    return JSONResponse({"detail": str(error)}, status_code=status)


@app.exception_handler(SQLAlchemyError)
async def database_error(_request, _error):
    return JSONResponse({"detail": "The database could not complete the request. Try again."}, status_code=503)


def get_db():
    with Session.begin() as db:
        yield db


DB = Annotated[DBSession, Depends(get_db, scope="function")]
api = APIRouter(prefix="/v1", dependencies=[Depends(require_owner)])
PageLimit = Annotated[int, Query(ge=1, le=100)]
PageOffset = Annotated[int, Query(ge=0)]
TASK_FIELDS = (Task.id, Task.title, Task.due, Task.completed, Task.category, Task.priority)
TASK_ORDER = (Task.completed, Task.due.asc().nulls_last(), Task.created_at, Task.id)
MILESTONE_FIELDS = (Milestone.id, Milestone.title, Milestone.due, Milestone.completed)
MILESTONE_ORDER = (Milestone.due, Milestone.title, Milestone.id)
ACTIVITY_ORDER = (Activity.date.desc(), Activity.id)
ATTEMPT_ORDER = (Attempt.created_at.desc(), Attempt.id)



def local_today(settings: Settings):
    return now().astimezone(ZoneInfo(settings.timezone)).date()


def record(db, model, record_id, *, lock=False):
    item = db.get(model, record_id, with_for_update=lock)
    if item is None:
        raise HTTPException(404, "This record could not be found.")
    return item


def commit_action(db, item, action):
    db.flush()
    db.add(Audit(action=action, record_id=str(item.id)))
    return jsonable_encoder(item)


def task_list(db):
    return list(db.scalars(select(Task).order_by(*TASK_ORDER)))


def milestones_list(db):
    return list(db.scalars(select(Milestone).order_by(*MILESTONE_ORDER)))


def programme_progress(db):
    programmes = db.scalars(select(Programme).order_by(Programme.id))
    attempts = list(db.scalars(select(Attempt).order_by(*ATTEMPT_ORDER)))
    data = []
    for programme in programmes:
        history = [attempt for attempt in attempts if attempt.programme == programme.id]
        completed = {attempt.challenge_number for attempt in history if attempt.status == "completed"}
        data.append({
            **jsonable_encoder(programme),
            "completed": len(completed),
            "completed_days": sorted(completed),
            "next_day": next((day for day in range(1, programme.total + 1) if day not in completed), None),
            "history": jsonable_encoder(history),
        })
    return data


def selected_rows(db, query):
    return [dict(row) for row in db.execute(query).mappings()]


def page(db, query, limit, offset):
    items = selected_rows(db, query.limit(limit + 1).offset(offset))
    return {"items": items[:limit], "next_offset": offset + limit if len(items) > limit else None}


def programme_summaries(db):
    days = defaultdict(set)
    for name, number in db.execute(select(Attempt.programme, Attempt.challenge_number).distinct()
                                   .where(Attempt.status == "completed")):
        days[name].add(number)
    return [
        {"id": item.id, "title": item.title, "total": item.total, "completed": len(days[item.id]),
         "next_day": next((day for day in range(1, item.total + 1) if day not in days[item.id]), None)}
        for item in db.scalars(select(Programme).order_by(Programme.id))
    ]


def workspace_info(settings, request):
    return {
        "today": local_today(settings),
        "demo": request.app.state.demo,
        "trusted_preview": request.app.state.trusted_preview,
        "source_archive": bool(os.environ.get("LIFEOS_SOURCE_ARCHIVE")),
        "settings": {"id": settings.id, "name": settings.name, "timezone": settings.timezone},
    }


@app.get("/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "version": app.version}


@app.post("/v1/session")
def login(payload: Login, request: Request, response: Response):
    token = request.app.state.owner_token
    if not token or not token_matches(payload.token, token):
        raise HTTPException(401, "The access token is incorrect.")
    set_session(response, token)
    return {"status": "ok"}


@api.delete("/session", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE)


@api.get("/dashboard")
def dashboard(db: DB, request: Request):
    data = workspace_info(record(db, Settings, 1), request)
    current = data["today"]
    due = Task.due <= current
    open_task = Task.completed.is_(False)
    pending = Milestone.completed.is_(False)
    counts = db.execute(select(
        func.count().filter(open_task).label("open"),
        func.count().filter(open_task, due).label("open_due"),
        func.count().filter(due).label("due"),
        func.count().filter(Task.completed.is_(True), due).label("done_due"),
    ).select_from(Task)).mappings().one()
    milestone_counts = db.execute(select(
        func.count().label("total"),
        func.count().filter(pending).label("pending"),
        func.min(Milestone.due).filter(pending, Milestone.due >= current).label("next_due"),
    ).select_from(Milestone)).mappings().one()
    return {
        **data,
        "task_counts": dict(counts),
        "milestone_counts": dict(milestone_counts),
        "tasks": selected_rows(db, select(*TASK_FIELDS).where(due).order_by(*TASK_ORDER).limit(5)),
        "milestones": selected_rows(db, select(*MILESTONE_FIELDS).where(pending)
                                    .order_by(*MILESTONE_ORDER).limit(4)),
        "programmes": programme_summaries(db),
    }


@api.get("/tasks")
def tasks(db: DB, limit: PageLimit | None = None, offset: PageOffset = 0,
          status: Literal["all", "today", "upcoming", "completed"] = "all", category: Category | None = None):
    if limit is None and offset == 0 and status == "all" and category is None:
        return jsonable_encoder(task_list(db))
    query = select(*TASK_FIELDS, Task.notes).order_by(*TASK_ORDER)
    if category:
        query = query.where(Task.category == category)
    if status == "completed":
        query = query.where(Task.completed.is_(True))
    elif status in {"today", "upcoming"}:
        current = local_today(record(db, Settings, 1))
        query = query.where(Task.completed.is_(False), Task.due <= current if status == "today" else Task.due > current)
    return page(db, query, limit or 25, offset)


@api.get("/tasks/{task_id}")
def task_detail(task_id: str, db: DB):
    return jsonable_encoder(record(db, Task, task_id))


@api.post("/tasks", status_code=201)
def add_task(payload: TaskInput, db: DB):
    item = Task(**payload.model_dump())
    db.add(item)
    return commit_action(db, item, "task.created")


@api.patch("/tasks/{task_id}")
def update_task(task_id: str, payload: TaskPatch, db: DB):
    item = record(db, Task, task_id, lock=True)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    return commit_action(db, item, "task.updated")


def change_completion(db, task_id, completed):
    item = record(db, Task, task_id, lock=True)
    if item.completed == completed:
        return jsonable_encoder(item)
    item.completed = completed
    item.completed_at = now() if completed else None
    return commit_action(db, item, "task.completed" if completed else "task.reopened")


@api.post("/tasks/{task_id}/complete")
def complete_task(task_id: str, db: DB):
    return change_completion(db, task_id, True)


@api.post("/tasks/{task_id}/reopen")
def reopen_task(task_id: str, db: DB):
    return change_completion(db, task_id, False)


@api.get("/research/milestones")
def milestones(db: DB, limit: PageLimit | None = None, offset: PageOffset = 0):
    if limit is None and offset == 0:
        return jsonable_encoder(milestones_list(db))
    return page(db, select(*MILESTONE_FIELDS, Milestone.notes).order_by(*MILESTONE_ORDER), limit or 25, offset)


@api.get("/research/milestones/{milestone_id}")
def milestone_detail(milestone_id: str, db: DB):
    return jsonable_encoder(record(db, Milestone, milestone_id))


@api.post("/research/milestones", status_code=201)
def add_milestone(payload: MilestoneInput, db: DB):
    item = Milestone(**payload.model_dump())
    db.add(item)
    return commit_action(db, item, "milestone.created")


@api.put("/research/milestones/{milestone_id}")
def update_milestone(milestone_id: str, payload: MilestoneInput, db: DB):
    item = record(db, Milestone, milestone_id, lock=True)
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    return commit_action(db, item, "milestone.updated")


@api.get("/learning/programmes")
def programmes(db: DB):
    return programme_progress(db)


@api.get("/learning/attempts")
def attempts(db: DB, limit: PageLimit = 25, offset: PageOffset = 0,
             programme: Literal["devops", "mlops"] | None = None):
    query = select(Attempt.programme, Attempt.challenge_number, Attempt.status, Attempt.duration_minutes,
                   Attempt.notes, Attempt.created_at).order_by(*ATTEMPT_ORDER)
    if programme:
        query = query.where(Attempt.programme == programme)
    return page(db, query, limit, offset)


@api.post("/learning/challenges/log", status_code=201)
def log_challenge(payload: AttemptInput, db: DB):
    values = payload.model_dump(exclude={"event_id"})
    programme = record(db, Programme, payload.programme)
    if payload.challenge_number > programme.total:
        raise HTTPException(422, "Challenge number is outside the programme.")
    if payload.event_id is None:
        item = Attempt(**values)
        db.add(item)
        return commit_action(db, item, "challenge.logged")
    event_id = str(payload.event_id)
    inserted = insert_missing(db, Attempt, {**values, "id": event_id})
    item = record(db, Attempt, event_id)
    if any(getattr(item, field) != value for field, value in values.items()):
        raise HTTPException(409, "This event ID is already assigned to a different attempt.")
    if inserted:
        return commit_action(db, item, "challenge.logged")
    return jsonable_encoder(item)


def add_activity(db, kind, payload):
    item = Activity(kind=kind, **payload.model_dump())
    db.add(item)
    return commit_action(db, item, f"{kind}.logged")


@api.post("/research/logs", status_code=201)
def log_research(payload: ActivityInput, db: DB):
    return add_activity(db, "research", payload)


@api.post("/habits/log", status_code=201)
def log_habit(payload: ActivityInput, db: DB):
    return add_activity(db, "ibadah", payload)


@api.post("/fitness/workouts", status_code=201)
def log_workout(payload: ActivityInput, db: DB):
    return add_activity(db, "fitness", payload)


@api.get("/activity")
def activity(db: DB, kind: Literal["research", "ibadah", "fitness"] | None = None,
             limit: PageLimit | None = None, offset: PageOffset = 0):
    query = select(Activity).order_by(*ACTIVITY_ORDER)
    if kind:
        query = query.where(Activity.kind == kind)
    if limit is None and offset == 0:
        return jsonable_encoder(list(db.scalars(query)))
    query = query.with_only_columns(Activity.title, Activity.date, Activity.duration_minutes, Activity.notes)
    return page(db, query, limit or 25, offset)


@api.get("/search")
def search(db: DB, q: Annotated[str, Query(max_length=200)]):
    needle = q.strip()
    if not needle:
        return []
    groups = []
    for model, label in ((Task, "Task"), (Milestone, "Milestone")):
        groups.append(select(model.id, model.title, literal(label).label("label"))
                      .where((model.title + " " + label).icontains(needle, autoescape=True)))
    matches = union_all(*groups).subquery()
    return selected_rows(db, select(matches).order_by(matches.c.label.desc(), matches.c.title, matches.c.id).limit(15))


@api.put("/settings")
def change_settings(payload: SettingsInput, db: DB):
    item = record(db, Settings, 1, lock=True)
    item.name = payload.name
    item.timezone = payload.timezone
    return commit_action(db, item, "settings.updated")


@api.get("/export")
def export(db: DB, request: Request):
    data = workspace_info(record(db, Settings, 1), request)
    data.update(tasks=task_list(db), milestones=milestones_list(db), programmes=programme_progress(db),
                activity=list(db.scalars(select(Activity).order_by(*ACTIVITY_ORDER))))
    data["audit_events"] = jsonable_encoder(list(db.scalars(select(Audit).order_by(Audit.created_at))))
    return JSONResponse(jsonable_encoder(data), headers={
        "Content-Disposition": 'attachment; filename="lifeos-export.json"'
    })


@app.get("/download/lifeos-source.zip", dependencies=[Depends(require_owner)])
def source_archive():
    archive = os.environ.get("LIFEOS_SOURCE_ARCHIVE")
    if not archive or not Path(archive).is_file():
        raise HTTPException(404, "A source bundle is unavailable on this instance.")
    return FileResponse(archive, filename="CompanionOS-Agent.zip", media_type="application/zip")


app.include_router(api)
app.include_router(coach_api)
app.include_router(connection_api)
app.include_router(integration_webhooks)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(ROOT / "static" / "index.html")
