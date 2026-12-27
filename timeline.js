/* The timeline on the Stories page: drag through the decades and watch each food arrive */
import { brief, ink } from "./cities.js";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const PLAY = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.500v15l13-7.500z"/></svg>`, PAUSE = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h3.500v14H7zM13.500 5H17v14h-3.500z"/></svg>`;
const STEP = 3000, MOST = 16;
let data, about, apart, at = null, touched = false, timer = 0;

const $ = (s) => document.querySelector(s);
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const here = (i) => data.stops.filter((s) => s.when.includes(data.decades[i][0])).sort((a, b) => b.us - a.us || b.score - a.score);
const short = (s) => about.get(s.c).short;
const key = (s) => `${s.c}/${s.at}`;
const plate = (s) => `<img src="img/plates/${about.get(s.c).img}.webp" alt="">`;

/* A story about the whole US opens the food guide, because the best place's own page may tell a different one */
function card(s) {
  return `<article class="book" data-era="${key(s)}"><span class="dish">${plate(s)}</span><div><b><a class="cover" href="${s.us ? `food/${s.c}/#came` : `#${key(s)}`}">${esc(short(s))}${s.us ? "" : ` in ${esc(s.name)}`}</a>${s.us ? "" : `<i>,&nbsp;${s.state}</i>`}</b>${brief(s.short[data.decades[at][0]])}${s.us ? `<small>Best in ${esc(s.name)}, ${s.state}</small>` : ""}</div><em class="score" style="${ink(s.score)}">${s.score}</em></article>`;
}

/* Put the map, the year and the cards on one decade */
function go(i, quiet) {
  const was = at; at = i;
  const [, name, say] = data.decades[i], list = here(i), map = $("#era-map");
  $("#era").textContent = name; $("#era").classList.toggle("long", name.length > 5); $("#era-say").textContent = say;
  const range = $("#era-range"); range.value = i; range.setAttribute("aria-valuetext", `${name}, ${list.length} ${list.length === 1 ? "story" : "stories"}`);
  document.querySelectorAll("#era-bars i").forEach((b, n) => { b.className = n === i ? "now" : n < i ? "past" : ""; });
  // Everything that came before stays on the map as a light
  const lit = new Map();
  data.stops.forEach((s) => { if (s.when[0] < data.decades[i][0] || (i && s.when[0] === 0)) lit.set(`${Math.round(s.x / 6)},${Math.round(s.y / 6)}`, s); });
  $("#era-lights").innerHTML = [...lit.values()].map((s) => `<circle cx="${s.x}" cy="${s.y}" r="13" class="halo"/><circle cx="${s.x}" cy="${s.y}" r="4.500"/>`).join("");
  // One plate for each place and food. The rest are in the cards
  const seen = new Set(), pins = apart(list.filter((s) => !seen.has(key(s)) && seen.add(key(s))).slice(0, MOST), map.clientWidth);
  map.querySelectorAll("button").forEach((b) => b.remove());
  $("#era-lines").innerHTML = pins.filter((s) => Math.hypot(s.x - s.x0, s.y - s.y0) > 14).map((s) => `<path d="M${s.x0} ${s.y0}L${s.x.toFixed(0)} ${s.y.toFixed(0)}"/><circle cx="${s.x0}" cy="${s.y0}" r="6"/>`).join("");
  const w = map.clientWidth, back = was !== null && i < was;
  pins.forEach((s, n) => {
    const b = document.createElement("button"); b.innerHTML = plate(s); b.dataset.era = key(s);
    b.setAttribute("aria-label", `${short(s)}${s.us ? "" : ` in ${s.name}`}`);
    b.style.cssText = `left:${(s.x / 9.6).toFixed(2)}%;top:${(s.y / 6.1).toFixed(2)}%`;
    map.append(b);
    const [dx, dy] = s.from;
    if (!quiet && !calm()) b.animate(back || !(dx || dy)
      ? [{ transform: "scale(0)" }, { transform: "scale(1.15)", offset: 0.75 }, { transform: "none" }]
      : [{ transform: `translate(${dx * w * 0.6}px,${dy * w * 0.5}px) scale(.5)`, opacity: 0 }, { opacity: 1, offset: 0.35 }, { transform: "scale(1.16)", offset: 0.86 }, { transform: "none" }],
    { duration: back ? 320 : 820, delay: n * (back ? 14 : 45), easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" });
  });
  const reel = $("#era-cards");
  reel.innerHTML = list.length ? list.map(card).join("") : `<p class="none">None of our stories start here.</p>`; reel.scrollLeft = 0;
}

function pause() {
  clearTimeout(timer); timer = 0;
  const b = $("#era-play"); if (b) { b.innerHTML = PLAY; b.setAttribute("aria-label", "Play the timeline"); }
}
function play() {
  const last = data.decades.length - 1, next = () => {
    if (!$("#era-play")) { timer = 0; return; }  // left the page
    if (at >= last) return pause();
    go(at + 1); timer = setTimeout(next, STEP);
  };
  $("#era-play").innerHTML = PAUSE; $("#era-play").setAttribute("aria-label", "Pause the timeline");
  if (!touched || at >= last) go(0); else go(Math.min(last, at + 1));
  touched = true; timer = setTimeout(next, STEP);
}
/* A plate on the map brings up its card */
function show(k) {
  const c = document.querySelector(`#era-cards [data-era="${k}"]`); if (!c) return;
  document.querySelectorAll("#era-cards .lit,#era-map .lit").forEach((e) => e.classList.remove("lit"));
  c.classList.add("lit"); $(`#era-map [data-era="${k}"]`).classList.add("lit");
  c.scrollIntoView({ block: "nearest", inline: "center", behavior: calm() ? "auto" : "smooth" });
  c.querySelector("a").focus({ preventScroll: true });
}

