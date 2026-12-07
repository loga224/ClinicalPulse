# Connector guide

Configure optional connectors under **Interfaces** as an administrator. Each target stays disabled until explicitly enabled. Keep hostnames to literal IPs or localhost. A non-loopback destination needs its exact IP in `PULSE_APPROVED_IPS`, which is set by the process operator. Referrals and redirects are never followed. Plain TCP and MLLP require explicit port numbers. Treat MLLP probes as synthetic writes.

| Project | Confirmed contract | Verification scope |
|---|---|---|
| FHIRForge | GET /api/stats | Running project verified. ClinicalPulse collects allowlisted transform, failure, delivery, pending and average-time aggregates. The latest bounded message list contributes transformation event metadata. Raw detail, source diagnostics and delivery retry history are excluded. The separate MLLP test observed a matching AA. |
| FHIRCore | Authenticated GET /fhir/metadata | Running project verified with its local client role and R4 CapabilityStatement. Probe latency and health are observed. Transaction, validation and authorization events require a publisher. |
| HealthShield | GET /health | Running gateway route verified. Gateway readiness alone does not establish Keycloak or upstream FHIR availability. Authorization and rate-limit events require a publisher. |
| GulfConnect | GET /api/health | Documented route; live workflow unverified. |
| ClaimBridge | GET /api/dashboard | Authenticated route; live workflow unverified. No source replay adapter. |
| PatientResolve | GET /fhir/metadata | Documented capability discovery route; live workflow unverified. |
| ImageFlow / Orthanc | DICOM Verification | Existing local association failed with the ClinicalPulse calling AE. A separately configured local Orthanc process and a loopback pynetdicom fixture both accepted C-ECHO. C-STORE reporting is synthetic or publisher-supplied metadata. |

The generic simulator covers unavailable protocol activity and labels it **Synthetic**. Fixture or simulator observations never establish a portfolio connector's health.

Set `PULSE_CONNECTOR_FHIRCORE_USER` and `PULSE_CONNECTOR_FHIRCORE_PASSWORD` in the launch environment for HTTP Basic. The same uppercase connector ID convention supports `_TOKEN` for a bearer credential. Supply credentials only for the intended service. Use test-only services and verified local authorization.
