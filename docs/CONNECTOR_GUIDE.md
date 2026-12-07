# Connector guide

Configure optional connectors under **Interfaces** as an administrator. Each target stays disabled until explicitly enabled. Keep hostnames to literal IPs or localhost. A non-loopback destination needs its exact IP in `PULSE_APPROVED_IPS`, which is set by the process operator. Referrals and redirects are never followed. Plain TCP and MLLP require explicit port numbers. Treat MLLP probes as synthetic writes.

| Project | Confirmed contract | Verification scope |
|---|---|---|
| FHIRForge | GET /api/stats | Running project verified. ClinicalPulse collects allowlisted transform, failure, delivery, pending and average-time aggregates. The latest bounded message list contributes transformation event metadata. Raw detail, source diagnostics and delivery retry history are excluded. The separate MLLP test observed a matching AA. |
| FHIRCore | Authenticated GET /fhir/metadata | Running project verified with its local client role and R4 CapabilityStatement. Probe latency and health are observed. Transaction, validation and authorization events require a publisher. |
| HealthShield | GET /health | Running gateway route verified. Gateway readiness alone does not establish Keycloak or upstream FHIR availability. Authorization and rate-limit events require a publisher. |
| GulfConnect | GET /api/health | Live readiness HTTP 200. The protected dashboard returned 401 anonymously and 200 with a generated synthetic auditor token. ClinicalPulse polls readiness. |
| ClaimBridge | GET /api/dashboard | Live probe HTTP 200 with a generated synthetic auditor bearer token; the same route returned 401 anonymously. This verifies authenticated dashboard access. No claim feed or source replay adapter. |
| PatientResolve | GET /fhir/metadata | Live R4 4.0.1 CapabilityStatement. A separate authenticated overview check returned 200 with its authorized synthetic administrator, compared with 401 anonymously. ClinicalPulse polls public discovery. |
| ImageFlow / Orthanc | DICOM Verification | Active listener on port 4242 requires called AE `IMAGEFLOW_PACS`. The Orthanc log confirms rejection of calling AE `CLINICALPULSE` from 127.0.0.1 because it is absent from the modality allowlist. The existing allowlist authorizes the local `IFSIM_CT`, `IFSIM_MR` and `IFSIM_DX` simulator AEs. Called AE and modality-host checks remain enabled, and unrestricted C-ECHO remains disabled. The separate authorized DICOM fixture is independent of ImageFlow. |

The generic simulator covers unavailable protocol activity and labels it **Synthetic**. Fixture or simulator observations never establish a portfolio connector's health.

Set `PULSE_CONNECTOR_FHIRCORE_USER` and `PULSE_CONNECTOR_FHIRCORE_PASSWORD` in the launch environment for HTTP Basic. The same uppercase connector ID convention supports `_TOKEN` for a bearer credential, including `PULSE_CONNECTOR_CLAIMBRIDGE_TOKEN`. Credentials are pinned to the catalog URL. An operator can set `PULSE_CONNECTOR_<ID>_ENDPOINT` to authorize an alternate exact URL or an authenticated custom connector. The credential pin and outbound allowlist are both enforced. Use test-only services and verified local authorization.

For the v1.1.0 review, GulfConnect, ClaimBridge, and PatientResolve ran one at a time with disposable synthetic databases. Authentication used their documented login routes and credentials produced by the applications' own setup. Connectivity checks did not submit clinical transactions. FHIRForge's recent transformation history is the genuine transaction-level feed among these checks. Other transaction observations arrive through scoped intake or the separately labeled simulator.
