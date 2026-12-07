import asyncio
import ipaddress
import json
import os
from datetime import datetime
from hashlib import sha256
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from pynetdicom import AE
from pynetdicom.sop_class import Verification

from .models import Event, Interface
from .store import audit, change, db, now, rows, run

CATALOG = [
    ("fhirforge", "FHIRForge", "http", "http://127.0.0.1:8000/api/stats", "Integration engine"),
    ("fhircore", "FHIRCore", "fhir", "http://127.0.0.1:8767/fhir/metadata", "FHIR R4 capability statement"),
    ("healthshield", "HealthShield", "http", "http://127.0.0.1:8768/health", "Gateway health"),
    ("gulfconnect", "GulfConnect", "http", "http://127.0.0.1:8765/api/health", "HIE operational health"),
    ("claimbridge", "ClaimBridge", "http", "http://127.0.0.1:8766/api/dashboard", "Authenticated dashboard reachability"),
    ("patientresolve", "PatientResolve", "fhir", "http://127.0.0.1:8769/fhir/metadata", "FHIR R4 capability statement"),
    ("imageflow", "ImageFlow / Orthanc", "dicom", "dicom://127.0.0.1:4242", "DICOM verification association"),
]
CATALOG_ENDPOINTS = {entry[0]: entry[3] for entry in CATALOG}


def validate_endpoint(kind, endpoint):
    if any(char.isspace() or ord(char) < 32 for char in endpoint) or any(
        char in endpoint for char in ("\\", "%", "?", "#")
    ):
        raise ValueError("endpoint contains disallowed characters")
    parsed = urlsplit(endpoint)
    allowed = {"http", "https"} if kind in {"http", "fhir"} else {kind}
    if parsed.scheme not in allowed or parsed.username is not None or parsed.password is not None:
        raise ValueError("invalid scheme or embedded credentials")
    if parsed.hostname == "localhost":
        address = ipaddress.ip_address("127.0.0.1")
    else:
        address = ipaddress.ip_address(parsed.hostname or "")
    approved = {item.strip() for item in os.getenv("PULSE_APPROVED_IPS", "").split(",")}
    if not (address.is_loopback or str(address) in approved):
        raise ValueError("destination is outside the operator allowlist")
    if address.is_unspecified or address.is_multicast or address.is_link_local:
        raise ValueError("destination address is disallowed")
    port = parsed.port or {"http": 80, "https": 443}.get(parsed.scheme)
    if not port or parsed.port == 0:
        raise ValueError("port required")
    if kind not in {"http", "fhir"} and parsed.path not in {"", "/"}:
        raise ValueError("unexpected transport path")
    authority = f"[{address}]" if address.version == 6 else str(address)
    return str(address), port, f"{parsed.scheme}://{authority}:{port}{parsed.path or '/'}"


def set_interface(c, item, actor, origin="connector", seed=False):
    validate_endpoint(item.kind, item.endpoint)
    values = item.model_dump()
    fields = ",".join(values)
    placeholders = ",".join("?" for _ in values)
    update = ",".join(f"{field}=excluded.{field}" for field in values if field != "id")
    conflict = "DO NOTHING" if seed else f"""DO UPDATE SET {update},
        state=excluded.state, checked=NULL, last_ok=NULL, last_failure=NULL, reason=NULL, streak=0,
        monitor_since=excluded.monitor_since
        WHERE interfaces.origin='connector'"""
    state = "unknown" if item.enabled else "disabled"
    run(c, f"INSERT INTO interfaces({fields},origin,state,monitor_since) VALUES({placeholders},?,?,?) ON CONFLICT(id) {conflict}",
        *values.values(), origin, state, now())
    if not seed:
        run(c, "DELETE FROM connector_snapshots WHERE interface=?", item.id)
        audit(c, actor, "configure interface", item.id)
        change(c, "interfaces")


def seed_interfaces(c):
    for id_, name, kind, endpoint, description in CATALOG:
        set_interface(c, Interface(id=id_, name=name, kind=kind, endpoint=endpoint,
                                  source="ClinicalPulse", destination=id_, description=description),
                      "system", seed=True)
    set_interface(c, Interface(id="demo", name="Synthetic integration bus", source="DemoEHR",
                              destination="DemoExchange", kind="http", endpoint="http://127.0.0.1:8771",
                              description="Controlled simulator with synthetic metadata", enabled=True),
                  "system", origin="simulator", seed=True)
    run(c, """INSERT OR IGNORE INTO rules VALUES
           ('demo-availability','demo','unavailable','high',1,300,1,1,30,1)""")


