import asyncio
import csv
import io
import json
import secrets
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .models import Account, Event, Incident, Interface, Key, Login, Rule, Simulation, UpdateIncident
from .monitor import monitor, seed_interfaces, set_interface
from .operations import GROUPS, group_events, ingest, metrics, operate, queue_retry, simulator, unpack
from .security import COOKIE, LIFETIME, administrator, authenticate, bootstrap, digest, engineer, machine, password_hash, session, viewer
from .store import audit, change, db, initialize, now, quality, rows, run

User = Annotated[dict, Depends(viewer)]
Engineer = Annotated[dict, Depends(engineer)]
Admin = Annotated[dict, Depends(administrator)]
Machine = Annotated[dict, Depends(machine)]
Origin = Literal["connector", "simulator"]


@asynccontextmanager
async def lifespan(_):
    initialize()
    with db(True) as c:
        bootstrap(c)
        seed_interfaces(c)
        simulator.restore(c)
        run(c, "UPDATE interfaces SET state='unknown',checked=NULL,streak=0 WHERE enabled=1 AND origin='connector'")
    tasks = [asyncio.create_task(monitor()), asyncio.create_task(operate())]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="ClinicalPulse", version="1.1.1", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"])


@app.middleware("http")
async def guard(request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return JSONResponse({"detail": "Cross-origin write denied"}, 403)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 32768:
                return JSONResponse({"detail": "Request exceeds 32 KiB"}, 413)
        request._body = bytes(body)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, error):
    errors = []
    for item in error.errors():
        location = "unknown field" if item["type"] == "extra_forbidden" else ".".join(str(part) for part in item["loc"])
        errors.append({"field": location, "type": item["type"]})
    if request.url.path == "/api/ingest":
        with db(True) as c:
            for item in errors:
                quality(c, f"{item['field'].split('.')[-1]}:{item['type']}")
    return JSONResponse({"detail": errors}, 422)


@app.get("/health")
def health():
    with db() as c:
        run(c, "SELECT 1")
    return {"status": "ok"}


@app.post("/api/login")
def login(item: Login, request: Request, response: Response):
    token, user = authenticate(item, request.client.host if request.client else "local")
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return user


@app.get("/api/me")
def me(user: User):
    return user


@app.post("/api/logout")
def logout(user: User, request: Request, response: Response):
    with db(True) as c:
        run(c, "DELETE FROM sessions WHERE token=?", digest(request.cookies[COOKIE]))
        audit(c, user["name"], "logout", "-")
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/users")
def accounts(user: Admin):
    with db() as c:
        return rows(c, "SELECT name,role FROM users ORDER BY name")


@app.put("/api/users")
def account(item: Account, user: Admin):
    if item.name == "admin" and item.role != "administrator":
        raise HTTPException(409, "Bootstrap account must remain an administrator")
    hashed = password_hash(item.password)
    with db(True) as c:
        run(c, """INSERT INTO users VALUES(?,?,?) ON CONFLICT(name)
                  DO UPDATE SET password=excluded.password,role=excluded.role""", item.name, hashed, item.role)
        run(c, "DELETE FROM sessions WHERE name=?", item.name)
        audit(c, user["name"], "configure account", item.name)
    return {"name": item.name}


@app.get("/api/keys")
def keys(user: Admin):
    with db() as c:
        return rows(c, "SELECT name,source FROM keys ORDER BY name")


@app.put("/api/keys")
def issue(item: Key, user: Admin):
    token = secrets.token_urlsafe(32)
    with db(True) as c:
        run(c, """INSERT INTO keys VALUES(?,?,?) ON CONFLICT(name)
                  DO UPDATE SET digest=excluded.digest,source=excluded.source""", item.name, digest(token), item.source)
        audit(c, user["name"], "issue ingestion credential", item.name)
    return {"token": token}


@app.delete("/api/keys/{name}")
def revoke(name: str, user: Admin):
    with db(True) as c:
        run(c, "DELETE FROM keys WHERE name=?", name)
        audit(c, user["name"], "revoke ingestion credential", name)
    return {"ok": True}


@app.get("/api/interfaces")
def interfaces(user: User):
    with db() as c:
        return rows(c, """SELECT i.*,
            (SELECT k.duration FROM checks k WHERE k.interface=i.id AND k.ts=i.checked LIMIT 1) AS last_probe_ms
            FROM interfaces i ORDER BY i.name""")


