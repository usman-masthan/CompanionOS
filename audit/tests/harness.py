"""Isolate server processes, credentials and databases for audit scripts."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[2]
OWNER_TOKEN = "audit-owner-dummy-value-over-24"
HEADERS = {"Authorization": f"Bearer {OWNER_TOKEN}"}


@contextmanager
def server(database, records=0, providers=False, *, abort_on_exit=False):
    args = [sys.executable, str(Path(__file__).with_name("local_server.py")), "--db", str(database),
            "--records", str(records)]
    if providers:
        args.append("--providers")
    env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}
    start = time.perf_counter()
    process = subprocess.Popen(args, env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        if not select.select([process.stdout], [], [], 25)[0]:
            raise RuntimeError("The isolated test server did not report its bound port.")
        first = process.stdout.readline()
        try:
            info = json.loads(first)
        except (ValueError, TypeError) as error:
            raise RuntimeError(f"Isolated startup failed: {first[:400]}") from error
        reported = time.perf_counter()
        url = f"http://127.0.0.1:{info['port']}"
        with httpx.Client(timeout=0.3, trust_env=False) as client:
            while time.perf_counter() - reported < 15:
                try:
                    if client.get(f"{url}/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                if process.poll() is not None:
                    raise RuntimeError("Isolated process exited before health check.")
                time.sleep(0.012)
            else:
                raise RuntimeError("The local application health check did not succeed.")
        ready = time.perf_counter()
        yield process, url, {**info, "spawn_to_ready_ms": (ready - start) * 1000,
                              "reported_to_ready_ms": (ready - reported) * 1000}
    finally:
        if process.poll() is None:
            if abort_on_exit:
                process.kill()
            else:
                process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=4)
        process.stdout.close()
