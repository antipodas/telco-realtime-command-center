"""Shared UI helpers: page setup, charts (design-system styled), formatting."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from lib import data_access as da
from lib import theme as T


def setup_page(title: str):
    # Idempotent: st.set_page_config may only be called once per run. When the
    # app uses st.navigation, the host sets it, so guard against a second call.
    if not st.session_state.get("_rt_page_configured"):
        try:
            st.set_page_config(page_title="real-time lakehouse · Viewo Telecom Network & AI Command Center",
                               page_icon="📡", layout="wide",
                               initial_sidebar_state="expanded")
        except Exception:
            pass
        st.session_state["_rt_page_configured"] = True
    st.session_state["_rt_page_name"] = title
    st.markdown(T.css(), unsafe_allow_html=True)


def hero(title: str, subtitle: str):
    hc = da.connectivity()
    if hc.get("ok"):
        status = f"EN VIVO · {hc.get('source', 'rt')}"
    else:
        status = "MODO DEMO · vista sin conexión"
    st.markdown(T.hero(title, subtitle, status), unsafe_allow_html=True)
    if not hc.get("ok"):
        st.info("**Vista sin conexión**, no hay conexión con el warehouse rt, así que "
                "las cifras de abajo son valores sintéticos ilustrativos (nunca se presentan "
                "como medidos). Ejecuta `databricks auth login --profile <your-profile>` y despliega "
                "para trabajar en vivo.", icon="🔌")
    # The command bar (engine selector + live query time) sits right under the hero.
    command_bar()


def command_bar():
    """Prominent top bar (main body, under the hero): the WAREHOUSE/ENGINE
    selector on the left and a LIVE QUERY-TIME status readout on the right.
    Both are the core of the demo, so they live at the top, no scrolling."""
    from config.loader import load

    whs = load().get("warehouses", [])
    if not whs:
        return
    labels = [f"{w['name']} · {w.get('engine','')}" for w in whs]
    ids = [w["id"] for w in whs]
    if "rt_wh_saved" not in st.session_state:
        default_idx = next((i for i, w in enumerate(whs) if w.get("role") == "baseline"), 0)
        st.session_state["rt_wh_saved"] = labels[default_idx]
    try:
        cur_idx = labels.index(st.session_state["rt_wh_saved"])
    except ValueError:
        cur_idx = 0

    left, right = st.columns([2, 3])
    with left:
        st.markdown("<div class='rt-eyebrow'>⚙ Motor de servicio · pulsa para cambiar y comparar</div>",
                    unsafe_allow_html=True)
        choice = st.selectbox("Motor de servicio", labels, index=cur_idx,
                              label_visibility="collapsed", key="rt_wh_widget")
        st.session_state["rt_wh_saved"] = choice
        st.session_state["rt_active_warehouse_id"] = ids[labels.index(choice)]
    with right:
        # Reserved slot filled by timing_footer() once this page's panels have run.
        st.session_state["_rt_status_slot"] = st.empty()
        _render_status_bar(st.session_state.get("_rt_last_total_ms"),
                           st.session_state.get("_rt_last_wh"),
                           st.session_state.get("_rt_last_n"))
    st.markdown(f"<div style='border-bottom:1px solid {T.BORDER};margin:2px 0 14px'></div>",
                unsafe_allow_html=True)


def money(x: float) -> str:
    x = float(x or 0)
    if abs(x) >= 1e9:
        return f"€{x/1e9:.2f}B"
    if abs(x) >= 1e6:
        return f"€{x/1e6:.1f}M"
    if abs(x) >= 1e3:
        return f"€{x/1e3:.0f}K"
    return f"€{x:,.0f}"


def num(x: float) -> str:
    x = float(x or 0)
    if abs(x) >= 1e6:
        return f"{x/1e6:.1f}M"
    if abs(x) >= 1e3:
        return f"{x/1e3:.0f}K"
    return f"{x:,.0f}"


def pct(x: float) -> str:
    return f"{100*float(x or 0):.1f}%"


def kpi_row(cards: list[dict]):
    cols = st.columns(len(cards))
    for col, c in zip(cols, cards):
        with col:
            st.markdown(T.kpi(c["label"], c["value"], c.get("delta"),
                              c.get("direction", "flat")), unsafe_allow_html=True)


def line_chart(df: pd.DataFrame, x: str, series: dict[str, str], height: int = 300,
               fmt_y=None):
    """series: {column: legend_label}. One y-axis. Thin 2px lines."""
    fig = go.Figure()
    for i, (col, label) in enumerate(series.items()):
        color = T.SERIES[i % len(T.SERIES)]
        fig.add_trace(go.Scatter(
            x=df[x], y=df[col], name=label, mode="lines",
            line=dict(color=color, width=2), hovertemplate="%{y}<extra>" + label + "</extra>"))
    T.plotly_layout(fig, height=height, legend=len(series) > 1)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def _gradient_colors(values) -> list[str]:
    """Map each bar value to a graphite shade (dark = high, light = low) so a
    monochrome bar chart reads as a gradient, biggest bars darkest."""
    import numpy as np
    v = np.asarray([float(x) if x is not None else 0.0 for x in values], dtype=float)
    if len(v) == 0:
        return []
    vmin, vmax = float(v.min()), float(v.max())
    span = (vmax - vmin) or 1.0
    # Interpolate lightness from near-black (#111) to light grey (#c9c9c9).
    dark, light = 0x14, 0xC9
    out = []
    for x in v:
        t = (x - vmin) / span            # 0..1, 1 = biggest
        shade = int(light - t * (light - dark))   # big value → dark
        out.append(f"rgb({shade},{shade},{shade})")
    return out


def bar_chart(df: pd.DataFrame, x: str, y: str, height: int = 300,
              color_by: str | None = None, horizontal: bool = False):
    fig = go.Figure()
    if color_by and color_by in df.columns:
        colors = [T.brand_color(v) if color_by == "brand" else T.SERIES[i % len(T.SERIES)]
                  for i, v in enumerate(df[color_by])]
    else:
        # Value-driven graphite gradient (biggest bar darkest).
        colors = _gradient_colors(df[y])
    if horizontal:
        fig.add_trace(go.Bar(y=df[x], x=df[y], orientation="h",
                             marker=dict(color=colors, line=dict(width=0)),
                             hovertemplate="%{x}<extra></extra>"))
        fig.update_layout(yaxis=dict(autorange="reversed"))
    else:
        fig.add_trace(go.Bar(x=df[x], y=df[y],
                             marker=dict(color=colors, line=dict(width=0)),
                             hovertemplate="%{y}<extra></extra>"))
    T.plotly_layout(fig, height=height, legend=False)
    fig.update_traces(marker_line_width=0)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


_REGION_CENTROIDS = {
    "España": (40.4, -3.7), "Latam Norte": (19.4, -99.1),
    "Latam Sur": (-34.6, -58.4), "Brasil": (-15.8, -47.9),
    "Europa": (50.0, 8.0), "Global": (25.0, 0.0),
}


def region_map(df: pd.DataFrame, region_col: str, size_col: str,
               color_col: str | None = None, height: int = 380,
               title_size: str = "revenue"):
    """A world map with one bubble per region (size = size_col, colour ramp =
    color_col if given, else graphite). Uses Plotly scatter_geo, no extra deps."""
    import numpy as np
    d = df.copy()
    d = d[d[region_col].isin(_REGION_CENTROIDS)]
    if d.empty:
        st.caption("No hay regiones representables en el mapa.")
        return
    d["lat"] = d[region_col].map(lambda r: _REGION_CENTROIDS[r][0])
    d["lon"] = d[region_col].map(lambda r: _REGION_CENTROIDS[r][1])
    s = d[size_col].astype(float)
    smax = s.max() or 1.0
    sizes = 14 + 46 * (s / smax)
    if color_col and color_col in d.columns:
        c = d[color_col].astype(float)
        cmax = c.max() or 1.0
        colors = [f"rgba(192,57,43,{0.35 + 0.6*(v/cmax):.2f})" for v in c]  # red ramp = risk
    else:
        colors = [f"rgb({int(200-160*(v/smax))},{int(200-160*(v/smax))},"
                  f"{int(200-160*(v/smax))})" for v in s]
    import plotly.graph_objects as go
    fig = go.Figure(go.Scattergeo(
        lat=d["lat"], lon=d["lon"], text=d[region_col], mode="markers+text",
        textposition="top center",
        textfont=dict(color=T.INK, size=11, family="Inter"),
        marker=dict(size=sizes, color=colors, line=dict(width=1, color=T.INK),
                    opacity=0.9),
        hovertext=[f"{r}: {v:,.0f}" for r, v in zip(d[region_col], s)],
        hoverinfo="text"))
    fig.update_geos(
        showcountries=True, countrycolor="rgba(17,17,17,0.15)",
        showland=True, landcolor=T.OFF_WHITE, showocean=True, oceancolor="#ffffff",
        showframe=False, coastlinecolor="rgba(17,17,17,0.2)",
        projection_type="natural earth", bgcolor="rgba(0,0,0,0)")
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=6, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def gauge(value: float, title: str, height: int = 220):
    """Status gauge for a 0..1 pressure/index value."""
    v = float(value or 0)
    color = (T.STATUS["critical"] if v > 0.7 else
             T.STATUS["serious"] if v > 0.55 else
             T.STATUS["warning"] if v > 0.4 else T.STATUS["good"])
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=round(v * 100, 1),
        number={"suffix": "", "font": {"color": T.TEXT_PRIMARY, "size": 30}},
        gauge={"axis": {"range": [0, 100], "tickcolor": T.TEXT_MUTED},
               "bar": {"color": color, "thickness": 0.3},
               "bgcolor": "rgba(0,0,0,0)", "borderwidth": 0,
               "steps": [{"range": [0, 40], "color": "rgba(34,197,94,0.12)"},
                         {"range": [40, 70], "color": "rgba(234,179,8,0.12)"},
                         {"range": [70, 100], "color": "rgba(239,68,68,0.12)"}]},
        title={"text": title, "font": {"color": T.TEXT_SECONDARY, "size": 13}}))
    fig.update_layout(height=height, margin=dict(l=20, r=20, t=40, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def styled_table(df: pd.DataFrame, height: int = 320):
    st.dataframe(df, use_container_width=True, height=height, hide_index=True)


def sidebar_brand():
    from lib import logos as L

    st.sidebar.markdown(
        # Product title, then a "Powered by Databricks" strip with the logo. The
        # Viewo Telecom logo lives in the page banner, not here (no duplicate).
        f"<div style='padding:2px 2px 12px;'>"
        f"<div class='rt-eyebrow'>real-time lakehouse · real-time lakehouse</div>"
        f"<div style='font-size:1.12rem;font-weight:800;color:{T.TEXT_PRIMARY};"
        f"line-height:1.1;margin-top:2px;'>Network &amp; AI Command Center</div>"
        f"<div class='rt-powered' style='display:flex;align-items:center;gap:7px;"
        f"margin-top:14px;padding-top:12px;border-top:1px solid {T.BORDER};'>"
        f"<span class='rt-muted' style='letter-spacing:0.06em;'>Powered by</span>"
        f"<img src='{L.DATABRICKS_LOGO}' alt='Databricks' "
        f"style='height:15px;width:auto;display:block;' /></div>"
        f"</div>",
        unsafe_allow_html=True)
    # The engine selector + live query-time now live in the top command bar
    # (main body, under the hero) so they're front-and-center. The sidebar just
    # resets the per-page query log here.
    sidebar_query_log()


def _render_status_bar(total_ms, wh, n):
    """Fill the reserved command-bar slot with the LIVE query-time readout, the
    core metric, as a horizontal status strip at the top of the page."""
    slot = st.session_state.get("_rt_status_slot")
    if slot is None:
        return
    if total_ms is None:
        slot.markdown(
            f"<div style='display:flex;align-items:center;gap:12px;height:100%;"
            f"border:1px solid {T.BORDER};border-left:4px solid {T.INK};"
            f"padding:10px 16px;background:{T.SURFACE_1};'>"
            f"<span style='font-size:1.3rem'>⚡</span>"
            f"<div><div class='rt-eyebrow'>Tiempo de consulta en vivo · sin caché</div>"
            f"<div style='font-family:{T.SERIF};font-size:1.25rem;font-weight:800;"
            f"color:{T.TEXT_MUTED};line-height:1.1'>midiendo…</div></div></div>",
            unsafe_allow_html=True)
        return
    slot.markdown(
        f"<div style='display:flex;align-items:center;gap:14px;height:100%;"
        f"border:1px solid {T.INK};border-left:4px solid {T.INK};"
        f"padding:10px 16px;background:{T.OFF_WHITE};'>"
        f"<span style='font-size:1.4rem'>⚡</span>"
        f"<div><div class='rt-eyebrow'>Tiempo de consulta en vivo · sin caché</div>"
        f"<div style='font-family:{T.SERIF};font-size:1.55rem;font-weight:800;"
        f"color:{T.INK};line-height:1.05'>{total_ms:.0f} ms "
        f"<span style='font-family:{T.FONT_STACK};font-size:0.9rem;font-weight:600;"
        f"color:{T.TEXT_SECONDARY}'>en {wh}</span></div>"
        f"<div class='rt-muted'>{n} consulta{'' if n == 1 else 's'} en esta página · sin caché</div>"
        f"</div></div>",
        unsafe_allow_html=True)


def sidebar_query_log():
    """Reset the per-page query log at the top of each page render, so the
    timing footer at the bottom reflects exactly this page on this warehouse."""
    from lib import data_access as da

    da.clear_query_log()


_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def pretty_ts(ts: str) -> str:
    """Turn the harness's compact UTC stamp (20260729T182553Z) into something a
    presenter can read out loud ("29 de julio de 2026, 18:25 UTC"). Falls back to
    the raw string if the format is anything else."""
    from datetime import datetime
    raw = (ts or "").strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            d = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        return f"{d.day} de {_MESES[d.month - 1]} de {d.year}, {d:%H:%M} UTC"
    return raw or "fecha desconocida"


def _sql_pretty(sql: str) -> str:
    """Tidy a logged statement for display without reformatting it.

    The query library in lib/queries.py is already written multi-line, so the job
    is only to strip the blank lines and the leading indentation that .format()
    leaves behind, NOT to re-wrap the SQL (that needs a real parser and would
    misrepresent what actually ran)."""
    lines = [ln.rstrip() for ln in (sql or "").strip("\n").split("\n")]
    lines = [ln for ln in lines if ln.strip()]
    if not lines:
        return ""
    # Remove the common leading indent so short queries don't render pre-indented.
    indent = min((len(ln) - len(ln.lstrip()) for ln in lines), default=0)
    return "\n".join(ln[indent:] if len(ln) >= indent else ln for ln in lines)


def _sql_gist(sql: str, width: int = 70) -> str:
    """One-line summary of a statement for the summary table's `query` column."""
    flat = " ".join((sql or "").split())
    return flat if len(flat) <= width else flat[: width - 1] + "…"


