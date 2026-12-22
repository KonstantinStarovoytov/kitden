// Library: what each client loads, as a Map (library-map.js) or a List. The List (spec 5.4, frame
// L3) has one row per source, then its plugins, skills and hooks; a plugin folds over what it
// holds. There is one column per client found on this computer, and a cell says On, Off, Via
// Claude Code, + Add, or nothing. The server builds the rows and cells (views/library.py
// library_list). A row opens the same Details as the map (library-details.js); a cell's "+ Add"
// only adds a row to the tray.
import { getJson, query } from "./api.js";
import { chooseButton, offLine, showChoice } from "./clients-choice.js";
import { addedWords, closeReview, draftOf, draftPicks, dropDraft, hasPicks, holdDraft, KIT_WHY, KIT_WORDS, kitAction, kitBlocked, kitLine, kitMotion, kitOffers, kitRows, onDraft, outWords, placeLine, placeStart, reviewDraft, rowButton, skippedNote, switchLine } from "./kit-draft.js";
import { KIT_ITEMS, openShare, SHARE, SHARE_TITLE } from "./kit-share.js";
import { clientsHere, startProject } from "./kits.js";
import { button, byKeys, el, focusTreeRow, gridCell, gridKeys, icon, joinWords, plural, treeRow } from "./dom.js";
import { LEDE, leaveLibraryMap, letGoLibraryMap, libraryDetails, libraryMode, libraryThing, pressLibraryAdd, renderLibraryMap, setListOnly } from "./library-map.js";
import { addHeadButton, headActions, glidePill, modeSwitch, switchedNow } from "./map-page.js";
import { CALM, afterDrawn, afterOldPage, animate, entrance, glide, reducedMotion, rise } from "./motion.js";
import { projectNote } from "./offer.js";
import { afterPress } from "./press.js";
import { closePanel, isPanelOpen, openInfo, panelState, previewButton, projectLabel, review } from "./panel.js";
import { filterByTask, fixedTasks, taskLabel, taskMenuRows, TASK_WORDS } from "./library-tasks.js";
import { kindPill } from "./add-panel.js";
import { banner, chatMenu, CLIENT_NAMES, flag, folderName, lookFor, mark, morphSocket, projectMenu, scopeBar, setHint, shownClients, skeleton, socket, sourceLines, staleNote } from "./parts.js";
import { afterShared, arrival, current, currentError, data, freshness, go, libraryMapNow, libraryShows, loadShared, projectPath, render, retry, sameSel, setState, state, switchProject, takeArrival, visits } from "./store.js";
import { say } from "./toast.js";
import { cellWaits, markedRows, onTray } from "./tray.js";

// What the List shows: what is installed, or only what differs between the clients.
const SHOW = [["mine", "Installed"], ["diff", "Differences"]];
const LIST_HINT = "One row per item, one column per client. Right opens a plugin, Enter opens Details.";
// The quiet word after a row's name, and after a part's: what kind of thing it is.
const KIND_WORDS = { skill: "Skill", hook: "Hook" };
const PART_WORDS = { skill: "Skill", command: "Command", agent: "Agent", hook: "Hook", mcp_server: "MCP server" };
// A client's column is this wide; the name takes the rest.
const CELL_W = 150;
const NO_DIFFERENCES = "No differences between your clients";
const ADD_MISSING = "Add missing plugins and skills…";
const ADD_WORDS = "Add plugins, skills or servers from the catalogs";
// An empty Library: what is missing, and where it comes from.
const NOTHING = ["No plugins or skills in any client", "Plugins and skills you add in Claude Code, Codex or Cursor will show up here."];
// Typing waits this long after the last key before asking the server.
const TYPING_MS = 200;
// A filter waits this long for its rows before it changes the page; a slower answer
// dims the old list while it waits, so a skeleton never flashes between two lists.
const SWAP_WAIT_MS = 300;
// Rows on screen that move when the list changes; the rest just appear.
const SETTLE_ROWS = 40;
const RISE_ROWS = 12;

// What each cell showed last time, so a change can morph from the old state to the new one.
let previousCells = {};
let morphNext = false;
export function morphOnNextRender() { morphNext = true; }

// A Details title: the source too when two rows share the name ("superpowers · cursor-public").
function rowTitle(row) {
  return row.same_name && row.source ? `${row.name} · ${row.source}` : row.name;
}

// What a cell's add asks the review for: that one client, and with scope "project" only the
// project picked at the top.
export function previewFor(add, client, scope = "all") {
  const params = add.action === "skill.install" ? { skill: add.skill }
    : add.action === "mcp.add" ? { item: add.item } : { plugin: add.plugin };
  if (scope === "project") params.project = state.project;
  return { action: add.action, targets: [{ client }], params };
}

// The review's note: a twin it would load as well, and in a project where the add goes: that
// project only, every project, or where the client keeps it instead (`project_hint`).
export function noteFor(add, project, scope = "all") {
  const where = scope === "project" ? `Adds to ${projectLabel(project)} only.`
    : project ? add.project_hint || projectNote(project) : null;
  return [add.warn, where].filter(Boolean).join(" ") || null;
}

// The two places an add with a project place can go, the project first (as the move choice).
export function addChoices() {
  return [
    { label: "Add to this project…", scope: "project", look: "btn primary" },
    { label: "Add for all projects…", scope: "all", look: "btn" },
  ];
}

// The two choices of an add that asks where it goes, as buttons. Each says "In preview" while
// its row waits in the tray, and takes no press then.
export function addChoiceButtons(add, client) {
  return addChoices().map((choice) => previewButton(choice.label, previewFor(add, client, choice.scope), {
    note: noteFor(add, state.project, choice.scope), look: choice.look,
  }));
}

// An add: in a project, one that can go into the project asks where first; a project's own
// skill goes into the project with no choice; any other goes to the tray at once.
export function startAdd(add, client, row) {
  if (add.project_only) {
    return review(previewFor(add, client, "project"), { note: noteFor(add, state.project, "project") });
  }
  if (!state.project || !add.project_place) {
    return review(previewFor(add, client), { note: noteFor(add, state.project) });
  }
  const folder = projectLabel(state.project);
  const body = el("div", "body");
  body.append(el("p", "muted", `${CLIENT_NAMES[client] || client} can load it in ${folder} only, or in all projects.`));
  // The primary button sits last, as the move choice draws it.
  openInfo("Add", rowTitle(row), body, addChoiceButtons(add, client).reverse());
  return null;
}

// What a screen reader hears for a cell's button: its words first, then what, from where (when
// names repeat) and to which client. In a project an add that asks where ends with "…"; a
// project's own skill names the project.
export function addName(row, client, add, project) {
  const name = row.same_name && row.source ? `${row.name} (${row.source})` : row.name;
  const what = { "+ Add skills": `Add skills from ${name}`, "+ Add the plugin": `Add the plugin with ${name}` }[add.label] || `Add ${name}`;
  const to = `${what} to ${CLIENT_NAMES[client] || client}`;
  if (add.project_only) return `${to} in ${projectLabel(project)}`;
  if (project && add.project_place) return `${to}…`;
  return `${to}${project ? " for all projects" : ""}`;
}

// A quiet line above the List: in a project, where an Add goes; only while an Add ("+") is in
// sight, in the rows drawn and the columns shown (`shown`: their ids, all when not given).
export function scopeLine(project, rows, shown = null) {
  if (!project) return null;
  const adds = rows.flatMap((r) => Object.entries(r.cells || {}).filter(([client]) => !shown || shown.includes(client)).map(([, c]) => c.add).filter(Boolean));
  if (!adds.length) return null;
  const own = "This project's own skills add into this project.";
  if (adds.length && adds.every((add) => add.project_only)) return own;
  const line = adds.some((add) => add.project_place)
    ? "An Add asks: this project, or all projects. Adds without that choice go to all projects."
    : "Adding puts an item in all projects.";
  return adds.some((add) => add.project_only) ? `${line} ${own}` : line;
}

// One cell: a button for the one action, a state, or nothing. An empty cell says why in its hover
// text, and a screen reader hears it.
export function cellNode(row, client) {
  const cell = row.cells[client];
  if (cell.add) {
    // "+" alone; the sentence is its hover, its focus tip and its spoken name. Differences, where
    // the cells are what you read, keeps the words ("+ Add skills").
    const words = addName(row, client, cell.add, state.project);
    const worded = state.show === "diff";
    const node = button(worded ? cell.add.label : "+", () => startAdd(cell.add, client, row), worded ? "btn small add" : "btn small add plus");
    node.setAttribute("aria-label", words);
    node.title = words;
    node.dataset.focus = `add:${row.key}:${client}`;
    watch(node, row, client);
    return node;
  }
  if (cell.state === "none") {
    const node = el("span", "socket s-none");
    node.append(el("span", "sr-only", cell.reason || "Not added"));
    // An empty cell with a reason shows a small mark, so its hover text can be found.
    if (cell.reason) {
      node.title = cellHint(cell);
      node.classList.add("has-why");
    }
    return node;
  }
  // Kept from the last good read of a file that now fails: a dashed dot, and the hover says when.
  const node = socket({ state: cell.state, where: cell.where, word: cell.word, label: cell.reason, stale: Boolean(cell.stale_at) });
  const hint = cellHint(cell);
  if (hint) node.title = hint;
  if ((cell.items || []).length || (row.plugin_items || []).length) watch(node, row, client);
  return node;
}

