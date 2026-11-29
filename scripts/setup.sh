#!/usr/bin/env bash
# One-shot setup on Ubuntu: frontend deps + backend virtualenv.
set -euo pipefail
cd "$(dirname "$0")/.."
npm install
python3 -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip
backend/.venv/bin/pip install -r backend/requirements.txt
echo "Setup complete. Run ./scripts/dev.sh"
