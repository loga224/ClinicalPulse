# HTTP API

Use the [local OpenAPI console](http://127.0.0.1:8771/docs). Typical paths are under `/api`. First-party browser actions use the HTTP-only session; machine ingestion uses a scoped bearer credential. Writes are capped at 32 KiB.

| Route | Function | Access |
|---|---|---|
| POST login, POST logout, GET me | Session lifecycle | Login or session |
| GET interfaces, GET connectors | Registry and latest documented connector snapshots | Viewer |
| PUT interfaces | Configure interface and transport | Administrator |
| POST ingest | Record one normalized event | Machine |
| GET events | Search, filter and chronologically trace correlation | Viewer |
| POST events/{id}/review, POST events/{id}/retry | Review and eligible synthetic retry | Engineer |
| GET metrics, GET report, GET quality | Analytics, CSV/JSON reports, validation counts | Viewer |
| GET stream | SSE revision notifications | Viewer |
| GET alerts, GET rules, GET incidents | Operational history | Viewer |
| PUT rules, POST alerts/{id}/{action}, POST incidents, PATCH incidents/{id} | Operational changes | Engineer |
| GET simulation, PUT simulation | Read status or change scenario | Viewer / engineer |
| GET/PUT users, GET/PUT keys, DELETE keys/{name}, GET audit | Administration | Administrator |

The authenticated Prometheus exposition is available at `/metrics`; `/health` is a minimal local readiness check. The included Postman collection requires private local values for the admin password and machine token.
