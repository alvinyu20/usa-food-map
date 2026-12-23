"""Add what a place is known for to the finished maps and city pages. Run after build_scores.py and build_cities.py.

Usage: python scripts/build_extras.py work/us_food.parquet work/us_shops.parquet work/born.parquet
Dishes   dishes that turn up in more restaurant names here than elsewhere (words and local specialties in data/known-for.json)
Shops    groceries, markets, butchers, bakeries and sweet shops run for a community (words in data/shops.json)
Change   how many people born in a country live here now and ten years ago (from fetch_change.py)
Close    how many places could really be first, given the uncertainty in the counts
Only counts and "times the usual" are kept, never a restaurant or a shop.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

import build_scores as B

ROOT = B.ROOT
TOWN_KM = 9
WHO = {"puerto-rican": "Puerto Ricans", "cuban-puerto-rican-and-dominican": "Cubans, Puerto Ricans and Dominicans", "thai": "people born in Thailand",
       "costa-rican-and-panamanian": "people born in Costa Rica or Panama", "gulf-and-saudi": "people born in Saudi Arabia or Kuwait",
       "bulgarian-and-macedonian": "people born in Bulgaria or North Macedonia"}
dump = lambda path, x: path.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")))
words = lambda s: s.map(B.plain).str.replace(r"[^a-z0-9 ]", " ", regex=True).str.split().str.join(" ")
hit = lambda names, p: names.str.contains(rf"\b(?:{p})\b", regex=True).to_numpy()


def once(names, mask, most=3):
    """A small chain counts at most three times, so one owner can't make a dish look local."""
    out = np.zeros(len(names), bool)
    out[np.flatnonzero(mask)[pd.Series(names.to_numpy()[mask]).groupby(names.to_numpy()[mask]).cumcount().to_numpy() < most]] = True
    return out


def without_towns(shop, rest, patterns):
    """Lebanon Market near Lebanon, OR isn't Lebanese, so the name of a town within 40 km doesn't count."""
    t = rest.dropna(subset=["locality"]).assign(town=lambda d: words(d.locality)).groupby(["region", "town"]).agg(lat=("lat", "median"), lon=("lon", "median"), n=("lat", "size")).reset_index()
    t = t[(t.n >= 4) & hit(t.town, patterns) & (t.town != "jamaica")]  # Jamaica, Queens really is Jamaican
    tree, out = cKDTree(B.xyz(shop.lat, shop.lon)), shop.words.to_numpy(object).copy()
    for town, close in zip(t.town, tree.query_ball_point(B.xyz(t.lat, t.lon), 40)):
        for i in close:
            if town in out[i]:
                out[i] = re.sub(rf"\b{re.escape(town)}\b", " ", out[i])
    print(len(t), "towns share a name with a cuisine, such as", ", ".join(sorted(set(t.town))[:40]))
    return pd.Series(out, index=shop.index).str.split().str.join(" ")


class Areas:
    """Looks up what is inside a metro area or within some miles of a point."""

    def __init__(self, lat, lon, metro):
        self.tree, self.metro = cKDTree(B.xyz(lat, lon)), pd.Series(np.arange(len(metro))).groupby(metro).apply(np.array).to_dict()

    def metro_of(self, k):
        return self.metro.get(k, np.array([], int))

    def around(self, lat, lon, km):
        return np.array(self.tree.query_ball_point(B.xyz([lat], [lon])[0], km), int)


def close_calls(d, rng):
    """How many of the leading places could be first once every count is shaken by its own uncertainty."""
    for k in ("metros", "hubs"):
        a = d[k][:25]
        if len(a) < 2:
            continue
        s = np.array([h["score"] for h in a], float)
        n = np.array([max(h.get("likely") or h["restaurants"], 1) for h in a], float)
        people, moe = (np.array([h.get(x) or 0 for h in a], float) for x in ("residents", "moe"))
        alone = d.get("supply_only") or not d["counted"]
        shake = (rng.poisson(n, (4000, len(a))) / n).clip(.05) ** (.5 if alone else .25)
        if not alone:
            shake = shake * (rng.normal(people, moe / 1.645, (4000, len(a))) / people.clip(1)).clip(.05) ** .25
        chance = np.bincount((s * shake).argmax(1), minlength=len(a)) / 4000
        likely = int((chance >= .15).sum())
        d["close" if k == "metros" else "close_small"] = likely if likely > 1 and chance[0] < .7 else 0


