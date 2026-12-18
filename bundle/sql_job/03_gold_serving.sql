-- AUTO-GENERATED from sql/03_gold_serving.sql by scripts/render_job_sql.py.
-- Do not edit; edit the source in sql/ and re-render.

-- =============================================================================
-- 03_gold_serving.sql, Curated GOLD serving tables, optimized for low-latency,
-- high-concurrency reads (the real-time lakehouse serving path). These are the ONLY
-- tables the app queries. They are pre-joined / pre-aggregated so the front end
-- issues cheap, selective reads.
--
-- Domain: Viewo Telecom telco estate. Tables span network operations (health,
-- congestion, throughput/latency) AND commercial/AI (ARPU, churn, campaigns).
--
-- Naming: g_* = gold serving. All CTAS -> managed Delta.
-- =============================================================================

-- Unified location dimension (network sites + commercial/care touchpoints) so
-- downstream joins are simple. Explicit CASTs keep both UNION branches
-- type-identical (schema inference from read_files can differ between sources).
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_location_dim AS
SELECT CAST(location_id AS STRING)  AS location_id,
       CAST(site_id AS STRING)      AS site_id,
       CAST(region AS STRING)       AS region,
       CAST(country AS STRING)      AS country,
       CAST(city AS STRING)         AS city,
       CAST(site_type AS STRING)    AS site_type,
       CAST(morphology AS STRING)   AS morphology,
       CAST(max_tech AS STRING)     AS max_tech,
       CAST(channel_type AS STRING) AS channel_type,
       CAST(NULL AS STRING)         AS platform
FROM telco_rt_demo.telco_rt.network_site_dimension
UNION ALL
SELECT CAST(location_id AS STRING),
       CAST(site_id AS STRING),
       CAST(region AS STRING),
       CAST(country AS STRING),
       CAST(city AS STRING),
       CAST(site_type AS STRING),
       CAST(morphology AS STRING),
       CAST(max_tech AS STRING),
       CAST(channel_type AS STRING),
       CAST(platform AS STRING)
FROM telco_rt_demo.telco_rt.channel_dimension;

-- ---------------------------------------------------------------------------
-- g_usage_enriched, usage/CDR joined to plan + location + derived time
-- buckets. The workhorse for revenue/ARPU/traffic/QoS drill-downs.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_usage_enriched
CLUSTER BY (region, brand, event_date) AS
SELECT
  u.event_ts,
  CAST(u.event_ts AS DATE)                                   AS event_date,
  date_trunc('HOUR', u.event_ts)                             AS event_hour,
  u.plan_id, u.brand, u.service_family, p.plan_tier, p.arpu_band,
  p.lifecycle_status, p.is_5g_enabled,
  u.service_type, u.network_tech,
  u.location_id, u.channel_type,
  l.region, l.country, l.city, l.site_type, l.morphology,
  u.data_volume_mb, u.session_seconds, u.throughput_mbps, u.latency_ms,
  u.dropped_session, u.revenue, u.gross_profit,
  (u.gross_profit / NULLIF(u.revenue, 0))                    AS realized_margin_pct
FROM telco_rt_demo.telco_rt.usage_cdr_facts u
LEFT JOIN telco_rt_demo.telco_rt.plan_catalog p USING (plan_id)
LEFT JOIN telco_rt_demo.telco_rt.g_location_dim l USING (location_id);

-- ---------------------------------------------------------------------------
-- g_exec_kpis_hourly, pre-aggregated executive + network KPIs by hour x
-- region x brand. Powers the exec overview trends with tiny scans.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_exec_kpis_hourly
CLUSTER BY (event_hour, region) AS
SELECT
  event_hour,
  CAST(event_hour AS DATE) AS event_date,
  region, brand, channel_type,
  SUM(revenue)                          AS revenue,
  SUM(gross_profit)                     AS gross_profit,
  SUM(data_volume_mb)                   AS data_volume_mb,
  SUM(session_seconds)                  AS session_seconds,
  AVG(throughput_mbps)                  AS avg_throughput_mbps,
  AVG(latency_ms)                       AS avg_latency_ms,
  AVG(realized_margin_pct)              AS avg_margin,
  SUM(dropped_session)                  AS dropped_sessions,
  AVG(dropped_session)                  AS drop_rate,
  COUNT(*)                              AS sessions
