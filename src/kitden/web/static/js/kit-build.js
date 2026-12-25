// The Kit builder's rows, groups and shelf cards, worked out from the answers of
// /api/library-list and /api/library-map, and what an export answer says about them. No page
// here and no request of its own; quietAsk only times the caller's ask.
//
// Row = { key: string, id: string|null, kind: "plugin"|"skill", name: string, why: string|null,
//   bulk: boolean, own: string, copies: string[] }: `id` null: no plus; `bulk` false: group and
//   all presses skip the row. `own`: the Library's entry, the same whichever copy loads, so `key` is
//   too. `copies`: the inventory ids the row stands for (rowPicks, keepCopies). A plugin's row also
//   has `plugin`, its id ("name@market"; `name` is what the client shows), and `market`, where its
//   marketplace comes from ("github.com/owner/repo"), each null when not known.
// Group = { id: string, label: string, rows: Row[] }: `id` is "plugins", a task id or "other".
// Item = { id: string, kind: "plugin"|"skill", name: string }
// A kept item (kit-share.js shareSession `kept`) goes in as it was shared. It is never this computer's
// copy: it stands beside a row of the same name (`copies`), or in a last group of its own (placeKept).
import { FILES_IN, fileCount, KIT_ITEMS, LEFT_OUT, PUBLIC_SOURCE, shareItems } from "./kit-share.js";
import { KIT_WHY, kitRows, roomWords } from "./kit-draft.js";
import { TASKS } from "./words.js";

export const KEPT = "Kept as shared";
export const KEPT_HERE = "Kept from this Kit";
// What /api/kits/compare says of this computer's copy (`key`), beside a kept item's words.
export const differsWords = (key) => ({ edits: "Local copy differs", yours: "Local copy differs", source: "Different local source" })[key] || "";

// Whether `item` (an id of the session's items) is a kept one.
export const isKept = (item) => Boolean(item) && item.startsWith("kept:");

// `own` is in the key, not the name: two skills of one name must not share a key.
const row = (group, id, kind, name, why, bulk, own) => ({ key: `${group}:${own}`, id, kind, name, why, bulk, own });

// The groups for `client`: its plugins, then its skills under each of their tasks (`tasksOf(entry)`
// gives a skill's task ids), in TASKS order, then Other. A skill not in the client is not a row;
// an empty group is left out.
export function buildGroups(answer, map, client, tasksOf) {
  const items = ((map && map.groups) || []).flatMap((group) => group.items || []);
  const mapped = new Map(items.map((item) => [item.id, item]));
  const copiesOf = (item) => ((item && item.items) || {})[client] || [];
  const plugins = shareItems(map, client).filter((item) => item.kind === "plugin").map(({ id, name }) => {
    const entry = items.find((one) => copiesOf(one)[0] === id);
    return { ...row("plugins", id, "plugin", name, null, true, entry.id), plugin: entry.plugin || null, market: entry.technical?.marketplace || null, copies: copiesOf(entry) };
  });
  const groups = [["plugins", "Plugins"], ...TASKS, ["other", "Other"]].map(([id, label]) => ({ id, label, rows: id === "plugins" ? plugins : [] }));
  const byId = new Map(groups.map((group) => [group.id, group]));
  for (const { entry, id, why, alone } of kitRows(answer, map, client)) {
    if (why === KIT_WHY.missing(client)) continue;
    const tasks = tasksOf(entry);
    const copies = copiesOf(mapped.get(entry.id));
    for (const task of tasks.length ? tasks : ["other"]) {
      const group = byId.get(task);
      if (group) group.rows.push({ ...row(task, id || alone || null, "skill", entry.name, why || null, Boolean(id), entry.id), copies });
    }
  }
  return groups.filter((group) => group.rows.length);
}

// `groups` with, on each row, also the copies its entry stood for in `before` (the groups on screen):
// the answers do not name a copy that another one hides, and a pick may be one. A kept item gets its
// place anew each time (placeKept).
export function keepCopies(groups, before) {
  const had = new Map();
  for (const { own, id, copies } of (before || []).flatMap((group) => group.rows)) {
    had.set(own, [...(had.get(own) || []), ...[id, ...copies].filter((one) => one && !isKept(one))]);
  }
  return groups.map((group) => ({ ...group, rows: group.rows.map((one) => ({ ...one, copies: [...new Set([...one.copies, ...(had.get(one.own) || [])])] })) }));
}

