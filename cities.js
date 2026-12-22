/* What every city is best at. Loaded the first time someone looks at cities or searches */
const get = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
export const plain = (s) => s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/['’.]/g, "");
export const STATES = Object.fromEntries("AL Alabama|AK Alaska|AZ Arizona|AR Arkansas|CA California|CO Colorado|CT Connecticut|DE Delaware|DC District of Columbia|FL Florida|GA Georgia|HI Hawaii|ID Idaho|IL Illinois|IN Indiana|IA Iowa|KS Kansas|KY Kentucky|LA Louisiana|ME Maine|MD Maryland|MA Massachusetts|MI Michigan|MN Minnesota|MS Mississippi|MO Missouri|MT Montana|NE Nebraska|NV Nevada|NH New Hampshire|NJ New Jersey|NM New Mexico|NY New York|NC North Carolina|ND North Dakota|OH Ohio|OK Oklahoma|OR Oregon|PA Pennsylvania|RI Rhode Island|SC South Carolina|SD South Dakota|TN Tennessee|TX Texas|UT Utah|VT Vermont|VA Virginia|WA Washington|WV West Virginia|WI Wisconsin|WY Wyoming".split("|").map((x) => [x.slice(0, 2), x.slice(3)]));
const NICK = { nyc: "new york, ny", "new york city": "new york, ny", manhattan: "new york, ny", queens: "flushing, ny", la: "los angeles, ca", sf: "san francisco, ca", "bay area": "san francisco, ca", dc: "washington, dc", philly: "philadelphia, pa", vegas: "las vegas, nv", nola: "new orleans, la", atl: "atlanta, ga", "twin cities": "minneapolis, mn", "st paul": "minneapolis, mn" };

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

/* A row in the data: cuisine, rank on its own map, times the usual share, restaurants, where, name of that spot, link to it */
const row = ([id, rank, times, n, lat, lon, place, hub]) => ({ id, rank, times, n, lat, lon, place, hub });

export const atlas = {
  list: null, names: null, byId: new Map(), wait: null,
  load() {
    this.wait ||= Promise.all([get("data/cities.json"), get("data/city-names.json")]).then(([list, names]) => {
      this.list = list.map((c) => ({ ...c, top: c.top.map(row), punch: c.punch.map(row), title: `${c.name}, ${c.state}` }));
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
    if (want.length > 3) for (const [name, id] of this.names) {
      const s = fit(name, want);
      if (s >= 6 && !have.has(id) && this.byId.has(id)) { have.add(id); hits.push({ c: this.byId.get(id), s: s - 0.5, via: name }); }
    }
    hits.sort((a, b) => (b.s === 7) - (a.s === 7) || (b.s >= 5.5) - (a.s >= 5.5) || weight(b.c) - weight(a.c));
    if (state) for (const c of this.list) if (c.state === state[0] && !have.has(c.id)) { have.add(c.id); hits.push({ c, s: 5.6 }); }
    return hits;
  },
  /* The city a spot on the map belongs to: a standout town if it is right there, otherwise its metro area */
  near(lat, lon) {
    const by = (kind, most) => this.list.filter((c) => c.kind === kind).map((c) => [miles(lat, lon, c.lat, c.lon), c]).filter((x) => x[0] < most).sort((a, b) => a[0] - b[0])[0]?.[1];
    return by("town", 5) || by("metro", 55);
  },
};
