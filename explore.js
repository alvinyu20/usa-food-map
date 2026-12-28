/* The home page: every cuisine and every city, each with a line on what it is, and one search for both */
import { atlas, checked, ink, STATES, storyCard } from "./cities.js";
import { cuisinePage as sidePage, sides, track, trail } from "./quick.js";
import { lib } from "./search.js";
import { journey } from "./journey.js";
import { timeline } from "./timeline.js";
const $ = (s) => document.querySelector(s);
export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
/* Neighbors on the home page. In this order they fill rows of eight */
export const WORLD = [["East Asia", "East Asia"], ["South and Central Asia", "South Asia", "Central Asia"], ["Southeast Asia", "Southeast Asia"], ["US and Pacific", "United States and Pacific"],
  ["Middle East", "Middle East"], ["Africa", "Africa"], ["Europe", "Europe"], ["Latin America and the Caribbean", "Latin America and the Caribbean"]];
const REGIONS = ["West", "Midwest", "South", "Northeast"];
const EXTRA = { only: "Only here", rising: "Rising scenes", uneven: "Small community, big scene", born: "Born in the US" };  // pages that aren't a region or a reason
/* Three ways to browse the Cuisines tab: by part of the world, by kind of dish, by taste */
const WAYS = { "": "By region", dishes: "By dish", taste: "By taste" };
const TASTES = ["spicy", "sour", "sweet", "umami", "rich", "fragrant"];  // in the order of a cuisine's "taste", which goes from 1 to 5
const PIN = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s7-7.1 7-12.5A7 7 0 0 0 5 9.5C5 14.9 12 22 12 22z"/><circle cx="12" cy="9.5" r="2.5"/></svg>`;
const list = (names) => (names.length < 3 ? names.join(" and ") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);

const phone = matchMedia("(max-width:760px)");

/* Each tab is a short overview, and "focus" is the category or region that was tapped */
let asked = null;  // the exact cuisine in the address, which can be a style inside the one on show
let all = null, tab = "cuisines", focus = null, state = null, was = 0;
let way = "", likes = [], every = false;  // how the Cuisines tab is sorted, the tastes picked there, and whether all of their matches are open
const more = new Set();  // lists that were opened with Show all

const tile = ({ to, img, name, sub, near, badge }) => `<a class="tile" href="${to}"><span class="dish">${img ? `<img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280">` : ""}</span>${badge ? `<em style="${ink(badge)}">${badge}</em>` : ""}<b>${esc(name)}</b>${sub ? `<small>${esc(sub)}${near ? `<i>${esc(near)}</i>` : ""}</small>` : ""}</a>`;

