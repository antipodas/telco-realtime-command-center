"""App data-access layer.

Wraps the SQL query library with a graceful DEMO_MODE fallback. If the warehouse
is unreachable (e.g. before `databricks auth login`), the app switches to a small
deterministic in-memory dataset derived from the same generator so the UI still
renders end-to-end for a walkthrough, clearly badged as demo/offline so measured
claims are never faked.

Domain: Viewo Telecom telco estate (network + subscriber + commercial).
"""
from __future__ import annotations

import functools

import pandas as pd
from lib import queries as Q
from lib.db import healthcheck, schema_prefix

_HEALTH: dict | None = None


def connectivity() -> dict:
    global _HEALTH
    if _HEALTH is None:
        _HEALTH = healthcheck()
    return _HEALTH


def is_live() -> bool:
    return bool(connectivity().get("ok"))


# --- Active warehouse (user-selectable) + query log --------------------------
def active_warehouse_id() -> str | None:
    """The warehouse the app currently routes reads to (set via the sidebar)."""
    try:
        import streamlit as st
        return st.session_state.get("rt_active_warehouse_id")
    except Exception:
        return None


def _log_query(sql: str, elapsed_s: float | None = None) -> None:
    """Record the SQL the app issued + its round-trip time so the UI can show
    'queries run' with real latency per warehouse."""
    try:
        import streamlit as st
        log = st.session_state.setdefault("rt_query_log", [])
        ms = round(elapsed_s * 1000, 0) if elapsed_s is not None else None
        wid = active_warehouse_id()
        wname = _warehouse_name(wid)
        log.append({"sql": sql, "ms": ms, "warehouse": wname})
        if len(log) > 40:
            del log[: len(log) - 40]
    except Exception:
        pass


def _warehouse_name(wid: str | None) -> str:
    try:
        from config.loader import load
        for w in load().get("warehouses", []):
            if w["id"] == wid:
                return w["name"]
    except Exception:
        pass
    return "serving"


def query_log() -> list[dict]:
    try:
        import streamlit as st
        return list(st.session_state.get("rt_query_log", []))
    except Exception:
        return []


def clear_query_log() -> None:
    try:
        import streamlit as st
        st.session_state["rt_query_log"] = []
    except Exception:
        pass


def _cache(ttl: int = 30):
    """Use st.cache_data if streamlit present, else a no-op lru_cache."""
    try:
        import streamlit as st

        return st.cache_data(ttl=ttl, show_spinner=False)
    except Exception:
        def deco(fn):
            return functools.lru_cache(maxsize=64)(fn)
        return deco


def _render(sql: str, **fmt) -> str:
    c = schema_prefix()
    params = {"c": c}
    for key in ("days", "brand_filter", "region_filter", "channel_filter",
                "tech_filter"):
        if "{" + key + "}" in sql:
            params[key] = fmt.get(key, "" if key != "days" else 7)
    params.update({k: v for k, v in fmt.items()})
    return sql.format(**params)


def _filter_clause(col: str, value: str | None) -> str:
    if not value or value == "All":
        return ""
    safe = value.replace("'", "''")
    return f"AND {col} = '{safe}'"


# ---------------------------------------------------------------------------
# Live queries (NO caching, every panel issues a real query). Each returns a DF.
# ---------------------------------------------------------------------------
def exec_headline(days: int = 7) -> pd.DataFrame:
    if not is_live():
        return _demo_headline()
    return _run(_render(Q.EXEC_KPI_HEADLINE, days=days))


def revenue_trend(days: int = 14) -> pd.DataFrame:
    if not is_live():
        return _demo_trend()
    return _run(_render(Q.EXEC_REVENUE_TREND, days=days))


def region_mix(days: int = 7) -> pd.DataFrame:
    if not is_live():
        return _demo_region_mix()
    return _run(_render(Q.EXEC_REGION_MIX, days=days))


def churn_trend(days: int = 14) -> pd.DataFrame:
    if not is_live():
        return _demo_churn_trend()
    return _run(_render(Q.EXEC_CHURN_TREND, days=days))


def drilldown(days: int, brand: str, region: str, channel: str) -> pd.DataFrame:
    if not is_live():
        return _demo_drilldown(brand, region, channel)
    sql = _render(Q.DRILL_USAGE, days=days,
                  brand_filter=_filter_clause("brand", brand),
                  region_filter=_filter_clause("region", region),
                  channel_filter=_filter_clause("channel_type", channel))
    return _run(sql)


