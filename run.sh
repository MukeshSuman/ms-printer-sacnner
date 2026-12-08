#!/usr/bin/env bash
# Dev run: build frontend if missing, then start the app on APP_PORT (default 8088).
set -e
cd "$(dirname "$0")"
[ -d frontend/dist ] || (cd frontend && npm install && npm run build)
cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port "${APP_PORT:-8088}"
