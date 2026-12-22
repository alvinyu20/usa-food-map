"""Download the dish photos listed in data/pages/photos.json from Wikimedia Commons.

Saves img/<name>.webp and writes data/pages/credits.json with each photo's author, licence and source.
Only free licences are accepted. Photos already saved are skipped.
"""
import html
import io
import json
import re
import time
from pathlib import Path

import requests
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
API = "https://commons.wikimedia.org/w/api.php"
S = requests.Session()
S.headers["User-Agent"] = "usa-food-map/1.0 (https://github.com/alvinyu20/usa-food-map; personal project)"
FREE = re.compile(r"^(CC0|CC BY(-SA)? \d|Public domain|PDM|No restrictions|Attribution)", re.I)


def main():
    photos = json.loads((ROOT / "data/pages/photos.json").read_text())["photos"]
    credits_file = ROOT / "data/pages/credits.json"
    credits = json.loads(credits_file.read_text()) if credits_file.exists() else {}
    (ROOT / "img").mkdir(exist_ok=True)
    for name, file in photos.items():
        out = ROOT / f"img/{name}.webp"
        if out.exists() and credits.get(name, {}).get("file") == file:
            continue
        page = next(iter(S.get(API, params={
            "action": "query", "titles": f"File:{file}", "prop": "imageinfo", "iiprop": "url|extmetadata",
            "iiurlwidth": 1280, "format": "json"}, timeout=60).json()["query"]["pages"].values()))
        if "imageinfo" not in page:
            print("MISSING", name, file)
            continue
        info = page["imageinfo"][0]
        meta = {k: re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", "", str(v["value"])))).strip()
                for k, v in info["extmetadata"].items()}
        licence = meta.get("LicenseShortName", "")
        if not FREE.match(licence):
            print("NOT FREE", name, licence)
            continue
        r = S.get(info.get("thumburl") or info["url"], timeout=120)
        r.raise_for_status()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB")
        im.thumbnail((1200, 1200))
        im.save(out, quality=80, method=6)
        credits[name] = {"file": file, "author": meta.get("Artist", "Unknown"), "licence": licence,
                         "licence_url": meta.get("LicenseUrl"), "source": info["descriptionurl"], "size": im.size}
        print("ok", name, im.size, licence)
        time.sleep(1)
    credits_file.write_text(json.dumps(credits, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
