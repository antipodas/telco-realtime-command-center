# Databricks notebook source
# MAGIC %md
# MAGIC # Viewo Telecom Real-Time Network & AI Command Center, End-to-End Pipeline
# MAGIC
# MAGIC **real-time lakehouse / real-time lakehouse demo.** This notebook builds the governed serving
# MAGIC layer from bronze to gold entirely on **serverless SQL**. It is the technical
# MAGIC drill-down companion to the executive app, for the Viewo Telecom executive team,
# MAGIC network operations and AI/Data teams alike.
# MAGIC
# MAGIC Flow: `raw volume → bronze managed tables → gold serving tables → optimize → validate`.
# MAGIC
# MAGIC > Data prep is deliberately **separated** from the read-heavy serving path.
# MAGIC > The app only ever reads the `g_*` gold tables.
# MAGIC >
# MAGIC > All data is **100% synthetic**, only the commercial brand labels
# MAGIC > (Viewo Fusion, Viewo Mobile, Viewo Go, Viewo Prepay, Viewo Business, Viewo Telecom IoT)
# MAGIC > are the group's. No real Viewo Telecom data is used.

# COMMAND ----------

dbutils.widgets.text("catalog", "telco_rt_demo", "Catalog")
dbutils.widgets.text("schema", "telco_rt", "Schema")
dbutils.widgets.text("volume", "raw_landing", "Volume")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VOLUME = dbutils.widgets.get("volume")
print(f"Target: {CATALOG}.{SCHEMA}  (volume {VOLUME})")

# COMMAND ----------

# MAGIC %md ## 1. Bronze, managed tables loaded from the raw volume
# MAGIC The synthetic Parquet (network + subscriber + commercial estate) was uploaded
# MAGIC to the volume by `scripts/load_data.py`.

# COMMAND ----------

spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")

bronze_tables = [
    "plan_catalog", "network_site_dimension", "channel_dimension",
    "usage_cdr_facts", "subscriber_activity_events", "network_health_snapshot",
    "campaign_events", "service_ops_signals", "nba_features",
]
for t in bronze_tables:
    path = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}/{t}"
    df = spark.read.parquet(path)
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(t)
    print(f"  loaded {t}: {df.count():,} rows")

# COMMAND ----------

# MAGIC %md ## 2. Gold, curated serving tables (the real-time lakehouse read path)
# MAGIC These are pre-joined / pre-aggregated and liquid-clustered so the app issues
# MAGIC cheap, selective reads. See `sql/03_gold_serving.sql` for the full DDL; here
# MAGIC we invoke it as a parameterized batch for reproducibility.

# COMMAND ----------

# For the notebook path we build the two heaviest gold tables inline as an example;
# the full set is created by sql/03_gold_serving.sql via the bundle job. This keeps
# the notebook readable while remaining a faithful drill-down.
#
# g_usage_enriched is the workhorse: per-session usage/CDR (data/voice/SMS/roaming)
# joined to plan + site, with throughput/latency/QoS and revenue/margin, the huge
# scan that makes the DBSQL-vs-real-time lakehouse latency gap visible.

spark.sql(f"""
CREATE OR REPLACE TABLE g_location_dim AS
SELECT location_id, site_id, region, country, city, site_type, morphology,
       max_tech, channel_type, CAST(NULL AS STRING) AS platform
FROM network_site_dimension
UNION ALL
SELECT location_id, site_id, region, country, city, site_type, morphology,
       max_tech, channel_type, platform
FROM channel_dimension
""")

spark.sql(f"""
CREATE OR REPLACE TABLE g_usage_enriched
CLUSTER BY (region, brand, event_date) AS
SELECT u.event_ts, CAST(u.event_ts AS DATE) AS event_date,
       date_trunc('HOUR', u.event_ts) AS event_hour,
       u.plan_id, u.brand, u.service_family, p.plan_tier, p.arpu_band,
       p.lifecycle_status, p.is_5g_enabled, u.service_type, u.network_tech,
       u.location_id, u.channel_type, l.region, l.country, l.city,
       l.site_type, l.morphology,
       u.data_volume_mb, u.session_seconds, u.throughput_mbps, u.latency_ms,
       u.dropped_session, u.revenue, u.gross_profit,
       (u.gross_profit / NULLIF(u.revenue,0)) AS realized_margin_pct
FROM usage_cdr_facts u
LEFT JOIN plan_catalog p USING (plan_id)
LEFT JOIN g_location_dim l USING (location_id)
""")
print("gold: g_location_dim, g_usage_enriched created")

# COMMAND ----------

# MAGIC %md ## 3. Quick validation + the signature scenario
# MAGIC "Why is Premium Convergent churn spiking in España, network, campaign, or care?"
# MAGIC
# MAGIC Here we just surface the last-15-min network + revenue movers by region/brand;
# MAGIC the app's Scenario page stitches churn + network congestion + campaigns + ops
# MAGIC into a single root-cause story.

# COMMAND ----------

display(spark.sql(f"""
SELECT region, brand,
       SUM(revenue) AS revenue,
       SUM(data_volume_mb) AS data_mb,
       AVG(latency_ms) AS avg_latency_ms,
       SUM(gross_profit)/NULLIF(SUM(revenue),0) AS margin_pct
FROM g_usage_enriched
WHERE event_ts >= current_timestamp() - INTERVAL 15 MINUTES
GROUP BY region, brand ORDER BY data_mb DESC
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC The full gold build, OPTIMIZE, and validation run as SQL tasks in the bundle
# MAGIC job `telco_rt_build`. This notebook is the readable explainer. ✅
