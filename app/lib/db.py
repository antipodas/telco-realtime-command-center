"""Databricks SQL connectivity for the real-time lakehouse serving path.

One module used by the app, the benchmark harness, and validation. It resolves
auth in this priority order so it works both locally (the profile in RT_PROFILE or DATABRICKS_CONFIG_PROFILE) and
inside a deployed Databricks App (injected env / app SQL warehouse resource):

  1. Explicit args.
  2. Databricks App runtime env: DATABRICKS_HOST + DATABRICKS_TOKEN /
     DATABRICKS_CLIENT_ID+SECRET, DATABRICKS_WAREHOUSE_ID / http_path.
  3. Local CLI profile via databricks-sdk Config(profile=...).

Uses databricks-sql-connector (the recommended low-latency Python path).
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from config.loader import load


@dataclass
class ConnInfo:
    host: str
    http_path: str
    # auth: either token, or (client_id, client_secret) for OAuth M2M
    token: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    source: str = "unknown"
    warehouse_id: str | None = None


def _warehouse_http_path(warehouse_id: str) -> str:
    return f"/sql/1.0/warehouses/{warehouse_id}"


@lru_cache(maxsize=1)
def resolve_conn() -> ConnInfo:
    cfg = load()
    db = cfg["databricks"]

    # --- Path 2: running inside Databricks App / notebook ---
    env_host = os.getenv("DATABRICKS_HOST")
    env_http = os.getenv("DATABRICKS_HTTP_PATH")
    env_wid = os.getenv("DATABRICKS_WAREHOUSE_ID") or os.getenv("RT_WAREHOUSE_ID")
    env_token = os.getenv("DATABRICKS_TOKEN")
    env_cid = os.getenv("DATABRICKS_CLIENT_ID")
    env_secret = os.getenv("DATABRICKS_CLIENT_SECRET")

    if env_host and (env_token or (env_cid and env_secret)):
        # Warehouse id: prefer explicit env; else discover via SDK using the
        # app service principal's injected credentials.
        http_path = env_http
        if not http_path:
            wid = env_wid
            if not wid:
                try:
                    from databricks.sdk import WorkspaceClient
                    wid = _autoselect_warehouse(WorkspaceClient(),
                                                db.get("warehouse_name_hint"))
                except Exception:
                    wid = None
            if wid:
                http_path = _warehouse_http_path(wid)
        if http_path:
            return ConnInfo(
                host=env_host.replace("https://", "").rstrip("/"),
                http_path=http_path,
                token=env_token, client_id=env_cid, client_secret=env_secret,
                source="app_env",
                warehouse_id=http_path.rsplit("/", 1)[-1],
            )

    # --- Path 3: local CLI profile via SDK ---
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config

    profile = db.get("profile")  # None = SDK default (DATABRICKS_CONFIG_PROFILE)
    sdk_cfg = Config(profile=profile)
    w = WorkspaceClient(config=sdk_cfg)

    warehouse_id = db.get("warehouse_id") or env_wid
    if not warehouse_id:
        warehouse_id = _autoselect_warehouse(w, db.get("warehouse_name_hint"))

    host = sdk_cfg.host.replace("https://", "").rstrip("/")
    # Get a bearer token from the SDK's auth (works for PAT and OAuth-U2M).
    token = None
    try:
        headers = sdk_cfg.authenticate()  # {'Authorization': 'Bearer ...'}
        auth = headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth.split(" ", 1)[1]
    except Exception:
        token = None

    return ConnInfo(
        host=host,
        http_path=_warehouse_http_path(warehouse_id),
        token=token,
        source=f"cli_profile:{profile or 'default'}",
        warehouse_id=warehouse_id,
    )


def _autoselect_warehouse(w, name_hint: str | None) -> str:
    """Pick a serverless warehouse; prefer the name hint, else first RUNNING/serverless."""
    warehouses = list(w.warehouses.list())
    if not warehouses:
        raise RuntimeError("No SQL warehouses found in this workspace for profile.")
    # 1) exact name hint
    if name_hint:
        for wh in warehouses:
            if wh.name == name_hint:
                return wh.id
    # 2) any serverless
    for wh in warehouses:
        if getattr(wh, "enable_serverless_compute", False):
            return wh.id
    # 3) first
    return warehouses[0].id


@lru_cache(maxsize=1)
def _sdk():
    """Cached WorkspaceClient. Uses app-injected creds if present, else the
    CLI profile. Used for the Statement Execution API path (real-time-compatible)."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config

    if os.getenv("DATABRICKS_HOST"):
        return WorkspaceClient()
    profile = load()["databricks"].get("profile")
    return WorkspaceClient(config=Config(profile=profile))


