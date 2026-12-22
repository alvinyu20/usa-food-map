"""Turn Census + restaurant data into a predicted score for every part of the US.

Usage: python scripts/build_scores.py work/us_food.parquet
Then run test_scores.py, which adds its results to the maps that have write-ups.

The formula was fixed before it was compared with what food writers praise:
  community = size and local share of the ethnic group nearby (immigrants count double)
  supply    = number and local share of that cuisine's restaurants nearby
  score     = geometric mean of the two, scaled so the top area in the US is 100
A grouped category (Southeast Asian) pools everyone in it and all of its restaurants into one score.
Its parts are then counted in each area, so the map can say which cuisine is behind it.
Internet reputation is NOT in the score. It is used to test the score, and shown beside it.
"""
import json
import os
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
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
EVERYWHERE, SPREAD = 50000, 25000  # cells scoring 30+ before the scale is stretched, and after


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


def signal(size, share, floor, size_w=SIZE_W):
    """0-1. Log scales, so going from 100 to 1,000 matters as much as 1,000 to 10,000."""
    s = np.log1p(size / floor)
    r = np.log1p(share / np.nanmedian(share[size > floor]))
    return size_w * s / s.max() + (1 - size_w) * r / r[size > floor].max()


def plain(s):
    """Lowercase without accents, so name patterns only need one spelling."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d").replace("’", "'"))
    return "".join(c for c in s if not unicodedata.combining(c))


def matches(c, rest):
    """Restaurants of one cuisine, by Overture tag or by name. A tag starting with = must match exactly."""
    hit = np.zeros(len(rest), bool)
    for t in c["restaurant_tags"]:
        hit |= (rest.path.str.endswith(f"/{t[1:]}/") if t[0] == "=" else
                rest.path.str.contains(f"/{t}/", regex=False) | rest.alts.str.contains(f"|{t}|", regex=False)).to_numpy()
    if c["name_pattern"]:
        hit |= rest.plain.str.contains(c["name_pattern"], regex=True).to_numpy()
    if c.get("not"):  # names that look right but mean something else, such as Korean barbecue
        hit &= ~rest.plain.str.contains(c["not"], regex=True).to_numpy()
    if c.get("not_tags"):
        hit &= ~(rest.path + rest.alts).str.contains("|".join(c["not_tags"]), regex=True).to_numpy()
    return hit & ~rest.chain.to_numpy()


# National chains and supermarket counters are everywhere, so they say nothing about a place.
# They still count as places to eat, just not as a sign of any cuisine.
CHAINS = re.compile(r"^(?:" + "|".join(x.strip() for x in (ROOT / "chains.txt").read_text().splitlines()
                                       if x.strip() and x[0] != "#") + r")\b")


def columns(c, kind=None):
    return [g["column"] for g in c.get("community", []) if kind in (None, g["kind"])]


def load_restaurants(path):
    r = pd.read_parquet(path, columns=["name", "lat", "lon", "hierarchy", "alternates",
                                       "confidence", "status", "locality", "region", "street"])
    r = r[r.hierarchy.str.contains("/restaurant") | r.hierarchy.str.contains("cafe|coffee|bakery|sandwich|deli")]
    r = r[(r.confidence >= MIN_CONF) & (r.status != "permanently_closed") & r.name.notna()]
    r["key"] = r.name.str.lower().str.replace(r"[^\w]", "", regex=True).str[:12]
    # A big city's name with the wrong state (San Francisco, VA) is an address mistake, not a town
    here = r.groupby(["region", "locality"]).locality.transform("size")
    most = here.groupby(r.locality).transform("max")
    r["locality"] = r.locality.where(~((here < 15) & (most > 1000)))
    r["cell"] = [h3.latlng_to_cell(a, b, 9) for a, b in zip(r.lat, r.lon)]
    r = r.sort_values(["confidence", "lat", "lon", "name"], ascending=[False, True, True, True],
                      kind="stable").drop_duplicates(["key", "cell"])
    r["plain"] = [plain(x) for x in r.name]
    r["chain"] = r.plain.str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip().str.contains(CHAINS)
    r["path"], r["alts"] = "/" + r.hierarchy + "/", "|" + r.alternates.fillna("") + "|"
    r["block"] = [h3.cell_to_parent(x, 8) for x in r.cell]  # ~1 km blocks, for fast totals
    return r.drop(columns=["key", "cell", "status"])


def main():
    cfg = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    tracts = pd.read_parquet(ROOT / "data/census/tracts.parquet")
    tracts = tracts[~tracts.geoid.str.startswith("72")].reset_index(drop=True)
    rest = load_restaurants(sys.argv[1])
    print(len(tracts), "tracts;", len(rest), "restaurants after cleaning")
    global TRACTS, REST
    TRACTS, REST = tracts, rest  # shared with the worker processes
    jobs = []
    for c in cfg:
        parts = c.get("parts", [])
        for p in parts:
            p["hit"] = matches(p, rest)
        hit = matches(c, rest)
        # Styles (ramen, Sichuan) sit inside the category already. Groups (Lao, Pakistani) add to it
        for p in parts:
            hit |= p["hit"]
            c["community"] = c["community"] + p.get("community", [])
        if c.get("pool", True):
            jobs.append((c, hit, parts))
        else:  # unrelated cuisines under one heading: no shared map, only their own
            jobs.append((c, None, parts))
        for p in parts:
            if p.get("map"):
                jobs.append(({**p, "region": c["region"], "parent": c["id"]}, p["hit"], ()))
    with ProcessPoolExecutor(min(4, os.cpu_count()), mp_context=get_context("fork")) as pool:
        index = list(pool.map(run, jobs))
    keep = {x["id"] for x in index} | {"index", "states-10m", "counties-10m"}
    for f in (ROOT / "data/map").glob("*.json"):
        if f.stem not in keep:
            f.unlink()
    (ROOT / "data/map/index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))


def run(job):
    c, hit, parts = job
    return build(c, TRACTS, REST, hit, parts) if hit is not None else entry(c, [], parts) | {"pool": False}


def build(c, tracts, rest, hit, parts=()):
    mine = rest[hit].copy()
    for p in parts:
        mine[p["id"]] = p["hit"][hit]
    group, born = columns(c, "group"), columns(c, "born")
    # A cuisine with no birthplace count uses its group twice, so the scale stays the same
    weights = tracts[group].sum(axis=1), tracts[born or group].sum(axis=1)
    people = (weights[0] + weights[1]).to_numpy(float)
    print(c["name"], "restaurants:", len(mine), "| people:", int(weights[0].sum()), flush=True)

    # Candidate cells: anywhere within reach of a tract with some community, or a restaurant
    seeds = tracts[people > 0]
    cells = {h3.latlng_to_cell(a, b, RES) for a, b in
             zip(np.r_[seeds.lat, mine.lat], np.r_[seeds.lon, mine.lon])}
    cells = sorted({n for x in cells for n in h3.grid_disk(x, 2)})
    ll = np.array([h3.cell_to_latlng(x) for x in cells])
    at = xyz(ll[:, 0], ll[:, 1])

    T = nearby_sum(xyz(tracts.lat, tracts.lon),
                   np.c_[people, tracts.B01003_001E], at)
    S = nearby_sum(xyz(mine.lat, mine.lon), np.ones((len(mine), 1)), at)[:, 0]
    grouped = rest.groupby("block").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("lat", "size"))
    A = nearby_sum(xyz(grouped.lat, grouped.lon), grouped[["n"]], at)[:, 0]
    comm = signal(T[:, 0], T[:, 0] / np.maximum(T[:, 1], 5000), 100) if people.any() else np.zeros(len(at))
    supp = signal(S, S / np.maximum(A, 40), 1, c.get("size_weight", SIZE_W))
    raw = supp if c.get("supply_only") else np.sqrt(comm * supp)
    score = 100 * raw / raw.max()
    if (score >= 30).sum() > EVERYWHERE:
        # Italian or Mexican food is all over the country. Stretch the scale so the best areas still stand out
        floor = np.sort(score)[-SPREAD]
        score = np.where(score >= floor, 30 + 70 * (score - floor) / (100 - floor), 30 * score / floor)

    df = pd.DataFrame({"cell": cells, "lat": ll[:, 0], "lon": ll[:, 1], "score": score,
                       "community": 100 * comm / max(comm.max(), 1e-9), "supply": 100 * supp / supp.max(),
                       "allrest": A, "pop": T[:, 1]})
    hubs = find_hubs(df, c, mine, tracts, rest, parts)
    (ROOT / "work").mkdir(exist_ok=True)
    df.to_parquet(ROOT / f"work/{c['id']}_cells.parquet")
    out = export(c, df, hubs, parts)
    return entry(c, out, parts)


def entry(c, out, parts):
    """What the cuisine picker needs, so it never has to load every cuisine's full data."""
    return {"id": c["id"], "name": c["name"], "region": c["region"], "dishes": c.get("dishes", []),
            **({"parent": c["parent"]} if "parent" in c else {}),
            **({"parts": [{"id": p["id"], "name": p["name"], "short": p.get("short", p["name"]), "dishes": p["dishes"],
                           "map": p.get("map", False), **({"by": p["by"]} if "by" in p else {})}
                          for p in parts]} if parts else {}),
            "top": [f"{h['name']}, {h['state']}" for h in out[:3]], "areas": len(out)}


