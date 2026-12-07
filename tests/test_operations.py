import asyncio
import socket
from datetime import UTC, datetime
from threading import Thread
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pynetdicom import AE
from pynetdicom.sop_class import Verification

from pulse.main import app, csv_safe
from pulse.monitor import forge_events, probe, validate_endpoint
from pulse.operations import cleanup, process_retries
from pulse.operations import evaluate
from pulse.store import db, now, run


@pytest.fixture
def client():
    with TestClient(app) as client:
        assert client.post("/api/login", json={"name": "admin", "password": "test-only-operational-password"}).status_code == 200
        yield client
        client.put("/api/simulation", json={"scenario": "normal", "enabled": False})


def make_event(**changes):
    return {"id": uuid4().hex, "interface": "fhirforge", "source": "forge",
            "destination": "core", "protocol": "HL7", "operation": "ADT-A01", "correlation": uuid4().hex,
            "stage": "processed", "status": "success", "ts": datetime.now(UTC).isoformat(), "duration": 42,
            **changes}


def credentials(client):
    result = client.put("/api/keys", json={"name": uuid4().hex, "source": "forge"})
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_ingestion_idempotency_trace_redaction_and_restart(client):
    headers = credentials(client)
    later = make_event()
    first = make_event(correlation=later["correlation"], stage="received",
                       ts=datetime.fromtimestamp(now() - 10, UTC).isoformat())
    assert client.post("/api/ingest", json=later, headers=headers).status_code == 201
    assert client.post("/api/ingest", json=later, headers=headers).status_code == 200
    assert client.post("/api/ingest", json={**later, "duration": 10}, headers=headers).status_code == 409
    assert client.post("/api/ingest", json=first, headers=headers).status_code == 201
    extra = make_event(raw_payload="sensitive-content")
    result = client.post("/api/ingest", json=extra, headers=headers)
    assert result.status_code == 422 and "sensitive-content" not in result.text
    result = client.get("/api/events", params={"correlation": later["correlation"]})
    assert [row["id"] for row in result.json()] == [first["id"], later["id"]]
    assert client.get("/api/quality").json()
    from pulse.store import engine
    engine.dispose()
    assert client.get("/api/events", params={"q": later["id"]}).json()[0]["id"] == later["id"]


def test_roles_scope_request_size_and_destination(client):
    assert client.put("/api/users", json={"name": "reader", "password": "read-only-test-password",
                                         "role": "viewer"}).status_code == 200
    admin_cookie = client.cookies.get("pulse_session")
    assert client.post("/api/login", json={"name": "reader", "password": "read-only-test-password"}).status_code == 200
    assert client.put("/api/interfaces", json={}).status_code == 403
    assert client.get("/api/metrics").status_code == 200
    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/metrics").status_code == 401
    client.cookies.set("pulse_session", admin_cookie)
    connector = dict(id="bad", name="Bad", source="A", destination="B", kind="http",
                     endpoint="http://169.254.169.254/latest", enabled=True)
    assert client.put("/api/interfaces", json=connector).status_code == 422
    assert client.put("/api/interfaces", json=connector, headers={"Origin": "https://untrusted.example"}).status_code == 403
    assert client.post("/api/ingest", content=b"x"*32769).status_code == 413
    assert client.post("/api/ingest", json=make_event(source="other"), headers=credentials(client)).status_code == 403


def test_outage_alert_recovery_incident_and_durable_retry(client):
    from time import sleep
    headers = credentials(client)
    assert client.put("/api/simulation", json={"scenario": "outage", "rate": 1}).status_code == 200
    assert client.get("/api/interfaces").json()[-1]["state"] == "unavailable"
    active = [alert for alert in client.get("/api/alerts").json() if alert["resolved"] is None]
    assert len(active) == 1
    alert = active[0]["id"]
    assert client.post(f"/api/alerts/{alert}/ack").status_code == 200
    assert client.post(f"/api/alerts/{alert}/ack").status_code == 409
    incident = client.post("/api/incidents", json={"title": "Demo outage", "interface": "demo",
                           "severity": "high", "engineer": "admin", "alert": alert}).json()["id"]
    sleep(1.2)
    assert len([item for item in client.get("/api/alerts").json() if item["resolved"] is None]) == 1
    failed = client.get("/api/events?status=failure&origin=simulator").json()[0]["id"]
    assert client.post(f"/api/events/{failed}/retry").status_code == 409
    assert client.post(f"/api/events/{failed}/review").status_code == 200
    assert client.post(f"/api/events/{failed}/retry").status_code == 200
    assert client.post(f"/api/events/{failed}/retry").status_code == 200
    real = make_event(status="failure", failure="transport")
    assert client.post("/api/ingest", json=real, headers=headers).status_code == 201
    assert client.post(f"/api/events/{real['id']}/review").status_code == 200
    assert client.post(f"/api/events/{real['id']}/retry").status_code == 409
    assert client.put("/api/simulation", json={"scenario": "outage", "enabled": False}).status_code == 200
    with db(True) as c:
        evaluate(c)
    assert next(item for item in client.get("/api/alerts").json() if item["id"] == alert)["resolved"] is None
    assert client.put("/api/simulation", json={"scenario": "recovery", "rate": 1}).status_code == 200
    assert next(item for item in client.get("/api/alerts").json() if item["id"] == alert)["cause"] == "recovered"
    with db(True) as c:
        run(c, "UPDATE retries SET due=0 WHERE event=?", failed)
        process_retries(c)
        process_retries(c)
    trace = client.get("/api/events", params={"correlation": failed}).json()
    assert [row["status"] for row in trace] == ["failure", "success"]
    assert trace[0]["retry_outcome"] == "success"
    update = {"state": "resolved", "note": "Verified recovery", "summary": "Delivery restored", "root": "network"}
    assert client.patch(f"/api/incidents/{incident}", json=update).status_code == 200
    assert len(client.get(f"/api/incidents/{incident}/timeline").json()) == 2


