# USA food map

Predicting where in the US has the best food per cuisine type. 38 categories cover the world, and the 151 cuisines inside them have maps of their own.

A category is food people already recognize (Chinese, Middle Eastern). The specifics (Fuzhou, Yemeni) sit inside it, and each area shows which ones stand behind it.

The map scores areas, not restaurants. A high score means a large community and plenty of that cuisine's restaurants in the same place.

## How the score works

- **Community:** how many people of that ethnic group live nearby, and their share of the population. People born in the home country count double.
- **Supply:** how many restaurants of that cuisine are nearby, and their share of all places to eat.
- **Nearby is not a fixed distance.** A fixed circle favors dense cities, so each area grows until it holds 300,000 residents (`CROWD`). That is a couple of miles in Brooklyn and up to about 18 in the country.
- **Two rankings.** `hubs` are these smaller areas, and every map opens on them. They all hold about 300,000 people, so big and small places are compared on equal terms (`python scripts/compare_sizes.py` tests this). `metros` score each metro area as one place: half on everyone and every restaurant in it, half on its strongest cluster. City pages use the metro ranking.
- **One scale for the whole site** (`scripts/one_scale.py`; a change there takes about 3 minutes and rebuilds no maps). The best area for a cuisine gets the mark its scene has earned, and the rest of that map shrinks in step. A full 100 takes about 100 restaurants and 20,000 people from that culture in one area, or about 200 restaurants for maps scored on restaurants alone. The best area for an American style gets at least 90, because nowhere does American food better. The score says how deep the scene is, not how the food tastes.
- **What a restaurant cooks** comes from its name, the data's own tags, cuisine labels (`scripts/fetch_labels.py`), and signature dishes on its own website (`data/dishes.json`, `scripts/read_menus.py`). Ratings and reviews are not used.
- **Loosely labeled places:** many are only filed as, say, Eastern European. For cuisines with under 400 known restaurants, each of those counts for up to 0.6 of a restaurant, times the share of the local community that comes from that country. That is how St. Louis gets its Bosnian places.
- **Shared places:** a place tagged only African could belong to West and Central African or to Ethiopian and East African, so each gets a share of it by which community lives nearby (`shared_tags` and `shared_with` in `cuisines.json`). Places tagged only Middle Eastern are shared the same way with North African and with Georgian, Armenian and Azerbaijani.
- **Names that mislead:** `not` in `cuisines.json` lists words that rule a place out, such as Los Lagos for Nigerian or Momo Sushi for Nepali. Read a sample of the matched names after adding a pattern. In December 2026 this found maps that were mostly wrong, such as peri-peri chicken counted as South African.
- **Viet-Cajun** also counts seafood-boil places (`loose_pattern`), by how Vietnamese the area around them is.
- **Generic names:** Hunan Wok, Saigon Cafe, Bombay Grill and Acapulco are found in every town, whoever cooks. `loose_pattern` lists such words. They count for up to 0.6 of a restaurant, by how much of the area (up to 5%, or twice the national share) is from that community, and still count fully for the wider cuisine.
- **Cousins:** hardly any restaurant says Hokkien in its name. `cousins` lets Taiwanese places, whose food has a lot of Hokkien in it, help decide which areas come first. They don't raise the top score or the restaurant count.
- **Names without backup:** a regional style known only by the restaurant's name counts for 0.7 of a restaurant (`NAME_ONLY`). It counts fully once a tag, a cuisine label or one signature dish on its own website agrees. Where such places are also filed under a specific cuisine, the name agrees about 68% of the time. For whole cuisines such as Thai it agrees about 95% of the time, so those names count fully. American styles are exempt.
- **Places tagged Spanish:** in New York and Miami "Spanish food" often means Dominican, Puerto Rican or Cuban. `doubt` names those communities. A place tagged Spanish counts less as they grow, unless its name points to Spain.
- **When a sister tag settles it:** `not_tags` rules out a name filed under a clashing cuisine, such as an Indian restaurant called Bukhara for Uzbek.
- **Estimates:** when fewer than 60 US restaurants are known for a cuisine, its map says it is an estimate and loses 10%.
- **Regional cuisines** use the closest count of people available: languages spoken at home, ancestry, or speakers born in one place (`speaks`, `ancestry` and `mix` in `cuisines.json`, from `scripts/fetch_languages.py`). Those are for areas of about 100,000 people, shared out by where the wider community lives. With none of these, a map uses the wider community and says so.
- **Italian** (`balance` in `cuisines.json`): most Italian families came over a century ago, so ancestry and people born in Italy each count for half. Otherwise places with a proud past, such as Scranton, beat places with Italian cooks today. Ordinary pizzerias (71% of the places tagged Italian) don't count here, only on the Italian American map.
- **Restaurants only:** most American styles, and British, Irish, German and Nordic food are scored on restaurants alone, because their restaurants don't follow a community the Census can count well. Set `supply_only` to a reason to do this.
- **Ranked on restaurants, with a ceiling** (`ceiling` in `cuisines.json`): Thai and French places are ranked on restaurants alone too, but the people nearby limit the top score, at half their usual weight. So Thai tops out at 88. Without it, Thai got the same 100 as Vietnamese, with about 1,000 Thai people near the top place.
- **Community on maps scored on restaurants alone:** place pages still show a Community rating there, for comparison only. `crowd` in `cuisines.json` says who to count: the people of other cuisines (`like`), everyone born in some states (`states`), or speakers of a language (`speaks`). For Jewish deli that is Hebrew and Yiddish speakers, which misses most American Jews, because the Census doesn't ask about religion. Uyghur has no count at all.
- **Birthplaces:** American styles have no immigrant community to count, so where a style comes from adds up to 20% (`birthplace`), such as Kansas City, Memphis, Central Texas and the Carolinas for barbecue.
- **The border:** the Census stops there, so people in Mexican border cities (`data/across-the-border.json`) count at a quarter for Mexican food.
- **Grouped categories** pool everyone in the group and all of its restaurants. Each area then shows each cuisine's part in it.
- **Kept apart:** Chinese American and Japanese American have their own maps but aren't added to the American one (`apart`), because their takeout shops are everywhere.
- **Chains:** national chains and supermarket counters (`chains.txt`) are left out of every cuisine's count.
- **Scale:** Italian and Mexican food are nearly everywhere, so their scale is stretched to keep the best areas visible.

