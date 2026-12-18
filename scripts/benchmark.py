#!/usr/bin/env python3
"""Performance harness for the Network & AI Command Center serving queries.

Measures real, end-to-end query latency for the representative patterns in
app/lib/queries.BENCH_SUITE against the rt warehouse. Reports p50/p95/p99
per query and a weighted overall summary. Optional concurrency mode issues many
queries in parallel to characterize behavior under load.

METHODOLOGY (also documented in docs/BENCHMARKING.md):
  * Each query is run `--warmup` times (discarded) then `--iters` times (measured).
  * Latency is wall-clock around cursor.execute + fetchall via the
    databricks-sql-connector, i.e. what the APP actually experiences.
  * We NEVER fabricate numbers. If the warehouse is unreachable we exit non-zero
    and write nothing. Cold-start (first query) is reported separately.

Usage:
    python scripts/benchmark.py                      # latency suite
    python scripts/benchmark.py --iters 30 --warmup 3
    python scripts/benchmark.py --concurrency 16 --duration 20   # load test
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import statistics as stats
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.lib import queries as Q  # noqa: E402
from app.lib.db import healthcheck, resolve_conn, run_query, schema_prefix  # noqa: E402
from scripts._common import err, info, ok, rule, warn  # noqa: E402

RUNS_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "runs"


def _render(item: dict, prefix: str) -> str:
    fmt = dict(item.get("fmt", {}))
    fmt["c"] = prefix
    # Fill any missing filter placeholders with empty strings.
    sql = item["sql"]
    for key in ("brand_filter", "region_filter", "channel_filter",
                "category_filter", "days"):
        if "{" + key + "}" in sql and key not in fmt:
            fmt[key] = "" if key != "days" else 7
    return sql.format(**fmt)


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return float("nan")
    s = sorted(vals)
    k = max(0, min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1)))))
    return s[k]


def latency_suite(iters: int, warmup: int, warehouse_id: str | None = None,
                  label: str | None = None) -> dict:
    prefix = schema_prefix()
    rule(f"Latency suite{f' · {label}' if label else ''}")
    info(f"warehouse={label or resolve_conn().http_path} source={resolve_conn().source}")
    info(f"schema={prefix}  iters={iters}  warmup={warmup}  queries={len(Q.BENCH_SUITE)}")

    results = []
    cold_start = None
    for item in Q.BENCH_SUITE:
        sql = _render(item, prefix)
        # warmup
        for _ in range(warmup):
            try:
                _, _, dt = run_query(sql, warehouse_id=warehouse_id)
                if cold_start is None:
                    cold_start = dt
            except Exception as e:  # noqa: BLE001
                err(f"{item['name']}: {e}")
                return {"error": str(e)}
        samples = []
        rows_returned = 0
        for _ in range(iters):
            _, rows, dt = run_query(sql, warehouse_id=warehouse_id)
            samples.append(dt * 1000.0)  # ms
            rows_returned = len(rows)
        rec = {
            "name": item["name"], "desc": item["desc"], "weight": item["weight"],
            "rows": rows_returned, "iters": iters,
            "p50_ms": round(_pct(samples, 50), 1),
            "p95_ms": round(_pct(samples, 95), 1),
            "p99_ms": round(_pct(samples, 99), 1),
            "min_ms": round(min(samples), 1),
            "max_ms": round(max(samples), 1),
            "mean_ms": round(stats.mean(samples), 1),
        }
        results.append(rec)
        ok(f"{item['name']:<26} p50={rec['p50_ms']:>7}ms  p95={rec['p95_ms']:>7}ms  "
           f"p99={rec['p99_ms']:>7}ms  rows={rec['rows']}")

    total_w = sum(r["weight"] for r in results) or 1
    weighted_p50 = sum(r["p50_ms"] * r["weight"] for r in results) / total_w
    weighted_p95 = sum(r["p95_ms"] * r["weight"] for r in results) / total_w
    return {
        "mode": "latency",
        "cold_start_ms": round((cold_start or 0) * 1000, 1),
        "weighted_p50_ms": round(weighted_p50, 1),
        "weighted_p95_ms": round(weighted_p95, 1),
        "queries": results,
    }


def concurrency_test(concurrency: int, duration: int) -> dict:
    """Fire queries in parallel for `duration` seconds; measure throughput + tail."""
    prefix = schema_prefix()
    rule("Concurrency / load test")
    info(f"concurrency={concurrency} duration={duration}s")
    # Use the lighter, high-frequency queries as the load mix.
    mix = [i for i in Q.BENCH_SUITE if i["name"] in
           ("exec_kpi_headline", "pulse_movers", "net_site_lookup",
            "net_congested_high_traffic", "exec_region_mix")]
    rendered = [_render(i, prefix) for i in mix]

    stop_at = time.time() + duration
    latencies: list[float] = []
    errors = 0

    def worker() -> None:
        nonlocal errors
        idx = 0
        while time.time() < stop_at:
            sql = rendered[idx % len(rendered)]
            idx += 1
            try:
                _, _, dt = run_query(sql)
                latencies.append(dt * 1000.0)
            except Exception:  # noqa: BLE001
                errors += 1

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=concurrency) as ex:
        futs = [ex.submit(worker) for _ in range(concurrency)]
        for f in futs:
            f.result()
    wall = time.time() - t0

    n = len(latencies)
    qps = n / wall if wall else 0
    res = {
        "mode": "concurrency",
        "concurrency": concurrency,
        "duration_s": round(wall, 1),
        "queries_executed": n,
        "errors": errors,
        "throughput_qps": round(qps, 1),
        "p50_ms": round(_pct(latencies, 50), 1),
        "p95_ms": round(_pct(latencies, 95), 1),
        "p99_ms": round(_pct(latencies, 99), 1),
    }
    ok(f"executed={n} qps={res['throughput_qps']} p95={res['p95_ms']}ms errors={errors}")
    return res


def compare_warehouses(iters: int, warmup: int) -> dict:
    """Run the latency suite against EVERY warehouse in config.warehouses so the
    demo can show the DBSQL → real-time warehouse (Small) story."""
    from config.loader import load

    cfg = load()
    whs = cfg.get("warehouses", [])
    if not whs:
        return {"error": "no warehouses configured in config.warehouses"}

    rule("Warehouse comparison")
    per_wh = []
    for wh in whs:
        label = f"{wh['name']} ({wh.get('engine', '?')}, {wh.get('size', '?')})"
        res = latency_suite(iters, warmup, warehouse_id=wh["id"], label=label)
        if "error" in res:
            warn(f"{label}: {res['error']}, skipping")
            continue
        per_wh.append({
            "id": wh["id"], "name": wh["name"], "engine": wh.get("engine"),
            "size": wh.get("size"), "role": wh.get("role"),
            "cold_start_ms": res["cold_start_ms"],
            "weighted_p50_ms": res["weighted_p50_ms"],
            "weighted_p95_ms": res["weighted_p95_ms"],
            "queries": res["queries"],
        })
        ok(f"{wh['name']:<28} weighted p50={res['weighted_p50_ms']}ms "
           f"p95={res['weighted_p95_ms']}ms")
    return {"mode": "comparison", "warehouses": per_wh}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iters", type=int, default=20)
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--concurrency", type=int, default=0,
                    help="If >0, run a load test instead of the latency suite.")
    ap.add_argument("--duration", type=int, default=15)
    ap.add_argument("--compare", action="store_true",
                    help="Run the latency suite against every warehouse in "
                         "config.warehouses (DBSQL vs real-time Small).")
    args = ap.parse_args()

    hc = healthcheck()
    if not hc.get("ok"):
        err(f"Warehouse not reachable: {hc.get('error')}")
        warn("Check the profile in RT_PROFILE, then run: databricks auth login --profile <your-profile>")
        return 2
    ok(f"connectivity ok (probe {hc['latency_s']}s, source={hc['source']})")

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if args.compare:
        payload = compare_warehouses(args.iters, args.warmup)
        if "error" in payload:
            err(payload["error"]); return 1
        fname = RUNS_DIR / f"comparison_{ts}.json"
    elif args.concurrency > 0:
        payload = concurrency_test(args.concurrency, args.duration)
        fname = RUNS_DIR / f"concurrency_{ts}.json"
    else:
        payload = latency_suite(args.iters, args.warmup)
        if "error" in payload:
            return 1
        fname = RUNS_DIR / f"latency_{ts}.json"

    payload["timestamp_utc"] = ts
    payload["connection_source"] = hc["source"]
    with open(fname, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    if payload["mode"] == "comparison":
        # The Performance Proof page reads this to show the scaling story.
        comp = RUNS_DIR.parent / "comparison_summary.json"
        with open(comp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        ok(f"wrote {fname}")
        ok(f"updated {comp}")
        rule("Comparison summary")
        for w in payload["warehouses"]:
            print(f"  {w['name']:<28} p50={w['weighted_p50_ms']:>7}ms  "
                  f"p95={w['weighted_p95_ms']:>7}ms  cold={w['cold_start_ms']:>7}ms")
        return 0

    # Update the "latest" summary that BENCHMARKING.md + the app read.
    latest = RUNS_DIR.parent / "latest_summary.json"
    with open(latest, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    ok(f"wrote {fname}")
    ok(f"updated {latest}")
    if payload["mode"] == "latency":
        rule("Summary")
        print(f"  cold start:     {payload['cold_start_ms']} ms")
        print(f"  weighted p50:   {payload['weighted_p50_ms']} ms")
        print(f"  weighted p95:   {payload['weighted_p95_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
