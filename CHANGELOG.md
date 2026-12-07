# Changelog

## v1.1.1

- Fixed Windows startup after a successful earlier launch. An already owner-only bootstrap password ACL is now accepted without rewriting it. Applying a changed ACL uses the file access-rule API.

## v1.1.0

- Verified live GulfConnect, ClaimBridge and PatientResolve endpoints using isolated synthetic instances. Identified the ImageFlow association policy from its active configuration and server log.
- Restricted bootstrap password-file permissions, added a local password recovery command and pinned connector credentials to exact endpoints.
- Fixed first-check staleness, explicit offline/reconnect handling, and registry reconfiguration accepting an older probe generation.
- Added regression coverage for outages, reconnects, access controls, credential revocation, concurrency and metric denominators.

## v1.0.0

- Added the interface registry, connector snapshots, normalized event intake and correlated investigation.
- Added the live dashboard, operational reports, deterministic alerts, incident timelines and durable synthetic retries.
- Added role-scoped sessions and machine credentials, Windows launch scripts, automated tests and a disposable benchmark.