def _run_via_sdk(sql: str, params: dict | None,
                 warehouse_id: str | None) -> tuple[list[str], list[tuple]]:
    """Execute via the Statement Execution API (REST). This is the path that
    works with real-time lakehouse warehouses (the Thrift connector hits cluster-cache
    errors on real-time). Named `:params` are passed as SQL statement parameters."""
    from databricks.sdk.service.sql import (
        Disposition,
        Format,
        StatementParameterListItem,
    )

    ci = resolve_conn()
    wid = warehouse_id or ci.warehouse_id
    sdk_params = None
    if params:
        sdk_params = [StatementParameterListItem(name=k, value=(None if v is None else str(v)))
                      for k, v in params.items()]
    resp = _sdk().statement_execution.execute_statement(
        warehouse_id=wid, statement=sql, wait_timeout="50s",
        disposition=Disposition.INLINE, format=Format.JSON_ARRAY,
        parameters=sdk_params)
    # Poll if still running.
    import time as _t
    while resp.status and resp.status.state.value in ("PENDING", "RUNNING"):
        _t.sleep(0.4)
        resp = _sdk().statement_execution.get_statement(resp.statement_id)
    if resp.status and resp.status.state.value != "SUCCEEDED":
        msg = resp.status.error.message if resp.status.error else resp.status.state.value
        raise RuntimeError(msg)
    cols = [c.name for c in resp.manifest.schema.columns] if resp.manifest else []
    types = [c.type_name.value for c in resp.manifest.schema.columns] if resp.manifest else []
    data = resp.result.data_array if (resp.result and resp.result.data_array) else []
    rows = [tuple(_coerce(v, t) for v, t in zip(r, types)) for r in data]
    return cols, rows


def _coerce(v, type_name):
    """JSON_ARRAY returns strings; coerce numerics/booleans for charting."""
    if v is None:
        return None
    try:
        if type_name in ("INT", "BIGINT", "SHORT", "BYTE", "LONG"):
            return int(v)
        if type_name in ("DOUBLE", "FLOAT", "DECIMAL"):
            return float(v)
        if type_name == "BOOLEAN":
            return v in (True, "true", "True", "1")
    except (ValueError, TypeError):
        return v
    return v


def _connect(warehouse_id: str | None = None):
    from databricks import sql as dbsql

    ci = resolve_conn()
    http_path = _warehouse_http_path(warehouse_id) if warehouse_id else ci.http_path
    kwargs: dict[str, Any] = {"server_hostname": ci.host, "http_path": http_path}
    if ci.token:
        kwargs["access_token"] = ci.token
    elif ci.client_id and ci.client_secret:
        # OAuth M2M for deployed app service principal
        kwargs["credentials_provider"] = _m2m_provider(ci)
    else:
        raise RuntimeError(
            "No usable Databricks credentials. Locally run `databricks auth login "
            "--profile <your-profile>`; in an app, attach a SQL warehouse resource."
        )
    return dbsql.connect(**kwargs)


def _m2m_provider(ci: ConnInfo):
    from databricks.sdk.core import Config, oauth_service_principal

    def provider():
        cfg = Config(host=f"https://{ci.host}", client_id=ci.client_id,
                     client_secret=ci.client_secret)
        return oauth_service_principal(cfg)

    return provider


# Backend selection: the SDK Statement Execution API is the default because it
# is the path that works with real-time lakehouse warehouses. Set RT_SQL_BACKEND=
# thrift to force the databricks-sql-connector (standard DBSQL only).
_BACKEND = os.getenv("RT_SQL_BACKEND", "sdk").lower()


