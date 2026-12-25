"""Read independent restaurants' own websites for signature dishes, because a name often hides what a place cooks.

Usage: python scripts/read_menus.py list work/us_food.parquet          (which websites to read)
       python scripts/read_menus.py read SHARD SHARDS                   (reads one share of them)
       python scripts/read_menus.py join                                (writes data/labels/menus.parquet)
One visit per restaurant: its home page and one menu page. Sites whose robots.txt says no are skipped. Only the counts of
dish words from data/dishes.json are kept, never the text. Review sites are not read.
"""
import asyncio
import hashlib
import html
import json
import re
import sys
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_scores as B

ROOT, WORK = B.ROOT, B.ROOT / "work"
AGENT = "usa-food-map"
UA = f"{AGENT}/1.0 (+https://github.com/alvinyu20/usa-food-map; personal project, one visit per site)"
# Social pages, ordering apps and review sites are not the restaurant's own website
NOT_OWN = re.compile(r"facebook|instagram|yelp|tripadvisor|doordash|grubhub|ubereats|google\.|goo\.gl|twitter|x\.com|tiktok|linktr|foursquare|opentable|resy\.com|seamless|postmates|menupix|allmenus|zmenu|yellowpages|mapquest|youtube|wixsite\.com/?$")
HEAD = re.compile(r"(?is)<title[^>]*>(.*?)</title>|<meta[^>]+content=[\"']([^\"']{5,400})")
MARKUP = re.compile(r"(?is)<style.*?</style>|<[^>]+>")
PLAIN = re.compile(r"/(burger|pizza|sandwich|coffee|fast_food|donut|ice_cream|bagel|smoothie|juice|hot_dog|cheesesteak|chicken_wings|breakfast)[a-z_]*/$")


def listing(path):
    r = B.load_restaurants()
    web = pd.read_parquet(path, columns=["name", "lat", "lon", "web"])
    for d in (r, web):
        d["a"], d["b"] = d.lat.round(6), d.lon.round(6)
    r = r.merge(web[["name", "a", "b", "web"]].drop_duplicates(["name", "a", "b"]), on=["name", "a", "b"], how="left").drop(columns=["a", "b"])
    r = r[~r.chain & r.web.notna()]
    r["host"] = [urlsplit(x if "//" in x else "http://" + x).netloc.lower().removeprefix("www.") for x in r.web]
    r = r[(r.host != "") & ~r.web.str.lower().str.contains(NOT_OWN) & ~r.path.str.contains(PLAIN)]
    many = r.groupby("host").host.transform("size")
    r = r[many <= 12]  # more than that is a chain
    r["web"] = [x if "//" in x else "http://" + x for x in r.web]
    r[["name", "lat", "lon", "web", "host", "path"]].to_parquet(WORK / "sites.parquet")
    print(len(r), "places,", r.host.nunique(), "websites"); print(r.path.value_counts().head(40).to_string())


def alternatives(p):
    """Split a|b(?:c|d)|e into its parts, minding the brackets."""
    out, depth, now = [], 0, ""
    for ch in p:
        depth += (ch == "(") - (ch == ")")
        if ch == "|" and not depth:
            out.append(now)
            now = ""
        else:
            now += ch
    return out + [now]


class Words:
    """Finds every cuisine's words in one pass over the text, which is a hundred times faster than one search each."""

    def __init__(self):
        import re2
        self.ids, self.set = [], re2.Set.SearchSet()
        for k, v in json.loads((ROOT / "data/dishes.json").read_text()).items():
            if k != "about":
                for kind in ("name", "dishes"):
                    for x in alternatives(re.sub(r"\(\?!.*?\)", "", v[kind])):
                        self.set.Add(x)
                        self.ids.append((k, kind, x))
        self.set.Compile()

    def __call__(self, head, body):
        got = {}
        for i in self.set.Match(body) or []:
            k, kind, x = self.ids[i]
            g = got.setdefault(k, [0, 0, 0])
            if kind == "dishes":
                g[2] += 1
            else:
                g[1] = min(99, g[1] + len(re.findall(x, body)))
        for i in self.set.Match(head) or []:
            k, kind, x = self.ids[i]
            if kind == "name":
                got.setdefault(k, [0, 0, 0])[0] = 1
        return {k: v for k, v in got.items() if v[0] or v[1] or v[2] >= 2}


