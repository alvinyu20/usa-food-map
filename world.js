/* The Map tab: a globe where foods fly in from the places they come from and land where they're best in the US.
   MapLibre draws the globe and handles the gestures. Flights are drawn on a canvas laid over it. */
import * as maplibregl from "./vendor/maplibre-gl.mjs";
import { checked, color, ink, miles, word } from "./cities.js";
import { WORLD, esc } from "./explore.js";

const $ = (s) => document.querySelector(s);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const phone = () => innerWidth <= 760;
const get = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
const rad = Math.PI / 180;
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
const USA = [[-124.6, 25], [-67, 49.3]];
const LEFT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 5l-7 7 7 7"/></svg>', RIGHT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9.5 5l7 7-7 7"/></svg>', X = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';

let map = null, ready = false, begun = false, on = false, about = null, foods = {}, spots = [], homes = [];
let mode = { all: true }, chosen = null, pins = new Map(), flights = [], rings = [], lines = [], trip = 0, busy = 0;

/* ---------- the shortest way over the globe ---------- */
const vec = ([x, y]) => [Math.cos(y * rad) * Math.cos(x * rad), Math.cos(y * rad) * Math.sin(x * rad), Math.sin(y * rad)];
function way(a, b) {
  const p = vec(a), q = vec(b), w = Math.acos(Math.min(1, Math.max(-1, p[0] * q[0] + p[1] * q[1] + p[2] * q[2]))) || 1e-6;
  const at = (t) => { const i = Math.sin((1 - t) * w) / Math.sin(w), j = Math.sin(t * w) / Math.sin(w), v = p.map((x, k) => x * i + q[k] * j); return [Math.atan2(v[1], v[0]) / rad, Math.asin(Math.min(1, Math.max(-1, v[2]))) / rad]; };
  return { at, far: w };
}

/* ---------- drawing over the globe ---------- */
const sky = $("#sky"), ink2d = sky.getContext("2d"), faces = new Map();
let W = 0, H = 0, asked = 0;
function fitSky() { const d = Math.min(devicePixelRatio || 1, 2); W = sky.clientWidth; H = sky.clientHeight; sky.width = W * d; sky.height = H * d; ink2d.setTransform(d, 0, 0, d, 0, 0); }
/* A photo cut to a circle once, so drawing it in flight is cheap */
function face(id) {
  if (faces.has(id)) return faces.get(id);
  const c = document.createElement("canvas"), i = new Image(); c.width = c.height = 96; faces.set(id, null);
  i.onload = () => { const x = c.getContext("2d"); x.beginPath(); x.arc(48, 48, 46, 0, 7); x.clip(); x.drawImage(i, 0, 0, 96, 96); faces.set(id, c); };
  i.src = `img/plates/${about.get(id).img}.webp`;
  return null;
}
/* Past the horizon: the camera sits about one and a half screens above the ground */
const behind = (globe, at) => { const v = vec(at); return v[0] * globe.up[0] + v[1] * globe.up[1] + v[2] * globe.up[2] < globe.r / (globe.r + H * 1.5); };
/* Where a point above the ground shows up on screen, or null when the globe is in front of it */
function seen(globe, at, lift) {
  const p = map.project(at);
  if (!globe) return { x: p.x, y: p.y - lift * 260 };
  const hid = behind(globe, at);
  const x = globe.x + (p.x - globe.x) * (1 + lift), y = globe.y + (p.y - globe.y) * (1 + lift);
  return hid && Math.hypot(x - globe.x, y - globe.y) < globe.r ? null : { x, y };
}
function globeNow() {
  const z = map.getZoom();
  if (z > 4.6) return null;
  const c = map.getCenter(), p = map.project(c);
  return { x: p.x, y: p.y, r: (512 * 2 ** z) / (2 * Math.PI) / Math.cos(c.lat * rad), up: vec([c.lng, c.lat]) };
}
function stroke(globe, f, from, to, wide, tint, fade) {
  const n = Math.max(2, Math.ceil((to - from) * 44));
  let last = null;
  for (let i = 0; i <= n; i++) {
    const t = from + ((to - from) * i) / n, p = seen(globe, f.way.at(t), f.high * Math.sin(Math.PI * t));
    if (p && last) { ink2d.globalAlpha = fade ? (i / n) ** 1.6 * 0.95 : 0.42; ink2d.lineWidth = fade ? wide * (0.35 + (0.65 * i) / n) : wide; ink2d.strokeStyle = tint; ink2d.beginPath(); ink2d.moveTo(last.x, last.y); ink2d.lineTo(p.x, p.y); ink2d.stroke(); }
    last = p;
  }
  ink2d.globalAlpha = 1;
  return last;
}
function paint(now) {
  asked = 0;
  if (!on || !ready) return;
  ink2d.clearRect(0, 0, W, H);
  const globe = globeNow();
  ink2d.lineCap = "round";
  for (const l of lines) { const t = Math.min(1, (now - l.start) / 900); if (t > 0) stroke(globe, l, 0, calm ? 1 : ease(t), 1.4, l.tint, false); }
  flights = flights.filter((f) => {
    const t = (now - f.start) / f.time;
    if (t < 0) return true;
    if (t >= 1) { rings.push({ at: f.to, start: now, tint: f.tint }); f.done?.(); return false; }
    const e = f.follow ? ease(t) : t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2, tail = Math.max(0, e - 0.3), head = stroke(globe, f, tail, e, f.follow ? 4 : 3, f.tint, true), pic = face(f.food);
    if (head) {
      const r = (f.follow ? 24 : 13) * Math.min(1, t * 7);
      ink2d.beginPath(); ink2d.arc(head.x, head.y, r + 2, 0, 7); ink2d.fillStyle = f.tint; ink2d.fill();
      if (pic) ink2d.drawImage(pic, head.x - r, head.y - r, r * 2, r * 2);
    }
    f.move?.(e);
    return true;
  });
  rings = rings.filter((r) => {
    const t = (now - r.start) / 750, p = seen(globe, r.at, 0);
    if (t >= 1) return false;
    if (p) { ink2d.globalAlpha = (1 - t) * 0.9; ink2d.strokeStyle = r.tint; ink2d.lineWidth = 3 * (1 - t) + 0.5; ink2d.beginPath(); ink2d.arc(p.x, p.y, 16 + 42 * (1 - (1 - t) ** 3), 0, 7); ink2d.stroke(); ink2d.globalAlpha = 1; }
    return true;
  });
  if (flights.length || rings.length || lines.some((l) => now - l.start < 900)) again();
}
const again = () => { if (!asked) asked = requestAnimationFrame(paint); };

