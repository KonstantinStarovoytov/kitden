// Open a Kit… (the Library's add panel, On this computer): compare a kitden-kit.json with one
// project and one client, read-only. The file's text goes to /api/kits/compare as it is; the page
// shows each row as the server gives it (name, kind, status and reason, in file order) and uses
// its `key` only to tell the states apart. Nothing is staged or applied, and nothing about the
// Kit is stored or put in the address: its text lives in this panel's memory and goes when the
// panel closes. The file's name is never read.
import { kindPill } from "./add-panel.js";
import { notPrepared, postJson } from "./api.js";
import { button, el, icon, reportError } from "./dom.js";
import { header, openPanel, panelState, whenGone } from "./panel.js";
import { CLIENT_NAMES, projectMenu, shownClients } from "./parts.js";
import { data, onRead, state } from "./store.js";

export const OPEN_KIT = "Open a Kit…";
export const KIT_TITLE = "Compare a Kit";
export const REPLACE = "Replace file…";
export const TRY_AGAIN = "Try again";
export const COMPARE_AGAIN = "Compare again";
// The parser's own words (kits.py): a file over 64 KiB reads the same whoever finds it.
export const KIT_MAX = 64 * 1024;
export const TOO_LARGE = "The file is larger than 64 KiB.";
export const NOT_UTF8 = "The file is not valid UTF-8.";
export const NOT_READ = "Could not read this file.";
// The route's own words when no project is given: no request is sent before one is picked.
export const CHOOSE_PROJECT = "Choose a project.";
export const FAILED = "Could not compare this Kit.";
export const READ_AGAIN = "Your setup was read again.";
export const KIND_WORDS = { skill: "Skill", plugin: "Plugin", mcp: "MCP server" };
export const KIND_ICONS = { skill: "sparkles", plugin: "puzzle", mcp: "server" };
// The server's keys (views/words.py KIT_STATUS): here or the same files, a conflict, or a doubt.
export const PRESENT = ["here", "same"];
export const CONFLICT = ["source", "edits", "copies"];
export const WARN = [...CONFLICT, "unsure"];

// The file's text, decoded strictly so bad bytes reach no one as other text: { text }, or
// { error } with the words to show. A file over 64 KiB is not read at all.
export async function readKitFile(file) {
  if (!file) return null;
  if (file.size > KIT_MAX) return { error: TOO_LARGE };
  let bytes = null;
  try {
    bytes = await file.arrayBuffer();
  } catch {
    return { error: NOT_READ };
  }
  if (bytes.byteLength > KIT_MAX) return { error: TOO_LARGE };
  try {
    // A byte order mark stays, so the server's parser answers for it as for any other file.
    return { text: new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes) };
  } catch {
    return { error: NOT_UTF8 };
  }
}

// What the rows say together: "all" here, a "conflict" (another source, local edits, several
// copies), or "partial".
export function rowsLook(rows) {
  const keys = rows.map((row) => row.key);
  if (keys.some((key) => CONFLICT.includes(key))) return "conflict";
  return keys.length && keys.every((key) => PRESENT.includes(key)) ? "all" : "partial";
}

// The state an answer of the compare route gives (api.js postJson's { ok, status, data }, or null
// when there was none): the rows; an invalid file (413 and 422: replace the file); or a failure
// with the server's own words, which may be tried again; a place the route cannot use (409) may not.
export function kitState(answer) {
  const said = answer && answer.data && typeof answer.data.detail === "string" ? answer.data.detail : null;
  if (answer && answer.ok && answer.data && Array.isArray(answer.data.rows)) {
    return { state: "rows", rows: answer.data.rows, look: rowsLook(answer.data.rows) };
  }
  if (!answer || answer.status === 0) return { state: "failed", message: notPrepared(0) };
  if (answer.status === 413) return { state: "invalid", message: TOO_LARGE };
  if (answer.status === 422) return { state: "invalid", message: said || FAILED };
  if (answer.status === 409) return { state: "failed", message: said || FAILED, again: false };
  return { state: "failed", message: said || FAILED };
}