// A change that waits in the tray and touches this cell (tray.js cellWaits: a change to the row's
// item that reaches this client, its plugin's for a plugin's skill, or an add of it here): its
// dashed ring and "in preview", as the maps and the Gateway mark it. Marked in place when the
// tray changes.
const watched = new WeakMap();
function watch(node, row, client) {
  const items = [...Object.values(row.cells || {}).flatMap((one) => one.items || []), ...(row.plugin_items || [])];
  const cell = row.cells[client] || {};
  const add = cell.add ? (cell.add.skill ? { skill: cell.add.skill } : { plugin: cell.add.plugin }) : null;
  watched.set(node, { items, own: cell.items || [], add, client });
  node.dataset.waits = "";
  markWaiting(node);
}
function markWaiting(node) {
  const about = watched.get(node);
  if (!about) return;
  const marked = cellWaits(markedRows(), about);
  if (marked === Boolean(about.tag)) return;
  node.classList[marked ? "add" : "remove"]("pv");
  if (marked) node.append((about.tag = el("span", "row-wait", "in preview")));
  else {
    about.tag.remove();
    about.tag = null;
  }
}
onTray(() => {
  if (typeof document === "undefined") return;
  for (const node of document.querySelectorAll("#main [data-waits]")) markWaiting(node);
});

// A cell's hover text: where it applies (in full, where the cell may cut it), how the client
// gets the item, then why: "This project. Through Codex's folder. <reason>".
export function cellHint(cell) {
  return [cell.where, cell.route, cell.reason].filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join(". ");
}

// Columns hidden on this page. The choice stays in this browser only; a store that cannot be read
// means nothing is hidden. When it cannot be written (a private window), the choice is kept here,
// so "−" still works while the page is open.
const HIDDEN_KEY = "kitden-hidden-clients";
let hiddenHere = null;

export function hiddenClients() {
  if (hiddenHere) return [...hiddenHere];
  try {
    const list = JSON.parse(localStorage.getItem(HIDDEN_KEY));
    return Array.isArray(list) && list.every((id) => typeof id === "string") ? list : [];
  } catch {
    return [];
  }
}

export function setHidden(list) {
  try {
    localStorage.setItem(HIDDEN_KEY, JSON.stringify(list));
    hiddenHere = null;
  } catch {
    hiddenHere = [...list];
  }
}

// The question for the server, for the List shown or (`choice`) one about to show.
function asking(choice = state) {
  return {
    project: choice.project, kind: "plugin", show: choice.show === "diff" ? "diff" : "mine",
    q: choice.q, attention: Boolean(choice.attention),
    // Sorted, so the same choice made in another order is the same question.
    hidden: hiddenClients().sort().join(","),
  };
}

const cacheKey = () => JSON.stringify(asking());

// The last answer and what it was for. `at` is when its request was sent, so an answer asked for
// before a rescan or a change counts as old. A failed key is not asked again until the next reload.
let cache = { key: null, at: 0, readAt: 0, answer: null, asked: null, error: null, errorKey: null, failedAt: 0 };
let pending = null;
let timer = null;
let lastQ = null;
// Requests in the order they were sent: only the last one sent may change the cache.
let sent = 0;

function needsLoad(key) {
  const since = freshness.reloadStartedAt;
  if (pending && pending.key === key && pending.at >= since) return false;
  if (cache.errorKey === key && cache.failedAt >= since) return false;
  return !(cache.key === key && cache.at >= since);
}

// Ask the server (`asked`: the List shown unless given). A newer request wins: only the answer to
// the last request sent is kept, and never over a newer answer. `draw` redraws the page when the
// answer is in; a caller that draws itself passes false.
function load(asked = asking(), draw = true) {
  const key = JSON.stringify(asked);
  if (pending && pending.key === key && pending.at >= freshness.reloadStartedAt) {
    if (!draw) pending.draw = false;
    return pending.promise;
  }
  const at = performance.now();
  const order = ++sent;
  const latest = () => order === sent && at >= cache.at;
  lastQ = asked.q;
  const params = { ...asked, attention: asked.attention ? "1" : "" };
  const job = { key, at, draw };
  job.promise = getJson(`/api/library-list${query(params)}`).then(
    (answer) => {
      if (!latest()) return;
      cache = { key, at, readAt: Date.now(), answer, asked, error: null, errorKey: null, failedAt: 0 };
      // Back from Differences or a search can restore the map without a fresh read.
      if (key === plainKey()) Object.assign(plain, { key, at, answer });
    },
    (error) => { if (latest()) Object.assign(cache, { error, errorKey: key, failedAt: at }); },
  ).finally(() => {
    if (pending === job) pending = null;
    // The caller goes on with the answer; only the page's own draw waits for a press.
    afterPress(() => {
      if (job.draw && state.view === "library" && cacheKey() === key) render();
    });
  });
  pending = job;
  return job.promise;
}

// Typing waits until it stops; any other choice asks at once.
function schedule(key) {
  // The List waits on a read already on the way (one a place change gave up on after 300 ms, say):
  // that read draws it when its rows come in.
  if (pending && pending.key === key && pending.at >= freshness.reloadStartedAt) pending.draw = true;
  if (!needsLoad(key)) return;
  clearTimeout(timer);
  if (lastQ === null || lastQ === state.q) {
    load();
    return;
  }
  timer = setTimeout(() => { timer = null; if (state.view === "library") load(); }, TYPING_MS);
}

// The map's filter (library-map.js) reads the List's plain rows of the project shown: Installed,
// no search text, no Needs attention, every client (the map shows them all). While the List's own
// question is that one, the Library reads them itself as it opens and after a project change
// (app.js), and the map draws again when a read still on its way comes in. Else the map asks for
// them once, and keeps them apart, so the List keeps its own rows.
const plain = { key: null, at: -1, answer: null, running: null, failedKey: null, failedAt: -1 };
const plainAsking = () => ({ ...asking({ ...state, show: "mine", q: "", attention: false }), hidden: "" });
const plainKey = () => JSON.stringify(plainAsking());

// The plain rows when they are in, from the List's answer or the map's own read; else null.
function plainNow(key = plainKey()) {
  if (cache.key === key && cache.answer) return cache.answer;
  return plain.key === key ? plain.answer : null;
}

// The plain rows for the map, asking for them when no one has (null until they are in).
function plainRows() {
  const asked = plainAsking();
  const key = JSON.stringify(asked);
  const since = freshness.reloadStartedAt;
  const shown = plainNow(key);
  if (pending && pending.key === key) {
    if (!pending.map) {
      pending.map = true;
      pending.promise.then(drawMapAgain);
    }
    return shown;
  }
  // The page's first reload reads the List with everything else (app.js refresh), as renderList.
  if (!since) return shown;
  // The List's own question: the Library reads it, also for another project (app.js refresh). With
  // a task on and the List on another question of this project (Back from Differences), no read
  // comes: the map asks.
  const listHere = Boolean(cache.asked) && cache.asked.project === state.project;
  if (key === cacheKey() && (shown || !state.task || !listHere)) return shown;
  const fresh = plain.key === key && plain.at >= since;
  const running = plain.running && plain.running.key === key && plain.running.at >= since;
  const failed = plain.failedKey === key && plain.failedAt >= since;
  if (!fresh && !running && !failed) {
    const at = performance.now();
    const job = { key, at };
    job.promise = getJson(`/api/library-list${query({ ...asked, attention: "" })}`).then(
      (answer) => { if (plain.running === job) Object.assign(plain, { key, at, answer }); },
      () => { if (plain.running === job) Object.assign(plain, { failedKey: key, failedAt: at }); },
    ).finally(() => {
      if (plain.running !== job) return;
      plain.running = null;
      drawMapAgain();
    });
    plain.running = job;
  }
  return shown;
}

const drawMapAgain = () => afterPress(() => {
  if (state.view === "library" && libraryMode() === "map") render();
});

// Read a List (`choice`: state keys such as show over the current state) without drawing,
// unless its answer is fresh already. Never rejects.
function read(choice) {
  const asked = asking({ ...state, ...choice });
  const fresh = cache.key === JSON.stringify(asked) && cache.at >= freshness.reloadStartedAt;
  return fresh ? Promise.resolve() : load(asked, false);
}

// Whether `promise` settles within `ms` (a failure counts as settled). It is not cancelled.
export function raceSlow(promise, ms) {
  return Promise.race([
    Promise.resolve(promise).then(() => true, () => true),
    new Promise((done) => setTimeout(() => done(false), ms)),
  ]);
}