function flight(s, { wait = 0, time, follow = false, done, move } = {}) {
  const h = foods[s.food]; if (h?.lon == null) return null;
  const w = way([h.lon, h.lat], [s.lon, s.lat]);
  const f = { food: s.food, way: w, to: [s.lon, s.lat], high: Math.min(0.32, 0.06 + w.far * 0.11), tint: color(Math.max(s.score, 40)), start: performance.now() + wait, time: time || 1100 + w.far * 350, follow, done, move };
  flights.push(f); again();
  return f;
}

/* ---------- which plates to show ---------- */
const partOf = (food) => WORLD.findIndex(([, ...regions]) => regions.includes(about.get(food).region));
const alone = (food) => { const up = about.get(food).parent; return !up || about.get(up).group || up === "american"; };  // Sichuan waits its turn behind Chinese
/* The best place in the US for a food comes first, then other strong places. Zooming in makes room for the rest */
const PICKS = ["thai/portland-or"];  // always worth showing (Alvin asked for more than Leavenworth in the Northwest)
function rate(s) { return s.score + (PICKS.includes(s.key) ? 40 : 0) + (s.rank === 1 ? Math.max(0, Math.min(70, (s.score - 30) * 1.4)) : 0) - Math.min(s.rank - 1, 12) * 7 - (s.alone ? 0 : 60); }
function wanted() {
  const l = mode.food ? spots.filter((s) => s.food === mode.food) : mode.part === undefined ? spots : spots.filter((s) => s.part === mode.part);
  return chosen && !l.includes(chosen) ? [...l, chosen] : l;
}
const wantedHomes = () => (mode.food ? homes.filter((h) => h.food === mode.food) : mode.part === undefined ? homes : homes.filter((h) => h.part === mode.part));

