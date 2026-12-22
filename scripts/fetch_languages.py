"""Count who speaks which language at home, for the regional cuisines the Census has no ethnic group for.

Tract tables only name big languages. The survey's anonymous person records (PUMS) name far more, such as
Min Nan (Hokkien), Gujarati and Ilocano, for areas of about 100,000 people called PUMAs.
Writes data/census/languages.parquet (people per language and PUMA), birthplaces too, and
data/census/puma.parquet (which PUMA each tract is in).
"""
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "census"
BASE = "https://www2.census.gov/programs-surveys/acs"
LINK = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/2020_Census_Tract_to_2020_PUMA.txt"

CHINESE = ["Chinese", "Mandarin", "Cantonese", "Min Nan Chinese"]
MIX = {"Chinese speakers born in Southeast Asia": (CHINESE, ["Vietnam", "Cambodia", "Thailand", "Laos"]),
       "Bengali speakers born in India": (["Bengali"], ["India"]),
       "Punjabi speakers born in India": (["Punjabi"], ["India"])}


def open_url(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "usa-food-map (personal project)"}), timeout=600)


def main():
    year = int(sys.argv[1]) if len(sys.argv) > 1 else json.loads((OUT / "source.json").read_text())["year"]
    words = {}
    for line in open_url(f"{BASE}/tech_docs/pums/data_dict/PUMS_Data_Dictionary_{year - 4}-{year}.csv").read().decode("latin1").splitlines():
        m = re.match(r'VAL,(LANP|POBP|ANC1P),\w,\d+,"?0*(\d+)"?,"?0*\d+"?,"?(.*?)"?$', line)
        if m:
            words.setdefault(m[1], {})[int(m[2])] = m[3].replace('""', '"')
    print({k: len(v) for k, v in words.items()}, flush=True)
    big = ROOT / "work" / "csv_pus.zip"
    big.parent.mkdir(exist_ok=True)
    with open_url(f"{BASE}/data/pums/{year}/5-Year/csv_pus.zip") as r, open(big, "wb") as f:
        while block := r.read(1 << 24):
            f.write(block)
    print(f"{big.stat().st_size / 1e9:.1f} GB", flush=True)
    sums, everyone, used = [], 0, 0
    with zipfile.ZipFile(big) as z:
        for name in (n for n in z.namelist() if n.lower().endswith(".csv")):
            head = pd.read_csv(z.open(name), nrows=0).columns
            state, puma = next(c for c in ("STATE", "ST") if c in head), next(c for c in ("PUMA20", "PUMA") if c in head)
            print(name, state, puma, [c for c in head if "PUMA" in c], flush=True)
            for part in pd.read_csv(z.open(name), usecols=[state, puma, "PWGTP", "LANP", "POBP", "ANC1P", "ANC2P"], chunksize=1_000_000):
                everyone += part.PWGTP.sum()
                part = part[part[puma] > 0]  # the older years of the survey use the 2010 areas
                used += part.PWGTP.sum()
                at = part[state] * 100000 + part[puma]
                # Languages spoken by people born somewhere in particular, which says more than either alone
                name = lambda col: part[col].map(lambda c: words[col].get(int(c), "") if c == c else "")
                spoken, born = name("LANP"), name("POBP")
                for code, (langs, places) in enumerate(MIX.values()):
                    pick = spoken.isin(langs) & born.isin(places)
                    sums.append(part.PWGTP[pick].groupby(at[pick].rename("puma")).sum().rename("people").reset_index().assign(kind="MIX", code=code))
                for kind, col in (("LANP", "LANP"), ("POBP", "POBP"), ("ANC1P", "ANC1P"), ("ANC1P", "ANC2P")):
                    sums.append(part.PWGTP.groupby([at.rename("puma"), part[col].rename("code")]).sum().rename("people").reset_index().assign(kind=kind))
    big.unlink()
    d = pd.concat(sums).groupby(["kind", "code", "puma"], as_index=False).people.sum()
    d["people"] = (d.people * everyone / used).round().astype("int32")
    words["MIX"] = dict(enumerate(MIX))
    d["name"] = [words.get(k, {}).get(int(c), str(int(c))) for k, c in zip(d.kind, d.code)]
    print("share of the survey used", round(used / everyone, 3), "people", everyone)
    d[["kind", "name", "puma", "people"]].astype({"kind": "category", "name": "category", "puma": "int32"}).to_parquet(OUT / "languages.parquet", compression="zstd", compression_level=19, index=False)
    link = pd.read_csv(open_url(LINK), dtype=str, encoding="utf-8-sig")
    pd.DataFrame({"geoid": link.STATEFP + link.COUNTYFP + link.TRACTCE, "puma": (link.STATEFP + link.PUMA5CE).astype(int)}).to_parquet(OUT / "puma.parquet", compression="zstd", index=False)
    total = d.groupby(["kind", "name"]).people.sum().sort_values(ascending=False)
    total.reset_index().to_csv(ROOT / "work" / "languages.csv", index=False)
    print(total["LANP"].head(140).to_string())


if __name__ == "__main__":
    main()
