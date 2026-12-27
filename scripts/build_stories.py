"""Put how each food scene got started onto the maps and city pages, from data/stories.txt.

Usage: python scripts/build_stories.py   (after build_extras.py, before build_site.py)
Every map gets one story for the whole US ("story"). Areas get their own only where the reason is known. Text is [story, source, trail].
It also lists the other foods that are strong in each area, so people can switch food without leaving a place.
"""
import json
import re

import pandas as pd
from scipy.spatial import cKDTree

import build_scores as B
from stories import stories

ROOT = B.ROOT
REGIONAL = {"chinese", "japanese", "vietnamese", "thai", "filipino", "indian", "italian", "mexican", "brazilian"}  # regions of one country are kin
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", B.plain(s)).strip("-")


def read():
    """What to say about each cuisine and each place, as [text, source, trail], where people came from, and the short version as [[when, what], ...]."""
    us, local = {}, {}
    for s in stories():
        entry = [s["text"], None if s["source"] == "-" else s["source"], *s["trails"]], s["home"] or None, s["short"]
        for k in s["who"]:
            for p in s["places"]:
                if p == "*":
                    us[k] = entry
                else:
                    local[k, p[6:] if p.startswith("metro:") else slug(p), p.startswith("metro:")] = entry
    return us, local


def tell(at, entry):
    """Give a map or a place its story, and drop an old one."""
    for key, value in zip(("story", "route", "brief"), entry or (None, None, None)):
        at.pop(key, None)
        if value:
            at[key] = value


def neighbors(maps, config, cities):
    """Other foods that are strong in the same place: [cuisine, area, score], best first."""
    parent = {p["id"]: c["id"] for c in config for p in c.get("parts", [])}
    grouped = {c["id"] for c in config if c.get("group")} | {"american"}
    plain_ones = [k for k in maps if k not in grouped and parent.get(k) not in REGIONAL]
    trees = {k: (cKDTree(B.xyz([h["lat"] for h in maps[k]["hubs"]], [h["lon"] for h in maps[k]["hubs"]])), maps[k]["hubs"]) for k in plain_ones if maps[k]["hubs"]}
    whole = {c["id"]: c.get("all", []) for c in cities if c["kind"] == "metro"}
    for k, d in maps.items():
        up = parent.get(k)
        kin = {k, up} | {p for p, c in parent.items() if c == k} | ({p for p, c in parent.items() if c == up} if up in REGIONAL else set())
        for h in d["hubs"]:
            found, p = [], B.xyz([h["lat"]], [h["lon"]])[0]
            for other, (tree, hubs) in trees.items():
                if other in kin:
                    continue
                here = tree.query_ball_point(p, 1.609 * max(3, min(h.get("miles", 3) * .6, 12)))
                if here:
                    x = next((hubs[i] for i in sorted(here) if hubs[i]["id"] == h["id"] and hubs[i]["score"] >= 40), hubs[min(here)])  # the same place if it is ranked, else the best one close by
                    if x["score"] >= 40:
                        found.append([other, x["id"], round(x["score"])])
            h["also"] = sorted(found, key=lambda r: -r[2])[:8]
        for h in d["metros"]:
            h["also"] = [[r[0], r[3], r[1]] for r in whole.get(h["id"][6:], []) if r[0] not in kin and r[0] in trees and r[1] >= 40][:8]


def main():
    us, local = read()
    config = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    parent = {p["id"]: c["id"] for c in config for p in c.get("parts", [])}
    index = [m["id"] for m in json.loads((ROOT / "data/map/index.json").read_text())]
    cities = json.loads((ROOT / "data/cities.json").read_text())
    metros = [c for c in cities if c["kind"] == "metro"]
    known = {c["id"] for c in cities}
    bad = {k[0] for k in local} | set(us)
    assert not (bad - set(index)), f"no such map: {bad - set(index)}"
    assert not (gone := {k[1] for k in local if k[2]} - known), f"no such metro: {gone}"
    # A town belongs to the metro area its closest census tract is in
    t = pd.read_parquet(ROOT / "data/census/tracts.parquet", columns=["geoid", "lat", "lon"]).dropna(subset=["lat"])
    m = pd.read_csv(ROOT / "data/census/metros.csv", dtype=str)
    t["metro"] = t.geoid.astype(str).str[-11:-6].map(dict(zip(m.county, m.cbsa)))
    tree, seat = cKDTree(B.xyz(t.lat, t.lon)), {}
    for c in metros:  # the census code of each metro is the one around its middle
        seat[t.metro.iloc[tree.query(B.xyz([c["lat"]], [c["lon"]]))[1][0]]] = c["id"]
    at = lambda h: seat.get(t.metro.iloc[tree.query(B.xyz([h["lat"]], [h["lon"]]))[1][0]])
    used, by_city = set(), {}

    def story(k, place, metro):
        for key in ((k, place, False), (k, metro, True)):
            if key in local:
                used.add(key)
                return local[key]
        return None

    maps = {k: json.loads((ROOT / f"data/map/{k}.json").read_text()) for k in index}
    neighbors(maps, config, cities)
    for k in index:
        path = ROOT / f"data/map/{k}.json"
        d = maps[k]
        assert k in us, f"{k} has no story of its own in data/stories.txt"  # never borrowed: Guangdong's story says nothing about Beijing
        tell(d, us[k])
        for h in d["hubs"]:
            h["_"] = at(h)
            tell(h, story(k, slug(f"{h['name']} {h['state']}"), h["_"]))
        for h in d["metros"]:
            here = h["id"][6:]
            best = next((x for x in d["hubs"] if x["_"] == here and x.get("story")), None)
            tell(h, local.get((k, here, True)) or (best and (best["story"], best.get("route"), best["brief"])))
        for h in d["hubs"]:
            if h.get("story"):
                by_city.setdefault(h["_"], {}).setdefault(h["story"][0], []).append((-h["score"], k, h["story"], h["brief"][0]))
                by_city.setdefault(slug(f"{h['name']} {h['state']}"), {}).setdefault(h["story"][0], []).append((-h["score"], k, h["story"], h["brief"][0]))
            del h["_"]
        path.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    for c in cities:
        c.pop("stories", None)
        # Tell each story once: under the country (Chinese, not Sichuan), but not under a mixed group (Yemeni, not Middle Eastern)
        rank = lambda k: 0 if k in REGIONAL else 2 if parent.get(k) in REGIONAL or k in parent.values() else 1
        own = [min(v, key=lambda r: (rank(r[1]), r[0])) for v in by_city.get(c["id"], {}).values()]
        own = sorted(r for r in own if -r[0] >= 40)[:6]
        if own:
            c["stories"] = [[k, brief, *s[:2]] for _, k, s, brief in own]
    (ROOT / "data/cities.json").write_text(json.dumps(cities, ensure_ascii=False, separators=(",", ":")))
    print(len(us), "US stories,", len(local), "local;", sum("stories" in c for c in cities), "cities; never matched:", sorted(set(local) - used))


if __name__ == "__main__":
    main()
