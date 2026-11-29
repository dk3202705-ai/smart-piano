#!/usr/bin/env bash
# Runs backend (port 8000) and frontend (port 5173) together. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d backend/.venv ] || { echo "Run ./scripts/setup.sh first"; exit 1; }
(cd backend && source .venv/bin/activate && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload) &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT
npm run dev
