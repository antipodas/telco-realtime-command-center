-- =============================================================================
-- 06_runlog.sql, Interaction / benchmark run-log table (Delta, UC-managed).
-- Every warehouse interaction the app records (a page's live queries, a Load Lab
-- single query, or a concurrency burst) is appended here so we can compare how
-- each engine performed across the clicks people made during the demo.
--
-- Writes come from the app SERVICE PRINCIPAL via the PREP (standard DBSQL)
-- warehouse, real-time lakehouse is read-only, and this way individual users don't
-- need write grants. Each row still records WHICH user (SSO email) triggered it.
-- =============================================================================

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.engine_run_log (
  run_ts            TIMESTAMP,
  user_email        STRING,      -- the SSO user who triggered it (x-forwarded-email)
  page              STRING,      -- app page / context (e.g. 'Load Lab · burst')
  action            STRING,      -- 'page_load' | 'single_query' | 'concurrency_burst'
  warehouse_id      STRING,
  warehouse_name    STRING,
  warehouse_engine  STRING,      -- 'DBSQL' | 'real-time lakehouse'
  queries_run       INT,         -- number of queries in this interaction
  concurrency       INT,         -- parallelism (1 for single/page)
  total_ms          DOUBLE,      -- summed round-trip time
  p50_ms            DOUBLE,
  p95_ms            DOUBLE,
  throughput_qps    DOUBLE,
  errors            INT,
  usage_rows        BIGINT,      -- dataset volume context (g_usage_enriched count)
  query_sample      STRING       -- a short sample of the SQL run
) COMMENT 'App engine interaction / benchmark run-log for cross-engine comparison.';
