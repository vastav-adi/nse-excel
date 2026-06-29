#!/usr/bin/env bash
set -e

# Apply database migrations, then hand off to the container CMD (uvicorn).
echo "Running database migrations..."
alembic upgrade head

echo "Starting application..."
exec "$@"
