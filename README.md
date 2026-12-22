# Viewo Telecom: Real-Time Network & AI Command Center

A Databricks demo of a telco operations console. One governed Unity Catalog estate
covers both the network (cells, latency, congestion, service operations) and the
commercial side (subscribers, ARPU, churn, next-best-action), and a Streamlit
Databricks App sits on top of it with an AI analyst and a live comparison between a
standard serverless SQL warehouse and a real-time serving warehouse.

New to Databricks? Start with the [beginner walkthrough](docs/WALKTHROUGH_FOR_BEGINNERS.md), which explains every term and screen in plain English.

> **Viewo Telecom is fictional and every dataset is synthetic.** The brand names are
> invented for the demo, and nothing in this repository contains real subscriber or
> network data.

---

## What it shows

The app is a Streamlit Databricks App with 13 pages, grouped in the sidebar into
command center, network and customer, and AI and performance:

| Page | What it does |
|------|--------------|
| Executive overview | Revenue, ARPU, margin, data traffic, latency, churn and service pressure, with alert cards and a recommended action. |
| Brand and region drilldown | Slice the estate by brand, region, channel and time. |
| Real-time pulse | "What changed in the last 15 minutes", ranked by urgency. |
| Subscriber intelligence | Value segments, churn and CSAT, propensity, network-aware next-best-action. |
| Network health | Busiest and congested cells, capacity at risk, and a geographic pressure map. |
| Service operations | Node pressure by domain (RAN, core, fibre, NOC, field), open tickets, SLA risk. |
| Campaigns | Exposure to activation by audience, with underperformer detection. |
| AI analyst | Natural language to SQL on the Foundation Model API, plus an executive summary. Prebuilt questions use curated SQL. |
| Scenario diagnosis | Stitches churn, congestion, campaigns and service data into one root-cause story. |
| Performance proof | The stored head-to-head benchmark, DBSQL versus the real-time warehouse. |
| Load lab | Single query, concurrency bursts and an engine race, measured live. |
| Engine history | Every logged interaction and how each engine performed across them. |
| About this demo | Row counts, dataset scale, warehouses and the architecture. |

The data generator scripts a storyline anchored to the current time (a data-traffic
surge in one region, localised congestion in another, a churn spike in a premium
segment), so the dashboards always have something to react to.

## Architecture

```
 Synthetic generator (local, NumPy)              Unity Catalog
 data_gen/generate.py                            ┌──────────────────────────────────┐
   9 datasets, seeded, scalable   ── Parquet ──▶│ Volume: raw_landing               │
                                                 │   │  read_files() CTAS            │
                                                 │   ▼                               │
   Prep: standard serverless SQL warehouse       │ Bronze managed tables             │
   (CTAS, OPTIMIZE, ANALYZE, run log writes)     │   │  CTAS, liquid clustering      │
                                                 │   ▼                               │
                                                 │ Gold serving tables (g_*)         │
                                                 │   the only tables the app reads   │
                                                 └──────────────┬───────────────────┘
                                                                │ SDK Statement Execution API
   Serving: real-time serving warehouse (Small)                 ▼
                                                 ┌──────────────────────────────────┐
                                                 │ Streamlit Databricks App          │
                                                 │ + AI analyst (Foundation Model API)│
                                                 └──────────────────────────────────┘
```

Why the pieces are there:

- **Unity Catalog managed tables** hold the bronze and gold layers, so access is governed
  by grants and lineage is visible in one place. The app's service principal gets only
  `USE SCHEMA`, `SELECT` and the two `MODIFY` grants it needs.
- **Two warehouse roles.** Preparation (CTAS, `OPTIMIZE`, `ANALYZE`, grants, run-log
  writes) runs on a standard serverless SQL warehouse (`RT_PREP_WAREHOUSE_ID`). The app
  and the validation read from the serving warehouse (`RT_WAREHOUSE_ID`). The app's
  service principal gets `CAN_USE` on both. The original design targeted a read-optimised
  "real-time" warehouse class for serving; that class was not available in the workspace
  used to verify this repo, so the verified setup uses a serverless 2X-Small warehouse.
- **SDK Statement Execution API** is the read path from the app (`RT_SQL_BACKEND=sdk`,
  the default). The Thrift-based connector is available with `RT_SQL_BACKEND=thrift`.
