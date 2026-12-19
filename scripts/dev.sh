#!/usr/bin/env bash
# Run backend API, job worker and (unless SERVE=1) the Vite dev server together. Ctrl+C stops all.
set -euo pipefail
cd "$(dirname "$0")/.."
pids=()
cleanup() { kill "${pids[@]}" 2>/dev/null || true; wait 2>/dev/null || true; }
trap cleanup EXIT INT TERM

RELOAD=$([ "${SERVE:-0}" = "1" ] && echo "" || echo "--reload")
(cd backend && exec ../scripts/uvrun uvicorn app.main:app --host 0.0.0.0 --port 8000 $RELOAD) & pids+=($!)
(cd backend && exec ../scripts/uvrun huey_consumer app.tasks.huey -w 1 -k thread -q) & pids+=($!)
if [ "${SERVE:-0}" != "1" ]; then
  (cd frontend && exec npx vite --host) & pids+=($!)
  URL_PORT=5173
else
  URL_PORT=8000
fi
sleep 3
echo
echo "  SwaraStudio is running:"
echo "    on this computer:  http://localhost:$URL_PORT"
for ip in $(hostname -I 2>/dev/null || ipconfig getifaddr en0 2>/dev/null || true); do
  case "$ip" in *:*|127.*) ;; *) echo "    on your phone:     http://$ip:$URL_PORT";; esac
done
echo
wait
