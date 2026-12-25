"""Decide which restaurant counts for which cuisine, once, and write down why.

Usage: python scripts/matches.py               (update.py runs it)
       python scripts/matches.py "milano"      (look up restaurants by name, and what each one counts as)
Writes data/matches.parquet: one line for each restaurant and cuisine, with "row" (its line in data/source/restaurants.parquet) and
"why", a sum of the numbers below. Scores, city pages and rankings all read it, so they can't disagree.
Cuisines whose rules haven't changed keep the lines they had. data/traps.txt lists names that have fooled the rules before, and
a rule that falls for one again stops everything.
"""
import hashlib
import inspect
import json
import re
import sys

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import build_scores as B

TAG, NAME, LABEL, DISH, NEAR, STATE, SHARED = 1, 2, 4, 8, 16, 32, 64
WHY = {TAG: "its kind in the data", NAME: "its name", LABEL: "an outside label or its menu", DISH: "a dish on its website",
       NEAR: "a common name, so only near the community", STATE: "its state", SHARED: "a wider kind, shared with other cuisines"}
SURE = TAG | NAME | LABEL
FILE = B.ROOT / "data/matches.parquet"
CLEAN = B.ROOT / "work/clean.parquet"
RULE = ("id", "restaurant_tags", "name_pattern", "not", "not_tags", "only_tags", "no_labels", "loose_pattern", "also_in", "shared_tags", "shared_with")


def digest(*things):
    h = hashlib.sha1()
    for x in things:
        h.update(x if isinstance(x, bytes) else repr(x).encode())
    return h.hexdigest()[:16]


def reasons(c, rest):
    """Why each restaurant counts for this cuisine, as a sum of TAG, NAME, LABEL and so on. 0 means it doesn't."""
    kinds, none = rest.path + rest.alts, np.zeros(len(rest), bool)
    near = lambda tags: none if not tags else np.logical_or.reduce([
        (rest.path.str.endswith(f"/{t[1:]}/") if t[0] == "=" else  # a leading = means exactly this kind
         rest.path.str.contains(f"/{t}/", regex=False) | rest.alts.str.contains(f"|{t}|", regex=False)).to_numpy() for t in tags])
    says = lambda p: rest.plain.str.contains(p, regex=True).to_numpy() if p else none
    has = lambda col: rest[col].str.contains(f"|{c['id']}|", regex=False).to_numpy()
    ok = ~rest.chain.to_numpy()
    if c.get("only_tags"):  # names that only count at the right kind of place, such as Golden Dragon at a Chinese restaurant
        ok &= kinds.str.contains("|".join(c["only_tags"]), regex=True).to_numpy()
    if c.get("not"):  # names that look right but mean something else, such as Korean barbecue
        ok &= ~says(c["not"])
    if c.get("not_tags"):
        ok &= ~kinds.str.contains("|".join(c["not_tags"]), regex=True).to_numpy()
    why = TAG * near(c["restaurant_tags"]) + NAME * says(c["name_pattern"]) + LABEL * (none if c.get("no_labels") else has("labels"))
    why = why + DISH * ((why > 0) & has("cooks"))  # one dish backs up a name, but proves little alone
    if c.get("loose_pattern"):  # Hunan Wok is a name found in every town, but near many Chinese families it more likely means it
        why = why + NEAR * ((why == 0) & says(c["loose_pattern"]))
    for state, tags in c.get("also_in", {}).items():  # New Mexico's Mexican restaurants mostly cook New Mexican food
        why = why + STATE * ((why == 0) & (rest.region.fillna("").str[-2:] == state).to_numpy() & near(tags))
    return np.where(ok, why, 0).astype("uint8")


def everything(cfg):
    return [p for c in cfg for p in (c, *c.get("parts", []))]


def clean(cfg):
    """The cleaned restaurants with their labels. Kept in work/, because reading them takes half a minute. Returns them and what they were made from."""
    files = [B.SOURCE, B.ROOT / "chains.txt", *sorted((B.ROOT / "data/labels").glob("*.parquet"))]
    tree = [(c["id"], [p["id"] for p in c.get("parts", [])]) for c in cfg]
    key = digest(*(f.read_bytes() for f in files), tree, B.FAMILY, B.MIN_CONF, *(inspect.getsource(f) for f in (B.load_restaurants, B.load_source, B.add_labels, B.plain, B.xyz)))
    if CLEAN.exists() and (pq.read_schema(CLEAN).metadata or {}).get(b"key") == key.encode():
        return pd.read_parquet(CLEAN), key
    rest = B.add_labels(B.load_restaurants().reset_index(drop=True), cfg)
    CLEAN.parent.mkdir(exist_ok=True)
    t = pa.Table.from_pandas(rest, preserve_index=False)
    pq.write_table(t.replace_schema_metadata({**(t.schema.metadata or {}), b"key": key.encode()}), CLEAN, compression="zstd")
    return rest, key


class Matches:
    """data/matches.parquet, lined up with the cleaned restaurants."""

    def __init__(self, rest, table=None):
        d = table if table is not None else pd.read_parquet(FILE)
        at = pd.Series(np.arange(len(rest)), index=rest.row.to_numpy())
        self.size, self.by = len(rest), {i: (at.reindex(g.row).to_numpy(int), g.why.to_numpy()) for i, g in d.groupby("cuisine", observed=True)}

    def get(self, i, why=SURE):
        """Which restaurants count for this cuisine for any of these reasons."""
        out = np.zeros(self.size, bool)
        if i in self.by:
            rows, w = self.by[i]
            out[rows[(w & why) > 0]] = True
        return out


