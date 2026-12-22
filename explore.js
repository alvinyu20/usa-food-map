/* The home page: every cuisine as a plate, every city as a postcard, one search for both */
import { atlas, fit, plain } from "./cities.js";
const $ = (s) => document.querySelector(s);
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const get = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
const REGIONS = ["Big cities", "Small places", "West", "Midwest", "South", "Northeast"];

let all = null, tab = "cuisines", chip = null;

const tile = ({ to, img, name, sub, badge }) => `<a class="tile" href="${to}"><span class="dish">${img ? `<img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280">` : ""}</span>${badge ? `<em>#${badge}</em>` : ""}<b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</a>`;
const cuisineTile = (c) => tile({ to: explorer.link(c), img: c.img, name: c.name, sub: c.parent ? explorer.byId.get(c.parent).name : c.top && `Best in ${c.top}` });
const dishTile = (d) => { const c = explorer.byId.get(d.c); return tile({ to: explorer.link(c), img: d.i, name: d.n, sub: c.name }); };

/* A postcard: the city, and the food it is known for sitting on the corner */
function card(c, note) {
  const stars = c.kind === "town" ? c.top.slice(0, 1) : [...c.punch, ...c.top].slice(0, 2);
  const short = (r) => explorer.byId.get(r.id).short;
  const sub = note || (c.kind === "town" ? `#${c.top[0].rank} in the US for ${short(c.top[0])}` : `Big on ${stars.map(short).join(", ")}`);
  return `<a class="card" href="#city/${c.id}"><span class="pic">${c.photo ? `<img src="img/cities/${c.photo}.webp" alt="" loading="lazy" width="760" height="330">` : ""}</span><span class="stars">${stars.map((r) => `<img src="img/plates/${explorer.byId.get(r.id).img}.webp" alt="" loading="lazy">`).join("")}</span><b>${esc(c.name)}<i>, ${c.state}</i></b><small>${esc(sub)}</small></a>`;
}
const section = (head, tiles, kind = "tiles", more = "") => `<section>${head ? `<h2>${esc(head)}</h2>` : ""}${more}<div class="${kind}">${tiles.join("")}</div></section>`;

// One dish from each cuisine in turn, so the first screen is a tour and not all Chinese
function mix(dishes) {
  const root = (d) => { let c = explorer.byId.get(d.c); while (c.parent) c = explorer.byId.get(c.parent); return c.id; };
  const by = new Map();
  for (const d of dishes) { const r = root(d); by.set(r, [...(by.get(r) || []), d]); }
  const lines = [...by.values()], out = [];
  for (let i = 0; out.length < dishes.length; i++) for (const l of lines) if (l[i]) out.push(l[i]);
  return out;
}

function chips() {
  $("#chips").innerHTML = (tab === "cities" ? REGIONS : all.cravings).map((c) => `<button aria-pressed="${c === chip}">${c}</button>`).join("");
}

function cityPage() {
  if (!atlas.list) return `<p class="none">Loading cities</p>`;
  const big = atlas.list.filter((c) => c.kind === "metro"), small = atlas.list.filter((c) => c.kind === "town").sort((a, b) => a.top[0].rank - b.top[0].rank || b.top[0].times - a.top[0].times);
  if (chip === "Big cities") return section("", big.slice(0, 80).map((c) => card(c)), "cards");
  if (chip === "Small places") return section("", small.map((c) => card(c)), "cards");
  if (chip) return section("", [...big.filter((c) => c.region === chip).slice(0, 36), ...small.filter((c) => c.region === chip)].map((c) => card(c)), "cards");
  return section("Big cities", big.slice(0, 24).map((c) => card(c)), "cards") + section("Small places, big flavors", small.slice(0, 24).map((c) => card(c)), "cards");
}

