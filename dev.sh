#!/usr/bin/env bash
# Start/stop the local dev stack. Everything lives in .local/ (delete it to uninstall).
#   ./dev.sh start     start Postgres + Ollama (background services)
#   ./dev.sh backend   run FastAPI on :8000 (foreground)
#   ./dev.sh frontend  run Next.js on :3000 (foreground)
#   ./dev.sh stop      stop Postgres + Ollama
#   ./dev.sh status
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
L="$ROOT/.local"
export OLLAMA_MODELS="$L/ollama-models"
export HF_HOME="$L/hf-cache"
export PIP_CACHE_DIR="$L/pip-cache"

pg_running() { "$L/pgsql/bin/pg_ctl" -D "$L/pgdata" status >/dev/null 2>&1; }
ollama_running() { curl -s localhost:11434/api/version >/dev/null 2>&1; }

case "${1:-}" in
  start)
    pg_running || "$L/pgsql/bin/pg_ctl" -D "$L/pgdata" -l "$L/pg.log" -o "-k /tmp" start
    if ! ollama_running; then
      nohup "$L/ollama/ollama" serve >"$L/ollama.log" 2>&1 &
      echo "ollama started"
    fi
    ;;
  stop)
    pg_running && "$L/pgsql/bin/pg_ctl" -D "$L/pgdata" stop || true
    pkill -f "ollama/ollama serve" && echo "ollama stopped" || true
    ;;
  status)
    pg_running && echo "postgres: running" || echo "postgres: stopped"
    ollama_running && echo "ollama:   running" || echo "ollama:   stopped"
    ;;
  backend)
    cd "$ROOT/backend"   # main.py loads artifacts via relative paths
    exec .venv/bin/uvicorn app.main:app --reload --port 8000
    ;;
  frontend)
    cd "$ROOT/frontend/frontend"
    exec npm run dev
    ;;
  *)
    sed -n '2,8p' "$0"; exit 1 ;;
esac