FROM telco_rt_demo.telco_rt.g_usage_enriched
GROUP BY event_hour, CAST(event_hour AS DATE), region, brand, channel_type;

-- ---------------------------------------------------------------------------
-- g_subscriber_funnel, segment/region/brand commercial + churn funnel from
-- activity events. Powers churn/experience trends + next-best-action panels.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_subscriber_funnel
CLUSTER BY (event_date, region, segment_id) AS
SELECT
  CAST(event_ts AS DATE)                AS event_date,
  date_trunc('HOUR', event_ts)          AS event_hour,
  segment_id, region, channel_id, brand_affinity,
  SUM(offers_seen)                      AS offers,
  SUM(offers_considered)                AS considered,
  SUM(activations)                      AS activations,
  SUM(dropped_journey)                  AS dropped_journeys,
  SUM(churn_signal)                     AS churn_signals,
  AVG(csat_score)                       AS avg_csat,
  COUNT(*)                              AS sessions,
  SUM(activations) / NULLIF(SUM(offers_seen), 0)          AS activation_rate,
  SUM(offers_considered) / NULLIF(SUM(offers_seen), 0)    AS consideration_rate,
  SUM(churn_signal) / NULLIF(COUNT(*), 0)                 AS churn_rate
FROM telco_rt_demo.telco_rt.subscriber_activity_events
GROUP BY 1, 2, segment_id, region, channel_id, brand_affinity;

-- ---------------------------------------------------------------------------
-- g_network_health, health snapshot joined to recent traffic demand so we can
-- surface "congested high-traffic cells" and "capacity at risk" instantly.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_network_health
CLUSTER BY (region, congestion_flag) AS
WITH now_ts AS (SELECT max(event_ts) AS t_now FROM telco_rt_demo.telco_rt.g_usage_enriched),
recent_traffic AS (
  SELECT location_id,
         SUM(data_volume_mb) AS data_mb_1d,
         COUNT(*) AS sessions_1d,
         AVG(latency_ms) AS obs_latency_1d
  FROM telco_rt_demo.telco_rt.g_usage_enriched, now_ts
  WHERE event_ts >= t_now - INTERVAL 1 DAYS
  GROUP BY location_id
)
SELECT
  h.snapshot_ts, h.site_id, h.location_id, h.region,
  h.site_type, h.morphology, h.max_tech, h.capacity_gbps,
  h.utilization_pct, h.active_connections,
  h.avg_latency_ms, h.avg_throughput_mbps, h.packet_loss_pct,
  h.availability_pct, h.energy_kwh_day, h.congestion_flag,
  COALESCE(t.data_mb_1d, 0)             AS data_mb_1d,
  COALESCE(t.sessions_1d, 0)            AS sessions_1d,
  -- headroom: how much capacity remains before saturation (guard div by zero)
  (1.0 - h.utilization_pct)             AS capacity_headroom,
  -- capacity-at-risk: high utilization + high live traffic = risk of drop
  CASE WHEN h.utilization_pct > 0.85 AND COALESCE(t.sessions_1d, 0) > 0
       THEN 1 ELSE 0 END               AS capacity_at_risk_flag
FROM telco_rt_demo.telco_rt.network_health_snapshot h
LEFT JOIN recent_traffic t USING (location_id);

