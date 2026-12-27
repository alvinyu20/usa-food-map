/* The Map tab: a globe where foods fly in from the places they come from and land where they're best in the US.
   MapLibre draws the globe and handles the gestures. Flights are drawn on a canvas laid over it. */
import * as maplibregl from "./vendor/maplibre-gl.mjs";
import { atlas, checked, color, ink, miles, word } from "./cities.js";
import { WORLD, esc } from "./explore.js";

const $ = (s) => document.querySelector(s);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const phone = () => innerWidth <= 760;
const get = (u) => fetch(u, { cache: "no-cache" }).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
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
/* Dishes in flight fade out before they reach the headline */
new ResizeObserver(() => { const i = $("#intro"), s = $("#world").style; s.setProperty("--w", `${i.offsetLeft + i.offsetWidth}px`); s.setProperty("--h", `${i.offsetTop + i.offsetHeight}px`); }).observe($("#intro"));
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
  const l = mode.food ? spots.filter((s) => s.food === mode.food && !s.local) : mode.part === undefined ? spots : spots.filter((s) => s.part === mode.part);
  return chosen && !l.includes(chosen) ? [...l, chosen] : l;
}
const wantedHomes = () => (mode.food ? homes.filter((h) => h.food === mode.food) : mode.part === undefined ? homes : homes.filter((h) => h.part === mode.part));

function box() {
  // The part of the screen that is free: under the headline, above the buttons
  const intro = $("#intro"), open = !intro.classList.contains("away");
  if (phone()) return { top: open ? intro.offsetTop + intro.offsetHeight + 26 : 96, left: 24, right: W - 26, bottom: chosen ? $("#card").offsetTop - 34 : H - 176 };
  return { top: 40, left: 44, right: W - 44, bottom: H - 96, keep: [...(open ? [[0, 0, intro.offsetLeft + intro.offsetWidth + 14, intro.offsetTop + intro.offsetHeight + 24]] : []), ...(chosen ? [[0, $("#card").offsetTop - 40, 480, H]] : []), [W - 400, H - 190, W, H]] };
}
/* Every plate gets one fixed zoom level where it first fits next to the stronger ones. So zooming in only adds plates,
   zooming out only takes them away, and moving around never swaps one for another */