Food writing is not part of the score. It is shown beside it and used to test it.

## What a place is known for

`scripts/build_extras.py` adds these. None of them is part of a score.

- **Why it's here:** how each scene got started, written by hand in `data/stories.txt` and added by `scripts/build_stories.py`. A place has its own story only where the reason is known. Elsewhere it shows how the food came to the US. Every line names the Wikipedia article it was checked against. Don't add one without a source. The fifth column puts a story on one of the trails on the Stories page, which are listed as `TRAILS` in `scripts/build_site.py` and written to `data/trails.json`.
- **Dishes to look for:** dishes that turn up in restaurant names more often here than in the rest of the US. The words are in `data/known-for.json`. These are names, not menus.
- **City specialties:** a hand-picked list for 63 cities, from Wikipedia's articles on regional dishes, also in `data/known-for.json`.
- **Groceries and bakeries:** food shops found by name and type for each community (`data/shops.json`), compared with the usual number for that many people. Many are missed. The name of a nearby town doesn't count (Lebanon Market in Lebanon, OR isn't Lebanese), shops across the border are left out, and a community needs at least 40 shops found nationwide.
- **Growing and shrinking communities:** people born in each country, 2020-2024 against 2010-2014 (`scripts/fetch_change.py`). Areas use the same circle both times, with a soft edge because tracts were redrawn. A change has to pass a 99% test and be at least 8%. Metro totals match the Census Bureau's own. Countries that weren't listed separately back then, such as Somalia and Senegal, are left out, and children born in the US aren't counted.
- **Too close to call:** a map says so when its top places are within the noise of each other.

