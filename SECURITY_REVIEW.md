# Same-agent engineering security review

## v1.1.0 findings

- Before the fix, the Windows bootstrap password file inherited read or modify access for broad local groups. Startup now removes those entries, and a new file receives an owner-only ACL before writing any secret. Verified the migrated file and a fresh installation with `icacls`. Git ignores the runtime file.
- Added local administrator recovery with a hidden input prompt. Reset revokes administrator sessions and records an audit event. Login rechecks the password version inside the session-issuance transaction to prevent a concurrent reset from issuing a session based on the former password.
- A connector endpoint edit could redirect its process-supplied credential to another allowed host or port. Credentials now require an exact operator-authorized URL, independently of the connection allowlist and no-redirect policy.
- Machine ingestion rechecks credential revocation under the event-write transaction. Regression tests cover revocation, concurrent intake, session expiration, viewer restrictions, and authenticated Prometheus access.
- The audit endpoint is administrator-only. The application appends audit records on supported operations and retains them for the configured period; it has no update or delete endpoint for audit rows. Filesystem writers with access to SQLite can still alter it. Use dedicated private runtime storage when sharing a workstation.
- The ImageFlow modality allowlist rejected `CLINICALPULSE` as expected. No source security settings were changed.

## Baseline controls

ClinicalPulse assumes a trusted Windows operator and synthetic data. The application binds to loopback. Outbound probes restrict destinations to loopback or explicitly configured IP literals, disallow credentials in URLs, reject redirects and ignore proxy environment settings. HTTPS probes retain certificate verification.

Sessions are hashed in storage, expire after eight hours, and are revoked on logout or password/role changes. Passwords use salted scrypt. Admin-only connector controls, engineer-only writes, read-only viewers, source-scoped machine credentials, request-size checks, browser write-origin checks and rate limits are enforced server-side.

Raw clinical data is excluded from the normalized schema. Validation responses omit supplied values, unknown field names are redacted, and the FHIRForge adapter discards source error text and clinical identifier fields. CSV rendering protects spreadsheet formula prefixes. Source credentials remain in the launch environment or ignored runtime files.

npm audit and pip-audit reported zero known dependency findings for the pinned build. The credential scan disposition is recorded in final acceptance. This engineering review was performed by the implementing agent. It is not an independent audit.