function draw() {
  const box = $("#results"), typed = $("#search").value.trim(), q = plain(typed);
  document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-current", b.dataset.tab === tab ? "page" : "false"));
  chips();
  if (!q) {
    box.innerHTML = tab === "cities" ? cityPage() : chip ? section("", mix(all.dishes.filter((d) => d.t.includes(chip))).map(dishTile))
      : section("", all.cuisines.filter((c) => !c.parent).map(cuisineTile));
    return;
  }
  const cuisines = all.cuisines.map((c) => ({ c, s: fit(c.name, q) + (c.parent ? 0 : 0.5) })).filter((x) => x.s >= 1).sort((a, b) => b.s - a.s).map((x) => x.c);
  const dishes = all.dishes.map((d) => ({ d, s: fit(d.n, q) })).filter((x) => x.s).sort((a, b) => b.s - a.s).map((x) => x.d);
  // Dishes we have no photo for still lead to their cuisine
  const known = all.cuisines.filter((c) => !cuisines.includes(c)).map((c) => ({ c, d: c.also.find((x) => fit(x, q) >= 5) }))
    .filter((x) => x.d && !dishes.some((d) => fit(d.n, q) >= 5 && (d.c === x.c.id || explorer.byId.get(d.c).parent === x.c.id)))
    .filter((x, _, l) => !l.some((y) => y.c.parent === x.c.id));
  const cities = atlas.find(q), parts = [];
  if (cities.length) {
    const { c, s, via } = cities[0], exact = s === 7 || s === 6.5 || plain(c.name) === q || cities.length === 1;
    parts.push({ s: Math.min(s, 6.4) - (q.length < 4 && s < 6.5 ? 2 : 0) + (plain(c.name) === q || s === 7 ? 1 : 0) + (tab === "cities" ? 0.6 : 0),
      html: section("Cities", cities.slice(0, 12).map((x) => card(x.c, x.via && `Includes ${x.via.split(",")[0]}`)), "cards")
        + (exact ? section(`Best in ${c.name}`, c.top.slice(0, 6).map((r) => { const k = explorer.byId.get(r.id); return tile({ to: !r.hub ? explorer.link(k) : r.hub.includes("/") ? `#${r.hub}` : `#${r.id}/${r.hub}`, img: k.img, name: k.name, badge: r.rank && r.rank <= 60 ? r.rank : 0 }); })) : "") });
  }
  if (cuisines.length) parts.push({ s: fit(cuisines[0].name, q) + 0.5, html: section(parts.length || dishes.length ? "Cuisines" : "", cuisines.slice(0, 18).map(cuisineTile)) });
  const plates = [...dishes.slice(0, 24).map(dishTile), ...known.slice(0, 8).map(({ c, d }) => tile({ to: explorer.link(c), img: null, name: d[0].toUpperCase() + d.slice(1), sub: c.name }))];
  if (plates.length) parts.push({ s: dishes.length ? fit(dishes[0].n, q) + 0.2 : 4, html: section(parts.length ? "Dishes" : "", plates) });
  box.innerHTML = parts.sort((a, b) => b.s - a.s).map((x) => x.html).join("") || `<p class="none">Nothing for “${esc(typed)}” yet. Try a cuisine, a dish or a bigger city nearby.</p>`;
}

const toBar = () => { const b = $(".bar-search").offsetTop; if ($("#home").scrollTop < b || $("#home").scrollTop > b + 400) $("#home").scrollTop = b; };
const wantCities = () => atlas.load().then(draw).catch(() => { if (tab === "cities") $("#results").innerHTML = `<p class="none">The cities couldn't load. Refresh the page to try again.</p>`; });

export const explorer = {
  byId: new Map(),
  /* Where a cuisine's plate leads: its map, its style within a map, or its guide */
  link: (c) => (!c.parent || c.map === c.id ? `#${c.id}` : c.style ? `#${c.map}:${c.id}` : c.guide ? `food/${c.id}/` : `#${c.map}`),
  /* Dishes with photos for a cuisine and everything under it, its own first */
  dishesOf(id) {
    const under = (c) => { for (let x = c; x; x = this.byId.get(this.byId.get(x)?.parent)?.id) if (x === id) return true; return false; };
    return all.dishes.filter((d) => under(d.c)).sort((a, b) => (b.c === id) - (a.c === id));
  },
  show(next) {
    if (next !== tab) { tab = next; chip = null; draw(); }
    if (tab === "cities") wantCities();
  },
  async init() {
    all = await get("data/explore.json");
    this.byId = new Map(all.cuisines.map((c) => [c.id, c]));
    $("#tour").insertAdjacentHTML("beforeend", all.trips.map((t) => `<a class="stop" href="#city/${t.city}" style="left:${(t.x / 9.6).toFixed(2)}%;top:${(t.y / 6.1).toFixed(2)}%"><img src="img/plates/${t.img}.webp" alt=""><b>${esc(t.name)}</b><small>${esc(t.place)}</small></a>`).join(""));
    $("#search").oninput = () => { chip = null; if (!atlas.list) wantCities(); draw(); if ($("#search").value) toBar(); };
    $("#search").onfocus = () => { if (!atlas.list) atlas.load().catch(() => {}); };
    $("#search").onkeydown = (e) => {
      if (e.key === "Enter") { const a = $("#results a"); if (a && ($("#search").value || chip)) a.click(); }
      if (e.key === "Escape") { e.target.value = ""; chip = null; draw(); }
    };
    $("#chips").onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      const at = $("#chips").scrollLeft;
      chip = chip === b.textContent ? null : b.textContent;
      $("#search").value = "";
      draw();
      $("#chips").scrollLeft = at;
      toBar();
    };
    draw();
  },
};
