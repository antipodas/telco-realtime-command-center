#!/usr/bin/env bash
# Run the demo. Default: launch the polished app LOCALLY against the serving
# warehouse (fastest inner loop for a live walkthrough). Pass --deployed to just
# print the deployed Databricks App URL instead.
set -euo pipefail
cd "$(dirname "$0")"

PROFILE="DEFAULT"

if [ "${1:-}" = "--deployed" ]; then
  [ -d ".venv" ] && source .venv/bin/activate || true
  echo "▸ Deployed apps for profile ${PROFILE}:"
  databricks apps list --profile "${PROFILE}"
  exit 0
fi

[ -d ".venv" ] && source .venv/bin/activate || true

# Export the profile so app/lib/db.py resolves creds locally.
export DATABRICKS_CONFIG_PROFILE="${PROFILE}"

echo "▸ Launching Viewo Telecom Network & AI Command Center at http://localhost:8501"
echo "  (Connects to the serving warehouse if authenticated; otherwise runs in"
echo "   clearly-badged offline demo mode.)"
exec streamlit run app/app.py --server.port 8501
