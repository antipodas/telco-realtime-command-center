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


def _is_placeholder(value) -> bool:
    """`<...>` means "not configured yet" (the committed default)."""
    return value is None or (isinstance(value, str) and (value.strip() == "" or value.startswith("<")))


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    """Load and cache the demo configuration.

    Environment overrides (nothing workspace-specific is committed, so set these
    in your shell or in a gitignored .env file):
      - RT_PROFILE            CLI/SDK profile (else DATABRICKS_CONFIG_PROFILE)
      - RT_CATALOG, RT_SCHEMA Unity Catalog location
      - RT_WAREHOUSE_ID       serving warehouse (app + validate + benchmark)
      - RT_PREP_WAREHOUSE_ID  standard serverless warehouse for prep and the baseline
      - RT_HOST               workspace URL (optional; the profile normally supplies it)
    """
    with open(_CONFIG_PATH, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    db = cfg["databricks"]
    db["catalog"] = os.getenv("RT_CATALOG", db["catalog"])
    db["schema"] = os.getenv("RT_SCHEMA", db["schema"])
    db["profile"] = (os.getenv("RT_PROFILE") or os.getenv("DATABRICKS_CONFIG_PROFILE")
                     or db.get("profile") or None)
    db["host"] = os.getenv("RT_HOST") or db.get("host") or None

    wid = os.getenv("RT_WAREHOUSE_ID")
    if wid:
        db["warehouse_id"] = wid
    pwid = os.getenv("RT_PREP_WAREHOUSE_ID")
    if pwid:
        db["prep_warehouse_id"] = pwid

    db["warehouse_id"] = None if _is_placeholder(db.get("warehouse_id")) else db["warehouse_id"]
    db["prep_warehouse_id"] = None if _is_placeholder(db.get("prep_warehouse_id")) else db["prep_warehouse_id"]

    # Warehouses list: a placeholder id is filled from the entry's `env` variable,
    # and entries that are still unset are dropped.
    resolved = []
    for w in cfg.get("warehouses", []):
        w = dict(w)
        if w.get("env") and os.getenv(w["env"]):
            w["id"] = os.getenv(w["env"])
        if not _is_placeholder(w.get("id")):
            resolved.append(w)
    cfg["warehouses"] = resolved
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
