// Picking several things at once, the same way on every list: Cmd (Mac) or Ctrl and a press picks
// one more, Shift a run, and a drag across them picks what it covers. This module knows only keys
// and nodes; a page says what a key is and what a pick does.
import { el } from "./dom.js";
import { DRAG_START, swallowClick } from "./map-drag.js";

// The keys picked after a press on `key` (`keys`: every key, in order): with `add` (Cmd or Ctrl)
// one more, or one less when it was picked; with `range` (Shift) every key from `anchor` (the last
// one picked, else the first) to `key`, on top of what is picked; else none.
export function pickKeys(picked, keys, key, { add = false, range = false, anchor = null } = {}) {
  if (range) {
    const from = keys.indexOf(anchor ?? keys[0]);
    const to = keys.indexOf(key);
    const run = keys.slice(Math.min(from, to), Math.max(from, to) + 1);
    return { picked: new Set([...picked, ...run]), anchor: anchor ?? keys[0] };
  }
  if (add) {
    const next = new Set(picked);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    return { picked: next, anchor: key };
  }
  return { picked: new Set(), anchor: null };
}

// A drag across `area` (not from inside `skip`) draws a band once the pointer moves 5 px, and
// on each move hands `onHits` the keys whose node (`nodes()`) the band crosses, and `base`: what
// was picked (`current()`) when Cmd or Ctrl is held, else nothing. The click that ends a drag is
// eaten, so it picks nothing more.
export function dragPick(area, { nodes, skip, current, onHits }) {
  area.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || event.target.closest?.(skip)) return;
    const start = { x: event.clientX, y: event.clientY };
    const base = event.metaKey || event.ctrlKey ? new Set(current()) : new Set();
    let box = null;
    const move = (moved) => {
      const [x0, x1] = [Math.min(start.x, moved.clientX), Math.max(start.x, moved.clientX)];
      const [y0, y1] = [Math.min(start.y, moved.clientY), Math.max(start.y, moved.clientY)];
      if (!box && Math.hypot(x1 - x0, y1 - y0) < DRAG_START) return;
      if (!box) {
        box = el("div", "sw-marquee");
        area.append(box);
        area.classList.add("picking");
      }
      const frame = area.getBoundingClientRect();
      Object.assign(box.style, { left: `${x0 - frame.left}px`, top: `${y0 - frame.top + area.scrollTop}px`, width: `${x1 - x0}px`, height: `${y1 - y0}px` });
      const hits = new Set();
      for (const [key, node] of nodes()) {
        const r = node.getBoundingClientRect();
        if (r.bottom >= y0 && r.top <= y1 && r.right >= x0 && r.left <= x1) hits.add(key);
      }
      onHits(hits, base);
    };
    const end = () => {
      removeEventListener("pointermove", move);
      removeEventListener("pointerup", end);
      removeEventListener("pointercancel", end);
      if (!box) return;
      box.remove();
      area.classList.remove("picking");
      swallowClick();
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", end);
    addEventListener("pointercancel", end);
  });
}
