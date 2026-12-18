"""Shared helpers for the scripts layer: SDK client bound to the configured profile,
config access, and pretty console output.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.loader import load  # noqa: E402

try:
    from rich.console import Console
    _console = Console()

    def info(msg: str) -> None:
        _console.print(f"[cyan]›[/cyan] {msg}")

    def ok(msg: str) -> None:
        _console.print(f"[green]✓[/green] {msg}")

    def warn(msg: str) -> None:
        _console.print(f"[yellow]![/yellow] {msg}")

    def err(msg: str) -> None:
        _console.print(f"[red]✗[/red] {msg}")

    def rule(title: str) -> None:
        _console.rule(f"[bold]{title}")
except Exception:  # rich optional
    def info(msg: str) -> None: print(f"› {msg}")
    def ok(msg: str) -> None: print(f"✓ {msg}")
    def warn(msg: str) -> None: print(f"! {msg}")
    def err(msg: str) -> None: print(f"✗ {msg}")
    def rule(title: str) -> None: print(f"\n==== {title} ====")


def sdk_client():
    """WorkspaceClient bound to the configured profile (RT_PROFILE, else
    DATABRICKS_CONFIG_PROFILE, else the SDK default)."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config

    cfg = load()
    profile = cfg["databricks"]["profile"]
    return WorkspaceClient(config=Config(profile=profile)), profile or "default"


def profile_args() -> list[str]:
    """`--profile <name>` for CLI calls, or [] to use the CLI's own default."""
    profile = cfg_db().get("profile") or os.getenv("DATABRICKS_CONFIG_PROFILE")
    return ["--profile", profile] if profile else []


def cfg_db() -> dict:
    return load()["databricks"]


def resolve_warehouse(w=None) -> str:
    """Return the serving warehouse_id: RT_WAREHOUSE_ID (or config pin), else
    auto-select the name hint, then a serverless warehouse, then the first one."""
    db = cfg_db()
    if db.get("warehouse_id"):
        return db["warehouse_id"]
    return _pick_warehouse(w)


def resolve_prep_warehouse(w=None) -> str:
    """Return the prep warehouse_id (standard serverless): RT_PREP_WAREHOUSE_ID
    (or config pin), else the same auto-selection as resolve_warehouse."""
    db = cfg_db()
    if db.get("prep_warehouse_id"):
        return db["prep_warehouse_id"]
    return _pick_warehouse(w)


def _pick_warehouse(w=None) -> str:
    if w is None:
        w, _ = sdk_client()
    db = cfg_db()
    hint = db.get("warehouse_name_hint")
    warehouses = list(w.warehouses.list())
    if not warehouses:
        raise RuntimeError("No SQL warehouses available for profile.")
    for wh in warehouses:
        if wh.name == hint:
            return wh.id
    for wh in warehouses:
        if getattr(wh, "enable_serverless_compute", False):
            return wh.id
    return warehouses[0].id