def traps(cfg):
    """Names that fooled a rule before. Returns the ones that do so now."""
    rules, wrong, count = {c["id"]: c for c in everything(cfg)}, [], 0
    for n, line in enumerate((B.ROOT / "data/traps.txt").read_text().splitlines(), 1):
        if not line.strip() or line[0] == "#":
            continue
        want, cuisine, names = (x.strip() for x in line.split("|", 2))
        if cuisine not in rules or want not in ("yes", "no", "near"):
            raise SystemExit(f"data/traps.txt line {n}: can't read {line!r}")
        for name in names.split(";"):
            name, _, kind = (x.strip(" )") for x in name.partition("("))
            text = B.plain(name)
            row = pd.DataFrame([{"plain": text, "path": f"/food_and_drink/{kind or 'restaurant'}/", "alts": "||", "region": "US-XX", "labels": "", "cooks": "",
                                 "chain": bool(B.CHAINS.search(re.sub(r"[^a-z0-9]+", " ", text).strip()))}])
            w = int(reasons(rules[cuisine], row)[0])
            got = "yes" if w & SURE else "near" if w & NEAR else "no"
            count += 1
            if got != want:
                wrong.append(f"{name}{f' ({kind})' if kind else ''}: {rules[cuisine]['name']} says {got}, should be {want}")
    return wrong, count


def build(cfg, rest, key):
    """Work out the lines, keeping the old ones for every cuisine whose rules are the same."""
    code, old, had = inspect.getsource(reasons), None, {}
    if FILE.exists():
        meta = pq.read_schema(FILE).metadata or {}
        had = json.loads(meta.get(b"rules", b"{}"))
        old = dict(list(pd.read_parquet(FILE).groupby("cuisine", observed=True))) if had else {}
    rules = {c["id"]: digest(key, code, [(k, c.get(k)) for k in RULE]) for c in everything(cfg)}
    lines, fresh = {}, []
    for c in everything(cfg):
        i = c["id"]
        if had.get(i) == rules[i]:
            lines[i] = old.get(i, pd.DataFrame({"row": [], "why": []}))[["row", "why"]].assign(why=lambda d: d.why.astype("uint8") & ~np.uint8(SHARED))[lambda d: d.why > 0]
        else:
            w = reasons(c, rest)
            at = np.flatnonzero(w)
            lines[i] = pd.DataFrame({"row": rest.row.to_numpy()[at], "why": w[at]})
            fresh.append(i)
    # Places tagged only African could belong to several categories, so they are up for sharing unless one of their cuisines already has them
    by, sure = {c["id"]: c for c in cfg}, lambda i: set(lines[i].row[(lines[i].why & SURE) > 0])
    for c in cfg:
        if "shared_tags" in c:
            kin = [by[i] for i in c["shared_with"]]
            owned = set().union(*(sure(p["id"]) for q in kin for p in (*q.get("parts", []), *([q] if q["name_pattern"] else []))))
            pool = rest.row.to_numpy()[reasons({"id": "", "name_pattern": "", "no_labels": True, "restaurant_tags": c["shared_tags"]}, rest) > 0]
            pool = pd.DataFrame({"row": [x for x in pool if x not in owned], "why": np.uint8(SHARED)})
            lines[c["id"]] = pd.concat([lines[c["id"]], pool]).groupby("row", as_index=False).why.sum()
    ids = list(lines)
    d = pd.concat([x.assign(cuisine=i) for i, x in lines.items()], ignore_index=True)
    d = pd.DataFrame({"cuisine": pd.Categorical(d.cuisine, ids), "row": d.row.astype("int32"), "why": d.why.astype("uint8")}).sort_values(["cuisine", "row"], ignore_index=True)
    t = pa.Table.from_pandas(d, preserve_index=False)
    pq.write_table(t.replace_schema_metadata({**t.schema.metadata, b"rules": json.dumps(rules).encode()}), FILE, compression="zstd", compression_level=19, column_encoding={"row": "DELTA_BINARY_PACKED"}, use_dictionary=["cuisine", "why"])
    return d, fresh


def main():
    cfg = json.loads((B.ROOT / "cuisines.json").read_text())["cuisines"]
    wrong, count = traps(cfg)
    if wrong:
        raise SystemExit("Stopped. These rules fall for names in data/traps.txt:\n  " + "\n  ".join(wrong))
    rest, key = clean(cfg)
    d, fresh = build(cfg, rest, key)
    print(f"{count} traps passed; {len(d)} matches for {d.row.nunique()} of {len(rest)} restaurants; {len(fresh)} cuisines had new rules")
    return cfg, rest, d


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cfg = json.loads((B.ROOT / "cuisines.json").read_text())["cuisines"]
        rest, names = clean(cfg)[0], {c["id"]: c["name"] for c in everything(cfg)}
        d = pd.read_parquet(FILE)
        found = rest[rest.plain.str.contains(B.plain(" ".join(sys.argv[1:])), regex=True)]
        print(len(found), "found")
        for r in found.head(40).itertuples():
            mine = d[d.row == r.row]
            print(f"{r.name}, {r.locality}, {str(r.region)[-2:]}" + (" (chain, left out)" if r.chain else ""))
            for m in mine.itertuples():
                print("   ", names[m.cuisine], "because of", " and ".join(t for b, t in WHY.items() if m.why & b))
    else:
        main()
