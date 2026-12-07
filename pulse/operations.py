import asyncio
import json
import os
import random
from datetime import UTC, datetime
from uuid import uuid4

from .models import Event, Simulation
from .monitor import record_check
from .store import change, db, now, quality, rows, run

RETENTION = max(3600, int(os.getenv("PULSE_RETENTION_HOURS", "168")) * 3600)
MAX_EVENTS = max(10000, int(os.getenv("PULSE_MAX_EVENTS", "100000")))
EVENT_FIELDS = "id correlation interface source destination protocol operation stage ts status duration failure attempt".split()
GROUPS = {"interface", "source", "destination", "protocol", "operation", "failure"}
SIMULATED = {
    "ack_rejection": ("HL7", "ack_rejection", None), "validation": ("FHIR", "validation", 422),
    "timeout": ("HTTP", "transport", None), "401": ("Auth", "authentication", 401),
    "403": ("Auth", "authorization", 403), "429": ("HTTP", "rate_limit", 429),
    "500": ("HTTP", "server", 500), "503": ("HTTP", "server", 503),
    "association": ("DICOM", "association", None), "outage": ("HTTP", "transport", None),
    "retry": ("HTTP", "transport", None),
}


def ingest(c, item, origin):
    values = item.model_dump()
    values["ts"] = item.ts.timestamp()
    if values["ts"] < now() - RETENTION:
        quality(c, "outside_retention")
        return "expired"
    interface = rows(c, "SELECT origin FROM interfaces WHERE id=?", item.interface)
    if not interface or interface[0]["origin"] != origin:
        quality(c, "interface_scope")
        return "invalid_interface"
    fields = [values.pop(field) for field in EVENT_FIELDS]
    details = json.dumps({key: value for key, value in values.items() if value is not None}, sort_keys=True)
    previous = rows(c, f"SELECT {','.join(EVENT_FIELDS)},origin,details FROM events WHERE id=?", item.id)
    if previous:
        quality(c, "duplicate_event")
        identical = list(previous[0].values()) == [*fields, origin, details]
        return "duplicate" if identical else "conflict"
    keys = ",".join(EVENT_FIELDS + ["origin", "ingested", "details"])
    marks = ",".join("?" for _ in range(len(EVENT_FIELDS) + 3))
    result = run(c, f"INSERT INTO events({keys}) VALUES({marks})", *fields, origin, now(), details)
    oldest = run(c, "SELECT MIN(seq) FROM events").scalar()
    if result.lastrowid - oldest >= MAX_EVENTS:
        run(c, """DELETE FROM events WHERE seq <=
            COALESCE((SELECT seq FROM events ORDER BY seq DESC LIMIT 1 OFFSET ?),-1)""", MAX_EVENTS)
    change(c, "events")
    return "created"


def unpack(events):
    for event in events:
        event["details"] = json.loads(event["details"])
    return events


def percentile(c, where, args, fraction, count):
    if count == 0:
        return None
    position = fraction * (count - 1)
    offset = int(position)
    values = rows(c, f"""SELECT duration FROM events WHERE {where} AND duration IS NOT NULL
                        ORDER BY duration LIMIT 2 OFFSET ?""", *args, offset)
    first = values[0]["duration"]
    last = values[-1]["duration"]
    return round(first + (last - first) * (position - offset), 2)


