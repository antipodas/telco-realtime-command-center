"""Campaign activation performance."""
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

SEG_NAMES = {
    "SEG-PREMIUM": "Premium Convergent", "SEG-FAMILY": "Family Bundles",
    "SEG-YOUNG": "Young Digital", "SEG-VALUE": "Value Seekers",
    "SEG-SME": "SME / Autónomos", "SEG-ENTERPRISE": "Enterprise",
    "SEG-IOT": "IoT Fleet",
}

ui.setup_page("Campañas")
ui.sidebar_brand()
ui.hero("Activación de Campañas",
        "Exposición → activación por audiencia y canal, comparada con el rendimiento esperado "
        "de cada tipo de campaña para identificar inmediatamente los que no funcionan.")

perf = da.campaign_perf()
aud = da.campaign_by_audience()

if len(perf):
    total_uplift = perf["attributed_arpu_uplift"].sum()
    under = perf[perf["performance_flag"] == "underperforming"]
    avg_cvr = perf["cvr"].mean()
    ui.kpi_row([
        {"label": "Uplift de ARPU atribuido", "value": ui.money(total_uplift), "direction": "up"},
        {"label": "Campañas activas", "value": str(len(perf)), "direction": "flat"},
        {"label": "Tasa activación media", "value": ui.pct(avg_cvr), "direction": "flat"},
        {"label": "Bajo rendimiento", "value": str(len(under)),
         "delta": "requieren atención", "direction": "down"},
    ])

st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

c1, c2 = st.columns(2)
with c1:
    st.markdown("##### Tasa de activación por audiencia")
    if len(aud):
        a = aud.copy()
        a["Audiencia"] = a["audience_segment"].map(lambda x: SEG_NAMES.get(x, x))
        ui.bar_chart(a.sort_values("cvr", ascending=False), "Audiencia", "cvr", height=320)
with c2:
    st.markdown("##### Uplift de ARPU por audiencia")
    if len(aud):
        a2 = aud.copy()
        a2["Audiencia"] = a2["audience_segment"].map(lambda x: SEG_NAMES.get(x, x))
        ui.bar_chart(a2.sort_values("arpu_uplift", ascending=False), "Audiencia", "arpu_uplift",
                     height=320, horizontal=True)

if len(perf) and len(perf[perf["performance_flag"] == "underperforming"]):
    st.markdown("##### 🚩 Bajo rendimiento")
    for _, r in perf[perf["performance_flag"] == "underperforming"].iterrows():
        vs = r.get("cvr_vs_type_pct", 0)
        st.markdown(T.alert(
            "warning", f"{r['campaign_id']} · {r['campaign_type']}",
            f"Tasa de activación {100*r['cvr']:.2f}%, {abs(100*vs):.0f}% por debajo del benchmark de su tipo para "
            f"{SEG_NAMES.get(r['audience_segment'], r['audience_segment'])}. "
            f"Uplift de ARPU atribuido {ui.money(r['attributed_arpu_uplift'])}.",
            "BAJO RENDIMIENTO"), unsafe_allow_html=True)

st.markdown("##### Todas las campañas")
if len(perf):
    show = perf.copy()
    show["brand"] = show["brand"].map(T.brand_name)
    show["audience_segment"] = show["audience_segment"].map(lambda x: SEG_NAMES.get(x, x))
    ui.styled_table(show.sort_values("attributed_arpu_uplift", ascending=False), height=320)

st.markdown(T.action(
    "Pausar campaña de bajo rendimiento, reasignar presupuesto",
    "Desviar presupuesto de la campaña marcada hacia la audiencia con mayor tasa de activación "
    "y emparejarla con la oferta de next-best-action para maximizar el uplift de ARPU sobre "
    "planes que sirven bien en red."),
    unsafe_allow_html=True)

ui.timing_footer()
