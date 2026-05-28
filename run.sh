#!/usr/bin/env bash
cd "$(dirname "$0")"
export PYTHONPATH=src
exec python3 -m arena_rule_cloner.cli "$@"
