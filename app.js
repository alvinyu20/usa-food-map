import * as maplibregl from "./vendor/maplibre-gl.mjs";
import { cellToParent, cellToBoundary } from "./vendor/h3-js.mjs";

/* ---------- helpers ---------- */
const $ = (s) => document.querySelector(s);
const STOPS = [30, 40, 50, 60, 75];
const RAMP = ["#5c3166", "#93366f", "#c9486c", "#f0785a", "#ffc66b"];
const color = (v) => RAMP[Math.max(0, STOPS.findLastIndex((s) => v >= s))];
const num = (n) => n.toLocaleString("en-US");
const about10 = (n) => { const u = n >= 10000 ? 1000 : n >= 1000 ? 100 : 10; return num(Math.round(n / u) * u); };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const plain = (s) => s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const phone = () => innerWidth <= 760;
const chip = (v) => `<span class="chip" style="background:${color(v)};color:${v >= 60 ? "#141b2e" : "#fff"}">${Math.round(v)}</span>`;
const fetchJSON = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
const miles = (a, b, c, d) => {
  const r = Math.PI / 180, h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2;
  return 7918 * Math.asin(Math.sqrt(h));
};
const STATES = Object.fromEntries("AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC District of Columbia|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming".split("|").map((x) => [x.slice(0, 2), x.slice(3)]));

/* ---------- state ---------- */
let index = [], data = null, map = null, mapReady = false;
let view = "best", min = 30, query = "", me = null, open = null, hot = null;
const cache = new Map();
const title = (h) => `${h.name}, ${h.state}`;
const and = (list) => (list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list.at(-1)}` : list[0] || "");

/* ---------- what is behind an area: groups are communities, styles are kinds of restaurant ---------- */
const family = () => { const e = index.find((c) => c.id === data.id); return index.find((c) => c.id === (e?.parent || e?.id)); };
function behind(h) {
  const names = Object.fromEntries((family()?.parts || []).map((p) => [p.id, p]));
  const all = (h.parts || []).map((p) => ({ ...p, ...names[p.id] }));
  const groups = all.filter((p) => p.share !== undefined).sort((a, b) => b.share - a.share);
  const styles = all.filter((p) => p.share === undefined && p.restaurants >= 4 && p.times >= 1.5)
    .sort((a, b) => b.restaurants * Math.log(b.times) - a.restaurants * Math.log(a.times)).slice(0, 4);
  return { groups, styles };
}
function headline(h) {
  const { groups, styles } = behind(h), [a, b] = groups;
  if (a?.share >= 0.5) {
    const extra = groups.slice(1).find((p) => p.share >= 0.12 && p.times >= 1.5);
    return `Mostly ${a.name}${extra ? `, with a strong ${extra.name} side` : styles.length ? `, stands out for ${styles[0].short}` : ""}`;
  }
  if (a) return b?.share ? `${a.name} and ${b.name} lead` : `Mostly ${a.name}`;
  return styles.length ? `Stands out for ${and(styles.slice(0, 2).map((p) => p.short))}` : "";
}
const link = (h) => `#${data.id}${h ? `/${h.id}` : ""}`;

const VIEWS = {
  best: { pick: (h) => h, note: () => "" },
  quiet: { pick: (h) => h.filter((x) => x.score >= 45 && !x.near_praise && x.confidence !== "low"),
    note: () => `High scores, but none of the ${data.sources.length} national write-ups we checked mention them. Locals may know them well.` },
  talked: { pick: (h) => h.filter((x) => x.praise.length).sort((a, b) => b.praise.length - a.praise.length || b.score - a.score),
    note: () => "Named in national write-ups, most-named first. Compare that with the score." },
};

function picked() {
  let list = VIEWS[view].pick(data.hubs).filter((h) => h.score >= min);
  const q = plain(query.trim());
  if (q) list = list.filter((h) => plain(`${h.name}, ${h.state} ${STATES[h.state] || ""} ${h.streets.join(" ")}`).includes(q));
  if (me) list = list.map((h) => ({ ...h, away: miles(me[1], me[0], h.lat, h.lon) })).sort((a, b) => a.away - b.away);
  return list;
}

