import * as maplibregl from "./vendor/maplibre-gl.mjs";
import { explorer } from "./explore.js";
import { atlas, miles, STATES, STOPS, RAMP, BANDS, word, checked, color, ink, storyCard, opened, CHEVRON } from "./cities.js";
import { how, tell, tellAll } from "./about.js";
import { cuisinePage, quick, sides, track, trail } from "./quick.js";
import { lib } from "./search.js";
import { world } from "./world.js";
import { cellToParent, cellToBoundary } from "./vendor/h3-js.mjs";

/* ---------- helpers ---------- */
const $ = (s) => document.querySelector(s);
const num = (n) => n.toLocaleString("en-US");
const about10 = (n) => { const u = n >= 10000 ? 1000 : n >= 1000 ? 100 : 10; return num(Math.round(n / u) * u); };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const plain = (s) => s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const phone = () => innerWidth <= 760;
const chip = (v) => `<span class="chip" style="${ink(v)}">${Math.round(v)}</span>`;
const fetchJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });

/* ---------- state ---------- */
let index = [], data = null, map = null, mapReady = false;
let view = "best", me = null, open = null, hot = null, city = null, size = "spot";
const cache = new Map();
const title = (h) => `${h.name}, ${h.state}`;
const places = () => (size === "metro" ? data.metros : data.hubs);  // whole metro areas, or the towns and neighborhoods in them
const and = (list) => (list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list.at(-1)}` : list[0] || "");

/* ---------- what is behind an area: groups are communities, styles are kinds of restaurant ---------- */
const family = () => { const e = index.find((c) => c.id === data.id); return index.find((c) => c.id === (e?.parent || e?.id)); };
function behind(h) {
  const names = Object.fromEntries((family()?.parts || []).map((p) => [p.id, p]));
  const all = (h.parts || []).map((p) => ({ ...p, ...names[p.id] }));
  const peoples = all.filter((p) => p.share !== undefined).sort((a, b) => b.share - a.share);
  const groups = peoples.length > 1 ? peoples : [];  // one on its own would always be 100%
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
  return and(styles.slice(0, 2).map((p) => p.short));
}
const count = (h) => (h.likely === undefined ? h.restaurants : Math.max(1, Math.round(h.likely), h.named || 0));
const link = (h) => `#${data.id}${h ? `/${h.id}` : ""}`;
const about = (id) => explorer.byId.get(id);
const plate = (id) => about(id)?.img || null;

const VIEWS = {
  best: { pick: (h) => h, note: () => "" },
  quiet: { pick: (h) => h.filter((x) => x.score >= 45 && !x.near_praise && x.confidence !== "low"),
    note: () => `High scores, but none of the ${data.sources.length} national write-ups we checked mention them. Locals may know them well.` },
  talked: { pick: (h) => h.filter((x) => x.praise.length).sort((a, b) => b.praise.length - a.praise.length || b.score - a.score),
    note: () => "Named in national write-ups, most-named first. Compare that with the score." },
};

function picked() {
  let list = VIEWS[view].pick(places()).filter((h) => h.score >= STOPS[0]);
  if (me) list = list.map((h) => ({ ...h, away: miles(me[1], me[0], h.lat, h.lon) })).sort((a, b) => a.away - b.away);
  return list;
}

/* Areas on this map for the search box: a city, a town or a whole state */
function findSpots(q) {
  if (q.length < 2) return [];
  const starts = (name) => plain(name || "").startsWith(q), short = q.length === 2 ? q.toUpperCase() : "";
  const hits = (l) => l.filter((h) => starts(title(h)) || h.state === short || (q.length > 3 && starts(STATES[h.state])));
  const [first, then] = size === "metro" ? [data.metros, data.hubs] : [data.hubs, data.metros], lead = hits(first);
  return [...lead, ...hits(then).filter((h) => !lead.some((m) => m.name === h.name && m.state === h.state))].slice(0, 6)
    .map((h) => ({ to: link(h), name: title(h), sub: h.metro ? `#${h.rank} metro` : [`#${h.rank}`, h.in].filter(Boolean).join(", "), score: h.score }));
}

const area = (id) => data.hubs.find((x) => x.id === id);
/* The strongest parts of a metro area, by name: Westminster and Rosemead for Los Angeles */
const parts = (m, n = 2) => [...new Set(m.spots.map((s) => area(s).name))].slice(0, n);

/* ---------- list ---------- */
const STEP = 10;
let shown = STEP;  // how many rows are open
function drawList(keep) {
  if (!keep) shown = STEP;
  const small = data.peak < 60 && !data.estimate ? `There isn't much of this in the US yet, so even the best area only scores ${data.peak}.` : "";
  const list = picked(), race = (size === "metro" ? data.close : data.close_small) || 0;
  const tie = race > 1 && view === "best" && !me ? `${and([...new Set(places().slice(0, race).map((h) => h.name))])} are too close to call.` : "";
  const note = [VIEWS[view].note() || data.estimate || small, tie].filter(Boolean).join(" ");
  $("#note").textContent = note;
  $("#note").hidden = !note;
  const banded = !me && view === "best", left = list.length - shown;
  $("#longer").hidden = left <= 0;
  $("#longer").textContent = left > 20 ? `Show 20 more of ${left}` : `Show ${left} more`;
  $("#list").innerHTML = list.slice(0, shown).map((h, i) => {
    const lead = h.metro ? (m => (m.length > 1 || plain(m[0]).replace(".", "") !== plain(h.name).replace(".", "") ? `Strongest in ${and(m)}` : headline(h)))(parts(h)) : headline(h);
    const street = lead || (h.streets.length ? h.streets.join(" and ") : `${num(count(h))} restaurant${count(h) === 1 ? "" : "s"} nearby`);
    const sub = me ? `${num(Math.round(h.away))} miles away` : view === "talked" ? `Named by ${h.praise.length} of ${data.sources.length}, ranked ${h.rank} here` : street;
    const band = banded && (!i || word(list[i - 1].score) !== word(h.score)) ? `<li class="band" style="--c:${color(h.score)}">${word(h.score)}</li>` : "";
    return `${band}<li><button data-id="${h.id}"><span class="n">${h.rank}</span><span><b>${esc(title(h))}</b><small>${h.in ? `<i>${esc(h.in)}</i>${sub ? ": " : ""}` : ""}${esc(sub)}</small></span>${chip(h.score)}</button></li>`;
  }).join("") || `<li class="none">No areas to show here yet.</li>`;
  if (mapReady && !keep) { map.getSource("hubs").setData(hubPoints(list)); crown(list); }
}

/* The best area gets its own marker, a plate with a bright label, so even a faint map has one place to look */
let top = null, crowned = null;
const winner = (list) => list.reduce((a, b) => (!a || b.rank < a.rank ? b : a), null);
function crown(list) {
  top?.remove(); top = null; crowned = null;
  const h = !city && winner(list);
  if (!h) return;
  const el = document.createElement("a"), dish = plate(data.id);
  el.className = "crown"; el.href = link(h); crowned = h.id;
  el.setAttribute("aria-label", `Number ${h.rank}: ${title(h)}, score ${Math.round(h.score)}`);
  el.innerHTML = `${dish ? `<img src="img/plates/${dish}.webp" alt="">` : "<i></i>"}<span><b>#${h.rank}</b> ${esc(h.name)}</span>`;
  top = new maplibregl.Marker({ element: el, anchor: "center" }).setLngLat([h.lon, h.lat]).addTo(map);
  nudge();
}
/* Keep the winner's name on the screen when it sits at the edge of a phone */
function nudge() {
  const name = top?.getElement().querySelector("span");
  if (!name) return;
  const x = map.project(top.getLngLat()).x, half = name.offsetWidth / 2, most = Math.max(0, half - 21);
  const by = x < half + 8 ? Math.min(most, half + 8 - x) : x > innerWidth - half - 8 ? -Math.min(most, x - innerWidth + half + 8) : 0;
  name.style.marginLeft = `${phone() ? by : 0}px`;
}

