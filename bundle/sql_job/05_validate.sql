-- AUTO-GENERATED from sql/05_validate.sql by scripts/render_job_sql.py.
-- Do not edit; edit the source in sql/ and re-render.

-- =============================================================================
-- 05_validate.sql, Post-load validation. run_sql.py runs each statement and
-- prints results; validate.py asserts on the row-count / integrity outputs.
-- Each check returns a single row: check_name, metric, status.
-- =============================================================================

SELECT 'row_count_plan_catalog' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM telco_rt_demo.telco_rt.plan_catalog;

SELECT 'row_count_usage_cdr_facts' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM telco_rt_demo.telco_rt.usage_cdr_facts;

SELECT 'row_count_gold_usage_enriched' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM telco_rt_demo.telco_rt.g_usage_enriched;

-- Referential integrity: every usage session must resolve to a plan.
SELECT 'orphan_usage_no_plan' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'WARN' END AS status
FROM telco_rt_demo.telco_rt.usage_cdr_facts u
LEFT JOIN telco_rt_demo.telco_rt.plan_catalog p USING (plan_id)
WHERE p.plan_id IS NULL;

-- Storyline sanity: there must be a data-traffic surge in the last 15 minutes.
SELECT 'storyline_data_surge_present' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) > 100 THEN 'PASS' ELSE 'FAIL' END AS status
FROM telco_rt_demo.telco_rt.usage_cdr_facts, (SELECT max(event_ts) t FROM telco_rt_demo.telco_rt.usage_cdr_facts)
WHERE event_ts >= t - INTERVAL 15 MINUTES;

-- Storyline sanity: congested cells exist.
SELECT 'storyline_congestion_present' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM telco_rt_demo.telco_rt.network_health_snapshot
WHERE congestion_flag = 'congested';

-- Storyline sanity: at least one underperforming campaign.
SELECT 'storyline_underperforming_campaign' AS check_name, COUNT(*) AS metric,
       CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM telco_rt_demo.telco_rt.g_campaign_performance
WHERE performance_flag = 'underperforming';

-- Gold freshness: latest gold event within the history window.
SELECT 'gold_freshness_days' AS check_name,
       DATEDIFF(current_date(), CAST(max(event_ts) AS DATE)) AS metric,
       CASE WHEN DATEDIFF(current_date(), CAST(max(event_ts) AS DATE)) <= 1 THEN 'PASS' ELSE 'WARN' END AS status
FROM telco_rt_demo.telco_rt.g_usage_enriched;
