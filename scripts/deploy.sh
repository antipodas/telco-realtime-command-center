#!/usr/bin/env bash
# One-command deploy: bundle (job + notebook + app) + build job. Profile rt.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d ".venv" ] && source .venv/bin/activate || true
python scripts/deploy.py "$@"
