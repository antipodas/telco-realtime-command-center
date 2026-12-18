#!/usr/bin/env python3
"""Run a .sql file against the configured warehouse, substituting ${catalog}/${schema}/
${volume} placeholders from config/demo.yaml. Statements are split on ';' and
executed sequentially via the Databricks SDK Statement Execution API.

Usage:
    python scripts/run_sql.py sql/01_setup.sql
    python scripts/run_sql.py sql/05_validate.sql --print
    python scripts/run_sql.py sql/07_app_grants.sql --set app_principal=<client-id>
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts._common import cfg_db, err, info, ok, resolve_warehouse, sdk_client, warn  # noqa: E402


def substitute(sql: str, db: dict, volume: str, extra: dict | None = None) -> str:
    sql = (sql.replace("${catalog}", db["catalog"])
              .replace("${schema}", db["schema"])
              .replace("${volume}", volume))
    for key, value in (extra or {}).items():
        sql = sql.replace("${" + key + "}", value)
    return sql


def split_statements(sql: str) -> list[str]:
    # Strip line comments, then split on semicolons. Keeps it simple + robust
    # for our DDL (no semicolons inside string literals in these files).
    lines = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        lines.append(line)
    body = "\n".join(lines)
    stmts = [s.strip() for s in body.split(";")]
    return [s for s in stmts if s]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sql_file")
    ap.add_argument("--print", dest="do_print", action="store_true",
                    help="Print result rows (for validation queries).")
    ap.add_argument("--warehouse-id", default=None)
    ap.add_argument("--set", dest="extra", action="append", default=[], metavar="KEY=VALUE",
                    help="Extra ${KEY} substitution, e.g. --set app_principal=<client-id>.")
    args = ap.parse_args()
    extra = dict(item.split("=", 1) for item in args.extra)

    from config.loader import load
    cfg = load()
    db = cfg_db()
    volume = cfg["volume"]["name"]

    w, profile = sdk_client()
    wid = args.warehouse_id or resolve_warehouse(w)
    info(f"profile={profile} warehouse_id={wid} catalog={db['catalog']} schema={db['schema']}")

    raw = Path(args.sql_file).read_text(encoding="utf-8")
    stmts = split_statements(substitute(raw, db, volume, extra))
    info(f"Executing {len(stmts)} statement(s) from {args.sql_file}")

    failures = 0
    for i, stmt in enumerate(stmts, 1):
        preview = " ".join(stmt.split())[:80]
        t0 = time.perf_counter()
        try:
            resp = w.statement_execution.execute_statement(
                warehouse_id=wid, statement=stmt, wait_timeout="50s",
            )
            # Poll if still running.
            status = resp.status.state.value if resp.status else "UNKNOWN"
            while status in ("PENDING", "RUNNING"):
                time.sleep(1)
                resp = w.statement_execution.get_statement(resp.statement_id)
                status = resp.status.state.value
            dt = time.perf_counter() - t0
            if status == "SUCCEEDED":
                ok(f"[{i}/{len(stmts)}] {preview}  ({dt:.2f}s)")
                if args.do_print and resp.result and resp.result.data_array:
                    cols = [c.name for c in resp.manifest.schema.columns]
                    print("    " + " | ".join(cols))
                    for row in resp.result.data_array:
                        print("    " + " | ".join(str(x) for x in row))
            else:
                failures += 1
                msg = resp.status.error.message if resp.status and resp.status.error else status
                err(f"[{i}/{len(stmts)}] {preview}\n      {msg}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            err(f"[{i}/{len(stmts)}] {preview}\n      {e}")

    if failures:
        warn(f"{failures} statement(s) failed.")
        return 1
    ok("All statements succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