def metrics(c, start, end, origin):
    where = "ts BETWEEN ? AND ?"
    args = (start, end)
    if origin:
        where += " AND origin=?"
        args += (origin,)
    totals = rows(c, f"""SELECT COUNT(*) total, COUNT(duration) samples,
               COALESCE(SUM(status='success'),0) success, COALESCE(SUM(status='failure'),0) failure,
               COALESCE(SUM(status='pending'),0) pending, COALESCE(SUM(attempt>0),0) retries
               FROM events WHERE {where}""", *args)[0]
    completed = totals["success"] + totals["failure"]
    totals["error_rate"] = 100 * totals["failure"] / completed if completed else None
    totals["success_rate"] = 100 * totals["success"] / completed if completed else None
    totals["throughput"] = totals["total"] * 60 / max(1, end - start)
    for label, fraction, minimum in (("median", .5, 1), ("p95", .95, 1), ("p99", .99, 100)):
        count = totals["samples"]
        totals[label] = percentile(c, where, args, fraction, count) if count >= minimum else None
    scope = " WHERE origin=?" if origin else ""
    scope_args = (origin,) if origin else ()
    totals["interfaces"] = rows(c, f"SELECT state,COUNT(*) count FROM interfaces{scope} GROUP BY state", *scope_args)
    totals["alerts"] = run(c, "SELECT COUNT(*) FROM alerts WHERE resolved IS NULL").scalar()
    totals["incidents"] = run(c, "SELECT COUNT(*) FROM incidents WHERE resolved IS NULL").scalar()
    totals["availability"] = rows(c, f"""SELECT i.id,COUNT(k.seq) samples,
        100.0*SUM(k.state='healthy')/NULLIF(COUNT(k.seq),0) availability
        FROM interfaces i LEFT JOIN checks k ON k.interface=i.id AND k.ts BETWEEN ? AND ?
        {scope} GROUP BY i.id ORDER BY i.id""", start, end, *scope_args)
    step = max(15, int((end - start) / 36) + 1)
    totals["series"] = rows(c, f"""SELECT CAST((ts-?)/? AS INTEGER)*?+? time, COUNT(*) volume,
        SUM(status='success') success,SUM(status='failure') failure,SUM(status='pending') queue,
        AVG(duration) mean_latency FROM events WHERE {where} GROUP BY time ORDER BY time""",
        start, step, step, start, *args)
    totals["protocols"] = group_events(c, "protocol", where, args)
    totals["errors"] = group_events(c, "failure", where + " AND failure IS NOT NULL", args)
    totals["top_failures"] = group_events(c, "interface", where + " AND status='failure'", args)[:10]
    totals["incident_durations"] = rows(c, """SELECT COUNT(resolved-opened) resolution_samples,
        COUNT(detected-onset) detection_samples,
        CASE WHEN COUNT(resolved-opened)>=2 THEN AVG(resolved-opened) END mttr,
        CASE WHEN COUNT(detected-onset)>=2 THEN AVG(detected-onset) END mttd
        FROM incidents WHERE opened BETWEEN ? AND ?""", start, end)[0]
    return totals


def group_events(c, group, where, args):
    assert group in GROUPS
    return rows(c, f"""SELECT {group} category,COUNT(*) total,SUM(status='success') success,
             SUM(status='failure') failure,SUM(status='pending') pending,AVG(duration) mean_latency
             FROM events WHERE {where} GROUP BY {group} ORDER BY total DESC,category LIMIT 500""", *args)


def evaluate(c):
    ts = now()
    for rule in rows(c, """SELECT r.*,i.state,i.checked,i.streak,i.monitor_since,i.last_ok,i.last_failure FROM rules r
                           JOIN interfaces i ON i.id=r.interface WHERE r.enabled=1 AND i.enabled=1"""):
        window = ts - rule["window"]
        condition = rule["condition"]
        stats = rows(c, """SELECT COUNT(*) samples, SUM(status='failure') failed,
            SUM(status IN ('success','failure')) completed, AVG(duration) latency,
            SUM(CASE WHEN status='pending' AND ts>=? THEN 1 WHEN status='pending' THEN -1 ELSE 0 END) queue,
            SUM(failure IN ('authorization','authentication')) authorization, SUM(attempt>0) retries
            FROM events WHERE interface=? AND ts BETWEEN ? AND ?""",
            ts - rule["window"] / 2, rule["interface"], window, ts)[0]
        missing_ack = 0
        if condition == "missing_ack":
            missing_ack = run(c, """SELECT COUNT(DISTINCT a.correlation) FROM events a
                WHERE a.interface=? AND a.protocol='HL7' AND a.stage='received' AND a.ts<=?
                AND a.ts>=? AND NOT EXISTS(SELECT 1 FROM events b WHERE b.correlation=a.correlation
                AND b.interface=a.interface AND b.stage='acknowledged')""",
                rule["interface"], ts - min(30, rule["window"] / 2), window).scalar()
        measurements = {
            "unavailable": float(rule["state"] == "unavailable"),
            "connectivity": rule["streak"],
            "failure_rate": 100 * (stats["failed"] or 0) / max(stats["completed"] or 0, 1),
            "latency": stats["latency"], "queue": stats["queue"] or 0,
            "missing_ack": missing_ack, "authorization": stats["authorization"] or 0,
            "retries": stats["retries"] or 0, "inactive": float(stats["samples"] == 0),
            "stale": ts - max(value for value in (
                rule["monitor_since"], rule["checked"], rule["last_ok"], rule["last_failure"]) if value is not None),
        }
        observed = measurements[condition]
        check_condition = condition in {"connectivity", "unavailable", "stale"}
        if check_condition:
            sample_count = run(c, "SELECT COUNT(*) FROM checks WHERE interface=? AND ts>=?",
                               rule["interface"], window).scalar()
            if condition == "stale":
                sample_count = max(1, run(c, "SELECT COUNT(*) FROM checks WHERE interface=? AND ts>=?",
                                          rule["interface"], rule["monitor_since"]).scalar())
        else:
            sample_count = 1 if condition == "inactive" else stats["samples"]
        sufficient = sample_count >= rule["minimum"] and observed is not None
        required = max(rule["threshold"], rule["consecutive"]) if condition == "connectivity" else rule["threshold"]
        alerting = sufficient and observed >= required
        if condition == "unavailable":
            alerting = alerting and rule["streak"] >= rule["consecutive"]
        active = rows(c, "SELECT id FROM alerts WHERE rule=? AND resolved IS NULL", rule["id"])
        if condition == "unavailable":
            recovered = rule["state"] == "healthy"
        elif condition == "connectivity":
            recovered = rule["state"] == "healthy" or (sufficient and rule["state"] == "degraded")
        else:
            recovered = sufficient
        if active and not alerting and recovered:
            run(c, "UPDATE alerts SET resolved=?,cause='recovered' WHERE id=?", ts, active[0]["id"])
            change(c, "alerts")
        elif alerting and not active:
            last = run(c, "SELECT MAX(resolved) FROM alerts WHERE rule=?", rule["id"]).scalar()
            if last is None or ts - last >= rule["cooldown"]:
                run(c, """INSERT INTO alerts(rule,interface,severity,observed,started) VALUES(?,?,?,?,?)""",
                    rule["id"], rule["interface"], rule["severity"], observed, ts)
                change(c, "alerts")