def run_query(sql: str, params: dict | None = None,
              warehouse_id: str | None = None) -> tuple[list[str], list[tuple], float]:
    """Execute SQL, return (columns, rows, elapsed_seconds).

    Pass `warehouse_id` to target a specific warehouse (used by the benchmark to
    compare DBSQL vs real-time warehouse (Small)); otherwise the resolved serving warehouse.
    Uses the real-time-compatible SDK path by default."""
    t0 = time.perf_counter()
    if _BACKEND == "thrift":
        with _connect(warehouse_id) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params) if params else cur.execute(sql)
                rows = cur.fetchall()
                cols = [d[0] for d in cur.description] if cur.description else []
        cols_rows = (cols, [tuple(r) for r in rows])
    else:
        cols_rows = _run_via_sdk(sql, params, warehouse_id)
    elapsed = time.perf_counter() - t0
    return cols_rows[0], cols_rows[1], elapsed


def run_df(sql: str, params: dict | None = None, warehouse_id: str | None = None):
    """Convenience: return a pandas DataFrame."""
    import pandas as pd

    cols, rows, _ = run_query(sql, params, warehouse_id=warehouse_id)
    return pd.DataFrame(rows, columns=cols)


def time_query(sql: str, warehouse_id: str | None = None) -> dict:
    """Run one query, return {ok, ms, rows, error}. Never raises."""
    try:
        _, rows, elapsed = run_query(sql, warehouse_id=warehouse_id)
        return {"ok": True, "ms": elapsed * 1000.0, "rows": len(rows), "error": None}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "ms": None, "rows": 0, "error": str(e)}


def _render_bench(item: dict, prefix: str) -> str:
    """Render a BENCH_SUITE template. Mirrors scripts/benchmark.py::_render so the
    in-app live measurement runs the SAME statements as the offline harness."""
    fmt = dict(item.get("fmt", {}))
    fmt["c"] = prefix
    sql = item["sql"]
    for key in ("brand_filter", "region_filter", "channel_filter",
                "tech_filter", "days"):
        if "{" + key + "}" in sql and key not in fmt:
            fmt[key] = "" if key != "days" else 7
    return sql.format(**fmt)


def measure_suite_live(warehouses: list[dict], iters: int = 3,
                       progress=None) -> list[dict]:
    """Run the weighted BENCH_SUITE against each warehouse right now and return
    per-warehouse weighted p50/p95, so the app can show a LIVE measurement next
    to the stored historical benchmark.

    Uses the same suite, the same weights and the same weighted-percentile maths
    as scripts/benchmark.py, so the two are directly comparable. `iters` is kept
    small (default 3) because this runs in a request cycle, not a batch job, it is a live sanity check, not a replacement for the full harness.

    `progress(done, total, label)` is called as work completes, for a UI bar.
    Never raises: a failed warehouse comes back with ok=False and its error.
    """
    from lib import queries as Q

    prefix = schema_prefix()
    suite = Q.BENCH_SUITE
    total_steps = max(1, len(warehouses) * len(suite))
    done = 0
    out: list[dict] = []

    for wh in warehouses:
        per_query: list[dict] = []
        failed: str | None = None
        for item in suite:
            sql = _render_bench(item, prefix)
            samples: list[float] = []
            for _ in range(max(1, iters)):
                r = time_query(sql, warehouse_id=wh["id"])
                if not r["ok"]:
                    failed = failed or r["error"]
                    break
                samples.append(r["ms"])
            done += 1
            if progress:
                progress(done, total_steps, f"{wh['name']} · {item['name']}")
            if samples:
                per_query.append({
                    "name": item["name"], "desc": item.get("desc", ""),
                    "weight": item.get("weight", 1),
                    "p50_ms": _percentile(samples, 50),
                    "p95_ms": _percentile(samples, 95),
                })

        if not per_query:
            out.append({"id": wh["id"], "name": wh["name"],
                        "engine": wh.get("engine", ""), "ok": False,
                        "error": failed or "no samples",
                        "weighted_p50_ms": None, "weighted_p95_ms": None,
                        "queries": []})
            continue

        tw = sum(q["weight"] for q in per_query) or 1
        out.append({
            "id": wh["id"], "name": wh["name"], "engine": wh.get("engine", ""),
            "ok": True, "error": failed,
            "weighted_p50_ms": round(sum(q["p50_ms"] * q["weight"] for q in per_query) / tw, 1),
            "weighted_p95_ms": round(sum(q["p95_ms"] * q["weight"] for q in per_query) / tw, 1),
            "queries": per_query,
        })
    return out