export const timeline = {
  use(d, byId, spread) { data = d; about = byId; apart = spread; },
  html() {
    pause();
    const most = Math.max(...data.decades.map((_, i) => here(i).length));
    return `<section id="time" aria-label="Timeline">
      <div id="era-map"><img src="img/usa.svg" alt=""><svg viewBox="0 0 960 610" aria-hidden="true"><g id="era-lights"></g><g id="era-lines"></g></svg></div>
      <div id="era-top" role="status"><b id="era"></b><p id="era-say"></p></div>
      <div id="era-bar"><button id="era-play" aria-label="Play the timeline">${PLAY}</button>
        <div id="era-scrub"><div id="era-bars" aria-hidden="true">${data.decades.map((_, i) => `<i style="--h:${Math.round((here(i).length / most) * 100)}%"></i>`).join("")}</div>
          <input id="era-range" type="range" min="0" max="${data.decades.length - 1}" step="1" aria-label="Decade">
          <div id="era-ticks" aria-hidden="true">${data.decades.map((d) => `<span>${d[0] % 50 === 0 && d[0] ? d[0] : ""}</span>`).join("")}</div></div></div>
      <div id="era-cards" class="stops"></div></section>`;
  },
  /* Once the page is drawn */
  start() {
    if (!$("#time")) return pause();
    go(at ?? data.decades.findIndex((d) => d[0] === 1970), true);
    $("#era-range").oninput = (e) => { pause(); touched = true; if (+e.target.value !== at) go(+e.target.value); };
    $("#era-play").onclick = () => (timer ? pause() : play());
    $("#era-map").onclick = (e) => { const b = e.target.closest("button"); if (b) { pause(); touched = true; show(b.dataset.era); } };
    $("#era-cards").addEventListener("pointerdown", pause);
    $("#era-cards").onmouseover = (e) => { const k = e.target.closest("[data-era]")?.dataset.era; document.querySelectorAll("#era-map button").forEach((b) => b.classList.toggle("lit", b.dataset.era === k)); };
  },
};