- **Liquid clustering and `OPTIMIZE`** on the gold tables keep selective scans cheap, which
  is where the latency difference between the two warehouse roles is most visible.
- **Databricks Apps** runs the UI under the workspace's SSO, with the warehouse attached as
  an app resource so the service principal gets credentials without any secret in code.
- **Databricks Foundation Model API** serves the AI analyst. If the endpoint is unavailable,
  the analyst falls back to a deterministic rules engine.
- **Databricks Asset Bundles** deploy the SQL build job, the app and the explainer notebook
  together from one `databricks.yml`.

## Repository layout

```
app/              Streamlit Databricks App (self-contained, deployed as-is)
  app.py            navigation host for the 13 pages
  views/            one file per page
  lib/              SQL access, copilot, run log, theme and UI helpers
  app.yaml          app manifest (port 8000, Streamlit flags for the Apps proxy)
config/           demo.yaml (single source of configuration) and its loader
data_gen/         synthetic telco generator (small, demo, showcase, large)
sql/              Unity Catalog DDL, bronze loads, gold tables, OPTIMIZE, validation
bundle/           Asset Bundle resources (build job, app) and rendered job SQL
notebooks/        readable end-to-end pipeline notebook
scripts/          setup, deploy, validate, benchmark and teardown helpers
docs/             architecture and benchmarking notes
tests/            offline tests for the generator
databricks.yml    Databricks Asset Bundle definition
```

## Before you deploy: permissions and cost

Permissions, for what this repo actually uses:

- **Unity Catalog.** `CREATE CATALOG` on the metastore if `telco_rt_demo` does not exist yet
  (`scripts/setup.py` creates it). If the catalog already exists, you must own it (or hold
  `MANAGE`), because the grants step in `sql/07_app_grants.sql` runs `GRANT`.
- **SQL warehouses.** `CAN USE` on the prep and serving warehouses. The app is attached to both.
- **Databricks Apps.** Permission to create an app. It runs under its own service principal.
- **Jobs and serverless compute.** Permission to create and run the build job
  `telco-rt-build-serving-layer`.
- **Foundation Model API (optional).** The AI analyst calls `databricks-claude-sonnet-4-5`, with a
  rules-based fallback if the endpoint is unreachable.
- **Not used.** The demo creates no Lakebase instance, Vector Search endpoint, Genie space,
  model serving endpoint, MLflow experiment, secret scope or budget policy.

What bills, and when:

| Item | Bills while idle? | Notes |
|------|-------------------|-------|
| App `telco-rt-command-center` | **Yes**, while it runs | Compute runs until the app is stopped. `teardown.sh --stop-only` stops it. |
| Prep and serving SQL warehouses | Yes, while `RUNNING` | Not created by this demo. Set auto-stop to 10 minutes or less. `deploy.py` warns when they are not. |
| Build job | No | Serverless, about 2 minutes per deploy. Capped at 1 hour. |
| Tables and raw volume in `telco_rt_demo.telco_rt` | Storage only | Small at `small` scale, about 13M usage rows at `showcase`. |
| Foundation Model tokens | Only for free-form AI questions | Billed per token. Prebuilt questions use curated SQL. |

If you will leave the demo deployed, set a budget alert in the Databricks account console, so a
forgotten app or warehouse cannot bill quietly for a month.

## Prerequisites

Verified against: Databricks CLI v1.20.0, Python 3.11, an Azure workspace with Unity
Catalog, Databricks Apps and Foundation Model API serving enabled.

- **Databricks CLI** with the `bundle`, `apps` and `warehouses` commands (verified with v1.20.0).
  Check with `databricks --version`.
- **Python 3.10+** (3.11 verified). If `bundle deploy` cannot download Terraform, install
  Terraform locally; `scripts/deploy.py` picks it up from your PATH.
- **Unity Catalog**: permission to create a catalog (`CREATE CATALOG`), or an existing
  catalog you own (set `RT_CATALOG`).
- **Two SQL warehouses**: one standard serverless warehouse for preparation (the
  "Serverless Starter Warehouse" in most workspaces works) and one serverless warehouse
  for serving. The smallest serverless size (2X-Small) is enough for the demo.
- **Foundation Model API** endpoint `databricks-claude-sonnet-4-5` (and the fallback
  `databricks-meta-llama-3-3-70b-instruct`). Check with
  `databricks serving-endpoints list`. You can change both in `config/demo.yaml`.
