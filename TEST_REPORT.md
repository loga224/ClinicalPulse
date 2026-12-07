# Verification report

## v1.1.1 restart gate

The password-file ACL regression test now applies the protection twice. The release gate also stops and relaunches the Windows service with the same SQLite database and protected password file, then runs the Chromium workflows against the restarted service.

## v1.1.0

- Added eight backend regression tests for first-check stale and recovery behavior, exact credential endpoint binding, real HTTP redirect rejection, owner-only password ACL, session expiration and rotation, offline administrator reset, eight-thread ingestion and alert deduplication, and availability and incident denominator calculations.
- Added a Chromium test taking the browser offline, committing a scoped event through an independent API client, then verifying that the reconnect refresh includes the persisted event. The existing outage test now selects the synthetic transport failure explicitly when genuine connector activity is also present.
- Reviewed existing tests for event idempotency, out-of-order correlation, metric samples, bounded inspection, safe simulation retry, retention and access controls. The isolated benchmark exercised process restart and recovered all ingested records.
- Optional HTTP connector verification used one live application at a time, disposable databases and authorized local credentials. The unchanged ImageFlow server recorded the calling-AE rejection.

## v1.0.0 baseline

- Pytest covers intake, duplicate conflict, out-of-order trace, validation redaction, role boundaries, request limits, origin policy, timeout, TCP/MLLP and DICOM verification, outage/recovery, alert deduplication, incidents, retry eligibility and duplicate approvals, metrics, retention, and export sanitization.
- Playwright covers login, live dashboard refresh, interface health, synthetic outage, alert acknowledgment, incident creation and resolution, failed-event trace, recovery, CSV export, and 800 px and 390 px layouts.
- In-process API tests use FastAPI TestClient. Transport tests use real loopback sockets and a pynetdicom SCP fixture. The application-level connector checks used separate FHIRForge, FHIRCore and HealthShield processes from their existing local projects.
- FHIRForge returned MLLP ACK AA for a synthetic ADT A08 following correction of the probe message. Authenticated FHIRCore returned an R4 CapabilityStatement. HealthShield returned documented readiness. A separate Orthanc instance authorized the ClinicalPulse calling AE and returned a successful C-ECHO. The existing ImageFlow listener denied the association.
- Production TypeScript and Vite checks compile the shipping build. See final acceptance for the fresh-checkout results.