def group_shares(parts, core, local):
    """Average of each group's share of people and its share of the restaurants tied to one group."""
    groups = [p for p in parts if columns(p, "group")]
    people = np.array([local[columns(p, "group")].to_numpy().sum() +
                       local[columns(p, "born") or columns(p, "group")].to_numpy().sum() for p in groups], float)
    places = np.array([core[p["id"]].sum() for p in groups], float)
    halves = [x / x.sum() for x in (people, places) if x.sum()]
    return dict(zip([p["id"] for p in groups], np.mean(halves, axis=0))) if halves else {}


def makeup(parts, core, local, usual):
    """What each part of a category adds up to near one pin.

    Groups with a Census count get a share (see group_shares). Styles only get restaurants.
    "times" compares with the whole US: 2 means twice the usual share.
    """
    shares, rows = group_shares(parts, core, local), []
    for p in parts:
        n, g = int(core[p["id"]].sum()), columns(p, "group")
        row = {"id": p["id"], "restaurants": n}
        if g:
            row["residents"] = int(local[g].to_numpy().sum())
            row["share"] = round(float(shares.get(p["id"], 0)), 2)
        now = row["share"] if g else n / max(len(core), 1)
        row["times"] = round(float(now / usual[p["id"]]), 1) if usual[p["id"]] else 0
        if n or row.get("residents"):
            rows.append(row)
    return rows


