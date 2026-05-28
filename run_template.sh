#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="${ROOT}/src"
PY="${ARENA_PYTHON:-$HOME/arena_env/bin/python3}"
if [[ ! -x "$PY" ]]; then
  PY=python3
fi
exec "$PY" "${ROOT}/arena_template.py" "$@"