/* A cuisine: what it is, leading to its guide, and where it's best, leading to its map */
const plate = (img) => `<span class="dish"><img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280"></span>`;
function book(c, lead) {
  const name = `<a class="cover" href="${explorer.link(c)}">${esc(lead ? c.name : c.short)}</a>`, map = c.top ? `#${c.id}/${c.spot}` : "";
  return `<article class="${lead ? "lead" : "book"}" id="at-${c.id}">${plate(c.img)}<div>${lead ? `<h1>${name}</h1>` : `<b>${name}</b>`}<small>${esc(c.brief)}</small>${map ? `<a class="to-map" href="${map}">${PIN}<span>Best in ${esc(c.top)}${c.in ? `<i>${esc(c.in)}</i>` : ""}</span><em style="${ink(c.score)}">${c.score}</em></a>` : ""}</div></article>`;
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
/* What a small place is surprisingly good at: a scene with a story behind it, or one of the best in the country and far more common here than usual */
const least = (n, low, high) => Math.min(Math.max(n, low), high);
function hook(c) {
  if (c.hook !== undefined) return c.hook;
  const told = new Map((c.stories || []).map((s) => [s[0], s.slice(1)])), rows = [...new Map([...c.punch, ...c.top].map((x) => [x.id, x])).values()];
  const found = rows.filter((x) => !grouped(x.id) && x.id !== "american" && (told.has(x.id) ? x.score >= 30 : x.score >= 40 && x.rank <= 15 && x.times >= 4))
    .map((x) => ({ ...x, text: told.get(x.id)?.[1], brief: told.get(x.id)?.[0], pull: Math.log2(least(x.times, 1, 64)) / 2 + (16 - least(x.rank || 16, 1, 16)) / 5 + x.score / 25 + (told.has(x.id) ? 2 : 0) }))
    .sort((a, b) => !!b.text - !!a.text || b.pull - a.pull);
  const [id, [brief, text] = []] = told.entries().next().value || [];
  return (c.hook = found[0] || (id ? { id, brief, text, pull: 4 } : null));
}
/* The most surprising first, without the same food over and over */
function surprises(l) {
  const left = l.filter(hook), out = [], used = {}, told = new Set();
  const pull = (c) => hook(c).pull - 1.5 * (used[hook(c).id] || 0);
  while (left.length) {
    const c = left.splice(left.reduce((at, x, i) => (pull(x) > pull(left[at]) ? i : at), 0), 1)[0];
    used[hook(c).id] = (used[hook(c).id] || 0) + 1;
    hook(c).again = told.has(hook(c).text);  // towns that share a story only tell it once
    told.add(hook(c).text || c.id);
    out.push(c);
  }
  return [...out, ...l.filter((c) => !hook(c))];
}
const brief = ([when, what]) => `${when ? `<strong>${esc(when)}</strong> ` : ""}${esc(what)}`;
const why = (h) => (!h.again && h.text && brief(h.brief)) || (h.n >= 5 ? `${h.times > 20 ? "20×+" : `${Math.round(h.times)}×`} as common as elsewhere` : "");
const inside = (c) => atlas.list.filter((t) => t.near === c.id).sort((a, b) => a.top[0].rank - b.top[0].rank);
function place(c, note) {
  const food = known(c), towns = note === undefined && big(c) && !state ? inside(c) : [], rest = towns.length - 2;
  const own = note === undefined && !big(c) && hook(c), h = own && (own.text || !c.near) ? own : null;
  return `<article class="book city" data-city="${c.id}"><span class="pic">${c.photo ? `<img src="img/cities/${c.photo}.webp" alt="" loading="lazy" width="656" height="284">` : `<img src="img/plates/${food[0].img}.webp" alt="" loading="lazy">`}</span><div><b><a class="cover" href="#city/${c.id}">${esc(c.name)}</a><i>, ${c.state}</i></b><small class="eats">${esc(h ? `${start(first(explorer.byId.get(h.id)))}${h.rank <= 15 ? `, #${h.rank} ${c.kind === "metro" ? "US metro" : "in the US"}` : ""}` : start(list(food.map(first))))}</small><small>${note ? esc(note) : (h && why(h)) || esc(atlas.where(c))}</small>${towns.length ? `<small>Includes ${list([...towns.slice(0, rest === 1 ? 3 : 2).map((t) => `<a href="#city/${t.id}">${esc(t.name)}</a>`), ...(rest > 1 ? [`${rest} more`] : [])])}</small>` : ""}</div></article>`;
}

/* Cities by part of the country, then by size. Towns inside a big metro area are listed under it */
const BIG = 500000;
const big = (c) => c.kind === "metro" && c.people >= BIG;
const best = (c) => Math.min(...c.top.map((r) => r.rank || 99));
function sizes(name) {
  const here = atlas.list.filter((c) => c.region === name);
  return [["Big cities and metro areas", here.filter(big)],
    ["Less populated areas", surprises(here.filter((c) => !big(c) && !(c.near && big(atlas.byId.get(c.near)))).sort((a, b) => best(a) - best(b) || b.top[0].times - a.top[0].times))]];
}
const standsOut = (name) => `Stands out for ${esc(list(atlas.regions[name].food.map((i) => first(explorer.byId.get(i)))))}`;
/* A region on the overview: the whole card leads into it */
function regionCard(name) {
  const r = atlas.regions[name], [w, h] = r.box;
  return `<a class="lead region" href="#cities/${name.toLowerCase()}"><svg viewBox="0 0 ${w} ${h}" aria-hidden="true">${Object.values(r.states).map((s) => `<path d="${s.d}"/>`).join("")}</svg><div><h3>${name}</h3><small>${standsOut(name)}</small></div></a>`;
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
      return `<h2>${head}</h2>${head.startsWith("Less") && hook(l[0]) ? `<p class="why-say">Small places with a big food scene come first.</p>` : ""}${!open && all ? byState(l) : `<div class="books">${(open ? l : l.slice(0, some)).map((c) => place(c)).join("")}</div>`}${open || all ? "" : `<button class="more" data-more="${key}">Show all ${l.length}</button>`}`;
    }).join("")}</section>`;
}
const byState = (l) => [...new Set(l.map((c) => c.state))].sort((a, b) => (STATES[a] < STATES[b] ? -1 : 1)).map((s) => `<h3>${STATES[s]}</h3><div class="books">${l.filter((c) => c.state === s).map((c) => place(c)).join("")}</div>`).join("");
/* Cuisines, Cities and Stories open straight on their content. The menu already names them, so that heading is only for screen readers */
const quiet = (head) => `<h1 class="unseen">${head}</h1>`;
/* While a page loads: its real heading, and the shape of what's coming */
const waiting = (head, top = `<div class="page-head"><h1>${esc(head)}</h1></div>`) => `${top}<div class="waiting" role="status"><span class="unseen">Loading</span>${"<div><i></i><p></p></div>".repeat(6)}</div>`;
function cityPage() {
  if (!atlas.list) return focus ? waiting(EXTRA[focus] || focus) : waiting("", quiet("Cities") + topBar());
  if (focus === "rising") return risingPage();
  if (focus === "only") return onlyPage();
  if (focus === "uneven") return unevenPage();
  return focus ? regionShelf(focus) : `${quiet("Cities")}${topLists()}
    <h2 class="why-came">By region</h2><div class="regions">${REGIONS.map(regionCard).join("")}</div>
    <h2 class="why-came">Places that stand out</h2>
    <div class="trails">${Object.entries(standouts()).map(([id, { c, at, city, say }]) => `<a href="#cities/${id}"><img class="photo" src="img/cities/${atlas.byId.get(city).photo}.webp" alt="" loading="lazy" width="656" height="284"><img class="plate" src="img/plates/${dish(c)}.webp" alt="" loading="lazy"><div><h3>${EXTRA[id]}</h3><small>${esc(say)}</small></div></a>`).join("")}</div>`;
}

/* The top 5s, or 10s after a tap: side by side on a wide screen, one at a time on a phone */
let topped = "cities", ten = false;
const topBar = () => `<div class="top-bar"><h2 class="unseen">Best places for food</h2><div class="sizes" role="group" aria-label="Which list">${[["cities", "Cities"], ["metros", "Metro areas"]].map(([k, n]) => `<button data-top="${k}" aria-pressed="${k === topped}">${n}</button>`).join("")}</div></div>`;
function topLists() {
  const table = (key, head) => `<table class="${key === topped ? "on" : ""}" id="top-${key}"><caption>${head}</caption><thead><tr><th><span class="unseen">Rank</span></th><th><span class="unseen">Place</span></th><th>Cuisines</th><th>Quality</th></tr></thead><tbody>${atlas.top[key].map((p, i) => `<tr${i > 4 && !ten ? " hidden" : ""}><td>${i + 1}</td><td><a href="#city/${p.id}">${esc(p.name)}<i>, ${p.state}</i></a><small>${p.eat.map((k, j) => { const n = first(explorer.byId.get(k)); return `<span>${j ? ",&nbsp;" : ""}${esc(j ? n : start(n))}</span>`; }).join("")}</small></td><td>${p.n}</td><td><em style="${ink(p.q)}">${p.q}</em></td></tr>`).join("")}</tbody></table>`;
  return `${topBar()}
    <div class="tops">${table("cities", "Cities")}${table("metros", "Metro areas")}</div>
    <button class="more" data-ten aria-expanded="${ten}">Show top ${ten ? 5 : 10}</button>
    <p class="fine">Ranked half on how many cuisines a place does well, half on how good its best ones are. Cities count only what's inside the city limits.</p>`;
}

