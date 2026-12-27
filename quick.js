/* The search box on every page. Empty, it shows examples of everything it can find */
import { atlas, ink } from "./cities.js";
import { foodIn, lib, locate, look, lost, tidy, wipe } from "./search.js";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* Where you are, from the top down: [name, address], and the page itself without an address */
export const trail = (steps, base = "", from = null) => (from ? `<a class="back" href="${base}${from.url}" aria-label="Back to ${esc(from.label)}">${esc(from.label)}</a>` : "") + steps.map(([name, to], i) => (to === undefined ? `<b>${esc(name)}</b>` : `<a href="${base}${to}"${i === steps.findLastIndex((s) => s[1] !== undefined) ? ' class="up-one"' : ""}>${esc(name)}</a>`)).join("");
/* The way back names the page you came from, not the page above this one: open Thai in Portland from the globe and it says Map.
   A page is { url, label, group, up }. Pages in one group sit side by side (a cuisine's Top places and Guide, the next area over), so moving between them keeps the same way back */
export function track(page, root = false) {
  let path = [];
  try { path = JSON.parse(sessionStorage.getItem("path")) || []; } catch {}
  const at = path.findIndex((p) => p.url === page.url), last = path[path.length - 1];
  if (root) path = [page];
  else if (at >= 0) path = path.slice(0, at + 1);
  else if (last && (last.group === page.group || last.up?.url === page.url)) path[path.length - 1] = page;
  else path.push(page);
  path = path.slice(-12);
  try { sessionStorage.setItem("path", JSON.stringify(path)); } catch {}
  return path[path.length - 2] || page.up || null;
}
/* Any side of a cuisine, as a page. Styles of the same cuisine sit side by side */
export const cuisinePage = (c, up, url) => ({ url, label: c.short, group: up ? `styles/${up.id}` : `cuisine/${c.id}`, up: up ? { url: `#${up.id}`, label: up.short } : { url: "#cuisines", label: "Cuisines" } });
/* Every cuisine is one place with up to three sides */
export const sides = (c, on) => {
  const styles = c.parent || lib.all.cuisines.some((k) => k.parent === c.id);
  return [["Top places", `#${c.id}`], ...(c.guide ? [["Guide", `food/${c.id}/`]] : []), ...(styles ? [["Styles", `#cuisines/${c.id}`]] : [])].map(([n, to]) => `<a href="${to}"${n === on ? ' aria-current="page"' : ""}>${n}</a>`).join("");
};

/* With nothing typed: a few of each kind of thing you can look for */
const TRY = {
  cuisines: ["korean", "ethiopian", "mexican", "sichuan", "thai", "filipino", "oaxacan", "indian", "greek", "peruvian"],
  dishes: ["Pho", "Birria", "Dim sum", "Khachapuri", "Jerk chicken", "Poke", "Pierogi", "Pupusas", "Khao soi", "Jollof rice"],
  cities: [["houston-tx", "Houston"], ["seattle-wa", "Seattle"], ["new-york-ny", "New York"], ["minneapolis-mn", "Minneapolis"], ["los-angeles-ca", "Los Angeles"], ["atlanta-ga", "Atlanta"], ["san-antonio-tx", "San Antonio"], ["miami-fl", "Miami"]],
  both: ["Thai in Portland", "Korean in Atlanta", "Ramen in Seattle", "Somali in Minneapolis"],
};

