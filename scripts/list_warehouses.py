#!/usr/bin/env python3
"""List SQL warehouses for the configured profile (helper to pick RT_WAREHOUSE_ID
and RT_PREP_WAREHOUSE_ID)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts._common import info, ok, sdk_client  # noqa: E402


def main() -> int:
    w, profile = sdk_client()
    info(f"Warehouses for profile '{profile}':")
    for wh in w.warehouses.list():
        serverless = getattr(wh, "enable_serverless_compute", False)
        state = wh.state.value if wh.state else "?"
        print(f"  {wh.id}  {wh.name!r:40}  state={state:<10} serverless={serverless} size={wh.cluster_size}")
    ok("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
