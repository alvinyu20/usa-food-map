/* The home page: every cuisine and every city, each with a line on what it is, and one search for both */
import { atlas, fit, plain, STATES } from "./cities.js";
const $ = (s) => document.querySelector(s);
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const get = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
const PARTS_OF_WORLD = { "Latin America and the Caribbean": "Latin America and Caribbean", "United States and Pacific": "US and Pacific" };
const REGIONS = ["Big cities", "Small places", "West", "Midwest", "South", "Northeast"];
const ELSEWHERE = { mexican: ["tex-mex", "new-mexican"] };  // people look for these here, but they live under American
const PIN = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s7-7.1 7-12.5A7 7 0 0 0 5 9.5C5 14.9 12 22 12 22z"/><circle cx="12" cy="9.5" r="2.5"/></svg>`;
const list = (names) => (names.length < 3 ? names.join(" and ") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);

let all = null, tab = "cuisines", chip = null;

const tile = ({ to, img, name, sub, badge }) => `<a class="tile" href="${to}"><span class="dish">${img ? `<img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280">` : ""}</span>${badge ? `<em>#${badge}</em>` : ""}<b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</a>`;
const dishTile = (d) => { const c = explorer.byId.get(d.c); return tile({ to: explorer.link(c), img: d.i, name: d.n, sub: c.short }); };

/* A cuisine: what it is, leading to its guide, and where it's best, leading to its map */
const plate = (img) => `<span class="dish"><img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280"></span>`;
function book(c, lead) {
  const name = `<a class="cover" href="food/${c.id}/">${esc(lead ? c.name : c.short)}</a>`, map = c.map === c.id ? `#${c.id}` : c.style ? `#${c.map}:${c.id}` : "";
  return `<article class="${lead ? "lead" : "book"}" id="at-${c.id}">${plate(c.img)}<div>${lead ? `<h2>${name}</h2>` : `<b>${name}</b>`}<small>${esc(c.say)}</small>${map ? `<a class="to-map" href="${map}">${PIN}${c.top ? `Best in ${esc(c.top)}` : "See the map"}</a>` : ""}</div></article>`;
}
function shelf(top) {
  const kids = all.cuisines.filter((c) => c.parent === top.id && c.guide), dishes = kids.filter((c) => c.by), places = kids.filter((c) => !c.by), more = ELSEWHERE[top.id];
  const row = (l, head) => (l.length ? `${head ? `<h3>${head}</h3>` : ""}<div class="books">${l.map((c) => book(c)).join("")}</div>` : "");
  return `<section class="shelf">${book(top, true)}${row(places, dishes.length && "By region")}${row(dishes, "By dish")}${more ? `<p class="also">Looking for ${list(more.map((i) => `<a href="food/${i}/">${esc(explorer.byId.get(i).short)}</a>`))}? They started here, so they're under American.</p>` : ""}</section>`;
}

