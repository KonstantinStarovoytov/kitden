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
// each change of the picks, once per change.
import { button, el, icon, plural } from "./dom.js";
import { KIT_ITEMS, kitReview, shareSession } from "./kit-share.js";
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
  const session = shareSession({ show: (view) => {
    if (view.state !== "pick") return reviewing && reviewing.show(view);
    endReview();
    heard();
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

// A row's quiet folder-plus, a tick once picked; it adds or removes only its own id. `waits`: the
// List or the map is not current, so an add does nothing (a removal still works).
export function rowButton(name, picked, waits, press) {
  const node = button("", press, picked ? "btn ghost small kit-pick on" : "btn ghost small kit-pick");
  node.append(icon(picked ? "check" : "folder-plus", 14));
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
  toggle.append(icon("folder", 14), el("span", null, `Kit · ${picks.length}`), icon("chevron-down", 12));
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
