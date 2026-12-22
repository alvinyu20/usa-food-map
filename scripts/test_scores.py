"""Do the predictions line up with places food writers praise, and do they beat simple guesses?

Usage: python scripts/test_scores.py work/us_food.parquet
Every ranking picks its own top areas with the same rules (hubs at least 25 km apart).
A praised place is "found" if one of the top K hubs is within 30 km of it.
"""
import json
import sys

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from build_scores import HUB_GAP, MENTION_KM, ROOT, xyz


def top_hubs(df, col, k):
    o = df.sort_values(col, ascending=False)
    pts = xyz(o.lat, o.lon)
    tree, taken, picks = cKDTree(pts), np.zeros(len(o), bool), []
    for i in range(len(o)):
        if not taken[i]:
            picks.append(i)
            taken[tree.query_ball_point(pts[i], HUB_GAP)] = True
            if len(picks) == k:
                break
    return pts[picks]


def size_controlled(df, m, k=50):
    """Writers mostly cover big cities. So take the 50 areas with the most restaurants of any
    kind and ask: within those, does each signal separate praised areas from ignored ones?
    0.5 is a coin flip, 1.0 is perfect. The range is a 90% bootstrap interval."""
    pts = top_hubs(df, "allrest", k)
    near = cKDTree(xyz(df.lat, df.lon)).query_ball_point(pts, MENTION_KM)
    praise = (np.linalg.norm(pts[:, None] - xyz(m.lat, m.lon)[None], axis=2) <= MENTION_KM)
    n = (praise * m.n.to_numpy()).sum(1)
    out = {"areas": k, "praised": int((n > 0).sum())}
    rng = np.random.default_rng(0)

    def auc(v, y):
        a, b = v[y], v[~y]
        return float((a[:, None] > b[None]).mean() + 0.5 * (a[:, None] == b[None]).mean())

    for col in ("score", "community", "supply", "allrest"):
        v = np.array([df[col].to_numpy()[q].max() for q in near])
        boot = []
        for _ in range(2000):
            i = rng.integers(0, k, k)
            if 0 < (n[i] > 0).sum() < k:
                boot.append(auc(v[i], n[i] > 0))
        out[col] = [round(x, 2) for x in (auc(v, n > 0), *np.percentile(boot, [5, 95]))]
    return out


def main():
    for c in json.loads((ROOT / "cuisines.json").read_text())["cuisines"]:
        if not (ROOT / f"data/reputation/{c['id']}.json").exists():
            print(c["name"], "| no write-ups collected yet, skipping")
            continue
        df = pd.read_parquet(ROOT / f"work/{c['id']}_cells.parquet")
        rep = json.loads((ROOT / f"data/reputation/{c['id']}.json").read_text())
        m = pd.DataFrame(rep["mentions"])
        m["n"] = m.sources.str.len()
        mx = xyz(m.lat, m.lon)
        rows = []
        for label, col in [("This map's score", "score"), ("Community only", "community"),
                           ("Restaurant supply only", "supply"), ("Biggest populations", "pop"),
                           ("Most restaurants of any kind", "allrest")]:
            pts = top_hubs(df, col, 50)
            d = np.linalg.norm(mx[:, None] - pts[None], axis=2)
            first = np.where(d.min(1) <= MENTION_KM, (d <= MENTION_KM).argmax(1) + 1, 999)
            row = {"ranking": label}
            for k in (10, 20, 30, 50):
                row[f"places@{k}"] = int((first <= k).sum())
                row[f"strong@{k}"] = int(((first <= k) & (m.n >= 2)).sum())
            rows.append(row)
            if col == "score":
                m["rank"] = first
        t = pd.DataFrame(rows)
        print(c["name"], "| praised places:", len(m), "| praised by 2+ sources:", int((m.n >= 2).sum()))
        print(t.to_string(index=False))
        print(m[["place", "n", "rank"]].to_string(index=False))
        size = size_controlled(df, m)
        print(json.dumps(size, indent=1))
        test = {"size_controlled": size, "places": len(m), "strong": int((m.n >= 2).sum()),
                "rows": rows, "missed": m[m["rank"] == 999].place.tolist()}
        page = ROOT / f"data/map/{c['id']}.json"
        page.write_text(json.dumps(json.loads(page.read_text()) | {"test": test}, ensure_ascii=False,
                                   separators=(",", ":")))


if __name__ == "__main__":
    main()
