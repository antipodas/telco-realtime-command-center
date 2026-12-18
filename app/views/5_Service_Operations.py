"""Service operations panel, network + field-ops pressure, SLA risk, MTTR."""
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

ui.setup_page("Operaciones de servicio")
ui.sidebar_brand()
ui.hero("Operaciones de Servicio",
        "La red y el servicio de campo bajo presión, backlog de tickets, riesgo de SLA y "
        "MTTR, clasificados para que operaciones actúe antes de incumplir los SLA.")

reg = da.service_ops_region()

if len(reg):
    reg = reg.sort_values("pressure_index", ascending=False)
    worst = reg.iloc[0]
    ui.kpi_row([
        {"label": "Región de mayor presión", "value": worst["region"],
         "delta": f"índice {worst['pressure_index']:.2f}", "direction": "down"},
        {"label": "Tickets abiertos", "value": ui.num(reg["total_open_tickets"].sum()),
         "delta": "en cola", "direction": "flat"},
        {"label": "SLA cumplido medio", "value": ui.pct(reg["avg_sla_met_pct"].mean()),
         "direction": "flat"},
        {"label": "MTTR medio", "value": f"{reg['avg_mttr_hours'].mean():.1f} h",
         "delta": "reparación", "direction": "flat"},
    ])

st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

c1, c2 = st.columns([3, 2])
with c1:
    st.markdown("##### Índice de presión compuesto por región")
    if len(reg):
        ui.bar_chart(reg, "region", "pressure_index", height=320)
with c2:
    st.markdown("##### Indicador de presión por región")
    if len(reg):
        ui.gauge(worst["pressure_index"], f"Presión en {worst['region']}", height=300)

st.markdown("##### Mapa de presión de operaciones")
st.caption("Presión de operaciones por región, tamaño burbuja = tickets abiertos, intensidad "
           "roja = riesgo de SLA. La región con disrupción se ilumina.")
if len(reg):
    ui.region_map(reg, region_col="region", size_col="total_open_tickets",
                  color_col="avg_sla_risk", height=380)

st.markdown("##### Detalle por nodo operativo")
region_filter = st.selectbox("Filtrar nodos por región",
                             ["Todos"] + reg["region"].tolist() if len(reg) else ["Todos"])
nodes = da.service_ops_nodes(None if region_filter == "Todos" else region_filter)
if len(nodes):
    n = nodes.copy()
    for col in ("labor_pressure", "traffic_pressure", "sla_risk", "sla_met_pct", "mttr_hours"):
        if col in n:
            n[col] = n[col].round(3)
    ui.styled_table(n.sort_values("sla_risk", ascending=False), height=320)

st.markdown(T.action(
    f"Priorizar la región con disrupción: {worst['region'] if len(reg) else 'mayor presión'}",
    "El pico de backlog de tickets y riesgo de SLA se concentra en una región. Reasigna equipos "
    "de campo desde nodos con holgura, escala provisión de fibra y avisa proactivamente a los "
    "clientes con incidencia en riesgo para proteger el SLA y el NPS."),
    unsafe_allow_html=True)

ui.timing_footer()
