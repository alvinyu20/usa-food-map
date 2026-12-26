"""Turn Census + restaurant data into a predicted score for every part of the US.

Usage: python scripts/build_scores.py      (after matches.py. update.py runs both, and everything that comes after)
Only maps whose restaurants, people, rules or formula changed are rebuilt.

The formula was first fixed before it was compared with what food writers praise, and adjusted later (see README):
  community = size and local share of the ethnic group nearby (immigrants count double)
  supply    = number and local share of that cuisine's restaurants nearby
  score     = geometric mean of the two, then put on one scale for the whole site (see one_scale)
"Nearby" is not a fixed distance, which would favor dense cities. Each area grows until it holds 300,000 residents, so it
is a few neighborhoods in Brooklyn and most of the metro area in Kansas City. Whole metro areas get a score of their own.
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
CROWD = 300000     # every area reaches out until it holds this many residents, so spread-out places aren't at a disadvantage
CLOSE, FAR = 1.6, 19.0  # km: but its size stays between these (the spread of a bell curve, so about 1.4 to 17 miles across)
HUB_GAP = 25.0     # km: usual distance between two named hubs, and never less than two areas' spread
CENTER_GAP = 11.0  # km: but two separate centers can sit this close, like Seattle and Bellevue
MENTION_KM = 30.0  # km: how close a hub must be to count as the place a writer meant
FULL_PLACES, FULL_PEOPLE = 100, 20000  # restaurants and residents around one area that earn a full mark
FULL_ALONE = 200   # restaurants for a full mark when there is no community count to back them up
HOME = .9          # nowhere in the world does American food better, so its best areas start here, on 90
METRO_W = .6       # for a whole metro area, size counts a little less than it does nearby
ACROSS = .25       # how much someone living just across the border counts
ROOTS = .2         # how much being the birthplace of an American style adds, fading out over about 60 miles
LIKELY = .6        # a restaurant only filed under the wider cuisine counts this much, times the share of locals from this one
NAME_ONLY = .7     # a regional style known only by the restaurant's name. Where such places are also filed under a cuisine, it agrees about 68% of the time
GUESS = .9         # estimates can't score as high as cuisines we can count
SIZE_W = 0.7       # weight of size versus local share
MIN_CONF = 0.6     # Overture's "does this place exist" confidence
RES = 7
SOME = 400  # up to this many, a cuisine also gets a share of the restaurants filed under its wider category
FEW = 60  # below this many named restaurants, lean on the wider cuisine's restaurants too
BORROWED = {True: 150, False: 40}  # how much they add up to: more if the cuisine's own people are counted
# Menus overlap between neighbors, so within each of these families a menu only counts for its closest match. Otherwise a category is a family
FAMILY = {k: name for name, ks in {
    "middle east": "middle-eastern lebanese syrian palestinian jordanian iraqi yemeni gulf-and-saudi kurdish israeli persian turkish armenian azerbaijani moroccan egyptian algerian-and-tunisian",
    "east europe": "eastern-european polish ukrainian russian hungarian czech-and-slovak romanian-and-moldovan bulgarian-and-macedonian bosnian serbian-and-croatian albanian-and-kosovar lithuanian-and-latvian georgian",
    "north europe": "german british irish scandinavian-and-finnish austrian-and-swiss dutch-and-belgian", "horn of africa": "ethiopian eritrean",
    "africa": "somali sudanese kenyan-and-east-african nigerian ghanaian senegalese-and-gambian ivorian-guinean-and-malian liberian-and-sierra-leonean cameroonian congolese cape-verdean south-african"}.items() for k in ks.split()}
EVERYWHERE, SPREAD = 50000, 25000  # cells scoring 30+ before the scale is stretched, and after


def xyz(lat, lon):
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return EARTH * np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]


def nearby_sum(points, weights, targets, spread, chunk=3000):
    """Distance-weighted sums of each weight column around every target. "spread" is how far each target reaches, in km."""
    from scipy.sparse import csr_matrix
    tree, weights = cKDTree(points), np.asarray(weights, float)
    out, order = np.empty((len(targets), weights.shape[1])), np.argsort(spread, kind="stable")
    for i in range(0, len(targets), chunk):
        now = order[i:i + chunk]
        m = cKDTree(targets[now]).sparse_distance_matrix(tree, 2.6 * spread[now].max(), output_type="coo_matrix")
        k = csr_matrix((np.exp(-0.5 * (m.data / spread[now][m.row]) ** 2), (m.row, m.col)), shape=m.shape)
        out[now] = k @ weights
    return out


def reach_of(tracts, rest):
    """How far each part of the US has to reach to take in CROWD residents, for every hexagon near people or food."""
    seeds = {h3.latlng_to_cell(a, b, RES - 1) for a, b in zip(np.r_[tracts.lat, rest.lat], np.r_[tracts.lon, rest.lon])}
    cells = sorted({n for x in seeds for n in h3.grid_disk(x, 2)})
    at = xyz(*np.array([h3.cell_to_latlng(x) for x in cells]).T)
    steps = np.geomspace(CLOSE, FAR, 10)
    held = np.array([nearby_sum(xyz(tracts.lat, tracts.lon), tracts[["B01003_001E"]], at, np.full(len(at), x))[:, 0] for x in steps]).T
    size = np.array([np.interp(CROWD, np.maximum.accumulate(v) + np.arange(10) * 1e-6, np.log(steps)) for v in held])
    size = dict(zip(cells, size))
    # Average with the neighbors, so the size changes smoothly from one place to the next
    size = np.array([np.mean([size[n] for n in h3.grid_disk(x, 1) if n in size]) for x in cells])
    tree = cKDTree(at)

    def reach(points):
        d, i = tree.query(points, k=6)
        w = 1 / (d + .5) ** 2
        return np.exp((size[i] * w).sum(axis=1) / w.sum(axis=1))
    return reach


def signal(size, share, floor, size_w=SIZE_W):
    """0-1. Log scales, so going from 100 to 1,000 matters as much as 1,000 to 10,000."""
    s, some = np.log1p(size / floor), size > floor
    if not some.any():  # a cuisine this rare has no place above the floor
        some = size >= size.max()
    r = np.log1p(share / max(np.nanmedian(share[some]), 1e-9))
    return size_w * s / max(s.max(), 1e-9) + (1 - size_w) * r / max(r[some].max(), 1e-9)


def plain(s):
    """Lowercase without accents, so name patterns only need one spelling."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d").replace("’", "'"))
    return "".join(c for c in s if not unicodedata.combining(c))


