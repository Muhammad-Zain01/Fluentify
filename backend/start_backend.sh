#!/usr/bin/env bash

set -Eeuo pipefail

# Run this script from any directory. The Python launcher starts Kokoro-FastAPI,
# waits for its configured voice to become available, and then starts Uvicorn.
BACKEND_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${BACKEND_DIR}/.venv/bin/python"

if [[ ! -x "${PYTHON}" ]]; then
  echo "Backend virtual environment not found at ${PYTHON}." >&2
  echo "Create it and install backend/requirements.txt before starting the app." >&2
  exit 1
fi

echo "Starting Kokoro-FastAPI and the voice backend..."
exec "${PYTHON}" "${BACKEND_DIR}/scripts/start_voice_backend.py" "$@"