function box() {
  // The part of the screen that is free: under the headline, above the buttons
  const intro = $("#intro"), open = !intro.classList.contains("away");
  if (phone()) return { top: open ? intro.offsetTop + intro.offsetHeight + 26 : 96, left: 24, right: W - 26, bottom: chosen ? $("#card").offsetTop - 34 : H - 150 };
  return { top: 40, left: 44, right: W - 44, bottom: H - 96, keep: [...(open ? [[0, 0, intro.offsetLeft + intro.offsetWidth + 14, intro.offsetTop + intro.offsetHeight + 24]] : []), ...(chosen ? [[0, $("#card").offsetTop - 40, 480, H]] : []), [W - 400, H - 190, W, H]] };
}
let settle = 0;
function arrange(slow) {
  if (!ready || !on || busy) return;
  const b = box(), w = phone() ? 80 : 98, h = phone() ? 72 : 82, taken = [], keep = new Map(), most = phone() ? 22 : 46, z = map.getZoom(), globe = globeNow();
  const here = (x) => { if (globe && behind(globe, [x.lon, x.lat])) return null; const p = map.project([x.lon, x.lat]); return p.x < b.left || p.x > b.right || p.y < b.top || p.y > b.bottom || b.keep?.some((k) => p.x > k[0] && p.x < k[2] && p.y > k[1] && p.y < k[3]) ? null : p; };
  const clear = (p, ww, hh) => !taken.some((t) => Math.abs(t.x - p.x) < (t.w + ww) / 2 && Math.abs(t.y - p.y) < (t.h + hh) / 2);
  const line = wanted().map((s) => [rate(s) + (pins.has(s.key) ? 14 : 0) + (chosen === s ? 999 : 0) + (z > 5 && !s.alone ? 45 : 0), s]).sort((a, c) => c[0] - a[0]);
  const near = [], far = isWide() && !chosen;
  // Looking at the whole globe, the plates are the places foods come from
  for (const [, s] of far ? [] : line) {
    if (keep.size >= most) break;
    if (z < 3.6 && mode.all && s.score < 60 && s !== chosen) continue;  // from far away, only the strong ones
    const p = here(s); if (!p || !clear(p, w, h)) continue;
    // Not the same dish twice side by side, unless it's the one you asked for
    if (!mode.food && near.some((n) => n.food === s.food && Math.hypot(n.x - p.x, n.y - p.y) < 220)) continue;
    taken.push({ x: p.x, y: p.y, w: s === chosen ? w + 14 : w, h: s === chosen ? h + 26 : h }); near.push({ food: s.food, x: p.x, y: p.y }); keep.set(s.key, s);
  }
  for (const m of wantedHomes().sort((a, c) => c.weight - a.weight)) {
    if (z > 5.2 && !mode.food) break;
    if (far && !m.alone && !mode.food) continue;  // countries before their regions
    const p = here(m), ww = far ? 60 : 70, hh = far ? 46 : 54; if (!p || !clear(p, ww, hh)) continue;
    taken.push({ x: p.x, y: p.y, w: ww, h: hh }); keep.set(m.key, m);
  }
  for (const [k, pin] of pins) if (!keep.has(k)) drop(k, pin);
  let n = 0;
  for (const [k, s] of keep) if (!pins.has(k)) add(s, slow ? 40 * n++ : 25 * n++);
  mark();
}
function add(s, wait) {
  const el = document.createElement("div"), a = about.get(s.food);
  el.className = `pinned${s.home ? " home" : ""}`;
  if (!s.home) el.style.setProperty("--ring", color(s.score));
  el.innerHTML = s.home ? `<button aria-label="${esc(s.label)}, home of ${esc(a.short)} food"><img src="img/plates/${a.img}.webp" alt=""><b>${esc(s.label)}</b></button>`
    : `<button aria-label="${esc(a.short)} ${esc(s.name)}, ${s.state}, ${s.score} out of 100"><img src="img/plates/${a.img}.webp" alt=""><b>${esc(a.short)}</b> <small>${esc(s.name)}</small></button>`;
  el.firstChild.onclick = (e) => { e.stopPropagation(); s.home ? pickFood(s.food) : pick(s); };
  const m = new maplibregl.Marker({ element: el, anchor: "center", opacityWhenCovered: "0" }).setLngLat([s.lon, s.lat]).addTo(map);
  const pin = { m, el, s }; pins.set(s.key, pin);
  setTimeout(() => el.classList.add("in"), calm ? 0 : wait + 20);
}
function drop(k, pin) { pins.delete(k); pin.el.classList.add("out"); setTimeout(() => pin.m.remove(), calm ? 0 : 230); }
const mark = () => pins.forEach((p) => p.el.classList.toggle("on", p.s === chosen));
function soon(wait = 90) { if (settle) return; settle = setTimeout(() => { settle = 0; arrange(); }, wait); }

