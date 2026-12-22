"""Build the parts of the site that are made from the maps and the guides:
  food/<id>/index.html   one guide page per cuisine
  data/explore.json      what the home page shows and searches: cuisines, dishes, cravings
  data/places.json       what each city and state is best at
  credits.html           every photo and its license
Run after build_scores.py. Needs only numpy.
"""
import html
import json
import math
import re
import shutil
import unicodedata
from collections import defaultdict
from pathlib import Path

import guides

ROOT = Path(__file__).resolve().parent.parent
e = lambda s: html.escape(str(s), quote=True)
read = lambda p: json.loads((ROOT / p).read_text())
SHOWN = [("spicy", "Spicy"), ("sour", "Sour"), ("sweet", "Sweet"), ("savory", "Umami"), ("rich", "Rich"), ("aromatic", "Fragrant")]

# The photo that stands for a cuisine, where the first dish is not the best picture
HERO = {"chinese": "Mapo tofu", "korean": "Bibimbap", "vietnamese": "Cơm tấm", "taiwanese": "Beef noodle soup",
        "malaysian-singaporean-and-indonesian": "Nasi lemak", "burmese-cambodian-and-lao": "Lahpet",
        "indian-and-south-asian": "Thali", "pakistani": "Nihari", "nepali": "Nepalese cuisine", "sri-lankan": "Lamprais",
        "bangladeshi": "Kala bhuna", "filipino": "Philippine adobo", "beijing-and-shandong": "Zhajiangmian",
        "cantonese-and-hong-kong": "Har gow", "izakaya-and-yakitori": "Karaage", "korean-barbecue": "Galbi",
        "viet-cajun": "Crayfish as food", "northeastern": "Di san xian", "hmong": "Larb", "kerala": "Sadhya",
        "hakka": "Abacus seeds", "teochew": "Kway chap", "isan-and-northern-thai": "Green papaya salad", "lao": "Khao poon"}
# Which script to show a dish name in
LANG = {"chinese": "zh", "taiwanese": "zh", "japanese": "ja", "korean": "ko", "thai": "th", "burmese": "my", "cambodian": "km",
        "lao": "lo", "pakistani": "ur", "bangladeshi": "bn", "bengali": "bn", "gujarati": "gu", "tamil-and-chettinad": "ta",
        "telugu-andhra-and-hyderabadi": "te", "kerala": "ml", "karnataka-and-udupi": "kn", "sri-lankan": "si", "tibetan": "bo",
        "nepali": "hi", "indian": "hi", "indian-and-south-asian": "hi"}
