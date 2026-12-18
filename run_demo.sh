#!/usr/bin/env bash
# Run the app locally against the serving warehouse (http://localhost:8501).
# Pass --deployed to list the deployed Databricks Apps instead.
set -euo pipefail
cd "$(dirname "$0")"

PROFILE="${RT_PROFILE:-${DATABRICKS_CONFIG_PROFILE:-}}"
if [ -z "${PROFILE}" ]; then
  echo "Set RT_PROFILE (or DATABRICKS_CONFIG_PROFILE) first." >&2
  exit 2
fi

if [ "${1:-}" = "--deployed" ]; then
  [ -d ".venv" ] && source .venv/bin/activate || true
  echo "▸ Deployed apps for profile ${PROFILE}:"
  databricks apps list --profile "${PROFILE}"
  exit 0
fi

[ -d ".venv" ] && source .venv/bin/activate || true

# Export the profile so app/lib/db.py resolves creds locally.
export DATABRICKS_CONFIG_PROFILE="${PROFILE}"
export RT_PROFILE="${PROFILE}"

echo "▸ Launching Viewo Telecom real-time command center at http://localhost:8501"
echo "  (Connects to the serving warehouse if authenticated; otherwise runs in"
echo "   clearly-badged offline demo mode.)"
exec streamlit run app/app.py --server.port 8501
