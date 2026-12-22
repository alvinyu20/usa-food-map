"""Turn Census + restaurant data into a predicted score for every part of the US.

Usage: python scripts/build_scores.py work/us_food.parquet
Then run test_scores.py, which adds its results to the maps that have write-ups.

The formula was first fixed before it was compared with what food writers praise, and adjusted later (see README):
  community = size and local share of the ethnic group nearby (immigrants count double)
  supply    = number and local share of that cuisine's restaurants nearby
  score     = geometric mean of the two, then put on one scale for the whole site (see one_scale)
"Nearby" is measured twice, for a short drive and a longer one, and the two count equally.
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
HUB_GAP = 25.0     # km: usual distance between two named hubs
CENTER_GAP = 11.0  # km: but two separate centers can sit this close, like Seattle and Bellevue
MENTION_KM = 30.0  # km: how close a hub must be to count as the place a writer meant
WIDE = 2           # the longer drive: twice as far, so spread-out cities like Atlanta are seen whole
FULL_PLACES, FULL_PEOPLE = 150, 30000  # restaurants and residents around one area that earn a full mark
FULL_ALONE = 300   # restaurants for a full mark when there is no community count to back them up
FULL_HOME = 100    # American styles are on home ground, and only the places that name them get counted
ACROSS = .25       # how much someone living just across the border counts
GUESS = .85        # estimates can't score as high as cuisines we can count
SIZE_W = 0.7       # weight of size versus local share
MIN_CONF = 0.6     # Overture's "does this place exist" confidence
RES = 7
FEW = 60  # below this many named restaurants, lean on the wider cuisine's restaurants too
BORROWED = {True: 150, False: 40}  # how much they add up to: more if the cuisine's own people are counted
EVERYWHERE, SPREAD = 50000, 25000  # cells scoring 30+ before the scale is stretched, and after


def xyz(lat, lon):
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return EARTH * np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]


def nearby_sum(points, weights, targets, chunk=4000, wide=1):
    """Distance-weighted sums of each weight column around every target."""
    from scipy.sparse import csr_matrix
    tree, weights = cKDTree(points), np.asarray(weights, float)
    out = np.empty((len(targets), weights.shape[1]))
    for i in range(0, len(targets), chunk):
        part = targets[i:i + chunk]
        m = cKDTree(part).sparse_distance_matrix(tree, REACH * wide, output_type="coo_matrix")
        k = csr_matrix((np.exp(-0.5 * (m.data / (SIGMA * wide)) ** 2), (m.row, m.col)), shape=m.shape)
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
    for state, tags in c.get("also_in", {}).items():  # New Mexico's Mexican restaurants mostly cook New Mexican food
        there = (rest.region.fillna("").str[-2:] == state).to_numpy()
        for t in tags:
            hit |= there & (rest.path.str.contains(f"/{t}/", regex=False) | rest.alts.str.contains(f"|{t}|", regex=False)).to_numpy()
    if c["name_pattern"]:
        hit |= rest.plain.str.contains(c["name_pattern"], regex=True).to_numpy()
    if c.get("only_tags"):  # names that only count at the right kind of place, such as Golden Dragon at a Chinese restaurant
        hit &= (rest.path + rest.alts).str.contains("|".join(c["only_tags"]), regex=True).to_numpy()
    if c.get("not"):  # names that look right but mean something else, such as Korean barbecue
        hit &= ~rest.plain.str.contains(c["not"], regex=True).to_numpy()
    if c.get("not_tags"):
        hit &= ~(rest.path + rest.alts).str.contains("|".join(c["not_tags"]), regex=True).to_numpy()
    return hit & ~rest.chain.to_numpy()


# National chains and supermarket counters are everywhere, so they say nothing about a place.
# They still count as places to eat, just not as a sign of any cuisine.
CHAINS = re.compile(r"^(?:" + "|".join(x.strip() for x in (ROOT / "chains.txt").read_text().splitlines()
                                       if x.strip() and x[0] != "#") + r")\b")


def add_people(tracts, cfg):
    """A column for each regional cuisine the Census has no ethnic group for, from the languages people speak at home,
    their ancestry or where they were born (see fetch_languages.py). Those counts are for areas of about 100,000
    people, so inside each one they are shared out by where the wider community lives."""
    d = pd.read_parquet(ROOT / "data/census/languages.parquet")
    link = pd.read_parquet(ROOT / "data/census/puma.parquet").set_index("geoid").puma
    puma = tracts.geoid.map(link)
    # Connecticut renumbered its counties after the areas were drawn, but kept its tract numbers
    ct = {g[:2] + g[5:]: p for g, p in link.items() if g[:2] == "09"}
    puma = puma.fillna(tracts.geoid.map(lambda g: ct.get(g[:2] + g[5:])))
    new = {}
    for c in cfg:
        for p in c.get("parts", []):
            if not any(k in p for k in ("speaks", "ancestry", "mix")):
                continue
            pick = sum((((d.kind == k) & d.name.isin(p[f])) for f, k in (("speaks", "LANP"), ("ancestry", "ANC1P"), ("mix", "MIX")) if f in p), np.zeros(len(d), bool)).astype(bool)
            missing = {x for f in ("speaks", "ancestry", "mix") for x in p.get(f, [])} - set(d.name[pick].astype(str))
            if missing:
                raise SystemExit(f"{p['id']}: not in the survey: {missing}")
            wider = [x for q in (c, *c["parts"]) for x in columns(q, "group")]
            base = tracts[list(dict.fromkeys(wider))].sum(axis=1) + .02 * tracts.B01003_001E + .01
            new[f"L_{p['id']}"] = puma.map(d[pick].groupby("puma").people.sum()).fillna(0) * base / base.groupby(puma).transform("sum")
    return pd.concat([tracts, pd.DataFrame(new).fillna(0).astype("float32")], axis=1)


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
    # Lebanon Pizza in Lebanon, PA is not Lebanese, so a town's own name doesn't count
    r["plain"] = [n.replace(t, " ") if t and len(t) > 3 and t in n else n for n, t in zip(r.plain, r.locality.fillna("").map(plain))]
    r["path"], r["alts"] = "/" + r.hierarchy + "/", "|" + r.alternates.fillna("") + "|"
    r["block"] = [h3.cell_to_parent(x, 8) for x in r.cell]  # ~1 km blocks, for fast totals
    return r.drop(columns=["key", "cell", "status"])


def main():
    cfg = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    tracts = pd.read_parquet(ROOT / "data/census/tracts.parquet")
    tracts = tracts[~tracts.geoid.str.startswith("72")].reset_index(drop=True)
    rest = load_restaurants(sys.argv[1])
    print(len(tracts), "tracts;", len(rest), "restaurants after cleaning")
    tracts = add_people(tracts, cfg)
    global TRACTS, REST
    TRACTS, REST = tracts, rest  # shared with the worker processes
    jobs = []
    for c in cfg:
        parts = c.get("parts", [])
        for p in parts:
            p["hit"] = matches({**p, "also_in": {}}, rest)
        hit, own = matches(c, rest), c["community"]
        # Styles (ramen, Sichuan) sit inside the category already. Groups (Lao, Pakistani) add to it
        for p in parts:
            if not p.get("apart"):  # so common that it would swamp the category's own map
                hit |= p["hit"]
            if not c.get("supply_only"):
                c["community"] = c["community"] + p.get("community", [])
        # American food is styles, not peoples, so its map compares restaurants only
        jobs.append((c, hit, [{**p, "community": []} for p in parts] if c.get("supply_only") else parts))
        for p in parts:
            if "also_in" in p:  # only on its own map, so it doesn't swamp the category's
                p = {**p, "hit": matches(p, rest)}
            jobs.append((alone(p, c, own), p["hit"] | hit if p["hit"].sum() < FEW else p["hit"], ()))
    with ProcessPoolExecutor(min(4, os.cpu_count()), mp_context=get_context("fork")) as pool:
        index = list(pool.map(run, jobs))
    one_scale(cfg, index)
    keep = {x["id"] for x in index} | {"index", "states-10m", "counties-10m"}
    for f in (ROOT / "data/map").glob("*.json"):
        if f.stem not in keep:
            f.unlink()
    (ROOT / "data/map/index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))


def one_scale(cfg, index):
    """Put every map on one scale, so a 60 means the same for every cuisine.

    Up to here the best US area for each cuisine is 100, even if it has three restaurants. Now that top area gets
    the mark its scene has earned: how many restaurants and how many people from that culture are around it. A full
    mark takes about 150 restaurants and 30,000 people. The rest of the map shrinks in step. A category of different
    cuisines can't beat the best cuisine in it."""
    folder, maps = ROOT / "data/map", {}
    for x in index:
        maps[x["id"]] = json.loads((folder / f"{x['id']}.json").read_text())
    part_of = {p["id"]: c["id"] for c in cfg for p in c.get("parts", [])}
    mark = lambda n, floor, full: min(1, np.log1p(n / floor) / np.log1p(full / floor))
    top = {}
    for x in index:
        d, best = maps[x["id"]], 0
        for h in d["hubs"][:5]:
            places = h["named"] + (h["restaurants"] - h["named"]) * d["borrowed"] if "named" in h else h["restaurants"]
            if d["counted"] and not d["supply_only"]:
                # Few restaurants put a small cuisine in their name, so an estimate leans more on the people
                lean = 2 / 3 if d["estimate"] and not x.get("wider") else 1 / 2
                depth = mark(places, 1, FULL_PLACES) ** (1 - lean) * mark(h["residents"], 100, FULL_PEOPLE) ** lean
            else:
                depth = mark(places, 1, FULL_HOME if part_of.get(x["id"]) == "american" else FULL_ALONE)
            best = max(best, depth * h["score"] / d["hubs"][0]["score"])
        top[x["id"]] = best * (GUESS if d["estimate"] else 1)
    for c in cfg:
        if c.get("group"):
            top[c["id"]] = max(top[p["id"]] for p in c["parts"])
    for x in index:
        d, k = maps[x["id"]], top[x["id"]]
        for h in d["hubs"]:
            h["score"] = round(h["score"] * k, 1)
        d["cells"] = {a: max(1, round(v * k)) for a, v in d["cells"].items()}
        d["peak"] = x["score"] = round(100 * k)
        d.pop("borrowed", None)
        (folder / f"{x['id']}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))


def alone(p, c, own):
    """One cuisine out of a category, ready for a map of its own: who cooks it, and how much its name can be trusted."""
    p = {**p, "region": c["region"], "parent": c["id"]}
    if p.get("supply_only"):
        pass
    elif f"L_{p['id']}" in TRACTS:
        p["community"] = [{"column": f"L_{p['id']}", "kind": "group"}]
    elif not p.get("community") and c.get("supply_only"):
        p["supply_only"] = c["supply_only"]
    elif not p.get("community"):
        near = next((q for q in c["parts"] if q["id"] == p.get("people_of")), None)
        p["community"], p["born_in"] = (near["community"], near.get("born_in")) if near else (own, c.get("born_in"))
        p["who"] = f"{(near or c)['name']} residents"
        p["wider"] = (near or c)["name"]
    if p["hit"].sum() < FEW:
        n = int(p["hit"].sum())
        some = f"Only {n} US restaurant{'' if n == 1 else 's'} say{'s' if n == 1 else ''}" if n else "No US restaurant we found says"
        people = "" if p.get("supply_only") else f"where {p.get('who') or p['name'] + ' people'} live and "
        p["estimate"] = f"{some} {re.sub(r' [(].*', '', p['name'])} in the name, so this is an estimate. It leans on {people}where {c['name'][0].lower() + c['name'][1:] if c['name'].startswith('Other') else c['name']} restaurants are."
    return p


def run(job):
    c, hit, parts = job
    return build(c, TRACTS, REST, hit, parts)


def build(c, tracts, rest, hit, parts=()):
    mine = rest[hit].copy()
    mine["named"] = c["hit"][hit] if "estimate" in c else True
    share = min(1.0, BORROWED[not c.get("wider")] / max((~mine.named).sum(), 1)) if "estimate" in c else 1.0
    mine["w"] = np.where(mine.named, 1.0, share)
    if "estimate" in c:
        c["borrowed"] = share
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

    tx, folk = xyz(tracts.lat, tracts.lon), np.c_[people, tracts.B01003_001E]
    # The Census stops at the border. Neighbors just across it count too, at a discount
    if any(g["column"].startswith("B03001_004") for g in c.get("community", [])):
        over = np.array(json.loads((ROOT / "data/across-the-border.json").read_text())["mexico"], float)
        tx, folk = np.r_[tx, xyz(over[:, 0], over[:, 1])], np.r_[folk, np.c_[2 * over[:, 2], over[:, 2]] * ACROSS]
    T = nearby_sum(tx, folk, at)
    S = nearby_sum(xyz(mine.lat, mine.lon), mine[["w"]], at)[:, 0]
    grouped = rest.groupby("block").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("lat", "size"))
    A = nearby_sum(xyz(grouped.lat, grouped.lon), grouped[["n"]], at)[:, 0]
    comm = signal(T[:, 0], T[:, 0] / np.maximum(T[:, 1], 5000), 100) if people.any() else np.zeros(len(at))
    supp = signal(S, S / np.maximum(A, 40), .3 if "estimate" in c else 1, c.get("size_weight", SIZE_W))
    raw = supp if c.get("supply_only") else np.sqrt(comm * supp)
    # The same again for a longer drive. It changes slowly from place to place, so bigger cells are enough
    big = [h3.cell_to_parent(x, RES - 1) for x in cells]
    keys = sorted(set(big))
    bat = xyz(*np.array([h3.cell_to_latlng(x) for x in keys]).T)
    bT, bA = nearby_sum(tx, folk, bat, wide=WIDE), nearby_sum(xyz(grouped.lat, grouped.lon), grouped[["n"]], bat, wide=WIDE)[:, 0]
    bS = nearby_sum(xyz(mine.lat, mine.lon), mine[["w"]], bat, wide=WIDE)[:, 0]
    k = WIDE ** 2
    bcomm = signal(bT[:, 0], bT[:, 0] / np.maximum(bT[:, 1], 5000 * k), 100 * k) if people.any() else np.zeros(len(bat))
    bsupp = signal(bS, bS / np.maximum(bA, 40 * k), .6 if "estimate" in c else 2, c.get("size_weight", SIZE_W))
    far = dict(zip(keys, bsupp if c.get("supply_only") else np.sqrt(bcomm * bsupp)))
    raw = raw / raw.max() + np.array([far[x] for x in big]) / max(far.values())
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
                           "map": True}
                          for p in parts]} if parts else {}),
            "top": [f"{h['name']}, {h['state']}" for h in out[:3]], "spot": out[0]["id"] if out else None, "in": out[0].get("in") if out else None, "areas": len(out),
            **({"est": True} if "estimate" in c else {}), **({"wider": c["wider"]} if "wider" in c else {}), **({"group": True} if c.get("group") else {})}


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
        if p.get("apart"):
            continue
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


