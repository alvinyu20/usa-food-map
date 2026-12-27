/* What every city is best at. Loaded the first time someone looks at cities or searches */
const get = (u) => fetch(new URL(u, import.meta.url), { cache: "no-cache" }).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
export const plain = (s) => s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/['’.]/g, "");
export const STATES = Object.fromEntries("AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC District of Columbia|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming".split("|").map((x) => [x.slice(0, 2), x.slice(3)]));
const NICK = { nyc: "new york, ny", "new york city": "new york, ny", manhattan: "new york, ny", queens: "flushing, ny", la: "los angeles, ca", sf: "san francisco, ca", "bay area": "san francisco, ca", dc: "washington, dc", philly: "philadelphia, pa", vegas: "las vegas, nv", nola: "new orleans, la", atl: "atlanta, ga", "twin cities": "minneapolis, mn", "st paul": "minneapolis, mn" };

/* One color scale for every score on the site, and what each part of it means */
export const STOPS = [10, 20, 30, 40, 50, 60, 80];
export const BANDS = [[80, "Worth the trip"], [60, "Worth a detour"], [40, "Good if you're close"], [0, "Slim pickings"]];
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
/* Where a story was checked: a Wikipedia article by name, or another page by its address */
export const checked = (s) => (s ? ` <a href="${s.startsWith("http") ? s : `https://en.wikipedia.org/wiki/${encodeURIComponent(s.replace(/ /g, "_"))}`}" target="_blank" rel="noopener">Source</a>` : "");
export const word = (v) => BANDS.find(([s]) => Math.round(v) >= s)[1];
export const RAMP = ["#3b2e5c", "#53306a", "#743570", "#a13a70", "#c9486c", "#f0785a", "#ffc66b"];
export const color = (v) => RAMP[Math.max(0, STOPS.findLastIndex((s) => Math.round(v) >= s))];
export const ink = (v) => `background:${color(v)};color:${Math.round(v) >= 60 ? "#141b2e" : "#fff"}`;

/* How well a name answers what was typed: 0 means not at all */
export function fit(name, q) {
  const n = plain(name);
  if (n === q) return 7;
  if (n.startsWith(q)) return 6;
  if (n.split(/[^a-z0-9]+/).some((w) => w.startsWith(q))) return 5;
  return q.length > 3 && n.includes(q) ? 3 : 0;
}
export const miles = (a, b, c, d) => {
  const r = Math.PI / 180, h = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2;
  return 7918 * Math.asin(Math.sqrt(h));
};

/* A row in the data: cuisine, rank on its own map, times the usual share, restaurants, where, name of that spot, link to it, score */
const row = ([id, rank, times, n, lat, lon, place, hub, score]) => ({ id, rank, times, n, lat, lon, place, hub, score });

export const atlas = {
  list: null, names: null, regions: null, byId: new Map(), wait: null,
  load() {
    this.wait ||= Promise.all([get("data/cities.json"), get("data/city-names.json"), get("data/regions.json"), get("data/rising.json"), get("data/top.json"), get("data/scenes.json")]).then(([list, names, regions, rising, top, scenes]) => {
      Object.assign(this, { regions, rising, top, ...scenes });
      this.list = list.map((c) => ({ ...c, top: c.top.map(row), punch: c.punch.map(row), all: (c.all || []).map(([id, score, rank, hub]) => ({ id, score, rank, hub })), title: `${c.name}, ${c.state}` }));
      this.names = Object.entries(names);
      this.byId = new Map(this.list.map((c) => [c.id, c]));
      return this.list;
    }).catch((e) => { this.wait = null; throw e; });
    return this.wait;
  },
  /* Cities for a search, best match first. "via" is the town that was typed, when it belongs to a bigger city */
  find(q) {
    if (!this.list || q.length < 2) return [];
    const want = NICK[q] || q, weight = (c) => (c.kind === "metro" ? 1000 - c.size : 500 - c.top[0].rank);
    const state = Object.entries(STATES).find(([k, v]) => plain(v) === want || (want.length > 3 && plain(v).startsWith(want)));
    const hits = this.list.map((c) => ({ c, s: fit(c.title, want) || Math.max(0, ...(c.with || []).map((w) => fit(w, want))) })).filter((x) => x.s >= 6 || (x.s === 5 && want.length > 3));
    const have = new Set(hits.map((x) => x.c.id));
    if (want.length > 3 && !(state && plain(state[1]) === want)) for (const [name, id] of this.names) {
      const s = fit(name, want);
      if (s >= 6 && (want.length > 4 || plain(name).split(",")[0] === want) && !have.has(id) && this.byId.has(id)) { have.add(id); hits.push({ c: this.byId.get(id), s: s - 0.5, via: name }); }
    }
    const named = (x) => !x.via && plain(x.c.name) === want;
    hits.sort((a, b) => (b.s === 7) - (a.s === 7) || named(b) - named(a) || (b.s >= 5.5) - (a.s >= 5.5) || weight(b.c) - weight(a.c));
    if (state) for (const c of this.list) if (c.state === state[0] && !have.has(c.id)) { have.add(c.id); hits.push({ c, s: 5.6 }); }
    return hits;
  },
  /* Where a city is, in a few words. Distances are in a straight line to the nearest much bigger city */
  where(c) {
    if (c.near) return `Part of ${c.part || `greater ${this.byId.get(c.near).name}`}`;
    const heads = c.people >= 1e6 ? `${(c.people / 1e6).toFixed(1).replace(".0", "")} million people` : `${(Math.round(c.people / 1000)).toLocaleString("en-US")},000 people`;
    if (c.size <= 35) return heads;
    const first = new Map();
    for (const x of this.list) if (x.kind === "metro" && !first.has(x.state)) first.set(x.state, x.id);
    const [d, x] = this.list.filter((x) => x.kind === "metro" && x !== c && (x.size <= 35 || (first.get(x.state) === x.id && x.state === c.state)) && !(x.size > (c.size || 999)))
      .map((x) => [miles(c.lat, c.lon, x.lat, x.lon), x]).sort((a, b) => a[0] - b[0])[0];
    if (d > 600) return heads;
    const r = Math.PI / 180, turn = Math.atan2(Math.sin((c.lon - x.lon) * r) * Math.cos(c.lat * r), Math.cos(x.lat * r) * Math.sin(c.lat * r) - Math.sin(x.lat * r) * Math.cos(c.lat * r) * Math.cos((c.lon - x.lon) * r)) / r;
    const way = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"][Math.round(((turn + 360) % 360) / 45) % 8], step = d > 95 ? 10 : 5;
    return `${Math.max(5, Math.round(d / step) * step)} miles ${way} of ${x.name}`;
  },
  /* The city a spot on the map belongs to: a standout town if it is right there, otherwise its metro area */
  near(lat, lon) {
    const by = (kind, most) => this.list.filter((c) => c.kind === kind).map((c) => [miles(lat, lon, c.lat, c.lon), c]).filter((x) => x[0] < most).sort((a, b) => a[0] - b[0])[0]?.[1];
    return by("town", 5) || by("metro", 55);
  },
  /* The metro area someone is in, or the closest one */
  metro(lat, lon) {
    const [d, c] = this.list.filter((c) => c.kind === "metro").map((c) => [miles(lat, lon, c.lat, c.lon), c]).sort((a, b) => a[0] - b[0])[0];
    return d < 150 ? c : null;
  },
};

/* A story in a list: when and a few words. Tapping it opens the whole story right there, with a link to the place */
export const opened = new Set();
export const CHEVRON = `<svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9.500l6 6 6-6"/></svg>`;
export function storyCard({ id, pic, name, state, short: [when, what], text, source, to, visit, also = "", note = "", score, mark }) {
  const on = opened.has(id);
  return `<article class="book fold" ${mark}>${pic}<div><b><button class="cover" type="button" data-fold="${esc(id)}" aria-expanded="${on}">${esc(name)}${state ? `<i>,&nbsp;${state}</i>` : ""}</button></b>
    <p class="brief">${when ? `<strong>${esc(when)}</strong> ` : ""}${esc(what)}</p>${note}
    <div class="full"${on ? "" : " hidden"}><p>${esc(text)}${checked(source)}</p><a class="visit" href="${to}">See ${esc(visit)}</a>${also}</div></div>${score ? `<em class="score" style="${ink(score)}">${score}</em>` : ""}${CHEVRON}</article>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-fold]"); if (!b) return;
  const on = b.getAttribute("aria-expanded") !== "true";
  b.setAttribute("aria-expanded", on); b.closest(".fold").querySelector(".full").hidden = !on;
  opened[on ? "add" : "delete"](b.dataset.fold);
});
