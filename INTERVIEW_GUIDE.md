# Interview guide

Run the [outage-to-recovery walkthrough](docs/DEMO.md). Show the app's source filter, alert acknowledgment, correlation ID, resolution timeline and CSV export. Explain why HTTP reachability, FHIR CapabilityStatement verification and DICOM association test different layers of the exchange.

Show an exact duplicate and a new retry ID with the same correlation. Explain how WAL, unique event IDs, atomic revision writes and SSE reconnect handling preserve the console's view.

## Resume bullets

- Built a Windows-local FastAPI and React healthcare integration console with SQLite WAL storage, persisted SSE revisions, and correlated HL7, FHIR, DICOM, API, and claim event metadata.
- Verified authenticated FHIRCore capability discovery, FHIRForge operational statistics, and HealthShield readiness against running portfolio applications.
- Implemented deterministic alert deduplication and recovery, incident timelines, and a durable, review-gated synthetic retry workflow.