/* ---------- list ---------- */
function drawList() {
  const list = picked(), note = VIEWS[view].note();
  $("#note").textContent = note;
  $("#note").hidden = !note;
  $("#list").innerHTML = list.map((h) => {
    const lead = headline(h);
    const street = lead || (h.streets.length ? h.streets.join(" and ") : `${num(h.restaurants)} restaurants nearby`);
    const sub = me ? `${num(Math.round(h.away))} miles away` : view === "talked" ? `Named by ${h.praise.length} of ${data.sources.length}, ranked ${h.rank} here` : street;
    return `<li><button data-id="${h.id}"><span class="n">${h.rank}</span><span><b>${esc(title(h))}</b><small>${esc(sub)}</small></span>${chip(h.score)}</button></li>`;
  }).join("") || `<li class="none">No areas match. Try a lower score or a different search.</li>`;
  if (mapReady) map.getSource("hubs").setData(hubPoints(list));
}

function detail(h) {
  const list = picked(), at = list.findIndex((x) => x.id === h.id);
  const pct = (100 * h.restaurants) / Math.max(h.all_restaurants, 1);
  const trust = data.supply_only ? {
    high: "High for the count: there are plenty of restaurants. It says nothing about how good each one is.",
    medium: "Medium. There are only a few dozen restaurants to go on.",
    low: "Low. There are fewer than ten restaurants to go on.",
  }[h.confidence] : {
    high: "High. The population estimate is solid and both signals agree.",
    medium: "Medium. The population estimate is a bit noisy here, or the two signals disagree somewhat.",
    low: "Low. There are few people or restaurants to go on, or the two signals disagree.",
  }[h.confidence];
  const praise = data.sources.filter((s) => h.praise.includes(s.id)), n = data.sources.length;
  const { groups, styles } = behind(h), shown = groups.filter((p) => p.share >= 0.03).slice(0, 6);
  const mix = `${shown.length ? `<h3>Who is behind it</h3>${shown.map((p) => `
      <div class="part"><b>${p.map ? `<a href="#${p.id}">${esc(p.name)}</a>` : esc(p.name)}</b><em>${Math.round(p.share * 100)}%</em><i><span style="--w:${p.share * 100}%"></span></i>
      <small>About ${about10(p.residents)} residents, ${num(p.restaurants)} restaurant${p.restaurants === 1 ? "" : "s"}</small></div>`).join("")}` : ""}
    ${styles.length ? `<h3>Stands out for</h3><ul>${styles.map((p) => `<li>${esc(p.name)}: ${num(p.restaurants)} restaurants, ${p.times} times the usual share</li>`).join("")}</ul>
      <p class="soft">Counted from restaurant names and tags, so it misses places that don't say what they cook.</p>` : ""}`;
  const bar = (label, v) => `<div class="bar"><span>${label}</span><i><span style="--w:${v}%"></span></i><b>${Math.round(v)}</b></div>`;
  $("#detail").innerHTML = `
    <div class="steps"><button id="back">All areas</button>
      <span><button id="prev" ${at > 0 ? "" : "disabled"}>Previous</button><button id="next" ${at >= 0 && at < list.length - 1 ? "" : "disabled"}>Next</button></span></div>
    <h2 tabindex="-1">${esc(title(h))}</h2>
    ${h.streets.length ? `<p class="start">Start around ${esc(h.streets.join(" and "))}</p>` : ""}
    <div class="total">${chip(h.score)}<span>Ranked ${h.rank} in the US for ${esc(data.name)} food</span></div>
    ${mix}
    <h3>Why it scores this way</h3>
    ${data.supply_only ? `<p>${esc(data.supply_only)}</p>` : bar("Community", h.community)}${bar("Restaurants", h.supply)}
    <p>Within about 6 miles:</p>
    <ul>
      ${!data.counted ? "" : `<li>About ${about10(h.residents)} ${esc(data.name)} residents (give or take ${about10(h.moe)}), or 1 in ${num(Math.max(1, Math.round(h.population / Math.max(h.residents, 1))))} people${data.supply_only ? " (not part of the score)" : ""}</li>`}
      ${h.born == null ? "" : `<li>About ${about10(h.born)} people born in ${esc(data.born_in)}</li>`}
      <li>${num(h.restaurants)} ${esc(data.name)} restaurants, ${pct < 1 ? pct.toFixed(1) : Math.round(pct)}% of all places to eat</li>
    </ul>
    <h3>How sure we are</h3><p>${trust}</p>
    ${!n ? "" : `<h3>What national writers say</h3>${praise.length
      ? `<p>Named by ${praise.length} of the ${n} write-ups we checked. This does not change the score.</p>
         <ul>${praise.map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher)}: ${esc(s.title)}</a>${s.year ? ` (${s.year})` : ""}</li>`).join("")}</ul>`
      : h.near_praise ? "<p>Not named itself, but a place within about 40 miles is.</p>"
        : `<p>None of the ${n} write-ups we checked names this area. That may say more about the writers than the food.</p>`}`}`;
  $("#back").onclick = () => { location.hash = link(); };
  $("#prev").onclick = () => { location.hash = link(list[at - 1]); };
  $("#next").onclick = () => { location.hash = link(list[at + 1]); };
}

/* ---------- moving around: #vietnamese or #vietnamese/westminster-ca ---------- */
async function route() {
  const [cid, hid] = decodeURIComponent(location.hash.slice(1)).split("/");
  let entry = index.find((c) => c.id === cid) || index[0];
  if (entry.pool === false) entry = index.find((c) => c.parent === entry.id);  // a heading, so open its first map
  const changed = data?.id !== entry.id;
  if (changed) await load(entry);
  const h = data.hubs.find((x) => x.id === hid) || null, had = open;
  open = h;
  $("#browse").hidden = !!h;
  $("#detail").hidden = !h;
  if (h) {
    detail(h);
    $("#scroll").scrollTop = 0;
    $("#detail h2").focus({ preventScroll: true });
    if (phone() && sheet.at !== 1) sheet.to(1);
    fly(h);
  } else if (had || changed) {
    if (changed) $("#scroll").scrollTop = 0;
    if (had) document.querySelector(`#list [data-id="${had.id}"]`)?.focus();
    if (had) home();
  }
  if (mapReady) map.setFilter("hub-on", ["==", ["get", "id"], h ? h.id : ""]);
}

