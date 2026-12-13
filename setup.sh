#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
case "$#:${1:-}" in
  0:|1:--offline) ;;
  *) echo "Usage: ./setup.sh [--offline]" >&2; exit 2 ;;
esac
command -v uv >/dev/null || { echo "Install uv from https://docs.astral.sh/uv/ then rerun setup." >&2; exit 1; }
command -v npm >/dev/null || { echo "Install Node.js 22 or newer with npm, then rerun setup." >&2; exit 1; }
uv sync --locked
.venv/bin/python -m playwright install chromium --only-shell
npm --prefix frontend ci --no-audit --no-fund
export NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend run build
./check.sh --quick