const ICON = { back: "M14.5 6l-6 6 6 6", next: "M9.5 6l6 6-6 6", pin: "M12 21s6.5-6.2 6.5-11a6.5 6.5 0 0 0-13 0C5.500 14.800 12 21 12 21zM12 12.300a2.300 2.300 0 1 0 0-4.600 2.300 2.300 0 0 0 0 4.600z" };
const icon = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[k]}"/></svg>`;
const short = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 10000 ? `${Math.round(n / 1000)}k` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : num(n));

/* A neighborhood also names its metro area's score, when the two are at least 5 points apart. A metro area lists its best parts further down */
function sizes(h) {
  const x = !h.metro && data.metros.find((m) => m.id === h.of);
  return !x || Math.abs(Math.round(x.score) - Math.round(h.score)) < 5 ? "" : `<p class="other">The whole <a href="${link(x)}">${esc(x.name)} metro area</a> scores ${Math.round(x.score)}.</p>`;
}
/* The best parts of a metro area. A big city can hold several areas with the same name, so each name is listed once, with its best score */
function best(h) {
  const names = new Set(), l = h.spots.map(area).filter((x) => !names.has(x.name) && names.add(x.name)).slice(0, 5);
  if (l.length < 2 && l[0]?.name === h.name && Math.abs(Math.round(l[0].score) - Math.round(h.score)) < 5) return "";
  return `<h2>Best parts of it</h2><ol class="within">${l.map((x) => `<li><a href="${link(x)}"><span><b>${esc(x.name)}</b>${x.streets.length ? `<small>${esc(x.streets.join(" and "))}</small>` : ""}</span>${chip(x.score)}</a></li>`).join("")}</ol>`;
}

/* The two halves of the score. On maps scored on restaurants alone, Community is there to compare but doesn't count */
function halves(h) {
  const half = (label, v) => `<div><span>${label}</span><b>${v === null ? "No count" : Math.round(v)}</b><i><span style="--w:${v || 0}%"></span></i></div>`;
  const places = data.estimate ? "Likely restaurants" : "Restaurants";
  if (data.supply_only) return `<div class="halves">${half("Community", data.counted || data.crowd !== undefined ? (h.community * data.peak) / 100 : null)}${half(places, h.score)}</div>
    <p class="other">${data.ceiling ? "Ranked" : "Scored"} on restaurants alone.</p>`;
  // On the same scale as the score, which is their geometric mean. Otherwise a rare cuisine's best area would read 98 and 100 under a score of 66
  const lean = Math.sqrt(Math.max(h.community, 1) / Math.max(h.supply, 1));
  return `<div class="halves">${half("Community", Math.min(100, h.score * lean))}${half(places, Math.min(100, h.score / lean))}</div>`;
}

/* An area: a dish, what to go for, two numbers. Everything else waits behind one tap. */
function detail(h) {
  const list = picked(), at = list.findIndex((x) => x.id === h.id);
  const { groups, styles } = behind(h);
  const known = [...groups.filter((p) => p.share >= 0.05), ...styles].filter((p) => p.restaurants > 0).slice(0, 3);
  // In Armenian Glendale, order Armenian food, not khachapuri
  const menu = explorer.dishesOf(known.length === 1 && !h.metro ? known[0].id : data.id);
  // The photo comes from whatever this area does most of
  const main = [...known].sort((a, b) => b.restaurants - a.restaurants)[0], own = main ? explorer.dishesOf(main.id).filter((d) => d.i !== plate(main.id)) : [];
  const shots = own.length ? own : menu, shot = shots[(h.rank - 1) % Math.max(shots.length, 1)];
  const go = known.length >= 2
    ? known.map((p) => ({ name: p.short || p.name, sub: `${num(p.restaurants)} spot${p.restaurants === 1 ? "" : "s"}`, img: plate(p.id), to: `#${p.id}/${h.id}` }))
    : menu.filter((d) => d !== shot).slice(0, 3).map((d) => ({ name: d.n, sub: "", img: d.i, to: about(d.c).guide ? `food/${d.c}/` : null }));
  const people = data.counted ? about10(h.residents) : 0;
  const part = h.in ? `part of ${h.in.replace(/^Greater/, "greater").replace(/^(San Francisco Bay|Inland)/, "the $1")}` : "";
  const step = (x, way) => (x ? `<a class="${way}" href="${link(x)}">${way === "prev" ? icon("back") : ""}<span><small>#${x.rank}</small>${esc(x.name)}</span>${way === "next" ? icon("next") : ""}</a>` : "<i></i>");
  $("#detail").innerHTML = `
    <div class="place"><h1 tabindex="-1">${esc(title(h))}</h1><p><a href="${link()}">${esc(about(data.id)?.name || data.name)} food</a>${part && !h.metro ? `, ${esc(part)}` : ""}</p></div>
    <div class="verdict" style="${ink(h.score)}"><b>${Math.round(h.score)}</b><span><strong>${word(h.score)}</strong>#${h.rank} ${h.metro ? "US metro area" : "neighborhood or town"}</span></div>
    ${halves(h)}
    ${h.confidence === "low" ? `<p class="other">Thin evidence, so this score could be off.</p>` : ""}
    ${sizes(h)}
    ${sumUp(h)}
    ${h.streets.length ? `<p class="pin">${icon("pin")}${esc(h.streets.join(" and "))}</p>` : ""}
    ${shot ? `<div class="shot"><img src="img/dishes/${shot.i}.webp" alt=""><small>${esc(shot.n)}</small></div>` : ""}
    ${also(h)}
    ${why(h)}
    ${go.length ? `<h2>${known.length >= 2 ? "Stands out for" : "Order this"}</h2><div class="go-for">${go.map((g) => `<${g.to ? `a href="${g.to}"` : "div"}><span class="dish">${g.img ? `<img src="img/plates/${g.img}.webp" alt="">` : ""}</span><b>${esc(g.name)}</b>${g.sub ? `<small>${g.sub}</small>` : ""}</${g.to ? "a" : "div"}>`).join("")}</div>` : ""}
    ${h.dishes ? `<h2 id="dishes">Dishes to look for</h2><p class="soft">In more restaurant names here than elsewhere</p><ul class="names">${h.dishes.map(([n, t]) => `<li>${esc(n)} <b>${times(t)}</b></li>`).join("")}</ul>` : ""}
    ${people && !data.supply_only ? `<div class="shops"><b>${short(Math.round(h.residents / 10) * 10)}</b><span>${esc(who())}</span></div>` : ""}
    ${h.shops ? shops(h.shops) : ""}
    ${h.change ? moved(h.change) : ""}
    ${h.metro ? best(h) : ""}
    <a id="whole" hidden></a>
    <details><summary>See the numbers</summary>${numbers(h, groups, styles)}</details>
    ${at < 0 ? "" : `<nav class="pager" aria-label="Other areas">${step(list[at - 1], "prev")}${step(list[at + 1], "next")}</nav>`}`;
  atlas.load().then(() => {
    const c = h.metro ? atlas.byId.get(h.id.slice(6)) : atlas.near(h.lat, h.lon), box = $("#whole"), head = $("#detail .also h2");
    if (!c || !box || open?.id !== h.id) return;
    // The heading over the other foods here leads to the city's page. With no other foods, a button does
    if (head) { head.innerHTML = `<a href="#city/${c.id}">Also good around ${esc(c.name)}${icon("next")}</a>`; return; }
    box.hidden = false;
    box.href = `#city/${c.id}`;
    box.innerHTML = `${c.photo ? `<img src="img/cities/${c.photo}.webp" alt="">` : ""}<span>What else ${esc(c.name)} does best</span>`;
  }).catch(() => {});
}

