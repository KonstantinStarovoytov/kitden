// The Kit draft (Library → List → Installed): skills picked from the filtered List for one project
// and one client, to share as a Kit. One draft, in this tab's memory only: not in the address, in
// storage or in a log; a reload ends it. A pick asks the server nothing, queues no install and
// calls no Apply. Its picks are a Share setup… session's (kit-share.js shareSession), and Review
// kit shows the same review as that panel (kitReview): one export request per press.
//
// What the List asks it: `kitRows` (each skill row the task keeps, with the copy it would add or
// why none), `kitAction` (the bulk action's words and what it adds), `draftOf` / `holdDraft` /
// `dropDraft` (the draft for a place), `kitBlocked` (whether its picks may be sent now),
// `reviewDraft` (Review Kit) and the nodes below. What it tells the List: `onDraft(fn)` runs after
// each change of the picks, once per change, with the picks before and after.
import { button, el, icon, plural } from "./dom.js";
import { KIT_ITEMS, kitReview, shareSession } from "./kit-share.js";
import { animateTo, CALM, D, reducedMotion } from "./motion.js";
import { closePanel, header, openPanel, projectLabel } from "./panel.js";
import { CLIENT_NAMES } from "./parts.js";
import { STATE_WORDS } from "./words.js";

export const KIT_WORDS = {
  choose: "Choose project and client…",
  chooseTitle: "Choose project and client",
  allAdded: "All added",
  none: "No skills to add",
  clear: "Clear Kit",
  switch: "Clear this Kit and switch?",
  clearSwitch: "Clear and switch",
  cancel: "Cancel",
  resume: "Resume Kit",
  gone: STATE_WORDS.missing,
  lost: "Its project or client is not here any more.",
  from: (where) => `From ${where}`,
  review: "Review Kit",
  edit: "Edit Kit",
};
// Why a skill row cannot go in. The server says it for a copy it knows (library_map.py KIT_WHY);
// these are what only the List knows.
export const KIT_WHY = {
  missing: (client) => `Not in ${CLIENT_NAMES[client] || client}`,
  same: "Another source has a skill with this name",
  other: "Another skill with this name loads here",
  unresolved: "Kitden cannot tell which copy loads here",
};

// The one draft: its place and its session. `heard` runs after a change of its picks.
let draft = null;
let heard = () => {};
export const onDraft = (fn) => { heard = fn; };
// The review shown now (Review Kit), or null. Its lifetime is the panel's, not the draft's:
// leaving the review keeps the picks, and a change of the picks closes the review asked before it.
let reviewing = null;
const reviewShown = () => Boolean(reviewing && reviewing.body.isConnected);
const endReview = () => { if (reviewShown()) closePanel({ focus: false }); };
export const closeReview = endReview;

export const draftOf = () => draft;
export const draftPicks = () => (draft ? draft.session.picked.map((id) => draft.session.items.find((item) => item.id === id) || { id, kind: "skill", name: id }) : []);
export const hasPicks = () => draftPicks().length > 0;

// The draft for this place: the same one when the place is the same, else a new empty one. The
// ids of another place never come along.
export function holdDraft(project, client) {
  if (draft && draft.project === project && draft.client === client) return draft;
  let shown = [];
  const session = shareSession({ show: (view) => {
    if (view.state !== "pick") return reviewing && reviewing.show(view);
    endReview();
    const was = shown;
    shown = view.picked;
    heard(was, shown);
  } });
  session.hold({ project, client });
  draft = { project, client, session };
  return draft;
}

export function dropDraft() {
  endReview();
  if (draft) draft.session.drop();
  draft = null;
}

// Why the draft's picks cannot be sent for review now, or null when they can. `here` is the page
// now: the known projects, the project shown, the clients a Kit can be for (shown and read), the
// hidden ones, whether Clear this Kit and switch? waits, and whether the map on screen is current.
// "ask": the question waits; "lost": its project is not known, or its client is neither shown nor
// hidden; "project" or "hidden": the page shows another project or hides its client (the List
// asks first); "reading": a read of the setup runs, so the ids on screen may be old.
export function kitBlocked(kit, { projects, project, clients, hidden, asking, current }) {
  if (asking) return "ask";
  if (!kit || !projects.some((p) => p.id === kit.project)) return "lost";
  if (kit.project !== project) return "project";
  if (!clients.includes(kit.client)) return hidden.includes(kit.client) ? "hidden" : "lost";
  return current ? null : "reading";
}

