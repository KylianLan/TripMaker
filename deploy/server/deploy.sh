#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REMOTE="serveur"
REMOTE_DIR="/srv/www/tripmaker"

echo "[deploy] Building frontend..."
cd "$REPO_ROOT/frontend"
VITE_API_URLS="" npm run build

echo "[deploy] Syncing backend, frontend dist, and server scripts..."
rsync -avz --delete \
  --exclude '.venv' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.pytest_cache' \
  --exclude 'storage' \
  --exclude '.env' \
  "$REPO_ROOT/backend/" "$REMOTE:$REMOTE_DIR/backend/"

rsync -avz --delete "$REPO_ROOT/frontend/dist/" "$REMOTE:$REMOTE_DIR/frontend/dist/"

rsync -avz "$REPO_ROOT/deploy/server/start-all.sh" \
  "$REPO_ROOT/deploy/server/ensure-running.sh" \
  "$REPO_ROOT/deploy/server/stop-all.sh" \
  "$REMOTE:$REMOTE_DIR/scripts/"

echo "[deploy] Installing Python dependencies, running migrations, and restarting API..."
ssh -o BatchMode=yes "$REMOTE" "set -euo pipefail
  chmod +x $REMOTE_DIR/scripts/*.sh
  $REMOTE_DIR/.venv/bin/pip install -q -r $REMOTE_DIR/backend/requirements.txt
  set -a
  source $REMOTE_DIR/.env
  set +a
  cd $REMOTE_DIR/backend
  $REMOTE_DIR/.venv/bin/alembic upgrade head
  if [[ -f $REMOTE_DIR/runtime/pids/api.pid ]]; then
    kill \$(cat $REMOTE_DIR/runtime/pids/api.pid) 2>/dev/null || true
    rm -f $REMOTE_DIR/runtime/pids/api.pid
    sleep 1
  fi
  $REMOTE_DIR/scripts/start-all.sh
"
echo "[deploy] Deployment finished."
