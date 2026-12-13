#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tests=0
e2e=0
selected=0
for arg in "$@"; do
  case "$arg" in
    --quick|--tests) tests=1; selected=1 ;;
    --e2e) e2e=1; selected=1 ;;
    --offline) ;;
    *) echo "Usage: ./check.sh [--offline] [--quick|--tests] [--e2e]" >&2; exit 2 ;;
  esac
done
if [[ ! -x .venv/bin/python ]]; then
  echo "Run ./setup.sh --offline first." >&2
  exit 1
fi
if [[ $selected == 0 ]]; then tests=1; e2e=1; fi
export NEXT_TELEMETRY_DISABLED=1
if [[ $tests == 1 ]]; then .venv/bin/python -m pytest -q tests; fi
if [[ $e2e == 1 ]]; then .venv/bin/python scripts/smoke.py; fi