def cecho(host, port, title, timeout):
    ae = AE(ae_title="CLINICALPULSE")
    ae.add_requested_context(Verification)
    ae.acse_timeout = ae.dimse_timeout = ae.network_timeout = ae.connection_timeout = timeout
    association = ae.associate(host, port, ae_title=title)
    if association.is_rejected:
        return "unavailable", "DICOM association rejected by peer"
    if not association.is_established:
        return "unavailable", "DICOM association failed"
    try:
        result = association.send_c_echo()
        if getattr(result, "Status", None) == 0:
            return "healthy", None
        return "degraded", "C-ECHO did not return success"
    finally:
        association.release()


async def bounded_json(response, expected=dict):
    data = bytearray()
    async for chunk in response.aiter_bytes(chunk_size=8192):
        data.extend(chunk)
        if len(data) > 1024 * 1024:
            raise ValueError("response exceeds size limit")
    document = json.loads(data)
    if not isinstance(document, expected):
        raise ValueError("unexpected response type")
    return document


def forge_events(messages, endpoint):
    for message in messages:
        if not isinstance(message, dict):
            continue
        status = message.get("status")
        received = message.get("received")
        if status not in ("transformed", "failed") or not isinstance(received, str):
            continue
        operation = str(message.get("kind", "")).replace("^", "-")
        if operation not in {"ADT-A01", "ADT-A04", "ADT-A08", "ORM-O01", "ORU-R01"}:
            continue
        identity = sha256(f"{endpoint}/{message.get('id')}/{received}".encode()).hexdigest()[:32]
        try:
            yield Event(id=f"forge-{identity}", correlation=f"forge-{identity}", interface="fhirforge",
                        source="FHIRForge", destination="ClinicalPulse", protocol="HL7", operation=operation,
                        stage="transformed" if status == "transformed" else "processed",
                        ts=datetime.fromisoformat(received), status="success" if status == "transformed" else "failure",
                        duration=message.get("duration"), failure="processing" if status == "failed" else None)
        except ValueError:
            continue


async def probe(item, observation=None):
    kind = item["kind"]
    timeout = item["timeout"]
    try:
        host, port, url = validate_endpoint(kind, item["endpoint"])
        if kind == "dicom":
            return await asyncio.to_thread(cecho, host, port, item["ae_title"], timeout)
        async with asyncio.timeout(timeout):
            if kind in {"http", "fhir"}:
                key = item["id"].upper().replace("-", "_")
                token = os.getenv(f"PULSE_CONNECTOR_{key}_TOKEN")
                user = os.getenv(f"PULSE_CONNECTOR_{key}_USER")
                password = os.getenv(f"PULSE_CONNECTOR_{key}_PASSWORD")
                headers = {"Accept": "application/fhir+json"} if kind == "fhir" else {}
                if token or user or password:
                    approved = os.getenv(f"PULSE_CONNECTOR_{key}_ENDPOINT", CATALOG_ENDPOINTS.get(item["id"], ""))
                    if not approved or validate_endpoint(kind, approved)[2] != url:
                        return "degraded", "Connector credentials are not authorized for this endpoint"
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                auth = (user, password) if user and password and not token else None
                async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
                    async with client.stream("GET", url, headers=headers, auth=auth) as response:
                        if observation is not None:
                            observation["http_status"] = response.status_code
                        if not response.is_success:
                            return ("unavailable" if response.status_code >= 500 else "degraded",
                                    f"HTTP {response.status_code}")
                        if kind == "fhir":
                            document = await bounded_json(response)
                            if document.get("resourceType") != "CapabilityStatement" or document.get("fhirVersion") != "4.0.1":
                                return "degraded", "Expected an R4 CapabilityStatement"
                            if observation is not None:
                                observation["fhir_version"] = "4.0.1"
                        if item["id"] == "fhirforge" and urlsplit(url).path == "/api/stats":
                            document = await bounded_json(response)
                            fields = ("received", "transformed", "failed", "duplicate", "delivered",
                                      "delivery_failures", "pending", "average_ms")
                            if not all(type(document.get(key)) in {int, float} and 0 <= document[key] < 10**12
                                       for key in fields):
                                return "degraded", "FHIRForge statistics contract mismatch"
                            if observation is not None:
                                observation.update({key: document[key] for key in fields})
                        if item["id"] == "healthshield" and urlsplit(url).path == "/health":
                            document = await bounded_json(response)
                            if document.get("status") != "ready":
                                return "degraded", "Gateway did not report ready"
                            if observation is not None:
                                observation["gateway"] = "ready"
                    if observation is not None and item["id"] == "fhirforge" and urlsplit(url).path == "/api/stats":
                        try:
                            async with client.stream("GET", url.rsplit("/", 1)[0] + "/messages?limit=100",
                                                     headers=headers, auth=auth) as message_response:
                                if message_response.is_success:
                                    observation["_events"] = list(forge_events(await bounded_json(message_response, list), url))
                        except (httpx.HTTPError, ValueError):
                            pass
                return "healthy", None
            reader, writer = await asyncio.open_connection(host, port, limit=8192)
            try:
                if kind == "tcp":
                    return "healthy", None
                control = uuid4().hex[:16]
                message = (f"MSH|^~\\&|CLINICALPULSE|DEMO|RECEIVER|DEMO|20260101000000||ADT^A08|{control}|T|2.5\r"
                           "EVN|A08|20260101000000\rPID|1||SYN-PROBE^^^DEMO^MR||SYNTHETIC^PROBE\r"
                           "PV1|1|O|||||||||||||||||SYN-PROBE-VISIT\r")
                writer.write(b"\x0b" + message.encode("ascii") + b"\x1c\r")
                await writer.drain()
                response = await reader.readuntil(b"\x1c\r")
                if not response.startswith(b"\x0b"):
                    return "degraded", "Invalid MLLP frame"
                ack = next((segment.split("|") for segment in response[1:-2].decode("ascii").split("\r")
                            if segment.startswith("MSA|")), [])
                if len(ack) < 3 or ack[2] != control:
                    return "degraded", "Missing or mismatched ACK"
                if observation is not None and ack[1] in {"AA", "AE", "AR", "CA", "CE", "CR"}:
                    observation.update(ack=ack[1], control_id=control, message_type="ADT-A08")
                if ack[1] in {"AA", "CA"}:
                    return "healthy", None
                return "degraded", f"ACK {ack[1]}" if ack[1] in {"AE", "AR", "CE", "CR"} else "Unknown ACK code"
            finally:
                writer.close()
    except (TimeoutError, httpx.TimeoutException):
        return "unavailable", "Connection timed out"
    except (OSError, httpx.HTTPError, asyncio.IncompleteReadError):
        return "unavailable", "Transport connection failed"
    except (ValueError, asyncio.LimitOverrunError):
        return "degraded", "Invalid endpoint or protocol response"


