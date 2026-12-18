#!/usr/bin/env bash
# One-command local setup: Python env, UC catalog/schema/volume, synthetic data, upload.
# Usage: ./scripts/setup.sh [small|demo|showcase|large]   (default: small)
# Profile: RT_PROFILE, else DATABRICKS_CONFIG_PROFILE (see .env.example).
set -euo pipefail
cd "$(dirname "$0")/.."

SCALE="${1:-small}"
export RT_PROFILE="${RT_PROFILE:-${DATABRICKS_CONFIG_PROFILE:-}}"
if [ -z "${RT_PROFILE}" ]; then
  echo "Set RT_PROFILE (or DATABRICKS_CONFIG_PROFILE) to a configured CLI profile first." >&2
  exit 2
fi
echo "▸ Viewo Telecom real-time command center, setup (profile: ${RT_PROFILE}, scale: ${SCALE})"

# 1. Python env
if [ ! -d ".venv" ]; then
  echo "▸ Creating virtualenv .venv"
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

# 2. Auth check (interactive login is the ONLY manual step)
if ! databricks current-user me --profile "${RT_PROFILE}" >/dev/null 2>&1; then
  echo "✗ Profile '${RT_PROFILE}' is not authenticated."
  echo "  Run once (opens a browser):  databricks auth login --profile ${RT_PROFILE}"
  exit 2
fi

# 3. Catalog + schema + volume, synthetic data, upload
python scripts/setup.py --scale "${SCALE}"

echo "✓ Setup done. Next: ./scripts/deploy.sh"