- **Databricks Apps** enabled in the workspace.

Authenticate a CLI profile once (opens a browser):

```bash
databricks auth login --profile <your-profile>
databricks current-user me --profile <your-profile>
```

## Deploy (verified run order)

Nothing workspace-specific is committed. Every workspace value comes from environment
variables, which you can keep in a gitignored `.env` (copy [`.env.example`](.env.example)).

1. **Set your values** (use the names from `databricks warehouses list --profile <your-profile>`):

   ```bash
   export RT_PROFILE=<your-profile>                 # the CLI profile from above
   export DATABRICKS_CONFIG_PROFILE=$RT_PROFILE     # the CLI picks it up too
   export RT_PREP_WAREHOUSE_ID=<prep-warehouse-id>  # standard serverless (prep)
   export RT_WAREHOUSE_ID=<serving-warehouse-id>    # serverless, serves the app
   # Optional: RT_CATALOG (default telco_rt_demo), RT_SCHEMA (default telco_rt)
   ```

   `python scripts/list_warehouses.py` prints the ids and their states.

2. **Create the catalog, schema, volume and synthetic data, then upload it.**

   ```bash
   ./scripts/setup.sh small       # ~1 minute; use `showcase` for the full demo dataset
   ```

   `setup.sh` creates a Python virtualenv, creates the catalog if it does not exist,
   runs `sql/01_setup.sql`, generates the data locally and uploads it to the volume.

3. **Deploy the bundle, build the gold layer, grant the app access and start the app.**

   ```bash
   ./scripts/deploy.sh            # bundle deploy, build job (~2 min), grants, app start (~2 min)
   ```

   The build job `telco-rt-build-serving-layer` runs bronze, gold, optimize and validate
   and must end `TERMINATED SUCCESS`. The grants (`sql/07_app_grants.sql`) give the app's
   service principal `USE CATALOG`, `USE SCHEMA`, `SELECT` and the two `MODIFY` grants it
   needs. They are automated; you do not need to run anything by hand.

4. **Validate the data and the storyline.**

   ```bash
   ./scripts/validate.sh          # all 8 gold tables non-empty, 3 storyline checks pass
   ```

5. **Open the app.** The URL is printed at the end of `deploy.sh` and is shown by
   `databricks apps get telco-rt-command-center --profile <your-profile>`. Opening it
   requires signing in with your workspace account (the app runs under your SSO).

6. **(Optional) Benchmark the two warehouses, then redeploy the app** so the Performance
   proof page shows your numbers (the results are gitignored because they contain your
   warehouse ids):

   ```bash
   python scripts/benchmark.py --compare     # ~5 minutes for both warehouses at 20 iterations
   python scripts/deploy.py --app-only       # ships benchmarks/comparison_summary.json with the app
   ```

   Warm both warehouses before a live session: serverless warehouses stop after idle
   minutes and a cold start distorts the comparison.

