"""Read the cuisine guides in data/pages/guides-*.txt and work out a taste profile for each.

A profile comes from two things:
  1. Typical dishes. Each has six marks from 0 to 3 (spicy, sour, sweet, savory, rich, aromatic),
     based on what goes into it. The profile is their average, leaving desserts out.
  2. Real recipes, where a labeled collection exists: the share of recipes that use chilies, something
     sour, and so on. data/taste/recipes.csv has the shares, from 39,774 Yummly recipes by country and
     6,871 from Archana's Kitchen by Indian region. It counts for about a third.
Run directly to see how well the two agree.
"""
import csv
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TASTES = ["spicy", "sour", "sweet", "savory", "rich", "aromatic"]
FULL_DISH = np.array([2.6, 2.2, 1.9, 2.6, 2.6, 2.7])          # average mark that fills the bar
FULL_RECIPE = np.array([.85, .72, .75, .85, .70, .95])        # share of recipes that fills the bar
RECIPES = {"chinese": "chinese", "japanese": "japanese", "korean": "korean", "vietnamese": "vietnamese", "thai": "thai",
           "filipino": "filipino", "indian": "indian", "punjabi-and-north-indian": "IN Punjabi",
           "mughlai-and-awadhi": "IN Awadhi", "gujarati": "IN Gujarati", "mumbai-and-maharashtrian": "IN Maharashtrian",
           "tamil-and-chettinad": "IN Tamil Nadu", "telugu-andhra-and-hyderabadi": "IN Andhra", "kerala": "IN Kerala",
           "karnataka-and-udupi": "IN Karnataka", "bengali": "IN Bengali", "goan-and-konkani": "IN Goan",
           "indo-chinese": "IN Indo Chinese",
           "italian": "italian", "greek": "greek", "french": "french", "spanish": "spanish", "british": "british",
           "irish": "irish", "russian": "russian", "mexican": "mexican", "brazilian": "brazilian", "jamaican": "jamaican",
           "moroccan": "moroccan", "cajun-and-creole": "cajun_creole", "soul-food": "southern_us"}


def marks(s):
    if not re.fullmatch("[0-3]{6}", s):
        raise SystemExit(f"bad taste marks: {s}")
    return [int(c) for c in s]


def load():
    pages = {}
    for f in sorted((ROOT / "data/pages").glob("guides-*.txt")):
        page = None
        for line in f.read_text().splitlines():
            kind, rest = line[:1], line[1:].strip()
            if kind in ("", "#"):
                continue
            part = [x.strip() for x in rest.split("|")]
            if kind == "@":
                page = pages[part[0]] = dict(zip(("id", "parent", "name", "local", "intro"), part)) | {
                    "popular": [], "deeper": [], "more": [], "from": [], "eat": [], "points": []}
            elif kind in "+*":
                page["popular" if kind == "+" else "deeper"].append(
                    dict(zip(("wiki", "name", "line"), part)) | {"taste": marks(part[3])})
            elif kind == "~":
                page["more"] += [marks(x.rsplit(" ", 1)[1]) for x in part]
            elif kind == "=":
                page["from"].append([x.strip() for x in rest.split(":", 1)])
            elif kind == ">":
                page["eat"].append(rest)
            elif kind == "!":
                page["points"].append(part)
    return pages


def dish_average(p):
    every = [d["taste"] for d in p["popular"] + p["deeper"]] + p["more"]
    meal = [t for t in every if not (t[2] >= 2 and t[0] == 0 and t[3] == 0 and t[1] < 2)]
    return np.mean(meal, 0), len(every)


def recipe_shares():
    with open(ROOT / "data/taste/recipes.csv") as f:
        return {r[""]: (np.array([float(r[t]) for t in TASTES]), int(r["n"])) for r in csv.DictReader(f)}


def profiles(pages):
    """id -> levels 0 to 100, number of dishes, number of recipes."""
    shares, out = recipe_shares(), {}
    for i, p in pages.items():
        dishes, n = dish_average(p)
        level, recipes = np.clip(dishes / FULL_DISH, 0, 1), 0
        if i in RECIPES:
            share, recipes = shares[RECIPES[i]]
            level = .65 * level + .35 * np.clip(share / FULL_RECIPE, 0, 1)
        out[i] = {"levels": [int(round(100 * x)) for x in level], "dishes": n, "recipes": recipes}
    return out


if __name__ == "__main__":
    pages, shares = load(), recipe_shares()
    a = np.array([dish_average(pages[i])[0] for i in RECIPES])
    b = np.array([shares[r][0] for r in RECIPES.values()])
    print(f"Agreement between dishes and recipes, {len(RECIPES)} cuisines (1 is perfect):")
    for k, t in enumerate(TASTES):
        print(f"  {t:9} {np.corrcoef(a[:, k], b[:, k])[0, 1]:.2f}")
