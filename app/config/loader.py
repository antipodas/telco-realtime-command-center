"""Central config loader shared by every component of the demo.

Reads config/demo.yaml once and exposes a typed-ish accessor. Kept dependency-
light (only PyYAML) so it works both locally and inside a Databricks App.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

# Repo root = parent of the config/ directory.
_CONFIG_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _CONFIG_DIR.parent
_CONFIG_PATH = _CONFIG_DIR / "demo.yaml"


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    """Load and cache the demo configuration.

    Environment overrides (useful inside a deployed Databricks App where the
    app.yaml injects env vars):
      - RT_CATALOG, RT_SCHEMA, RT_WAREHOUSE_ID, RT_PROFILE, RT_HOST
    """
    with open(_CONFIG_PATH, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    db = cfg["databricks"]
    db["catalog"] = os.getenv("RT_CATALOG", db["catalog"])
    db["schema"] = os.getenv("RT_SCHEMA", db["schema"])
    db["profile"] = os.getenv("RT_PROFILE", db["profile"])
    db["host"] = os.getenv("RT_HOST", db.get("host"))
    wid = os.getenv("RT_WAREHOUSE_ID")
    if wid:
        db["warehouse_id"] = wid

    # Placeholders such as "<serverless-warehouse-id>" mean "not configured yet":
    # treat them as unset so callers fall back to env vars or auto-selection.
    def _real(value):
        return None if isinstance(value, str) and value.startswith("<") else value

    db["warehouse_id"] = _real(db.get("warehouse_id"))
    db["prep_warehouse_id"] = _real(db.get("prep_warehouse_id"))
    cfg["warehouses"] = [w for w in cfg.get("warehouses", []) if _real(w.get("id"))]
    return cfg


def repo_root() -> Path:
    return _REPO_ROOT


def fqn(table: str, cfg: dict[str, Any] | None = None) -> str:
    """Fully-qualified `catalog.schema.table` name."""
    cfg = cfg or load()
    db = cfg["databricks"]
    return f"{db['catalog']}.{db['schema']}.{table}"


def scale_profile(cfg: dict[str, Any] | None = None, name: str | None = None) -> dict[str, Any]:
    cfg = cfg or load()
    name = name or cfg["default_scale"]
    return cfg["scales"][name]


if __name__ == "__main__":  # quick sanity check: python -m config.loader
    import json

    c = load()
    print(json.dumps({"catalog": c["databricks"]["catalog"],
                      "schema": c["databricks"]["schema"],
                      "profile": c["databricks"]["profile"],
                      "scales": list(c["scales"].keys())}, indent=2))
