# ClinicalPulse

ClinicalPulse is a local healthcare integration monitoring and troubleshooting console. It records interface checks and normalized synthetic transaction metadata, updates the browser as records change, and connects alerts to incident and transaction investigations.

![ClinicalPulse operations overview with observed and synthetic activity](docs/screenshots/overview.png)

## Windows setup

Install Python 3.12, Node.js 22.12 or newer, and Git. In PowerShell at the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\Setup.ps1
powershell -ExecutionPolicy Bypass -File .\Start.ps1 -Background
```

Open [ClinicalPulse](http://127.0.0.1:8771). Sign in as **admin** with the password in `runtime/admin-password.txt` created on first launch. The process uses `PULSE_ADMIN_PASSWORD` instead if supplied before first launch. Use `-Port 8772` if the preferred port is occupied. Stop the background process with `powershell -ExecutionPolicy Bypass -File .\Stop.ps1` and pass the same port when overridden.

The generated password file is accessible to the Windows launch identity only. For local recovery, run `.\.venv\Scripts\python.exe -m pulse.reset_admin` against the same `PULSE_RUNTIME`. The command prompts for a new password, revokes bootstrap administrator sessions, and removes the obsolete password file after a successful reset.

Version 1.1.0 verifies all six HTTP portfolio connectors against their documented contracts. ImageFlow rejects the unregistered ClinicalPulse calling AE by design. See the [connector verification matrix](docs/CONNECTOR_GUIDE.md) for the scope of each observation.

Use the [demo walkthrough](docs/DEMO.md) for the outage and recovery scenario. Portfolio connectors are disabled on initial installation until configured. The simulator can run independently.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd test
.\.venv\Scripts\python.exe scripts\benchmark.py --output runtime\benchmark.json
```

The browser suite targets a running instance with a fresh runtime. See [architecture](ARCHITECTURE.md), [connector scope](docs/CONNECTOR_GUIDE.md), [metrics](docs/METRICS_REFERENCE.md), [acceptance](FINAL_ACCEPTANCE_REPORT.md), and [limitations](docs/LIMITATIONS.md).

Use synthetic healthcare and operational information only. MIT licensed.
