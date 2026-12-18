#!/usr/bin/env python3
"""Synthetic Viewo Telecom telco-estate data generator.

Produces 9 realistic, internally-consistent datasets plus a scripted set of
"storyline events" that create dramatic moments for the demo. Output is Parquet
(one folder per table) under data_gen/output/ by default.

Domain: a converged telco (mobile + fibre + TV + B2B/IoT) with a real-time
network estate. Built for the Viewo Telecom executive team, the data spans BOTH
network operations (sites, cells, radio tech, latency/throughput/congestion)
AND commercial/AI (subscribers, ARPU, churn, campaigns, next-best-action).

Design goals:
  * REALISM: diurnal traffic, brand/region/segment affinities, tech-aware
    throughput, congestion-driven latency, churn hazard, coherent joins.
  * SCALE: NumPy-vectorized; the "demo" profile generates in ~1-2 min locally.
  * REPRODUCIBILITY: a single --seed drives everything.
  * STORYLINE: last-15-min data surge, localized network degradation,
    underperforming campaign, churn spike, service-ops disruption, ARPU dilution,
    5G attach drop.

Output tables:
    plan_catalog, network_site_dimension, channel_dimension,
    usage_cdr_facts, subscriber_activity_events, network_health_snapshot,
    campaign_events, service_ops_signals, nba_features

Usage:
    python -m data_gen.generate --scale demo --seed 42
    python -m data_gen.generate --scale small --out data_gen/output
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# Allow running both as module and as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.loader import load, scale_profile  # noqa: E402
from data_gen import model as M  # noqa: E402

RNG_GLOBAL: np.random.Generator | None = None


def _rng() -> np.random.Generator:
    assert RNG_GLOBAL is not None, "generator not seeded"
    return RNG_GLOBAL


# ---------------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------------
def gen_plan_catalog(n: int, cfg: dict) -> pd.DataFrame:
    """The rate-plan catalog, one row per sellable plan variant."""
    rng = _rng()
    brands = cfg["brands"]
    brand_codes = [b["code"] for b in brands]
    brand_w = np.array([b["weight"] for b in brands])
    brand_w = brand_w / brand_w.sum()
    price_idx = {b["code"]: b["price_index"] for b in brands}

    fams = list(M.SERVICE_FAMILIES.keys())
    fam_w = np.array([M.FAMILY_WEIGHTS[c] for c in fams])
    fam_w = fam_w / fam_w.sum()

    b = rng.choice(brand_codes, size=n, p=brand_w)
    fam = rng.choice(fams, size=n, p=fam_w)
    tier = np.array([rng.choice(M.SERVICE_FAMILIES[f]) for f in fam])
    device = rng.choice(M.DEVICE_TIERS, size=n)

    band = rng.choice(M.ARPU_BANDS, size=n, p=M.ARPU_BAND_WEIGHTS)
    # Monthly ARPU: band midpoint * brand index * noise.
    band_eur = np.array([M.ARPU_BAND_EUR[x] for x in band])
    bidx = np.array([price_idx[x] for x in b])
    monthly_arpu = np.round(band_eur * bidx * rng.uniform(0.85, 1.35, n), 2)

    # Data allowance (GB), higher tiers / 5G plans get more; -1 = unlimited.
    unlimited = rng.random(n) < 0.34
    data_gb = np.where(unlimited, -1.0,
                       np.round(np.clip(rng.lognormal(3.0, 0.7, n), 1, 300), 0))

    lifecycle = rng.choice(M.LIFECYCLE, size=n, p=M.LIFECYCLE_WEIGHTS)
    contract_months = rng.choice([0, 12, 18, 24, 36], size=n, p=[0.22, 0.20, 0.18, 0.34, 0.06])

    plan_id = np.array([f"PLAN-{i:07d}" for i in range(1, n + 1)])
    family_code = np.array([f"FAM-{(i // 4):06d}" for i in range(1, n + 1)])  # ~4 tiers/family

    df = pd.DataFrame({
        "plan_id": plan_id,
        "family_code": family_code,
        "brand": b,
        "service_family": fam,
        "plan_tier": tier,
        "device_tier": device,
        "monthly_arpu": monthly_arpu,
        "arpu_band": band,
        "data_allowance_gb": data_gb,
        "contract_months": contract_months,
        "lifecycle_status": lifecycle,
        "is_5g_enabled": rng.random(n) < 0.58,
        "esim_capable": rng.random(n) < 0.66,
    })
    return df


def gen_network_site_dimension(n: int, cfg: dict) -> pd.DataFrame:
    """The physical/logical network estate, radio + fixed access sites."""
    rng = _rng()
    geo = cfg["geography"]
    flat = []
    for g in geo:
        for country, cities in g["countries"].items():
            for city in cities:
                flat.append((g["region"], country, city))
    idx = rng.integers(0, len(flat), size=n)

    region = np.array([flat[i][0] for i in idx])
    country = np.array([flat[i][1] for i in idx])
    city = np.array([flat[i][2] for i in idx])

    site_type = rng.choice(M.SITE_TYPES, size=n, p=M.SITE_TYPE_WEIGHTS)
    morphology = rng.choice(M.SITE_MORPHOLOGY, size=n)
    # Capacity (Gbps aggregate) scales with site type + morphology density.
    type_cap = {"Macro Cell": 8.0, "Small Cell": 3.0, "DAS / IBS": 5.0,
                "Fibre CO": 40.0, "Data Center Edge": 100.0}
    morph_mult = {"Dense Urban": 1.4, "Urban": 1.2, "Suburban": 1.0,
                  "Rural": 0.6, "Highway/Transit": 0.9}
    cap = np.array([type_cap[t] for t in site_type]) * \
        np.array([morph_mult[m] for m in morphology]) * rng.uniform(0.8, 1.3, n)

    # Radio tech supported at the site (max tier).
    max_tech = rng.choice(M.NETWORK_TECH, size=n, p=M.NETWORK_TECH_WEIGHTS)
    is_5g = np.isin(max_tech, ["5G NSA", "5G SA"])

    site_id = np.array([f"SITE-{i:06d}" for i in range(1, n + 1)])

    df = pd.DataFrame({
        "location_id": site_id,       # unified location key (analogue of stores)
        "site_id": site_id,
        "region": region,
        "country": country,
        "city": city,
        "site_type": site_type,
        "morphology": morphology,
        "max_tech": max_tech,
        "is_5g_site": is_5g,
        "capacity_gbps": np.round(cap, 2),
        "sectors": rng.integers(1, 7, size=n),
        "channel_type": "network",
    })
    return df


def gen_channel_dimension(cfg: dict) -> pd.DataFrame:
    """Commercial + care touchpoints (app, web, store, call center, ...)."""
    rows = []
    for ch in M.CHANNELS:
        rows.append({
            "location_id": ch["channel_id"],
            "site_id": None,
            "region": ch["region_scope"],
            "country": None,
            "city": None,
            "site_type": ch["platform"],
            "morphology": ch["kind"],
            "max_tech": None,
            "is_5g_site": False,
            "capacity_gbps": None,
            "sectors": None,
            "channel_type": "touchpoint",
            "platform": ch["platform"],
            "kind": ch["kind"],
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Time helpers + demand shaping
# ---------------------------------------------------------------------------
def _diurnal_weight(hours: np.ndarray) -> np.ndarray:
    """Network traffic curve: low overnight, daytime plateau, big evening peak
    (prime-time streaming ~21-23h)."""
    h = hours.astype(float)
    daytime = np.exp(-((h - 13) ** 2) / 18.0)
    evening = np.exp(-((h - 22) ** 2) / 5.0)
    base = 0.06 + 0.45 * daytime + 0.95 * evening
    return base / base.max()


def _weekly_weight(dow: np.ndarray) -> np.ndarray:
    """Mon=0..Sun=6. Weekend data uplift, mild midweek dip."""
    w = np.array([0.95, 0.9, 0.92, 0.96, 1.1, 1.28, 1.22])
    return w[dow]


def _tech_throughput_mbps(tech: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Per-session downlink throughput by radio tech (Mbps), with noise."""
    base = {"2G": 0.2, "3G": 4.0, "4G": 45.0, "4G+": 90.0,
            "5G NSA": 320.0, "5G SA": 640.0}
    b = np.array([base[t] for t in tech])
    return np.round(np.clip(b * rng.uniform(0.4, 1.2, len(tech)), 0.05, 1500), 2)