/* A city: where it is and the food it stands out for */
const first = (c) => { const n = c.short.split(" and ")[0]; return ["Soul food", "Barbecue"].includes(n) ? n.toLowerCase() : n; };  // Czech, not Czech and Slovak
const start = (s) => s[0].toUpperCase() + s.slice(1);
const grouped = (id) => all.cuisines.some((k) => k.parent === id && k.map === k.id);
function known(c, most = 3) {
  const rows = c.kind === "town" ? [c.top[0], ...c.punch, ...c.top] : [...c.top.filter((r) => r.rank && r.rank <= 3), ...c.punch, ...c.top.filter((r) => r.times >= 1)];
  const out = [];
  for (const r of rows) if (!grouped(r.id) && !out.includes(r.id)) out.push(r.id);
  return (out.length ? out : c.top.map((r) => r.id)).slice(0, most).map((i) => explorer.byId.get(i));
}
function place(c, note) {
  const food = known(c);
  return `<article class="book city" data-city="${c.id}"><span class="pic">${c.photo ? `<img src="img/cities/${c.photo}.webp" alt="" loading="lazy" width="656" height="284">` : `<img src="img/plates/${food[0].img}.webp" alt="" loading="lazy">`}</span><div><b><a class="cover" href="#city/${c.id}">${esc(c.name)}</a>${note === undefined ? "" : `<i>, ${c.state}</i>`}</b><small class="eats">${esc(start(list(food.map(first))))}</small><small>${esc(note || atlas.where(c))}</small></div></article>`;
}
function stateShelf(code, cities) {
  const s = atlas.states[code], food = s.food.map((i) => first(explorer.byId.get(i))), here = new Set(cities.map((c) => c.id));
  return `<section class="shelf"><div class="lead state"><svg viewBox="0 0 100 100" aria-hidden="true"><path d="${s.d}"/>${Object.entries(s.dots).map(([id, [x, y]]) => `<circle cx="${x}" cy="${y}" r="2.3" data-dot="${id}"${here.has(id) ? "" : ` class="off"`}/>`).join("")}</svg><div><h2>${esc(STATES[code])}</h2>${food.length ? `<small>Stands out for ${esc(list(food))}${/food$|barbecue$/.test(food.at(-1)) ? "" : " food"}</small>` : ""}</div></div><div class="books">${cities.map((c) => place(c)).join("")}</div></section>`;
}
function cityPage() {
  if (!atlas.list) return `<p class="none">Loading cities</p>`;
  const want = chip === "Big cities" ? (c) => c.kind === "metro" && c.size <= 50 : chip === "Small places" ? (c) => c.kind === "town" || c.people < 200000 : chip ? (c) => c.region === chip : () => true;
  const by = new Map(), heads = {};
  for (const c of atlas.list) {
    if (c.kind === "metro") heads[c.state] = (heads[c.state] || 0) + c.people;
    if (want(c)) by.set(c.state, [...(by.get(c.state) || []), c]);
  }
  return [...by].sort((a, b) => (heads[b[0]] || 0) - (heads[a[0]] || 0)).map(([s, l]) => stateShelf(s, l)).join("");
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

const world = (c) => PARTS_OF_WORLD[c.region] || c.region;
function chips() {
  $("#chips").innerHTML = `<button id="luck">Surprise me</button>` + (tab === "cities" ? REGIONS : [...new Set(all.cuisines.map(world))]).map((c) => `<button aria-pressed="${c === chip}">${c}</button>`).join("");
}

function draw() {
  const box = $("#results"), typed = $("#search").value.trim(), q = plain(typed);
  document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-current", b.dataset.tab === tab ? "page" : "false"));
  chips();
  box.innerHTML = q ? found(q) || `<p class="none">Nothing for “${esc(typed)}” yet. Try a cuisine, a dish or a bigger city nearby.</p>`
    : tab === "cities" ? cityPage() : all.cuisines.filter((c) => !c.parent && (!chip || world(c) === chip)).map(shelf).join("");
}

/* Search covers names first, then descriptions and dishes, so "lamb" finds every cuisine known for it */
function found(q) {
  q = { bbq: "barbecue", "k bbq": "korean barbecue", kbbq: "korean barbecue", dimsum: "dim sum" }[q] || q;
  const craving = all.cravings.find((c) => fit(c, q) >= 5), parts = [];
  const cuisines = all.cuisines.map((c) => {
    const name = Math.max(fit(c.name, q), fit(c.short, q)), about = q.length > 2 && [c.say, ...c.also, ...all.dishes.filter((d) => d.c === c.id).map((d) => d.n)].some((x) => fit(x, q) >= 5);
    return { c, s: name ? name + (c.parent ? 0 : 0.5) : about ? 2 : 0 };
  }).filter((x) => x.s >= 1).sort((a, b) => b.s - a.s);
  const dishes = all.dishes.map((d) => ({ d, s: fit(d.n, q) })).filter((x) => x.s).sort((a, b) => b.s - a.s).map((x) => x.d);
  const more = craving ? mix(all.dishes.filter((d) => d.t.includes(craving) && !dishes.includes(d))) : [];
  const cities = atlas.find(q), star = cuisines[0]?.s >= 5 ? cuisines[0].c : null;
  if (cities.length) {
    const { c, s } = cities[0], exact = s === 7 || s === 6.5 || plain(c.name) === q || cities.length === 1;
    parts.push({ s: Math.min(s, 6.4) - (q.length < 4 && s < 6.5 ? 2 : 0) + (plain(c.name) === q || s === 7 ? 1 : 0) + (tab === "cities" ? 0.6 : 0),
      html: section("Cities", cities.slice(0, 24).map((x) => place(x.c, x.via ? `Includes ${x.via.split(",")[0]}` : null)), "books")
        + (exact ? section(`Best in ${c.name}`, c.top.slice(0, 6).map((r) => { const k = explorer.byId.get(r.id); return tile({ to: !r.hub ? explorer.link(k) : r.hub.includes("/") ? `#${r.hub}` : `#${r.id}/${r.hub}`, img: k.img, name: k.name, badge: r.rank && r.rank <= 60 ? r.rank : 0 }); })) : "") });
  }
  if (star && atlas.list) {
    const spots = atlas.list.map((c) => ({ c, r: [...c.top, ...c.punch].find((r) => r.id === star.id) })).filter((x) => x.r && (x.r.rank ? x.r.rank <= 40 : x.r.times >= 1.7)).sort((a, b) => (a.r.rank || 99) - (b.r.rank || 99) || b.r.times - a.r.times);
    if (spots.length) parts.push({ s: tab === "cities" ? 9 : 4.9, html: section(`Where to go for ${star.short}`, spots.slice(0, tab === "cities" ? 18 : 6).map((x) => place(x.c, null)), "books") });
  }
  if (cuisines.length) parts.push({ s: cuisines[0].s + 0.5, html: section("Cuisines", cuisines.slice(0, 18).map((x) => book(x.c)), "books") });
  if (dishes.length + more.length) parts.push({ s: dishes.length ? fit(dishes[0].n, q) + 0.2 : 4, html: section("Dishes", [...dishes, ...more].slice(0, 30).map(dishTile)) });
  return parts.sort((a, b) => b.s - a.s).map((x) => x.html).join("");
}

// The bar sticks, so its own offset moves with the page: measure from what follows it
const toBar = () => { const b = $("#results").offsetTop - $(".bar-search").offsetHeight; if ($("#home").scrollTop < b || $("#home").scrollTop > b + 400) $("#home").scrollTop = b; };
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
  show(next, id) {
    if (next !== tab) {
      tab = next; chip = null; draw();
      if ($("#home").scrollTop > $("#results").offsetTop) toBar();
    }
    if (tab === "cities") wantCities();
    // Coming back from a guide lands on that cuisine, not at the top
    const at = tab === "cuisines" && id && document.getElementById(`at-${id}`);
    if (at) { at.scrollIntoView({ block: "center" }); at.classList.add("here"); setTimeout(() => at.classList.remove("here"), 1800); }
  },
  async init() {
    all = await get("data/explore.json");
    this.byId = new Map(all.cuisines.map((c) => [c.id, c]));
    $("#tour").insertAdjacentHTML("beforeend", all.trips.map((t) => `<a class="stop" href="#city/${t.city}" style="left:${(t.x / 9.6).toFixed(2)}%;top:${(t.y / 6.1).toFixed(2)}%"><img src="img/plates/${t.img}.webp" alt=""><b>${esc(t.name)}</b><small>${esc(t.place)}</small></a>`).join(""));
    $("#search").oninput = () => { chip = null; if (!atlas.list) wantCities(); draw(); if ($("#search").value) toBar(); };
    $("#search").onfocus = () => { if (!atlas.list) atlas.load().catch(() => {}); };
    $("#search").onkeydown = (e) => {
      if (e.key === "Enter") { const a = $("#results .tile, #results .cover"); if (a && ($("#search").value || chip)) a.click(); }
      if (e.key === "Escape") { e.target.value = ""; chip = null; draw(); }
    };
    $("#chips").onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.id === "luck") {
        const l = tab === "cities" ? (atlas.list || []).filter((c) => !(c.size <= 25)) : all.cuisines.filter((c) => c.parent && c.guide), one = l[Math.floor(Math.random() * l.length)];
        if (one) location.href = tab === "cities" ? `#city/${one.id}` : `food/${one.id}/`;
        return;
      }
      const at = $("#chips").scrollLeft;
      chip = chip === b.textContent ? null : b.textContent;
      $("#search").value = "";
      draw();
      $("#chips").scrollLeft = at;
      toBar();
    };
    // Pointing at a city lights its dot on the state's map
    $("#results").onmouseover = (e) => {
      document.querySelector("circle.lit")?.classList.remove("lit");
      const id = e.target.closest("[data-city]")?.dataset.city;
      if (id) e.target.closest(".shelf")?.querySelector(`[data-dot="${id}"]`)?.classList.add("lit");
    };
    draw();
  },
};
