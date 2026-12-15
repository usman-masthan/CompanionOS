import asyncio
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import httpx

from .coach import Coach
from .coach_ai import provider_from_env
from .coach_schedule import schedule
from .google_service import GoogleConfig, GoogleService
from .operations import CHECK_INTERVAL, Operations
from .whatsapp import WhatsAppConfig, WhatsAppService

log = logging.getLogger("lifeos.integrations")


def read_config(factory):
    try:
        return factory(), None
    except ValueError as error:
        return None, str(error)


class Integrations:
    def __init__(self, sessions, client, preview):
        self.preview = preview
        self.operations = Operations(sessions)
        self.coach = None
        self.google = None
        self.whatsapp = None
        self.google_error = self.whatsapp_error = None
        if preview:
            return
        google_config, self.google_error = read_config(GoogleConfig.load)
        whatsapp_config, self.whatsapp_error = read_config(WhatsAppConfig.load)
        self.coach = Coach(sessions, provider_from_env(client), bool(whatsapp_config))
        if google_config:
            self.google = GoogleService(google_config, sessions, client, alerts=bool(whatsapp_config))
        if whatsapp_config:
            self.whatsapp = WhatsAppService(whatsapp_config, sessions, client, self.google)

    def operational_snapshot(self):
        return self.operations.snapshot(self.whatsapp.config if self.whatsapp else None)

    def check_operations(self):
        self.operations.check_alerts(self.whatsapp.config if self.whatsapp else None)

    def sync_accounts(self):
        if not self.google:
            return
        accounts = self.google.due_accounts()
        if accounts:
            with ThreadPoolExecutor(max_workers=len(accounts)) as workers:
                for _ in workers.map(self.google.sync, accounts):
                    pass

    def deliver_whatsapp(self):
        if not self.whatsapp:
            return
        jobs = self.whatsapp.due()
        if not jobs:
            return

        def deliver(job_id):
            try:
                self.whatsapp.deliver(job_id)
            except Exception as error:
                log.warning("WhatsApp job stopped after %s", type(error).__name__)

        with ThreadPoolExecutor(max_workers=min(4, len(jobs))) as workers:
            list(workers.map(deliver, jobs))

    async def work(self, operation, stop, seconds):
        while not stop.is_set():
            try:
                await asyncio.to_thread(operation)
            except Exception as error:
                log.warning("Integration worker will retry after %s", type(error).__name__)
            try:
                await asyncio.wait_for(stop.wait(), timeout=seconds)
            except asyncio.TimeoutError:
                pass


@asynccontextmanager
async def integration_lifespan(app, sessions):
    with httpx.Client(timeout=httpx.Timeout(10, connect=5), limits=httpx.Limits(
        max_connections=24, max_keepalive_connections=12,
    )) as client:
        services = Integrations(sessions, client, app.state.trusted_preview)
        app.state.integrations = services
        stop = asyncio.Event()
        jobs = []
        if not services.preview:
            jobs.append(asyncio.create_task(services.work(services.check_operations, stop, CHECK_INTERVAL)))
        if os.environ.get("LIFEOS_INTEGRATION_WORKERS", "1") != "0":
            if services.coach:
                jobs.append(asyncio.create_task(services.work(lambda: schedule(services.coach), stop, 60)))
            if services.google:
                jobs.append(asyncio.create_task(services.work(services.sync_accounts, stop, 10)))
            if services.whatsapp:
                jobs.append(asyncio.create_task(services.work(services.deliver_whatsapp, stop, 3)))
        try:
            yield
        finally:
            stop.set()
            if jobs:
                await asyncio.gather(*jobs)
