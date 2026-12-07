# Performance report

## v1.1.0 review

Repeated the same isolated loopback HTTP benchmark on the Windows workstation.

| Events | Concurrent requests | Events/sec | Median ms | p95 ms | Dashboard ms |
|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 158.34 | 5.92 | 9.28 | 6.47 |
| 1,000 | 1 | 199.95 | 4.76 | 7.06 | 11.83 |
| 5,000 | 1 | 180.06 | 4.85 | 9.53 | 27.93 |
| 10,000 | 1 | 213.28 | 4.24 | 7.03 | 102.87 |
| 1,000 | 8 | 147.63 | 22.36 | 57.72 | 72.21 |

HTTP readiness took 1,613.88 ms. Peak Uvicorn working set was 102.25 MiB. The alert was observed in 10.51 ms and the SSE revision in 1,018.34 ms from the synthetic trigger. SQLite plus sidecars measured 8,900,616 bytes. All 17,100 test events remained visible after process restart.

## v1.0.0 baseline

Measured over localhost on Windows 11 with approximately 7.7 GiB usable physical RAM. A disposable application process, fresh SQLite database and real authenticated HTTP requests were used. Workloads are cumulative, sequential except the final eight-client case, and report latency at the client. This is a workstation measurement and does not establish a capacity guarantee.

| Events | Concurrent requests | Events/sec | Median ms | p95 ms | Dashboard ms |
|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 282.41 | 3.22 | 4.91 | 3.46 |
| 1,000 | 1 | 209.37 | 4.43 | 6.96 | 6.73 |
| 5,000 | 1 | 196.92 | 4.63 | 7.77 | 21.06 |
| 10,000 | 1 | 191.39 | 4.77 | 8.32 | 68.74 |
| 1,000 | 8 | 146.86 | 23.82 | 56.90 | 72.52 |

- Startup to HTTP readiness was 1,570.56 ms. The Uvicorn worker's peak working set was 102.19 MiB. Client and auxiliary connector memory are excluded.
- The synthetic outage alert was observable in 20.25 ms, including the control operation and alert read. The persisted update arrived over SSE in 1,004.90 ms from the same trigger.
- Database plus any SQLite sidecars measured 9,024,168 bytes. 17,100 connector test events were available after process restart.
- The initial instrumentation attached to the Windows venv launcher and reported 4.03 MiB. That value was discarded. The repeat identified the actual Uvicorn worker and measured it directly.

Reproduce from the repository root with `.\.venv\Scripts\python.exe scripts\benchmark.py --output runtime\benchmark.json`.
