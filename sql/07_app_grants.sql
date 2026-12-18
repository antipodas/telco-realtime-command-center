-- =============================================================================
-- 07_app_grants.sql, Grants for the Databricks App's service principal.
-- The app runs as its own service principal, which has no access to the schema
-- by default. scripts/deploy.py runs this file after the build job, passing the
-- principal's application id as ${app_principal}. Run it by hand with:
--   python scripts/run_sql.py sql/07_app_grants.sql --set app_principal=<client-id>
-- Requires that you own the catalog (or hold MANAGE on it).
-- =============================================================================

GRANT USE CATALOG ON CATALOG ${catalog} TO `${app_principal}`;
GRANT USE SCHEMA ON SCHEMA ${catalog}.${schema} TO `${app_principal}`;
GRANT SELECT ON SCHEMA ${catalog}.${schema} TO `${app_principal}`;
GRANT MODIFY ON TABLE ${catalog}.${schema}.engine_run_log TO `${app_principal}`;
GRANT MODIFY ON TABLE ${catalog}.${schema}.g_usage_enriched TO `${app_principal}`;
