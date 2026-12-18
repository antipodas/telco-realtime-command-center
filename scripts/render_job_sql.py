#!/usr/bin/env python3
"""Render the ${catalog}/${schema}/${volume} placeholders in sql/*.sql into
concrete, static SQL under bundle/sql_job/ for the Databricks Job SQL tasks.

Called automatically by scripts/deploy.py. Keeps the job path byte-identical to
the CLI path, same SQL, values baked in.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.loader import load  # noqa: E402
from scripts._common import ok  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "sql"
DST = ROOT / "bundle" / "sql_job"
FILES = ["02_bronze_tables.sql", "03_gold_serving.sql", "04_optimize.sql", "05_validate.sql"]


def main() -> int:
    cfg = load()
    db = cfg["databricks"]
    volume = cfg["volume"]["name"]
    DST.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        raw = (SRC / f).read_text(encoding="utf-8")
        rendered = (raw.replace("${catalog}", db["catalog"])
                       .replace("${schema}", db["schema"])
                       .replace("${volume}", volume))
        header = (f"-- AUTO-GENERATED from sql/{f} by scripts/render_job_sql.py.\n"
                  f"-- Do not edit; edit the source in sql/ and re-render.\n\n")
        (DST / f).write_text(header + rendered, encoding="utf-8")
        ok(f"rendered bundle/sql_job/{f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
