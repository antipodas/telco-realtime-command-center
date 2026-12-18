#!/usr/bin/env python3
"""One-shot local setup: verify profile auth, resolve a warehouse, create the UC
catalog/schema/volume, generate synthetic data, and upload it to the volume.

This is the LOCAL data-prep half. `scripts/deploy.py` then deploys the bundle
(job + app) and the job builds bronze→gold on the warehouse.

Usage:
    python scripts/setup.py --scale small
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.loader import load  # noqa: E402
from scripts._common import (  # noqa: E402
    err,
    info,
    ok,
    resolve_prep_warehouse,
    rule,
    sdk_client,
    warn,
)

ROOT = Path(__file__).resolve().parent.parent


def run(cmd: list[str]) -> int:
    info("$ " + " ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", default=None, help="small|demo|large (default: config)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--skip-gen", action="store_true", help="Reuse existing data_gen/output")
    args = ap.parse_args()

    rule("1/5 Verify profile auth")
    try:
        w, profile = sdk_client()
        me = w.current_user.me()
        ok(f"authenticated as {me.user_name} (profile {profile})")
    except Exception as e:  # noqa: BLE001
        err(f"Auth failed: {e}")
        warn("Set RT_PROFILE to a profile from `databricks auth profiles`, or run "
             "`databricks auth login --profile <your-profile>`.")
        return 2

    rule("2/5 Resolve the prep warehouse (standard serverless)")
    wid = resolve_prep_warehouse(w)
    ok(f"prep warehouse_id={wid}")

    rule("3/5 Create UC catalog / schema / volume")
    db = load()["databricks"]
    from databricks.sdk.errors import NotFound  # noqa: E402
    try:
        w.catalogs.get(db["catalog"])
        ok(f"catalog {db['catalog']} exists")
    except NotFound:
        info(f"creating catalog {db['catalog']} (needs CREATE CATALOG on the metastore)")
        w.catalogs.create(name=db["catalog"],
                          comment="Viewo Telecom real-time command center demo (synthetic data)")
        ok(f"created catalog {db['catalog']}")
    if run([sys.executable, "scripts/run_sql.py", "sql/01_setup.sql",
            "--warehouse-id", wid]):
        err("Setup SQL failed."); return 1

    rule("4/5 Generate synthetic data")
    if not args.skip_gen:
        gen = [sys.executable, "-m", "data_gen.generate", "--seed", str(args.seed)]
        if args.scale:
            gen += ["--scale", args.scale]
        if run(gen):
            err("Data generation failed."); return 1
    else:
        info("skipping generation (--skip-gen)")

    rule("5/5 Upload data to the UC volume")
    if run([sys.executable, "scripts/load_data.py"]):
        err("Upload failed."); return 1

    ok("Local setup complete. Next: python scripts/deploy.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