# ---------------------------------------------------------------------------
# Facts: usage/CDR, activity, network health, campaigns, service-ops
# ---------------------------------------------------------------------------
def gen_usage_cdr_facts(n: int, plans: pd.DataFrame, sites: pd.DataFrame,
                        channels: pd.DataFrame, anchor: datetime, days: int,
                        cfg: dict) -> pd.DataFrame:
    """Usage / CDR fact, one row per billable/measured session. This is the
    workhorse (revenue, data volume, throughput, latency), the huge scan."""
    rng = _rng()
    start = anchor - timedelta(days=days)

    # Plan sampling weighted by lifecycle (active plans generate more usage).
    p_life = plans["lifecycle_status"].map(
        {"new": 1.1, "active": 1.6, "in_contract": 1.4, "out_of_contract": 0.9,
         "at_risk": 0.7, "churning": 0.3}).to_numpy()
    p_weight = p_life / p_life.sum()
    plan_idx = rng.choice(len(plans), size=n, p=p_weight)

    # Attach point: 88% network sites (real traffic), 12% touchpoint events
    # (e.g. TV/content sessions billed through care/app).
    on_network = rng.random(n) < 0.88
    loc = np.empty(n, dtype=object)
    site_idx = rng.integers(0, len(sites), size=n)
    ch_idx = rng.integers(0, len(channels), size=n)
    loc[on_network] = sites["location_id"].to_numpy()[site_idx[on_network]]
    loc[~on_network] = channels["location_id"].to_numpy()[ch_idx[~on_network]]

    # Timestamps: spread across history with diurnal + weekly shaping.
    rand_days = rng.integers(0, days, size=n)
    rand_secs = rng.integers(0, 86400, size=n)
    ts = np.array([start + timedelta(days=int(d), seconds=int(s))
                   for d, s in zip(rand_days, rand_secs)])
    hours = np.array([t.hour for t in ts])
    dows = np.array([t.weekday() for t in ts])
    keep_prob = _diurnal_weight(hours) * _weekly_weight(dows)
    keep_prob = keep_prob / keep_prob.max()
    keep = rng.random(n) < keep_prob
    ts = ts[keep]; hours = hours[keep]; plan_idx = plan_idx[keep]
    loc = loc[keep]; on_network = on_network[keep]
    n = len(ts)

    plan = plans.iloc[plan_idx].reset_index(drop=True)
    monthly_arpu = plan["monthly_arpu"].to_numpy()

    # Service type of this session.
    service = rng.choice(M.USAGE_SERVICES, size=n, p=M.USAGE_SERVICE_WEIGHTS)

    # Radio tech attached (5G-enabled plans skew higher).
    plan_5g = plan["is_5g_enabled"].to_numpy()
    tech = rng.choice(M.NETWORK_TECH, size=n, p=M.NETWORK_TECH_WEIGHTS)
    # Upgrade some sessions on 5G-enabled plans to 5G tech.
    up_mask = plan_5g & (rng.random(n) < 0.5) & ~np.isin(tech, ["5G NSA", "5G SA"])
    tech = np.where(up_mask, rng.choice(["5G NSA", "5G SA"], n, p=[0.7, 0.3]), tech)

    throughput = _tech_throughput_mbps(tech, rng)

    # Data volume (MB): data/content sessions carry real volume; voice/SMS ~0.
    is_data = np.isin(service, ["Data", "Content/TV", "Roaming", "IoT Telemetry"])
    data_mb = np.where(is_data,
                       np.round(np.clip(rng.lognormal(4.2, 1.1, n), 0.1, 60000), 2),
                       np.round(rng.uniform(0, 0.5, n), 2))

    # Session duration (seconds): voice longer, data variable.
    is_voice = service == "Voice"
    duration = np.where(is_voice, rng.integers(20, 2400, n),
                np.where(service == "SMS", np.ones(n, dtype=int),
                         rng.integers(5, 3600, n)))

    # Latency (ms): floor by tech, inflated by nothing here (congestion is
    # modeled in the health snapshot / storyline). Lower = better.
    tech_latency = {"2G": 300, "3G": 120, "4G": 42, "4G+": 30,
                    "5G NSA": 18, "5G SA": 9}
    lat_base = np.array([tech_latency[t] for t in tech])
    latency_ms = np.round(np.clip(lat_base * rng.uniform(0.7, 1.5, n), 3, 800), 1)

    # Revenue attributed to this session: metered fraction of monthly ARPU +
    # roaming/overage premiums. Kept small per-session (many sessions/month).
    base_rev = monthly_arpu / 900.0  # ~monthly ARPU spread across sessions
    roam_prem = np.where(service == "Roaming", rng.uniform(0.5, 4.0, n), 0.0)
    over_prem = np.where(is_data & (data_mb > 20000), rng.uniform(0.2, 2.0, n), 0.0)
    revenue = np.round(np.clip(base_rev + roam_prem + over_prem, 0.0, None) *
                       rng.uniform(0.6, 1.6, n), 4)

    # Network cost proxy (opex per session) → margin.
    cost = np.round(revenue * rng.uniform(0.18, 0.42, n) + data_mb * 0.00002, 4)
    gross_profit = np.round(revenue - cost, 4)

    # Dropped / failed session flag (QoS): worse on 2G/3G + congested.
    drop_base = np.where(np.isin(tech, ["2G", "3G"]), 0.06, 0.012)
    dropped = (rng.random(n) < drop_base).astype(int)

    df = pd.DataFrame({
        "event_ts": ts,
        "plan_id": plan["plan_id"].to_numpy(),
        "location_id": loc,
        "channel_type": np.where(on_network, "network", "touchpoint"),
        "service_type": service,
        "network_tech": tech,
        "data_volume_mb": data_mb,
        "session_seconds": duration,
        "throughput_mbps": throughput,
        "latency_ms": latency_ms,
        "dropped_session": dropped,
        "revenue": revenue,
        "gross_profit": gross_profit,
        "brand": plan["brand"].to_numpy(),
        "service_family": plan["service_family"].to_numpy(),
    })
    return df


