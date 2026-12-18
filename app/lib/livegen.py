"""Live micro-event generator for the demo's LIVE mode.

Injects a small burst of fresh usage/CDR rows into g_usage_enriched, concentrated
on the storyline surge (Viewo Fusion / FUSION 5G Data traffic in España,
timestamped now), so the Executive Overview KPIs and the Real-Time Pulse visibly
move while the audience watches. Writes go through the PREP (DBSQL) warehouse
(real-time is read-only).

Live rows are marked by NULL plan_tier + NULL site_type (organic gold rows always
have those populated), so reset_live() can delete exactly them.

Best-effort: never raises into the UI.
"""
from __future__ import annotations

import random

from config.loader import load
from lib.db import _sdk, schema_prefix


def _prep_wh() -> str:
    import os
    db = load()["databricks"]
    return (os.getenv("DATABRICKS_PREP_WAREHOUSE_ID")
            or db.get("prep_warehouse_id") or db["warehouse_id"])


def live_tick(n: int = 12) -> dict:
    """Insert `n` fresh surge usage rows (now) into g_usage_enriched. Returns
    {ok, rows, revenue, error}."""
    try:
        cfg = load()
        s = cfg["storyline"]
        prefix = schema_prefix()
        brand = s.get("spike_brand", "FUSION")
        region = s.get("spike_region", "España")
        service = s.get("spike_service", "Data")

        # Pick real 5G plans of the surge brand to keep referential coherence.
        _, plans, _ = _run(f"SELECT plan_id, monthly_arpu, service_family FROM "
                           f"{prefix}.plan_catalog WHERE brand='{brand}' "
                           f"AND is_5g_enabled=true LIMIT 40")
        if not plans:
            _, plans, _ = _run(f"SELECT plan_id, monthly_arpu, service_family FROM "
                              f"{prefix}.plan_catalog WHERE brand='{brand}' LIMIT 40")
        if not plans:
            return {"ok": False, "rows": 0, "revenue": 0.0, "error": "no surge plans"}

        # Representative 5G sites in the surge region.
        _, locs, _ = _run(f"SELECT location_id FROM {prefix}.g_location_dim "
                          f"WHERE region='{region}' LIMIT 20")
        loc_ids = [r[0] for r in locs] or ["SITE-000001"]

        rows_sql = []
        total_rev = 0.0
        for _ in range(n):
            plan_id, arpu, fam = random.choice(plans)
            arpu = float(arpu or 45.0)
            fam = fam or "Convergent"
            data_mb = round(random.uniform(2000, 8000), 2)
            dur = random.randint(300, 5400)
            rev = round(arpu / 900.0 * random.uniform(0.8, 1.6), 4)
            gp = round(rev * 0.7, 4)
            total_rev += rev
            loc = random.choice(loc_ids)
            # Columns of g_usage_enriched, in order. NULL plan_tier + site_type mark
            # this as a live-injected row (for reset_live()).
            rows_sql.append(
                f"(current_timestamp(), CAST(current_timestamp() AS DATE), "
                f"date_trunc('HOUR', current_timestamp()), '{plan_id}', '{brand}', "
                f"'{fam.replace(chr(39), chr(39)*2)}', NULL, NULL, NULL, true, "
                f"'{service}', '5G SA', '{loc}', 'network', '{region}', NULL, NULL, "
                f"NULL, NULL, {data_mb}, {dur}, 640.0, 12.0, 0, {rev}, {gp}, 0.7)")

        cols = ("event_ts, event_date, event_hour, plan_id, brand, service_family, "
                "plan_tier, arpu_band, lifecycle_status, is_5g_enabled, service_type, "
                "network_tech, location_id, channel_type, region, country, city, "
                "site_type, morphology, data_volume_mb, session_seconds, "
                "throughput_mbps, latency_ms, dropped_session, revenue, gross_profit, "
                "realized_margin_pct")
        sql = f"INSERT INTO {prefix}.g_usage_enriched ({cols}) VALUES " + ", ".join(rows_sql)
        _sdk().statement_execution.execute_statement(
            warehouse_id=_prep_wh(), statement=sql, wait_timeout="30s")
        return {"ok": True, "rows": n, "revenue": round(total_rev, 2), "error": None}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "rows": 0, "revenue": 0.0, "error": str(e)}


def reset_live() -> dict:
    """Remove ALL rows injected by live_tick(), returning the estate to its
    pre-LIVE baseline. Live rows are marked by NULL plan_tier + site_type (organic
    gold rows always have those populated). Returns {ok, removed, error}."""
    try:
        prefix = schema_prefix()
        _, cnt, _ = _run(
            f"SELECT COUNT(*) FROM {prefix}.g_usage_enriched "
            f"WHERE plan_tier IS NULL AND site_type IS NULL")
        removed = int(cnt[0][0]) if cnt else 0
        _sdk().statement_execution.execute_statement(
            warehouse_id=_prep_wh(),
            statement=f"DELETE FROM {prefix}.g_usage_enriched "
                      f"WHERE plan_tier IS NULL AND site_type IS NULL",
            wait_timeout="30s")
        return {"ok": True, "removed": removed, "error": None}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "removed": 0, "error": str(e)}


def _run(sql: str):
    from lib.db import run_query
    return run_query(sql)
