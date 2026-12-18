"""Engine interaction run-log.

Records every warehouse interaction (page load, single query, concurrency burst)
to a UC Delta table so we can compare how each engine performed across the clicks
people made. Writes go through the app SERVICE PRINCIPAL on the PREP (standard
DBSQL) warehouse, real-time lakehouse is read-only, and this avoids per-user write
grants, while still capturing WHICH SSO user triggered it.

Fully best-effort: logging never raises into the UI.
"""
from __future__ import annotations

from functools import lru_cache

from config.loader import load
from lib.db import _sdk, schema_prefix


def current_user_email() -> str:
    """The logged-in SSO user, from the Databricks Apps forwarded header.
    Falls back to 'unknown' locally (no header)."""
    try:
        import streamlit as st
        h = st.context.headers or {}
        for k in ("X-Forwarded-Email", "x-forwarded-email",
                  "X-Forwarded-Preferred-Username", "x-forwarded-preferred-username"):
            v = h.get(k)
            if v:
                return v
    except Exception:
        pass
    return "unknown"


@lru_cache(maxsize=1)
def _prep_warehouse_id() -> str:
    import os
    # Prefer an injected env (if the platform exposes the 'prep-warehouse' app
    # resource that way); else the config value (baked into app/config/demo.yaml).
    db = load()["databricks"]
    return (os.getenv("DATABRICKS_PREP_WAREHOUSE_ID")
            or os.getenv("RT_PREP_WAREHOUSE_ID")
            or db.get("prep_warehouse_id") or db["warehouse_id"])


@lru_cache(maxsize=1)
def usage_row_volume() -> int:
    """Row count of the main fact table, cached volume context for the log."""
    try:
        from lib.db import run_query
        _, rows, _ = run_query(f"SELECT COUNT(*) FROM {schema_prefix()}.g_usage_enriched")
        return int(rows[0][0]) if rows else 0
    except Exception:
        return 0


# Back-compat alias (older callers).
sales_row_volume = usage_row_volume


def _q(v) -> str:
    """SQL literal for a value (escaped)."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def log_interaction(page: str, action: str, warehouse_id: str | None,
                    queries_run: int, total_ms: float | None,
                    concurrency: int = 1, p50_ms: float | None = None,
                    p95_ms: float | None = None, throughput_qps: float | None = None,
                    errors: int = 0, query_sample: str = "") -> None:
    """Append one interaction row to engine_run_log. Best-effort, never raises."""
    try:
        cfg = load()
        whs = {w["id"]: w for w in cfg.get("warehouses", [])}
        wh = whs.get(warehouse_id, {})
        prefix = schema_prefix()
        cols = ("run_ts", "user_email", "page", "action", "warehouse_id",
                "warehouse_name", "warehouse_engine", "queries_run", "concurrency",
                "total_ms", "p50_ms", "p95_ms", "throughput_qps", "errors",
                "usage_rows", "query_sample")
        vals = [
            "current_timestamp()",
            _q(current_user_email()),
            _q(page), _q(action), _q(warehouse_id),
            _q(wh.get("name")), _q(wh.get("engine")),
            _q(int(queries_run)), _q(int(concurrency)),
            _q(round(total_ms, 1) if total_ms is not None else None),
            _q(round(p50_ms, 1) if p50_ms is not None else None),
            _q(round(p95_ms, 1) if p95_ms is not None else None),
            _q(round(throughput_qps, 1) if throughput_qps is not None else None),
            _q(int(errors)),
            _q(usage_row_volume()),
            _q(" ".join((query_sample or "").split())[:200]),
        ]
        sql = (f"INSERT INTO {prefix}.engine_run_log ({', '.join(cols)}) "
               f"VALUES ({', '.join(vals)})")
        # Write on the PREP warehouse (real-time rejects writes).
        _sdk().statement_execution.execute_statement(
            warehouse_id=_prep_warehouse_id(), statement=sql, wait_timeout="30s")
    except Exception:
        pass  # logging must never break the demo


def read_log(limit: int = 500):
    """Return the run-log as a DataFrame (most recent first). Best-effort."""
    import pandas as pd

    try:
        from lib.db import run_query
        cols, rows, _ = run_query(
            f"SELECT run_ts, user_email, page, action, warehouse_name, warehouse_engine, "
            f"queries_run, concurrency, total_ms, p50_ms, p95_ms, throughput_qps, errors, "
            f"usage_rows FROM {schema_prefix()}.engine_run_log "
            f"ORDER BY run_ts DESC LIMIT {int(limit)}")
        return pd.DataFrame(rows, columns=cols)
    except Exception:
        return pd.DataFrame()


def clear_run_log() -> tuple[bool, str]:
    """Empty the engine_run_log table (write via the prep warehouse). Returns
    (ok, message)."""
    try:
        _sdk().statement_execution.execute_statement(
            warehouse_id=_prep_warehouse_id(),
            statement=f"DELETE FROM {schema_prefix()}.engine_run_log",
            wait_timeout="30s")
        return True, "Run-log cleared."
    except Exception as e:  # noqa: BLE001
        return False, str(e)
