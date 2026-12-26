"""Put every map on one scale. Kept apart from build_scores.py, so changing the scale takes a minute and rebuilds no maps."""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FULL_PLACES, FULL_PEOPLE = 100, 20000  # restaurants and residents around one area that earn a full mark
FULL_ALONE = 200   # restaurants for a full mark when there is no community count to back them up
HOME = .9          # nowhere in the world does American food better, so its best areas start here, on 90
GUESS = .9         # estimates can't score as high as cuisines we can count


def one_scale(cfg, index):
    """Put every map on one scale, so a 60 means the same for every cuisine.

    Up to here the best US area for each cuisine is 100, even if it has three restaurants. Now that top area gets
    the mark its scene has earned: how many restaurants and how many people from that culture are around it. A full
    mark takes about 100 restaurants and 20,000 people. The rest of the map shrinks in step. A category of different
    cuisines can't beat the best cuisine in it.

    Thai and French places are ranked on restaurants alone, but "ceiling" lets the people nearby limit the top mark. It
    says how much they weigh (the usual is a half). Without it, 200 Thai restaurants near 1,000 Thai people would get
    the same 100 as Vietnamese in Westminster, with 550 restaurants and 140,000 people."""
    folder, maps = ROOT / "data/map", {}
    for x in index:
        maps[x["id"]] = json.loads((folder / f"{x['id']}.json").read_text())
    part_of = {p["id"]: c["id"] for c in cfg for p in c.get("parts", [])}
    mark = lambda n, floor, full: min(1, np.log1p(n / floor) / np.log1p(full / floor))
    ceiling = {x["id"]: x["ceiling"] for x in cfg if "ceiling" in x}
    top = {}
    for x in index:
        d, best = maps[x["id"]], 0
        for h in d["hubs"][:5]:
            places = h.get("likely", h.get("worth", h["restaurants"])) if d.get("by_name") else h.get("likely", h["restaurants"])
            if d["counted"] and (not d["supply_only"] or x["id"] in ceiling):
                # Few restaurants put a small cuisine in their name, so an estimate leans more on the people
                lean = ceiling[x["id"]] if x["id"] in ceiling else 2 / 3 if d["estimate"] and not x.get("wider") else 1 / 2
                depth = mark(places, 1, FULL_PLACES) ** (1 - lean) * mark(h["residents"], 100, FULL_PEOPLE) ** lean
            else:
                depth = mark(places, 1, FULL_ALONE)
            best = max(best, depth * h["score"] / d["hubs"][0]["score"])
        top[x["id"]] = HOME + (1 - HOME) * best if part_of.get(x["id"]) == "american" else best * (GUESS if d["estimate"] else 1)
    for c in cfg:
        if c.get("group"):
            top[c["id"]] = max(top[p["id"]] for p in c["parts"])
    for x in index:
        d, k = maps[x["id"]], top[x["id"]]
        for h in d["hubs"] + d["metros"]:
            h["score"] = round(h["score"] * k, 1)
            h.pop("worth", None)
        d["cells"] = {a: max(1, round(v * k)) for a, v in d["cells"].items()}
        d.pop("by_name", None)
        if x["id"] in ceiling:
            d["ceiling"] = True
        d["peak"] = x["score"] = round(100 * k)
        x["metro"] = next((f"{m['name']}, {m['state']}" for m in d["metros"]), None)
        if part_of.get(x["id"]) == "american" or x["id"] == "american":
            d["home"] = True
        (folder / f"{x['id']}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