// The ids in `items` that `row` holds: its own, another copy of the same item, or a kept item.
export const rowPicks = ({ id, copies = [] }, items) => items.filter((one) => one === id || copies.includes(one));

// What makes two items the same in a Kit's file (kit_files.py identity): a skill's name, a plugin's
// repository and name, a server's name in the registry. Case does not count.
const identity = ({ kind, name, fields }) => (kind === "plugin" ? `${fields.repo}/${name}` : name).toLowerCase();

// Whether `row` is for the kept item `one`. A plugin's marketplace must be the repository, as in
// itemFields (kits-details.js). A server has no row: no row is of its kind.
function sameItem(row, one) {
  if (row.kind !== one.kind) return false;
  if (row.kind === "skill") return row.name.toLowerCase() === identity(one);
  return Boolean(row.plugin) && row.plugin.toLowerCase().startsWith(`${one.name.toLowerCase()}@`) && row.market?.toLowerCase() === `github.com/${one.fields.repo}`.toLowerCase();
}

// The rows of `groups` for the kept item `one`: exactly one inventory id that can be picked is the same
// item. Else none.
export function localRows(groups, one) {
  const same = groups.flatMap((group) => group.rows).filter((row) => row.id && !row.gone && sameItem(row, one));
  return new Set(same.map((row) => row.id)).size === 1 ? same : [];
}

// `groups` with each item of `kept` (shareSession `kept`) in its place. One with localRows joins `copies` of the rows with that id, while they hold none of
// `picked` (ids). Else it has a row under Kept from this Kit, also while it is out. The key names the
// item, not its number, which changes with each new base.
export function placeKept(groups, kept, picked) {
  const joins = new Map(); // an inventory id -> the kept items beside it
  const apart = [];
  for (const [item, one] of [...kept].sort(([, a], [, b]) => a.row - b.row)) {
    const same = localRows(groups, one);
    if (same.length && !same.some((row) => rowPicks(row, picked).length)) {
      joins.set(same[0].id, [...(joins.get(same[0].id) || []), item]);
    } else apart.push({ key: `kept:${one.kind}:${identity(one)}`, id: item, kind: one.kind, name: one.name, why: null, bulk: false, copies: [] });
  }
  const placed = groups.map((group) => ({ ...group, rows: group.rows.map((row) => (joins.has(row.id) && !row.gone ? { ...row, copies: [...row.copies, ...joins.get(row.id)] } : row)) }));
  return apart.length ? [...placed, { id: "kept", label: KEPT_HERE, rows: apart }] : placed;
}

// The rows a bulk press may take, with `items` (ids) in the Kit: none that holds a kept item.
export const bulkRows = (rows, items) => rows.filter((row) => row.bulk && !rowPicks(row, items).some(isKept));

// The items a bulk press on `rows` takes: each id once, however many rows hold it.
function bulkItems(rows) {
  const items = new Map();
  for (const { id, kind, name, bulk } of rows) if (bulk) items.set(id, { id, kind, name });
  return [...items.values()];
}

// The shelf's cards: one per task group and Other that has something to add, never Plugins. A card
// that holds more than a Kit does has no items: its count only.
export function shelfCards(groups, limit = KIT_ITEMS) {
  return groups.filter((group) => group.id !== "plugins").map(({ id, label, rows }) => {
    const items = bulkItems(rows);
    return { id, label, count: items.length, items: items.length > limit ? [] : items };
  }).filter((card) => card.count);
}

// A press on all of `rows` with `items` (ids) in the Kit: with all of them in it removes them, else
// it adds the rest; past the limit it adds none and says the room left. A row with another copy
// picked is in: its own id is not added. A row with a kept item is left alone.
export function bulkPress(rows, items, limit = KIT_ITEMS) {
  const mine = bulkRows(rows, items);
  const held = new Set(mine.flatMap((row) => rowPicks(row, items)));
  const add = bulkItems(mine.filter((row) => !rowPicks(row, items).length));
  if (!add.length) return { add, remove: [...held], room: null };
  if (items.length + add.length > limit) return { add: [], remove: [], room: roomWords(items.length, limit) };
  return { add, remove: [], room: null };
}

