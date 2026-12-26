#!/bin/sh
# Disposable demo. Never connect this image to an existing database.
set -eu
umask 077
runtime=$(mktemp -d)
export PGDATA="$runtime/db" PGHOST="$runtime" PGDATABASE=postgres
initdb -D "$PGDATA" --no-sync -A trust -E UTF8 --locale=C >/dev/null
# Only processes in this container can use the private socket.
pg_ctl -D "$PGDATA" -o "-k $runtime -c listen_addresses='' -c shared_buffers=16MB -c max_connections=40 -c log_min_messages=fatal" -w start
psql -v ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE investigator LOGIN;
CREATE ROLE fixture LOGIN;
GRANT CREATE ON SCHEMA public TO investigator;
\i fixtures/schema-regression/001_orders.sql
GRANT USAGE ON SCHEMA demo TO fixture;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA demo TO fixture;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA demo TO fixture;
SQL
export DATABASE_URL="postgresql+psycopg://fixture@/postgres?host=$runtime"
python -m uvicorn orders:app --app-dir fixtures/demo-fastapi --host 127.0.0.1 --port 8001 --no-access-log &
fixture_pid=$!

export DATABASE_URL="postgresql+psycopg://investigator@/postgres?host=$runtime"
export TRACEROOT_PUBLIC=1 DEMO_URL=http://127.0.0.1:8001
python -m alembic upgrade head
psql -v ON_ERROR_STOP=1 -c 'REVOKE CREATE ON SCHEMA public FROM investigator'
kill -0 "$fixture_pid"
exec python -m uvicorn apps.api.main:app --host 0.0.0.0 --port "${PORT:-10000}" --no-access-log --limit-concurrency 32
