/* The home page: every cuisine and every city, each with a line on what it is, and one search for both */
import { atlas, checked, fit, ink, plain, STATES } from "./cities.js";
import { sides, trail } from "./quick.js";
import { foodIn, lib, locate, look, lost, tidy, wipe } from "./search.js";
import { timeline } from "./timeline.js";
const $ = (s) => document.querySelector(s);
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
/* Neighbors on the home page. In this order they fill rows of seven */
export const WORLD = [["East Asia", "East Asia"], ["South and Central Asia", "South Asia", "Central Asia"], ["Southeast Asia", "Southeast Asia"], ["Africa", "Africa"], ["Europe", "Europe"],
  ["Latin America and the Caribbean", "Latin America and the Caribbean"], ["US and Pacific", "United States and Pacific"], ["Middle East", "Middle East"]];
const REGIONS = ["West", "Midwest", "South", "Northeast"];
const PIN = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s7-7.1 7-12.5A7 7 0 0 0 5 9.5C5 14.9 12 22 12 22z"/><circle cx="12" cy="9.5" r="2.5"/></svg>`;
const list = (names) => (names.length < 3 ? names.join(" and ") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);

const phone = matchMedia("(max-width:760px)");

/* Each tab is a short overview, and "focus" is the category or region that was tapped */
let asked = null;  // the exact cuisine in the address, which can be a style inside the one on show
let all = null, tab = "cuisines", focus = null, state = null, was = 0;
const more = new Set();  // lists that were opened with Show all

const tile = ({ to, img, name, sub, near, badge }) => `<a class="tile" href="${to}"><span class="dish">${img ? `<img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280">` : ""}</span>${badge ? `<em style="${ink(badge)}">${badge}</em>` : ""}<b>${esc(name)}</b>${sub ? `<small>${esc(sub)}${near ? `<i>${esc(near)}</i>` : ""}</small>` : ""}</a>`;
const dishTile = (d) => { const c = explorer.byId.get(d.c); return tile({ to: explorer.link(c), img: d.i, name: d.n, sub: c.short }); };

/* A cuisine: what it is, leading to its guide, and where it's best, leading to its map */
const plate = (img) => `<span class="dish"><img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280"></span>`;
function book(c, lead) {
  const name = `<a class="cover" href="${explorer.link(c)}">${esc(lead ? c.name : c.short)}</a>`, map = c.top ? `#${c.id}/${c.spot}` : "";
  return `<article class="${lead ? "lead" : "book"}" id="at-${c.id}">${plate(c.img)}<div>${lead ? `<h1>${name}</h1>` : `<b>${name}</b>`}<small>${esc(c.say)}</small>${map ? `<a class="to-map" href="${map}">${PIN}<span>Best in ${esc(c.top)}${c.in ? `<i>${esc(c.in)}</i>` : ""}</span><em style="${ink(c.score)}">${c.score}</em></a>` : ""}</div></article>`;
}
function shelf(top) {
  const kids = all.cuisines.filter((c) => c.parent === top.id && c.guide);
  return `<section class="shelf">${book(top, true)}${kids.length ? `<div class="books">${kids.map((c) => book(c)).join("")}</div>` : ""}</section>`;
}

