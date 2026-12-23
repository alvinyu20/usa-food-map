"""Download how many people born in each country lived in every census tract ten years ago and today.

Usage: python scripts/fetch_change.py work
Writes work/born.parquet: year, lat, lon, metro, cuisine, people, moe (one row per tract and cuisine that isn't zero).
Compares two Census five-year surveys that share no years, ten years apart. The country of birth is used because that
question stayed the same; the ancestry and race questions changed in 2020. Puerto Ricans aren't immigrants, so they count by origin.
Countries that weren't listed separately ten years ago (Somalia, Senegal, Georgia, Azerbaijan, Bhutan, Algeria) are left out.
"""
import csv
import io
import json
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

import build_scores as B
from fetch_census import get

ROOT = B.ROOT
SITE = "https://www2.census.gov/programs-surveys/acs/summary_file"
GAZ = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{y}_Gazetteer/{y}_Gaz_tracts_national.zip"
STATES = dict(zip("""al ak az ar ca co ct de dc fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy""".split(),
                  """Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware DistrictOfColumbia Florida Georgia Hawaii Idaho Illinois Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska Nevada NewHampshire NewJersey NewMexico NewYork NorthCarolina NorthDakota Ohio Oklahoma Oregon Pennsylvania RhodeIsland SouthCarolina SouthDakota Tennessee Texas Utah Vermont Virginia Washington WestVirginia Wisconsin Wyoming""".split()))
SAME = {"Burma": "Burma (Myanmar)", "Macedonia": "North Macedonia (Macedonia)"}  # renamed since
BY_HAND = {"costa-rican-and-panamanian": ["Costa Rica", "Panama"], "gulf-and-saudi": ["Saudi Arabia", "Kuwait"], "puerto-rican": ["Puerto Rican"], "thai": ["Thailand"],
           "other-african": ["+Eastern Africa", "+Middle Africa", "+Southern Africa", "+Western Africa", "-Ethiopia", "-Eritrea"]}
SKIP = {"american", "british-german-and-nordic", "french", "pacific"}  # not scored on a community, or hardly listed


def groups(now, then):
    """Which countries stand for each cuisine, for those listed in both surveys."""
    out = {}
    for c in json.loads((ROOT / "cuisines.json").read_text())["cuisines"]:
        if c["id"] in SKIP and c["id"] != "pacific":
            continue
        pooled = []
        for p in [*c.get("parts", []), c]:
            names = BY_HAND.get(p["id"]) or [x["label_ends_with"].split("!!")[-1].strip(":") for x in p.get("community", []) if x["column"].startswith("B05006")]
            if p is c and c.get("group"):
                names = BY_HAND.get(c["id"]) or pooled
            names = [n for n in names if n.strip("+-") in now and n.strip("+-") in then]
            if names and p["id"] not in SKIP:
                out[p["id"]] = names
                pooled += names if p is not c else []
    return out


def points(year):
    z = zipfile.ZipFile(io.BytesIO(get(GAZ.format(y=year))))
    raw = z.read(z.namelist()[0]).decode("latin1")
    g = pd.read_csv(io.StringIO(raw), sep="|" if "|" in raw[:200] else "\t", dtype={"GEOID": str})
    g.columns = g.columns.str.strip()
    return g.set_index("GEOID")[["INTPTLAT", "INTPTLONG"]].set_axis(["lat", "lon"], axis=1)


def today(year):
    """{country: (people, margin)} as two tables indexed by tract."""
    labels = {k[:-1]: v["label"].split("!!")[-1].strip(":") for k, v in json.loads(get(f"https://api.census.gov/data/{year}/acs/acs5/groups/B05006.json"))["variables"].items()
              if k.startswith("B05006_") and k.endswith("E")}
    out = []
    for table, names in (("b05006", labels), ("b03001", {"B03001_005": "Puerto Rican"})):
        cols = {f"{k.split('_')[0]}_{m}{k.split('_')[1]}": (m, n) for k, n in names.items() for m in "EM"}
        t = pd.read_csv(io.BytesIO(get(f"{SITE}/{year}/table-based-SF/data/5YRData/acsdt5y{year}-{table}.dat")), sep="|", usecols=["GEO_ID", *cols], dtype={"GEO_ID": str}, encoding="utf-8-sig")
        t = t[t.GEO_ID.str.startswith("1400000US") & ~t.GEO_ID.str.startswith("1400000US72")]  # without Puerto Rico itself
        t.index = t.GEO_ID.str[9:]
        out.append((t[[c for c in cols if cols[c][0] == "E"]].rename(columns=lambda c: cols[c][1]), t[[c for c in cols if cols[c][0] == "M"]].rename(columns=lambda c: cols[c][1])))
    return [pd.concat([a[i] for a in out], axis=1) for i in (0, 1)]


