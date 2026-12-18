#!/usr/bin/env python3
"""Upload generated Parquet from data_gen/output/ to the UC volume for profile
rt, so the bronze read_files() in sql/02_bronze_tables.sql can ingest it.

Volume path: /Volumes/<catalog>/<schema>/<volume>/<table>/part-*.parquet

Usage:
    python scripts/load_data.py                 # uploads everything under output/
    python scripts/load_data.py --out data_gen/output
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.loader import load  # noqa: E402
from scripts._common import err, info, ok, sdk_client, warn  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data_gen" / "output"))
    args = ap.parse_args()

    cfg = load()
    db = cfg["databricks"]
    volume = cfg["volume"]["name"]
    base = f"/Volumes/{db['catalog']}/{db['schema']}/{volume}"

    out = Path(args.out)
    if not out.exists():
        err(f"No generated data at {out}. Run: python -m data_gen.generate --scale demo")
        return 1

    w, profile = sdk_client()
    info(f"profile={profile} volume={base}")

    table_dirs = sorted([p for p in out.iterdir() if p.is_dir()])
    if not table_dirs:
        err(f"No table folders under {out}.")
        return 1

    total = 0
    for tdir in table_dirs:
        parquet_files = sorted(tdir.glob("*.parquet"))
        if not parquet_files:
            warn(f"skip {tdir.name}: no parquet")
            continue
        for pf in parquet_files:
            dest = f"{base}/{tdir.name}/{pf.name}"
            with open(pf, "rb") as fh:
                w.files.upload(dest, fh, overwrite=True)
            total += 1
        ok(f"uploaded {tdir.name} ({len(parquet_files)} file(s))")

    ok(f"Uploaded {total} file(s) to {base}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
