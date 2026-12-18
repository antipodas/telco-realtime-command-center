#!/usr/bin/env bash
# One-command local setup: env + data + UC + upload. Targets profile DEFAULT.
set -euo pipefail
cd "$(dirname "$0")/.."

PROFILE="DEFAULT"
SCALE="${1:-demo}"

echo "▸ Viewo Telecom Real-Time Network & AI Command Center, setup (profile: ${PROFILE}, scale: ${SCALE})"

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
if ! databricks current-user me --profile "${PROFILE}" >/dev/null 2>&1; then
  echo "✗ Profile '${PROFILE}' is not authenticated."
  echo "  Run once (opens a browser):  databricks auth login --profile ${PROFILE}"
  exit 2
fi

# 3. Data + UC + upload
python scripts/setup.py --scale "${SCALE}"

echo "✓ Setup done. Next:  ./scripts/deploy.sh"
