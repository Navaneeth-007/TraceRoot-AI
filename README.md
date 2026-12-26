# TraceRoot AI

[![TraceRoot verification](https://github.com/Navaneeth-007/TraceRoot-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Navaneeth-007/TraceRoot-AI/actions/workflows/ci.yml)

**Investigate a reproducible failure, inspect the evidence, and test a repair in isolation.**

[**Open the live demo**](https://traceroot-ai-tuar.onrender.com/) · [Download v1.1.0](https://github.com/Navaneeth-007/TraceRoot-AI/releases/tag/v1.1.0) · [Current source ZIP](https://github.com/Navaneeth-007/TraceRoot-AI/archive/refs/heads/main.zip) · [Architecture](docs/architecture.md) · [API contract](docs/requirements.md) · [Operator guide](docs/operator.md)

TraceRoot is a FastAPI and React incident investigation lab backed by PostgreSQL. It replays controlled checkout failures, ranks causes by evidence coverage, and presents a tested candidate for human review. A separate repository inspector checks simple SQL schema mismatches in public GitHub repositories.

## Check the website

1. Open the [live demo](https://traceroot-ai-tuar.onrender.com/) and select **Try live demo**.
2. Inspect **Evidence** and **Hypotheses**. The schema example shows PostgreSQL error `42703` and a missing `discount_code` column.
3. Select **Validate repair** to see the isolated before/after result, patch diff, and risk notes.
4. Select **Approve in demo** or **Reject patch**, then inspect **Activity**. The decision stays in the temporary session.
5. Try **Dependency regression** and **Configuration regression** from the scenario selector.

The free hosted service can take about a minute to wake after inactivity. No account or API key is required. Runs expire after one hour or a server restart.

### Inspect a public repository

Select **Repository investigation** in the header. The bundled example works immediately. For an external repository, choose **Public GitHub repository**, enter its HTTPS URL and a PostgreSQL missing-column error, then select **Investigate repository**. Review the cited SQL excerpts and select **Validate candidate in isolation**.

If GitHub limits automatic lookup, choose **GitHub with pinned SQL file paths**. Supply the full 40-character commit SHA and the relative paths to the `INSERT` and `CREATE TABLE` files. For a reproducible example, use this repository at commit `433d662c26acd19777007827de052512dfc730f9` with the following inputs.

| Field | Value |
| --- | --- |
| Repository | `https://github.com/Navaneeth-007/TraceRoot-AI` |
| INSERT file | `fixtures/schema-regression/insert_order.sql` |
| CREATE TABLE file | `fixtures/schema-regression/001_orders.sql` |
| Error | `column "discount_code" of relation "orders" does not exist (42703)` |
| Column type | `text` |

The inspector supports simple unquoted SQL definitions. Automatic lookup accepts up to 12 SQL files of 64 KiB each. Pinned mode reads two files directly. The validator models column names in a temporary PostgreSQL table and suggests an `ALTER TABLE` statement. It does not execute repository code, preserve original constraints or data, modify a target, or open a PR. Select the intended type and review any migration before use. Never paste secrets into the error field.

## Screenshots

![Live landing page](docs/assets/live-intro.jpg)

| Incident evidence | Ranked hypotheses |
| --- | --- |
| ![Incident evidence](docs/assets/incident-evidence.jpg) | ![Evidence graph](docs/assets/hypotheses.jpg) |

| Repair validation | Repository inspection |
| --- | --- |
| ![Validated repair](docs/assets/repair-validation.jpg) | ![Repository inspection](docs/assets/repository-inspection.jpg) |

Screenshots were captured from the hosted application using the bundled schema scenario.

## Run locally

### Prerequisites

- Docker Desktop or Docker Engine with Docker Compose v2 supporting `--wait`
- Free local ports 5173, 8000 and 8001
- Internet access for the first image build

The default stack needs no API keys, Python or Node installation on the host.

```sh
git clone https://github.com/Navaneeth-007/TraceRoot-AI.git
cd TraceRoot-AI
docker compose up --build --wait --wait-timeout 180
```

Alternatively, extract the [current source ZIP](https://github.com/Navaneeth-007/TraceRoot-AI/archive/refs/heads/main.zip) and run the Compose command from the directory containing `compose.yaml`.

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Select **Run schema demo**, inspect the evidence and select **Validate repair**. The fixture intentionally returns HTTP 500. The [health endpoint](http://127.0.0.1:8000/api/health) should return `{"status":"ready"}`.

```sh
docker compose ps
docker compose logs db orders api web
docker compose down
```

The named PostgreSQL volume retains local incident history across restarts. To set a different local password, copy `.env.example` to `.env` before first startup and choose a URL-safe value. Existing volumes retain their credentials. The local stack binds to loopback and has no user login. Keep it off public networks.

### Run the hosted image locally

```sh
docker build -f deploy/Dockerfile -t traceroot-demo .
docker run --rm -p 127.0.0.1:10000:10000 traceroot-demo
```

Open [http://127.0.0.1:10000](http://127.0.0.1:10000). This mode uses temporary storage and the same restrictions as the hosted demo.

## What is tested

| Scenario | Failure | Isolated control |
| --- | --- | --- |
| Schema | Insert references missing `orders.discount_code` | Persist the discount and accept a legacy insert |
| Dependency | Pydantic v2 rejects the removed `regex` keyword | Accept a valid SKU and reject an invalid one using `pattern` |
| Configuration | Checkout timeout is zero | Validate a 1500 ms timeout within the allowed range |
| Public SQL | An `INSERT` references a column absent from a matching `CREATE TABLE` | Reproduce `42703` in a temporary table, then test the column addition |

The built-in diagnosis and repair rules are deterministic. Hosted reviews cannot publish changes. Optional Codex proposals and GitHub draft PR creation require a separate, explicitly authorized [local operator workflow](docs/operator.md).

## Architecture

```mermaid
flowchart TD
    UI["React dashboard"] --> API["FastAPI investigator"]
    API --> FIX["Orders fixture"]
    FIX --> PG["PostgreSQL"]
    API --> PG
    API --> LAB["Repository inspector"]
    LAB --> GH["Public GitHub SQL"]
    LAB --> TEMP["Temporary SQL control"]
    TEMP --> PG
```

The [architecture and threat model](docs/architecture.md) explain the local and hosted boundaries, evidence chain, database roles and validation limits. The [API contract](docs/requirements.md) documents routes and error behavior.

## Verify and develop

For development, install Python 3.11, Node 24 and Docker Compose. From the repository root

```sh
python3.11 -m venv .venv311
. .venv311/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix apps/web ci
sh scripts/check.sh
(cd apps/web && npx playwright install chromium)
sh scripts/verify-stack.sh
```

The first script runs lint, formatting, Python and frontend tests, PostgreSQL controls in PGlite, Compose validation and deterministic evaluation. The second starts the real Compose stack, checks persistence and runs browser tests. It leaves the stack running. [GitHub Actions](https://github.com/Navaneeth-007/TraceRoot-AI/actions/workflows/ci.yml) also builds the public image and tests isolated browser sessions.

## Project layout

| Path | Purpose |
| --- | --- |
| `apps/api/` | FastAPI, diagnosis, validation, persistence and Alembic migrations |
| `apps/web/` | React dashboard, repository inspector and browser tests |
| `fixtures/` | Intentionally failing checkout service, SQL and settings |
| `deploy/` | Self-contained public Docker image and startup script |
| `scripts/` | Verification and optional local operator commands |
| `tests/` | Python unit, integration and stack checks |
| `docs/` | Architecture, API contract, operator guide and screenshots |
| `AGENTS.md` | Repository instructions for coding agents |
