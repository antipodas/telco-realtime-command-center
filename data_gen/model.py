"""Domain vocabulary for the synthetic Viewo Telecom telco estate.

Centralizes the attribute universe (service families, plan tiers, network
technologies, site types, subscriber segments, service-ops node types,
campaign archetypes) so the generators stay consistent and the data reads as a
single coherent telco business rather than random noise.

Audience: Viewo Telecom executive team, the model deliberately spans BOTH the
network operations world (sites, cells, radio tech, latency/throughput) AND the
commercial / AI world (subscribers, ARPU, churn, next-best-action).
"""
from __future__ import annotations

# --- Service / product taxonomy ---------------------------------------------
# service family -> list of plan tiers. Weighted implicitly by list length +
# the FAMILY_WEIGHTS map below. This is the telco analogue of a product catalog:
# each "plan" is a sellable rate plan a subscriber can be on.
SERVICE_FAMILIES: dict[str, list[str]] = {
    "Mobile Postpaid": ["Esencial", "Total", "Ilimitada", "Ilimitada Plus"],
    "Mobile Prepaid": ["Prepago 10", "Prepago 20", "Prepago Ilimitada"],
    "Convergent": ["Fusión Base", "Fusión Total", "Fusión Selección", "Fusión Empresas"],
    "Fibre / Home": ["Fibra 300", "Fibra 600", "Fibra 1Gb", "Fibra 10Gb"],
    "TV / Content": ["TV Esencial", "TV Total", "TV Cine y Series", "TV Fútbol"],
    "B2B Connectivity": ["Empresas Flexible", "Empresas Cloud", "VPN Corporativa", "SD-WAN"],
    "IoT / M2M": ["IoT Básico", "IoT Fleet", "IoT Industrial", "NB-IoT"],
    "Roaming / Extras": ["Roaming Europa", "Roaming Mundo", "Datos Extra", "Seguro Móvil"],
}

FAMILY_WEIGHTS: dict[str, float] = {
    "Mobile Postpaid": 0.24,
    "Mobile Prepaid": 0.10,
    "Convergent": 0.22,
    "Fibre / Home": 0.14,
    "TV / Content": 0.09,
    "B2B Connectivity": 0.08,
    "IoT / M2M": 0.05,
    "Roaming / Extras": 0.08,
}

# Handset / device tiers a subscriber line may carry (drives device financing).
DEVICE_TIERS: list[str] = [
    "SIM-only", "Entry", "Mid-range", "Premium", "Flagship", "5G Flagship",
]

# Network technology a line / session can attach to.
NETWORK_TECH: list[str] = ["2G", "3G", "4G", "4G+", "5G NSA", "5G SA"]
NETWORK_TECH_WEIGHTS: list[float] = [0.02, 0.05, 0.30, 0.28, 0.23, 0.12]

# Contract lifecycle stage of a plan (drives churn/renewal behaviour).
LIFECYCLE: list[str] = ["new", "active", "in_contract", "out_of_contract", "at_risk", "churning"]
LIFECYCLE_WEIGHTS: list[float] = [0.14, 0.34, 0.22, 0.16, 0.09, 0.05]

# ARPU bands (analogue of retail margin bands), position of a plan in the
# value ladder. Midpoint monthly ARPU (EUR) per band is set in the generator.
ARPU_BANDS: list[str] = ["premium", "core", "value", "entry"]
ARPU_BAND_WEIGHTS: list[float] = [0.18, 0.46, 0.26, 0.10]
ARPU_BAND_EUR: dict[str, float] = {
    "premium": 62.0, "core": 38.0, "value": 22.0, "entry": 11.0,
}

# --- Network sites (the "physical" estate) -----------------------------------
# Site types across radio + fixed access. This replaces retail "store formats".
SITE_TYPES: list[str] = ["Macro Cell", "Small Cell", "DAS / IBS", "Fibre CO", "Data Center Edge"]
SITE_TYPE_WEIGHTS: list[float] = [0.46, 0.28, 0.10, 0.12, 0.04]

# Deployment context / morphology of a site (drives capacity + congestion).
SITE_MORPHOLOGY: list[str] = ["Dense Urban", "Urban", "Suburban", "Rural", "Highway/Transit"]

