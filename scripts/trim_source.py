"""Keep our own copy of the restaurants and shops the maps are built from, trimmed to what the site uses.

Overture deletes each release after 60 days, so without this copy the maps could never be rebuilt from the same data.
Usage: python scripts/trim_source.py work      (after fetch_restaurants.py, fetch_shops.py and fetch_change.py)
Writes data/source/. Everything else reads from there, so work/ can be thrown away at any time.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import build_scores as B

OUT = B.ROOT / "data/source"


def save(d, name, order):
    """Positions become whole numbers, a ten-millionth of a degree (1 cm) each. That and the sorting make the file much smaller."""
    d = d.sort_values(order, kind="stable").reset_index(drop=True)
    for x in ("lat", "lon"):
        d[x] = (d[x] * 1e7).round().astype("int32")
    d.to_parquet(OUT / name, compression="zstd", compression_level=19, index=False,
                 column_encoding={"lat": "DELTA_BINARY_PACKED", "lon": "DELTA_BINARY_PACKED"},
                 use_dictionary=[c for c in d if c not in ("lat", "lon", "name", "street", "confidence")])
    print(name, len(d), "rows,", round((OUT / name).stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    work = Path(sys.argv[1] if len(sys.argv) > 1 else "work")
    OUT.mkdir(parents=True, exist_ok=True)
    r = pd.read_parquet(work / "us_food.parquet", columns=B.COLUMNS + ["status"])
    r = r[r.hierarchy.str.contains(B.EATING) & (r.confidence >= B.MIN_CONF) & (r.status != "permanently_closed") & r.name.notna()]
    save(r.drop(columns="status"), "restaurants.parquet", ["region", "locality", "hierarchy", "lat"])
    s = pd.read_parquet(work / "us_shops.parquet")
    s = s[s.path.str.contains(json.loads((B.ROOT / "data/shops.json").read_text())["kinds"]) & (s.confidence >= B.MIN_CONF) & (s.status != "permanently_closed") & s.name.notna()]
    save(s[["name", "lat", "lon", "path", "confidence", "locality", "region"]], "shops.parquet", ["region", "locality", "path", "lat"])
    shutil.copy(work / "born.parquet", OUT / "born.parquet")
    shutil.copy(work / "overture_release.txt", OUT / "release.txt")