METRO = pd.read_csv(ROOT / "data/census/metros.csv", dtype=str).drop_duplicates("county").set_index("county").name
CALLED = {"Washington": "Washington, DC", "Dallas": "Dallas-Fort Worth", "Minneapolis": "Minneapolis-St. Paul"}
OWN_NAME = {"San Francisco": "San Francisco Bay Area", "Riverside": "Inland Empire", "Virginia Beach": "Hampton Roads"}
BOROUGHS = {"36005", "36047", "36061", "36081", "36085"}


def greater(name, county):
    """The bigger place a town is part of, in the words people use: Greater San Diego for Chula Vista."""
    same = lambda a, b: plain(a).replace(".", "").replace("saint ", "st ") == plain(b).replace(".", "").replace("saint ", "st ")
    if county in BOROUGHS:
        return None if same(name, "New York") else "New York City"
    metro = METRO.get(county)
    if not isinstance(metro, str) or same(name, metro):
        return None
    return OWN_NAME.get(metro) or f"Greater {CALLED.get(metro, metro)}"


def find_hubs(df, c, mine, tracts, rest, parts=(), limit=160):
    """Top areas, best first. Each is pinned on its densest food corridor.

    First come the centers: places that score higher on the short drive than everything around them. Then anywhere
    else that scores well and is at least HUB_GAP from a center."""
    order = df[df.score >= 25].sort_values(["score", "cell"], ascending=[False, True]).reset_index(drop=True)
    pts = xyz(order.lat, order.lon)
    tree, taken = cKDTree(pts), np.zeros(len(order), bool)
    short = (order.supply if c.get("supply_only") else np.sqrt(order.community * order.supply)).to_numpy()
    center = np.array([short[i] >= short[q].max() for i, q in enumerate(tree.query_ball_point(pts, CENTER_GAP / 2 + 2))]) if len(order) else np.zeros(0, bool)
    mine = mine.reset_index(drop=True)
    mx = xyz(mine.lat, mine.lon)
    mtree, free = cKDTree(mx), np.ones(len(mine), bool)
    t = tracts.reset_index(drop=True)
    ttree = cKDTree(xyz(t.lat, t.lon))
    blocks = rest.groupby("block").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("lat", "size"))
    btree, bn = cKDTree(xyz(blocks.lat, blocks.lon)), blocks.n.to_numpy()
    group, born = columns(c, "group"), columns(c, "born")
    margins = [x[:-1] + "M" for x in group if x[:2] != "L_"]
    usual = {**{p["id"]: mine[p["id"]].mean() for p in parts}, **group_shares(parts, mine, t)}
    hubs, pins = [], []
    spots = []
    for i in [*np.flatnonzero(center), *np.flatnonzero(~center)]:
        gap = CENTER_GAP if center[i] else HUB_GAP
        if taken[i] or (spots and np.linalg.norm(np.array(spots) - pts[i], axis=1).min() < gap):
            continue
        few = 3 if len(mine) > 100 else 1
        near = [j for j in mtree.query_ball_point(pts[i], CENTER_GAP / 2 + 2 if center[i] else REACH) if free[j]]
        if len(near) < few:
            near = [j for j in mtree.query_ball_point(pts[i], REACH) if free[j]]
        if len(near) < few:
            continue
        near = np.array(near)
        local = cKDTree(mx[near])
        gaps = local.sparse_distance_matrix(local, 6.0, output_type="coo_matrix")
        dense = np.bincount(gaps.row, np.exp(-0.5 * (gaps.data / 1.2) ** 2) * mine.w.to_numpy()[near][gaps.col], len(near))
        # Favour streets where this cuisine stands out, not just busy dining districts
        around = np.array([bn[q].sum() for q in btree.query_ball_point(mx[near], 1.5)])
        peak = near[(dense / np.sqrt(np.maximum(around, 80))).argmax()]
        if pins and np.linalg.norm(np.array(pins) - mx[peak], axis=1).min() < CENTER_GAP - 2:
            continue
        spots.append(pts[i])
        free[near] = False
        pins.append(mx[peak])
        core = mine.iloc[mtree.query_ball_point(mx[peak], 2.5)]
        # The state comes from the Census tract, because a few addresses carry the wrong one
        state = STATES[t.geoid[ttree.query(mx[peak])[1]][:2]]
        towns = core.locality[core.region.fillna("").str[-2:] == state].dropna().str.strip().str.title()
        towns = towns[[all(x < "\u0250" for x in v) for v in towns]]  # Latin letters only
        towns = (towns if len(towns) else core.locality.dropna().str.strip().str.title()).value_counts()
        streets = core.street.map(street_name).dropna().value_counts()
        q, r = ttree.query_ball_point(mx[peak], 10), mtree.query_ball_point(mx[peak], 10)
        # An estimate needs something real nearby: its own people, or a restaurant that names it
        if "estimate" in c and not mine.named.iloc[r].any() and (c.get("wider") or not group or t[group].iloc[q].to_numpy().sum() < 100):
            continue
        if not len(towns):
            continue
        name = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), towns.index[0])
        county = t.geoid[ttree.query(mx[peak])[1]][:5]
        hubs.append({
            "name": name, "state": state, "in": greater(name, county), "lat": mine.lat[peak], "lon": mine.lon[peak],
            "score": order.score[tree.query_ball_point(pts[i], CENTER_GAP / 2)].max(), "community": order.community[i], "supply": order.supply[i],
            "streets": [x for x, n in streets.items() if n >= 3][:2], "named": int(mine.named.iloc[r].sum()) if "estimate" in c else None,
            "residents": int(t[group].iloc[q].to_numpy().sum()),
            "born": int(t[born].iloc[q].to_numpy().sum()) if born else None, "one_signal": bool(c.get("supply_only")),
            "moe": int(np.sqrt((t[margins].iloc[q].clip(lower=0).to_numpy() ** 2).sum())),
            **({"parts": makeup(parts, mine.iloc[r], t.iloc[q], usual)} if parts else {}),
            "population": int(t.B01003_001E.iloc[q].sum()), "restaurants": len(r),
            "all_restaurants": int(bn[btree.query_ball_point(mx[peak], 10)].sum())})
    return pd.DataFrame(hubs).sort_values("score", ascending=False, kind="stable").head(limit).reset_index(drop=True)


