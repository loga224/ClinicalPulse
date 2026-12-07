# Performance report

Measured over localhost on Windows 11 with approximately 7.7 GiB usable physical RAM. A disposable application process, fresh SQLite database and real authenticated HTTP requests were used. Workloads are cumulative, sequential except the final eight-client case, and report latency at the client. This is a workstation measurement and does not establish a capacity guarantee.

| Events | Concurrent requests | Events/sec | Median ms | p95 ms | Dashboard ms |
|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 157.16 | 6.15 | 7.74 | 5.70 |
| 1,000 | 1 | 123.17 | 7.33 | 12.84 | 10.92 |
| 5,000 | 1 | 125.57 | 7.44 | 11.48 | 23.62 |
| 10,000 | 1 | 140.37 | 6.56 | 10.50 | 105.11 |
| 1,000 | 8 | 84.58 | 33.57 | 95.23 | 78.77 |

- Startup to HTTP readiness was 1,589.87 ms. The Uvicorn worker's peak working set was 102.6 MiB. Client and auxiliary connector memory are excluded.
- The synthetic outage alert was observable in 13.79 ms, including the control operation and alert read. The persisted update arrived over SSE in 1,001.55 ms from the same trigger.
- Database plus any SQLite sidecars measured 8,859,752 bytes. 17,100 connector test events were available after process restart.
- The initial instrumentation attached to the Windows venv launcher and reported 4.03 MiB. That value was discarded. The repeat identified the actual Uvicorn worker and measured it directly.

Reproduce from the repository root with `.\.venv\Scripts\python.exe scripts\benchmark.py --output runtime\benchmark.json`.