// Who an area's people are: Cantonese speakers, or Vietnamese residents
// Groups that leave out a neighbor with its own page, such as South Asian without Indian, don't claim everyone from there
const PARTIAL = ["middle-eastern", "other-south-asian", "other-south-american", "jamaican-haitian-and-trinidadian"];
const who = () => data.who || (data.name.length > 18 || PARTIAL.includes(data.id) ? "residents from these cultures" : `${data.name} residents`);
const near = (id) => { const p = about(about(id)?.parent); return p ? p.short : ""; };

function numbers(h, groups, styles) {
  const pct = (100 * h.restaurants) / Math.max(h.all_restaurants, 1);
  const row = (k, v) => `<tr><th>${k}</th><td>${v}</td></tr>`;
  const praise = data.sources.filter((s) => h.praise.includes(s.id)), n = data.sources.length;
  const why = { high: data.supply_only ? "Plenty of restaurants to count." : "People and restaurants agree, and the counts are solid.",
    medium: data.supply_only ? "Only a few dozen restaurants to go on." : "The counts are a bit noisy here, or people and restaurants disagree.",
    low: data.supply_only ? "Fewer than ten restaurants to go on." : "Few people or restaurants to go on, or the two disagree." }[h.confidence];
  return `
    <table>
      ${row("Restaurants", h.likely !== undefined ? `About ${num(count(h))} likely${h.named ? `, ${num(h.named)} for sure` : ""}` : num(h.restaurants))}
      ${row("Evidence", { high: "Strong", medium: "Decent", low: "Thin" }[h.confidence])}
      ${data.counted ? row(esc(data.who || "Residents"), h.moe ? `${about10(h.residents)} ± ${about10(h.moe)}` : `About ${about10(h.residents)}`) + row("Share of everyone", `1 in ${num(Math.max(1, Math.round(h.population / Math.max(h.residents, 1))))}`) : ""}
      ${h.crowd === undefined ? "" : row(esc(data.crowd), `About ${about10(h.crowd)}`)}
      ${h.born == null ? "" : row(`Born in ${esc(data.born_in)}`, about10(h.born))}
      ${row("Share of places to eat", `${pct < 1 ? pct.toFixed(1) : Math.round(pct)}%`)}
      ${groups.filter((p) => p.share >= 0.03).slice(0, 6).map((p) => row(esc(p.name), `${Math.round(p.share * 100)}% <small>${about10(p.residents)} people, ${num(p.restaurants)} spots</small>`)).join("")}
      ${styles.map((p) => row(esc(p.name), `${num(p.restaurants)} spots <small>${p.times}× the usual</small>`)).join("")}
    </table>
    <p class="soft">${h.metro ? "This counts the whole metro area." : `This area holds about 300,000 people, or reaches ${h.miles} miles.`} ${why}${data.supply_only ? ` ${esc(data.supply_only)}` : ""}</p>
    ${praise.length ? `<p class="soft">Named by ${praise.length} of ${n} national write-ups:</p><ul>${praise.map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher)}</a>${s.year ? ` (${s.year})` : ""}</li>`).join("")}</ul>` : ""}`;
}

/* ---------- moving around: #vietnamese or #vietnamese/westminster-ca ---------- */
let lastSpot = null;  // the last place you looked at
/* Which part of the site you are in */
const menu = (on) => document.querySelectorAll("#menu [data-menu]").forEach((a) => (a.dataset.menu === on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));

async function route() {
  const asked = location.hash;
  const [first, hid, sub] = decodeURIComponent(location.hash.slice(1)).split("/"), [cid, sid] = first.split(":");
  if (sid) return location.replace(`#${sid}`);  // older links to a style now go to its own map
  // Groups that were split or renamed. scripts/build_site.py has the same list for the guides
  const moved = { "indian-and-south-asian": "indian", "spanish-and-portuguese": "spanish", "ethiopian-and-eritrean": "ethiopian-and-east-african", "other-african": "west-and-central-african",
    "british-german-and-nordic": "german-and-northern-european", "kazakh-and-kyrgyz": "uzbek" };
  if (moved[cid]) return location.replace(`#${moved[cid]}${hid ? `/${hid}` : ""}`);
  if (cid === "cuisines" && moved[hid]) return location.replace(`#cuisines/${moved[hid]}`);
  if (cid === "city" && hid) { document.body.classList.remove("onmap"); world.hide(); return showCity(hid); }
  const left = city;
  if (city) leaveCity();
  let entry = index.find((c) => c.id === cid);
  document.body.classList.toggle("exploring", !entry); document.body.classList.toggle("flat", !entry);
  // With no address, or one that means nothing, it's the big map
  const page = entry ? "cuisines" : ["cities", "stories", "cuisines"].includes(cid) ? cid : "map";
  document.body.classList.toggle("onmap", page === "map");
  menu(page);
  if (page === "map") { track({ url: "#", label: "Map" }, true); document.title = "USA World Food Map"; world.show(index, explorer.byId); return; }
  world.hide();
  if (!entry) { document.title = "USA World Food Map"; explorer.show(page, hid, sub); return; }
  const changed = data?.id !== entry.id;
  if (changed) { await load(entry); if (asked !== location.hash) return; }
  const h = data.hubs.find((x) => x.id === hid) || data.metros.find((x) => x.id === hid) || null, had = open;
  // This food has no area by that name: the one next door will do, so following a link from Portland stays in Portland
  if (hid && !h) {
    const spot = lastSpot, best = spot && data.hubs.map((x) => [miles(spot.lat, spot.lon, x.lat, x.lon), x]).sort((a, b) => a[0] - b[0])[0];
    return location.replace(best && best[0] < 25 ? link(best[1]) : `#${data.id}`);
  }
  if (h) lastSpot = h;
  if (h && !h.metro !== (size !== "metro")) setSize(h.metro ? "metro" : "spot");
  const up = about(about(data.id)?.parent), name = about(data.id)?.short || data.name;
  open = h;
  document.title = `${name} food in ${h ? title(h) : "the US"}`;
  $("#browse").hidden = !!h;
  $("#detail").hidden = !h;
  if (left && !changed && mapReady) paintHexes();
  $("#panel").classList.toggle("deep", !!h);
  // Inside an area, the way back is the page that led here
  const from = track(h ? { url: link(h), label: `${name} in ${h.name}`, group: `${h.metro ? "metros" : "areas"}/${data.id}`, up: { url: `#${data.id}`, label: name } } : cuisinePage(about(data.id), up, `#${data.id}`));
  $("#trail").innerHTML = trail([...(h || up ? [] : [["Cuisines", "#cuisines"]]), ...(up ? [[up.short, `#${up.id}`]] : []), ...(h ? [[name, link()], [h.name]] : [[name]])], "", from);
  $("#ctabs").innerHTML = sides(about(data.id), h ? "" : "Top places");
  startMap();
  if (h) {
    detail(h);
    $("#scroll").scrollTop = 0;
    $("#detail h1").focus({ preventScroll: true });
    if (phone() && sheet.at !== 1) sheet.to(1);
    fly(h);
  } else if (had || changed || left) {
    if (changed) $("#scroll").scrollTop = 0;
    const same = had && !changed, at = same ? picked().findIndex((x) => x.id === had.id) : -1;
    if (at >= shown) { shown = Math.ceil((at + 1) / STEP) * STEP; drawList(true); }
    if (same) document.querySelector(`#list [data-id="${had.id}"]`)?.focus();
    if (had || left || changed) home();
  }
  if (mapReady) map.setFilter("hub-on", ["==", ["get", "id"], h ? h.id : ""]);
}