## Does it work?

It finds the well-known Vietnamese hubs. It does **not** beat simply picking the areas with the most restaurants of any kind at matching national food writing. That writing favors big cities, so the test is weak, and there is no proof yet that a higher score means better food.

## Change something

```
pip install -r requirements.txt
python scripts/update.py look     # after editing a rule: which restaurants it adds and removes. A few seconds, builds nothing
python scripts/update.py          # rebuild what the change touches, then report what moved. About 4 minutes for a small change
python scripts/check_site.py      # after changing a page, script or style: errors, accessibility, back arrows (needs Playwright)
python scripts/matches.py "milano"    # which cuisines a restaurant counts for, and why
python -m http.server
```

Read the report, then commit. It lists the restaurants each cuisine gained and lost, new #1s, top scores that moved, changes to the top 10s, and town pages that appeared or need a photo. It stops with "Don't publish this" when something is broken, such as a map that lost a section because a step was skipped. No API keys needed.

The site is `index.html`, `style.css`, `quick.css`, `app.js`, `world.js`, `timeline.js`, `explore.js`, `cities.js`, `search.js`, `quick.js` and `about.js` (the How it works panel) at the root, reading from `data/map/`.

**How the data flows.** Each step reads files the one before it wrote:

1. `data/source/`: our own copy of the restaurants, shops and people born abroad (about 50 MB). Overture deletes each release after 60 days, so don't lose it.
2. `matches.py` reads `cuisines.json` and writes `data/matches.parquet`: one line for each restaurant and cuisine, with the reasons (its kind, its name, an outside label or menu, a dish). Everything after this reads that table, so no two parts of the site can disagree about a restaurant.
3. `build_scores.py` makes the maps in `data/map/`. A map is rebuilt only when its restaurants, people, rules or the formula changed. Any edit to `build_scores.py` itself rebuilds all 189 (about 22 minutes).
4. `test_scores.py`, `build_cities.py`, `build_extras.py`, `build_stories.py` and `rank_cities.py` add the test, city pages, dishes, stories and top 10s. `build_site.py` makes the guides and search.

`work/` only holds things that can be made again. Delete it any time; the next update takes longer.

