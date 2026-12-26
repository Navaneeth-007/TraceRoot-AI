# Architecture and threat model

The React and TypeScript dashboard uses a same-origin /api proxy. FastAPI sends a
fixed synthetic order to a separate FastAPI target over the internal network.
The fixture runs a parameterized insert against PostgreSQL and rolls back on error.
After rollback it reads the actual columns. The investigator checks the result
against the fixture contract. SQLAlchemy stores the incident and its investigation
in one transaction, managed by Alembic. The fixture owns the demo schema. The
investigator reads and writes the public schema.

```mermaid
sequenceDiagram
    actor Dev
    participant Web
    participant API
    participant Orders
    participant DB as PostgreSQL
    Dev->>Web: Run demo
    Web->>API: POST /api/demo
    API->>Orders: POST /orders
    Orders->>DB: Insert order
    DB-->>Orders: 42703
    Orders->>DB: Inspect orders after rollback
    Orders-->>API: 500 with safe observations
    alt Contract mismatch verified
      API->>DB: Commit incident and investigation
      API-->>Web: 201 with cited evidence
    else Unexpected result
      API-->>Web: 409 or 502 without a finding
    end
```

The week-one run is synchronous. Each deliberate replay is a new observation.
Only completed investigations are stored. The dashboard can reconstruct a run from
its incident ID. A future workflow will persist intermediate states from detection
through evidence collection, analysis, reproduction, validation and approval.

| Risk | Current control | Residual exposure |
| --- | --- | --- |
| Target selection or arbitrary code | Fixed service URL from operator configuration and fixed payload, no shell or user-supplied URL | Only run trusted fixtures |
| Secrets or malicious error text | Allowlisted error fields, bounded column vocabulary, no SQL parameters or traceback in API records | The database operator can still see database logs |
| Corruption | Rolled-back failures, separate fixture schema, immutable app records | Shared local database role. Split credentials before connecting real services |
| Unauthorized use | Loopback host ports, database on internal network, no repository credentials | No authentication or tenant isolation. Keep local |
| Misdiagnosis | Require HTTP status, SQLSTATE, expected relation and observed column mismatch | A compromised fixture can lie. No production confidence claim |
| Automated changes | Read-only investigation API apart from synthetic replay and evidence persistence | Patching and external actions remain disabled |

## Release workflow

The week-one description above documents the starting point. The API now admits three probes, stores intermediate proof and review events, and delegates all remote writes to a separate operator process.

```mermaid
flowchart TD
    S["Dashboard or signal"] --> R["Fixed FastAPI replay"]
    R --> D{"Exact failure contract?"}
    D -->|No| X["Stop without a finding"]
    D -->|Yes| E["Evidence and ranked causes"]
    E --> C["Reproduce in isolation"]
    C --> V{"Candidate passes controls?"}
    V -->|No| B["Block repair"]
    V -->|Yes| P["Diff and source fingerprints"]
    P --> H{"Local review"}
    H -->|Reject| J["Record rejection"]
    H -->|Approve| G["Check pinned GitHub sources"]
    G --> A{"Explicit operator confirmation?"}
    A -->|Yes| PR["New branch and draft PR"]
    A -->|No| O["Read-only preview"]
```

**Evidence graph.** HTTP replay is the shared observation. Each other edge matches the source vocabulary of exactly one failure signature. Strict validation of values happens before ranking. Four links indicate contract coverage. They do not estimate the probability of a cause. Checking a different hypothesis in the UI filters its supporting observations without changing the leading diagnosis.

**Proof.** The schema control derives a temporary orders table from the versioned fixture, uses the original parameterized insert, catches the expected database error inside a savepoint, then applies the tested change to the temporary relation. Its connection closes without committing. PGlite independently runs both directions of the actual Alembic candidate. The fixture migration environment only renders offline SQL. The application migrations in apps/api remain separate. Dependency and configuration controls use fresh in-memory settings and real Pydantic validation. No arbitrary code from a request, CLI response or remote checkout is run.

**Persistence.** A single transaction commits the original incident, investigation and first event. Later events use a compound incident and sequence key. Conflicting inserts roll back. Each checksum includes the preceding checksum, starting with the incident ID, service, title, finding and evidence. The reader recomputes the chain and refuses inconsistent records. Original records predating revision 0002 have no initial event. A database administrator can rewrite the chain or truncate its tail. External anchoring and authenticated identities would be required for adversarial audit use.

**Authority.** The web service has no GitHub or Codex credentials. Validation compares a proposed edit to a tested allowlist. A review records local intent. A separate terminal process compares relevant files at one GitHub revision and requires a fresh confirmation token bound to the base, repository, incident, event and edit. Only a new branch can be created. The operator must inspect partial failures. No deploy or merge operation is implemented.

**Residual risk.** The Compose stack shares a database role and trusts the installed fixture code. The loopback UI assumes one trusted operator. The fixture API is a controlled reproducer, not an externally facing service. Separate roles, authentication, stronger origin restrictions, quotas and independent audit storage would be prerequisites for a hosted service. The source ZIP is the runnable delivery option.
