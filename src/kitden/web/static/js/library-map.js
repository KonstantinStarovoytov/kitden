// The Library's map (library-notes §2): the clients, the plugins and skills they load by where they
// come from, and what an open plugin holds. It is drawn from /api/library-map
// (views/library_map.py) with the map every map page shares (map.js, map-view.js). Nothing here
// writes: a press only selects, unfolds and lights a path; Details (library-details.js) hear it. A
// plugin or a skill drags onto a client (map-drag.js), which only adds a row to the tray.
import { offLine } from "./clients-choice.js";
import { $, button, cutName, el, icon, joinWords, pageWaits, plural, reportError } from "./dom.js";
import { findIn, focusAfter, foldable, foldStep, groupsWith, layoutTree, linkKey, litFor, litFrom, newCards, pagesNow, pagesWith } from "./map.js";
import { aimClient, aimWords, covered, dropOnClient, flyGhost, follow, liftGhost, mapArea, moveGhost, pointOf, startDrag } from "./map-drag.js";
import { bringInSight, drawChip, floatingNow, revealMatch, scrolls } from "./map-page.js";
import { compareTree, differing, keepTree, nextPair } from "./library-compare.js";
import { linkRemoval } from "./library-rules.js";
import { fixedTasks, kindLabel, kindRows, taskItems } from "./library-tasks.js";
import { mapView } from "./map-view.js";
import { afterOldPage, rise, riseHead } from "./motion.js";
import { afterPress } from "./press.js";
import { onlyNote } from "./offer.js";
import { banner, chatMenu, CLIENT_NAMES, folderName, mark, ORIGIN_WORDS, scopeBar, setHint, skeleton, STATE_WORDS } from "./parts.js";
import { arrival, busy, comparePair, compareNow, current, currentError, data, libraryMapNow, loadCompare, projectPath, retry, samePlace, sameSel, setCompare, setState, setTask, state, takeArrival, viewMode } from "./store.js";
import { say } from "./toast.js";
import { addToTray, IN_PREVIEW_MARK, inTray, keyFor, LEAVES, linksWait, onTray, rowsAbout, TAKE_OUT, takeOut, toggleInTray, tray } from "./tray.js";

// The sentence under the List's title (library.js); the Map has none.
export const LEDE = "The plugins and skills your agents load, and where each comes from.";
const MAP_HINT = "Point at a link: its × removes a plugin from that client, or turns a skill off there · drag a plugin onto a client to add it there · click anything for its Details";
// The map's columns at x 0, 300 and 550 (the mockup's 0, 250 and 500, with the client column 50
// wider so "32 plugins · 127 skills" fits) and sizes (library-notes §2.1): a client 200×54, a
// plugin card 180×60 (a skill or hook row 34 high), an inside item 200×34. What a plugin
// holds, and the Inside caption, grow out of the plugin as it opens (map-view.js `grows`).
export const LIBRARY_COLUMNS = [
  { id: "clients", caption: "Clients", w: 200, h: 54, top: 140, rowGap: 18 },
  { id: "plugins", caption: "Plugins and skills", w: 180, h: 60, colGap: 100, top: 37, rowGap: 4 },
  { id: "inside", caption: "Inside", w: 200, h: 34, colGap: 70, top: 26, rowGap: 8, grows: true },
];
const ROW_H = 34; // a skill or hook row in the Plugins and skills column
const GROUP_BEFORE = 15; // the space before a group caption, after the group above it
// The card at the end of Plugins and skills that opens the add panel: a place, so no lamp or links.
const INSIDE_PAGE = 8; // an open plugin's Inside column shows this many a page
// Its caption names the plugin cut to this many letters, so "<plugin> · 17–20 of 20" ends inside
// the map.
const INSIDE_NAME = 14;
// What a plugin holds, in this order: its key in the answer, the kind word and its icon.
const INSIDE_KINDS = [
  ["skills", "Skill", "sparkles"], ["commands", "Command", "square-terminal"], ["agents", "Agent", "bot"],
  ["hooks", "Hook", "webhook"], ["mcp_servers", "MCP server", "server"],
];
// The group of the skills built into Codex (views/library_map.py BUILT_IN_CODEX).
const BUILT_IN_GROUP = "group:built_in_codex";
const ROW_LABELS = { skill: { icon: "sparkles", words: "Skill" }, hook: { icon: "webhook", words: "Hook" } };
// The clients' lamps: green while it loads something ("5 plugins · 62 skills", or "Via Claude
// Code"), none where Kitden could not read it, grey otherwise. A file Kitden could not read
// makes it amber (clientBlock).
const CLIENT_LAMPS = { on: "on", via: "on", unreadable: null };
// What drags onto a client, and what a drop adds there.
const INSTALLS = { plugin: "plugin.install", skill: "skill.install" };
// Why a client cannot take a dragged item, before the drop (decisions, in this order).
const CURSOR_GETS = "Cursor gets plugins through Claude Code";
const WAITS_ALREADY = "Already in preview";
// A block whose add waits in the tray: a press takes it out. Its meta names the clients, or says
// it adds for all projects when it adds to several clients at once ("+ Add"); a meta too long for
// the card ends in "…", so its title says it whole.
const CLICK_OUT = "Click to take it out.";
// parts.js ALL_PROJECTS in lower case, as these lines say it after a "·".
const ALL_PROJECTS_LOWER = "all projects";
// Where the cards would be when the two compared clients have everything the same.
const NOTHING_DIFFERS = "Nothing differs";
// The filter's funnel in the top search box: its title and spoken name, and the chip's ×.
const FILTER = "Filter";
const REMOVE_FILTER = "Remove filter";
// The id of the chip's name, which describes the funnel while a kind is on.
const CHIP_NAME = "filter-kind";

// Map or List: the address's choice, else the Map at any size (viewMode).
export function libraryMode() {
  return viewMode(state);
}

// Whether the picked project's own settings decide the item there: for `client`, or for any client
// (`here` is per client, views/library_map.py).
export const decidedHere = (item, client = null) => (client ? Boolean((item.here || {})[client]) : Object.values(item.here || {}).some(Boolean));

// An item's lamp: green while any client has it on, an amber dashed ring while Kitden knows of no
// client that has it on but does not know of one, grey while it is off in all of them.
export function lampOf(item) {
  const states = Object.values(item.by || {});
  if (states.includes("on")) return "on";
  return states.includes("unknown") ? "unk" : "off";
}

// The server's line about copies, without the colon that leads to their list.
export const copySay = (one) => one.say.replace(/:$/, "");

// What an item's card warns about: what a client loads more than once, in the server's words, then
// each client whose copy needs a review. [] with neither.
export const warnsOf = (item) => [
  ...Object.values(item.copies || {}).map(copySay),
  ...Object.keys(item.review || {}).map((client) => `${STATE_WORDS.review} in ${CLIENT_NAMES[client]}`),
];

// A client with a file that could not be read says which in place of its counts, and has the amber
// lamp; its `state` stays On, Off or Unknown.
function clientBlock(client) {
  const { unread } = client;
  const lamp = client.state in CLIENT_LAMPS ? CLIENT_LAMPS[client.state] : "off";
  return { id: `client:${client.id}`, column: "clients", kind: "client", name: client.name, meta: unread ? unread.words : client.words, lamp: unread ? "warn" : lamp, state: lamp ? (lamp === "on" ? "on" : "off") : "unk", stateInMeta: true, client: client.id, sel: { kind: "client", name: client.id }, ports: { right: true } };
}

