"""Real-Time Network Pulse, 'what changed in the last 15 minutes'."""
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

ui.setup_page("Pulso en Tiempo Real")
ui.sidebar_brand()
ui.hero("Pulso de Red en Tiempo Real",
        "Visión de los últimos 15 minutos en el estate, tráfico en alza, anomalías emergentes "
        "y dónde actuar primero.")

movers = da.pulse_movers()
anomalies = da.pulse_anomalies()

# Headline pulse metrics
if len(movers):
    rev15 = movers["rev_15m"].sum()
    data15 = movers["data_15m"].sum()
    surging = int((movers["rev_change_pct"].fillna(0) > 0.5).sum())
    ui.kpi_row([
        {"label": "Ingresos · últimos 15m", "value": ui.money(rev15), "delta": "rodante", "direction": "up"},
        {"label": "Tráfico de datos · 15m", "value": f"{ui.num(data15)} MB", "direction": "flat"},
        {"label": "Servicios en alza", "value": str(surging), "delta": ">+50%", "direction": "up"},
        {"label": "Regiones activas", "value": str(movers["region"].nunique()), "direction": "flat"},
    ])

st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

c1, c2 = st.columns([2, 3])
with c1:
    st.markdown("##### 🚨 Tarjetas de anomalía · ordenadas por urgencia")
    if len(anomalies):
        ranked = anomalies.sort_values("rev_15m", ascending=False).head(6)
        for _, r in ranked.iterrows():
            chg = r.get("rev_change_pct")
            sev = "critical" if (chg is None or chg != chg or chg > 1.0) else \
                  "serious" if chg > 0.5 else "warning"
            chg_txt = "nuevo / sin línea base previa" if (chg is None or chg != chg) else f"+{100*chg:.0f}% vs 15m anterior"
            st.markdown(T.alert(
                sev, f"{T.brand_name(r['brand'])} · {r['service_type']}, {r['region']}",
                f"{ui.money(r['rev_15m'])} en los últimos 15 min · {chg_txt} · "
                f"+{int(r.get('sessions_delta', 0))} sesiones.",
                "PICO"), unsafe_allow_html=True)
    else:
        st.info("No hay anomalías en la ventana actual.")
with c2:
    st.markdown("##### Principales movedores · últimos 15 minutos")
    if len(movers):
        top = movers.sort_values("data_15m", ascending=False).head(12).copy()
        top["Brand"] = top["brand"].map(T.brand_name)
        ui.bar_chart(top.assign(label=top["Brand"] + " · " + top["service_type"]),
                     "label", "data_15m", height=420, horizontal=True)

st.markdown("##### Historial completo del pulso")
if len(movers):
    show = movers.copy()
    show["brand"] = show["brand"].map(T.brand_name)
    show = show.rename(columns={"rev_15m": "ingresos_15m", "data_15m": "datos_mb_15m",
                                "rev_change_pct": "cambio_vs_anterior"})
    ui.styled_table(show.sort_values("datos_mb_15m", ascending=False), height=320)

st.markdown(T.action(
    "Actúa sobre la anomalía principal ahora",
    "El centro de mando detecta el pico de tráfico antes de lo que lo haría una persona. "
    "Reequilibra capacidad, prioriza la celda afectada e informa al equipo de red regional "
    "en una sola acción."),
    unsafe_allow_html=True)

ui.timing_footer()
