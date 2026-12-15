"""Loopback-only Uvicorn process used by the browser and performance audits."""
import argparse
from datetime import date
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import socket
import sys
import time


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--records", type=int, default=0)
    parser.add_argument("--providers", action="store_true")
    opts = parser.parse_args()
    binding = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    binding.bind(("127.0.0.1", 0))
    binding.listen(128)
    port = binding.getsockname()[1]
    os.environ["LIFEOS_DATABASE_URL"] = f"sqlite:///{opts.db.resolve()}"
    os.environ["LIFEOS_OWNER_TOKEN"] = "audit-owner-dummy-value-over-24"
    os.environ["LIFEOS_INTEGRATION_WORKERS"] = "0"
    os.environ["LIFEOS_DEMO"] = "1"
    if opts.providers:
        from cryptography.fernet import Fernet

        os.environ.update({
            "LIFEOS_GOOGLE_CLIENT_ID": "audit-web-client",
            "LIFEOS_GOOGLE_CLIENT_SECRET": "dummy-oauth-settings",
            "LIFEOS_GOOGLE_REDIRECT_URI": f"http://127.0.0.1:{port}/v1/google/callback",
            "LIFEOS_INTEGRATION_KEY": Fernet.generate_key().decode(),
            "LIFEOS_WHATSAPP_APP_SECRET": "audit-test-value",
            "LIFEOS_WHATSAPP_VERIFY_TOKEN": "audit-test-verify-token-value",
            "LIFEOS_WHATSAPP_ACCESS_TOKEN": "audit-test-access-value",
            "LIFEOS_WHATSAPP_PHONE_ID": "456789",
            "LIFEOS_WHATSAPP_OWNER_NUMBER": "440123456789",
        })

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import httpx
    import uvicorn
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import func, insert, select

    from app.db import Activity, Attempt, Session, Task
    from app.main import app
    from app.seed import seed
    from provider_mock import ProviderMock

    tick = time.perf_counter()
    command.upgrade(Config("alembic.ini"), "head")
    migration_ms = (time.perf_counter() - tick) * 1000
    tick = time.perf_counter()
    if opts.records:
        with Session.begin() as db:
            seed(db)
            if not db.scalar(select(func.count()).select_from(Task)):
                chunk = 300
                for start in range(0, opts.records, chunk):
                    size = min(chunk, opts.records - start)
                    db.execute(insert(Task), [
                        {"title": f"Local audit task {n + start}", "category": "research",
                         "priority": "medium", "notes": "Dummy task context." * 7}
                        for n in range(size)
                    ])
                    db.execute(insert(Attempt), [
                        {"programme": "devops" if n % 2 else "mlops", "challenge_number": (n + start) % 100 + 1,
                         "notes": "Dummy learning context." * 3, "status": "completed", "duration_minutes": 20}
                        for n in range(size)
                    ])
                    db.execute(insert(Activity), [
                        {"kind": "research", "title": f"Local audit note {n + start}",
                         "date": date(2026, 12, 14), "duration_minutes": 45,
                         "notes": "Dummy activity context." * 3}
                        for n in range(size)
                    ])
    population_ms = (time.perf_counter() - tick) * 1000

    original = app.router.lifespan_context

    @asynccontextmanager
    async def audit_lifespan(server_app):
        if opts.providers:
            with httpx.Client(transport=httpx.MockTransport(ProviderMock().handle)) as mock:
                async with original(server_app):
                    integrations = server_app.state.integrations
                    integrations.google.client = mock
                    integrations.whatsapp.client = mock
                    yield
        else:
            async with original(server_app):
                yield

    app.router.lifespan_context = audit_lifespan
    print(json.dumps({"port": port, "migration_ms": migration_ms,
                      "population_ms": population_ms, "records_per_table": opts.records}), flush=True)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    uvicorn.Server(config).run(sockets=[binding])


if __name__ == "__main__":
    run()
