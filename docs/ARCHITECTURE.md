# 🏗️ Architecture: Viewo Telecom Real-Time Network & AI Command Center

## Component breakdown

| Layer | Component | Tech | Notes |
|-------|-----------|------|-------|
| Generation | `data_gen/generate.py` | Python + NumPy | Configurable, seeded, vectorized synthetic telco data (network + subscriber + commercial) + scripted storyline. Local. |
| Landing | UC **Volume** `telco_rt_demo.telco_rt.raw_landing` | Unity Catalog Volume | Parquet staging (staging only, not served). |
| Bronze | 9 managed tables | Delta / UC managed | Loaded via `read_files()` CTAS from the volume. Written once at setup. |
| Gold (serving) | `g_*` tables | Delta / UC managed, liquid-clustered | Pre-joined & pre-aggregated. **The only tables the app reads.** OPTIMIZE + ANALYZE applied. |
| Serving path | SDK Statement Execution API | Serverless SQL Warehouse | Low-latency, high-concurrency reads: the **real-time lakehouse** path. |
| App | Streamlit **Databricks App** | Streamlit + Plotly | 13 sections + AI copilot. Reads gold via the SDK statement API. |
| Copilot | NL→SQL + narrative | **Databricks Foundation Model API** | Schema-grounded, SELECT-only; deterministic fallback. |
| Orchestration | Databricks **Asset Bundle** | `databricks.yml` + `bundle/` | Job (bronze→gold→optimize→validate) + notebook + app. All → profile `DEFAULT`. |
| Benchmark | `scripts/benchmark.py` | Python | Real measured p50/p95/p99 + concurrency; writes `benchmarks/`. |

## Domain: a converged telco estate

The synthetic estate deliberately spans BOTH worlds the Viewo Telecom executive team
cares about:

- **Network operations:** `network_site_dimension` (radio + fixed sites, 2G→5G SA,
  capacity, morphology), `network_health_snapshot` (per-site utilization, latency,
  throughput, packet loss, availability, congestion), `service_ops_signals`
  (RAN/core/fibre/NOC/field ops: SLA risk, open tickets, MTTR).
- **Subscriber / commercial / AI:** `plan_catalog` (rate plans, ARPU, 5G),
  `usage_cdr_facts` (per-session usage/CDR: the huge fact), `subscriber_activity_events`
  (digital/care activity, churn signals, CSAT), `campaign_events`, `nba_features`
  (next-best-action).

## Data flow

```
data_gen/generate.py ──Parquet──▶ Volume(raw_landing)
        │                              │  read_files() CTAS
        │ manifest.json                ▼
        │ (storyline)             BRONZE (9 managed tables)
        ▼                              │  CTAS (03_gold_serving.sql)
  docs / validation                    ▼
                                   GOLD  g_usage_enriched, g_exec_kpis_hourly,
                                         g_subscriber_funnel, g_network_health,
                                         g_service_ops_pressure/_nodes,
                                         g_campaign_performance, g_realtime_pulse,
                                         g_location_dim
                                         │  OPTIMIZE + ANALYZE (04)
                                         ▼
                                   Serverless SQL Warehouse
                                         │  SDK Statement Execution API
                                         ▼
                                   Streamlit Databricks App ── FM API (copilot)
```

## Serving flow (the read path)

1. The app renders a query from `app/lib/queries.py` (the single query library,
   shared with the benchmark harness).
2. `app/lib/data_access.py` issues every read **live, with no caching** (so the
   audience sees true per-warehouse latency) and, if the warehouse is unreachable,
   a clearly-badged **offline demo** fallback.
3. `app/lib/db.py` resolves credentials (app-injected env → local `rt`
   profile) and executes via the **SDK Statement Execution API** (real-time-compatible).
4. Gold tables are pre-shaped so each read is small and selective: pre-aggregated
   KPIs (`g_exec_kpis_hourly`), pre-joined facts (`g_usage_enriched`,
   `g_network_health`), and a materialized 15-minute delta (`g_realtime_pulse`).

## Why this respects the real-time lakehouse positioning

- **Read-heavy, analytics-oriented serving.** No updates/deletes/writes on the
  serving side: gold is derived from bronze and read by the app. This mirrors a
  real telco's network + subscriber serving layer: massive read fan-out over CDR
  and network-health data.
- **Serverless-first.** Warehouse auto-selected as serverless; the build job runs
  on serverless SQL.
- **UC managed tables only.** No external tables; no dependency on external table
  paths. Everything is governed and taggable.
- **Separation of prep and serving.** Bronze/gold build is a bundle **job**; the
  app is a separate **app** resource. They scale independently.
- **Selective, pre-shaped reads.** Liquid clustering keys chosen for the app's
  filter columns (region/brand/date, region/congestion_flag, region/segment_id).

## Prep vs serving warehouses (real-time lakehouse reality)

Discovered during deployment and now designed-in: **real-time lakehouse warehouses are
read-optimized and reject write/load operations** (`COPY INTO`, `TRUNCATE`,
`OPTIMIZE`, `ANALYZE`). This is the whole point of real-time: it serves reads fast.

So the demo uses two classes of warehouse:

| Warehouse | Engine | Used for |
|-----------|--------|----------|
| Serverless Starter | Standard DBSQL | **Prep**: bronze/gold CTAS (`read_files`), OPTIMIZE, ANALYZE (`config.databricks.prep_warehouse_id`) |
| real-time warehouse (Small) | real-time lakehouse | **Serving**: the app's default low-latency read path (`config.databricks.warehouse_id`) |

Bronze uses `CREATE OR REPLACE TABLE ... AS SELECT * FROM read_files(...)` (no
`COPY INTO`/`TRUNCATE`), and timestamps are written as Parquet `TIMESTAMP(us)`
(Photon rejects `TIMESTAMP(nanos)`). The benchmark's `--compare` mode measures
both warehouses to tell the DBSQL → real-time-Small serving story.

## Auth model

| Context | How creds resolve |
|---------|-------------------|
| Local (scripts, benchmark, `run_demo.sh`) | `databricks-sdk`/statement API via the profile in `RT_PROFILE` / `DATABRICKS_CONFIG_PROFILE` (OAuth U2M). |
| Deployed app | App service principal: platform injects `DATABRICKS_HOST` + OAuth token; the attached `sql-warehouse` resource grants `CAN_USE`. `app/lib/db.py` reads the injected warehouse id, or discovers a warehouse via the SDK as a fallback. Writes (run-log, LIVE mode) go through the attached `prep-warehouse`. |

## Constraints & assumptions

- Requires a CLI profile authenticated once via `databricks auth login` and set in `RT_PROFILE`.
- `scripts/setup.py` creates the catalog `telco_rt_demo` when it is missing (this needs
  `CREATE CATALOG`); the schema `telco_rt` is created inside it. Use another catalog with
  `RT_CATALOG`.
- The copilot assumes a Foundation Model endpoint (`databricks-claude-sonnet-4-5`,
  fallback `databricks-meta-llama-3-3-70b-instruct`); if neither is available the
  deterministic rules engine answers the prebuilt questions.
- Data freshness in this demo is "rebuild on demand"; the same serving path
  extends to streaming CDR/network-telemetry ingestion + incremental gold without
  app changes.
- `g_realtime_pulse` is materialized at build time relative to the data's max
  timestamp, which the generator anchors to *now*: so the storyline (5G data
  surge) always lands in the last-15-minute window at demo time.