// Review Kit: the panel shows the review of the picks and asks /api/kits/export once. Edit Kit
// closes it; the List under it, with its search, task, scroll and focus, was not drawn again.
// `free` says whether the picks may be sent now: an ask while the draft is blocked, or has no
// picks left, closes the review instead; while its place is read (`waits`), the ask waits.
// `lost` runs on a 409 or 404, so the page reads its place again.
export function reviewDraft({ free = () => true, waits = () => false, lost = () => {} } = {}) {
  if (!hasPicks() || reviewShown()) return;
  const { project, client, session } = draft;
  const head = header("Library", KIT_WORDS.review, `${projectLabel(project)} · ${CLIENT_NAMES[client] || client}`);
  const ask = () => (free() && hasPicks() ? session.ask() : endReview());
  const gone = () => { reviewing = null; session.forget(); };
  reviewing = kitReview({ session, head, back: [KIT_WORDS.edit, () => closePanel()], gone, ask, remake: KIT_WORDS.review, lost, waits });
  openPanel([head, reviewing.body]);
  reviewing.listen();
  ask();
}

// Each skill row the List keeps (`answer`: the filtered answer), once, in list order, folded groups
// too, joined with the map's entry of the same row key: { entry, id } with the exact inventory id
// for `client`, or { entry, why }. A skill another source has by name too is left out of the bulk
// action; `alone` is its copy when it is known, which Details may add on its own.
export function kitRows(answer, map, client) {
  const mapped = new Map(((map && map.groups) || []).flatMap((group) => group.items || []).map((item) => [item.id, item]));
  const seen = new Set();
  const rows = [];
  for (const group of (answer && answer.groups) || []) {
    for (const entry of group.items) {
      if (entry.kind !== "skill" || seen.has(entry.id)) continue;
      seen.add(entry.id);
      rows.push({ entry, ...kitCopy(entry, mapped.get(entry.id), client) });
    }
  }
  return rows;
}

export function kitCopy(entry, mapped, client) {
  const cell = (entry.cells || {})[client];
  const copies = mapped && mapped.kit;
  const kit = copies ? copies[client] : null;
  if (!cell || cell.state === "none" || (copies && !kit)) return { why: KIT_WHY.missing(client) };
  if (!kit) return { why: KIT_WHY.unresolved };
  if (kit.why) return { why: kit.why };
  if (cell.state !== "on") return { why: cell.state === "review" ? KIT_WHY.other : KIT_WHY.unresolved };
  if (entry.same_name) return { why: KIT_WHY.same, alone: kit.id };
  return { id: kit.id };
}

// The bulk action for `rows` with `picked` (ids) in the draft: its words, the items it adds (none
// past the limit: no part is added) and, past it, the room left; and the rows it skips.
export function kitAction(rows, picked, limit = KIT_ITEMS) {
  const items = [];
  for (const row of rows) if (row.id && !items.some((item) => item.id === row.id)) items.push({ id: row.id, kind: "skill", name: row.entry.name });
  const have = new Set(picked);
  const fresh = items.filter((item) => !have.has(item.id));
  // A same-name skill picked on its own in Details is in, not skipped.
  const skipped = rows.filter((row) => !row.id && !(row.alone && have.has(row.alone)));
  if (!fresh.length) return { label: items.length ? KIT_WORDS.allAdded : KIT_WORDS.none, add: [], room: have.size >= limit ? roomWords(have.size, limit) : null, skipped };
  const label = fresh.length < items.length ? `Add ${fresh.length} more` : `Add ${fresh.length} to Kit`;
  const over = have.size + fresh.length > limit;
  return { label, add: over ? [] : fresh, room: over ? roomWords(have.size, limit) : null, skipped };
}

