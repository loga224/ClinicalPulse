"""Benchmark a disposable ClinicalPulse instance over the loopback network."""
import argparse
import asyncio
import ctypes
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import httpx


def working_set(pid):
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in
            ("peak", "current", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "page", "peak_page")
        ]
    if os.name != "nt":
        return None
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x410, False, pid)
    if not handle:
        return None
    counters = Counters()
    try:
        success = ctypes.WinDLL("psapi").GetProcessMemoryInfo(ctypes.c_void_p(handle),
                                                             ctypes.byref(counters), ctypes.sizeof(counters))
        return counters.peak if success else None
    finally:
        kernel.CloseHandle(handle)


async def benchmark(runtime, counts):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = secrets.token_urlsafe(24)
    env = dict(os.environ, PULSE_RUNTIME=runtime, PULSE_ADMIN_PASSWORD=password, PYTHONUNBUFFERED="1")
    base = f"http://127.0.0.1:{port}"
    workloads = []
    server_log = Path(runtime) / "uvicorn.log"

    async def request(path, method="GET", **kwargs):
        return (await client.request(method, path, **kwargs)).raise_for_status()

    def start():
        with server_log.open("wb") as log:
            return subprocess.Popen([sys.executable, "-m", "uvicorn", "pulse.main:app", "--host", "127.0.0.1",
                                     "--port", str(port), "--no-proxy-headers", "--no-access-log"], env=env,
                                    stdout=log, stderr=log)

    def worker_pid(process):
        match = re.search(rb"Started server process \[(\d+)\]", server_log.read_bytes())
        return int(match[1]) if match else process.pid

    async def ready():
        while True:
            try:
                await request("/health")
                return
            except httpx.TransportError:
                await asyncio.sleep(.025)

    def stop(process):
        pid = worker_pid(process)
        if os.name == "nt" and pid != process.pid and process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=15)

    async with httpx.AsyncClient(base_url=base, timeout=15, trust_env=False) as client:
        started = time.perf_counter()
        process = start()
        try:
            await asyncio.wait_for(ready(), 30)
            startup_ms = (time.perf_counter() - started) * 1000
            await request("/api/login", "POST", json={"name": "admin", "password": password})
            token = (await request("/api/keys", "PUT", json={"name": "benchmark", "source": "bench"})).json()["token"]
            number = 0

            async def workload(count, concurrency):
                nonlocal number
                timings = []
                identifiers = range(number, number + count)
                number += count
                semaphore = asyncio.Semaphore(concurrency)

                async def send(index):
                    async with semaphore:
                        data = {"id": f"benchmark-{index}", "correlation": f"benchmark-{index}",
                                "interface": "fhirforge", "source": "bench", "destination": "demo",
                                "protocol": "HTTP", "operation": "delivery", "stage": "processed",
                                "ts": datetime.now(UTC).isoformat(), "status": "success", "duration": index % 200}
                        tick = time.perf_counter()
                        await request("/api/ingest", "POST", json=data, headers={"Authorization": f"Bearer {token}"})
                        timings.append((time.perf_counter() - tick) * 1000)

                tick = time.perf_counter()
                for start_at in range(0, count, concurrency):
                    await asyncio.gather(*(send(index) for index in identifiers[start_at:start_at+concurrency]))
                elapsed = time.perf_counter() - tick
                tick = time.perf_counter()
                await request("/api/metrics")
                dashboard = (time.perf_counter() - tick) * 1000
                peak = working_set(worker_pid(process))
                workloads.append(dict(events=count, concurrency=concurrency, events_per_second=round(count/elapsed, 2),
                                      median_ms=round(median(timings), 2),
                                      p95_ms=round(sorted(timings)[int(.95*(count-1))], 2),
                                      dashboard_ms=round(dashboard, 2),
                                      peak_working_set_mib=round(peak/2**20, 2) if peak else None))
                print(json.dumps(workloads[-1]), flush=True)

            for count in counts:
                await workload(count, 1)
            await workload(1000, 8)
            async with client.stream("GET", "/api/stream") as stream:
                lines = stream.aiter_lines()
                async for line in lines:
                    if line.startswith("data:"):
                        break
                tick = time.perf_counter()
                await request("/api/simulation", "PUT", json={"scenario": "outage", "rate": 1})
                active = (await request("/api/alerts")).json()[0]
                alert_ms = (time.perf_counter()-tick)*1000
                assert active["resolved"] is None
                async for line in lines:
                    if line.startswith("data:"):
                        break
                sse_ms = (time.perf_counter()-tick)*1000
            before = (await request("/api/metrics?origin=connector")).json()["total"]
            peak = working_set(worker_pid(process))
        finally:
            stop(process)
        process = start()
        try:
            await asyncio.wait_for(ready(), 30)
            after = (await request("/api/metrics?origin=connector")).json()["total"]
            assert after == before == sum(counts)+1000
        finally:
            stop(process)
    database_bytes = sum(item.stat().st_size for item in Path(runtime).glob("pulse.sqlite*"))
    return dict(startup_ms=round(startup_ms,2), peak_working_set_mib=round(peak/2**20,2) if peak else None,
                alert_observed_ms=round(alert_ms,2), sse_observed_ms=round(sse_ms,2), database_bytes=database_bytes,
                durable_events_after_restart=after, workloads=workloads)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--counts", nargs="+", type=int, default=[100,1000,5000,10000])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="clinicalpulse-benchmark-") as runtime:
        result = asyncio.run(benchmark(runtime, args.counts))
    output = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)
