"""Turn Census + restaurant data into a predicted score for every part of the US.

Usage: python scripts/build_scores.py work/us_food.parquet
Run it, then test_scores.py, then this again, so the page shows the latest test results.

The formula was fixed before it was compared with what food writers praise:
  community = size and local share of the ethnic group nearby (immigrants count double)
  supply    = number and local share of that cuisine's restaurants nearby
  score     = geometric mean of the two, scaled so the top area in the US is 100
Internet reputation is NOT in the score. It is used to test the score, and shown beside it.
"""
import json
import re
import sys
from pathlib import Path

import h3
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
EARTH = 6371.0
SIGMA = 5.0        # km: how fast "nearby" fades. About a 10-15 minute drive in a city
REACH = 15.0       # km: ignore anything further than this
HUB_GAP = 25.0     # km: minimum distance between two named hubs
MENTION_KM = 30.0  # km: how close a hub must be to count as the place a writer meant
SIZE_W = 0.7       # weight of size versus local share
MIN_CONF = 0.6     # Overture's "does this place exist" confidence
RES = 7


def xyz(lat, lon):
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return EARTH * np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]


def nearby_sum(points, weights, targets, chunk=4000):
    """Distance-weighted sums of each weight column around every target."""
    from scipy.sparse import csr_matrix
    tree, weights = cKDTree(points), np.asarray(weights, float)
    out = np.empty((len(targets), weights.shape[1]))
    for i in range(0, len(targets), chunk):
        part = targets[i:i + chunk]
        m = cKDTree(part).sparse_distance_matrix(tree, REACH, output_type="coo_matrix")
        k = csr_matrix((np.exp(-0.5 * (m.data / SIGMA) ** 2), (m.row, m.col)), shape=m.shape)
        out[i:i + chunk] = k @ weights
    return out


def signal(size, share, floor):
    """0-1. Log scales, so going from 100 to 1,000 matters as much as 1,000 to 10,000."""
    s = np.log1p(size / floor)
    r = np.log1p(share / np.nanmedian(share[size > floor]))
    return SIZE_W * s / s.max() + (1 - SIZE_W) * r / r[size > floor].max()


def load_restaurants(path):
    r = pd.read_parquet(path, columns=["name", "lat", "lon", "hierarchy", "alternates",
                                       "confidence", "status", "locality", "region", "street"])
    r = r[r.hierarchy.str.contains("/restaurant") | r.hierarchy.str.contains("cafe|coffee|bakery|sandwich|deli")]
    r = r[(r.confidence >= MIN_CONF) & (r.status != "permanently_closed") & r.name.notna()]
    r["key"] = r.name.str.lower().str.replace(r"[^\w]", "", regex=True).str[:12]
    r["cell"] = [h3.latlng_to_cell(a, b, 9) for a, b in zip(r.lat, r.lon)]
    r = r.sort_values(["confidence", "lat", "lon", "name"], ascending=[False, True, True, True],
                      kind="stable").drop_duplicates(["key", "cell"])
    r["block"] = [h3.cell_to_parent(x, 8) for x in r.cell]  # ~1 km blocks, for fast totals
    return r.drop(columns=["key", "cell", "status"])


