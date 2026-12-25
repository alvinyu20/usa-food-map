"""Pull every US food & drink place from the latest Overture Maps release.

Output: work/us_food.parquet. trim_source.py keeps a smaller copy of it in data/source.
Usage:  python scripts/fetch_restaurants.py OUTPUT_DIR
"""
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import fsspec
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

BASE = "https://overturemaps-us-west-2.s3.amazonaws.com/"
# Contiguous US, Alaska, Hawaii (rough boxes; the address country does the real filtering)
BOXES = [(-125, 24, -66, 50), (-180, 51, -129, 72), (-161, 18, -154, 23)]
COLUMNS = ["id", "bbox", "names.primary", "taxonomy", "confidence",
           "operating_status", "addresses", "websites"]


def listing(prefix, delimiter=""):
    url = f"{BASE}?list-type=2&prefix={prefix}&delimiter={delimiter}"
    return requests.get(url, timeout=60).text


def latest_release():
    return max(re.findall(r"<Prefix>release/([\d.-]+)/</Prefix>", listing("release/", "/")))


def overlaps(row_group, idx):
    lo = {k: row_group.column(idx[k]).statistics for k in idx}
    if any(s is None or not s.has_min_max for s in lo.values()):
        return True
    x0, x1 = lo["xmin"].min, lo["xmax"].max
    y0, y1 = lo["ymin"].min, lo["ymax"].max
    return any(x0 <= b[2] and x1 >= b[0] and y0 <= b[3] and y1 >= b[1] for b in BOXES)


def one_file(key):
    fs = fsspec.filesystem("http", client_kwargs={"trust_env": True})
    out = []
    with fs.open(BASE + key, block_size=4 * 2**20) as f:
        pf = pq.ParquetFile(f, pre_buffer=True)
        md = pf.metadata
        idx = {}
        for c in range(md.num_columns):
            p = md.schema.column(c).path
            if p.startswith("bbox."):
                idx[p.split(".")[1]] = c
        groups = [g for g in range(md.num_row_groups) if overlaps(md.row_group(g), idx)]
        for g in groups:
            t = pf.read_row_group(g, columns=COLUMNS)
            hier = pc.struct_field(t["taxonomy"], "hierarchy")
            food = pa.array([bool(h) and "food_and_drink" in h for h in hier.to_pylist()])
            t = t.filter(food)
            for r in t.to_pylist():
                a = (r["addresses"] or [{}])[0] or {}
                if a.get("country") != "US":
                    continue
                tax = r["taxonomy"]
                out.append({
                    "id": r["id"], "name": (r["names"] or {}).get("primary"),
                    "lon": (r["bbox"]["xmin"] + r["bbox"]["xmax"]) / 2,
                    "lat": (r["bbox"]["ymin"] + r["bbox"]["ymax"]) / 2,
                    "primary": tax["primary"], "hierarchy": "/".join(tax["hierarchy"]),
                    "alternates": "|".join(tax["alternates"] or []),
                    "confidence": r["confidence"], "status": r["operating_status"],
                    "locality": a.get("locality"), "region": a.get("region"),
                    "street": a.get("freeform"), "web": (r["websites"] or [None])[0],
                })
    print(key[-60:-40], len(groups), "row groups,", len(out), "US places", flush=True)
    return pa.Table.from_pylist(out) if out else None


if __name__ == "__main__":
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "work")
    out_dir.mkdir(parents=True, exist_ok=True)
    rel = latest_release()
    keys = re.findall(r"<Key>([^<]+parquet)</Key>", listing(f"release/{rel}/theme=places/"))
    print("release", rel, len(keys), "files", flush=True)
    with ProcessPoolExecutor(4) as ex:
        tables = [t for t in ex.map(one_file, keys) if t is not None]
    table = pa.concat_tables(tables, promote_options="permissive")
    pq.write_table(table, out_dir / "us_food.parquet", compression="zstd")
    (out_dir / "overture_release.txt").write_text(rel)
    print("total", table.num_rows)