def before(year):
    lookup = list(csv.reader(io.StringIO(get(f"{SITE}/{year}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt").decode("latin1"))))
    want = {}
    for table, keep in (("B05006", None), ("B03001", {"Puerto Rican"})):
        rows = [r for r in lookup if r[1] == table]
        start, seq = int(next(r[4] for r in rows if r[4].strip())), rows[0][2]
        named = [(int(r[3]), r[7].strip().strip(":")) for r in rows if r[3].strip().isdigit()]
        want[seq] = {start + line - 2: SAME.get(n, n) for line, n in named if not keep or n in keep}

    def state(s):
        base = f"{SITE}/{year}/data/5_year_seq_by_state/{STATES[s]}/Tracts_Block_Groups_Only"
        geo = pd.read_csv(io.BytesIO(get(f"{base}/g{year}5{s}.csv")), header=None, dtype=str, encoding="latin1", usecols=[2, 4, 48])
        geo = geo[geo[2] == "140"].set_index(4)[48].str[7:]
        two = []
        for seq, cols in want.items():
            z = zipfile.ZipFile(io.BytesIO(get(f"{base}/{year}5{s}{seq}000.zip")))
            pair = []
            for kind in "em":
                name = next(n for n in z.namelist() if n.startswith(kind))
                t = pd.read_csv(z.open(name), header=None, dtype={5: str}, usecols=[5, *cols], na_values=["."]).set_index(5)
                t = t[t.index.isin(geo.index)].rename(columns=cols)
                pair.append(t.set_index(geo.reindex(t.index).to_numpy()))
            two.append(pair)
        return [pd.concat([a[i] for a in two], axis=1) for i in (0, 1)]

    with ThreadPoolExecutor(4) as pool:
        all_ = list(pool.map(state, STATES))
    return [pd.concat([a[i] for a in all_]) for i in (0, 1)]


def main():
    year = json.loads((ROOT / "data/census/source.json").read_text()).get("year") if (ROOT / "data/census/source.json").exists() else 2024
    year = int(year or 2024)
    new, old = today(year), before(year - 10)
    use = groups(set(new[0]), set(old[0]))
    metros = pd.read_csv(ROOT / "data/census/metros.csv", dtype=str)
    county = dict(zip(metros.county, metros.cbsa))
    where = {year: points(year), year - 10: points(year - 10)}
    now = where[year]
    now["metro"] = now.index.str[:5].map(county)
    then = where[year - 10]
    then["metro"] = then.index.str[:5].map(county)
    ct = then.index.str.startswith("09")  # Connecticut swapped its counties for planning regions, so match by the nearest tract
    then.loc[ct, "metro"] = now.metro.to_numpy()[cKDTree(B.xyz(now.lat, now.lon)).query(B.xyz(then.lat[ct], then.lon[ct]))[1]]
    rows = []
    for y, (e, m) in ((year, new), (year - 10, old)):
        spot = where[y].reindex(e.index)
        print(y, len(e), "tracts,", int(spot.lat.isna().sum()), "without a location")
        for k, names in use.items():
            sign = [-1 if n[0] == "-" else 1 for n in names]
            cols = [n.strip("+-") for n in names]
            people = (e[cols].fillna(0) * sign).sum(axis=1).clip(lower=0)
            moe = np.sqrt((m[cols].fillna(0).clip(lower=0).where(e[cols].fillna(0) > 0, 0) ** 2).sum(axis=1))
            on = (people > 0) & spot.lat.notna()
            rows.append(spot[on].assign(year=y, cuisine=k, people=people[on].astype("int32"), moe=moe[on].astype("float32")))
        total = e[["Total"]].sum()
        print("  born abroad:", int(total.iloc[0]))
    d = pd.concat(rows, ignore_index=True)
    d[["lat", "lon"]] = d[["lat", "lon"]].astype("float32")
    for c in ("cuisine", "metro"):
        d[c] = d[c].astype("category")
    d.to_parquet(Path(sys.argv[1] if len(sys.argv) > 1 else "work") / "born.parquet", compression="zstd", index=False)
    t = d.pivot_table(index="cuisine", columns="year", values="people", aggfunc="sum", observed=True)
    t["ratio"] = t[year] / t[year - 10]
    print(t.sort_values("ratio").to_string())


if __name__ == "__main__":
    main()
