import * as maplibregl from "./vendor/maplibre-gl.mjs";
import { cellToParent, cellToBoundary } from "./vendor/h3-js.mjs";

const $ = (s) => document.querySelector(s);
const STOPS = [30, 40, 50, 60, 75];
const RAMP = ["#f0c9dc", "#e09abf", "#c8639c", "#a52a72", "#6a0f49"];
const color = (v) => RAMP[Math.max(0, STOPS.findLastIndex((s) => v >= s))];
const num = (n) => n.toLocaleString("en-US");
const round = (n) => num(n >= 10000 ? Math.round(n / 1000) * 1000 : n >= 1000 ? Math.round(n / 100) * 100 : Math.round(n / 10) * 10);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const chip = (v) => `<span class="chip" style="background:${color(v)};color:${v >= 50 ? "#fff" : "#16324a"}">${Math.round(v)}</span>`;
const fetchJSON = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });

let data, view = "best", shown = 25, map;

const VIEWS = {
  best: {
    note: () => `Areas where a large ${data.name} community and plenty of ${data.name} restaurants overlap.`,
    pick: (h) => h, },
  quiet: {
    note: () => `High scores with no mention nearby in the ${data.sources.length} national write-ups we checked. Local press may know them well.`,
    pick: (h) => h.filter((x) => x.score >= 45 && !x.near_praise && x.confidence !== "low"), },
  talked: {
    note: () => `Areas named in national write-ups, most-named first. Compare that with the score on the right.`,
    pick: (h) => h.filter((x) => x.praise.length).sort((a, b) => b.praise.length - a.praise.length || b.score - a.score), },
};

const streets = (h) => h.streets.length ? h.streets.join(" and ") : "";
const title = (h) => `${h.name}, ${h.state}`;
const picked = () => VIEWS[view].pick(data.hubs);

function drawList() {
  const all = picked();
  $("#view-note").textContent = VIEWS[view].note();
  $("#list").innerHTML = all.slice(0, shown).map((h) => {
    const sub = view === "talked"
      ? `Named by ${h.praise.length} of ${data.sources.length}, ranked ${h.rank} here`
      : streets(h) || `${h.restaurants} ${data.name} restaurants nearby`;
    return `<li><button data-id="${h.id}"><span class="n">${view === "talked" ? "" : h.rank}</span>
      <span><b>${esc(title(h))}</b><small>${esc(sub)}</small></span>${chip(h.score)}</button></li>`;
  }).join("");
  $("#more").hidden = all.length <= shown;
  if (map?.getSource("hubs")) map.getSource("hubs").setData(hubPoints());
}

