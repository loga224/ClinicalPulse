# Normalized event schema

Send one JSON object to `POST /api/ingest`. The OpenAPI Event schema defines the exact allowed fields, enums and bounds. Include event ID, correlation ID, interface ID, source, destination, protocol, operation, stage, timezone-aware event timestamp, and result. Optional fields include duration in milliseconds, failure category, retry attempt number, ACK code, FHIR operation metadata, and synthetic imaging identifiers. Server-generated ingest time and persisted sequence are distinct from the event timestamp.

A repeated event ID with identical normalized metadata returns 200. Conflicting metadata returns 409. A legitimate retry uses a new ID, the original correlation ID and an incremented attempt. Correlation sorts by event timestamp and storage sequence. The machine credential fixes the allowed source and machine intake only targets registered connector interfaces.

Provide machine-generated synthetic identifiers and codes. The schema excludes raw HL7, FHIR resources, DICOM datasets, patient demographics and free-form diagnostics. The HL7 inspector reconstructs a bounded synthetic representation from metadata and masks the PID segment.
