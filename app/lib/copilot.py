"""AI Analyst / Copilot for the Network & AI Command Center.

Two capabilities:
  1. NL -> SQL over the gold serving tables (schema-grounded).
  2. Narrative summarization of a result set for an executive audience.

Backed by the Databricks Foundation Model API (no external paid service). If the
model endpoint is unreachable, a deterministic rules engine handles a curated set
of prebuilt questions so the demo NEVER dead-ends live.

Domain: Viewo Telecom telco estate (network + subscriber + commercial).
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache

from config.loader import load

# Compact schema description grounding the model. Only gold serving tables.
GOLD_SCHEMA_DOC = """
Tables (all in the configured catalog.schema; refer to them by bare name, the app
prefixes them):

g_exec_kpis_hourly(event_hour ts, event_date date, region, brand, channel_type,
  revenue, gross_profit, data_volume_mb, session_seconds, avg_throughput_mbps,
  avg_latency_ms, avg_margin, dropped_sessions, drop_rate, sessions)
g_usage_enriched(event_ts, event_date, event_hour, plan_id, brand, service_family,
  plan_tier, arpu_band, lifecycle_status, is_5g_enabled, service_type, network_tech,
  location_id, channel_type, region, country, city, site_type, morphology,
  data_volume_mb, session_seconds, throughput_mbps, latency_ms, dropped_session,
  revenue, gross_profit, realized_margin_pct)
g_subscriber_funnel(event_date, event_hour, segment_id, region, channel_id,
  brand_affinity, offers, considered, activations, dropped_journeys, churn_signals,
  avg_csat, sessions, activation_rate, consideration_rate, churn_rate)
g_network_health(snapshot_ts, site_id, location_id, region, site_type, morphology,
  max_tech, capacity_gbps, utilization_pct, active_connections, avg_latency_ms,
  avg_throughput_mbps, packet_loss_pct, availability_pct, energy_kwh_day,
  congestion_flag, data_mb_1d, sessions_1d, capacity_headroom, capacity_at_risk_flag)
g_service_ops_pressure(region, nodes, avg_sla_risk, max_sla_risk, total_open_tickets,
  avg_labor_pressure, avg_traffic_pressure, avg_sla_met_pct, avg_mttr_hours,
  pressure_index)
g_campaign_performance(campaign_id, campaign_type, audience_segment, channel_id,
  brand, exposures, clicks, activations, ctr, cvr, cvr_vs_type_pct,
  performance_flag, attributed_arpu_uplift)
g_realtime_pulse(region, brand, service_type, rev_15m, data_15m, latency_15m,
  sessions_15m, rev_prev, rev_change_pct, data_delta, sessions_delta)
nba_features(segment_id, brand_affinity, sessions, offers, considered, activations,
  churn_signals, avg_csat, activation_rate, consideration_rate, churn_rate,
  propensity_score)

