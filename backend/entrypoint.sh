#!/bin/sh
set -e

if [ "$1" = "api" ] || [ -z "$1" ]; then
  echo "[backend] Running Alembic database migrations..."
  alembic upgrade head
  echo "[backend] Seeding initial demo data (idempotent)..."
  python scripts/seed_demo_data.py
  echo "[backend] Generating demo assets..."
  python scripts/generate_demo_assets.py
  echo "[backend] Starting Uvicorn API server..."
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000
fi

exec "$@"