// The pressed Installed / Differences choice is marked at once, and its mark slides there, so the
// press answers right away; the list follows when its rows are in.
function markChoice(node) {
  const box = node && node.parentElement;
  if (!box) return;
  for (const choice of box.children) if (choice.tagName === "BUTTON") choice.setAttribute("aria-pressed", String(choice === node));
  glide(box, node, "library-show", { duration: 280 });
}

// A filter: read its rows first, so the list changes once, already full. The last
// choice wins when several are pressed before their rows are in. Until it has settled
// (`viewMoving`), the List on screen is on its way out: the Kit adds nothing from it.
let choosing = 0;
let viewMoving = false;
async function choose(params, pressed = null) {
  const mine = ++choosing;
  viewMoving = true;
  markChoice(pressed);
  const ready = read(params);
  if (!(await raceSlow(ready, SWAP_WAIT_MS))) {
    const list = document.querySelector("#main .table-scroll");
    if (list) list.classList.add("waiting");
    await ready;
  }
  if (mine !== choosing) return;
  viewMoving = false;
  go("library", params);
}

// For a caller that draws the page itself once the List is read (a reload, a change or a
// project switch), so the cells morph then and not before. Call it right after reload() starts.
// Nothing is read for a project no longer on the list (afterShared).
export function loadLibrary() {
  if (state.view !== "library") return Promise.resolve();
  clearTimeout(timer);
  return afterShared(() => read({}));
}

// Read the List another place is about to open, so it is drawn inside the place change (an
// Overview card or note).
export function loadLibraryFor(choice) {
  return afterShared(() => read(choice));
}

// The page: its head (the title, and Map | List at its right), then the Map or the List. The Map
// returns what the top search found there (app.js shows the chip); the List searches its rows.
// A view that Map | List brings comes in from 6 px below.
export function renderLibrary(main, { again = false } = {}) {
  const switched = switchedNow();
  const mode = libraryMode();
  // The view drawn, so a switch that lands late draws nothing.
  libraryShows.mode = mode;
  if (!state.mode) setState({});
  const head = el("div", "page-head");
  head.append(el("h1", null, "Library"));
  const letGo = () => { letGoLibraryMap({ pair: true }); letGoList(); };
  const seg = modeSwitch("library", mode, { old: () => main.querySelector(mode === "map" ? ":scope > div.map" : ":scope > .table-scroll"), letGo, shows: () => libraryShows.mode });
  // "+ Add" opens the catalogs of plugins, skills and servers: a plus whose hover and spoken name
  // say so.
  const add = iconOnly(addHeadButton("", "add:plugins", pressLibraryAdd), "plus", ADD_WORDS);
  // "Share setup…" makes a Kit of public items (kit-share.js); it stands before "+ Add". With a
  // task on, the List keeps its place empty and puts the Kit draft's action after Task.
  const share = shareButton();
  head.append(headActions(chooseButton(), share, add, seg));
  main.append(head);
  let found = null;
  if (mode === "map") found = renderLibraryMap(main, { head, again, switched, rows: plainRows() });
  else {
    leaveLibraryMap();
    renderList(main, share);
    if (switched) rise([...main.children].slice(1), { delay: afterOldPage() });
  }
  glidePill(seg, seg.querySelector('[aria-pressed="true"]'), "library-view");
  return found;
}

// The List: the Map's lede and scope bar, then the filters and the rows.
function renderList(main, share = null) {
  main.append(...[el("p", "lede", LEDE), scopeBar(folderName(projectPath()))].filter(Boolean));
  setHint(LIST_HINT);

  const key = cacheKey();
  // The page's first reload reads the rows with everything else (app.js refresh).
  if (freshness.reloadStartedAt) schedule(key);
  const sameProject = cache.answer && cache.asked.project === state.project;
  // Rows of another project are never shown under this one; other filters wait in place.
  const answer = sameProject ? cache.answer : null;
  const asked = answer ? cache.asked : asking();
  const fresh = cache.key === key && cache.at >= freshness.reloadStartedAt;
  const failed = cache.errorKey === key ? cache.error : null;
  // Before any early return: an empty List after a project switch still moves its Details on.
  followProject(Boolean(answer || failed));
  if (answer && !answer.columns.length) {
    main.append(noClients());
    return;
  }
  // The Map's line (library-map.js): here too, once rows or none are read.
  const off = answer ? offLine(data.clients) : null;
  if (off) main.append(off);
  // A selection that arrived (from another place, Back, Forward or a link) opens once its rows
  // and the map read its Details are drawn from are in; its group unfolds for it.
  const arrived = answer && fresh && mapRead() ? arrivalIn(answer) : null;
  const { shown, counts } = byTask(answer, asked, arrived);
  const kit = answer && asked.show !== "diff" ? kitHere(answer, shown, counts) : null;
  const tools = toolbar(answer, counts, kit && kit.filtered ? kitSlot(kit) : null);
  main.append(tools);
  if (kit && kit.filtered && share) keepPlace(share);
  if (kit) main.append(...kitLines(kit));
  if (detailsToggle) detailsToggle();
  // Resume Kit's focus, once its control is drawn; leaving the Library or a panel opened first drops it.
  if (kitFocus && (kitFocus.visit !== visits.n || isPanelOpen())) kitFocus = null;
  if (kitFocus && focusKit(kitFocus.key)) kitFocus = null;
  openTaskOnce(tools);
  const show = tools.querySelector(".seg");
  if (show) glide(show, show.querySelector('[aria-pressed="true"]'), "library-show", { duration: 280 });

  if (!answer) {
    main.append(failed ? banner("the library", retry) : skeleton("table", 1));
    return;
  }
  if (failed) main.append(staleNote(cache.readAt));
  const hidden = hiddenLine(answer.columns);
  if (hidden) main.append(hidden);
  for (const note of answer.notes) main.append(el("p", "note", note));
  main.append(sourceBox());
  const rows = listRows(shown, searchOpen(shown, asked.q), onList.folded);
  if (kit) markKitRows(rows, kit);
  if (!rows.length) {
    // A task that keeps nothing of a List that has rows: Clear task, and the search stays.
    main.append(shown !== answer && answer.groups.length ? noTaskRows() : emptyState(asked));
    finish(rows);
    return;
  }
  // A hidden column is still in `columns`, marked; it is not drawn.
  const columns = answer.columns.filter((c) => !c.hidden);
  // Not while a Kit is built (a task on, or a pick): the "+" stay, their note goes.
  const line = kit && (kit.filtered || kit.picks) ? null : scopeLine(state.project, rows.filter((r) => r.cells), columns.map((c) => c.id));
  if (line) main.append(el("p", "group-note", line));
  const grid = listGrid(rows, columns, kit && kit.mark ? kit.draft.client : null);
  const scroller = el("div", "table-scroll");
  scroller.append(grid);
  main.append(scroller);
  finish(rows);
  entrance("library", [grid]);
  if (arrived) showArrived(arrived);
}

// The map read is in, or failed: Details can be drawn from it, or say it failed.
function mapRead() {
  return Boolean(current("libraryMap") || currentError("libraryMap"));
}

// Another project drawn in place: Details a row opened follow the same item, drawn for that
// project, or close when it is gone (library-details.js). It waits for the map read of that
// project, which the Details are drawn from (app.js reads it beside the List's rows), and for
// the List's rows of it or their failure (`rows`), which a skill's Tasks are drawn from.
function followProject(rows) {
  const failed = Boolean(currentError("libraryMap"));
  if (onList.project === state.project || !rows || (!current("libraryMap") && !failed)) return;
  const had = onList.project !== null && onList.selected;
  onList.project = state.project;
  if (!had) return;
  // A map read that failed for this project gives nothing to draw them from: they let go.
  const id = !failed && libraryThing(onList.selected) ? onList.selected : null;
  if (!id) onList.selected = null;
  libraryDetails(id, { follow: true });
}

// The Task menu's choice ("all": All items). It lives in this tab's memory only: not in the
// address, not in storage. Differences and the Map leave it out and keep it for Installed.
let task = "all";

// The answer as Installed shows it for the task, and each choice's count (none in Differences:
// `shown` is the answer). A skill's tasks are the person's own where Details corrected them. A
// link to a row the task hides clears the task, so the row opens.
function byTask(answer, asked, arrived) {
  if (!answer || asked.show === "diff") return { shown: answer, counts: null };
  const tasksOf = fixedTasks(answer, asked.project);
  let listed = filterByTask(answer, task, tasksOf);
  if (arrived && task !== "all" && !holdsRow(listed.answer, arrived)) {
    task = "all";
    listed = filterByTask(answer, task, tasksOf);
  }
  return { shown: listed.answer, counts: listed.counts };
}

