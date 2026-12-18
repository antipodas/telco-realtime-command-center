"""Engine Comparison History, reads the engine_run_log Delta table and shows how
each warehouse (DBSQL vs real-time warehouse (Small)) performed across every interaction people
made during the demo: who ran it, when, latency, queries, throughput.
"""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from lib import data_access as da  # noqa: E402
from lib import runlog  # noqa: E402
from lib import theme as T  # noqa: E402
from lib import ui  # noqa: E402

ui.setup_page("Histórico de motores")
ui.sidebar_brand()
ui.hero("Comparativa de motores, histórico",
        "Cada interacción con un warehouse durante esta demo, registrada en una tabla "
        "Delta gobernada: quién, cuándo, qué motor, latencia y rendimiento. Compara cómo "
        "se han comportado DBSQL y real-time warehouse (Small) con clics reales.")

if not da.is_live():
    st.warning("Vista sin conexión, conéctate a rt para leer el registro.", icon="🔌")
    ui.timing_footer()
    st.stop()

df = runlog.read_log(500)
if df.empty:
    st.info("Todavía no hay interacciones registradas. Navega por algunas páginas y usa el "
            "**Laboratorio de carga y concurrencia** en distintos warehouses: cada "
            "interacción queda registrada aquí (escribe el service principal de la app; "
            "la fila guarda el usuario de SSO).", icon="🗒️")
    ui.timing_footer()
    st.stop()

# Coerce numerics
for c in ("total_ms", "p50_ms", "p95_ms", "throughput_qps", "queries_run",
          "concurrency", "errors", "usage_rows"):
    if c in df.columns:
        df[c] = df[c].astype(float)

# --- Headline: interactions + engines seen -----------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.markdown(T.kpi("Interacciones registradas", f"{len(df):,}", "todos los usuarios", "flat"), unsafe_allow_html=True)
c2.markdown(T.kpi("Motores utilizados", str(df["warehouse_name"].nunique()),
                  "warehouses", "flat"), unsafe_allow_html=True)
c3.markdown(T.kpi("Usuarios", str(df["user_email"].nunique()), "distintos", "flat"),
            unsafe_allow_html=True)
c4.markdown(T.kpi("Ráfagas", str(int((df["action"] == "concurrency_burst").sum())),
                  "pruebas de carga", "flat"), unsafe_allow_html=True)

st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

# --- Per-engine averages -----------------------------------------------------
# Fixed, high-contrast colour per engine for maximum legibility:
#   real-time warehouse → red · DBSQL/Serverless → black.
def _engine_color(name: str) -> str:
    n = (name or "").lower()
    if "rt" in n:
        return "#c0392b"          # red
    return T.INK                  # black (Serverless / DBSQL / other)


st.markdown("##### Latencia media por motor, en todas las interacciones")
by_engine = (df.groupby("warehouse_name")
             .agg(interactions=("warehouse_name", "size"),
                  avg_total_ms=("total_ms", "mean"),
                  avg_p95_ms=("p95_ms", "mean"),
                  avg_qps=("throughput_qps", "mean"))
             .reset_index()
             .sort_values("avg_total_ms"))
cc = st.columns(2)
with cc[0]:
    fig = go.Figure(go.Bar(x=by_engine["warehouse_name"], y=by_engine["avg_total_ms"],
                           marker_color=[_engine_color(w) for w in by_engine["warehouse_name"]],
                           hovertemplate="%{y:.0f} ms<extra></extra>"))
    fig.update_layout(yaxis_title="ms totales (media)")
    T.plotly_layout(fig, height=300, legend=False)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
with cc[1]:
    bursts = df[df["action"] == "concurrency_burst"]
    if len(bursts):
        g = bursts.groupby("warehouse_name")["throughput_qps"].mean().reset_index()
        fig2 = go.Figure(go.Bar(x=g["warehouse_name"], y=g["throughput_qps"],
                                marker_color=[_engine_color(w) for w in g["warehouse_name"]],
                                hovertemplate="%{y:.1f} q/s<extra></extra>"))
        fig2.update_layout(yaxis_title="rendimiento medio (cons/s) · ráfagas")
        T.plotly_layout(fig2, height=300, legend=False)
        st.plotly_chart(fig2, use_container_width=True, config={"displayModeBar": False})
    else:
        st.caption("Lanza una ráfaga concurrente en el laboratorio de carga para ver el rendimiento.")

st.dataframe(by_engine.round(1), use_container_width=True, hide_index=True)

# --- Latency over time (the sequence of clicks) ------------------------------
st.markdown("##### Latencia a lo largo de la secuencia de interacciones")
st.caption("Cada punto es una interacción, real-time warehouse (Small) en rojo, Serverless (DBSQL) "
           "en negro. Fíjate en cómo real-time se mantiene bajo y plano mientras se cambia de "
           "motor de un lado a otro.")
fig3 = go.Figure()
for wh in sorted(df["warehouse_name"].dropna().unique()):
    d = df[df["warehouse_name"] == wh].sort_values("run_ts")
    fig3.add_trace(go.Scatter(x=d["run_ts"], y=d["total_ms"], name=wh, mode="lines+markers",
                              line=dict(color=_engine_color(wh), width=2.5),
                              marker=dict(color=_engine_color(wh), size=7)))
fig3.update_layout(yaxis_title="ms totales")
T.plotly_layout(fig3, height=320, legend=True)
st.plotly_chart(fig3, use_container_width=True, config={"displayModeBar": False})

# --- Full log ---------------------------------------------------------------
head_l, head_r = st.columns([3, 1])
with head_l:
    st.markdown("##### Registro completo de interacciones")
with head_r:
    if st.button("🗑 Borrar registro", key="rt_clear_runlog", use_container_width=True):
        ok, msg = runlog.clear_run_log()
        if not ok:
            st.session_state["_rt_clear_err"] = msg
        st.rerun()   # re-read the (now empty) log and repaint immediately

if st.session_state.pop("_rt_clear_err", None):
    st.error("No se ha podido borrar el registro, comprueba que el service principal "
             "de la app tiene MODIFY sobre engine_run_log.")

show = df.copy()
show = show.rename(columns={"warehouse_name": "engine_wh"})
ui.styled_table(show[["run_ts", "user_email", "page", "action", "engine_wh",
                      "warehouse_engine", "queries_run", "concurrency", "total_ms",
                      "p95_ms", "throughput_qps", "errors", "usage_rows"]], height=360)

st.caption("Las filas las escribe el service principal de la app en el warehouse de "
           "preparación (DBSQL), real-time lakehouse es de sólo lectura, y cada fila guarda el "
           "usuario de SSO que la provocó. Tabla: engine_run_log.")

ui.timing_footer()
