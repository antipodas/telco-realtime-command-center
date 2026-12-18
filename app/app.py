"""Viewo Telecom Real-Time Network & AI Command Center, navigation host.

Uses st.navigation so every section shows in the sidebar from the start (no
"show more" truncation) with premium, explicit titles. Each section lives in
app/views/*.py. Run locally: `streamlit run app/app.py`; deployed as a Databricks App.
"""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parent
_ROOT = _APP_DIR.parent
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st  # noqa: E402
from lib import theme as T  # noqa: E402

st.set_page_config(page_title="real-time lakehouse · Viewo Telecom Network & AI Command Center",
                   page_icon="📡", layout="wide",
                   initial_sidebar_state="expanded")
st.session_state["_rt_page_configured"] = True
st.markdown(T.css(), unsafe_allow_html=True)

PAGES_DIR = _APP_DIR / "views"

# Grouped nav sections. Splitting the 13 pages into small groups keeps each
# group short enough that Streamlit renders them fully expanded (no "Show more"
# truncation, which triggers on long single sections). (file, Title, icon)
_GROUPS = {
    "CENTRO DE MANDO": [
        ("0_Executive_Overview.py",      "Visión ejecutiva",          ":material/dashboard:"),
        ("1_Brand_Region_Drilldown.py",  "Marca y región",            ":material/travel_explore:"),
        ("2_Real_Time_Pulse.py",         "Pulso en tiempo real",      ":material/bolt:"),
        ("8_Scenario_Churn_Spike.py",    "Diagnóstico de escenario",  ":material/query_stats:"),
    ],
    "RED Y CLIENTE": [
        ("3_Subscriber_Intelligence.py", "Inteligencia de cliente",   ":material/groups:"),
        ("4_Network_Health.py",          "Salud de red",              ":material/cell_tower:"),
        ("5_Service_Operations.py",      "Operaciones de servicio",   ":material/build:"),
        ("6_Campaigns.py",               "Activación de campañas",    ":material/campaign:"),
    ],
    "IA Y RENDIMIENTO": [
        ("7_AI_Analyst.py",              "Analista IA de red",        ":material/smart_toy:"),
        ("9_Performance_Proof.py",       "Prueba de rendimiento",     ":material/speed:"),
        ("91_Load_Lab.py",               "Laboratorio de carga",      ":material/bolt:"),
        ("93_Engine_History.py",         "Histórico de motores",      ":material/history:"),
        ("92_About_Demo.py",             "Sobre esta demo",           ":material/info:"),
    ],
}

_first = True
nav_dict = {}
for section, items in _GROUPS.items():
    section_pages = []
    for f, title, icon in items:
        section_pages.append(
            st.Page(str(PAGES_DIR / f), title=title, icon=icon, default=_first))
        _first = False
    nav_dict[section] = section_pages

# expanded=True forces ALL sections/links to render from the start (no "Show more"
# truncation, which otherwise appears on smaller viewports / incognito windows).
# Requires Streamlit >= 1.44 (pinned in app/requirements.txt); fall back gracefully
# on older runtimes where the kwarg doesn't exist.
try:
    nav = st.navigation(nav_dict, expanded=True)
except TypeError:
    nav = st.navigation(nav_dict)
nav.run()