def test_metrics_and_retention(client):
    header = credentials(client)
    timestamp = now() - 1000
    for duration, status in [(10,"success"), (20,"failure"), (30,"pending")]:
        item = make_event(ts=datetime.fromtimestamp(timestamp, UTC).isoformat(), duration=duration,
                          status=status, failure="transport" if status == "failure" else None)
        assert client.post("/api/ingest", json=item, headers=header).status_code == 201
    params = {"start": timestamp-1, "end": timestamp+1, "origin": "connector"}
    result = client.get("/api/metrics", params=params).json()
    assert (result["total"],result["pending"],result["error_rate"],result["median"],result["p95"]) == (3,1,50,20,29)
    assert result["p99"] is None
    assert all(row["availability"] is None for row in result["availability"])
    assert "category,total" in client.get("/api/report?format=csv").text
    assert csv_safe("  =1+1") == "'  =1+1"
    with db(True) as c:
        run(c, "UPDATE events SET ingested=0 WHERE id=?", item["id"])
        cleanup(c)
    assert client.get("/api/events", params={"q":item["id"]}).json() == []


def endpoint(kind, port, title="TEST"):
    return {"id": "fixture", "kind": kind, "endpoint": f"{kind}://127.0.0.1:{port}",
            "timeout": .4, "ae_title": title}


@pytest.mark.parametrize("url", ["http://127.0.0.1@example.com","http://127.0.0.1/%2e",
                                  "http://127.0.0.1/?q=secret","http://example.com", "file://127.0.0.1"])
def test_destination_policy(url):
    with pytest.raises(ValueError):
        validate_endpoint("http", url)


def test_live_tcp_and_mllp():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert asyncio.run(probe(endpoint("tcp", port)))[0] == "healthy"
        server.accept()[0].close()

        def respond():
            connection, _ = server.accept()
            with connection:
                payload = connection.recv(4096)
                control = payload.split(b"\r")[0].split(b"|")[9]
                connection.sendall(b"\x0bMSA|AA|" + control + b"\r\x1c\r")

        thread = Thread(target=respond, daemon=True)
        thread.start()
        assert asyncio.run(probe(endpoint("mllp", port)))[0] == "healthy"
        thread.join(2)
        assert asyncio.run(probe(endpoint("mllp", port)))[1] == "Connection timed out"
    assert asyncio.run(probe(endpoint("tcp", port)))[0] == "unavailable"


def test_live_dicom_echo():
    ae = AE(ae_title="TEST")
    ae.add_supported_context(Verification)
    server = ae.start_server(("127.0.0.1", 0), block=False)
    try:
        assert asyncio.run(probe(endpoint("dicom", server.server_address[1]))) == ("healthy", None)
    finally:
        server.shutdown()


def test_forge_mapping_keeps_only_operational_metadata():
    records = [{"id": 1, "received": datetime.now(UTC).isoformat(), "kind": "ADT^A08",
                "status": "transformed", "duration": 12, "control": "sensitive-control",
                "error": "sensitive-diagnostics", "source": "sensitive-facility"}]
    events = list(forge_events(records, "http://127.0.0.1:8000/api/stats"))
    assert len(events) == 1
    assert events[0].id.startswith("forge-")
    assert events[0].source == "FHIRForge"
    assert events[0].ack is None
    assert "sensitive" not in events[0].model_dump_json()