// A plugin card says how many things Kitden read inside it, and has their count in its badge; with
// nothing read it says its state. A skill or a hook is a slim row with its kind word. In a project,
// "This project" marks an item whose state there comes from the project's own settings. One that
// warns has the amber lamp, and its words in `warns`; its `state` stays On, Off or Unknown.
function itemBlock(item, group) {
  const state = lampOf(item);
  const warns = warnsOf(item);
  const block = { id: `item:${item.id}`, column: "plugins", parent: group, kind: item.kind, name: item.name, lamp: warns.length ? "warn" : state, state, item, sel: itemSel(item, group), ports: { left: true }, drags: item.kind in INSTALLS };
  if (warns.length) block.warns = warns;
  if (decidedHere(item)) block.tag = ORIGIN_WORDS.override;
  if (item.kind !== "plugin") return { ...block, h: ROW_H, label: ROW_LABELS[item.kind] };
  // A plugin that shows its own name is still found by its id, without its marketplace.
  block.lookup = String(item.plugin || "").split("@")[0];
  const counted = typeof item.count === "number";
  Object.assign(block, { meta: counted ? plural(item.count, "item", "items") : STATE_WORDS[state], stateInMeta: !counted });
  if (counted && item.count > 0) Object.assign(block, { count: item.count, unit: "item", ports: { left: true, right: true } });
  return block;
}

// Each card has one name in the address, `sel: { kind, name }`, from its own data only: a neighbour
// or a new order never changes it. A preview card has none.
// An item's name in the address: a plugin's full id, else its own name. A skill built into Codex has
// a kind of its own, since it can stand beside your skill of the same name.
function itemSel(item, group) {
  if (item.kind === "plugin") return { kind: "plugin", name: item.plugin };
  return { kind: group === BUILT_IN_GROUP ? "built_in" : item.kind, name: item.name };
}

// A solid link from each client that loads the item, a faint one where it loads it through
// another client's folder (Cursor through Claude Code). Off, not known, or "Via Claude Code" not
// loaded yet: no link.
function clientLinks(item, to, clients) {
  const links = [];
  for (const [client, on] of Object.entries(item.by || {})) {
    if (on !== "on" || !clients.has(client)) continue;
    links.push({ from: `client:${client}`, to, kind: (item.through || {})[client] ? "faint" : "on" });
  }
  return links;
}

// What a plugin holds, in the Inside column, each joined to it; the layout shows them while the
// plugin is open. Past one more than a page they sit in a group named for the plugin, which pages
// eight at a time. They have no state of their own: they follow their plugin. `key` tells a skill
// from a command of the same name.
function insideParts(item, plugin) {
  const parts = INSIDE_KINDS.flatMap(([key, words, mark]) => ((item.inside || {})[key] || []).map((name) => ({ key, name, label: { icon: mark, words } })));
  const blocks = [];
  let parent = plugin.id;
  if (parts.length > INSIDE_PAGE + 1) {
    parent = `inside:${plugin.id}`;
    blocks.push({ id: parent, column: "inside", parent: plugin.id, kind: "group", name: item.name, pageName: cutName(item.name, INSIDE_NAME), icon: "puzzle", pageSize: INSIDE_PAGE, rowGap: LIBRARY_COLUMNS[2].rowGap, grows: true });
  }
  for (const part of parts) blocks.push({ id: `part:${item.id}:${part.key}:${part.name}`, column: "inside", parent, kind: "part", key: part.key, name: part.name, label: part.label, ports: { left: true }, plugin: item, sel: { kind: "part", name: `${item.plugin}/${part.key}/${part.name}` }, grows: true });
  const links = parts.map((part) => ({ from: plugin.id, to: `part:${item.id}:${part.key}:${part.name}`, kind: "on" }));
  return { blocks, links };
}

// The Library as one tree for the map (map.js), from the /api/library-map answer: the clients, then
// each source's group caption with its plugins, skills or hooks, in the answer's order, and what
// each plugin holds (layoutTree shows it only for the open plugin).
export function libraryTree(answer) {
  const blocks = answer.clients.map(clientBlock);
  const clients = new Set(answer.clients.map((client) => client.id));
  const links = [];
  for (const group of answer.groups) {
    const id = `group:${group.key}`;
    // A marketplace's caption opens its Details.
    const details = group.kind === "marketplace";
    const sel = details ? { sel: { kind: "marketplace", name: group.name } } : {};
    blocks.push({ id, column: "plugins", kind: "group", name: group.name, icon: group.icon, before: GROUP_BEFORE, rowGap: LIBRARY_COLUMNS[1].rowGap, details, group, folds: true, ...sel });
    for (const item of group.items) {
      const block = itemBlock(item, id);
      blocks.push(block);
      links.push(...clientLinks(item, block.id, clients));
      const inside = insideParts(item, block);
      blocks.push(...inside.blocks);
      links.push(...inside.links);
    }
  }
  return { columns: LIBRARY_COLUMNS, blocks, links };
}

// The name of a block in the address, { kind, name }; null for a line, "pair" and null.
export function nameOf(model, id) {
  const block = model.blocks.find((b) => b.id === id);
  return (block && block.sel) || null;
}

// The id of the card a name in the address means, or null when the map has none. `skill:<name>` is
// the skill of that name, else the one built into Codex, else the first plugin's skill the name
// opens (its `lookups`, never a folder's name): its part, or the plugin when it has no part there.
export function itemAt(model, selected) {
  if (!selected) return null;
  const named = (sel) => model.blocks.find((b) => b.sel && sameSel(b.sel, sel));
  const block = named(selected) || (selected.kind === "skill" && named({ kind: "built_in", name: selected.name }));
  if (block) return block.id;
  if (selected.kind !== "skill") return null;
  for (const { id, item } of model.blocks) {
    const held = Object.entries((item && item.lookups) || {}).find(([, name]) => name === selected.name);
    if (!held) continue;
    const part = `part:${item.id}:skills:${held[0]}`;
    return model.blocks.some((b) => b.id === part) ? part : id;
  }
  return null;
}

// A plugin only the Claude account holds has no card: its name opens Claude Code's, which lists
// it. Null for any other name.
export function accountHolder(answer, selected) {
  if (!selected || selected.kind !== "plugin") return null;
  const listed = answer.clients.some((client) => (client.account || []).some((line) => line.lookup === selected.name));
  return listed ? "client:claude_code" : null;
}

// Add `item` to one client, into `project` ("" for all projects): the same body as a cell's add
// (library.js previewFor). A plugin that `takes` "skills" gives the client its skills, not itself.
export function addBody(item, client, project = state.project) {
  const params = item.kind === "skill" ? { skill: item.skill } : { plugin: item.plugin };
  if (item.discovery) params.discovery = item.discovery;
  if (project) params.project = project;
  return { action: item.takes === "skills" ? "plugin.skills" : INSTALLS[item.kind], targets: [{ client }], params };
}

// What the preview of that add says first: the same plugin the client has from another marketplace,
// then the project it goes into; null for neither.
export function addNote(item, client) {
  return [item.can?.warn?.[client], onlyNote(state.project)].filter(Boolean).join(" ") || null;
}

// The tray rows the map draws: none once their change is applied (the page then reads the result),
// and a row with no part yet only while it is asked, as on the Gateway.
function rowsShown(t) {
  if (t.phase === "applied") return [];
  return t.phase === "asking" ? t.rows : t.rows.filter((row) => row.part);
}

// The adds of `item` in `rows`, each with the clients it adds to: any row of its install action
// for its plugin or skill, for one client or several, asked in `project` ("" for all projects;
// null for any). The map's waiting look and "Already in preview" both read it.
export function addsOf(item, rows, project = null) {
  const id = item.kind === "skill" ? item.skill : item.plugin;
  if (!INSTALLS[item.kind] || !id) return [];
  const named = (params = {}) => (item.kind === "skill" ? params.skill : params.plugin) === id;
  return rows
    .filter((row) => row.body.action === INSTALLS[item.kind] && named(row.body.params))
    .map((row) => ({ key: row.key, clients: (row.body.targets || []).map((t) => t.client), project: (row.body.params || {}).project || "" }))
    .filter((add) => project === null || add.project === project);
}