def add_labels(rest, cfg):
    """What each restaurant cooks, from more than its name: cuisine labels in open map data (fetch_labels.py) and signature
    dishes on its own website (read_menus.py). Gives each restaurant a string such as |bosnian|."""
    found, cooks = [set() for _ in range(len(rest))], [set() for _ in range(len(rest))]
    tree, names = cKDTree(xyz(rest.lat, rest.lon)), [re.sub(r"[^a-z0-9]", "", x) for x in rest.plain]
    def pair(d, km):
        """The same restaurant in our data: close by, and with much the same name."""
        for k, near in enumerate(tree.query_ball_point(xyz(d.lat, d.lon), km)):
            mine = re.sub(r"[^a-z0-9]", "", plain(d.name.iloc[k]))
            same = [i for i in near if names[i] and mine and (names[i] == mine or names[i][:9] == mine[:9] or min(len(mine), len(names[i])) > 5 and (mine in names[i] or names[i] in mine))]
            if same:
                yield k, same
    top = {p["id"]: FAMILY.get(p["id"], c["id"]) for c in cfg for p in [c, *c.get("parts", [])]}
    merged = {"kazakh-and-kyrgyz": "uzbek"}
    if (f := ROOT / "data/labels/places.parquet").exists():
        d = pd.read_parquet(f)
        for k, same in pair(d, .15):
            for i in same:
                found[i] |= {merged.get(x, x) for x in d.ids.iloc[k].split("|")} & set(top)
    if (f := ROOT / "data/labels/menus.parquet").exists():
        d = pd.read_parquet(f)
        for k, same in pair(d, .08):
            best = {}
            for i, (head, body, dishes) in json.loads(d.got.iloc[k]).items():
                i = merged.get(i, i)
                if dishes and i in top:  # one signature dish proves little alone, but it backs up a name
                    for x in same:
                        cooks[x].add(i)
                # Calling itself Bosnian in its title and cooking one Bosnian dish, or less talk and more dishes
                if i in top and (head and dishes >= 1 or body >= 2 and dishes >= 2 or body and dishes >= 3 or dishes >= 5):
                    best.setdefault(top[i], []).append((4 * bool(head) + min(body, 4) + dishes, i))
            for kin in best.values():  # menus overlap between neighbors, so only the clearest match in a category counts
                most = max(kin)[0]
                for i in same:
                    found[i] |= {x for n, x in kin if n >= .8 * most}
    rest["labels"] = ["|" + "|".join(sorted(x)) + "|" if x else "" for x in found]
    rest["cooks"] = ["|" + "|".join(sorted(x)) + "|" if x else "" for x in cooks]
    print(sum(map(bool, found)), "restaurants with a label or a menu match")
    return rest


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
    for p in (p for c in cfg for p in c.get("parts", []) if {"states", "speaks"} & set(p.get("crowd", {}))):
        x = p["crowd"]
        pick = (d.kind == "POBP") & d.name.isin(x.get("states", [])) | (d.kind == "LANP") & d.name.isin(x.get("speaks", []))
        if missing := {*x.get("states", []), *x.get("speaks", [])} - set(d.name[pick].astype(str)):
            raise SystemExit(f"{p['id']}: not in the survey: {missing}")
        base = tracts.B01003_001E + .01
        new[f"C_{p['id']}"] = puma.map(d[pick].groupby("puma").people.sum()).fillna(0) * base / base.groupby(puma).transform("sum")
    return pd.concat([tracts, pd.DataFrame(new).fillna(0).astype("float32")], axis=1)


