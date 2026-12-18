#!/usr/bin/env bash
# One-command deploy: bundle (SQL build job + notebook + app), build the gold layer,
# grant the app service principal, and start the app.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d ".venv" ] && source .venv/bin/activate || true
python scripts/deploy.py "$@"
