// Two clients compared on the Library map: which client presses make a pair, what the server says
// the two do not have the same, the map's tree for the pair, its words and its counts. Pure:
// library-map.js asks the server and draws. What differs is the server's rule alone
// (views/library.py `differs`): the page never decides that two cells differ. keepTree keeps the
// map's tree for one task the same way.
import { STATE_WORDS } from "./words.js";

const CLIENT = "client:";
const ITEM = "item:";

// A client's id from its block id.
const clientOf = (blockId) => blockId.slice(CLIENT.length);
// A client's block id; a link's key from a client ("client:a>item:b") is not one.
export const isClient = (id) => Boolean(id) && id.startsWith(CLIENT) && !id.includes(">");

// What a press on a client does to the pair and the selection. One of the pair lets go and the
// other stays selected alone; a third takes the place of the one picked first; a second client
// pressed while one is selected makes a pair. Else it is the map's own select and let go. A
// client `pairs` says no to (not installed, not read) is selected alone and never joins a pair.
export function nextPair(pair, selected, pressed, pairs = () => true) {
  if (!pairs(pressed)) return { pair: null, selected: selected === pressed ? null : pressed };
  if (pair) {
    if (pair.includes(pressed)) return { pair: null, selected: pair.find((id) => id !== pressed) };
    return { pair: [pair[1], pressed], selected: null };
  }
  if (selected === pressed) return { pair: null, selected: null };
  if (isClient(selected) && pairs(selected)) return { pair: [selected, pressed], selected: null };
  return { pair: null, selected: pressed };
}

// A cell state's class, as the server's (views/library.py CELL_CLASS): has it, off, lacks it;
// null for one the server always keeps on its own (not known, needs review).
const CLASSES = { on: "has", gw: "has", done: "has", off: "off", none: "lacks", via: "lacks" };
const classOf = (state) => (state === undefined ? "lacks" : CLASSES[state] || null);

// The items of a `/api/library-list?show=diff` answer for the pair, by item id: their cells, and
// `inside` for a plugin with parts whose own cells are the same for the two (so it is there for
// a part). A plugin one of whose two cells is kept from the last good read is not marked: the
// server keeps an item for that alone. A cell of a client outside the pair says nothing. `mirror`:
// the add that fills the gap; `held`: why the project picked cannot take it.
export function differing(answer, pair) {
  const [first, second] = pair.map(clientOf);
  const diff = new Map();
  for (const group of answer.groups) {
    for (const entry of group.items) {
      const state = (client) => (entry.cells[client] || {}).state;
      const stale = [first, second].some((client) => (entry.cells[client] || {}).stale_at);
      const same = classOf(state(first)) !== null && classOf(state(first)) === classOf(state(second));
      const inside = (entry.parts || []).length > 0 && !stale && same;
      diff.set(entry.id, { cells: entry.cells, inside, mirror: entry.mirror, held: entry.mirror_held });
    }
  }
  return diff;
}

const WORDS = { off: "Off in", unk: "Not known in" };

// The words an item needs beside its lines, or null when a line says it all: the first client of
// the pair that is off, not known or needs review, else "Differs inside" for a part. The card's own
// `review` ({ client: reason }) says who needs one, before the client's cell: the pair's reply can be
// older than the map.
export function pairWords(entry, pair, names, review = {}) {
  for (const blockId of pair) {
    const client = clientOf(blockId);
    const words = client in review ? `${STATE_WORDS.review} in` : WORDS[(entry.cells[client] || {}).state];
    if (words) return `${words} ${names[client]}`;
  }
  return entry.inside ? "Differs inside" : null;
}

// The items a map keeps: those whose item id `ids` has (a Set, or the pair's Map), and those a
// change in the tray waits for (an add, a switch or a rule, or a removal that draws its link
// leaving).
function keptItems(model, ids) {
  const leaving = new Set(model.links.filter((l) => l.leaving).map((l) => l.to));
  return model.blocks.filter((b) => b.id.startsWith(ITEM) && (ids.has(b.item && b.item.id) || b.rows || b.wait || leaving.has(b.id)));
}

// The tree with every client, the kept items, what they hold and the groups they are in, and
// only the links whose two ends stay and that `linkOk` takes. It returns `{ blocks, links, kept }`:
// `kept` is the kept items' block ids.
function keptTree(model, ids, linkOk = () => true) {
  const byId = new Map(model.blocks.map((b) => [b.id, b]));
  const kept = new Set(keptItems(model, ids).map((b) => b.id));
  const reachesKept = (block) => {
    for (let b = block; b; b = byId.get(b.parent)) if (kept.has(b.id)) return true;
    return false;
  };
  const shown = new Set(model.blocks.filter((b) => b.id.startsWith(CLIENT) || reachesKept(b)).map((b) => b.id));
  // A kept item's groups stay too.
  for (const id of kept) for (let b = byId.get(byId.get(id).parent); b; b = byId.get(b.parent)) shown.add(b.id);
  const blocks = model.blocks.filter((b) => shown.has(b.id));
  const links = model.links.filter((l) => linkOk(l) && shown.has(l.from) && shown.has(l.to));
  return { blocks, links, kept };
}

// The map's tree for one task: every client and its links, and only the items whose item id
// `ids` has or that a change waits for, as keptTree keeps them. No block is changed, nor `model`.
export function keepTree(model, ids) {
  const { blocks, links } = keptTree(model, ids);
  return { ...model, blocks, links };
}

// The map's tree for the pair: every client; the kept items, their groups and what they hold;
// only the pair's lines. A kept item with words says them as its meta, and a row with words is
// drawn as a card; one a change waits for keeps its own ("Preview · Codex"). The words name the
// clients as their blocks do. `model` is never changed.
export function compareTree(model, pair, diff) {
  const names = Object.fromEntries(pair.map((id) => [clientOf(id), model.blocks.find((b) => b.id === id).name]));
  const pairLink = (l) => !l.from.startsWith(CLIENT) || pair.includes(l.from);
  const { blocks: shown, links, kept } = keptTree(model, diff, pairLink);
  const blocks = shown.map((b) => {
    const entry = kept.has(b.id) && b.item && diff.get(b.item.id);
    const words = entry && pairWords(entry, pair, names, b.item.review);
    if (!words || b.rows || b.wait) return b;
    const card = { ...b, meta: words };
    if ("label" in card) {
      delete card.label;
      delete card.h;
    }
    return card;
  });
  return { ...model, blocks, links };
}

// How many of the items the map keeps for the pair are on only in the first client, only in the
// second, and the rest (off, not known or needs review in one, or different inside). An item
// kept only for a change in the tray is not counted.
export function pairCounts(model, pair, diff) {
  const [first, second] = pair.map(clientOf);
  const has = (state) => classOf(state) === "has";
  const absent = (state) => classOf(state) === "lacks";
  const counts = { first: 0, second: 0, other: 0 };
  for (const block of keptItems(model, diff)) {
    const entry = diff.get(block.item && block.item.id);
    if (!entry) continue;
    const a = (entry.cells[first] || {}).state;
    const b = (entry.cells[second] || {}).state;
    if (has(a) && absent(b)) counts.first += 1;
    else if (has(b) && absent(a)) counts.second += 1;
    else counts.other += 1;
  }
  return counts;
}