// One comparison at a time: the file's text, the project and the client. Each change asks again,
// and an answer to an older ask is dropped. `show(view)` hears each state; `post` is postJson.
// `read(began)`: a read of the setup that began after the shown rows were asked marks them stale,
// also when it began while they were still being asked: they are stale when they come.
// `drop()` forgets the text; nothing answers after it.
export function kitSession({ show, post = postJson, now = () => performance.now() }) {
  let text = null;
  let project = "";
  let client = "";
  let turn = 0;
  let askedAt = 0;
  let late = false;
  let last = null;
  const say = (view) => {
    last = view;
    show(view);
  };
  async function ask() {
    const mine = ++turn;
    if (text === null) return;
    if (!project) {
      say({ state: "choose", message: CHOOSE_PROJECT });
      return;
    }
    askedAt = now();
    late = false;
    say({ state: "loading" });
    let answer = null;
    try {
      answer = await post("/api/kits/compare", { project, client, text });
    } catch {
      answer = null;
    }
    if (mine !== turn || text === null) return;
    const view = kitState(answer);
    say(late && view.state === "rows" ? { ...view, stale: true } : view);
  }
  return {
    ask,
    file(result) {
      if (result.error) {
        text = null;
        turn += 1;
        say({ state: "invalid", message: result.error });
        return Promise.resolve();
      }
      text = result.text;
      return ask();
    },
    target(next) {
      ({ project = project, client = client } = next);
      return ask();
    },
    read(began) {
      if (!last || began <= askedAt) return;
      if (last.state === "loading") late = true;
      else if (last.state === "rows" && !last.stale) say({ ...last, stale: true });
    },
    drop() {
      text = null;
      last = null;
      turn += 1;
    },
    get held() {
      return text !== null;
    },
  };
}

// A row of the comparison, text only: its kind's tile, the name, "Skill · <reason>" and the status.
// It reads; a press does nothing.
export function kitRow(row) {
  const node = el("div", "res kit-row");
  node.setAttribute("role", "listitem");
  node.tabIndex = -1;
  node.dataset.kit = row.key;
  if (PRESENT.includes(row.key)) node.classList.add("done");
  const tile = el("span", "itile");
  tile.append(icon(KIND_ICONS[row.kind] || "file-text", 14));
  const words = el("span", "tx");
  words.append(el("b", null, row.name), el("small", null, `${KIND_WORDS[row.kind] || row.kind} · ${row.reason}`));
  node.append(tile, words, el("span", WARN.includes(row.key) ? "st warn" : "st", row.status));
  return node;
}

// Up, Down, Home and End move through the rows; the list is one stop for Tab.
function rowKeys(list) {
  list.addEventListener("keydown", (event) => {
    const rows = [...list.children];
    const at = rows.indexOf(event.target);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: rows.length - 1 }[event.key];
    if (at < 0 || to === undefined) return;
    event.preventDefault();
    const next = rows[Math.max(0, Math.min(rows.length - 1, to))];
    for (const row of rows) row.tabIndex = row === next ? 0 : -1;
    next.focus();
  });
}

// A hidden file input; `onFile(file)` hears a pick. A cancel picks nothing.
function fileInput(onFile) {
  const input = el("input");
  input.type = "file";
  input.accept = ".json,application/json";
  input.hidden = true;
  input.tabIndex = -1;
  input.addEventListener("change", () => {
    const file = input.files && input.files[0];
    input.value = "";
    if (file) onFile(file).catch(reportError);
  });
  return input;
}

// The clients Kitden reads that are on this computer, in client order.
export function clientsHere() {
  const list = data.clients || [];
  return shownClients(list).filter((id) => !list.some((c) => c.id === id && c.status === "not_found"));
}

// The entry in the add panel: a quiet "Open a Kit…" that opens the file picker. A picked file opens
// the Kit panel in the panel's place.
export function kitEntry() {
  const input = fileInput(async (file) => openKit(await readKitFile(file)));
  const open = button(OPEN_KIT, () => input.click(), "btn ghost small add-more");
  open.dataset.focus = "kit:open";
  return [open, input];
}

