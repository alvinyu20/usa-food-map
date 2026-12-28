"""Open the site the way a phone and a laptop would, and say what is broken. Run it after changing any page, script or style.

Usage: python scripts/check_site.py      (needs Playwright with Chromium; downloads the axe accessibility checker once)
Checks for script errors, sideways scrolling, accessibility problems, and back arrows that lead to the wrong place.
"""
import functools
import http.server
import io
import tarfile
import threading
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
AXE = ROOT / "work/axe.min.js"
PAGES = ["", "#cuisines", "#cuisines/chinese", "#cities", "#cities/west", "#city/seattle-wa", "#stories", "#stories/mills", "#stories/crawfish", "#cuisines/dishes", "#cuisines/dishes/dumplings", "#cuisines/taste", "#cuisines/taste/spicy+sour", "#cities/only", "#cities/uneven", "#thai/metro-portland-or", "#korean", "#chinese", "#chinese/flushing-ny",
         "#spanish", "#american", "food/korean/", "food/thai/", "food/yemeni/", "credits.html"]
RULES = "axe.run(document,{resultTypes:['violations'],runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']})"
SEEN = """() => { const on = (e) => e.checkVisibility({visibilityProperty: true});
  return [[...document.querySelectorAll('h1')].filter(on).map((e) => e.innerText)[0], [...document.querySelectorAll('.back')].filter(on).map((e) => e.innerText)[0]] }"""
BACK = "[...document.querySelectorAll('.back')].find((e) => e.checkVisibility({visibilityProperty: true})).click()"
# Each walk: where to start, where to go (an address, or something to click), then what each press of the back arrow should show
WALKS = [
    ("#cities", ["#cities/west", "#city/seattle-wa", "#thai/metro-seattle-wa"], ["Seattle, WA", "West", "Cities"]),
    ("#stories", ["#stories/refuge", ".stops .cover", ".stops .visit"], ["Refugee cities", "Stories"]),
    ("#stories", ["div#era-cards .cover", "div#era-cards .visit"], ["Stories"]),
    ("#stories", [".journeys [data-journey=crawfish]", "[data-step='1']", "[data-step='1']", "[data-step='1']", "[data-step='1']", ".keys a"], ["How crawfish got its garlic butter", "Stories"]),
    ("#stories", ["a.more[href='#stories/born']", ".born-all [data-journey=gyro]"], ["Born in the US", "Stories"]),
    ("#cuisines", [".tile[href='#thai']", "#isan"], ["Thai", "Cuisines"]),
    ("food/isan/", [], ["Thai", "Cuisines"]),
    ("#cuisines/dishes", ["#cuisines/dishes/dumplings", "#cuisines/dishes/rice", ".families .tile"], ["Rice", "Cuisines by dish"]),
    ("#cuisines/taste", ["[data-taste=spicy]", "[data-taste=sour]", "div#tasted .tile"], ["Cuisines by taste"]),
    ("#cities", ["#cities/only", ".stops .cover", ".stops .visit", "div#why [href='#cities/only']"], ["Cities"]),
    ("#city/new-york-ny", ["[id=city] .stops .cover", "[id=city] .stops .visit", "[id=why] .cover"], ["New York, NY"]),
    ("#cities/uneven", ["#thai/metro-portland-or"], ["Small community, big scene", "Cities"]),
    ("#chinese/flushing-ny", [], ["Chinese", "Cuisines"]),
]


def checker():
    if not AXE.exists():
        AXE.parent.mkdir(exist_ok=True)
        url = requests.get("https://registry.npmjs.org/axe-core/latest", timeout=60).json()["dist"]["tarball"]
        AXE.write_bytes(tarfile.open(fileobj=io.BytesIO(requests.get(url, timeout=60).content)).extractfile("package/axe.min.js").read())
    return AXE.read_text()


class Quiet(http.server.SimpleHTTPRequestHandler):
    log_message = lambda *a: None


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base, wrong, axe = f"http://127.0.0.1:{server.server_port}/", [], checker()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])

        def fresh(width, height, phone, at):
            page = browser.new_context(viewport={"width": width, "height": height}, is_mobile=phone, has_touch=phone, bypass_csp=True).new_page()
            page.on("pageerror", lambda e: wrong.append(f"{at[0]}: script error: {e}"))
            return page

        for name, width, height, phone in (("phone", 375, 667, True), ("laptop", 1280, 800, False)):
            at = [""]
            page = fresh(width, height, phone, at)
            for path in PAGES:
                at[0] = f"{path or 'map'} on a {name}"
                page.goto("about:blank")
                page.goto(base + path)
                page.wait_for_timeout(6500 if not path else 1500)
                if (wide := page.evaluate("document.documentElement.scrollWidth")) > width:
                    wrong.append(f"{at[0]}: scrolls sideways ({wide} px wide)")
                page.evaluate(axe)
                for v in page.evaluate(RULES)["violations"]:
                    wrong.append(f"{at[0]}: {v['help']}: {' '.join(map(str, v['nodes'][0]['target']))[:80]}")
        for start, steps, want in WALKS:
            at = [f"walk from {start}"]
            page = fresh(390, 675, True, at)
            page.goto(base + start)
            page.wait_for_timeout(1500)
            for s in steps:
                page.evaluate(f"location.hash = {s!r}" if s[0] == "#" else f"document.querySelector({s!r}).click()")
                page.wait_for_timeout(1500)
            for w in want:
                if not page.evaluate(BACK.replace(".click()", " ? 1 : 0")):
                    wrong.append(f"{at[0]}: no back arrow on {page.evaluate(SEEN)[0]}")
                    break
                page.evaluate(BACK)
                page.wait_for_timeout(1500)
                if (got := page.evaluate(SEEN)[0]) != w:
                    wrong.append(f"{at[0]}: the back arrow led to {got}, not {w}")
        browser.close()
    print(f"{len(PAGES)} pages on a phone and a laptop, {len(WALKS)} walks:", "all fine" if not wrong else "")
    if wrong:
        raise SystemExit("\n".join(dict.fromkeys(wrong)))


if __name__ == "__main__":
    main()