CRAVINGS = {
    "Noodles": "Dandan noodles|Lanzhou beef noodle soup|Wonton noodles|Zhajiangmian|Biangbiang noodles|Liangpi|Hokkien mee|Misua|Kway chap|Crossing-the-bridge noodles|Mixian (noodle)|Luosifen|Guangxi cuisine|Beef noodle soup|Oyster vermicelli|Danzai noodles|Ramen|Tonkotsu ramen|Tsukemen|Udon|Soba|Sanuki udon|Japchae|Naengmyeon|Jajangmyeon|Jjamppong|Pho|Bún thịt nướng|Bún bò Huế|Mì Quảng|Cao lầu|Bún chả|Pad thai|Khao soi|Boat noodles|Nam ngiao|Pancit|La Paz Batchoy|Laksa|Char kway teow|Mie goreng|Mohinga|Kuyteav|Ohn no khao swè|Nan gyi thoke|Khao piak sen|Khao poon|Thukpa|Lasagna|Carbonara|Spaghetti alla puttanesca|Erkuai",
    "Soup and stew": "Hot pot|Lanzhou beef noodle soup|Wonton noodles|Instant-boiled mutton|Paomo|Buddha Jumps Over the Wall|Suan cai|Miso soup|Kimchi-jjigae|Doenjang-jjigae|Samgyetang|Sundubu-jjigae|Seolleongtang|Gamjatang|Haejang-guk|Pho|Bún bò Huế|Canh chua|Tom yum|Sinigang|Bulalo|Dinengdeng|Papaitan|Bak kut teh|Soto ayam|Rawon|Samlar machu|Samlar kako|Or lam|Nihari|Haleem|Hyderabadi haleem|Manchow soup|Thukpa|Sambar (dish)|Saltah|Doro wat|Mafé|Ghormeh sabzi|Coq au vin|Caldo verde|Irish stew|Borscht|Goulash|Matzah ball soup|Pozole|Pepián|Feijoada|Moqueca|Encebollado|Sancocho|Gumbo|Tajine|Étouffée|Ramen",
    "Dumplings": "Xiaolongbao|Jiaozi|Har gow|Dim sum|Shengjian mantou|Momo (food)|Bánh bột lọc|Manti (food)|Pierogi|Pelmeni|Khinkali|Yanpi",
    "Rice": "Claypot rice|Congee|Teochew porridge|Cifantuan|Minced pork rice|Donburi|Unadon|Japanese curry|Bibimbap|Cơm tấm|Cơm hến|Phat kaphrao|Khao yam|Tapsilog|Bringhe|Nasi goreng|Hainanese chicken rice|Nasi lemak|Nasi kandar|Nasi padang|Nam khao|Biryani|Sindhi biryani|Kacchi biryani|Nepalese cuisine|Lamprais|Pongal (dish)|Hyderabadi biryani|Pulihora|Sadhya|Bisi bele bath|Kolkata biryani|Kabuli palaw|Pilaf|Maqluba|Mandi (food)|Tahdig|Koshary|Jollof rice|Paella|Gallo pinto|Arroz con gandules|Jambalaya|Bandeja paisa|Pabellón criollo|Plate lunch|Loco moco",
    "Curry": "Japanese curry|Green curry|Massaman curry|Kaeng hang le|Kaeng som|Kaeng tai pla|Khua kling|Khao soi|Laksa|Roti canai|Rendang|Nasi kandar|Fish amok|Butter chicken|Chana masala|Palak paneer|Rogan josh|Chicken karahi|Shorshe ilish|Dal makhani|Sarson ka saag|Korma|Kosha mangsho|Machher jhol|Vindaloo|Xacuti|Chicken Chettinad|Dal|Curry goat|Doubles (food)|Kare-kare",
    "Grilled": "Peking duck|Char siu|Yakitori|Korean barbecue|Galbi|Samgyeopsal|Bulgogi|Bún thịt nướng|Bún chả|Kai yang|Sai oua|Chicken inasal|Satay|Tandoori chicken|Seekh kebab|Chapli kebab|Galouti kebab|Sajji|Sekuwa|Shashlik|Chelow kabab|İskender kebap|Khorovats|Suya|Souvlaki|Gyros|Steak frites|Bratwurst|Asado|Jerk (cooking)|Tocino",
    "Seafood": "Fish ball|Oyster omelette|Oyster vermicelli|Sushi|Sashimi|Unadon|Chả cá Lã Vọng|Crayfish as food|Kaeng som|Kinilaw|Chilli crab|Black pepper crab|Fish amok|Mohinga|Shorshe ilish|Machher jhol|Fish and chips|Gravlax|Bacalhau à Brás|Paella|Ceviche|Moqueca|Encebollado|Ackee and saltfish|Poke (dish)|Étouffée|Har gow|Gỏi cuốn",
    "Bread and wraps": "Jianbing|Roujiamo|Gua bao|Popiah|Guangbing|Bánh mì|Bánh xèo|Roti canai|Kaya toast|Naan|Dosa (food)|Chatamari|Kottu roti|Appam|Chole bhature|Kulcha|Thepla|Vada pav|Pav bhaji|Pesarattu|Parotta|Masala dosa|Neer dosa|Kati roll|Lahmacun|Ful medames|Injera|Neapolitan pizza|Gyros|Smørrebrød|Khachapuri|Pastrami on rye|Bagel and cream cheese|Taco|Pupusa|Baleada|Arepa|Cuban sandwich|Doubles (food)|Shakshouka",
    "Fried and crispy": "Laziji|Shengjian mantou|Stinky tofu|Chai tow kway|Ngo hiang|Taiwanese fried chicken|Tempura|Tonkatsu|Karaage|Kushikatsu|Agedashi dofu|Korean fried chicken|Yangnyeom chicken|Padak|Pajeon|Kkanpunggi|Tangsuyuk|Chả giò|Bánh xèo|Lumpiang Shanghai|Sisig|Bagnet|Samosa|Panipuri|Sel roti|Sha phaley|Kerala beef fry|Gobi manchurian|Chilli chicken|Kibbeh|Schnitzel|Wiener schnitzel|Patatas bravas|Fish and chips|Milanesa|Empanada|Griot (food)|Fried chicken|Vigorón",
    "Sweet": "Tanghulu|Bubble tea|Red tortoise cake|Vietnamese iced coffee|Egg coffee|Mango sticky rice|Halo-halo|Cendol|Kaya toast|Masala chai|Pitha|Puran poli|Mysore pak|Rasgulla|Mishti doi|Bebinca|Knafeh|Pastel de nata|Kolach (cake)|Croissant",
}
STATES = dict(x.split(" ", 1) for x in "AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC Washington, DC|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming".split("|"))