// Each add in the tray for an item on the map: a dashed link from each client it adds to, and the
// item says so ("Preview · Codex"); a press on either takes the row out. An add shows only in the
// view it was asked in (`project`, "" for all projects).
export function withWaiting(model, rows, project) {
  const clients = new Set(model.blocks.filter((b) => b.kind === "client").map((b) => b.id));
  for (const block of model.blocks.filter((b) => b.drags)) {
    const wait = waitOn(block, addsOf(block.item, rows, project), clients, model);
    if (wait.rows.length) Object.assign(block, waitLook(wait));
  }
  // Any other change to it that waits (a switch, a rule): marked in preview. A removal says
  // Leaving instead (withLeaving).
  const staying = rows.filter((row) => !LEAVES.test((row.body || {}).action || ""));
  for (const block of model.blocks.filter((b) => b.item && b.item.items && b.state !== "preview")) {
    if (rowsAbout(staying, { items: Object.values(block.item.items).flat() }).length) Object.assign(block, { lamp: "preview", wait: IN_PREVIEW_MARK, pinned: true });
  }
  return withNewCards(model, rows, project, clients);
}

// The adds of one block: a dashed link from each client they add to (in `model`), and the
// clients' names and the rows. `all`: each adds for all projects to several clients at once.
function waitOn(block, adds, clients, model) {
  const wait = { names: [], rows: [], all: true };
  for (const add of adds) {
    for (const client of add.clients) {
      if (!clients.has(`client:${client}`)) continue;
      model.links.push({ from: `client:${client}`, to: block.id, kind: "preview", row: add.key });
      if (!wait.names.includes(CLIENT_NAMES[client])) wait.names.push(CLIENT_NAMES[client]);
      if (!wait.rows.includes(add.key)) wait.rows.push(add.key);
    }
    if (add.project || add.clients.length < 2) wait.all = false;
  }
  return wait;
}

// How a block whose add waits looks: "Preview · Codex", or "Preview · all projects".
function waitLook(wait) {
  const meta = `Preview · ${wait.all ? ALL_PROJECTS_LOWER : joinWords(wait.names)}`;
  return { meta, lamp: "preview", state: "preview", stateInMeta: true, takeOut: `${meta}. ${CLICK_OUT}`, rows: wait.rows };
}

// What Kitden knows of the plugins and skills the marketplaces offer, by id (the add panel's read,
// library-add.js): { kind, name, marketplace }.
const offered = new Map();
export function learnOffers(rows) {
  for (const row of rows || []) offered.set(row.id, { kind: row.kind, name: row.name, marketplace: row.marketplace });
}

// A plugin or skill a marketplace offers, as the map draws it: what the add panel read of it,
// else, for a plugin, its id ("<name>@<marketplace>"). Null when Kitden knows nothing of it.
function offerOf(kind, id) {
  const known = offered.get(id);
  if (known && known.kind === kind) return known;
  const at = id.lastIndexOf("@");
  return kind === "plugin" && at > 0 ? { kind, name: id.slice(0, at), marketplace: id.slice(at + 1) } : null;
}

// An add in the tray of something the map does not show (a plugin no client has, a skill inside
// a plugin) gets a preview card of its own at the end of its marketplace's group, a new group
// when the map has none; it looks and goes as any waiting add, and its group never pages it away.
function withNewCards(model, rows, project, clients) {
  const shown = new Set(model.blocks.filter((b) => b.drags).map((b) => `${b.kind}:${b.kind === "skill" ? b.item.skill : b.item.plugin}`));
  const cards = new Map();
  for (const row of rows) {
    const kind = Object.keys(INSTALLS).find((k) => INSTALLS[k] === row.body.action);
    const id = kind && (row.body.params || {})[kind];
    if (!id || shown.has(`${kind}:${id}`) || cards.has(`${kind}:${id}`)) continue;
    const offer = offerOf(kind, id);
    if (offer) cards.set(`${kind}:${id}`, { kind, id, offer });
  }
  for (const { kind, id, offer } of cards.values()) {
    const item = { kind, name: offer.name, [kind]: id };
    const block = { id: `item:new:${kind}:${id}`, column: "plugins", kind, name: offer.name, item, ports: { left: true } };
    if (kind === "skill") Object.assign(block, { h: ROW_H, label: ROW_LABELS.skill });
    const wait = waitOn(block, addsOf(item, rows, project), clients, model);
    if (!wait.rows.length) continue;
    model.blocks.push(Object.assign(block, waitLook(wait), { pinned: true, parent: marketGroup(model, offer.marketplace) }));
  }
  return model;
}

// The id of a marketplace's group on the map; a new caption, in name order among the marketplaces
// and before the other groups, when the map has none. It opens its Details as any marketplace's.
function marketGroup(model, name) {
  const id = `group:marketplace:${name}`;
  if (model.blocks.some((b) => b.id === id)) return id;
  const roots = model.blocks.filter((b) => b.kind === "group" && b.column === "plugins" && !b.parent);
  const next = roots.find((b) => !b.group || b.group.kind !== "marketplace" || b.name.toLowerCase() > name.toLowerCase());
  const group = { key: `marketplace:${name}`, name, icon: "store", kind: "marketplace", items: [] };
  // No `sel` on purpose: like the preview cards under it, this caption has no name in the address.
  const caption = { id, column: "plugins", kind: "group", name, icon: "store", before: GROUP_BEFORE, rowGap: LIBRARY_COLUMNS[1].rowGap, details: true, group, folds: true };
  model.blocks.splice(next ? model.blocks.indexOf(next) : model.blocks.length, 0, caption);
  return id;
}

// A link whose removal or turning off waits in the tray is drawn leaving, and names its row: a press
// on it, or its ×, takes the row out. A plugin's removal from a client takes the faint lines through
// that client with it (Cursor through Claude Code): they draw leaving too, with no × and no row of
// their own.
function withLeaving(model, rows) {
  const byId = new Map(model.blocks.map((b) => [b.id, b]));
  const removed = new Set(); // "<client>>block id" of a waiting plugin removal
  for (const link of model.links.filter((l) => l.kind === "on")) {
    const [from, to] = [byId.get(link.from), byId.get(link.to)];
    const change = from && from.client && to && to.item && linkRemoval(to.item, from.client);
    const row = change && rows.find((r) => r.key === keyFor(change.body));
    if (!row) continue;
    Object.assign(link, { leaving: true, row: row.key });
    if (change.body.action === "plugin.remove") removed.add(`${from.client}>${to.id}`);
  }
  for (const link of model.links.filter((l) => l.kind === "faint")) {
    const [from, to] = [byId.get(link.from), byId.get(link.to)];
    const owner = from && to && to.item && (to.item.through || {})[from.client];
    if (owner && removed.has(`${owner}>${to.id}`)) link.leaving = true;
  }
  return model;
}

// What a block shows before its name: a client's tile, a plugin's puzzle tile.
const TILES = { plugin: ["block-icon", "puzzle", 15], addslot: ["block-icon", "plus", 15] };
function tile(block) {
  if (block.kind === "client") return mark(block.client);
  if (!TILES[block.kind]) return null;
  const [look, name, size] = TILES[block.kind];
  const holder = el("span", look);
  holder.append(icon(name, size));
  return holder;
}

// The map of this visit: its view, the answer it was drawn from and the tree, the plugin open (one
// at a time), the block selected, the pages of the groups that page, what the search found and for
// which words, and the project it was drawn for.
// Two clients compared: `pair` (their block ids, or null), `full` (the tree before compareTree),
// `diff` (differing() of the pair's answer, null while it is read), `compared` (that answer),
// `held` (the pair and diff the map was drawn from last, kept while another pair is read) and
// `before` (the groups open and the pages turned before the pair or the filter, given back once
// both are gone).
// The filter by kind of work: `rows` (the List's plain rows it reads and their project, kept while
// another project's are read) and `task` (the task the map was drawn for last, "" for none).
// It is the drag engine's map too (map-drag.js): the layout drawn last, the drag that runs, the
// block held off its place, and how to draw again.
// `detailed`: what the open drawer was drawn for (`tell`), or null.
const onMap = { view: null, answer: null, model: null, open: new Set(), selected: null, pages: new Map(), spread: new Set(), found: null, searched: "", project: null, unfolds: false, folded: false, pair: null, full: null, diff: null, compared: null, held: null, before: null, rows: null, task: "", layout: null, drag: null, home: null, detailed: null, redraw: () => drawMap() };

