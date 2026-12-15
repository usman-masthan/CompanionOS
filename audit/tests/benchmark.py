"""Small reproducible local HTTP benchmark. No real providers or production data."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import statistics
import tempfile
import threading
import time

import httpx

from harness import HEADERS, ROOT, server


def snapshot(pid):
    proc = Path(f"/proc/{pid}")
    values = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    cpu = (int(values[11]) + int(values[12])) / os.sysconf("SC_CLK_TCK")
    status = (proc / "status").read_text().splitlines()
    rss_kib = int(next(line for line in status if line.startswith("VmRSS:")).split()[1])
    return cpu, rss_kib


def percentile(values, value):
    order = sorted(values)
    if not order:
        return None
    index = min(len(order) - 1, int((len(order) - 1) * value + 0.5))
    return round(order[index], 1)


def measure(pid, url, path, requests, concurrency):
    timings, statuses, sizes, errors = [], {}, [], []
    sampled = threading.Event()
    before_cpu, before_rss = snapshot(pid)
    memory = [before_rss]

    def sample():
        while not sampled.wait(0.025):
            memory.append(snapshot(pid)[1])

    with httpx.Client(trust_env=False, timeout=15, headers=HEADERS,
                      limits=httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)) as client:
        for _ in range(3):
            client.get(f"{url}{path}").raise_for_status()

        def one(_):
            start = time.perf_counter()
            try:
                result = client.get(f"{url}{path}")
                return (time.perf_counter() - start) * 1000, result.status_code, len(result.content), None
            except httpx.HTTPError as exc:
                return (time.perf_counter() - start) * 1000, 0, 0, type(exc).__name__

        before_cpu, before_rss = snapshot(pid)
        memory[:] = [before_rss]
        watcher = threading.Thread(target=sample, daemon=True)
        watcher.start()
        begin = time.perf_counter()
        try:
            with ThreadPoolExecutor(max_workers=concurrency) as workers:
                for elapsed, status, size, error in workers.map(one, range(requests)):
                    timings.append(elapsed)
                    statuses[status] = statuses.get(status, 0) + 1
                    if status == 200:
                        sizes.append(size)
                    if error:
                        errors.append(error)
        finally:
            sampled.set()
            watcher.join()
        wall = time.perf_counter() - begin
        after_cpu, after_rss = snapshot(pid)
    cpu = after_cpu - before_cpu
    return {
        "route": path, "requests": requests, "concurrency": concurrency, "statuses": statuses, "errors": errors,
        "wall_s": round(wall, 3), "p50_ms": percentile(timings, .50), "p95_ms": percentile(timings, .95),
        "max_ms": round(max(timings), 1), "successful_requests_per_s": round(statuses.get(200, 0) / wall, 1),
        "median_http_body_bytes": round(statistics.median(sizes)) if sizes else None,
        "server_rss_before_mib": round(before_rss / 1024, 1),
        "server_rss_peak_sampled_mib": round(max([*memory, after_rss]) / 1024, 1),
        "server_cpu_s": round(cpu, 3), "server_cpu_percent_one_core": round(100 * cpu / wall, 1),
    }


if __name__ == "__main__":
    scratch = Path(tempfile.mkdtemp(prefix="lifeos-bench-", dir=ROOT.parent))
    evidence = {"method": {
        "database": "fresh SQLite per scenario with loopback Uvicorn, no TLS",
        "load": "concurrency 1 and 8, prewarmed three successful requests per measurement",
        "isolation": "no worker or provider enabled, dummy data, single run",
        "cpu_rss": "Linux process /proc, RSS sampled every 25 ms; CPU expressed as fraction of one core",
        "token_requests": 0, "paid_provider_calls": 0,
    }, "scenarios": []}
    for records in (0, 1200):
        with server(scratch / f"case-{records}.db", records=records) as (process, base, boot):
            load = []
            if records == 0:
                load.append(measure(process.pid, base, "/health", 64, 8))
            load.extend([
                measure(process.pid, base, "/v1/dashboard", 16, 1),
                measure(process.pid, base, "/v1/dashboard", 40, 8),
            ])
            evidence["scenarios"].append({
                "dataset": "demo seed" if records == 0 else "1200 tasks, 1200 attempts, 1200 research activity rows",
                "startup": {key: round(value, 2) for key, value in boot.items() if key != "port"},
                "measurements": load,
            })
    print(json.dumps(evidence, indent=2))
