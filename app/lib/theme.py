"""Premium design system for the Network & AI Command Center, Viewo Telecom look.

Inspired by the Viewo Telecom / Viewo visual language: a confident premium blue
identity (Viewo Telecom blue on clean light surfaces), a geometric grotesque display
type, soft hairline rules, gentle rounded corners and generous whitespace. Data
uses a coherent blue/violet/teal ramp; reserved status colours signal state only.
The result reads like a telco operator's real-time command center, not a toy BI.

Palette provenance: the categorical data ramp + status colours were chosen for
≥3:1 contrast on the light surface; status colours are reserved (never a series).
"""
from __future__ import annotations

# --- Corporate palette (Viewo Telecom / Viewo spec) -------------------------
# Viewo Telecom blue leads; violet + teal are secondary; navy ink for text.
BLACK = "#0B1F3A"        # navy ink (kept name for import compatibility)
WHITE = "#FFFFFF"
ANTHRACITE = "#2B3B52"   # secondary text (navy-grey)
GREY_MID = "#5E7089"     # muted text
GREY_LINE = "#D6E0EC"    # lines / dividers (cool hairline)
OFF_WHITE = "#F4F7FB"    # alternate backgrounds (cool off-white)
STONE_BEIGE = "#AFC6E9"  # soft blue neutral accent (kept name for compat)

# --- Brand blues / accents ---------------------------------------------------
BRAND_BLUE = "#0066FF"     # Viewo Telecom primary blue
BRAND_BLUE_DEEP = "#004AAD"  # deep blue (hover / pressed)
VIEWO_BLUE = "#019DF4"  # Viewo bright blue
BRAND_VIOLET = "#5A2A82"   # Viewo Telecom violet (secondary)
BRAND_TEAL = "#00A9A5"     # teal accent
BRAND_TEAL_SOFT = "#5CB8B2"  # soft teal

# --- Surfaces ---------------------------------------------------------------
SURFACE_0 = OFF_WHITE    # page, cool off-white
SURFACE_1 = WHITE        # card surface, clean white
SURFACE_2 = "#EAF1FA"    # raised / hover, pale blue
BORDER = GREY_LINE       # hairline dividers
BORDER_STRONG = "#B9CADF"  # stronger cool border
INK = BLACK               # primary ink (navy)
TEXT_PRIMARY = BLACK
TEXT_SECONDARY = ANTHRACITE
TEXT_MUTED = GREY_MID

# Accent is Viewo Telecom blue. Soft blue is the optional neutral.
ACCENT = BRAND_BLUE
ACCENT_DEEP = BRAND_BLUE_DEEP
STONE = STONE_BEIGE

# Data ramp: a premium blue → violet → teal categorical scale, fixed order.
# Identity comes from hue order + direct labels. All ≥3:1 on the light surface.
SERIES = [BRAND_BLUE, VIEWO_BLUE, BRAND_VIOLET, BRAND_TEAL, BRAND_TEAL_SOFT,
          "#7BAAF7", "#9B6FC0", "#0B1F3A"]

# Reserved status palette, restrained (state, never a series).
STATUS = {
    "good": "#1F8A5B",       # network-healthy green
    "warning": "#C98A15",    # amber
    "serious": "#D5651C",    # orange
    "critical": "#C0392B",   # red (congestion / outage)
    "info": BRAND_BLUE,
}

# Brand code -> display name + a stable brand tone (colour follows entity).
# Code → (Viewo Telecom commercial brand display name, stable tone). Codes are the
# keys stored in the gold tables; names are the real Viewo Telecom group brands.
BRANDS = {
    "FUSION": ("Viewo Fusion", SERIES[0]),    # flagship convergent → primary blue
    "MOVIL": ("Viewo Mobile", SERIES[1]),      # mobile → Viewo bright blue
    "GO": ("Viewo Go", SERIES[3]),                     # digital value → teal
    "PREPAY": ("Viewo Prepay", SERIES[4]),                     # low-cost → soft teal
    "EMPRESAS": ("Viewo Business", SERIES[2]),  # B2B → violet
    "IOT": ("Viewo Telecom IoT", SERIES[6]),        # IoT → light violet
}

