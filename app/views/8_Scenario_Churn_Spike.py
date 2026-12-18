"""Signature one-click scenario:
'Why is Premium Convergent churn spiking in España?'
Stitches churn funnel + network health + campaign + service-ops into one diagnosis.
"""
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

ui.setup_page("Escenario")
ui.sidebar_brand()
ui.hero("Escenario: Diagnóstico de Churn",
        "Un clic unifica churn, salud de red, campañas y operaciones en un análisis de causa "
        "raíz, cuando señales fragmentadas se convierten en una respuesta única.")

c1, c2, c3 = st.columns([2, 2, 1])
brand = c1.selectbox("Marca", list(T.BRANDS.keys()),
                     index=list(T.BRANDS.keys()).index("FUSION") if "FUSION" in T.BRANDS else 0,
                     format_func=T.brand_name)
region = c2.selectbox("Región", ["España", "Latam Norte", "Latam Sur", "Brasil", "Europa"])
run = c3.button("Diagnosticar  →", type="primary", use_container_width=True)

st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

if run or True:  # always render with defaults so the panel is never blank
    res = da.scenario_churn_spike(region, brand)
    r = res.iloc[0] if len(res) else None
    if r is not None:
        today = r.get("churn_today") or 0
        avg = r.get("churn_avg") or 0
        delta = (today - avg) / avg if avg else 0
        congested = int(r.get("congested_sites") or 0)
        latency = r.get("avg_latency") or 0
        under = int(r.get("underperforming_campaigns") or 0)
        ops = r.get("service_ops_pressure") or 0

        ui.kpi_row([
            {"label": "Churn actual", "value": ui.pct(today),
             "delta": f"{100*delta:+.0f}% vs media",
             "direction": "down" if delta > 0.05 else "flat"},
            {"label": "Celdas congestionadas", "value": str(congested),
             "delta": f"latencia {latency:.0f} ms", "direction": "down" if congested else "flat"},
            {"label": "Campañas bajo rendimiento", "value": str(under),
             "direction": "down" if under else "flat"},
            {"label": "Presión de operaciones", "value": f"{ops:.2f}",
             "direction": "down" if ops > 0.55 else "flat"},
        ])

        st.markdown("### 🔍 Análisis de causa raíz")
        # alert() renders raw HTML, so use <b> (not markdown **) for emphasis.
        drivers = []
        if delta > 0.05:
            drivers.append(f"El churn de <b>{T.brand_name(brand)}</b> en <b>{region}</b> está "
                           f"<b>{abs(100*delta):.0f}% por encima</b> de su media reciente.")
        if congested > 0:
            drivers.append(f"<b>{congested} celdas están congestionadas</b> en {region} "
                           f"(latencia media {latency:.0f} ms), la experiencia de red se degrada "
                           f"justo donde los clientes se dan de baja.")
        if under > 0:
            drivers.append(f"<b>{under} campaña(s) dirigida(s) a esta marca tienen bajo rendimiento</b>, "
                           f"por lo que la retención comercial no está compensando la fuga.")
        if ops > 0.5:
            drivers.append(f"<b>La presión de operaciones es elevada</b> (índice {ops:.2f}), con "
                           f"backlog de tickets y SLA en riesgo que alarga la resolución de incidencias.")
        if not drivers:
            drivers.append("Sin factor dominante único, el churn está dentro del rango normal "
                           "para esta marca/región.")

        sev = "critical" if (congested and delta > 0.05) else "serious" if drivers else "good"
        st.markdown(T.alert(sev, "Diagnóstico",
                            " ".join(drivers), "CAUSA RAÍZ"), unsafe_allow_html=True)

        st.markdown(T.action(
            "Reparar la red primero, retener después",
            f"Reequilibra y repara las {congested} celdas congestionadas en {region} (redirige "
            f"capacidad de celdas vecinas), pausa la campaña de bajo rendimiento, y solo entonces "
            f"lanza la retención con la oferta de next-best-action sobre red sana. Esperar que el "
            f"churn vuelva hacia {ui.pct(avg)}."),
            unsafe_allow_html=True)

        st.markdown("##### Evidencia de apoyo")
        e1, e2 = st.columns(2)
        with e1:
            st.caption("Celdas congestionadas / latencia alta (esta región)")
            cs = da.congested_sites(region)
            if len(cs):
                ui.styled_table(cs.head(8), height=260)
        with e2:
            st.caption("Presión de operaciones por región")
            ui.styled_table(da.service_ops_region(), height=260)

ui.timing_footer()