/* The heading of whatever page is showing. When a link you followed is gone, the keyboard and screen reader carry on from here */
const heading = () => [...document.querySelectorAll("h1")].find((h) => h.checkVisibility({ visibilityProperty: true }));
const toHeading = () => { const h = heading(); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); } };
const land = () => requestAnimationFrame(() => { const a = document.activeElement; if (!a || a === document.body || !a.checkVisibility({ visibilityProperty: true })) toHeading(); });

/* Communities that grew or shrank in a city: [cuisine, people gained or lost] */
function moves(list) {
  const row = (on) => `<div class="chips">${list.filter(on).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).map(([k, n]) => `<a href="${local(k)}">${esc(explorer.byId.get(k).short)} <b>${n > 0 ? "+" : "−"}${short(Math.abs(n))}</b></a>`).join("")}</div>`;
  const up = list.some((x) => x[1] > 0), down = list.some((x) => x[1] < 0), what = "Change in residents born there, over ten years";
  return (up ? `<h2 data-jump="Growing">Growing communities</h2><p class="soft">${what}</p>${row((x) => x[1] > 0)}` : "") + (down ? `<h2${up ? "" : ' data-jump="Shrinking"'}>Shrinking communities</h2>${up ? "" : `<p class="soft">${what}</p>`}${row((x) => x[1] < 0)}` : "");
}

/* ---------- one city: what it is best at, on a map of its own ---------- */
let pins = [];
const local = (k) => { const r = city?.all.find((x) => x.id === k); return r ? cityLink(r) : `#${k}`; };  // that food in this city, where it has a score
const cityLink = (r) => (!r.hub ? explorer.link(explorer.byId.get(r.id)) : r.hub.includes("/") ? `#${r.hub}` : `#${r.id}/${r.hub}`);
const times = (x) => (x >= 20 ? "20×+" : x >= 3 ? `${Math.round(x)}×` : `${x.toFixed(1)}×`);

