-- AUTO-GENERATED from sql/02_bronze_tables.sql by scripts/render_job_sql.py.
-- Do not edit; edit the source in sql/ and re-render.

-- =============================================================================
-- 02_bronze_tables.sql, Managed bronze tables loaded from the raw volume.
--
-- IMPORTANT: run this on a STANDARD serverless SQL warehouse (the PREP path),
-- NOT on a real-time lakehouse warehouse, real-time is read-optimized and does not support
-- COPY INTO / TRUNCATE (write/load ops). We use CREATE OR REPLACE TABLE AS
-- SELECT ... FROM read_files(...) which reads the landed Parquet and writes a
-- managed Delta table in one idempotent statement (no COPY INTO, no TRUNCATE).
--
-- Serving (the app + benchmark) then reads the GOLD tables from real-time. This keeps
-- prep and serving cleanly separated, exactly the real-time lakehouse pattern.
--
-- Domain: Viewo Telecom telco estate, network + subscriber + commercial data.
-- =============================================================================

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.plan_catalog AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/plan_catalog',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.network_site_dimension AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/network_site_dimension',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.channel_dimension AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/channel_dimension',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.usage_cdr_facts AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/usage_cdr_facts',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.subscriber_activity_events AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/subscriber_activity_events',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.network_health_snapshot AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/network_health_snapshot',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.campaign_events AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/campaign_events',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.service_ops_signals AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/service_ops_signals',
                           format => 'parquet');

CREATE OR REPLACE TABLE telco_rt_demo.telco_rt.nba_features AS
  SELECT * FROM read_files('/Volumes/telco_rt_demo/telco_rt/raw_landing/nba_features',
                           format => 'parquet');