// "+ Add" in the page header: `fn(button)` opens the add panel (library-add.js).
let addHook = null;
export function onLibraryAdd(fn) {
  addHook = fn;
}
export function pressLibraryAdd(node) {
  if (addHook) addHook(node);
}

// Details of a selection (library-details.js): `fn(id)` on a select (a block's id or a link's key),
// `fn("pair")` while two clients are compared and no card is open, `fn(null)` once nothing at all
// is selected, and `fn(id or null, { follow: true })` once another project is drawn in place: the
// same selection, or null when that project does not have it. With a pair on and no card open, the
// pair's answer, another project or its failed read sends `fn("pair", { follow: true })`: the pair's
// open Details draw again. `fn(null, { keep: true })` when another address is followed (letGoForAddress).
// `fn(id, { arrived: true })` for the item of an address, with `account: true` when it is a plugin
// only the Claude account holds.
let selectHook = null;
export function onLibrarySelect(fn) {
  selectHook = fn;
}

// Details hear what the map selected (`id` and `how`, as above), then the address takes its name:
// Details that close clear the selection, so a name written before would be lost.
function tell(id, how) {
  if (selectHook) selectHook(id, how);
  onMap.detailed = $("#drawer")?.classList.contains("open") ? id : null;
  writeName();
}

// The open card's name goes into the address, in place of its entry; none while a pair or a task is
// on. A name that waits to open stays, and nothing is written once the map does not show.
function writeName() {
  if (!mapShows() || arrival.pending) return;
  const selected = state.compare || state.task ? null : nameOf(onMap.model, onMap.selected);
  if (!sameSel(selected, state.selected)) setState({ selected });
}

// The two clients compared on the map, for Details: `{ pair, diff, model, failed }`, or null. `diff`
// is null while the answer for the project picked is read: the one drawn can be another project's.
// `failed`: that project's map could not be read and there is none. `model`: the tree drawn.
export function libraryPair() {
  if (!onMap.view || !onMap.pair) return null;
  const diff = onMap.compared === compareNow() ? onMap.diff : null;
  const failed = !current("libraryMap") && Boolean(currentError("libraryMap"));
  return { pair: onMap.pair, diff, model: onMap.model, failed };
}

// The List opens the same Details as the map: `id` is a block id of the map's tree (a row's), or
// null to let them go; `how` ({ follow: true }) when another project is drawn in place.
export function libraryDetails(id, how) {
  if (selectHook) selectHook(id, how);
}

// What the map shows now for a selection: `{ block }`, or `{ link, from, to }` for a link's key; null
// when the map has nothing of that id. `answer` is the /api/library-map answer it is drawn from.
// While the List shows, the tree is drawn from the answer for Details only.
export function libraryThing(id) {
  const { model, answer } = shownTree();
  if (!id) return null;
  if (listOnly.has(id) && !(model && model.blocks.some((b) => b.id === id))) return { block: listOnly.get(id), answer };
  if (!model) return null;
  const byId = new Map(model.blocks.map((b) => [b.id, b]));
  if (byId.has(id)) return { block: byId.get(id), answer };
  const link = model.links.find((l) => linkKey(l) === id);
  return link ? { link, from: byId.get(link.from), to: byId.get(link.to), answer } : null;
}

// What the List draws that the map does not (a plugin Claude Code keeps in the account), as blocks
// for their Details: `{ id, kind: "account", name, reason, item }`. Each draw of the List's rows
// gives the whole set, so a row that is gone leaves no card behind.
const listOnly = new Map();
export function setListOnly(blocks) {
  listOnly.clear();
  for (const block of blocks) listOnly.set(block.id, block);
}

// The map's tree while it shows; else the one drawn from its answer, kept while it stays the same.
const listed = { answer: null, model: null };
function shownTree() {
  if (onMap.view) return onMap;
  // An answer with no clients is not a tree (a read that went wrong): nothing to draw from.
  const read = current("libraryMap");
  const answer = read && read.clients ? read : null;
  if (answer && listed.answer !== answer) Object.assign(listed, { answer, model: libraryTree(answer) });
  return answer ? listed : { model: null, answer: null };
}

// The List draws: the next Map is a new one, with an entrance, and the filter leaves the search box.
export function leaveLibraryMap() {
  onMap.view = null;
  takeFilterOut();
}

// Map | List lets go of what the map has selected, and of the pair whole (`pair`): Details close
// and the address drops it. "+ Add" keeps the pair. An item of the address that still waits to open
// on the map goes too, also before there is a map; one that waits on the List is not the map's.
export function letGoLibraryMap({ pair = false } = {}) {
  if (arrival.pending && state.view === "library" && viewMode(state) === "map") {
    arrival.pending = false;
    setState({ selected: null });
  }
  if (pair && onMap.pair) {
    onMap.selected = null;
    setCompare(null);
    drawPair();
    tell(null);
  } else if (onMap.selected) letGo();
}

// Another address of the Library is followed (store.js followHash; Back, Forward or an edited one):
// what is open goes before that address is drawn. Nothing is written: the address is the new one
// already. The pair goes first, so its Details that close have none to let go (letGoPair).
export function letGoForAddress(next) {
  const bothLists = viewMode(state) === "list" && viewMode(next) === "list";
  if (state.view !== "library" || next.view !== "library" || bothLists || samePlace(next)) return;
  Object.assign(onMap, { selected: null, pair: null, detailed: null });
  if (selectHook) selectHook(null, { keep: true });
}