@app.get("/api/connectors")
def connectors(user: User):
    with db() as c:
        result = rows(c, """SELECT i.*,s.ts AS snapshot_at,s.payload FROM interfaces i
                            LEFT JOIN connector_snapshots s ON i.id=s.interface
                            WHERE i.origin='connector' ORDER BY i.name""")
    for item in result:
        payload = item.pop("payload")
        item["observation"] = json.loads(payload) if payload else None
    return result


@app.put("/api/interfaces")
def configure(item: Interface, user: Admin):
    if item.id == "demo":
        raise HTTPException(409, "Simulator interface is managed by simulation controls")
    with db(True) as c:
        if not run(c, "SELECT 1 FROM interfaces WHERE id=?", item.id).scalar() and run(c, "SELECT COUNT(*) FROM interfaces").scalar() >= 64:
            raise HTTPException(409, "Registry limit reached")
        try:
            set_interface(c, item, user["name"])
        except ValueError:
            raise HTTPException(422, "Endpoint must meet the configured transport and destination policy") from None
    return {"id": item.id}


@app.post("/api/ingest", status_code=201)
def receive(item: Event, connector: Machine, response: Response):
    if item.source != connector["source"]:
        raise HTTPException(403, "Credential is scoped to a different source")
    with db(True) as c:
        if not run(c, "SELECT 1 FROM keys WHERE digest=? AND source=?", connector["digest"], item.source).scalar():
            raise HTTPException(401, "Invalid connector credential")
        outcome = ingest(c, item, "connector")
    if outcome == "duplicate":
        response.status_code = 200
    elif outcome == "conflict":
        raise HTTPException(409, "Event ID already exists with different metadata")
    elif outcome != "created":
        raise HTTPException(422, outcome)
    return {"id": item.id, "result": outcome}


@app.get("/api/events")
def events(user: User, protocol: str | None = None, failure: str | None = None,
           status: str | None = None, correlation: str | None = None, origin: Origin | None = None,
           q: Annotated[str, Query(max_length=96)] = "",
           limit: Annotated[int, Query(ge=1, le=200)] = 100):
    where = ["1=1"]
    args = []
    for field, value in (("protocol", protocol), ("failure", failure), ("status", status),
                         ("correlation", correlation), ("origin", origin)):
        if value:
            where.append(f"{field}=?")
            args.append(value)
    if q:
        where.append("(instr(e.id,?)>0 OR instr(e.correlation,?)>0 OR instr(e.operation,?)>0)")
        args.extend([q] * 3)
    order = "e.ts,e.seq" if correlation else "e.seq DESC"
    clauses = " AND ".join(f"e.{part}" if part[0].isalpha() else part for part in where)
    with db() as c:
        return unpack(rows(c, f"""SELECT e.*,v.state review,r.state retry_state,r.outcome retry_outcome
            FROM events e LEFT JOIN reviews v ON v.event=e.id LEFT JOIN retries r ON r.event=e.id
            WHERE {clauses} ORDER BY {order} LIMIT ?""", *args, limit))


@app.get("/api/events/{event_id}/hl7")
def hl7_preview(event_id: str, user: User):
    with db() as c:
        found = unpack(rows(c, "SELECT * FROM events WHERE id=? AND protocol='HL7' AND origin='simulator'", event_id))
    if not found:
        raise HTTPException(404, "Synthetic HL7 event required")
    details = found[0]["details"]
    segments = [f"MSH|^~\\&|DemoEHR|DEMO|DemoExchange|DEMO|||{found[0]['operation'].replace('-', '^')}|{details.get('control_id', event_id)}|T|2.5",
                "PID|[redacted]"]
    if details.get("ack"):
        segments.append(f"MSA|{details['ack']}|{details.get('control_id', event_id)}")
    return {"representation": "Reconstructed synthetic metadata", "message": "\n".join(segments)}


@app.post("/api/events/{event_id}/review")
def review(event_id: str, user: Engineer):
    with db(True) as c:
        if not run(c, "SELECT 1 FROM events WHERE id=? AND status='failure'", event_id).scalar():
            raise HTTPException(404, "Failed event not found")
        run(c, """INSERT INTO reviews VALUES(?,'reviewed',?,?) ON CONFLICT(event)
                  DO UPDATE SET actor=excluded.actor,ts=excluded.ts""", event_id, user["name"], now())
        audit(c, user["name"], "review event", event_id)
        change(c, "events")
    return {"ok": True}