def timing_footer():
    """Footer showing the LIVE round-trip time of every query this page ran on
    the selected warehouse, the whole point of the warehouse comparison. Called
    at the END of each page (after all panels have queried). Also fills the
    sidebar status bar with this page's total so it's visible without scrolling."""
    from lib import data_access as da

    log = da.query_log()
    if not log:
        return
    total = sum(q["ms"] for q in log if q.get("ms") is not None)
    wh = log[-1].get("warehouse", "serving")
    n = len(log)

    # Fill the sidebar status bar (reserved in sidebar_brand) + remember for the
    # next page's first paint.
    st.session_state["_rt_last_total_ms"] = total
    st.session_state["_rt_last_wh"] = wh
    st.session_state["_rt_last_n"] = n
    _render_status_bar(total, wh, n)

    # Record this page's interaction to the engine run-log (best-effort).
    try:
        from lib import runlog
        page = st.session_state.get("_rt_page_name", "app")
        sample = next((q.get("sql", "") for q in log if q.get("sql")), "")
        runlog.log_interaction(page=page, action="page_load",
                               warehouse_id=da.active_warehouse_id(),
                               queries_run=n, total_ms=total, query_sample=sample)
    except Exception:
        pass

    # The headline total now lives in the sidebar status bar; keep only the
    # per-query breakdown here for the technical drill-down.
    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    st.markdown(
        f"<div style='border-top:1px solid {T.BORDER};padding-top:10px'>"
        f"<span class='rt-eyebrow'>Tiempo de consulta en vivo · {total:.0f} ms en {wh} · sin caché</span></div>",
        unsafe_allow_html=True)
    with st.expander(f"Desglose por consulta ({len(log)}), el SQL exacto ejecutado", expanded=False):
        import pandas as pd

        # Summary table first (whole page at a glance), then the full SQL of each
        # query underneath. `query` is a one-line gist for the table only, the
        # untruncated statement is rendered below via st.code so it stays readable.
        df = pd.DataFrame([{"#": i + 1, "ms": q.get("ms"), "warehouse": q.get("warehouse"),
                            "query": _sql_gist(q.get("sql", ""))}
                           for i, q in enumerate(log)])
        st.dataframe(df, use_container_width=True, hide_index=True,
                     height=min(320, 40 + 32 * len(df)))

        # Slowest query sets the bar scale, so the bars show relative cost within
        # this page rather than an absolute scale that flattens everything.
        slowest = max((q["ms"] for q in log if q.get("ms") is not None), default=0) or 1
        for i, q in enumerate(log, start=1):
            ms = q.get("ms")
            share = (ms / slowest) if ms else 0
            st.markdown(
                f"<div style='display:flex;justify-content:space-between;align-items:baseline;"
                f"margin:14px 0 2px'>"
                f"<span style='font-weight:700;color:{T.INK};font-size:0.85rem'>"
                f"#{i} <span style='color:{T.TEXT_MUTED};font-weight:500'>· "
                f"{q.get('warehouse', '')}</span></span>"
                f"<span style='font-weight:700;color:{T.INK};font-size:0.85rem'>"
                f"{ms:.0f} ms</span></div>"
                f"<div style='background:{T.GREY_LINE};height:6px'>"
                f"<div style='background:{T.INK};height:6px;"
                f"width:{max(2, share * 100):.0f}%'></div></div>",
                unsafe_allow_html=True)
            st.code(_sql_pretty(q.get("sql", "")), language="sql")
