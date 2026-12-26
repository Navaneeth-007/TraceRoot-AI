#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python --version
node --version
python -m pip check --disable-pip-version-check --no-cache-dir
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
npm --prefix apps/web test
ddl=$(DATABASE_URL=postgresql+psycopg://localhost/traceroot python -m alembic upgrade head --sql)
printf '%s\n' "$ddl" | node apps/web/tests/migration.mjs
docker compose config --quiet
echo 'Compose configuration valid'
python -m scripts.render_control | node apps/web/tests/control.mjs
python -m scripts.evaluate