Local preview against the workspace (instead of the deployed app): `./run_demo.sh`
(http://localhost:8501). `DEPLOY.md` is the full runbook with the same steps.

## Verified results (one clean run, scale `small`)

| Check | Result |
|-------|--------|
| Build job `telco-rt-build-serving-layer` | `TERMINATED SUCCESS` (about 2 min 15 s on serverless) |
| `g_usage_enriched` | 150,707 rows |
| `g_exec_kpis_hourly` / `g_subscriber_funnel` | 21,400 / 100,822 rows |
| `g_network_health` / `g_campaign_performance` / `g_location_dim` | 400 / 42 / 407 rows |
| Storyline checks | data surge in last 15 min 1,278 rows; congested cells 91; underperforming campaign 1 |
| Deployed app | `RUNNING`, compute `ACTIVE`, HTTP 200 with a workspace token, `/_stcore/health` 200 |
| AI analyst | `foundation-model:databricks-claude-sonnet-4-5` answered a free-form question with SQL that ran and returned rows |
| Benchmark (`--compare`, 20 iterations) | Serverless Starter (DBSQL, Small): weighted p50 487 ms, p95 835 ms. Serving warehouse (2X-Small): p50 513 ms, p95 836 ms |

The benchmark does not show the serving warehouse as faster on this small dataset. The
latency gap the demo describes is most visible on large selective scans, so run the
`showcase` scale before drawing conclusions. Numbers depend on warehouse state and region.

## Expected run times and cost

| Step | Time | Notes |
|------|------|-------|
| `setup.sh small` | about 1 min | `showcase` (about 13M rows) takes several minutes to generate and upload |
| `deploy.sh` | about 5 min | build job about 2 min on serverless at `small`; app start about 2 min |
| `benchmark.py --compare` | about 5 min | 13 queries, 2 warehouses |

Cost: all compute is serverless SQL and the app. Nothing here uses GPUs, provisioned
throughput or always-on clusters. The app compute runs while the app is deployed; the
SQL warehouses auto-stop (set `auto_stop_mins` on the serving warehouse to 10 or less).
The Foundation Model calls are billed per token and
are only made when you ask the AI analyst a free-form question (prebuilt questions use
curated SQL).

## Scale and data

`config/demo.yaml` defines four scales (`small`, `demo`, `showcase`, `large`). Regenerate
at any time:

```bash
python -m data_gen.generate --scale showcase
python scripts/load_data.py
```

Generated Parquet lands in `data_gen/output/`, which is ignored by git.

## Troubleshooting

| Symptom | Likely cause and fix |
|---------|----------------------|
| `setup.sh` says "Set RT_PROFILE" | Export `RT_PROFILE` (and `DATABRICKS_CONFIG_PROFILE`). Nothing is read from `.env` automatically. |
| `Auth failed` or `not authenticated` | Run `databricks auth login --profile <your-profile>`. Tokens expire. |
| `CREATE CATALOG` permission denied in setup | Ask an admin to create the catalog, then set `RT_CATALOG` to it. |
| `deploy.py` prints `App service principal not found` | `bundle deploy` did not create the app. Run `databricks bundle validate` and read the first error. |
| Grants step fails with `PERMISSION_DENIED` on `GRANT` | You need to own the catalog (or hold `MANAGE`). The app SP cannot read the schema until these grants succeed. |
| App shows an error or blank pages after a deploy | Check `databricks apps logs telco-rt-command-center --profile <your-profile>`. A `ModuleNotFoundError` means a dependency is missing from `app/requirements.txt`. Redeploy with `python scripts/deploy.py --app-only`. |
| App returns 502 or "App Not Available" | The app must listen on port 8000 with the CORS and XSRF flags in `app/app.yaml`. |
| AI analyst always uses the rules fallback | The model endpoint is unavailable or `httpx` is missing. Check `databricks serving-endpoints get databricks-claude-sonnet-4-5`. |
| `INSUFFICIENT_PERMISSIONS` on the first app request | Re-run `python scripts/run_sql.py sql/07_app_grants.sql --warehouse-id <prep-warehouse-id> --set app_principal=<app-client-id>`. |
| `TRUNCATE` or `COPY INTO` not supported | A preparation statement ran on the serving warehouse. Prep must use `RT_PREP_WAREHOUSE_ID`. |
| Serving query fails with "Cluster does not exist" | The serving warehouse is stopped or starting. Start it and retry. |
| `INT64 (TIMESTAMP(NANOS))` on load | Regenerate the data; the generator writes microsecond timestamps. |
| Terraform download fails during deploy | Point `DATABRICKS_TF_EXEC_PATH` at a local Terraform. `scripts/deploy.py` does this when it finds one. |
| Performance proof page says no stored results | Run `python scripts/benchmark.py --compare`, then `python scripts/deploy.py --app-only`. |

## Clean up

Check what is still deployed. This is read-only and changes nothing:

```bash
./scripts/teardown.sh <your-profile> --dry-run
```

It lists each demo object that still exists and whether it bills while idle. It exits 0 when
nothing from this demo is left.

To stop the app's compute and keep the data (start it again with `databricks apps start`):

```bash
./scripts/teardown.sh <your-profile> --stop-only
```

To delete everything the demo created: the app, the build job, the bundle files, the tables and
the raw volume, and the `telco_rt_demo` catalog if `scripts/setup.py` created it. It asks you to
type `DELETE` (add `--yes` to skip the prompt), then runs the check again to prove nothing is left:

```bash
./scripts/teardown.sh <your-profile>
```

The teardown only touches objects named in this demo's config. It never deletes the SQL
warehouses or the Foundation Model endpoints, and it keeps any catalog, schema or table it did
not create. Delete a serving warehouse yourself if you created it only for this demo.

## License

Apache License 2.0. See [LICENSE](LICENSE). Copyright 2026 Pedro Algaba.