// The Kit draft (kit-draft.js) in Installed. With a task on and a known place (one project, one
// client), each skill row that can go in has its add button and the Kit's action adds them all;
// after the first pick, the Kit line sits above the rows, also with no task. The place is the draft's;
// with none, the project picked and the only client shown, or the person chooses it. A change that
// would drop the picks asks first (`kitAsk`).
let kitOpen = false;
let kitAsk = null;
// A Kit control to focus once the List has drawn it (Resume Kit may come from Differences or the
// Map), in this visit of the Library only: { key, visit }.
let kitFocus = null;
// The words last said for the picks that no longer let go in, so they are said once.
let outSaid = null;
// The marks of the last read of the map, kept while the next read runs.
let lastOuts = new Map();
// The room words last said, so they are said once as they appear.
let roomSaid = null;
// Each change of the picks draws the page, then the Kit's cue shows it (kit-draft.js kitMotion).
onDraft((was, now) => {
  const before = placeStart();
  render();
  kitMotion(was, now, before);
});

// The clients a Kit can be for here: shown in the List, on this computer, and read.
function kitClients(columns) {
  const here = clientsHere();
  return columns.filter((c) => !c.hidden && !c.note && here.includes(c.id)).map((c) => c.id);
}

// The Kit here: `state` "ok" (adds go to `draft`), "choose" (no place yet), "ask" (a question
// waits), or "lost" (the draft's project or client is not here any more: no review, only Clear Kit).
// With "ok" and a task on, `rows` are the task's skill rows with their copy, `action` the bulk
// action, `ready` whether the List and the map on screen are the ones asked for now, and `offers`
// the other shown clients that have the task's skills, while the Kit is empty and its client has none.
function kitHere(answer, shown, counts) {
  const clients = kitClients(answer.columns);
  const draft = draftOf();
  const filtered = Boolean(counts) && task !== "all";
  const picks = hasPicks();
  // A question the page asked itself (`why`) goes once its reason does: the person went back.
  if (kitAsk && kitAsk.why && kitBlocked(draft, { ...kitPlace(answer.columns), asking: false }) !== kitAsk.why) kitAsk = null;
  let scope = "choose";
  if (picks) {
    const why = kitBlocked(draft, kitPlace(answer.columns));
    if (why === "project") kitAsk = { why, yes: () => dropDraft(), no: () => switchProject(draft.project) };
    else if (why === "hidden") kitAsk = { why, yes: () => dropDraft(), no: () => chooseHidden(hiddenClients().filter((id) => id !== draft.client), []) };
    // The page asks it itself here, with no press to answer: said once as it appears.
    if (why === "project" || why === "hidden") say(KIT_WORDS.switch);
    scope = why === "lost" ? "lost" : kitAsk ? "ask" : "ok";
  } else if (draft && draft.project === startProject() && clients.includes(draft.client) && (!draft.implicit || clients.length === 1)) scope = "ok";
  else if (startProject() && clients.length === 1) {
    holdDraft(state.project, clients[0]).implicit = true;
    scope = "ok";
  }
  if (!picks) kitOpen = false;
  const kit = { state: scope, draft: draftOf(), filtered, picks, mark: scope === "ok" && clients.length > 1 && (filtered || picks) };
  if (scope !== "ok" || !filtered) return kit;
  const map = libraryMapNow() || current("libraryMap");
  kit.rows = kitRows(shown, map, kit.draft.client);
  kit.action = kitAction(kit.rows, draftPicks().map((pick) => pick.id));
  kit.ready = kitReady();
  kit.offers = !picks && !kit.rows.some((row) => row.id) ? kitOffers(shown, map, clients, kit.draft.client) : [];
  return kit;
}

// The page as the draft's blocked check reads it (kit-draft.js kitBlocked).
function kitPlace(columns) {
  return {
    projects: data.projects || [], project: state.project, clients: kitClients(columns),
    hidden: columns.filter((c) => c.hidden).map((c) => c.id), asking: Boolean(kitAsk), current: Boolean(libraryMapNow()),
  };
}

// Whether the draft's picks may be sent now: none while a read runs, a question waits or its place
// is not the one shown.
const kitFree = () => Boolean(cache.answer) && !kitBlocked(draftOf(), kitPlace(cache.answer.columns));

// Whether the picks may go to review now: free, and each still lets go in (picksOut).
const reviewFree = () => kitFree() && !picksOut(draftOf()).size;

// A read of the setup runs, so the review's own ask waits for it.
const kitReading = () => Boolean(cache.answer) && kitBlocked(draftOf(), kitPlace(cache.answer.columns)) === "reading";

// Review Kit, checked again at the press.
// Safari does not focus a clicked button: focus it first, so Edit Kit gives focus back to it.
function reviewKit() {
  if (!hasPicks() || !reviewFree()) return;
  focusKit("kit:review");
  reviewDraft({ free: reviewFree, waits: kitReading, lost: readPlaceAgain, task: task === "all" ? "" : taskLabel(task) });
}

// The export route did not know the draft's place (409, 404): the projects, clients and Changes
// are read again (the List only when the one in hand is not current), so the Kit line says
// whether its project or client is gone.
async function readPlaceAgain() {
  await Promise.all([loadShared(), loadLibrary()]);
  render();
}

// The List and the map on screen are the ones for the project, search and filters asked now, and
// no other view is on its way.
function kitReady() {
  if (viewMoving) return false;
  const listNow = cache.key === cacheKey() && cache.at >= freshness.reloadStartedAt && cache.asked.project === state.project;
  return listNow && Boolean(libraryMapNow());
}

// The Kit as it is now, worked out again at a press: the List and task may have changed since the
// page was drawn.
function kitNow() {
  const answer = cache.answer && cache.asked.project === state.project ? cache.answer : null;
  if (!answer || state.show === "diff" || libraryMode() === "map") return null;
  const { shown, counts } = byTask(answer, cache.asked, null);
  const kit = kitHere(answer, shown, counts);
  return kit.state === "ok" && kit.filtered ? kit : null;
}

// Share setup… while the Kit's action stands after Task: kept in the head so nothing there moves,
// but not shown, reached or found by its focus key.
function keepPlace(share) {
  share.classList.add("kept-place");
  delete share.dataset.focus;
}

// The Kit's action: the bulk action with a task on, or Choose project and client… with no place
// yet. While Clear this Kit and switch? waits or the Kit is lost, Choose waits too: the
// line has the one answer.
function kitSlot(kit) {
  if (kit.state !== "ok") {
    const waits = kit.state === "ask" || kit.state === "lost";
    const choose = button(KIT_WORDS.choose, () => (waits ? null : openChooser()), "btn small kit-bulk");
    choose.dataset.focus = "kit:choose";
    if (waits) choose.setAttribute("aria-disabled", "true");
    return choose;
  }
  const { action, ready } = kit;
  const add = button(action.label, addAll, "btn small kit-bulk");
  add.prepend(icon("stack-add", 14));
  add.dataset.focus = "kit:add";
  if (!ready || !action.add.length) add.setAttribute("aria-disabled", "true");
  return add;
}

// Use {Client}: the Kit takes its skills from that client instead. It waits as the bulk action
// does; nothing is added, and with no picks nothing is asked.
function useClient(id) {
  const kit = kitNow();
  if (!kit || !kit.ready || !kit.offers.includes(id)) return null;
  const { project } = kit.draft;
  const before = roomSaid;
  return chooseTarget(project, id, () => {
    render();
    focusKit("kit:add");
    // The draw may bring the room words in: they are said after the place, not lost under it.
    const from = KIT_WORDS.from(`${projectLabel(project)} · ${CLIENT_NAMES[id] || id}`);
    say(roomSaid && roomSaid !== before ? `${from}. ${roomSaid}` : from);
  });
}

// The bulk add: every row the task keeps that can go in and is not in yet, or none.
function addAll() {
  const kit = kitNow();
  if (!kit || !kit.ready || !kit.action.add.length) return;
  const before = roomSaid;
  if (!kit.draft.session.addMany(kit.action.add)) return;
  // The draw for the add may bring the room words in: they are said with it, not lost under it.
  const words = addedWords(kit.action.add.length);
  say(roomSaid && roomSaid !== before ? `${words}. ${roomSaid}` : words);
}

// A row's button: its own id in or out. An add waits for a current List and map and for room.
function togglePick(id, name) {
  const draft = draftOf();
  if (!draft) return;
  if (draft.session.picked.includes(id)) {
    draft.session.remove(id);
    return;
  }
  const kit = kitNow();
  if (!kit || !kit.ready || kit.draft !== draft || !kit.rows.some((row) => row.id === id)) return;
  draft.session.addMany([{ id, kind: "skill", name }]);
}

// Each row that can go in gets its Kit button: on when picked, waiting while the List or the map is
// not current or the Kit is full.
function markKitRows(rows, kit) {
  if (!kit.rows) return;
  const picked = new Set(draftPicks().map((pick) => pick.id));
  const ids = new Map(kit.rows.filter((row) => row.id).map((row) => [`item:${row.entry.id}`, row.id]));
  for (const row of rows) {
    const id = ids.get(row.id);
    if (!id) continue;
    const on = picked.has(id);
    row.kit = { id, picked: on, waits: !kit.ready || (!on && picked.size >= KIT_ITEMS) };
  }
}

