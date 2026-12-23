// Page state, data cache and navigation. The URL hash keeps the state, so links and Back work:
// #library?kind=plugin&show=<mine|diff>&attention=1&view=<map|list>&project=<id>&q=<text>&sel=<kind>:<name>&task=<id>&compare=<client>,<client>
import { getJson, query } from "./api.js";
import { transition } from "./motion.js";
import { afterPress } from "./press.js";
import { TASKS } from "./words.js";

const VIEWS = ["overview", "library", "kits", "context", "gateway", "changes", "agents"];
// Places the Library replaced: they open it on what is installed.
const OLD_VIEWS = ["map", "discover"];
// The List shows what is installed, or only what differs between the clients. An old New or All
// gives way to the add panel: it opens on what is installed.
const SHOWS = ["mine", "diff"];
// The places with a Map and a List. The address keeps the choice as `view=map|list`; the state
// keeps it as `mode`, because `view` names the place.
const MODE_PLACES = ["gateway", "library"];
const MODES = ["map", "list"];
// An old Library address names a kind and no view (`#library?kind=hook`): the Library had one
// table then. Each kind now lives here: MCP servers on the Gateway's List, hooks and marketplaces on
// the Library's map, the rest on its List. The Library shows plugins and skills: its kind is always
// "plugin". An old Instructions address (`kind=instructions`) opens it on its List.
const OLD_KINDS = { mcp_server: { view: "gateway", mode: "list" }, hook: { mode: "map" }, marketplace: { mode: "map" } };
// The kinds of item the address can select: `sel=mcp_server:github`, `sel=tool:github/push_files`,
// `sel=client:codex`, `sel=group:outside` (a map's group block, its id without `group:`), and
// `sel=direct:pencil`: a server's entries outside the gateway, also when the gateway holds a
// server of the same name (an Overview card about entries an app wrote back). On the Library's map
// also `sel=part:superpowers@demo-market/commands/ship`, what a plugin holds, and
// `sel=built_in:<name>`, a skill built into Codex.
const SEL_KINDS = ["mcp_server", "direct", "plugin", "skill", "hook", "marketplace", "tool", "client", "group", "part", "built_in"];
// `selected` is the item picked on any page, { kind, name }, or null. `mode`: "map", "list" or
// "" (no choice). `chat`: on Context, the id of a chat picked from the chat menu ("" for the
// default chat); a look, kept only in the address. `compare`: on the Library, the two clients
// compared on its map, "<id>,<id>" in the order picked, or "". It is never a selection. `task`: on the
// Library's map, the kind of work its skills are kept to (an id from TASKS, or "other"), or "".
// While a pair or a task is on, the map's open item is not in `selected` or the address.
export const state = {
  view: "overview", kind: "plugin", show: "mine", category: "", attention: false, mode: "", project: "", q: "", selected: null, chat: "", compare: "", task: "",
};

// What a page shows: the choice in the address, else its map, at any size: big groups fold into
// stacks there.
export function viewMode(s) {
  return s.mode || "map";
}

// Map or List, as the Gateway page drew it last ("" before it drew either): Details and the
// effect of an Apply ask which one shows.
export const gatewayShows = { mode: "" };
// The same for the Library.
export const libraryShows = { mode: "" };

