# Viewo Telecom: Real-Time Network & AI Command Center

A Databricks demo of a telco operations console. One governed Unity Catalog estate
covers both the network (cells, latency, congestion, service operations) and the
commercial side (subscribers, ARPU, churn, next-best-action), and a Streamlit
Databricks App sits on top of it with an AI analyst and a live comparison between a
standard serverless SQL warehouse and a real-time serving warehouse.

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
- **Two warehouse classes.** In this deployment the real-time serving warehouse rejects
  write and load statements (`COPY INTO`, `TRUNCATE`, `OPTIMIZE`), so preparation runs on
  a standard serverless SQL warehouse and the app reads from the serving one. The app
  also writes its interaction log, so that log stays on the standard warehouse too.
- **SDK Statement Execution API** is the read path from the app. The Thrift-based
  connector did not work against the serving warehouse in our tests, so the app uses the
  SDK instead.
- **Liquid clustering and `OPTIMIZE`** on the gold tables keep selective scans cheap, which
  is where the latency difference between the two warehouse classes is most visible.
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

## Prerequisites

- Databricks CLI (a recent version with `bundle` and `apps` commands)
- Python 3.10 or later
- Terraform, if your CLI cannot download one (`scripts/deploy.py` detects a local copy)
- A workspace with Unity Catalog, where you can create a schema in a catalog
- One standard serverless SQL warehouse (for preparation) and one real-time serving
  warehouse (for the app and the benchmark). Either works for a first run; the
  benchmark only makes sense with both.

Authenticate the CLI profile once:

```bash
databricks auth login --profile DEFAULT
databricks current-user me --profile DEFAULT
```

## Deploy

Everything reads from [`config/demo.yaml`](config/demo.yaml) and the environment. Set
your own values first:

| Setting | Where | Placeholder to replace |
|---------|-------|------------------------|
| Workspace URL | `databricks.yml` (`targets.demo.workspace.host`), `config/demo.yaml` | `<your-workspace-host>` |
| Workspace folder | `databricks.yml` (`root_path`) | `you@example.com` |
| Catalog and schema | `config/demo.yaml`, or env `RT_CATALOG` / `RT_SCHEMA` | `viewo_demo.viewo` |
| Preparation warehouse | `config/demo.yaml` (`prep_warehouse_id`) | `<serverless-warehouse-id>` |
| Serving warehouse | `config/demo.yaml` (`warehouse_id`, `warehouses[]`) | `<real-time-warehouse-id>` |

Placeholders that are still unset are ignored, so the scripts fall back to the
environment variables (`RT_WAREHOUSE_ID`) or to an automatic serverless pick. List the
warehouses in your workspace with `python scripts/list_warehouses.py`.

Then:

```bash
./scripts/setup.sh showcase          # Python env, synthetic data, schema and volume, upload
./scripts/deploy.sh                  # bundle deploy (build job and app), then build the gold layer
databricks bundle run viewo_command_center -t demo   # start the app
./scripts/validate.sh                # check the gold tables and the storyline
```

Two things the scripts cannot do for you:

1. **Grant the app's service principal access.** The app runs as its own principal, which
   has no access to the new schema by default, so its first requests fail with
   `INSUFFICIENT_PERMISSIONS`. Get the principal ID with
   `databricks apps get viewo-command-center`, then grant `USE SCHEMA` and `SELECT` on
   the schema, and `MODIFY` on `engine_run_log` and `g_usage_enriched`. The exact
   statements are in [`DEPLOY.md`](DEPLOY.md).
2. **Warm the serving warehouse** before a live session. Serverless warehouses stop after
   a few idle minutes, and a cold start distorts the latency comparison.

To run the app locally against your workspace instead, use `./run_demo.sh`
(http://localhost:8501).

Benchmark the two warehouses with `python scripts/benchmark.py --compare`. The Performance
proof page reads the stored result, so it never shows numbers you have not measured.

## Scale and data

`config/demo.yaml` defines four scales (`small`, `demo`, `showcase`, `large`). Regenerate
at any time:

```bash
python -m data_gen.generate --scale large
python scripts/load_data.py
```

Generated Parquet lands in `data_gen/output/`, which is ignored by git.

## Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| `INSUFFICIENT_PERMISSIONS` on the first app request | The app's service principal has not been granted access to the schema (see above). |
| App shows 502 or "App Not Available" | The app must listen on port 8000 with the CORS and XSRF flags in `app/app.yaml`. |
| `TRUNCATE` or `COPY INTO` not supported | A preparation statement ran on the serving warehouse. Use `prep_warehouse_id`. |
| Serving query fails with "Cluster does not exist" | The serving warehouse is stopped or still starting. Start it and retry. |
| `INT64 (TIMESTAMP(NANOS))` on load | Regenerate the data; the generator writes microsecond timestamps. |
| Terraform download fails during deploy | Point `DATABRICKS_TF_EXEC_PATH` at a local Terraform. `scripts/deploy.py` does this when it finds one. |

## Cleanup

```bash
./scripts/teardown.sh     # destroys the bundle resources; optionally drops the schema
```