// Above the rows: the question, or the Kit line (with a task on, also before the first pick), which
// says the room left near the limit in its own row, so no row moves for it; then, with a task on,
// the rows skipped.
function kitLines(kit) {
  const out = [];
  const where = (draft) => `${projectLabel(draft.project)} · ${CLIENT_NAMES[draft.client] || draft.client}`;
  const room = kit.action ? kit.action.room : null;
  if (room && room !== roomSaid) say(room);
  roomSaid = room;
  if (kit.state === "ask") out.push(switchLine(() => answerKit("yes"), () => answerKit("no")));
  else if (!kit.picks && kit.state === "ok" && kit.filtered) {
    const offers = kit.offers.map((id) => ({ id, name: CLIENT_NAMES[id] || id, waits: !kit.ready, press: () => useClient(id) }));
    out.push(placeLine(where(kit.draft), room, offers));
  }
  else if (kit.picks && kit.draft) {
    const { draft } = kit;
    // Review Kit while the picks can be sent; it waits while a read of the setup runs. A pick that
    // no longer lets go in keeps it away, and closes a review shown, until it is removed.
    // While a read runs there is no map: the last marks stay (of the picks still in).
    const ids = new Set(draftPicks().map((pick) => pick.id));
    const outs = libraryMapNow() ? picksOut(draft) : new Map([...lastOuts].filter(([id]) => ids.has(id)));
    lastOuts = outs;
    if (outs.size) closeReview();
    // The first that no longer lets go in is named on the line; said once as it appears.
    const named = kit.state === "lost" ? null : outWords(draftPicks(), outs);
    if (named && named !== outSaid) say(named);
    outSaid = named;
    let review = null;
    if (kit.state === "ok" && !outs.size) {
      review = button(KIT_WORDS.review, reviewKit, "btn primary small kit-review");
      review.dataset.focus = "kit:review";
      if (!kitFree()) review.setAttribute("aria-disabled", "true");
    }
    const line = kitLine({
      picks: draftPicks(), where: where(draft), room,
      open: kitOpen, gone: outs, lost: kit.state === "lost", review, onOpen: () => { kitOpen = !kitOpen; render(); focusKit("kit:line"); },
      onRemove: removePick, onClear: () => { draft.session.clear(); focusSlot(); },
    });
    out.push(line);
  }
  if (!kit.action) return out;
  if (kit.action.skipped.length) out.push(skippedNote(kit.action.skipped));
  return out;
}

// The picks the map, read fresh and not filtered, no longer lets go in for the draft's project and
// client, each with why: gone from the setup, or its exact copy no longer the one the map names
// (turned off, unknown, another copy loads). Kept, and marked; never dropped or swapped.
function picksOut(draft) {
  const map = libraryMapNow();
  const out = new Map();
  if (!draft || !map || draft.project !== state.project) return out;
  const items = map.groups.flatMap((group) => group.items);
  for (const { id } of draftPicks()) {
    const item = items.find((one) => ((one.items || {})[draft.client] || []).includes(id));
    const kit = item && item.kit ? item.kit[draft.client] : null;
    if (kit && kit.id === id) continue;
    out.set(id, !item ? KIT_WORDS.gone : (kit && kit.why) || KIT_WHY.unresolved);
  }
  return out;
}

// A removal from the Kit line: focus goes on to the next pick's remove; after the last, the line
// is gone and focus goes to the share slot.
function removePick(id) {
  const ids = draftPicks().map((pick) => pick.id);
  const next = ids[ids.indexOf(id) + 1] || ids[ids.indexOf(id) - 1];
  draftOf().session.remove(id);
  if (next) focusKit(`kit:remove:${next}`);
  else focusSlot();
}

function focusKit(key) {
  const node = typeof document.querySelector === "function" ? document.querySelector(`#main [data-focus="${key}"]`) : null;
  if (node) node.focus();
  return Boolean(node);
}

// The share slot, whichever it is now: the Kit's action, or Share setup….
const focusSlot = () => focusKit("kit:add") || focusKit("kit:choose") || focusKit("share:open");

// Clear this Kit and switch? Its answer: yes drops the picks and goes on; no keeps the old place.
function askFirst(yes) {
  kitAsk = { yes: async () => { dropDraft(); await yes(); }, no: () => {} };
  render();
  focusKit("kit:switch");
}
async function answerKit(choice) {
  const asked = kitAsk;
  kitAsk = null;
  if (asked) await asked[choice]();
  render();
  // The two buttons went in the redraw: focus goes to the Kit line, else to the share slot.
  if (!focusKit("kit:line")) focusSlot();
}

// The column head of the Kit's client, in a List of several: its tile, with a small stack on it,
// is the button that changes the client. It takes the tile's place, so the name keeps its room.
function kitClientMark(client) {
  const node = button("", () => openChooser({ client: true }), "btn ghost small kit-client");
  node.append(mark(client), icon("layers", 10));
  node.setAttribute("aria-label", "Change the Kit's client");
  node.title = "Change the Kit's client";
  node.dataset.focus = "kit:client";
  return node;
}

// Choose project and client…: asks only for what is missing (`client`: the client again). On
// Choose the Library goes to that project, shows that client and reads again; nothing is added.
// Cancel changes nothing.
function openChooser({ client: again = false } = {}) {
  const columns = (cache.answer && cache.answer.columns) || [];
  const shown = kitClients(columns);
  let project = startProject();
  let client = !again && shown.length === 1 ? shown[0] : "";
  const body = el("div", "body kit-body");
  if (!project) {
    const where = el("div", "where-box kit-where");
    // Drawn again with the project picked; focus stays on its button (as kits.js kitTarget does).
    const draw = () => {
      const had = where.contains(document.activeElement);
      where.replaceChildren(projectMenu(data.projects || [], project, (id) => { project = id; draw(); ready(); }, null, { prefix: "kit-where", all: false }));
      if (had) where.querySelector(".where").focus({ preventScroll: true });
    };
    draw();
    body.append(where);
  }
  let pill = null;
  if (!client) {
    pill = kindPill(clientsHere().map((id) => [id, CLIENT_NAMES[id] || id]), (id) => { client = id; ready(); }, { start: "", key: "kit-client" });
    pill.node.setAttribute("role", "group");
    pill.node.setAttribute("aria-label", "Client");
    body.append(pill.node);
  }
  // Choose waits, focusable, until both are known.
  const choose = button("Choose", () => chooseTarget(project, client), "btn primary");
  const ready = () => (project && client ? choose.removeAttribute("aria-disabled") : choose.setAttribute("aria-disabled", "true"));
  ready();
  const cancel = button(KIT_WORDS.cancel, () => closePanel(), "btn");
  openInfo("Library", KIT_WORDS.chooseTitle, body, [choose, cancel], { mono: false });
  if (pill) pill.place();
}

// `then` draws the page once the place is held (Pick skills by task… opens the Task menu too).
async function chooseTarget(project, client, then = render) {
  if (!project || !client) return;
  closePanel();
  const draft = draftOf();
  const apply = async () => {
    if (hiddenClients().includes(client)) setHidden(hiddenClients().filter((id) => id !== client));
    holdDraft(project, client).implicit = false;
    if (project !== state.project) await switchProject(project);
    else await loadLibrary();
    then();
  };
  if (hasPicks() && (draft.project !== project || draft.client !== client)) return askFirst(apply);
  return apply();
}

// Share setup…: with a draft, it offers to resume the draft or to clear it first, so it never
// opens beside one. A draft begun while the panel is open is a set of its own: Review Kit then
// takes the panel's place, and the panel's ticks go.
function shareButton() {
  const open = iconOnly(button("", () => (hasPicks() ? resumeOrClear() : openShare({ byTask: pickByTask })), "btn"), "share", SHARE);
  open.dataset.focus = "share:open";
  return open;
}

// A head button that is an icon alone (30 by 28): its title and spoken name are its words.
function iconOnly(node, name, words) {
  node.classList.add("icon");
  node.append(icon(name, 16));
  node.title = words;
  node.setAttribute("aria-label", words);
  return node;
}

function resumeOrClear() {
  const draft = draftOf();
  const body = el("div", "body");
  body.append(el("p", null, `Kit · ${draftPicks().length} · ${projectLabel(draft.project)} · ${CLIENT_NAMES[draft.client] || draft.client}`));
  const resume = button(KIT_WORDS.resume, () => {
    closePanel();
    kitOpen = true;
    kitFocus = { key: "kit:line", visit: visits.n };
    if (state.view === "library" && libraryMode() === "list" && state.show !== "diff") render();
    else go("library", { mode: "list", show: "mine" });
  }, "btn primary");
  const clear = button(KIT_WORDS.clear, () => {
    dropDraft();
    return openShare({ byTask: pickByTask });
  }, "btn");
  openInfo("Library", SHARE_TITLE, body, [resume, clear], { mono: false });
}

