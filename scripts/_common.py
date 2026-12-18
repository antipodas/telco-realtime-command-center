"""Shared helpers for the scripts layer: SDK client bound to profile `DEFAULT`,
config access, and pretty console output.
"""
from __future__ import annotations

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
    """WorkspaceClient bound to the demo profile (rt)."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config

    cfg = load()
    profile = cfg["databricks"]["profile"]
    return WorkspaceClient(config=Config(profile=profile)), profile


def cfg_db() -> dict:
    return load()["databricks"]


def resolve_warehouse(w=None) -> str:
    """Return a warehouse_id: config pin, else auto-select serverless/first."""
    db = cfg_db()
    if db.get("warehouse_id"):
        return db["warehouse_id"]
    if w is None:
        w, _ = sdk_client()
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