# Geometric grotesque for display (Viewo Telecom-like); clean grotesque for body.
# NOTE: variable kept named SERIF for import compatibility, it now points at the
# display SANS (Poppins), not a serif.
SERIF = ("'Poppins', 'Montserrat', -apple-system, BlinkMacSystemFont, "
         "'Helvetica Neue', Arial, sans-serif")
FONT_STACK = ("'Inter', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', "
              "Arial, sans-serif")


def css() -> str:
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800;900&family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"], .stApp {{ font-family: {FONT_STACK}; }}
.stApp {{
    background: {SURFACE_0};
    color: {TEXT_PRIMARY};
}}
#MainMenu, footer {{ visibility: hidden; }}
/* Hide the header bar's contents but NOT the sidebar expand control, otherwise
   once the sidebar is collapsed there's no way to reopen it. */
header[data-testid="stHeader"] {{ background: transparent; }}
header[data-testid="stHeader"] > * {{ visibility: hidden; }}
/* Keep the "expand sidebar" arrow visible + clickable in every Streamlit variant. */
[data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"],
button[kind="header"],
[data-testid="stSidebarCollapsedControl"] * {{
    visibility: visible !important; opacity: 1 !important; display: flex !important;
    color: {ACCENT} !important; z-index: 999 !important;
}}
[data-testid="stSidebarCollapsedControl"] svg,
[data-testid="stExpandSidebarButton"] svg {{ fill: {ACCENT} !important; color: {ACCENT} !important; }}
.block-container {{ padding-top: 1.6rem; padding-bottom: 3.5rem; max-width: 1480px; }}

/* Sidebar, clean white, cool hairline divider */
section[data-testid="stSidebar"] {{
    background: {SURFACE_1};
    border-right: 1px solid {BORDER};
}}
section[data-testid="stSidebar"] * {{ color: {TEXT_PRIMARY}; }}
section[data-testid="stSidebar"] .rt-muted {{ color: {TEXT_MUTED}; }}

/* Premium nav (st.navigation), show ALL links from the start, no "Show more".
   Streamlit caps the nav list height and adds a collapse toggle; force every
   plausible container to full height + visible overflow, and hide the toggle. */
section[data-testid="stSidebar"] [data-testid="stSidebarNav"],
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] > div,
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] ul,
section[data-testid="stSidebar"] nav,
section[data-testid="stSidebar"] nav ul {{
    max-height: none !important;
    overflow: visible !important;
    -webkit-mask-image: none !important;
    mask-image: none !important;
}}
/* Hide the "Show more / Show less" collapse control in every known variant. */
section[data-testid="stSidebar"] [data-testid="stSidebarNavSeparator"],
section[data-testid="stSidebar"] [data-testid="stSidebarNavViewButton"],
section[data-testid="stSidebar"] [data-testid="stNavSectionMoreButton"],
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] button {{
    display: none !important;
}}
/* Nav section header (e.g. CENTRO DE MANDO) */
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] > div:first-child {{
    text-transform: uppercase; letter-spacing: 0.22em; font-size: 0.62rem;
    color: {TEXT_MUTED}; font-weight: 600;
}}
/* Nav links */
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a {{
    border-radius: 6px !important; padding: 8px 12px !important;
    border-left: 3px solid transparent; margin: 1px 0;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a span {{
    font-size: 0.9rem !important; font-weight: 500 !important; letter-spacing: 0.01em;
    color: {TEXT_SECONDARY} !important;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover {{
    background: {SURFACE_2} !important;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover span {{
    color: {ACCENT} !important;
}}
/* Active nav link, Viewo Telecom-blue left rule + blue text */
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] {{
    background: {SURFACE_2} !important; border-left: 3px solid {ACCENT};
}}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] span {{
    color: {ACCENT} !important; font-weight: 700 !important;
}}
/* Hide the auto "Show more" toggle if it ever appears */
section[data-testid="stSidebar"] [data-testid="stSidebarNavSeparator"] {{ display: none; }}

/* Typography, geometric display sans, tight tracking */
h1, h2, h3 {{ color: {INK}; font-family: {SERIF}; letter-spacing: -0.01em; font-weight: 700; }}
h1 {{ font-size: 2.3rem; }}
h2 {{ font-size: 1.6rem; }}
h3, .stMarkdown h5 {{ font-family: {FONT_STACK}; font-weight: 600; letter-spacing: 0.02em; }}
.stMarkdown h5 {{ text-transform: uppercase; font-size: 0.82rem; letter-spacing: 0.14em;
    color: {TEXT_SECONDARY}; border-bottom: 1px solid {BORDER}; padding-bottom: 6px; }}
.rt-eyebrow {{
    text-transform: uppercase; letter-spacing: 0.34em; font-size: 0.66rem;
    color: {TEXT_MUTED}; font-weight: 600;
}}
.rt-subtle {{ color: {TEXT_SECONDARY}; font-size: 0.92rem; }}
.rt-muted {{ color: {TEXT_MUTED}; font-size: 0.78rem; letter-spacing: 0.02em; }}

/* Hero, command-center masthead: blue rule top+bottom, display title */
.rt-hero {{
    display:flex; align-items:flex-end; justify-content:space-between;
    padding: 26px 4px 20px; margin-bottom: 22px;
    background: transparent;
    border-top: 3px solid {ACCENT};
    border-bottom: 1px solid {BORDER_STRONG};
}}
.rt-hero .title {{ font-family: {SERIF}; font-size: 2.35rem; font-weight: 800;
    color: {INK}; line-height: 1.02; letter-spacing: -0.015em; }}
.rt-hero .sub {{ color: {TEXT_SECONDARY}; font-size: 0.92rem; margin-top: 8px; max-width: 720px; }}
.rt-badge {{
    display:inline-flex; align-items:center; gap:9px; padding: 7px 14px;
    border-radius: 999px; font-size: 0.66rem; font-weight:600; letter-spacing: 0.16em;
    text-transform: uppercase;
    background: {ACCENT}; color: #fff; border: 1px solid {ACCENT};
}}
.rt-dot {{ width:7px; height:7px; border-radius:50%; background:{VIEWO_BLUE};
    box-shadow: 0 0 0 0 rgba(1,157,244,0.7); animation: rtpulse 2.2s infinite; }}
@keyframes rtpulse {{
  0% {{ box-shadow: 0 0 0 0 rgba(1,157,244,0.6); }}
  70% {{ box-shadow: 0 0 0 9px rgba(1,157,244,0); }}
  100% {{ box-shadow: 0 0 0 0 rgba(1,157,244,0); }}
}}

/* KPI cards, soft rounded, hairline, subtle lift; the number is the hero */
.rt-kpi {{
    background: {SURFACE_1}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 20px 22px; height: 100%;
    box-shadow: 0 1px 2px rgba(11,31,58,0.04);
    transition: background .15s ease, box-shadow .15s ease, border-color .15s ease;
}}
.rt-kpi:hover {{ background: {SURFACE_2}; border-color: {BORDER_STRONG};
    box-shadow: 0 4px 14px rgba(11,31,58,0.08); }}
.rt-kpi .label {{ color: {TEXT_MUTED}; font-size: 0.68rem; text-transform: uppercase;
    letter-spacing: 0.18em; font-weight: 600; }}
.rt-kpi .value {{ font-family: {SERIF}; font-size: 2.1rem; font-weight: 800; color: {INK};
    margin-top: 8px; line-height: 1.0; }}
.rt-kpi .delta {{ font-size: 0.78rem; font-weight: 500; margin-top: 8px;
    letter-spacing: 0.02em; }}
.rt-up {{ color: {STATUS['good']}; }}
.rt-down {{ color: {STATUS['critical']}; }}
.rt-flat {{ color: {TEXT_MUTED}; }}

/* Generic panel */
.rt-panel {{
    background: {SURFACE_1}; border: 1px solid {BORDER}; border-radius: 10px;
    padding: 20px 22px; margin-bottom: 8px;
    box-shadow: 0 1px 2px rgba(11,31,58,0.04);
}}

/* Alert / anomaly cards, hairline left rule, soft rounded */
.rt-alert {{
    border-radius: 8px; padding: 14px 18px; margin-bottom: 10px;
    background: {SURFACE_1}; border: 1px solid {BORDER};
    border-left: 3px solid {TEXT_MUTED};
    box-shadow: 0 1px 2px rgba(11,31,58,0.04);
}}
.rt-alert.critical {{ border-left-color: {STATUS['critical']}; }}
.rt-alert.serious  {{ border-left-color: {STATUS['serious']}; }}
.rt-alert.warning  {{ border-left-color: {STATUS['warning']}; }}
.rt-alert.good     {{ border-left-color: {STATUS['good']}; }}
.rt-alert .head {{ display:flex; align-items:center; justify-content:space-between; gap: 10px; }}
.rt-alert .t {{ font-weight: 600; color: {INK}; font-size: 0.98rem; letter-spacing: 0.01em; }}
.rt-alert .body {{ color: {TEXT_SECONDARY}; font-size: 0.85rem; margin-top: 5px; line-height: 1.45; }}
.rt-chip {{
    display:inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.62rem;
    font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase;
    border: 1px solid currentColor;
}}

/* Recommended action, Viewo Telecom-blue block (white type): the signature moment */
.rt-action {{
    background: linear-gradient(135deg, {BRAND_BLUE} 0%, {BRAND_BLUE_DEEP} 100%);
    color: #fff;
    border: none; border-radius: 12px; padding: 22px 24px; margin-top: 6px;
    box-shadow: 0 6px 20px rgba(0,74,173,0.22);
}}
.rt-action .k {{ color: {STONE}; font-weight:600; font-size:0.66rem; text-transform:uppercase;
    letter-spacing: 0.28em; }}
.rt-action .rt-subtle {{ color: #d6e6ff; }}

/* Buttons, rounded, Viewo Telecom blue outline → filled on hover */
.stButton>button {{
    border-radius: 8px; border: 1px solid {ACCENT}; background: {SURFACE_1};
    color: {ACCENT}; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
    font-size: 0.76rem; transition: background .12s ease, color .12s ease;
}}
.stButton>button:hover {{ background: {ACCENT}; color: #fff; border-color: {ACCENT}; }}
.stButton>button[kind="primary"] {{ background: {ACCENT}; color: #fff; }}
.stButton>button[kind="primary"]:hover {{ background: {ACCENT_DEEP}; }}

div[data-testid="stMetric"] {{ background:{SURFACE_1}; border:1px solid {BORDER};
    border-radius: 10px; padding: 16px; }}

/* Dataframes, soft rounded, cool border */
.stDataFrame {{ border: 1px solid {BORDER}; border-radius: 8px; }}

/* Selectbox / slider accents to Viewo Telecom blue */
div[data-baseweb="select"] > div {{ border-radius: 8px !important; border-color: {BORDER_STRONG} !important; }}
.stSlider [data-baseweb="slider"] div[role="slider"] {{ background: {ACCENT} !important; }}

/* Warehouse selector, make it obviously clickable (affordance). Filled blue
   'select' look with a caret + hover, so users know they can switch engines. */
section[data-testid="stSidebar"] div[data-baseweb="select"] > div {{
    background: {ACCENT} !important;
    border: 1px solid {ACCENT} !important;
    border-radius: 8px !important;
    cursor: pointer !important;
    box-shadow: 0 2px 0 0 rgba(0,74,173,0.35);
    transition: background .12s ease, box-shadow .12s ease;
}}
section[data-testid="stSidebar"] div[data-baseweb="select"] > div * {{
    color: {WHITE} !important; font-weight: 600 !important;
}}
section[data-testid="stSidebar"] div[data-baseweb="select"] svg {{ fill: {WHITE} !important; }}
section[data-testid="stSidebar"] div[data-baseweb="select"] > div:hover {{
    background: {ACCENT_DEEP} !important; box-shadow: 0 3px 0 0 {VIEWO_BLUE};
}}
/* "click to compare" hint chip under the selector */
.rt-switch-hint {{
    display:inline-flex; align-items:center; gap:6px; margin-top:6px;
    font-size:0.7rem; font-weight:600; letter-spacing:0.04em; color:{BRAND_BLUE_DEEP};
}}
.rt-switch-hint::before {{ content:'▾'; font-size:0.9rem; color:{ACCENT}; }}

.rt-copilot-answer {{
    background: {SURFACE_1}; border: 1px solid {BORDER}; border-left: 3px solid {ACCENT};
    border-radius: 8px; padding: 16px 18px; color: {INK}; font-size: 0.96rem; line-height: 1.5;
}}
.rt-tag {{ font-family:{SERIF}; font-style: italic; color:{TEXT_SECONDARY}; }}
</style>
"""


# Large premium telecom / network photography for the masthead (real network,
# 5G, fibre, connected-city imagery). Static Unsplash URLs, no paid service.
EDITORIAL_IMAGES = [
    # Telecom tower against blue sky
    "https://images.unsplash.com/photo-1516387938699-a93567ec168e?auto=format&fit=crop&w=1600&q=80",
    # Connected city at night / network lights
    "https://images.unsplash.com/photo-1519501025264-65ba15a82390?auto=format&fit=crop&w=1600&q=80",
    # Fibre-optic light strands
    "https://images.unsplash.com/photo-1558494949-ef010cbdcc31?auto=format&fit=crop&w=1600&q=80",
]


def editorial_banner(kicker: str, headline: str, image: str | None = None) -> str:
    """A large premium telecom-imagery cover band with a blue gradient wash and
    the Viewo Telecom logo set into the top-right corner."""
    from lib.logos import VIEWO_LOGO
    img = image or EDITORIAL_IMAGES[0]
    return f"""
<div style="position:relative; width:100%; height:280px; overflow:hidden;
     border-top:3px solid {ACCENT}; border-bottom:3px solid {ACCENT}; margin-bottom:22px;
     border-radius:12px; background:{INK};">
  <img src="{img}" style="width:100%; height:100%; object-fit:cover;
       filter:saturate(1.05) contrast(1.02); opacity:0.92;" alt="network"/>
  <img src="{VIEWO_LOGO}" alt="Viewo Telecom"
       style="position:absolute; top:18px; right:22px; height:88px; width:auto;
       border-radius:12px; box-shadow:0 4px 18px rgba(11,31,58,0.35);
       border:1px solid rgba(255,255,255,0.35);"/>
  <div style="position:absolute; inset:0; display:flex; flex-direction:column;
       justify-content:flex-end; padding:26px 30px;
       background:linear-gradient(180deg, rgba(11,31,58,0.05) 20%, rgba(0,74,173,0.72) 100%);">
    <div style="text-transform:uppercase; letter-spacing:0.34em; font-size:0.66rem;
         color:#dbe8ff; font-weight:600;">{kicker}</div>
    <div style="font-family:{SERIF}; font-size:2.9rem; font-weight:800; color:{WHITE};
         line-height:1.0; letter-spacing:-0.015em; margin-top:6px; max-width:900px;">{headline}</div>
  </div>
</div>
"""


# --- HTML component builders -------------------------------------------------
def hero(title: str, subtitle: str, status_text: str) -> str:
    from lib.logos import DATABRICKS_LOGO
    return f"""
<div class="rt-hero">
  <div>
    <div class="rt-eyebrow">Viewo Telecom &middot; real-time lakehouse</div>
    <div class="title">{title}</div>
    <div class="sub">{subtitle}</div>
  </div>
  <div style="display:flex; flex-direction:column; align-items:flex-end; gap:10px; padding-bottom: 6px;">
    <span class="rt-badge"><span class="rt-dot"></span>{status_text}</span>
    <span style="display:inline-flex; align-items:center; gap:8px;">
      <span class="rt-muted" style="letter-spacing:0.06em;">Powered by</span>
      <img src="{DATABRICKS_LOGO}" alt="Databricks" style="height:16px; width:auto; display:block;" />
    </span>
  </div>
</div>
"""


def kpi(label: str, value: str, delta: str | None = None, direction: str = "flat") -> str:
    d = ""
    if delta is not None:
        arrow = "↑" if direction == "up" else ("↓" if direction == "down" else ", ")
        d = f'<div class="delta rt-{direction}">{arrow} {delta}</div>'
    return f'<div class="rt-kpi"><div class="label">{label}</div>' \
           f'<div class="value">{value}</div>{d}</div>'


def alert(severity: str, title: str, body: str, chip: str | None = None) -> str:
    color = STATUS.get(severity, TEXT_MUTED)
    chip_html = (f'<span class="rt-chip" style="color:{color};">{chip}</span>') if chip else ""
    return f"""
<div class="rt-alert {severity}">
  <div class="head"><span class="t">{title}</span>{chip_html}</div>
  <div class="body">{body}</div>
</div>
"""


def action(title: str, body: str) -> str:
    return f'<div class="rt-action"><div class="k">Acción recomendada</div>' \
           f'<div style="font-family:{SERIF};font-weight:700;font-size:1.15rem;margin:8px 0 6px;color:#fff;">{title}</div>' \
           f'<div class="rt-subtle">{body}</div></div>'


def brand_name(code: str) -> str:
    return BRANDS.get(code, (code, SERIES[0]))[0]


def brand_color(code: str) -> str:
    return BRANDS.get(code, (code, SERIES[0]))[1]


def architecture_diagram() -> str:
    """A clean HTML/CSS flow diagram of the read path, two lanes (PREP on
    standard DBSQL, SERVING on real-time lakehouse) with boxed stages + arrows."""
    def box(title, sub, filled=False):
        bg = ACCENT if filled else SURFACE_1
        fg = WHITE if filled else INK
        subc = "#cfe0ff" if filled else TEXT_MUTED
        return (
            f"<div style='flex:1;min-width:120px;border:1px solid {BORDER_STRONG};"
            f"border-radius:8px;background:{bg};padding:12px 14px;text-align:center'>"
            f"<div style='font-weight:700;font-size:0.86rem;color:{fg}'>{title}</div>"
            f"<div style='font-size:0.68rem;color:{subc};margin-top:3px'>{sub}</div></div>")

    arrow = (f"<div style='display:flex;align-items:center;justify-content:center;"
             f"color:{TEXT_MUTED};font-size:1.2rem;padding:0 6px'>→</div>")

    def lane(label, tone, items):
        boxes = arrow.join(items)
        return (
            f"<div style='margin-bottom:14px'>"
            f"<div style='display:inline-block;background:{tone};color:{WHITE};"
            f"border-radius:6px;"
            f"font-size:0.62rem;font-weight:700;letter-spacing:0.14em;text-transform:uppercase;"
            f"padding:3px 10px;margin-bottom:6px'>{label}</div>"
            f"<div style='display:flex;align-items:stretch;gap:0'>{boxes}</div></div>")

    prep = lane("Preparación · DBSQL serverless estándar", ANTHRACITE, [
        box("Generador sintético", "NumPy · 9 conjuntos"),
        box("Volumen UC", "aterrizaje Parquet"),
        box("Tablas bronze", "read_files()"),
        box("Gold de servicio (g_*)", "pre-unidas · OPTIMIZE · liquid clustering", filled=True),
    ])
    serve = lane("Servicio · real-time warehouse (Small)", BRAND_VIOLET, [
        box("Gold de servicio (g_*)", "tablas UC gobernadas", filled=True),
        box("SDK Statement Exec API", "lecturas compatibles con real-time"),
        box("App Streamlit", "13 páginas · sin caché"),
        box("Copiloto IA", "Foundation Model API"),
    ])
    return (
        f"<div class='rt-panel' style='padding:18px 20px'>{prep}"
        f"<div style='text-align:center;color:{TEXT_MUTED};font-size:0.7rem;"
        f"letter-spacing:0.1em;margin:2px 0 12px'>▼ &nbsp; la app lee SOLO las tablas "
        f"gold, en vivo, sobre el motor seleccionado &nbsp; ▼</div>{serve}</div>")


def plotly_layout(fig, height: int = 320, legend: bool = True):
    """Apply the Viewo Telecom command-center layout to a Plotly figure. One axis
    only, hairline gridlines, navy ink, clean sans tick labels."""
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=28, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=TEXT_SECONDARY, size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0,
                    bgcolor="rgba(0,0,0,0)", font=dict(color=TEXT_PRIMARY)) if legend else dict(),
        showlegend=legend,
        hoverlabel=dict(bgcolor=INK, font_size=12, font_family="Inter", font_color="#fff"),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, color=TEXT_MUTED, linecolor=BORDER_STRONG,
                     linewidth=1)
    fig.update_yaxes(showgrid=True, gridcolor="rgba(11,31,58,0.06)",
                     zeroline=False, color=TEXT_MUTED)
    return fig
