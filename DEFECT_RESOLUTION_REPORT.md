# Defect resolution

## v1.1.0

| Reproduced condition | Correction and verification |
|---|---|
| Windows bootstrap password inherited access for broad local groups. | Restrict the password file to the launch identity before writing a new secret. Verified fresh and upgraded ACLs, Git exclusion and reset behavior. |
| Changing the FHIRCore connector URL still prepared its stored credentials for the changed destination. | Require an exact URL pin for credentials. The regression fails if the HTTP client is created for the unauthorized destination. |
| A connector without a first check could never become stale, and restarting discarded the current check timestamp. | Use persisted configuration and observation timestamps for stale age. Verified deduplication and recovery after a new check. |
| Chromium could show “Live updates” while offline if the existing EventSource had not yet failed. | Close the stream on the browser offline event and reconnect on the online event. Verified the dashboard refresh includes an observation written while offline. |
| ImageFlow rejected the default caller with a generic transport message. | Report peer rejection separately. The unchanged Orthanc log identifies the missing calling AE allowlist entry. |

## v1.0.0

| Defect and reproduction | Resolution and regression |
|---|---|
| A minimal MLLP response with MSA as the first segment appeared degraded because the start byte was treated as segment text. | Validate and remove MLLP framing before parsing. The real TCP fixture exercises accepted, timed out and disconnected transport. |
| FHIRForge returned AE to the first ADT A08 probe. Its documented message profile requires EVN and PV1. | Added the synthetic outpatient visit segment and verified ACK AA against the running application. |
| Validation errors for unrecognized keys could echo the submitted property name. | Report a fixed unknown-field label and retain only bounded error types. Intake tests verify that rejected payload values never appear in the response. |
| Browser automation initially failed to identify a select field and tablet/mobile runs completed separately. | Switched select interactions to the accessible combobox role. The full outage and responsive suite subsequently passed. |
| Stopping the simulator during an outage could resolve an availability alert when the state became unknown. Separate analytics queries also needed a consistent read snapshot during concurrent retention. | Availability recovery now requires a healthy observation; the incident workflow test includes stopping mid-outage. Reads use an explicit SQLite transaction for a consistent snapshot. |
| Windows kept the pytest SQLite file locked after tests, and initial benchmark memory was attributed to the venv launcher. | Dispose pooled connections during suite teardown and measure the Uvicorn worker PID. Full tests and the complete benchmark were rerun. |