INDEX = {c["id"]: c for c in read("data/map/index.json")}
PHOTOS = read("data/pages/photos.json")
PAGES = guides.load()
TASTE = guides.profiles(PAGES)
PLATES = {}
for line in (ROOT / "data/pages/plates.txt").read_text().splitlines():
    if line and line[0] != "#":
        i, rest = line.split(": ", 1)
        PLATES[i] = [dict(zip(("wiki", "name"), x.split("="))) for x in rest.split(", ")]

img = lambda wiki: PHOTOS.get(wiki, {}).get("img")
kids = lambda i: [p for p in PAGES.values() if p["parent"] == i]


def dishes(i):
    return PAGES[i]["popular"] + PAGES[i]["deeper"] if i in PAGES else PLATES.get(i, [])


def hero(i):
    return next((w for w in [HERO.get(i), *(d["wiki"] for d in dishes(i))] if w and img(w)), None)


def map_for(i):
    """The most specific map that covers this cuisine."""
    if i in INDEX and INDEX[i].get("pool") is not False:
        return i
    if i in PAGES and PAGES[i]["parent"]:
        return map_for(PAGES[i]["parent"])
    return next((c["id"] for c in INDEX.values() if any(p["id"] == i for p in c.get("parts", []))), None)


def styled(i):
    """Whether enough areas lean toward this style for the map to be narrowed to it (same rule as lean() in app.js)."""
    m = map_for(i)
    if not m or m == i:
        return False
    hubs = read(f"data/map/{m}.json")["hubs"]
    return sum(any(p["id"] == i and p["restaurants"] >= 3 and p["times"] >= 1.1 for p in h.get("parts", [])) for h in hubs) >= 3


def native(i, wiki):
    while i and i not in LANG:
        i = PAGES[i]["parent"] if i in PAGES else None
    lang = LANG.get(i)
    text = PHOTOS.get(wiki, {}).get("native", {}).get(lang)
    return f'<span class="native" lang="{lang}">{e(text)}</span>' if text else ""


# ---------- guide pages ----------
def step(level):
    return min(5, max(1, round(level / 25) + 1))


def taste_words(i):
    """Plain words for the shape of the profile, strongest first."""
    lv = dict(zip(guides.TASTES, TASTE[i]["levels"]))
    top = [n for k, n in sorted(SHOWN, key=lambda s: -lv[s[0]]) if step(lv[k]) >= 4][:3]
    return top