def crowd(c, by, tracts):
    """Who to count for the Community rating on a map that is scored on restaurants alone. Only for show: the score ignores it.
    "like" counts the people of other cuisines, "states" everyone born there, "speaks" a language. Returns their weight and their number in each tract."""
    if "like" not in c["crowd"]:
        return (n := tracts[f"C_{c['id']}"].to_numpy(float)), n
    weight, number = 0, 0
    for p in (by[i] for i in c["crowd"]["like"]):
        if "crowd" in p:
            w, n = crowd(p, by, tracts)
        else:
            cols = p.get("community") or [{"column": f"L_{p['id']}", "kind": "group"}]
            n = tracts[columns({"community": cols}, "group") or columns({"community": cols})].sum(axis=1).to_numpy(float)
            w = n + tracts[columns({"community": cols}, "born") or columns({"community": cols}, "group")].sum(axis=1).to_numpy(float)
        weight, number = weight + (w / w.sum() if c["crowd"].get("even") else w), number + n  # even: a small community such as Cajuns counts as much as a big one
    return weight, number


def columns(c, kind=None):
    return [g["column"] for g in c.get("community", []) if kind in (None, g["kind"])]


COLUMNS = ["name", "lat", "lon", "hierarchy", "alternates", "confidence", "locality", "region", "street"]
EATING = "/restaurant|cafe|coffee|bakery|sandwich|deli"  # places to eat, by their path in Overture's list of kinds
SOURCE, RELEASE = ROOT / "data/source/restaurants.parquet", ROOT / "data/source/release.txt"


MAPS = ROOT / "work/maps"  # each map before one_scale, with what it was made from. Can be deleted any time, then every map is rebuilt


def load_source(path):
    d = pd.read_parquet(path)
    return d.assign(lat=d.lat / 1e7, lon=d.lon / 1e7)


def load_restaurants(path=SOURCE):
    """Every place to eat, once. "row" is its line in data/source, which is how data/matches.parquet points to it."""
    r = load_source(path)
    r["row"] = np.arange(len(r), dtype="int32")
    r["key"] = r.name.str.lower().str.replace(r"[^\w]", "", regex=True).str[:12]
    # A big city's name with the wrong state (San Francisco, VA) is an address mistake, not a town
    here = r.groupby(["region", "locality"]).locality.transform("size")
    most = here.groupby(r.locality).transform("max")
    r["locality"] = r.locality.where(~((here < 15) & (most > 1000)))
    r["cell"] = [h3.latlng_to_cell(a, b, 9) for a, b in zip(r.lat, r.lon)]
    r = r.sort_values(["confidence", "lat", "lon", "name"], ascending=[False, True, True, True],
                      kind="stable").drop_duplicates(["key", "cell"])
    r = r[~(r.duplicated(["key", "street", "region"]) & r.street.notna())]  # the same place listed twice
    r["plain"] = [plain(x) for x in r.name]
    r["chain"] = r.plain.str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip().str.contains(CHAINS)
    # Lebanon Pizza in Lebanon, PA is not Lebanese, so a town's own name doesn't count
    r["plain"] = [n.replace(t, " ") if t and len(t) > 3 and t in n else n for n, t in zip(r.plain, r.locality.fillna("").map(plain))]
    r["path"], r["alts"] = "/" + r.hierarchy + "/", "|" + r.alternates.fillna("") + "|"
    r["block"] = [h3.cell_to_parent(x, 8) for x in r.cell]  # ~1 km blocks, for fast totals
    return r.drop(columns=["key", "cell"])


