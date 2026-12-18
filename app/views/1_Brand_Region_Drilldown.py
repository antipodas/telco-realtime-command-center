"""Brand & region drill-down with live filters."""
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

ui.setup_page("Desglose")
ui.sidebar_brand()
ui.hero("Desglose por marca y región",
        "Divide el estate por marca, región, canal y tiempo, las mismas tablas gold "
        "gobernadas, filtradas en milisegundos.")

REGIONS = ["All", "España", "Latam Norte", "Latam Sur", "Brasil", "Europa"]
BRANDS = ["All"] + list(T.BRANDS.keys())
CHANNELS = ["All", "network", "touchpoint"]
_CH_NAMES = {"network": "Red", "touchpoint": "Canal comercial/atención"}

f1, f2, f3, f4 = st.columns(4)
brand = f1.selectbox("Marca", BRANDS, format_func=lambda b: T.brand_name(b) if b != "All" else "Todas las marcas")
region = f2.selectbox("Región", REGIONS,
                      format_func=lambda r: "Todas las regiones" if r == "All" else r)
channel = f3.selectbox("Canal", CHANNELS,
                       format_func=lambda c: _CH_NAMES.get(c, c) if c != "All" else "Todos los canales")
days = f4.select_slider("Ventana", [1, 3, 7, 14, 30], value=7, format_func=lambda d: f"Últimos {d}d")

df = da.drilldown(days, brand, region, channel)

if len(df):
    tot_rev = df["revenue"].sum()
    tot_data = df["data_volume_mb"].sum()
    avg_margin = (df["margin_pct"] * df["revenue"]).sum() / max(tot_rev, 1)
    avg_lat = df["avg_latency_ms"].mean() if "avg_latency_ms" in df else 0
    ui.kpi_row([
        {"label": "Ingresos", "value": ui.money(tot_rev), "direction": "flat"},
        {"label": "Volumen de datos", "value": f"{ui.num(tot_data)} MB", "direction": "flat"},
        {"label": "Margen ponderado", "value": ui.pct(avg_margin), "direction": "flat"},
        {"label": "Latencia media", "value": f"{avg_lat:.0f} ms", "direction": "flat"},
    ])
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("##### Ingresos por marca")
        g = df.groupby("brand", as_index=False)["revenue"].sum().sort_values("revenue", ascending=False)
        g["brand_name"] = g["brand"].map(T.brand_name)
        ui.bar_chart(g, "brand_name", "revenue", color_by="brand", height=300)
    with c2:
        st.markdown("##### Ingresos por región")
        g2 = df.groupby("region", as_index=False)["revenue"].sum().sort_values("revenue", ascending=False)
        ui.bar_chart(g2, "region", "revenue", height=300)

    st.markdown("##### Detalle")
    show = df.copy()
    show["brand"] = show["brand"].map(T.brand_name)
    ui.styled_table(show.sort_values("revenue", ascending=False), height=340)
else:
    st.warning("No hay filas para esta combinación de filtros.")

ui.timing_footer()
