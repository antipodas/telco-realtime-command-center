"""Network health intelligence, top-traffic cells, congestion, capacity at risk."""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st  # noqa: E402
from lib import data_access as da  # noqa: E402
from lib import theme as T  # noqa: E402
from lib import ui  # noqa: E402

ui.setup_page("Salud de Red")
ui.sidebar_brand()
ui.hero("Inteligencia de Salud de Red",
        "Celdas con más tráfico, congestión y latencia alta, capacidad en riesgo y baja "
        "disponibilidad, la cabina del centro de operaciones de red (NOC).")

REGIONS = ["All", "España", "Latam Norte", "Latam Sur", "Brasil", "Europa"]
region = st.selectbox("Región", REGIONS,
                      format_func=lambda r: "Todas las regiones" if r == "All" else r)
region_arg = None if region == "All" else region

tabs = st.tabs(["🔥 Más tráfico", "⚠️ Congestión · latencia alta",
                "📉 Capacidad en riesgo", "📡 Baja disponibilidad"])

with tabs[0]:
    st.markdown("##### Celdas con más tráfico · últimas 24 h")
    ts = da.top_traffic_sites(region=region_arg)
    if len(ts):
        c1, c2 = st.columns([3, 2])
        with c1:
            ui.bar_chart(ts.head(10).assign(lbl=ts["site_id"]), "lbl", "data_mb_1d",
                         height=360, horizontal=True)
        with c2:
            ui.styled_table(ts[["site_id", "region", "site_type", "max_tech",
                                "data_mb_1d", "sessions_1d"]], height=360)

with tabs[1]:
    st.markdown("##### Celdas congestionadas con latencia alta, actuar ahora")
    cs = da.congested_sites(region=region_arg)
    if len(cs):
        st.error(f"{len(cs)} celdas al límite de capacidad con tráfico activo.", icon="⚠️")
        ui.styled_table(cs, height=360)
    else:
        st.success("No hay celdas congestionadas en esta región.")

with tabs[2]:
    st.markdown("##### Capacidad en riesgo, alta utilización con tráfico vivo")
    car = da.capacity_at_risk(region=region_arg)
    if len(car):
        ui.styled_table(car, height=360)
    else:
        st.success("No hay celdas con capacidad en riesgo aquí.")

with tabs[3]:
    st.markdown("##### Baja disponibilidad, celdas por debajo del 99,5%")
    la = da.low_availability(region=region_arg)
    if len(la):
        ui.styled_table(la, height=360)
    else:
        st.success("Todas las celdas por encima del umbral de disponibilidad.")

st.markdown(T.action(
    "Reequilibra antes de degradar el SLA",
    "Varias celdas congestionadas en una región se solapan con celdas vecinas con holgura de "
    "capacidad. Reequilibra carga / añade sectores primero; reserva la intervención de campo "
    "para las celdas con baja disponibilidad genuina, para proteger la experiencia y el SLA."),
    unsafe_allow_html=True)

ui.timing_footer()