// What a single plus says when the Kit is full, else null.
export const fullWords = (items, limit = KIT_ITEMS) => (items.length >= limit ? roomWords(items.length, limit) : null);

// An answer that speaks for the Kit as it is now.
export const current = (view) => Boolean(view) && ["doc", "none"].includes(view.state) && !view.stale;

const as = (state, words = "", more = {}) => ({ state, words, pick: false, download: false, unknown: false, files: [], ...more });

// What `view` (kit-share.js shareState) says of the pick `id`, with `items` (ids) in the Kit.
export function rowView(id, items, view) {
  if (!items.includes(id)) return as("out");
  if (!current(view)) return as("in");
  const of = (list) => (list || []).find((entry) => entry.item === id);
  const shared = of(view.shared);
  // The server names no reason for a copy whose public source Kitden knows.
  if (shared) return as("ready", shared.label || PUBLIC_SOURCE);
  const packed = of(view.packed);
  if (packed) return as("files", `${FILES_IN} · ${fileCount(packed.files.length)}`, { files: packed.files });
  const left = of(view.excluded);
  if (left) return as("left", `${LEFT_OUT} · ${left.reason}`, { pick: Boolean(left.pick), download: Boolean(left.download), unknown: Boolean(left.unknown) });
  return as("in");
}

// The same for a kept item that is in (a row of shareSession `kept`). It needs no answer: it goes in as
// it is, but not when it may not be sent (`blocked`). `differs`: differsWords.
export function keptView({ files = [], why, blocked }, differs) {
  if (blocked) return as("left", blocked, { files });
  const more = differs || why;
  return as("kept", more ? `${KEPT} · ${more}` : KEPT, { files });
}

// Whether a row (`now`: its rowView) has Choose a public copy… on it. Other reasons that a choice can
// answer have it in Details only.
export const offersCopy = (now) => now.state === "left" && now.unknown && now.pick;

// Whether `view` says that there is no file: a failed read or scan, or an answer that refuses the Kit.
export const noFile = (view) => Boolean(view && (["failed", "none"].includes(view.state) || view.scanFailed));

// The mark between a row's cells: "out" (not picked), "in" (a check), "left" (a warning) or "wait"
// (neither). `was`: the pick's mark before. A pick that was left out, or that is in no file
// (`none`: noFile), has no check again before an answer says that it goes. "kept" is for a kept item
// with a current answer; with none it is "in", as a pick.
export function rowMark(state, none, was) {
  if (state === "out" || state === "left") return state;
  if (none || (state === "in" && (was === "left" || was === "wait"))) return "wait";
  return "in";
}

// Whether the Kit's file is waited for (quietAsk). Not while a run or an uncertain update pauses the
// Kit (kit-saved.js `paused`): the file on screen, if there is one, stays as it is.
export const waits = ({ quiet, saver }) => quiet.waiting && !saver.paused;

// The foot's count line: how many of `items` (ids) the file holds. From a current answer only, and
// only from one that speaks for every item: one that refuses the whole Kit does not.
export function buildLine(view, items) {
  if (!current(view) || !items.length) return "";
  const count = (list) => (list || []).filter((entry) => items.includes(entry.item)).length;
  const kept = view.state === "doc" ? view.kept || [] : [];
  const files = count(view.packed) + count(kept.filter((entry) => entry.files));
  const included = count(view.shared) + count(view.packed) + count(kept);
  if (included + count(view.excluded) !== items.length) return "";
  return `${included} of ${items.length} included${files ? ` · ${files} as files` : ""}`;
}

// One `ask()` after a burst of touches. While held (the setup is being read) none runs; release
// asks once, at once. cancel drops a waiting ask but does not end a hold.
export function quietAsk({ ask, wait = 300, setTimer = setTimeout, clearTimer = clearTimeout }) {
  let timer = null;
  let held = false;
  let waiting = false;
  const stop = () => {
    if (timer !== null) clearTimer(timer);
    timer = null;
  };
  const run = () => {
    stop();
    if (held) return;
    waiting = false;
    ask();
  };
  return {
    touch() {
      stop();
      waiting = true;
      timer = setTimer(run, wait);
    },
    cancel() {
      stop();
      // While held, release still asks: an ask is owed.
      waiting = held;
    },
    hold() {
      held = true;
      waiting = true;
    },
    release() {
      held = false;
      run();
    },
    get waiting() {
      return waiting;
    },
  };
}