def main():
    cfg = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    tracts = pd.read_csv(ROOT / "data/census/tracts.csv", dtype={"geoid": str})
    tracts = tracts[~tracts.geoid.str.startswith("72")].fillna(0)
    rest = load_restaurants(sys.argv[1])
    print(len(tracts), "tracts;", len(rest), "restaurants after cleaning")
    index = [build(c, tracts, rest) for c in cfg]
    (ROOT / "data/map/index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))


def build(c, tracts, rest):
    tag = rest.hierarchy.str.contains("|".join(c["restaurant_tags"])) | \
          rest.alternates.str.contains("|".join(c["restaurant_tags"]))
    named = rest.name.str.lower().str.contains(c["name_pattern"], regex=True)
    mine = rest[tag | named].copy()
    print(c["name"], "restaurants:", len(mine), f"({int((named & ~tag).sum())} found by name only)")
    people = sum(tracts[g["column"]] for g in c["community"]).to_numpy(float)

    # Candidate cells: anywhere within reach of a tract with some community, or a restaurant
    seeds = tracts[people > 0]
    cells = {h3.latlng_to_cell(a, b, RES) for a, b in
             zip(np.r_[seeds.lat, mine.lat], np.r_[seeds.lon, mine.lon])}
    cells = sorted({n for x in cells for n in h3.grid_disk(x, 2)})
    ll = np.array([h3.cell_to_latlng(x) for x in cells])
    at = xyz(ll[:, 0], ll[:, 1])

    first = c["community"][0]["column"]
    T = nearby_sum(xyz(tracts.lat, tracts.lon),
                   np.c_[people, tracts.B01003_001E, tracts[first]], at)
    S = nearby_sum(xyz(mine.lat, mine.lon), np.ones((len(mine), 1)), at)[:, 0]
    grouped = rest.groupby("block").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("lat", "size"))
    A = nearby_sum(xyz(grouped.lat, grouped.lon), grouped[["n"]], at)[:, 0]
    comm = signal(T[:, 0], T[:, 0] / np.maximum(T[:, 1], 5000), 100)
    supp = signal(S, S / np.maximum(A, 40), 1)
    raw = np.sqrt(comm * supp)
    score = 100 * raw / raw.max()

    df = pd.DataFrame({"cell": cells, "lat": ll[:, 0], "lon": ll[:, 1], "score": score,
                       "community": 100 * comm / comm.max(), "supply": 100 * supp / supp.max(),
                       "allrest": A, "pop": T[:, 1]})
    hubs = find_hubs(df, c, mine, tracts, rest)
    (ROOT / "work").mkdir(exist_ok=True)
    df.to_parquet(ROOT / f"work/{c['id']}_cells.parquet")
    out = export(c, df, hubs)
    # What the cuisine picker needs, so it never has to load every cuisine's full data
    return {"id": c["id"], "name": c["name"], "region": c["region"], "dishes": c.get("dishes", []),
            "top": [f"{h['name']}, {h['state']}" for h in out[:3]], "areas": len(out)}


STREET = re.compile(r"^\s*\d+[\w-]*\s+(?:[NSEW]\.?\s+|North |South |East |West )?(.+?)"
                    r"\s+(st|street|ave|avenue|blvd|boulevard|rd|road|dr|drive|pkwy|parkway|hwy|highway|"
                    r"way|ln|lane|expy|expressway|pike|tpke|plz|ct|cir|broadway)\b", re.I)
SHORT = {"street": "St", "avenue": "Ave", "boulevard": "Blvd", "road": "Rd", "drive": "Dr",
         "parkway": "Pkwy", "highway": "Hwy", "lane": "Ln", "expressway": "Expy"}


def street_name(text):
    m = STREET.match(text) if isinstance(text, str) else None
    if not m:
        return None
    kind = m[2].lower()
    words = [w.upper() if w.lower() in ("ne", "nw", "se", "sw") else w.capitalize() for w in m[1].split()]
    if len(words) > 1 and words[0].upper() in "NSEW":
        words = words[1:]
    return " ".join(words + [SHORT.get(kind, kind.capitalize())])