function lights() {
  if (!ready) return;
  map.getSource("spots").setData({ type: "FeatureCollection", features: wanted().map((s) => ({ type: "Feature", properties: { k: s.key, score: s.score }, geometry: { type: "Point", coordinates: [s.lon, s.lat] } })) });
}

/* ---------- the camera ---------- */
const room = () => {
  if (!phone() && W < H) return { top: 230, bottom: 150, left: 40, right: 40 };
  if (!phone()) return { top: 60, bottom: 100, left: Math.min(500, W * 0.37), right: 50 };
  const b = box(); return { top: Math.max(100, b.top - 6), bottom: H - b.bottom - 10, left: 14, right: 14 };
};
const side = () => !phone() && H < 480;  // a phone on its side: the country goes to the right of the words
const toUSA = (time = 1500) => side() ? map.easeTo({ center: [-96, 38.5], zoom: Math.log2(Math.min((W * 0.6 - 30) / 82, (H - 90) / 46)), offset: [W * 0.17, -26], duration: calm ? 0 : time, essential: true, easing: ease }) : map.fitBounds(USA, { padding: room(), duration: calm ? 0 : time, essential: true, easing: ease });
const wide = () => Math.log2((Math.min(W, H * (phone() ? 0.62 : 0.84)) * 0.96 * Math.PI) / 512);  // the zoom that shows the whole globe
const isWide = () => map.getZoom() < wide() + 0.45;