def gen_subscriber_activity_events(n: int, plans: pd.DataFrame,
                                   channels: pd.DataFrame, sites: pd.DataFrame,
                                   anchor: datetime, days: int,
                                   cfg: dict) -> pd.DataFrame:
    """Digital / care activity, self-care app sessions, care contacts, and the
    commercial funnel (offer views → adds → activations). Also carries churn
    signals per segment. Analogue of retail behavior events."""
    rng = _rng()
    start = anchor - timedelta(days=days)
    segs = M.SEGMENTS
    seg_ids = [s["segment_id"] for s in segs]
    seg_prop = {s["segment_id"]: s["propensity"] for s in segs}
    seg_churn = {s["segment_id"]: s["churn_base"] for s in segs}

    seg = rng.choice(seg_ids, size=n)
    ch_idx = rng.integers(0, len(channels), size=n)
    channel = channels["location_id"].to_numpy()[ch_idx]
    # Use the SAME fine-grained regions as usage/sites so funnel/churn queries
    # join cleanly with the rest of the estate.
    fine_regions = sites["region"].unique()
    region = rng.choice(fine_regions, size=n)

    plan_idx = rng.integers(0, len(plans), size=n)
    plan = plans.iloc[plan_idx].reset_index(drop=True)
    brand_affinity = plan["brand"].to_numpy()

    rand_days = rng.integers(0, days, size=n)
    rand_secs = rng.integers(0, 86400, size=n)
    ts = np.array([start + timedelta(days=int(d), seconds=int(s))
                   for d, s in zip(rand_days, rand_secs)])
    hours = np.array([t.hour for t in ts])
    keep = rng.random(n) < _diurnal_weight(hours)
    ts = ts[keep]; hours = hours[keep]; seg = seg[keep]; channel = channel[keep]
    region = region[keep]; brand_affinity = brand_affinity[keep]
    plan = plan.iloc[keep].reset_index(drop=True)
    n = len(ts)

    prop = np.array([seg_prop[s] for s in seg])
    # Commercial funnel on care/digital: offers seen → considered → activated.
    offers_seen = rng.integers(1, 10, size=n)
    offers_considered = rng.binomial(offers_seen, np.clip(prop * 0.6, 0.02, 0.7))
    activations = rng.binomial(np.maximum(offers_considered, 0), np.clip(prop, 0.02, 0.7))
    dropped_journey = ((offers_considered > 0) & (activations == 0)).astype(int)
    session_seconds = rng.integers(20, 1200, size=n)

    # Care contact type + a satisfaction (CSAT / NPS-ish) score.
    contact_reason = rng.choice(
        ["billing", "network_issue", "upgrade", "roaming", "general", "cancellation"],
        size=n, p=[0.24, 0.22, 0.16, 0.08, 0.22, 0.08])
    csat = np.round(np.clip(rng.normal(7.6, 1.8, n), 0, 10), 1)
    # Cancellation / network_issue contacts drag CSAT down.
    csat = np.where(np.isin(contact_reason, ["cancellation", "network_issue"]),
                    np.clip(csat - rng.uniform(1.5, 3.5, n), 0, 10), csat)

    # Churn signal for the session's subscriber (segment hazard + reason bump).
    base_churn = np.array([seg_churn[s] for s in seg])
    churn_bump = np.where(contact_reason == "cancellation", 0.25,
                  np.where(contact_reason == "network_issue", 0.06, 0.0))
    churn_prob = np.clip(base_churn * 4 + churn_bump, 0, 0.95)
    churn_signal = (rng.random(n) < churn_prob).astype(int)

    df = pd.DataFrame({
        "event_ts": ts,
        "segment_id": seg,
        "region": region,
        "channel_id": channel,
        "brand_affinity": brand_affinity,
        "plan_id": plan["plan_id"].to_numpy(),
        "offers_seen": offers_seen,
        "offers_considered": offers_considered,
        "activations": activations,
        "dropped_journey": dropped_journey,
        "session_seconds": session_seconds,
        "contact_reason": contact_reason,
        "csat_score": csat,
        "churn_signal": churn_signal,
        "device": rng.choice(["mobile", "desktop", "tablet"], size=n, p=[0.74, 0.2, 0.06]),
    })
    return df


