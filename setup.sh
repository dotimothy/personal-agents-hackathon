#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
skip_keys=0
configure_only=0
usage() {
  echo "Usage: ./setup.sh [--offline | --skip-keys] | ./setup.sh --configure" >&2
}
for arg in "$@"; do
  case "$arg" in
    --offline|--skip-keys) skip_keys=1 ;;
    --configure) configure_only=1 ;;
    *) usage; exit 2 ;;
  esac
done
if [[ $configure_only == 1 && $skip_keys == 1 ]]; then usage; exit 2; fi
command -v uv >/dev/null || { echo "Install uv from https://docs.astral.sh/uv/ then rerun setup." >&2; exit 1; }
if [[ $configure_only == 1 ]]; then
  exec uv run --no-project --python 3.12 python scripts/sponsors.py configure
fi
command -v npm >/dev/null || { echo "Install Node.js 22 or newer with npm, then rerun setup." >&2; exit 1; }
uv sync --locked
.venv/bin/python -m playwright install chromium --only-shell
npm --prefix frontend ci --no-audit --no-fund
export NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend run build
./check.sh --quick
if [[ $skip_keys == 0 && -t 0 && -t 2 ]]; then
  echo "Optional sponsor setup. Press Enter to skip a provider or keep its existing key."
  .venv/bin/python scripts/sponsors.py configure
fi