def pulse_movers() -> pd.DataFrame:
    if not is_live():
        return _demo_pulse()
    return _run(_render(Q.PULSE_MOVERS))


def pulse_anomalies() -> pd.DataFrame:
    if not is_live():
        return _demo_pulse().head(6)
    return _run(_render(Q.PULSE_ANOMALIES))


# --- Subscriber / next-best-action ------------------------------------------
def persona_segments(days: int = 7, region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_segments()
    return _run(_render(Q.PERSONA_SEGMENTS, days=days,
                        region_filter=_filter_clause("region", region)))


def nba_offers(brand: str | None = None, region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_nba_offers()
    return _run(_render(Q.PERSONA_NBA_OFFERS,
                        brand_filter=_filter_clause("h.brand", brand),
                        region_filter=_filter_clause("h.region", region)))


def segment_brand() -> pd.DataFrame:
    if not is_live():
        return _demo_segment_brand()
    return _run(_render(Q.PERSONA_SEGMENT_BRAND))


# --- Network health & QoS ----------------------------------------------------
def top_traffic_sites(region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_top_traffic()
    return _run(_render(Q.NET_TOP_TRAFFIC,
                        region_filter=("WHERE region = '%s'" % region) if region and region != "All" else ""))


def congested_sites(region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_congested()
    return _run(_render(Q.NET_CONGESTED_HIGH_TRAFFIC,
                        region_filter=_filter_clause("region", region)))


def capacity_at_risk(region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_capacity_risk()
    return _run(_render(Q.NET_CAPACITY_AT_RISK,
                        region_filter=_filter_clause("region", region)))


def low_availability(region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_low_availability()
    return _run(_render(Q.NET_LOW_AVAILABILITY,
                        region_filter=_filter_clause("region", region)))


def site_lookup(brand: str | None = None, tech: str | None = None,
                region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_site_lookup()
    return _run(_render(Q.NET_SITE_LOOKUP,
                        brand_filter="",  # brand not on health table; kept for suite parity
                        tech_filter=_filter_clause("max_tech", tech),
                        region_filter=_filter_clause("region", region)))


# --- Service operations ------------------------------------------------------
def service_ops_region() -> pd.DataFrame:
    if not is_live():
        return _demo_ops_region()
    return _run(_render(Q.OPS_REGION))


def service_ops_nodes(region: str | None = None) -> pd.DataFrame:
    if not is_live():
        return _demo_ops_nodes()
    return _run(_render(Q.OPS_NODES,
                        region_filter=("WHERE region = '%s'" % region) if region and region != "All" else ""))


# --- Campaigns ---------------------------------------------------------------
def campaign_perf() -> pd.DataFrame:
    if not is_live():
        return _demo_campaigns()
    return _run(_render(Q.CAMPAIGN_PERF))


def campaign_by_audience() -> pd.DataFrame:
    if not is_live():
        return _demo_campaign_audience()
    return _run(_render(Q.CAMPAIGN_BY_AUDIENCE))


# --- Signature scenario ------------------------------------------------------
def scenario_churn_spike(region: str, brand: str) -> pd.DataFrame:
    if not is_live():
        return pd.DataFrame([{"churn_today": 0.061, "churn_avg": 0.021,
                              "congested_sites": 12, "avg_latency": 78.4,
                              "underperforming_campaigns": 1,
                              "service_ops_pressure": 0.34}])
    # region/brand come from fixed dropdowns; escape single quotes defensively.
    r = str(region).replace("'", "''")
    b = str(brand).replace("'", "''")
    sql = Q.SCENARIO_CHURN_SPIKE.format(c=schema_prefix(), region=r, brand=b)
    return _run(sql)


def run_adhoc(sql: str, params: dict | None = None) -> pd.DataFrame:
    from lib.db import run_query

    wid = active_warehouse_id()
    cols, rows, elapsed = run_query(sql, params, warehouse_id=wid)
    _log_query(sql, elapsed)
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------
def _run(sql: str) -> pd.DataFrame:
    """Execute a read with NO caching, every panel issues a real query so the
    audience sees the true latency of the selected warehouse. Timing is recorded
    per query (see query_log) alongside the SQL."""
    import pandas as pd
    from lib.db import run_query

    wid = active_warehouse_id()
    cols, rows, elapsed = run_query(sql, warehouse_id=wid)
    _log_query(sql, elapsed)
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------
# DEMO_MODE fallbacks, deterministic, clearly synthetic, so the UI never breaks.
# Columns match each live query exactly.
# ---------------------------------------------------------------------------
_REGIONS = ["España", "Latam Norte", "Latam Sur", "Brasil", "Europa"]
_BRANDS = ["FUSION", "MOVIL", "GO", "PREPAY", "EMPRESAS", "IOT"]
_TECHS = ["4G", "4G+", "5G NSA", "5G SA"]
_SERVICES = ["Data", "Voice", "SMS", "Roaming", "Content/TV", "IoT Telemetry"]
_SITE_TYPES = ["Macro Cell", "Small Cell", "DAS / IBS", "Fibre CO"]
_SEGMENTS = ["SEG-PREMIUM", "SEG-FAMILY", "SEG-YOUNG", "SEG-VALUE", "SEG-SME",
             "SEG-ENTERPRISE", "SEG-IOT"]


def _demo_headline() -> pd.DataFrame:
    return pd.DataFrame([{"revenue": 58_420_000, "gross_profit": 39_180_000,
                          "data_pb": 41.8, "margin_pct": 0.671,
                          "avg_latency_ms": 26.4, "drop_rate": 0.014}])


def _demo_trend() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(7)
    hours = pd.date_range(end=pd.Timestamp.utcnow().floor("h"), periods=72, freq="h")
    # Telco traffic curve: big evening prime-time peak.
    h = hours.hour.to_numpy().astype(float)
    shape = 0.5 + 0.5 * np.exp(-((h - 22) ** 2) / 8.0) + 0.3 * np.exp(-((h - 13) ** 2) / 20.0)
    base = 520000 * shape + rng.normal(0, 30000, 72)
    rev = np.clip(base, 90000, None)
    return pd.DataFrame({"event_hour": hours, "revenue": rev,
                         "gross_profit": rev * 0.67,
                         "margin_pct": np.clip(0.67 + rng.normal(0, 0.02, 72), 0.5, 0.78)})


def _demo_region_mix() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(3)
    rev = np.array([22e6, 12e6, 9e6, 11e6, 6e6]) + rng.normal(0, 8e5, 5)
    return pd.DataFrame({"region": _REGIONS, "revenue": rev,
                         "data_volume_mb": rev * 0.9,
                         "avg_latency_ms": rng.uniform(18, 40, 5),
                         "margin_pct": rng.uniform(0.6, 0.72, 5)})


def _demo_drilldown(brand: str, region: str, channel: str) -> pd.DataFrame:
    """Offline fallback matching DRILL_USAGE columns
    (brand, region, channel_type, revenue, data_volume_mb, avg_latency_ms, margin_pct)."""
    import numpy as np
    rng = np.random.default_rng(41)
    brands = [brand] if brand and brand != "All" else _BRANDS
    regions = [region] if region and region != "All" else _REGIONS
    channels = [channel] if channel and channel != "All" else ["network", "touchpoint"]
    rows = []
    for b in brands:
        for r in regions:
            for ch in channels:
                rev = float(rng.uniform(4e5, 5e6))
                rows.append({"brand": b, "region": r, "channel_type": ch,
                             "revenue": rev, "data_volume_mb": rev * rng.uniform(0.6, 1.2),
                             "avg_latency_ms": float(rng.uniform(15, 55)),
                             "margin_pct": float(rng.uniform(0.55, 0.73))})
    return pd.DataFrame(rows)


def _demo_churn_trend() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(5)
    days = pd.date_range(end=pd.Timestamp.utcnow().normalize(), periods=14, freq="D")
    churn = np.clip(0.021 + np.linspace(0, 0.014, 14) + rng.normal(0, 0.0015, 14), 0.005, 0.08)
    return pd.DataFrame({"event_date": days, "churn_rate": churn,
                         "sessions": rng.integers(80000, 140000, 14),
                         "activations": rng.integers(3000, 9000, 14),
                         "avg_csat": np.clip(7.6 - np.linspace(0, 0.6, 14), 6, 9)})


def _demo_pulse() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(11)
    rows = []
    rows.append({"region": "España", "brand": "FUSION", "service_type": "Data",
                 "rev_15m": 184000, "data_15m": 9_800_000, "latency_15m": 14.2,
                 "sessions_15m": 4200, "rev_prev": 61000,
                 "rev_change_pct": 2.01, "sessions_delta": 2600})
    for _ in range(12):
        rows.append({"region": rng.choice(_REGIONS), "brand": rng.choice(_BRANDS),
                     "service_type": rng.choice(_SERVICES),
                     "rev_15m": float(rng.uniform(8000, 60000)),
                     "data_15m": float(rng.uniform(1e5, 4e6)),
                     "latency_15m": float(rng.uniform(10, 90)),
                     "sessions_15m": int(rng.integers(200, 3000)),
                     "rev_prev": float(rng.uniform(8000, 60000)),
                     "rev_change_pct": float(rng.uniform(-0.4, 0.6)),
                     "sessions_delta": int(rng.integers(-600, 900))})
    return pd.DataFrame(rows)


def _demo_segments() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(2)
    offers = rng.integers(40000, 200000, len(_SEGMENTS))
    act = rng.uniform(0.03, 0.09, len(_SEGMENTS))
    churn = rng.uniform(0.01, 0.06, len(_SEGMENTS))
    return pd.DataFrame({"segment_id": _SEGMENTS, "offers": offers,
                         "considered": offers * 0.35,
                         "activations": offers * act, "churn_signals": offers * churn * 0.1,
                         "avg_csat": rng.uniform(6.5, 8.8, len(_SEGMENTS)),
                         "activation_rate": act, "churn_rate": churn})


def _demo_nba_offers() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(9)
    n = 12
    return pd.DataFrame({
        "brand": rng.choice(_BRANDS, n),
        "service_family": rng.choice(["Convergent", "Mobile Postpaid", "Fibre / Home"], n),
        "plan_id": [f"PLAN-{rng.integers(1,999999):07d}" for _ in range(n)],
        "arpu_band": rng.choice(["premium", "core"], n),
        "throughput_mbps": rng.uniform(120, 640, n),
        "latency_ms": rng.uniform(8, 28, n), "region": rng.choice(_REGIONS, n)})


def _demo_segment_brand() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(4)
    rows = []
    for s in _SEGMENTS[:5]:
        for b in _BRANDS:
            rows.append({"segment_id": s, "brand_affinity": b,
                         "propensity_score": float(rng.uniform(0.1, 0.8)),
                         "activation_rate": float(rng.uniform(0.02, 0.09)),
                         "consideration_rate": float(rng.uniform(0.2, 0.5)),
                         "churn_rate": float(rng.uniform(0.005, 0.06)),
                         "avg_csat": float(rng.uniform(6.5, 8.8)),
                         "sessions": int(rng.integers(2000, 40000))})
    return pd.DataFrame(rows)


def _demo_top_traffic() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(51)
    n = 12
    return pd.DataFrame({
        "site_id": [f"SITE-{rng.integers(1,999999):06d}" for _ in range(n)],
        "region": rng.choice(_REGIONS, n), "site_type": rng.choice(_SITE_TYPES, n),
        "max_tech": rng.choice(_TECHS, n),
        "data_mb_1d": np.sort(rng.uniform(2e6, 4e7, n))[::-1],
        "sessions_1d": np.sort(rng.integers(5000, 90000, n))[::-1],
        "utilization_pct": rng.uniform(0.4, 0.95, n)})


def _demo_congested() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(13)
    n = 12
    return pd.DataFrame({
        "site_id": [f"SITE-{rng.integers(1,999999):06d}" for _ in range(n)],
        "region": ["Latam Norte"] * n, "site_type": rng.choice(_SITE_TYPES, n),
        "max_tech": rng.choice(_TECHS, n), "utilization_pct": rng.uniform(0.85, 0.99, n),
        "avg_latency_ms": rng.uniform(60, 180, n), "packet_loss_pct": rng.uniform(2, 9, n),
        "sessions_1d": rng.integers(8000, 60000, n),
        "congestion_flag": ["congested"] * n})


def _demo_capacity_risk() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(17)
    n = 12
    return pd.DataFrame({
        "site_id": [f"SITE-{rng.integers(1,999999):06d}" for _ in range(n)],
        "region": rng.choice(_REGIONS, n), "site_type": rng.choice(_SITE_TYPES, n),
        "max_tech": rng.choice(_TECHS, n), "utilization_pct": rng.uniform(0.85, 0.98, n),
        "capacity_gbps": rng.uniform(3, 40, n), "active_connections": rng.integers(2000, 30000, n),
        "avg_latency_ms": rng.uniform(40, 140, n)})


def _demo_low_availability() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(19)
    n = 12
    return pd.DataFrame({
        "site_id": [f"SITE-{rng.integers(1,999999):06d}" for _ in range(n)],
        "region": rng.choice(_REGIONS, n), "site_type": rng.choice(_SITE_TYPES, n),
        "max_tech": rng.choice(_TECHS, n), "availability_pct": rng.uniform(0.9, 0.994, n),
        "packet_loss_pct": rng.uniform(1, 8, n), "utilization_pct": rng.uniform(0.6, 0.95, n),
        "avg_latency_ms": rng.uniform(30, 120, n)})


def _demo_site_lookup() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(29)
    n = 16
    return pd.DataFrame({
        "site_id": [f"SITE-{rng.integers(1,999999):06d}" for _ in range(n)],
        "region": rng.choice(_REGIONS, n), "site_type": rng.choice(_SITE_TYPES, n),
        "max_tech": rng.choice(_TECHS, n), "utilization_pct": rng.uniform(0.3, 0.98, n),
        "avg_latency_ms": rng.uniform(9, 120, n),
        "congestion_flag": rng.choice(["healthy", "at_capacity", "congested"], n),
        "avg_throughput_mbps": rng.uniform(20, 600, n)})


def _demo_ops_region() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(23)
    pressure = np.array([0.34, 0.41, 0.38, 0.78, 0.44])
    return pd.DataFrame({"region": _REGIONS, "nodes": rng.integers(6, 12, 5),
                         "avg_sla_risk": pressure * 0.9, "max_sla_risk": np.clip(pressure + 0.15, 0, 1),
                         "total_open_tickets": (pressure * 42000).astype(int),
                         "avg_labor_pressure": pressure * 0.8, "avg_traffic_pressure": pressure * 0.85,
                         "avg_sla_met_pct": np.clip(1 - pressure, 0.3, 0.99),
                         "avg_mttr_hours": 4 + pressure * 14, "pressure_index": pressure})


def _demo_ops_nodes() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(29)
    n = 16
    return pd.DataFrame({
        "node_id": [f"OPS-{i:04d}" for i in range(n)],
        "node_type": rng.choice(["RAN Cluster", "Core Network", "Fibre Provisioning",
                                 "Field Service", "NOC / SOC"], n),
        "region": rng.choice(_REGIONS, n), "open_tickets": rng.integers(0, 12000, n),
        "labor_pressure": rng.uniform(0.1, 0.95, n), "traffic_pressure": rng.uniform(0.1, 0.95, n),
        "sla_risk": rng.uniform(0.1, 0.95, n), "sla_met_pct": rng.uniform(0.4, 0.98, n),
        "mttr_hours": rng.uniform(1, 24, n)})


def _demo_campaigns() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(31)
    n = 14
    flag = ["on_plan"] * n
    flag[3] = "underperforming"
    return pd.DataFrame({
        "campaign_id": [f"CMP-{i:04d}" for i in range(n)],
        "campaign_type": rng.choice(["5G Upsell", "Convergence Cross-sell", "Retention / Win-back"], n),
        "audience_segment": rng.choice(["SEG-PREMIUM", "SEG-VALUE", "SEG-YOUNG"], n),
        "channel_id": rng.choice(["APP-VIEWO", "WEB-SELFCARE", "CALL-CENTER"], n),
        "brand": rng.choice(_BRANDS, n), "exposures": rng.integers(50000, 800000, n),
        "clicks": rng.integers(3000, 40000, n), "activations": rng.integers(200, 4000, n),
        "ctr": rng.uniform(0.03, 0.07, n), "cvr": rng.uniform(0.01, 0.06, n),
        "cvr_vs_type_pct": rng.uniform(-0.7, 0.4, n), "performance_flag": flag,
        "attributed_arpu_uplift": rng.uniform(50000, 900000, n)})


def _demo_campaign_audience() -> pd.DataFrame:
    import numpy as np
    rng = np.random.default_rng(37)
    segs = ["SEG-PREMIUM", "SEG-VALUE", "SEG-YOUNG", "SEG-SME", "SEG-ENTERPRISE"]
    return pd.DataFrame({"audience_segment": segs, "exposures": rng.integers(2e5, 1e6, 5),
                         "activations": rng.integers(3000, 30000, 5), "cvr": rng.uniform(0.02, 0.06, 5),
                         "arpu_uplift": rng.uniform(3e5, 2e6, 5)})
