// The stack that counts a Kit's items at the head of the Kit's column (kits-builder.js): the
// layers icon and the number. An add drops the top layer on, with the time and curve of the
// Library's Kit line (kit-draft.js kitMotion).
// kit-share.js is imported first: see kit-build.js.
import "./kit-share.js";
import { el, icon } from "./dom.js";
import { kitMs } from "./kit-draft.js";
import { animateTo, CALM } from "./motion.js";

export function stackMark(count) {
  const mark = el("span", "kit-mark");
  mark.append(icon("layers", 16, "ic kit-stack"), el("span", null, String(count)));
  return mark;
}

// The count goes from `was` to `now` at once. An add while a layer still drops lets it land; a
// removal ends the drop. Nothing moves under reduced motion (animateTo).
export function stackCue(mark, was, now) {
  if (was === now) return;
  mark.lastElementChild.textContent = String(now);
  const top = mark.firstElementChild.children[0];
  const drops = top.getAnimations ? top.getAnimations() : [];
  if (now < was) {
    for (const drop of drops) drop.cancel();
    return;
  }
  if (drops.length) return;
  const spring = getComputedStyle(document.documentElement).getPropertyValue("--spring").trim() || CALM;
  animateTo(top, [{ transform: "translateY(-8px) rotate(-9deg)", opacity: 0 }, { opacity: 1, offset: 0.35 }, { transform: "none", opacity: 1 }], { dur: kitMs(320), ease: spring });
}
