/* Follow a journey: one food's trip, a tap at a time. The words are in data/journeys.txt */
import { checked } from "./cities.js";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const $ = (s) => document.querySelector(s);
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/* Line drawings on a 48 by 48 grid */
const ART = {
  city: "M5 40h38M9 40V24h8v16M17 40V16h10v24M27 40V28h9v12M21 21h2M21 26h2M21 31h2M12 29h2M12 34h2M31 33h2M30 10l12-4-5 9-3-3z",
  tents: "M4 38h40M8 38l11-20 11 20M19 18v-5M19 26l-5 12M19 26l5 12M27 32l6-11 9 17",
  gate: "M4 40h40M10 40V20M38 40V20M4 20h40M7 20c4-1 6-3 7-7h20c1 4 3 6 7 7M16 27h16M16 20v7M32 20v7",
  pot: "M8 22h32v12a6 6 0 0 1-6 6H14a6 6 0 0 1-6-6zM5 22h38M8 28H4M40 28h4M17 16c-2-3 2-4 0-8M24 16c-2-3 2-4 0-8M31 16c-2-3 2-4 0-8",
  wok: "M5 25h33c0 8-7 14-16.500 14S5 33 5 25zM38 26l7-5M14 18c-2-3 2-4 0-8M22 18c-2-3 2-4 0-8M30 18c-2-3 2-4 0-8M16 39h11",
  plane: "M6 26l36-15-12 27-7-9zM23 29l19-18M23 29v9l5-4.500M6 40h8",
  box: "M12 19h24l-3 22H15zM12 19l6-6h12l6 6M16 13c1-9 15-9 16 0M20 27h8M20 32h8",
  shop: "M8 21v19h32V21M5 21l4-11h30l4 11zM5 21c0 5 7.500 5 7.500 0 0 5 7.600 5 7.600 0 0 5 7.700 5 7.700 0 0 5 7.600 5 7.600 0 0 5 7.600 5 7.600 0M20 40V30h8v10",
  home: "M6 23L24 8l18 15M11 19v21h26V19M17 29h14c0 4-3 6.500-7 6.500s-7-2.500-7-6.500z",
  lantern: "M18 18h12l3 18H15zM18 18l2-5h8l2 5M20 13c0-8 8-8 8 0M12 41h24M15 36h18M24 32c-3-2-2-5 0-8 2 3 3 6 0 8z",
  pick: "M10 40L31 19M15 12c10-4 22 4 23 20M27 15l6 6M6 42h36",
  pasty: "M5 32C6 18 14 11 24 11s18 7 19 21c-12 4-26 4-38 0zM9 23l4 2M14 16l3 4M22 11v5M31 13l-2 4M38 20l-4 3M20 25l3 3M27 24l3 3",
  bridge: "M3 34h42M13 40V12M35 40V12M3 27C8 25 11 20 13 14c4 12 18 12 22 0 2 6 5 11 10 13M19 34v-9M24 34v-11M29 34v-9M3 41c3-2 5 2 8 0s5 2 8 0 5 2 8 0 5 2 8 0 5 2 8 0",
  leaf: "M10 40C8 22 18 9 39 8c1 19-10 31-29 32zM7 43l22-24M18 31v-9M18 31h10M24 25v-8M24 25h9",
  factory: "M5 40V22l10 6v-6l10 6v-6l10 6V10h7v30zM12 34h3M20 34h3M28 34h3M38 5c-2-1 1-2-1-3",
  sandwich: "M6 21c0-7 8-10 18-10s18 3 18 10zM6 21h36M5 26c4 3 6-1 10 1s6 1 9-1 6 2 10 0 6 1 9-1M7 32h34v3a4 4 0 0 1-4 4H11a4 4 0 0 1-4-4z",
  salami: "M24 8a16 16 0 1 0 0 32 16 16 0 0 0 0-32zM24 12a12 12 0 1 0 0 24 12 12 0 0 0 0-24zM19 20h.1M27 18h.1M23 25h.1M30 25h.1M18 29h.1M27 31h.1",
  palm: "M22 41c0-10 1-16 5-22M27 19c-2-7-9-9-15-5 6-1 11 1 15 5zM27 19c-6-3-13 0-14 7 4-5 8-7 14-7zM27 19c1-7 8-10 14-6-6 0-11 2-14 6zM27 19c6-2 13 2 13 9-3-5-7-8-13-9zM8 41h32",
};
const at = {};  // the step each journey is on, so that the back arrow returns to it
let now = null, touch = null;

function stage(j) {
  const s = j.steps[at[j.id]];
  return `<div class="scene">${s.art === "photo" ? `<img src="img/dishes/${j.img}.webp" alt="">` : `<svg viewBox="0 0 48 48" aria-hidden="true"><path d="${ART[s.art]}"/></svg>`}</div>
    <div class="told"><span>${esc(s.when)}</span><h2>${esc(s.where)}</h2><p>${esc(s.text)}${s.sources.map(checked).join("")}</p></div>`;
}
const bars = (j) => j.steps.map((_, i) => `<i${i <= at[j.id] ? ' class="on"' : ""}></i>`).join("");
const last = (j) => at[j.id] === j.steps.length - 1;
const keys = (j) => `${at[j.id] ? `<button type="button" data-step="-1">Back</button>` : ""}${last(j) ? `<a class="go" href="#${j.to}">See ${esc(j.visit)}</a>` : `<button class="go" type="button" data-step="1">Next</button>`}`;

function step(by) {
  const to = at[now.id] + by, box = $(".journey"); if (!box || !now.steps[to]) return;
  at[now.id] = to;
  $(".journey .bars").innerHTML = bars(now); $(".journey .stage").innerHTML = stage(now); $(".journey .keys").innerHTML = keys(now);
  $(".journey .then").hidden = !last(now);
  if (!calm()) $(".journey .stage").animate([{ opacity: 0, transform: `translateX(${by * 26}px)` }, { opacity: 1, transform: "none" }], { duration: 260, easing: "cubic-bezier(.2,.7,.2,1)" });
  $(".journey .go").focus({ preventScroll: true });
}

export const journey = {
  /* A journey opened from a card starts at the beginning */
  restart(id) { delete at[id]; },
  html(j, next) {
    now = j; at[j.id] ??= 0;
    return `<section class="journey" aria-label="${esc(j.name)}"><div class="bars" aria-hidden="true">${bars(j)}</div><h1>${esc(j.name)}</h1>
      <div class="stage" aria-live="polite">${stage(j)}</div><div class="keys">${keys(j)}</div>
      <a class="follow then" href="#stories/${next.id}" data-journey="${next.id}"${last(j) ? "" : " hidden"}>Next: ${esc(next.name)}</a></section>`;
  },
  start() {
    const box = $(".journey"); if (!box) return;
    box.onclick = (e) => { const b = e.target.closest("[data-step]"); if (b) step(+b.dataset.step); };
    box.ontouchstart = (e) => { touch = e.touches.length === 1 ? [e.touches[0].clientX, e.touches[0].clientY] : null; };
    box.ontouchend = (e) => { if (!touch) return; const dx = e.changedTouches[0].clientX - touch[0], dy = e.changedTouches[0].clientY - touch[1]; touch = null; if (Math.abs(dx) > 50 && Math.abs(dx) > 2 * Math.abs(dy)) step(dx < 0 ? 1 : -1); };
    box.onkeydown = (e) => { const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (by) { e.preventDefault(); step(by); } };
  },
};
document.addEventListener("click", (e) => { const a = e.target.closest("[data-journey]"); if (a) journey.restart(a.dataset.journey); });