def gen_network_health_snapshot(sites: pd.DataFrame, plans: pd.DataFrame,
                                anchor: datetime, cfg: dict,
                                sample_sites: int = 800) -> pd.DataFrame:
    """Latest network-health position per (site, service window). Serving is
    read-heavy: we store the CURRENT snapshot the command center reads for
    real-time network decisions (congestion, latency, availability)."""
    rng = _rng()
    smp = sites.sample(min(sample_sites, len(sites)),
                       random_state=int(rng.integers(1e6)))
    m = len(smp)

    site_ids = smp["location_id"].to_numpy()
    region = smp["region"].to_numpy()
    site_type = smp["site_type"].to_numpy()
    morphology = smp["morphology"].to_numpy()
    max_tech = smp["max_tech"].to_numpy()
    capacity = smp["capacity_gbps"].to_numpy()

    # Utilization (0..1): dense urban runs hotter.
    morph_load = {"Dense Urban": 0.72, "Urban": 0.6, "Suburban": 0.45,
                  "Rural": 0.3, "Highway/Transit": 0.55}
    util = np.clip(np.array([morph_load[m_] for m_ in morphology]) +
                   rng.normal(0, 0.12, m), 0.05, 0.99)

    # Active connections scale with capacity + utilization.
    active_conns = (capacity * util * rng.uniform(180, 420, m)).astype(int)

    # Latency (ms) rises with utilization; 5G sites are lower baseline.
    tech_floor = np.where(np.isin(max_tech, ["5G NSA", "5G SA"]), 10.0,
                 np.where(np.isin(max_tech, ["4G", "4G+"]), 32.0, 90.0))
    latency = np.round(tech_floor * (1 + 2.4 * np.maximum(util - 0.6, 0)) *
                       rng.uniform(0.9, 1.2, m), 1)

    # Throughput per connection degrades as utilization saturates.
    peak_tp = np.where(np.isin(max_tech, ["5G NSA", "5G SA"]), 500.0,
              np.where(np.isin(max_tech, ["4G", "4G+"]), 80.0, 12.0))
    throughput = np.round(peak_tp * (1 - 0.7 * np.maximum(util - 0.5, 0)) *
                          rng.uniform(0.8, 1.1, m), 1)

    packet_loss = np.round(np.clip(0.05 + 3.0 * np.maximum(util - 0.75, 0) +
                                   rng.normal(0, 0.1, m), 0, 12), 3)
    availability = np.round(np.clip(1 - 0.02 * np.maximum(util - 0.85, 0) * 10 -
                                    rng.exponential(0.003, m), 0.9, 0.99999), 5)

    # Congestion risk classification.
    risk = np.where(util >= 0.9, "congested",
           np.where(util >= 0.78, "at_capacity",
           np.where(availability < 0.995, "degraded", "healthy")))

    # Energy (kWh/day) proxy, relevant to the sustainability narrative.
    energy = np.round(capacity * rng.uniform(2.0, 4.0, m) * (0.5 + util), 1)

    df = pd.DataFrame({
        "snapshot_ts": anchor,
        "site_id": site_ids,
        "location_id": site_ids,
        "region": region,
        "site_type": site_type,
        "morphology": morphology,
        "max_tech": max_tech,
        "capacity_gbps": capacity,
        "utilization_pct": np.round(util, 4),
        "active_connections": active_conns,
        "avg_latency_ms": latency,
        "avg_throughput_mbps": throughput,
        "packet_loss_pct": packet_loss,
        "availability_pct": availability,
        "energy_kwh_day": energy,
        "congestion_flag": risk,
    })
    return df


