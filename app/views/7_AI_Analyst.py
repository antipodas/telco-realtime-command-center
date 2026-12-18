"""AI Analyst / Copilot, natural-language questions over the telco network data."""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st  # noqa: E402
from lib import copilot, ui  # noqa: E402
from lib import data_access as da  # noqa: E402
from lib import theme as T  # noqa: E402
from lib.db import schema_prefix  # noqa: E402

ui.setup_page("Analista IA de red")
ui.sidebar_brand()
ui.hero("Analista de Red con IA",
        "Pregunta al sistema lo que quieras en lenguaje natural sobre la red y el negocio. El "
        "asistente genera SQL gobernado sobre las tablas gold y te resume la respuesta.")

st.markdown("##### Prueba una pregunta predefinida")
chips = st.columns(2)
if "copilot_q" not in st.session_state:
    st.session_state.copilot_q = ""
for i, q in enumerate(copilot.PREBUILT):
    if chips[i % 2].button(q, key=f"chip_{i}", use_container_width=True):
        st.session_state.copilot_q = q

q = st.text_input("O escribe tu propia pregunta",
                  value=st.session_state.copilot_q,
                  placeholder="p.ej. ¿Qué regiones tienen más celdas congestionadas en 5G?")

go = st.button("Preguntar al analista  →", type="primary")

if go and q.strip():
    prefix = schema_prefix()
    with st.spinner("Traduciendo a SQL y consultando el lakehouse…"):
        plan = copilot.nl_to_sql(q, prefix)
    engine = plan["engine"]
    badge = ("API Modelo Base" if engine.startswith("foundation")
             else "Consulta diseñada" if engine == "curated"
             else "Alternativa determinista (modelo sin conectividad)")
    st.markdown(f"<span class='rt-chip' style='background:{T.ACCENT}22;color:{T.ACCENT};'>"
                f"{badge}</span>", unsafe_allow_html=True)

    if plan.get("explanation"):
        st.markdown(f"<div class='rt-copilot-answer'>{plan['explanation']}</div>",
                    unsafe_allow_html=True)

    with st.expander("SQL generado", expanded=False):
        st.code(plan["sql"], language="sql")

    try:
        df = da.run_adhoc(plan["sql"])
        if len(df):
            # Auto-chart: if there's a numeric measure + a category dim, draw a bar.
            num_cols = [c for c in df.columns if df[c].dtype.kind in "if"]
            cat_cols = [c for c in df.columns if df[c].dtype.kind not in "if"]
            c1, c2 = st.columns([3, 2]) if (num_cols and cat_cols) else (st.container(), None)
            with c1:
                ui.styled_table(df, height=360)
            if num_cols and cat_cols and c2 is not None:
                with c2:
                    st.markdown("###### Vista rápida")
                    ui.bar_chart(df.head(12), cat_cols[0], num_cols[0], height=340,
                                 horizontal=True)
            # Narrative summary
            with st.spinner("Resumiendo…"):
                summary = copilot.summarize(q, list(df.columns),
                                            [tuple(r) for r in df.head(15).to_numpy()])
            st.markdown("###### Resumen ejecutivo")
            st.markdown(f"<div class='rt-copilot-answer'>{summary}</div>",
                        unsafe_allow_html=True)
        else:
            st.info("Consulta ejecutada pero sin resultados.")
    except Exception as e:  # noqa: BLE001
        st.error(f"Error en la consulta: {e}")
        if not da.is_live():
            st.caption("Estás en modo vista previa, el asistente puede planificar SQL, pero "
                       "ejecutarlo requiere una conexión activa con el almacén.")

st.markdown("---")
st.caption("El asistente es de solo lectura (SELECT) y basado en esquema. NL→SQL usa la "
           "API del Modelo Base de Databricks; si el modelo no está disponible, un motor determinista "
           "responde las preguntas diseñadas, así que la demo nunca se atasca.")

ui.timing_footer()
