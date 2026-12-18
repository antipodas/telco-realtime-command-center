#!/usr/bin/env bash
# End-to-end validation of the deployed gold layer and storyline checks.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d ".venv" ] && source .venv/bin/activate || true
python scripts/validate.py
