# Final acceptance

**Current release — v1.1.1.** The v1.1.0 review score applies to the corrected release. After publishing v1.1.0, a second Windows startup exposed an ACL rewrite failure on an already protected file. The patch release fixes that startup regression while preserving the original tags and history.

## v1.1.0 focused review

**Verdict — accepted as a Windows-local synthetic-data portfolio MVP.** A detached installation verified backend and Chromium suites, TypeScript and the production build. Dependency and credential scans passed. The isolated benchmark confirmed eight-client ingestion, persisted alerts and SSE revisions, and process restart recovery.

| Rubric | Available | v1.1.0 |
|---|---:|---:|
| Operational console and persisted workflows | 30 | 28 |
| Genuine interoperability and connector scope | 20 | 18 |
| Security and data handling | 20 | 18 |
| Tests, reproducibility and performance | 20 | 18 |
| Documentation and release verification | 10 | 9 |
| Total | 100 | 91 |

The increase from 85 reflects authenticated live verification of the optional connectors, credential and monitoring fixes, and targeted regression coverage. Deductions reflect availability-only adapters, the denied ImageFlow association, single-workstation storage and audit limitations, and remaining scope boundaries. See the connector guide for the evidence and exact scope.

## v1.0.0 baseline

**Verdict — accepted as a Windows-local synthetic-data portfolio MVP.** A fresh detached checkout installed with the pinned Python dependencies and npm lockfile, built with TypeScript and Vite, and passed 12 Python tests and three Chromium tests. Dependency checks, npm audit, pip-audit and the tracked-file credential scan passed.

Live verification confirmed FHIRForge statistics and an accepted synthetic MLLP probe, authenticated FHIRCore R4 metadata, HealthShield readiness and C-ECHO on a separately authorized local Orthanc instance. The existing ImageFlow listener rejected the association. GulfConnect, ClaimBridge and PatientResolve are documented endpoints without live workflow verification.

| Rubric | Points available | Candidate points |
|---|---:|---:|
| Operational console and persisted workflows | 30 | 27 |
| Genuine interoperability and connector scope | 20 | 16 |
| Security and data handling | 20 | 17 |
| Tests, reproducibility and performance | 20 | 17 |
| Documentation and release verification | 10 | 8 |
| Total | 100 | 85 |

Deductions reflect limited source-specific adapters, summarized queue semantics, single-process deployment, and the gaps listed in the limitations and connector guide.
