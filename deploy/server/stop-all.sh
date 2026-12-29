#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/srv/www/tripmaker"
PID_DIR="$BASE_DIR/runtime/pids"

for name in api ollama mariadb; do
  pf="$PID_DIR/${name}.pid"
  if [[ -f "$pf" ]]; then
    pid=$(cat "$pf")
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "[stop-all] Stopping $name (pid $pid)..."
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 1 15); do
        if ! kill -0 "$pid" 2>/dev/null; then
          break
        fi
        sleep 1
      done
      kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$pf"
  fi
done
echo "[stop-all] Done."
