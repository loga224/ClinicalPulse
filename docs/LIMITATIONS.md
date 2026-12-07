# Limitations

- The HTTP connectors verify the scopes listed in the connector guide. Source applications must publish normalized metadata for transaction-level histories. Existing project replay APIs are intentionally left disconnected.
- C-ECHO verifies a permitted association and a successful Verification response. Imaging delivery records describe publisher-reported or synthetic C-STORE outcomes. The existing ImageFlow configuration rejected the default calling AE.
- Synthetic retry execution happens inside the simulator. Retry approval and attempts are durable; no external patient, claim, imaging or FHIR messages are replayed.
- The console shows up to 200 recent matching events and report exports contain up to 500 groups. SQLite provides bounded event retention, not archival or multi-worker coordination.
- The queue chart counts pending observations per bucket. It does not infer a source application's live queue depth from sparse metadata. Source counter snapshots remain distinct.
- Sessions and process rate limits are for a single loopback deployment. The local SQLite audit trail has no tamper-evident seal and depends on OS protection of the database and its runtime directory. Browser and network checks were performed on the local Windows workstation. No regulatory certification is claimed.