def gen_campaign_events(plans: pd.DataFrame, anchor: datetime, days: int,
                        cfg: dict, n_campaigns: int = 42) -> pd.DataFrame:
    rng = _rng()
    segs = [s["segment_id"] for s in M.SEGMENTS]
    channels = [c["channel_id"] for c in M.CHANNELS]
    rows = []
    for i in range(n_campaigns):
        arche = rng.choice(M.CAMPAIGN_TYPES)
        cid = f"CMP-{i:04d}"
        audience = rng.choice(segs)
        channel = rng.choice(channels)
        brand = rng.choice([b["code"] for b in cfg["brands"]])
        launch = anchor - timedelta(days=int(rng.integers(0, days)), hours=int(rng.integers(0, 24)))
        sends = int(rng.integers(20000, 900000))
        ctr = np.clip(arche["base_ctr"] * rng.uniform(0.7, 1.3), 0.005, 0.2)
        cvr = np.clip(arche["base_cvr"] * rng.uniform(0.7, 1.3), 0.003, 0.15)
        exposures = int(sends * rng.uniform(0.82, 0.98))
        clicks = int(exposures * ctr)
        activations = int(clicks * cvr)
        # Attributed ARPU uplift (monthly EUR) from activations.
        arpu_uplift = round(activations * rng.uniform(8, 45), 2)
        rows.append({
            "campaign_id": cid,
            "campaign_type": arche["type"],
            "audience_segment": audience,
            "channel_id": channel,
            "brand": brand,
            "launch_ts": launch,
            "sends": sends,
            "exposures": exposures,
            "clicks": clicks,
            "activations": activations,
            "ctr": round(clicks / max(exposures, 1), 4),
            "cvr": round(activations / max(clicks, 1), 4),
            "attributed_arpu_uplift": arpu_uplift,
        })
    return pd.DataFrame(rows)