// A change is being applied or undone: live rescans wait so the result can morph in.
export const busy = { change: false };
let idleListener = () => {};
export function onIdle(fn) { idleListener = fn; }
// `fn()` each time a change starts or stops being written. Returns the way to stop.
const busyListeners = new Set();
export function onBusy(fn) {
  busyListeners.add(fn);
  return () => busyListeners.delete(fn);
}
export function setBusy(value) {
  busy.change = value;
  // A drawing that breaks must not stop the change.
  for (const fn of [...busyListeners]) {
    try { fn(); } catch (error) { console.error(error); }
  }
  if (!value) idleListener();
}
// When the last full reload started, so a skipped rescan can tell whether it was covered;
// when the last reload with no failed read ended, and whether the latest one had a failure.
// `reloadStart`: which start (readStarts) the last full reload was.
export const freshness = { reloadStartedAt: 0, reloadStart: 0, lastGoodRead: null, lastReadFailed: false };
// scope: the project each read was for. readAt: when the last read that worked began (an answer
// that began before a change was applied may not show it yet).
// errorScope: the project each failed read was for.
// contextChat: the chat (`state.chat`) the Context answer shown was read for.
export const data = {
  clients: null, projects: null, overview: null, map: null, gateway: null, changes: null, context: null, contextChat: "", setupServer: null, libraryMap: null,
  progress: null, // where the first scan is, from /api/progress and its events
  demo: null, // `kitden demo` (/api/about): no catalog and no download is offered; null until it is known
  errors: {}, scope: {}, readAt: {}, errorScope: {},
};

// A project's data only while that project is shown, so another project's data never shows.
// A project no longer on the list shows none.
export function current(name) {
  return data.scope[name] === state.project && !projectGone() ? data[name] : null;
}

// The picked project is no longer on the list Kitden read. It stays picked, and the page says
// so: it is never silently swapped for All projects.
export function projectGone() {
  return Boolean(state.project) && data.projects !== null && !data.projects.some((p) => p.id === state.project);
}

// The row a folded entry went into (a worktree into its main checkout, a link into its target),
// or null: for "" and for an id no row folded.
export function foldedInto(projects, id) {
  if (!id) return null;
  const row = (projects || []).find((p) => (p.folded || []).includes(id));
  return row ? row.id : null;
}

// The same for a failed read: another project's error is not this project's.
export function currentError(name) {
  return data.errorScope[name] === state.project ? data.errors[name] || null : null;
}

let renderPlace = () => {};
export function setRenderer(fn) { renderPlace = fn; }
export function render() { renderPlace(); }

// What app.js does once another project is picked: close Details, read the project, draw it.
let readProject = async () => {};
export function setSwitcher(fn) { readProject = fn; }

// Pick another project (All projects is ""). The selection goes, the address gets a new entry so
// Back returns, and the page reads the new project. It is done when that read is.
export async function switchProject(id) {
  if (id === state.project) return;
  overMap = null;
  setState({ project: id, selected: null, chat: "" });
  await readProject();
}

// "mcp_server:github" as { kind, name }: a known kind, then a name that is not empty (it may hold
// ":" too). Anything else is null.
export function parseSel(text) {
  const [kind, ...rest] = String(text || "").split(":");
  const name = rest.join(":");
  return SEL_KINDS.includes(kind) && name ? { kind, name } : null;
}

export function selFor(selected) {
  return selected ? `${selected.kind}:${selected.name}` : "";
}

// A selected tool's name, "github/push_files", as { server, tool }: split at the first "/", so a
// tool name may hold "/" too. Null without both parts.
export function toolSel(name) {
  const text = String(name || "");
  const at = text.indexOf("/");
  return at > 0 && at < text.length - 1 ? { server: text.slice(0, at), tool: text.slice(at + 1) } : null;
}

export function sameSel(a, b) {
  return selFor(a) === selFor(b);
}

// The clients a pair can name.
const CLIENT_IDS = ["claude_code", "codex", "cursor"];

// Two different known client ids as "a,b"; else "".
function pairText(ids) {
  const [a, b, ...rest] = ids;
  return !rest.length && CLIENT_IDS.includes(a) && CLIENT_IDS.includes(b) && a !== b ? `${a},${b}` : "";
}

// A known task id, or "other" (a skill with no kind), else "".
const taskText = (id) => (id === "other" || TASKS.some(([known]) => known === id) ? id : "");