const TOP = 13, plans = new Map();
/* From the top of a plate's score to the bottom of its name, which can take up to three lines */
const tall = (s) => (s.home ? 54 : (phone() ? 86 : 94) + 14 * Math.min(2, Math.floor(about.get(s.food).short.length / 15)));
function plan() {
  const key = `${mode.food || ""}/${mode.part ?? ""}/${phone()}`;
  if (plans.has(key)) return plans.get(key);
  const born = new Map(), w = phone() ? 80 : 98, taken = [], pixels = (z) => (512 * 2 ** z) / 360;
  const list = wanted().filter((s) => !mode.food || s.food === mode.food);
  // One that is far weaker than the best food within 25 miles stays a dot. Further in, what counts is how strong a food
  // is right there, not how high it places in the country
  const gold = (s) => s.score >= 80, strong = (s) => (gold(s) ? 100 : 0) + s.score + (s.rank === 1 ? 3 : 0) - (s.alone ? 0 : 10);
  const best = (s) => Math.max(...list.map((t) => (Math.abs(t.lat - s.lat) < 0.37 && miles(s.lat, s.lon, t.lat, t.lon) < 25 ? t.score : 0)));
  const plates = mode.food ? list : list.filter((s) => s.score >= best(s) * 0.75);
  const near = [...plates].sort((a, b) => rate(b) - rate(a)), close = mode.food ? near : [...plates].sort((a, b) => strong(b) - strong(a));
  // How far in (pixels per degree) before two plates have room, and before the same food may show again. Within 45 miles
  // that is only for places worth the trip, up close
  const room = (a, b) => {
    const cos = Math.cos(a.lat * rad), flat = a.home || b.home, dx = Math.abs(a.lon - b.lon) * (flat ? cos : 1), dy = Math.abs(a.lat - b.lat) / (flat ? 1 : cos), ww = a.home ? 70 : w, w2 = b.home ? 70 : w;
    const twice = !mode.food && !flat && a.food === b.food;
    const again = twice && miles(a.lat, a.lon, b.lat, b.lon) < 45 ? (gold(a) && gold(b) ? pixels(9.5) : Infinity) : 0;
    return Math.max(again, Math.min((ww + w2) / 2 / dx, tall(a.lat > b.lat ? a : b) / dy), twice ? 220 / Math.hypot(dx, dy) : 0);
  };
  const hits = (a, b, px) => px < room(a, b);
  // The view of the whole country decides who comes first. Further out, the weakest of those step back one by one
  const start = Math.min(4, usZoom() - (mode.all ? 0.15 : 0.5));
  for (const s of near) if (!(start < 3.6 && mode.all && s.score < 60) && !taken.some((t) => hits(s, t, pixels(start)))) { taken.push(s); born.set(s.key, start); }
  let left = [...taken];
  for (let z = start; left.length > 1 && z > 0; z -= 0.25) {
    const px = pixels(z - 0.25), stay = [];
    for (const s of left) if (!stay.some((t) => hits(s, t, px))) stay.push(s);
    for (const s of left) born.set(s.key, stay.includes(s) ? 0 : z - 0.2);
    left = stay;
  }
  // The strongest always shows. Colombian food is all on the East Coast, where only one plate fits, and a tall headline on a phone pushes the view further out than expected
  for (const s of left) born.set(s.key, 0);
  // Further in, strongest first: each one shows from where it has room beside every stronger one, whether or not that one
  // is showing yet. So a weaker food never takes the spot of a stronger one
  for (const s of close) {
    if (born.has(s.key)) continue;
    const z = Math.max(start + 0.25, mode.all && s.score < 60 ? 3.6 : 0, Math.log2((Math.max(...taken.map((t) => room(s, t))) * 360) / 512));
    if (z <= TOP) { taken.push(s); born.set(s.key, z); }
  }
  // The countries foods come from fill in around them, countries before their regions
  const lands = [...wantedHomes()].sort((a, b) => b.weight - a.weight), set = [];
  for (let z = 0.5; z <= 6; z += 0.25) {
    for (const m of lands) {
      if (born.has(m.key) || (z < 2.6 && !m.alone && !mode.food) || set.some((t) => hits(m, t, pixels(z))) || taken.some((t) => hits(m, t, pixels(Math.max(z, born.get(t.key)))))) continue;
      set.push(m); born.set(m.key, z);
    }
  }
  plans.set(key, born);
  return born;
}
let settle = 0;
function arrange(slow) {
  if (!ready || !on || busy) return;
  const born = plan(), z = map.getZoom() + 0.01, globe = globeNow(), keep = new Map(), intro = $("#intro"), w = phone() ? 80 : 98;
  const under = !intro.classList.contains("away") && [intro.offsetLeft + intro.offsetWidth + 14, intro.offsetTop + intro.offsetHeight + 24], mine = chosen && map.project([chosen.lon, chosen.lat]);
  const c = map.getCenter(), up = vec([c.lng, c.lat]), whole = mode.all && atUSA();
  const tools = phone() ? $("#tools").getBoundingClientRect().top - $("#globe").getBoundingClientRect().top : H;
  let seen = 0;
  for (const s of [...wanted(), ...wantedHomes()]) {
    if (s !== chosen && !(born.get(s.key) <= z)) continue;
    if (s.home && whole) continue;  // the opening view is about the US
    const v = vec([s.lon, s.lat]), facing = v[0] * up[0] + v[1] * up[1] + v[2] * up[2];
    if (facing < (z < 3 ? 0.42 : 0.7) || (globe && behind(globe, [s.lon, s.lat]))) continue;  // around the back, or squeezed at the edge
    const p = map.project([s.lon, s.lat]);
    if (p.x < -70 || p.x > W + 70 || p.y < -70 || p.y > H + 70) continue;  // plates wait just off the screen, so they don't pop in at the edge
    if (under && p.x < under[0] && p.y < under[1]) continue;  // the headline
    if (s.home && p.y > tools - 30) continue;  // a country behind the buttons
    if (mine && s !== chosen && Math.abs(p.x - mine.x) < w + 6 && Math.abs(p.y - mine.y) < tall(p.y < mine.y ? s : chosen) + 14) continue;  // room for the one you picked
    keep.set(s.key, s);
    if (p.x > 0 && p.x < W && p.y > 60 && p.y < H - 60) seen++;
  }
  for (const [k, pin] of pins) if (!keep.has(k)) drop(k, pin);
  let n = 0;
  for (const [k, s] of keep) if (!pins.has(k)) add(s, slow ? 40 * n++ : Math.min(12 * n++, 200));
  mark(); lost(seen);
}
/* Nothing on the screen: point to the closest dish */
function lost(seen) {
  const b = $("#nearest"), c = map.getCenter();
  b.hidden = !!(seen || chosen || isWide() || map.isMoving());
  if (b.hidden) return;
  const s = wanted().filter((x) => plan().has(x.key)).map((x) => [miles(c.lat, c.lng, x.lat, x.lon), x]).sort((x, y) => x[0] - y[0])[0]?.[1];
  if (!s || miles(c.lat, c.lng, s.lat, s.lon) > 900) { b.hidden = true; return; }
  b.innerHTML = `<span>Nearest: ${esc(about.get(s.food).short)} in ${esc(s.name)}</span>${RIGHT}`;
  b.onclick = () => { b.hidden = true; map.flyTo({ center: [s.lon, s.lat], zoom: Math.max(plan().get(s.key), Math.min(map.getZoom(), 6.5)), duration: calm ? 0 : 1100, essential: true }); };
}
function add(s, wait) {
  const el = document.createElement("div"), a = about.get(s.food);
  el.className = `pinned${s.home ? " home" : ""}`;
  if (!s.home) el.style.setProperty("--ring", color(s.score));
  el.innerHTML = s.home ? `<button aria-label="${esc(s.label)}, home of ${esc(a.short)} food"><img src="img/plates/${a.img}.webp" alt=""><b>${esc(s.label)}</b></button>`
    : `<button aria-label="${esc(a.short)} ${esc(s.name)} ${Math.round(s.score)} out of 100, ${s.state}"><img src="img/plates/${a.img}.webp" alt=""><b>${esc(a.short)}</b> <small>${esc(s.name)}</small> <i style="${ink(s.score)}">${Math.round(s.score)}</i></button>`;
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
let fitted = 99;  // the zoom that shows the whole country beside what is on screen now
const toUSA = (time = 1500) => (fitted = map.cameraForBounds(USA, { padding: room() })?.zoom ?? 99, side()) ? map.easeTo({ center: [-96, 38.5], zoom: Math.log2(Math.min((W * 0.6 - 30) / 82, (H - 90) / 46)), offset: [W * 0.17, -26], duration: calm ? 0 : time, essential: true, easing: ease }) : map.fitBounds(USA, { padding: room(), duration: calm ? 0 : time, essential: true, easing: ease });
const wide = () => Math.log2((Math.min(W, H * (phone() ? 0.62 : 0.84)) * 0.96 * Math.PI) / 512);  // the zoom that shows the whole globe
const isWide = () => map.getZoom() < Math.min(wide() + 0.45, fitted - 0.08);
/* Are we looking at the whole country? If not, the button takes you back to it */
const usZoom = () => { const p = phone() ? { x: 28, y: 330 } : { x: Math.min(500, W * 0.37) + 50, y: 160 }; return Math.log2(Math.min((W - p.x) / 57.6, (H - p.y) / 31) * (360 / 512)); };
const atUSA = () => { const c = map.getCenter(); return !isWide() && map.getZoom() < Math.min(usZoom(), 4.2) + 0.7 && c.lng > -128 && c.lng < -64 && c.lat > 14 && c.lat < 56; };

/* ---------- what you picked ---------- */
function headline() {
  const box = $("#intro"), f = mode.food && about.get(mode.food), told = f && foods[mode.food];
  const leave = `<button class="leave" type="button">All cuisines</button>`;
  box.innerHTML = f ? `${leave}<div class="one"><h1>${esc(f.short)}</h1></div><p>${esc(told.story)}</p><div class="go">${goes(f)}</div>`
    : mode.part !== undefined ? `${leave}<h1>${esc(WORLD[mode.part][0])}</h1><p>Tap a dish to see how it got there.</p>`
    : `<h1>Where every world cuisine is best in the US</h1><p>Our picks follow immigrant communities and where cuisines cluster, not reviews.</p>`;
  box.classList.remove("away");
  box.querySelector(".leave")?.addEventListener("click", everything);
}
function globeLine() { $("#intro").innerHTML = "<h1>Spin the globe</h1><p>Tap a dish to see where in the US it landed.</p>"; $("#intro").classList.remove("away"); }
const everything = () => { change({ all: true }); const h = $("#intro h1"); h.tabIndex = -1; h.focus({ preventScroll: true }); };
const away = () => $("#intro").classList.add("away");
function rail() {
  const f = mode.food, chip = (k, name, here) => `<button data-part="${k}" aria-pressed="${here}">${esc(name)}</button>`;
  const held = $("#parts-of-world").contains(document.activeElement);
  $("#parts-of-world").innerHTML = chip("all", "All", !f && mode.part === undefined) + WORLD.map(([name], i) => chip(i, name, mode.part === i)).join("");
  if (held) ($("#parts-of-world [aria-pressed=true]") || $("#parts-of-world button")).focus({ preventScroll: true });
  ($("#parts-of-world [aria-pressed=true]") || $("#parts-of-world button")).scrollIntoView({ block: "nearest", inline: "center", behavior: calm ? "auto" : "smooth" });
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
/* From any dish: what the food is, and where else it's best */
const BOWL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.500 11h17a8.500 8.500 0 0 1-17 0zM9 7.500c-1.200-1.200 1.200-2 0-3.500M14 7.500c-1.200-1.200 1.200-2 0-3.500"/></svg>', TOWN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V9l5-3v14M9 20V4h6v16M15 20v-9h5v9M2.500 20h19"/></svg>';
const goes = (c) => `${c.guide ? `<a href="food/${c.id}/">${BOWL}Food guide</a>` : ""}<a href="#${c.id}">${TOWN}Top places</a>`;
function card(s) {
  const a = about.get(s.food), h = foods[s.food], text = s.story || h.story, source = s.story ? s.source : h.source;
  const el = $("#card");
  el.hidden = true; void el.offsetWidth;  // so it slides in again
  el.innerHTML = `<button class="shut" aria-label="Close">${X}</button>
    <div class="row"><img src="img/plates/${a.img}.webp" alt=""><div><h2 tabindex="-1">${esc(a.short)}</h2><p>${esc(s.name)}, ${s.state}<br>${word(s.score)}</p></div><em style="${ink(s.score)}">${s.score}</em></div>
    <p class="told">${esc(text)}${checked(source)}</p>
    <div class="go">${goes(a)}</div>
    <div class="acts"><button class="step" data-by="-1" aria-label="Previous">${LEFT}</button><a class="main" href="#${s.food}/${s.id}"><span>More on ${esc(s.name)}</span></a><button class="step" data-by="1" aria-label="Next">${RIGHT}</button></div>`;
  el.hidden = false;
  el.querySelector("h2").focus({ preventScroll: true });
  $("#world").classList.add("carded");
  el.querySelector(".shut").onclick = () => { shut(); if (phone() || mode.food) { headline(); toUSA(); } };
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
  const [data, states, countries] = await Promise.all([get("data/world.json"), get("data/map/states-10m.json"), get("data/map/world.json")]);
  foods = Object.fromEntries(Object.entries(data.foods).map(([k, [name, lon, lat, story, source]]) => [k, { name, lon, lat, story, source }]));
  spots = data.spots.filter(([food]) => about.get(food)?.img).map(([food, id, name, state, lon, lat, score, rank, story, source]) => ({ key: `${food}/${id}`, food, id, name, state, lon, lat, score, rank, story, source, local: rank > 14, part: partOf(food), alone: alone(food) }));
  homes = Object.entries(foods).filter(([k, h]) => h.lon != null && about.get(k)?.img).map(([food, h]) => ({ key: `home/${food}`, food, home: true, alone: alone(food), lon: h.lon, lat: h.lat, part: partOf(food), weight: (alone(food) ? 100 : 0) + (about.get(food).score || 0) / 2 + (about.get(food).parent ? 0 : 60), label: h.name.replace(/^the ([A-Z])/, "$1").split(",")[0] }));
  fitSky();
  map = new maplibregl.Map({ container: "globe", attributionControl: false, minZoom: 0, maxZoom: TOP, dragRotate: false, pitchWithRotate: false, touchPitch: false, center: [-58, 30], zoom: wide(),
    style: { version: 8, projection: { type: "globe" }, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#1a2442" } }] } });
  map.touchZoomRotate.disableRotation();
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "US Census Bureau, Overture Maps Foundation, Natural Earth" }), "bottom-right");
  $("#globe .maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
  await new Promise((r) => map.once("load", r));
  const topo = window.topojson, c = countries.objects.countries;  // every country but the US, cut at the date line (scripts/build_world.py)
  map.addSource("land", { type: "geojson", data: topo.merge(countries, c.geometries) });
  map.addSource("borders", { type: "geojson", data: topo.mesh(countries, c, (a, b) => a !== b) });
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
  map.addSource("names", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({ id: "names", type: "symbol", source: "names", minzoom: 4.6, layout: { "text-field": ["get", "n"], "text-font": ["Overpass"], "text-size": ["interpolate", ["linear"], ["zoom"], 4.6, 12, 8, 15], "symbol-sort-key": ["-", 0, ["get", "p"]], "text-padding": 14, "text-max-width": 8, "text-anchor": "top", "text-offset": [0, 0.7] },
    paint: { "text-color": "#c3cbe0", "text-halo-color": "#232d4c", "text-halo-width": 1.6, "text-opacity": ["interpolate", ["linear"], ["zoom"], 4.6, 0, 5.2, 1] } }, "glow");
  const closer = () => {
    if (map.getZoom() < 4.2) return;
    map.off("zoom", closer);
    Promise.all([atlas.load(), get("data/map/counties-10m.json"), document.fonts.load("600 14px Overpass").catch(() => {})]).then(([, counties]) => {
      map.getSource("names").setData({ type: "FeatureCollection", features: atlas.list.map((c) => ({ type: "Feature", properties: { n: c.name, p: c.people || 0 }, geometry: { type: "Point", coordinates: [c.lon, c.lat] } })) });
      map.addSource("counties", { type: "geojson", data: topo.mesh(counties, counties.objects.counties, (a, b) => a !== b) });
      map.addLayer({ id: "counties", type: "line", source: "counties", minzoom: 5, paint: { "line-color": "#2b3659", "line-width": 0.8, "line-opacity": ["interpolate", ["linear"], ["zoom"], 5, 0, 6.2, 1] } }, "states");
    }).catch(() => map.on("zoom", closer));
  };
  map.on("zoom", closer);
  // Close in, streets and real shorelines from OpenFreeMap, like the cuisine maps. Without them the map still works
  const streets = () => {
    if (map.getZoom() < 8.5) return;
    map.off("zoom", streets);
    map.addSource("osm", { type: "vector", url: "https://tiles.openfreemap.org/planet" });
    map.addLayer({ id: "water", source: "osm", type: "fill", "source-layer": "water", minzoom: 8.5, paint: { "fill-color": "#1a2442" } }, "states");
    const road = (id, cls, minzoom, c, w) => map.addLayer({ id, source: "osm", type: "line", "source-layer": "transportation", minzoom, filter: ["in", ["get", "class"], ["literal", cls]], layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": c, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], minzoom, w * 0.4, 15, w * 5] } }, "states");
    road("minor", ["minor", "tertiary"], 11.5, "rgba(255,255,255,.07)", 0.7);
    road("main", ["primary", "secondary"], 9.5, "rgba(255,255,255,.13)", 0.9);
    road("highway", ["motorway", "trunk"], 8.5, "rgba(255,255,255,.2)", 1);
    map.addLayer({ id: "hoods", source: "osm", type: "symbol", "source-layer": "place", minzoom: 10.5, filter: ["in", ["get", "class"], ["literal", ["suburb", "neighbourhood"]]],
      layout: { "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 12.5, "text-max-width": 7, "text-padding": 10, "symbol-sort-key": ["coalesce", ["get", "rank"], 99] }, paint: { "text-color": "#adb7ce", "text-halo-color": "#232d4c", "text-halo-width": 1.6 } }, "names");
  };
  map.on("zoom", streets);
  ready = true;
  map.on("move", () => { again(); if (!busy) soon(160); $("#spin span").textContent = atUSA() ? "Whole world" : "Whole US"; $("#nearest").hidden = true; });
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
    // A random cuisine, always to its best place in the US, and none twice until every one has come up
    const drawn = new Set();
    $("#luck").onclick = () => {
      if (!ready) return;
      const all = spots.filter((s) => s.rank === 1 && s.score >= 60 && s.food !== chosen?.food && foods[s.food].lon != null && from(s) > 1000);
      let l = all.filter((s) => !drawn.has(s.food));
      if (!l.length) { drawn.clear(); l = all; }
      const s = l[Math.floor(Math.random() * l.length)];
      drawn.add(s.food); mode = { all: true }; rail(); journey(s); lights();
    };
    $("#spin").onclick = () => { if (!ready) return; stop(); if (!atUSA()) { shut(true); headline(); toUSA(); } else { shut(true); globeLine(); map.easeTo({ zoom: wide(), center: mode.food && foods[mode.food].lon != null ? [foods[mode.food].lon, foods[mode.food].lat] : [38, 24], duration: calm ? 0 : 2200, easing: ease, essential: true }); } };
    addEventListener("keydown", (e) => { if (e.key !== "Escape" || !on || document.querySelector("dialog[open]")) return; if (chosen) { shut(); if (mode.food) headline(); } else if (!mode.all) everything(); });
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
  /* The Map tab pressed while already on it: start over */
  reset() { if (ready && on) { shut(true); change({ all: true }); } },
  hide() { if (!on) return; on = false; stop(); flights = []; rings = []; if (ready) ink2d.clearRect(0, 0, W, H); },
};
