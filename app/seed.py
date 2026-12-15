from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .db import Activity, Attempt, Milestone, Programme, Settings, Task, now

MILESTONES = (
    ("Proof of Concept", 7),
    ("Design and Prototype", 14),
    ("IPD assessment", 21),
    ("Testing and Evaluation", 30),
    ("First Thesis Draft", 45),
    ("Final submission", 60),
)


def stable_id(key):
    return str(uuid5(NAMESPACE_URL, f"lifeos.local/{key}"))


def insert_missing(db, model, rows):
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    return db.scalars(
        insert(model).values(rows).on_conflict_do_nothing().returning(next(iter(model.__table__.primary_key.columns)))
    ).all()


def seed(db, demo=False):
    initialized = insert_missing(db, Settings, {"id": 1})
    if not initialized:
        return

    insert_missing(db, Milestone, [
        {"id": stable_id(f"milestone/{title}"), "title": title, "due": now().date() + timedelta(days=days)}
        for title, days in MILESTONES
    ])
    insert_missing(db, Programme, [
        {"id": "devops", "title": "100 Days of DevOps", "total": 100},
        {"id": "mlops", "title": "100 Days of MLOps", "total": 100},
    ])
    if demo:
        add_examples(db)


def add_examples(db):
    today = now().astimezone(ZoneInfo("Asia/Colombo")).date()
    examples = [
        ("Review a sample baseline", "research", "high", today, False),
        ("Complete DevOps Day 13", "devops", "medium", today, False),
        ("Review experiment tracking notes", "mlops", "medium", today, False),
        ("Evening walk", "fitness", "low", today, False),
        ("Record this week’s research goals", "research", "medium", today, True),
    ]
    insert_missing(db, Task, [
        {
            "id": stable_id(f"example/task/{index}"),
            "title": title,
            "category": category,
            "priority": priority,
            "due": due,
            "completed": completed,
            "completed_at": now() if completed else None,
        }
        for index, (title, category, priority, due, completed) in enumerate(examples)
    ])
    insert_missing(db, Attempt, [
        {
            "id": stable_id(f"example/{programme}/{number}"),
            "programme": programme,
            "challenge_number": number,
            "status": "completed",
            "duration_minutes": 0,
            "created_at": now() - timedelta(days=count - number),
        }
        for programme, count in (("devops", 12), ("mlops", 8))
        for number in range(1, count + 1)
    ])
    insert_missing(db, Activity, [
        {"id": stable_id("example/activity/research"), "kind": "research",
         "title": "Reviewed baseline evaluation metrics", "date": today, "duration_minutes": 45},
    ])
