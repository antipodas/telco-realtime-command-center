# DEPLOY.md: rebuild the Viewo Telecom real-time command center from zero

This runbook is the same flow as the README "Deploy" section, with the commands and
the expected output for each step. It was executed end to end on an Azure workspace
(Databricks CLI v1.20.0, scale `small`). All data is synthetic. Only the brand labels
are Viewo Telecom's.

## 0. Set your values (nothing workspace-specific is committed)

```bash
export RT_PROFILE=<your-profile>                 # from `databricks auth login --profile <your-profile>`
export DATABRICKS_CONFIG_PROFILE=$RT_PROFILE
export RT_PREP_WAREHOUSE_ID=<prep-warehouse-id>  # standard serverless SQL warehouse
export RT_WAREHOUSE_ID=<serving-warehouse-id>    # serverless SQL warehouse for the app
# Optional: RT_CATALOG (default telco_rt_demo), RT_SCHEMA (default telco_rt)
databricks current-user me --profile "$RT_PROFILE"
python3 scripts/list_warehouses.py
```

## 1. Catalog, schema, volume, synthetic data and upload

```bash
./scripts/setup.sh small
```

Expected: `catalog telco_rt_demo exists` (or `created catalog`), three statements in
`sql/01_setup.sql` succeed, 9 Parquet datasets are written to `data_gen/output/` and 9
files are uploaded to `/Volumes/telco_rt_demo/telco_rt/raw_landing`.

## 2. Bundle, build job, app grants and app start

```bash
./scripts/deploy.sh
```

Expected, in order:

- `bundle validate` and `bundle deploy` create `jobs.telco_rt_build` and
  `apps.telco_rt_command_center`.
- The job `telco-rt-build-serving-layer` ends with `TERMINATED SUCCESS`.
- `sql/07_app_grants.sql` runs 5 statements that all succeed, granting the app's service
  principal `USE CATALOG`, `USE SCHEMA`, `SELECT` on the schema and `MODIFY` on
  `engine_run_log` and `g_usage_enriched`.
- The app reaches `RUNNING` and the URL is printed.

To run only part of it, use `python scripts/deploy.py --no-run` (bundle only) or
`python scripts/deploy.py --app-only` (redeploy and restart the app).

## 3. Validate

```bash
./scripts/validate.sh
```

Expected: 8 gold tables non-empty (`g_usage_enriched` 150,707 rows at `small`) and 3
storyline checks passing (`data_surge_last_15m`, `network_congestion_present`,
`underperforming_campaign`).

## 4. (Optional) Benchmark, then ship the results with the app

```bash
python scripts/benchmark.py --compare
python scripts/deploy.py --app-only
```

The results are written to `benchmarks/` (gitignored, because they contain warehouse ids).
The Performance proof page reads them from the deployed app.

## Gotchas

1. **Pass both warehouse ids.** The bundle has two variables (`warehouse_id` for serving,
   `prep_warehouse_id` for prep). `scripts/deploy.py` passes both. If you run the bundle
   CLI by hand, pass both with `--var`.
2. **Prep on the standard serverless warehouse.** Bronze, gold, OPTIMIZE and grants run
   on `RT_PREP_WAREHOUSE_ID`. The serving warehouse is read-only for the app.
3. **`bundle/sql_job/*.sql` are generated** from `sql/*.sql` by `scripts/render_job_sql.py`.
   Edit the source in `sql/` and redeploy.
4. **App port 8000** with CORS and XSRF disabled (`app/app.yaml`). Otherwise the Apps proxy
   returns 502.
5. **Dependencies:** the app needs `openai` and `httpx` (see `app/requirements.txt`) for the
   AI analyst. Without `httpx` the analyst silently falls back to the rules engine.
6. **Timestamps are microseconds** in Parquet (the generator sets `coerce_timestamps="us"`).

## Teardown

```bash
./scripts/teardown.sh <your-profile> --dry-run   # read-only: what is still there and what bills while idle
./scripts/teardown.sh <your-profile>             # deletes the demo's objects after you type DELETE
```

The README "Clean up" section covers `--stop-only`, `--yes` and what is kept.