class Simulator:
    def __init__(self):
        self.config = None
        self.random = random.Random(42)
        self.prefix = ""
        self.counter = 0

    def set(self, config, actor):
        self.config = config
        self.random.seed(config.seed)
        self.prefix = uuid4().hex[:12]
        self.counter = 0
        with db(True) as c:
            from .store import audit
            run(c, "INSERT OR REPLACE INTO simulator_state VALUES(1,?,?,0)", config.model_dump_json(), self.prefix)
            audit(c, actor, "simulation configured", config.scenario)
            if config.enabled:
                self.tick(c, health_only=True)
                evaluate(c)
            else:
                run(c, "UPDATE interfaces SET state='unknown' WHERE id='demo'")
            change(c, "simulation")

    def restore(self, c):
        records = rows(c, "SELECT config,prefix,counter FROM simulator_state WHERE id=1")
        self.config = None
        if records:
            row = records[0]
            self.config = Simulation.model_validate_json(row["config"])
            self.prefix, self.counter = row["prefix"], row["counter"]

    def tick(self, c, health_only=False):
        config = self.config
        if not config or not config.enabled:
            return
        item = rows(c, "SELECT * FROM interfaces WHERE id='demo'")[0]
        outage = config.scenario == "outage"
        record_check(c, item, "unavailable" if outage else "healthy", "Simulated outage" if outage else None, 0)
        if health_only:
            return
        for _ in range(config.rate):
            self.counter += 1
            key = f"sim-{self.prefix}-{self.counter}"
            self.random.seed(f"{config.seed}:{self.counter}")
            scenario = config.scenario
            protocol, failure, code = SIMULATED.get(scenario, (self.random.choice(
                ["HL7", "FHIR", "DICOM", "HTTP", "Claim", "Auth"]), None, None))
            operation = {"HL7": self.random.choice(["ADT-A01", "ADT-A04", "ADT-A08", "ORM-O01", "ORU-R01"]),
                         "FHIR": self.random.choice(["read", "search", "create", "update", "transaction", "validate"]),
                         "DICOM": "C-STORE", "HTTP": "delivery", "Claim": "adjudication", "Auth": "authorize"}[protocol]
            timestamp = now() - (60 if scenario == "delayed" else 0)
            status = "failure" if failure else "pending" if scenario == "backlog" else "success"
            payload = dict(id=key, correlation=key, interface="demo", source="DemoEHR",
                           destination="DemoExchange", protocol=protocol, operation=operation,
                           stage="queued" if status == "pending" else "processed", ts=datetime.fromtimestamp(timestamp, UTC),
                           duration=2200 if scenario == "slow" else round(self.random.uniform(8, 220), 2),
                           status=status, failure=failure, code=code)
            if protocol == "HL7" and status != "pending":
                payload.update(control_id=key, ack="AR" if failure else "AA", stage="acknowledged")
            if protocol == "FHIR":
                if scenario == "validation":
                    operation = "validate"
                resource = "Bundle" if operation == "transaction" else self.random.choice(
                    ["Patient", "Encounter", "Observation", "DiagnosticReport", "ServiceRequest", "Claim", "ImagingStudy"])
                method = {"read": "GET", "search": "GET", "create": "POST", "update": "PUT",
                          "transaction": "POST", "validate": "POST"}[operation]
                payload.update(operation=operation, resource=resource, method=method,
                               code=code or (201 if operation == "create" else 200),
                               outcome="invalid" if failure else None)
            if protocol == "DICOM":
                payload.update(modality=self.random.choice(["CT", "MR", "DX"]), study_uid=f"2.25.{self.random.getrandbits(100)}",
                               calling_ae="DEMO_MODALITY", called_ae="DEMO_PACS",
                               association="rejected" if failure else "accepted")
            event = Event(**payload)
            ingest(c, event, "simulator")
            if scenario == "duplicate":
                ingest(c, event, "simulator")
            if scenario == "out_of_order":
                payload.update(id=key + "-initial", ts=datetime.fromtimestamp(timestamp - 1, UTC),
                               stage="received", ack=None, status="success")
                ingest(c, Event(**payload), "simulator")
        run(c, "UPDATE simulator_state SET counter=? WHERE id=1", self.counter)


