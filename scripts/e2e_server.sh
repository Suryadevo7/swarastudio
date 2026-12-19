#!/usr/bin/env bash
# Backend + worker for Playwright: fresh temp data dir, simulated models, serves the built frontend.
set -euo pipefail
cd "$(dirname "$0")/../backend"
export SWARA_DATA_DIR="$(mktemp -d)" SWARA_FAKE_MODELS=1
../scripts/uvrun huey_consumer app.tasks.huey -w 1 -k thread -q &
W=$!
trap 'kill $W 2>/dev/null' EXIT
exec ../scripts/uvrun uvicorn app.main:app --host 127.0.0.1 --port 8765
