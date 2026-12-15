#!/usr/bin/env bash
# Unified launcher: Redis + Celery worker + Reflex app.
# Safe by default: does not purge Redis data shared with other applications.
set -euo pipefail

log() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

log "=================================="
log "       RAG App - Launcher         "
log "=================================="

command -v uv >/dev/null 2>&1 || die "uv is required (https://docs.astral.sh/uv/)"
command -v redis-server >/dev/null 2>&1 || die "redis-server is required"
command -v redis-cli >/dev/null 2>&1 || die "redis-cli is required"

IS_CODESPACE=0
if [ -n "${CODESPACE_NAME:-}" ]; then
    IS_CODESPACE=1
    log "GitHub Codespaces detected: $CODESPACE_NAME"
else
    log "Local development mode"
fi

# ─── Redis ───
if redis-cli ping >/dev/null 2>&1; then
    log "Redis is already running"
else
    log "Starting Redis server..."
    redis-server --daemonize yes --bind 127.0.0.1 --port 6379 >/dev/null
    sleep 1
    redis-cli ping >/dev/null 2>&1 || die "Failed to start Redis"
    log "Redis started successfully"
fi

# ─── Environment file ───
if [ ! -f ".env" ]; then
    if [ -n "${GOOGLE_API_KEY:-}" ]; then
        log "No .env file; using injected environment (e.g. varlock run)."
    else
        log "Warning: .env not found and GOOGLE_API_KEY is unset."
        log "Use 'varlock run -- bash start.sh' or copy .env.example to .env."
    fi
fi

# ─── Explicit opt-in Codespaces polling transport patch ───
if [ "${RAG_APPLY_POLLING_PATCH:-0}" = "1" ]; then
    log "Applying Reflex polling transport compatibility patch..."
    uv run python patch_reflex_event.py || log "Warning: polling patch failed"
elif [ "$IS_CODESPACE" = "1" ]; then
    log "Polling patch not applied. Set RAG_APPLY_POLLING_PATCH=1 if websocket transport fails."
fi

# ─── Frontend build ───
if [ ! -d ".web" ] || [ ! -f ".web/env.json" ]; then
    log "Frontend not found. Running reflex init..."
    uv run reflex init
fi

# ─── Celery worker ───
CELERY_QUEUE="${CELERY_QUEUE:-rag_tasks}"
mkdir -p logs

if [ -f "logs/celery.pid" ]; then
    OLD_PID="$(cat logs/celery.pid 2>/dev/null || true)"
    if [ -n "${OLD_PID:-}" ] && ps -p "$OLD_PID" >/dev/null 2>&1; then
        if ps -p "$OLD_PID" -o args= | grep -q "celery"; then
            log "Stopping existing Celery worker (PID: $OLD_PID)..."
            kill "$OLD_PID" 2>/dev/null || true
            sleep 1
        fi
    fi
fi

# Destructive cleanup is strictly opt-in and scoped to this app's queue/keys.
if [ "${RAG_PURGE_TASK_META:-0}" = "1" ]; then
    log "Purging Celery task metadata keys (opt-in)..."
    redis-cli --scan --pattern 'celery-task-meta-*' | xargs -r -n 100 redis-cli del >/dev/null 2>&1 || true
fi
if [ "${RAG_PURGE_QUEUE:-0}" = "1" ]; then
    log "Purging queue '$CELERY_QUEUE' (opt-in)..."
    uv run celery -A RAG_app.core.celery_app purge -Q "$CELERY_QUEUE" -f >/dev/null 2>&1 || true
fi

log "Starting Celery worker on queue '$CELERY_QUEUE'..."
uv run celery -A RAG_app.core.celery_app worker \
    --loglevel=info \
    --pool=prefork \
    --concurrency="${CELERY_CONCURRENCY:-2}" \
    --max-tasks-per-child=5 \
    --hostname=rag-worker@%h \
    --queues="$CELERY_QUEUE" \
    --events \
    --logfile=logs/celery.log \
    --pidfile=logs/celery.pid \
    >logs/celery.stdout.log 2>&1 &
CELERY_PID=$!
sleep 2

if ! ps -p "$CELERY_PID" >/dev/null 2>&1; then
    die "Celery worker failed to start. Check logs/celery.log"
fi
log "Celery worker started (PID: $CELERY_PID)"

TAIL_PID=""
if [ -f "logs/celery.log" ]; then
    log "--- Celery Worker Logs (logs/celery.log) ---"
    tail -n 20 -f logs/celery.log &
    TAIL_PID=$!
fi

cleanup() {
    trap - EXIT INT TERM
    log ""
    log "Shutting down..."
    if [ -n "${TAIL_PID:-}" ] && ps -p "$TAIL_PID" >/dev/null 2>&1; then
        kill "$TAIL_PID" 2>/dev/null || true
    fi
    if [ -f "logs/celery.pid" ]; then
        WORKER_PID="$(cat logs/celery.pid 2>/dev/null || true)"
        if [ -n "${WORKER_PID:-}" ] && ps -p "$WORKER_PID" >/dev/null 2>&1; then
            kill "$WORKER_PID" 2>/dev/null || true
        fi
    fi
    if ps -p "$CELERY_PID" >/dev/null 2>&1; then
        kill "$CELERY_PID" 2>/dev/null || true
    fi
    log "Shutdown complete."
}
trap cleanup EXIT INT TERM

log ""
log "=================================="
log "Starting Reflex Application..."
log "Frontend:  http://localhost:3001"
log "Backend:   http://localhost:8002"
log "Redis:     redis://localhost:6379"
log "Celery:    logs/celery.log"
if [ "$IS_CODESPACE" = "1" ]; then
    log "Codespaces Frontend: https://${CODESPACE_NAME}-3001.app.github.dev"
    log "Codespaces Backend:  https://${CODESPACE_NAME}-8002.app.github.dev"
fi
log "Press Ctrl+C to stop the app."
log "=================================="

uv run reflex run "$@"
