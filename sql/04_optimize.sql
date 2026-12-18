-- =============================================================================
-- 04_optimize.sql, Optimize gold serving tables for the low-latency read path.
-- OPTIMIZE compacts small files; liquid clustering keys were set at CTAS time
-- (CLUSTER BY) so we just trigger clustering + compaction, then ANALYZE for CBO.
-- =============================================================================

OPTIMIZE ${catalog}.${schema}.g_usage_enriched;
OPTIMIZE ${catalog}.${schema}.g_exec_kpis_hourly;
OPTIMIZE ${catalog}.${schema}.g_subscriber_funnel;
OPTIMIZE ${catalog}.${schema}.g_network_health;
OPTIMIZE ${catalog}.${schema}.g_campaign_performance;
OPTIMIZE ${catalog}.${schema}.g_service_ops_pressure;
OPTIMIZE ${catalog}.${schema}.g_realtime_pulse;
OPTIMIZE ${catalog}.${schema}.g_location_dim;

-- Refresh statistics so the cost-based optimizer picks tight plans (helps the
-- benchmark numbers and keeps interactive filters snappy).
ANALYZE TABLE ${catalog}.${schema}.g_usage_enriched COMPUTE STATISTICS FOR ALL COLUMNS;
ANALYZE TABLE ${catalog}.${schema}.g_exec_kpis_hourly COMPUTE STATISTICS FOR ALL COLUMNS;
ANALYZE TABLE ${catalog}.${schema}.g_subscriber_funnel COMPUTE STATISTICS FOR ALL COLUMNS;
ANALYZE TABLE ${catalog}.${schema}.g_network_health COMPUTE STATISTICS FOR ALL COLUMNS;
ANALYZE TABLE ${catalog}.${schema}.g_campaign_performance COMPUTE STATISTICS FOR ALL COLUMNS;

-- NOTE: table SET TAGS were removed, this metastore enforces a tag policy that
-- rejects free-form values for the 'demo' key. Re-add governance tags here if
-- your metastore's tag policy allows them.
