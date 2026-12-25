// The Library page (its map is library-map.js) and the rows it reads beside the map: every plugin and
// skill of the project shown, with the kinds of work the server gives each skill
// (/api/library-list). The map's filter and Tasks in a skill's Details read them.
import { getJson, query } from "./api.js";
import { chooseButton, showChoice } from "./clients-choice.js";
import { button, el, icon, joinWords } from "./dom.js";
import { pressLibraryAdd, renderLibraryMap } from "./library-map.js";
import { addHeadButton, headActions } from "./map-page.js";
import { afterPress } from "./press.js";
import { openInfo } from "./panel.js";
import { CLIENT_NAMES, lookFor, shownClients } from "./parts.js";
import { afterShared, data, freshness, readLibraryMap, render, state, visits } from "./store.js";

const ADD_WORDS = "Add plugins, skills or servers from the catalogs";

// The last answer, the last question that failed and the one on its way, each `{ project, at }` with
// `at` when it was asked. One asked before the last reload is old. Only the last question sent
// changes them, so an older answer never replaces a newer one.
let kept = null;
let failed = null;
let pending = null;

const isNow = (one) => Boolean(one) && one.project === state.project && one.at >= freshness.reloadStartedAt;

// Read the rows of the project shown, unless they are in, on their way, or failed since the last
// reload. `draws`: the map is drawn again once they come. Never rejects.
function readRows(draws = false) {
  if (isNow(pending)) {
    pending.draws ||= draws;
    return pending.read;
  }
  if (isNow(kept) || isNow(failed)) return Promise.resolve();
  const { project } = state;
  const job = { project, at: performance.now(), draws };
  pending = job;
  job.read = getJson(`/api/library-list${query({ project, kind: "plugin", show: "mine" })}`).then((answer) => {
    if (pending !== job) return;
    kept = { project, at: job.at, answer };
    if (job.draws) afterPress(() => { if (state.view === "library" && state.project === project) render(); });
  }, () => { if (pending === job) failed = job; }).finally(() => { if (pending === job) pending = null; });
  return job.read;
}

// The rows of the project shown, whatever their age; null until they are in.
const rowsNow = () => (kept && kept.project === state.project ? kept.answer : null);

// The rows for a draw of the map, which asks for them when nothing else has. The page's first reload
// reads them with everything else (app.js refresh). It asks once the draw is over: an address of
// another project is drawn just before its reload starts (app.js addressChanged), and that asks too.
// Nothing is asked once the person left the Library.
function rowsForMap() {
  if (freshness.reloadStartedAt) queueMicrotask(() => afterShared(() => (state.view === "library" ? readRows(true) : undefined)));
  return rowsNow();
}

// For a caller that draws the page itself once the rows are read (a reload, a change or a project
// switch). Call it right after reload() starts. Nothing is read for a project no longer on the list
// (afterShared).
export function loadLibrary() {
  return state.view === "library" ? afterShared(() => readRows()) : Promise.resolve();
}

// Whether `promise` settles within `ms` (a failure counts as settled). It is not cancelled.
export function raceSlow(promise, ms) {
  return Promise.race([
    Promise.resolve(promise).then(() => true, () => true),
    new Promise((done) => setTimeout(() => done(false), ms)),
  ]);
}

// A press on a link to the Library. The function it gives says whether the link still counts: the
// person did not go to another page or project, or press a newer one.
let links = 0;
export function linkPress() {
  const mine = ++links;
  const visit = visits.n;
  const { project } = state;
  return () => mine === links && visit === visits.n && project === state.project;
}

// Wait up to a moment for what the Library draws first, its rows and its map. False: the link no
// longer counts, so the caller opens nothing. `still`: linkPress() of a press that waited before.
const READY_WAIT_MS = 300;
export async function readyLibrary(still = linkPress()) {
  await raceSlow(Promise.all([afterShared(() => readRows()), readLibraryMap()]), READY_WAIT_MS);
  return still();
}

// The page: its head, then the map, which returns what the top search found there (app.js shows the
// chip).
export function renderLibrary(main, { again = false } = {}) {
  const head = el("div", "page-head");
  // "+ Add" opens the catalogs of plugins, skills and servers: a plus whose hover and spoken name
  // say so.
  const add = iconOnly(addHeadButton("", "add:plugins", pressLibraryAdd), "plus", ADD_WORDS);
  head.append(el("h1", null, "Library"), headActions(chooseButton(), add));
  main.append(head);
  return renderLibraryMap(main, { head, again, rows: rowsForMap() });
}

// The skill a card's Details show (`id`: "item:<id>"), the rows it is in and their project; null when
// this project's rows have none (not read yet, or not a top-level skill).
export function listSkill(id) {
  const answer = rowsNow();
  if (!answer || !id || !id.startsWith("item:")) return null;
  const entry = answer.groups.flatMap((group) => group.items).find((item) => `item:${item.id}` === id);
  return entry && entry.kind === "skill" ? { entry, answer, project: state.project } : null;
}

// A head button that is an icon alone (30 by 28): its title and spoken name are its words.
function iconOnly(node, name, words) {
  node.classList.add("icon");
  node.append(icon(name, 16));
  node.title = words;
  node.setAttribute("aria-label", words);
  return node;
}

// No client found: which clients Kitden looks for; their folders and the demo command wait
// behind Details, as paths and commands do on every page.
export function noClients() {
  const box = el("div", "empty");
  const names = shownClients(data.clients).map((id) => CLIENT_NAMES[id]);
  box.append(el("strong", null, "Kitden found no AI coding clients."), el("p", null, `It looks for ${joinWords(names)}.`));
  box.append(button("Details", showLookFor, "btn"), button("Choose clients…", showChoice, "btn"));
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
