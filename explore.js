/* The home page: a table of plates you can search by cuisine, dish, craving or city */
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const plain = (s) => s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/['’]/g, "");
const get = (u) => fetch(u).then((r) => { if (!r.ok) throw Error(`${u}: ${r.status}`); return r.json(); });
const NICK = { nyc: "new york, ny", "new york city": "new york, ny", manhattan: "new york, ny", la: "los angeles, ca", sf: "san francisco, ca", "bay area": "san francisco, ca", dc: "washington, dc", philly: "philadelphia, pa", vegas: "las vegas, nv", nola: "new orleans, la", atl: "atlanta, ga" };

let all = null, places = null, wait = null, craving = null, chosen = null;

// How well a name answers what was typed: 0 means not at all
function fit(name, q) {
  const n = plain(name);
  if (n === q) return 7;
  if (n.startsWith(q)) return 6;
  if (n.split(/[^a-z0-9]+/).some((w) => w.startsWith(q))) return 5;
  return q.length > 3 && n.includes(q) ? 3 : 0;
}
const open = (c) => (!c.parent || c.map === c.id ? `#${c.id}` : c.style ? `#${c.map}:${c.id}` : c.guide ? `food/${c.id}/` : `#${c.map}`);
const tile = ({ to, img, name, sub, badge }) => `<a class="tile" href="${to}"><span class="dish">${img ? `<img src="img/plates/${img}.webp" alt="" loading="lazy" width="280" height="280">` : ""}</span>${badge ? `<em>#${badge}</em>` : ""}<b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</a>`;
const cuisineTile = (c, sub) => tile({ to: open(c), img: c.img, name: c.name, sub: sub ?? (c.parent ? explorer.byId.get(c.parent).name : c.top && `Best in ${c.top}`) });
const dishTile = (d) => { const c = explorer.byId.get(d.c); return tile({ to: open(c), img: d.i, name: d.n, sub: c.name }); };
const section = (head, tiles, more = "") => `<section>${head ? `<h2>${esc(head)}</h2>` : ""}${more}<div class="tiles">${tiles.join("")}</div></section>`;

// One dish from each cuisine in turn, so the first screen is a tour and not all Chinese
function mix(dishes) {
  const root = (d) => { let c = explorer.byId.get(d.c); while (c.parent) c = explorer.byId.get(c.parent); return c.id; };
  const by = new Map();
  for (const d of dishes) { const r = root(d); by.set(r, [...(by.get(r) || []), d]); }
  const lines = [...by.values()], out = [];
  for (let i = 0; out.length < dishes.length; i++) for (const l of lines) if (l[i]) out.push(l[i]);
  return out;
}

function placeHits(q) {
  if (!places || q.length < 2) return [];
  const want = NICK[q] || q;
  return places.map((p) => ({ p, s: fit(p[0], want), w: p[1].reduce((a, x) => a + 1 / x[1], 0) }))
    .filter((x) => x.s >= 6 || (x.s === 5 && want.length > 3))
    .sort((a, b) => (b.s === 7) - (a.s === 7) || b.w - a.w).map((x) => x.p);
}

function draw() {
  const box = $("#results"), typed = $("#search").value.trim(), q = plain(typed);
  document.querySelectorAll("#cravings button").forEach((b) => b.setAttribute("aria-pressed", b.textContent === craving));
  document.body.classList.toggle("asking", !!q || !!craving);
  if (craving) { box.innerHTML = section("", mix(all.dishes.filter((d) => d.t.includes(craving))).map(dishTile)); return; }
  if (!q) { box.innerHTML = section("", all.cuisines.filter((c) => !c.parent).map((c) => cuisineTile(c))); return; }

  const cuisines = all.cuisines.map((c) => ({ c, s: fit(c.name, q) + (c.parent ? 0 : 0.5) })).filter((x) => x.s >= 1).sort((a, b) => b.s - a.s).map((x) => x.c);
  const dishes = all.dishes.map((d) => ({ d, s: fit(d.n, q) })).filter((x) => x.s).sort((a, b) => b.s - a.s).map((x) => x.d);
  // Dishes we have no photo for still lead to their cuisine
  const known = all.cuisines.filter((c) => !cuisines.includes(c)).map((c) => ({ c, d: c.also.find((x) => fit(x, q) >= 5) }))
    .filter((x) => x.d && !dishes.some((d) => fit(d.n, q) >= 5 && (d.c === x.c.id || explorer.byId.get(d.c).parent === x.c.id)))
    .filter((x, _, l) => !l.some((y) => y.c.parent === x.c.id));
  const found = placeHits(q), parts = [];
  if (found.length) {
    const at = found.find((p) => p[0] === chosen) || found[0], good = at[1].filter((a, i) => i < 4 || a[1] <= 30);
    const others = found.filter((p) => p !== at).slice(0, 5);
    parts.push({ s: fit(at[0], NICK[q] || q) - (q.length < 4 && !NICK[q] ? 2 : 0), html: section(`Best in ${at[0]}`, good.map(([id, rank, hub]) => { const c = explorer.byId.get(id); return tile({ to: `#${id}/${hub}`, img: c.img, name: c.name, badge: rank }); }),
      `<p>Ranked against the rest of the US</p>${others.length ? `<div class="also">${others.map((p) => `<button data-place="${esc(p[0])}">${esc(p[0])}</button>`).join("")}</div>` : ""}`) });
  }
  if (cuisines.length) parts.push({ s: fit(cuisines[0].name, q) + 0.5, html: section(parts.length || dishes.length ? "Cuisines" : "", cuisines.slice(0, 18).map((c) => cuisineTile(c))) });
  const plates = [...dishes.slice(0, 24).map(dishTile), ...known.slice(0, 8).map(({ c, d }) => tile({ to: open(c), img: null, name: d[0].toUpperCase() + d.slice(1), sub: c.name }))];
  if (plates.length) parts.push({ s: dishes.length ? fit(dishes[0].n, q) + 0.2 : 4, html: section(parts.length ? "Dishes" : "", plates) });
  box.innerHTML = parts.sort((a, b) => b.s - a.s).map((x) => x.html).join("") || `<p class="none">Nothing for “${esc(typed)}” yet. Try a cuisine, a dish or a bigger city nearby.</p>`;
}

export const explorer = {
  byId: new Map(),
  /* Dishes with photos for a cuisine and everything under it, its own first */
  dishesOf(id) {
    const under = (c) => { for (let x = c; x; x = this.byId.get(this.byId.get(x)?.parent)?.id) if (x === id) return true; return false; };
    return all.dishes.filter((d) => under(d.c)).sort((a, b) => (b.c === id) - (a.c === id));
  },
  show() { if (matchMedia("(pointer: fine)").matches) $("#search").focus({ preventScroll: true }); },
  async init() {
    all = await get("data/explore.json");
    this.byId = new Map(all.cuisines.map((c) => [c.id, c]));
    $("#cravings").innerHTML = all.cravings.map((c) => `<button aria-pressed="false">${c}</button>`).join("");
    const ask = () => { wait ||= get("data/places.json").then((p) => { places = p; draw(); }).catch(() => { wait = null; }); };
    $("#search").oninput = () => { craving = null; chosen = null; ask(); draw(); $("#home").scrollTop = Math.min($("#home").scrollTop, $(".bar-search").offsetTop); };
    $("#search").onkeydown = (e) => {
      if (e.key === "Enter") { const a = $("#results a"); if (a && ($("#search").value || craving)) a.click(); }
      if (e.key === "Escape") { e.target.value = ""; craving = null; draw(); }
    };
    $("#cravings").onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      craving = craving === b.textContent ? null : b.textContent;
      $("#search").value = "";
      draw();
      $("#home").scrollTop = Math.min($("#home").scrollTop, $(".bar-search").offsetTop);
    };
    $("#results").addEventListener("click", (e) => { const b = e.target.closest("[data-place]"); if (b) { chosen = b.dataset.place; $("#search").value = chosen; draw(); } });
    draw();
  },
};