// Draws the Map under the page head (`head`, library.js): the scope bar, the map and the hint line,
// and the filter in the top search box. It returns every match on any page, for the chip
// (chipFound), or null.
// `switched`: Map | List brought it, so it comes in as one piece instead of its entrance. `rows`:
// the List's plain rows of the project shown, which the filter reads (null while they are read).
export function renderLibraryMap(main, { head, again = false, switched = false, rows = null } = {}) {
  // A new visit starts a new map, also when it first waits for the answer.
  if (!again) leaveLibraryMap();
  // The project goes by its folder name, as in the project picker.
  const scope = scopeBar(folderName(projectPath()));
  const answer = current("libraryMap");
  drawFilter(answer ? kindsShown(rows) : []);
  if (scope) main.append(scope);
  riseHead(head, null, scope, { again });
  if (!answer) {
    const failed = currentError("libraryMap");
    main.append(failed ? banner("the library map", retry) : skeleton("card", 2));
    // The pair's open Details say it too.
    if (failed && onMap.pair && !onMap.selected) tell("pair", { follow: true });
    return null;
  }
  setHint(MAP_HINT);
  const fresh = !onMap.view;
  // A new map opens with no plugin open and nothing selected: a real setup has no first plugin.
  // The groups a pair or a filter of the last visit opened fold back as they were before it.
  if (fresh) Object.assign(onMap, { view: newMap(), open: new Set(), selected: null, detailed: null, pages: new Map(), spread: onMap.before ? onMap.before.spread : onMap.spread, pair: null, diff: null, compared: null, held: null, before: null, task: "" });
  const projectChanged = !fresh && onMap.project !== state.project;
  onMap.project = state.project;
  const had = onMap.selected;
  const paired = onMap.pair;
  // The item the address names waits until the map read since the last reload began is in. The
  // project picker clears the name: then nothing waits.
  if (!state.selected) arrival.pending = false;
  const waits = arrival.pending;
  const isIn = waits && Boolean(libraryMapNow());
  keepWhatShows(answer, { opens: !fresh && !projectChanged });
  const asked = isIn ? takeArrival() : null;
  const item = itemAt(onMap.model, asked);
  const holder = item ? null : accountHolder(answer, asked);
  const named = item || holder;
  if (isIn) onMap.selected = named;
  // The same card open already (only the search words changed) is left alone.
  const arrived = named === had ? null : named;
  const off = offLine(data.clients);
  if (off) main.append(off);
  main.append(onMap.view.box);
  const text = state.q.trim();
  onMap.found = text ? findIn(onMap.model, text) : null;
  // A new search, or a new map, brings the pages of its matches.
  const matches = onMap.found && (fresh || text !== onMap.searched) ? [...onMap.found.matches] : [];
  onMap.searched = text;
  onMap.pages = pagesWith(onMap.model, pagesNow(onMap.model, onMap.pages), matches);
  onMap.spread = groupsWith(onMap.model, onMap.spread, matches);
  // The item's own page and group come after those of the matches, and its plugin unfolds.
  if (named) {
    onMap.pages = pagesWith(onMap.model, onMap.pages, [named]);
    onMap.spread = groupsWith(onMap.model, onMap.spread, [named]);
  }
  if (arrived) unfoldFor(arrived);
  const motion = fresh ? (switched ? "none" : "enter") : projectChanged ? "project" : "move";
  const drawn = drawMap({ motion, arrives: Boolean(arrived) });
  if (switched) rise([onMap.view.box], { delay: afterOldPage() });
  // An item that waits, is open already or is not on the map tells Details nothing.
  if (waits) {
    if (arrived) openArrived(arrived, drawn, holder ? { arrived: true, account: true } : { arrived: true });
  }
  // Details follow the project drawn in place: the same selection, or none.
  else if (projectChanged && (had || onMap.pair)) tell(onMap.selected || (onMap.pair ? "pair" : null), { follow: true });
  // The address let the pair go (Back, an edited address): its Details close.
  else if (paired && !onMap.pair && !onMap.selected) tell(null);
  // A card or a link the filter hides now (a correction in its Details) is let go: Details hear it,
  // and focus goes to the funnel, not to the page.
  else if (had && !onMap.selected && onMap.task && shownIn(onMap.full, had)) {
    tell(onMap.pair ? "pair" : null);
    focusFunnel();
  }
  // The project picker clears the name and the map keeps the item: it is named again.
  writeName();
  return chipFound(onMap.found);
}

// The plugin that is this item, or holds it, opens in place of the one open; any other item leaves
// the open plugin as it is, as a press does.
function unfoldFor(id) {
  const { plugin } = onMap.model.blocks.find((b) => b.id === id);
  const holder = plugin ? `item:${plugin.id}` : id;
  if (foldable(onMap.model).has(holder)) onMap.open = new Set([holder]);
}

// The item of the address opens: its card takes the focus, so Details that close return to it, and
// once the map stands still (`drawn`) the card comes into view. `how`: what Details hear.
function openArrived(id, drawn, how) {
  const { view } = onMap;
  view.node(id)?.focus({ preventScroll: true });
  tell(id, how);
  drawn.then(() => {
    const node = onMap.view === view && onMap.selected === id && mapShows() && view.node(id);
    if (node) bringInSight(node);
  }, () => {});
}

// What the person does on the map wins over an item of the address that still waits to open: it
// opens no more, and its name goes.
function endWait() {
  if (!arrival.pending) return;
  arrival.pending = false;
  writeName();
}

// The tree for a new answer: the open plugin and the selection (a block, or a link) stay while the
// answer has them, and a card that came with it opens its group (`opens`). With two clients
// compared and their answer in, only what they do not have the same is drawn, with every group
// open and no page turned. While it is read the map stays as it is: the whole map for a first
// pair, the last pair's tree for another pair or project. With a task on, only its skills of
// that tree are drawn, with every group open too.
function keepWhatShows(answer, { opens = true } = {}) {
  onMap.answer = answer;
  const rows = rowsShown(tray);
  const was = onMap.model;
  const drawn = keeping();
  onMap.full = withLeaving(withWaiting(libraryTree(answer), rows, state.project || ""), rows);
  onMap.pair = pairOn(onMap.full);
  const kept = taskIds();
  onMap.task = kept ? state.task : "";
  keepFolds(Boolean(onMap.pair || kept));
  onMap.compared = onMap.pair ? compareNow() : null;
  onMap.diff = onMap.compared ? differing(onMap.compared, onMap.pair) : null;
  const holds = onMap.pair && onMap.held && onMap.held.pair.every((id) => onMap.full.blocks.some((b) => b.id === id));
  onMap.held = onMap.diff ? { pair: onMap.pair, diff: onMap.diff } : holds ? onMap.held : null;
  // Check for pending removals before the pair hides the third client's links.
  const filtered = kept ? keepTree(onMap.full, kept) : onMap.full;
  onMap.model = onMap.held ? withNothing(compareTree(filtered, onMap.held.pair, onMap.held.diff)) : filtered;
  const shows = keeping();
  if (shows && shows !== drawn) Object.assign(onMap, { spread: new Set(onMap.model.blocks.filter((b) => b.folds).map((b) => b.id)), pages: new Map() });
  // A card that comes with a change or a rescan opens its group: it never lands inside a stack.
  // Not on a new map or another project (`opens` false), where every card is new, nor when a pair
  // or a filter comes or goes.
  else if (was && opens && shows === drawn) onMap.spread = groupsWith(onMap.model, onMap.spread, newCards(was, onMap.model));
  const ids = new Set([...onMap.model.blocks.map((block) => block.id), ...onMap.model.links.map(linkKey)]);
  onMap.open = new Set([...onMap.open].filter((id) => ids.has(id)));
  if (onMap.selected && !ids.has(onMap.selected)) onMap.selected = null;
  if (onMap.pair) askPair();
}

// What the map keeps of the whole tree, as drawn: the pair once its answer is in, and the task; ""
// for the whole tree.
function keeping() {
  const pair = onMap.diff ? String(onMap.pair) : "";
  return pair || onMap.task ? `${pair}|${onMap.task}` : "";
}

// The pair the address names, while both its clients are on the map (`full`) and can be compared;
// else none, and the address lets it go.
function pairOn(full) {
  const pair = comparePair();
  if (pair && !pair.every((id) => pairable(id) && full.blocks.some((b) => b.id === id))) {
    setCompare(null);
    return null;
  }
  return pair;
}

// A pair or a filter that comes puts aside the groups open and the pages turned; once both are
// gone they come back.
function keepFolds(on) {
  if (on && !onMap.before) onMap.before = { spread: onMap.spread, pages: onMap.pages };
  if (!on && onMap.before) {
    Object.assign(onMap, onMap.before);
    onMap.before = null;
  }
}

// The filter by kind of work. The kinds that keep a skill in the List's plain rows, in the menu's
// order, then Other (library-tasks.js, with the person's corrections): the List and the map never
// disagree. A kind on that keeps none here goes from the address. Until this project's rows are
// read there is no filter, and the kind on stays: the last rows are kept only while new ones of
// the same project are read.
function kindsShown(rows) {
  if (rows || !onMap.view) onMap.rows = rows ? { answer: rows, project: state.project } : null;
  const answer = rowsHere();
  if (!answer) return [];
  const kinds = kindRows(answer, fixedTasks(answer, state.project));
  if (state.task && !kinds.some((kind) => kind.id === state.task)) setTask("");
  return kinds;
}

// The rows kept, while they are of the project shown; else null.
const rowsHere = () => (onMap.rows && onMap.rows.project === state.project ? onMap.rows.answer : null);

