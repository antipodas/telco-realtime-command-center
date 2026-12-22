# Beginner walkthrough: the Viewo Telecom command center

This guide is for people who have never used Databricks. It explains what the demo shows,
what each screen means, how to run it, and how to switch it off again. If you already know
Databricks, the [README](../README.md) and [DEPLOY.md](../DEPLOY.md) have the technical version.

Everything in the demo is made up. Viewo Telecom is a fictional phone and internet company,
and every subscriber, cell tower and sale in the data is synthetic.

---

## 1. What the demo shows

A phone company has many systems. The network team watches towers and cells. The commercial
team tracks plans, customers and offers. Marketing runs campaigns. The service teams handle
installations and outages. Each system answers a different question, and each answer often
arrives a day late, in a different spreadsheet.

This demo puts those systems in one governed place and refreshes the picture every few
minutes. The app shows the company's state at a glance:

- **What changed in the last 15 minutes.** A surge of data traffic in Spain, or congested
  cells in Latin America, shows up as an alert card before a customer calls to complain.
- **Which customers are at risk.** Churn (customers leaving) and offers that suit each segment.
- **Which campaigns underperform,** and which service teams are overloaded.
- **An AI analyst.** Ask a question in plain language and the app writes the database query,
  runs it, and explains the answer.
- **How fast the data answers.** A side-by-side speed test of two ways to run the same queries.

**Why it matters for a business.** The network problem gets fixed before the complaints pile
up. The offer goes to the customers who need it. The executives, the network engineers and
the analysts all look at the same numbers, so nobody argues about whose spreadsheet is right.
The engine history page also records who ran which query, so the team can see how the
systems performed during a session.

---

## 2. Words you will meet

Only the Databricks terms this demo uses. Each one is a plain-words explanation.

- **Databricks.** A cloud service where a company stores its data and runs analysis on it.
- **Lakehouse.** The idea behind Databricks: one place for the data, with one set of rules
  about who can see it. The app's labels say "real-time lakehouse", which here means the
  serving SQL warehouse described below.
- **Workspace.** Your team's private area in Databricks, with its own web address.
- **Unity Catalog.** Databricks' system for organizing data and deciding who can read it.
- **Catalog.** The top folder in Unity Catalog. This demo uses one called `telco_rt_demo`.
- **Schema.** A folder inside a catalog. This demo uses one called `telco_rt`.
- **Table.** Data in rows and columns. The `g_` tables are the cleaned tables the app reads.
- **Volume.** A folder for raw files. This demo uses `raw_landing`, where the generated files
  are uploaded before they become tables.
- **SQL warehouse.** The engine that runs database queries. It costs money while it runs and
  should stop itself when nobody is using it.
- **Serverless.** Databricks runs the machines for you and starts them in seconds.
- **Job.** A saved set of steps that Databricks runs on demand. Here it builds the tables the
  app reads, in about 2 minutes.
- **Databricks App.** A web app hosted inside Databricks. You sign in with your company
  account. This demo's command center is one.
- **Asset Bundle.** A text file (`databricks.yml`) that lists everything to create, so the
  whole demo deploys with one command.
- **Databricks CLI.** A command-line tool that talks to Databricks from your computer.
- **Profile.** A saved login for one workspace, used by the CLI. You name it when you log in.
- **Service principal.** A robot account that the app uses to read the data, so the app does
  not need your password.
- **Foundation Model API.** AI models that Databricks hosts for you. The AI analyst uses one,
  and you pay for each use.

---

## 3. What you need before you start

- A Databricks workspace where Databricks Apps and serverless SQL are turned on, and where you
  can create a catalog (or an admin who can create it for you).
- A computer with a terminal, Python 3.10 or newer, and the Databricks CLI (this repo is
  verified with CLI v1.20.0).
- Read the README section **"Before you deploy: permissions and cost"** once. It lists the
  exact permissions and what keeps billing.

---

## 4. How to run it

These are the same commands as the [DEPLOY.md](../DEPLOY.md) runbook. Run them from the
folder that holds this repository.

1. **Log in once.** This opens a browser window:

   ```bash
   databricks auth login --profile <your-profile>
   ```

2. **Pick two SQL warehouses.** The list command prints their ids and states:

   ```bash
   python3 scripts/list_warehouses.py
   ```

   Copy one id for the prep warehouse and one for the serving warehouse, then set them:

   ```bash
   export RT_PROFILE=<your-profile>
   export DATABRICKS_CONFIG_PROFILE=$RT_PROFILE
   export RT_PREP_WAREHOUSE_ID=<prep-warehouse-id>
   export RT_WAREHOUSE_ID=<serving-warehouse-id>
   ```

3. **Create the data.** This makes the catalog, the schema and the raw volume, generates the
   fake data on your computer and uploads it. The `small` size takes about a minute:

   ```bash
   ./scripts/setup.sh small
   ```

