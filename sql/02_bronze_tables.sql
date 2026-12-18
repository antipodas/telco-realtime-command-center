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

CREATE OR REPLACE TABLE ${catalog}.${schema}.plan_catalog AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/plan_catalog',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.network_site_dimension AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/network_site_dimension',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.channel_dimension AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/channel_dimension',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.usage_cdr_facts AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/usage_cdr_facts',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.subscriber_activity_events AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/subscriber_activity_events',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.network_health_snapshot AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/network_health_snapshot',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.campaign_events AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/campaign_events',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.service_ops_signals AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/service_ops_signals',
                           format => 'parquet');

CREATE OR REPLACE TABLE ${catalog}.${schema}.nba_features AS
  SELECT * FROM read_files('/Volumes/${catalog}/${schema}/${volume}/nba_features',
                           format => 'parquet');
