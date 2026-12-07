import asyncio
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest

from pulse.models import Interface
from pulse.monitor import probe, set_interface
from pulse.operations import evaluate, metrics
from pulse import security
from pulse.store import db, now, rows, run
from test_operations import client, make_event


def test_stale_before_first_check_and_recovery(client):
    identifier = uuid4().hex
    with db(True) as c:
        set_interface(c, Interface(id=identifier, name="Stale fixture", kind="http",
                      endpoint="http://127.0.0.1:1", source="fixture", destination="fixture", enabled=True), "test")
        run(c, "INSERT INTO rules VALUES(?,?,'stale','warning',5,30,1,1,0,1)", identifier, identifier)
        run(c, "UPDATE interfaces SET monitor_since=? WHERE id=?", now()-10, identifier)
        evaluate(c)
        evaluate(c)
        found = rows(c, "SELECT * FROM alerts WHERE rule=?", identifier)
        assert len(found) == 1 and found[0]["resolved"] is None
        run(c, "UPDATE interfaces SET checked=? WHERE id=?", now(), identifier)
        evaluate(c)
        assert rows(c, "SELECT * FROM alerts WHERE rule=?", identifier)[0]["cause"] == "recovered"


def test_connector_credentials_are_pinned(monkeypatch):
    monkeypatch.setenv("PULSE_CONNECTOR_FHIRCORE_TOKEN", "synthetic-only-probe-token")
    class NeverConnect:
        def __init__(self, **kwargs):
            pytest.fail("probe attempted to connect using credentials at a different endpoint")
    monkeypatch.setattr("pulse.monitor.httpx.AsyncClient", NeverConnect)
    result = asyncio.run(probe({"id": "fhircore", "kind": "fhir", "timeout": 1,
                                "endpoint": "http://127.0.0.1:9999/fhir/metadata"}))
    assert result == ("degraded", "Connector credentials are not authorized for this endpoint")


def test_loopback_http_redirect_is_not_followed():
    paths = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/unexpected")
            self.end_headers()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        item = {"id":"test", "kind":"http", "timeout":2,
                "endpoint":f"http://127.0.0.1:{server.server_port}/health"}
        assert asyncio.run(probe(item)) == ("degraded", "HTTP 302")
        assert paths == ["/health"]
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_private_password_file(tmp_path, monkeypatch):
    path = tmp_path / "bootstrap.txt"
    path.touch()
    monkeypatch.setattr(security, "PASSWORD_FILE", path)
    security.protect_password_file()
    security.protect_password_file()
    if os.name == "nt":
        acl = subprocess.check_output(["icacls", str(path)], text=True)
        for broad_group in ("Authenticated Users", "BUILTIN\\Users", "Everyone", "(I)"):
            assert broad_group not in acl
    else:
        assert path.stat().st_mode & 0o777 == 0o600


def test_session_expiry_rotation_and_protected_metrics(client):
    account = {"name":"reviewer-security", "role":"viewer", "password":"temporary synthetic secret"}
    assert client.put("/api/users", json=account).status_code == 200
    admin = client.cookies.get(security.COOKIE)
    assert client.post("/api/login", json=account | {"role": None}).status_code == 422
    assert client.post("/api/login", json={k: account[k] for k in ("name","password")}).status_code == 200
    viewer = client.cookies.get(security.COOKIE)
    assert client.get("/metrics").status_code == 200
    assert client.get("/api/audit").status_code == 403
    assert client.put("/api/simulation", json={"scenario":"normal"}).status_code == 403
    assert client.put("/api/keys", json={"name":"test","source":"forge"}).status_code == 403
    client.cookies.set(security.COOKIE, admin, domain="testserver.local")
    assert client.put("/api/users", json=account | {"password":"new synthetic test secret"}).status_code == 200
    client.cookies.set(security.COOKIE, viewer, domain="testserver.local")
    assert client.get("/metrics").status_code == 401
    assert client.post("/api/login", json={"name":account["name"],"password":"new synthetic test secret"}).status_code == 200
    with db(True) as c:
        run(c, "UPDATE sessions SET expires=? WHERE token=?", now()-1, security.digest(client.cookies.get(security.COOKIE)))
    assert client.get("/metrics").status_code == 401
    client.cookies.set(security.COOKIE, admin, domain="testserver.local")
    assert any(entry["target"] == account["name"] for entry in client.get("/api/audit").json())


def test_offline_reset_revokes_bootstrap_sessions(client, tmp_path, monkeypatch):
    bootstrap = tmp_path / "admin-password.txt"
    bootstrap.write_text("synthetic old bootstrap fixture", encoding="utf-8")
    monkeypatch.setattr(security, "PASSWORD_FILE", bootstrap)
    original = "test-only-operational-password"
    replacement = "synthetic reset regression password"
    try:
        security.reset_admin(replacement)
        assert not bootstrap.exists()
        assert client.get("/api/me").status_code == 401
        assert client.post("/api/login", json={"name":"admin","password":original}).status_code == 401
        assert client.post("/api/login", json={"name":"admin","password":replacement}).status_code == 200
        assert any(row["action"] == "reset administrator password" and row["actor"] == "local operator"
                   for row in client.get("/api/audit").json()[:3])
    finally:
        security.reset_admin(original)


def test_concurrent_ingest_alert_and_revocation(client):
    key = uuid4().hex
    identifier = uuid4().hex
    with db(True) as c:
        set_interface(c, Interface(id=identifier, name="Concurrent fixture", kind="http",
                      endpoint="http://127.0.0.1:1", source="fixture", destination="fixture", enabled=True), "test")
        run(c, "INSERT INTO rules VALUES(?,?,'failure_rate','warning',50,30,1,1,0,1)", identifier, identifier)
    token = client.put("/api/keys", json={"name":key,"source":"forge"}).json()["token"]
    headers = {"Authorization":"Bearer " + token}
    payloads = [make_event(interface=identifier,status="failure",failure="transport") for _ in range(16)]
    def submit(payload):
        result = client.post("/api/ingest", headers=headers, json=payload)
        with db(True) as c:
            evaluate(c)
        return result.status_code
    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(submit, payloads + payloads))
    assert codes.count(201) == codes.count(200) == 16
    with db() as c:
        assert len(rows(c, "SELECT id FROM alerts WHERE rule=? AND resolved IS NULL", identifier)) == 1
    assert client.delete("/api/keys/" + key).status_code == 200
    assert client.post("/api/ingest", headers=headers, json=payloads[0]).status_code == 401


def test_availability_and_incident_duration_denominators(client):
    interface = uuid4().hex
    ts = now()-3600
    with db(True) as c:
        set_interface(c, Interface(id=interface, name="Duration fixture", kind="http",
                      endpoint="http://127.0.0.1:1", source="fixture", destination="fixture"), "test")
        for state in ("healthy", "degraded", "unavailable"):
            run(c, "INSERT INTO checks(interface,ts,state,duration) VALUES(?,?,?,?)", interface, ts, state, 10)
        for detected, resolved in [(ts-55, ts-10), (ts-35, ts-20), (None, None)]:
            run(c, """INSERT INTO incidents(title,interface,severity,engineer,state,opened,onset,detected,resolved)
                      VALUES(?,?,'high','test','monitoring',?,?,?,?)""", interface, interface, ts-60, ts-60, detected, resolved)
        data = metrics(c, ts-61, ts+1, "connector")
    sample = next(item for item in data["availability"] if item["id"] == interface)
    assert sample["samples"] == 3 and sample["availability"] == pytest.approx(100/3)
    assert data["incident_durations"] == {"resolution_samples":2, "detection_samples":2, "mttr":45, "mttd":15}
