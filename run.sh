#!/usr/bin/env bash
# Start Panchnama on macOS or Linux: ./run.sh, then open http://localhost:8000
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
exec .venv/bin/python -m uvicorn app.main:app --app-dir backend --port "${PORT:-8000}" --env-file .env