async function load(entry) {
  if (!cache.has(entry.id)) cache.set(entry.id, fetchJSON(`data/map/${entry.id}.json`));
  let next;
  try { next = await cache.get(entry.id); } catch (e) { cache.delete(entry.id); throw e; }
  data = next;
  $("#cuisine-name").textContent = data.name;
  $("#cuisine").classList.toggle("long", data.name.length > 18);
  $("#cuisine").setAttribute("aria-label", `${data.name}. Change cuisine`);
  $("#lead").textContent = `Where ${data.name} food is likely at its best`;
  document.title = `${data.name} food in the US`;
  $(".views").hidden = !data.sources.length;
  drawParts();
  if (!data.sources.length) setView("best"); else drawList();
  if (mapReady) await paintHexes();
}

function drawParts() {
  const f = family(), maps = (f?.parts || []).filter((p) => p.map), box = $("#parts");
  box.hidden = !maps.length;
  box.innerHTML = maps.length ? [...(f.pool === false ? [] : [{ id: f.id, name: "All" }]), ...maps].map((p) =>
    `<a href="#${p.id}" ${p.id === data.id ? 'aria-current="page"' : ""}>${esc(p.name)}</a>`).join("") : "";
  const on = box.querySelector("[aria-current]");
  if (on) box.scrollLeft = on.offsetLeft - box.offsetLeft - 40;
}

function setView(v) {
  view = v;
  document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === v));
  drawList();
}