def confidence(h):
    """How much to trust the inputs. Says nothing about how tasty the food is."""
    if h["named"] is not None and h["named"] == h["named"]:  # mostly a guess, unless there is a counted community right there
        h.pop("one_signal")
        return "medium" if h["residents"] >= 1000 and h["named"] else "low"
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
    for i, h in enumerate(hubs.astype({"named": object}).to_dict("records")):
        slug = re.sub(r"[^a-z0-9]+", "-", f"{h['name']}-{h['state']}".lower()).strip("-")
        seen[slug] = seen.get(slug, 0) + 1
        h.update(id=slug if seen[slug] == 1 else f"{slug}-{seen[slug]}", rank=i + 1,
                 confidence=confidence(h), praise=sorted(praise[i]),
                 near_praise=bool(near_praise[i]), lat=round(h["lat"], 4), lon=round(h["lon"], 4),
                 **{k: round(h[k], 1) for k in ("score", "community", "supply")})
        if "estimate" not in c:
            h.pop("named")
        if not isinstance(h["in"], str):
            h.pop("in")
        out.append(h)
    shown = df[df.score >= 30]
    cells = {x[:-6]: round(s) for x, s in zip(shown.cell, shown.score)}  # trailing f's are padding
    src = json.loads((ROOT / "data/census/source.json").read_text())
    rel = Path(sys.argv[1]).with_name("overture_release.txt").read_text().strip()
    data = {"id": c["id"], "name": c["name"], "born_in": c.get("born_in"), "note": c.get("note"),
            "supply_only": c.get("supply_only"), "counted": bool(columns(c)), "who": c.get("who"), "estimate": c.get("estimate"), **({"borrowed": c["borrowed"]} if "borrowed" in c else {}),
            "census": src["dataset"], "restaurants": rel,
            "sources": rep["sources"], "collected": rep["collected"], "hubs": out, "cells": cells}
    folder = ROOT / "data/map"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{c['id']}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print("exported", len(out), "areas,", len(cells), "cells")
    return out


if __name__ == "__main__":
    main()
