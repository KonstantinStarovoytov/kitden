// Share setup… (the Library's head): a kitden-kit.json of public items from one project and one
// client. The sender ticks items (none at first) and asks; /api/kits/export builds the document and
// says what is left out and why. The page shows both and downloads the server's exact text as
// kitden-kit.json, in the browser: the file is not sent anywhere, and the server writes no file. The
// request holds ids only. Any change of the items, project or client, or a read of the setup after
// the ask, drops the document. Nothing about it is stored or put in the address; closing drops it.
import { getJson, notPrepared, postJson, query } from "./api.js";
import { technical } from "./details.js";
import { openDiscovery } from "./discovery.js";
import { button, el, icon, reportError } from "./dom.js";
import { CHOOSE_PROJECT, clientsHere, KIND_ICONS, KIND_WORDS, kitTarget, READ_AGAIN, startProject, TRY_AGAIN } from "./kits.js";
import { header, openPanel, panelState, stepTo, whenGone } from "./panel.js";
import { data, onRead, onReadStart } from "./store.js";

export const SHARE = "Share setup…";
export const SHARE_TITLE = "Share setup";
export const MAKE = "Make Kit";
export const DOWNLOAD = "Download";
export const BACK = "Back";
export const BY_TASK = "Pick skills by task…";
export const CHOOSE_COPY = "Choose a public copy…";
export const PICK_TITLE = "Choose a public copy";
export const GITHUB = "Kitden will contact GitHub to download the public copy.";
export const GITHUB_MANY = "Kitden will contact GitHub to download the public copies.";
// The notice for `count` copies to download: one yes covers them all.
export const githubNotice = (count) => (count > 1 ? GITHUB_MANY : GITHUB);
export const FROM_GITHUB = "Download from GitHub";
// The ready group: what the file holds. It is local and not sent, so not "Shared".
export const IN_FILE = "In file";
export const LEFT_OUT = "Left out";
export const NO_ITEMS = "No plugins or skills here.";
export const NOT_LISTED = "Could not read the items.";
export const NOT_MADE = "Could not make the Kit.";
export const KIT_FILE = "kitden-kit.json";
// The count line over a review: "5 ready · 1 left out", from the server's two lists.
export const readyWords = (shared, left) => (left ? `${shared} ready · ${left} left out` : `${shared} ready`);
const EXPORT = "/api/kits/export";
// The most items a Kit holds (kits.py MAX_ITEMS).
export const KIT_ITEMS = 50;

// The items a client loads in the project, from the Library's map (/api/library-map): its own
// plugins and skills, each once, by its first inventory id there. A plugin's parts are not items.
export function shareItems(map, client) {
  const seen = new Set();
  const out = [];
  for (const group of (map && map.groups) || []) {
    for (const item of group.items || []) {
      const id = ((item.items || {})[client] || [])[0];
      if (!["skill", "plugin"].includes(item.kind) || (item.by || {})[client] !== "on" || !id || seen.has(id)) continue;
      seen.add(id);
      out.push({ id, kind: item.kind, name: item.name });
    }
  }
  return out;
}

const readItems = (project) => getJson(`/api/library-map${query({ project })}`);

// The state an answer of the export route gives: the document with what is shared and left out;
// none can be shared (422, with the left-out rows); or a failure in the server's words, which may be
// tried again, except for a place the route cannot use (409). A 404 is `lost`: like a 409, the project
// or client may be gone.
export function shareState(answer) {
  const got = answer && answer.data;
  const said = got && typeof got.detail === "string" ? got.detail : null;
  if (answer && answer.ok && got && typeof got.kit === "string") {
    return { state: "doc", kit: got.kit, shared: got.shared || [], excluded: got.excluded || [] };
  }
  if (!answer || answer.status === 0) return { state: "failed", message: notPrepared(0) };
  if (answer.status === 422 && got && Array.isArray(got.excluded)) return { state: "none", message: said || NOT_MADE, excluded: got.excluded };
  if (answer.status === 409) return { state: "failed", message: said || NOT_MADE, again: false };
  if (answer.status === 404) return { state: "failed", message: said || NOT_MADE, lost: true };
  return { state: "failed", message: said || NOT_MADE };
}

