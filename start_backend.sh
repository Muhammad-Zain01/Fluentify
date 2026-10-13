#!/usr/bin/env bash

set -Eeuo pipefail

# Keep the original project-root command working while the backend-local script
# remains the canonical launcher.
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "${PROJECT_DIR}/backend/start_backend.sh" "$@"
