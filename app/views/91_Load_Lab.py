"""Load & Concurrency Lab, run a single query or a burst of concurrent queries
against the selected warehouse and see live latency, throughput, and the exact
SQL that ran. This is the interactive counterpart to the (offline) benchmark
harness, so the audience can feel DBSQL vs real-time warehouse (Small) under load, live.
"""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402
from lib import data_access as da  # noqa: E402
from lib import queries as Q  # noqa: E402
from lib import theme as T  # noqa: E402
from lib import ui  # noqa: E402
from lib.db import active_warehouse_name, run_concurrent, schema_prefix, time_query  # noqa: E402

ui.setup_page("Laboratorio de carga")
ui.sidebar_brand()
ui.hero("Laboratorio de carga y concurrencia",
        "Lanza una consulta o una ráfaga de consultas concurrentes contra el warehouse "
        "seleccionado y observa latencia, rendimiento y el SQL exacto, en vivo, sin caché.")

if not da.is_live():
    st.warning("Vista sin conexión, conéctate al warehouse rt para usar el laboratorio.", icon="🔌")
    ui.timing_footer()
    st.stop()

prefix = schema_prefix()
wh_name = active_warehouse_name()
st.markdown(f"<span class='rt-chip' style='color:{T.INK}'>Objetivo · {wh_name}</span> "
            f"<span class='rt-subtle'>Cambia el warehouse arriba para comparar.</span>",
            unsafe_allow_html=True)

# The library of representative read queries used for both single + burst runs.
_LIB = {
    "KPI ejecutivos (titular)": Q.EXEC_KPI_HEADLINE.format(c=prefix, days=7),
    "Tendencia de ingresos por hora": Q.EXEC_REVENUE_TREND.format(c=prefix, days=14),
    "Ingresos por región": Q.EXEC_REGION_MIX.format(c=prefix, days=7),
    "Tendencia de churn": Q.EXEC_CHURN_TREND.format(c=prefix, days=14),
    "Movimientos del pulso en tiempo real": Q.PULSE_MOVERS.format(c=prefix),
    "Celdas congestionadas · latencia alta": Q.NET_CONGESTED_HIGH_TRAFFIC.format(c=prefix, region_filter=""),
    "Búsqueda de celdas por atributos": Q.NET_SITE_LOOKUP.format(
        c=prefix, brand_filter="", tech_filter="", region_filter=""),
    "Presión de operaciones por región": Q.OPS_REGION.format(c=prefix),
    "Escaneo intensivo · agregado de tráfico (60 d)": (
        f"SELECT region, brand, COUNT(*) sessions, SUM(revenue) rev, "
        f"SUM(data_volume_mb) data_mb, AVG(realized_margin_pct) margin "
        f"FROM {prefix}.g_usage_enriched GROUP BY region, brand ORDER BY rev DESC"),
}

tab_single, tab_burst, tab_race = st.tabs(
    ["▶ Consulta única", "⚡ Ráfaga concurrente", "🏁 Carrera de motores"])

# ---------------------------------------------------------------------------
# SINGLE QUERY
# ---------------------------------------------------------------------------
with tab_single:
    st.markdown("##### Ejecutar una consulta")
    q_name = st.selectbox("Consulta", list(_LIB.keys()), key="lab_single_q")
    sql = _LIB[q_name]
    with st.expander("SQL", expanded=False):
        st.code(sql, language="sql")
    if st.button("Ejecutar una vez  →", type="primary", key="lab_run_single"):
        with st.spinner(f"Ejecutando en {wh_name}…"):
            res = time_query(sql, warehouse_id=da.active_warehouse_id())
        from lib import runlog
        runlog.log_interaction(page="Load Lab · single", action="single_query",
                               warehouse_id=da.active_warehouse_id(), queries_run=1,
                               total_ms=res.get("ms"), errors=0 if res["ok"] else 1,
                               query_sample=sql)
        if res["ok"]:
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown(T.kpi("Ida y vuelta", f"{res['ms']:.0f} ms", wh_name, "flat"),
                            unsafe_allow_html=True)
            with c2:
                st.markdown(T.kpi("Filas", f"{res['rows']:,}", "devueltas", "flat"),
                            unsafe_allow_html=True)
            with c3:
                st.markdown(T.kpi("Warehouse", wh_name, "en vivo · sin caché", "flat"),
                            unsafe_allow_html=True)
        else:
            st.error(f"La consulta ha fallado: {res['error']}")

