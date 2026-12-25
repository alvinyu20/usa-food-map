"""Pull every US grocery, market, bakery and sweet shop from the latest Overture Maps release.

A community that runs its own groceries and bakeries really lives there, so these are a check on the restaurant counts.
Output: work/us_shops.parquet. trim_source.py keeps a smaller copy in data/source. The site only shows how strong an area is, never the shops.
Usage:  python scripts/fetch_shops.py OUTPUT_DIR      (picks up where it left off)
"""
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fsspec
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_restaurants import BASE, latest_release, listing, overlaps

WANT = (r"grocer|supermarket|market|butcher|bakery|bakeries|patisserie|panader|dessert|candy|sweet|confection|chocolat|cheese_shop|deli|"
                  r"seafood_store|fish|spice|tortill|tea_|food_store|specialty_food|convenience|liquor|importer|ice_cream|pastry|cake|donut")
COLUMNS = ["bbox", "names.primary", "taxonomy", "confidence", "operating_status", "addresses"]
web = lambda: fsspec.filesystem("http", client_kwargs={"trust_env": True})


def footer(key):
    with web().open(BASE + key, block_size=4 * 2**20) as f:
        return pq.ParquetFile(f).metadata


def one(job):
    """One row group: only the shops, as plain columns."""
    key, g, md, path = job
    if path.exists():
        return
    for attempt in range(4):
        try:
            with web().open(BASE + key, cache_type="none") as f:
                t = pq.ParquetFile(f, metadata=md, pre_buffer=True).read_row_group(g, columns=COLUMNS, use_threads=False)
            break
        except Exception:
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    tax = t["taxonomy"].combine_chunks()
    paths = pc.binary_join(tax.field("hierarchy"), "/")
    alts = pc.binary_join(tax.field("alternates"), "|")
    keep = pc.or_kleene(pc.match_substring_regex(paths, WANT), pc.match_substring_regex(alts, WANT))
    box = t["bbox"].combine_chunks()
    name = t["names"].combine_chunks().field("primary")
    out = pa.table({"name": name, "lon": pc.divide(pc.add(box.field("xmin"), box.field("xmax")), 2.0), "lat": pc.divide(pc.add(box.field("ymin"), box.field("ymax")), 2.0),
                    "path": paths, "alternates": alts, "confidence": t["confidence"].combine_chunks(), "status": t["operating_status"].combine_chunks()})
    keep = pc.fill_null(keep, False)
    first = [(a or [{}])[0] or {} for a in t["addresses"].combine_chunks().filter(keep).to_pylist()]
    out = out.filter(keep)
    for c in ("country", "region", "locality"):
        out = out.append_column(c, pa.array([a.get(c) for a in first], pa.string()))
    pq.write_table(out, path)


if __name__ == "__main__":
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "work")
    parts = out_dir / "shops"
    parts.mkdir(parents=True, exist_ok=True)
    rel = latest_release()
    keys = re.findall(r"<Key>([^<]+parquet)</Key>", listing(f"release/{rel}/theme=places/"))
    jobs = []
    with ThreadPoolExecutor(8) as ex:
        for k, (key, md) in enumerate(zip(keys, ex.map(footer, keys))):
            idx = {md.schema.column(c).path.split(".")[1]: c for c in range(md.num_columns) if md.schema.column(c).path.startswith("bbox.")}
            jobs += [(key, g, md, parts / f"{k}-{g}.parquet") for g in range(md.num_row_groups) if overlaps(md.row_group(g), idx)]
        print("release", rel, len(jobs), "row groups", flush=True)
        for i, _ in enumerate(ex.map(one, jobs)):
            if i % 50 == 0:
                print(i, flush=True)
    table = pa.concat_tables([pq.read_table(j[3]) for j in jobs], promote_options="permissive")
    # The boxes reach into Canada and Mexico
    import build_scores as B
    t = pd.read_parquet(B.ROOT / "data/census/tracts.parquet", columns=["lat", "lon"]).dropna()
    d = table.to_pandas()
    d = d[d.country == "US"].reset_index(drop=True)
    d = d[cKDTree(B.xyz(t.lat, t.lon)).query(B.xyz(d.lat, d.lon))[0] < 25].reset_index(drop=True)
    d.to_parquet(out_dir / "us_shops.parquet", compression="zstd")
    print("total", len(d))