simulator = Simulator()


def queue_retry(c, event_id):
    event = rows(c, "SELECT * FROM events WHERE id=?", event_id)
    if not event or event[0]["origin"] != "simulator" or event[0]["status"] != "failure":
        return False
    if event[0]["failure"] not in {"transport", "server", "rate_limit"} or event[0]["attempt"] >= 3:
        return False
    run(c, "INSERT OR IGNORE INTO retries VALUES(?,?,?,'queued',NULL)",
        event_id, event[0]["attempt"] + 1, now() + 2 ** event[0]["attempt"])
    return True


def process_retries(c):
    for retry in rows(c, """SELECT r.event,r.attempt AS next_attempt,e.* FROM retries r JOIN events e ON e.id=r.event
                             WHERE r.state='queued' AND r.due<=? ORDER BY r.due LIMIT 25""", now()):
        item = {key: retry[key] for key in EVENT_FIELDS}
        item.update(json.loads(retry["details"]))
        state = run(c, "SELECT state FROM interfaces WHERE id='demo'").scalar()
        if state not in {"healthy", "unavailable"}:
            continue
        outage = state == "unavailable"
        item.update(id=retry["event"] + f"-r{retry['next_attempt']}", status="failure" if outage else "success",
                    failure="transport" if outage else None, code=None, attempt=retry["next_attempt"],
                    stage="delivered", ts=datetime.now(UTC))
        result = ingest(c, Event(**item), "simulator")
        if result not in {"created", "duplicate"}:
            run(c, "UPDATE retries SET state='failed',outcome=? WHERE event=?", result, retry["event"])
        elif outage and retry["next_attempt"] < 3:
            run(c, "UPDATE retries SET attempt=attempt+1,due=? WHERE event=?",
                now() + 2 ** retry["next_attempt"], retry["event"])
        else:
            run(c, "UPDATE retries SET state='finished',outcome=? WHERE event=?", item["status"], retry["event"])


def cleanup(c):
    cutoff = now() - RETENTION
    for table, field in (("events", "ingested"), ("checks", "ts"), ("audit", "ts")):
        run(c, f"DELETE FROM {table} WHERE {field}<?", cutoff)
    run(c, "DELETE FROM sessions WHERE expires<?", now())
    run(c, "DELETE FROM changes WHERE id<COALESCE((SELECT MAX(id)-2000 FROM changes),0)")


async def operate():
    cycle = 0
    while True:
        with db(True) as c:
            simulator.tick(c)
            process_retries(c)
            evaluate(c)
            if cycle % 60 == 0:
                cleanup(c)
        cycle += 1
        await asyncio.sleep(1)
