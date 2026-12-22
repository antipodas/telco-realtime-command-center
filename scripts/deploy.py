#!/usr/bin/env python3
"""Deploy the Databricks Asset Bundle (SQL build job + notebook + app), build the
gold serving layer, grant the app's service principal access, and start the app.

Steps:
  1. Resolve the serving and prep warehouse ids (env RT_WAREHOUSE_ID /
     RT_PREP_WAREHOUSE_ID, or auto-selection).
  2. Render the static job SQL into bundle/sql_job/ and sync app config.
  3. `databricks bundle validate` and `bundle deploy` with both warehouse ids.
  4. `databricks bundle run telco_rt_build` (bronze -> gold -> optimize -> validate).
  5. Grant the app service principal USE CATALOG / USE SCHEMA / SELECT and MODIFY
     on the run log and g_usage_enriched (sql/07_app_grants.sql).
  6. `databricks bundle run telco_rt_command_center` to start the app.

Usage:
    python scripts/deploy.py                 # full deploy, build, grants, start app
    python scripts/deploy.py --no-run        # deploy only (no job run, no app start)
    python scripts/deploy.py --app-only      # redeploy and restart just the app
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts._common import (  # noqa: E402
    cfg_db,
    err,
    info,
    ok,
    profile_args,
    resolve_prep_warehouse,
    resolve_warehouse,
    rule,
    sdk_client,
    warn,
)

ROOT = Path(__file__).resolve().parent.parent
TARGET = "demo"
BUILD_JOB = "telco_rt_build"
APP_KEY = "telco_rt_command_center"
APP_NAME = "telco-rt-command-center"


def _ensure_terraform_env() -> None:
    """Work around environments where `bundle deploy` can't download Terraform
    ("openpgp: key expired"). If a local terraform is on PATH, point the CLI at
    it and pin the version so it's accepted."""
    if os.getenv("DATABRICKS_TF_EXEC_PATH"):
        return
    tf = shutil.which("terraform")
    if not tf:
        return
    os.environ["DATABRICKS_TF_EXEC_PATH"] = tf
    try:
        out = subprocess.check_output([tf, "version", "-json"], text=True)
        ver = json.loads(out).get("terraform_version")
        if ver:
            os.environ.setdefault("DATABRICKS_TF_VERSION", ver)
    except Exception:  # noqa: BLE001
        pass


def run(cmd: list[str]) -> int:
    info("$ " + " ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


def bundle_cmd(*args: str) -> list[str]:
    return ["databricks", "bundle", *args, *profile_args(), "-t", TARGET]


def _sync_app_config() -> None:
    """Keep the app self-contained: copy config/ and the measured benchmark
    summaries into app/ so the deployed app (which only ships app/'s contents)
    has them. Prevents drift from the toolchain."""
    src = ROOT / "config"
    dst = ROOT / "app" / "config"
    dst.mkdir(exist_ok=True)
    for name in ("demo.yaml", "loader.py", "__init__.py"):
        s = src / name
        if s.exists():
            shutil.copy2(s, dst / name)
    # Benchmark summaries -> app/benchmarks/ (Performance Proof reads them).
    bsrc = ROOT / "benchmarks"
    bdst = ROOT / "app" / "benchmarks"
    bdst.mkdir(exist_ok=True)
    for name in ("latest_summary.json", "comparison_summary.json"):
        s = bsrc / name
        if s.exists():
            shutil.copy2(s, bdst / name)


def _check_warehouse_idle(w, warehouse_ids: list[str]) -> None:
    """Read-only cost guard: warn when a warehouse the demo uses keeps billing long
    after the last query. The warehouses are not created by this bundle, so they are
    never changed here; the warning tells you what to set."""
    for wid in dict.fromkeys(warehouse_ids):
        try:
            wh = w.warehouses.get(wid)
        except Exception as e:  # noqa: BLE001
            warn(f"could not read warehouse {wid}: {e}")
            continue
        stop = wh.auto_stop_mins or 0
        if stop == 0 or stop > 10:
            when = f"after {stop} min" if stop else "never"
            warn(f"warehouse {wh.name!r} auto-stops {when}; set auto_stop_mins to 10 or less, "
                 "an idle warehouse keeps billing")


def _app_principal(w) -> str | None:
    """Client id of the app's service principal (None until the app exists)."""
    try:
        app = w.apps.get(APP_NAME)
        return app.service_principal_client_id
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    _ensure_terraform_env()
    _sync_app_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-run", action="store_true",
                    help="Deploy only: skip the build job, the grants and the app start.")
    ap.add_argument("--app-only", action="store_true",
                    help="Only redeploy and restart the app.")
    args = ap.parse_args()

    db = cfg_db()

    rule("1/6 Resolve warehouses and auth")
    try:
        w, profile = sdk_client()
        me = w.current_user.me()
        ok(f"authenticated as {me.user_name} (profile {profile})")
    except Exception as e:  # noqa: BLE001
        err(f"Auth failed: {e}")
        warn("Set RT_PROFILE to a profile from `databricks auth profiles`, or run "
             "`databricks auth login --profile <your-profile>`.")
        return 2
    wid = resolve_warehouse(w)
    pwid = resolve_prep_warehouse(w)
    ok(f"serving warehouse_id={wid}")
    ok(f"prep warehouse_id={pwid}")
    _check_warehouse_idle(w, [wid, pwid])
    var_args = ["--var", f"warehouse_id={wid}", "--var", f"prep_warehouse_id={pwid}"]

    rule("2/6 Render job SQL")
    if run([sys.executable, "scripts/render_job_sql.py"]):
        err("render failed"); return 1

    rule("3/6 Validate and deploy bundle")
    if run(bundle_cmd("validate", *var_args)):
        err("bundle validate failed"); return 1
    if run(bundle_cmd("deploy", *var_args)):
        err("bundle deploy failed"); return 1
    ok("bundle deployed")

    if args.no_run:
        info("--no-run: skipping the build job, grants and app start.")
        return 0

    if not args.app_only:
        rule("4/6 Build the serving layer (bronze -> gold -> optimize -> validate)")
        if run(bundle_cmd("run", BUILD_JOB, *var_args)):
            err("build job failed"); return 1
        ok("serving layer built")

    rule("5/6 Grant the app service principal access")
    principal = _app_principal(w)
    if not principal:
        err("App service principal not found; did bundle deploy create the app?")
        return 1
    catalog, schema = db["catalog"], db["schema"]
    if run([sys.executable, "scripts/run_sql.py", "sql/07_app_grants.sql",
            "--warehouse-id", pwid,
            "--set", f"app_principal={principal}"]):
        err("grants failed (see messages above)"); return 1
    ok(f"granted {catalog}.{schema} to app principal {principal}")

    rule("6/6 Start the app")
    if run(bundle_cmd("run", APP_KEY, *var_args)):
        err("app start failed"); return 1
    app = w.apps.get(APP_NAME)
    ok(f"app {APP_NAME}: compute={getattr(app.compute_status, 'state', None)} "
       f"app={getattr(app.app_status, 'state', None)}")
    if app.url:
        ok(f"app URL: {app.url}")
    ok("Deploy complete. Next: python scripts/validate.py and python scripts/benchmark.py --compare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