export function quick(root, { base = "", here = () => null } = {}) {
  root.classList.add("quick");
  root.innerHTML = `<label><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/></svg>
    <input type="search" placeholder="Search a cuisine, dish or city" aria-label="Search a cuisine, a dish or a city" role="combobox" aria-haspopup="dialog" aria-expanded="false" aria-controls="drop" autocomplete="off" spellcheck="false" enterkeyhint="go"></label><button class="done" type="button">Cancel</button><button class="help" type="button" data-how aria-label="How it works" title="How it works"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.500 9.200a3.600 3.600 0 1 1 5.300 3.200c-1.200.7-1.800 1.300-1.800 2.600M12 18.600v.2"/></svg></button><div class="drop" id="drop" role="dialog" aria-label="Search results" hidden></div><p class="sr" role="status"></p>`;
  const input = root.querySelector("input"), drop = root.querySelector(".drop"), said = root.querySelector(".sr");
  // Tell a screen reader what turned up, once the typing stops
  let wait;
  const tell = () => { clearTimeout(wait); wait = setTimeout(() => {
    const l = drop.querySelectorAll("a"), none = drop.querySelector(":scope>p");
    said.textContent = drop.hidden || !input.value.trim() ? "" : l.length ? `${l.length} result${l.length === 1 ? "" : "s"}. First: ${l[0].querySelector("b").textContent}` : none?.textContent || "";
  }, 700); };
  wipe(input);
  const img = (n, dir = "plates") => (n ? `<img src="${base}img/${dir}/${n}.webp" alt="" loading="lazy">` : "<i></i>");
  const row = ({ to, pic, name, sub, score }) => `<a href="${base}${to}">${pic}<span><b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</span>${score ? `<em style="${ink(score)}">${Math.round(score)}</em>` : ""}</a>`;
  const map = (c) => (c.top ? `#${c.id}` : `food/${c.id}/`);
  const cuisine = (c) => row({ to: map(c), pic: img(c.img), name: c.short, sub: c.top ? `Best in ${c.top}` : "", score: c.score });
  const group = (head, rows) => (rows.length ? `<div class="group">${esc(head)}</div>${rows.join("")}` : "");
  const answered = ({ food, place, rows }) => group(`${food.label} in ${place.name}`, rows.map((r) => row({ to: r.to, pic: img(r.c.img), name: `${r.c.short} in ${r.city.name}`, sub: `#${r.rank} ${r.city.kind === "metro" ? "US metro" : "in the US"}`, score: r.score })))
    + (rows.length ? "" : `<p>Too little ${esc(food.c.short)} food in ${esc(place.name)} to score.</p>`) + group("Best in the US", [cuisine(food.c)]);

  // Each row is one stop for Tab. The arrow keys move along it
  const strip = (head, more, items, kind = "") => `<div class="group">${head}${more}</div><div class="peek ${kind}" role="group" aria-label="${head}">${items.map((x, i) => (i ? x.replace(/^<\w+/, '$& tabindex="-1"') : x)).join("")}</div>`;
  const peek = (to, pic, name, on) => `<a href="${base}${to}"${on ? ' aria-current="true"' : ""}>${pic}<b>${esc(name)}</b></a>`;
  let whole = false;
  function ideas(on) {
    const list = lib.all.cuisines.filter((c) => !c.parent);
    if (whole) return `<div class="group">All cuisines<button class="link" type="button" data-whole>Back</button></div><div class="wall">${list.map((c, i) => `<a href="${base}${map(c)}"${c.id === on ? ' aria-current="true"' : ""}${(on ? c.id === on : !i) ? "" : ' tabindex="-1"'}>${img(c.img)}<b>${esc(c.short)}</b></a>`).join("")}</div>`;
    const some = [...new Set([on, ...TRY.cuisines])].map((id) => lib.byId.get(id)).filter(Boolean);
    const dishes = TRY.dishes.map((n) => lib.all.dishes.find((d) => d.n === n)).filter(Boolean);
    return strip("Cuisines", `<button class="link" type="button" data-whole>See all ${list.length}</button>`, some.map((c) => peek(map(c), img(c.img), c.short, c.id === on)))
      + strip("Dishes", `<a class="link" href="${base}#cuisines/dishes">See all</a>`, dishes.map((d) => peek(map(lib.byId.get(d.c)), img(d.i), d.n)))
      + strip("Cities", `<a class="link" href="${base}#cities">See all</a>`, TRY.cities.map(([id, name]) => peek(`#city/${id}`, img(id, "cities"), name)), "wide")
      + strip("A food in a place", "", [`<button type="button" data-locate="">Near me</button>`, ...TRY.both.map((t) => `<button type="button" data-ask="${t}">${t}</button>`)], "asks");
  }
  function draw() {
    if (!lib.all) { drop.innerHTML = "<p>Loading</p>"; return; }
    const typed = input.value.trim(), q = tidy(typed), at = here();
    if (!q) {
      const on = at && (lib.byId.get(at.id)?.parent || at.id);
      drop.innerHTML = ideas(on);
      return;
    }
    const spots = at?.find(q) || [], hit = look(typed), part = ["West", "Midwest", "South", "Northeast"].find((r) => r.toLowerCase() === q.replace(/^the /, ""));
    let html = part ? group("Part of the country", [row({ to: `#cities/${part.toLowerCase()}`, pic: "<i></i>", name: `Cities in the ${part}`, sub: "What each one does best" })]) : "";
    html += group(`On the ${at?.name} map`, spots.map((s) => row({ ...s, pic: img(lib.byId.get(at.id)?.img) })));
    if (hit?.near) html += `<div class="group">Near you</div><button data-locate="${esc(hit.food)}">Use my location</button>`;
    else if (hit?.pair) html += answered(hit.pair);
    else if (hit) {
      const cities = hit.cities.slice(0, 5).map(({ c, via }) => row({ to: `#city/${c.id}`, pic: c.photo ? img(c.photo, "cities") : img(lib.byId.get(c.top[0].id).img), name: c.title, sub: via ? `Includes ${via.split(",")[0]}` : "What it does best" }));
      const strong = hit.cuisines.filter((x) => x.s >= 5), cuisines = (strong.length ? strong : hit.cuisines).slice(0, 6).map((x) => cuisine(x.c));
      const dishes = hit.dishes.slice(0, 5).map((d) => { const c = lib.byId.get(d.c); return row({ to: map(c), pic: img(d.i), name: d.n, sub: `${c.short}${c.top ? `, best in ${c.top}` : ""}` }); });
      const parts = [["Cuisines", cuisines, strong.length ? hit.cuisines[0].s : 2], ["Cities", cities, hit.cities[0]?.s || 0], ["Dishes", dishes, hit.dishes.length ? 5.4 : 0], ["Browse", hit.browse.slice(0, 3).map((p) => row({ ...p, pic: img(p.img) })), 5.6]];
      html += parts.sort((a, b) => b[2] - a[2]).map(([h, r]) => group(h, r)).join("");
    }
    if (hit?.read) html = `<p>Showing results for <b>${esc(hit.read)}</b></p>${html}`;
    drop.innerHTML = html || `<p>Nothing for “${esc(typed)}”. Try pho, Houston, or Thai in Portland.</p>`;
    tell();
  }
  // On a phone the panel fills the screen, down to the top of the keyboard
  const show = (on) => { drop.hidden = !on; root.classList.toggle("open", on); document.documentElement.classList.toggle("searching", on); input.setAttribute("aria-expanded", on); };
  const view = window.visualViewport, fit = () => { root.style.setProperty("--view", `${view.height}px`); root.style.setProperty("--top", `${view.offsetTop}px`); };
  if (view) { fit(); view.addEventListener("resize", fit); view.addEventListener("scroll", fit); }
  const open = () => {
    show(true); draw();
    lib.load().then(draw, () => { drop.innerHTML = "<p>Search couldn't load. Refresh the page to try again.</p>"; });
    atlas.load().then(() => { if (!drop.hidden && input.value) draw(); }, () => {});
  };
  const close = () => { show(false); whole = false; said.textContent = ""; };
  input.onfocus = open;
  input.onclick = () => { if (drop.hidden) open(); };
  input.oninput = () => { whole = false; show(true); draw(); drop.scrollTop = 0; };
  root.addEventListener("keydown", (e) => {
    const links = [...drop.querySelectorAll("a,button")], at = links.indexOf(document.activeElement);
    if (e.key === "Escape") { e.stopPropagation(); input.value = ""; input.focus(); close(); }
    if (e.key === "Enter" && e.target === input && input.value.trim()) { e.preventDefault(); links[0]?.click(); }
    // A row of examples counts as one stop for Tab. The arrow keys move along it, and up or down to the next row
    const row = at >= 0 && links[at].closest(".peek");
    if (row && e.key.startsWith("Arrow")) {
      e.preventDefault();
      const side = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1, along = e.key === "ArrowRight" || e.key === "ArrowLeft";
      const next = along ? row.contains(links[at + side]) && links[at + side] : side > 0 ? links.slice(at + 1).find((l) => !row.contains(l) && l.tabIndex >= 0) : links.slice(0, at).findLast((l) => !row.contains(l) && l.tabIndex >= 0) || input;
      if (next) next.focus();
      return;
    }
    if (at >= 0 && links[at].closest(".wall") && (e.key === "ArrowRight" || e.key === "ArrowLeft")) { e.preventDefault(); (links[at + (e.key === "ArrowRight" ? 1 : -1)] || input).focus(); return; }
    if (e.key === "ArrowDown" && drop.hidden) { e.preventDefault(); open(); return; }
    if (e.key === "ArrowDown" || (e.key === "ArrowUp" && at >= 0)) { e.preventDefault(); (links[at + (e.key === "ArrowDown" ? 1 : -1)] || input).focus(); }
  });
  drop.onclick = (e) => {
    const ask = e.target.closest("[data-ask]")?.dataset.ask;
    if (ask) { input.value = ask; input.focus({ preventScroll: true }); draw(); drop.scrollTop = 0; return; }
    if (e.target.closest("[data-whole]")) {
      whole = !whole; draw(); drop.scrollTop = 0;
      drop.querySelector(whole ? ".wall a:not([tabindex])" : "[data-whole]").focus({ preventScroll: true });
      return;
    }
    const b = e.target.closest("[data-locate]");
    if (b) {
      b.textContent = said.textContent = "Finding you"; b.disabled = true;
      locate().then((c) => {
        const a = b.dataset.locate && foodIn(b.dataset.locate, c);
        if (a) { drop.innerHTML = answered(a); tell(); }
        else { location.href = `${base}#city/${c.id}`; input.value = ""; close(); }
      }).catch((x) => { drop.innerHTML = `<p>${lost(x)}</p>`; said.textContent = drop.textContent; });
    } else if (e.target.closest("a")) { input.value = ""; input.blur(); setTimeout(close, 0); }
  };
  root.querySelector(".done").onclick = () => { input.value = ""; input.blur(); close(); };
  drop.addEventListener("touchmove", () => { if (document.activeElement === input) input.blur(); }, { passive: true });  // scrolling puts the keyboard away
  document.addEventListener("pointerdown", (e) => { if (!root.contains(e.target)) close(); });
  root.addEventListener("focusout", (e) => { if (e.relatedTarget && !root.contains(e.relatedTarget)) close(); });
  return { focus: () => input.focus(), close };
}