def _percentile(vals: list[float], p: float) -> float:
    """Nearest-rank percentile, deliberately identical to scripts/benchmark.py::
    _pct so live numbers are comparable with the stored benchmark. Do not switch
    to interpolation here without changing the harness too."""
    if not vals:
        return 0.0
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[k], 1)


def race_engines(sql: str, warehouses: list[dict]) -> list[dict]:
    """Run the SAME query on every warehouse in parallel and return per-engine
    timing, sorted fastest-first. Each item: {name, engine, ms, rows, ok, error}.
    Powers the live DBSQL-vs-real-time race."""
    import concurrent.futures as cf

    def one(wh):
        r = time_query(sql, warehouse_id=wh["id"])
        return {"name": wh["name"], "engine": wh.get("engine", ""),
                "ms": r["ms"], "rows": r["rows"], "ok": r["ok"], "error": r["error"]}

    with cf.ThreadPoolExecutor(max_workers=max(1, len(warehouses))) as ex:
        results = list(ex.map(one, warehouses))
    # ok first, then by latency
    results.sort(key=lambda x: (not x["ok"], x["ms"] if x["ms"] is not None else 1e9))
    return results


def run_concurrent(sql_list: list[str], concurrency: int,
                   warehouse_id: str | None = None) -> dict:
    """Fire the given SQLs across `concurrency` threads and measure throughput +
    latency distribution. Each list entry is one query submission; the pool runs
    them `concurrency` at a time. Returns aggregate stats + per-query samples."""
    import concurrent.futures as cf
    import statistics as stats
    import time as _t

    latencies: list[float] = []
    errors = 0
    t0 = _t.perf_counter()
    with cf.ThreadPoolExecutor(max_workers=concurrency) as ex:
        futures = [ex.submit(time_query, s, warehouse_id) for s in sql_list]
        for f in cf.as_completed(futures):
            r = f.result()
            if r["ok"]:
                latencies.append(r["ms"])
            else:
                errors += 1
    wall = _t.perf_counter() - t0

    def pct(v, p):
        if not v:
            return None
        s = sorted(v)
        k = max(0, min(len(s) - 1, int(round((p / 100) * (len(s) - 1)))))
        return s[k]

    n = len(latencies)
    return {
        "submitted": len(sql_list),
        "succeeded": n,
        "errors": errors,
        "concurrency": concurrency,
        "wall_s": round(wall, 3),
        "throughput_qps": round(n / wall, 1) if wall else 0,
        "p50_ms": round(pct(latencies, 50), 1) if n else None,
        "p95_ms": round(pct(latencies, 95), 1) if n else None,
        "p99_ms": round(pct(latencies, 99), 1) if n else None,
        "mean_ms": round(stats.mean(latencies), 1) if n else None,
        "min_ms": round(min(latencies), 1) if n else None,
        "max_ms": round(max(latencies), 1) if n else None,
        "latencies_ms": [round(x, 1) for x in latencies],
    }


def active_warehouse_name() -> str:
    """Human name of the warehouse the app is currently serving from."""
    from lib import data_access as da
    wid = da.active_warehouse_id() or (resolve_conn().warehouse_id)
    for w in load().get("warehouses", []):
        if w["id"] == wid:
            return w["name"]
    return "serving warehouse"


def schema_prefix() -> str:
    cfg = load()
    db = cfg["databricks"]
    return f"{db['catalog']}.{db['schema']}"


def healthcheck() -> dict:
    """Lightweight connectivity probe for the app + validate scripts."""
    try:
        _, rows, elapsed = run_query("SELECT 1 AS ok")
        return {"ok": rows and rows[0][0] == 1, "latency_s": round(elapsed, 3),
                "source": resolve_conn().source, "http_path": resolve_conn().http_path}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
