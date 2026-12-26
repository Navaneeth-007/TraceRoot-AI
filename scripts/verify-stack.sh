#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
docker compose up --build --wait --wait-timeout 180
incident=$(python tests/e2e/stack.py)
echo "Created incident $incident"
docker compose restart api
docker compose up --wait --wait-timeout 120
python tests/e2e/stack.py "$incident"
npm --prefix apps/web run e2e
