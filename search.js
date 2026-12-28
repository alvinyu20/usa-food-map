/* Finds what someone typed: names first, then a food plus a place ("dim sum seattle"), then likely typos */
import { atlas, fit, plain, STATES } from "./cities.js";
/* A real button to empty a search box, because the browser's own X is too small for a thumb */
export function wipe(input) {
  const b = document.createElement("button");
  b.type = "button"; b.className = "wipe"; b.setAttribute("aria-label", "Clear search");
  b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>`;
  b.onpointerdown = (e) => e.preventDefault(); // keeps the keyboard up
  b.onclick = () => { input.value = ""; input.dispatchEvent(new Event("input", { bubbles: true })); input.focus(); };
  input.after(b);
}

const SAME = { bbq: "barbecue", "k bbq": "korean barbecue", kbbq: "korean barbecue", dimsum: "dim sum", boba: "bubble tea" };
const AROUND = /\b(near me|near by|nearby|around me|close to me|near here|around here)\b/;
const EDGE = /^(?:(?:the|best|good|great|find|get|eat|where|to|for|is|a|some)\s+)+|(?:\s+(?:food|cuisine|restaurants?|places?|spots?|in|near|around|at|the|for))+$/g;
const trim = (q) => q.replace(EDGE, "").trim();

export const lib = {
  all: null, byId: new Map(), wait: null,
  load() {
    this.wait ||= fetch(new URL("data/explore.json", import.meta.url), { cache: "no-cache" }).then((r) => { if (!r.ok) throw Error(`explore: ${r.status}`); return r.json(); })
      .then((d) => { this.all = d; this.byId = new Map(d.cuisines.map((c) => [c.id, c])); return d; }).catch((e) => { this.wait = null; throw e; });
    return this.wait;
  },
  trails: null,
  loadTrails() {
    // no-cache: always ask if the data changed, so a new page never meets old data
    const get = (f) => fetch(new URL(f, import.meta.url), { cache: "no-cache" }).then((r) => { if (!r.ok) throw Error(`${f}: ${r.status}`); return r.json(); });
    return Promise.all([get("data/trails.json"), get("data/timeline.json"), get("data/born.json"), get("data/journeys.json")]).then(([t, l, b, j]) => { this.timeline = l; this.born = b; this.journeys = j; this.trails = t; });
  },
};
export const tidy = (typed) => { const q = plain(typed).replace(/\s+/g, " ").trim(); return SAME[q] || q; };

/* Pages that gather food or places: kinds of dish, tastes, and the lists on the Cities tab */
let gathered = null;
const pages = () => (gathered ||= [
  ...lib.all.families.map((f) => ({ to: `#cuisines/dishes/${f.id}`, img: f.img, name: f.name, sub: "Every kind, by part of the world", words: f.name.split(/ and | food/).filter(Boolean) })),
  ...Object.entries({ Spicy: "sichuan", Mild: "cantonese-and-hong-kong", Sour: "greek", Sweet: "thai", Umami: "korean", Rich: "french", Fragrant: "indian" }).map(([t, c]) => ({ img: lib.byId.get(c).img, to: `#cuisines/taste/${t.toLowerCase()}`, name: `${t} cuisines`, sub: "Pick more tastes to narrow it down", words: [t] })),
  ...lib.all.journeys.map((j) => ({ img: lib.byId.get(j.links[0]).img, to: `#stories/${j.id}`, name: j.name, sub: "The story, step by step", words: j.words })),
  { img: lib.byId.get("bosnian").img, to: "#cities/only", name: "Only here", sub: "Cuisines found in only one or two places", words: ["Only here", "Rare"] },
  { img: lib.byId.get("venezuelan").img, to: "#cities/rising", name: "Rising scenes", sub: "Where communities are growing fastest", words: ["Rising scenes", "Growing"] },
  { img: lib.byId.get("thai").img, to: "#cities/uneven", name: "Small community, big scene", sub: "More restaurants than you'd expect", words: ["Small community, big scene"] },
]);

/* Everything whose own name, description or dishes answer the words as typed */
export function match(q) {
  const { all } = lib, browse = q.length > 2 ? pages().filter((p) => p.words.some((w) => fit(w, q) >= (q.length > 3 ? 5 : 7))) : [];
  const cuisines = all.cuisines.map((c) => {
    const name = Math.max(fit(c.name, q), fit(c.short, q)), about = q.length > 2 && [c.say, ...c.also, ...all.dishes.filter((d) => d.c === c.id).map((d) => d.n)].some((x) => fit(x, q) >= 5);
    return { c, s: name ? name + (c.parent ? 0 : 0.5) : about ? 2 : 0 };
  }).filter((x) => x.s >= 1).sort((a, b) => b.s - a.s);
  const dishes = all.dishes.map((d) => ({ d, s: fit(d.n, q) })).filter((x) => x.s).sort((a, b) => b.s - a.s).map((x) => x.d);
  const cities = atlas.find(q);
  return { browse, cuisines, dishes, cities, any: !!(browse.length || cuisines.length || dishes.length || cities.length) };
}

