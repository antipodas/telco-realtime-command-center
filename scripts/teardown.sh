#!/usr/bin/env bash
# Check, stop or delete everything this demo creates in a workspace.
#
# Usage:
#   ./scripts/teardown.sh <profile> --dry-run          read-only: what still exists, what bills while idle
#   ./scripts/teardown.sh <profile> --stop-only        stop the app (its compute bills), keep the data
#   ./scripts/teardown.sh <profile>                    delete (asks you to type DELETE)
#   ./scripts/teardown.sh <profile> --yes              delete without the prompt
#   Optional: --target <name> (default demo). Without <profile>, RT_PROFILE is used.
#
# Only objects named by this demo's own config are touched. See scripts/teardown.py.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d ".venv" ] && source .venv/bin/activate || true

PROFILE=""
if [ $# -gt 0 ] && [[ "$1" != -* ]]; then
  PROFILE="$1"
  shift
fi
PROFILE="${PROFILE:-${RT_PROFILE:-${DATABRICKS_CONFIG_PROFILE:-}}}"
if [ -z "${PROFILE}" ]; then
  echo "Usage: ./scripts/teardown.sh <profile> [--dry-run | --stop-only] [--yes] [--target demo]" >&2
  echo "Pass the CLI profile as the first argument (or set RT_PROFILE)." >&2
  exit 2
fi

export RT_PROFILE="${PROFILE}"
export DATABRICKS_CONFIG_PROFILE="${PROFILE}"
exec python3 scripts/teardown.py --profile "${PROFILE}" "$@"
