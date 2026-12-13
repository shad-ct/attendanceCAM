#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -x .venv/bin/python ]] || { echo 'Run ./scripts/setup.sh first.' >&2; exit 1; }
[[ -f frontend/dist/index.html ]] || npm --prefix frontend run build
HOST="${HOST:-127.0.0.1}"; PORT="${PORT:-8000}"
if [[ "$HOST" != 127.0.0.1 && "$HOST" != ::1 && "$HOST" != localhost ]]; then echo 'Refusing to bind outside localhost.' >&2; exit 1; fi
exec .venv/bin/python -m uvicorn backend.main:app --host "$HOST" --port "$PORT"