// A skill's Details while the Kit is in use (a task on, or picks): why it cannot go in, or its add
// and remove. A skill whose row has the Kit button gets them here too, at every width (narrow,
// rows show none); a skill another source has by name too gets its own, when its exact copy is
// known. Null on the Map, when there is no Kit here, or when its row would have no Kit button.
export function kitDetails(id) {
  const found = libraryMode() === "map" ? null : listSkill(id);
  const draft = draftOf();
  if (!found || !draft || draft.project !== state.project || (task === "all" && !hasPicks())) return null;
  const [row] = kitRows({ groups: [{ items: [found.entry] }] }, libraryMapNow() || current("libraryMap"), draft.client);
  const name = found.entry.name;
  const room = () => draft.session.picked.length < KIT_ITEMS;
  if (row.id) {
    // As the row's button: it waits as that does.
    const kit = kitNow();
    if (!kit || !kit.rows.some((one) => one.id === row.id)) return null;
    const box = el("div", "skill-switch");
    const ready = () => { const now = kitNow(); return Boolean(now) && now.ready && now.draft === draft && now.rows.some((one) => one.id === row.id) && room(); };
    box.append(el("p", "sw-scope", "Kit"), kitToggle(row.id, name, draft, ready));
    return box;
  }
  const box = el("div", "skill-switch");
  box.append(el("p", "sw-scope", "Kit"), el("p", null, row.why));
  if (row.alone) box.append(kitToggle(row.alone, name, draft, () => kitFree() && kitReady() && room()));
  return box;
}

// The open Details' Kit toggle, shown again after each draw of the List (a change of the picks or
// of the place), so it never says an old state.
let detailsToggle = null;

// Add to Kit / Remove from Kit for `id` in `draft`. It reads the draft at each press and each
// draw: a draft dropped or replaced since takes nothing, and the toggle waits; an add waits for
// `ready()`.
function kitToggle(id, name, draft, ready) {
  const mine = () => draftOf() === draft;
  const toggle = button("", () => {
    if (mine() && draft.session.picked.includes(id)) draft.session.remove(id);
    else if (mine() && ready()) draft.session.addMany([{ id, kind: "skill", name }]);
    show();
  }, "btn small");
  const show = () => {
    const on = mine() && draft.session.picked.includes(id);
    toggle.textContent = on ? "Remove from Kit" : "Add to Kit";
    toggle.setAttribute("aria-label", on ? `Remove ${name} from Kit` : `Add ${name} to Kit`);
    if (!on && !(mine() && ready())) toggle.setAttribute("aria-disabled", "true");
    else toggle.removeAttribute("aria-disabled");
  };
  show();
  detailsToggle = show;
  return toggle;
}

// The List's skill a row's Details show (`id`: "item:<id>"), the answer it is in and that
// answer's project; null when the List of this project has none (not read yet, or not a
// top-level skill). On the Map it is the plain rows the filter reads.
export function listSkill(id) {
  const onMap = libraryMode() === "map";
  const answer = onMap ? plainNow() : cache.answer && cache.asked.project === state.project ? cache.answer : null;
  if (!answer || !id || !id.startsWith("item:")) return null;
  const entry = answer.groups.flatMap((group) => group.items).find((item) => `item:${item.id}` === id);
  return entry && entry.kind === "skill" ? { entry, answer, project: onMap ? state.project : cache.asked.project } : null;
}

// A row id (a group's or an item's) the answer draws. A plugin's part is never in a task.
const holdsRow = (answer, id) => answer.groups.some((group) => groupId(group) === id || group.items.some((item) => `item:${item.id}` === id));

// Pick skills by task… (Share setup…): the List's Installed, then the picker's project and client
// held for the Kit as Choose project and client… holds them (a hidden client shown again; picks of
// another place ask "Clear this Kit and switch?" first), and the Task menu open once the List and
// the map are current, in this visit of the Library only. Nothing is picked. A redraw while it is
// still open (late reads) opens it again in the new toolbar; once the person closes it, it is left
// alone.
let taskOpen = null;
async function pickByTask(project, client) {
  closePanel();
  const keys = byKeys();
  if (!(state.view === "library" && libraryMode() === "list" && state.show !== "diff")) go("library", { mode: "list", show: "mine" });
  const show = () => {
    taskOpen = { visit: visits.n, keys, menu: null, opened: false };
    render();
  };
  if (project && client) return chooseTarget(project, client, show);
  if (project && project !== state.project) await switchProject(project);
  show();
}
function openTaskOnce(tools) {
  if (taskOpen && (taskOpen.visit !== visits.n || isPanelOpen())) taskOpen = null;
  const last = taskOpen && taskOpen.menu;
  if (last && taskOpen.opened && last.firstElementChild.getAttribute("aria-expanded") !== "true") taskOpen = null;
  const menu = tools.querySelector(".task-pick");
  if (!taskOpen || !menu || !kitReady()) return;
  const asked = taskOpen;
  asked.menu = menu;
  asked.opened = false;
  menu.openMenu(asked.keys).then(() => { asked.opened = true; });
}

// A task change draws the List again from the answer it has: no request.
function pickTask(choice) {
  task = choice;
  render();
}

// The Task menu: one choice at a time, each with its count; the button says the task when one is
// on, pressed.
function taskMenu(counts) {
  const rows = () => taskMenuRows(counts, task).map((row) => ({ ...row, icon: null }));
  const box = chatMenu(taskLabel(task), rows, task, pickTask, "filter:task", { id: "task", name: "Tasks", className: "btn small toggle" });
  box.classList.add("task-pick");
  if (task !== "all") {
    box.firstElementChild.classList.add("chosen");
    box.firstElementChild.setAttribute("aria-label", `${TASK_WORDS.menu}: ${taskLabel(task)}`);
  }
  return box;
}

// A task with no rows here. Clear task goes away in the redraw: focus moves to the Task menu.
function noTaskRows() {
  const box = el("div", "empty");
  const clear = button(TASK_WORDS.clear, () => {
    pickTask("all");
    const menu = document.querySelector('#main [data-focus="filter:task"]');
    if (menu) menu.focus();
  });
  box.append(el("strong", null, TASK_WORDS.empty), clear);
  return box;
}

// Installed | Differences, the Task menu (Installed only: `counts`) and right after it the Kit's
// action (`kit`) when a task is on, "Needs attention" when something does (Overview links use it),
// and "Add missing plugins and skills…", which a task hides: it is about the whole project, not
// the task's rows.
function toolbar(answer, counts = null, kit = null) {
  const bar = el("div", "toolbar");
  const seg = el("div", "seg");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", "Show");
  for (const [id, label] of SHOW) {
    const b = button(label, () => choose({ show: id, selected: null }, b), "");
    b.setAttribute("aria-pressed", String(asking().show === id));
    b.dataset.focus = `show:${id}`;
    seg.append(b);
  }
  bar.append(seg);
  if (counts) bar.append(taskMenu(counts));
  if (kit) bar.append(kit);
  if (answer && (answer.attention || state.attention)) {
    // No number: it counts rows, and the Overview's "need your attention" counts cards.
    const toggle = button("Needs attention", () => choose({ attention: !state.attention, selected: null }), "btn small toggle");
    toggle.setAttribute("aria-pressed", String(state.attention));
    toggle.dataset.focus = "filter:attention";
    bar.append(toggle);
  }
  // One review that adds what one client loads in the project and another lacks; under All
  // projects, what one client has for all projects and another lacks. Only when it has something
  // to add (the server asks the review: none with one client).
  if (!answer || !answer.missing || (counts && task !== "all")) return bar;
  const missing = button(ADD_MISSING, () => review({ action: "project.align", targets: [], params: { project: state.project || null, chosen: null } }), "btn small");
  missing.dataset.focus = "add:missing";
  bar.append(missing);
  return bar;
}

// Save the choice, ask again (the server leaves out the rows only hidden clients have) and draw
// once the answer is in. Focus then goes to the first of `focus` that is on the page.
async function chooseHidden(list, focus) {
  setHidden(list);
  await loadLibrary();
  render();
  for (const key of focus.filter(Boolean)) {
    const node = document.querySelector(`#main [data-focus="${key}"]`);
    if (node) {
      node.focus();
      return;
    }
  }
}

// A column's small "−": hides it on this page only. There is none when no other client Kitden
// could read (no `note`) would stay shown: the server would show every column again. Focus goes
// to the next column's "−", or to Show when there is none.
export function hideButton(column, shown) {
  if (!shown.some((c) => !c.note && c.id !== column.id)) return null;
  const at = shown.findIndex((c) => c.id === column.id);
  const next = shown[at + 1];
  const hide = () => chooseHidden([...new Set([...hiddenClients(), column.id])], [next && `hide:${next.id}`, "hidden:show"]);
  const node = button("−", () => (hasPicks() && draftOf().client === column.id ? askFirst(hide) : hide()), "btn ghost small hide-col");
  node.setAttribute("aria-label", `Hide ${column.name}`);
  node.dataset.focus = `hide:${column.id}`;
  return node;
}

