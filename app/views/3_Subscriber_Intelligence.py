"""Subscriber intelligence, segments, churn, next-best-action targeting."""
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

ui.setup_page("Inteligencia de cliente")
ui.sidebar_brand()
ui.hero("Inteligencia de Cliente",
        "Segmentos de valor, señales de churn, experiencia (CSAT) y next-best-action, para "
        "activar retención y upsell sobre la base gobernada, en milisegundos.")

REGIONS = ["All", "España", "Latam Norte", "Latam Sur", "Brasil", "Europa"]
region = st.selectbox("Enfoque por región", REGIONS,
                      format_func=lambda r: "Todas las regiones" if r == "All" else r)
region_arg = None if region == "All" else region

segs = da.persona_segments(region=region_arg)

tabs = st.tabs(["👥 Segmentos", "🎯 Next-Best-Action", "🔗 Propensión segmento × marca"])

with tabs[0]:
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("##### Churn por segmento, señal de retención")
        if len(segs):
            s = segs.copy()
            s["Segmento"] = s["segment_id"].map(lambda x: SEG_NAMES.get(x, x))
            s = s.sort_values("churn_rate", ascending=False)
            ui.bar_chart(s, "Segmento", "churn_rate", height=320)
    with c2:
        st.markdown("##### Activaciones por segmento")
        if len(segs):
            s2 = segs.copy()
            s2["Segmento"] = s2["segment_id"].map(lambda x: SEG_NAMES.get(x, x))
            ui.bar_chart(s2.sort_values("activations", ascending=False), "Segmento", "activations",
                         height=320, horizontal=True)
    if len(segs):
        st.markdown("##### Detalle por segmento")
        sd = segs.copy()
        sd["segment_id"] = sd["segment_id"].map(lambda x: SEG_NAMES.get(x, x))
        sd = sd.rename(columns={"segment_id": "segmento", "activation_rate": "tasa_activación",
                                "churn_rate": "tasa_churn", "avg_csat": "csat_medio"})
        ui.styled_table(sd, height=280)

with tabs[1]:
    st.markdown("##### 🎯 Next-Best-Action, planes de alto valor sobre red sana")
    st.caption("El motor de NBA solo propone planes que son **alto ARPU Y sirven sobre red de "
               "baja latencia**, para que nunca empujemos upsell hacia zonas congestionadas.")
    offers = da.nba_offers(brand=None, region=region_arg)
    if len(offers):
        o = offers.copy()
        o["brand"] = o["brand"].map(T.brand_name)
        o = o.rename(columns={"arpu_band": "banda_arpu", "throughput_mbps": "throughput_mbps",
                              "latency_ms": "latencia_ms"})
        ui.styled_table(o, height=340)
    else:
        st.info("No hay candidatos de NBA para este filtro.")

with tabs[2]:
    st.markdown("##### Segmento × afinidad de marca, matriz de propensión")
    sb = da.segment_brand()
    if len(sb):
        piv = sb.pivot_table(index="segment_id", columns="brand_affinity",
                             values="propensity_score", aggfunc="mean")
        piv.index = [SEG_NAMES.get(i, i) for i in piv.index]
        piv.columns = [T.brand_name(c) for c in piv.columns]

        # matplotlib-free heat styling: interpolate the accent color by cell value.
        vmin, vmax = float(piv.min().min()), float(piv.max().max())
        span = (vmax - vmin) or 1.0

        def _cell_style(v):
            try:
                a = 0.10 + 0.75 * (float(v) - vmin) / span
            except (TypeError, ValueError):
                a = 0.0
            return f"background-color: rgba(0,102,255,{a:.3f}); color: {T.TEXT_PRIMARY};"

        styled = piv.style.format("{:.2f}").map(_cell_style)
        st.dataframe(styled, use_container_width=True)
        st.caption("Propensión a responder a una oferta (0-1). Cruza con la tasa de churn del "
                   "segmento para priorizar retención frente a upsell.")

st.markdown(T.action(
    "Retener a Premium Convergent antes de que el churn suba",
    "El churn de este segmento repunta mientras el consumo se mantiene. Sirve el conjunto de "
    "ofertas NBA de alto ARPU sobre red sana a través de la app Mi Viewo con un incentivo de "
    "fidelización, y prioriza la reparación de red en las regiones donde el churn correlaciona "
    "con congestión."),
    unsafe_allow_html=True)

ui.timing_footer()
