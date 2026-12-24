// The Library's add panel (decisions "The add panel for plugins and skills", frame L4): the shared
// add panel (add-panel.js) with the plugins and skills the marketplaces on this computer offer
// (/api/library-offers) and an All · Plugins · Skills pill. A click adds a row, into the project
// picked or for all projects, to every client that can take it there and lacks it; a second click
// takes it out. A drag onto a client adds it there only (library-map.js). Nothing is written before
// the tray's Apply. Under the list, "Add a marketplace…".
import { addModes, openDiscovery } from "./discovery.js";
import { openAddPanel, readAgain } from "./add-panel.js";
import { getJson } from "./api.js";
import { button, plural, reportError } from "./dom.js";
import { addsOf, learnOffers, letGoLibraryMap, onLibraryAdd, pressRow } from "./library-map.js";
import { marketplaceForm, onlyNote } from "./offer.js";
import { byClientOrder, INSTALLERS } from "./parts.js";
import { afterPress } from "./press.js";
import { busy, current, currentError, data, libraryMapNow, onBusy, projectGone, readLibraryMap, render, state } from "./store.js";
import { addToTray, keyFor, onTray, takeOut, tray } from "./tray.js";

export const LIBRARY_ADD_TITLE = "Add a plugin or skill";
const FOOT = "Click to preview · drag onto a client";
// Cursor takes no plugin from here (library-map.js): the foot says so while Cursor is found. A plugin
// for one project does not reach Cursor, so it is said for all projects only.
const CURSOR_FOOT = "Cursor gets plugins through Claude Code";
const footWords = () => (!state.project && (data.clients || []).some((c) => c.id === "cursor" && c.status === "found") ? `${FOOT} · ${CURSOR_FOOT}` : FOOT);
const NO_MATCH = "No plugins or skills match.";
const NONE = "No marketplace on this computer offers a plugin or skill.";
const ADD_MARKETPLACE = "Add a marketplace…";
export const LIBRARY_STATUS = { added: "Added", every: "In every client", preview: "In preview" };
const PILL = [["all", "All"], ["plugin", "Plugins"], ["skill", "Skills"]];
const KIND_ICONS = { plugin: "puzzle", skill: "sparkles" };
const INSTALLS = { plugin: "plugin.install", skill: "skill.install" };
// The data-focus key of "+ Add" in the page header (map-page.js addHeadButton).
const ADD_KEY = "add:plugins";

// What the map says when it cannot be read (library-map.js), here with the panel's Try again.
export const MAP_UNREAD = "Could not load the library map.";

// The Library's map of the project picked, which says what that project has and can take. Null for
// All projects, and while there is no answer for this project.
const projectMap = () => (state.project ? current("libraryMap") : null);

// With a project picked, wait until its map is read: null, or why there is none. An answer that a
// newer read replaced is asked for again. A page that had no map draws the one that came.
async function mapUnread() {
  const had = projectMap();
  while (state.project && !projectGone()) {
    await readLibraryMap();
    if (projectMap()) {
      if (!had) afterPress(() => { if (state.view === "library") render(); });
      return null;
    }
    if (currentError("libraryMap")) break;
  }
  return state.project ? MAP_UNREAD : null;
}

// The clients that cannot take a plugin or a skill in the project picked, each with why.
const refusedHere = (kind) => projectMap()?.not_here?.[kind] || {};

// The clients that have it in the project picked: a skill by its name, its own or a plugin's part
// (not one built into Codex: that is another skill); a plugin by its id. None for All projects.
function holdsHere({ kind, id, name }) {
  const holders = new Set();
  for (const group of projectMap()?.groups || []) {
    for (const item of group.items || []) {
      const same = kind === "plugin" ? item.plugin === id : item.name === name && group.kind !== "built_in";
      if (item.kind === kind && same) {
        for (const [client, how] of Object.entries(item.by || {})) if (how !== "via") holders.add(client);
      }
      if (kind === "skill" && item.kind === "plugin") for (const client of item.skills?.parts?.[name]?.has || []) holders.add(client);
    }
  }
  return [...holders];
}

// The clients that have a row's item, as far as Kitden knows.
const holdersOf = (row) => [...new Set([...(row.installed || []), ...holdsHere(row)])];

// The clients with a route that lack a row's item, in column order.
function without(row) {
  const has = holdersOf(row);
  return Object.keys(row.routes || {}).filter((client) => !has.includes(client)).sort(byClientOrder);
}

// Of the clients that lack an item of this kind: those the project picked can add it to, and why
// not for the others.
function canOf(kind, clients) {
  const refused = refusedHere(kind);
  return {
    add: clients.filter((client) => !refused[client]),
    not_here: Object.fromEntries(clients.filter((client) => refused[client]).map((client) => [client, refused[client]])),
  };
}

// The clients a row adds to: those that can take it here and lack it, in column order.
const lacking = (row) => canOf(row.kind, without(row)).add;

const allOn = (clients) => Object.fromEntries(clients.map((client) => [client, "on"]));

// A row as the map's blocks have their item, for its drag and for the adds in the tray: the
// clients that have it are on, and of the ones it lacks, which can take it here.
function itemOf(row) {
  return { kind: row.kind, name: row.name, [row.kind]: row.id, by: allOn(holdersOf(row)), can: canOf(row.kind, without(row)) };
}

// A click's change: the row, into the project picked or for all projects, to every client that can
// take it there and lacks it (one tray row).
export function allBody(row) {
  const params = { [row.kind]: row.id };
  if (state.project) params.project = state.project;
  return { action: INSTALLS[row.kind], targets: lacking(row).map((client) => ({ client })), params };
}

