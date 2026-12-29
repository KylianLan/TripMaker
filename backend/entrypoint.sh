#!/bin/sh
set -e

echo "[TripMaker] Running database migrations..."
attempts=0
max_attempts=30
until alembic upgrade head; do
    attempts=$((attempts + 1))
    if [ "$attempts" -ge "$max_attempts" ]; then
        echo "[TripMaker] Failed to run migrations after ${max_attempts} attempts."
        exit 1
    fi
    echo "[TripMaker] Database not ready yet (${attempts}/${max_attempts}), retrying in 2s..."
    sleep 2
done

echo "[TripMaker] Starting uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers
