"""Fast offline tests for the synthetic generator and query rendering.

Run:  python -m pytest tests/ -q      (or: python tests/test_generator.py)
No Databricks connection required.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data_gen import generate as G  # noqa: E402


def test_generate_small_is_coherent():
    with tempfile.TemporaryDirectory() as td:
        manifest = G.generate_all("small", seed=7, out=Path(td))
        rc = manifest["row_counts"]
        # Core tables non-empty.
        for t in ("plan_catalog", "network_site_dimension", "usage_cdr_facts",
                  "subscriber_activity_events", "network_health_snapshot"):
            assert rc[t] > 0, f"{t} empty"
        # Exactly the 7 scripted storyline events present.
        types = {e["type"] for e in manifest["storyline"]["events"]}
        assert {"data_surge", "network_degradation", "campaign_underperform",
                "arpu_dilution", "service_disruption", "margin_erosion",
                "churn_spike"} <= types


def test_generate_is_stable_by_seed():
    # The generator anchors timestamps to *now* (by design, so the storyline lands
    # in the live windows), so exact row counts drift with wall-clock as diurnal
    # filtering shifts by the hour. What must be stable for a given seed is the
    # STRUCTURE: dimension sizes are anchor-independent, and fact sizes stay within
    # a tight band.
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        m1 = G.generate_all("small", seed=123, out=Path(a))
        m2 = G.generate_all("small", seed=123, out=Path(b))
        for t in ("plan_catalog", "network_site_dimension", "channel_dimension",
                  "network_health_snapshot", "campaign_events", "service_ops_signals"):
            assert m1["row_counts"][t] == m2["row_counts"][t], f"{t} not stable"
        for t in ("usage_cdr_facts", "subscriber_activity_events"):
            r1, r2 = m1["row_counts"][t], m2["row_counts"][t]
            assert abs(r1 - r2) / max(r1, 1) < 0.02, f"{t} drifted >2%"


def test_query_rendering_fills_placeholders():
    from app.lib import queries as Q

    sql = Q.EXEC_KPI_HEADLINE.format(c="cat.sch", days=7)
    assert "cat.sch.g_exec_kpis_hourly" in sql
    assert "{" not in sql  # no unfilled placeholders


def test_copilot_sanitizer_rejects_writes():
    from app.lib.copilot import _sanitize_sql

    ok = _sanitize_sql("SELECT * FROM g_usage_enriched", "cat.sch")
    assert "cat.sch.g_usage_enriched" in ok
    assert "LIMIT" in ok.upper()
    for bad in ("DELETE FROM g_usage_enriched",
                "DROP TABLE g_usage_enriched",
                "UPDATE g_usage_enriched SET x=1"):
        try:
            _sanitize_sql(bad, "cat.sch")
            raise AssertionError(f"should have rejected: {bad}")
        except ValueError:
            pass


if __name__ == "__main__":
    test_generate_small_is_coherent()
    test_generate_is_stable_by_seed()
    test_query_rendering_fills_placeholders()
    test_copilot_sanitizer_rejects_writes()
    print("✓ all tests passed")