STREET = re.compile(r"^\s*\d+[\w-]*\s+(?:[NSEW]\.?\s+|North |South |East |West )?(.+?)"
                    r"\s+(st|street|ave|avenue|blvd|boulevard|rd|road|dr|drive|pkwy|parkway|hwy|highway|"
                    r"way|ln|lane|expy|expressway|pike|tpke|plz|ct|cir|broadway)\b", re.I)
SHORT = {"street": "St", "avenue": "Ave", "boulevard": "Blvd", "road": "Rd", "drive": "Dr",
         "parkway": "Pkwy", "highway": "Hwy", "lane": "Ln", "expressway": "Expy"}


STATES = dict(zip("01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 "
                  "36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56".split(),
                  "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
                  "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()))


def street_name(text):
    m = STREET.match(text) if isinstance(text, str) else None
    if not m:
        return None
    kind = m[2].lower()
    words = [w.upper() if w.lower() in ("ne", "nw", "se", "sw") else w.capitalize() for w in m[1].split()]
    if len(words) > 1 and words[0].upper() in "NSEW":
        words = words[1:]
    if len(words) == 1 and words[0].upper() in ("N", "S", "E", "W"):
        return None  # "S Hwy 6" says nothing without its number
    return " ".join(words + [SHORT.get(kind, kind.capitalize())])


def find_hubs(df, c, mine, tracts, rest, parts=(), limit=160):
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
    group, born = columns(c, "group"), columns(c, "born")
    margins = [x[:-1] + "M" for x in group]
    usual = {**{p["id"]: mine[p["id"]].mean() for p in parts}, **group_shares(parts, mine, t)}
    hubs, pins = [], []
    for i in range(len(order)):
        if taken[i] or len(hubs) >= limit:
            continue
        taken[tree.query_ball_point(pts[i], HUB_GAP)] = True
        near = [j for j in mtree.query_ball_point(pts[i], REACH) if free[j]]
        if len(near) < 3:
            continue
        near = np.array(near)
        local = cKDTree(mx[near])
        gaps = local.sparse_distance_matrix(local, 6.0, output_type="coo_matrix")
        dense = np.bincount(gaps.row, np.exp(-0.5 * (gaps.data / 1.2) ** 2), len(near))
        # Favour streets where this cuisine stands out, not just busy dining districts
        around = np.array([bn[q].sum() for q in btree.query_ball_point(mx[near], 1.5)])
        peak = near[(dense / np.sqrt(np.maximum(around, 80))).argmax()]
        if pins and np.linalg.norm(np.array(pins) - mx[peak], axis=1).min() < 12:
            continue
        free[near] = False
        pins.append(mx[peak])
        core = mine.iloc[mtree.query_ball_point(mx[peak], 2.5)]
        # The state comes from the Census tract, because a few addresses carry the wrong one
        state = STATES[t.geoid[ttree.query(mx[peak])[1]][:2]]
        towns = core.locality[core.region.fillna("").str[-2:] == state].dropna().str.strip().str.title()
        towns = (towns if len(towns) else core.locality.dropna().str.strip().str.title()).value_counts()
        streets = core.street.map(street_name).dropna().value_counts()
        q, r = ttree.query_ball_point(mx[peak], 10), mtree.query_ball_point(mx[peak], 10)
        if not len(towns):
            continue
        name = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), towns.index[0])
        hubs.append({
            "name": name, "state": state, "lat": mine.lat[peak], "lon": mine.lon[peak],
            "score": order.score[i], "community": order.community[i], "supply": order.supply[i],
            "streets": [x for x, n in streets.items() if n >= 3][:2],
            "residents": int(t[group].iloc[q].to_numpy().sum()),
            "born": int(t[born].iloc[q].to_numpy().sum()) if born else None, "one_signal": bool(c.get("supply_only")),
            "moe": int(np.sqrt((t[margins].iloc[q].clip(lower=0).to_numpy() ** 2).sum())),
            **({"parts": makeup(parts, mine.iloc[r], t.iloc[q], usual)} if parts else {}),
            "population": int(t.B01003_001E.iloc[q].sum()), "restaurants": len(r),
            "all_restaurants": int(bn[btree.query_ball_point(mx[peak], 10)].sum())})
    return pd.DataFrame(hubs)


def confidence(h):
    """How much to trust the inputs. Says nothing about how tasty the food is."""
    if h.pop("one_signal"):
        return "high" if h["restaurants"] >= 40 else "medium" if h["restaurants"] >= 10 else "low"
    noise = h["moe"] / max(h["residents"], 1)
    gap = abs(h["community"] - h["supply"])
    if noise < 0.15 and h["restaurants"] >= 40 and gap < 15:
        return "high"
    if noise > 0.35 or h["restaurants"] < 10 or gap > 25:
        return "low"
    return "medium"


def export(c, df, hubs, parts=()):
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
    data = {"id": c["id"], "name": c["name"], "born_in": c.get("born_in"), "note": c.get("note"),
            "supply_only": c.get("supply_only"), "counted": bool(columns(c)),
            "census": src["dataset"], "restaurants": rel,
            "sources": rep["sources"], "collected": rep["collected"], "hubs": out, "cells": cells}
    folder = ROOT / "data/map"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{c['id']}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print("exported", len(out), "areas,", len(cells), "cells")
    return out


if __name__ == "__main__":
    main()