function detail(h) {
  const share = h.population / Math.max(h.residents, 1);
  const pct = (100 * h.restaurants) / Math.max(h.all_restaurants, 1);
  const trust = {
    high: "High. The population estimate is solid and both signals agree.",
    medium: "Medium. The population estimate is a bit noisy here, or the two signals disagree somewhat.",
    low: "Low. Few people or restaurants to go on, or the two signals disagree.",
  }[h.confidence];
  const praise = data.sources.filter((s) => h.praise.includes(s.id));
  $("#detail").innerHTML = `
    <button class="plain" id="back">Back to all areas</button>
    <h2 tabindex="-1">${esc(title(h))}</h2>
    ${h.streets.length ? `<p class="start">Start around ${esc(streets(h))}.</p>` : ""}
    <div class="total">${chip(h.score)}<span>Ranked ${h.rank} in the US for ${esc(data.name)} food</span></div>
    <h3>Why it scores this way</h3>
    <div class="bar"><span>Community</span><i><span style="width:${h.community}%"></span></i><b>${Math.round(h.community)}</b></div>
    <div class="bar"><span>Restaurants</span><i><span style="width:${h.supply}%"></span></i><b>${Math.round(h.supply)}</b></div>
    <p>Within about 6 miles:</p>
    <ul>
      <li>About ${round(h.residents)} ${esc(data.name)} residents (give or take ${round(h.moe)}), or 1 in ${num(Math.max(1, Math.round(share)))} people</li>
      <li>About ${round(h.born)} people born in ${esc(data.born_in)}</li>
      <li>${num(h.restaurants)} ${esc(data.name)} restaurants, ${pct < 1 ? pct.toFixed(1) : Math.round(pct)}% of all places to eat</li>
    </ul>
    <h3>How sure we are</h3>
    <p>${trust}</p>
    <h3>What national writers say</h3>
    ${praise.length
      ? `<p>Named by ${praise.length} of the ${data.sources.length} write-ups we checked. This does not change the score.</p>
         <ul>${praise.map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher)}: ${esc(s.title)}</a>${s.year ? ` (${s.year})` : ""}</li>`).join("")}</ul>`
      : h.near_praise
        ? `<p>Not named itself, but a place within about 40 miles is.</p>`
        : `<p>None of the ${data.sources.length} write-ups we checked names this area. That may say more about the writers than the food.</p>`}`;
  $("#browse").hidden = true;
  $("#detail").hidden = false;
  $("#panel").scrollTop = 0;
  $("#back").onclick = () => { location.hash = ""; };
}

function route() {
  const id = decodeURIComponent(location.hash.slice(1));
  const h = data.hubs.find((x) => x.id === id);
  if (h) {
    detail(h);
    $("#detail h2").focus({ preventScroll: true });
    map?.[calm ? "jumpTo" : "flyTo"]({ center: [h.lon, h.lat], zoom: 10.4 });
  } else {
    const was = !$("#detail").hidden;
    $("#detail").hidden = true;
    $("#browse").hidden = false;
    if (was) home();
  }
  map?.getLayer("hub-on") && map.setFilter("hub-on", ["==", ["get", "id"], h ? h.id : ""]);
}

const home = (now) => map?.fitBounds([[-125, 24.3], [-66.5, 49.6]], { padding: innerWidth <= 760 ? 26 : 14, animate: !now && !calm });

const hubPoints = () => ({
  type: "FeatureCollection",
  features: picked().map((h) => ({
    type: "Feature", geometry: { type: "Point", coordinates: [h.lon, h.lat] },
    properties: { id: h.id, name: h.name, score: h.score, rank: h.rank },
  })),
});

function hexes() {
  // Zoomed out, a small hexagon would be invisible, so each level shows the best score inside it
  const full = Object.entries(data.cells).map(([id, s]) => [id + "ffffff", s]);
  return [4, 5, 6, 7].map((res) => {
    const best = new Map();
    for (const [id, s] of full) {
      const p = res === 7 ? id : cellToParent(id, res);
      if (!(best.get(p) >= s)) best.set(p, s);
    }
    return { res, geo: { type: "FeatureCollection", features: [...best].map(([id, s]) => ({
      type: "Feature", properties: { s }, geometry: { type: "Polygon", coordinates: [cellToBoundary(id, true)] } })) } };
  });
}

function addTiles() {
  // Streets, water and town names from OpenFreeMap. The map still works if this is unreachable.
  map.addSource("osm", { type: "vector", url: "https://tiles.openfreemap.org/planet" });
  const under = "hex-4", src = { source: "osm" };
  const road = (id, cls, minzoom, c, w) => map.addLayer({ id, ...src, type: "line", "source-layer": "transportation", minzoom,
    filter: ["in", ["get", "class"], ["literal", cls]],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": c, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], minzoom, w * 0.4, 15, w * 5] } }, under);
  map.addLayer({ id: "water", ...src, type: "fill", "source-layer": "water", paint: { "fill-color": "#c9e0ea" } }, under);
  road("minor", ["minor", "tertiary"], 11.5, "#dfe6e9", 0.7);
  road("main", ["primary", "secondary"], 8.5, "#cbd6db", 0.9);
  road("highway", ["motorway", "trunk"], 5.5, "#aebfc8", 1.1);
  map.addLayer({ id: "street-names", ...src, type: "symbol", "source-layer": "transportation_name", minzoom: 11.5,
    filter: ["in", ["get", "class"], ["literal", ["primary", "secondary", "tertiary"]]],
    layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 12.5 },
    paint: { "text-color": "#33495a", "text-halo-color": "#fff", "text-halo-width": 1.6 } });
  map.addLayer({ id: "towns", ...src, type: "symbol", "source-layer": "place", minzoom: 7.5,
    filter: ["in", ["get", "class"], ["literal", ["city", "town", "suburb"]]],
    layout: { "text-field": ["get", "name"], "text-font": ["Overpass"], "symbol-sort-key": ["coalesce", ["get", "rank"], 99],
      "text-size": ["match", ["get", "class"], "city", 15, 12.5], "text-max-width": 7 },
    paint: { "text-color": "#4b6273", "text-halo-color": "#fff", "text-halo-width": 1.6 } }, "hub-names");
}

async function drawMap() {
  const [states, counties] = await Promise.all([fetchJSON("data/states-10m.json"), fetchJSON("data/counties-10m.json")]);
  await document.fonts.load("600 14px Overpass").catch(() => {});
  map = new maplibregl.Map({
    container: "map", attributionControl: false, minZoom: 1.2, maxZoom: 15, dragRotate: false, pitchWithRotate: false,
    bounds: [[-125, 24.3], [-66.5, 49.6]], fitBoundsOptions: { padding: innerWidth <= 760 ? 26 : 14 },
    style: { version: 8, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#e3eaed" } }] },
  });
  window.foodMap = map;
  map.touchZoomRotate.disableRotation();
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  map.addControl(new maplibregl.AttributionControl({ compact: true,
    customAttribution: "US Census Bureau, Overture Maps Foundation" }), "bottom-right");
  if (innerWidth <= 760) $(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
  await new Promise((r) => map.once("load", r));

  const topo = window.topojson;
  const line = (t, k, f) => topo.mesh(t, t.objects[k], f);
  map.addSource("land", { type: "geojson", data: topo.merge(states, states.objects.states.geometries) });
  map.addSource("states", { type: "geojson", data: line(states, "states", (a, b) => a !== b) });
  map.addSource("counties", { type: "geojson", data: line(counties, "counties", (a, b) => a !== b) });
  map.addLayer({ id: "land", type: "fill", source: "land", paint: { "fill-color": "#fbfcfb" } });

  const zooms = { 4: [0, 5.2], 5: [5.2, 6.8], 6: [6.8, 8.6], 7: [8.6, 24] };
  for (const { res, geo } of hexes()) {
    map.addSource(`hex-${res}`, { type: "geojson", data: geo });
    map.addLayer({ id: `hex-${res}`, type: "fill", source: `hex-${res}`, minzoom: zooms[res][0], maxzoom: zooms[res][1],
      paint: { "fill-antialias": false, "fill-opacity": res === 7 ? ["interpolate", ["linear"], ["zoom"], 9, 0.7, 13, 0.35] : 0.82,
        "fill-color": ["step", ["get", "s"], RAMP[0], ...STOPS.slice(1).flatMap((s, i) => [s, RAMP[i + 1]])] } });
  }
  map.addLayer({ id: "counties", type: "line", source: "counties", minzoom: 5.5, paint: { "line-color": "#9fb2bd", "line-width": 0.5, "line-opacity": 0.6 } });
  map.addLayer({ id: "states", type: "line", source: "states", paint: { "line-color": "#8da3b0", "line-width": 1 } });

  map.addSource("hubs", { type: "geojson", data: hubPoints() });
  const size = (k) => ["interpolate", ["linear"], ["get", "score"], 25, 2.5 * k, 60, 6 * k, 100, 11 * k];
  map.addLayer({ id: "hubs", type: "circle", source: "hubs", layout: { "circle-sort-key": ["get", "score"] },
    paint: { "circle-color": "#16324a", "circle-stroke-color": "#fff", "circle-stroke-width": 1.5,
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, size(0.75), 9, size(1.15)] } });
  map.addLayer({ id: "hub-on", type: "circle", source: "hubs", filter: ["==", ["get", "id"], ""],
    paint: { "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": "#f2b600", "circle-stroke-width": 4, "circle-radius": 15 } });
  map.addLayer({ id: "hub-names", type: "symbol", source: "hubs",
    layout: { "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 14, "symbol-sort-key": ["get", "rank"],
      "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 0.9, "text-justify": "auto" },
    paint: { "text-color": "#16324a", "text-halo-color": "#fff", "text-halo-width": 2 } });
  for (const id of ["hubs", "hub-names"]) {
    map.on("click", id, (e) => { location.hash = e.features[0].properties.id; });
    map.on("mouseenter", id, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; });
  }
  const tip = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10 });
  map.on("mousemove", "hubs", (e) => {
    const h = data.hubs.find((x) => x.id === e.features[0].properties.id);
    tip.setLngLat([h.lon, h.lat]).setHTML(`<b>${esc(title(h))}</b><br>Score ${Math.round(h.score)}, ranked ${h.rank}`).addTo(map);
  });
  map.on("mouseleave", "hubs", () => tip.remove());
  map.on("zoomend", () => { $("#legend-note").textContent = map.getZoom() < 8.6 ? "Each hexagon shows its best spot." : "Hexagons are about 1.5 miles across."; });
  addTiles();
  document.body.dataset.ready = "1";
}

function about() {
  const t = data.test, s = t?.size_controlled;
  const row = (r) => `<tr><th>${esc(r.ranking)}</th><td>${r["strong@20"]}</td><td>${r["places@20"]}</td><td>${r["places@50"]}</td></tr>`;
  $("#about-body").innerHTML = `
    <h2>How this works</h2>
    <p>The map predicts where ${esc(data.name)} food is likely to be at its best. It does not review restaurants.</p>
    <h3>The score</h3>
    <p>Every spot gets two marks, then the two are combined so it needs both.</p>
    <ul>
      <li><b>Community:</b> how many ${esc(data.name)} residents live nearby and what share of people they are. People born in ${esc(data.born_in)} count double.</li>
      <li><b>Restaurants:</b> how many ${esc(data.name)} restaurants are nearby and what share of all places to eat they are.</li>
    </ul>
    <p>The top area in the country is set to 100. A 50 is not half as tasty.</p>
    ${t ? `<h3>Does it work?</h3>
    <p>Partly. We compared it with ${t.places} places named in ${data.sources.length} national write-ups. ${t.strong} of them were named by two or more.</p>
    <table><thead><tr><th>Ranking used</th><th>Named twice or more, in top 20</th><th>Any mention, in top 20</th><th>Any mention, in top 50</th></tr></thead>
    <tbody>${t.rows.map(row).join("")}</tbody></table>
    <p><b>The score did not beat simply picking the areas with the most restaurants of any kind.</b> National writers mostly cover big cities, so this test rewards size. Limiting it to the ${s.areas} biggest areas gave the same answer. So the map is good at finding ${esc(data.name)} food hubs, but there is no proof yet that a higher score means better food.</p>` : ""}
    <h3>What to watch for</h3>
    <ul>
      <li>Population figures are survey estimates, and small areas are noisy.</li>
      <li>Restaurant data misses some places and keeps some that have closed.</li>
      <li>The write-ups are few, and some are years old.</li>
      <li>Under the radar means missing from those write-ups, not unknown to locals.</li>
    </ul>
    <h3>Data</h3>
    <p>US Census Bureau, ${esc(data.census)}. Restaurants from <a href="https://overturemaps.org">Overture Maps Foundation</a>, release ${esc(data.restaurants)}. Write-ups collected ${esc(data.collected)}. Streets from <a href="https://openfreemap.org">OpenFreeMap</a>, &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</p>`;
  $("#about").showModal();
}

async function start() {
  const list = await fetchJSON("data/index.json");
  const want = new URLSearchParams(location.search).get("cuisine");
  const now = list.find((c) => c.id === want) || list[0];
  if (list.length > 1) {
    $("#picker").hidden = false;
    $("#cuisine-select").innerHTML = list.map((c) => `<option value="${c.id}" ${c === now ? "selected" : ""}>${esc(c.name)}</option>`).join("");
    $("#cuisine-select").onchange = (e) => { location.href = `?cuisine=${e.target.value}`; };
  }
  data = await fetchJSON(`data/${now.id}.json`);
  $("#cuisine").textContent = `${now.name} food`;
  document.title = `Where to find great ${now.name} food in the US`;
  document.querySelector(".ramp").innerHTML = RAMP.map((c, i) => `<span style="--c:${c}">${STOPS[i]}${i === 4 ? "+" : ""}</span>`).join("");
  document.querySelectorAll(".views button").forEach((b) => { b.onclick = () => {
    view = b.dataset.view; shown = 25;
    document.querySelectorAll(".views button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    drawList();
  }; });
  $("#list").onclick = (e) => { const b = e.target.closest("button"); if (b) location.hash = b.dataset.id; };
  $("#more").onclick = () => { shown += 25; drawList(); };
  $("#how").onclick = about;
  $("#about-close").onclick = () => $("#about").close();
  addEventListener("hashchange", route);
  drawList();
  route();
  try { await drawMap(); route(); } catch (e) {
    console.error(e);
    $("#legend").hidden = true;
    $("#map").innerHTML = `<p style="padding:24px">The map couldn't load in this browser. The list of areas still works.</p>`;
  }
}
start().catch((e) => { console.error(e); $("#view-note").textContent = "The data couldn't load. Refresh the page to try again."; });