// The project menu (the top bar's, with ids from `prefix` and no All projects row) and the client
// pill of a Kit panel. `onProject(id)` and `onClient(id)` hear a change; `place()` seats the pill
// once it is in the panel. Shared by Open a Kit… and Share setup… (kit-share.js).
export function kitTarget({ prefix, project, client, clients, onProject, onClient }) {
  const node = el("div", "kit-target");
  const where = el("div", "where-box kit-where");
  const pickProject = (id) => {
    const before = where.querySelector(".where-name");
    project = id;
    drawPicker(before ? before.textContent : null);
    onProject(id);
  };
  const drawPicker = (from = null) => {
    const had = where.contains(document.activeElement);
    where.replaceChildren(projectMenu(data.projects || [], project, pickProject, from, { prefix: `${prefix}-where`, all: false }));
    if (had) where.querySelector(".where").focus({ preventScroll: true });
  };
  drawPicker();
  const pill = kindPill(clients.map((id) => [id, CLIENT_NAMES[id] || id]), onClient, { start: client, key: `${prefix}-client` });
  pill.node.setAttribute("role", "group");
  pill.node.setAttribute("aria-label", "Client");
  node.append(where, pill.node);
  return { node, place: () => pill.place() };
}

// The project a Kit panel starts on: the page's, when one is picked and known; else none yet.
export const startProject = () => (state.project && (data.projects || []).some((p) => p.id === state.project) ? state.project : "");

// The Kit panel for a read file (`result` from readKitFile): the project (the page's when one is
// picked, else none yet) and the client pill over the rows, and "Replace file…" under them.
export function openKit(result) {
  if (!result) return;
  const project = startProject();
  const clients = clientsHere();
  const client = clients[0] || "";
  const body = el("div", "body add-body kit-body");
  const note = el("p", "muted kit-note");
  note.setAttribute("aria-live", "polite");
  const action = button(TRY_AGAIN, () => session.ask(), "btn ghost small");
  action.hidden = true;
  const wait = el("div", "catalog-progress");
  wait.setAttribute("role", "progressbar");
  wait.setAttribute("aria-label", "Comparing");
  wait.hidden = true;
  const list = el("div", "add-list kit-list");
  list.setAttribute("role", "list");
  list.setAttribute("aria-label", "Kit items");
  rowKeys(list);
  const replaceInput = fileInput(async (file) => session.file(await readKitFile(file)));
  const replace = button(REPLACE, () => replaceInput.click(), "btn ghost small add-more");

  // Focus that was on a part the state hides or replaces goes to the first row, or to Replace.
  // An answer that came stale shows no rows: the ones on screen were asked before it.
  let asking = false;
  const show = (view) => {
    const active = document.activeElement;
    const had = active === action || list.contains(active);
    list.classList.toggle("kit-wait", view.state === "loading");
    list.classList.toggle("kit-stale", Boolean(view.stale));
    list.setAttribute("aria-busy", String(view.state === "loading"));
    wait.hidden = !(view.state === "loading" && !list.children.length);
    if (view.state === "rows" && !view.stale) {
      const rows = view.rows.map(kitRow);
      if (rows[0]) rows[0].tabIndex = 0;
      list.replaceChildren(...rows);
      list.dataset.look = view.look;
    } else if (view.state !== "loading" && (!view.stale || asking)) {
      list.replaceChildren();
      delete list.dataset.look;
    }
    asking = view.state === "loading";
    note.textContent = view.stale ? READ_AGAIN : view.message || "";
    note.hidden = !note.textContent;
    note.classList.toggle("error", ["invalid", "failed"].includes(view.state));
    action.textContent = view.stale ? COMPARE_AGAIN : TRY_AGAIN;
    action.hidden = !(view.stale || (view.state === "failed" && view.again !== false));
    if (had && (action.hidden || !action.isConnected) && !list.contains(document.activeElement)) (list.children[0] || replace).focus();
  };
  const session = kitSession({ show });

  const target = kitTarget({
    prefix: "kit", project, client, clients,
    onProject: (id) => session.target({ project: id }).catch(reportError),
    onClient: (id) => session.target({ client: id }).catch(reportError),
  });
  body.append(target.node, note, action, wait, list, replace, replaceInput);

  const head = header("Library", KIT_TITLE, null);
  panelState.current = { type: "kit" };
  openPanel([head, body]);
  target.place();
  const stopReading = onRead((began) => session.read(began));
  whenGone(head, () => {
    session.drop();
    stopReading();
  });
  session.target({ project, client }).catch(reportError);
  return session.file(result);
}
