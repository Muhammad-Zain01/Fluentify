#!/usr/bin/env bash

set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v yarn >/dev/null 2>&1; then
  echo "Yarn is required to start the frontend. Install Yarn and try again." >&2
  exit 1
fi
if [[ ! -x "${PROJECT_DIR}/backend/.venv/bin/python" ]]; then
  echo "Create backend/.venv and install backend/requirements.txt before starting the app." >&2
  exit 1
fi
if [[ ! -d "${PROJECT_DIR}/frontend/node_modules" ]]; then
  echo "Install frontend dependencies first: cd frontend && npm ci" >&2
  exit 1
fi

# Separate process groups let shutdown reach Yarn/Vite and backend reload workers
# without signaling unrelated servers. Job control also works in macOS Bash 3.2.
set -m
service_pids=()
service_names=()

cleanup() {
  local status=$?
  trap - EXIT
  trap '' INT TERM
  # Bash 3.2 treats an empty array as unset; shutdown may begin before launch.
  set +u
  local pid running deadline
  echo "Stopping frontend and backend..."
  for pid in "${service_pids[@]}"; do
    kill -INT -- "-${pid}" 2>/dev/null || true
  done
  # The backend can spend up to ten seconds stopping each owned child.
  deadline=$((SECONDS + 25))
  while (( SECONDS < deadline )); do
    running=false
    for pid in "${service_pids[@]}"; do
      if kill -0 -- "-${pid}" 2>/dev/null; then
        running=true
      fi
    done
    if [[ "$running" == false ]]; then
      break
    fi
    sleep 0.2
  done
  for pid in "${service_pids[@]}"; do
    kill -KILL -- "-${pid}" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  done
  exit "$status"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Starting backend (including local speech) and frontend..."
"${PROJECT_DIR}/backend/start_backend.sh" "$@" &
service_pids+=("$!")
service_names+=("Backend")
(
  cd -- "${PROJECT_DIR}/frontend"
  exec yarn dev
) &
service_pids+=("$!")
service_names+=("Frontend")

echo "Press Ctrl+C to stop both."
# Bash 3.2 lacks wait -n. Watch both children so either failure stops the other.
while true; do
  for index in "${!service_pids[@]}"; do
    if ! kill -0 "${service_pids[$index]}" 2>/dev/null; then
      status=0
      wait "${service_pids[$index]}" || status=$?
      echo "${service_names[$index]} exited (status ${status})." >&2
      exit "$status"
    fi
  done
  sleep 0.5
done
