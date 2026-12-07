import argparse
import time
from pathlib import Path

import httpx

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8771)
parser.add_argument("--orthanc-fixture", action="store_true")
args = parser.parse_args()

with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", timeout=10, trust_env=False) as client:
    password = Path("runtime/admin-password.txt").read_text().strip()
    client.post("/api/login", json={"name": "admin", "password": password}).raise_for_status()
    wanted = {"fhirforge", "healthshield", "imageflow", "fhircore"}
    required = wanted - {"imageflow"}
    fields = {"id", "name", "source", "destination", "description", "owner", "kind",
              "endpoint", "ae_title", "interval", "timeout", "enabled"}
    for item in client.get("/api/interfaces").raise_for_status().json():
        if item["id"] in wanted:
            config = {key: value for key, value in item.items() if key in fields}
            config.update(enabled=True, timeout=5, interval=60)
            client.put("/api/interfaces", json=config).raise_for_status()
    additions = [
        dict(id="forge-mllp", name="FHIRForge MLLP", kind="mllp", endpoint="mllp://127.0.0.1:2575"),
    ]
    if args.orthanc_fixture:
        additions.append(dict(id="orthanc-fixture", name="Orthanc C-ECHO fixture", kind="dicom",
                              endpoint="dicom://127.0.0.1:44242", ae_title="PULSE_FIXTURE"))
    for item in additions:
        wanted.add(item["id"])
        required.add(item["id"])
        client.put("/api/interfaces", json=dict(item, source="ClinicalPulse", destination=item["id"],
                                                enabled=True, interval=3600)).raise_for_status()
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        results = [item for item in client.get("/api/interfaces").raise_for_status().json() if item["id"] in wanted]
        if all(item["checked"] for item in results):
            break
        time.sleep(.5)
    for item in results:
        print(item["id"], item["kind"], item["state"], item["reason"] or "")
    if {item["id"] for item in results if item["state"] == "healthy"} < required or any(
        item["state"] != "healthy" for item in results if item["id"] in required
    ):
        raise SystemExit("A required connector did not pass")
