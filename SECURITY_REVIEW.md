# Same-agent engineering security review

ClinicalPulse assumes a trusted Windows operator and synthetic data. The application binds to loopback. Outbound probes restrict destinations to loopback or explicitly configured IP literals, disallow credentials in URLs, reject redirects and ignore proxy environment settings. HTTPS probes retain certificate verification.

Sessions are hashed in storage, expire after eight hours, and are revoked on logout or password/role changes. Passwords use salted scrypt. Admin-only connector controls, engineer-only writes, read-only viewers, source-scoped machine credentials, request-size checks, browser write-origin checks and rate limits are enforced server-side.

Raw clinical data is excluded from the normalized schema. Validation responses omit supplied values, unknown field names are redacted, and the FHIRForge adapter discards source error text and clinical identifier fields. CSV rendering protects spreadsheet formula prefixes. Source credentials remain in the launch environment or ignored runtime files.

npm audit and pip-audit reported zero known dependency findings for the pinned build. The credential scan disposition is recorded in final acceptance. This engineering review was performed by the implementing agent. It is not an independent audit.
