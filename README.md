# USA food map

Predicting where in the US has the best food per cuisine type. First cuisine: Vietnamese.

The map scores areas, not restaurants. A high score means a large community and plenty of that cuisine's restaurants in the same place.

## How the score works

- **Community:** how many people of that ethnic group live nearby, and their share of the population. People born in the home country count double.
- **Supply:** how many restaurants of that cuisine are nearby, and their share of all places to eat.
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
python scripts/test_scores.py
python scripts/build_scores.py work/us_food.parquet   # adds the test results to the page
python -m http.server -d docs
```

No API keys needed. The site is the `docs/` folder.

## Add a cuisine

1. Add an entry to `cuisines.json`: two Census columns (the group, and people born there), the Overture restaurant tag, and a name pattern.
2. Add `data/reputation/<id>.json` with national write-ups. Search without naming a city, so no place gets a head start.
3. Push both together. The "Rebuild map data" action does the rest.

## Data and credits

- [American Community Survey](https://www.census.gov/programs-surveys/acs), US Census Bureau
- [Overture Maps Foundation](https://overturemaps.org) places. Mostly CDLA-Permissive-2.0, with Foursquare data under Apache-2.0
- Streets: [OpenFreeMap](https://openfreemap.org), © OpenMapTiles, data from [OpenStreetMap](https://www.openstreetmap.org/copyright)
- Bundled: MapLibre GL JS, h3-js, topojson-client, us-atlas, Overpass font