def main():
    import matches as M
    cfg = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    tracts = pd.read_parquet(ROOT / "data/census/tracts.parquet")
    tracts = tracts[~tracts.geoid.str.startswith("72")].reset_index(drop=True)
    rest, made = M.clean(cfg)
    counts = M.Matches(rest).get
    tracts = add_people(tracts, cfg)
    near = cKDTree(xyz(tracts.lat, tracts.lon)).query(xyz(rest.lat, rest.lon))[1]
    rest["metro"] = tracts.geoid.str[:5].map(CBSA).to_numpy()[near]
    jobs, by = [], {c["id"]: c for c in cfg}
    everyone = {p["id"]: dict(p) for c in cfg for p in (c, *c.get("parts", []))}
    for p in M.everything(cfg):
        if "crowd" in p:
            p["crowd_people"], p["crowd_count"] = crowd(p, everyone, tracts)
    for c in cfg:
        for p in c.get("parts", []):
            p["hit"] = counts(p["id"])
            if c["id"] != "american":  # "Soul food" on a sign is soul food, but Tuscany Grill may not cook Tuscan
                p["backed"] = counts(p["id"], M.TAG | M.LABEL | M.DISH)
    # Places tagged only African could belong to several categories. Each gets a share, by which of their communities lives nearby
    pools = {}
    for c in cfg:
        if "shared_tags" in c:
            pools[c["id"]] = counts(c["id"], M.SHARED), \
                sorted({x for i in c["shared_with"] for y in (by[i], *by[i].get("parts", [])) for x in columns(y, "group")})
    for c in cfg:
        parts = c.get("parts", [])
        hit, own = counts(c["id"]), c["community"]
        # Styles (ramen, Sichuan) sit inside the category already. Groups (Lao, Pakistani) add to it
        for p in parts:
            if not p.get("apart"):  # so common that it would swamp the category's own map
                hit |= p["hit"]
            if not c.get("supply_only"):
                c["community"] = c["community"] + p.get("community", [])
        pool, kin = pools.get(c["id"], (None, None))
        if not parts and hit.sum() < FEW:  # too few to count on, and nothing wider to lean on
            c["estimate"], c["hit"] = f"Only {int(hit.sum())} US restaurants we found are {c['name']}, so this is an estimate.", hit
        if pool is not None:
            c["hit"], c["pool"], c["kin"], c["pool_kin"] = hit, pool, kin, kin
        # American food is styles, not peoples, so its map compares restaurants only
        jobs.append((c, hit if pool is None else hit | pool, [{**p, "community": []} for p in parts] if c.get("supply_only") else parts))
        for p in parts:
            if "also_in" in p:  # only on its own map, so it doesn't swamp the category's
                p = {**p, "hit": counts(p["id"], M.SURE | M.STATE)}
            q, use = alone(p, c, own, tracts), p["hit"]
            if "loose_pattern" in p:  # any seafood boil can be Viet-Cajun, and it likely is in a Vietnamese neighborhood
                use = p["hit"] | counts(p["id"], M.NEAR)
                q["kin"] = ["=people"]
            elif p["hit"].sum() < (SOME if c.get("group") and columns(q) and not q.get("wider") and not q.get("supply_only") else FEW):
                if columns(q) and not q.get("wider"):
                    # Restaurants that already belong to a sister cuisine aren't up for grabs
                    taken = np.logical_or.reduce([x["hit"] for x in parts if x is not p] or [np.zeros(len(rest), bool)])
                    use = p["hit"] | hit & ~taken
                    if pool is not None:
                        use, q["pool"], q["pool_kin"] = use | pool, pool, kin
                    if "borrows" in p:  # most Eritrean places call themselves Ethiopian
                        use = use | np.logical_or.reduce([x["hit"] for x in parts if x["id"] in p["borrows"]])
                    if "cousins" in p:  # much of Taiwanese food is Hokkien, so a Taiwanese place is a better clue than any Chinese one
                        kin_c = by[p["cousins"]]
                        q["pool"] = counts(kin_c["id"])
                        q["pool_kin"] = [f"L_{p['id']}", *columns(kin_c, "group")]
                        use = use | q["pool"]
                    if (use & ~p["hit"]).sum() < 40:  # nearly everything here already has an owner, so borrow from sisters too
                        use = p["hit"] | hit
                    q["kin"] = sorted({x for y in (c, *parts) for x in columns({"community": y.get("community", [])}, "group")} | {f"L_{p['id']}"} & set(tracts.columns))
                else:
                    use = p["hit"] | hit
            jobs.append((q, use, ()))
    # A map only needs work when something it is made from has changed
    MAPS.mkdir(parents=True, exist_ok=True)
    base = M.digest(made, Path(__file__).read_bytes(), *((ROOT / f"data/census/{f}").read_bytes() for f in ("tracts.parquet", "metros.csv", "source.json")),
                    (ROOT / "data/across-the-border.json").read_bytes(), RELEASE.read_bytes())
    todo = []
    for job in jobs:
        c, hit, parts = job
        cols = sorted({x for y in (c, *parts) for x in columns(y)} | {x for x in (*c.get("kin", []), *c.get("pool_kin", []), *c.get("doubt", {}).get("people", [])) if x in tracts})
        praise = ROOT / f"data/reputation/{c['id']}.json"
        c["key"] = M.digest(base, flat(job), tracts[cols].to_numpy().tobytes(), praise.read_bytes() if praise.exists() else b"")
        done = MAPS / f"{c['id']}.json"
        if not (done.exists() and (MAPS / f"{c['id']}.npz").exists() and json.loads(done.read_text())["key"] == c["key"]):
            todo.append(job)
    print(len(todo), "of", len(jobs), "maps to rebuild:", ", ".join(c["id"] for c, *_ in todo[:12]) + (", ..." if len(todo) > 12 else ""), flush=True)
    if todo:
        global TRACTS, REST, REACHES
        TRACTS, REST, REACHES = tracts, rest, reach_of(tracts, rest)  # shared with the worker processes
        with ProcessPoolExecutor(min(4, os.cpu_count()), mp_context=get_context("fork")) as pool:
            list(pool.map(run, todo))
    index = []
    for c, *_ in jobs:
        d = json.loads((MAPS / f"{c['id']}.json").read_text())
        (ROOT / f"data/map/{c['id']}.json").write_text(json.dumps(d["map"], ensure_ascii=False, separators=(",", ":")))
        index.append(d["entry"])
    one_scale(cfg, index)
    keep = {x["id"] for x in index}
    for f in [*(ROOT / "data/map").glob("*.json"), *MAPS.iterdir()]:
        if f.stem not in keep | {"index", "states-10m", "counties-10m", "world"}:
            f.unlink()
    (ROOT / "data/map/index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))
    return [c["id"] for c, *_ in todo]


def flat(x):
    """Everything a map is made from, as text, so two of them can be compared."""
    if isinstance(x, np.ndarray):
        return np.packbits(x).tobytes() if x.dtype == bool else x.tobytes()
    if isinstance(x, dict):
        return [(k, flat(v)) for k, v in sorted(x.items())]
    return [flat(v) for v in x] if isinstance(x, (list, tuple)) else x


def one_scale(cfg, index):
    """Put every map on one scale, so a 60 means the same for every cuisine.

    Up to here the best US area for each cuisine is 100, even if it has three restaurants. Now that top area gets
    the mark its scene has earned: how many restaurants and how many people from that culture are around it. A full
    mark takes about 100 restaurants and 20,000 people. The rest of the map shrinks in step. A category of different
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
            places = h.get("likely", h.get("worth", h["restaurants"])) if d.get("by_name") else h.get("likely", h["restaurants"])
            if d["counted"] and not d["supply_only"]:
                # Few restaurants put a small cuisine in their name, so an estimate leans more on the people
                lean = 2 / 3 if d["estimate"] and not x.get("wider") else 1 / 2
                depth = mark(places, 1, FULL_PLACES) ** (1 - lean) * mark(h["residents"], 100, FULL_PEOPLE) ** lean
            else:
                depth = mark(places, 1, FULL_ALONE)
            best = max(best, depth * h["score"] / d["hubs"][0]["score"])
        top[x["id"]] = HOME + (1 - HOME) * best if part_of.get(x["id"]) == "american" else best * (GUESS if d["estimate"] else 1)
    for c in cfg:
        if c.get("group"):
            top[c["id"]] = max(top[p["id"]] for p in c["parts"])
    for x in index:
        d, k = maps[x["id"]], top[x["id"]]
        for h in d["hubs"] + d["metros"]:
            h["score"] = round(h["score"] * k, 1)
            h.pop("worth", None)
        d["cells"] = {a: max(1, round(v * k)) for a, v in d["cells"].items()}
        d.pop("by_name", None)
        d["peak"] = x["score"] = round(100 * k)
        x["metro"] = next((f"{m['name']}, {m['state']}" for m in d["metros"]), None)
        if part_of.get(x["id"]) == "american" or x["id"] == "american":
            d["home"] = True
        (folder / f"{x['id']}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))


def alone(p, c, own, tracts):
    """One cuisine out of a category, ready for a map of its own: who cooks it, and how much its name can be trusted."""
    p = {**p, "region": c["region"], "parent": c["id"]}
    if p.get("supply_only"):
        pass
    elif f"L_{p['id']}" in tracts:
        p["community"] = [{"column": f"L_{p['id']}", "kind": "group"}]
    elif not p.get("community") and c.get("supply_only"):
        p["supply_only"] = c["supply_only"]
    elif not p.get("community"):
        near = next((q for q in c["parts"] if q["id"] == p.get("people_of")), None)
        p["community"], p["born_in"] = (near["community"], near.get("born_in")) if near else (own, c.get("born_in"))
        p["who"] = f"{(near or c)['name']} residents"
        p["wider"] = (near or c)["name"]
        p["balance"] = (near or c).get("balance")
    if p["hit"].sum() < FEW:
        n = int(p["hit"].sum())
        some = f"Only {n} US restaurant{'' if n == 1 else 's'} say{'s' if n == 1 else ''}" if n else "No US restaurant we found says"
        people = "" if p.get("supply_only") else f"where {p.get('who') or p['name'] + ' people'} live and "
        p["estimate"] = f"{some} {re.sub(r' [(].*', '', p['name'])} in the name, so this is an estimate. It leans on {people}where {c['name'][0].lower() + c['name'][1:] if c['name'].startswith('Other') else c['name']} {'and ' + p['cousins'].capitalize() + ' ' if 'cousins' in p else ''}restaurants are."
    return p


def run(job):
    c, hit, parts = job
    return build(c, TRACTS, REST, hit, parts)


def roots(c, at):
    """1 at a style's birthplace, fading to 0 about 60 miles out."""
    if not c.get("birthplace"):
        return 0
    d = np.min([np.linalg.norm(at - xyz([b[1]], [b[2]])[0], axis=1) for b in c["birthplace"]], axis=0)
    return np.exp(-0.5 * (d / 40) ** 2)


def build(c, tracts, rest, hit, parts=()):
    mine = rest[hit].copy()
    mine["named"] = c["hit"][hit] if "estimate" in c or "kin" in c else True
    share = min(1.0, BORROWED[not c.get("wider")] / max((~mine.named).sum(), 1)) if "estimate" in c else 1.0
    mine["w"] = np.where(mine.named, 1.0, share)
    if "kin" in c:
        # Many places are only filed as Eastern European. Around Bevo Mill in St. Louis, that mostly means Bosnian,
        # so each one counts by how much of the area's Eastern European community comes from this one country
        # A community that is 5% of everyone nearby, or twice its share of the country, counts as a neighborhood of its own
        ours, all_ = tracts[list(dict.fromkeys(columns(c, "group")))].sum(axis=1), tracts["B01003_001E"]
        wider = all_ * max(.05, 2 * ours.sum() / all_.sum()) if c["kin"] == ["=people"] else tracts[c["kin"]].sum(axis=1)
        pooled = tracts[c.get("pool_kin", [])].sum(axis=1)
        here = nearby_sum(xyz(tracts.lat, tracts.lon), np.c_[tracts[list(dict.fromkeys(columns(c, "group")))].sum(axis=1), wider, pooled], xyz(mine.lat, mine.lon), np.full(len(mine), 6.0))
        among = np.where(c["pool"][hit], here[:, 2], here[:, 1]) if "pool" in c else here[:, 1]
        mine["w"] = np.where(mine.named, 1.0, LIKELY * np.clip(here[:, 0] / np.maximum(among, 50), 0, 1))
        # Taiwanese places say where Hokkien food likely is, but they aren't proof of more of it, so the count and the top score ignore them
        plain = np.where(mine.named, 1.0, LIKELY * np.clip(here[:, 0] / np.maximum(here[:, 1], 50), 0, 1)) if "cousins" in c else None
    mine["sure"], mine["base"] = mine.named, mine.w
    if "backed" in c:
        mine["sure"] = mine.named & c["backed"][hit]
        mine["w"] *= np.where(mine.named & ~mine.sure, NAME_ONLY, 1.0)
    if "doubt" in c:
        # A place filed as Spanish may cook the food of its Dominican or Cuban neighbors, so unless its name says Spain
        # it counts less as they grow, and not at all once they are a fifth of the area
        here = nearby_sum(xyz(tracts.lat, tracts.lon), np.c_[tracts[c["doubt"]["people"]].sum(axis=1), tracts["B01003_001E"]], xyz(mine.lat, mine.lon), np.full(len(mine), 6.0))
        sure = mine.plain.str.contains(c["name_pattern"] + "|" + c["doubt"]["sure"], regex=True)
        mine["w"] *= np.where(sure, 1.0, np.clip(1 - here[:, 0] / np.maximum(here[:, 1], 1) / .2, 0, 1))
        hit = hit.copy()
        hit[np.flatnonzero(hit)[(mine.w < .2).to_numpy()]] = False
        mine = mine[mine.w >= .2]
    mine["claim"] = plain if "cousins" in c else mine.w
    for p in parts:
        mine[p["id"]] = p["hit"][hit]
    group, born = columns(c, "group"), columns(c, "born")
    # A cuisine with no birthplace count uses its group twice, so the scale stays the same
    weights = tracts[group].sum(axis=1), tracts[born or group].sum(axis=1)
    # Most Italian families came over a century ago, so ancestry alone would drown out today's immigrants. "balance" gives each half the say
    even = weights[0].sum() / max(weights[1].sum(), 1) if c.get("balance") else 1
    people = (weights[0] + even * weights[1]).to_numpy(float)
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
    spread = REACHES(at)
    T = nearby_sum(tx, folk, at, spread)
    S = nearby_sum(xyz(mine.lat, mine.lon), mine[["w"]], at, spread)[:, 0]
    grouped = rest.groupby("block").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("lat", "size"))
    A = nearby_sum(xyz(grouped.lat, grouped.lon), grouped[["n"]], at, spread)[:, 0]
    comm = signal(T[:, 0], T[:, 0] / np.maximum(T[:, 1], 20000), 100) if people.any() else np.zeros(len(at))
    supp = signal(S, S / np.maximum(A, 40), .3 if "estimate" in c else 1, c.get("size_weight", SIZE_W))
    raw = supp if c.get("supply_only") else np.sqrt(comm * supp)
    if "crowd" in c:
        X = nearby_sum(xyz(tracts.lat, tracts.lon), np.c_[c["crowd_people"], tracts.B01003_001E], at, spread)
        comm = signal(X[:, 0], X[:, 0] / np.maximum(X[:, 1], 20000), X[:, 0].max() / 1000 if c["crowd"].get("even") else 100)
    # American styles have no immigrant community to count. What stands in for it is where the style comes from
    raw = raw * (1 + ROOTS * roots(c, at))
    score = 100 * raw / raw.max()
    if (score >= 30).sum() > EVERYWHERE:
        # Italian or Mexican food is all over the country. Stretch the scale so the best areas still stand out
        floor = np.sort(score)[-SPREAD]
        score = np.where(score >= floor, 30 + 70 * (score - floor) / (100 - floor), 30 * score / floor)

    df = pd.DataFrame({"cell": cells, "lat": ll[:, 0], "lon": ll[:, 1], "score": score,
                       "community": 100 * comm / max(comm.max(), 1e-9), "supply": 100 * supp / supp.max(),
                       "allrest": A, "pop": T[:, 1], "spread": spread})
    hubs = find_hubs(df, c, mine, tracts, rest, parts)
    if (ROOT / f"data/reputation/{c['id']}.json").exists():  # test_scores.py compares these with food writers
        df.to_parquet(ROOT / f"work/{c['id']}_cells.parquet")
    good = df[df.score >= 5]  # rank_cities.py scores cities from this
    np.savez_compressed(MAPS / f"{c['id']}.npz", place=mine.index.to_numpy("int32"), w=mine.w.to_numpy(float), folk=people, cell=good.cell.to_numpy("U15"), score=good.score.to_numpy(float),
                        many=len(mine), estimate="estimate" in c, counted=bool(people.any() and not c.get("supply_only")))
    data = export(c, df, hubs, whole_metros(c, people, mine, rest, tracts, hubs, parts), parts)
    (MAPS / f"{c['id']}.json").write_text(json.dumps({"key": c["key"], "entry": entry(c, data["hubs"], parts), "map": data}, ensure_ascii=False, separators=(",", ":")))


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