// "Hidden: Codex, Cursor · Show": Show brings every hidden column back. Null when none is hidden.
export function hiddenLine(columns) {
  const gone = columns.filter((c) => c.hidden);
  if (!gone.length) return null;
  const box = el("p", "more");
  const show = button("Show", () => chooseHidden([], [`hide:${gone[0].id}`]), "btn ghost small");
  show.dataset.focus = "hidden:show";
  box.append(el("span", null, `Hidden: ${gone.map((c) => c.name).join(", ")} · `), show);
  return box;
}

// No client found: which clients Kitden looks for; their folders and the demo command wait
// behind Details, as paths and commands do on every page. The Overview leaves out its own link.
export function noClients({ overview = true } = {}) {
  const box = el("div", "empty");
  const names = shownClients(data.clients).map((id) => CLIENT_NAMES[id]);
  box.append(el("strong", null, "Kitden found no AI coding clients."), el("p", null, `It looks for ${joinWords(names)}.`));
  box.append(button("Details", showLookFor, "btn"), button("Choose clients…", showChoice, "btn"));
  if (overview) box.append(button("Open Overview", () => go("overview"), "btn"));
  return box;
}

function showLookFor() {
  const body = el("div", "body");
  const list = el("ul", "looks-for");
  for (const { name, where } of lookFor(data.clients)) {
    const item = el("li", null, `${name} · `);
    item.append(el("span", "mono", where));
    list.append(item);
  }
  const where = el("section");
  where.append(list, el("p", "muted", "It finds a client by that folder or by its command."));
  const demo = el("section");
  demo.append(el("p", null, "To try Kitden on a sample setup, run this in a terminal:"), el("pre", "command", "kitden demo"));
  body.append(where, demo);
  openInfo("Clients", "What Kitden looks for", body, [], { mono: false });
}

// The first scan's progress while the top bar shows its line (app.js), else null: a source
// line shows with that line and after the same wait, so a quick start never blinks one here.
let sources = null;

// The sources still read that change the List (parts.js), one quiet line each above it, after the
// files Kitden could not read.
function sourceBox() {
  const box = el("div", "source-lines");
  for (const line of sourceLines(sources, "plugin")) box.append(el("p", "note", line));
  return box;
}

// The top bar's line shows, changes or goes (app.js showScan). When the List's lines change, only
// they are drawn again, so no row slides. A line that goes fades and keeps its place until the
// page next draws (a rescan comes with every source that ends), so the List does not jump for it.
// True when its lines changed.
export function showSources(progress) {
  const before = sourceLines(sources, "plugin");
  const after = sourceLines(progress, "plugin");
  sources = progress;
  if (state.view !== "library" || after.join("\n") === before.join("\n")) return false;
  const box = document.querySelector("#main .source-lines");
  if (box && after.length) box.replaceWith(sourceBox());
  else if (box) box.classList.add("gone");
  return true;
}

// Nothing to show: a search, a filter or Differences that found nothing says how to go back;
// an empty Library says what shows up here.
export function emptyState(asked) {
  const box = el("div", "empty");
  if (asked.q) {
    box.append(el("strong", null, `Nothing matches “${asked.q}”`), button("Clear search", () => go("library", { q: "" })));
  } else if (asked.attention) {
    box.append(el("strong", null, "Nothing to show with this filter"), button("Show all", () => go("library", { attention: false })));
  } else if (asked.show === "diff") {
    box.append(el("strong", null, NO_DIFFERENCES), button("Show installed", () => go("library", { show: "mine" })));
  } else {
    const [title, line] = NOTHING;
    box.append(el("strong", null, title), el("p", null, line));
  }
  return box;
}

// The List's rows, in order, from the answer: each group's row, then (unless it is `folded`) its
// items, and an open plugin's (`open`) parts under it. Each row: { id (the map's block id, so
// Details are the map's), key, parent, depth, kind, name, meta (the quiet words after the name),
// flags, cells (none on a group), sel (what the address selects it by), expanded (only on a row
// that folds), group (Enter folds it: a group with no Details), icon (a group's), source and
// same_name (an add's names) }.
export function listRows(answer, open = new Set(), folded = new Set()) {
  const rows = [];
  for (const group of answer.groups) {
    const id = groupId(group);
    const details = group.kind === "marketplace";
    const expanded = !folded.has(id);
    // While a task is on, a group says how many of its rows the task keeps, folded or not.
    const meta = group.note || (group.matches ? plural(group.matches, "skill", "skills") : null);
    rows.push({ id, key: id, parent: null, depth: 0, kind: "group", name: group.name, meta, flags: [], cells: null, sel: details ? { kind: "marketplace", name: group.name } : null, expanded, group: !details, icon: group.icon });
    if (!expanded) continue;
    for (const item of group.items) {
      const itemId = `item:${item.id}`;
      const parts = item.parts || [];
      const opened = parts.length ? open.has(itemId) : undefined;
      const sel = item.lookup ? { kind: item.kind, name: item.lookup } : null;
      rows.push({ id: itemId, key: itemId, parent: id, depth: 1, kind: item.kind, name: item.name, meta: itemWords(item), flags: item.flags || [], cells: item.cells, sel, expanded: opened, group: false, source: item.source, same_name: item.same_name, account: Boolean(item.account), reason: item.reason || null });
      if (!opened) continue;
      for (const part of parts) {
        const partId = `part:${item.id}:${part.key}:${part.name}`;
        // Its plugin's items: a change to the plugin marks the part's cells too.
        const pluginItems = Object.values(item.cells || {}).flatMap((one) => one.items || []);
        rows.push({ id: partId, key: partId, parent: itemId, depth: 2, kind: "part", name: part.name, meta: PART_WORDS[part.kind], flags: part.flags || [], cells: part.cells, sel: null, group: false, source: part.source, same_name: part.same_name, plugin_items: pluginItems });
      }
    }
  }
  return rows;
}

// "Plugin · 4 items" (what Kitden read inside it; "Plugin" when it read nothing), "Skill" or "Hook".
function itemWords(item) {
  if (item.kind === "plugin") return item.count ? `Plugin · ${plural(item.count, "item", "items")}` : "Plugin";
  return KIND_WORDS[item.kind] || null;
}

// A group row's id: the map's.
const groupId = (group) => `group:${group.key}`;

// The plugins open for this draw: the person's, and while searching, every plugin a part of which
// the search found (it stays as the person left it once the search ends).
function searchOpen(answer, q) {
  const text = (q || "").trim().toLowerCase();
  if (!text) return onList.open;
  const found = answer.groups.flatMap((g) => g.items).filter((i) => (i.parts || []).some((p) => p.name.toLowerCase().includes(text)));
  return new Set([...onList.open, ...found.map((i) => `item:${i.id}`)]);
}

// The List as the person left it: the open plugins, the folded groups, the row that takes the
// Tab key and the one whose Details show, kept across draws; and the rows drawn now, by id.
const onList = { open: new Set(), folded: new Set(), current: null, selected: null, project: null, nodes: new Map(), rows: new Map() };

// The Details of the row the List opened let go (Map | List).
function letGoList() {
  if (!onList.selected) return;
  onList.selected = null;
  libraryDetails(null);
}

// The tree grid: a head row with Name and the clients, then a row each. The arrows move, Right
// opens and Left folds, Enter opens Details (dom.js gridKey).
function listGrid(rows, columns, kitClient = null) {
  if (!rows.some((r) => r.id === onList.current)) onList.current = rows[0].id;
  const showing = isPanelOpen() && panelState.current && panelState.current.type === "library" ? panelState.current.id : null;
  if (onList.selected !== showing) onList.selected = null;
  const grid = el("div", "treegrid library-list");
  grid.setAttribute("role", "treegrid");
  grid.setAttribute("aria-label", "Plugins and skills by client");
  grid.style.setProperty("--tg-cols", `minmax(0, 1fr) repeat(${columns.length}, ${CELL_W}px)`);
  grid.append(headRow(columns, kitClient));
  onList.nodes = new Map();
  onList.rows = new Map(rows.map((row) => [row.id, row]));
  setListOnly(rows.filter((row) => row.account).map(accountBlock));
  for (const row of rows) {
    const node = listRow(row, columns, { current: row.id === onList.current, selected: row.id === onList.selected });
    onList.nodes.set(row.id, node);
    grid.append(node);
  }
  gridKeys(grid, rows, { toggle: toggleRow, details: openRow, focus: focusRow });
  return grid;
}

// Name, then each client: its tile, its name and its "−"; a client Kitden could not read says so
// under its name.
function headRow(columns, kitClient = null) {
  const head = el("div", "tg-head");
  head.setAttribute("role", "row");
  head.append(gridCell("columnheader", null, "Name"));
  for (const column of columns) {
    const th = gridCell("columnheader", "col-head");
    const who = el("span", "who");
    who.append(column.id === kitClient ? kitClientMark(column.id) : mark(column.id), el("span", null, column.name));
    th.append(who);
    const hide = hideButton(column, columns);
    if (hide) th.append(hide);
    if (column.note) th.append(el("span", "muted", column.note));
    head.append(th);
  }
  return head;
}