/* How the scene got started: this place's own story where the reason is known, otherwise how the food came to the US */
const told = ([text, source]) => `${esc(text)}${checked(source)}`;
/* Where people came from, where they went and when, above the story. The picture is the kind of story it is */
const REASON = {
  mills: "M3.500 20V10l5 3.500V10l5 3.500V10l7 4v6zM7.500 17h.1M12 17h.1M16.500 17h.1", refuge: "M12 3c1 4 5.500 5.500 5.500 11a5.500 5.500 0 0 1-11 0c0-2.500 1.300-3.800 2.300-5 .5 1.500 1.200 2 2 2.500C11.500 9 10.500 6 12 3z",
  fields: "M12 20.500V9M12 13c-4 0-6-2-6-5.500 4 0 6 2 6 5.500zM12 10c0-4 2-6.500 6-7 0 4-2 7-6 7zM5 20.500h14", sea: "M12 7.500v13M12 7.500a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8.500 11h7M4 13.500c.5 4.500 3.500 7 8 7s7.500-2.500 8-7",
  mines: "M4 20L15 9M8.500 5C13 3.500 19 7.500 20 15M13 7l4 4", revolution: "M6 21V4M6 4.500c4-2 7 2 12 0v9c-5 2-8-2-12 0", little: "M4 20.500V10.500l8-6.500 8 6.500v10zM10 20.500v-6h4v6",
  school: "M2.500 9.500L12 5l9.500 4.500L12 14zM6.500 11.500V16c3 2.300 8 2.300 11 0v-4.500", border: "M3.500 6.500l5.500-2 6 2 5.500-2v13l-5.500 2-6-2-5.500 2zM9 4.500v13M15 6.500v13", towns: "M4 20.500V12l4-4 4 4v8.500zM12 20.500V9l4-5 4 5v11.500zM16 12h.1M8 14h.1",
  home: "M4.500 10.500h15v6a4 4 0 0 1-4 4h-7a4 4 0 0 1-4-4zM2.500 10.500h19M9 7c-1-1.500 1-2 0-3.500M14 7c-1-1.500 1-2 0-3.500",
};
const cameFrom = (home, to, kind) => (home ? `<div class="route">${REASON[kind] ? `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${REASON[kind]}"/></svg>` : ""}<b>${esc(home)} <svg class="to" viewBox="0 0 26 14" role="img" aria-label="to"><path d="M1 7h23M18 2l6 5-6 5"/></svg> ${esc(to)}</b></div>` : "");
const why = (h) => {
  const own = !!h.story, s = own ? h : data;
  if (!s.story) return "";
  const id = own ? `why/${data.id}/${h.id}` : `why/${data.id}`, on = opened.has(id);
  return `<div class="why fold" id="why"><h2><button class="cover" type="button" data-fold="${id}" aria-expanded="${on}">${own ? "Why it's here" : data.home ? "Where it comes from" : "How it came to the US"}</button></h2>
    ${cameFrom(s.route, own ? h.name : "US", s.story[2])}${s.brief.map(([when, what]) => `<p class="brief">${when ? `<strong>${esc(when)}</strong> ` : ""}${esc(what)}</p>`).join("")}
    <div class="full"${on ? "" : " hidden"}><p>${told(s.story)}</p></div>${followIt(h)}${onTrail(h.story)}${standsOut(h)}${CHEVRON}</div>`;
};

/* The journey of a food this place is part of */
const followIt = (h, of = data.id) => lib.all.journeys.filter((j) => j.links.includes(`${of}/*`) || j.links.includes(`${of}/${h.id}`)).map((j) => `<a class="on-trail" href="#stories/${j.id}" data-journey="${j.id}">Follow the ${esc(j.words[0])} journey</a>`).join("");

/* From a place's story to others like it */
const onTrail = (s) => (s || []).slice(2).map((id) => lib.all.trails.find((t) => t[0] === id)).filter(Boolean).map(([id, name]) => `<a class="on-trail" href="#stories/${id}">More: ${esc(name)}</a>`).join("");

/* From a place on one of the Cities tab's lists back to that list */
const standsOut = (h) => [["only", "Only here"], ["uneven", "Small community, big scene"]].filter(([k]) => about(data.id)?.[k]?.includes(h.id)).map(([k, name]) => `<a class="on-trail" href="#cities/${k}">More: ${name}</a>`).join("");

/* What the rest of the page holds, in one line. Each part jumps to its place */
function sumUp(h) {
  const bits = [], go = (id, words) => `<button data-go="${id}">${words}</button>`;
  if (h.change) {
    const [then, now, way] = h.change, fast = now / Math.max(then, 1);
    bits.push(!way ? go("growth", "holding steady") : way < 0 ? go("growth", "a shrinking community") : go("growth", fast >= 1.5 ? "a fast-growing community" : "a growing community"));
  }
  if (h.dishes) bits.push(`known for ${go("dishes", esc(and(h.dishes.slice(0, 2).map(([n]) => (/^(Coney|Italian|Korean|Vietnamese|Sonoran|Cuban|Neapolitan)/.test(n) ? n : n[0].toLowerCase() + n.slice(1))))))}`);
  if (h.shops?.[2] >= 2) bits.push(`with ${go("groceries", "lots of groceries and bakeries")}`);
  if (!bits.length) return "";
  const line = bits.join(", ");
  return `<p class="sum-up">${line.replace(/^(<button[^>]*>)?([a-z])/, (_, b, c) => (b || "") + c.toUpperCase())}.</p>`;
}

/* Other foods that are strong in the same place */
const also = (h) => {
  const list = (h.also || []).filter(([k]) => about(k));
  return list.length ? `<nav class="also" aria-label="Other food here"><h2>Also good around ${esc(h.name)}</h2><div>${list.map(([k, at, v]) => `<a href="#${k}/${at}">${plate(k) ? `<img src="img/plates/${plate(k)}.webp" alt="">` : ""}${esc(about(k).short)}<em style="${ink(v)}">${v}</em></a>`).join("")}</div></nav>` : "";
};

/* Is this community growing here? [people ten years ago, people now, 1 more, -1 fewer or 0 about the same] */
function moved([then, now, way]) {
  const grew = now / Math.max(then, 1), who = esc(data.change_of), was = `<small>About ${about10(now)} now, ${then < 100 ? "hardly any" : about10(then)} then</small>`;
  if (!way) return `<div class="shops" id="growth"><span>About as many ${who} as ten years ago${was}</span></div>`;
  return `<div class="shops" id="growth"><b>${grew >= 2 ? times(grew) : `${Math.round(Math.abs(grew - 1) * 100)}%`}</b><span>${grew >= 2 ? "as many" : way > 0 ? "more" : "fewer"} ${who} ${grew >= 2 ? "as" : "than"} ten years ago${was}</span></div>`;
}

/* Groceries, markets, bakeries and sweet shops run for this community. [how many, how many sell baked goods or sweets, times the usual] */
function shops([n, sweet, usual]) {
  const of = `${data.id === "jewish-deli" ? "kosher" : about(data.id)?.short || data.name} groceries and bakeries`;
  return `<div class="shops" id="groceries">${usual >= 1.3 ? `<b>${times(usual)}</b>` : ""}<span>${usual >= 1.3 ? `the usual number of ${esc(of)}` : `About the usual number of ${esc(of)}`}<small>About ${num(n)}${sweet ? `, ${num(sweet)} with baked goods or sweets` : ""}</small></span></div>`;
}

async function showCity(id) {
  const asked = location.hash;
  await atlas.load();
  if (asked !== location.hash) return;
  const c = atlas.byId.get(id);
  if (!c) { location.hash = "#cities"; return; }
  city = c; open = null; lastSpot = c;
  document.body.classList.remove("exploring", "flat");
  document.body.classList.add("in-city");
  document.title = `Food in ${c.title}`;
  $("#panel").classList.remove("deep");
  $("#browse").hidden = $("#detail").hidden = true;
  $("#city").hidden = false;
  menu("cities");
  const big = c.near && atlas.byId.get(c.near);
  $("#trail").innerHTML = trail([["Cities", "#cities"], [c.region, `#cities/${c.region.toLowerCase()}`], ...(big ? [[big.name, `#city/${big.id}`]] : []), [c.name]], "", track({ url: `#city/${c.id}`, label: c.name, group: `city/${c.id}`, up: big ? { url: `#city/${big.id}`, label: big.name } : { url: `#cities/${c.region.toLowerCase()}`, label: c.region } }));
  top?.remove(); top = null;
  const kind = (r) => explorer.byId.get(r.id), to = (r) => cityLink(r);
  const spot = (r) => (r.place && r.place !== c.name ? `<small>${esc(r.place)}</small>` : "");
  const rank = (r) => (r.rank && r.rank <= 60 ? `<small>${r.place && r.place !== c.name ? `${esc(r.place)}, ` : ""}#${r.rank}</small>` : spot(r));
  const near = c.near ? [atlas.byId.get(c.near)].filter(Boolean) : atlas.list.filter((t) => t.near === c.id).sort((a, b) => a.top[0].rank - b.top[0].rank);
  const known = c.top.filter((r) => r.score), small = c.top.filter((r) => !r.score), lead = known.slice(0, 6);
  // Everything else with a score, picking up where the plates stop
  const seen = new Set(lead.map((r) => r.id)), rest = [...c.all, ...known].filter((r) => !seen.has(r.id) && seen.add(r.id)).sort((a, b) => b.score - a.score);
  const plates = lead.map((r) => `<a href="${to(r)}" data-pin="${r.id}"><span class="dish"><img src="img/plates/${kind(r).img}.webp" alt=""></span>${r.score ? `<em style="${ink(r.score)}">${r.score}</em>` : ""}<b>${esc(kind(r).name)}</b>${rank(r)}</a>`);
  $("#city").innerHTML = `
    ${c.photo ? `<div class="shot"><img src="img/cities/${c.photo}.webp" alt=""></div>` : ""}
    <h1 tabindex="-1">${esc(c.title)}</h1>
    ${c.near ? `<p class="soft">${esc(atlas.where(c))}</p>` : ""}${c.with?.length ? `<p class="soft">With ${and(c.with.map(esc))}</p>` : ""}
    <nav class="jump" aria-label="On this page"></nav>
    ${plates.length ? `<h2 data-jump="Best">Best cuisines</h2><p class="soft">Score out of 100, and rank ${c.kind === "metro" ? "among US metro areas" : "in the US"}</p>` : ""}
    <div class="go-for">${plates.join("")}</div>
    ${small.length ? `<p class="too-small">${plates.length ? "Also here, but too few to score" : "Too few of any one food here to score. What there is"}: ${and(small.map((r) => esc(kind(r).short)))}.</p>` : ""}
    ${c.local || c.known ? `<h2 data-jump="Known for">Known for</h2>${c.local ? `<ul class="local">${c.local.map(([n, what]) => `<li><b>${esc(n)}</b>${esc(what)}</li>`).join("")}</ul>${followIt(c, "city")}` : ""}${c.known ? `<p class="soft">Dishes in more restaurant names here than elsewhere</p><ul class="names">${c.known.map(([n, t]) => `<li>${esc(n)} <b>${times(t)}</b></li>`).join("")}</ul>` : ""}` : ""}
    ${c.stories ? `<h2 data-jump="Stories">Why they're here</h2><div class="stops">${c.stories.map(([k, brief, text, source]) => storyCard({ id: `city/${c.id}/${k}`, pic: `<span class="dish"><img src="img/plates/${plate(k)}.webp" alt="" loading="lazy"></span>`, name: about(k).short, short: brief, text, source, to: local(k), visit: `${about(k).short} in ${c.name}`, score: c.all.find((r) => r.id === k)?.score, mark: "" })).join("")}</div>` : ""}
    ${c.change ? moves(c.change) : ""}
    ${c.punch.length ? `<h2 data-jump="Stands out">Punches above its weight</h2><p class="soft">Times more common here than nationwide</p><div class="heavy">${[...c.punch].sort((a, b) => b.times - a.times).map((r) => `<a href="${to(r)}" data-pin="${r.id}"><img src="img/plates/${kind(r).img}.webp" alt=""><span><b>${esc(kind(r).short)}</b>${spot(r)}</span><em>${times(r.times)}</em></a>`).join("")}</div>` : ""}
    ${rest.length ? `<h2 data-jump="More">More cuisines</h2><div class="every">${rest.map((r, i) => `<a href="${to(r)}"${i > 4 && rest.length > 7 ? " hidden" : ""}><img src="img/plates/${kind(r).img}.webp" alt="" loading="lazy"><span><b>${esc(kind(r).short)}</b><small>#${r.rank}</small></span>${chip(r.score)}</a>`).join("")}</div>${rest.length > 7 ? `<button id="rest">Show all ${rest.length}</button>` : ""}` : ""}
    ${near.length ? `<h2 data-jump="Nearby">${c.near ? "Part of a bigger food city" : "Known for one thing"}</h2><div class="near">${near.map((t) => `<a href="#city/${t.id}">${esc(t.name)}${c.near ? "" : `<small>${esc(explorer.byId.get(t.top[0].id).short)}</small>`}</a>`).join("")}</div>` : ""}`;
  if ($("#rest")) $("#rest").onclick = () => { $("#city").querySelectorAll(".every [hidden]").forEach((x) => { x.hidden = false; }); $("#rest").remove(); };
  jumps();
  const glow = (e) => { const p = e.type === "pointerover" && e.target.closest("[data-pin]"); document.querySelectorAll(".plates a").forEach((x) => x.classList.toggle("lit", !!p && x.dataset.pin === p.dataset.pin)); };
  $("#city").onpointerover = glow; $("#city").onpointerleave = glow;
  $("#scroll").scrollTop = 0;
  $("#city h1").focus({ preventScroll: true });
  if (phone()) sheet.to(1);
  startMap();
  if (mapReady) mapCity(c);
}

/* The row of links at the top of a city page, with the part you are reading marked */
function jumps() {
  const row = $("#city .jump"), box = $("#scroll"), heads = [...$("#city").querySelectorAll("[data-jump]")];
  row.hidden = heads.length < 3;
  row.innerHTML = heads.map((h, i) => `<button data-to="${i}">${h.dataset.jump}</button>`).join("");
  const top = (h) => h.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - row.offsetHeight - 14;
  row.onclick = (e) => { const b = e.target.closest("button"); if (!b) return; if (phone() && sheet.at === 1) sheet.to(0); box.scrollTo({ top: top(heads[b.dataset.to]), behavior: calm ? "auto" : "smooth" }); };
  let on = -1;
  const mark = () => {
    if (!row.isConnected) { box.removeEventListener("scroll", mark); return; }
    const end = box.scrollTop + box.clientHeight >= box.scrollHeight - 4 && box.scrollTop > 0, now = end ? heads.length - 1 : Math.max(0, heads.findLastIndex((h) => top(h) <= box.scrollTop + 24));
    if (now === on) return;
    on = now;
    [...row.children].forEach((b, i) => (i === on ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current")));
    const b = row.children[on];
    if (b) row.scrollTo({ left: b.offsetLeft - row.clientWidth / 2 + b.offsetWidth / 2, behavior: calm ? "auto" : "smooth" });
  };
  box.addEventListener("scroll", mark, { passive: true });
  mark();
}

function leaveCity() {
  city = null;
  document.body.classList.remove("in-city");
  $("#city").hidden = true;
  pins.forEach((p) => p.remove());
  pins = [];
}

function mapCity(c) {
  pins.forEach((p) => p.remove());
  for (const res of Object.keys(LEVELS)) map.getSource(`hex-${res}`).setData(empty);
  map.getSource("hubs").setData(empty);
  const scored = c.top.filter((r) => r.score), rows = [...(scored.length ? scored : c.top).slice(0, 6), ...(phone() ? [] : c.punch)].filter((r, i, l) => l.findIndex((x) => x.id === r.id) === i);  // a phone's strip of map has room for the best six
  const box = new maplibregl.LngLatBounds();
  rows.forEach((r) => box.extend([r.lon, r.lat]));
  box.extend([c.lon, c.lat]);
  const p = room(), side = phone() ? 58 : 60, opts = { padding: { top: p.top + (phone() ? 26 : 40), left: p.left + side, right: p.right + side, bottom: p.bottom + (phone() ? 34 : 56) }, maxZoom: 13 };
  // Plates on the same spot share a pin
  const cam = map.cameraForBounds(box, opts), world = 512 * 2 ** (cam?.zoom ?? 9);
  const spot = (lat, lon) => [((lon + 180) / 360) * world, ((1 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / Math.PI) / 2) * world];
  const groups = [];
  for (const r of rows) {
    const g = groups.find((x) => { const [a, b] = [spot(x[0].lat, x[0].lon), spot(r.lat, r.lon)]; return Math.hypot(a[0] - b[0], a[1] - b[1]) < (phone() ? 80 : 56); });
    if (g) g.push(r); else groups.push([r]);
  }
  const els = groups.map((g) => {
    const el = document.createElement("div");
    el.className = "plates";
    const names = g.map((r) => explorer.byId.get(r.id)), told = names.filter((n) => !names.some((x) => x.id === n.parent)), few = told.length > (phone() ? 2 : 3) ? 1 : 2;
    el.innerHTML = `<div>${g.slice(0, g.length > 6 ? 5 : 6).map((r, i) => `<a href="${cityLink(r)}" data-pin="${r.id}" title="${esc(names[i].name)}" aria-label="${esc(names[i].name)}"><img src="img/plates/${names[i].img}.webp" alt=""></a>`).join("")}${g.length > 6 ? `<i>+${g.length - 5}</i>` : ""}</div><span>${esc(told.slice(0, few).map((n) => n.short).join(", "))}${told.length > few ? ` and ${told.length - few} more` : ""}</span>`;
    return el;
  });
  // Then pins are nudged apart until they are clear of each other, without leaving the visible part of the map
  const tray = document.createElement("div");
  tray.className = "tray"; tray.append(...els); $("#map").append(tray);
  const mid = cam ? spot(cam.center.lat, cam.center.lng) : [0, 0], W = innerWidth, H = innerHeight;
  const boxes = groups.map((g, k) => { const [x, y] = spot(g[0].lat, g[0].lon), a = [x - mid[0] + W / 2, y - mid[1] + H / 2]; return { x: a[0], y: a[1], from: a, w: els[k].offsetWidth + 6, h: els[k].offsetHeight + 6 }; });
  tray.remove();
  const edge = phone() ? { l: 4, r: W - 4, t: 78, b: H * 0.38 - 4 } : { l: 404, r: W - 8, t: 68, b: H - 30 };
  const zoom = phone() ? { x: W - 66, y: 204 } : { x: W - 68, y: 172 };
  const keep = (b) => { b.x = Math.min(edge.r - b.w / 2, Math.max(edge.l + b.w / 2, b.x)); b.y = Math.min(edge.b - b.h / 2, Math.max(edge.t + b.h / 2, b.y)); };
  for (let turn = 0, moved = true; moved && turn < 400; turn++) {
    moved = false;
    boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => {
      const dx = (a.w + b.w) / 2 - Math.abs(a.x - b.x), dy = (a.h + b.h) / 2 - Math.abs(a.y - b.y);
      if (dx <= 0.5 || dy <= 0.5) return;
      const k = dx < dy === turn % 40 < 34 ? "x" : "y", by = (k === "x" ? dx : dy) / 2 + 0.3, way = a[k] <= b[k] ? -1 : 1;
      a[k] += way * by; b[k] -= way * by; moved = true;
    }));
    // The zoom buttons stay put, so a pin that reaches them moves left or down
    boxes.forEach((b) => {
      keep(b);
      const dx = b.x + b.w / 2 - zoom.x, dy = zoom.y - (b.y - b.h / 2);
      if (dx > 0 && dy > 0) { if (dx < dy) b.x -= dx + 0.3; else b.y += dy + 0.3; moved = true; }
    });
  }
  pins = groups.map((g, k) => new maplibregl.Marker({ element: els[k], anchor: "center", offset: [boxes[k].x - boxes[k].from[0], boxes[k].y - boxes[k].from[1]] }).setLngLat([g[0].lon, g[0].lat]).addTo(map));
  map.fitBounds(box, { ...opts, animate: !calm, duration: 1400 });
}

function explainCity() {
  tell(how({ city: true, items: [...city.all].sort((p, q) => q.score - p.score).map((r) => ({ name: about(r.id)?.short || r.id, score: r.score })), best: 100 }));
}

async function load(entry) {
  if (!cache.has(entry.id)) cache.set(entry.id, fetchJSON(`data/map/${entry.id}.json`));
  let next;
  try { next = await cache.get(entry.id); } catch (e) { cache.delete(entry.id); throw e; }
  data = next;
  $("#lead").hidden = true;
  drawParts();
  $(".sizes").hidden = !data.metros.length;
  size = data.metros.length ? picked_size || "spot" : "spot";
  document.querySelectorAll("[data-size]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.size === size));
  if (!data.sources.length || size === "metro") setView("best"); else drawList();
  if (mapReady) paintHexes();
}

function drawParts() {
  const f = family(), box = $("#parts"), me = about(data.id), name = me?.name || data.name, face = plate(data.id);
  $("#cuisine-name").textContent = name;
  $("#cuisine-name").classList.toggle("long", name.length > 14);
  $("#face").hidden = !face;
  if (face) $("#face").src = `img/plates/${face}.webp`;
  const all = (f?.parts || []).map((p) => ({ ...p, to: `#${p.id}`, on: p.id === data.id }));
  box.hidden = !all.length;
  box.innerHTML = all.length ? [{ id: f.id, short: "All", to: `#${f.id}`, on: f.id === data.id, bare: true }, ...all].map((p) =>
    `<a href="${p.to}" ${p.on ? 'aria-current="page"' : ""}>${!p.bare && plate(p.id) ? `<img src="img/plates/${plate(p.id)}.webp" alt="">` : ""}${esc(p.short || p.name)}</a>`).join("") : "";
  const on = box.querySelector("[aria-current]");
  if (on) box.scrollLeft = on.offsetLeft - box.offsetLeft - 40;
}

let picked_size = null;  // what the visitor chose, kept from one cuisine to the next
function setSize(v) {
  size = v;
  document.querySelectorAll("[data-size]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.size === v));
  setView("best");
}

function setView(v) {
  view = v;
  $(".views").hidden = !data.sources.length || size === "metro";
  document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === v));
  drawList();
}

/* ---------- phone: a sheet you can drag to three heights ---------- */
const sheet = {
  at: 1, spots: () => [0, innerHeight * (city ? 0.26 : 0.38), innerHeight * 0.88 - 176],
  to(i) { this.at = i; document.body.classList.toggle("sheet-up", phone() && i === 0); $("#panel").style.setProperty("--y", `${this.spots()[i]}px`); },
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
    // Swiping up on the list opens the sheet all the way, and pulling down from its top lowers it again
    const list = $("#scroll");
    let y0 = null;
    list.addEventListener("touchstart", (e) => { y0 = phone() && list.scrollTop <= 0 ? e.touches[0].clientY : null; }, { passive: true });
    list.addEventListener("touchmove", (e) => {
      if (!phone()) return;
      if (this.at !== 0 && list.scrollTop > 6) this.to(0);
      if (y0 !== null && this.at === 0 && list.scrollTop <= 0 && e.touches[0].clientY - y0 > 70) { y0 = null; this.to(1); }
    }, { passive: true });
    const fit = () => { if (phone()) this.to(this.at); else $("#panel").style.removeProperty("--y"); };
    addEventListener("resize", fit);
    fit();
  },
};

