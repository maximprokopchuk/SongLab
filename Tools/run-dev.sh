#!/bin/bash
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${SONGLAB_VENV:-$TASK_ROOT/Build/venv}"
export PYTHONPATH="$TASK_ROOT"
export SONGLAB_DATA="${SONGLAB_DATA:-$TASK_ROOT/Build/dev-data}"
exec "$VENV/bin/python" -m songlab "$@"