METROS = pd.read_csv(ROOT / "data/census/metros.csv", dtype=str)
CBSA, METRO_INFO = dict(zip(METROS.county, METROS.cbsa)), METROS.drop_duplicates("cbsa").set_index("cbsa")


def whole_metros(c, people, mine, rest, tracts, hubs, parts):
    """Every metro area, scored as one place.

    Half the score is the whole area: everyone from the culture and every restaurant in it, and their shares. The other
    half is its strongest cluster, because a scene packed into one part of town beats the same number spread thin."""
    area = tracts.geoid.str[:5].map(CBSA)
    names = area.dropna().unique()
    total = lambda values, by: pd.Series(np.asarray(values, float)).groupby(np.asarray(by)).sum().reindex(names).fillna(0).to_numpy()
    folk, pop = total(people[area.notna()], area[area.notna()]), total(tracts.B01003_001E[area.notna()], area[area.notna()])
    places, every = total(mine.w[mine.metro.notna()], mine.metro[mine.metro.notna()]), total(np.ones(rest.metro.notna().sum()), rest.metro[rest.metro.notna()])
    supp = signal(places, places / np.maximum(every, 300), 1.5 if "estimate" in c else 5, METRO_W)
    seen = total(c["crowd_people"][area.notna()], area[area.notna()]) if "crowd" in c else folk
    seen = signal(seen, seen / np.maximum(pop, 50000), seen.max() / 1000 if c.get("crowd", {}).get("even") else 1000, METRO_W) if seen.any() else np.zeros(len(names))
    comm = supp if c.get("supply_only") or not people.any() else seen
    wide = np.sqrt(np.maximum(comm, 0) * np.maximum(supp, 0))
    if c.get("birthplace"):
        home = {CBSA.get(g[:5]) for g in tracts.geoid.iloc[cKDTree(xyz(tracts.lat, tracts.lon)).query(xyz(*np.array([b[1:] for b in c["birthplace"]]).T))[1]]}
        wide = wide * np.where([m in home for m in names], 1 + ROOTS, 1)
    best = hubs.groupby("metro").score.max().reindex(names).fillna(0).to_numpy()
    score = 50 * wide / max(wide.max(), 1e-9) + 50 * best / max(best.max(), 1e-9)
    group, born = columns(c, "group"), columns(c, "born")
    margins = [x[:-1] + "M" for x in group if x[:2] != "L_"]
    usual = {**{p["id"]: mine[p["id"]].mean() for p in parts}, **group_shares(parts, mine, tracts)}
    out = []
    for i in np.argsort(-score, kind="stable"):
        m, near = names[i], hubs[hubs.metro == names[i]]
        q, r = tracts[area == m], mine[mine.metro == m]
        # At least a few restaurants, or for a rare cuisine one that names it
        if len(near) == 0 or r.base.sum() < (3 if len(mine) > 100 else 1) and not ("estimate" in c and (r.named.any() or folk[i] > 1000)):
            continue
        x = METRO_INFO.loc[m]
        out.append({"id": "metro-" + re.sub(r"[^a-z0-9]+", "-", plain(f"{x['name']}-{x.state}")).strip("-"), "name": x["name"], "state": x.state, "metro": True,
                    "lat": near.lat.iloc[0], "lon": near.lon.iloc[0], "score": score[i], "streets": [], "spots": near.index[:12].tolist(),
                    "community": 100 * seen[i] / max(seen.max(), 1e-9), "supply": 100 * supp[i] / max(supp.max(), 1e-9),
                    **({"crowd": int(c["crowd_count"][(area == m).to_numpy()].sum())} if c.get("crowd", {}).get("who") else {}),
                    "residents": int(q[group].to_numpy().sum()), "born": int(q[born].to_numpy().sum()) if born else None,
                    "moe": int(np.sqrt((q[margins].clip(lower=0).to_numpy() ** 2).sum())), "one_signal": bool(c.get("supply_only")),
                    "named": int(r.named.sum()) if "estimate" in c or "kin" in c else None, "likely": round(float(r.claim.sum()), 1), "sure": int(r.sure.sum()),
                    **({"parts": makeup(parts, r, q, usual)} if parts else {}),
                    "population": int(pop[i]), "restaurants": len(r), "all_restaurants": int(every[i])})
    return out


