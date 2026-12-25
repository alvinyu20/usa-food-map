"""Rank the best food cities and metro areas in the US, by how many cuisines they do well and how well they do them.

Usage: python scripts/rank_cities.py work/us_food.parquet work/places/p.zip      (after build_scores.py)
p.zip is the Census map of city limits: https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_place_500k.zip
Writes data/city-scores.json: the score of every cuisine in every US city of 100,000 people or more.
build_site.py turns that and the metro area scores into the two lists.

Metro areas already have a score for every cuisine. This gives cities the same one, counted inside the city limits: half is
everyone from the culture and every restaurant in the city, half is its strongest cluster. Nothing in data/map changes.
"""
import json
import re
import sys

import geopandas as gpd
import numpy as np
import pandas as pd

import build_scores as B

PEOPLE = 100000
# The Strip and most of what has a Las Vegas address sits just outside the city limits
VEGAS = {"Paradise", "Spring Valley", "Winchester", "Enterprise", "Sunrise Manor", "Whitney"}
FIX = {"Urban Honolulu": "Honolulu", "Nashville-Davidson metropolitan government (balance)": "Nashville", "Louisville/Jefferson County metro government (balance)": "Louisville",
       "Indianapolis city (balance)": "Indianapolis", "Augusta-Richmond County consolidated government (balance)": "Augusta", "Athens-Clarke County unified government (balance)": "Athens"}


class Found(Exception):
    pass


def main():
    shapes = gpd.read_file(sys.argv[2])
    shapes = shapes[shapes.STATEFP != "72"]
    shapes["name"] = [FIX.get(n, FIX.get(f, n)) for n, f in zip(shapes.NAME, shapes.NAMELSAD)]
    shapes.loc[(shapes.STUSPS == "NV") & shapes.name.isin(VEGAS), "name"] = "Las Vegas"
    shapes = shapes.dissolve(["name", "STUSPS"], as_index=False)[["name", "STUSPS", "geometry"]].to_crs(4326)

    def inside(lat, lon):
        """Which city each point is in, or -1."""
        at = gpd.GeoDataFrame(geometry=gpd.points_from_xy(lon, lat), crs=4326)
        hit = at.sjoin(shapes, predicate="within")
        return hit[~hit.index.duplicated()].index_right.reindex(at.index).fillna(-1).astype(int).to_numpy()

    memo = {}

    def cities(df, c, mine, tracts, rest, parts=()):
        if not memo:
            memo["tract"], memo["rest"] = PLACED
        t, r = memo["tract"], memo["rest"][mine.index]
        group, born = B.columns(c, "group"), B.columns(c, "born")
        a, b = tracts[group].sum(axis=1), tracts[born or group].sum(axis=1)
        people = (a + (a.sum() / max(b.sum(), 1) if c.get("balance") else 1) * b).to_numpy(float)
        total = lambda v, by: np.bincount(np.searchsorted(BIG, by[np.isin(by, BIG)]), np.asarray(v, float)[np.isin(by, BIG)], len(BIG))
        folk, pop = total(people, t), total(tracts.B01003_001E, t)
        places, every = total(mine.w, r), total(np.ones(len(rest)), memo["rest"])
        supp = B.signal(places, places / np.maximum(every, 300), 1.5 if "estimate" in c else 5, B.METRO_W)
        comm = B.signal(folk, folk / np.maximum(pop, 50000), 1000, B.METRO_W) if people.any() and not c.get("supply_only") else supp
        wide = np.sqrt(np.maximum(comm, 0) * np.maximum(supp, 0))
        good = df[df.score >= 5]
        spot = inside(good.lat, good.lon)
        best = pd.Series(good.score.to_numpy()).groupby(spot).max().reindex(BIG).fillna(0).to_numpy()
        score = 50 * wide / max(wide.max(), 1e-9) + 50 * best / max(best.max(), 1e-9)
        score[places < (3 if len(mine) > 100 else 1)] = 0
        raise Found(c["id"], np.round(score, 1).tolist())

    build = B.build

    def only(*a):
        try:
            build(*a)
        except Found as f:
            return f.args

    def finish(cfg, found):
        peak = {i: json.loads((B.ROOT / f"data/map/{i}.json").read_text())["peak"] / 100 for i, _ in found}
        out = [{"id": f"{re.sub(r'[^a-z0-9]+', '-', B.plain(shapes.name[k])).strip('-')}-{shapes.STUSPS[k].lower()}", "name": shapes.name[k], "state": shapes.STUSPS[k], "people": int(POP[k]),
                "lat": round(float(shapes.geometry[k].representative_point().y), 4), "lon": round(float(shapes.geometry[k].representative_point().x), 4),
                "scores": {i: round(s[n] * peak[i], 1) for i, s in found if s[n] * peak[i] >= 20}} for n, k in enumerate(BIG)]
        (B.ROOT / "data/city-scores.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
        print(len(out), "cities scored on", len(found), "cuisines")
        raise SystemExit  # stop before anything in data/map is touched

    reach = B.reach_of

    def ready(tracts, rest):
        global PLACED, BIG, POP
        PLACED = inside(tracts.lat, tracts.lon), inside(rest.lat, rest.lon)
        POP = pd.Series(tracts.B01003_001E.to_numpy(float)).groupby(PLACED[0]).sum()
        BIG = np.array(sorted(k for k, n in POP.items() if k >= 0 and n >= PEOPLE))
        print(len(BIG), "cities", flush=True)
        return reach(tracts, rest)

    B.find_hubs, B.build, B.one_scale, B.reach_of = cities, only, finish, ready
    B.main()


if __name__ == "__main__":
    main()
