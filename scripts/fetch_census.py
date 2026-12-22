"""Download the Census tables the map needs. Uses the public bulk files, so no API key.

Writes small CSVs to data/census/:
  tracts.csv    one row per census tract: location, population, columns per group
  counties.csv  same for counties
Which columns to pull is set in cuisines.json.
"""
import csv
import datetime
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "census"
YEAR = 0  # set in main()
labels_seen = {}
META = "https://api.census.gov/data/{y}/acs/acs5/groups/{t}.json"
SF = ("https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF/"
      "data/5YRData/acsdt5y{y}-{t}.dat")
GAZ = ("https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{y}_Gazetteer/"
       "{y}_Gaz_{k}_national.zip")
LEVELS = {"0500000US": "counties", "1400000US": "tracts"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "usa-food-map (personal project)"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    print(f"{len(data) / 1e6:8.1f} MB  {url}", flush=True)
    return data


def table_rows(table, columns):
    """Yield (level, geoid, [values]) from a pipe-delimited ACS table file."""
    text = io.TextIOWrapper(io.BytesIO(get(SF.format(y=YEAR, t=table.lower()))), "utf-8-sig")
    reader = csv.reader(text, delimiter="|")
    head = next(reader)
    # B02018_019E in the API is B02018_E019 in the bulk files
    names = [f"{c.split('_')[0]}_{c[-1]}{c.split('_')[1][:-1]}" for c in columns]
    pos = [head.index(n) for n in names]
    for row in reader:
        level = LEVELS.get(row[0][:9])
        if level:
            yield level, row[0][9:], [row[p] for p in pos]


def gazetteer(kind):
    z = zipfile.ZipFile(io.BytesIO(get(GAZ.format(y=YEAR, k=kind))))
    text = z.read(z.namelist()[0]).decode("utf-8-sig").splitlines()
    sep = "|" if "|" in text[0] else "\t"
    head = [h.strip() for h in text[0].split(sep)]
    for line in text[1:]:
        r = dict(zip(head, [v.strip() for v in line.split(sep)]))
        yield r["GEOID"], r["INTPTLAT"], r["INTPTLONG"], r["ALAND"], r.get("NAME", "")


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
    wanted = list(rename)
    by_table = {}
    for col in wanted:
        by_table.setdefault(col.split("_")[0], []).append(col)

    data = {"counties": {}, "tracts": {}}
    for table, cols in by_table.items():
        for level, geoid, vals in table_rows(table, cols):
            data[level].setdefault(geoid, {}).update(zip(cols, vals))

    OUT.mkdir(parents=True, exist_ok=True)
    for level in data:
        n = 0
        with open(OUT / f"{level}.csv", "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["geoid", "lat", "lon", "aland", "name", *rename.values()])
            for geoid, lat, lon, aland, name in gazetteer(level):
                row = data[level].get(geoid)
                if row:
                    # Zeros are left blank to keep the file small. So are their margins: adding up the
                    # margin of every empty tract would make a sum look far less certain than it is
                    vals = ["" if row.get(c[:-1] + "E") in ("0", "", None) else row[c] for c in wanted]
                    w.writerow([geoid, lat, lon, aland, name, *vals])
                    n += 1
        print(level, n, "rows written;", len(data[level]), "in ACS")
    (OUT / "source.json").write_text(json.dumps(
        {"dataset": f"American Community Survey 5-year, {YEAR - 4}-{YEAR}", "year": YEAR}, indent=1))


if __name__ == "__main__":
    main()
