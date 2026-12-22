# USA food map

Predicting where in the US has the best food per cuisine type. 30 categories cover the world, and 52 of the cuisines inside them have a map of their own.

A category is food people already recognize (Chinese, Southeast Asian). The specifics (Fuzhou, Burmese) sit inside it, and each area shows which ones stand behind it.

The map scores areas, not restaurants. A high score means a large community and plenty of that cuisine's restaurants in the same place.

## How the score works

- **Community:** how many people of that ethnic group live nearby, and their share of the population. People born in the home country count double.
- **Supply:** how many restaurants of that cuisine are nearby, and their share of all places to eat.
- **Grouped categories:** everyone in the group and all of its restaurants are pooled into one score. Each area then shows each cuisine's part in it: the average of its share of people and of restaurants. Regional styles (Sichuan, Oaxacan) are compared by restaurants only.
- **Chains:** national chains and supermarket counters (`chains.txt`) are left out of every cuisine's count.
- **Regional cuisines** use the closest count of people available: languages spoken at home, ancestry, or speakers born in one place (`speaks`, `ancestry` and `mix` in `cuisines.json`, from `scripts/fetch_languages.py`). Those are for areas of about 100,000 people, shared out by where the wider community lives. With none of these, a map uses the wider community and says so.
- **Estimates:** when fewer than 60 US restaurants name a cuisine, its map also leans on the wider cuisine's restaurants and is marked as an estimate.
- **Restaurants only:** Thai, French, Jewish deli, barbecue, Tex-Mex, New Mexican, Chinese American, Japanese American, and German, British and Nordic food are scored on restaurants alone, because their restaurants don't follow a community the Census can count well. Set `supply_only` to a reason to do this.
- **Barbecue** counts restaurant names only (the data's barbecue tag includes Korean and Chinese grills), leaves out chains with about 35 or more locations, and gives share more weight (`size_weight`) so small barbecue towns can rank.
- **Scale:** Italian, Mexican and soul food are nearly everywhere, so their scale is stretched to keep the best areas visible.
- **Two distances:** everything is measured once for a short drive (about 3 to 9 miles) and once for a longer one (twice that), and the two count equally. That way spread-out cities such as Atlanta are seen whole.
- **The border:** the Census stops there, so people in Mexican border cities (`data/across-the-border.json`) count at a quarter for Mexican food.
- **Centers:** two food centers can sit 11 km apart, so Bellevue and Seattle each get a place. Anything else keeps 25 km from its neighbors. Each area says which bigger metro it is part of (`in`).
- **Score:** the geometric mean of the two, then put on one scale for the whole site (`one_scale`). The best area for a cuisine gets the mark its scene has earned, and the rest of that map shrinks in step. A full 100 takes about 150 restaurants and 30,000 people from that culture around one area. Maps scored on restaurants alone need about 300, or 100 for American styles, which are counted by name only. Estimates lose 15%. The score says how deep the scene is, not how the food tastes.
- **Kept apart:** Chinese American and Japanese American have their own maps but aren't added to the American one (`apart`), because their takeout shops are everywhere.

Food writing is not part of the score. It is shown beside it and used to test it.

## Does it work?

It finds the well-known Vietnamese hubs. It does **not** beat simply picking the areas with the most restaurants of any kind at matching national food writing. That writing favors big cities, so the test is weak, and there is no proof yet that a higher score means better food.

## Run it

```
pip install -r requirements.txt
python scripts/fetch_census.py
python scripts/fetch_languages.py               # a 2 GB download, not kept
python scripts/fetch_restaurants.py work        # about 8 minutes
python scripts/build_scores.py work/us_food.parquet
python scripts/test_scores.py                         # adds its results to the pages it can test
python scripts/build_cities.py work/us_food.parquet   # what each city is best at
python scripts/build_site.py                          # guides, search data, credits
python -m http.server
```

No API keys needed. The site is `index.html`, `style.css`, `app.js`, `explore.js` and `cities.js` at the root, reading from `data/map/`.

## Add a cuisine

1. Add an entry to `cuisines.json`: region, well-known dishes (people can search by these), the Census columns (`group`, and `born` for people born there), Overture restaurant tags (a leading `=` means that tag only), and a name pattern. Patterns are matched in lowercase without accents.
   A category can list `parts`, and each gets a map of its own.
2. Optional: add `data/reputation/<id>.json` with national write-ups. Search without naming a city, so no place gets a head start. Without it, the write-up views stay hidden for that cuisine.
3. Push. The "Rebuild map data" action does the rest.

## Data and credits

- [American Community Survey](https://www.census.gov/programs-surveys/acs), US Census Bureau
- [Overture Maps Foundation](https://overturemaps.org) places. Mostly CDLA-Permissive-2.0, with Foursquare data under Apache-2.0
- Streets: [OpenFreeMap](https://openfreemap.org), © OpenMapTiles, data from [OpenStreetMap](https://www.openstreetmap.org/copyright)
- Bundled: MapLibre GL JS, h3-js, topojson-client, us-atlas, Overpass font

## Home page, cities and food guides

- `explore.js` is the home page. It lists every cuisine by category and every city by region, and searches both. `cities.js` loads what each city is best at.
- `food/<cuisine>/` holds the guides, one for every cuisine and subcuisine. Edit the text in `data/pages/guides-*.txt`, not the HTML. Pushing a change there rebuilds the pages.
- `scripts/build_site.py` makes the guides, `data/explore.json`, the credits and the small US map. It needs only numpy.
- Links: `#chinese` opens a map, `#chinese:sichuan` narrows it to a style, `#chinese/flushing-ny` opens an area, `#cities` and `#city/seattle-wa` open the city side, and `#cuisines/uyghur` jumps to one cuisine on the home page.
- Every category and subcuisine has its own map. A subcuisine stays only if a real US community or real restaurants stand behind it, so Japanese and Korean food aren't split by region (Okinawan is the exception). Dishes such as sushi are covered in their cuisine's guide. Anything created in the US sits under American.
- The Cities side goes by region, then metro areas of 500,000 people or more, then everywhere else. Towns inside a big metro area are listed under it. The region maps are in `data/regions.json`.
- On a phone each tab is a short overview. `#cuisines/chinese` and `#cities/west` open one part of it.

### Cities

`scripts/build_cities.py` covers 386 metro areas (`data/census/metros.csv`, from the Census Bureau's 2023 list) and about 90 towns that rank near the top of the US for something.

- **Best cuisines** is the city's best rank on each cuisine's own map.
- **Punches above its weight** is how much more common a cuisine is than nationwide, for people and for restaurants together. Small places are pulled toward the national average. Where the Census has no count for a group, only restaurants are used.
- Counts can be small, and restaurant names are the only clue for most styles. Names that mean little here, such as Hunan or Roma, are left out.

### Taste bars

Each typical dish is marked 0 to 3 for spicy, sour, sweet, umami, rich and fragrant, by what goes into it. A bar is the average without desserts. For 31 cuisines, the share of about 46,600 published recipes that use each kind of ingredient counts for a third. The marks are a judgment, and some dish lists were extended after the first results looked off, so agreement with the recipes (`python scripts/guides.py`) is not an independent test. A separate check compared 134 cuisines with how often their Wikipedia articles mention each taste. Rank agreement was 0.65 for spicy, 0.53 for sour and 0.24 for sweet. Umami, rich and fragrant have no outside check.

Dish and city photos come from Wikimedia Commons. `credits.html` lists every author and license.