def main():
    metros = pd.read_csv(ROOT / "data/census/metros.csv", dtype=str)
    names = metros.drop_duplicates("cbsa")
    slug = lambda s: re.sub(r"[^a-z0-9]+", "-", B.plain(s)).strip("-")
    code = {slug(f"{a}-{b}"): c for a, b, c in zip(names.name, names.state, names.cbsa)}
    tracts = pd.read_parquet(ROOT / "data/census/tracts.parquet")
    tracts = tracts[tracts.lat.notna() & ~tracts.geoid.str.startswith("72")].reset_index(drop=True)
    tracts["metro"] = tracts.geoid.str[:5].map(dict(zip(metros.county, metros.cbsa)))
    ttree = cKDTree(B.xyz(tracts.lat, tracts.lon))
    near = lambda d: ttree.query(B.xyz(d.lat, d.lon))[1]

    # ---- dishes in restaurant names
    known = json.loads((ROOT / "data/known-for.json").read_text())
    rest = B.load_restaurants(sys.argv[1])
    rest = rest[~rest.chain].reset_index(drop=True)
    rest["words"] = words(rest.name)
    rx = B.xyz(rest.lat, rest.lon)
    eat = Areas(rest.lat, rest.lon, tracts.metro.to_numpy()[near(rest)])
    dishes = known["words"]
    has = np.stack([once(rest.words, hit(rest.words, w["p"])) for w in dishes], 1)
    rate = has.mean(0)

    spots = [np.flatnonzero(has[:, i]) for i in range(len(dishes))]
    everyone = has.sum(0)

    def rank_dishes(n, size, usual, steady, need, least, among):
        """Dishes ranked by how much more common they are here than the usual share."""
        times = (n + steady * usual) / (size + steady) / usual.clip(1e-9)
        ok = [i for i in among if n[i] >= need and times[i] >= least]
        ok.sort(key=lambda i: -np.log(times[i]) * min(1, np.log1p(n[i]) / np.log(40)))
        return [[dishes[i]["n"], round(float(times[i]), 1), dishes[i]["c"]] for i in ok]

    def city_dishes(inside, most=6):
        if len(inside) < 30:
            return []
        out, kin = [], {}
        for x in rank_dishes(has[inside].sum(0), len(inside), rate, 300, 4, 2., range(len(dishes))):
            kin[x[2]] = kin.get(x[2], 0) + 1
            if x[2] == "american" or kin[x[2]] <= 2:
                out.append(x)
        return out[:most]

    # ---- shops
    cfg = json.loads((ROOT / "data/shops.json").read_text())
    shop = pd.read_parquet(sys.argv[2])
    shop = shop[(shop.confidence >= B.MIN_CONF) & (shop.status != "permanently_closed") & shop.name.notna() & shop.path.str.contains(cfg["kinds"])].reset_index(drop=True)
    shop["words"] = words(shop.name)
    shop["cell"] = (shop.lat * 300).round().astype(int).astype(str) + "," + (shop.lon * 240).round().astype(int).astype(str)
    shop = shop.drop_duplicates(["words", "cell"]).reset_index(drop=True)
    shop["words"] = without_towns(shop, rest, "|".join([*cfg["named"].values(), *(g["words"] for g in cfg["shared"])]))
    at = near(shop)
    buy_metro, bx = tracts.metro.to_numpy()[at], B.xyz(shop.lat, shop.lon)
    buy = Areas(shop.lat, shop.lon, buy_metro)
    sweet = shop.path.str.contains(cfg["bakery"]).to_numpy() | hit(shop.words, cfg["bakery_words"])
    weight = {k: hit(shop.words, p).astype(float) for k, p in cfg["named"].items()}
    for k, tags in cfg["tags"].items():
        weight[k] = np.maximum(weight.get(k, np.zeros(len(shop))), shop.path.str.contains(tags).to_numpy())
    taken = sum(weight.values()) > 0
    # A shop with a shared word, such as panaderia or Asian market, counts by who lives around it
    tx = B.xyz(tracts.lat, tracts.lon)
    for g in cfg["shared"]:
        mine = np.flatnonzero((hit(shop.words, g["words"]) | (shop.path.str.contains(g["tags"]).to_numpy() if g.get("tags") else False)) & ~taken)
        cols = {k: c for k, c in g["people"].items() if set(c) <= set(tracts)}
        folk = np.stack([tracts[c].sum(axis=1).to_numpy(float) for c in cols.values()], 1)
        here = B.nearby_sum(tx, folk, B.xyz(shop.lat[mine], shop.lon[mine]), np.full(len(mine), 5.))
        part = here / here.sum(1, keepdims=True).clip(1)
        for j, k in enumerate(cols):
            weight.setdefault(k, np.zeros(len(shop)))[mine] += part[:, j]
    config = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    parent = {p["id"]: c["id"] for c in config for p in c.get("parts", [])}
    for c in config:  # a category has all the shops of its parts
        kids = [weight[p["id"]] for p in c.get("parts", []) if p["id"] in weight and not p.get("apart")]
        if kids:
            weight[c["id"]] = np.minimum(1, weight.get(c["id"], 0) + sum(kids))
    print("too few shops to compare:", {k: round(float(v.sum())) for k, v in weight.items() if v.sum() < 40})
    weight = {k: v for k, v in weight.items() if v.sum() >= 40}
    share = {k: v.mean() for k, v in weight.items()}

    def shop_row(k, mine, total):
        """mine: that community's shops here, total: how many shops of any kind."""
        n = weight[k][mine].sum()
        times = (n + 60 * share[k]) / (total + 60) / share[k]
        return [int(round(n)), int(round(weight[k][mine][sweet[mine]].sum())), round(float(times), 1)]

    per_metro = {"eat": {m: has[x].sum(0) for m, x in eat.metro.items()}, "buy": {m: len(x) for m, x in buy.metro.items()}}

    # ---- people, now and ten years ago
    born = pd.read_parquet(sys.argv[3]) if len(sys.argv) > 3 else None
    folk = {}  # cuisine: [(tree, people, margins, metros) ten years ago, the same today]
    if born is not None:
        years = sorted(born.year.unique())
        for (k, y), g in born.groupby(["cuisine", "year"], observed=True):
            folk.setdefault(k, {})[y] = (cKDTree(B.xyz(g.lat, g.lon)), g.people.to_numpy(float), g.moe.to_numpy(float), pd.Series(np.arange(len(g))).groupby(g.metro.astype(object).to_numpy()).apply(np.array).to_dict(), B.xyz(g.lat, g.lon))

    def moved(k, metro=None, at=None, km=0):
        """[then, now, 1 grew, -1 shrank, 0 about the same] for a metro area or a circle, or None when the surveys can't tell."""
        if k not in folk or len(folk[k]) < 2:
            return None
        got = []
        for y in years:
            tree, people, moe, inside, xyz = folk[k][y]
            if metro:
                i = inside.get(metro, np.array([], int))
                w = np.ones(len(i))
            else:  # tracts were redrawn in 2020, so the edge of the circle is soft
                p = B.xyz([at[0]], [at[1]])[0]
                i = np.array(tree.query_ball_point(p, km * 1.2), int)
                w = np.clip((1.2 - np.linalg.norm(xyz[i] - p, axis=1) / km) / .4, 0, 1) if len(i) else np.zeros(0)
            got.append(((people[i] * w).sum(), ((moe[i] * w) ** 2).sum() + 15 ** 2))
        (then, a), (now, b) = got
        if max(then, now) < 300:
            return None
        gap, margin = now - then, (a + b) ** .5 * 2.576 / 1.645  # the Census gives 90% margins, this asks for 99%
        small = max(then, 100) * .08
        way = int(np.sign(gap)) if abs(gap) > margin and abs(gap) >= small else 0 if abs(gap) + margin * .5 < max(then, 1) * .2 else None
        return None if way is None else [int(round(then)), int(round(now)), way]

    # ---- write it onto the maps
    rng = np.random.default_rng(1)
    family = {c["id"]: {c["id"], *(p["id"] for p in c.get("parts", []))} for c in config} | {k: {k} for k in parent}
    named = {p["id"]: p.get("born_in") for c in config for p in [c, *c.get("parts", [])]}
    count = {}
    for k in [x["id"] for x in json.loads((ROOT / "data/map/index.json").read_text())]:
        path = ROOT / f"data/map/{k}.json"
        d = json.loads(path.read_text())
        close_calls(d, rng)
        areas = d["metros"] + d["hubs"]
        for h in areas:
            for x in ("dishes", "shops", "change"):
                h.pop(x, None)
        if d["hubs"]:
            points, km = B.xyz([h["lat"] for h in d["hubs"]], [h["lon"] for h in d["hubs"]]), np.array([h.get("miles", 6) * 1.609 for h in d["hubs"]])
        among = [i for i in range(len(dishes)) if dishes[i]["c"] in family[k]]
        usual, whole = everyone / max(sum(m["restaurants"] for m in d["metros"]), 1), len(d["metros"])
        if among:
            n = np.zeros((len(areas), len(dishes)))
            for a, m in enumerate(d["metros"]):
                n[a] = per_metro["eat"].get(code.get(m["id"][6:]), 0)
            for i in among if d["hubs"] else []:
                if len(spots[i]):
                    n[whole:, i] = cKDTree(rx[spots[i]]).query_ball_point(points, km, return_length=True)
            for h, row in zip(areas, n):
                if h["restaurants"] >= 15:
                    look = rank_dishes(row, h["restaurants"], usual, 20, 3, 1.6, among)[:4]
                    if len(look) > 1 or look and look[0][1] >= 2.5:
                        h["dishes"] = [x[:2] for x in look]
        if k in weight and k != "american":
            mine = np.flatnonzero(weight[k])
            in_metro = {m: x for m, x in pd.Series(mine).groupby(buy_metro[mine]).apply(np.array).items()}
            close = cKDTree(bx[mine]).query_ball_point(points, km) if d["hubs"] else []
            total = buy.tree.query_ball_point(points, km, return_length=True) if d["hubs"] else []
            for h, at_, size in [(m, in_metro.get(code.get(m["id"][6:]), mine[:0]), per_metro["buy"].get(code.get(m["id"][6:]), 0)) for m in d["metros"]] + [(h, mine[c], t) for h, c, t in zip(d["hubs"], close, total)]:
                row = shop_row(k, at_, size)
                if row[0] >= 3:
                    h["shops"] = row
        d.pop("change_of", None)
        if k in folk:
            d["change_of"] = WHO.get(k) or f"people born in {d.get('born_in') or named[k]}".replace("one of these countries", "these countries")
        for h in areas:
            if m := moved(k, metro=code.get(h["id"][6:])) if h.get("metro") else moved(k, at=(h["lat"], h["lon"]), km=h.get("miles", 6) * 1.609):
                h["change"] = m
        for x in ("dishes", "shops", "change"):
            count[x] = count.get(x, 0) + sum(x in h for h in d["metros"] + d["hubs"])
        dump(path, d)

    # ---- and onto the city pages
    cities = json.loads((ROOT / "data/cities.json").read_text())
    tops = [k for k in weight if k not in cfg["quiet"]]
    grouped = {c["id"] for c in config if c.get("group")}
    for c in cities:
        metro = code.get(c["id"]) if c["kind"] == "metro" else None
        a = eat.metro_of(metro) if metro else eat.around(c["lat"], c["lon"], TOWN_KM)
        b = buy.metro_of(metro) if metro else buy.around(c["lat"], c["lon"], TOWN_KM)
        for x in ("known", "local", "shops", "change"):
            c.pop(x, None)
        if x := city_dishes(a):
            c["known"] = x
        if c["id"] in known["local"]:
            c["local"] = known["local"][c["id"]]
        rows = [[k, *shop_row(k, b, len(b))] for k in tops]
        rows = sorted([r for r in rows if r[1] >= 4 and r[3] >= 1.8], key=lambda r: -np.log(r[3]) * min(1, np.log1p(r[1]) / np.log(30)))
        keep = []
        for r in rows:  # Vietnamese or Southeast Asian, not both
            if not any(parent.get(r[0], r[0]) == parent.get(x[0], x[0]) for x in keep):
                keep.append(r)
        if keep:
            c["shops"] = keep[:5]
        m = [[k, *x] for k in folk if k not in grouped and (x := moved(k, metro=metro) if metro else moved(k, at=(c["lat"], c["lon"]), km=TOWN_KM)) and x[2] and max(x[:2]) >= 1000]
        pull = lambda r: abs(np.log((r[2] + 100) / (r[1] + 100))) * abs(r[2] - r[1]) ** .5  # big for its size, and big
        up, down = (sorted([r for r in m if r[3] == s], key=pull, reverse=True)[:n] for s, n in ((1, 5), (-1, 3)))
        if up or down:
            c["change"] = [[r[0], r[2] - r[1]] for r in up + down]
        for x in ("known", "local", "shops", "change"):
            count["city " + x] = count.get("city " + x, 0) + (x in c)
    dump(ROOT / "data/cities.json", cities)
    print(len(rest), "restaurants,", len(shop), "shops;", count)


if __name__ == "__main__":
    main()
