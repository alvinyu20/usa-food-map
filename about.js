/* How it works: one short, visual panel for the home page, every map and every city */
import { BANDS, STOPS, color, ink, word } from "./cities.js";
import { lib } from "./search.js";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const SOURCES = `People: US Census Bureau, American Community Survey. Restaurants and shops: <a href="https://overturemaps.org">Overture Maps</a>, <a href="https://opensource.foursquare.com/os-places/">Foursquare OS Places</a> and restaurants' own websites. Streets: <a href="https://openfreemap.org">OpenFreeMap</a>, &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>. <a href="credits.html">Photo credits</a>.`;
const icon = (d) => `<svg viewBox="0 0 48 48" aria-hidden="true">${d}</svg>`;
const PEOPLE = icon(`<circle cx="24" cy="15" r="6.5"/><path d="M12 39c0-8 5-13 12-13s12 5 12 13"/><circle cx="9" cy="19" r="4.5"/><circle cx="39" cy="19" r="4.5"/><path d="M2 36c0-5 2-8.500 6-9.500M46 36c0-5-2-8.500-6-9.500"/>`);
const BOWL = icon(`<path d="M5 24h38c0 9-6 16-14 16H19C11 40 5 33 5 24z"/><path d="M27 18L40 5M33 19L45 9M14 17c-3-3 3-5 0-9M21 17c-3-3 3-5 0-9"/>`);
const CLUES = [
  ["Why it's here", icon(`<path d="M24 43S9 29 9 18.500a15 15 0 0130 0C39 29 24 43 24 43z"/><circle cx="24" cy="18" r="5"/>`)],
  ["Dishes to look for", BOWL],
  ["Groceries and bakeries", icon(`<path d="M10 16h28l3 26H7z"/><path d="M17 21v-7a7 7 0 0114 0v7"/>`)],
  ["Growing communities", icon(`<path d="M5 38l13-14 9 8L43 12"/><path d="M31 11h12v12"/>`)],
];

/* The whole scale, with a real place for each step */
function scale(items) {
  const edges = [0, ...STOPS.slice(1), 100];
  const bar = edges.slice(0, -1).map((v, i) => `<i style="flex:${edges[i + 1] - v};background:${color(v)}"></i>`).join("");
  const ticks = [0, 40, 60, 80, 100].map((v) => `<span style="left:${v}%">${v}</span>`).join("");
  const rows = BANDS.map(([v, name], i) => {
    const x = items.find((x) => word(x.score) === name), dot = v ? color(v) : `linear-gradient(90deg,${color(10)} 50%,${color(30)} 50%)`;
    return `<li><i style="background:${i === 2 ? `linear-gradient(90deg,${color(40)} 50%,${color(50)} 50%)` : dot}"></i><b>${name}</b>${x ? `<span>${esc(x.name)}</span><em style="${ink(x.score)}">${Math.round(x.score)}</em>` : "<span>None here</span>"}</li>`;
  }).join("");
  return `<h3>The scale</h3><div class="ramp" aria-hidden="true"><div>${bar}</div><p>${ticks}</p></div><ul class="bands">${rows}</ul>`;
}

export function how({ data, name, best, items, city, test = "" }) {
  const alone = data?.supply_only;
  const sum = `<div class="sum">${alone ? "" : `<div>${PEOPLE}<b>People</b><small>from that culture nearby</small></div><span role="img" aria-label="and">+</span>`}
    <div>${BOWL}<b>Restaurants</b><small>cooking the food nearby</small></div><span role="img" aria-label="make">=</span><div><strong style="${ink(best || 100)}">${best || 100}</strong><b>Score</b><small>${data ? `for the best ${esc(name)} area` : "out of 100"}</small></div></div>`;
  const own = data ? [alone, data.ceiling && `The number of ${esc(name)} people nearby limits how high the scores can go.`, data.birthplace && `Being where the style comes from adds up to a fifth: ${esc(data.birthplace.join(", "))}.`, data.estimate, data.note,
    data.home && "This food was made in America, so its best area gets at least 90.", data.born_in && !alone && `People born in ${esc(data.born_in)} count double.`,
    data.hubs.some((h) => h.parts) && "This map adds several cuisines together."].filter(Boolean) : [];
  const fine = [...own,
    city && "City pages score the whole metro area, so Bellevue counts toward Seattle.",
    city && "Punches above its weight means more common here than nationwide. 5× is five times as common.",
    "Neighborhoods are areas of about 300,000 people, small towns included, so big and small places compete evenly. Metro areas favor the biggest cities.",
    "100 takes about 100 restaurants and 20,000 people from that culture in one area. Few cuisines get there.",
    !data && !city && "In the top 5 and top 10, a cuisine counts once it scores 40 or more, and quality is the average of a place's 25 best scores. Cities need at least 100,000 people. Metro areas include the suburbs.",
    !data && "American, German, British and Nordic food go by restaurants alone. Thai and French places are ranked that way too, but a small community nearby holds the top score down.",
    !data && "Where the Census has no count, such as for Oaxacan food, the wider community stands in.",
    "The cutoffs are our own call. Scores can't taste the food, and small places are shaky.",
    "Restaurant data misses some places and keeps a few that have closed. National chains are left out.",
    "The stories were checked against Wikipedia. Each one links to its source.",
    "Growing and shrinking compares people born abroad in 2020 to 2024 with 2010 to 2014. Children born here aren't counted."].filter(Boolean);
  return `<h2>How it works</h2>
    <p class="gist">We predict where a food is at its best. No star ratings and no restaurant lists.</p>${sum}
    ${scale(items)}
    <h3>Clues that don't change the score</h3><div class="clues">${CLUES.map(([t, i]) => `<div>${i}<span>${t}</span></div>`).join("")}</div>
    <details><summary>The fine print</summary><ul>${fine.map((x) => `<li>${/[<&]/.test(x) ? x : esc(x)}</li>`).join("")}</ul>${test}<p class="soft">${SOURCES}</p></details>`;
}

/* The panel itself, made the first time someone asks */
export function tell(html) {
  let box = document.querySelector("#about");
  if (!box) {
    box = document.createElement("dialog");
    box.id = "about"; box.setAttribute("aria-label", "How it works");
    box.innerHTML = `<button id="about-x" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button><div id="about-body"></div><button id="about-close">Close</button>`;
    box.onclick = (e) => { if (e.target === box || e.target.closest("#about-x,#about-close")) box.close(); };
    document.body.append(box);
  }
  box.querySelector("#about-body").innerHTML = html;
  box.showModal();
  box.scrollTop = 0;
}
/* For pages that aren't about one place or food */
export async function tellAll() {
  await lib.load();
  const show = ["cuban", "bosnian", "kurdish", "singaporean", ...lib.all.cuisines.map((c) => c.id)].map((k) => lib.byId.get(k)).filter((c) => c?.top);
  tell(how({ items: show.map((c) => ({ name: `${c.short} in ${c.top.replace(/, ..$/, "")}`, score: c.score })) }));
}
