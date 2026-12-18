# DEPLOY.md: redeploy this demo from zero (AI-runnable runbook)

This is a **self-contained, reproducible runbook** for rebuilding the **Viewo Telecom
Real-Time Network & AI Command Center** demo end-to-end. It is written so an AI
agent (or a person) with no prior context can follow it top to bottom. Every step
here was executed and verified on the current deployment.

> **Target:** Databricks CLI/SDK profile **`DEFAULT`**, workspace
> `<your-workspace>`, Unity Catalog **`viewo_demo.viewo`**.
> All data is 100% synthetic. Only brand labels are Viewo Telecom's.

---

## 0. Prerequisites (verify, don't assume)

```bash
databricks --version                      # need a recent CLI (tested v1.10.0)
databricks current-user me --profile DEFAULT   # must succeed; if not: databricks auth login --profile DEFAULT
python3 -c "import numpy, pandas, yaml, pyarrow"   # generator deps
```

- Python deps for local tooling: `pip install -r requirements.txt` (or ensure
  numpy/pandas/pyarrow/pyyaml/databricks-sdk are importable).
- The two warehouses the demo uses must exist under `DEFAULT`
  (`databricks warehouses list --profile DEFAULT`):
  - **Serverless Starter (DBSQL)** `<serverless-warehouse-id>`: baseline + PREP (writes).
  - **real-time warehouse (Small)** `<real-time-warehouse-id>`: serving (reads).
  If their IDs differ, update `config/demo.yaml` (`databricks.warehouse_id`,
  `prep_warehouse_id`, and the `warehouses:` list) before deploying.

Everything reads from **`config/demo.yaml`**: it is the single source of truth
(profile, catalog, schema, warehouses, scale). Change targets there, nowhere else.

---

## 1. Generate synthetic data

```bash
python3 -m data_gen.generate --scale showcase --seed 42
```

Produces 9 Parquet datasets under `data_gen/output/` (~4.9M usage/CDR rows at
`showcase`) plus a `manifest.json` with the 7 storyline events. Scales:
`small | demo | showcase | large` (default `showcase`, set in config).

## 2. Create UC + upload data

```bash
python3 scripts/setup.py --skip-gen        # --skip-gen reuses step 1's output
```

This authenticates, resolves the warehouse, runs `sql/01_setup.sql` (creates
schema `viewo`, volume `raw_landing`, table `engine_run_log`), and uploads
all 9 datasets to `/Volumes/viewo_demo/viewo/raw_landing`.
(Omit `--skip-gen` to have it regenerate data itself.)

## 3. Deploy the bundle + build the serving layer

```bash
python3 scripts/deploy.py
```

This: re-renders `bundle/sql_job/*.sql` from `sql/*.sql`, syncs `config/` into
`app/config/`, `bundle validate`, `bundle deploy`, then runs the
**`viewo_rt_build`** job (bronze → gold → optimize → validate). Wait for
`TERMINATED SUCCESS`.

## 4. Start the app (first deploy only)

```bash
databricks bundle run viewo_command_center --profile DEFAULT -t demo \
  --var warehouse_id=<serverless-warehouse-id>
```

Ends with the app URL:
`https://<your-app-url>`.

## 5. ⚠️ Grant the app service principal (REQUIRED: not automated)

The app runs as its own **service principal**, which has NO access to the schema
by default (even though the deploying user does). Without this, the app 500s with
`INSUFFICIENT_PERMISSIONS ... does not have USE SCHEMA`.

```bash
# 5a. Find the app SP client id:
databricks apps get viewo-command-center --profile DEFAULT \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['service_principal_client_id'])"

# 5b. Grant it (replace <SP> with the client id from 5a):
databricks experimental aitools tools query \
  "GRANT USE SCHEMA ON SCHEMA viewo_demo.viewo TO \`<SP>\`" \
  "GRANT SELECT     ON SCHEMA viewo_demo.viewo TO \`<SP>\`" \
  "GRANT MODIFY ON TABLE viewo_demo.viewo.engine_run_log   TO \`<SP>\`" \
  "GRANT MODIFY ON TABLE viewo_demo.viewo.g_usage_enriched TO \`<SP>\`" \
  --output json --warehouse <serverless-warehouse-id> --profile DEFAULT
```

- `SELECT` on the schema is inherited by all gold tables (the app only reads gold).
- `MODIFY` on `engine_run_log` = interaction/run-log writes; on `g_usage_enriched`
  = LIVE mode's data-surge inserts. Both writes go through the PREP (DBSQL) warehouse.
- **Do NOT** try to `GRANT USE CATALOG`: it fails without `MANAGE` on the
  metastore-governed catalog, and it's unnecessary: the catalog already grants
  `USE CATALOG` to `account users` (which includes the app SP). Verify with
  `SHOW GRANTS ON CATALOG viewo_demo`.

UC grants apply immediately; reload the app page in the browser.

## 6. Validate end-to-end

```bash
python3 scripts/validate.py        # gold table row counts + storyline integrity
curl -s -o /dev/null -w "%{http_code}\n" -L \
  https://<your-app-url>   # expect 200
python3 -m pytest tests/ -q        # 4 offline tests
```

`validate.py` should report all 8 gold tables non-empty and the 3 telco storyline
checks passing (`data_surge_last_15m`, `network_congestion_present`,
`underperforming_campaign`).

## 7. (Optional) Measure the benchmark

Benchmarks are NOT pre-populated (we never ship unmeasured numbers). To fill the
Performance Proof page's stored comparison:

```bash
python3 scripts/benchmark.py --compare     # writes benchmarks/*.json
```

real-time warehouses auto-stop after ~10 min idle: warm both before a live demo.

---

## Gotchas that WILL bite (learned the hard way)

1. **App name ≤ 30 chars**: the app resource `name:` in `bundle/resources/app.yml`
   is `viewo-command-center`. `viewo-command-center` (32) is rejected.
2. **Service principal grants (step 5)** are mandatory and not scripted. This is
   the #1 cause of a "deployed but blank/500" app.
3. **real-time lakehouse is read-only**: all writes (build, run-log, LIVE mode) run on
   the DBSQL PREP warehouse. The app reads gold from real-time via the SDK Statement
   Execution API (`RT_SQL_BACKEND=sdk`); the Thrift SQL connector fails on real-time.
4. **`bundle/sql_job/*.sql` are auto-generated** from `sql/*.sql`: edit the source
   in `sql/`, never the rendered copies.
5. **App port 8000** + CORS/XSRF disabled (`app/app.yaml`), else the Apps proxy 502s.
6. **Streamlit ≥ 1.44** pinned in `app/requirements.txt` for `st.navigation(expanded=True)`.
7. **Timestamps → microseconds** in Parquet (the generator sets `coerce_timestamps="us"`;
   Photon rejects nanosecond timestamps).

## Teardown

```bash
./scripts/teardown.sh    # destroys bundle (app + job); prompts before dropping the UC schema
```