Rules: SELECT-only. Always LIMIT to <= 200 rows. For recency, DO NOT use current_date()/
current_timestamp(), the data is synthetic and anchored to a fixed point in the past, so
those return nothing. Anchor to the data's own latest timestamp instead, e.g.
`WHERE event_ts >= (SELECT MAX(event_ts) FROM <table>) - INTERVAL 7 DAYS` (or MAX(event_date)
for date-grained tables like g_exec_kpis_hourly / g_subscriber_funnel).
brand/brand_affinity are stored as CODES; map Viewo Telecom brand names to
codes: Viewo Fusion=FUSION, Viewo Mobile=MOVIL, Viewo Go=GO, Viewo Prepay=PREPAY,
Viewo Business=EMPRESAS, Viewo Telecom IoT=IOT. Always filter by the CODE.
regions: España, Latam Norte, Latam Sur, Brasil, Europa.
congestion_flag values: healthy/at_capacity/congested/degraded.
performance_flag values: on_plan/underperforming/overperforming.
lifecycle_status values: new/active/in_contract/out_of_contract/at_risk/churning.
service_type values: Data/Voice/SMS/Roaming/Content/TV/IoT Telemetry.
network_tech values: 2G/3G/4G/4G+/5G NSA/5G SA.
"""

# Prebuilt prompts surfaced as one-click chips in the UI.
PREBUILT = [
    "¿Por qué está subiendo el churn Premium Convergent en España?",
    "¿Qué regiones tienen ahora más celdas congestionadas?",
    "Muéstrame las celdas con más tráfico y latencia alta",
    "Top 10 planes por ingresos en los últimos 7 días",
    "¿Qué campañas rinden por debajo y para qué audiencia?",
    "¿Dónde está el margen más erosionado por roaming?",
    "¿Qué ha cambiado en los últimos 15 minutos?",
]

# Deterministic fallback: prebuilt question -> (sql template using {c}, explanation)
_FALLBACK = {
    "¿por qué está subiendo el churn premium convergent en españa?": (
        """SELECT event_date, ROUND(SUM(churn_signals)/NULLIF(SUM(sessions),0),4) AS churn_rate,
                  SUM(sessions) AS sessions, ROUND(AVG(avg_csat),2) AS avg_csat
           FROM {c}.g_subscriber_funnel
           WHERE region='España' AND brand_affinity='FUSION'
           GROUP BY event_date ORDER BY event_date DESC LIMIT 30""",
        "Tendencia de churn de Viewo Fusion en España. Contrástalo con los paneles "
        "de Salud de Red (celdas congestionadas + latencia) y Operaciones de servicio: "
        "el causante suele ser la calidad de red, no el precio."),
    "¿qué regiones tienen ahora más celdas congestionadas?": (
        """SELECT region, COUNT(*) AS congested_sites,
                  ROUND(AVG(utilization_pct),3) AS avg_utilization,
                  ROUND(AVG(avg_latency_ms),1) AS avg_latency
           FROM {c}.g_network_health
           WHERE congestion_flag IN ('congested','at_capacity')
           GROUP BY region ORDER BY congested_sites DESC LIMIT 10""",
        "Regiones ordenadas por número de celdas congestionadas o al límite de capacidad."),
    "muéstrame las celdas con más tráfico y latencia alta": (
        """SELECT site_id, region, max_tech, ROUND(utilization_pct,3) AS utilization,
                  ROUND(avg_latency_ms,1) AS latency_ms, sessions_1d, congestion_flag
           FROM {c}.g_network_health
           WHERE congestion_flag IN ('congested','at_capacity') AND sessions_1d>0
           ORDER BY utilization_pct DESC, avg_latency_ms DESC LIMIT 30""",
        "Celdas con mayor utilización + latencia: prioriza densificación / offload."),
    "top 10 planes por ingresos en los últimos 7 días": (
        """SELECT plan_id, brand, service_family, ROUND(SUM(revenue),0) AS revenue_7d,
                  ROUND(SUM(data_volume_mb)/1024,1) AS data_gb_7d
           FROM {c}.g_usage_enriched
           WHERE event_ts >= (SELECT MAX(event_ts) FROM {c}.g_usage_enriched) - INTERVAL 7 DAYS
           GROUP BY plan_id, brand, service_family ORDER BY revenue_7d DESC LIMIT 10""",
        "Planes que más ingresos generan por consumo en los últimos 7 días."),
    "¿qué campañas rinden por debajo y para qué audiencia?": (
        """SELECT campaign_id, campaign_type, audience_segment, ROUND(cvr,4) AS cvr,
                  ROUND(type_avg_cvr,4) AS type_avg_cvr, ROUND(cvr_vs_type_pct,3) AS vs_type
           FROM {c}.g_campaign_performance WHERE performance_flag='underperforming'
           ORDER BY cvr_vs_type_pct ASC LIMIT 20""",
        "Campañas que activan muy por debajo de su referencia, por audiencia."),
    "¿dónde está el margen más erosionado por roaming?": (
        """SELECT region, brand, ROUND(SUM(revenue),0) AS revenue,
                  ROUND(AVG(realized_margin_pct),3) AS avg_margin,
                  ROUND(SUM(data_volume_mb)/1024,1) AS data_gb
           FROM {c}.g_usage_enriched WHERE service_type='Roaming'
           GROUP BY region, brand ORDER BY avg_margin ASC LIMIT 20""",
        "Concentraciones de tráfico de roaming con márgenes más bajos, la mayor erosión de margen."),
    "¿qué ha cambiado en los últimos 15 minutos?": (
        """SELECT region, brand, service_type, ROUND(rev_15m,0) AS rev_15m,
                  ROUND(data_15m/1024,1) AS data_gb_15m, ROUND(latency_15m,1) AS latency_ms,
                  ROUND(rev_change_pct,2) AS rev_change_pct, sessions_delta
           FROM {c}.g_realtime_pulse WHERE sessions_15m>0
           ORDER BY data_15m DESC LIMIT 25""",
        "Los movimientos de los últimos 15 minutos frente a la ventana anterior comparable."),
}


@lru_cache(maxsize=1)
def _endpoints() -> tuple[str, str]:
    cfg = load()["copilot"]
    return cfg["model_endpoint"], cfg["fallback_model_endpoint"]


def _fm_client():
    """OpenAI-compatible client hitting Databricks Foundation Model API."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config

    # Inside a Databricks App the SDK picks up injected creds; locally it uses
    # the configured profile.
    if os.getenv("DATABRICKS_HOST"):
        w = WorkspaceClient()
    else:
        w = WorkspaceClient(config=Config(profile=load()["databricks"]["profile"]))
    return w.serving_endpoints.get_open_ai_client()


