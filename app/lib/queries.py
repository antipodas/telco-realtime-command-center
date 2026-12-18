"""Representative query patterns, the single source of truth used by BOTH the
Streamlit app and the benchmark harness.

Each query is a template string using {c} for the fully-qualified schema prefix
(catalog.schema). Callers render with `.format(c=prefix)` plus named params via
the SQL connector's parameter binding where user input is involved.

Grouped into: EXEC (overview), DRILL (brand/region), PULSE (what changed),
SUBSCRIBER (churn/experience), NETWORK (health/QoS), SERVICE_OPS, CAMPAIGN.
The BENCH_SUITE list at the bottom defines what the benchmark harness measures.

Domain: Viewo Telecom telco estate. The demo positions Databricks + real-time lakehouse
for real-time network + subscriber intelligence to the executive team.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# EXECUTIVE OVERVIEW
# ---------------------------------------------------------------------------
EXEC_KPI_HEADLINE = """
SELECT
  SUM(revenue)                         AS revenue,
  SUM(gross_profit)                    AS gross_profit,
  SUM(data_volume_mb)/1024.0/1024.0    AS data_pb,
  SUM(gross_profit)/NULLIF(SUM(revenue),0)   AS margin_pct,
  AVG(avg_latency_ms)                  AS avg_latency_ms,
  SUM(dropped_sessions)/NULLIF(SUM(sessions),0) AS drop_rate
FROM {c}.g_exec_kpis_hourly
WHERE event_date >= (SELECT MAX(event_date) FROM {c}.g_exec_kpis_hourly) - INTERVAL {days} DAYS
"""

EXEC_REVENUE_TREND = """
SELECT event_hour, SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit,
       SUM(gross_profit)/NULLIF(SUM(revenue),0) AS margin_pct
FROM {c}.g_exec_kpis_hourly
WHERE event_date >= (SELECT MAX(event_date) FROM {c}.g_exec_kpis_hourly) - INTERVAL {days} DAYS
GROUP BY event_hour ORDER BY event_hour
"""

EXEC_REGION_MIX = """
SELECT region, SUM(revenue) AS revenue, SUM(data_volume_mb) AS data_volume_mb,
       AVG(avg_latency_ms) AS avg_latency_ms,
       SUM(gross_profit)/NULLIF(SUM(revenue),0) AS margin_pct
FROM {c}.g_exec_kpis_hourly
WHERE event_date >= (SELECT MAX(event_date) FROM {c}.g_exec_kpis_hourly) - INTERVAL {days} DAYS
GROUP BY region ORDER BY revenue DESC
"""

EXEC_CHURN_TREND = """
SELECT event_date, SUM(churn_signals)/NULLIF(SUM(sessions),0) AS churn_rate,
       SUM(sessions) AS sessions, SUM(activations) AS activations,
       AVG(avg_csat) AS avg_csat
FROM {c}.g_subscriber_funnel
WHERE event_date >= (SELECT MAX(event_date) FROM {c}.g_subscriber_funnel) - INTERVAL {days} DAYS
GROUP BY event_date ORDER BY event_date
"""

# ---------------------------------------------------------------------------
# BRAND / REGION DRILL-DOWN  (parameterized filters)
# ---------------------------------------------------------------------------
DRILL_USAGE = """
SELECT brand, region, channel_type,
       SUM(revenue) AS revenue, SUM(data_volume_mb) AS data_volume_mb,
       AVG(avg_latency_ms) AS avg_latency_ms,
       SUM(gross_profit)/NULLIF(SUM(revenue),0) AS margin_pct
FROM {c}.g_exec_kpis_hourly
WHERE event_date >= (SELECT MAX(event_date) FROM {c}.g_exec_kpis_hourly) - INTERVAL {days} DAYS
  {brand_filter} {region_filter} {channel_filter}
GROUP BY brand, region, channel_type
ORDER BY revenue DESC
"""

# ---------------------------------------------------------------------------
# REAL-TIME PULSE, what changed in the last 15 minutes
# ---------------------------------------------------------------------------
PULSE_MOVERS = """
SELECT region, brand, service_type, rev_15m, data_15m, latency_15m, rev_prev,
       rev_change_pct, sessions_delta
FROM {c}.g_realtime_pulse
WHERE sessions_15m > 0
ORDER BY data_15m DESC
LIMIT 40
"""

PULSE_ANOMALIES = """
SELECT region, brand, service_type, rev_15m, rev_prev, rev_change_pct, sessions_delta
FROM {c}.g_realtime_pulse
WHERE (rev_change_pct > 0.5 OR rev_change_pct IS NULL) AND sessions_15m > 0
ORDER BY data_15m DESC
LIMIT 20
"""

# ---------------------------------------------------------------------------
# SUBSCRIBER, churn, experience, next-best-action
# ---------------------------------------------------------------------------
PERSONA_SEGMENTS = """
SELECT segment_id,
       SUM(offers) AS offers, SUM(considered) AS considered, SUM(activations) AS activations,
       SUM(churn_signals) AS churn_signals, AVG(avg_csat) AS avg_csat,
       SUM(activations)/NULLIF(SUM(offers),0) AS activation_rate,
       SUM(churn_signals)/NULLIF(SUM(sessions),0) AS churn_rate