export const roomWords = (count, limit = KIT_ITEMS) => (count < limit ? `${count} selected. Choose up to ${limit - count} more.` : `${count} selected, the most a Kit holds.`);

// The words said once after a bulk add.
export const addedWords = (count) => `${plural(count, "skill", "skills")} added to the Kit`;

// A row's quiet plus over two layers, a tick once picked (both drawn, one shown, so an add can
// turn one into the other); it adds or removes only its own id. `waits`: the List or the map is
// not current, so an add does nothing (a removal still works).
export function rowButton(name, picked, waits, press) {
  const node = button("", press, picked ? "btn ghost small kit-pick on" : "btn ghost small kit-pick");
  node.append(icon("stack-add", 14, "ic kit-glyph-add"), icon("check", 14, "ic kit-glyph-on"));
  node.setAttribute("aria-label", picked ? `Remove ${name} from Kit` : `Add ${name} to Kit`);
  node.setAttribute("aria-pressed", String(picked));
  if (waits && !picked) node.setAttribute("aria-disabled", "true");
  return node;
}

// The place on the Kit line. Near the limit the room left stands first, in the place's spot, so its
// start shows in a narrow window; the title holds both in full.
function placeText(where, room) {
  if (!room) return el("span", "muted kit-place", where);
  const node = el("span", "muted kit-place");
  node.append(el("span", "kit-room", room), el("span", null, where));
  node.title = `${room} ${where}`;
  return node;
}

// The words for the picks that no longer let go in (`gone`, in pick order): the first with why, and
// how many more. Null when there is none.
export function outWords(picks, gone) {
  const first = picks.find((pick) => gone.has(pick.id));
  if (!first) return null;
  return `${first.name} · ${gone.get(first.id)}${gone.size > 1 ? ` and ${gone.size - 1} more` : ""}`;
}

// The Kit line above the rows: Kit · N opens a list of every pick (those the task hides too), each
// with its remove, and Clear Kit; the place shows beside it, with `room` (the room left) after it,
// and `review` (Review Kit) at the end, when given. `gone`: the picks that no longer let go in,
// with why; the first is named where Review Kit would stand. `lost`: its place is not here any
// more, said on the line with Clear Kit beside it.
export function kitLine({ picks, where, room = null, open, gone, lost = false, review = null, onOpen, onRemove, onClear }) {
  const line = el("div", "kit-line");
  line.setAttribute("role", "group");
  line.setAttribute("aria-label", "Kit");
  const toggle = button("", onOpen, "btn small toggle kit-open");
  // A stack of three layers: those above the count are dim. The number rolls (kitMotion).
  const stack = icon("layers", 14, "ic kit-stack");
  stack.dataset.n = String(Math.min(picks.length, 3));
  const count = el("span", null, "Kit · ");
  const roll = el("span", "kit-roll");
  roll.append(el("span", null, String(picks.length)));
  count.append(roll);
  toggle.append(stack, count, icon("chevron-down", 12));
  toggle.setAttribute("aria-expanded", String(open));
  toggle.dataset.focus = "kit:line";
  line.append(toggle, placeText(where, room));
  const clear = button(KIT_WORDS.clear, onClear, "btn ghost small");
  clear.dataset.focus = "kit:clear";
  if (lost) line.append(el("span", "muted", KIT_WORDS.lost), clear);
  if (review) line.append(review);
  const out = lost ? null : outWords(picks, gone);
  if (out) {
    const node = el("span", "kit-out", out);
    node.title = out;
    line.append(node);
  }
  // Escape anywhere on the line, Kit · N included, closes the open list.
  line.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !open) return;
    event.preventDefault();
    onOpen();
  });
  if (!open) return line;
  const list = el("div", "kit-picks");
  const items = el("ul", "kit-chips");
  items.setAttribute("aria-label", "Kit skills");
  for (const pick of picks) {
    const chip = el("li", gone.has(pick.id) ? "kit-chip gone" : "kit-chip");
    chip.append(el("span", "kit-name", pick.name));
    if (gone.has(pick.id)) chip.append(el("span", "muted", gone.get(pick.id)));
    const remove = button("", () => onRemove(pick.id), "btn ghost small kit-x");
    remove.append(icon("x", 12));
    remove.setAttribute("aria-label", `Remove ${pick.name} from Kit`);
    remove.dataset.focus = `kit:remove:${pick.id}`;
    chip.append(remove);
    items.append(chip);
  }
  list.append(items);
  if (!lost) list.append(clear);
  line.append(list);
  return line;
}

