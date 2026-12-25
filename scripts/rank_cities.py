"""Rank the best food cities and metro areas in the US, by how many cuisines they do well and how well they do them.

Usage: python scripts/rank_cities.py      (after build_scores.py, whose saved results in work/maps it reads)
Writes data/city-scores.json: the score of every cuisine in every US city of 100,000 people or more.
build_site.py turns that and the metro area scores into the two lists.

Metro areas already have a score for every cuisine. This gives cities the same one, counted inside the city limits: half is
everyone from the culture and every restaurant in the city, half is its strongest cluster. Nothing in data/map changes.
"""
import json
import re

import geopandas as gpd
import h3
import numpy as np
import pandas as pd

import build_scores as B
import matches as M

PEOPLE = 100000
URL = "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_place_500k.zip"
ZIP = B.ROOT / "work/places/p.zip"
# The Strip and most of what has a Las Vegas address sits just outside the city limits
VEGAS = {"Paradise", "Spring Valley", "Winchester", "Enterprise", "Sunrise Manor", "Whitney"}
FIX = {"Urban Honolulu": "Honolulu", "Nashville-Davidson metropolitan government (balance)": "Nashville", "Louisville/Jefferson County metro government (balance)": "Louisville",
       "Indianapolis city (balance)": "Indianapolis", "Augusta-Richmond County consolidated government (balance)": "Augusta", "Athens-Clarke County unified government (balance)": "Athens"}


def city_limits():
    """The Census map of city limits. Downloaded once."""
    if not ZIP.exists():
        import requests
        ZIP.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(URL, timeout=300)
        r.raise_for_status()
        ZIP.write_bytes(r.content)
    shapes = gpd.read_file(ZIP)
    shapes = shapes[shapes.STATEFP != "72"]
    shapes["name"] = [FIX.get(n, FIX.get(f, n)) for n, f in zip(shapes.NAME, shapes.NAMELSAD)]
    shapes.loc[(shapes.STUSPS == "NV") & shapes.name.isin(VEGAS), "name"] = "Las Vegas"
    return shapes.dissolve(["name", "STUSPS"], as_index=False)[["name", "STUSPS", "geometry"]].to_crs(4326)


def main():
    shapes = city_limits()

    def inside(lat, lon):
        """Which city each point is in, or -1."""
        at = gpd.GeoDataFrame(geometry=gpd.points_from_xy(lon, lat), crs=4326)
        hit = at.sjoin(shapes, predicate="within")
        return hit[~hit.index.duplicated()].index_right.reindex(at.index).fillna(-1).astype(int).to_numpy()

    config = json.loads((B.ROOT / "cuisines.json").read_text())["cuisines"]
    tracts = pd.read_parquet(B.ROOT / "data/census/tracts.parquet")
    tracts = tracts[~tracts.geoid.str.startswith("72")].reset_index(drop=True)
    rest = M.clean(config)[0]
    home, place = inside(tracts.lat, tracts.lon), inside(rest.lat, rest.lon)
    people = pd.Series(tracts.B01003_001E.to_numpy(float)).groupby(home).sum()
    big = np.array(sorted(k for k, n in people.items() if k >= 0 and n >= PEOPLE))

    def total(v, by):
        ok = np.isin(by, big)
        return np.bincount(np.searchsorted(big, by[ok]), np.asarray(v, float)[ok], len(big))

    pop, every = total(tracts.B01003_001E, home), total(np.ones(len(rest)), place)
    ids = [p["id"] for p in M.everything(config)]
    saved = {i: np.load(B.MAPS / f"{i}.npz") for i in ids}
    cells = np.unique(np.concatenate([d["cell"] for d in saved.values()]))
    where = inside(*np.array([h3.cell_to_latlng(x) for x in cells]).T)
    scores = {}
    for i, d in saved.items():
        peak = json.loads((B.ROOT / f"data/map/{i}.json").read_text())["peak"] / 100
        folk, places = total(d["folk"], home), total(d["w"], place[d["place"]])
        supp = B.signal(places, places / np.maximum(every, 300), 1.5 if d["estimate"] else 5, B.METRO_W)
        comm = B.signal(folk, folk / np.maximum(pop, 50000), 1000, B.METRO_W) if d["counted"] else supp
        wide = np.sqrt(np.maximum(comm, 0) * np.maximum(supp, 0))
        best = pd.Series(d["score"]).groupby(where[np.searchsorted(cells, d["cell"])]).max().reindex(big).fillna(0).to_numpy()
        score = 50 * wide / max(wide.max(), 1e-9) + 50 * best / max(best.max(), 1e-9)
        score[places < (3 if d["many"] > 100 else 1)] = 0
        scores[i] = np.round(score, 1) * peak
    out = []
    for n, k in enumerate(big):
        at = shapes.geometry[k].representative_point()
        out.append({"id": f"{re.sub(r'[^a-z0-9]+', '-', B.plain(shapes.name[k])).strip('-')}-{shapes.STUSPS[k].lower()}", "name": shapes.name[k], "state": shapes.STUSPS[k], "people": int(people[k]),
                    "lat": round(float(at.y), 4), "lon": round(float(at.x), 4), "scores": {i: round(float(s[n]), 1) for i, s in scores.items() if s[n] >= 20}})
    (B.ROOT / "data/city-scores.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "cities scored on", len(ids), "cuisines")


if __name__ == "__main__":
    main()
