#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "Run ./setup.sh --offline first." >&2
  exit 1
fi
exec .venv/bin/python scripts/serve.py "$@"