// The ids of the List's entries the task on keeps, or null for no task (or no rows).
function taskIds() {
  const answer = rowsHere();
  if (!state.task || !answer) return null;
  return taskItems(answer, state.task, fixedTasks(answer, state.project));
}

// The filter in the top search box (index.html label.search), the map's own: a funnel at its end
// opens the menu of `kinds`, and while a kind is on a chip with its name stands before the text.
// The map puts them in as it draws, and takes them out with no kinds and once it leaves (the List,
// another page). They stay as they are while the kinds and the kind on do, so focus and an open
// menu stay too.
const inSearch = { kinds: null, task: "", menu: null, chip: null, watching: false };
function drawFilter(kinds) {
  const input = $("#q");
  if (!input || !kinds.length) {
    takeFilterOut();
    return;
  }
  watchPage();
  const same = inSearch.menu && inSearch.menu.isConnected && JSON.stringify([inSearch.kinds, inSearch.task]) === JSON.stringify([kinds, state.task]);
  if (same) return;
  const within = (part) => Boolean(part && part.contains(document.activeElement));
  const inMenu = within(inSearch.menu);
  const onChip = within(inSearch.chip);
  takeFilterOut();
  inSearch.kinds = kinds;
  inSearch.task = state.task;
  inSearch.menu = funnelMenu(kinds);
  input.parentNode.append(inSearch.menu);
  if (state.task) {
    inSearch.chip = filterChip(state.task);
    input.parentNode.insertBefore(inSearch.chip, input);
    // The funnel says which kind is on: a screen reader hears the chip's name after "Filter".
    inSearch.menu.firstElementChild.setAttribute("aria-describedby", CHIP_NAME);
  }
  // Focus stays in the search box: on the new × while there is a chip, else on the funnel.
  if (onChip && inSearch.chip) inSearch.chip.lastElementChild.focus({ preventScroll: true });
  else if (inMenu || onChip) focusFunnel();
}

function takeFilterOut() {
  for (const part of [inSearch.menu, inSearch.chip]) if (part) part.remove();
  Object.assign(inSearch, { kinds: null, task: "", menu: null, chip: null });
}

// Another page drawn in the map's place takes the filter out of the search box.
function watchPage() {
  const page = $("#main");
  if (inSearch.watching || !page) return;
  inSearch.watching = true;
  new MutationObserver(() => {
    if (!mapShows()) takeFilterOut();
  }).observe(page, { childList: true });
}

// The funnel and its menu (parts.js chatMenu): each kind's name and count, no icons, a line before
// Other; the kind on is marked, and the funnel looks pressed. The search box is a label: a press
// in the menu must not go on to the search text.
function funnelMenu(kinds) {
  const rows = () => kinds.map((kind) => ({ ...kind, icon: null, line: kind.id === "other" && kinds.length > 1 }));
  const menu = chatMenu(FILTER, rows, state.task || null, (id) => setKind(state.task === id ? "" : id), "filter:kind", { id: "kinds", name: FILTER, className: "filter-funnel", iconOnly: "funnel" });
  menu.classList.add("filter-pick");
  if (state.task) menu.firstElementChild.classList.add("chosen");
  menu.addEventListener("click", (event) => event.preventDefault());
  return menu;
}

// The chip of the kind on: its name, and a × that turns the filter off.
function filterChip(task) {
  const chip = el("span", "filter-chip");
  const off = button("", () => setKind(""), "filter-chip-x");
  off.append(icon("x", 11));
  off.setAttribute("aria-label", REMOVE_FILTER);
  off.dataset.focus = "filter:remove";
  const name = el("span", null, kindLabel(task));
  name.id = CHIP_NAME;
  chip.append(name, off);
  return chip;
}

const focusFunnel = () => inSearch.menu && inSearch.menu.firstElementChild.focus({ preventScroll: true });

// A kind turns on ("" turns the filter off): the map draws again from the rows it has, with no
// request, and focus goes to the funnel.
function setKind(id) {
  setTask(id);
  drawFilter(inSearch.kinds || []);
  refreshPair();
  focusFunnel();
}

// The tree has this block or link.
const shownIn = (model, id) => model.blocks.some((b) => b.id === id) || model.links.some((l) => linkKey(l) === id);

// A client that can be compared: the map answer has it, and it is not "missing" (not installed)
// or "unreadable". The server compares found clients only.
const UNPAIRED = ["missing", "unreadable"];
function pairable(id) {
  const client = ((onMap.answer && onMap.answer.clients) || []).find((c) => `client:${c.id}` === id);
  return Boolean(client) && !UNPAIRED.includes(client.state);
}

// The pair's tree with nothing kept says so where the cards would be.
function withNothing(tree) {
  if (tree.blocks.some((b) => b.id.startsWith("item:"))) return tree;
  return { ...tree, blocks: [...tree.blocks, { id: "nothing", column: "plugins", kind: "group", name: NOTHING_DIFFERS, before: GROUP_BEFORE }] };
}

// Ask for the pair's answer once the clients are read (store.js loadCompare), and draw again when
// one comes that is not drawn yet, while the same pair shows. A failure keeps the comparison
// drawn already; with none, the pair goes.
function askPair() {
  if (!data.clients) return;
  const { view } = onMap;
  const asked = state.compare;
  const same = () => onMap.view === view && state.compare === asked;
  loadCompare().then((reply) => afterPress(() => {
    if (!reply || !same() || reply === onMap.compared) return;
    refreshPair();
  }), (error) => {
    if (!same()) return;
    if (!onMap.diff) {
      const card = onMap.selected;
      setCompare(null);
      drawPair();
      if (!card) tell(null);
    }
    reportError(error);
  });
}

// A new answer or a filter changes the counts in the pair's open Details too.
function refreshPair() {
  const card = onMap.selected;
  drawPair();
  if (!card && onMap.pair) tell("pair", { follow: true });
}

// Draw again for a pair that came, went or got its answer, or a filter that came, changed or went:
// what the search finds and the pages that show it as on a new map, and the open card's page over
// those. An open card the new tree does not keep goes, and Details hear it.
function drawPair() {
  const card = onMap.selected;
  keepWhatShows(onMap.answer);
  const text = state.q.trim();
  onMap.found = text ? findIn(onMap.model, text) : null;
  const matched = pagesWith(onMap.model, pagesNow(onMap.model, onMap.pages), onMap.found ? [...onMap.found.matches] : []);
  onMap.pages = onMap.selected ? pagesWith(onMap.model, matched, [onMap.selected]) : matched;
  // Restoring folded groups or a different page can also hide the selection.
  if (onMap.selected && !shownIn(layoutNow(), onMap.selected)) onMap.selected = null;
  const drawn = drawMap();
  if (card && !onMap.selected) tell(onMap.pair ? "pair" : null);
  // A pair or a filter that comes or goes by a press takes the open card's name out, or back in.
  writeName();
  return drawn;
}

// What lights while the pair's answer is drawn: its two clients, every other block and every link.
function pairLit(model, pair) {
  const lit = new Set(model.links.map(linkKey));
  for (const block of model.blocks) if (block.kind !== "client" || pair.includes(block.id)) lit.add(block.id);
  return lit;
}

// The cards a search counts: each block that matches, and a plugin for its parts, once.
function matchedCards(found) {
  const ids = new Set();
  for (const block of onMap.model.blocks) {
    if (found.matches.has(block.id)) ids.add(block.kind === "part" ? `item:${block.plugin.id}` : block.id);
  }
  return ids;
}

// What the map lights for a search: its matches, a folded plugin that holds one (it stays folded:
// one plugin opens at a time, by a press), and each stack that holds a card that counts.
function foundOnMap(found) {
  if (!found) return null;
  const cards = matchedCards(found);
  const stacks = onMap.layout.blocks.filter((at) => at.kind === "stack" && at.holds.some((id) => cards.has(id)));
  return { ...found, matches: new Set([...found.matches, ...cards, ...stacks.map((at) => at.id)]) };
}