# ---------------------------------------------------------------------------
# CONCURRENCY BURST
# ---------------------------------------------------------------------------
with tab_burst:
    st.markdown("##### Lanzar una ráfaga de consultas concurrentes")
    st.caption("Simula muchos usuarios entrando a la vez en el centro de mando. "
               "real-time lakehouse mantiene la latencia más plana a medida que sube la "
               "concurrencia: ésa es la historia del servicio. Las cifras son viajes "
               "de ida y vuelta reales, sin caché.")
    c1, c2, c3 = st.columns(3)
    total = c1.select_slider("Consultas totales", [10, 25, 50, 100, 200], value=50,
                             key="lab_total")
    concurrency = c2.select_slider("Concurrencia (en paralelo)", [1, 4, 8, 16, 32], value=8,
                                   key="lab_conc")
    mix_light = c3.checkbox("Mezcla ligera (lecturas selectivas)", value=True, key="lab_light",
                            help="Activado = consultas selectivas rápidas (patrón de alta "
                                 "concurrencia). Desactivado = incluye escaneos agregados intensivos.")

    if st.button("Lanzar ráfaga  →", type="primary", key="lab_run_burst"):
        light = ["KPI ejecutivos (titular)", "Ingresos por región", "Movimientos del pulso en tiempo real",
                 "Búsqueda de celdas por atributos", "Presión de operaciones por región"]
        heavy = light + ["Escaneo intensivo · agregado de tráfico (60 d)", "Tendencia de ingresos por hora"]
        pool_names = light if mix_light else heavy
        # Build the submission list by cycling the chosen mix up to `total`.
        sql_list = [_LIB[pool_names[i % len(pool_names)]] for i in range(total)]
        with st.spinner(f"Lanzando {total} consultas · {concurrency} en paralelo sobre {wh_name}…"):
            r = run_concurrent(sql_list, concurrency, warehouse_id=da.active_warehouse_id())

        from lib import runlog
        runlog.log_interaction(
            page="Load Lab · burst", action="concurrency_burst",
            warehouse_id=da.active_warehouse_id(), queries_run=r["submitted"],
            concurrency=concurrency, total_ms=(r["wall_s"] * 1000.0),
            p50_ms=r["p50_ms"], p95_ms=r["p95_ms"],
            throughput_qps=r["throughput_qps"], errors=r["errors"],
            query_sample=sql_list[0] if sql_list else "")

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(T.kpi("Rendimiento", f"{r['throughput_qps']} cons/s",
                              f"{wh_name}", "up"), unsafe_allow_html=True)
        with k2:
            st.markdown(T.kpi("Latencia p95", f"{r['p95_ms']:.0f} ms",
                              f"p50 {r['p50_ms']:.0f} · p99 {r['p99_ms']:.0f}", "flat"),
                        unsafe_allow_html=True)
        with k3:
            st.markdown(T.kpi("Tiempo total", f"{r['wall_s']:.1f} s",
                              f"{r['succeeded']}/{r['submitted']} correctas", "flat"),
                        unsafe_allow_html=True)
        with k4:
            st.markdown(T.kpi("Errores", str(r["errors"]),
                              "bajo carga", "down" if r["errors"] else "flat"),
                        unsafe_allow_html=True)

        # Latency distribution, manual bins so we can apply the graphite gradient
        # (tallest bin darkest), consistent with the other bar charts.
        if r["latencies_ms"]:
            import numpy as np
            st.markdown("##### Distribución de latencia (por consulta)")
            vals = np.asarray(r["latencies_ms"], dtype=float)
            counts, edges = np.histogram(vals, bins=min(30, max(5, len(vals) // 2 or 5)))
            centers = (edges[:-1] + edges[1:]) / 2
            fig = go.Figure(go.Bar(
                x=[round(c, 0) for c in centers], y=counts.tolist(),
                marker=dict(color=ui._gradient_colors(counts.tolist()), line=dict(width=0)),
                hovertemplate="%{y} consultas · ~%{x:.0f} ms<extra></extra>"))
            fig.update_layout(xaxis_title="ms", yaxis_title="consultas", bargap=0.05)
            T.plotly_layout(fig, height=300, legend=False)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        # Keep a comparison ledger across runs so the audience sees DBSQL vs real-time.
        ledger = st.session_state.setdefault("lab_ledger", [])
        ledger.append({"warehouse": wh_name, "concurrency": concurrency,
                       "queries": r["submitted"], "qps": r["throughput_qps"],
                       "p50_ms": r["p50_ms"], "p95_ms": r["p95_ms"],
                       "p99_ms": r["p99_ms"], "errors": r["errors"]})
        st.markdown("##### Registro comparativo, cambia el warehouse arriba y vuelve a ejecutar")
        st.dataframe(pd.DataFrame(ledger[-12:]), use_container_width=True, hide_index=True)
        if st.button("Borrar registro", key="lab_clear_ledger"):
            st.session_state["lab_ledger"] = []

# ---------------------------------------------------------------------------
# ENGINE RACE, same query, all engines at once, fastest wins
# ---------------------------------------------------------------------------
with tab_race:
    from config.loader import load as _load

    from lib.db import race_engines
    st.markdown("##### La misma consulta en todos los motores a la vez, gana el más rápido")
    st.caption("Lanza la misma consulta a Serverless (DBSQL) y a real-time warehouse (Small) en paralelo "
               "y muestra el tiempo de ida y vuelta en cada uno. Arranca antes el warehouse "
               "real-time para comparar en estado estable y no el arranque en frío.")
    race_q = st.selectbox("Consulta", list(_LIB.keys()),
                          index=list(_LIB.keys()).index("Escaneo intensivo · agregado de tráfico (60 d)")
                          if "Escaneo intensivo · agregado de tráfico (60 d)" in _LIB else 0,
                          key="lab_race_q")
    if st.button("🏁 Que compitan los motores  →", type="primary", key="lab_run_race"):
        whs = _load().get("warehouses", [])
        with st.spinner("Compitiendo en paralelo…"):
            results = race_engines(_LIB[race_q], whs)
        if results:
            winner = next((r for r in results if r["ok"]), None)
            slowest = max((r["ms"] for r in results if r["ok"]), default=None)
            for i, r in enumerate(results):
                # real-time warehouse in red, Serverless/DBSQL in black.
                col = "#c0392b" if "rt" in r["name"].lower() else T.INK
                if not r["ok"]:
                    st.markdown(T.alert("critical", f"{r['name']}, ha fallado",
                                        r["error"] or "", "ERROR"), unsafe_allow_html=True)
                    continue
                pct = (r["ms"] / slowest) if slowest else 1.0
                medal = "🥇" if i == 0 else ("🥈" if i == 1 else "🥉")
                speedup = (f" · {slowest / r['ms']:.1f}× más rápido que el más lento"
                           if slowest and r["ms"] and r is winner and len(results) > 1 else "")
                st.markdown(
                    f"<div style='margin:8px 0'>"
                    f"<div style='display:flex;justify-content:space-between;font-weight:700;"
                    f"color:{T.INK};font-size:0.9rem'>"
                    f"<span>{medal} {r['name']} <span style='color:{T.TEXT_MUTED};"
                    f"font-weight:500'>· {r['engine']}</span></span>"
                    f"<span>{r['ms']:.0f} ms{speedup}</span></div>"
                    f"<div style='background:{T.GREY_LINE};height:16px;margin-top:4px'>"
                    f"<div style='background:{col};height:16px;width:{max(4, pct*100):.0f}%'></div>"
                    f"</div></div>", unsafe_allow_html=True)
            if winner:
                st.success(f"🏆 El más rápido: **{winner['name']}** con {winner['ms']:.0f} ms.")
            # Log the race (one row per engine result path via burst-style entry).
            from lib import runlog
            for r in results:
                if r["ok"]:
                    runlog.log_interaction(page="Load Lab · race", action="single_query",
                                           warehouse_id=next((w["id"] for w in whs
                                                              if w["name"] == r["name"]), None),
                                           queries_run=1, total_ms=r["ms"], query_sample=_LIB[race_q])

st.markdown("---")
st.caption("Consejo: ejecuta la misma ráfaga en Serverless Starter (DBSQL) y luego en "
           "real-time warehouse (Small), el registro guarda cada ejecución para comparar rendimiento y "
           "latencia de cola. Arranca antes el warehouse real-time para excluir el arranque en frío.")

ui.timing_footer()