// The Kit line with a task on and no pick yet: only where the picks come from (and the room left,
// when the task holds more than a Kit). It holds the line's room, so no row moves on the first
// pick or the last removal.
export function placeLine(where, room = null) {
  const line = el("div", "kit-line");
  line.setAttribute("role", "group");
  line.setAttribute("aria-label", "Kit");
  line.append(placeText(KIT_WORDS.from(where), room));
  return line;
}

// The Kit's one motion (docs/design.md, Kit add): an add drops a sheet onto the stack beside
// Kit · N. Every time is a base time written in kitMotion, divided by KIT_PACE: the owner chose
// a third of the base speed. Tune the pace here only.
export const KIT_PACE = 0.33;
export const kitMs = (ms) => ms / KIT_PACE;

// Whether the stack drops a sheet for a change of the picks from `was` to `now` (ids): only when
// some came in (a row's button, by pointer or keys, the bulk action, Add to Kit in Details), and
// never under reduced motion (`still`). A removal, Clear Kit, a redraw or a refused add drop none.
export const stackDrops = (was, now, still) => !still && now.some((id) => !was.includes(id));

const FROM = KIT_WORDS.from("");
const kitMain = () => (typeof document.querySelector === "function" ? document.querySelector("#main") : null);

// Where the place's own words start on the Kit line now ("atlas · Codex", after "From "), or null.
export function placeStart() {
  const place = kitMain() && kitMain().querySelector(".kit-line .kit-place");
  const text = place && (place.lastElementChild || place).firstChild;
  if (!text || text.nodeType !== 3 || !document.createRange) return null;
  const at = text.data.startsWith(FROM) ? FROM.length : 0;
  if (at >= text.data.length) return null;
  const range = document.createRange();
  range.setStart(text, at);
  range.setEnd(text, at + 1);
  return range.getBoundingClientRect().left;
}