// One share at a time: the project, the client, the ticked items and the catalog results picked
// for some of them. `show(view)` hears each state; `post` is postJson, `list(project)` reads the
// Library's map. Another project or client reads the items again and unticks all; a tick, Back or
// a newer ask drops the document, and an answer to an older ask is dropped. `read(began)`: a read
// of the setup that began after the ask marks the document stale; it cannot be downloaded then.
// The Library's Kit draft (kit-draft.js) holds its place with no read (`hold`) and changes its
// picks with `addMany`, `remove` and `clear`: each is one update, never a request.
export function shareSession({ show, post = postJson, list = readItems, now = () => performance.now() }) {
  let project = "";
  let client = "";
  let items = null;
  const picked = new Set();
  const chosen = new Map();
  let turn = 0;
  let askedAt = 0;
  let late = false;
  let last = null;
  const say = (view) => {
    last = view;
    show(view);
  };
  const choosing = () => say({ state: "pick", items, picked: [...picked] });
  async function read() {
    const mine = ++turn;
    items = null;
    picked.clear();
    chosen.clear();
    if (!project) {
      say({ state: "choose", message: CHOOSE_PROJECT });
      return;
    }
    say({ state: "listing" });
    let map = null;
    try {
      map = await list(project);
    } catch {
      map = null;
    }
    if (mine !== turn) return;
    items = map ? shareItems(map, client) : null;
    if (!items) say({ state: "unlisted", message: NOT_LISTED });
    else if (!items.length) say({ state: "empty", message: NO_ITEMS });
    else choosing();
  }
  async function ask(download) {
    const mine = ++turn;
    if (!project || !picked.size) return;
    askedAt = now();
    late = false;
    say({ state: "loading" });
    const body = { project, client, items: [...picked] };
    if (chosen.size) body.chosen = Object.fromEntries(chosen);
    if (download) body.download = true;
    let answer = null;
    try {
      answer = await post(EXPORT, body);
    } catch {
      answer = null;
    }
    if (mine !== turn) return;
    const view = shareState(answer);
    say(late && view.state !== "failed" ? { ...view, stale: true } : view);
  }
  return {
    target(next) {
      ({ project = project, client = client } = next);
      return read();
    },
    list: read,
    // A place for the draft: every pick goes, and nothing is read.
    hold(next) {
      turn += 1;
      ({ project, client } = next);
      items = [];
      picked.clear();
      chosen.clear();
      last = null;
    },
    // Add the items (`{ id, kind, name }`) not picked yet, in order, all or none: none when the
    // picks would pass KIT_ITEMS. True when some were added.
    addMany(list) {
      const fresh = [...new Map(list.filter((item) => !picked.has(item.id)).map((item) => [item.id, item])).values()];
      if (!fresh.length || picked.size + fresh.length > KIT_ITEMS) return false;
      items = [...(items || []).filter((item) => !fresh.some((one) => one.id === item.id)), ...fresh];
      for (const item of fresh) picked.add(item.id);
      turn += 1;
      choosing();
      return true;
    },
    remove(id) {
      if (!picked.has(id)) return;
      picked.delete(id);
      chosen.delete(id);
      turn += 1;
      choosing();
    },
    clear() {
      if (!picked.size) return;
      picked.clear();
      chosen.clear();
      turn += 1;
      choosing();
    },
    get picked() {
      return [...picked];
    },
    toggle(id) {
      if (!items || !items.some((item) => item.id === id)) return;
      if (picked.has(id)) {
        picked.delete(id);
        chosen.delete(id);
      } else picked.add(id);
      turn += 1;
      choosing();
    },
    ask: () => ask(false),
    // The yes after the page said Kitden will contact GitHub.
    fetch: () => ask(true),
    choose(id, result) {
      if (!picked.has(id)) return Promise.resolve();
      chosen.set(id, result);
      return ask(false);
    },
    back() {
      turn += 1;
      if (items) choosing();
    },
    // The review is left (Edit Kit, closed, or the catalog opened in its place): its document goes
    // and a late answer is dropped. The picks stay, and nothing is shown.
    forget() {
      turn += 1;
      last = null;
    },
    read(began) {
      if (!last || began <= askedAt) return;
      if (last.state === "loading") late = true;
      else if (["doc", "none"].includes(last.state) && !last.stale) say({ ...last, stale: true });
    },
    drop() {
      turn += 1;
      project = "";
      items = null;
      picked.clear();
      chosen.clear();
      last = null;
    },
    // The document as the server made it, while it is the one shown and not stale.
    get kit() {
      return last && last.state === "doc" && !last.stale ? last.kit : null;
    },
    get items() {
      return items || [];
    },
  };
}

