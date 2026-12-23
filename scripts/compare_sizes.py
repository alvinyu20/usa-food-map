"""Which ranking is steadier and fairer: whole metro areas, or smaller areas of about 300,000 people?

Usage: python scripts/compare_sizes.py
Shakes every count by its own uncertainty 2,000 times (restaurant counts as Poisson, people by the Census margin of error)
and asks how often the same place stays first. A score moves with the square root of each half, and each half roughly
with the square root of its count, so this is an approximation of the full model, the same one for both rankings.
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
rng = np.random.default_rng(1)
rows, pops = [], {"metros": [], "hubs": []}
for x in json.loads((ROOT / "data/map/index.json").read_text()):
    d = json.loads((ROOT / f"data/map/{x['id']}.json").read_text())
    out = {"id": x["id"], "estimate": bool(d.get("estimate"))}
    for k in ("metros", "hubs"):
        a = d[k][:25]
        if len(a) < 3:
            break
        s = np.array([h["score"] for h in a], float)
        n = np.array([max(h.get("likely") or h["restaurants"], 1) for h in a], float)
        people = np.array([h["residents"] or 0 for h in a], float)
        moe = np.array([h.get("moe") or 0 for h in a], float) / 1.645
        alone = d.get("supply_only") or not d["counted"]
        shake = (rng.poisson(n, (2000, len(a))) / n).clip(.05) ** (.5 if alone else .25)
        if not alone:
            shake = shake * (rng.normal(people, moe, (2000, len(a))) / people.clip(1)).clip(.05) ** .25
        first = (s * shake).argmax(1)
        out[k] = (first == 0).mean()
        pops[k] += [h["population"] for h in d[k][:10]]
    else:
        rows.append(out)
for name, group in (("all maps", rows), ("solid maps", [r for r in rows if not r["estimate"]]), ("estimates", [r for r in rows if r["estimate"]])):
    print(f"{name:10} {len(group):4}  #1 stays #1: metro {np.mean([r['metros'] for r in group]):.0%}, smaller {np.mean([r['hubs'] for r in group]):.0%}")
for k, v in pops.items():
    print(k, "people in a top-10 area, 10th / 50th / 90th percentile:", *[f"{q:,.0f}" for q in np.percentile(v, [10, 50, 90])])
