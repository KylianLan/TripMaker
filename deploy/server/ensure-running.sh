#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/srv/www/tripmaker"
PID_DIR="$BASE_DIR/runtime/pids"
LOG_DIR="$BASE_DIR/runtime/logs"

mkdir -p "$LOG_DIR"

need_start=0
for name in mariadb ollama api; do
  pf="$PID_DIR/${name}.pid"
  if [[ ! -f "$pf" ]] || ! kill -0 "$(cat "$pf")" 2>/dev/null; then
    need_start=1
  fi
done

if [[ "$need_start" -eq 1 ]]; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) Restarting missing service(s)..." >> "$LOG_DIR/ensure.log"
  "$BASE_DIR/scripts/start-all.sh" >> "$LOG_DIR/ensure.log" 2>&1
fi