def find_hubs(df, c, mine, tracts, rest, limit=160):
    """Top areas, best first, at least HUB_GAP apart. Each is pinned on its densest food corridor."""
    order = df[df.score >= 25].sort_values(["score", "cell"], ascending=[False, True]).reset_index(drop=True)
    pts = xyz(order.lat, order.lon)
    tree, taken = cKDTree(pts), np.zeros(len(order), bool)
    mine = mine.reset_index(drop=True)
    mx = xyz(mine.lat, mine.lon)
    mtree, free = cKDTree(mx), np.ones(len(mine), bool)
    t = tracts.reset_index(drop=True)
    ttree = cKDTree(xyz(t.lat, t.lon))
    blocks = rest.groupby("block").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("lat", "size"))
    btree, bn = cKDTree(xyz(blocks.lat, blocks.lon)), blocks.n.to_numpy()
    first, second = (g["column"] for g in c["community"][:2])
    hubs, pins = [], []
    for i in range(len(order)):
        if taken[i] or len(hubs) >= limit:
            continue
        taken[tree.query_ball_point(pts[i], HUB_GAP)] = True
        near = [j for j in mtree.query_ball_point(pts[i], REACH) if free[j]]
        if len(near) < 3:
            continue
        near = np.array(near)
        gaps = np.linalg.norm(mx[near][:, None] - mx[near][None], axis=2)
        dense = np.exp(-0.5 * (gaps / 1.2) ** 2).sum(1)
        # Favour streets where this cuisine stands out, not just busy dining districts
        around = np.array([bn[q].sum() for q in btree.query_ball_point(mx[near], 1.5)])
        peak = near[(dense / np.sqrt(np.maximum(around, 80))).argmax()]
        if pins and np.linalg.norm(np.array(pins) - mx[peak], axis=1).min() < 12:
            continue
        free[near] = False
        pins.append(mx[peak])
        core = mine.iloc[mtree.query_ball_point(mx[peak], 2.5)]
        places = (core.locality.fillna("").str.strip().str.title() + "|" +
                  core.region.fillna("").str[-2:]).value_counts()
        places = places[~places.index.str.startswith("|")]
        streets = core.street.map(street_name).dropna().value_counts()
        q, r = ttree.query_ball_point(mx[peak], 10), mtree.query_ball_point(mx[peak], 10)
        name, state = (places.index[0] if len(places) else "|").split("|")
        hubs.append({
            "name": name, "state": state, "lat": mine.lat[peak], "lon": mine.lon[peak],
            "score": order.score[i], "community": order.community[i], "supply": order.supply[i],
            "streets": [x for x, n in streets.items() if n >= 3][:2],
            "residents": int(t[first].iloc[q].sum()), "born": int(t[second].iloc[q].sum()),
            "moe": int(np.sqrt((t[first[:-1] + "M"].iloc[q].clip(lower=0) ** 2).sum())),
            "population": int(t.B01003_001E.iloc[q].sum()), "restaurants": len(r),
            "all_restaurants": int(bn[btree.query_ball_point(mx[peak], 10)].sum())})
    return pd.DataFrame(hubs)


def confidence(h):
    """How much to trust the inputs. Says nothing about how tasty the food is."""
    noise = h["moe"] / max(h["residents"], 1)
    gap = abs(h["community"] - h["supply"])
    if noise < 0.15 and h["restaurants"] >= 40 and gap < 15:
        return "high"
    if noise > 0.35 or h["restaurants"] < 10 or gap > 25:
        return "low"
    return "medium"


def export(c, df, hubs):
    rep_file = ROOT / f"data/reputation/{c['id']}.json"
    rep = json.loads(rep_file.read_text()) if rep_file.exists() else \
        {"sources": [], "mentions": [], "collected": None}
    hx = xyz(hubs.lat, hubs.lon)
    praise = [set() for _ in range(len(hubs))]
    near_praise = np.zeros(len(hubs), bool)
    for m in rep["mentions"]:
        d = np.linalg.norm(hx - xyz([m["lat"]], [m["lon"]])[0], axis=1)
        close = np.flatnonzero(d <= MENTION_KM)
        if len(close):
            praise[close[d[close].argmin()]] |= set(m["sources"])
        near_praise |= d <= 60
    out, seen = [], {}
    for i, h in enumerate(hubs.to_dict("records")):
        slug = re.sub(r"[^a-z0-9]+", "-", f"{h['name']}-{h['state']}".lower()).strip("-")
        seen[slug] = seen.get(slug, 0) + 1
        h.update(id=slug if seen[slug] == 1 else f"{slug}-{seen[slug]}", rank=i + 1,
                 confidence=confidence(h), praise=sorted(praise[i]),
                 near_praise=bool(near_praise[i]), lat=round(h["lat"], 4), lon=round(h["lon"], 4),
                 **{k: round(h[k], 1) for k in ("score", "community", "supply")})
        out.append(h)
    shown = df[df.score >= 30]
    cells = {x[:-6]: round(s) for x, s in zip(shown.cell, shown.score)}  # trailing f's are padding
    src = json.loads((ROOT / "data/census/source.json").read_text())
    rel = Path(sys.argv[1]).with_name("overture_release.txt").read_text().strip()
    test_file = ROOT / "work/test.json"
    data = {"id": c["id"], "name": c["name"], "born_in": c["born_in"], "census": src["dataset"], "restaurants": rel,
            "sources": rep["sources"], "collected": rep["collected"], "hubs": out, "cells": cells}
    if test_file.exists():
        data["test"] = json.loads(test_file.read_text()).get(c["id"])
    folder = ROOT / "data/map"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{c['id']}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print("exported", len(out), "areas,", len(cells), "cells")
    return out


if __name__ == "__main__":
    main()