/* A city: where it is and the food it stands out for */
const first = (c) => { const n = c.short.split(" and ")[0]; return ["Soul food", "Barbecue"].includes(n) ? n.toLowerCase() : n; };  // Czech, not Czech and Slovak
const start = (s) => s[0].toUpperCase() + s.slice(1);
const grouped = (id) => explorer.byId.get(id).group;
function known(c, most = 3) {
  // A good score counts most, then how much more common the food is here than elsewhere
  const pull = (r) => (r.score || 0) + 10 * Math.log2(Math.min(Math.max(r.times, 0.25), 20));
  const sorted = [...c.top, ...c.punch].filter((r) => r.score).sort((a, b) => pull(b) - pull(a)), rows = c.kind === "town" ? [c.top[0], ...sorted] : sorted;
  const out = [];
  for (const r of rows) if (!grouped(r.id) && !out.includes(r.id)) out.push(r.id);
  return (out.length ? out : c.top.map((r) => r.id)).slice(0, most).map((i) => explorer.byId.get(i));
}
const inside = (c) => atlas.list.filter((t) => t.near === c.id).sort((a, b) => a.top[0].rank - b.top[0].rank);
function place(c, note) {
  const food = known(c), towns = note === undefined && big(c) && !state ? inside(c) : [], rest = towns.length - 2;
  return `<article class="book city" data-city="${c.id}"><span class="pic">${c.photo ? `<img src="img/cities/${c.photo}.webp" alt="" loading="lazy" width="656" height="284">` : `<img src="img/plates/${food[0].img}.webp" alt="" loading="lazy">`}</span><div><b><a class="cover" href="#city/${c.id}">${esc(c.name)}</a><i>, ${c.state}</i></b><small class="eats">${esc(start(list(food.map(first))))}</small><small>${esc(note || atlas.where(c))}</small>${towns.length ? `<small>Includes ${list([...towns.slice(0, rest === 1 ? 3 : 2).map((t) => `<a href="#city/${t.id}">${esc(t.name)}</a>`), ...(rest > 1 ? [`${rest} more`] : [])])}</small>` : ""}</div></article>`;
}

/* Cities by part of the country, then by size. Towns inside a big metro area are listed under it */
const BIG = 500000;
const big = (c) => c.kind === "metro" && c.people >= BIG;
const best = (c) => Math.min(...c.top.map((r) => r.rank || 99));
function sizes(name) {
  const here = atlas.list.filter((c) => c.region === name);
  return [["Big cities and metro areas", here.filter(big)],
    ["Less populated areas", here.filter((c) => !big(c) && !(c.near && big(atlas.byId.get(c.near)))).sort((a, b) => best(a) - best(b) || b.top[0].times - a.top[0].times)]];
}
const standsOut = (name) => `Stands out for ${esc(list(atlas.regions[name].food.map((i) => first(explorer.byId.get(i)))))}`;
/* A region on the overview: the whole card leads into it */
function regionCard(name) {
  const r = atlas.regions[name], [w, h] = r.box;
  return `<a class="lead region" href="#cities/${name.toLowerCase()}"><svg viewBox="0 0 ${w} ${h}" aria-hidden="true">${Object.values(r.states).map((s) => `<path d="${s.d}"/>`).join("")}</svg><div><h2>${name}</h2><small>${standsOut(name)}</small></div></a>`;
}
/* Inside a region: a map of its states to tap, the same states as buttons, then its cities by size */
function regionShelf(name) {
  const r = atlas.regions[name], [w, h] = r.box, base = `#cities/${name.toLowerCase()}`, on = r.states[state] ? state : null, some = phone.matches ? 6 : 9;
  const groups = sizes(name).map(([head, l]) => [head, on ? l.filter((c) => c.state === on) : l]);
  // Once a state is picked, the towns inside its big metro areas get a list of their own
  if (on) groups.splice(1, 0, ["Inside a big metro area", atlas.list.filter((c) => c.state === on && c.near && big(atlas.byId.get(c.near))).sort((a, b) => best(a) - best(b))]);
  const shown = new Set(groups.flatMap(([, l]) => l.map((c) => c.id)));
  const states = Object.keys(r.states).sort((a, b) => (STATES[a] < STATES[b] ? -1 : 1)), go = (s) => (s === on ? base : `${base}/${s.toLowerCase()}`);
  return `<section class="shelf"><div class="region-head"><svg viewBox="-1 -1 ${w + 2} ${h + 2}">${states.map((s) => `<a href="${go(s)}" aria-label="${STATES[s]}"${s === on ? ' class="on"' : ""}><path d="${r.states[s].d}"><title>${STATES[s]}</title></path></a>`).join("")}
    <g aria-hidden="true">${Object.entries(r.dots).filter(([id]) => shown.has(id)).map(([id, [x, y]]) => `<circle cx="${x}" cy="${y}" r="${on ? 1.3 : 0.9}" data-dot="${id}"/>`).join("")}${on ? "" : states.filter((s) => r.states[s].at).map((s) => `<text x="${r.states[s].at[0]}" y="${r.states[s].at[1] + 1.6}">${s}</text>`).join("")}</g></svg>
    <div><h1>${name}</h1><p>${standsOut(name)}</p><nav class="states" aria-label="States in the ${name}"><a href="${base}"${on ? "" : ' aria-current="page"'}>All</a>${states.map((s) => `<a href="${base}/${s.toLowerCase()}"${s === on ? ' aria-current="page"' : ""}>${STATES[s]}</a>`).join("")}</nav></div></div>
    ${groups.map(([head, l], i) => {
      if (!l.length) return "";
      const key = `${on || name} ${head}`, all = more.has(key), open = l.length <= some + 2 || (all && on);
      return `<h2>${head}</h2>${!open && all ? byState(l) : `<div class="books">${(open ? l : l.slice(0, some)).map((c) => place(c)).join("")}</div>`}${open || all ? "" : `<button class="more" data-more="${key}">Show all ${l.length}</button>`}`;
    }).join("")}</section>`;
}
const byState = (l) => [...new Set(l.map((c) => c.state))].sort((a, b) => (STATES[a] < STATES[b] ? -1 : 1)).map((s) => `<h3>${STATES[s]}</h3><div class="books">${l.filter((c) => c.state === s).map((c) => place(c)).join("")}</div>`).join("");
function cityPage() {
  if (!atlas.list) return `<p class="none">Loading cities</p>`;
  return focus ? regionShelf(focus) : `<div class="page-head"><h1>Cities</h1><p>Pick a part of the country to see what each city does best.</p></div><div class="regions">${REGIONS.map(regionCard).join("")}</div>`;
}

