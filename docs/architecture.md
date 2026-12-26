# Architecture and threat model

## System overview

The dashboard offers two independent workflows. Built-in incident replay calls a fixed fixture and records validated observations. Repository inspection reads public SQL and returns a stateless finding. Both use isolated controls for repair validation.

```mermaid
flowchart TD
    Browser["React dashboard"] --> API["FastAPI"]
    API --> Fixture["Orders fixture"]
    Fixture --> DB["PostgreSQL"]
    API --> DB
    API --> Inspector["SQL inspector"]
    Inspector --> GitHub["Public GitHub files"]
    Inspector --> DB
```

In the hosted image, the fixture is bound to loopback and PostgreSQL uses a private Unix socket. In Compose, each component runs in its own container. The local operator CLI is a separate process with explicit approval for GitHub writes.

## Local incident replay

In the local Compose setup, the React and TypeScript dashboard uses a same-origin /api proxy. FastAPI sends a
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

Each replay is synchronous and creates a new observation only after a confirmed
failure. The API stores subsequent validation and review events separately. The
dashboard reconstructs each investigation from its incident ID.

| Risk | Current control | Residual exposure |
| --- | --- | --- |
| Target selection or arbitrary code | Fixed service URL from operator configuration and fixed payload, no shell or user-supplied URL | Only run trusted fixtures |
| Secrets or malicious error text | Allowlisted error fields, bounded column vocabulary, no SQL parameters or traceback in API records | The database operator can still see database logs |
| Corruption | Rolled-back failures, separate fixture schema, immutable app records | Shared local database role. Split credentials before connecting real services |
| Unauthorized use | Loopback host ports, database on internal network, no repository credentials | No authentication or tenant isolation. Keep local |
| Misdiagnosis | Require HTTP status, SQLSTATE, expected relation and observed column mismatch | A compromised fixture can lie. No production confidence claim |
| Automated changes | The API has no repository credentials. The operator CLI requires a reviewed plan | A privileged operator can create a branch and draft PR |

## Investigation workflow

All three probes share one workflow. A separate operator process handles GitHub writes.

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

**Local deployment limitations.** The Compose stack shares a database role and trusts the installed fixture code. The loopback UI assumes one trusted operator. The fixture API is a controlled reproducer, not an externally facing service. Separate roles, authentication, stronger origin restrictions, quotas and independent audit storage would be prerequisites for a hosted service. The local release preserves the full operator workflow.

## Public demo

The [hosted demo](https://traceroot-ai-tuar.onrender.com/) runs a separate [Docker image](../deploy/Dockerfile). One public FastAPI process serves the React bundle and the incident API. The orders fixture listens only on loopback. PostgreSQL runs on a Unix socket inside a private runtime directory. Initialization assigns different database roles to the investigator and fixture. Each container starts with an empty database. There is no persistent disk.

A browser-generated random session key stays in session storage. The API uses its hash to scope every incident listing, lookup, validation and review. The key acts as a temporary bearer credential. Anyone with that key can access that session. The incident replay accepts only synthetic cases. It has no account system. It hides API documentation, denies incoming signals and externally supplied patches, and omits the operator CLI from the image.

Sessions are limited to 30 writes and 120 reads per minute, with single-process ceilings of 180 writes and 900 reads. Runs older than one hour disappear from queries and are pruned on subsequent API traffic. A restart clears all history. This design is for a bounded demonstration with one worker.

To run the public image locally, use

```sh
docker build -f deploy/Dockerfile -t traceroot-demo .
docker run --rm -p 127.0.0.1:10000:10000 traceroot-demo
```

Open [the public-mode UI](http://127.0.0.1:10000). With the web test dependencies and Playwright installed, run `node apps/web/tests/public.e2e.mjs` to test two independent sessions. The hosted service uses manual deploys from main with `/api/health` as its readiness check.

## Repository inspection

The repository inspector reads bounded SQL blobs through the unauthenticated GitHub API at a pinned commit. It accepts only HTTPS GitHub repository URLs and never follows redirects. A bundled example works without GitHub access. The parser recognizes a limited subset of SQL and returns source excerpts and hashes. Error text is processed in memory and never sent to GitHub.

Validation builds a temporary table from the parsed column names, reproduces the missing-column error, and tests a fixed, identifier-quoted column addition. The model omits original constraints, data and types. The transaction rolls back. The candidate is a suggestion requiring review. Remote code and migrations are never executed.

A direct-file mode reads two explicitly named SQL files from raw.githubusercontent.com at a full commit SHA without using the GitHub listing API. Paths and hosts are restricted and redirects are disabled.