/* ---------- cuisine picker: search by name, region or dish ---------- */
const picker = {
  hits: [], at: 0,
  show() { $("#pick-search").value = ""; this.draw(); $("#picker").showModal(); $("#pick-search").focus(); this.mark(true); },
  draw() {
    const q = plain($("#pick-search").value.trim());
    // Every category, its parts with their own map, and the rest of its parts as a way in
    const rate = (name, dishes = []) => {
      const n = plain(name);
      if (n.startsWith(q)) return [6];
      if (n.split(/[^a-z']+/).some((w) => w.startsWith(q))) return [5];
      if (n.includes(q)) return [4];
      const dish = dishes.find((d) => plain(d).includes(q));
      return dish ? [3, `Known for <mark>${esc(dish)}</mark>`] : [0];
    };
    const best = (c) => {
      if (!q) return [1];
      if (c.pool === false) return [rate(c.name)[0]];  // its parts all have maps, so they turn up themselves
      const own = rate(c.name, c.dishes);
      if (own[0]) return own;
      for (const p of (c.parts || []).filter((x) => !x.map)) {
        const [s, why] = rate(p.name, p.dishes);
        if (s) return [s - 0.5, why ? `${why}, a ${esc(p.name)} dish` : `Includes <mark>${esc(p.name)}</mark>`];
      }
      return [plain(c.region).includes(q) ? 1 : 0];
    };
    const why = new Map();
    const found = index.filter((c) => q || !c.parent).map((c) => { const [s, w] = best(c); if (w) why.set(c.id, w); return { c, s }; }).filter((x) => x.s);
    const groups = new Map();
    if (q) groups.set("", found.sort((a, b) => b.s - a.s || a.c.name.localeCompare(b.c.name)).map((x) => x.c));
    else for (const { c } of found) {
      groups.set(c.region, [...(groups.get(c.region) || []), c]);
    }
    this.hits = [...groups.values()].flat();
    this.at = q ? 0 : Math.max(0, this.hits.findIndex((c) => c.id === data?.id));
    let i = 0;
    $("#pick-list").innerHTML = this.hits.length ? [...groups].map(([region, list]) =>
      `<div role="group" ${region ? `aria-label="${esc(region)}"` : ""}>${region ? `<h3>${esc(region)}</h3>` : ""}<div class="grid">${list.map((c) => {
        const inside = c.parts?.length && (!q || c.pool === false) ? `Includes ${esc(c.parts.slice(0, 3).map((p) => p.short).join(", "))}${c.parts.length > 3 ? ` and ${c.parts.length - 3} more` : ""}` : "";
        return `<div class="opt ${c.id === data?.id ? "now" : ""}" role="option" id="opt-${i}" data-i="${i++}"><b>${esc(c.name)}</b><small>${why.get(c.id) || inside || `Best bet: ${esc(c.top[0] || "none yet")}`}</small></div>`;
      }).join("")}</div></div>`).join("") : `<p class="none">Nothing for “${esc($("#pick-search").value)}” yet.</p>`;
    this.mark();
  },
  mark(scroll) {
    document.querySelectorAll(".opt").forEach((o) => o.setAttribute("aria-selected", +o.dataset.i === this.at));
    const o = $(`#opt-${this.at}`);
    $("#pick-search").setAttribute("aria-activedescendant", o ? o.id : "");
    if (scroll) o?.scrollIntoView({ block: "nearest" });
  },
  choose(i) { const c = this.hits[i]; if (!c) return; $("#picker").close(); location.hash = `#${c.id}`; },
  key(e) {
    const top = (i) => $(`#opt-${i}`)?.offsetTop, cols = Math.max(1, this.hits.filter((_, i) => top(i) === top(0)).length);
    const step = { ArrowDown: cols, ArrowUp: -cols, ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (e.key === "Enter") { e.preventDefault(); this.choose(this.at); }
    else if (step && !(Math.abs(step) === 1 && cols > 1 && $("#pick-search").value)) {
      e.preventDefault();
      this.at = Math.min(this.hits.length - 1, Math.max(0, this.at + step));
      this.mark(true);
    }
  },
};

/* ---------- phone: a sheet you can drag to three heights ---------- */
const sheet = {
  at: 1, spots: () => [0, innerHeight * 0.42, innerHeight * 0.88 - 118],
  to(i) { this.at = i; $("#panel").style.setProperty("--y", `${this.spots()[i]}px`); },
  init() {
    let from = null, start = 0, moved = false;
    for (const el of [$("#handle"), $("#head")]) {
      el.addEventListener("pointerdown", (e) => { if (!phone()) return; from = e.clientY; start = this.spots()[this.at]; moved = false; });
      el.addEventListener("click", (e) => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);
    }
    addEventListener("pointermove", (e) => {
      if (from === null) return;
      if (Math.abs(e.clientY - from) > 6) moved = true;
      if (!moved) return;
      $("#panel").classList.add("drag");
      $("#panel").style.setProperty("--y", `${Math.max(0, Math.min(this.spots()[2], start + e.clientY - from))}px`);
    });
    const end = (e) => {
      if (from === null) return;
      $("#panel").classList.remove("drag");
      if (moved) {
        const y = start + e.clientY - from, s = this.spots();
        this.to(s.reduce((b, v, i) => (Math.abs(v - y) < Math.abs(s[b] - y) ? i : b), 0));
      }
      from = null;
    };
    addEventListener("pointerup", end);
    addEventListener("pointercancel", end);
    $("#handle").addEventListener("click", () => this.to(this.at === 0 ? 1 : this.at - 1));
    const fit = () => { if (phone()) this.to(this.at); else $("#panel").style.removeProperty("--y"); };
    addEventListener("resize", fit);
    fit();
  },
};

/* ---------- map ---------- */
const USA = [[-124.8, 24.4], [-66.8, 49.4]];
const room = () => (phone() ? { top: 74, left: 14, right: 14, bottom: innerHeight * 0.46 } : { top: 30, left: 462, right: 56, bottom: 40 });
const home = (now) => map?.fitBounds(USA, { padding: room(), animate: !now && !calm, duration: 1100 });
const fly = (h) => map?.[calm ? "jumpTo" : "flyTo"]({ center: [h.lon, h.lat], zoom: 10.6, duration: 1700,
  offset: phone() ? [0, -innerHeight * 0.2] : [198, 0] });

const hubPoints = (list, seen = new Set()) => ({ type: "FeatureCollection", features: list.map((h) => ({
  type: "Feature", geometry: { type: "Point", coordinates: [h.lon, h.lat] },
  // One label per city, even where a big city has several areas
  properties: { id: h.id, name: seen.has(title(h)) ? "" : (seen.add(title(h)), h.name), score: h.score, rank: h.rank } })) });

const LEVELS = { 4: [0, 5.2], 5: [5.2, 6.8], 6: [6.8, 8.6], 7: [8.6, 24] };
const hexOpacity = (res) => (+res === 7 ? 0.72 : 0.8);
const empty = { type: "FeatureCollection", features: [] };

function hexes() {
  // Zoomed out, a small hexagon would be invisible, so each level shows the best score inside it
  const full = Object.entries(data.cells).map(([id, s]) => [`${id}ffffff`, s]);
  return Object.keys(LEVELS).map((res) => {
    const best = new Map();
    for (const [id, s] of full) {
      const p = +res === 7 ? id : cellToParent(id, +res);
      if (!(best.get(p) >= s)) best.set(p, s);
    }
    return [res, { type: "FeatureCollection", features: [...best].map(([id, s]) => ({
      type: "Feature", properties: { s }, geometry: { type: "Polygon", coordinates: [cellToBoundary(id, true)] } })) }];
  });
}

async function paintHexes() {
  const fade = (on) => Object.keys(LEVELS).forEach((r) => map.setPaintProperty(`hex-${r}`, "fill-opacity", on ? hexOpacity(r) : 0));
  const now = data.id;
  fade(false);
  if (!calm) await new Promise((r) => setTimeout(r, 260));
  if (data.id !== now) return;
  for (const [res, geo] of hexes()) map.getSource(`hex-${res}`).setData(geo);
  drawList();
  fade(true);
}

function setMin(v) {
  min = v;
  $("#min-out").textContent = v;
  drawList();
  if (mapReady) Object.keys(LEVELS).forEach((r) => map.setFilter(`hex-${r}`, [">=", ["get", "s"], v]));
}

function setHot(id) {
  if (hot === id) return;
  hot = id;
  document.querySelectorAll("#list button.on").forEach((b) => b.classList.remove("on"));
  if (id) document.querySelector(`#list [data-id="${id}"]`)?.classList.add("on");
  if (mapReady) map.setFilter("hub-hot", ["==", ["get", "id"], id || ""]);
}

function addTiles() {
  // Streets, water and town names from OpenFreeMap. The map still works if this is unreachable.
  map.addSource("osm", { type: "vector", url: "https://tiles.openfreemap.org/planet" });
  const src = { source: "osm" }, under = "hex-4";
  const road = (id, cls, minzoom, c, w) => map.addLayer({ id, ...src, type: "line", "source-layer": "transportation", minzoom,
    filter: ["in", ["get", "class"], ["literal", cls]], layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": c, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], minzoom, w * 0.4, 15, w * 5] } }, "states");
  map.addLayer({ id: "water", ...src, type: "fill", "source-layer": "water", paint: { "fill-color": "#141b2e" } }, under);
  road("minor", ["minor", "tertiary"], 11.5, "rgba(255,255,255,.16)", 0.7);
  road("main", ["primary", "secondary"], 8.5, "rgba(255,255,255,.34)", 0.9);
  road("highway", ["motorway", "trunk"], 5.5, "rgba(255,255,255,.42)", 1);
  const label = { "text-color": "#d5dbea", "text-halo-color": "#141b2e", "text-halo-width": 1.6 };
  map.addLayer({ id: "street-names", ...src, type: "symbol", "source-layer": "transportation_name", minzoom: 11.5,
    filter: ["in", ["get", "class"], ["literal", ["primary", "secondary", "tertiary"]]],
    layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 12.5 }, paint: label });
  map.addLayer({ id: "towns", ...src, type: "symbol", "source-layer": "place", minzoom: 7.5,
    filter: ["in", ["get", "class"], ["literal", ["city", "town", "suburb"]]],
    layout: { "text-field": ["get", "name"], "text-font": ["Overpass"], "symbol-sort-key": ["coalesce", ["get", "rank"], 99],
      "text-size": ["match", ["get", "class"], "city", 15, 12.5], "text-max-width": 7 }, paint: label }, "hub-names");
}

async function drawMap() {
  map = new maplibregl.Map({
    container: "map", attributionControl: false, minZoom: 1.5, maxZoom: 15, dragRotate: false, pitchWithRotate: false,
    bounds: USA, fitBoundsOptions: { padding: room() },
    style: { version: 8, transition: { duration: 250, delay: 0 }, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#141b2e" } }] },
  });
  map.touchZoomRotate.disableRotation();
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "US Census Bureau, Overture Maps Foundation" }), "bottom-right");
  if (phone()) $(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
  const [states, counties] = await Promise.all([fetchJSON("data/map/states-10m.json"), fetchJSON("data/map/counties-10m.json"),
    document.fonts.load("600 14px Overpass").catch(() => {}), new Promise((r) => map.once("load", r))]);

  const topo = window.topojson, inner = (a, b) => a !== b;
  map.addSource("land", { type: "geojson", data: topo.merge(states, states.objects.states.geometries) });
  map.addSource("states", { type: "geojson", data: topo.mesh(states, states.objects.states, inner) });
  map.addSource("counties", { type: "geojson", data: topo.mesh(counties, counties.objects.counties, inner) });
  map.addLayer({ id: "land", type: "fill", source: "land", paint: { "fill-color": "#222c49" } });
  const ramp = (get) => ["step", ["get", get], RAMP[0], ...STOPS.slice(1).flatMap((s, i) => [s, RAMP[i + 1]])];
  for (const [res, [lo, hi]] of Object.entries(LEVELS)) {
    map.addSource(`hex-${res}`, { type: "geojson", data: empty });
    map.addLayer({ id: `hex-${res}`, type: "fill", source: `hex-${res}`, minzoom: lo, maxzoom: hi, filter: [">=", ["get", "s"], min],
      paint: { "fill-antialias": false, "fill-opacity": 0, "fill-opacity-transition": { duration: 300 }, "fill-color": ramp("s") } });
  }
  map.addLayer({ id: "counties", type: "line", source: "counties", minzoom: 5.8, paint: { "line-color": "#4a587b", "line-width": 0.5, "line-opacity": 0.55 } });
  map.addLayer({ id: "states", type: "line", source: "states", paint: { "line-color": "#46537a", "line-width": 1 } });

  map.addSource("hubs", { type: "geojson", data: empty });
  const grow = (a, b, c) => ["interpolate", ["linear"], ["get", "score"], 25, a, 60, b, 100, c];
  map.addLayer({ id: "glow", type: "circle", source: "hubs", maxzoom: 8,
    paint: { "circle-color": ramp("score"), "circle-blur": 1, "circle-opacity": 0.55, "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, grow(4, 10, 22), 6, grow(12, 34, 72)] } });
  map.addLayer({ id: "hubs", type: "circle", source: "hubs", layout: { "circle-sort-key": ["get", "score"] },
    paint: { "circle-color": ramp("score"), "circle-stroke-color": "#141b2e", "circle-stroke-width": 1.5,
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, grow(2, 4.5, 9), 9, grow(5, 8, 13)] } });
  const ring = (id, c) => map.addLayer({ id, type: "circle", source: "hubs", filter: ["==", ["get", "id"], ""],
    paint: { "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": c, "circle-stroke-width": 3, "circle-radius": 15 } });
  ring("hub-hot", "#f1f3f9");
  ring("hub-on", "#ffffff");
  map.addLayer({ id: "hub-names", type: "symbol", source: "hubs",
    layout: { "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 14, "symbol-sort-key": ["get", "rank"],
      "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 0.95, "text-justify": "auto" },
    paint: { "text-color": "#f1f3f9", "text-halo-color": "#141b2e", "text-halo-width": 1.8 } });

  const tip = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 14 });
  const canvas = map.getCanvas();
  map.on("mousemove", (e) => {
    const hub = map.queryRenderedFeatures([[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]], { layers: ["hubs"] })[0];
    if (hub) {
      const h = data.hubs.find((x) => x.id === hub.properties.id);
      canvas.style.cursor = "pointer";
      setHot(h.id);
      tip.setLngLat([h.lon, h.lat]).setHTML(`<b>${esc(title(h))}</b><br>Score ${Math.round(h.score)}, ranked ${h.rank}`).addTo(map);
      return;
    }
    canvas.style.cursor = "";
    setHot(null);
    const hex = map.getZoom() >= 6.8 && map.queryRenderedFeatures(e.point, { layers: ["hex-6", "hex-7"] })[0];
    if (hex) tip.setLngLat(e.lngLat).setHTML(`Score ${hex.properties.s}`).addTo(map); else tip.remove();
  });
  canvas.addEventListener("mouseleave", () => { tip.remove(); setHot(null); });
  map.on("click", (e) => {
    const r = matchMedia("(pointer: coarse)").matches ? 14 : 5;
    const f = map.queryRenderedFeatures([[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]], { layers: ["hubs", "hub-names"] })[0];
    if (f) location.hash = link({ id: f.properties.id });
  });
  addTiles();
  mapReady = true;
  await paintHexes();
}

/* ---------- about ---------- */
function about() {
  const t = data.test, s = t?.size_controlled, n = data.sources.length;
  const row = (r) => `<tr><th>${esc(r.ranking)}</th><td>${r["strong@20"]}</td><td>${r["places@20"]}</td><td>${r["places@50"]}</td></tr>`;
  $("#about-body").innerHTML = `
    <h2>How this works</h2>
    <p>The map predicts where a cuisine is likely to be at its best. It scores areas, not restaurants.</p>
    ${data.note ? `<p>${esc(data.note)}</p>` : ""}
    ${data.hubs.some((h) => h.parts) ? `<p>This map puts several cuisines or styles together, then shows which ones stand behind each area. The percentages under Who is behind it average each group's share of people and of restaurants.</p>` : ""}
    <h3>The score</h3>
    ${data.supply_only ? `<p>${esc(data.supply_only)} Most other maps also count the community.</p><ul>` : `<p>Every spot gets two marks, then the two are combined so it needs both.</p>
    <ul>
      <li><b>Community:</b> how many ${esc(data.name)} residents live nearby, and what share of people they are.${data.born_in ? ` People born in ${esc(data.born_in)} count double.` : ""}</li>`}
      <li><b>Restaurants:</b> how many ${esc(data.name)} restaurants are nearby, and what share of all places to eat they are. National chains are left out.</li>
    </ul>
    <p>The top area in the country is set to 100. A 50 is not half as tasty. Scores for different cuisines are not comparable.</p>
    ${t ? `<h3>Does it work?</h3>
    <p>Partly. We compared the ${esc(data.name)} map with ${t.places} places named in ${n} national write-ups. ${t.strong} of them were named by two or more.</p>
    <table><thead><tr><th>Ranking used</th><th>Named twice or more, in top 20</th><th>Any mention, in top 20</th><th>Any mention, in top 50</th></tr></thead>
    <tbody>${t.rows.map(row).join("")}</tbody></table>
    ${verdict(t)}` : `<h3>Does it work?</h3><p>The ${esc(data.name)} map has not been tested against outside sources yet.</p>`}
    <h3>What to watch for</h3>
    <ul>
      <li>Population figures are survey estimates, and small areas are noisy.</li>
      <li>Restaurant data misses some places and keeps some that have closed.</li>
      ${n ? `<li>The write-ups are few, and some are years old.</li><li>Under the radar means missing from those write-ups, not unknown to locals.</li>` : ""}
    </ul>
    <h3>Data</h3>
    <p>US Census Bureau, ${esc(data.census)}. Restaurants from <a href="https://overturemaps.org">Overture Maps Foundation</a>, release ${esc(data.restaurants)}.${data.collected ? ` Write-ups collected ${esc(data.collected)}.` : ""} Streets from <a href="https://openfreemap.org">OpenFreeMap</a>, &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</p>`;
  $("#about").showModal();
  $("#about").scrollTop = 0;
}

function verdict(t) {
  // Written from the numbers, so it stays true for every cuisine
  const get = (name) => t.rows.find((r) => r.ranking === name)["places@20"];
  const ours = get("This map's score"), plainCount = get("Most restaurants of any kind");
  return ours > plainCount
    ? `<p>The score found more of those places than simply picking the areas with the most restaurants of any kind. The write-ups are few, so treat that as a good sign rather than proof that a higher score means better food.</p>`
    : `<p><b>The score did not beat simply picking the areas with the most restaurants of any kind.</b> National writers mostly cover big cities, so this test rewards size. There is no proof yet that a higher score means better food.</p>`;
}

/* ---------- start ---------- */
async function start() {
  $("#min").style.setProperty("--ramp", `linear-gradient(90deg, ${RAMP.map((c, i) => `${c} ${((STOPS[i] - 30) / 60) * 100}% ${(((STOPS[i + 1] ?? 90) - 30) / 60) * 100}%`).join(",")})`);
  $(".ticks").innerHTML = "<span>30</span><span>60</span><span>90</span>";
  document.querySelectorAll("[data-view]").forEach((b) => { b.onclick = () => setView(b.dataset.view); });
  $("#list").onclick = (e) => { const b = e.target.closest("button"); if (b) location.hash = link({ id: b.dataset.id }); };
  $("#list").onpointerover = (e) => { const b = e.target.closest("button"); if (e.pointerType === "mouse") setHot(b?.dataset.id || null); };
  $("#list").onpointerleave = () => setHot(null);
  $("#find").oninput = (e) => { query = e.target.value; drawList(); };
  $("#min").oninput = (e) => setMin(+e.target.value);
  $("#near").onclick = () => {
    const b = $("#near");
    if (me) { me = null; b.setAttribute("aria-pressed", false); return drawList(); }
    b.textContent = "Finding you";
    const done = (ok) => { b.textContent = "Near me"; b.setAttribute("aria-pressed", ok); drawList(); };
    const fail = () => { done(false); $("#note").hidden = false; $("#note").textContent = "Your browser didn't share a location. Search for your city instead."; };
    if (!navigator.geolocation) return fail();
    navigator.geolocation.getCurrentPosition((p) => { me = [p.coords.longitude, p.coords.latitude]; done(true); }, fail, { timeout: 10000 });
  };
  $("#cuisine").onclick = () => picker.show();
  $("#pick-search").oninput = () => picker.draw();
  $("#pick-search").onkeydown = (e) => picker.key(e);
  $("#pick-list").onclick = (e) => { const o = e.target.closest(".opt"); if (o) picker.choose(+o.dataset.i); };
  $("#pick-list").onpointermove = (e) => { const o = e.target.closest(".opt"); if (o && +o.dataset.i !== picker.at) { picker.at = +o.dataset.i; picker.mark(); } };
  for (const d of [$("#picker"), $("#about")]) d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  $("#how").onclick = about;
  $("#about-close").onclick = () => $("#about").close();
  addEventListener("keydown", (e) => {
    if (e.target.matches("input") || $("dialog[open]") || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "/") { e.preventDefault(); picker.show(); }
    if (e.key === "Escape" && open) location.hash = link();
  });
  sheet.init();
  index = await fetchJSON("data/map/index.json");
  const go = () => route().catch((e) => { console.error(e); $("#lead").textContent = "That cuisine couldn't load. Refresh the page to try again."; });
  addEventListener("hashchange", go);
  await go();
  try {
    await drawMap();
    if (open) { map.setFilter("hub-on", ["==", ["get", "id"], open.id]); fly(open); }
  } catch (e) {
    console.error(e);
    mapReady = false; map = null;
    $("#legend").hidden = true;
    $("#map").innerHTML = "<p>The map couldn't load in this browser. The list of areas still works.</p>";
  }
  document.body.dataset.ready = "1";
}
start().catch((e) => { console.error(e); $("#cuisine-name").textContent = "USA food map"; $("#lead").textContent = "The data couldn't load. Refresh the page to try again."; });
