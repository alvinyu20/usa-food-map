"""Download the Census tables the map needs. Uses the public bulk files, so no API key.

Writes data/census/tracts.parquet: one row per census tract with its location, population and
the columns for every group. Which columns to pull is set in cuisines.json.
"""
import datetime
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "census"
YEAR = 0  # set in main()
labels_seen = {}
META = "https://api.census.gov/data/{y}/acs/acs5/groups/{t}.json"
SF = ("https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF/"
      "data/5YRData/acsdt5y{y}-{t}.dat")
GAZ = ("https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{y}_Gazetteer/"
       "{y}_Gaz_{k}_national.zip")
TRACT = "1400000US"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "usa-food-map (personal project)"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    print(f"{len(data) / 1e6:8.1f} MB  {url}", flush=True)
    return data


def table(name, columns):
    """The wanted columns of one ACS table, for every tract. Bulk files call B02018_019E B02018_E019."""
    bulk = {f"{c.split('_')[0]}_{c[-1]}{c.split('_')[1][:-1]}": c for c in columns}
    t = pd.read_csv(io.BytesIO(get(SF.format(y=YEAR, t=name.lower()))), sep="|", encoding="utf-8-sig",
                    usecols=["GEO_ID", *bulk], dtype={"GEO_ID": str})
    t = t[t.GEO_ID.str.startswith(TRACT)]
    if t.empty:
        raise SystemExit(f"{name} has no census tracts in {YEAR}")
    return t.assign(GEO_ID=t.GEO_ID.str[len(TRACT):]).set_index("GEO_ID").rename(columns=bulk)


def places():
    z = zipfile.ZipFile(io.BytesIO(get(GAZ.format(y=YEAR, k="tracts"))))
    raw = z.read(z.namelist()[0]).decode("utf-8-sig")
    g = pd.read_csv(io.StringIO(raw), sep="|" if "|" in raw[:200] else "\t", dtype={"GEOID": str})
    g.columns = g.columns.str.strip()
    return g.set_index("GEOID")[["INTPTLAT", "INTPTLONG"]].set_axis(["lat", "lon"], axis=1)


def newest_year():
    for y in range(datetime.date.today().year, 2020, -1):
        try:
            get(META.format(y=y, t="B01003"))
            return y
        except urllib.error.HTTPError:
            continue
    raise SystemExit("No ACS 5-year release found")


def actual_column(column, ending):
    """Column numbers can move between years, so find the column by its label."""
    table = column.split("_")[0]
    if table not in labels_seen:
        labels_seen[table] = json.loads(get(META.format(y=YEAR, t=table)))["variables"]
    labels = labels_seen[table]
    hits = [k for k, v in labels.items() if k.endswith("E") and not k.endswith("EA")
            and v["label"].startswith("Estimate") and v["label"].endswith(ending)]
    if len(hits) != 1:
        raise SystemExit(f"{table}: expected one column ending {ending!r}, found {hits}")
    return hits[0]


def main():
    global YEAR
    YEAR = int(sys.argv[1]) if len(sys.argv) > 1 else newest_year()
    cuisines = json.loads((ROOT / "cuisines.json").read_text())["cuisines"]
    rename = {"B01003_001E": "B01003_001E"}  # column this year -> name used in the CSV
    for c in cuisines:
        for g in [g for x in (c, *c.get("parts", [])) for g in x.get("community", [])]:
            now = actual_column(g["column"], g["label_ends_with"])
            rename[now] = g["column"]
            if g["kind"] == "group":  # margins are only shown for the group itself
                rename[now[:-1] + "M"] = g["column"][:-1] + "M"
    by_table = {}
    for col in rename:
        by_table.setdefault(col.split("_")[0], []).append(col)
    data = places().join([table(t, cols) for t, cols in by_table.items()], how="inner")
    for col in rename:
        if col.endswith("M"):
            # Adding up the margin of every empty tract would make a sum look far less certain than it is
            data.loc[data[col[:-1] + "E"].fillna(0) == 0, col] = 0
    counts = data[list(rename)].fillna(0).clip(lower=0).astype("int32").rename(columns=rename)
    out = pd.concat([data[["lat", "lon"]].astype("float32"), counts], axis=1).rename_axis("geoid").reset_index()
    OUT.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT / "tracts.parquet", compression="zstd", compression_level=19, index=False)
    print(len(out), "tracts,", len(rename), "columns")
    (OUT / "source.json").write_text(json.dumps(
        {"dataset": f"American Community Survey 5-year, {YEAR - 4}-{YEAR}", "year": YEAR}, indent=1))


if __name__ == "__main__":
    main()