-- ---------------------------------------------------------------------------
-- g_service_ops_pressure, node signals rolled up to region with a ranked score.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_service_ops_pressure AS
SELECT
  region,
  COUNT(*)                              AS nodes,
  AVG(sla_risk)                         AS avg_sla_risk,
  MAX(sla_risk)                         AS max_sla_risk,
  SUM(open_tickets)                     AS total_open_tickets,
  AVG(labor_pressure)                   AS avg_labor_pressure,
  AVG(traffic_pressure)                 AS avg_traffic_pressure,
  AVG(sla_met_pct)                      AS avg_sla_met_pct,
  AVG(mttr_hours)                       AS avg_mttr_hours,
  -- composite pressure index 0..1
  (0.4*AVG(sla_risk) + 0.3*AVG(traffic_pressure) + 0.3*AVG(labor_pressure)) AS pressure_index
FROM telco_rt_demo.telco_rt.service_ops_signals
GROUP BY region;

-- Keep node-level too (for drill-down cards).
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_service_ops_nodes AS
SELECT * FROM telco_rt_demo.telco_rt.service_ops_signals;

-- ---------------------------------------------------------------------------
-- g_campaign_performance, campaign funnel enriched with a plan-vs-actual flag.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_campaign_performance AS
WITH benchmarks AS (
  SELECT campaign_type, AVG(cvr) AS type_avg_cvr, AVG(ctr) AS type_avg_ctr
  FROM telco_rt_demo.telco_rt.campaign_events GROUP BY campaign_type
)
SELECT
  c.*,
  b.type_avg_cvr, b.type_avg_ctr,
  (c.cvr - b.type_avg_cvr) / NULLIF(b.type_avg_cvr, 0) AS cvr_vs_type_pct,
  CASE WHEN c.cvr < 0.6 * b.type_avg_cvr THEN 'underperforming'
       WHEN c.cvr > 1.2 * b.type_avg_cvr THEN 'overperforming'
       ELSE 'on_plan' END AS performance_flag
FROM telco_rt_demo.telco_rt.campaign_events c
LEFT JOIN benchmarks b USING (campaign_type);

-- ---------------------------------------------------------------------------
-- g_realtime_pulse, the "what changed in the last 15 min / hour" lens.
-- Compares the most recent 15-min window against the prior comparable window.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.g_realtime_pulse AS
WITH now_ts AS (SELECT max(event_ts) AS t_now FROM telco_rt_demo.telco_rt.usage_cdr_facts),
last15 AS (
  SELECT region, brand, service_type,
         SUM(revenue) AS rev_15m, SUM(data_volume_mb) AS data_15m,
         AVG(latency_ms) AS latency_15m, COUNT(*) AS sessions_15m
  FROM telco_rt_demo.telco_rt.g_usage_enriched, now_ts
  WHERE event_ts >= t_now - INTERVAL 15 MINUTES
  GROUP BY region, brand, service_type
),
prior AS (
  -- prior 15-min window as a naive baseline
  SELECT region, brand, service_type,
         SUM(revenue) AS rev_prev, SUM(data_volume_mb) AS data_prev,
         COUNT(*) AS sessions_prev
  FROM telco_rt_demo.telco_rt.g_usage_enriched, now_ts
  WHERE event_ts >= t_now - INTERVAL 30 MINUTES
    AND event_ts <  t_now - INTERVAL 15 MINUTES
  GROUP BY region, brand, service_type
)
SELECT
  l.region, l.brand, l.service_type,
  l.rev_15m, l.data_15m, l.latency_15m, l.sessions_15m,
  COALESCE(p.rev_prev, 0.0) AS rev_prev,
  (l.rev_15m - COALESCE(p.rev_prev, 0)) / NULLIF(COALESCE(p.rev_prev, 0), 0) AS rev_change_pct,
  (l.data_15m - COALESCE(p.data_prev, 0)) AS data_delta,
  (l.sessions_15m - COALESCE(p.sessions_prev, 0)) AS sessions_delta
FROM last15 l LEFT JOIN prior p USING (region, brand, service_type);
