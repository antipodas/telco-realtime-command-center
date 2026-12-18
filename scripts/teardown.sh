#!/usr/bin/env bash
# Tear down the demo: destroy the bundle (app + job) and optionally drop the UC
# schema. Destructive; prompts before dropping the schema.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d ".venv" ] && source .venv/bin/activate || true

PROFILE="${RT_PROFILE:-${DATABRICKS_CONFIG_PROFILE:-}}"
if [ -z "${PROFILE}" ]; then
  echo "Set RT_PROFILE (or DATABRICKS_CONFIG_PROFILE) first." >&2
  exit 2
fi
TARGET="demo"
SCHEMA_FQN="$(python -c "from config.loader import load; d = load()['databricks']; print(d['catalog'] + '.' + d['schema'])")"

echo "▸ Destroying bundle resources (app + job) for profile ${PROFILE}..."
databricks bundle destroy --profile "${PROFILE}" -t "${TARGET}" --auto-approve || true

read -r -p "Also DROP the Unity Catalog schema ${SCHEMA_FQN} and its data? [y/N] " ans
if [[ "${ans:-N}" =~ ^[Yy]$ ]]; then
  python scripts/run_sql.py sql/99_teardown.sql
  echo "✓ Schema dropped."
else
  echo "▸ Left UC data in place."
fi
echo "✓ Teardown complete."