def find_hubs(df, c, mine, tracts, rest, parts=(), limit=160):
    """Top areas, best first. Each is pinned on its densest food corridor.

    First come the centers: places that score higher on the short drive than everything around them. Then anywhere
    else that scores well and is at least HUB_GAP from a center."""
    order = df[df.score >= 25].sort_values(["score", "cell"], ascending=[False, True]).reset_index(drop=True)
    pts = xyz(order.lat, order.lon)
    tree, taken = cKDTree(pts), np.zeros(len(order), bool)
    # Wide areas need more room between them, or a city's whole countryside would be listed
    wide = order.spread.to_numpy()
    room = np.maximum(CENTER_GAP, 1.7 * wide)
    top = order.score.to_numpy()
    center = np.array([top[i] >= top[q].max() for i, q in enumerate(tree.query_ball_point(pts, room * .6))]) if len(order) else np.zeros(0, bool)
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
        gap = room[i] if center[i] else max(HUB_GAP, 2.2 * wide[i])
        if taken[i] or (spots and np.linalg.norm(np.array(spots) - pts[i], axis=1).min() < gap):
            continue
        few = 3 if len(mine) > 100 else 1
        near = [j for j in mtree.query_ball_point(pts[i], room[i] * .65) if free[j]]
        if len(near) < few:
            near = [j for j in mtree.query_ball_point(pts[i], room[i] * 1.2) if free[j]]
        if len(near) < few:
            continue
        near = np.array(near)
        local = cKDTree(mx[near])
        gaps = local.sparse_distance_matrix(local, 6.0, output_type="coo_matrix")
        dense = np.bincount(gaps.row, np.exp(-0.5 * (gaps.data / 1.2) ** 2) * mine.w.to_numpy()[near][gaps.col], len(near))
        # Favour streets where this cuisine stands out, not just busy dining districts
        around = np.array([bn[q].sum() for q in btree.query_ball_point(mx[near], 1.5)])
        peak = near[(dense / np.sqrt(np.maximum(around, 80))).argmax()]
        if pins and np.linalg.norm(np.array(pins) - mx[peak], axis=1).min() < room[i] * .8:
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
        within = max(3.0, 1.5 * wide[i])  # km: about where the 300,000 residents are
        q, r = ttree.query_ball_point(mx[peak], within), mtree.query_ball_point(mx[peak], within)
        # An estimate needs something real nearby: its own people, or a restaurant that names it
        if "estimate" in c and not mine.named.iloc[r].any() and (c.get("wider") or not group or t[group].iloc[q].to_numpy().sum() < 100):
            continue
        if not len(towns):
            continue
        name = re.sub(r"\bMc([a-z])", lambda m: "Mc" + m[1].upper(), towns.index[0])
        county = t.geoid[ttree.query(mx[peak])[1]][:5]
        hubs.append({
            "name": name, "state": state, "in": greater(name, county), "metro": CBSA.get(county), "lat": mine.lat[peak], "lon": mine.lon[peak],
            "score": top[i], "community": order.community[i], "supply": order.supply[i],
            "streets": [x for x, n in streets.items() if n >= 3][:2], "named": int(mine.named.iloc[r].sum()) if "estimate" in c or "kin" in c else None, "likely": round(float(mine.claim.iloc[r].sum()), 1), "sure": int(mine.sure.iloc[r].sum()),
            "residents": int(t[group].iloc[q].to_numpy().sum()),
            **({"crowd": int(c["crowd_count"][q].sum())} if c.get("crowd", {}).get("who") else {}),
            "born": int(t[born].iloc[q].to_numpy().sum()) if born else None, "one_signal": bool(c.get("supply_only")),
            "moe": int(np.sqrt((t[margins].iloc[q].clip(lower=0).to_numpy() ** 2).sum())),
            **({"parts": makeup(parts, mine.iloc[r], t.iloc[q], usual)} if parts else {}),
            "population": int(t.B01003_001E.iloc[q].sum()), "restaurants": len(r),
            "all_restaurants": int(bn[btree.query_ball_point(mx[peak], within)].sum()), "miles": max(2, round(within / 1.609))})
    if not hubs:
        raise SystemExit(f"no areas for {c['id']}")
    return pd.DataFrame(hubs).sort_values("score", ascending=False, kind="stable").head(limit).reset_index(drop=True)