// Old #map and #discover addresses open the Library on "Installed" and "New"; the Load
// map's "Needs attention" filter (only=problems) carries over.
export function parseHash(hash) {
  const [place, rest] = String(hash || "").replace(/^#/, "").split("?");
  const params = new URLSearchParams(rest || "");
  const old = OLD_VIEWS.includes(place);
  const show = params.get("show");
  const moved = oldLibraryLink(place, params);
  const view = moved ? moved.view || "library" : old ? "library" : VIEWS.includes(place) ? place : "overview";
  const mode = moved ? moved.mode : params.get("view");
  // Two clients are compared, and a task kept, on the map only, never on the List.
  const comparing = view === "library" && mode !== "list";
  const compare = comparing ? pairText(String(params.get("compare") || "").split(",")) : "";
  const task = comparing ? taskText(params.get("task")) : "";
  return {
    view,
    kind: "plugin",
    show: !old && SHOWS.includes(show) ? show : "mine",
    category: params.get("category") || "",
    attention: params.get("attention") === "1" || (place === "map" && params.get("only") === "problems"),
    mode: MODE_PLACES.includes(view) && MODES.includes(mode) ? mode : "",
    project: params.get("project") || "",
    q: params.get("q") || "",
    // An item is not named beside a pair or a task.
    selected: compare || task ? null : parseSel(params.get("sel")),
    chat: view === "context" ? params.get("chat") || "" : "",
    compare,
    task,
  };
}

// Where an old Library address (oldLibraryLink above) lands, or null for any other address.
function oldLibraryLink(place, params) {
  if (place !== "library" || !params.get("kind") || params.get("view")) return null;
  return OLD_KINDS[params.get("kind")] || { mode: "list" };
}

// An address that is an old one, or names an item beside a pair or a task (parseHash drops it): the
// page writes its new form in its place.
export function isOldAddress(hash) {
  const [place, rest] = String(hash || "").replace(/^#/, "").split("?");
  const params = new URLSearchParams(rest || "");
  const { compare, task } = parseHash(hash);
  return Boolean(OLD_VIEWS.includes(place) || oldLibraryLink(place, params) || ((compare || task) && parseSel(params.get("sel"))));
}

// The Library's address reads back as it is: a kind with no view is an old address, so the kind
// is written only with the List.
export function hashFor(s) {
  const library = s.view === "library" ? libraryWords(s) : {};
  const mode = MODE_PLACES.includes(s.view) ? s.mode || "" : "";
  const chat = s.view === "context" ? s.chat || "" : "";
  const words = query({ ...library, view: mode, project: s.project, chat, q: s.q, sel: selFor(s.selected), task: s.view === "library" && s.mode !== "list" ? s.task || "" : "" });
  // The pair holds only known ids, so its comma is written as it is.
  const compare = s.view === "library" && s.compare ? `${words ? "&" : "?"}compare=${s.compare}` : "";
  return `#${s.view}${words}${compare}`;
}

function libraryWords(s) {
  return { kind: s.mode === "list" ? s.kind : "", show: s.show === "mine" ? "" : s.show, category: s.category, attention: s.attention ? "1" : "" };
}

// A new place or project gets its own history entry, so Back returns to it; filters
// and search only replace the current one.
function writeHash(addEntry = false) {
  try {
    if (addEntry) history.pushState(null, "", hashFor(state));
    else history.replaceState(null, "", hashFor(state));
  } catch { /* not a normal page */ }
}

// A place change keeps the rail and the top bar still. The Gateway rises on its own (head, then its
// map or List), so its change only fades the old page out (style.css).
// The Library's map rises the same way; its List does not.
const onLibraryMap = (s) => (s.view === "library" && s.mode !== "list");
const RISES_ON_ITS_OWN = (s) => s.view === "gateway" || onLibraryMap(s);
// Each change of place counts here, so work a page began can tell the person left it, also when
// they came back before it ended (context.js: a comparison on its way).
export const visits = { n: 0 };

function show(moving) {
  if (moving) visits.n += 1;
  if (moving) transition(() => { renderPlace(); document.getElementById("content").scrollTop = 0; }, RISES_ON_ITS_OWN(state) ? "map-entrance" : "place-change");
  else renderPlace();
  if (moving && state.view === "library") openLibraryMap();
  if (moving && state.view === "context") openContext();
}

// A place opened with a selection (goTo, Back, Forward or a link) opens that item's Details once,
// when the place has drawn it. Any other change of place or filter opens nothing, and a panel the
// person opens first drops it (panel.js).
export const arrival = { pending: false };

// The selection to open now, or null. It is used up either way, so a redraw never opens Details
// again and takes the focus.
export function takeArrival() {
  const selected = arrival.pending ? state.selected : null;
  arrival.pending = false;
  return selected;
}

// Change place or filters. The selection stays for the next page (over the Library's map too, see
// place() below), but nothing opens.
export function go(view, params = {}) {
  arrival.pending = false;
  place(view, params);
}

// The Library choice that shows a selected item: its kind (place() turns it into the Library's,
// or the Gateway for an MCP server), under Installed, no search, on the map.
export function libraryChoice(selected) {
  return { kind: selected.kind, show: "mine", category: "", attention: false, q: "", mode: "" };
}

// Open a place with an item selected; the place opens its Details. The project stays, unless
// `project` names another one: it is switched to and read first. `mode` picks Map or List there.
export async function goTo(view, selected, { project, mode } = {}) {
  if (project !== undefined && project !== state.project) await switchProject(project);
  arrival.pending = Boolean(selected);
  place(view, { selected, ...(view === "library" && selected ? libraryChoice(selected) : {}), ...(mode ? { mode } : {}) });
}

// The item of the page the person came to the Library's map from, or null. Another address or
// project drops it.
let overMap = null;

// Place changes cross-fade; filter changes are instant. The Map or List choice belongs to its
// place: another place starts without one, unless `params` brings one. A switch between Map and
// List gets its own history entry, so Back switches back. Leaving the Library clears the
// pair it compares. The item open on the Library's map is that map's own: it goes to no other page,
// and the map takes only the item its link names. The item of the page before the map steps over
// it: the next page has it again, unless its link names one.
function place(view, params) {
  ({ view, params } = newPlace(view, params));
  const moving = view !== state.view;
  const newProject = params.project !== undefined && params.project !== state.project;
  const newMode = params.mode !== undefined && params.mode !== state.mode;
  if (moving) {
    const toMap = onLibraryMap({ view, mode: params.mode });
    const before = state.selected;
    if (onLibraryMap(state)) state.selected = overMap;
    else if (toMap) state.selected = null;
    overMap = toMap ? before : null;
  }
  Object.assign(state, { view }, moving ? { mode: "", chat: "", compare: "", task: "" } : {}, params);
  if (state.mode === "list") state.task = "";
  writeHash(moving || newProject || newMode);
  show(moving);
}

// Where a place change lands: the Library's MCP servers are on the Gateway's List now, and any
// other kind opens the Library.
function newPlace(view, params) {
  if (view !== "library" || params.kind === undefined) return { view, params };
  if (params.kind === "mcp_server") return { view: "gateway", params: { ...params, kind: "plugin", mode: "list" } };
  return { view, params: { ...params, kind: "plugin" } };
}

// A new project, or another chat picked on Context, gets its own history entry.
export function setState(params) {
  const newProject = params.project !== undefined && params.project !== state.project;
  const newChat = params.chat !== undefined && params.chat !== state.chat;
  Object.assign(state, params);
  writeHash(newProject || newChat);
}

// The chat in the address is not one Context can show (deleted, or never one): the address loses
// it, with no new history entry.
export function dropChat() {
  state.chat = "";
  writeHash(false);
}

// Back, Forward or an edited address: take the state from the address without a new entry. Its
// selection opens as an arrival does.
function followAddress(next, { draw = true } = {}) {
  const moving = next.view !== state.view;
  overMap = null;
  Object.assign(state, next);
  arrival.pending = Boolean(next.selected);
  if (draw) show(moving);
}

// What an address says besides its search words, Map or List and its selection.
const ADDRESS_FIELDS = ["view", "project", "kind", "show", "category", "attention", "chat", "compare", "task"];

// Whether `next` (parseHash) is what is shown now, whatever the search words. No view is the Map.
export function samePlace(next) {
  return ADDRESS_FIELDS.every((key) => next[key] === state[key]) && viewMode(next) === viewMode(state) && sameSel(next.selected, state.selected);
}

// The same from the address itself. Null for one that is not a page (like the skip link's
// #main); an address with no place is the Overview. Else whether it is the state shown already, whether the project changed, and whether
// that is a project switch in place: on the Gateway, staying there, the page is drawn once the
// project is read (app.js refreshForProject), not before. An old #map or #discover address opens
// the Library and the address says so.
// `before(next)` runs first, with the old state still there, when the address is another one.
export function followHash(hash, { before } = {}) {
  const view = String(hash || "").replace(/^#/, "").split("?")[0];
  const old = isOldAddress(hash);
  // The first page's address has no place: it is the Overview (parseHash).
  if (view && !VIEWS.includes(view) && !OLD_VIEWS.includes(view)) return null;
  const next = parseHash(hash);
  const same = samePlace(next) && next.q === state.q && next.mode === state.mode;
  if (!same && before) before(next);
  const newProject = next.project !== state.project;
  // Another chat on Context: the page reads it again (app.js).
  const newChat = next.chat !== state.chat;
  const inPlace = !same && newProject && next.view === "gateway" && state.view === "gateway";
  if (!same) followAddress(next, { draw: !inPlace });
  if (old) setState({});
  return { same, newProject, inPlace, newChat };
}

export function projectPath() {
  const found = (data.projects || []).find((p) => p.id === state.project);
  return found ? found.path : "";
}

// A read for a project (scope) is dropped if another project is shown by the time it answers, or
// if `outdated()` says a newer read has begun. It says whether its answer was taken.
async function guarded(name, url, apply, scope, outdated = () => false) {
  const notShown = () => (scope !== undefined && scope !== state.project) || outdated();
  const began = Date.now();
  try {
    const value = await getJson(url);
    if (notShown()) return false;
    apply(value);
    data.scope[name] = scope;
    data.readAt[name] = began;
    delete data.errors[name];
    delete data.errorScope[name];
    return true;
  } catch (error) {
    if (notShown()) return false;
    data.errors[name] = error;
    data.errorScope[name] = scope;
    return false;
  }
}

// The shared read while it runs: a read for the picked project waits for it, to learn whether
// the project is still on the list.
let sharedRead = null;

// A link saved with a folded entry's id opens the row it folded into, as soon as the list is in,
// so no later read asks for the old id. The address is replaced: Back does not return to it.
function takeProjects(rows) {
  data.projects = rows;
  const row = foldedInto(rows, state.project);
  if (row === null) return;
  state.project = row;
  writeHash(false);
}

export async function loadShared() {
  const read = Promise.all([
    guarded("clients", "/api/clients", (v) => { data.clients = v; }),
    guarded("projects", "/api/projects", takeProjects),
    guarded("changes", "/api/changes", (v) => { data.changes = v; }),
  ]);
  sharedRead = read;
  await read;
  if (sharedRead === read) sharedRead = null;
}

// The Changes list alone, read again (Check a new chat, after its answer).
export function loadChanges() {
  return guarded("changes", "/api/changes", (v) => { data.changes = v; });
}

// Run `read` once a shared read that is running has answered (at once when none runs), and
// not at all for a project no longer on the list.
export function afterShared(read) {
  const run = () => (projectGone() ? undefined : read());
  return sharedRead ? sharedRead.then(run) : Promise.resolve(run());
}

// One search box for the setup (02-R03): where a search goes from the `view` shown. The Library
// and the Gateway search themselves; while the page shown finds nothing of that name and the other
// does (a server, a tool; a plugin, a skill, a marketplace), the search goes there. Any other
// place sends it where the name is, the Library first. What Kitden has not read yet matches
// nothing, so the search stays (readForSearch reads it), and so does what was read for another
// project than the one picked.
const readHere = (name) => Boolean(data[name]) && data.scope[name] === state.project;
function hits(place, words) {
  const has = (name) => String(name || "").toLowerCase().includes(words);
  if (place === "library") {
    const map = readHere("libraryMap") ? data.libraryMap : null;
    if (!map) return null;
    // A plugin's own skills, commands and agents are in `inside`, by kind.
    return (map.groups || []).some((g) => has(g.name) || (g.items || []).some((i) => has(i.name) || Object.values(i.inside || {}).flat().some(has)));
  }
  const view = readHere("gateway") ? data.gateway : null;
  if (!view) return null;
  const outside = Object.values(view.groups || {}).flat();
  const held = (view.gateways || []).flatMap((g) => g.servers || []);
  return outside.some((row) => has(row.name)) || held.some((s) => has(s.name) || (s.tool_list || []).some((t) => has(t.name)));
}
export function searchPlace(view, q) {
  const words = String(q || "").trim().toLowerCase();
  const own = view === "library" || view === "gateway";
  if (!words) return view;
  if (!own) return hits("library", words) === false && hits("gateway", words) ? "gateway" : "library";
  const other = view === "library" ? "gateway" : "library";
  return hits(view, words) === false && hits(other, words) ? other : view;
}
// What a search looks in, read for the picked project if it is not yet. Resolves when both are.
// The Library's map joins a read that runs (a second one would undo the Library's own, Lantern on
// #239).
export function readForSearch() {
  const library = readHere("libraryMap") || readLibraryMap();
  return Promise.all([readHere("gateway") || loadGateway(), library]).catch(() => {});
}

export async function loadOverview() {
  const { project } = state;
  await guarded("overview", `/api/overview${query({ project })}`, (v) => { data.overview = v; }, project);
}

export async function loadMap() {
  const { project } = state;
  await guarded("map", `/api/map${query({ project })}`, (v) => { data.map = v; }, project);
}

// The tray's skill states not applied yet (client -> skill name -> state), so Context can show
// the estimate after Apply; context.js gives it. Null or empty: none.
let contextDraft = () => null;
export function setContextDraft(fn) { contextDraft = fn; }
let contextReads = 0;

// What each client's last chat sent, read from the chat logs: only while Context shows (reload)
// and when it opens (openContext). An answer to an older read is dropped.
export async function loadContext() {
  const { project, chat } = state;
  const found = contextDraft();
  const draft = found && Object.keys(found).length ? JSON.stringify(found) : "";
  const read = ++contextReads;
  await guarded("context", `/api/context${query({ project, chat, draft })}`, (v) => { data.context = v; data.contextChat = chat; }, project, () => read !== contextReads);
}

// The chat menu's rows for a client: read only when the menu opens, so opening the page costs
// nothing more.
export function loadChats(client, project = state.project) {
  return getJson(`/api/chats${query({ project, client })}`);
}

async function loadGateway() {
  const { project } = state;
  await guarded("gateway", `/api/gateway-view${query({ project })}`, (v) => { data.gateway = v; }, project);
  markGatewayData();
}

// A performance mark for the map probe (Part 4.1): both reads the Gateway draws from have
// answered, once per page load.
function markGatewayData() {
  if (data.gateway && data.setupServer && !performance.getEntriesByName("kitden:gateway-data").length) {
    performance.mark("kitden:gateway-data");
  }
}

// The Library's map is read only while the Library shows (reload) and when it opens. `fresh`: no
// reload ran without it since it was last read, and the read worked. `turn` counts the reads and
// the reloads that skip it: an answer to an older turn is dropped, so it never replaces or marks
// newer data.
// `at`: when the read whose answer is kept began (performance.now()).
const libraryMapRead = { fresh: false, running: null, turn: 0, at: -1 };
const LIBRARY_READS = ["libraryMap"];

export async function loadLibraryMap() {
  const { project } = state;
  const turn = ++libraryMapRead.turn;
  const outdated = () => turn !== libraryMapRead.turn;
  const began = performance.now();
  const worked = await guarded("libraryMap", `/api/library-map${query({ project })}`, (v) => { data.libraryMap = v; libraryMapRead.at = began; }, project, outdated);
  if (!outdated()) libraryMapRead.fresh = worked;
}

// The Library's map of the project shown, read since the last reload began; else null.
export function libraryMapNow() {
  return libraryMapRead.at >= freshness.reloadStartedAt ? current("libraryMap") : null;
}

// Read the Library's map when it may be out of date (one read at a time); null when it is not.
export function readLibraryMap() {
  if (libraryMapRead.fresh && LIBRARY_READS.every((name) => current(name))) return null;
  if (!libraryMapRead.running) {
    const read = afterShared(loadLibraryMap).finally(() => { if (libraryMapRead.running === read) libraryMapRead.running = null; });
    libraryMapRead.running = read;
  }
  return libraryMapRead.running;
}

// Keep the Library map to one kind of work (an id from TASKS, or "other"), or all with "" or null. Like a
// selection, it replaces the address entry.
export function setTask(id) {
  state.task = taskText(id);
  if (state.task) dropSelected();
  writeHash(false);
}

// A pair or a task that comes takes the item out of the address, also one that waits to open.
function dropSelected() {
  state.selected = null;
  arrival.pending = false;
}

// The two clients compared on the Library's map, as their map block ids, or null.
export function comparePair() {
  return state.compare ? state.compare.split(",").map((id) => `client:${id}`) : null;
}

// Compare two clients (their map block ids), or stop with null. Each press replaces the address
// entry, as a selection does.
export function setCompare(pair) {
  state.compare = pair ? pairText(pair.map((id) => String(id).replace(/^client:/, ""))) : "";
  if (state.compare) dropSelected();
  writeHash(false);
}

// The answer for the pair: what the two clients do not have the same, from the List's Differences
// with every other client left out. One answer is kept, for one project and pair. `at`: when its
// read began (performance.now()); `running`: a read on its way, for `runningKey`, begun at
// `runningAt`.
const compareRead = { key: null, answer: null, at: -1, running: null, runningKey: null, runningAt: -1 };
const compareKey = () => `${state.project}\n${state.compare}`;

// The kept answer when it is for the pair and project shown, whatever its age; else null.
export function compareNow() {
  return state.compare && compareRead.key === compareKey() ? compareRead.answer : null;
}

// Read the answer for the pair shown. The kept one is used while no reload began since its read
// did; a read on its way for the same pair is joined. An answer that comes once another pair or
// project shows resolves null and is not kept. Before the clients are read it asks nothing: it
// could not leave the others out.
export function loadCompare() {
  const key = compareKey();
  if (!state.compare || !data.clients) return Promise.resolve(null);
  if (compareRead.key === key && compareRead.at >= freshness.reloadStartedAt) return Promise.resolve(compareRead.answer);
  if (compareRead.running && compareRead.runningKey === key && compareRead.runningAt >= freshness.reloadStartedAt) return compareRead.running;
  const ids = state.compare.split(",");
  const hidden = (data.clients || []).map((c) => c.id).filter((id) => !ids.includes(id)).join(",");
  const began = performance.now();
  const gone = () => compareKey() !== key;
  const read = getJson(`/api/library-list${query({ show: "diff", project: state.project, hidden, pair: 1 })}`).then((answer) => {
    if (gone()) return null;
    // A newer read for the same pair answered first: its answer stays.
    if (compareRead.key === key && compareRead.at > began) return compareRead.answer;
    Object.assign(compareRead, { key, answer, at: began });
    return answer;
  }, (error) => {
    if (gone()) return null;
    throw error;
  }).finally(() => { if (compareRead.running === read) compareRead.running = null; });
  Object.assign(compareRead, { running: read, runningKey: key, runningAt: began });
  return read;
}

// Context opens: the chat logs are read again, and the page is drawn again with the answer while
// Context still shows.
// The Library's map is read with it: a plugin's group offers the Library's own switches.
function openContext() {
  afterShared(() => Promise.all([loadContext(), readLibraryMap()])).then(() => afterPress(() => { if (state.view === "context") renderPlace(); })).catch((error) => console.error(error));
}

// The Library opens: a map that may be out of date is read, and the page is drawn again with the
// answer while the Library still shows.
function openLibraryMap() {
  const read = readLibraryMap();
  if (read) read.then(() => afterPress(() => { if (state.view === "library") renderPlace(); })).catch((error) => console.error(error));
}

async function loadSetupServer() {
  await guarded("setupServer", "/api/setup-server", (v) => { data.setupServer = v; });
  markGatewayData();
}

// On the first load, a place draws as soon as what it shows is read, without waiting for the
// rest: the Overview's read of the chat logs can take seconds, and the Gateway showed its
// skeleton all that time. Later reloads draw once, at the end, as before.
const PLACE_READS = { gateway: ["gateway", "setupServer"], overview: ["overview"], kits: ["projects", "clients"] };
let firstLoad = true;

function drawWhenRead() {
  let drawn = false;
  return () => {
    const needs = PLACE_READS[state.view];
    if (!firstLoad || drawn || !needs || !needs.every((name) => data[name])) return;
    drawn = true;
    afterPress(renderPlace);
  };
}

// `fn(start)` after each read of everything (reload), with which start (readStarts) it was: the
// Kits page and a Kit review (kit-share.js) then know that their answers are older than the setup.
const readListeners = new Set();
export function onRead(fn) {
  readListeners.add(fn);
  return () => readListeners.delete(fn);
}

// `fn(start)` as a scan or a read of everything starts: a Kit review on screen is then older than the
// setup (kit-share.js kitReview), before the read ends. `start` counts them, 1 for the first: they go
// by the order of the calls, not by a clock that may tie.
const startListeners = new Set();
export function onReadStart(fn) {
  startListeners.add(fn);
  return () => startListeners.delete(fn);
}
let starts = 0;
export function readStarts() {
  const start = ++starts;
  for (const fn of [...startListeners]) fn(start);
  return start;
}

// Whether a scan runs (app.js): `asked`, the Rescan button's request is out; `running`, the server
// said that one started and not yet that it ended. A read meanwhile may still show the setup before
// it. After each of them ends, everything is read again. Both can miss a scan while the event stream
// is closed, so the Kit's file goes by what its own answer says of the scans (kit-share.js), and these
// only show the wait early.
export const scan = { asked: false, running: false };

// Everything the current place shows, after a scan or a change (the Library's map only on the
// Library). Nothing is read for a project no longer on the list.
export async function reload() {
  freshness.reloadStartedAt = performance.now();
  const start = readStarts();
  freshness.reloadStart = start;
  await loadShared();
  const library = state.view === "library";
  // Context draws a plugin's switches from the Library's map, so it reads that map too.
  const maps = library || state.view === "context";
  // Context is read again only while it shows; elsewhere its old read goes, so the Library's
  // Details, which read it too, ask for a fresh one and never say what an Apply changed.
  if (state.view !== "context") data.context = null;
  if (!maps) Object.assign(libraryMapRead, { fresh: false, turn: libraryMapRead.turn + 1, running: null });
  const early = drawWhenRead();
  const reads = projectGone() ? [] : [loadOverview().then(early), loadMap(), loadGateway().then(early), ...(maps ? [loadLibraryMap()] : []), ...(state.view === "context" ? [loadContext()] : [])];
  await Promise.all([...reads, loadSetupServer().then(early)]);
  firstLoad = false;
  // The Library's map counts only while the Library shows: it is not read elsewhere.
  freshness.lastReadFailed = Object.keys(data.errors).some((name) => !LIBRARY_READS.includes(name) || state.view === "library");
  if (!freshness.lastReadFailed) freshness.lastGoodRead = Date.now();
  for (const fn of [...readListeners]) fn(start);
}

// A page's Retry reads everything again, so the rail's time and its note are right after it.
export async function retry() {
  await reload();
  await afterPress(render);
}
