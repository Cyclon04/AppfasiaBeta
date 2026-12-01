#!/bin/sh
set -e

if [ "$1" = "uvicorn" ] || [ -z "$1" ]; then
  echo "[CRE Entrypoint] Running Alembic migrations..."
  alembic upgrade head || true
  echo "[CRE Entrypoint] Running idempotent seed verification..."
  python scripts/init_db.py || true
fi

exec "$@"