FROM {c}.g_subscriber_funnel
WHERE event_date >= (SELECT MAX(event_date) FROM {c}.g_subscriber_funnel) - INTERVAL {days} DAYS
  {region_filter}
GROUP BY segment_id ORDER BY activations DESC
"""

# Next-best-action: for a segment's top brand affinities, surface the plans that
# are BOTH high-margin/ARPU AND running on healthy (uncongested) network, a
# fast, selective read (a real-time lakehouse sweet spot).
PERSONA_NBA_OFFERS = """
SELECT h.brand, h.service_family, h.plan_id, h.arpu_band,
       AVG(h.throughput_mbps) AS throughput_mbps,
       AVG(h.latency_ms) AS latency_ms, h.region
FROM {c}.g_usage_enriched h
WHERE h.latency_ms < 30
  AND h.arpu_band IN ('premium','core')
  {brand_filter} {region_filter}
GROUP BY h.brand, h.service_family, h.plan_id, h.arpu_band, h.region
ORDER BY throughput_mbps DESC
LIMIT 25
"""

PERSONA_SEGMENT_BRAND = """
SELECT segment_id, brand_affinity, propensity_score, activation_rate,
       consideration_rate, churn_rate, avg_csat, sessions
FROM {c}.nba_features
ORDER BY propensity_score DESC
LIMIT 40
"""

# ---------------------------------------------------------------------------
# NETWORK HEALTH & QoS INTELLIGENCE
# ---------------------------------------------------------------------------
NET_TOP_TRAFFIC = """
SELECT site_id, region, site_type, max_tech, SUM(data_mb_1d) AS data_mb_1d,
       SUM(sessions_1d) AS sessions_1d, AVG(utilization_pct) AS utilization_pct
FROM {c}.g_network_health
{region_filter}
GROUP BY site_id, region, site_type, max_tech
ORDER BY data_mb_1d DESC LIMIT 25
"""

NET_CONGESTED_HIGH_TRAFFIC = """
SELECT site_id, region, site_type, max_tech, utilization_pct, avg_latency_ms,
       packet_loss_pct, sessions_1d, congestion_flag
FROM {c}.g_network_health
WHERE congestion_flag IN ('congested','at_capacity') AND sessions_1d > 0
  {region_filter}
ORDER BY utilization_pct DESC, avg_latency_ms DESC
LIMIT 30
"""

NET_CAPACITY_AT_RISK = """
SELECT site_id, region, site_type, max_tech, utilization_pct, capacity_gbps,
       active_connections, avg_latency_ms
FROM {c}.g_network_health
WHERE capacity_at_risk_flag = 1
  {region_filter}
ORDER BY utilization_pct DESC, avg_latency_ms DESC
LIMIT 30
"""

NET_LOW_AVAILABILITY = """
SELECT site_id, region, site_type, max_tech, availability_pct, packet_loss_pct,
       utilization_pct, avg_latency_ms
FROM {c}.g_network_health
WHERE availability_pct < 0.995
  {region_filter}
ORDER BY availability_pct ASC LIMIT 30
"""

# Site lookup by attributes (fast, selective, a real-time lakehouse sweet spot)
NET_SITE_LOOKUP = """
SELECT site_id, region, site_type, max_tech, utilization_pct, avg_latency_ms,
       congestion_flag, avg_throughput_mbps
FROM {c}.g_network_health
WHERE 1=1 {brand_filter} {tech_filter} {region_filter}
ORDER BY utilization_pct DESC
LIMIT 100
"""

# ---------------------------------------------------------------------------
# SERVICE OPS (network + field-service operations)
# ---------------------------------------------------------------------------
OPS_REGION = """
SELECT region, nodes, avg_sla_risk, max_sla_risk, total_open_tickets,
       avg_labor_pressure, avg_traffic_pressure, avg_sla_met_pct, avg_mttr_hours,
       pressure_index
FROM {c}.g_service_ops_pressure
ORDER BY pressure_index DESC
"""

OPS_NODES = """
SELECT node_id, node_type, region, open_tickets, labor_pressure,
       traffic_pressure, sla_risk, sla_met_pct, mttr_hours
FROM {c}.g_service_ops_nodes
{region_filter}
ORDER BY sla_risk DESC LIMIT 40
"""

# ---------------------------------------------------------------------------
# CAMPAIGN
# ---------------------------------------------------------------------------
CAMPAIGN_PERF = """
SELECT campaign_id, campaign_type, audience_segment, channel_id, brand,
       exposures, clicks, activations, ctr, cvr, cvr_vs_type_pct,
       performance_flag, attributed_arpu_uplift
FROM {c}.g_campaign_performance
ORDER BY attributed_arpu_uplift DESC
"""

CAMPAIGN_UNDERPERFORMERS = """
SELECT campaign_id, campaign_type, audience_segment, cvr, type_avg_cvr,
       cvr_vs_type_pct, attributed_arpu_uplift