// The file as the browser saves it: the server's text, byte for byte (it is ASCII).
export const kitBlob = (text) => new Blob([text], { type: "application/json" });

// Save `text` as kitden-kit.json, in the browser.
export function saveKit(text) {
  const url = URL.createObjectURL(kitBlob(text));
  const link = el("a");
  link.href = url;
  link.download = KIT_FILE;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// The fields the file holds for each item, under Technical details: repository, commit and folder,
// or the registry name. The server's text read for showing only; the download is the text itself.
export function kitFields(text) {
  let items = [];
  try {
    items = JSON.parse(text).items;
  } catch {
    return [];
  }
  return (Array.isArray(items) ? items : []).map((item) => ({ title: item.name || item.registry || "", path: item.repo || null, key: item.commit || null, summary: item.path || null }));
}

// One item to tick: its kind's mark, its name over its kind, and a check.
function itemTick(item, press) {
  const node = el("button", "pick multi");
  node.type = "button";
  node.setAttribute("role", "checkbox");
  node.setAttribute("aria-checked", "false");
  node.dataset.item = item.id;
  const words = el("span", "pk-tx");
  words.append(el("b", null, item.name), el("small", null, KIND_WORDS[item.kind] || item.kind));
  const box = el("span", "chk");
  box.append(icon("check", 12));
  node.append(icon(KIND_ICONS[item.kind] || "file-text", 14), words, box);
  node.addEventListener("click", () => press(item.id));
  return node;
}

// A row of what is shared or left out, text only: the kind's tile, the name, "Skill · <words>" (the
// server's label or reason) and, under them, `extra` (a button) when given.
export function shareRow(item, words, extra = null) {
  const node = el("div", "res kit-row");
  node.setAttribute("role", "listitem");
  node.dataset.item = item.id;
  const tile = el("span", "itile");
  tile.append(icon(KIND_ICONS[item.kind] || "file-text", 14));
  const text = el("span", "tx");
  const kind = KIND_WORDS[item.kind] || item.kind;
  text.append(el("b", null, item.name), el("small", null, words ? `${kind} · ${words}` : kind));
  if (extra) text.append(extra);
  node.append(tile, text);
  return node;
}

// A part reached by keys comes out from under the foot (style.css .share-foot). Firefox scrolls
// a focused part only once it leaves the scroller, not when the foot covers it.
function clearFoot(body) {
  body.addEventListener("focusin", (event) => {
    const part = event.target;
    if (part.matches(":focus-visible") && !part.closest(".share-foot")) part.scrollIntoView({ block: "nearest" });
  });
}

function rowList(label) {
  const list = el("div", "add-list kit-list");
  list.setAttribute("role", "list");
  list.setAttribute("aria-label", label);
  return list;
}

function progress(label) {
  const node = el("div", "catalog-progress");
  node.setAttribute("role", "progressbar");
  node.setAttribute("aria-label", label);
  node.hidden = true;
  return node;
}

// A Kit's review in the panel, for both ways in: Share setup…'s step after its ticks, and the
// Library's Review Kit (kit-draft.js). `session` is a shareSession whose review views come to
// `show`. It shows the server's count line, what is left out with each reason, then what is in the
// file (left out first, so it is seen without scrolling), the
// fields, Download (the current document only, on a press) and `back` ([label, fn]: Back to the
// ticks, or Edit Kit to the List). Choose a public copy… opens the catalog in the panel's place and
// comes back here. `head` is the panel's header: `listen()` once it shows, and while it shows a
// read of the setup makes the document stale; once it is gone (closed, or other content came, but
// not the catalog), `gone` runs. A scan or a read that starts makes the document stale at once,
// and an ask on its way comes stale. `ask` is the review's own ask (Try again, and `remake` after a
// rescan), which waits while `waits()`; `lost`, when given, runs on a lost place, which then has no
// Try again.
export function kitReview({ session, head, back, gone, ask = () => session.ask(), remake = MAKE, lost = null, waits = () => false }) {
  // A catalog result is being picked in the panel's place: leaving is not closing.
  let away = false;
  let stopReading = () => {};
  const body = el("div", "body add-body kit-body");
  const note = el("p", "muted kit-note");
  note.setAttribute("aria-live", "polite");
  const action = button(TRY_AGAIN, () => (waits() ? null : ask()), "btn ghost small");
  const hold = () => (waits() ? action.setAttribute("aria-disabled", "true") : action.removeAttribute("aria-disabled"));
  const wait = progress("Making the Kit");
  const sharedHead = el("div", "add-group");
  const shared = rowList(IN_FILE);
  const leftHead = el("div", "add-group");
  const left = rowList(LEFT_OUT);
  const github = el("p", "muted kit-note", GITHUB);
  const getCopy = button(FROM_GITHUB, () => session.fetch(), "btn small");
  const fields = el("div");
  const foot = el("div", "share-foot");
  const download = button(DOWNLOAD, () => {
    if (session.kit !== null) saveKit(session.kit);
  }, "btn primary");
  const leave = button(back[0], back[1], "btn");
  foot.append(download, leave);

  // What the server said of each item, by id: the items are the page's own Library rows. A row
  // the server marks `pick` can take a catalog result, again after a wrong one.
  const named = (id) => session.items.find((item) => item.id === id) || { id, kind: "", name: id };
  const offers = (row) => !data.demo && row.pick === true;
  const leftRow = (row) => {
    const item = named(row.item);
    return shareRow(item, row.reason, offers(row) ? button(CHOOSE_COPY, () => choose(item), "btn small") : null);
  };
  // An answer that came stale shows no rows: the ones on screen were asked before it.
  let asking = false;
  const show = (view) => {
    const loading = view.state === "loading";
    for (const list of [shared, left]) {
      list.classList.toggle("kit-wait", loading);
      list.classList.toggle("kit-stale", Boolean(view.stale));
      list.setAttribute("aria-busy", String(loading));
    }
    let count = "";
    if (!loading && (!view.stale || asking)) {
      const fresh = !view.stale;
      const sharing = fresh && view.state === "doc" ? view.shared : [];
      const leaving = fresh && ["doc", "none"].includes(view.state) ? view.excluded : [];
      shared.replaceChildren(...sharing.map((row) => shareRow(named(row.item), row.label)));
      left.replaceChildren(...leaving.map(leftRow));
      sharedHead.textContent = `${IN_FILE} · ${sharing.length}`;
      leftHead.textContent = `${LEFT_OUT} · ${leaving.length}`;
      const rows = fresh && view.state === "doc" ? kitFields(view.kit) : [];
      fields.replaceChildren(...(rows.length ? [technical(rows)] : []));
      const fetching = leaving.filter((row) => row.download).length;
      github.textContent = githubNotice(fetching);
      github.hidden = getCopy.hidden = !fetching;
      if (fresh && view.state === "doc") count = readyWords(sharing.length, leaving.length);
    }
    asking = loading;
    // While an ask loads, its buttons cannot ask again.
    getCopy.disabled = loading;
    for (const choice of left.querySelectorAll("button")) choice.disabled = loading;
    wait.hidden = !(loading && !shared.children.length && !left.children.length);
    sharedHead.hidden = shared.hidden = !shared.children.length;
    leftHead.hidden = left.hidden = !left.children.length;
    note.textContent = view.stale ? READ_AGAIN : view.message || count;
    note.hidden = !note.textContent;
    note.classList.toggle("error", view.state === "failed");
    const gonePlace = Boolean(lost && view.state === "failed" && (view.lost || view.again === false));
    action.textContent = view.stale ? remake : TRY_AGAIN;
    action.hidden = !(view.stale || (view.state === "failed" && view.again !== false && !gonePlace));
    download.hidden = !(view.state === "doc" && !view.stale);
    if (view.stale) github.hidden = getCopy.hidden = true;
    hold();
    if (gonePlace) lost();
  };

  // A left-out item's public copy, picked from the catalog search in the panel's place; the
  // panel comes back with it and asks again. Back comes back without one: the review's ask again,
  // then focus on the item's Choose a public copy… (or the way back when it has none).
  const choose = (item) => {
    away = true;
    session.forget();
    const pick = { label: `Use for ${item.name}`, use: (row) => cameBack(item, row), back: () => cameBack(item, null) };
    return openDiscovery(item.kind, { pick, title: PICK_TITLE, query: item.name });
  };
  const listen = () => {
    panelState.current = { type: "share" };
    const starts = onReadStart((at) => {
      session.read(at);
      hold();
    });
    const ends = onRead(hold);
    stopReading = () => { starts(); ends(); };
    whenGone(head, () => {
      stopReading();
      if (!away) gone();
    });
  };
  const cameBack = async (item, row) => {
    away = false;
    openPanel([head, body]);
    listen();
    // A pick that left the Kit meanwhile takes no copy: the picks there are now are asked.
    if (row && session.picked.includes(item.id)) return session.choose(item.id, row.id);
    await ask();
    const again = left.querySelector(`[data-item="${item.id}"] button`);
    if (body.isConnected) (again || leave).focus({ preventScroll: true });
  };

  body.append(note, action, wait, leftHead, left, github, getCopy, sharedHead, shared, fields, foot);
  clearFoot(body);
  return { body, show, listen };
}

// Share setup…: the place and the items to tick, then, a step on, the review (kitReview) with Back.
// While nothing is ticked, Pick skills by task… hands the place shown to `byTask(project, client)`.
export function openShare({ byTask = null } = {}) {
  const head = header("Library", SHARE_TITLE, null);
  const clients = clientsHere();
  const place = { project: startProject(), client: clients[0] || "" };
  const { project, client } = place;

  const pickBody = el("div", "body add-body kit-body");
  const pickNote = el("p", "muted kit-note");
  pickNote.setAttribute("aria-live", "polite");
  const listAgain = button(TRY_AGAIN, () => session.list(), "btn ghost small");
  const listWait = progress("Reading items");
  const picks = el("div", "picks");
  picks.setAttribute("role", "group");
  picks.setAttribute("aria-label", "Items");
  const make = button(MAKE, () => toReview(), "btn primary share-make");
  const makeFoot = el("div", "share-foot");
  makeFoot.append(make);
  const toTask = byTask ? button(BY_TASK, () => byTask(place.project, place.client), "btn ghost small kit-by-task") : null;
  // An action, as the bulk add: its icon in the small button.
  if (toTask) toTask.prepend(icon("stack-add", 14));
  let drawnItems = null;

  const showPick = (view) => {
    pickNote.textContent = view.message || "";
    pickNote.hidden = !pickNote.textContent;
    pickNote.classList.toggle("error", view.state === "unlisted");
    listAgain.hidden = view.state !== "unlisted";
    listWait.hidden = view.state !== "listing";
    if (view.state === "pick") {
      if (drawnItems !== view.items) {
        picks.replaceChildren(...view.items.map((item) => itemTick(item, (id) => session.toggle(id))));
        drawnItems = view.items;
      }
      for (const node of picks.children) {
        const on = view.picked.includes(node.dataset.item);
        node.classList.toggle("on", on);
        node.setAttribute("aria-checked", String(on));
      }
    } else {
      picks.replaceChildren();
      drawnItems = null;
    }
    make.hidden = view.state !== "pick";
    make.disabled = !(view.picked && view.picked.length);
    if (toTask) toTask.hidden = Boolean(view.picked && view.picked.length);
  };

  const PICKING = ["choose", "listing", "unlisted", "empty", "pick"];
  let review = null;
  const session = shareSession({ show: (view) => (PICKING.includes(view.state) ? showPick(view) : review.show(view)) });
  review = kitReview({ session, head, back: [BACK, () => toPick()], gone: () => session.drop() });

  const toReview = async () => {
    const asked = session.ask();
    await stepTo([head, review.body]);
    await asked;
  };
  const toPick = async () => {
    session.back();
    await stepTo([head, pickBody], "back");
    if (pickBody.isConnected) make.focus({ preventScroll: true });
  };

  const target = kitTarget({
    prefix: "share", project, client, clients,
    onProject: (id) => {
      place.project = id;
      return session.target({ project: id }).catch(reportError);
    },
    onClient: (id) => {
      place.client = id;
      return session.target({ client: id }).catch(reportError);
    },
  });
  pickBody.append(...[target.node, toTask, pickNote, listAgain, listWait, picks, makeFoot].filter(Boolean));
  clearFoot(pickBody);
  openPanel([head, pickBody]);
  target.place();
  review.listen();
  return session.target({ project, client });
}
