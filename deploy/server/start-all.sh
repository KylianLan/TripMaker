#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="/srv/www/tripmaker"
RUNTIME_DIR="$BASE_DIR/runtime"
PID_DIR="$RUNTIME_DIR/pids"
LOG_DIR="$RUNTIME_DIR/logs"
BIN_DIR="$BASE_DIR/bin"
VENV_DIR="$BASE_DIR/.venv"
BACKEND_DIR="$BASE_DIR/backend"

mkdir -p "$PID_DIR" "$LOG_DIR" "$BASE_DIR/storage/tiles" "$BASE_DIR/storage/mail/outbox" "$RUNTIME_DIR/ollama-models"

is_running() {
  local pidfile="$1"
  if [[ -f "$pidfile" ]]; then
    local pid
    pid=$(cat "$pidfile")
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

# 1. MariaDB user-space instance (port 3307)
if ! is_running "$PID_DIR/mariadb.pid"; then
  echo "[start-all] Starting MariaDB on 127.0.0.1:3307..."
  setsid nohup /usr/sbin/mariadbd \
    --no-defaults \
    --datadir="$RUNTIME_DIR/mysql" \
    --socket="$RUNTIME_DIR/mysqld.sock" \
    --port=3307 \
    --bind-address=127.0.0.1 \
    --pid-file="$PID_DIR/mariadb.pid" \
    --log-error="$LOG_DIR/mariadb.log" \
    --character-set-server=utf8mb4 \
    --collation-server=utf8mb4_unicode_ci \
    </dev/null >/dev/null 2>&1 &
  for _ in $(seq 1 30); do
    if [[ -S "$RUNTIME_DIR/mysqld.sock" ]] && mariadb-admin --socket="$RUNTIME_DIR/mysqld.sock" -u root ping >/dev/null 2>&1; then
      echo "[start-all] MariaDB is ready."
      break
    fi
    sleep 1
  done
else
  echo "[start-all] MariaDB already running (pid $(cat "$PID_DIR/mariadb.pid"))."
fi

# 2. Ollama user-space instance (GPU/Vulkan offload if available, 127.0.0.1:11434)
if ! is_running "$PID_DIR/ollama.pid"; then
  if [[ -x "$BIN_DIR/ollama" ]]; then
    echo "[start-all] Starting Ollama on 127.0.0.1:11434..."
    OLLAMA_HOST=127.0.0.1:11434 \
    OLLAMA_MODELS="$RUNTIME_DIR/ollama-models" \
    OLLAMA_NUM_PARALLEL=1 \
    OLLAMA_MAX_LOADED_MODELS=1 \
    OLLAMA_FLASH_ATTENTION=1 \
    OLLAMA_KV_CACHE_TYPE=q8_0 \
    LLAMA_ARG_FIT_TARGET=420 \
    setsid nohup "$BIN_DIR/ollama" serve \
      </dev/null >"$LOG_DIR/ollama.log" 2>&1 &
    echo $! > "$PID_DIR/ollama.pid"
    for _ in $(seq 1 20); do
      if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
        echo "[start-all] Ollama is ready."
        break
      fi
      sleep 1
    done
  else
    echo "[start-all] WARN: $BIN_DIR/ollama not found, skipping."
  fi
else
  echo "[start-all] Ollama already running (pid $(cat "$PID_DIR/ollama.pid"))."
fi

# 3. FastAPI / Uvicorn (127.0.0.1:8100, 1 worker for GPU/CPU semaphore)
if ! is_running "$PID_DIR/api.pid"; then
  echo "[start-all] Starting TripMaker API on ${API_BIND_HOST:-127.0.0.1}:${API_PORT:-8100}..."
  set -a
  # shellcheck disable=SC1091
  source "$BASE_DIR/.env"
  set +a
  cd "$BACKEND_DIR"
  setsid nohup "$VENV_DIR/bin/uvicorn" app.main:app \
    --host "${API_BIND_HOST:-127.0.0.1}" \
    --port "${API_PORT:-8100}" \
    --workers 1 \
    --proxy-headers \
    </dev/null >"$LOG_DIR/api.log" 2>&1 &
  echo $! > "$PID_DIR/api.pid"
  for _ in $(seq 1 20); do
    if curl -sf "http://127.0.0.1:${API_PORT:-8100}/api/v1/health" >/dev/null 2>&1; then
      echo "[start-all] API is ready."
      break
    fi
    sleep 1
  done
else
  echo "[start-all] API already running (pid $(cat "$PID_DIR/api.pid"))."
fi