def bars(i):
    lv, where = dict(zip(guides.TASTES, TASTE[i]["levels"])), {k.lower(): v for k, v in PAGES[i]["from"]}
    rows = ""
    for k, name in SHOWN:
        n = step(lv[k])
        rows += (f'<div class="bar"><b>{name}</b><span class="seg" role="img" aria-label="{n} out of 5">'
                 + "".join(f'<i{" class=on" if j < n else ""}></i>' for j in range(5)) + f'</span><small>{e(where.get(k, ""))}</small></div>')
    t = TASTE[i]
    how = (f'Two thirds from {t["dishes"]} typical dishes, marked by what goes into them, and one third from {t["recipes"]:,} real recipes.'
           if t["recipes"] else f'From {t["dishes"]} typical dishes, marked by what goes into them.')
    return f'<div class="bars{"" if where else " two"}">{rows}</div><p class="how">{how}</p>'


def photo(wiki, name, cls="", size="dishes", eager=False):
    n = img(wiki)
    return f'<img class="{cls}" src="../../img/{size}/{n}.webp" alt="{e(name)}"{"" if eager else " loading=lazy"}>' if n else ""


def page(i):
    p, m, sub = PAGES[i], map_for(i), kids(i)
    up = PAGES.get(p["parent"])
    top = read(f"data/map/{i}.json")["hubs"][:5] if m == i else []
    map_name = INDEX[m]["name"] if m else ""
    h = hero(i)
    tabs = [i, *(s["id"] for s in sub)]
    taste = "".join(f'<div class="taste" id="taste-{t}"{"" if t == i else " hidden"}>'
                    + (f'<p class="say">{e(PAGES[t]["intro"])}</p>' if t != i else "") + bars(t) + "</div>" for t in tabs)
    pick = (f'<div class="tabs" role="group" aria-label="Compare by region">' + "".join(
        f'<button data-taste="{t}" aria-pressed="{str(t == i).lower()}">{"Overall" if t == i else e(PAGES[t]["name"])}</button>' for t in tabs) + "</div>") if sub else ""
    cards = "".join(f'<article>{photo(d["wiki"], d["name"])}<h3>{e(d["name"])}</h3>{native(i, d["wiki"])}<p>{e(d["line"])}</p></article>' for d in p["popular"])
    rows = "".join(f'<article>{photo(d["wiki"], d["name"]) or "<span class=blank></span>"}<div><h3>{e(d["name"])} {native(i, d["wiki"])}</h3><p>{e(d["line"])}</p></div></article>' for d in p["deeper"])
    points = "".join(f"<div><h3>{e(a)}</h3><p>{e(b)}</p></div>" for a, b in p["points"])
    plates = "".join(f'<a href="../{s["id"]}/">{photo(hero(s["id"]), "", "plate", "plates")}<b>{e(s["name"])}</b></a>' for s in sub if hero(s["id"]))
    to = f"{m}:{i}" if styled(i) else m
    where = "".join(f'<li><a href="../../#{i}/{x["id"]}"><b>{e(x["name"])}</b>, {e(x["state"])}</a></li>' for x in top)
    used = {d["wiki"] for d in p["popular"] + p["deeper"] if img(d["wiki"])} | {hero(s["id"]) for s in sub if hero(s["id"])} | ({h} if h else set())
    credit = "".join(
        f'<li><a href="{e(c["source"])}">{e(w)}</a> by {e(c["author"])}, ' + (f'<a href="{e(c["licence_url"])}">{e(c["licence"])}</a>' if c.get("licence_url") else e(c["licence"])) + "</li>"
        for w in sorted(used) for c in [PHOTOS[w]])
    siblings = [s for s in kids(p["parent"]) if s["id"] != i and hero(s["id"])] if up else []
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#141b2e">
<title>{e(p["name"])} food guide</title>
<meta name="description" content="{e(p["intro"])}">
<link rel="stylesheet" href="../guide.css">
</head>
<body>
<header class="top"><a href="../../">USA World Food Map</a>{f'<a class="go" href="../../#{to}">{e(p["name"] if styled(i) else map_name)} map</a>' if m else ""}</header>
<main>
<section class="hero">
<div>{f'<a class="up" href="../{up["id"]}/">{e(up["name"])}</a>' if up else ""}
{f'<p class="local">{e(p["local"])}</p>' if p["local"] else ""}<h1{' class="long"' if len(p["name"]) > 13 else ""}>{e(p["name"])}</h1><p class="intro">{e(p["intro"])}</p></div>
{photo(h, p["name"] + " food", "plate", "dishes", True) if h else ""}
</section>
{f'<section class="points">{points}</section>' if points else ""}
<section class="band"><div><h2>What it tastes like</h2>{pick}{taste}</div></section>
{f'<section><h2>{"Start with these" if up else "The ones everybody orders"}</h2><div class="cards n{len(p["popular"])}">{cards}</div></section>' if cards else ""}
{f'<section><h2>{"Then try" if cards else "What to try"}</h2><div class="rows">{rows}</div></section>' if rows else ""}
{f'<section><h2>Go deeper</h2><div class="plates">{plates}</div></section>' if plates else ""}
{f'<section class="eat"><h2>How to eat it</h2><ul>{"".join(f"<li>{e(x)}</li>" for x in p["eat"])}</ul></section>' if p["eat"] else ""}
{f'<section class="where"><h2>Where to find it</h2><ol>{where}</ol><a class="go" href="../../#{i}">Open the map</a></section>' if where else ""}
{f'<section><h2>More {e(up["name"])}</h2><div class="plates">' + "".join(f'<a href="../{s["id"]}/">{photo(hero(s["id"]), "", "plate", "plates")}<b>{e(s["name"])}</b></a>' for s in siblings) + "</div></section>" if siblings else ""}
</main>
<footer>
<details><summary>How the taste bars were made</summary><p>Each typical dish gets a mark for how spicy, sour, sweet, umami, rich and fragrant it is, based on what goes into it. The bars are the average, leaving desserts out. Umami means the deep savoriness of soy sauce, fish sauce, broth and fermented pastes. The marks are our own judgment. Where a labeled recipe collection exists, the share of its recipes that use chilies, something sour and so on counts for a third.</p><p>As a check, cuisines whose encyclopedia articles talk more about heat and sourness do tend to score higher here for both. Sweetness did not line up with the articles, and richness only loosely matched the recipes, so trust those two bars least. Every cook and every dish is different.</p></details>
<details><summary>Photo credits</summary><ul>{credit}{"".join(f'<li>{e(PHOTOS[hero(s["id"])]["img"])}: <a href="{e(PHOTOS[hero(s["id"])]["source"])}">{e(PHOTOS[hero(s["id"])]["author"])}</a>, {e(PHOTOS[hero(s["id"])]["licence"])}</li>' for s in siblings if hero(s["id"]) not in used)}</ul><p>Photos are resized, and round ones are cropped.</p></details>
</footer>
<script>
document.querySelectorAll("[data-taste]").forEach((b) => b.onclick = () => {{
  document.querySelectorAll("[data-taste]").forEach((x) => x.setAttribute("aria-pressed", x === b));
  document.querySelectorAll(".taste").forEach((t) => t.hidden = t.id !== "taste-" + b.dataset.taste);
}});
</script>
</body>
</html>
"""


# ---------- home page ----------
def explore():
    cuisines, by_dish = [], {}
    everything = {}
    for c in INDEX.values():
        if c.get("parent"):
            continue
        everything[c["id"]] = (c["name"], c["region"], None)
        for p in c.get("parts", []):
            everything[p["id"]] = (p["name"], c["region"], c["id"])
    for i, p in PAGES.items():
        everything.setdefault(i, (p["name"], None, p["parent"]))
    for i, (name, region, parent) in everything.items():
        h = hero(i)
        cuisines.append({"id": i, "name": name, "region": region or everything[parent][1], "parent": parent, "map": map_for(i), "style": styled(i),
                         "img": img(h) if h else None, "dish": next((d["name"] for d in dishes(i) if d["wiki"] == h), None),
                         "guide": i in PAGES, "top": INDEX[i]["top"][0] if i in INDEX and INDEX[i]["top"] else None, "also": sorted({x for q in (INDEX.get(i), *(z for z in INDEX.values() for z in z.get("parts", []) if z["id"] == i)) if q for x in q.get("dishes", [])})})
    tags = {}
    for t, names in CRAVINGS.items():
        for w in names.split("|"):
            tags.setdefault(w, []).append(t)
    for i in everything:
        for d in dishes(i):
            if not img(d["wiki"]):
                continue
            # a dish belongs to the most specific cuisine that lists it
            deeper = by_dish.get(d["wiki"])
            if deeper is None or (everything[i][2] == deeper["c"] and d["name"] == deeper["n"]):
                by_dish[d["wiki"]] = {"n": d["name"], "c": i, "i": img(d["wiki"]), "t": tags.get(d["wiki"], [])}
    lost = set(tags) - set(by_dish)
    if lost:
        print("cravings without a dish:", sorted(lost))
    return {"cravings": list(CRAVINGS), "cuisines": cuisines, "dishes": list(by_dish.values())}


def credits():
    rows = "".join(f'<li><a href="{e(c["source"])}">{e(w)}</a> by {e(c["author"])}, ' + (f'<a href="{e(c["licence_url"])}">{e(c["licence"])}</a>' if c.get("licence_url") else e(c["licence"])) + "</li>"
                   for w, c in sorted(PHOTOS.items()) if c.get("img"))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Photo credits</title><link rel="stylesheet" href="food/guide.css"></head>
<body><header class="top"><a href="./">USA World Food Map</a></header><main><section><h2>Photo credits</h2><p>All photos come from Wikimedia Commons. They are resized, and round ones are cropped.</p><ul>{rows}</ul></section></main><footer></footer></body></html>
"""


