// The Kit builder's rows, groups and shelf cards, worked out from the answers of
// /api/library-list and /api/library-map. No page here, and nothing is asked or kept.
//
// Row = { key: string, id: string|null, kind: "plugin"|"skill", name: string, why: string|null,
//   bulk: boolean }: `id` null: no plus; `bulk` false: group and all presses skip the row.
// Group = { id: string, label: string, rows: Row[] }: `id` is "plugins", a task id or "other".
// Item = { id: string, kind: "plugin"|"skill", name: string }
// kit-share.js is imported first: the page's modules import each other in a circle, which loads
// from there and fails when it is entered at kit-draft.js.
import { KIT_ITEMS, shareItems } from "./kit-share.js";
import { KIT_WHY, kitRows, roomWords } from "./kit-draft.js";
import { TASKS } from "./words.js";

// `own` keys a row with no id: two skills of one name must not share a key.
const row = (group, id, kind, name, why, bulk, own) => ({ key: `${group}:${id || own}`, id, kind, name, why, bulk });

// The groups for `client`: its plugins, then its skills under each of their tasks (`tasksOf(entry)`
// gives a skill's task ids), in TASKS order, then Other. A skill not in the client is not a row;
// an empty group is left out.
export function buildGroups(answer, map, client, tasksOf) {
  const plugins = shareItems(map, client).filter((item) => item.kind === "plugin")
    .map((item) => row("plugins", item.id, "plugin", item.name, null, true));
  const groups = [["plugins", "Plugins"], ...TASKS, ["other", "Other"]].map(([id, label]) => ({ id, label, rows: id === "plugins" ? plugins : [] }));
  const byId = new Map(groups.map((group) => [group.id, group]));
  for (const { entry, id, why, alone } of kitRows(answer, map, client)) {
    if (why === KIT_WHY.missing(client)) continue;
    const tasks = tasksOf(entry);
    for (const task of tasks.length ? tasks : ["other"]) {
      const group = byId.get(task);
      if (group) group.rows.push(row(task, id || alone || null, "skill", entry.name, why || null, Boolean(id), entry.id));
    }
  }
  return groups.filter((group) => group.rows.length);
}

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

// A press on all of `rows` with `picked` (ids) in the Kit: with all of them picked it removes
// them, else it adds the rest; past the limit it adds none and says the room left.
export function bulkPress(rows, picked, limit = KIT_ITEMS) {
  const items = bulkItems(rows);
  const have = new Set(picked);
  const add = items.filter((item) => !have.has(item.id));
  if (!add.length) return { add, remove: items.map((item) => item.id), room: null };
  if (picked.length + add.length > limit) return { add: [], remove: [], room: roomWords(picked.length, limit) };
  return { add, remove: [], room: null };
}

// What a single plus says when the Kit is full, else null.
export const fullWords = (picked, limit = KIT_ITEMS) => (picked.length >= limit ? roomWords(picked.length, limit) : null);