@app.post("/api/events/{event_id}/retry")
def retry(event_id: str, user: Engineer):
    with db(True) as c:
        if not run(c, "SELECT 1 FROM reviews WHERE event=?", event_id).scalar() or not queue_retry(c, event_id):
            raise HTTPException(409, "Retry requires a reviewed, eligible synthetic failure")
        audit(c, user["name"], "request synthetic retry", event_id)
        change(c, "events")
    return {"queued": True}


def bounds(minutes, start, end):
    current = now()
    end = current if end is None else end
    start = end - minutes * 60 if start is None else start
    if not current - 366 * 86400 <= start < end <= current + 300 or end - start > 31 * 86400:
        raise HTTPException(422, "Invalid time range (maximum 31 days)")
    return start, end


@app.get("/api/metrics")
def analytics(user: User, minutes: int = 60, start: float | None = None,
              end: float | None = None, origin: Origin | None = None):
    start, end = bounds(minutes, start, end)
    with db() as c:
        return metrics(c, start, end, origin)


@app.get("/api/report")
def report(user: User, group: str = "interface", minutes: int = 60, start: float | None = None,
           end: float | None = None, format: Literal["json", "csv"] = "json", origin: Origin | None = None):
    if group not in GROUPS:
        raise HTTPException(422, "Unsupported grouping")
    start, end = bounds(minutes, start, end)
    where = "ts BETWEEN ? AND ?"
    args = (start, end)
    if origin:
        where += " AND origin=?"
        args += (origin,)
    with db() as c:
        data = group_events(c, group, where, args)
    if format == "json":
        return data
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["category", "total", "success", "failure", "pending", "mean_latency"])
    for row in data:
        writer.writerow([csv_safe(value) for value in row.values()])
    return Response(stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="clinicalpulse-report.csv"'})


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "-", "+", "@")):
        return "'" + value
    return value


@app.get("/api/quality")
def data_quality(user: User):
    with db() as c:
        return rows(c, "SELECT * FROM quality ORDER BY count DESC,kind")


@app.get("/api/audit")
def audit_log(user: Admin):
    with db() as c:
        return rows(c, "SELECT * FROM audit ORDER BY id DESC LIMIT 200")


@app.get("/api/rules")
def rules(user: User):
    with db() as c:
        return rows(c, "SELECT * FROM rules ORDER BY id")


@app.put("/api/rules")
def configure_rule(item: Rule, user: Engineer):
    with db(True) as c:
        if not run(c, "SELECT 1 FROM interfaces WHERE id=?", item.interface).scalar():
            raise HTTPException(404, "Interface not found")
        if not run(c, "SELECT 1 FROM rules WHERE id=?", item.id).scalar() and run(c, "SELECT COUNT(*) FROM rules").scalar() >= 128:
            raise HTTPException(409, "Rule limit reached")
        run(c, """INSERT INTO rules VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            interface=excluded.interface,condition=excluded.condition,severity=excluded.severity,
            threshold=excluded.threshold,window=excluded.window,minimum=excluded.minimum,
            consecutive=excluded.consecutive,cooldown=excluded.cooldown,enabled=excluded.enabled""",
            *item.model_dump().values())
        run(c, "UPDATE alerts SET resolved=?,cause='rule changed' WHERE rule=? AND resolved IS NULL", now(), item.id)
        audit(c, user["name"], "configure alert rule", item.id)
        change(c, "alerts")
    return {"id": item.id}


@app.get("/api/alerts")
def alerts(user: User):
    with db() as c:
        return rows(c, """SELECT a.*,r.condition,i.origin FROM alerts a JOIN rules r ON r.id=a.rule
                          JOIN interfaces i ON i.id=a.interface ORDER BY a.id DESC LIMIT 200""")


@app.post("/api/alerts/{alert_id}/{action}")
def manage_alert(alert_id: int, action: Literal["ack", "resolve"], user: Engineer):
    with db(True) as c:
        if action == "ack":
            result = run(c, "UPDATE alerts SET ack_at=?,ack_by=? WHERE id=? AND ack_at IS NULL AND resolved IS NULL",
                         now(), user["name"], alert_id)
        else:
            result = run(c, "UPDATE alerts SET resolved=?,cause='manual' WHERE id=? AND resolved IS NULL", now(), alert_id)
        if not result.rowcount:
            raise HTTPException(409, "Alert is already updated or unavailable")
        audit(c, user["name"], action + " alert", alert_id)
        change(c, "alerts")
    return {"ok": True}