def _fallback_lookup(question: str) -> tuple[str, str] | None:
    q = question.strip().lower()
    if q in _FALLBACK:
        return _FALLBACK[q]
    # loose contains-match on keywords
    for key, val in _FALLBACK.items():
        overlap = len(set(q.split()) & set(key.split()))
        if overlap >= max(3, len(key.split()) // 2):
            return val
    return None


def nl_to_sql(question: str, prefix: str) -> dict:
    """Return {sql, explanation, engine}. Never raises, always usable live.

    For the CURATED prebuilt questions we use the hand-written fallback SQL first
    (guaranteed correct + returns rows), so the one-click demo chips never fail on
    a model hallucination. Free-form questions go to the Foundation Model."""
    fb = _fallback_lookup(question)
    if fb:
        sql_tmpl, expl = fb
        return {"sql": sql_tmpl.format(c=prefix), "explanation": expl,
                "engine": "curated"}

    # Free-form question → try the model first.
    try:
        client = _fm_client()
        model, fallback = _endpoints()
        sys_prompt = (
            "You are a senior telco / network analytics engineer at an operator's "
            "executive team. Convert the user's question into ONE Databricks SQL SELECT "
            "query over the schema below. Return STRICT JSON: {\"sql\": \"...\", "
            "\"explanation\": \"...\"}. The SQL must be SELECT-only, reference tables "
            "by bare name (no catalog/schema prefix), and include LIMIT.\n"
            "RULES TO AVOID EMPTY RESULTS:\n"
            "- Use ONLY the exact column names in the schema. Never invent columns.\n"
            "- Do NOT stack many narrow numeric filters. Prefer ORDER BY over hard "
            "thresholds (e.g. for 'congested high-traffic cells' use "
            "congestion_flag IN ('congested','at_capacity') AND sessions_1d>0 "
            "ORDER BY utilization_pct DESC).\n"
            "- congestion_flag values: healthy/at_capacity/congested/degraded. "
            "performance_flag values: on_plan/underperforming/overperforming.\n"
            "- Keep filters minimal and lean on ORDER BY + LIMIT so a demo always "
            "returns rows.\n"
            f"\nSCHEMA:\n{GOLD_SCHEMA_DOC}"
        )
        for m in (model, fallback):
            try:
                resp = client.chat.completions.create(
                    model=m,
                    messages=[{"role": "system", "content": sys_prompt},
                              {"role": "user", "content": question}],
                    temperature=0.0, max_tokens=600,
                )
                content = resp.choices[0].message.content
                data = _extract_json(content)
                sql = _sanitize_sql(data["sql"], prefix)
                return {"sql": sql, "explanation": data.get("explanation", ""),
                        "engine": f"foundation-model:{m}"}
            except Exception:
                continue
    except Exception:
        pass

    # Deterministic fallback.
    fb = _fallback_lookup(question)
    if fb:
        sql_tmpl, expl = fb
        return {"sql": sql_tmpl.format(c=prefix), "explanation": expl,
                "engine": "rules-fallback"}
    # Generic safe default.
    return {
        "sql": f"SELECT region, brand, ROUND(SUM(revenue),0) AS revenue,\n"
               f"       ROUND(SUM(data_volume_mb)/1024,1) AS data_gb\n"
               f"FROM {prefix}.g_usage_enriched\n"
               f"WHERE event_ts >= (SELECT MAX(event_ts) FROM {prefix}.g_usage_enriched) - INTERVAL 7 DAYS\n"
               f"GROUP BY region, brand ORDER BY revenue DESC LIMIT 25",
        "explanation": "No he podido contactar con el modelo y esta pregunta no está en "
                       "el conjunto predefinido, así que aquí tienes una vista segura de "
                       "ingresos por región y marca de los últimos 7 días.",
        "engine": "rules-fallback-default",
    }


def summarize(question: str, columns: list[str], rows: list[tuple]) -> str:
    """Executive one-paragraph narrative of a result set. Falls back to a
    deterministic template if the model is unreachable."""
    preview = [dict(zip(columns, r)) for r in rows[:12]]
    try:
        client = _fm_client()
        model, fallback = _endpoints()
        prompt = (
            "You are briefing a telco C-level executive (executive team). In 2-3 crisp "
            "sentences, summarize what this query result means for the business and the "
            "single most important action. Be specific with numbers. No preamble.\n\n"
            f"Question: {question}\nColumns: {columns}\nRows (sample): "
            f"{json.dumps(preview, default=str)}"
        )
        for m in (model, fallback):
            try:
                resp = client.chat.completions.create(
                    model=m, messages=[{"role": "user", "content": prompt}],
                    temperature=0.2, max_tokens=220)
                return resp.choices[0].message.content.strip()
            except Exception:
                continue
    except Exception:
        pass
    n = len(rows)
    return (f"Se han devuelto {n} fila(s) para “{question}”. Revisa las primeras filas "
            f"para ver los valores más altos y contrástalo con los paneles de Pulso en "
            f"tiempo real y Salud de Red para confirmar la causa antes de actuar.")


# --- helpers -----------------------------------------------------------------
def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no JSON in model output")
    return json.loads(m.group(0))


_FORBIDDEN = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER|CREATE|MERGE|GRANT|COPY)\b",
                        re.IGNORECASE)


def _sanitize_sql(sql: str, prefix: str) -> str:
    sql = sql.strip().rstrip(";")
    if _FORBIDDEN.search(sql):
        raise ValueError("non-SELECT statement rejected")
    if not re.match(r"^\s*(WITH|SELECT)\b", sql, re.IGNORECASE):
        raise ValueError("not a SELECT")
    # Prefix bare gold table names with catalog.schema.
    sql = re.sub(r"\b(g_[a-z_]+|nba_features|plan_catalog)\b(?!\.)",
                 lambda m: f"{prefix}.{m.group(1)}"
                 if not sql[:m.start()].rstrip().endswith(".") else m.group(0), sql)
    # Guard: ensure a LIMIT.
    if not re.search(r"\bLIMIT\b", sql, re.IGNORECASE):
        sql += "\nLIMIT 200"
    return sql