// One row: a fold mark where it folds, a group's icon, the name, its flags and quiet words, then a
// cell per client. A click opens its Details, or folds it on the fold mark; a group with no
// Details folds.
function listRow(row, columns, { current, selected }) {
  const { node, name } = treeRow(row.kind === "group" ? "tg-row group" : `tg-row ${row.kind === "part" ? "part" : "item"}`, row, { current, selected });
  const words = el("span", row.kind === "group" ? "words" : "words name", row.name);
  words.title = row.name;
  name.append(words);
  // One flag per wording: three clients with the same note make one flag, not three.
  for (const f of row.flags.filter((f, i) => row.flags.findIndex((o) => o.text === f.text) === i)) name.append(flag(f));
  if (row.meta) {
    const meta = el("span", "meta", row.meta);
    if (row.kind === "group") meta.title = row.meta;
    name.append(meta);
  }
  if (row.kit) {
    const { id, picked, waits } = row.kit;
    const pick = rowButton(row.name, picked, waits, () => togglePick(id, row.name));
    pick.dataset.focus = `kit:${row.id}`;
    pick.dataset.kit = id;
    pick.tabIndex = current ? 0 : -1;
    name.append(pick);
  }
  node.append(name);
  if (row.kind === "group") name.setAttribute("aria-colspan", String(columns.length + 1));
  else for (const column of columns) {
    const cell = gridCell("gridcell", "tg-cell");
    const before = morphNext && previousCells[row.key] && previousCells[row.key][column.id];
    cell.append(settle(row, column.id, before, current));
    node.append(cell);
  }
  node.addEventListener("click", (event) => {
    if (event.target.closest("button")) return;
    if (row.expanded !== undefined && (row.group || event.target.closest(".caret"))) toggleRow(row);
    else openRow(row);
  });
  return node;
}

// A cell after a verified change: a state that changed morphs from the old one; a state where a
// button was pings once. Unchanged cells, buttons and empty cells are drawn as they are. A cell's
// button takes the Tab key with its row.
function settle(row, client, before, current) {
  const cell = row.cells[client];
  const node = cellNode(row, client);
  if (cell.add) node.tabIndex = current ? 0 : -1;
  if (!before || before === cellKey(cell) || cell.add || cell.state === "none") return node;
  const [was, where, label] = before.split("|");
  if (label) {
    if (!reducedMotion.matches) node.classList.add("pulse");
    return node;
  }
  const old = socket({ state: was, where: where || null });
  old.title = node.title;
  const next = { state: cell.state, where: cell.where, word: cell.word, label: cell.reason, stale: Boolean(cell.stale_at) };
  setTimeout(() => morphSocket(old, next), reducedMotion.matches ? 0 : 260);
  return old;
}

// Rows are drawn: the morph is used up, and the next change morphs from what they show.
function finish(rows) {
  morphNext = false;
  previousCells = Object.fromEntries(rows.filter((r) => r.cells).map((r) => [r.key, Object.fromEntries(Object.entries(r.cells).map(([c, cell]) => [c, cellKey(cell)]))]));
}

const cellKey = (cell) => `${cell.state}|${cell.where || ""}|${cell.add ? cell.add.label : ""}`;

// Move the Tab key, and focus, to another row (and to the buttons in its client cells).
const cellButtons = (node) => [...node.children].flatMap((cell) => [...cell.children].filter((control) => control.tagName === "BUTTON"));
function focusRow(id) {
  onList.current = id;
  focusTreeRow(onList.nodes.values(), id, cellButtons);
}

// Fold or unfold a row: a plugin shows its parts; a group hides its rows.
function toggleRow(row) {
  const set = row.kind === "group" ? onList.folded : onList.open;
  if (set.has(row.id)) set.delete(row.id);
  else set.add(row.id);
  onList.current = row.id;
  render();
}

// A row's Details, beside the page: the same as the map's for that block. The address keeps the
// row's selection (no new history entry), so Back and a link return to it. The person's pick
// wins: an arrival whose rows come later opens nothing.
export function openRow(row) {
  arrival.pending = false;
  const id = detailsId(onList.rows.get(row.id) || row);
  onList.current = row.id;
  onList.selected = id;
  for (const [rowId, node] of onList.nodes) node.setAttribute("aria-selected", String(rowId === row.id));
  setState({ selected: row.sel });
  libraryDetails(id);
}

// The block whose Details a row opens: its own; a part the map does not draw (Kitden read nothing
// inside its plugin) opens its plugin's; a plugin Claude Code keeps in the account opens a small
// card of its own (accountCard).
function detailsId(row) {
  if (libraryThing(row.id)) return row.id;
  if (row.kind === "part") return row.parent;
  return row.id;
}

// The account card of a row Claude Code keeps in the account, for its Details.
function accountBlock(row) {
  const by = Object.fromEntries(Object.entries(row.cells || {}).filter(([, cell]) => cell.state !== "none").map(([client, cell]) => [client, BY_WORDS[cell.state] || cell.state]));
  return { id: row.id, kind: "account", name: row.name, reason: row.reason, item: { by } };
}
const BY_WORDS = { unk: "unknown" };

// The row an arrival names, or null (none, a panel is open, or the List has no such row): an item
// by its kind and full name, else a skill inside a plugin by its own (its plugin opens for it), a
// marketplace by its name. Its group unfolds for it. An item wins over a plugin's skill of the
// same name: its Details list the copies (round 4, B5).
export function arrivalIn(answer) {
  const arrived = takeArrival();
  if (!arrived || isPanelOpen()) return null;
  const named = (kind, name) => Boolean(name) && sameSel({ kind, name }, arrived);
  for (const group of answer.groups) {
    const fold = groupId(group);
    if (group.kind === "marketplace" && named("marketplace", group.name)) {
      onList.folded.delete(fold);
      return fold;
    }
    const item = group.items.find((one) => named(one.kind, one.lookup));
    if (item) {
      onList.folded.delete(fold);
      return `item:${item.id}`;
    }
  }
  for (const group of answer.groups) {
    for (const item of group.items) {
      const part = (item.parts || []).find((p) => named(p.kind, p.lookup));
      if (!part) continue;
      onList.folded.delete(groupId(group));
      onList.open.add(`item:${item.id}`);
      return `part:${item.id}:${part.key}:${part.name}`;
    }
  }
  return null;
}

// An arrival: the row glows once and comes into view, and its Details open.
function showArrived(id) {
  const node = onList.nodes.get(id);
  if (!node) return;
  node.classList.add("arrive");
  // After a place change's own scroll to the top, or it undoes this one; the row as drawn then.
  afterDrawn(() => {
    const now = onList.nodes.get(id);
    if (now && now.scrollIntoView) now.scrollIntoView({ block: "nearest" });
  });
  const row = { id, sel: state.selected };
  focusRow(id);
  openRow(row);
}

// Smooth changes of the List. Before the page draws again it notes where each row on screen is;
// after, rows that stay slide from there to their new place, and new rows rise in. Only transform
// and opacity move; with reduced motion nothing does. `listDrawn`: the last draw drew the List.
let listDrawn = false;

function rowsOnScreen() {
  const rows = [];
  for (const [id, node] of onList.nodes) {
    if (!node.isConnected) continue;
    const box = node.getBoundingClientRect();
    if (box.bottom < 0) continue;
    if (box.top > innerHeight || rows.length >= SETTLE_ROWS) break;
    rows.push([id, node, box.top]);
  }
  return rows;
}

export function rowMoves(before, after) {
  const moved = [];
  const entered = [];
  for (const [key, top] of after) {
    if (!before.has(key)) entered.push(key);
    else if (Math.abs(before.get(key) - top) >= 1) moved.push([key, Math.round(before.get(key) - top)]);
  }
  return { moved, entered };
}

const listShown = () => document.querySelector("#main .table-scroll");

export function snapshotRows() {
  if (!listShown() || !listDrawn) return null;
  return { tops: new Map(rowsOnScreen().map(([id, , top]) => [id, top])) };
}

export function settleRows(before) {
  const scroller = listShown();
  listDrawn = Boolean(scroller);
  if (!before || !scroller || reducedMotion.matches) return;
  const rows = rowsOnScreen();
  const byId = new Map(rows.map(([id, node]) => [id, node]));
  const { moved, entered } = rowMoves(before.tops, new Map(rows.map(([id, , top]) => [id, top])));
  for (const [id, dy] of moved) {
    animate(byId.get(id), [{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 260, easing: CALM });
  }
  entered.slice(0, RISE_ROWS).forEach((id, index) => {
    const frames = [{ opacity: 0, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }];
    animate(byId.get(id), frames, { duration: 200, delay: index * 20, fill: "backwards" });
  });
}
