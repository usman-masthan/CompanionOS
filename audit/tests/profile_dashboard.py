"""Profile a synthetic large dashboard response without browser/transport overhead."""
import cProfile
import os
from pathlib import Path
import pstats
import sys
import tempfile
import time
from types import SimpleNamespace

from harness import ROOT, server


def main():
    scratch = Path(tempfile.mkdtemp(prefix="lifeos-audit-profile-", dir=ROOT.parent))
    database = scratch / "profile.db"
    with server(database, records=1200):
        pass
    os.environ["LIFEOS_DATABASE_URL"] = f"sqlite:///{database}"
    sys.path.insert(0, str(ROOT))
    from sqlalchemy import event, func, select
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import JSONResponse

    from app import db, main as application

    stats = {"dbapi_ms": 0.0, "statements": 0}

    @event.listens_for(db.engine, "before_cursor_execute")
    def before(_conn, _cursor, _statement, _parameters, context, _many):
        context.audit_start = time.perf_counter()

    @event.listens_for(db.engine, "after_cursor_execute")
    def after(_conn, _cursor, _statement, _parameters, context, _many):
        stats["dbapi_ms"] += (time.perf_counter() - context.audit_start) * 1000
        stats["statements"] += 1

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(demo=False, trusted_preview=False)))

    def response():
        with db.Session.begin() as session:
            data = application.dashboard(session, request)
        return JSONResponse(jsonable_encoder(data)).body

    with db.Session() as session:
        for table in (db.Task, db.Attempt, db.Activity):
            assert session.scalar(select(func.count()).select_from(table)) == 1200
    assert response()
    stats.update({"dbapi_ms": 0.0, "statements": 0})
    profiler = cProfile.Profile()
    profiler.enable()
    begin = time.perf_counter()
    size = len(response())
    elapsed = (time.perf_counter() - begin) * 1000
    profiler.disable()

    print("Single profiled handler + JSONResponse. Dummy SQLite, 1200 tasks, 1200 attempts, 1200 activity rows.")
    print(f"Wall {elapsed:.1f} ms, body {size} bytes, SQL cursor.execute {stats['dbapi_ms']:.2f} ms "
          f"in {stats['statements']} statements. Cursor timing excludes ORM row loading.")
    profile = pstats.Stats(profiler).strip_dirs()
    encoder = next(entry[3] for (filename, _, name), entry in profile.stats.items()
                   if filename == "encoders.py" and name == "jsonable_encoder")
    print(f"jsonable_encoder cumulative: {encoder * 1000:.2f} ms")
    profile.sort_stats("cumulative").print_stats(17)


if __name__ == "__main__":
    main()