def gen_service_ops_signals(sites: pd.DataFrame, anchor: datetime, cfg: dict,
                            n_nodes: int = 48) -> pd.DataFrame:
    """Network + field-service operational units and their pressure/backlog.
    Analogue of retail fulfillment nodes, the ops estate the NOC watches."""
    rng = _rng()
    regions = sorted(sites["region"].unique().tolist())
    rows = []
    for i in range(n_nodes):
        region = rng.choice(regions)
        ntype = rng.choice(M.SERVICE_OPS_NODE_TYPES)
        open_tickets = int(rng.integers(0, 4200))
        labor = round(np.clip(rng.normal(0.5, 0.2), 0.05, 0.98), 3)
        traffic_pressure = round(np.clip(rng.normal(0.45, 0.22), 0.05, 0.99), 3)
        sla_risk = round(np.clip(0.3 * labor + 0.4 * traffic_pressure + rng.normal(0, 0.08), 0.02, 0.99), 3)
        rows.append({
            "node_id": f"OPS-{i:04d}",
            "node_type": ntype,
            "region": region,
            "open_tickets": open_tickets,
            "labor_pressure": labor,
            "traffic_pressure": traffic_pressure,
            "sla_risk": sla_risk,
            "sla_met_pct": round(np.clip(1 - sla_risk + rng.normal(0, 0.03), 0.3, 0.995), 3),
            "mttr_hours": round(np.clip(rng.normal(4.5, 2.0) + sla_risk * 6, 0.5, 48), 2),
            "snapshot_ts": anchor,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Storyline: scripted dramatic moments injected into the last window
# ---------------------------------------------------------------------------
def inject_storyline(usage: pd.DataFrame, activity: pd.DataFrame,
                     health: pd.DataFrame, campaigns: pd.DataFrame,
                     ops: pd.DataFrame, plans: pd.DataFrame,
                     sites: pd.DataFrame, anchor: datetime, cfg: dict) -> dict:
    """Mutates the frames in place and returns a manifest of the events for docs
    and the app's 'what changed' lens. Everything is anchored to `anchor` so the
    drama always lands in the last 15 min / last hour / last day."""
    rng = _rng()
    s = cfg["storyline"]
    events = []

    # 1) DATA-TRAFFIC SURGE, last 15 minutes, one brand+region+service.
    spike_plans = plans[(plans["brand"] == s["spike_brand"]) &
                        (plans["is_5g_enabled"])]["plan_id"]
    spike_plans = spike_plans.sample(min(30, len(spike_plans)), random_state=1).tolist() or \
        plans[plans["brand"] == s["spike_brand"]]["plan_id"].head(30).tolist()
    spike_sites = sites[(sites["region"] == s["spike_region"]) &
                        (sites["is_5g_site"])]["location_id"].tolist() or \
        sites[sites["region"] == s["spike_region"]]["location_id"].tolist()
    n_spike = 1200
    spike_ts = [anchor - timedelta(seconds=int(rng.integers(0, 900))) for _ in range(n_spike)]
    spike_tech = rng.choice(["5G NSA", "5G SA"], n_spike, p=[0.6, 0.4])
    spike_rows = pd.DataFrame({
        "event_ts": spike_ts,
        "plan_id": rng.choice(spike_plans, n_spike),
        "location_id": rng.choice(spike_sites or sites["location_id"].tolist(), n_spike),
        "channel_type": "network",
        "service_type": s["spike_service"],
        "network_tech": spike_tech,
    })
    pmap = plans.set_index("plan_id")
    spike_rows["data_volume_mb"] = np.round(rng.lognormal(6.0, 0.6, n_spike), 2)  # heavy streaming
    spike_rows["session_seconds"] = rng.integers(300, 5400, n_spike)
    spike_rows["throughput_mbps"] = _tech_throughput_mbps(spike_tech, rng)
    spike_rows["latency_ms"] = np.round(rng.uniform(9, 22, n_spike), 1)
    spike_rows["dropped_session"] = 0
    arpu = pmap.loc[spike_rows["plan_id"], "monthly_arpu"].to_numpy()
    spike_rows["revenue"] = np.round(arpu / 900.0 * rng.uniform(0.8, 1.6, n_spike), 4)
    spike_rows["gross_profit"] = np.round(spike_rows["revenue"] * 0.7, 4)
    spike_rows["brand"] = s["spike_brand"]
    spike_rows["service_family"] = pmap.loc[spike_rows["plan_id"], "service_family"].to_numpy()
    usage = pd.concat([usage, spike_rows[usage.columns]], ignore_index=True)
    events.append({"type": "data_surge", "window": "last_15_min",
                   "brand": s["spike_brand"], "region": s["spike_region"],
                   "service": s["spike_service"], "extra_sessions": n_spike,
                   "narrative": f"{s['spike_brand']} {s['spike_service']} traffic surged on 5G in "
                                f"{s['spike_region']} in the last 15 minutes."})

    # 2) LOCALIZED NETWORK DEGRADATION, push utilization/latency up for a region.
    deg_region = s["degradation_region"]
    hmask = health["region"] == deg_region
    if hmask.sum() < 5:
        hmask = health.index.isin(health.sample(min(40, len(health)), random_state=2).index)
    health.loc[hmask, "utilization_pct"] = np.clip(
        health.loc[hmask, "utilization_pct"] + 0.28, 0, 0.999)
    health.loc[hmask, "avg_latency_ms"] = np.round(
        health.loc[hmask, "avg_latency_ms"] * rng.uniform(2.0, 3.2, hmask.sum()), 1)
    health.loc[hmask, "packet_loss_pct"] = np.clip(
        health.loc[hmask, "packet_loss_pct"] + rng.uniform(1.5, 5.0, hmask.sum()), 0, 15)
    health.loc[hmask, "avg_throughput_mbps"] = np.round(
        health.loc[hmask, "avg_throughput_mbps"] * 0.45, 1)
    health.loc[hmask, "congestion_flag"] = "congested"
    events.append({"type": "network_degradation", "window": "now", "region": deg_region,
                   "sites_affected": int(hmask.sum()),
                   "narrative": f"Cells across {deg_region} are congested, latency and packet "
                                f"loss spiking exactly as traffic surges elsewhere."})

    # 3) UNDERPERFORMING CAMPAIGN, one recent campaign tanks its CVR.
    recent = campaigns.sort_values("launch_ts").tail(8)
    victim = recent.sample(1, random_state=3).index[0]
    campaigns.loc[victim, "cvr"] = round(campaigns.loc[victim, "cvr"] * 0.28, 4)
    campaigns.loc[victim, "activations"] = int(campaigns.loc[victim, "clicks"] *
                                               campaigns.loc[victim, "cvr"])
    campaigns.loc[victim, "attributed_arpu_uplift"] = round(
        campaigns.loc[victim, "activations"] * 20, 2)
    events.append({"type": "campaign_underperform", "window": "last_day",
                   "campaign_id": campaigns.loc[victim, "campaign_id"],
                   "audience": campaigns.loc[victim, "audience_segment"],
                   "narrative": f"Campaign {campaigns.loc[victim, 'campaign_id']} "
                                f"({campaigns.loc[victim, 'campaign_type']}) is activating "
                                f"~72% below plan for {campaigns.loc[victim, 'audience_segment']}."})

    # 4) 5G-ATTACH / VALUE DILUTION note (analytical, for the AI narrative).
    events.append({"type": "arpu_dilution", "window": "last_week",
                   "narrative": "Aggressive Viewo Prepay acquisition is diluting blended ARPU "
                                "while stealing gross-adds from Viewo Mobile postpaid."})

    # 5) REGIONAL SERVICE-OPS DISRUPTION, spike SLA risk + tickets for a region.
    sd_region = s["service_disruption_region"]
    omask = ops["region"] == sd_region
    if omask.sum() == 0:
        omask = ops.index.isin(ops.sample(min(6, len(ops)), random_state=4).index)
    ops.loc[omask, "sla_risk"] = np.clip(ops.loc[omask, "sla_risk"] + 0.4, 0, 0.99)
    ops.loc[omask, "open_tickets"] = (
        ops.loc[omask, "open_tickets"] + rng.integers(3000, 9000, omask.sum()))
    ops.loc[omask, "traffic_pressure"] = np.clip(
        ops.loc[omask, "traffic_pressure"] + 0.35, 0, 0.99)
    ops.loc[omask, "sla_met_pct"] = np.clip(
        ops.loc[omask, "sla_met_pct"] - 0.3, 0.2, 0.99)
    ops.loc[omask, "mttr_hours"] = np.round(ops.loc[omask, "mttr_hours"] + rng.uniform(6, 18, omask.sum()), 2)
    events.append({"type": "service_disruption", "window": "now", "region": sd_region,
                   "nodes_affected": int(omask.sum()),
                   "narrative": f"Service-ops nodes in {sd_region} show a sharp ticket backlog and "
                                f"SLA-risk spike, provisioning + repair SLAs at risk."})

    # 6) MARGIN EROSION, roaming/data overage opex outrunning revenue last day.
    md_mask = (usage["event_ts"] >= anchor - timedelta(days=1)) & \
              (usage["service_type"].isin(["Roaming", "Data"]))
    usage.loc[md_mask, "gross_profit"] = np.round(
        usage.loc[md_mask, "gross_profit"] * rng.uniform(0.4, 0.7, md_mask.sum()), 4)
    events.append({"type": "margin_erosion", "window": "last_day",
                   "narrative": "Roaming + data-overage network cost is eroding gross margin "
                                "faster than the revenue lift justifies."})

    # 7) PREMIUM CHURN SPIKE, Premium Convergent churn signals jump last day.
    lmask = (activity["segment_id"] == "SEG-PREMIUM") & \
            (activity["event_ts"] >= anchor - timedelta(days=1))
    activity.loc[lmask, "churn_signal"] = (rng.random(lmask.sum()) < 0.35).astype(int)
    activity.loc[lmask, "contact_reason"] = np.where(
        rng.random(lmask.sum()) < 0.4, "cancellation",
        activity.loc[lmask, "contact_reason"])
    events.append({"type": "churn_spike", "window": "last_day",
                   "segment": "SEG-PREMIUM",
                   "narrative": "Premium Convergent churn signals spiked in the last day "
                                "despite steady usage, a high-value retention red flag."})

    return {"anchor_utc": anchor.isoformat(), "events": events,
            "usage": usage, "activity": activity, "health": health,
            "campaigns": campaigns, "ops": ops}


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def _write(df: pd.DataFrame, out: Path, name: str) -> int:
    dest = out / name
    dest.mkdir(parents=True, exist_ok=True)
    # Coerce timestamps to microseconds: Databricks/Photon read_files() rejects
    # Parquet TIMESTAMP(NANOS) (pandas/pyarrow's default is nanoseconds).
    df.to_parquet(dest / "part-00000.parquet", index=False,
                  coerce_timestamps="us", allow_truncated_timestamps=True)
    return len(df)


def generate_all(scale: str, seed: int, out: Path) -> dict:
    global RNG_GLOBAL
    RNG_GLOBAL = np.random.default_rng(seed)
    cfg = load()
    sp = scale_profile(cfg, scale)
    anchor = datetime.now(timezone.utc).replace(microsecond=0)

    print(f"→ Generating scale='{scale}' seed={seed} anchor={anchor.isoformat()}")

    plans = gen_plan_catalog(sp["subscribers"] // 40 + 200, cfg)  # ~plan variants
    sites = gen_network_site_dimension(sp["network_sites"], cfg)
    channels = gen_channel_dimension(cfg)
    print(f"  plans={len(plans):,} sites={len(sites):,} channels={len(channels)}")

    usage = gen_usage_cdr_facts(int(sp["usage_rows"] * 1.4), plans, sites, channels,
                                anchor, sp["days_history"], cfg)
    activity = gen_subscriber_activity_events(int(sp["activity_events"] * 1.4), plans,
                                              channels, sites, anchor, sp["days_history"], cfg)
    health = gen_network_health_snapshot(sites, plans, anchor, cfg,
                                         sample_sites=min(1000, len(sites)))
    campaigns = gen_campaign_events(plans, anchor, sp["days_history"], cfg)
    ops = gen_service_ops_signals(sites, anchor, cfg)
    print(f"  usage={len(usage):,} activity={len(activity):,} health={len(health):,} "
          f"campaigns={len(campaigns)} ops={len(ops)}")

    story = inject_storyline(usage, activity, health, campaigns, ops,
                             plans, sites, anchor, cfg)
    usage, activity = story["usage"], story["activity"]
    health, campaigns, ops = story["health"], story["campaigns"], story["ops"]

    # Next-best-action features: segment x brand affinity aggregates.
    nba = (activity.groupby(["segment_id", "brand_affinity"])
           .agg(sessions=("segment_id", "size"),
                offers=("offers_seen", "sum"),
                considered=("offers_considered", "sum"),
                activations=("activations", "sum"),
                churn_signals=("churn_signal", "sum"),
                avg_csat=("csat_score", "mean"))
           .reset_index())
    nba["activation_rate"] = np.round(nba["activations"] / nba["offers"].clip(lower=1), 4)
    nba["consideration_rate"] = np.round(nba["considered"] / nba["offers"].clip(lower=1), 4)
    nba["churn_rate"] = np.round(nba["churn_signals"] / nba["sessions"].clip(lower=1), 4)
    nba["avg_csat"] = np.round(nba["avg_csat"], 2)
    nba["propensity_score"] = np.round(
        (nba["activation_rate"] * 0.6 + nba["consideration_rate"] * 0.4).clip(0, 1), 4)

    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    counts["plan_catalog"] = _write(plans, out, "plan_catalog")
    counts["network_site_dimension"] = _write(sites, out, "network_site_dimension")
    counts["channel_dimension"] = _write(channels, out, "channel_dimension")
    counts["usage_cdr_facts"] = _write(usage, out, "usage_cdr_facts")
    counts["subscriber_activity_events"] = _write(activity, out, "subscriber_activity_events")
    counts["network_health_snapshot"] = _write(health, out, "network_health_snapshot")
    counts["campaign_events"] = _write(campaigns, out, "campaign_events")
    counts["service_ops_signals"] = _write(ops, out, "service_ops_signals")
    counts["nba_features"] = _write(nba, out, "nba_features")

    manifest = {
        "generated_utc": anchor.isoformat(),
        "scale": scale,
        "seed": seed,
        "row_counts": counts,
        "storyline": {"anchor_utc": story["anchor_utc"], "events": story["events"]},
    }
    with open(out / "manifest.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, default=str)

    print("✓ Row counts:")
    for k, v in counts.items():
        print(f"    {k:<28} {v:>12,}")
    print(f"✓ Wrote manifest with {len(story['events'])} storyline events → {out/'manifest.json'}")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate synthetic Viewo Telecom telco data.")
    cfg = load()
    ap.add_argument("--scale", default=cfg["default_scale"], choices=list(cfg["scales"].keys()))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "output"))
    args = ap.parse_args()
    generate_all(args.scale, args.seed, Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