/* ---------- map ---------- */
const USA = [[-124.8, 24.4], [-66.8, 49.4]];
const room = () => (phone() ? { top: 128, left: 16, right: 16, bottom: innerHeight * (city ? 0.61 : 0.5) } : { top: 90, left: 436, right: 64, bottom: 40 });
/* The lower 48, stretched when the best area is in Hawaii or Alaska */
const frame = () => { const h = data && !city && winner(places()); return h && h.lon < -125 ? [[h.lon - (phone() ? 14 : 6), Math.min(h.lat - 1, USA[0][1])], [USA[1][0], Math.max(h.lat + 1, USA[1][1])]] : USA; };
const home = (now) => map?.fitBounds(frame(), { padding: room(), animate: !now && !calm, duration: 1100 });
const fly = (h) => map?.[calm ? "jumpTo" : "flyTo"]({ center: [h.lon, h.lat], zoom: h.metro ? 9 : 10.6, duration: 1700,
  offset: phone() ? [0, -innerHeight * 0.22] : [198, 0] });

const hubPoints = (list, seen = new Set()) => ({ type: "FeatureCollection", features: list.map((h) => ({
  type: "Feature", geometry: { type: "Point", coordinates: [h.lon, h.lat] },
  // One label per city, even where a big city has several areas. The best one is named on its own marker,
  // so here it is an unseen block of letters that keeps other names from landing under it
  properties: { id: h.id, name: h.id === winner(list)?.id ? "MMMMMMM\nMMMMMMM\nMMMMMMM\nMMMMMMM" : seen.has(title(h)) ? "" : (seen.add(title(h)), h.name), score: Math.round(h.score), rank: h.rank, east: h.lon > -90, edge: phone() && (h.lon < -114 || h.lon > -78), top: h.id === winner(list)?.id } })) });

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