**Traps.** `data/traps.txt` lists names that fooled a rule before (Milano's Pizza is not Northern Italian) and names a rule must keep. `matches.py` checks them first and stops if one goes wrong. When you find a new mistake, add it there before fixing the rule.

**New restaurant or Census data**, about once a year. Everything moves a little, so do it on its own, not together with a rule change:

```
python scripts/fetch_census.py
python scripts/fetch_languages.py          # a 2 GB download, not kept
python scripts/fetch_restaurants.py work   # about 8 minutes
python scripts/fetch_shops.py work
python scripts/fetch_change.py work        # communities now and ten years ago
python scripts/trim_source.py work         # replaces our copy in data/source
python scripts/update.py
```

`fetch_labels.py` and `read_menus.py` made `data/labels`. Don't run the "Read menus" action again: it is the likely reason GitHub turned Actions off for this account.

## Add a cuisine

1. Add an entry to `cuisines.json`: region, well-known dishes (people can search by these), the Census columns (`group`, and `born` for people born there), Overture restaurant tags (a leading `=` means that tag only), and a name pattern. Patterns are matched in lowercase without accents.
   A category can list `parts`, and each gets a map of its own.
2. Run `python scripts/update.py look` and read the names it matched. Add the wrong ones to `data/traps.txt` and fix the pattern.
3. Optional: add `data/reputation/<id>.json` with national write-ups. Search without naming a city, so no place gets a head start. Without it, the write-up views stay hidden for that cuisine.
4. Run `python scripts/update.py`.

## Data and credits

- [American Community Survey](https://www.census.gov/programs-surveys/acs), US Census Bureau
- [Overture Maps Foundation](https://overturemaps.org) places. Mostly CDLA-Permissive-2.0, with Foursquare data under Apache-2.0
- Cuisine labels: [Foursquare OS Places](https://opensource.foursquare.com/os-places/), November 2024 release, Apache-2.0
- Streets: [OpenFreeMap](https://openfreemap.org), © OpenMapTiles, data from [OpenStreetMap](https://www.openstreetmap.org/copyright)
- Bundled: MapLibre GL JS, h3-js, topojson-client, us-atlas, Overpass font

## Map tab, cuisines, cities and food guides

- `scripts/build_world.py` makes `data/map/world.json`, the outlines of every other country, from Natural Earth. It cuts them at the date line, because shapes that cross it get drawn right around the globe.
- `world.js` is the Map tab, which is the front page: a globe where dishes fly in from the places they come from. It reads `data/world.json`, which `scripts/build_site.py` makes from the scores, the stories and `data/homes.txt` (where each cuisine flies in from). The world outline is `data/map/world-110m.json`.

- `explore.js` is the Cuisines (`#cuisines`), Cities, Stories (`#stories`) and Styles (`#cuisines/<id>`) pages. It lists every cuisine by category and every city by region, and searches both. `cities.js` loads what each city is best at.
- The Cuisines tab has three ways in: By region (`#cuisines`), By dish (`#cuisines/dishes`, `#cuisines/dishes/dumplings`) and By taste (`#cuisines/taste/spicy+sour`). Which dishes belong to a kind is `CRAVINGS` in `scripts/build_site.py`, and its photo and line are in `FAMILIES`. Tastes come from the guides' taste bars.
- "Places that stand out" on the Cities tab holds Only here, Rising scenes and Small community, big scene. `only()`, `rising()` and `uneven()` in `scripts/build_site.py` pick them and explain the cutoffs. The first and last are in `data/scenes.json`.
- `timeline.js` is the timeline on the Stories page. It reads `data/timeline.json`, which `scripts/build_site.py` makes from the years in `data/stories.txt` and `DECADES`. How to name years and places is at the top of `data/stories.txt`.
- Lists of stories (the trails, the timeline, Only here, the food guides, place pages, city pages and region pages) show a year and a few words. Tapping a card opens the whole story in place, with its source and a link to the page (`storyCard` in `cities.js`). Both versions are on the story's line in `data/stories.txt`, which explains the format, and `scripts/stories.py` reads it. The build stops if a short version is missing, too long or gives the wrong decade.
- `journey.js` is Follow a journey: one food's trip, a tap at a time. The steps, their sources and which pages link to each journey are in `data/journeys.txt`. The photos are in `img/journeys` and their credits in `data/pages/journey-photos.json`. The build stops if a photo or a page is missing.
- Every cuisine needs a US story of its own in `data/stories.txt`. Regional styles don't borrow their country's story.
- `search.js` finds cuisines, dishes and cities, a food plus a place ("dim sum seattle"), and near misses in spelling. `quick.js`, the one search box on every page, uses it. On a phone it fills the screen. `quick.js` also makes the trail at the top and the Map, Guide and Styles tabs. The menu is written twice: in `index.html`, and as `MENU` in `scripts/build_site.py` for the guides.
- The whole site names the top local area as a cuisine's best place. Score colors and the words for them (`STOPS`, `BANDS`) are in `cities.js`.
- `.nojekyll` (empty, at the root) tells GitHub Pages to publish these files as they are. Without it Pages runs a Jekyll build, which needs GitHub Actions, and Actions is blocked for this account. Don't delete it.
- `food/<cuisine>/` holds the guides, one for every cuisine and subcuisine. Edit the text in `data/pages/guides-*.txt`, not the HTML. The Styles tab has one line per cuisine from `data/pages/briefs.txt`. Pushing a change there rebuilds the pages.
- **Link previews and icons:** `shared()` in `scripts/build_site.py` writes the tags, and `scripts/share_images.py` makes the pictures in `img/share`. Run it again when a guide's photo or the front page changes. `404.html` is the page for broken links.
- **How it works** is `about.js` on every page, guides included. Anything with `data-how` opens it. Its styles are in `quick.css`.
- Run `python scripts/build_site.py` after changing any script or style, even without new data. It stamps each one's address with a version, so browsers don't mix old scripts with a new page.
- `scripts/build_site.py` makes the guides, `data/explore.json`, `data/world.json`, the credits and the small US map. It needs only numpy.
- Links: `#chinese` opens a map, `#chinese:sichuan` narrows it to a style, `#chinese/flushing-ny` opens an area, `#cities` and `#city/seattle-wa` open the city side, and `#cuisines/uyghur` jumps to one cuisine on the home page.
- Every category and subcuisine has its own map. A subcuisine stays only if a real US community or real restaurants stand behind it, so Japanese and Korean food aren't split by region (Okinawan is the exception). Dishes such as sushi are covered in their cuisine's guide. Anything created in the US sits under American.
- The Cities side goes by region, then metro areas of 500,000 people or more, then everywhere else. Towns inside a big metro area are listed under it. The region maps are in `data/regions.json`.
- On a phone each tab is a short overview. `#cuisines/chinese` and `#cities/west` open one part of it.

### Cities

- **Top 5 food cities and metro areas, or 10 after a tap** (`top_places` in `scripts/build_site.py`, written to `data/top.json`): half diversity, half quality, each measured against the best place on the list. Diversity is how many cuisines score 40 or more, regional ones included and broad groups left out. Quality is the average of the 25 best scores, one per country or American style. Metro areas use the scores on the maps. `scripts/rank_cities.py` gives every city of 100,000 people or more the same kind of score inside its real limits (`data/city-scores.json`). The Strip and its neighbors count as Las Vegas.
- **Rising scenes** (`rising`, `data/rising.json`): metro areas where one community grew by at least 4,000 people and 1.8 times in ten years, and the food scores 50 or more. One per metro, two per cuisine.
- **Less populated areas** start with the places whose food is most surprising (`hook` and `surprises` in `explore.js`): one with its own story, or a top 15 score for something at least 4 times more common there than usual.
- **Born in the US** on the Stories page is the journeys (`data/journeys.txt`). Foods without one yet are in `data/born.txt`, at the end of its See all page. Every food there needs a year, a source, and who else claims it if anyone does.

`scripts/build_cities.py` covers 386 metro areas (`data/census/metros.csv`, from the Census Bureau's 2023 list) and about 90 towns that rank near the top of the US for something.

- **Best cuisines** is the city's best rank on each cuisine's own map.
- **Punches above its weight** is how much more common a cuisine is than nationwide, for people and for restaurants together. Small places are pulled toward the national average. Where the Census has no count for a group, only restaurants are used.
- Counts can be small, and restaurant names are the only clue for most styles. Names that mean little here, such as Hunan or Roma, are left out.

### Taste bars

Each typical dish is marked 0 to 3 for spicy, sour, sweet, umami, rich and fragrant, by what goes into it. A bar is the average without desserts. For 31 cuisines, the share of about 46,600 published recipes that use each kind of ingredient counts for a third. The marks are a judgment, and some dish lists were extended after the first results looked off, so agreement with the recipes (`python scripts/guides.py`) is not an independent test. A separate check compared 134 cuisines with how often their Wikipedia articles mention each taste. Rank agreement was 0.65 for spicy, 0.53 for sour and 0.24 for sweet. Umami, rich and fragrant have no outside check.

Dish and city photos come from Wikimedia Commons. `credits.html` lists every author and license.