4. **Deploy.** This creates the job and the app, builds the tables and starts the app. It
   takes about 5 minutes:

   ```bash
   ./scripts/deploy.sh
   ```

5. **Check the data.** Every table should have rows and the three storyline checks should pass:

   ```bash
   ./scripts/validate.sh
   ```

6. **Open the app.** The deploy prints its web address at the end. You can also ask for it again:

   ```bash
   databricks apps get telco-rt-command-center --profile <your-profile>
   ```

   Sign in with your workspace account. The app reads the data through its own service
   principal, so you do not give it your password.

---

## 5. What you will see, screen by screen

The app is written in Spanish, so the page names below are shown as they appear, with the
English meaning next to them. The menu on the left holds 13 pages in three groups. The table
below follows the order of the menu.

| Menu name (as shown) | In English | What to look at |
|---|---|---|
| Visión ejecutiva | Executive overview | The headline numbers: revenue, ARPU, margin, data traffic, latency, churn and service pressure. Use the "Ventana temporal" slider to change the period (1 to 30 days). The "Emitir en directo" switch injects a surge of 5G traffic in Spain and refreshes the screen by itself. "Volver al inicio" removes those injected rows again. |
| Marca y región | Brand and region drilldown | Slice the numbers by brand (Viewo Fusion, Viewo Mobile and so on), region, channel and time. |
| Pulso en tiempo real | Real-time pulse | "What changed in the last 15 minutes." Alert cards are sorted by urgency, and the "principales movedores" list shows what moved most. |
| Diagnóstico de escenario | Scenario diagnosis | One storyline stitched together from churn, congestion, campaigns and service data, to explain a root cause. |
| Inteligencia de cliente | Subscriber intelligence | Customer segments, churn, satisfaction, and the next best offer for each group. |
| Salud de red | Network health | The busiest and most congested cells, capacity at risk, and a map of pressure by area. |
| Operaciones de servicio | Service operations | Pressure per team (radio network, core, fibre, operations centre, field), open tickets and SLA risk. |
| Activación de campañas | Campaigns | How each campaign reached its audience, and which ones underperform. |
| Analista IA de red | AI analyst | Click a suggested question or type your own. The badge says who answered: "API Modelo Base" (the AI model), "Consulta diseñada" (a prepared query), or "Alternativa determinista" (the rules fallback, used when the model cannot be reached). Open "SQL generado" to see the exact query that ran. |
| Prueba de rendimiento | Performance proof | Two bars per warehouse, in milliseconds. "p50" is the typical wait, "p95" is the slow end (95 out of 100 runs were faster). Lower is faster. This page shows the results stored by the benchmark script. |
| Laboratorio de carga | Load lab | Run one query ("Consulta única"), many at once ("Ráfaga concurrente") or a race between the two engines ("Carrera de motores"). Every run is timed live. |
| Histórico de motores | Engine history | Every interaction recorded during the demo, who did it, and the average speed of each engine. |
| Sobre esta demo | About this demo | The story, the company's brands, the live row count of each table, and the catalog and schema names. |

### Words and numbers on the screens

- **ms.** Milliseconds. 1,000 ms is one second.
- **p50 and p95.** Typical and slow wait times, described above.
- **qps.** Queries per second: how many questions the engine answered each second.
- **ARPU.** Average revenue per user: the money a typical customer brings in each month.
- **Churn.** The share of customers who leave in a period.
- **Margin.** The part of revenue that is left after the direct cost of the service.
- **Cold start.** The wait while a warehouse wakes up. It is not part of the query time.

### Two things to know

- **"Real-time lakehouse" in the labels.** It names the serving warehouse. The original design
  wanted a special low-latency warehouse type. The verified setup uses a small serverless SQL
  warehouse instead, so the speed comparison is between two serverless warehouses.
- **The "last 15 minutes" story is generated around the moment you create the data.** If you
  deploy days later, run `./scripts/setup.sh small` and then `./scripts/deploy.sh` again, so
  the tables are rebuilt around the current time.

---

## 6. Clean up

Leaving the app running keeps its compute running, and a warehouse left on keeps billing until
it auto-stops. Use the commands in the README section **"Clean up"**:

```bash
./scripts/teardown.sh <your-profile> --dry-run     # check what is still deployed (changes nothing)
./scripts/teardown.sh <your-profile> --stop-only   # stop the app, keep the data
./scripts/teardown.sh <your-profile>               # delete the demo, after you type DELETE
```

The teardown deletes only what this demo created. It never touches the shared SQL warehouses
or the AI models.

---

## Where to go next

- [README](../README.md): the technical overview, the architecture and the troubleshooting table.
- [DEPLOY.md](../DEPLOY.md): the full runbook with the expected output of each step.
- [ARCHITECTURE.md](ARCHITECTURE.md): how the data flows from the generator to the app.
- [BENCHMARKING.md](BENCHMARKING.md): how the speed numbers are measured.
