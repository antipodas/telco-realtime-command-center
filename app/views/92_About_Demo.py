"""About this Demo, the presenter's explainer. Shows what the audience is
looking at: the synthetic dataset sizes (live row counts), the architecture,
the warehouses in play, and the scripted storyline moments.
"""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from lib import data_access as da  # noqa: E402
from lib import theme as T  # noqa: E402
from lib import ui  # noqa: E402
from lib.db import schema_prefix  # noqa: E402

from config.loader import load  # noqa: E402

ui.setup_page("Sobre esta demo")
ui.sidebar_brand()
ui.hero("Sobre esta demo",
        "Qué estás viendo: una telco convergente gobernada con las marcas comerciales del "
        "grupo Viewo Telecom, servida sobre Databricks + real-time lakehouse. Los datos son 100% "
        "sintéticos; sólo las etiquetas de marca son del grupo.")

cfg = load()
prefix = schema_prefix()

# --- What this is -----------------------------------------------------------
st.markdown("##### La historia")
st.markdown(
    "Una **telco convergente** con las **marcas comerciales del grupo Viewo Telecom**, Viewo "
    "Fusion, Viewo Mobile, Viewo Go, Viewo Prepay, Viewo Business y Viewo Telecom IoT, operando en España, "
    "Latam y Europa, con red móvil (2G→5G SA) y fija. Los datos son **100% sintéticos** "
    "(generados, no son datos reales de Viewo Telecom); sólo las etiquetas de marca son del "
    "grupo. El centro de mando unifica consumo/CDR, actividad y experiencia de cliente, salud "
    "de red, campañas y operaciones de servicio en una única vista gobernada de baja latencia, "
    "y destaca anomalías casi en tiempo real junto con las acciones recomendadas. Está pensado "
    "para el equipo directivo: habla a la vez a red (celdas, latencia, congestión) y a "
    "AI/Data (churn, next-best-action, copiloto NL→SQL, prueba de rendimiento).")

# --- Live dataset sizes -----------------------------------------------------
st.markdown("##### Conjunto de datos, recuento de filas en vivo (tablas gold de Unity Catalog)")
st.caption(f"Catálogo `{cfg['databricks']['catalog']}` · esquema `{cfg['databricks']['schema']}`")

GOLD = [
    ("g_usage_enriched", "Consumo/CDR a nivel de sesión, enriquecido (red + comercial)"),
    ("g_subscriber_funnel", "Embudo segmento × región × marca (ofertas→activaciones→churn)"),
    ("g_network_health", "Salud de red por celda + señal de tráfico reciente"),
    ("g_exec_kpis_hourly", "KPI ejecutivos + de red preagregados por hora"),
    ("g_campaign_performance", "Embudo de campaña frente a su referencia"),
    ("g_service_ops_nodes", "Señales de presión de los nodos de operaciones (RAN/core/fibra/NOC)"),
    ("g_realtime_pulse", "Delta materializado de los últimos 15 minutos"),
]

if da.is_live():
    rows = []
    for t, desc in GOLD:
        try:
            df = da.run_adhoc(f"SELECT COUNT(*) AS n FROM {prefix}.{t}")
            n = int(df.iloc[0]["n"]) if len(df) else 0
        except Exception:
            n = None
        rows.append({"tabla": t, "filas": f"{n:,}" if n is not None else ", ", "qué contiene": desc})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
else:
    st.info("Vista sin conexión, conéctate a rt para ver el recuento de filas en vivo.", icon="🔌")

# --- Scale profile ----------------------------------------------------------
scale_name = cfg["default_scale"]
sp = cfg["scales"][scale_name]
c1, c2, c3, c4 = st.columns(4)
c1.markdown(T.kpi("Perfil de escala", scale_name, "configurable", "flat"), unsafe_allow_html=True)
c2.markdown(T.kpi("Suscriptores", f"{sp['subscribers']:,}", "base modelada", "flat"), unsafe_allow_html=True)
c3.markdown(T.kpi("Sitios de red", f"{sp['network_sites']:,}", "+ 7 touchpoints", "flat"), unsafe_allow_html=True)
c4.markdown(T.kpi("Histórico", f"{sp['days_history']} días", "de actividad", "flat"), unsafe_allow_html=True)

st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

# --- Warehouses -------------------------------------------------------------
st.markdown("##### Warehouses de esta demo")
st.caption("La preparación se ejecuta en DBSQL serverless estándar; el servicio, en "
           "real-time lakehouse. Usa el selector de arriba para cambiar el warehouse que sirve la app.")
wh = pd.DataFrame([{"nombre": w["name"], "motor": w.get("engine"), "tamaño": w.get("size"),
                    "función": w.get("role")} for w in cfg.get("warehouses", [])])
st.dataframe(wh, use_container_width=True, hide_index=True)

# --- Architecture -----------------------------------------------------------
st.markdown("##### Arquitectura (ruta de lectura)")
st.markdown(T.architecture_diagram(), unsafe_allow_html=True)

# --- Storyline --------------------------------------------------------------
st.markdown("##### Momentos guionizados de la historia")
st.caption("El generador inyecta estos eventos anclados al *momento actual*, para que la "
           "demo siempre tenga algo en vivo a lo que reaccionar:")
STORY = [
    ("Pico de tráfico de datos", "El tráfico de datos 5G de Viewo Fusion se dispara en España en los últimos 15 minutos."),
    ("Degradación de red localizada", "A la vez, las celdas de Latam Norte se congestionan: latencia y packet loss al alza."),
    ("Campaña por debajo de lo esperado", "Una campaña reciente activa muy por debajo de su referencia."),
    ("Dilución de ARPU", "La captación agresiva de Viewo Prepay diluye el ARPU mixto y roba altas a Viewo Mobile."),
    ("Interrupción de operaciones", "Los nodos de operaciones de una región acumulan tickets y riesgo de SLA."),
    ("Erosión del margen", "El coste de red por roaming y overage de datos erosiona el margen bruto."),
    ("Pico de churn premium", "El churn de los clientes Premium Convergent sube pese al consumo estable."),
]
for title, body in STORY:
    st.markdown(T.alert("info", title, body, "GUIÓN"), unsafe_allow_html=True)

st.markdown(T.action(
    "Cómo presentar esto",
    "Empieza en la Visión ejecutiva (DBSQL) y pulsa 🔴 Emitir en directo para que los KPI de "
    "red se muevan solos (↩ Volver al inicio lo rebobina). Recorre el Pulso en tiempo real y el "
    "Diagnóstico de escenario (churn), haz una pregunta al Analista de Red con IA y luego, en el "
    "Laboratorio de carga, lanza la 🏁 Carrera de motores y una ráfaga concurrente entre DBSQL y "
    "real-time warehouse (Small). Termina en el mapa de Operaciones de servicio (con la región afectada "
    "encendida) y en Prueba de rendimiento / Histórico de motores. Consulta docs/ARCHITECTURE.md "
    "para los guiones de 7 y 20 minutos."),
    unsafe_allow_html=True)

ui.timing_footer()