def confidence(h, estimate):
    """How much to trust the inputs. Says nothing about how tasty the food is."""
    if estimate:  # mostly a guess, unless there is a counted community right there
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


def export(c, df, hubs, metros, parts=()):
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
                 confidence=confidence(h, "estimate" in c), praise=sorted(praise[i]),
                 near_praise=bool(near_praise[i]), lat=round(h["lat"], 4), lon=round(h["lon"], 4),
                 **{k: round(h[k], 1) for k in ("score", "community", "supply")})
        if "estimate" not in c and "kin" not in c:
            h.pop("named")
            h["worth"] = h.pop("likely")  # only for one_scale
        else:
            h["named"] = h["sure"]
        h.pop("sure")
        if not isinstance(h["in"], str):
            h.pop("in")
        h.pop("metro")
        out.append(h)
    for i, m in enumerate(metros):
        m.update(rank=i + 1, confidence=confidence(m, "estimate" in c), praise=[], near_praise=False, lat=round(m["lat"], 4), lon=round(m["lon"], 4),
                 spots=[out[k]["id"] for k in m["spots"]], **{k: round(m[k], 1) for k in ("score", "community", "supply")})
        if "estimate" not in c and "kin" not in c:
            m.pop("named")
            m["worth"] = m.pop("likely")  # only for one_scale
        else:
            m["named"] = m["sure"]
        m.pop("sure")
        for s in m["spots"]:  # each area points back to its metro
            next(h for h in out if h["id"] == s)["of"] = m["id"]
    shown = df[df.score >= 30]
    cells = {x[:-6]: round(s) for x, s in zip(shown.cell, shown.score)}  # trailing f's are padding
    src = json.loads((ROOT / "data/census/source.json").read_text())
    rel = RELEASE.read_text().strip()
    data = {"id": c["id"], "name": c["name"], "born_in": c.get("born_in"), "note": c.get("note"),
            "supply_only": c.get("supply_only"), "counted": bool(columns(c)), **({"birthplace": [b[0] for b in c["birthplace"]]} if c.get("birthplace") else {}), "who": c.get("who"), **({"crowd": c["crowd"].get("who", "")} if "crowd" in c else {}), "estimate": c.get("estimate"),
            "census": src["dataset"], "restaurants": rel,
            "sources": rep["sources"], "collected": rep["collected"], "by_name": "backed" in c, "hubs": out, "metros": metros, "cells": cells}
    print("exported", len(out), "areas,", len(cells), "cells")
    return data


if __name__ == "__main__":
    main()
