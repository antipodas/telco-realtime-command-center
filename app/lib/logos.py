"""Logos embedded as SVG data URIs so they render inside the deployed Databricks App
without any runtime file-path dependency (only app/ contents ship, and Streamlit
static-file serving is brittle behind the Apps proxy; a data URI always works).

Both are simple text wordmarks generated for this demo. Swap them for your own
brand assets if you have the right to use them.

- DATABRICKS_LOGO: "Powered by Databricks" text mark (transparent background).
- VIEWO_LOGO: Viewo Telecom wordmark (fictional brand) on a blue ground.
"""
from __future__ import annotations

import base64


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


DATABRICKS_LOGO = _svg_uri(
    '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="32" viewBox="0 0 220 32">'
    '<text x="0" y="23" font-family="Helvetica, Arial, sans-serif" font-size="20" font-weight="700" '
    'fill="#FF3621">databricks</text></svg>'
)

VIEWO_LOGO = _svg_uri(
    '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="48" viewBox="0 0 200 48">'
    '<rect width="200" height="48" rx="8" fill="#0B5FFF"/>'
    '<circle cx="24" cy="24" r="10" fill="none" stroke="#FFFFFF" stroke-width="4"/>'
    '<text x="44" y="32" font-family="Helvetica, Arial, sans-serif" font-size="22" font-weight="700" '
    'fill="#FFFFFF">Viewo Telecom</text></svg>'
)
