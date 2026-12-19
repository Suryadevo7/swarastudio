#!/usr/bin/env bash
# One-time setup: checks system tools, creates the Python envs (main + isolated basic-pitch),
# installs the frontend, and writes synthetic test audio. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

say() { printf "\n\033[1;35m▶ %s\033[0m\n" "$*"; }
warn() { printf "\033[1;33m⚠ %s\033[0m\n" "$*"; }

say "Checking tools"
command -v uv >/dev/null || { echo "Please install uv: https://docs.astral.sh/uv/"; exit 1; }
command -v ffmpeg >/dev/null || { echo "Please install ffmpeg (apt install ffmpeg / brew install ffmpeg)"; exit 1; }
command -v node >/dev/null || { echo "Please install Node.js 22 LTS"; exit 1; }
command -v rubberband >/dev/null || warn "rubberband CLI not found: key changes will use pedalboard (same engine). Install: apt install rubberband-cli / brew install rubberband"
NODE_MAJOR=$(node -p 'process.versions.node.split(".")[0]')
[ "$NODE_MAJOR" -ge 22 ] || warn "Node $NODE_MAJOR found; Node 22+ is recommended"

EXTRA=cpu
if [ "${SWARA_GPU:-auto}" = "1" ] || { [ "${SWARA_GPU:-auto}" = "auto" ] && command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; }; then
  EXTRA=gpu
fi
say "Python env (backend/.venv, Python 3.11, torch build: $EXTRA)"
(cd backend && uv sync --python 3.11 --extra "$EXTRA")
echo "$EXTRA" > backend/.uv-extra

say "Isolated basic-pitch env (.venvs/basic-pitch)"
if [ ! -x .venvs/basic-pitch/bin/python ] && [ ! -x .venvs/basic-pitch/Scripts/python.exe ]; then
  uv venv --python 3.11 .venvs/basic-pitch
fi
VIRTUAL_ENV="$PWD/.venvs/basic-pitch" uv pip install -q -r backend/bp_runner/requirements.txt
VIRTUAL_ENV="$PWD/.venvs/basic-pitch" uv pip install -q --no-deps basic-pitch==0.4.0

say "Frontend (npm)"
(cd frontend && npm install --no-fund --no-audit)

say "Synthetic test audio"
(cd backend && ../scripts/uvrun python ../scripts/make_test_audio.py)

say "Done. Next: 'make models' (downloads ~1.3 GB once) then 'make dev'"