@app.get("/api/incidents")
def incidents(user: User):
    with db() as c:
        return rows(c, """SELECT *,detected-onset detection_seconds,resolved-opened resolution_seconds
                          FROM incidents ORDER BY id DESC LIMIT 200""")


@app.post("/api/incidents", status_code=201)
def create_incident(item: Incident, user: Engineer):
    with db(True) as c:
        if not run(c, "SELECT 1 FROM interfaces WHERE id=?", item.interface).scalar():
            raise HTTPException(404, "Interface not found")
        detected = onset = None
        if item.alert is not None:
            found = rows(c, "SELECT * FROM alerts WHERE id=? AND interface=?", item.alert, item.interface)
            if not found:
                raise HTTPException(404, "Matching alert not found")
            detected = found[0]["started"]
            if found[0]["rule"] == "demo-availability":
                onset = run(c, """SELECT MIN(ts) FROM checks WHERE interface=? AND state='unavailable'
                    AND ts<=? AND ts>COALESCE((SELECT MAX(ts) FROM checks WHERE interface=? AND ts<=?
                    AND state='healthy'),0)""", item.interface, detected, item.interface, detected).scalar()
        result = run(c, """INSERT INTO incidents(title,interface,severity,engineer,state,opened,onset,detected,alert)
                           VALUES(?,?,?,?,'open',?,?,?,?)""", item.title, item.interface, item.severity,
                     item.engineer, now(), onset, detected, item.alert)
        id_ = result.lastrowid
        run(c, "INSERT INTO timeline(incident,ts,actor,state,note) VALUES(?,?,?,'open','Incident opened')",
            id_, now(), user["name"])
        audit(c, user["name"], "open incident", id_)
        change(c, "incidents")
    return {"id": id_}


@app.get("/api/incidents/{id_}/timeline")
def timeline(id_: int, user: User):
    with db() as c:
        return rows(c, "SELECT * FROM timeline WHERE incident=? ORDER BY id", id_)


@app.patch("/api/incidents/{id_}")
def update_incident(id_: int, item: UpdateIncident, user: Engineer):
    with db(True) as c:
        result = run(c, """UPDATE incidents SET state=?,resolved=?,summary=?,root=? WHERE id=? AND resolved IS NULL""",
                     item.state, now() if item.state == "resolved" else None, item.summary, item.root, id_)
        if not result.rowcount:
            raise HTTPException(409, "Incident is closed or unavailable")
        run(c, "INSERT INTO timeline(incident,ts,actor,state,note) VALUES(?,?,?,?,?)", id_, now(),
            user["name"], item.state, item.note)
        audit(c, user["name"], "update incident", id_)
        change(c, "incidents")
    return {"ok": True}


@app.get("/api/simulation")
def simulation_status(user: User):
    return simulator.config or Simulation(scenario="normal", enabled=False)


@app.put("/api/simulation")
async def configure_simulator(item: Simulation, user: Engineer):
    simulator.set(item, user["name"])
    return item


@app.get("/api/stream")
async def stream(request: Request, user: User):
    token = request.cookies[COOKIE]

    async def updates():
        raw = request.headers.get("last-event-id", "")
        cursor = int(raw) if raw.isdecimal() and len(raw) <= 18 else 0
        while not await request.is_disconnected() and session(token):
            with db() as c:
                latest = run(c, "SELECT COALESCE(MAX(id),0) FROM changes").scalar()
            if latest != cursor:
                cursor = latest
                yield f"id: {cursor}\nevent: update\ndata: {json.dumps({'revision': cursor})}\n\n"
            else:
                yield ": waiting\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(updates(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/metrics")
def prometheus(user: User):
    with db() as c:
        observations = rows(c, "SELECT state,COUNT(*) count FROM interfaces GROUP BY state")
        events = run(c, "SELECT COUNT(*) FROM events").scalar()
    lines = ["# TYPE clinicalpulse_retained_events gauge", f"clinicalpulse_retained_events {events}",
             "# TYPE clinicalpulse_interfaces gauge"]
    lines.extend(f'clinicalpulse_interfaces{{state="{item["state"]}"}} {item["count"]}' for item in observations)
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


DIST = Path(__file__).resolve().parents[1] / "dist"
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def index():
    if not (DIST / "index.html").is_file():
        return JSONResponse({"detail": "Frontend build is missing. Run npm.cmd run build."}, 503)
    return FileResponse(DIST / "index.html")
