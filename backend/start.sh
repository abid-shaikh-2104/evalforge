#!/bin/sh
# Apply database migrations, then start the API server.
# Hosted platforms set PORT; local Docker Compose falls back to 8000.
set -e

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
