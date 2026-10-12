#!/usr/bin/env bash

set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${PROJECT_DIR}/backend"
PYTHON="${BACKEND_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON}" ]]; then
  echo "Backend virtual environment not found at ${PYTHON}." >&2
  echo "Create it and install backend requirements before starting the app." >&2
  exit 1
fi

echo "Starting Kokoro-FastAPI and the voice backend..."
exec "${PYTHON}" "${BACKEND_DIR}/scripts/start_voice_backend.py" "$@"