/* When a cuisine comes up twice in one list, the second time shows another of its dishes */
function varied(l, card) {
  const used = {};
  return l.map((x) => {
    const n = (used[x.c] = (used[x.c] ?? -1) + 1), own = dish(x.c), more = n ? explorer.dishesOf(x.c).map((d) => d.i).filter((i) => i && i !== own) : [];
    return card(x, more.length ? more[(n - 1) % more.length] : own);
  }).join("");
}
/* Communities that grew fast in ten years, where the food already scores well */
const about = (n) => { const to = n < 1000 ? 10 : n < 10000 ? 100 : 1000; return (Math.round(n / to) * to).toLocaleString("en-US"); };
function risingCard(r, img) {
  const c = explorer.byId.get(r.c), eat = explorer.dishesOf(r.c).slice(0, 3).map((d) => d.n);
  return `<article class="book rising">${plate(img)}<div><b><a class="cover" href="#${r.c}/${r.at}">${esc(c.short)} in ${esc(r.name)}</a><i>,&nbsp;${r.state}</i></b>
    <div class="grew"><small>${esc(start(r.who))}</small><span>Ten years ago</span><i style="--w:${Math.max(1, (100 * r.then) / r.now).toFixed(1)}%"></i><span>${about(r.then)}</span><span>Now</span><i style="--w:100%"></i><span>${about(r.now)}</span></div>
    <p>Look for ${esc(list(eat))}.</p></div><em class="score" style="${ink(r.score)}">${r.score}</em></article>`;
}
const risingPage = () => `<div class="page-head"><h1>Rising scenes</h1><p>Metro areas where one community has grown fast in ten years, and the food already scores 50 or more. Fastest first. Scores are for the whole metro area.</p></div>
  <div class="stops">${varied(atlas.rising, risingCard)}</div><p class="fine">Census surveys from 2020 to 2024 against 2010 to 2014. Children born in the US aren't counted, so the real communities are bigger.</p>${nextUp("rising")}`;

