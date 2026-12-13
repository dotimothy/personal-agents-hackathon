#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tests=0
e2e=0
offline=0
integrations=0
integration=""
usage() {
  echo "Usage: ./check.sh [--offline] [--quick|--tests] [--e2e] [--integrations | --integration NAME]" >&2
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --quick|--tests) tests=1 ;;
    --e2e) e2e=1 ;;
    --offline) offline=1 ;;
    --integrations) integrations=1 ;;
    --integration)
      if [[ $# -lt 2 || "$2" == -* ]]; then usage; exit 2; fi
      integrations=1
      integration="$2"
      shift
      ;;
    *) usage; exit 2 ;;
  esac
  shift
done
if [[ $offline == 1 && $integrations == 1 ]]; then
  echo "Sponsor checks can use the network. Run them separately from --offline." >&2
  exit 2
fi
if [[ ! -x .venv/bin/python ]]; then
  echo "Run ./setup.sh --offline first." >&2
  exit 1
fi
if [[ $tests == 0 && $e2e == 0 && $integrations == 0 ]]; then tests=1; e2e=1; fi
export NEXT_TELEMETRY_DISABLED=1
if [[ $tests == 1 ]]; then .venv/bin/python -m pytest -q tests; fi
if [[ $e2e == 1 ]]; then .venv/bin/python scripts/smoke.py; fi
if [[ $integrations == 1 ]]; then
  if [[ -n "$integration" ]]; then
    .venv/bin/python scripts/sponsors.py check "$integration"
  else
    .venv/bin/python scripts/sponsors.py check
  fi
fi