/* The cuisines tab: a wall of plates to tap into, each with the place it is best */
const nested = (c) => all.cuisines.some((k) => k.parent === c.id);
function cuisinePage() {
  if (focus) return shelf(explorer.byId.get(focus));
  const plates = (l) => l.map((c) => tile({ to: explorer.link(c), img: c.img, name: c.name, sub: c.top ? `Best in ${c.top.split(",")[0]}` : "", near: c.in })).join("");
  return `<div class="world">${WORLD.map(([name, ...from]) => {
    const here = all.cuisines.filter((c) => !c.parent && from.includes(c.region)).sort((a, b) => (b.id === "american") - (a.id === "american"));
    return `<section style="--n:${here.length}"><h2>${name}</h2><div class="tiles">${plates(here)}</div></section>`;
  }).join("")}</div>`;
}
/* The stories tab: food scenes sorted by how people came */
const dish = (id) => explorer.byId.get(id)?.img;
const pinned = (s, lead) => { const at = `left:${(s.x / 9.6).toFixed(2)}%;top:${(s.y / 6.1).toFixed(2)}%`, pic = `<img src="img/plates/${dish(s.c)}.webp" alt="" loading="lazy">`; return lead ? `<a href="#${s.c}/${s.at}" style="${at}" data-stop="${s.c}/${s.at}" aria-label="${esc(explorer.byId.get(s.c).short)} in ${esc(s.name)}">${pic}</a>` : `<i style="${at}">${pic}</i>`; };
/* Nudge plates apart until each can be tapped, with a line back to the real spot */
export function apart(stops, wide) {
  const w = wide || (phone.matches ? Math.min(innerWidth - 36, 724) : 460), k = w / 960, gap = (phone.matches ? 34 : 44) / k, edge = gap / 2, l = stops.map((s) => ({ ...s, x0: s.x, y0: s.y }));
  for (let n = 0; n < 300; n++) {
    let off = 0;
    l.forEach((a, i) => l.slice(i + 1).forEach((b) => {
      const dx = b.x - a.x || 0.1, dy = b.y - a.y || 0.1, d = Math.hypot(dx, dy);
      if (d < gap) { const m = (gap - d) / d / 2 + 0.002; off++; a.x -= dx * m; a.y -= dy * m; b.x += dx * m; b.y += dy * m; }
    }));
    l.forEach((a) => { a.x = Math.min(960 - edge, Math.max(edge, a.x)); a.y = Math.min(610 - edge, Math.max(edge, a.y)); });
    if (!off) break;
  }
  return l;
}
function usMap(t, lead) {
  const l = lead ? apart(t.stops) : t.stops;
  const lines = lead ? `<svg viewBox="0 0 960 610" aria-hidden="true">${l.filter((s) => Math.hypot(s.x - s.x0, s.y - s.y0) > 14).map((s) => `<path d="M${s.x0} ${s.y0}L${s.x.toFixed(0)} ${s.y.toFixed(0)}"/><circle cx="${s.x0}" cy="${s.y0}" r="6"/>`).join("")}</svg>` : "";
  return `<span class="dots"${lead ? "" : ' aria-hidden="true"'}><img src="img/usa.svg" alt="">${lines}${l.map((s) => pinned(s, lead)).join("")}</span>`;
}
function storyPage() {
  if (!lib.trails) return `<p class="none">Loading stories</p>`;
  timeline.use(lib.timeline, explorer.byId, apart);
  const t = focus && lib.trails.find((x) => x.id === focus);
  if (!t) return `<div class="page-head"><h1>How the food got here</h1><p>Drag through the years, or press play.</p></div>${timeline.html()}
    <h2 class="why-came">Why people came</h2><p class="why-say">Pick a reason and follow it across the country.</p>
    <div class="trails">${lib.trails.map((x) => `<a href="#stories/${x.id}">${usMap(x)}<b>${esc(x.name)}</b><small>${esc(x.say)}</small></a>`).join("")}</div>`;
  const next = lib.trails[(lib.trails.indexOf(t) + 1) % lib.trails.length];
  return `<div class="trail-head"><div><h1>${esc(t.name)}</h1><p>${esc(t.say)}</p></div>${usMap(t, true)}</div>
    <div class="stops">${t.stops.map((s) => `<article class="book" data-stop="${s.c}/${s.at}">${plate(dish(s.c))}<div><b><a class="cover" href="#${s.c}/${s.at}">${esc(explorer.byId.get(s.c).short)} in ${esc(s.name)}</a><i>, ${s.state}</i></b><p>${esc(s.text)}${checked(s.source)}</p></div><em class="score" style="${ink(s.score)}">${s.score}</em></article>`).join("")}</div>
    <a class="more" href="#stories/${next.id}">Next: ${esc(next.name)}</a>`;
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

/* The trail and, for a cuisine, its other sides */
function where() {
  const c = tab === "cuisines" && explorer.byId.get(asked || focus), up = c && explorer.byId.get(c.parent), t = tab === "stories" && lib.trails?.find((x) => x.id === focus);
  const steps = c ? [up ? [up.short, `#${up.id}`] : ["Cuisines", "#cuisines"], [c.short]] : tab === "cities" ? [["Cities", "#cities"], ...(state ? [[focus, `#cities/${focus.toLowerCase()}`], [STATES[state]]] : [[focus]])] : [["Stories", "#stories"], [t?.name || ""]];
  return `<div class="crumb"><nav class="trail" aria-label="Where you are">${trail(steps)}</nav>${c ? `<nav class="ctabs" aria-label="This cuisine">${sides(c, "Styles")}</nav>` : ""}</div>`;
}

function draw() {
  const box = $("#results"), typed = $("#search").value.trim(), q = plain(typed);
  // The big headline belongs to the first page only
  $("#home").classList.toggle("focused", !!focus || tab !== "cuisines");
  document.body.classList.toggle("flat", !!focus || tab !== "cuisines");  // these pages use the same search box as the maps
  box.innerHTML = q ? found(typed) || `<p class="none">Nothing for “${esc(typed)}” yet. Try pho, Houston, or Thai in Portland.</p>`
    : (focus ? where() : "") + (tab === "cities" ? cityPage() : tab === "stories" ? storyPage() : cuisinePage());
  timeline.start();
}

/* A food in a place: how it does there, then where it is strongest */
function answered({ food, place: at, rows }) {
  const cards = rows.map((r) => `<article class="book"><span class="dish"><img src="img/plates/${r.c.img}.webp" alt="" width="280" height="280"></span><div><b><a class="cover" href="${r.to}">${esc(r.c.short)} in ${esc(r.city.name)}</a></b><small>#${r.rank} ${r.city.kind === "metro" ? "US metro" : "in the US"}</small></div><em class="score" style="${ink(r.score)}">${r.score}</em></article>`);
  return section(`${food.label} in ${at.name}`, cards, "books", rows.length ? "" : `<p>There is too little ${esc(food.c.short)} food in ${esc(at.name)} to score.</p>`)
    + section("Where it's best", [book(food.c)], "books");
}
/* Search covers names first, then descriptions and dishes, so "lamb" finds every cuisine known for it */
function found(typed) {
  const part = REGIONS.find((r) => plain(r) === tidy(typed));
  if (part && atlas.list) return regionShelf(part);
  const hit = look(typed);
  if (!hit) return "";
  if (hit.near) return `<section><h2>${hit.food ? `${esc(start(hit.food))} near you` : "Near you"}</h2><p>Your location stays in your browser.</p><button class="more" data-locate="${esc(hit.food)}">Use my location</button></section>`;
  const note = hit.read ? `<p class="read">Showing results for <b>${esc(hit.read)}</b></p>` : "", q = hit.q;
  if (hit.pair) return note + answered(hit.pair);
  const { craving, cuisines, dishes } = hit, parts = [];
  const more = craving ? mix(all.dishes.filter((d) => d.t.includes(craving) && !dishes.includes(d))) : [];
  const cities = hit.cities, star = cuisines[0]?.s >= 5 ? cuisines[0].c : null;
  if (cities.length) {
    const { c, s } = cities[0], exact = s === 7 || s === 6.5 || plain(c.name) === q || cities.length === 1;
    parts.push({ s: Math.min(s, 6.4) - (q.length < 4 && s < 6.5 ? 2 : 0) + (plain(c.name) === q || s === 7 ? 1 : 0) + (tab === "cities" ? 0.6 : 0),
      html: section("Cities", cities.slice(0, 24).map((x) => place(x.c, x.via ? `Includes ${x.via.split(",")[0]}` : null)), "books")
        + (exact ? section(`Best in ${c.name}`, c.top.slice(0, 6).map((r) => { const k = explorer.byId.get(r.id); return tile({ to: !r.hub ? explorer.link(k) : r.hub.includes("/") ? `#${r.hub}` : `#${r.id}/${r.hub}`, img: k.img, name: k.name, badge: r.score || 0 }); })) : "") });
  }
  if (star && atlas.list) {
    const spots = atlas.list.map((c) => ({ c, r: [...c.top, ...c.punch].find((r) => r.id === star.id) })).filter((x) => x.r && (x.r.rank ? x.r.rank <= 40 : x.r.times >= 1.7)).sort((a, b) => (a.r.rank || 99) - (b.r.rank || 99) || (b.c.kind === "metro") - (a.c.kind === "metro") || b.r.times - a.r.times);
    if (spots.length) parts.push({ s: tab === "cities" ? 9 : 4.9, html: section(`Where to go for ${star.short}`, spots.slice(0, tab === "cities" ? 18 : 6).map((x) => place(x.c, null)), "books") });
  }
  if (cuisines.length) parts.push({ s: cuisines[0].s + 0.5, html: section("Cuisines", cuisines.slice(0, 18).map((x) => book(x.c)), "books") });
  if (dishes.length + more.length) parts.push({ s: dishes.length ? fit(dishes[0].n, q) + 0.2 : 4, html: section("Dishes", [...dishes, ...more].slice(0, 30).map(dishTile)) });
  return note + parts.sort((a, b) => b.s - a.s).map((x) => x.html).join("");
}

// The bar sticks, so its own offset moves with the page: measure from what follows it
const toBar = () => { const b = $("#results").offsetTop - $(".bar-search").offsetHeight; if ($("#home").scrollTop < b || $("#home").scrollTop > b + 400) $("#home").scrollTop = b; };
const wantCities = () => (atlas.list ? Promise.resolve() : atlas.load().then(draw)).catch(() => { if (tab === "cities") $("#results").innerHTML = `<p class="none">The cities couldn't load. Refresh the page to try again.</p>`; });

export const explorer = {
  find() { const s = $("#search"); s.focus(); if ($("#home").scrollTop < $(".bar-search").offsetTop) $("#home").scrollTop = $(".bar-search").offsetTop; },
  byId: new Map(),
  /* Where a cuisine's plate leads: its map */
  link: (c) => (c.top ? `#${c.id}` : `food/${c.id}/`),
  /* Dishes with photos for a cuisine and everything under it, its own first */
  dishesOf(id) {
    const under = (c) => { for (let x = c; x; x = this.byId.get(this.byId.get(x)?.parent)?.id) if (x === id) return true; return false; };
    return all.dishes.filter((d) => under(d.c)).sort((a, b) => (b.c === id) - (a.c === id));
  },
  show(next, id, sub) {
    const home = $("#home"), turned = next !== tab, before = focus;
    const c = next === "cuisines" && this.byId.get(id), top = c && (c.parent || c.id), part = next === "cities" ? REGIONS.find((r) => r.toLowerCase() === id) : next === "stories" ? lib.all.trails.find((t) => t[0] === id)?.[0] : null;
    const turnedTo = asked !== (c ? id : null); asked = c ? id : null;
    if (!before && !turned) was = home.scrollTop;
    focus = part || (top && nested(this.byId.get(top)) ? top : null) || null;
    if (turned) tab = next;
    const wanted = part ? sub?.toUpperCase() || null : null, moved = wanted !== state;
    state = wanted;
    document.title = part && next === "stories" ? `${lib.all.trails.find((t) => t[0] === part)[1]}, USA World Food Map` : next === "cities" ? "Food in US cities" : next === "stories" ? "How the food got here" : "Cuisines, USA World Food Map";
    if (turned || focus !== before || part || moved || turnedTo) {
      if (focus || turned) $("#search").value = "";
      draw();
      document.querySelector(".states [aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" });
      if (focus !== before) home.scrollTop = focus ? 0 : turned ? 0 : was;
      else if (moved) home.scrollTop = focus ? Math.min(home.scrollTop, 60) : $("#results").offsetTop - $(".bar-search").offsetHeight;
      else if (home.scrollTop > $("#results").offsetTop) toBar();
    }
    if (tab === "cities") wantCities();
    if (tab === "stories" && !lib.trails) lib.loadTrails().then(draw, () => { $("#results").innerHTML = `<p class="none">The stories couldn't load. Refresh the page to try again.</p>`; });
    // Coming back from a guide lands on that cuisine, not at the top
    const at = c && document.getElementById(`at-${id}`);
    if (at && id !== focus) { at.scrollIntoView({ block: "center" }); at.classList.add("here"); setTimeout(() => at.classList.remove("here"), 1800); }
  },
  async init() {
    all = await lib.load();
    this.byId = lib.byId;
    wipe($("#search"));
    $("#search").oninput = () => { if (!atlas.list) wantCities(); draw(); if ($("#search").value) toBar(); };
    $("#search").onfocus = () => { if (!atlas.list) atlas.load().catch(() => {}); };
    $("#search").onkeydown = (e) => {
      if (e.key === "Enter") { const a = $("#results [data-locate], #results .cover, #results .tile"); if (a && $("#search").value) a.click(); }
      if (e.key === "Escape") { e.target.value = ""; draw(); }
    };
    $("#go").onclick = (e) => { e.preventDefault(); const s = $("#search"); s.focus(); s.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" })); };
    $("#results").onclick = (e) => {
      const l = e.target.closest("[data-locate]");
      if (l) {
        l.textContent = "Finding you"; l.disabled = true;
        locate().then((c) => { const a = l.dataset.locate && foodIn(l.dataset.locate, c); if (a) $("#results").innerHTML = answered(a); else location.hash = `#city/${c.id}`; })
          .catch((x) => { $("#results").innerHTML = `<p class="none">${lost(x)}</p>`; });
        return;
      }
      const b = e.target.closest("[data-more]"); if (!b) return;
      more.add(b.dataset.more);
      const at = $("#home").scrollTop;
      draw();
      $("#home").scrollTop = at;
    };
    phone.addEventListener("change", draw);
    // Pointing at a city lights its dot on the state's map
    $("#results").onmouseover = (e) => {
      const stop = e.target.closest("[data-stop]")?.dataset.stop;
      document.querySelectorAll(".dots a").forEach((a) => a.classList.toggle("lit", a.dataset.stop === stop));
      document.querySelector("circle.lit")?.classList.remove("lit");
      const id = e.target.closest("[data-city]")?.dataset.city;
      if (id) e.target.closest(".shelf")?.querySelector(`[data-dot="${id}"]`)?.classList.add("lit");
    };
    draw();
  },
};
