"""What changed since the last commit, in plain words, and whether anything looks broken.

Usage: python scripts/report.py            (everything: rules, scores, lists and pages)
       python scripts/report.py rules      (only which restaurants a rule change added or removed, before any map is built)
Exits with an error when something is broken, so update.py can say not to publish.
"""
import io
import json
import subprocess
import sys

import numpy as np
import pandas as pd

import build_scores as B
import matches as M

SHOW = 8  # names to show for each change
BIG = .3  # a cuisine that gains or loses this share of its restaurants gets a warning


def before(path):
    """A file as it was in the last commit, or None."""
    r = subprocess.run(["git", "-C", str(B.ROOT), "show", f"HEAD:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def both(path):
    old = before(path)
    return json.loads(old) if old else None, json.loads((B.ROOT / path).read_text())


def rules(names):
    """Restaurants each cuisine gained and lost."""
    old, bad = before("data/matches.parquet"), []
    if old is None:
        print("RULES: no earlier table of matches to compare with")
        return bad
    if before("data/source/restaurants.parquet") != B.SOURCE.read_bytes():
        print("RULES: the restaurant data itself is new, so single restaurants can't be compared. Restaurants per cuisine:")
    a, b = pd.read_parquet(io.BytesIO(old)), pd.read_parquet(M.FILE)
    n = pd.DataFrame({"was": a[(a.why & M.SURE) > 0].cuisine.value_counts(), "now": b[(b.why & M.SURE) > 0].cuisine.value_counts()}).fillna(0).astype(int)
    if before("data/source/restaurants.parquet") != B.SOURCE.read_bytes():
        for i, r in n[(n.was - n.now).abs() > 0].iterrows():
            print(f"  {names.get(i, i)}: {r.was} to {r.now}")
        return [f"{names.get(i, i)} went from {r.was} to {r.now} restaurants" for i, r in n.iterrows() if abs(r.now - r.was) > BIG * max(r.was, 20)]
    both_ = a.merge(b, on=["row", "cuisine"], how="outer", suffixes=("_a", "_b")).fillna({"why_a": 0, "why_b": 0})
    way = lambda w: np.where(w.astype(int) & M.SURE, 2, np.where(w.astype(int) & M.NEAR, 1, 0))
    both_["a"], both_["b"] = way(both_.why_a), way(both_.why_b)
    moved = both_[both_.a != both_.b]
    if moved.empty:
        print("RULES: every restaurant counts the same as before")
        return bad
    text = pd.read_parquet(B.SOURCE, columns=["name", "locality", "region"])
    print(f"RULES: {len(moved)} changes in {moved.cuisine.nunique()} cuisines")
    for i, g in moved.groupby("cuisine", observed=True):
        r = n.loc[i] if i in n.index else pd.Series({"was": 0, "now": 0})
        print(f"  {names.get(i, i)}: {r.was} to {r.now}")
        for label, part in (("added", g[(g.b == 2)]), ("only near the community", g[g.b == 1]), ("removed", g[g.b == 0])):
            if len(part):
                some = text.loc[part.row.sample(min(SHOW, len(part)), random_state=1)]
                print(f"    {label} {len(part)}: " + "; ".join(some.name))
        if abs(r.now - r.was) > BIG * max(r.was, 20):
            bad.append(f"{names.get(i, i)} went from {r.was} to {r.now} restaurants")
    return bad


def scores(names):
    """New #1s, big moves, and lists and pages that changed. Returns (warnings, things that are broken)."""
    warn, broken = [], []
    old, new = both("data/map/index.json")
    ids = {c["id"] for c in new}
    was = {}
    for c in old or []:
        if c["id"] in ids and (d := before(f"data/map/{c['id']}.json")):
            was[c["id"]] = json.loads(d)
    first, moved, same = [], [], 0
    for c in new:
        i, d = c["id"], json.loads((B.ROOT / f"data/map/{c['id']}.json").read_text())
        s = [h["score"] for h in d["hubs"] + d["metros"]]
        if not d["hubs"] or not all(0 <= x <= 100 for x in s):
            broken.append(f"{c['name']}: no areas, or a score outside 0 to 100")
        if not d.get("story"):
            broken.append(f"{c['name']}: no story. Was build_stories.py run?")
        o = was.get(i)
        if o is None:
            print(f"  new map: {c['name']}")
            continue
        lost = [k for k in o if k not in d]
        if lost:
            broken.append(f"{c['name']}: its map lost {', '.join(lost)}. Was a step skipped?")
        place = lambda x: f"{x['hubs'][0]['name']}, {x['hubs'][0]['state']}"
        if place(o) != place(d):
            first.append(f"  {c['name']}: {place(o)} ({o['hubs'][0]['score']:.0f}) to {place(d)} ({d['hubs'][0]['score']:.0f})")
        elif abs(o["peak"] - d["peak"]) >= 3:
            moved.append(f"{c['name']} {o['peak']} to {d['peak']}")
        else:
            same += 1
    print(f"SCORES: {len(first)} new #1s, {len(moved)} top scores moved 3 or more, {same} about the same")
    print("\n".join(first) + ("\n" if first else "") + ("  Moved: " + "; ".join(moved) if moved else ""))
    old, new = both("data/top.json")
    for k in ("cities", "metros"):
        a, b = ([x["name"] for x in (d or {}).get(k, [])] for d in (old, new))
        print(f"TOP 10 {k}: " + ("same" if a == b else ", ".join(b)))
    old, new = both("data/cities.json")
    a, b = ({x["id"]: x for x in d or []} for d in (old, new))
    print("PAGES: new", ", ".join(sorted(set(b) - set(a))) or "none", "| gone", ", ".join(sorted(set(a) - set(b))) or "none")
    if bare := [i for i, x in b.items() if not x.get("photo")]:
        warn.append("need a photo: " + ", ".join(bare))
    for k in ("stories", "known", "change"):
        x, y = (sum(k in c for c in d.values()) for d in (a, b))
        if x and y < x * .8:
            broken.append(f"city pages with {k} fell from {x} to {y}. Was a step skipped?")
    return warn, broken


if __name__ == "__main__":
    names = {c["id"]: c["name"] for c in M.everything(json.loads((B.ROOT / "cuisines.json").read_text())["cuisines"])}
    warn, broken = rules(names), []
    if sys.argv[1:] != ["rules"]:
        more, broken = scores(names)
        warn += more
    for x in warn:
        print("LOOK AT:", x)
    for x in broken:
        print("BROKEN:", x)
    if broken:
        raise SystemExit("Don't publish this.")
    if sys.argv[1:] != ["rules"]:
        print("Nothing is broken." + (" Look at the lines above before publishing." if warn else ""))