// Its small line: what it is, and what Kitden read inside a plugin.
function lineOf(row) {
  if (row.kind !== "plugin") return "Skill";
  return row.count ? `Plugin · ${plural(row.count, row.unit, `${row.unit}s`)}` : "Plugin";
}

// The rows an Apply added since the page loaded, by the project they went into ("" for all) and
// their id, with the clients it added them to. A read that says none of those clients has it now
// (after an Undo) frees it.
const added = new Map();
const addedKey = (id, project = state.project) => `${project}|${id}`;
// The adds of an Apply that the page has not read again yet: they are added once the tray empties.
let applied = [];

// What a row says, first match wins: added by an Apply; refused by the server (its reason is the
// small line); nothing left to add, as the project picked cannot take it (why, for the first client
// that lacks it) or as every client has it; waiting in the tray; or nothing. `off`: greyed, with no
// click and no grip.
export function libraryRowWords(row, { inTray: waiting = false, added: done = new Map() } = {}) {
  const line = lineOf(row);
  if (done.has(addedKey(row.id))) return { status: LIBRARY_STATUS.added, off: true, line };
  const { add, not_here: refused } = canOf(row.kind, without(row));
  if (!add.length && !row.refusal) {
    const [why] = Object.values(refused);
    return why ? { status: "", off: true, line: why } : { status: LIBRARY_STATUS.every, off: true, line };
  }
  if (row.refusal) return { status: "", off: true, line: row.refusal };
  return { status: waiting ? LIBRARY_STATUS.preview : "", off: false, line };
}

async function readOffers() {
  try {
    const answer = await getJson("/api/library-offers");
    return Array.isArray(answer.offers) ? answer.offers : null;
  } catch {
    return null;
  }
}

// The rows, or null when they or the map of the project picked cannot be read.
async function readRows() {
  const [rows, unread] = await Promise.all([readOffers(), mapUnread()]);
  return unread ? null : rows;
}

// With a project picked, a map older than the last reload frees nothing.
function learn(rows) {
  learnOffers(rows);
  if (state.project && !libraryMapNow()) return;
  for (const row of rows || []) {
    const clients = added.get(addedKey(row.id));
    if (clients && !holdersOf(row).some((client) => clients.includes(client))) added.delete(addedKey(row.id));
  }
}

// The tray rows of the adds of a row that wait in the view shown (its project, or all projects),
// for any client.
const waiting = (row) => addsOf(itemOf(row), tray.rows, state.project).map((add) => add.key);

// The Library's panel (add-panel.js): its words, its rows and what a row does.
const LIBRARY = {
  type: "library-add",
  kicker: "Library",
  title: LIBRARY_ADD_TITLE,
  foot: footWords,
  noMatch: NO_MATCH,
  none: NONE,
  pill: PILL,
  addKey: ADD_KEY,
  status: { added: LIBRARY_STATUS.added, preview: LIBRARY_STATUS.preview },
  read: readRows,
  unread: () => (state.project && !projectMap() ? MAP_UNREAD : null),
  learn,
  letGo: letGoLibraryMap,
  words: (row, inTray) => libraryRowWords(row, { inTray, added }),
  icon: (row) => KIND_ICONS[row.kind],
  key: (row) => keyFor(allBody(row)),
  waits: (row) => waiting(row).length > 0,
  press: (row) => {
    const keys = waiting(row);
    return keys.length ? takeOut(keys) : addToTray(allBody(row), { note: onlyNote(state.project) });
  },
  drag: (event, row, node) => pressRow(event, { item: itemOf(row), node }),
  before: () => [addModes("local", () => openLibraryAdd(), () => openLocalLibraryAdd())],
  after: () => [button(ADD_MARKETPLACE, () => marketplaceForm({ back: ({ queued }) => queued && openLibraryAdd() }), "btn ghost small add-more")],
};

// Open the panel beside the map. `from` is the button that gets focus back when it closes,
// "+ Add" unless said. A catalog's result goes by its name: with a project picked, what that
// project has; under All projects, what the search said.
export function openLibraryAdd(options = {}) {
  letGoLibraryMap();
  if (options.from) options.from.focus({ preventScroll: true });
  const holds = (row) => (state.project ? holdsHere({ kind: row.kind, id: row.name, name: row.name }) : row.installed);
  return openDiscovery("all", { local: () => openLocalLibraryAdd(options), ready: mapUnread, holds, refused: refusedHere, drag: (event, row, clients, node) => {
    const has = holds(row);
    const lack = clients.filter((c) => (row.kind !== "plugin" || INSTALLERS.includes(c)) && !has.includes(c));
    const item = { kind: row.kind, name: row.name, [row.kind]: row.name, discovery: row.id, by: allOn(has), can: canOf(row.kind, lack) };
    pressRow(event, { item, node });
  } });
}

export function openLocalLibraryAdd(options = {}) {
  return openAddPanel(LIBRARY, options);
}

// "+ Add" in the page header, or the Add a plugin card, opens the panel. An Apply's adds
// say Added once the page has read the result (the tray empties after it), and an open panel
// reads the marketplaces again after every Apply or Undo.
export function initLibraryAdd() {
  onLibraryAdd((node) => openLibraryAdd({ from: node }));
  onTray((t) => {
    if (t.phase === "applied") {
      applied = t.rows.filter((row) => Object.values(INSTALLS).includes(row.body.action)).map((row) => row.body);
      return;
    }
    if (!applied.length) return;
    for (const body of applied) added.set(addedKey(body.params.plugin || body.params.skill, body.params.project || ""), body.targets.map((target) => target.client));
    applied = [];
    readAgain(LIBRARY).catch(reportError);
  });
  onBusy(() => busy.change || readAgain(LIBRARY).catch(reportError));
}
