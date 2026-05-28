#!/usr/bin/env bash
# 使用 arena_env 里的 Python（已装 playwright）
set -euo pipefail

ARENA_ENV="${ARENA_ENV:-$HOME/arena_env}"
PY="$ARENA_ENV/bin/python3"

if [[ ! -x "$PY" ]]; then
  echo "找不到 arena_env: $ARENA_ENV"
  echo "请先: python3 -m venv ~/arena_env && ~/arena_env/bin/pip install playwright"
  exit 1
fi

cd "$(dirname "$0")"
export PYTHONPATH="${PWD}/src${PYTHONPATH:+:$PYTHONPATH}"

exec "$PY" arena_autofill.py "$@"
