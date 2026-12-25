"""Work out what every US metro area, and some smaller towns, are best at. Feeds the city views.

Usage: python scripts/build_cities.py      (after build_scores.py)
Writes data/cities.json, data/region-food.json, data/city-names.json (which city each town belongs to) and
data/cuisine-cities.json (the metro areas where each cuisine stands out most, for the food guides).

Best cuisines            the best score any of its areas gets, on the scale all cuisines share
Punches above its weight how much more common a cuisine is here than in the whole country, for people
                         and for restaurants together. 3 means three times the usual share.
Towns get a view of their own when they reach the top three for something, or the top ten if they
are outside any metro area.
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

import build_scores as B
import matches as M

ROOT = Path(__file__).resolve().parent.parent
TOWN_KM = 9
STEADY_PLACES, STEADY_PEOPLE = 150, 20000   # small places are pulled toward the national average by this much
# Too many old takeout shops and pizzerias use these names for them to mean anything here
NOISY = {"hunan", "roman", "sicilian", "northern-italian", "american", "italian-american", "chinese-american"}
SMALL = {"kurdish", "bosnian", "jordanian", "palestinian", "chamorro"}  # few restaurants anywhere, so three together mean something
REGION = {s: r for r, l in {
    "Northeast": "CT ME MA NH RI VT NJ NY PA", "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
    "South": "DE FL GA MD NC SC VA DC WV AL KY MS TN AR LA OK TX",
    "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items() for s in l.split()}
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", B.plain(s)).strip("-")


def main():
    metros = pd.read_csv(ROOT / "data/census/metros.csv", dtype=str)
    county, info = dict(zip(metros.county, metros.cbsa)), metros.drop_duplicates("cbsa").set_index("cbsa")
    tracts = pd.read_parquet(ROOT / "data/census/tracts.parquet")
    tracts = tracts[tracts.lat.notna() & ~tracts.geoid.str.startswith("72")].reset_index(drop=True)
    config = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    tracts = B.add_people(tracts, config)
    tracts["metro"] = tracts.geoid.str[:5].map(county)
    tx = B.xyz(tracts.lat, tracts.lon)
    ttree = cKDTree(tx)
    rest = M.clean(config)[0]
    counts = M.Matches(rest).get
    rx = B.xyz(rest.lat, rest.lon)
    near = ttree.query(rx)[1]
    rest["metro"], rest["st"] = tracts.metro.to_numpy()[near], tracts.geoid.str[:2].map(B.STATES).to_numpy()[near]
    rest["town"] = rest.locality.fillna("").str.strip().str.title()
    pop = tracts.B01003_001E.to_numpy(float)

    # One row per cuisine: which restaurants, how many people, where it ranks
    index = {c["id"]: c for c in json.loads((ROOT / "data/map/index.json").read_text())}
    ids, root, hits, people, one = [], {}, {}, {}, {}
    for top in config:
        parts = top.get("parts", [])
        for p in parts:
            hits[p["id"]] = counts(p["id"], M.SURE | M.STATE)
        whole = counts(top["id"])
        for p in parts:
            whole |= hits[p["id"]] & (not p.get("apart"))
        hits[top["id"]] = whole
        for c in (top, *parts):
            cols = B.columns(c, "group") + ([x for p in parts for x in B.columns(p, "group")] if c is top else [])
            if f"L_{c['id']}" in tracts:
                cols = [f"L_{c['id']}"]
            people[c["id"]] = tracts[list(dict.fromkeys(cols))].sum(axis=1).to_numpy(float) if cols else None
            root[c["id"]], one[c["id"]] = top["id"], bool(c.get("supply_only"))
            ids.append(c["id"])
    broad = [c["id"] for c in config if c["id"] != "american"] + [p["id"] for c in config if c["id"] == "american" for p in c["parts"] if p["id"] != "chinese-american"]
    lean = lambda h: {p["id"]: p["restaurants"] * np.log2(1 + p["times"]) for p in h.get("parts", []) if p["restaurants"] >= 3 and p["times"] >= 1.1}
    maps = {i: json.loads((ROOT / f"data/map/{i}.json").read_text()) for i in index}
    grouped = {i for i, x in index.items() if x.get("group")}
    # A city page uses the ranking of whole metro areas, and names the strongest part of the metro
    whole = []
    for i, d in maps.items():
        spot = {h["id"]: h for h in d["hubs"]}
        for m in d["metros"]:
            s = spot[m["spots"][0]]
            whole.append({"c": i, "rank": m["rank"], "score": int(m["score"] + .5), "name": s["name"], "state": s["state"], "lat": s["lat"], "lon": s["lon"],
                          "n": m["restaurants"], "hub": m["id"], "city": m["id"][6:], "lean": lean(m)})
    whole = pd.DataFrame(whole)
    hubs = pd.DataFrame([{"c": i, "rank": h["rank"], "score": int(h["score"] + .5), "in": h.get("in"), "name": h["name"], "state": h["state"], "lat": h["lat"], "lon": h["lon"],
                          "n": h["restaurants"], "hub": h["id"],
                          "lean": lean(h)} for i, d in maps.items() for h in d["hubs"]])
    hx = B.xyz(hubs.lat, hubs.lon)
    hubs["metro"] = tracts.metro.to_numpy()[ttree.query(hx)[1]]
    spots = {i: np.flatnonzero(h) for i, h in hits.items()}
    shown = {i: sum(i in x for x in hubs.lean[hubs.c == root[i]]) for i in ids}

    usual, shares = {i: h.mean() for i, h in hits.items()}, {i: None if x is None else x.sum() / pop.sum() for i, x in people.items()}
    town, lat, lon = rest.town.to_numpy(object), rest.lat.to_numpy(), rest.lon.to_numpy()

    def heart(i, inside):
        """The point with the most restaurants of this kind around it."""
        mine = spots[i][np.isin(spots[i], inside, assume_unique=True)]
        tree = cKDTree(rx[mine])
        best = mine[int(np.argmax(tree.query_ball_point(rx[mine], 2.5, return_length=True)))]
        around = mine[tree.query_ball_point(rx[best], 2.5)]
        towns = pd.Series([x for x in town[around] if x != ""], dtype=object).value_counts()
        return round(float(lat[best]), 4), round(float(lon[best]), 4), towns.index[0] if len(towns) else ""

    def view(inside, folk, mine):
        """inside: restaurants, folk: tracts, mine: hubs. Returns the two lists for one city."""
        places, heads = len(inside), pop[folk].sum()
        n = {i: int(h[inside].sum()) for i, h in hits.items()}
        times = {}
        for i in ids:
            rate = usual[i]
            s = (n[i] + STEADY_PLACES * rate) / (places + STEADY_PLACES) / max(rate, 1e-9)
            if people[i] is not None and not one[i]:
                share = shares[i]
                s = np.sqrt(s * (people[i][folk].sum() + STEADY_PEOPLE * share) / (heads + STEADY_PEOPLE) / share)
            times[i] = float(s)
        first = mine.sort_values("rank").drop_duplicates("c").set_index("c")

        def row(i):
            h = first.loc[i] if i in first.index else None
            if h is not None:
                return [i, int(h["rank"]), round(times[i], 1), n[i], round(h.lat, 4), round(h.lon, 4), h["name"], h.hub, int(h.score)]
            # A style without a map of its own links to the area of its parent's map that leans that way most
            kin = mine[mine.c == root[i]]
            kin = kin[[i in x for x in kin.lean]]
            hub = max(kin.itertuples(), key=lambda x: x.lean[i]).hub if len(kin) and shown[i] >= 3 else None
            return [i, None, round(times[i], 1), n[i], *heart(i, inside), f"{root[i]}:{i}/{hub}" if hub else None]

        top = sorted([i for i in broad if i in first.index and n[i] >= 4], key=lambda i: (-first.score[i], first["rank"][i], -times[i]))[:9]
        # Say Ethiopian, not Ethiopian and East African, when nearly all of it is Ethiopian
        for k, i in enumerate(top):
            only = [j for j in ids if root[j] == i and j != i and j in first.index and n[j] >= .85 * n[i]]
            top[k] = min(only, key=lambda j: first["rank"][j]) if only else i
        # Name the specialty when it does better nationally than its category: Bosnian, not Eastern European, in St. Louis
        for k, i in enumerate(top):
            star = [j for j in ids if root[j] == i and j != i and j in first.index and n[j] >= 2 and first["rank"][j] <= 3 and first["rank"][j] < first["rank"].get(i, 999)
                    and i in grouped and first.score[j] >= .8 * first.score[i]]
            top[k] = min(star, key=lambda j: (first["rank"][j], -times[j])) if star else i
        top.sort(key=lambda i: -first.score[i])
        if len(top) < 6:  # a small place with few entries on the national maps
            top += sorted([i for i in broad if i not in top and not any(root[j] == i for j in top) and n[i] >= 4], key=lambda i: -times[i])[:6 - len(top)]
        pull = lambda i: np.log(times[i]) * min(1, np.log1p(n[i]) / np.log(25))
        found, used = [], {}
        for i in sorted([i for i in ids if n[i] >= (4 if people[i] is None and i not in SMALL else 3) and times[i] >= 1.7 and i not in NOISY and i not in top[:6]], key=lambda i: -pull(i)):
            kin = used.setdefault(root[i], [])
            if root[i] in top[:6] and n[i] >= .85 * n[root[i]] or any(root[j] == i and j != i for j in top):  # nothing new
                continue
            if len(kin) >= 2 or i == root[i] and kin or root[i] in kin:
                continue
            kin.append(i)
            found.append(i)
            if len(found) == 6:
                break
        strong = {i: float(pull(i)) for i in ids if n[i] >= (4 if people[i] is None and i not in SMALL else 3) and times[i] >= 1.7}
        every = sorted([i for i in first.index if i not in grouped and first.score[i] >= 10], key=lambda i: (-first.score[i], first["rank"][i]))
        return [row(i) for i in top], [row(i) for i in found], strong, [[i, int(first.score[i]), int(first["rank"][i]), first.hub[i]] for i in every]

    photos = json.loads((ROOT / "data/pages/city-photos.json").read_text()) if (ROOT / "data/pages/city-photos.json").exists() else {}
    cities, names, known = [], {}, {i: [] for i in ids}
    order = tracts.groupby("metro").B01003_001E.sum().sort_values(ascending=False)
    for rank, (m, heads) in enumerate(order.items(), 1):
        x, inside = info.loc[m], np.flatnonzero(rest.metro == m)
        i = slug(f"{x['name']}-{x.state}")
        best, punch, strong, every = view(inside, np.flatnonzero(tracts.metro == m), whole[whole.city == i])
        if len(best) < 3:
            continue
        core = rest.iloc[inside]
        core = core[core.town.map(B.plain) == B.plain(x["name"])] if (core.town.map(B.plain) == B.plain(x["name"])).sum() > 20 else core
        i = slug(f"{x['name']}-{x.state}")
        for c, p in strong.items():
            known[c].append((p, i, x['name'], x.state))
        others = [t for t in re.split(r"--?", x.title.rsplit(",", 1)[0])[1:3] if t not in ("Salem", "Davidson", "")]
        cities.append({"id": i, "name": x["name"], "state": x.state, "kind": "metro", "region": REGION[x.state], "people": int(round(heads, -4)), "size": rank,
                       "lat": round(core.lat.median(), 4), "lon": round(core.lon.median(), 4), "with": others, "photo": photos.get(m, {}).get("img"), "top": best, "punch": punch, "all": every})
        count = rest.iloc[inside].groupby(["town", "st"]).size()
        for (t, s), k in count.items():
            if k >= 30 and t:
                names[f"{t}, {s}"] = i
    taken = {c["id"] for c in cities}
    label = lambda s: re.sub(r"^(San Francisco Bay|Inland)", r"the \1", re.sub("^Greater", "greater", s))
    part = lambda h: label(hubs["in"][h.Index]) if isinstance(hubs["in"][h.Index], str) else None
    firm = [i for i, x in index.items() if not x.get("wider") and i not in ("chinese-american", "japanese-american")]  # a town needs its own community or restaurants, not a wider one
    big = hubs[hubs.c.isin(firm) & (hubs.n >= 4) & ((hubs["rank"] <= 3) | hubs.metro.isna() & (hubs["rank"] <= 10))].sort_values(["rank", "n"], ascending=[True, False])
    for h in big.itertuples():
        i = slug(f"{h.name}-{h.state}")
        if i in taken or (pd.notna(h.metro) and h.name == info.name[h.metro]):
            continue
        at = B.xyz([h.lat], [h.lon])[0]
        close = np.linalg.norm(hx - at, axis=1) <= TOWN_KM
        inside, folk = np.flatnonzero(np.linalg.norm(rx - at, axis=1) <= TOWN_KM), np.flatnonzero(np.linalg.norm(tx - at, axis=1) <= TOWN_KM)
        best, punch, _, every = view(inside, folk, hubs[close])
        # A town is on the list for its own specialty, so that comes first, however narrow it is
        star = hubs[close & (hubs.name == h.name)]
        star = star.assign(k=star["rank"] + [.6 * (i in broad and any(root[j] == i for j in star.c if j != i)) for i in star.c]).sort_values(["k", "n"], ascending=[True, False])
        lead = next((r for r in best + punch if r[0] == star.c.iloc[0]), None) or [star.c.iloc[0], int(star["rank"].iloc[0]), 0, int(star.n.iloc[0]), round(star.lat.iloc[0], 4), round(star.lon.iloc[0], 4), h.name, star.hub.iloc[0], int(star.score.iloc[0])]
        best = [lead] + [r for r in best if r[0] not in (lead[0], root[lead[0]])]
        punch = [r for r in punch if r[0] != lead[0]]
        taken.add(i)
        cities.append({"id": i, "name": h.name, "state": h.state, "kind": "town", "region": REGION[h.state], "people": int(round(pop[folk].sum(), -3)),
                       "lat": h.lat, "lon": h.lon, "near": slug(f"{info.name[h.metro]}-{info.state[h.metro]}") if pd.notna(h.metro) else None, "part": part(h),
                       "photo": photos.get(i, {}).get("img"), "top": best[:9], "punch": punch, "all": every})
        names.pop(f"{h.name}, {h.state}", None)
    # What each part of the country stands out for, for the headings on the Cities page
    regions = {}
    code, where = tracts.geoid.str[:2].map(B.STATES).map(REGION).to_numpy(), rest.st.map(REGION).to_numpy()
    for s in dict.fromkeys(REGION.values()):
        _, _, strong, _ = view(np.flatnonzero(where == s), np.flatnonzero(code == s), hubs[hubs.state.map(REGION) == s])
        picked = []
        for i in sorted((i for i in strong if i not in NOISY and (not index[i].get("wider") or i == "sonoran")), key=lambda i: -strong[i]):
            if not any(root[i] == root[j] for j in picked):
                picked.append(i)
        regions[s] = picked[:4]
    dump = lambda p, d: (ROOT / p).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    dump("data/cities.json", cities)
    dump("data/city-names.json", names)
    dump("data/region-food.json", regions)
    dump("data/cuisine-cities.json", {c: [list(x[1:]) for x in sorted(v, reverse=True)[:5]] for c, v in known.items() if v})
    print(len(cities), "cities,", sum(c["kind"] == "town" for c in cities), "of them towns;", len(names), "other town names")


if __name__ == "__main__":
    main()