// What the chip counts (app.js): every card that matches, on any page.
function chipFound(found) {
  return found && { ...found, matches: matchedCards(found) };
}

function newMap() {
  const view = mapView({
    tile,
    onOpen: openPlugin,
    onFold: foldPlugin,
    onSelect: pressBlock,
    onEmpty: stepBack,
    // While nothing is selected and no pair is on, pointing at a client lights what it loads.
    onHover: (id) => view.glance(!onMap.pair && id && id.startsWith("client:") ? litFrom(onMap.model, id) : null),
    links: LINKS,
    enterDelay: afterOldPage(),
  });
  view.box.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    // A card let go inside a pair shows the pair's Details: the panel's own Escape must not close
    // them with the same key. One Escape is one step back.
    if (onMap.selected && onMap.pair) event.stopPropagation();
    stepBack();
  });
  view.box.addEventListener("pointerdown", pressItem);
  // Home again (goHome), the map gives up the room beside Details.
  view.box.addEventListener("scroll", () => {
    if (!view.box.scrollLeft && !floatingNow()) view.box.classList.remove("beside");
  }, { passive: true });
  watchDrawer();
  return view;
}

// Every link opens its Connection Details. A link has a × while the map can add its change to the
// tray (changeOf), or its change waits there: the × then takes it out. A link with none stays read
// only: it keeps its Details and leaves Delete to the page.
const LINKS = { canHit: () => true, tip: linkTip, waits: linksWait, onClick: pressLink, onRemove: removeLink };

// The tray row a link draws (a preview, or leaving), by its key; null for any other link. The
// layout's links do not carry the row, the map's do.
function rowOfLink(link) {
  const drawn = onMap.model && onMap.model.links.find((l) => linkKey(l) === linkKey(link));
  return (drawn && drawn.row) || null;
}

// What a link's × would add: from a client to a plugin or skill that loads there on its own. A
// faint line, a Cursor plugin, a hook and a plugin's inside items have none.
function changeOf(link) {
  const byId = onMap.model && new Map(onMap.model.blocks.map((b) => [b.id, b]));
  const [from, to] = byId ? [byId.get(link.from), byId.get(link.to)] : [];
  if (link.kind !== "on" || !from || from.kind !== "client" || !to || !to.item) return null;
  return linkRemoval(to.item, from.client);
}

// What a link's × says; "" for no ×. A change already in the tray is taken out.
function linkTip(link) {
  if (rowOfLink(link)) return TAKE_OUT;
  const change = changeOf(link);
  if (!change) return "";
  return inTray(keyFor(change.body)) ? TAKE_OUT : change.tip;
}

// The × of a link, or Delete on it: a row it draws, or its own change already in the tray, is taken
// out; any other change is added to the tray.
function removeLink(link) {
  if (linksWait()) return;
  const row = rowOfLink(link);
  const change = row ? null : changeOf(link);
  let done = null;
  if (row) done = takeOut(row);
  else if (change) done = toggleInTray(change.body);
  if (done) done.catch(reportError);
}

// A press on a link selects it: its two ends light and its Details open. A second press lets go.
// A link the tray draws (a preview, or leaving) is taken out of it instead.
function pressLink(link) {
  endWait();
  const key = linkKey(link);
  const row = rowOfLink(link);
  if (row) {
    takeOutWaiting([row]);
    return;
  }
  if (onMap.selected === key) {
    letGo();
    return;
  }
  onMap.selected = key;
  drawMap();
  tell(key);
}

// Details closing (Escape, Close, another place) lets go of the item they were drawn for. Any other
// one stays, and is named again: a panel that closes takes the name out (panel.js closePanel).
let watching = false;
function watchDrawer() {
  const drawer = $("#drawer");
  if (watching || !drawer) return;
  watching = true;
  new MutationObserver(() => {
    if (drawer.classList.contains("open")) return;
    goHome();
    if (!onMap.selected) return;
    if (onMap.selected === onMap.detailed) letGo();
    else writeName();
  }).observe(drawer, { attributes: true, attributeFilter: ["class"] });
}

// Details closed: a map that scrolled beside them (map-page.js bringBeside) scrolls home, and gives
// up the room once it is there. Where the person scrolled it in a small window stays.
function goHome() {
  const box = onMap.view && onMap.view.box;
  if (!box || !box.classList.contains("beside")) return;
  if (box.scrollLeft) box.scrollTo({ left: 0, behavior: scrolls() });
  else box.classList.remove("beside");
}

// Draw the map as it is now. A press that opened a plugin draws its selection first and lights
// its path once what it holds has come in. `arrives`: the draw opens the item of the address, which
// comes into view in place of a match.
// Two clients compared both take the selected look; once a pair's tree is drawn, the other clients
// dim, and an open card lights its path on top.
function drawMap({ motion = "move", lightLater = false, arrives = false } = {}) {
  const { view, model, selected, pair } = onMap;
  if (!view) return Promise.resolve();
  const layout = layoutNow();
  onMap.layout = layout;
  const own = litFor(model, selected);
  const base = pair && onMap.held ? pairLit(model, pair) : new Set();
  const lit = new Set([...base, ...own]);
  const later = lightLater && own.size > 0;
  drawChip(chipFound(onMap.found));
  const drawn = view.draw(model, layout, { selected: own.size ? selected : null, chosen: new Set(pair || []), lit: later ? base : lit, found: foundOnMap(onMap.found), open: onMap.open, motion });
  if (later) drawn.then(() => onMap.view === view && onMap.selected === selected && drawMap());
  // A search whose matches are all out of sight scrolls to the first one, once.
  drawn.then(() => onMap.view === view && revealMatch("library", view.box, state.q, { scroll: !arrives }), () => {});
  // A block dragged while the map draws again stays with the pointer.
  if (onMap.drag) follow(onMap);
  return drawn;
}

// The map's layout as it is now: the plugin that is open and the pages turned, always wide.
const layoutNow = () => layoutTree(onMap.model, { open: onMap.open, pages: onMap.pages, spread: onMap.spread, narrow: false });

// Draw the map again; a selection the new layout hides is let go (which draws it).
function drawOrLetGo() {
  if (onMap.selected && !layoutNow().blocks.some((at) => at.id === onMap.selected)) letGo();
  else drawMap();
}

// A press on a plugin card (map-view calls it before pressBlock): the selected open plugin folds;
// any other opens in place of the one open.
function openPlugin(id) {
  if (waitingRows(id).length) return;
  onMap.folded = onMap.selected === id && onMap.open.has(id);
  onMap.unfolds = !onMap.folded && !onMap.open.has(id);
  if (onMap.folded) onMap.open = new Set();
  else if (onMap.unfolds) onMap.open = new Set([id]);
}

// A press on a plugin card's count opens it in place of the one open, or folds it, and nothing else.
// A selection the change hides is let go.
function foldPlugin(id) {
  onMap.open = onMap.open.has(id) ? new Set() : new Set([id]);
  drawOrLetGo();
}

// A press on a block. A stack opens or turns its group, and Collapse folds it. A press that folded
// a plugin, or a second press on the selected block, lets go. Any other block is selected: its
// path lights.
function pressBlock(id) {
  if (id.startsWith("stack:") || id.startsWith("collapse:")) {
    foldOnMap(id);
    return;
  }
  endWait();
  const { folded, unfolds } = onMap;
  onMap.folded = false;
  onMap.unfolds = false;
  const waiting = waitingRows(id);
  if (waiting.length) {
    takeOutWaiting(waiting);
    return;
  }
  // WebKit can leave focus on the page after a click. Give Details a card to return to
  // and let Tab start here when Details stay closed.
  onMap.view.node(id)?.focus({ preventScroll: true });
  if (id.startsWith("client:")) {
    pressClient(id);
    return;
  }
  if (folded || (onMap.selected === id && !unfolds)) {
    letGo();
    return;
  }
  const block = onMap.model.blocks.find((b) => b.id === id);
  if (!block) return;
  onMap.selected = id;
  drawMap({ lightLater: unfolds });
  tell(id);
}

