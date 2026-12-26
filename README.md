# TraceRoot AI

[![TraceRoot verification](https://github.com/Navaneeth-007/TraceRoot-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Navaneeth-007/TraceRoot-AI/actions/workflows/ci.yml)
[**Try the live demo →**](https://traceroot-ai-tuar.onrender.com/) · [Download local v1.0.0](https://github.com/Navaneeth-007/TraceRoot-AI/releases/tag/v1.0.0) · [Architecture](docs/architecture.md) · [API contract](docs/requirements.md)

TraceRoot AI investigates checkout failures in a controlled FastAPI service. It replays a request, connects the observed failure to likely causes, and tests a proposed repair in isolation. The React dashboard shows the evidence, the proposed diff and the review decision for each incident.

## Try it in your browser

[Open TraceRoot AI](https://traceroot-ai-tuar.onrender.com/) and select **Try live demo**. No installation, account or API key is required. If the service has been idle, allow about a minute for the first load.

The database scenario sends a synthetic order to a real FastAPI service backed by PostgreSQL. Inspect **Hypotheses** to see why a missing column explains all four observations, then select **Validate repair**. Compare the failed insert with the passing control and review the diff. You can also investigate dependency and configuration failures from the scenario menu.

The hosted demo uses deterministic repair rules. Each browser session has its own temporary history. Runs expire after one hour or when the service restarts. Approval records a decision inside the demo. The public service has no GitHub credentials and cannot publish a patch.

## Investigate a public repository

Open **Repository investigation** in the live dashboard. Start with the bundled checkout example or enter a public GitHub repository URL and a PostgreSQL error such as `column "discount_code" of relation "orders" does not exist (42703)`. Select the proposed column type, investigate, and inspect the cited SQL files. **Validate candidate in isolation** reproduces the missing column in a temporary PostgreSQL table and shows a candidate `ALTER TABLE` statement.

If GitHub limits automatic lookup, choose **GitHub with pinned SQL file paths** and enter the full commit SHA and the two relative SQL paths. This reads the public files directly.

The inspector supports simple, unquoted SQL `INSERT` and `CREATE TABLE` definitions in repositories with up to 12 SQL files of 64 KiB each. It pins the GitHub commit for validation. It does not run remote code, inspect ORM models, create pull requests, or modify the target. The type is selected by the operator and constraints and migrations require separate review. GitHub's unauthenticated read limits may apply. Do not paste secrets into error text.

## Run locally

Install Docker Desktop or Docker Engine with Docker Compose v2 supporting `--wait`. Start Docker and make sure ports 5173, 8000 and 8001 are free. The first build downloads dependencies. The default setup needs no API key, local Python or Node installation.

Download the release ZIP, extract it and open a terminal in the folder containing `compose.yaml`. Run

```sh
docker compose up --build --wait --wait-timeout 180
```

Alternatively, clone the repository and run the same stack.

```sh
git clone https://github.com/Navaneeth-007/TraceRoot-AI.git
cd TraceRoot-AI
docker compose up --build --wait --wait-timeout 180
```

Open [Incident explorer](http://127.0.0.1:5173). The [health endpoint](http://127.0.0.1:8000/api/health) should return `{"status":"ready"}`. Select **Run schema demo** to confirm the setup. The orders fixture intentionally returns HTTP 500. A successful investigation displays an open incident with SQLSTATE `42703`.

### Stop and restart

```sh
docker compose down
docker compose up --wait
```

PostgreSQL keeps incident history in a named volume. If a service fails to start, inspect `docker compose ps` and `docker compose logs db orders api web`. For an initial build timeout, retry the build command with a longer wait. To change the local database password, copy `.env.example` to `.env` before first startup and choose a URL-safe value. Existing volumes retain their original credentials.

## Supported incidents

| Scenario | Reproducer | Required control |
| --- | --- | --- |
| Schema | Insert references missing `orders.discount_code` | Store and read the discount, then accept a legacy insert |
| Dependency | Pydantic v2 rejects the old `regex` argument | Accept a valid SKU and reject a malformed one using `pattern` |
| Configuration | Zero timeout violates a positive bound | Validate 1500 ms against the 1–5000 ms contract |

**Validate repair** runs a separate control. It leaves the original service unchanged. **Approve for draft** records a local decision. Publishing a draft requires a separate operator command.

**Local Compose setup.** The development stack binds to loopback and uses synthetic inputs. The dashboard has no login. Keep it off public networks. Diagnosis and repair templates work offline after setup. Optional Codex proposals and the GitHub integration require separate credentials.

## Integrate locally

[API docs](http://127.0.0.1:8000/docs) · [Orders fixture](http://127.0.0.1:8001/docs) · [Codex and GitHub operator guide](docs/operator.md)

```sh
curl -i -H 'Content-Type: application/json' --data-binary @fixtures/schema-regression/order.json http://127.0.0.1:8001/orders
curl -fsS -X POST http://127.0.0.1:8000/api/demo
curl -fsS -H 'Content-Type: application/json' -d '{"service":"orders-api","case":"dependency","status":500}' http://127.0.0.1:8000/api/signals
curl -fsS http://127.0.0.1:8000/api/incidents
```

An incoming signal selects a fresh probe. It cannot submit logs, an arbitrary URL or trusted findings. See [acceptance checks and API](docs/requirements.md) for error semantics.

## Develop and verify

Use Python 3.11 and Node 24 with the Compose CLI. Run from the repository root.

```sh
python3.11 -m venv .venv311
. .venv311/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix apps/web ci
sh scripts/check.sh
(cd apps/web && npx playwright install chromium)
sh scripts/verify-stack.sh
```

The first script runs lint, Python tests, TypeScript, Vite, jsdom, embedded PostgreSQL DDL, candidate upgrade and downgrade, and a deterministic evaluation. The second starts Compose, creates synthetic runs and review decisions, restarts the API, checks persistence and runs Chromium at desktop and mobile widths. It leaves the stack running. For UI hot reload use `npm --prefix apps/web run dev -- --port 5174` with the API up.

[GitHub Actions](.github/workflows/ci.yml) runs the checks and packages the verified source and checksum. Read [AGENTS.md](AGENTS.md) before contributing.