function setHot(id) {
  if (hot === id) return;
  hot = id;
  document.querySelectorAll("#list button.on").forEach((b) => b.classList.remove("on"));
  if (id) document.querySelector(`#list [data-id="${id}"]`)?.classList.add("on");
  top?.getElement().classList.toggle("lit", !!id && id === crowned);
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
    container: "map", attributionControl: false, minZoom: 1, maxZoom: 15, dragRotate: false, pitchWithRotate: false,
    bounds: frame(), fitBoundsOptions: { padding: room() },
    style: { version: 8, transition: { duration: 250, delay: 0 }, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#141b2e" } }] },
  });
  map.on("move", nudge);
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
    map.addLayer({ id: `hex-${res}`, type: "fill", source: `hex-${res}`, minzoom: lo, maxzoom: hi, filter: [">=", ["get", "s"], STOPS[0]],
      paint: { "fill-antialias": false, "fill-opacity": 0, "fill-opacity-transition": { duration: 300 }, "fill-color": ramp("s") } });
  }
  map.addLayer({ id: "counties", type: "line", source: "counties", minzoom: 5.8, paint: { "line-color": "#4a587b", "line-width": 0.5, "line-opacity": 0.55 } });
  map.addLayer({ id: "states", type: "line", source: "states", paint: { "line-color": "#46537a", "line-width": 1 } });

  map.addSource("hubs", { type: "geojson", data: empty });
  const grow = (a, b, c) => ["interpolate", ["linear"], ["get", "score"], 15, a, 60, b, 100, c];
  map.addLayer({ id: "glow", type: "circle", source: "hubs", maxzoom: 8,
    paint: { "circle-color": ramp("score"), "circle-blur": 1, "circle-opacity": 0.55, "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, grow(4, 10, 22), 6, grow(12, 34, 72)] } });
  map.addLayer({ id: "hubs", type: "circle", source: "hubs", layout: { "circle-sort-key": ["get", "score"] },
    paint: { "circle-color": ramp("score"), "circle-stroke-color": ["case", ["<=", ["get", "rank"], 5], "#f1f3f9", "#141b2e"], "circle-stroke-width": 1.5,
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, ["max", grow(2, 4.5, 9), ["case", ["<=", ["get", "rank"], 5], 5, 0]], 9, grow(5, 8, 13)] } });
  const ring = (id, c) => map.addLayer({ id, type: "circle", source: "hubs", filter: ["==", ["get", "id"], ""],
    paint: { "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": c, "circle-stroke-width": 3, "circle-radius": 15 } });
  ring("hub-hot", "#f1f3f9");
  ring("hub-on", "#ffffff");
  map.addLayer({ id: "hub-names", type: "symbol", source: "hubs",
    layout: { "text-field": ["get", "name"], "text-font": ["Overpass"], "text-size": 14, "symbol-sort-key": ["get", "rank"],
      // Names lean inland, so the ones on either coast stay on the screen
      "text-variable-anchor-offset": ["case", ["get", "top"], ["literal", ["center", [0, 0.8]]], ["get", "edge"], ["case", ["get", "east"], ["literal", ["right", [-0.95, 0]]], ["literal", ["left", [0.95, 0]]]], ["get", "east"], ["literal", ["right", [-0.95, 0], "bottom", [0, -0.95], "top", [0, 0.95]]], ["literal", ["left", [0.95, 0], "top", [0, 0.95], "bottom", [0, -0.95]]]], "text-justify": "auto" },
    paint: { "text-opacity": ["case", ["get", "top"], 0, 1], "text-color": "#f1f3f9", "text-halo-color": "#141b2e", "text-halo-width": 1.8 } });

  const tip = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 14 });
  const canvas = map.getCanvas();
  map.on("mousemove", (e) => {
    const hub = map.queryRenderedFeatures([[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]], { layers: ["hubs"] })[0];
    if (hub) {
      const h = places().find((x) => x.id === hub.properties.id);
      canvas.style.cursor = "pointer";
      setHot(h.id);
      tip.setLngLat([h.lon, h.lat]).setHTML(`<b>${esc(title(h))}</b><br>${Math.round(h.score)}, ${word(h.score).toLowerCase()}<br>#${h.rank} ${h.metro ? "US metro" : "area in the US"}`).addTo(map);
      return;
    }
    canvas.style.cursor = "";
    setHot(null);
    const hex = map.getZoom() >= 6.8 && map.queryRenderedFeatures(e.point, { layers: ["hex-6", "hex-7"] })[0];
    if (hex) tip.setLngLat(e.lngLat).setHTML(`${hex.properties.s}, ${word(hex.properties.s).toLowerCase()}`).addTo(map); else tip.remove();
  });
  canvas.addEventListener("mouseleave", () => { tip.remove(); setHot(null); });
  map.on("click", (e) => {
    const r = matchMedia("(pointer: coarse)").matches ? 14 : 5;
    const f = map.queryRenderedFeatures([[e.point.x - r, e.point.y - r], [e.point.x + r, e.point.y + r]], { layers: ["hubs", "hub-names"] })[0];
    if (f) location.hash = link({ id: f.properties.id });
  });
  addTiles();
  mapReady = true;
  if (!city) await paintHexes();
}