# --- Sales / interaction channels (commercial + care) ------------------------
# The touchpoints where a subscriber interacts, the telco analogue of the
# retail "digital channels" dimension. Used for activity + campaign attribution.
CHANNELS: list[dict] = [
    {"channel_id": "APP-VIEWO", "platform": "Mi Viewo App", "kind": "app", "region_scope": "Global"},
    {"channel_id": "WEB-SELFCARE", "platform": "Web Self-Care", "kind": "web", "region_scope": "Global"},
    {"channel_id": "RETAIL-STORE", "platform": "Tienda Viewo", "kind": "store", "region_scope": "Global"},
    {"channel_id": "CALL-CENTER", "platform": "Call Center 1004", "kind": "voice", "region_scope": "Global"},
    {"channel_id": "USSD-IVR", "platform": "USSD / IVR", "kind": "voice", "region_scope": "Global"},
    {"channel_id": "PARTNER-DEALER", "platform": "Distribuidor", "kind": "partner", "region_scope": "Global"},
    {"channel_id": "B2B-PORTAL", "platform": "Portal Empresas", "kind": "web", "region_scope": "Global"},
]

# --- Subscriber value segments (next-best-action / personalization) ----------
# The telco analogue of retail customer segments. Propensity = likelihood to
# respond to an offer; arpu_index scales expected ARPU; churn_base = baseline
# monthly churn hazard.
SEGMENTS: list[dict] = [
    {"segment_id": "SEG-PREMIUM", "name": "Premium Convergent", "propensity": 0.38, "arpu_index": 1.75, "churn_base": 0.008, "loyalty": "high"},
    {"segment_id": "SEG-FAMILY", "name": "Family Bundles", "propensity": 0.31, "arpu_index": 1.30, "churn_base": 0.012, "loyalty": "high"},
    {"segment_id": "SEG-YOUNG", "name": "Young Digital", "propensity": 0.29, "arpu_index": 0.78, "churn_base": 0.028, "loyalty": "mid"},
    {"segment_id": "SEG-VALUE", "name": "Value Seekers", "propensity": 0.22, "arpu_index": 0.60, "churn_base": 0.034, "loyalty": "low"},
    {"segment_id": "SEG-SME", "name": "SME / Autónomos", "propensity": 0.26, "arpu_index": 2.20, "churn_base": 0.015, "loyalty": "mid"},
    {"segment_id": "SEG-ENTERPRISE", "name": "Enterprise Accounts", "propensity": 0.33, "arpu_index": 4.10, "churn_base": 0.006, "loyalty": "high"},
    {"segment_id": "SEG-IOT", "name": "IoT / M2M Fleet", "propensity": 0.18, "arpu_index": 0.45, "churn_base": 0.010, "loyalty": "high"},
]

# --- Service-operations node types (network + care operations) ---------------
# Replaces retail "fulfillment nodes". These are the operational units whose
# pressure/backlog the command center watches, the network + field-ops estate.
SERVICE_OPS_NODE_TYPES: list[str] = [
    "RAN Cluster", "Core Network", "Fibre Provisioning", "Field Service", "NOC / SOC",
]

# --- Usage service types (what a CDR / usage session records) ----------------
# The "line item" of the usage fact: what the subscriber consumed.
USAGE_SERVICES: list[str] = ["Data", "Voice", "SMS", "Roaming", "Content/TV", "IoT Telemetry"]
USAGE_SERVICE_WEIGHTS: list[float] = [0.52, 0.20, 0.06, 0.05, 0.12, 0.05]

# --- Campaign archetypes (commercial activation) -----------------------------
# Telco go-to-market campaigns. base_ctr / base_cvr = baseline funnel rates.
CAMPAIGN_TYPES: list[dict] = [
    {"type": "5G Upsell", "base_ctr": 0.052, "base_cvr": 0.041},
    {"type": "Convergence Cross-sell", "base_ctr": 0.061, "base_cvr": 0.055},
    {"type": "Retention / Win-back", "base_ctr": 0.048, "base_cvr": 0.062},
    {"type": "Fibre Speed Boost", "base_ctr": 0.044, "base_cvr": 0.038},
    {"type": "Device Financing", "base_ctr": 0.039, "base_cvr": 0.029},
    {"type": "Roaming Add-on", "base_ctr": 0.071, "base_cvr": 0.048},
    {"type": "B2B Cloud Bundle", "base_ctr": 0.033, "base_cvr": 0.034},
]
