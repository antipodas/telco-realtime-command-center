#!/usr/bin/env bash
# One-command end-to-end validation against profile DEFAULT.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d ".venv" ] && source .venv/bin/activate || true
python scripts/validate.py