// The cue on the page just drawn for a change of the picks from `was` to `now`; `before` is where
// the place's words started before the draw (placeStart). The state is already there: this only
// shows it, with transforms, opacity, clip-path, colour and the tick's stroke, never layout.
export function kitMotion(was, now, before) {
  const main = kitMain();
  if (reducedMotion.matches || !main || !main.querySelector) return;
  const chip = main.querySelector('[data-focus="kit:line"]');
  const play = (node, frames, { dur, delay = 0, ease = CALM, fill = "backwards" }) => animateTo(node, frames, { dur: kitMs(dur), delay: kitMs(delay), ease, fill });
  // The first pick and the last removal: the place's words move to where they stand now, and on the
  // first pick the chip unrolls from its left edge on the same time and curve, so the two never meet.
  if (!was.length !== !now.length) {
    const after = placeStart();
    const place = main.querySelector(".kit-line .kit-place");
    if (before !== null && after !== null && before !== after) play(place, [{ transform: `translateX(${before - after}px)` }, { transform: "none" }], { dur: 280 });
    if (chip && now.length) {
      play(chip, [{ clipPath: "inset(0 100% 0 0 round 7px)" }, { clipPath: "inset(0 0% 0 0 round 7px)" }], { dur: 280 });
      play(main.querySelector('[data-focus="kit:review"]'), [{ opacity: 0 }, { opacity: 1 }], { dur: 220 });
    }
  }
  if (!chip) return;
  const spring = getComputedStyle(document.documentElement).getPropertyValue("--spring").trim() || CALM;
  const layers = [...chip.querySelector(".kit-stack").children];
  // The number rolls: the old one leaves up, the new one comes from below (down on a removal).
  if (was.length && was.length !== now.length) {
    const roll = chip.querySelector(".kit-roll");
    const old = el("span", null, String(was.length));
    old.setAttribute("aria-hidden", "true");
    roll.prepend(old);
    const up = now.length > was.length ? 1 : -1;
    play(old, [{ transform: "none", opacity: 1 }, { transform: `translateY(${-70 * up}%)`, opacity: 0 }], { dur: 200, fill: "forwards" });
    play(roll.lastElementChild, [{ transform: `translateY(${70 * up}%)`, opacity: 0 }, { transform: "none", opacity: 1 }], { dur: 260 });
    // Removed by time: a hidden tab may never end an animation.
    setTimeout(() => old.remove(), D(kitMs(200)));
  }
  // A layer that lights up or dims with the count.
  [1, 2].forEach((at) => {
    const lit = (count) => count > at;
    if (was.length && lit(was.length) !== lit(now.length)) play(layers[at], [{ opacity: lit(was.length) ? 1 : 0.3 }, { opacity: lit(now.length) ? 1 : 0.3 }], { dur: 180, ease: "ease" });
  });
  if (!stackDrops(was, now, reducedMotion.matches)) return;
  // The top sheet drops on from above, tilted, and settles; the two under it give and come back.
  play(layers[0], [{ transform: "translateY(-8px) rotate(-9deg)", opacity: 0 }, { opacity: 1, offset: 0.35 }, { transform: "none", opacity: 1 }], { dur: 320, ease: spring });
  for (const layer of layers.slice(1)) play(layer, [{ transform: "none" }, { transform: "translateY(1.6px)" }, { transform: "none" }], { dur: 260, delay: 110 });
  // The chip swells a little, its border warm, and cools. It swells from its right edge, so it never
  // comes nearer the place's words.
  const swell = (scale) => ({ transform: scale, transformOrigin: "100% 50%" });
  play(chip, [swell("none"), { ...swell("scale(1.03)"), offset: 0.3 }, swell("none")], { dur: 320, ease: "ease-out" });
  const route = getComputedStyle(document.documentElement).getPropertyValue("--route").trim();
  if (route) play(chip, [{ borderColor: route }, {}], { dur: 520, ease: "ease-out" });
  // In each added row the add glyph shrinks away and the tick draws itself, 40 ms apart, six steps at most.
  const added = new Set(now.filter((id) => !was.includes(id)));
  [...main.querySelectorAll(".kit-pick.on")].filter((pick) => added.has(pick.dataset.kit)).forEach((pick, index) => {
    const step = Math.min(index, 5) * 40;
    const tick = pick.querySelector(".kit-glyph-on");
    const path = tick.querySelector("path");
    const length = path.getTotalLength ? path.getTotalLength() : 24;
    play(pick, [{ backgroundColor: "transparent" }, {}], { dur: 200, delay: step });
    play(pick.querySelector(".kit-glyph-add"), [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.5)" }], { dur: 120, delay: step });
    play(tick, [{ opacity: 0, transform: "scale(.7)" }, { opacity: 1, transform: "none" }], { dur: 300, delay: step + 40, ease: spring });
    play(path, [{ strokeDasharray: `${length} ${length}`, strokeDashoffset: -length }, { strokeDasharray: `${length} ${length}`, strokeDashoffset: 0 }], { dur: 260, delay: step + 60 });
  });
}

// The question before a change that would drop the picks: Clear and switch, or Cancel.
export function switchLine(yes, no) {
  const line = el("div", "kit-line kit-ask");
  line.setAttribute("role", "group");
  line.setAttribute("aria-label", "Kit");
  const clear = button(KIT_WORDS.clearSwitch, yes, "btn small");
  clear.dataset.focus = "kit:switch";
  const cancel = button(KIT_WORDS.cancel, no, "btn ghost small");
  cancel.dataset.focus = "kit:cancel";
  line.append(el("strong", null, KIT_WORDS.switch), clear, cancel);
  return line;
}

// The skipped rows, in a short summary that opens: each name and why.
export function skippedNote(skipped) {
  const box = el("details", "kit-skipped");
  box.append(el("summary", null, `${skipped.length} skipped`));
  const list = el("ul");
  for (const row of skipped) list.append(el("li", null, `${row.entry.name} · ${row.why}`));
  box.append(list);
  return box;
}