/* The cuisine behind a word: Thai for "thai", Cantonese for "dim sum" */
function food(q) {
  q = SAME[q] || q;
  if (q.length < 3) return null;
  const names = lib.all.cuisines.map((c) => ({ c, label: c.short, s: Math.max(fit(c.short, q), fit(c.name, q)) + (c.parent ? 0 : 0.5) }));
  const dishes = lib.all.dishes.map((d) => ({ c: lib.byId.get(d.c), label: d.n, s: fit(d.n, q) + 0.2 }));
  const also = lib.all.cuisines.flatMap((c) => c.also.map((x) => ({ c, label: x[0].toUpperCase() + x.slice(1), s: fit(x, q) + (c.parent ? 0.4 : -0.3) })));
  const top = [...names, ...dishes, ...also].sort((a, b) => b.s - a.s)[0];
  return top.s >= 5 ? top : null;
}
function spot(q) {
  if (q.length < 2) return null;
  const state = Object.entries(STATES).find(([k, v]) => plain(v) === q || (k.toLowerCase() === q && !["in", "me", "or", "hi", "ok", "la"].includes(q)));
  if (state && !["new york", "washington"].includes(q)) return { state: state[0], name: state[1], s: 7 };
  const hit = atlas.find(q).find((x) => x.s >= 5.5 && x.s !== 5.6);
  return hit ? { city: hit.c, name: hit.c.name, s: hit.s } : null;
}

/* How one cuisine does in one city: its own score there, or its wider cuisine's when it has none */
export function inCity(c, city) {
  for (let x = c; x; x = lib.byId.get(x.parent)) {
    const r = city.all.find((a) => a.id === x.id);
    if (r) return { c: x, city, ...r, to: r.hub.includes("/") ? `#${r.hub}` : `#${x.id}/${r.hub}` };
  }
  return null;
}
const answer = (f, place) => {
  if (place.city) return { food: f, place, rows: [inCity(f.c, place.city)].filter(Boolean) };
  const rows = atlas.list.filter((c) => c.state === place.state && c.kind === "metro").map((c) => inCity(f.c, c)).filter((r) => r && r.c === f.c).sort((a, b) => b.score - a.score).slice(0, 6);
  return { food: f, place, rows };
};
export const foodIn = (q, city) => { const f = food(q) || food(trim(q)); return f && answer(f, { city, name: city.name }); };

/* A food and a place in either order */
export function pair(q) {
  if (!atlas.list) return null;
  const w = q.replace(/,/g, " ").split(/\s+/).filter(Boolean);
  let best = null;
  for (let i = 1; i < w.length; i++) for (const [a, b] of [[w.slice(0, i), w.slice(i)], [w.slice(i), w.slice(0, i)]].map((x) => x.map((y) => y.join(" ")))) {
    const f = food(a) || food(trim(a)), p = f && (spot(b) || spot(trim(b)));
    if (p && (!best || f.s + p.s > best.s)) best = { s: f.s + p.s, f, p };
  }
  return best && answer(best.f, best.p);
}

/* Typos: each unknown word becomes the closest word in our own names, if it's close enough */
function apart(a, b, most) {
  if (Math.abs(a.length - b.length) > most) return most + 1;
  let two = [], one = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) {
      row[j] = Math.min(one[j] + 1, row[j - 1] + 1, one[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], two[j - 2] + 1);
    }
    two = one; one = row;
  }
  return one[b.length];
}
let words = null, had = null;
function vocabulary() {
  if (words && had === atlas.list) return words;
  had = atlas.list; words = new Map();
  const add = (list, rank) => list.forEach((n) => plain(n).split(/[^a-z0-9]+/).forEach((w) => { if (w.length > 3 && !words.has(w)) words.set(w, rank); }));
  add(lib.all.cuisines.flatMap((c) => [c.short, c.name]), 0);
  if (atlas.list) add(atlas.list.filter((c) => c.kind === "metro").sort((a, b) => a.size - b.size).slice(0, 100).map((c) => c.name), 0.2);
  add(lib.all.dishes.map((d) => d.n), 0.3);
  if (atlas.list) add(atlas.list.map((c) => c.name), 0.5);
  add(Object.values(STATES), 0.5);
  return words;
}
export function fix(q) {
  const known = [...vocabulary()], out = q.split(" ").map((w) => {
    if (w.length < 4 || known.some(([k]) => k.startsWith(w))) return w;
    const most = w.length < 6 ? 1 : 2;
    const [near] = known.map(([k, rank]) => [k, apart(w, k, most) + rank + (k[0] === w[0] ? 0 : 0.6)]).filter((x) => x[1] < most + (x[0][0] === w[0] ? 0.95 : -0.1)).sort((a, b) => a[1] - b[1]);
    return near ? near[0] : w;
  }).join(" ");
  return out === q ? null : out;
}

/* The whole search. Returns what to show and, after a typo, the words it was read as */
export function look(typed) {
  const q = tidy(typed);
  if (AROUND.test(q)) return { near: true, food: trim(q.replace(AROUND, " ").replace(/\s+/g, " ").trim()) };
  const go = (x) => { const m = match(x); if (m.any) return { q: x, ...m }; const p = pair(x); if (p) return { q: x, pair: p }; const t = trim(x); return t && t !== x ? go(t) : null; };
  const hit = go(q);
  if (hit) return hit;
  const better = fix(q), again = better && go(SAME[better] || better);
  if (again) return { ...again, read: better };
  // Nothing for the whole phrase, but part of it is a city: "philly cheesesteak"
  const w = q.split(" ");
  for (let i = w.length - 1; i > 0; i--) for (const part of [w.slice(0, i).join(" "), w.slice(-i).join(" ")])
    if (part.length > 3 && atlas.list && spot(part)?.city) return { q: part, ...match(part), read: part };
  return null;
}

/* The metro area someone is in, asked for only when they tap the button */
export const locate = () => new Promise((yes, no) => {
  if (!navigator.geolocation) return no(Error("none"));
  navigator.geolocation.getCurrentPosition((p) => atlas.load().then(() => {
    const c = atlas.metro(p.coords.latitude, p.coords.longitude);
    c ? yes(c) : no(Error("far"));
  }, no), no, { timeout: 10000 });
});
export const lost = (e) => (e?.message === "far" ? "You don't seem to be near a US city. Search for one instead." : "Your browser didn't share a location. Search for your city instead.");
