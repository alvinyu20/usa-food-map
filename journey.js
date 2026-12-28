/* Follow a journey: one food's trip, a tap at a time. The words are in data/journeys.txt */
import { checked } from "./cities.js";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const $ = (s) => document.querySelector(s);
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

const at = {};  // the step each journey is on, so that the back arrow returns to it
let now = null, touch = null;

const pic = (s) => `img/${s.pic}.webp`;
function stage(j) {
  const s = j.steps[at[j.id]], next = j.steps[at[j.id] + 1];
  if (next) new Image().src = pic(next);  // so the next photo is already there
  return `<figure class="scene"><img src="${pic(s)}" alt=""${s.focus ? ` style="object-position:${s.focus}"` : ""}><figcaption>${s.when ? `<b>${esc(s.when)}</b>` : ""}Photo: ${esc(s.shows)}</figcaption></figure>
    <div class="told"><h2>${esc(s.title || j.name)}</h2><p>${esc(s.text)}${s.sources.map(checked).join("")}</p></div>`;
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
    return `<section class="journey" aria-label="${esc(j.name)}"><div class="bars" aria-hidden="true">${bars(j)}</div><h1 class="unseen">${esc(j.name)}</h1>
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