FROM {c}.g_campaign_performance
WHERE performance_flag = 'underperforming'
ORDER BY cvr_vs_type_pct ASC
"""

CAMPAIGN_BY_AUDIENCE = """
SELECT audience_segment, SUM(exposures) AS exposures, SUM(activations) AS activations,
       SUM(activations)/NULLIF(SUM(clicks),0) AS cvr, SUM(attributed_arpu_uplift) AS arpu_uplift
FROM {c}.g_campaign_performance
GROUP BY audience_segment ORDER BY arpu_uplift DESC
"""

# ---------------------------------------------------------------------------
# SIGNATURE SCENARIO, "Why is Premium Convergent churn spiking in España?"
# A single query that stitches the story together across network + commercial.
# ---------------------------------------------------------------------------
# Uses {region}/{brand} format placeholders (escaped literals) rather than bound
# :params, Spark Connect on real-time fails to parse named params reused across CTEs.
SCENARIO_CHURN_SPIKE = """
WITH churn AS (
  SELECT event_date,
         SUM(churn_signals)/NULLIF(SUM(sessions),0) AS churn
  FROM {c}.g_subscriber_funnel
  WHERE region = '{region}' AND brand_affinity = '{brand}'
  GROUP BY event_date
),
net AS (
  SELECT COUNT(*) AS congested_sites, AVG(avg_latency_ms) AS avg_latency
  FROM {c}.g_network_health
  WHERE region = '{region}' AND congestion_flag IN ('congested','at_capacity')
),
camp AS (
  SELECT COUNT(*) AS underperforming_campaigns
  FROM {c}.g_campaign_performance
  WHERE brand = '{brand}' AND performance_flag = 'underperforming'
),
ops AS (
  SELECT avg_sla_risk, pressure_index
  FROM {c}.g_service_ops_pressure WHERE region = '{region}'
)
SELECT
  (SELECT churn FROM churn ORDER BY event_date DESC LIMIT 1)   AS churn_today,
  (SELECT AVG(churn) FROM churn)                               AS churn_avg,
  (SELECT congested_sites FROM net)                            AS congested_sites,
  (SELECT avg_latency FROM net)                                AS avg_latency,
  (SELECT underperforming_campaigns FROM camp)                 AS underperforming_campaigns,
  (SELECT pressure_index FROM ops)                             AS service_ops_pressure
"""

# ---------------------------------------------------------------------------
# BENCHMARK SUITE, representative patterns, weighted by app frequency.
# name -> (template, params-for-render). The harness renders {c} and any {days}.
# ---------------------------------------------------------------------------
BENCH_SUITE: list[dict] = [
    {"name": "exec_kpi_headline",      "sql": EXEC_KPI_HEADLINE,      "fmt": {"days": 7},  "weight": 5,
     "desc": "Executive KPI headline (pre-aggregated scan)"},
    {"name": "exec_revenue_trend",     "sql": EXEC_REVENUE_TREND,     "fmt": {"days": 14}, "weight": 4,
     "desc": "Hourly revenue/margin trend"},
    {"name": "exec_region_mix",        "sql": EXEC_REGION_MIX,        "fmt": {"days": 7},  "weight": 3,
     "desc": "Revenue + traffic mix by region"},
    {"name": "churn_trend",            "sql": EXEC_CHURN_TREND,       "fmt": {"days": 14}, "weight": 3,
     "desc": "Daily churn-rate trend"},
    {"name": "pulse_movers",           "sql": PULSE_MOVERS,           "fmt": {},           "weight": 5,
     "desc": "Last-15-min movers (real-time pulse)"},
    {"name": "pulse_anomalies",        "sql": PULSE_ANOMALIES,        "fmt": {},           "weight": 4,
     "desc": "Anomaly cards (surging traffic)"},
    {"name": "persona_segments",       "sql": PERSONA_SEGMENTS,       "fmt": {"days": 7, "region_filter": ""}, "weight": 3,
     "desc": "Segment funnel for next-best-action"},
    {"name": "persona_nba",            "sql": PERSONA_NBA_OFFERS,     "fmt": {"brand_filter": "", "region_filter": ""}, "weight": 3,
     "desc": "Next-best-action offer candidates (selective read)"},
    {"name": "net_congested_high_traffic", "sql": NET_CONGESTED_HIGH_TRAFFIC, "fmt": {"region_filter": ""}, "weight": 4,
     "desc": "Congested high-traffic cells"},
    {"name": "net_capacity_at_risk",   "sql": NET_CAPACITY_AT_RISK,   "fmt": {"region_filter": ""}, "weight": 3,
     "desc": "Capacity-at-risk cells"},
    {"name": "net_site_lookup",        "sql": NET_SITE_LOOKUP,        "fmt": {"brand_filter": "", "tech_filter": "", "region_filter": ""}, "weight": 5,
     "desc": "Site lookup by attributes (point-ish, high concurrency)"},
    {"name": "ops_region",             "sql": OPS_REGION,             "fmt": {},           "weight": 3,
     "desc": "Service-ops pressure by region"},
    {"name": "campaign_by_audience",   "sql": CAMPAIGN_BY_AUDIENCE,   "fmt": {},           "weight": 2,
     "desc": "Campaign activation by audience"},
]