/* ---------- what you picked ---------- */
function headline() {
  const box = $("#intro"), f = mode.food && about.get(mode.food), told = f && foods[mode.food];
  box.innerHTML = f ? `<h1>${esc(f.short)}</h1><p>${esc(told.story)}</p><a href="#${f.id}">Open the full map</a>`
    : mode.part !== undefined ? `<h1>${esc(WORLD[mode.part][0])}</h1><p>Tap a dish to see how it got there.</p>`
    : `<h1>Where every world cuisine is best in the US</h1><p>Our picks follow immigrant communities and where cuisines cluster, not reviews.</p>`;
  box.classList.remove("away");
}
function globeLine() { $("#intro").innerHTML = "<h1>Spin the globe</h1><p>Tap a dish to see where in the US it landed.</p>"; $("#intro").classList.remove("away"); }
const away = () => $("#intro").classList.add("away");
function rail() {
  const f = mode.food && about.get(mode.food), chip = (k, name, here) => `<button data-part="${k}" aria-pressed="${here}">${esc(name)}</button>`;
  const held = $("#parts-of-world").contains(document.activeElement);
  $("#parts-of-world").innerHTML = (f ? `<button data-part="all" aria-pressed="true" aria-label="Stop showing only ${esc(f.short)}">${esc(f.short)}${X}</button>` : "")
    + chip("all", "All", !f && mode.part === undefined) + WORLD.map(([name], i) => chip(i, name, mode.part === i)).join("");
  if (held) $("#parts-of-world [aria-pressed=true]")?.focus({ preventScroll: true });
  $("#parts-of-world [aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "center", behavior: calm ? "auto" : "smooth" });
}
/* Dishes leave home and land on the places on screen */
function send(list, gap = 90) {
  if (calm) return;
  list.forEach((s, i) => flight(s, { wait: 120 + i * gap }));
}
function change(next) {
  stop(); shut(true);
  mode = next; lines = []; flights = []; rings = [];
  headline(); rail(); lights();
  for (const [k, pin] of pins) if (!pin.s.home || !wantedHomes().includes(pin.s)) drop(k, pin);
  const best = [...wanted()].sort((a, b) => rate(b) - rate(a)), used = new Set(), list = mode.food ? best.slice(0, 14) : best.filter((s) => !used.has(s.food) && used.add(s.food)).slice(0, phone() ? 14 : 22);
  if (mode.food && foods[mode.food].lon != null) lines = list.map((s, i) => { const h = foods[mode.food], w = way([h.lon, h.lat], [s.lon, s.lat]); return { way: w, high: Math.min(0.32, 0.06 + w.far * 0.11), tint: color(Math.max(s.score, 40)), start: performance.now() + 200 + i * 60 }; });
  toUSA(); again();
  send(list, mode.food ? 60 : 80);
}
const pickFood = (food) => { change({ food }); const h = $("#intro h1"); h.tabIndex = -1; h.focus({ preventScroll: true }); };

const from = (s) => { const h = foods[s.food]; return h?.lon == null ? 0 : Math.round(miles(h.lat, h.lon, s.lat, s.lon) / 100) * 100; };
const order = () => { const used = new Set(), l = [...wanted()].sort((a, b) => rate(b) - rate(a)); return mode.food ? l : l.filter((s) => s.alone && !used.has(s.food) && used.add(s.food)); };
function card(s) {
  const a = about.get(s.food), h = foods[s.food], far = from(s), text = s.story || h.story, source = s.story ? s.source : h.source;
  const el = $("#card");
  el.hidden = true; void el.offsetWidth;  // so it slides in again
  el.innerHTML = `<button class="shut" aria-label="Close">${X}</button>
    <div class="row"><img src="img/plates/${a.img}.webp" alt=""><div><h2 tabindex="-1">${esc(a.short)}</h2><p>${esc(s.name)}, ${s.state}<br>${word(s.score)}</p></div><em style="${ink(s.score)}">${s.score}</em></div>
    <p class="told">${esc(text)}${checked(source)}</p>
    ${far && !calm ? `<button class="trip"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.500v15l13-7.500z"/></svg>${far.toLocaleString("en-US")} miles from ${esc(h.name.split(",")[0])}</button>` : ""}
    <div class="acts"><button class="step" data-by="-1" aria-label="Previous">${LEFT}</button><a class="main" href="#${s.food}/${s.id}">See the details</a>${mode.food ? "" : `<button class="more-of">All spots</button>`}<button class="step" data-by="1" aria-label="Next">${RIGHT}</button></div>`;
  el.hidden = false;
  el.querySelector("h2").focus({ preventScroll: true });
  $("#world").classList.add("carded");
  el.querySelector(".shut").onclick = () => { shut(); if (phone()) toUSA(); };
  el.querySelector(".trip")?.addEventListener("click", () => journey(s));
  el.querySelector(".more-of")?.addEventListener("click", () => pickFood(s.food));
  el.querySelectorAll(".step").forEach((b) => { b.onclick = () => step(+b.dataset.by); });
}
function step(by) {
  const l = order(), at = l.findIndex((s) => s.food === chosen?.food && s.key === chosen.key), near = at < 0 ? l.findIndex((s) => s.food === chosen?.food) : at;
  pick(l[(near + by + l.length) % l.length]);
}
function pick(s, still) {
  stop(); away();
  chosen = s; card(s); mark(); busy = 0;
  if (!still) {
    map.flyTo({ center: [s.lon, s.lat], zoom: Math.max(map.getZoom(), phone() ? 4.4 : 4.9), duration: calm ? 0 : 1500, curve: 1.3, essential: true, offset: phone() ? [0, -($("#card").offsetHeight / 2) + 10] : side() ? [W * 0.22, -10] : [0, 0] });
    if (!calm) flight(s, { time: 1500 });
  }
  arrange();
}
function shut(quiet) { const back = !quiet && $("#card").contains(document.activeElement) && pins.get(chosen?.key)?.el.firstChild; chosen = null; $("#card").hidden = true; $("#world").classList.remove("carded"); mark(); if (!quiet) soon(); if (back) back.focus({ preventScroll: true }); }

/* Start where the food comes from and follow it all the way */
function journey(s) {
  const h = foods[s.food];
  if (h?.lon == null || calm) return pick(s);
  stop(); shut(true); away();
  const me = ++trip, z = Math.max(wide() + 0.9, 2), end = phone() ? 4.8 : 5.2;
  busy = 1; lines = []; flights = [];
  for (const [k, pin] of pins) drop(k, pin);
  const start = homes.find((x) => x.food === s.food); add(start, 0);
  map.easeTo({ center: [h.lon, h.lat], zoom: z, duration: 1300, easing: ease, essential: true });
  setTimeout(() => {
    if (me !== trip) return;
    const far = way([h.lon, h.lat], [s.lon, s.lat]).far;
    flight(s, { time: 2000 + far * 750, follow: true, wait: 250,
      move: (t) => { if (me !== trip) return; const at = flights.find((f) => f.follow)?.way.at(t); if (at) map.jumpTo({ center: at, zoom: z + (end - z) * t ** 3 - Math.sin(Math.PI * t) * Math.min(0.6, far * 0.3) }); },
      done: () => { if (me !== trip) return; busy = 0; drop(start.key, pins.get(start.key) || { el: document.createElement("i"), m: { remove() {} } }); pick(s, true); map.easeTo({ center: [s.lon, s.lat], zoom: end, offset: phone() ? [0, -($("#card").offsetHeight / 2) + 10] : side() ? [W * 0.22, -10] : [0, 0], duration: 500, essential: true }); } });
  }, 1350);
}
function stop() { trip++; busy = 0; flights = flights.filter((f) => !f.follow); }

/* ---------- start ---------- */
async function build() {
  const [data, states, countries] = await Promise.all([get("data/world.json"), get("data/map/states-10m.json"), get("data/map/world-110m.json")]);
  foods = Object.fromEntries(Object.entries(data.foods).map(([k, [name, lon, lat, story, source]]) => [k, { name, lon, lat, story, source }]));
  spots = data.spots.filter(([food]) => about.get(food)?.img).map(([food, id, name, state, lon, lat, score, rank, story, source]) => ({ key: `${food}/${id}`, food, id, name, state, lon, lat, score, rank, story, source, part: partOf(food), alone: alone(food) }));
  homes = Object.entries(foods).filter(([k, h]) => h.lon != null && about.get(k)?.img).map(([food, h]) => ({ key: `home/${food}`, food, home: true, alone: alone(food), lon: h.lon, lat: h.lat, part: partOf(food), weight: (alone(food) ? 100 : 0) + (about.get(food).score || 0) / 2 + (about.get(food).parent ? 0 : 60), label: h.name.replace(/^the ([A-Z])/, "$1").split(",")[0] }));
  fitSky();
  map = new maplibregl.Map({ container: "globe", attributionControl: false, minZoom: 0, maxZoom: 9, dragRotate: false, pitchWithRotate: false, touchPitch: false, center: [-58, 30], zoom: wide(),
    style: { version: 8, projection: { type: "globe" }, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#1a2442" } }] } });
  map.touchZoomRotate.disableRotation();
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "US Census Bureau, Overture Maps Foundation, Natural Earth" }), "bottom-right");
  $("#globe .maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
  await new Promise((r) => map.once("load", r));
  const topo = window.topojson, c = countries.objects.countries, us = (g) => g.id === "840";
  map.addSource("land", { type: "geojson", data: topo.merge(countries, c.geometries.filter((g) => !us(g))) });
  map.addSource("borders", { type: "geojson", data: topo.mesh(countries, c, (a, b) => a !== b && !us(a) && !us(b)) });
  map.addSource("usa", { type: "geojson", data: topo.merge(states, states.objects.states.geometries) });
  map.addSource("states", { type: "geojson", data: topo.mesh(states, states.objects.states, (a, b) => a !== b) });
  map.addSource("spots", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({ id: "land", type: "fill", source: "land", paint: { "fill-color": "#27324f" } });
  map.addLayer({ id: "borders", type: "line", source: "borders", paint: { "line-color": "#1a2442", "line-width": 0.7 } });
  map.addLayer({ id: "usa", type: "fill", source: "usa", paint: { "fill-color": "#3a4872" } });
  map.addLayer({ id: "states", type: "line", source: "states", paint: { "line-color": "#27324f", "line-width": ["interpolate", ["linear"], ["zoom"], 1, 0.4, 5, 1.2] } });
  const tint = ["step", ["get", "score"], "#743570", 40, "#a13a70", 50, "#c9486c", 60, "#f0785a", 80, "#ffc66b"];
  map.addLayer({ id: "glow", type: "circle", source: "spots", paint: { "circle-color": tint, "circle-blur": 1, "circle-opacity": 0.3, "circle-radius": ["interpolate", ["linear"], ["zoom"], 0, 3, 3, ["*", 0.17, ["get", "score"]], 8, ["*", 0.5, ["get", "score"]]] } });
  map.addLayer({ id: "dots", type: "circle", source: "spots", layout: { "circle-sort-key": ["get", "score"] }, paint: { "circle-color": tint, "circle-opacity": ["interpolate", ["linear"], ["zoom"], 1, 0.55, 4, 0.95], "circle-radius": ["interpolate", ["linear"], ["zoom"], 0, 0.8, 3, 2.6, 8, 7] } });
  ready = true;
  map.on("move", () => { again(); if (!busy) soon(160); $("#spin").setAttribute("aria-pressed", isWide()); $("#spin span").textContent = isWide() ? "Back to the US" : "Whole world"; });
  map.on("moveend", () => { clearTimeout(settle); settle = 0; arrange(); });
  for (const e of ["dragstart", "zoomstart"]) map.on(e, (x) => { if (x.originalEvent) { stop(); if (!mode.food) away(); } });
  map.on("click", (e) => {
    // A light on the map without a plate can be tapped too
    const r = phone() ? 16 : 7, f = map.queryRenderedFeatures([[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]], { layers: ["dots"] }).sort((a, b) => b.properties.score - a.properties.score)[0];
    if (f) pick(spots.find((s) => s.key === f.properties.k)); else if (chosen) shut();
  });
  addEventListener("resize", () => { fitSky(); again(); soon(); });
}

/* A few more dishes fly in while nobody touches the map. It stops at the first tap or key, or after four */
function idle() {
  let left = 4;
  const end = () => { clearInterval(timer); for (const e of ["pointerdown", "keydown", "wheel"]) removeEventListener(e, end, true); };
  const timer = setInterval(() => {
    if (!on || !ready || busy || chosen || document.hidden || flights.length || map.isMoving()) return;
    const l = [...pins.values()].filter((p) => !p.s.home && foods[p.s.food].lon != null), p = l[Math.floor(Math.random() * l.length)];
    if (p) flight(p.s, { time: 2200 });
    if (!--left) end();
  }, 3600);
  for (const e of ["pointerdown", "keydown", "wheel"]) addEventListener(e, end, true);
}

export const world = {
  async show(index, byId) {
    on = true; about = byId;
    if (begun) { if (ready) { map.resize(); fitSky(); arrange(); again(); } return; }
    begun = true;
    headline(); rail();
    $("#parts-of-world").onclick = (e) => { const b = e.target.closest("[data-part]"); if (b && ready) change(b.dataset.part === "all" ? { all: true } : { part: +b.dataset.part }); };
    $("#luck").onclick = () => { if (!ready) return; const l = spots.filter((s) => s.rank <= 3 && s.score >= 55 && s.food !== chosen?.food && foods[s.food].lon != null && from(s) > 1000); mode = { all: true }; rail(); journey(l[Math.floor(Math.random() * l.length)]); lights(); };
    $("#spin").onclick = () => { if (!ready) return; stop(); if (isWide()) { headline(); toUSA(); } else { shut(true); globeLine(); map.easeTo({ zoom: wide(), center: mode.food && foods[mode.food].lon != null ? [foods[mode.food].lon, foods[mode.food].lat] : [38, 24], duration: calm ? 0 : 2200, easing: ease, essential: true }); } };
    addEventListener("keydown", (e) => { if (e.key === "Escape" && on && chosen && !document.querySelector("dialog[open]")) shut(); });
    let x0 = null;  // swipe the card for the next place
    $("#card").addEventListener("pointerdown", (e) => { x0 = e.clientX; });
    $("#card").addEventListener("pointerup", (e) => { if (x0 !== null && Math.abs(e.clientX - x0) > 60) step(e.clientX < x0 ? 1 : -1); x0 = null; });
    try { await build(); } catch (e) {
      console.error(e);
      begun = false; ready = false; map = null;
      $("#globe").innerHTML = '<p>The map couldn\'t load in this browser. <a href="#cuisines">Browse the cuisines</a> instead.</p>';
      $("#tools").hidden = $("#parts-of-world").hidden = true;
      return;
    }
    document.body.dataset.world = "1";
    lights();
    if (calm) { toUSA(0); arrange(); return; }
    // The opening: foods leave home while the globe turns to the US, and become plates where they land
    const seenOnce = (() => { try { const s = sessionStorage.getItem("flown"); sessionStorage.setItem("flown", "1"); return s; } catch { return null; } })();
    if (seenOnce) { idle(); toUSA(0); arrange(true); send(order().slice(0, 6), 260); return; }
    idle();
    toUSA(2900);
    send(order().slice(0, phone() ? 18 : 28), 75);
  },
  hide() { if (!on) return; on = false; stop(); flights = []; rings = []; if (ready) ink2d.clearRect(0, 0, W, H); },
};
