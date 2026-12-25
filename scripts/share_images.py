"""Make the pictures that show when someone shares a link, and the icons for a phone's home screen. Needs Pillow and Playwright.

Usage: python scripts/share_images.py      (after build_site.py; only needed when a guide's photo or the front page changes)
Writes img/share/home.jpg, img/share/{cuisine}.jpg (1200 by 630) and img/icon-180, -192 and -512.png.
"""
import http.server
import sys
import threading
from functools import partial
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

import build_site as S

ROOT = S.ROOT
OUT = ROOT / "img/share"


def icon(size):
    k = size * 4 / 32
    i = Image.new("RGB", (size * 4, size * 4), "#1b2440")
    d = ImageDraw.Draw(i)
    for r, fill in ((11, "#5b2f55"), (7, "#f0785a"), (3.5, "#ffd58a")):
        d.ellipse([(16 - r) * k, (16 - r) * k, (16 + r) * k, (16 + r) * k], fill=fill)
    i.resize((size, size), Image.LANCZOS).save(ROOT / f"img/icon-{size}.png")


CARD = """<!DOCTYPE html><html><head><base href="{base}"><link rel="stylesheet" href="food/guide.css"><style>
body{{margin:0;width:1200px;height:630px;overflow:hidden;position:relative;background:#141b2e}}
.words{{position:absolute;left:64px;top:0;bottom:0;width:{wide}px;display:flex;flex-direction:column;justify-content:center}}
h1{{font-size:{big}px!important;line-height:1.02;font-weight:800;letter-spacing:-.03em;margin:0}}
p{{font-size:30px;line-height:1.35;color:#adb7ce;margin:22px 0 0}}
small{{position:absolute;left:64px;bottom:44px;font-size:24px;font-weight:650;color:#f1f3f9}}
.one{{position:absolute;right:56px;top:75px;width:480px;height:480px;border-radius:50%;object-fit:cover;box-shadow:0 0 0 10px #141b2e,0 0 0 12px #33405f}}
</style></head><body>{body}</body></html>"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for size in (180, 192, 512):
        icon(size)
    only = sys.argv[1:]
    quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        g = b.new_page(viewport={"width": 1200, "height": 630})
        if not only or "home" in only:  # the front page itself, without its buttons
            g.goto(base)
            g.wait_for_timeout(9000)
            g.add_style_tag(content="#menu,#quick,#tools,#parts-of-world,#key,#nearest,.maplibregl-control-container{display:none!important}#world{inset:0!important}#intro{top:215px!important;left:56px!important;width:430px!important}#intro h1{font-size:56px!important}#intro p{font-size:22px!important}")
            g.evaluate("dispatchEvent(new Event('resize'))")
            g.wait_for_timeout(3000)
            g.screenshot(path=OUT / "home.jpg", type="jpeg", quality=84)
        for i, c in S.PAGES.items():
            h = S.hero(i)
            if not h or only and i not in only:
                continue
            n = max(len(w) for w in c["name"].split())
            big = min(104 if len(c["name"]) <= 13 else 74, int(540 / (n * .56)))
            g.set_content(CARD.format(base=base, wide=560, big=big, body=f'<div class="words"><h1>{S.e(c["name"])}</h1><p>What it tastes like, what to order, and where it is best in the US</p></div><small>USA World Food Map</small><img class="one" src="img/dishes/{S.img(h)}.webp">'))
            g.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth) && document.fonts.status === 'loaded'")
            g.screenshot(path=OUT / f"{i}.jpg", type="jpeg", quality=72)
        b.close()
    print(len(list(OUT.glob("*.jpg"))), "pictures")


if __name__ == "__main__":
    main()
