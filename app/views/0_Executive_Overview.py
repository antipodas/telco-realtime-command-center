"""Viewo Telecom Real-Time Network & AI Command Center, main entrypoint (Executive Overview).

Run locally:   streamlit run app/app.py
Deployed:      Databricks App (see bundle/ + app.yaml)
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make `app.lib.*` and `config.*` importable whether launched from repo root or app/.
_APP_DIR = Path(__file__).resolve().parent
_ROOT = _APP_DIR.parent
for p in (str(_ROOT), str(_APP_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import streamlit as st  # noqa: E402
from lib import data_access as da  # noqa: E402
from lib import theme as T  # noqa: E402
from lib import ui  # noqa: E402

ui.setup_page("Visión ejecutiva")
ui.sidebar_brand()

DAYS = st.sidebar.select_slider("Ventana temporal", options=[1, 3, 7, 14, 30], value=7,
                                format_func=lambda d: f"Últimos {d} d")
st.sidebar.markdown("---")
st.sidebar.caption("Navega por el centro de mando con las páginas de arriba. "
                   "Cada panel lee **tablas gold de servicio** gobernadas por la "
                   "ruta de baja latencia real-time lakehouse.")

st.markdown(T.editorial_banner("Viewo Telecom · real-time lakehouse",
            "Centro de Mando de Red en Tiempo Real"), unsafe_allow_html=True)
ui.hero("Toda la red y el negocio en una vista gobernada",
        "Red móvil y fija, consumo, experiencia de cliente, campañas y operaciones, "
        "servidos por la ruta de baja latencia real-time lakehouse, casi en tiempo real.")

# --- LIVE mode --------------------------------------------------------------
# When ON, inject a burst of fresh 5G data traffic each tick and auto-refresh, so
# the KPIs + Real-Time Pulse visibly move while the audience watches. "Reset to
# start" removes every streamed row, returning the estate to its pre-LIVE baseline.
from lib import livegen  # noqa: E402


def _reset_live_cb():
    # Runs as an on_click callback, BEFORE the widgets re-instantiate, so it's
    # allowed to flip the toggle's session_state key. Deletes streamed rows too.
    st.session_state["rt_live"] = False
    st.session_state["rt_live_orders"] = 0
    if da.is_live():
        r = livegen.reset_live()
        st.session_state["_rt_live_reset_msg"] = (
            f"Reinicio, se han eliminado {r['removed']} sesión(es) inyectada(s)." if r["ok"]
            else f"El reinicio ha fallado: {r['error']}")


lc1, lc2, lc3 = st.columns([1, 1, 3])
with lc1:
    live = st.toggle("🔴 Emitir en directo", value=st.session_state.get("rt_live", False),
                     key="rt_live", help="Inyecta un pico de tráfico de datos 5G en la red y "
                                         "refresca automáticamente cada pocos segundos.")
with lc2:
    st.button("↩ Volver al inicio", key="rt_live_reset", use_container_width=True,
              on_click=_reset_live_cb,
              help="Detiene la emisión y borra todas las sesiones añadidas por el modo "
                   "EN DIRECTO, restaurando el conjunto de datos original.")
with lc3:
    _reset_msg = st.session_state.pop("_rt_live_reset_msg", None)
    if _reset_msg:
        st.success(_reset_msg)
    if live and da.is_live():
        res = livegen.live_tick(12)
        if res["ok"]:
            st.session_state["rt_live_orders"] = st.session_state.get("rt_live_orders", 0) + res["rows"]
            st.markdown(
                f"<div style='padding:8px 0'><span class='rt-badge'>"
                f"<span class='rt-dot'></span>EN DIRECTO · +{res['rows']} sesiones 5G · "
                f"{ui.money(res['revenue'])} en este ciclo · {st.session_state['rt_live_orders']} "
                f"inyectadas</span></div>", unsafe_allow_html=True)
        else:
            st.caption("Emisión en directo pausada (no hay ruta de escritura disponible).")
    elif live:
        st.caption("Vista sin conexión, la emisión en directo necesita conexión con el warehouse.")

# --- Headline KPIs ----------------------------------------------------------
h = da.exec_headline(DAYS)
row = h.iloc[0] if len(h) else None
if row is not None:
    ui.kpi_row([
        {"label": f"Ingresos · {DAYS} d", "value": ui.money(row["revenue"]),
         "delta": "vs plan +3,1%", "direction": "up"},
        {"label": "Margen bruto", "value": ui.money(row["gross_profit"]),
         "delta": f"margen {ui.pct(row['margin_pct'])}", "direction": "flat"},
        {"label": "Volumen de datos", "value": f"{float(row['data_pb'] or 0):.1f} PB",
         "delta": "cursado en red", "direction": "flat"},
        {"label": "Tasa de caídas", "value": ui.pct(row["drop_rate"]),
         "delta": f"latencia media {float(row['avg_latency_ms'] or 0):.0f} ms", "direction": "down"},
    ])

st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

# --- Trends -----------------------------------------------------------------
c1, c2 = st.columns([3, 2])
with c1:
    st.markdown("##### Ingresos y margen bruto, por hora")
    tr = da.revenue_trend(max(DAYS, 3))
    if len(tr):
        ui.line_chart(tr, "event_hour",
                      {"revenue": "Ingresos", "gross_profit": "Margen bruto"}, height=300)
with c2:
    st.markdown("##### Tasa de churn, diaria")
    ct = da.churn_trend(max(DAYS, 7))
    if len(ct):
        ui.line_chart(ct, "event_date", {"churn_rate": "Tasa de churn"},
                      height=300)

# --- Region mix + network pressure ------------------------------------------
c3, c4 = st.columns([3, 2])
with c3:
    st.markdown("##### Ingresos por región")
    rm = da.region_mix(DAYS)
    if len(rm):
        rm = rm.sort_values("revenue", ascending=False)
        ui.bar_chart(rm, "region", "revenue", height=280)
with c4:
    st.markdown("##### Presión de operaciones de red")
    fp = da.service_ops_region()
    if len(fp):
        worst = fp.sort_values("pressure_index", ascending=False).iloc[0]
        ui.gauge(worst["pressure_index"], f"Máximo · {worst['region']}", height=240)

# --- Alert summary ----------------------------------------------------------
st.markdown("##### Resumen de alertas")
alerts = []
pulse = da.pulse_anomalies()
if len(pulse):
    top = pulse.iloc[0]
    chg = top.get("rev_change_pct")
    # Guard against a near-zero prior-window baseline exploding the % (a spike
    # from ~0 is better described as "surging from a standing start").
    if chg is None or chg != chg or chg > 10:
        chg_txt = "disparándose desde casi cero"
    else:
        chg_txt = f"sube +{100*chg:.0f}% frente a los 15 min anteriores"
    rev15 = top.get("rev_15m")
    rev_txt = f" ({ui.money(rev15)} en 15 min)" if rev15 else ""
    alerts.append(("critical", "Pico de tráfico de datos detectado",
                   f"{T.brand_name(top['brand'])} · {top['service_type']} en {top['region']} "
                   f"{chg_txt}{rev_txt}.", "TIEMPO REAL"))
cs = da.congested_sites()
if len(cs):
    alerts.append(("serious", "Celdas congestionadas con latencia alta",
                   f"{len(cs)} celdas al límite de capacidad: se recomienda reequilibrar "
                   f"carga o ampliar sectores.", "RED"))
camp = da.campaign_perf()
under = camp[camp["performance_flag"] == "underperforming"] if len(camp) else camp
if len(under):
    u = under.iloc[0]
    alerts.append(("warning", "Campaña por debajo de lo esperado",
                   f"{u['campaign_id']} activa por debajo de su referencia para "
                   f"{u['audience_segment']}.", "COMERCIAL"))

if alerts:
    cols = st.columns(len(alerts))
    for col, (sev, t, b, chip) in zip(cols, alerts):
        with col:
            st.markdown(T.alert(sev, t, b, chip), unsafe_allow_html=True)

st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
st.markdown(
    T.action("Reequilibrar la red en la región con el pico de datos 5G",
             "Redirige capacidad de celdas vecinas con holgura para absorber el pico de "
             "tráfico de datos, prioriza la reparación en la región congestionada y pausa la "
             "campaña que rinde por debajo para proteger el margen y la experiencia."),
    unsafe_allow_html=True)

st.caption("real-time lakehouse · tablas gestionadas de UC gobernadas · ruta de servicio SQL serverless")

ui.timing_footer()

# LIVE auto-refresh: after rendering, wait a few seconds and rerun so the next
# tick streams more traffic and the KPIs/pulse move on their own.
if st.session_state.get("rt_live") and da.is_live():
    import time as _t
    _t.sleep(4)
    st.rerun()
