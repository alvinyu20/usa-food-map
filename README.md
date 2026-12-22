# USA food map

Predicting where in the US has the best food per cuisine type. 30 categories cover the world, and 52 of the cuisines inside them have a map of their own.

A category is food people already recognize (Chinese, Southeast Asian). The specifics (Fuzhou, Burmese) sit inside it, and each area shows which ones stand behind it.

The map scores areas, not restaurants. A high score means a large community and plenty of that cuisine's restaurants in the same place.

## How the score works

- **Community:** how many people of that ethnic group live nearby, and their share of the population. People born in the home country count double.
- **Supply:** how many restaurants of that cuisine are nearby, and their share of all places to eat.
- **Grouped categories:** everyone in the group and all of its restaurants are pooled into one score. Each area then shows each cuisine's part in it: the average of its share of people and of restaurants. Styles with no Census count (Sichuan, ramen) are compared by restaurants only.
- **Chains:** national chains and supermarket counters (`chains.txt`) are left out of every cuisine's count.
- **Restaurants only:** Thai, French and Jewish deli are scored on restaurants alone, because their restaurants don't follow a community the Census can count. Set `supply_only` to a reason to do this.
- **Scale:** Italian, Mexican and soul food are nearly everywhere, so their scale is stretched to keep the best areas visible.
- **Score:** the geometric mean of the two, with the top US area set to 100.

Food writing is not part of the score. It is shown beside it and used to test it.

## Does it work?

It finds the well-known Vietnamese hubs. It does **not** beat simply picking the areas with the most restaurants of any kind at matching national food writing. That writing favors big cities, so the test is weak, and there is no proof yet that a higher score means better food.

## Run it

```
pip install -r requirements.txt
python scripts/fetch_census.py
python scripts/fetch_restaurants.py work        # about 8 minutes
python scripts/build_scores.py work/us_food.parquet
python scripts/test_scores.py                         # adds its results to the pages it can test
python -m http.server
```

No API keys needed. The site is `index.html`, `style.css` and `app.js` at the root, reading from `data/map/`.

## Add a cuisine

1. Add an entry to `cuisines.json`: region, well-known dishes (people can search by these), the Census columns (`group`, and `born` for people born there), Overture restaurant tags (a leading `=` means that tag only), and a name pattern. Patterns are matched in lowercase without accents.
   A category can list `parts`. Give a part `"map": true` for a map of its own.
2. Optional: add `data/reputation/<id>.json` with national write-ups. Search without naming a city, so no place gets a head start. Without it, the write-up views stay hidden for that cuisine.
3. Push. The "Rebuild map data" action does the rest.

## Data and credits

- [American Community Survey](https://www.census.gov/programs-surveys/acs), US Census Bureau
- [Overture Maps Foundation](https://overturemaps.org) places. Mostly CDLA-Permissive-2.0, with Foursquare data under Apache-2.0
- Streets: [OpenFreeMap](https://openfreemap.org), © OpenMapTiles, data from [OpenStreetMap](https://www.openstreetmap.org/copyright)
- Bundled: MapLibre GL JS, h3-js, topojson-client, us-atlas, Overpass font

## Home page and food guides

- `explore.js` is the home page: search by cuisine, dish, craving or city. It reads `data/explore.json` and `data/places.json`.
- `food/<cuisine>/` holds the guides. Edit the text in `data/pages/guides-*.txt`, not the HTML. Pushing a change there rebuilds the pages.
- `data/pages/plates.txt` lists the dishes shown for cuisines that have no guide yet.
- `scripts/build_site.py` makes all of the above. It needs only numpy.
- Links: `#chinese` opens a map, `#chinese:sichuan` narrows it to a style, `#chinese/flushing-ny` opens an area.

### Taste bars

Each typical dish is marked 0 to 3 for spicy, sour, sweet, umami, rich and fragrant, by what goes into it. A bar is the average without desserts. For 18 cuisines, the share of about 46,600 published recipes that use each kind of ingredient counts for a third. The marks are a judgment, and some dish lists were extended after the first results looked off, so agreement with the recipes (`python scripts/guides.py`) is not an independent test. A separate check compared 44 cuisines with how often their Wikipedia articles mention each taste. Rank agreement was 0.71 for spicy, 0.58 for sour and 0.17 for sweet. Umami, rich and fragrant have no outside check.

Photos come from Wikimedia Commons. `credits.html` lists every author and license.