const nextUp = (id) => { const l = Object.keys(standouts()), n = l[(l.indexOf(id) + 1) % l.length]; return `<a class="more" href="#cities/${n}">Next: ${EXTRA[n]}</a>`; };
/* The three lists behind "Places that stand out", each with a photo and an example */
function standouts() {
  const top = atlas.rising[0], short = (id) => explorer.byId.get(id).short;
  return { only: { c: "bosnian", city: "st-louis-mo", say: "Bosnian in St. Louis, Basque in Boise" },
    rising: { c: top.c, city: top.at.replace("metro-", ""), say: `${short(top.c)} in ${top.name}` },
    uneven: { c: "thai", city: "portland-or", say: "Thai in Portland, and in Fairbanks" } };
}
/* A list on a page with several: on a phone it starts short */
function part(head, l, card, some = 3) {
  const open = !phone.matches || l.length <= some + 1 || more.has(head);
  return `<h2 class="why-came">${head}</h2><div class="stops">${varied(open ? l : l.slice(0, some), card)}</div>${open ? "" : `<button class="more" data-more="${head}">Show all ${l.length}</button>`}`;
}
/* Cuisines with a real scene in only one or two places, by part of the country */
function onlyPage() {
  const region = (s) => REGIONS.find((r) => atlas.regions[r].states[s]);
  const card = (r, img) => {
    const c = explorer.byId.get(r.c), [s, too] = r.spots;
    return storyCard({ ...s, id: `only/${r.c}`, pic: plate(img), name: `${c.short} in ${s.name}`, to: `#${r.c}/${s.at}`, visit: `${c.short} in ${s.name}`, mark: `data-stop="${r.c}/${s.at}"`,
      also: too ? `<a class="visit" href="#${r.c}/${too.at}">Also in ${esc(too.name)}, ${too.state}</a>` : "" });
  };
  const est = atlas.only.filter((r) => r.est).length;
  return `<div class="page-head"><h1>Only here</h1><p>${atlas.only.length} cuisines that score 40 or more in only one or two places in the US.</p></div>
    ${REGIONS.map((name) => [name, atlas.only.filter((r) => region(r.spots[0].state) === name)]).filter(([, l]) => l.length).map(([name, l]) => part(name, l, card)).join("")}
    <p class="fine">${est} of these are estimates, because few restaurants say so in their name or menu. More places may be out there.</p>${nextUp("only")}`;
}
/* Far more restaurants than usual for a small community */
const usual = (x) => (x < 1.75 ? "1.5×" : `${Math.round(x)}×`);
function unevenCard(r, img) {
  const c = explorer.byId.get(r.c);
  return `<article class="book">${plate(img)}<div><b><a class="cover" href="#${r.c}/${r.at}">${esc(c.short)} in ${esc(r.name)}</a><i>,&nbsp;${r.state}</i></b>
    <p class="far"><strong>${usual(r.usual)}</strong><span><b>${r.food >= 100 ? about(r.food) : r.food}</b> restaurants</span><span><b>${about(r.people)}</b> residents</span></p></div><em class="score" style="${ink(r.score)}">${r.score}</em></article>`;
}
const unevenPage = () => `<div class="page-head"><h1>Small community, big scene</h1><p>How many times the usual number of restaurants for a community that size.</p></div>
  <div class="stops">${varied(atlas.uneven, unevenCard)}</div>
  <details class="fine"><summary>How we count</summary><p>These are metro areas, and residents are people from that culture. The usual number is the average. Numbers are rounded, and we recognize restaurants by name, label and menu, so the counts are rough.</p></details>${nextUp("uneven")}`;