/* ---------- about ---------- */
function explain() {
  if (!data) return tellAll();
  const t = data.test, row = (r) => `<tr><th>${esc(r.ranking)}</th><td>${r["strong@20"]}</td><td>${r["places@20"]}</td><td>${r["places@50"]}</td></tr>`;
  const test = t ? `<h3>Does it work?</h3><p>Partly. We compared this map with ${t.places} places named in ${data.sources.length} national write-ups.</p>
    <table><thead><tr><th>Ranking used</th><th>Named twice or more, in top 20</th><th>Any mention, in top 20</th><th>Any mention, in top 50</th></tr></thead><tbody>${t.rows.map(row).join("")}</tbody></table>${verdict(t)}` : "";
  const spots = [...places()].sort((a, b) => b.score - a.score), name = about(data.id)?.short || data.name;
  tell(how({ data, name, best: Math.round(spots[0]?.score || 0), items: spots.map((h) => ({ name: title(h), score: h.score })), test }));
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
/* The map loads the first time a cuisine is opened, so the home page stays quick */
let begun = false;
async function startMap() {
  if (begun) return;
  begun = true;
  try {
    await drawMap();
    if (city) mapCity(city);
    else if (open) { map.setFilter("hub-on", ["==", ["get", "id"], open.id]); fly(open); }
  } catch (e) {
    console.error(e);
    mapReady = false; map = null;
    $("#legend").hidden = true;
    $("#map").innerHTML = "<p>The map couldn't load in this browser. The list of areas still works.</p>";
  }
  document.body.dataset.map = "1";
}

async function start() {
  $("#key i").style.background = `linear-gradient(90deg,${RAMP.join(",")})`;
  $("#legend").innerHTML = BANDS.map(([v, name], i) => `<li><i style="background:${i < 2 ? color(v) : `linear-gradient(90deg,${color(i === 2 ? 40 : 10)} 50%,${color(i === 2 ? 50 : 30)} 50%)`}"></i><b>${v ? `${v}+` : "Under 40"}</b><span>${name}</span></li>`).join("");
  const box = quick($("#quick"), { here: () => (document.body.classList.contains("exploring") || city || !data ? null : { id: data.id, name: about(data.id)?.short || data.name, find: findSpots }) });
  document.querySelectorAll("[data-size]").forEach((b) => { b.onclick = () => { picked_size = b.dataset.size; setSize(picked_size); }; });
  document.querySelectorAll("[data-view]").forEach((b) => { b.onclick = () => setView(b.dataset.view); });
  $("#longer").onclick = () => { const at = shown; shown += 20; drawList(true); $(`#list li:not(.band) button[data-id="${picked()[at].id}"]`)?.focus({ preventScroll: true }); };
  $("#detail").onclick = (e) => { const b = e.target.closest("[data-go]"); if (!b) return; if (phone() && sheet.at === 1) sheet.to(0); document.getElementById(b.dataset.go)?.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" }); };
  $("#list").onclick = (e) => { const b = e.target.closest("button"); if (b) location.hash = link({ id: b.dataset.id }); };
  $("#list").onpointerover = (e) => { const b = e.target.closest("button"); if (e.pointerType === "mouse") setHot(b?.dataset.id || null); };
  $("#list").onpointerleave = () => setHot(null);
  $("#near").onclick = () => {
    const b = $("#near");
    if (me) { me = null; b.setAttribute("aria-pressed", false); return drawList(); }
    b.classList.add("busy");
    const done = (ok) => { b.classList.remove("busy"); b.setAttribute("aria-pressed", ok); drawList(); };
    const fail = () => { done(false); $("#note").hidden = false; $("#note").textContent = "Your browser didn't share a location, so this is still sorted by score."; };
    if (!navigator.geolocation) return fail();
    navigator.geolocation.getCurrentPosition((p) => { me = [p.coords.longitude, p.coords.latitude]; done(true); }, fail, { timeout: 10000 });
  };
  // Pressing the tab you're on starts it over
  document.querySelectorAll('#menu [data-menu]').forEach((a) => a.addEventListener("click", () => { if (a.hash !== (location.hash || "#") && !(a.dataset.menu === "map" && !location.hash)) return; if (a.dataset.menu === "map") world.reset(); else $("#home").scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); }));
  addEventListener("pageshow", (e) => { if (e.persisted) route(); });
  addEventListener("click", (e) => { if (e.target.closest("[data-how]")) (document.body.classList.contains("exploring") ? tellAll() : city ? explainCity() : explain()); });
  addEventListener("keydown", (e) => {
    if (e.target.matches("input") || document.querySelector("dialog[open]") || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "/") { e.preventDefault(); box.focus(); }
    if (e.key === "Escape" && !document.body.classList.contains("exploring")) location.hash = $("#trail .back")?.getAttribute("href") || "#";
  });
  // From a keyboard on a small screen: open the panel all the way, so nothing you land on is hidden under it
  $("#panel").addEventListener("focusin", (e) => {
    if (!phone() || !e.target.matches("a:focus-visible,button:focus-visible,summary:focus-visible") || e.target.id === "handle") return;
    if (sheet.at !== 0) sheet.to(0);
    e.target.scrollIntoView({ block: "center", inline: "nearest" });
  });
  $("#map").addEventListener("focusin", (e) => { if (phone() && sheet.at === 0 && e.target.matches(":focus-visible")) sheet.to(1); });
  $(".skip").onclick = (e) => { e.preventDefault(); toHeading(); };
  sheet.init();
  [index] = await Promise.all([fetchJSON("data/map/index.json"), explorer.init()]);
  let first = true;
  const go = () => route().then(() => { if (!first) land(); first = false; }).catch((e) => { console.error(e); $("#lead").hidden = false; $("#lead").textContent = "That cuisine couldn't load. Refresh the page to try again."; });
  addEventListener("hashchange", go);
  await go();
  document.body.dataset.ready = "1";
}
start().catch((e) => { console.error(e); $("#results").innerHTML = "<p>The data couldn't load. Refresh the page to try again.</p>"; });