def record_check(c, item, state, reason, duration):
    ts = now()
    result = run(c, """UPDATE interfaces SET state=?, checked=?, last_ok=CASE WHEN ?='healthy' THEN ? ELSE last_ok END,
        last_failure=CASE WHEN ?<>'healthy' THEN ? ELSE last_failure END, reason=?,
        streak=CASE WHEN ?='healthy' THEN 0 ELSE streak+1 END
        WHERE id=? AND enabled=1 AND endpoint=? AND checked IS ?
        AND kind=? AND ae_title=? AND timeout=? AND interval=? AND monitor_since=?""",
        state, ts, state, ts, state, ts, reason, state, item["id"], item["endpoint"], item["checked"],
        item["kind"], item["ae_title"], item["timeout"], item["interval"], item["monitor_since"])
    if result.rowcount:
        run(c, "INSERT INTO checks(interface,ts,state,duration,reason) VALUES(?,?,?,?,?)",
            item["id"], ts, state, duration, reason)
        change(c, "interfaces")
    return bool(result.rowcount)


async def run_probe(item):
    started = perf_counter()
    observation = {}
    state, reason = await probe(item, observation)
    events = observation.pop("_events", [])
    with db(True) as c:
        if record_check(c, item, state, reason, (perf_counter() - started) * 1000) and observation:
            run(c, """INSERT INTO connector_snapshots VALUES(?,?,?) ON CONFLICT(interface)
                      DO UPDATE SET ts=excluded.ts,payload=excluded.payload""", item["id"], now(), json.dumps(observation))
            from .operations import ingest, RETENTION
            for event in events:
                if event.ts.timestamp() >= now() - RETENTION and not run(c, "SELECT 1 FROM events WHERE id=?", event.id).scalar():
                    ingest(c, event, "connector")
    return state


async def monitor():
    semaphore = asyncio.Semaphore(4)

    async def bounded(item):
        async with semaphore:
            await run_probe(item)

    while True:
        with db() as c:
            due = rows(c, """SELECT * FROM interfaces WHERE enabled=1 AND origin='connector'
                             AND (checked IS NULL OR checked+interval<=?) ORDER BY checked LIMIT 16""", now())
        await asyncio.gather(*(bounded(item) for item in due))
        await asyncio.sleep(1)