/* The cuisines tab: a wall of plates to tap into, each with the place it is best */
const nested = (c) => all.cuisines.some((k) => k.parent === c.id);
const waysBar = () => `<div class="top-bar ways"><nav class="sizes" aria-label="Browse cuisines">${Object.entries(WAYS).map(([id, n]) => `<a href="#cuisines${id && `/${id}`}"${id === way ? ' aria-current="page"' : ""}>${n}</a>`).join("")}</nav></div>`;
const rows = (l, kind = "") => `<div class="world ${kind}">${l.map(([name, tiles, all]) => `<section style="--n:${Math.min(tiles.length, 8)};"><h2>${name}${all ? `<button data-taste="${all[0]}" aria-label="See all ${all[1]} ${all[0]} cuisines">See all ${all[1]}</button>` : ""}</h2><div class="tiles">${tiles.join("")}</div></section>`).join("")}</div>`;
const foodTile = (c) => tile({ to: explorer.link(c), img: c.img, name: c.short, sub: c.top ? `Best in ${c.top.split(",")[0]}` : "", near: c.in });
/* By dish: ten kinds, then every dish of one kind by part of the world */
const kin = (id) => all.dishes.filter((d) => d.t.includes(id));
const dishWall = () => `${quiet("Cuisines by dish")}<div class="tiles kinds">${all.families.map((f) => tile({ to: `#cuisines/dishes/${f.id}`, img: f.img, name: f.name, sub: `${kin(f.id).length} dishes` })).join("")}</div>`;
function familyPage() {
  const f = all.families.find((x) => x.id === focus), score = (d) => explorer.byId.get(d.c).score || 0;
  return `<div class="page-head"><h1>${esc(f.name)}</h1><p>${esc(f.say)}</p></div>
    <nav class="states" aria-label="Kinds of dish">${all.families.map((x) => `<a href="#cuisines/dishes/${x.id}"${x === f ? ' aria-current="page"' : ""}>${esc(x.name)}</a>`).join("")}</nav>
    ${rows(WORLD.map(([name, ...from]) => [name, kin(f.id).filter((d) => from.includes(explorer.byId.get(d.c).region)).sort((a, b) => score(b) - score(a))
      .map((d) => { const c = explorer.byId.get(d.c); return tile({ to: explorer.link(c), img: d.i, name: d.n, sub: c.short, near: c.top ? `Best in ${c.top.split(",")[0]}` : "" }); })]).filter(([, l]) => l.length), "families")}`;
}
/* By taste: pick one or more. A cuisine has a taste when its bar is at 4 or 5 out of 5, and it's mild at 1 */
const has = (c, t, off = 0) => (t === "mild" ? c.taste[0] <= 1 + off : c.taste[TASTES.indexOf(t)] >= 4 - off);
const strength = (c, l) => l.reduce((n, t) => n + (t === "mild" ? 100 - c.level[0] : c.level[TASTES.indexOf(t)]), 0);
const tasting = (l) => all.cuisines.filter((c) => c.taste && !c.group && l.every((t) => has(c, t))).sort((a, b) => strength(b, l) - strength(a, l));
const withTaste = (t) => (likes.includes(t) ? likes.filter((x) => x !== t) : [...likes.filter((x) => !(t === "mild" && x === "spicy") && !(t === "spicy" && x === "mild")), t]);
const FLAVORS = ["spicy", "mild", ...TASTES.slice(1)];
const TASTE_ICON = {
  spicy: "M15.500 6.500c3 1.500 3.500 5.500 1 9-2.700 3.700-7.500 5.500-13 4.500 5-1 7.500-3.500 8.500-7.500.6-2.700 1.500-5 3.500-6zM15.500 6.500c-.2-1.800.6-3 2.500-3.500",
  sour: "M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM12 12V6.500M12 12l4.800-2.700M12 12l4.800 2.700M12 12v5.500M12 12l-4.800 2.700M12 12L7.200 9.300",
  sweet: "M8.500 8.500a5 5 0 0 1 7 7 5 5 0 0 1-7-7zM8.500 8.500L4 7.500 7.500 4zM15.500 15.500l4.500 1-3.500 3.500z",
  umami: "M4 11.500C4 7 7.500 4 12 4s8 3 8 7.500c0 1-3.500 1.500-8 1.500s-8-.5-8-1.500zM9.500 13v4.500a2.500 2.500 0 0 0 5 0V13",
  rich: "M3.500 13.500L14 5.500a6 6 0 0 1 6.500 6v2zM3.500 13.500v5h17v-5M9 16.200h.1M15 16.200h.1M14.500 10h.1",
  fragrant: "M12 20.500V11M12 14.500c-4 0-6-2-6-5.500 4 0 6 2 6 5.500zM12 11.500c0-4 2-6.500 6-7 0 4-2 7-6 7z",
};
function tasteList() {
  if (!likes.length) return rows(FLAVORS.map((t) => {
    // The strongest eight, one style per country so that Sichuan and Hunan don't crowd out the rest
    const seen = new Set();
    return [start(t), tasting([t]).filter((c) => { const up = explorer.byId.get(c.parent), k = up && !up.group ? up.id : c.id; return !seen.has(k) && seen.add(k); }).slice(0, 8).map(foodTile), [t, tasting([t]).length]];
  }), "tastes");
  const found = tasting(likes), some = phone.matches ? 12 : 16, open = every || found.length <= some + 3;
  const near = found.length < 6 && likes.length > 1 ? all.cuisines.filter((c) => c.taste && !c.group && !found.includes(c) && likes.every((t) => has(c, t, 1)) && likes.filter((t) => !has(c, t)).length === 1).sort((a, b) => strength(b, likes) - strength(a, likes)).slice(0, 8) : [];
  return `<div class="found"><h2>${found.length || "No"} ${esc(list(likes))} cuisine${found.length === 1 ? "" : "s"}</h2>${mildSwitch()}</div>${found.length ? `<div class="tiles">${(open ? found : found.slice(0, some)).map(foodTile).join("")}</div>` : ""}
    ${open ? "" : `<button class="more" data-every>Show all ${found.length}</button>`}${near.length ? `<h2 class="why-came">Close</h2><div class="tiles">${near.map(foodTile).join("")}</div>` : ""}`;
}
/* Six tiles. One that would leave nothing fades, but still works, because it shows what comes close */
const flavorBar = () => TASTES.map((t) => { const on = likes.includes(t), none = !on && likes.length && !tasting(withTaste(t)).length; return `<button data-taste="${t}" aria-pressed="${on}"${none ? ' class="none-left"' : ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${TASTE_ICON[t]}"/></svg>${start(t)}</button>`; }).join("");
const mildSwitch = () => (likes.includes("spicy") ? "" : `<button class="mild" data-taste="mild" aria-pressed="${likes.includes("mild")}">Not spicy</button>`);
const tastePage = () => `${quiet("Cuisines by taste")}<div class="flavors" role="group" aria-label="Pick one or more tastes">${flavorBar()}</div><p class="unseen" role="status" id="tally"></p><div id="tasted">${tasteList()}</div>`;
const tasteLink = () => `#cuisines/taste${likes.length ? `/${likes.join("+")}` : ""}`;
function cuisinePage() {
  if (way === "dishes") return focus ? familyPage() : waysBar() + dishWall();
  if (way === "taste") return waysBar() + tastePage();
  if (focus) return shelf(explorer.byId.get(focus));
  const plates = (l) => l.map((c) => tile({ to: explorer.link(c), img: c.img, name: c.name, sub: c.top ? `Best in ${c.top.split(",")[0]}` : "", near: c.in })).join("");
  return `${quiet("Cuisines")}${waysBar()}<div class="world">${WORLD.map(([name, ...from]) => {
    const here = all.cuisines.filter((c) => !c.parent && from.includes(c.region)).sort((a, b) => (b.id === "american") - (a.id === "american"));
    return `<section style="--n:${here.length}"><h2>${name}</h2><div class="tiles">${plates(here)}</div></section>`;
  }).join("")}</div>`;
}
/* The stories tab: food scenes sorted by how people came */
const dish = (id) => explorer.byId.get(id)?.img;
const pinned = (s) => { const at = `left:${(s.x / 9.6).toFixed(2)}%;top:${(s.y / 6.1).toFixed(2)}%`, pic = `<img src="img/plates/${dish(s.c)}.webp" alt="" loading="lazy">`; return `<a href="#${s.c}/${s.at}" style="${at}" data-stop="${s.c}/${s.at}" aria-label="${esc(explorer.byId.get(s.c).short)} in ${esc(s.name)}">${pic}</a>`; };
/* Nudge plates apart until each can be tapped, with a line back to the real spot */
export function apart(stops, wide) {
  const w = wide || (phone.matches ? Math.min(innerWidth - 36, 724) : 460), k = w / 960, gap = (phone.matches ? 36 : 44) / k, edge = gap / 2, l = stops.map((s) => ({ ...s, x0: s.x, y0: s.y }));
  for (let n = 0; n < 900; n++) {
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
function usMap(t) {
  const l = apart(t.stops.slice(0, 18));  // the strongest. More than that and the plates cover the country
  const lines = `<svg viewBox="0 0 960 610" aria-hidden="true">${l.filter((s) => Math.hypot(s.x - s.x0, s.y - s.y0) > 14).map((s) => `<path d="M${s.x0} ${s.y0}L${s.x.toFixed(0)} ${s.y.toFixed(0)}"/><circle cx="${s.x0}" cy="${s.y0}" r="6"/>`).join("")}</svg>`;
  return `<span class="dots"><img src="img/usa.svg" alt="">${lines}${l.map(pinned).join("")}</span>`;
}
function stopCard(s, img, trail) {
  const name = `${explorer.byId.get(s.c).short} in ${s.name}`;
  return storyCard({ ...s, id: `${trail}/${s.c}/${s.at}`, pic: plate(img), name, to: `#${s.c}/${s.at}`, visit: name, mark: `data-stop="${s.c}/${s.at}"` });
}
/* A reason people came, or one food's journey */
const storyName = (id) => lib.all.trails.find((t) => t[0] === id)?.[1] || lib.all.journeys.find((j) => j.id === id)?.name;
function storyPage() {
  if (!lib.trails) return focus ? waiting(EXTRA[focus] || storyName(focus) || "Stories") : waiting("", quiet("Stories"));
  timeline.use(lib.timeline, explorer.byId, apart);
  if (focus === "born") return bornPage();
  const n = lib.journeys.findIndex((j) => j.id === focus);
  if (n >= 0) return journey.html({ ...lib.journeys[n], visit: lib.journeys[n].c === "city" ? lib.journeys[n].place : `${explorer.byId.get(lib.journeys[n].c).short} in ${lib.journeys[n].place}` }, lib.journeys[(n + 1) % lib.journeys.length]);
  const t = focus && lib.trails.find((x) => x.id === focus);
  if (!t) return `${quiet("Stories")}${timeline.html()}
    <h2 class="why-came">Follow a journey</h2>
    <div class="trails journeys">${lib.journeys.map((j) => `<a href="#stories/${j.id}" data-journey="${j.id}"><img class="photo" src="img/journeys/${j.cover}.webp" alt="" loading="lazy" width="656" height="284"><img class="plate" src="img/${j.dish}.webp" alt="" loading="lazy"><div><h3>${esc(j.name)}</h3></div></a>`).join("")}</div>
    <h2 class="why-came">Born in the US</h2><p class="why-say">Foods that immigrants invented or changed after they got here.</p>
    <div class="tiles born-row">${FAMOUS.map((id) => lib.born.find((b) => b.id === id)).map((b) => tile({ to: `#stories/born/${b.id}`, img: b.img, name: b.name, sub: b.when })).join("")}</div><a class="more" href="#stories/born">See all ${lib.born.length}</a>
    <h2 class="why-came">Why people came</h2>
    <div class="trails">${lib.trails.map((x) => `<a href="#stories/${x.id}"><img class="photo" src="img/cities/${x.cover.photo}.webp" alt="" loading="lazy" width="656" height="284"><img class="plate" src="img/plates/${dish(x.cover.c)}.webp" alt="" loading="lazy"><div><h3>${esc(x.name)}</h3><small>${esc(x.cover.food)} in ${esc(x.cover.name)}</small></div></a>`).join("")}</div>`;
  const next = lib.trails[(lib.trails.indexOf(t) + 1) % lib.trails.length];
  const long = phone.matches && t.stops.length > 12 && !more.has(t.id);  // a long trail starts short on a phone
  return `<div class="trail-head"><div><h1>${esc(t.name)}</h1><p>${esc(t.say)}</p></div>${usMap(t)}</div>
    <div class="stops">${varied(long ? t.stops.slice(0, 10) : t.stops, (s, img) => stopCard(s, img, t.id))}</div>${long ? `<button class="more" data-more="${t.id}">Show all ${t.stops.length}</button>` : ""}
    <a class="more" href="#stories/${next.id}">Next: ${esc(next.name)}</a>`;
}
const FAMOUS = ["california-roll", "general-tsos-chicken", "fortune-cookie", "chimichanga", "garlic-butter-crawfish", "korean-taco"];
const followed = (j) => (j ? `<a class="follow" href="#stories/${j.id}" data-journey="${j.id}">Follow the ${esc(lib.all.journeys.find((x) => x.id === j.id).words[0])} journey</a>` : "");
const bornPage = () => `<div class="page-head"><h1>Born in the US</h1><p>Foods that immigrants invented or changed after they got here, oldest first. Some have more than one birthplace, so we say who else claims them.</p></div>
  <div class="stops born">${lib.born.map((b) => `<article class="book" id="born-${b.id}">${plate(b.img)}<div><b>${esc(b.name)}<i>${esc(b.when)}</i></b><p>${esc(b.text)}${checked(b.source)}</p>${b.claim ? `<p class="claim"><strong>${b.claim.startsWith("Myth: ") ? "Myth" : "Disputed"}</strong> ${esc(b.claim.replace("Myth: ", ""))}</p>` : ""}${followed(lib.journeys.find((j) => j.dish === `dishes/${b.img}`))}<a class="to-map" href="#${b.c}/${b.at}">${PIN}<span>${esc(explorer.byId.get(b.c).short)} food in ${esc(b.place)}</span><em style="${ink(b.score)}">${b.score}</em></a></div></article>`).join("")}</div>`;
const section = (head, tiles, kind = "tiles", more = "") => `<section>${head ? `<h2>${esc(head)}</h2>` : ""}${more}<div class="${kind}">${tiles.join("")}</div></section>`;

/* The trail and, for a cuisine, its other sides */
function where() {
  if (way === "dishes") {
    const f = all.families.find((x) => x.id === focus), up = { url: "#cuisines/dishes", label: "By dish" };
    return `<div class="crumb"><nav class="trail" aria-label="Where you are">${trail([["Cuisines", "#cuisines"], [up.label, up.url], [f.name]], "", track({ url: `#cuisines/dishes/${f.id}`, label: f.name, group: "dishes", up }))}</nav></div>`;
  }
  const c = tab === "cuisines" && explorer.byId.get(asked || focus), up = c && explorer.byId.get(c.parent), t = tab === "stories" && lib.trails?.find((x) => x.id === focus);
  const steps = c ? [up ? [up.short, `#${up.id}`] : ["Cuisines", "#cuisines"], [c.short]] : tab === "cities" ? [["Cities", "#cities"], ...(state ? [[focus, `#cities/${focus.toLowerCase()}`], [STATES[state]]] : [[EXTRA[focus] || focus]])] : [["Stories", "#stories"], [EXTRA[focus] || storyName(focus) || ""]];
  const region = focus && focus.toLowerCase(), page = c ? sidePage(c, up, `#cuisines/${c.id}`)
    : tab === "cities" ? (state ? { url: `#cities/${region}/${state.toLowerCase()}`, label: STATES[state], group: `states/${region}`, up: { url: `#cities/${region}`, label: focus } } : { url: `#cities/${region}`, label: EXTRA[focus] || focus, group: "regions", up: { url: "#cities", label: "Cities" } })
    : { url: `#stories/${focus}`, label: EXTRA[focus] || storyName(focus) || "Stories", group: "trails", up: { url: "#stories", label: "Stories" } };
  return `<div class="crumb"><nav class="trail" aria-label="Where you are">${trail(steps, "", track(page))}</nav>${c ? `<nav class="ctabs" aria-label="This cuisine">${sides(c, "Styles")}</nav>` : ""}</div>`;
}

function draw() {
  const box = $("#results");
  // Every page here brings its own heading
  $("#home").classList.add("focused");
  box.innerHTML = (focus ? where() : "") + (tab === "cities" ? cityPage() : tab === "stories" ? storyPage() : cuisinePage());
  timeline.start(); journey.start();
  document.querySelector(".states [aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" });  // the picked state may be far along the row
}

/* A food tapped on the Stories page opens the full list at that food */
function land() {
  const at = focus === "born" && state && document.getElementById(`born-${state}`);
  if (at) { at.scrollIntoView({ block: "center" }); at.classList.add("here"); setTimeout(() => at.classList.remove("here"), 1800); }
}

const wantCities = () => (atlas.list ? Promise.resolve() : atlas.load().then(draw)).catch(() => { if (tab === "cities") $("#results").innerHTML = `<p class="none">The cities couldn't load. Refresh the page to try again.</p>`; });

export const explorer = {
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
    const c = next === "cuisines" && this.byId.get(id), top = c && (c.parent || c.id), part = (next === "cities" && ["only", "rising", "uneven"].includes(id)) || (next === "stories" && id === "born") ? id : next === "cities" ? REGIONS.find((r) => r.toLowerCase() === id) : next === "stories" && storyName(id) ? id : null;
    const turnedTo = asked !== (c ? id : null); asked = c ? id : null;
    if (!before && !turned) was = home.scrollTop;
    const by = next === "cuisines" && WAYS[id] ? id : "", sorted = by !== way || (by === "taste" && (sub || "") !== likes.join("+"));
    way = by;
    if (sorted) { likes = by === "taste" ? (sub || "").split("+").filter((t) => FLAVORS.includes(t)) : []; every = false; }
    const kind = by === "dishes" && all.families.find((f) => f.id === sub)?.id;
    focus = part || kind || (top && nested(this.byId.get(top)) ? top : null) || null;
    if (turned) tab = next;
    const wanted = part ? (part === "born" ? sub : EXTRA[part] ? null : sub?.toUpperCase()) || null : null, moved = wanted !== state;
    state = wanted;
    document.title = EXTRA[part] ? `${EXTRA[part]}, USA World Food Map` : part && next === "stories" ? `${storyName(part)}, USA World Food Map` : next === "cities" ? "Food in US cities" : next === "stories" ? "How the food got here" : `${kind ? all.families.find((f) => f.id === kind).name : by ? `Cuisines ${WAYS[by].toLowerCase()}` : "Cuisines"}, USA World Food Map`;
    if (turned || focus !== before || part || moved || turnedTo || sorted) {
      draw();
      if (sorted && !focus) home.scrollTop = 0;
      else if (focus !== before) home.scrollTop = focus ? 0 : turned ? 0 : was;
      else if (moved) home.scrollTop = focus ? Math.min(home.scrollTop, 60) : $("#results").offsetTop;
    }
    if (!focus) track({ url: way === "taste" ? tasteLink() : `#${tab}${way && `/${way}`}`, label: way ? WAYS[way] : { cuisines: "Cuisines", cities: "Cities", stories: "Stories" }[tab] }, true);
    if (tab === "cities") wantCities();
    if (tab === "stories" && !lib.trails) lib.loadTrails().then(() => { draw(); land(); }, () => { $("#results").innerHTML = `<p class="none">The stories couldn't load. Refresh the page to try again.</p>`; });
    land();
    // Coming back from a guide lands on that cuisine, not at the top
    const at = c && document.getElementById(`at-${id}`);
    if (at && id !== focus) { at.scrollIntoView({ block: "center" }); at.classList.add("here"); setTimeout(() => at.classList.remove("here"), 1800); }
  },
  async init() {
    all = await lib.load();
    this.byId = lib.byId;
    $("#results").onclick = (e) => {
      const flavor = e.target.closest("[data-taste]"), rest = e.target.closest("[data-every]");
      if (flavor || rest) {
        if (flavor) { likes = withTaste(flavor.dataset.taste); every = false; } else every = true;
        // The address keeps the tastes, so coming back from a cuisine finds them still picked
        history.replaceState(null, "", tasteLink());
        track({ url: tasteLink(), label: WAYS.taste }, true);
        if (flavor) { $(".flavors").innerHTML = flavorBar(); }
        const seen = document.querySelectorAll("#tasted .tile").length;
        $("#tasted").innerHTML = tasteList();
        $("#tally").textContent = $("#tasted .found h2")?.textContent || "";
        if (flavor) document.querySelector(`[data-taste="${flavor.dataset.taste}"]`)?.focus({ preventScroll: true });
        if (rest) document.querySelectorAll("#tasted .tile")[seen]?.focus({ preventScroll: true });
        return;
      }
      const all = e.target.closest("[data-ten]");
      if (all) {
        ten = !ten;
        document.querySelectorAll(".tops tbody tr").forEach((r) => { r.hidden = !ten && r.sectionRowIndex > 4; });
        all.textContent = `Show top ${ten ? 5 : 10}`; all.setAttribute("aria-expanded", ten);
        return;
      }
      const pick = e.target.closest("[data-top]");
      if (pick) {
        topped = pick.dataset.top;
        document.querySelectorAll("[data-top]").forEach((b) => b.setAttribute("aria-pressed", b === pick));
        document.querySelectorAll(".tops table").forEach((t) => t.classList.toggle("on", t.id === `top-${topped}`));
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