def miles(a, b):
    r = math.pi / 180
    h = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 7918 * math.asin(math.sqrt(h))


def places():
    """For every city with an area on any map, and every state: the cuisines it ranks best for."""
    spots, towns = [], {}
    for c in INDEX.values():
        if c.get("pool") is False:
            continue
        broad = not c.get("parent") or INDEX[c["parent"]].get("pool") is False
        for h in read(f"data/map/{c['id']}.json")["hubs"]:
            key = (h["name"], h["state"])
            if key not in towns or h["score"] > towns[key][2]:
                towns[key] = (h["lat"], h["lon"], h["score"])
            if broad:
                spots.append((c["id"], h["rank"], h["id"], h["lat"], h["lon"], h["state"]))
    grid = defaultdict(list)
    for s in spots:
        grid[int(s[3]), int(s[4])].append(s)

    def best(found):
        top = {}
        for s in found:
            if s[0] not in top or s[1] < top[s[0]][1]:
                top[s[0]] = s
        return [[s[0], s[1], s[2]] for s in sorted(top.values(), key=lambda s: s[1])[:10]]

    out = []
    for (name, state), (lat, lon, _) in sorted(towns.items()):
        near = [s for a in (-1, 0, 1) for b in (-1, 0, 1) for s in grid[int(lat) + a, int(lon) + b] if miles((lat, lon), s[3:5]) <= 20]
        out.append([f"{name}, {state}", best(near)])
    for code, name in STATES.items():
        mine = best([s for s in spots if s[5] == code])
        if mine and code != "DC":
            out.append([name, mine])
    return [x for x in out if x[1]]


def main():
    food = ROOT / "food"
    css = (food / "guide.css").read_text() if (food / "guide.css").exists() else ""
    shutil.rmtree(food, ignore_errors=True)
    food.mkdir()
    (food / "guide.css").write_text(css)
    for i in PAGES:
        (food / i).mkdir()
        (food / i / "index.html").write_text(page(i))
    dump = lambda p, d: (ROOT / p).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    (ROOT / "credits.html").write_text(credits())
    x, pl = explore(), places()
    dump("data/explore.json", x)
    dump("data/places.json", pl)
    print(len(PAGES), "guides,", len(x["cuisines"]), "cuisines,", len(x["dishes"]), "dishes,", len(pl), "places")
    print("cuisines without a photo:", [c["id"] for c in x["cuisines"] if not c["img"]])


if __name__ == "__main__":
    main()
