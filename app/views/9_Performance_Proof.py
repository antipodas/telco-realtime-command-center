"""Performance proof, shows MEASURED benchmark results (never fabricated).

Two sources, deliberately kept apart so neither is mistaken for the other:
  - the STORED benchmark (benchmarks/*.json from scripts/benchmark.py), labelled
    with its date because it cannot change on reload; and
  - an on-demand LIVE measurement of the same weighted suite, rendered next to it
    with the delta, so a presenter can prove the stored numbers still hold.

UI copy is Spanish (es-ES); code/docstrings stay English like the rest of the repo.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]
_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_ROOT), str(_APP_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from lib import data_access as da  # noqa: E402
from lib import ui  # noqa: E402


def _find(name: str) -> Path:
    """Look for a benchmark file next to the app (deployed) then repo root (local)."""
    for base in (_APP_DIR, _ROOT):
        p = base / "benchmarks" / name
        if p.exists():
            return p
    return _APP_DIR / "benchmarks" / name


SUMMARY = _find("latest_summary.json")

ui.setup_page("Prueba de rendimiento")
ui.sidebar_brand()
ui.hero("Prueba de rendimiento",
        "Latencia de consulta medida sobre la ruta de servicio real-time lakehouse: cifras "
        "reales de un banco de pruebas reproducible, separadas de cualquier promesa.")

COMPARISON = _find("comparison_summary.json")

# --- Warehouse comparison (DBSQL → real-time Small) ---------------------------------
comparison = None
if COMPARISON.exists():
    try:
        comparison = json.loads(COMPARISON.read_text())
    except Exception:
        comparison = None

if comparison and comparison.get("warehouses"):
    import plotly.graph_objects as go
    from lib import theme as T
    st.markdown("##### Comparativa de warehouses, DBSQL vs real-time lakehouse")
    st.caption(f"Mismas tablas gold gobernadas, misma batería de consultas, "
               f"{len(comparison['warehouses'])} warehouses. "
               "Menos es más rápido. Es una medición real, no una promesa.")
    st.info(
        f"**Medición histórica del {ui.pretty_ts(comparison.get('timestamp_utc',''))}**, "
        "estas cifras vienen de una ejecución guardada del banco de pruebas, así que "
        "**no cambian al recargar la página**. Para medir contra los warehouses ahora "
        "mismo, usa **⚡ Medir ahora en vivo** más abajo.", icon="📌")
    whs = comparison["warehouses"]
    names = [w["name"] for w in whs]
    p50 = [w["weighted_p50_ms"] for w in whs]
    p95 = [w["weighted_p95_ms"] for w in whs]
    cold = [w.get("cold_start_ms", 0) for w in whs]

    cols = st.columns(len(whs))
    for col, w in zip(cols, whs):
        with col:
            st.markdown(T.kpi(f"{w['name']}",
                              f"{w['weighted_p50_ms']:.0f} ms",
                              f"p95 {w['weighted_p95_ms']:.0f}ms · {w.get('engine','')}",
                              "flat"), unsafe_allow_html=True)

    fig = go.Figure()
    fig.add_trace(go.Bar(name="p50 ponderado", x=names, y=p50,
                         marker_color=T.SERIES[0], hovertemplate="%{y:.0f} ms<extra>p50</extra>"))
    fig.add_trace(go.Bar(name="p95 ponderado", x=names, y=p95,
                         marker_color=T.SERIES[2], hovertemplate="%{y:.0f} ms<extra>p95</extra>"))
    fig.update_layout(barmode="group")
    T.plotly_layout(fig, height=340, legend=True)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.caption("Los warehouses se ejecutan en el orden de la configuración.")
elif not COMPARISON.exists():
    st.info(
        "**Aún no hay benchmark almacenado** de la comparativa DBSQL vs real-time warehouse (Small) sobre el "
        "estate Viewo Telecom. Ejecuta `python scripts/benchmark.py --compare` contra el perfil "
        "`rt` para medirla, o usa **⚡ Medir ahora en vivo** más abajo para una medición "
        "inmediata. No mostramos cifras que no se hayan medido sobre estos datos.", icon="📌")

    # Cold start is arranque-del-warehouse time, not query time. Explained here so a
    # long real-time cold start can't be read as contradicting its steady-state p50 once
    # a benchmark exists.
    with st.expander("¿Y el arranque en frío (cold start)?", expanded=False):
        st.markdown(
            "El **arranque en frío** es lo que tarda el warehouse en estar listo cuando "
            "está apagado, **no** es tiempo de consulta, y por eso se mostrará aparte de "
            "las cifras de latencia cuando ejecutes el banco de pruebas.\n\n"
            "Los warehouses real-time lakehouse se apagan solos tras 10 minutos de "
            "inactividad. **Arráncalos antes de una demo en directo** para medir en "
            "estado estable y no el arranque.")
    st.markdown("---")

summary = None
if SUMMARY.exists():
    try:
        summary = json.loads(SUMMARY.read_text())
    except Exception:
        summary = None

has_measured = summary and summary.get("weighted_p50_ms") is not None

if not has_measured:
    st.warning(
        "**Todavía no hay benchmark almacenado del estate Viewo Telecom.** Son las únicas cifras "
        "que esta demo presenta como *medidas*, y no existen hasta que se ejecuta el banco de "
        "pruebas contra los datos de red actuales. Lánzalo contra el perfil `rt`:\n\n"
        "```bash\npython scripts/benchmark.py --compare\n```\n"
        "El resultado se escribe en `benchmarks/latest_summary.json` (y "
        "`comparison_summary.json`) y aparece aquí. Mientras tanto, usa **⚡ Medir ahora en "
        "vivo** más abajo para medir DBSQL vs real-time warehouse (Small) en este momento.",
        icon="📏")
else:
    st.markdown("##### Detalle del warehouse de servicio (real-time warehouse (Small))")
    ui.kpi_row([
        {"label": "p50 ponderado", "value": f"{summary['weighted_p50_ms']:.0f} ms",
         "delta": "según la app", "direction": "flat"},
        {"label": "p95 ponderado", "value": f"{summary['weighted_p95_ms']:.0f} ms",
         "direction": "flat"},
        {"label": "Arranque en frío", "value": f"{summary.get('cold_start_ms', 0)/1000:.1f} s",
         "delta": "no es tiempo de consulta", "direction": "flat"},
        {"label": "Origen", "value": (summary.get("connection_source") or "rt")[:16],
         "direction": "flat"},
    ])
    st.caption(f"Medido el {ui.pretty_ts(summary.get('timestamp_utc', ''))} · "
               f"{len(summary.get('queries', []))} consultas representativas.")

    q = summary.get("queries", [])
    if q:
        df = pd.DataFrame(q)
        st.markdown("##### Latencia por patrón de consulta")
        ui.bar_chart(df.sort_values("p95_ms"), "name", "p95_ms", height=360, horizontal=True)
        st.markdown("##### Resultados completos")
        cols = ["name", "desc", "p50_ms", "p95_ms", "p99_ms", "mean_ms", "rows", "iters"]
        ui.styled_table(df[[c for c in cols if c in df.columns]], height=320)

st.markdown("---")
st.markdown("##### ⚡ Medir ahora en vivo")
st.caption("Ejecuta la misma batería de 13 consultas contra los dos warehouses en este "
           "momento y compara el resultado con la medición histórica de arriba. Sin "
           "caché: cada consulta es un viaje de ida y vuelta real. Tarda unos segundos "
           "(los warehouses deben estar arrancados).")

_live_cols = st.columns([1, 1, 2])
_iters = _live_cols[0].select_slider("Repeticiones por consulta", [1, 2, 3, 5], value=1,
                                     key="pp_live_iters",
                                     help="13 consultas por warehouse y repetición. Con 1 "
                                          "tarda ~15 s; con 3, más de un minuto. Más "
                                          "repeticiones = cifras más estables.")
_go = _live_cols[1].button("⚡ Medir ahora  →", type="primary", key="pp_live_go")

if _go:
    if not da.is_live():
        st.error("Vista sin conexión, conéctate al warehouse rt para medir en vivo.")
    else:
        from config.loader import load as _load

        from lib.db import measure_suite_live
        whs_cfg = _load().get("warehouses", [])
        bar = st.progress(0.0, text="Preparando…")

        def _tick(done, total, label):
            bar.progress(done / total, text=f"Midiendo · {label}  ({done}/{total})")

        try:
            st.session_state["pp_live_results"] = measure_suite_live(
                whs_cfg, iters=_iters, progress=_tick)
            st.session_state["pp_live_when"] = datetime.now(timezone.utc)
        except Exception as e:  # noqa: BLE001
            st.session_state["pp_live_results"] = None
            st.error(f"La medición en vivo ha fallado: {e}")
        bar.empty()

# Results persist in session state so they survive the rerun and stay on screen
# next to the historical numbers for comparison.
_live = st.session_state.get("pp_live_results")
if _live:
    from lib import theme as T
    when = st.session_state.get("pp_live_when")
    ago = f" · hace {(datetime.now(timezone.utc) - when).seconds}s" if when else ""
    st.markdown(f"**Resultado en vivo{ago}**, mismas consultas, mismos pesos que el "
                f"histórico, así que son directamente comparables.")

    hist = {w["name"]: w for w in (comparison or {}).get("warehouses", [])}
    kcols = st.columns(len(_live))
    for col, w in zip(kcols, _live):
        with col:
            if not w["ok"]:
                st.markdown(T.alert("critical", w["name"],
                                    (w.get("error") or "")[:160], "ERROR"),
                            unsafe_allow_html=True)
                continue
            h = hist.get(w["name"], {}).get("weighted_p50_ms")
            if h:
                diff = w["weighted_p50_ms"] - h
                delta = (f"{diff:+.0f} ms vs histórico ({h:.0f} ms)")
                direction = "down" if diff <= 0 else "up"
            else:
                delta, direction = "sin histórico para comparar", "flat"
            st.markdown(T.kpi(w["name"], f"{w['weighted_p50_ms']:.0f} ms",
                              delta, direction), unsafe_allow_html=True)

    okw = [w for w in _live if w["ok"] and w["weighted_p50_ms"]]
    if len(okw) >= 2:
        fastest = min(okw, key=lambda w: w["weighted_p50_ms"])
        slowest = max(okw, key=lambda w: w["weighted_p50_ms"])
        if fastest is not slowest:
            factor = slowest["weighted_p50_ms"] / fastest["weighted_p50_ms"]
            st.success(f"🏆 **{fastest['name']}** es **{factor:.1f}× más rápido** que "
                       f"{slowest['name']} en esta medición en vivo "
                       f"({fastest['weighted_p50_ms']:.0f} ms vs "
                       f"{slowest['weighted_p50_ms']:.0f} ms, p50 ponderado).")

    st.caption("Si una cifra en vivo sale muy por encima de la histórica, lo normal es "
               "que el warehouse estuviera frío: vuelve a medir y compara en estado estable.")

st.caption("¿Quieres lanzar consultas sueltas o una ráfaga concurrente y ver latencia y "
           "rendimiento en tiempo real? Usa la página **Laboratorio de carga y "
           "concurrencia**: ejecuta consultas en vivo (sueltas o en paralelo), muestra el "
           "SQL exacto con su tiempo de ida y vuelta, y mantiene un registro DBSQL vs real-time.")

st.markdown("---")
with st.expander("Metodología", expanded=False):
    st.markdown(
        "- La latencia es tiempo de reloj alrededor de la ejecución de la consulta y la "
        "recogida de resultados: exactamente lo que experimenta la app.\n"
        "- Cada consulta se calienta N veces (se descartan) y luego se mide M veces.\n"
        "- p50/p95/p99 son percentiles sobre las muestras medidas; la cifra principal es "
        "una mezcla **ponderada** según la frecuencia con que la app lanza cada patrón.\n"
        "- El modo de concurrencia lanza la mezcla ligera de consultas desde muchos hilos "
        "durante un tiempo fijo e informa del rendimiento (consultas/s) y la latencia de "
        "cola.\n"
        "- La **medición en vivo** de esta página usa la misma batería y los mismos pesos "
        "que el banco de pruebas offline, con menos repeticiones (es una comprobación en "
        "directo, no sustituye a `scripts/benchmark.py`).\n"
        "- **Nunca inventamos cifras.** Si el warehouse no responde, el banco de pruebas "
        "sale con error y no escribe nada. Ver `docs/BENCHMARKING.md`.")

ui.timing_footer()
