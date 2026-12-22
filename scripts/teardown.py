#!/usr/bin/env python3
"""Check, stop or delete everything this demo creates in a Databricks workspace.

Called by scripts/teardown.sh. Names come from the same files the deploy uses
(bundle/resources/*.yml, databricks.yml, config/demo.yaml, sql/*.sql), so the
inventory cannot drift from what deploy.py creates.

What the deploy creates:
  App      telco-rt-command-center          bills while RUNNING (app compute, even when idle)
  Job      telco-rt-build-serving-layer     serverless, bills only during a run
  Folder   /Workspace/Users/<you>/.bundle/telco-rt-command-center/<target>
           bundle files, the notebook and the app source; no cost
  Volume   <catalog>.<schema>.raw_landing   managed storage only
  Tables   <catalog>.<schema>.<19 tables>   managed storage only (names parsed from sql/ and notebooks/)
  Schema   <catalog>.<schema>               no cost; deleted only if sql/01_setup.sql created it
  Catalog  <catalog>                        no cost; deleted only if scripts/setup.py created it

Never touched: the SQL warehouses named by RT_WAREHOUSE_ID / RT_PREP_WAREHOUSE_ID
(shared workspace objects, reported only), and the Foundation Model endpoints
(pay per token, not created by this demo).

Modes:
  --dry-run    read-only. Lists what still exists and what bills while idle. Zero changes.
  --stop-only  stops the app (the only idle biller the demo creates). Keeps all data.
  (default)    lists, asks you to type DELETE (or --yes), deletes in dependency order,
               then runs the existence check again to prove nothing demo-owned is left.

Exit codes: 0 clean (or deleted/stopped), 1 something demo-owned still exists or a
step failed, 2 usage or authentication error.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.loader import load  # noqa: E402
from scripts._common import err, info, ok, rule, warn  # noqa: E402

from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.errors import NotFound  # noqa: E402
from databricks.sdk.service.catalog import Privilege, PermissionsChange  # noqa: E402

DEMO_JOB_TAG = "telco_rt_command_center"        # tags.demo in bundle/resources/job_build.yml
CATALOG_MARKER = "Viewo Telecom real-time command center demo"  # comment set by scripts/setup.py
SCHEMA_MARKER = "Governed telco estate"         # comment set by sql/01_setup.sql
RUNNING_APP_STATES = {"ACTIVE", "STARTING", "UPDATING"}
RUNNING_WH_STATE = "RUNNING"
DELETE_WORD = "DELETE"

BILLS_APP = "YES, while running (even if idle)"
BILLS_JOB = "no (serverless, only during a run)"
BILLS_STORAGE = "storage only (small)"
BILLS_FREE = "no"
BILLS_SHARED = "YES while RUNNING (auto-stops)"


@dataclass
class Item:
    kind: str
    name: str
    status: str                 # present | absent | kept | shared | error
    bills: str                  # what it costs while nothing is happening
    detail: str = ""
    owned: bool = True          # created by this demo (False = never deleted)
    billing_now: bool = False   # costs money at this moment


STATUS_TEXT = {
    "present": "EXISTS",
    "absent": "gone",
    "kept": "kept",
    "shared": "shared, untouched",
    "error": "ERROR",
}


# --------------------------------------------------------------------------- plan

def _demo_tables() -> set[str]:
    """Every table the demo creates, parsed from the SQL and the notebook."""
    names: set[str] = set()
    pat_sql = re.compile(
        r"CREATE\s+(?:OR\s+REPLACE\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?"
        r"\$\{catalog\}\.\$\{schema\}\.(\w+)", re.IGNORECASE)
    for f in (ROOT / "sql").glob("*.sql"):
        names |= set(pat_sql.findall(f.read_text(encoding="utf-8")))
    pat_nb = re.compile(r"CREATE OR REPLACE TABLE (\w+)")
    for f in (ROOT / "notebooks").glob("*.py"):
        names |= set(pat_nb.findall(f.read_text(encoding="utf-8")))
    return names


def build_plan(target: str, user: str) -> dict:
    cfg = load()
    db = cfg["databricks"]
    app_yml = yaml.safe_load((ROOT / "bundle/resources/app.yml").read_text(encoding="utf-8"))
    job_yml = yaml.safe_load((ROOT / "bundle/resources/job_build.yml").read_text(encoding="utf-8"))
    dab = yaml.safe_load((ROOT / "databricks.yml").read_text(encoding="utf-8"))

    warehouse_ids: list[str] = []
    for wid in [db.get("warehouse_id"), db.get("prep_warehouse_id"),
                *[x["id"] for x in cfg.get("warehouses", [])]]:
        if wid and wid not in warehouse_ids:
            warehouse_ids.append(wid)

    return {
        "app": app_yml["resources"]["apps"]["telco_rt_command_center"]["name"],
        "job": job_yml["resources"]["jobs"]["telco_rt_build"]["name"],
        "catalog": db["catalog"],
        "schema": db["schema"],
        "volume": cfg["volume"]["name"],
        "tables": sorted(_demo_tables()),
        "folder": f"/Workspace/Users/{user}/.bundle/{dab['bundle']['name']}/{target}",
        "local_state": ROOT / ".databricks" / "bundle" / target,
        "warehouse_ids": warehouse_ids,
        "target": target,
    }


# --------------------------------------------------------------------- read-only

def scan(w: WorkspaceClient, plan: dict) -> tuple[list[Item], dict]:
    """Read-only inventory. Never calls create, update or delete."""
    items: list[Item] = []
    ctx: dict = {"app": False, "app_sp": None, "job_id": None, "catalog_exists": False,
                 "schema_exists": False, "catalog_owned": False, "schema_owned": False,
                 "demo_tables": [], "volume": False, "folder": False, "extra": []}

    # App
    try:
        app = w.apps.get(plan["app"])
        state = app.compute_status.state.value if app.compute_status and app.compute_status.state else "UNKNOWN"
        ctx["app"] = True
        ctx["app_sp"] = app.service_principal_client_id
        items.append(Item("App", plan["app"], "present", BILLS_APP,
                          f"compute {state}", billing_now=state in RUNNING_APP_STATES))
    except NotFound:
        items.append(Item("App", plan["app"], "absent", BILLS_APP))
    except Exception as e:  # noqa: BLE001
        items.append(Item("App", plan["app"], "error", BILLS_APP, str(e)[:120]))

    # Job (matched by name AND the demo tag, so another job with the same name is never touched)
    try:
        job = None
        for j in w.jobs.list(name=plan["job"]):
            s = j.settings
            if s and s.name == plan["job"] and (s.tags or {}).get("demo") == DEMO_JOB_TAG:
                job = j
                break
        if job:
            ctx["job_id"] = job.job_id
            items.append(Item("Job", plan["job"], "present", BILLS_JOB, f"job_id {job.job_id}"))
        else:
            items.append(Item("Job", plan["job"], "absent", BILLS_JOB))
    except Exception as e:  # noqa: BLE001
        items.append(Item("Job", plan["job"], "error", BILLS_JOB, str(e)[:120]))

    # Bundle folder (bundle files, notebook, app source, deploy state)
    try:
        w.workspace.get_status(plan["folder"])
        ctx["folder"] = True
        items.append(Item("Folder", plan["folder"], "present", BILLS_FREE))
    except NotFound:
        items.append(Item("Folder", plan["folder"], "absent", BILLS_FREE))
    except Exception as e:  # noqa: BLE001
        items.append(Item("Folder", plan["folder"], "error", BILLS_FREE, str(e)[:120]))

    # Catalog (deleted only when setup.py created it)
    cat = plan["catalog"]
    cat_item: Item | None = None
    try:
        c = w.catalogs.get(cat)
        ctx["catalog_exists"] = True
        ctx["catalog_owned"] = CATALOG_MARKER in (c.comment or "")
        if ctx["catalog_owned"]:
            cat_item = Item("Catalog", cat, "present", BILLS_FREE, "created by this demo")
        else:
            cat_item = Item("Catalog", cat, "kept", BILLS_FREE,
                            "not created by this demo, left in place", owned=False)
        items.append(cat_item)
    except NotFound:
        items.append(Item("Catalog", cat, "absent", BILLS_FREE))
    except Exception as e:  # noqa: BLE001
        items.append(Item("Catalog", cat, "error", BILLS_FREE, str(e)[:120]))

    # Schema, tables and volume (only if the catalog is readable)
    schema_fqn = f"{cat}.{plan['schema']}"
    schema_item: Item | None = None
    if ctx["catalog_exists"]:
        try:
            s = w.schemas.get(schema_fqn)
            ctx["schema_exists"] = True
            ctx["schema_owned"] = SCHEMA_MARKER in (s.comment or "")
            if ctx["schema_owned"]:
                schema_item = Item("Schema", schema_fqn, "present", BILLS_FREE, "created by this demo")
            else:
                schema_item = Item("Schema", schema_fqn, "kept", BILLS_FREE,
                                   "not created by this demo, left in place", owned=False)
            items.append(schema_item)
        except NotFound:
            items.append(Item("Schema", schema_fqn, "absent", BILLS_FREE))
        except Exception as e:  # noqa: BLE001
            items.append(Item("Schema", schema_fqn, "error", BILLS_FREE, str(e)[:120]))

    if ctx["schema_exists"]:
        try:
            present_tables = {t.name for t in w.tables.list(cat, plan["schema"])}
            for t in plan["tables"]:
                if t in present_tables:
                    ctx["demo_tables"].append(t)
                    items.append(Item("Table", f"{schema_fqn}.{t}", "present", BILLS_STORAGE))
            extra_tables = sorted(present_tables - set(plan["tables"]))
        except Exception as e:  # noqa: BLE001
            present_tables, extra_tables = set(), []
            items.append(Item("Table", schema_fqn + ".*", "error", BILLS_STORAGE, str(e)[:120]))
        try:
            vols = {v.name for v in w.volumes.list(cat, plan["schema"])}
            if plan["volume"] in vols:
                ctx["volume"] = True
                items.append(Item("Volume", f"{schema_fqn}.{plan['volume']}", "present",
                                  BILLS_STORAGE, "managed files"))
            extra_vols = sorted(vols - {plan["volume"]})
        except Exception as e:  # noqa: BLE001
            extra_vols = []
            items.append(Item("Volume", schema_fqn + ".*", "error", BILLS_STORAGE, str(e)[:120]))
        for name in extra_tables + extra_vols:
            ctx["extra"].append(name)
            items.append(Item("Other", f"{schema_fqn}.{name}", "kept", BILLS_FREE,
                              "not created by this demo, left in place", owned=False))
        # The demo's schema stays if foreign objects share it, and the catalog stays with it.
        if schema_item is not None and ctx["schema_owned"] and ctx["extra"]:
            schema_item.status, schema_item.owned = "kept", False
            schema_item.detail = "holds objects this demo did not create, left in place"
        if cat_item is not None and ctx["catalog_owned"]:
            try:
                others = {s.name for s in w.schemas.list(cat)} - {"information_schema", "default", plan["schema"]}
            except Exception:  # noqa: BLE001
                others = {"unknown"}  # cannot prove the catalog is ours alone: keep it
            if others or (schema_item is not None and schema_item.status == "kept"):
                cat_item.status, cat_item.owned = "kept", False
                cat_item.detail = "holds schemas this demo did not create, left in place"

    # Shared warehouses named in the config: reported, never stopped or deleted
    for wid in plan["warehouse_ids"]:
        try:
            wh = w.warehouses.get(wid)
            state = wh.state.value if wh.state else "UNKNOWN"
            stop = wh.auto_stop_mins or 0
            detail = f"{state}, auto-stop {stop} min" if stop else f"{state}, auto-stop disabled"
            items.append(Item("SQL warehouse", wh.name or wid, "shared", BILLS_SHARED, detail,
                              owned=False, billing_now=state == RUNNING_WH_STATE))
        except NotFound:
            items.append(Item("SQL warehouse", wid, "absent", BILLS_SHARED,
                              "id from config not found in this workspace", owned=False))
        except Exception as e:  # noqa: BLE001
            items.append(Item("SQL warehouse", wid, "error", BILLS_SHARED, str(e)[:120], owned=False))

    return items, ctx


def print_inventory(items: list[Item]) -> None:
    rows = [(i.kind, i.name, STATUS_TEXT[i.status], i.bills, i.detail) for i in items]
    if not rows:
        return
    widths = [max(len(str(r[c])) for r in rows + [("KIND", "NAME", "STATUS", "BILLS WHILE IDLE", "")])
              for c in range(4)]
    header = ("KIND", "NAME", "STATUS", "BILLS WHILE IDLE")
    print("  " + "  ".join(h.ljust(widths[c]) for c, h in enumerate(header)) + "  DETAIL")
    for r in rows:
        print("  " + "  ".join(str(r[c]).ljust(widths[c]) for c in range(4)) + "  " + r[4])


def left_over(items: list[Item]) -> list[Item]:
    """Demo-owned things that still exist, or could not be checked."""
    return [i for i in items if i.owned and i.status in ("present", "error")]


def report(items: list[Item]) -> int:
    print_inventory(items)
    billing = [i for i in items if i.billing_now]
    if billing:
        print()
        warn("Billing right now:")
        for i in billing:
            print(f"    {i.kind}: {i.name} ({i.detail})")
    left = left_over(items)
    print()
    if not left:
        ok("Nothing from this demo is left in the workspace (shared objects are never touched).")
        return 0
    err(f"{len(left)} demo object(s) still exist or could not be checked.")
    return 1


# --------------------------------------------------------------------- actions

def stop_app(w: WorkspaceClient, plan: dict) -> int:
    try:
        app = w.apps.get(plan["app"])
    except NotFound:
        info("App not found, nothing to stop.")
        return 0
    state = app.compute_status.state.value if app.compute_status and app.compute_status.state else "UNKNOWN"
    if state == "STOPPED":
        ok("App compute is already STOPPED.")
    else:
        info(f"Stopping app {plan['app']} (compute was {state})...")
        w.apps.stop(plan["app"]).result(timeout=timedelta(minutes=10))
        ok("App stopped. Its data and definition are kept.")
    info("SQL warehouses are not stopped (shared, not created by this demo); they auto-stop.")
    info("Start the app again with: databricks apps start " + plan["app"] + " --profile <profile>")
    return 0


def _try(label: str, fn, results: list[str]) -> None:
    try:
        fn()
        results.append(f"deleted   {label}")
        ok(f"deleted {label}")
    except NotFound:
        results.append(f"gone      {label} (already deleted)")
        info(f"{label}: already gone")
    except Exception as e:  # noqa: BLE001
        results.append(f"FAILED    {label}: {str(e)[:160]}")
        err(f"{label}: {str(e)[:200]}")


def delete_demo(w: WorkspaceClient, plan: dict, ctx: dict) -> list[str]:
    results: list[str] = []
    cat = plan["catalog"]
    schema_fqn = f"{cat}.{plan['schema']}"

    # 1. Consumers first: the app (its compute bills) and the build job.
    if ctx["app"]:
        _try(f"App {plan['app']}", lambda: w.apps.delete(plan["app"]), results)
    if ctx["job_id"] is not None:
        _try(f"Job {plan['job']}", lambda: w.jobs.delete(job_id=ctx["job_id"]), results)

    # 2. Grants the app's service principal received on objects that survive this run.
    #    Best effort: the principal is deleted with the app, so the grant would dangle.
    sp = ctx["app_sp"]
    if sp:
        for kind, full, privs in (
            ("catalog", cat, [Privilege.USE_CATALOG]),
            ("schema", schema_fqn, [Privilege.USE_SCHEMA, Privilege.SELECT]),
        ):
            if (kind == "catalog" and not ctx["catalog_exists"]) or (kind == "schema" and not ctx["schema_exists"]):
                continue
            try:
                w.grants.update(securable_type=kind, full_name=full,
                                changes=[PermissionsChange(remove=privs, principal=sp)])
                info(f"revoked app principal grants on {kind} {full}")
            except Exception as e:  # noqa: BLE001
                info(f"grant revoke on {kind} {full} skipped: {str(e)[:120]}")

    # 3. Data: tables and the managed volume (managed files go with the volume).
    for t in ctx["demo_tables"]:
        _try(f"Table {schema_fqn}.{t}", lambda t=t: w.tables.delete(f"{schema_fqn}.{t}"), results)
    if ctx["volume"]:
        _try(f"Volume {schema_fqn}.{plan['volume']}",
             lambda: w.volumes.delete(f"{schema_fqn}.{plan['volume']}"), results)

    # 4. Schema: only if it is ours and nothing foreign is left in it.
    if ctx["schema_exists"]:
        if not ctx["schema_owned"]:
            results.append(f"kept      schema {schema_fqn} (not created by this demo)")
            info(f"schema {schema_fqn} kept: not created by this demo")
        elif ctx["extra"]:
            results.append(f"kept      schema {schema_fqn} (holds objects this demo did not create)")
            warn(f"schema {schema_fqn} kept: it holds {', '.join(ctx['extra'])}")
        else:
            _try(f"Schema {schema_fqn}", lambda: w.schemas.delete(schema_fqn), results)

    # 5. Catalog: only if setup.py created it and only default schemas remain.
    if ctx["catalog_exists"]:
        if not ctx["catalog_owned"]:
            results.append(f"kept      catalog {cat} (not created by this demo)")
            info(f"catalog {cat} kept: not created by this demo")
        else:
            try:
                remaining = {s.name for s in w.schemas.list(cat)}
            except Exception as e:  # noqa: BLE001
                remaining = {"unknown"}
                warn(f"could not list schemas in {cat}: {str(e)[:120]}")
            if remaining - {"information_schema", "default"}:
                results.append(f"kept      catalog {cat} (other schemas exist)")
                warn(f"catalog {cat} kept: other schemas exist")
            else:
                _try(f"Catalog {cat}", lambda: w.catalogs.delete(cat), results)

    # 6. Bundle files last: the app source lives here and the app is already gone.
    if ctx["folder"]:
        _try(f"Folder {plan['folder']}",
             lambda: w.workspace.delete(plan["folder"], recursive=True), results)
    if plan["local_state"].exists():
        shutil.rmtree(plan["local_state"], ignore_errors=True)
        results.append(f"deleted   local bundle state {plan['local_state'].relative_to(ROOT)}")
    return results


def confirm(args: argparse.Namespace, items: list[Item]) -> bool:
    n = len([i for i in items if i.owned and i.status == "present"])
    print()
    warn(f"About to delete {n} demo object(s) listed above. Tables and the volume are permanent.")
    if args.yes:
        return True
    if not sys.stdin.isatty():
        err("No terminal to ask on. Re-run with --yes to confirm non-interactively.")
        return False
    answer = input(f"Type {DELETE_WORD} to continue: ").strip()
    return answer == DELETE_WORD


# ------------------------------------------------------------------------ main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True, help="Databricks CLI profile")
    ap.add_argument("--target", default="demo", help="bundle target used by the deploy (default: demo)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="read-only check, zero changes")
    mode.add_argument("--stop-only", action="store_true", help="stop the app, keep the data")
    ap.add_argument("--yes", action="store_true", help="skip the DELETE prompt")
    args = ap.parse_args()

    try:
        w = WorkspaceClient(profile=args.profile)
        user = w.current_user.me().user_name
    except Exception as e:  # noqa: BLE001
        err(f"Authentication failed for profile {args.profile}: {str(e)[:200]}")
        warn(f"Run: databricks auth login --profile {args.profile}")
        return 2

    plan = build_plan(args.target, user)
    rule(f"Demo inventory · profile {args.profile} · {plan['catalog']}.{plan['schema']}")

    if args.dry_run:
        info("Dry run: read-only, no changes will be made.")
        items, _ = scan(w, plan)
        return report(items)

    if args.stop_only:
        return stop_app(w, plan)

    items, ctx = scan(w, plan)
    if not any(i.owned and i.status == "present" for i in items):
        return report(items)
    print_inventory(items)
    if not confirm(args, items):
        err("Aborted. Nothing was deleted.")
        return 1

    rule("Deleting")
    results = delete_demo(w, plan, ctx)

    rule("Summary")
    for line in results:
        print("  " + line)

    rule("Proof: existence check after deletion")
    items, _ = scan(w, plan)
    code = report(items)
    if any(r.startswith("FAILED") for r in results):
        code = 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())