// A press on a client (library-compare.js nextPair): a second client makes a pair with the one
// selected, a third takes the place of the one picked first, one of the two lets it go and the
// other stays selected alone. Else it selects or lets go as any block. A client not installed or
// not read is selected alone.
function pressClient(id) {
  const had = onMap.pair;
  const next = nextPair(had, onMap.selected, id, pairable);
  onMap.selected = next.selected;
  if (next.pair || had) {
    setCompare(next.pair);
    drawPair();
  } else drawMap();
  tell(next.selected || (next.pair ? "pair" : null));
}

// A press on a stack opens its group or turns its page, and Collapse folds the group (map.js
// foldStep). A turn says the caption to a screen reader. A selection the press hides is let go.
// Focus goes where focusAfter says.
function foldOnMap(id) {
  const step = foldStep(onMap.model, { spread: onMap.spread, pages: onMap.pages }, id);
  Object.assign(onMap, { spread: step.spread, pages: step.pages });
  if (step.words) say(step.words);
  drawOrLetGo();
  const next = onMap.layout && focusAfter(onMap.layout, id);
  if (next) onMap.view.node(next)?.focus({ preventScroll: true });
}

// The selection goes; Details then show the pair while one is on and the map shows (not once
// another page took its place).
function letGo() {
  onMap.selected = null;
  drawMap();
  tell(onMap.pair && mapShows() ? "pair" : null);
}

// The map is on the page now.
const mapShows = () => state.view === "library" && Boolean(onMap.view) && onMap.view.box.isConnected;

// The pair's Details closing (their Close, or Escape in them) lets the pair go, while the map shows
// with no card open. The map draws all again; Details are closing already.
export function letGoPair() {
  if (!onMap.pair || onMap.selected || !mapShows()) return;
  setCompare(null);
  drawPair();
}

// Escape, or a press on empty map: the open card goes first, then the pair.
function stepBack() {
  endWait();
  if (onMap.selected) letGo();
  else if (onMap.pair) {
    setCompare(null);
    drawPair();
    tell(null);
  }
}

// The tray rows of the adds that wait for a block ([] for none).
function waitingRows(id) {
  const block = onMap.model && onMap.model.blocks.find((b) => b.id === id);
  return (block && block.rows) || [];
}

// A press on a waiting add takes its rows out of the tray, but not while a change is written.
function takeOutWaiting(keys) {
  if (!busy.change) takeOut(keys).catch(reportError);
}

// The tray changed: the map draws its adds again in place, while it shows. Not while the change is
// applied: the page reads the result first.
onTray((t) => {
  if (t.phase === "applied" || !onMap.view || !onMap.answer || !onMap.view.box.isConnected) return;
  keepWhatShows(onMap.answer);
  drawMap();
});

// The Library's drags, by kind, as the engine hears them (map-drag.js): plugin cards and skill
// rows of the map, and rows of the add panel.
export const DRAGS = {
  item: { begin: beginItem, over: overItem, drop: dropItem },
  row: { still: true, begin: beginRow, over: overRow, drop: dropRow },
};

// A pointer goes down on a plugin card or a skill row (its count too): once it moves 5 px it drags
// onto a client, and the selection lets go. A press while a change is written, or while another
// project is read, does nothing here.
function pressItem(event) {
  if (event.button !== 0 || busy.change || pageWaits() || onMap.drag || !onMap.model) return;
  const node = event.target.closest("button.block, button.block-count");
  const block = node && onMap.model.blocks.find((b) => b.drags && [`block:${b.id}`, `count:${b.id}`].includes(node.dataset.focus));
  if (block) startDrag(event, block, "item", { hooks: DRAGS, map: onMap, onStart: () => onMap.selected && letGo() });
}

// The block and every client light, as a glance does, and the tip asks for a client.
function beginItem(drag) {
  const clients = onMap.model.blocks.filter((b) => b.kind === "client").map((b) => b.id);
  onMap.view.glance(new Set([drag.id, ...clients]));
  Object.assign(drag, { target: null, why: null });
  tipItem(drag);
}

// The pointer over a client, and not over Details or the dock: a client that can take the item
// lights, and a dashed wire runs from it to the block; one that cannot stays as it is and the tip
// says why. Off a client the light goes and the wire fades.
function overItem(drag) {
  aimClient(onMap, drag, covered(drag.at) ? null : pointOf(onMap, drag), (client) => whyNot(drag.block.item, client));
  tipItem(drag);
}

const addTo = (client) => `Add to ${CLIENT_NAMES[client.client]}`;
function tipItem(drag) {
  onMap.view.tip(aimWords(drag, addTo), { on: Boolean(drag.target && !drag.why) });
}

// Why `client` cannot take the item, first match wins; null when it can (the server may still
// refuse, and the bar says why). An add of it for that client in the tray says "Already in
// preview": with a project picked, one asked in that project; under All projects, any.
function whyNot(item, client) {
  const who = CLIENT_NAMES[client];
  if (item.kind === "plugin" && client === "cursor") return CURSOR_GETS;
  const has = (item.by || {})[client];
  if (has && has !== "via") return `Already in ${who}`;
  if (addsOf(item, tray.rows, state.project || null).some((add) => add.clients.includes(client))) return WAITS_ALREADY;
  if (!((item.can && item.can.add) || []).includes(client)) return (client !== "cursor" && item.can?.not_here?.[client]) || `${who} cannot get ${item.name}`;
  return null;
}

// A drop on a client that can take the item adds it there, into the project picked (one row, that
// client only); a drop on one that cannot shakes it. The block always comes home, so the drop
// is never taken.
function dropItem(drag, at) {
  const client = dropOnClient(onMap.view, drag, at);
  if (client) addToTray(addBody(drag.block.item, client.client), { note: addNote(drag.block.item, client.client) }).catch(reportError);
  return false;
}

// A press on a free row of the add panel (library-add.js gives its `item`, as the map's blocks
// have it, and its `node`) starts a drag onto a client, while the map shows. The same waits as a
// press on the map hold it back.
export function pressRow(event, row) {
  if (event.button !== 0 || busy.change || pageWaits() || onMap.drag || !onMap.model || !mapArea(onMap)) return;
  startDrag(event, { id: `row:${row.item.kind}:${row.item.name}`, name: row.item.name, ...row }, "row", { hooks: DRAGS, map: onMap, onStart: () => onMap.selected && letGo() });
}

// The row lifts (its ghost follows the pointer), and every client lights, as a glance does.
function beginRow(drag) {
  Object.assign(drag, liftGhost(drag.block.node), { target: null, why: null });
  onMap.view.glance(new Set(onMap.model.blocks.filter((b) => b.kind === "client").map((b) => b.id)));
}

// Over a client, and not over Details or the dock: a client that can take the item lights, the
// ghost takes the drop look and a dashed wire runs from the client to the pointer; the tip goes by
// the pointer. One that cannot stays as it is, and the tip says why.
function overRow(drag) {
  const { view } = onMap;
  moveGhost(drag);
  const point = covered(drag.at) ? null : pointOf(onMap, drag);
  const client = aimClient(onMap, drag, point, (id) => whyNot(drag.block.item, id), { wire: false });
  const on = Boolean(client && !drag.why);
  drag.ghost.classList.toggle("over", on);
  if (on) view.wire(client.id, point);
  else view.unwire();
  if (!point) {
    view.untip();
    return;
  }
  view.tip(aimWords(drag, addTo), { on, at: point });
}

// A drop on a client that can take the item adds it there, into the project picked (one row, that
// client only); one on a client that cannot shakes it. The ghost always flies back onto its row.
function dropRow(drag, at) {
  dropItem(drag, at);
  flyGhost(drag, null);
  return false;
}