async def read(shard, shards):
    import aiohttp
    r = pd.read_parquet(WORK / "sites.parquet")
    r = r[[int(hashlib.md5(h.encode()).hexdigest(), 16) % shards == shard for h in r.host]]
    words = Words()
    gate, out, seen = asyncio.Semaphore(120), [], {"ok": 0, "no": 0, "robots": 0, "empty": 0}

    async def page(s, url):
        async with s.get(url, allow_redirects=True, max_redirects=5) as a:
            if a.status != 200 or "html" not in a.headers.get("content-type", "html"):
                return None, url
            return (await a.content.read(600_000)).decode(a.charset or "utf-8", "replace"), str(a.url)

    def text(raw):
        head = " ".join(" ".join(x) for x in HEAD.findall(raw[:200_000]))
        return B.plain(html.unescape(head))[:3000], B.plain(html.unescape(MARKUP.sub(" ", raw)))[:200_000]  # menus often sit in scripts, so those stay

    async def one(s, host, rows):
        async with gate:
            try:
                url = rows.web.iloc[0]
                p = urlsplit(url)
                rules = urllib.robotparser.RobotFileParser()
                try:
                    raw, _ = await page(s, f"{p.scheme}://{p.netloc}/robots.txt")
                    rules.parse((raw or "").splitlines() if raw and "<html" not in raw.lower()[:300] else [])
                except Exception:
                    rules.parse([])
                if not rules.can_fetch(AGENT, url):
                    seen["robots"] += 1
                    return
                raw, at = await page(s, url)
                if not raw:
                    seen["no"] += 1
                    return
                head, body = text(raw)
                links = [urljoin(at, x) for x in re.findall(r"href=[\"']([^\"'#]+)[\"']", raw) if re.search(r"menu|carta|food", x, re.I) and not re.search(r"\.(pdf|jpe?g|png|css|js|webp)|mailto|tel:", x, re.I)]
                links = [x for x in links if urlsplit(x).netloc.removeprefix("www.") == urlsplit(at).netloc.removeprefix("www.") and rules.can_fetch(AGENT, x)]
                if links:
                    try:
                        more, _ = await page(s, links[0])
                        if more:
                            body += " " + text(more)[1]
                    except Exception:
                        pass
                seen["ok" if len(body) > 300 else "empty"] += 1
                got = words(head, body)
                if got:
                    for x in rows.itertuples():
                        out.append((x.name, x.lat, x.lon, json.dumps(got, separators=(",", ":"))))
            except Exception:
                seen["no"] += 1

    limit = aiohttp.TCPConnector(limit=140, ttl_dns_cache=600, ssl=False)
    async with aiohttp.ClientSession(connector=limit, headers={"User-Agent": UA}, timeout=aiohttp.ClientTimeout(total=25, connect=8)) as s:
        jobs = [asyncio.create_task(one(s, h, g)) for h, g in r.groupby("host")]
        began = time.time()
        for i in range(0, len(jobs), 2000):
            await asyncio.gather(*jobs[i:i + 2000])
            pd.DataFrame(out, columns=["name", "lat", "lon", "got"]).to_parquet(WORK / f"menus-{shard}.parquet")
            (WORK / f"seen-{shard}.json").write_text(json.dumps([i, len(jobs), seen, round(time.time() - began)]))
            if time.time() - began > 4200:
                break
            print(i, len(jobs), seen, round(time.time() - began), 's', flush=True)
    pd.DataFrame(out, columns=["name", "lat", "lon", "got"]).to_parquet(WORK / f"menus-{shard}.parquet")


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    if sys.argv[1] == "list":
        listing(sys.argv[2])
    elif sys.argv[1] == "read":
        asyncio.run(read(int(sys.argv[2]), int(sys.argv[3])))
    else:
        d = pd.concat([pd.read_parquet(x) for x in sorted(WORK.glob("menus-*.parquet"))], ignore_index=True)
        (ROOT / "data/labels").mkdir(exist_ok=True)
        d.to_parquet(ROOT / "data/labels/menus.parquet", compression="zstd")
        print(len(d), "places with signals")
