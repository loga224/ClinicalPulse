# Architecture

ClinicalPulse runs as a single FastAPI process. It serves the compiled React application and uses SQLite in WAL mode through SQLAlchemy. Each event write and its change revision commit together. The browser treats a revision as an instruction to refresh its current view.

```mermaid
flowchart LR
    B[React operations console] <-->|Session API and SSE| A[FastAPI]
    M[Scoped metadata publisher] -->|Bearer credential| A
    A --> S[(SQLite WAL)]
    P[Bounded probe scheduler] -->|HTTP, TCP, MLLP, C-ECHO| C[Operator-approved destinations]
    P --> S
    E[Simulator, rule evaluator and retry worker] --> S
```

```mermaid
sequenceDiagram
    participant P as Metadata publisher
    participant A as ClinicalPulse
    participant D as Event store
    P->>A: Delivery metadata, ID B, correlation X
    A->>D: Commit B and change revision
    P->>A: Earlier receipt metadata, ID A, correlation X
    A->>D: Commit A and change revision
    P->>A: Duplicate ID B with identical metadata
    A-->>P: Existing event retained
    A->>D: Trace X by event timestamp and sequence
    D-->>A: A then B
```

```mermaid
stateDiagram-v2
    state Alert {
        [*] --> Active
        Active --> Acknowledged
        Active --> Resolved
        Acknowledged --> Resolved
    }
    state Incident {
        [*] --> Open
        Open --> Investigating
        Investigating --> Monitoring
        Monitoring --> Closed
    }
    Acknowledged --> Open: optional incident creation
```

Probe concurrency is limited to four. SQLite serializes writes with immediate transactions. The worker runs periodic retention and re-evaluates rules against committed observations. Synthetic retries persist with backoff and an atomic attempt-record update. A process restart reloads the simulation configuration and resets connector health to unknown until unchecked interfaces can be probed.
