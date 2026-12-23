// Open a Kit… (the Library's add panel, On this computer): compare a Kit file with one project and
// one client, read-only. The file's text goes to /api/kits/compare as it is; the page shows each
// row as the server gives it (name, kind, status and reason, in file order) and uses its `key`
// only to tell the states apart. Missing skill rows can be ticked; one request checks them
// (/api/kits/resolve): a public reference on GitHub, after a notice; a skill the file carries
// at once, offline. Preview selected adds the checked ones to the preview tray as ordinary skill
// adds. Nothing about the Kit is stored or put in the address: its text lives in this panel's
// memory and goes when the panel closes. The file's name is never read.
// Open a Kit link… does the same with the one file a gist link names: the server reads it
// (/api/kits/fetch) on Open, and its text is then held as a chosen file's.
import { kindPill } from "./add-panel.js";
import { IN_PREVIEW } from "./details.js";
import { notPrepared, postJson } from "./api.js";
import { button, el, icon, joinWords, pageWaits, reportError, shortPath } from "./dom.js";
import { header, isPanelOpen, openPanel, panelState, technical, whenGone } from "./panel.js";
import { CLIENT_NAMES, projectMenu, shownClients } from "./parts.js";
import { data, onRead, state } from "./store.js";
import { addRowsToTray, keyFor, onTray, shownInTray, tray } from "./tray.js";

export const OPEN_KIT = "Open a Kit…";
export const OPEN_LINK = "Open a Kit link…";
export const LINK_LABEL = "Kit link";
export const OPEN = "Open";
// By Open on the Kits page: the server reads the link from GitHub, and only then.
export const GITHUB_READ = "Kitden will contact GitHub to read this Kit.";
const LINK_NOT_GIST = "Use a gist.github.com link.";
const LINK_FAILED = "Could not read this link. Try again later.";
const FETCH = "/api/kits/fetch";
// A Kit link: a gist's address, pinned to a revision or not (kit_link.py LINK).
export const KIT_LINK = /^https:\/\/gist\.github\.com\/[A-Za-z0-9][A-Za-z0-9-]{0,38}\/(?:[0-9a-f]{20}|[0-9a-f]{32})(?:\/[0-9a-f]{40})?$/;
export const kitLink = (value) => (typeof value === "string" && KIT_LINK.test(value) ? value : null);
// `kitden open <link>` gives the link's parts after "#kit=" in the page's start address.
// The Kit link read that is out, if any (it never fails); null when none is. The server reads
// one link at a time, so the page sends no second one meanwhile, also from a reopened panel.
let reading = null;
export const linkReading = () => reading;
// The Kit link of each address, at the start and later (`want(link)`, null for an address with
// none): the newest is opened with `open(link)` once `ready()` is done; an older one that is
// still waiting then never opens. Nothing is read. An `open` that waits itself asks `newest()` again.
export function addressLinks(open, ready) {
  let turn = 0;
  return (link) => {
    const mine = ++turn;
    const newest = () => mine === turn;
    if (link) ready().then(() => newest() && open(link, newest)).catch(reportError);
  };
}
// Back, Forward or an edited address, on its popstate or hashchange `event`: `take()` takes a
// Kit link out of the address, `follow()` follows the address, `want(link)` is addressLinks',
// `here()` is the page's address now (app.js).
// A browser sends both events for one change of the hash; when the first took a Kit link out,
// the hashchange names an address that is gone, and is skipped: it would drop that link.
export function addressHandler({ take, follow, want, here }) {
  return (event) => {
    if (event && event.type === "hashchange" && event.newURL !== here()) return;
    const given = take();
    follow();
    want(given);
  };
}
export const takeKitLink = (hash) => (typeof hash === "string" && hash.startsWith("#kit=") ? kitLink(`https://gist.github.com/${hash.slice(5)}`) : null);
export const KIT_TITLE = "Compare a Kit";
export const REPLACE = "Replace file…";
export const TRY_AGAIN = "Try again";
export const COMPARE_AGAIN = "Compare again";
// The parser's own words (kit_files.py): a file over 2 MiB reads the same whoever finds it.
export const PACKAGE_MAX = 2 * 1024 * 1024;
export const TOO_LARGE_FILE = "The file is larger than 2 MiB.";
export const NOT_UTF8 = "The file is not valid UTF-8.";
export const NOT_READ = "Could not read this file.";
// The route's own words when no project is given: no request is sent before one is picked.
export const CHOOSE_PROJECT = "Choose a project.";
export const FAILED = "Could not compare this Kit.";
export const READ_AGAIN = "Your setup was read again.";
export const SCAN_FAILED = "The scan failed. Showing the setup from before.";
export const KIND_WORDS = { skill: "Skill", plugin: "Plugin", mcp: "MCP server" };
export const KIND_ICONS = { skill: "sparkles", plugin: "puzzle", mcp: "server" };
// The server's keys (views/words.py KIT_STATUS): here or the same files, a conflict, or a doubt.
export const PRESENT = ["here", "same"];
export const CONFLICT = ["source", "edits", "copies", "yours"];
export const WARN = [...CONFLICT, "unsure"];

// Picking missing skills and checking their sources. The two labels are the plan's.
export const CHECK = "Check selected sources";
export const PREVIEW = "Preview selected";
export const CONFIRM = "Check";
export const CANCEL = "Cancel";
export const checkCount = (count) => (count === 1 ? "1 source to check." : `${count} sources to check.`);
export const GITHUB_CHECK = "Kitden will contact GitHub to check the selected public revisions.";
export const CHECKED = "Checked";
export const NOT_SAFETY = "A check shows which files would be added, not whether they are safe.";
export const CUT = "Only the start of SKILL.md is shown.";
export const OCCUPIED = "Apply or cancel the changes in preview first.";
export const CHECK_FAILED = "Could not check the sources.";
export const OPEN_SOURCE = "Open on GitHub";
// A skill the Kit file carries: where it comes from, and a fact its text holds.
export const FROM_FILE = "Kit file";
export const RUNS = "Claude Code can run commands from this skill by itself.";

// Check selected sources: before a check, and after one where a ticked row did not pass or was
// refused later, so a row that asks to be checked again has the button for it.
export const offersCheck = (view) => view.step === "idle" || (view.step === "done" && !view.ready && !view.previewing);

// Only a skill the comparison calls Missing can be ticked.
export const canTick = (row) => row.kind === "skill" && row.key === "missing";

// How many ticked rows are public references: only those are checked on GitHub.
export const refCount = (view) => view.refs || 0;

// The words over the check: the tray first; the GitHub notice and the count while references are
// asked (none for skills the file carries); then what a check shows, or why it failed.
export function checkWords(view) {
  if (view.blocked) return [OCCUPIED];
  if (["confirm", "busy"].includes(view.step)) return refCount(view) ? [checkCount(refCount(view)), GITHUB_CHECK] : [];
  if (view.step === "done") return [NOT_SAFETY];
  return view.message ? [view.message] : [];
}

// The ordinary skill add of a checked row (the D3 contract): the server's id, one client and the
// project, nothing else.
export const kitBody = (row, client, project) => ({ action: "skill.install", targets: [{ client }], params: { discovery: row.id, project } });

// Whether the tray holds a row that is not one of `keys`, and why it last refused an add.
const trayHoldsOthers = (keys) => tray.rows.some((row) => !keys.has(row.key));
const trayRefusal = () => tray.refused;

// The file's text, decoded strictly so bad bytes reach no one as other text: { text }, or
// { error } with the words to show. A file over 2 MiB is not read at all.
export async function readKitFile(file) {
  if (!file) return null;
  if (file.size > PACKAGE_MAX) return { error: TOO_LARGE_FILE };
  let bytes = null;
  try {
    bytes = await file.arrayBuffer();
  } catch {
    return { error: NOT_READ };
  }
  if (bytes.byteLength > PACKAGE_MAX) return { error: TOO_LARGE_FILE };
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

// How an opened Kit draws a row (kits-opened.js), by the server's key: `client`, what stands in the
// client's place ("item"; "warn", the item with a warning mark; "plus", a skill that can be added;
// "flat", the words alone), the `sign` between the two, and the `words`. `picks`: skills can be
// picked now. A key the page does not know is flat.
export function rowLook({ key, kind, status, reason }, picks = true) {
  const words = `${status} · ${reason}`;
  if (key === "here") return { client: "item", sign: "equal", words: "" };
  if (key === "same") return { client: "item", sign: "equal", words: reason };
  if (["source", "edits", "yours"].includes(key)) return { client: "item", sign: "equal-not", words };
  if (["copies", "off", "unsure"].includes(key)) return { client: "warn", sign: null, words };
  if (picks && canTick({ key, kind })) return { client: "plus", sign: null, words: "" };
  return { client: "flat", sign: null, words };
}

// The server's facts on an answer (web/app.py _scan_facts), as a rows view says them.
const scanFacts = (said) => ({
  ...(said.rescanning || said.scan_failed ? { stale: true } : {}),
  ...(said.scan_failed ? { scanFailed: true } : {}),
});

// The state an answer of the compare route gives (api.js postJson's { ok, status, data }, or null
// when there was none): the rows, with the Kit's name when it has one, `stale` when a scan ran
// meanwhile or the last one failed (`scanFailed`); an invalid file (413 and 422: replace the
// file); or a failure with the server's own words, which may be tried again; a place the route
// cannot use (409) may not.
export function kitState(answer) {
  const said = answer && answer.data && typeof answer.data.detail === "string" ? answer.data.detail : null;
  if (answer && answer.ok && answer.data && Array.isArray(answer.data.rows)) {
    const view = { state: "rows", rows: answer.data.rows, look: rowsLook(answer.data.rows), ...scanFacts(answer.data) };
    if (typeof answer.data.name === "string" && answer.data.name) view.name = answer.data.name;
    return view;
  }
  if (!answer || answer.status === 0) return { state: "failed", message: notPrepared(0) };
  if (answer.status === 413) return { state: "invalid", message: TOO_LARGE_FILE };
  if (answer.status === 422) return { state: "invalid", message: said || FAILED };
  if (answer.status === 409) return { state: "failed", message: said || FAILED, again: false };
  return { state: "failed", message: said || FAILED };
}

// One comparison at a time: the file's text, the project and the client. Each change asks again,
// and an answer to an older ask is dropped. `show(view)` hears each state; `post` is postJson.
// `read(began)`: a read of the setup that began after the shown rows were asked marks them stale,
// also when it began while they were still being asked: they are stale when they come.
// `drop()` forgets the text; nothing answers after it. `link(value)` reads a Kit link's file
// and holds its text as `file` would. A file, a pick, a link and `drop()` each start a new source:
// a file read or link answer still out after one is dropped. So is a pick or a link still read when
// `target()` changes the project or the client: the text held before it comes back, or "idle" with
// none. `name`: the Kit's, kept with its text ("" when it has none, or while another is read).
// `edit()` (the link field changed) drops the text, the rows ("idle") and all that is out, and
// reads nothing until Open.
// One read at a time on the page, across panels: a `link()` while one is out does nothing.
// `ask()` for the same source, project and client keeps the last rows on screen: the "loading"
// view carries them, and they can be ticked meanwhile, as stale ones can.
// The source check of the ticked rows: `check(view)` hears its state, { open (a check or a preview
// may go), can (rows can be ticked), tickable, picked (ordinals), count, step ("idle", "confirm",
// "busy" or "done"), results (the resolve rows), message, blocked (the tray holds other rows),
// ready (every tick passed), previewing (Preview selected is out) }. `occupied(keys)` says the tray
// holds a row whose key is not one of `keys`; `add(bodies, opts)` is addRowsToTray and `refusal()`
// the tray's notice ({reason, key?}: a new one each time it refuses); `demo()` is true in
// `kitden demo`. Results belong to one text, tick set, project, client and read of the setup:
// any change of these drops them, and an answer to an older check is dropped. An answer the
// server made in a scan, or after a failed one, gives no results and makes the rows stale.
export function kitSession({
  show, post = postJson, now = () => performance.now(), check = () => {},
  occupied = trayHoldsOthers, add = addRowsToTray, refusal = trayRefusal, demo = () => Boolean(data.demo),
}) {
  let text = null;
  let name = "";
  let project = "";
  let client = "";
  let turn = 0;
  // Each new source (a file, a Replace pick, a link, a close) counts one: a file read or a link
  // answer that is still out counts only while no newer source came.
  let reads = 0;
  // While a Replace pick or a link is read (`unread`), the text held before it is `kept`, with its
  // name.
  let unread = false;
  let kept = null;
  let askedAt = 0;
  let late = false;
  let last = null;
  // The source check: the ticked rows (by ordinal), its step, the results and a message.
  const picked = new Set();
  let step = "idle";
  let results = null;
  let message = "";
  let checkTurn = 0;
  let checkedAt = 0;
  let previewing = false;
  const fresh = () => Boolean(last && last.state === "rows" && !last.stale);
  // The rows on screen: also stale ones, and the ones kept while they are asked again.
  const shown = () => (last && last.rows) || [];
  const tickable = () => shown().filter(canTick).map((row) => row.ordinal);
  const open = () => fresh() && !demo();
  const can = () => shown().length > 0 && !demo();
  const passedRows = () => (results || []).filter((row) => row.id);
  const mine = () => new Set(passedRows().map((row) => keyFor(kitBody(row, client, project))));
  const ready = () => !previewing && step === "done" && picked.size > 0 && [...picked].every((ordinal) => passedRows().some((row) => row.ordinal === ordinal));
  // The ticked rows that are public references, not skills the file carries.
  const refs = () => shown().filter((row) => picked.has(row.ordinal) && !row.has_files).length;
  const tell = () => {
    const ordinals = [...picked].sort((a, b) => a - b);
    check({ open: open(), can: can(), tickable: tickable(), picked: ordinals, count: ordinals.length, refs: refs(), step, results, message, blocked: occupied(mine()), ready: ready(), previewing });
  };
  const forget = (said = "") => {
    checkTurn += 1;
    step = "idle";
    results = null;
    message = said;
  };
  const say = (view) => {
    last = view;
    // Results belong to the rows they were checked against: any other state drops them.
    if (!fresh()) forget();
    if (view.state === "rows") {
      const missing = tickable();
      for (const ordinal of [...picked]) if (!missing.includes(ordinal)) picked.delete(ordinal);
    }
    show(view);
    tell();
  };
  // What was shown goes at once. The new read's number.
  const startRead = () => {
    if (!unread) kept = { text, name };
    unread = true;
    text = null;
    name = "";
    picked.clear();
    turn += 1;
    return ++reads;
  };
  const endRead = () => {
    unread = false;
    kept = null;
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
    const before = last && last.rows ? { rows: last.rows, ...(last.name ? { name: last.name } : {}) } : {};
    say({ state: "loading", ...before });
    let answer = null;
    try {
      answer = await post("/api/kits/compare", { project, client, text });
    } catch {
      answer = null;
    }
    if (mine !== turn || text === null) return;
    const view = kitState(answer);
    if (view.state === "rows") name = view.name || "";
    say(late && view.state === "rows" ? { ...view, stale: true } : view);
  }
  async function resolve() {
    if (step !== "confirm" || !open() || !picked.size) return;
    if (occupied(new Set())) { // the tray filled while the notice showed
      forget();
      tell();
      return;
    }
    const mine = ++checkTurn;
    checkedAt = now();
    step = "busy";
    message = "";
    tell();
    const rows = [...picked].sort((a, b) => a - b);
    let answer = null;
    try {
      answer = await post("/api/kits/resolve", { project, client, text, rows });
    } catch {
      answer = null;
    }
    if (mine !== checkTurn || text === null) return;
    const old = answer && answer.ok && answer.data ? scanFacts(answer.data) : {};
    if (old.stale) {
      say({ ...last, ...old });
      return;
    }
    if (answer && answer.ok && answer.data && Array.isArray(answer.data.rows)) {
      step = "done";
      results = answer.data.rows;
    } else {
      const said = answer && answer.data && typeof answer.data.detail === "string" ? answer.data.detail : null;
      forget(said || (answer && answer.status === 0 ? notPrepared(0) : CHECK_FAILED));
    }
    tell();
  }
  function file(result) {
    reads += 1;
    endRead();
    picked.clear();
    name = "";
    if (result.error) {
      text = null;
      turn += 1;
      say({ state: "invalid", message: result.error });
      return Promise.resolve();
    }
    text = result.text;
    last = null; // another source: no rows are kept
    return ask();
  }
  return {
    ask,
    file,
    // Replace file…: `reading` is readKitFile's promise for the new file. What was shown goes at
    // once; the read counts only while no newer source or close came. `taken()` hears that it did.
    async pick(reading, taken = () => {}) {
      const mine = startRead();
      say({ state: "loading" });
      const result = await reading;
      if (mine !== reads) return;
      taken();
      await file(result);
    },
    async link(value) {
      if (reading) return;
      const mine = startRead();
      const link = kitLink(typeof value === "string" ? value.trim() : null);
      if (!link) {
        endRead();
        say({ state: "invalid", message: LINK_NOT_GIST });
        return;
      }
      say({ state: "loading" });
      const read = (async () => {
        try {
          return await post(FETCH, { link });
        } catch {
          return null;
        }
      })().finally(() => {
        reading = null;
      });
      reading = read;
      const answer = await read;
      if (mine !== reads) return;
      endRead();
      const got = answer && answer.ok && answer.data && typeof answer.data.text === "string" ? answer.data.text : null;
      if (got === null) {
        const said = answer && answer.data && typeof answer.data.detail === "string" ? answer.data.detail : null;
        say({ state: "invalid", message: said || (answer && answer.status === 0 ? notPrepared(0) : LINK_FAILED) });
        return;
      }
      text = got;
      await ask();
    },
    target(next) {
      const before = [project, client];
      ({ project = project, client = client } = next);
      if (project === before[0] && client === before[1]) return ask();
      if (unread) {
        reads += 1;
        ({ text, name } = kept);
        endRead();
        if (text === null) {
          say({ state: "idle" });
          return Promise.resolve();
        }
      }
      if (text !== null) last = null; // no rows are kept
      return ask();
    },
    read(began) {
      if (!last) return;
      // A check asked before this read began is not current any more, also one still out.
      if (began > checkedAt && step !== "idle" && step !== "confirm") {
        forget();
        tell();
      }
      if (began <= askedAt) return;
      if (last.state === "loading") late = true;
      else if (last.state === "rows" && !last.stale) say({ ...last, stale: true });
    },
    edit() {
      reads += 1;
      endRead();
      text = null;
      name = "";
      turn += 1;
      picked.clear();
      say({ state: "idle" });
    },
    drop() {
      text = null;
      name = "";
      last = null;
      turn += 1;
      reads += 1;
      endRead();
      checkTurn += 1;
      picked.clear();
    },
    get held() {
      return text !== null;
    },
    get name() {
      return name;
    },
    get project() {
      return project;
    },
    get client() {
      return client;
    },
    // A tick or an untick of a missing skill row: the results go.
    toggle(ordinal) {
      if (!can() || !tickable().includes(ordinal)) return;
      if (picked.has(ordinal)) picked.delete(ordinal);
      else picked.add(ordinal);
      forget();
      tell();
    },
    // Every missing skill, or none when all are ticked: one update.
    toggleAll() {
      const missing = tickable();
      if (!can() || !missing.length) return;
      const all = missing.every((ordinal) => picked.has(ordinal));
      picked.clear();
      if (!all) for (const ordinal of missing) picked.add(ordinal);
      forget();
      tell();
    },
    // Check selected sources: the notice first; a tray with other rows in it stops here. With no
    // public reference ticked nothing goes online: the check starts at once.
    confirm() {
      if (!open() || !picked.size || step === "busy") return Promise.resolve();
      forget();
      if (!occupied(new Set())) step = "confirm";
      if (step === "confirm" && !refs()) return resolve();
      tell();
      return Promise.resolve();
    },
    cancel() {
      if (step !== "confirm") return;
      step = "idle";
      tell();
    },
    // The yes after the notice: one request for the ticked rows.
    check: resolve,
    // Preview selected: one skill add per passed row joins the tray, unless it holds other rows.
    // A refusal that names one row puts the server's words on that row and keeps the others; one
    // that names none drops the results with the words. Rows the tray did not take for another
    // cause (a change is being written) keep their results, with no words. True only when the rows
    // joined and their check still stands; the tray keeps them either way.
    async preview() {
      if (!ready() || occupied(mine())) {
        tell();
        return false;
      }
      const at = checkTurn;
      const rows = [...picked].sort((a, b) => a - b).map((ordinal) => passedRows().find((row) => row.ordinal === ordinal));
      const bodies = rows.map((row) => kitBody(row, client, project));
      const before = refusal();
      previewing = true;
      tell();
      let joined = false;
      try {
        joined = await add(bodies, { picked: project });
      } finally {
        previewing = false;
      }
      const notice = refusal();
      if (!joined && at === checkTurn && text !== null && notice && notice !== before) {
        const index = notice.key ? bodies.findIndex((body) => keyFor(body) === notice.key) : -1;
        if (index < 0) forget(notice.reason || "");
        else {
          const { ordinal, name } = rows[index];
          results = results.map((row) => (row.ordinal === ordinal ? { ordinal, name, reason: notice.reason } : row));
        }
      }
      if (text !== null) tell();
      return joined && at === checkTurn && text !== null;
    },
    // The tray changed: say again whether it holds other rows.
    refresh: tell,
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

// The public source of a row at its commit, opened only when pressed.
export const sourceUrl = (row) => `https://github.com/${row.repo}/tree/${row.commit}${row.path === "." ? "" : `/${row.path}`}`;

function fact(label, value, className = null, title = null) {
  const node = el("div", "kit-fact");
  const shown = el("span", className, value);
  if (title) shown.title = title;
  node.append(el("span", "kit-label", label), shown);
  return node;
}

// What a check said of one row, text only: a failed row's reason as the server gives it; for a
// passed one, under Details, its whole name, where it would be added, who reads that folder, the source with its
// link, the files and the SKILL.md text. A skill the Kit file carries has no link: its source is
// the file, and each of its files' text shows whole.
export function resultBlock(result, client) {
  const box = el("div", "kit-result");
  if (!result.id) {
    box.append(el("small", "kit-why", result.reason));
    return box;
  }
  const more = el("details", "kit-more");
  more.append(el("summary", null, "Details"), el("b", "kit-whole", result.name));
  if (result.description) more.append(el("p", "muted", result.description));
  const readers = (result.readers || []).map((id) => CLIENT_NAMES[id] || id);
  more.append(
    fact("Adds to", shortPath(result.target), "mono", result.target),
    fact("Read by", joinWords(readers.length ? readers : [CLIENT_NAMES[client] || client])),
  );
  if (result.has_files) {
    more.append(fact("Source", FROM_FILE));
    if (result.runs) more.append(el("p", "kit-why", RUNS));
    more.append(el("div", "kit-label", "Files"));
    for (const file of result.texts || []) more.append(el("div", "kit-label mono", file.path), el("pre", "diff", file.text));
    box.append(more);
    return box;
  }
  more.append(
    fact("Source", result.repo),
    fact("Commit", result.commit, "mono"),
    fact("Folder", result.path, "mono"),
  );
  const link = el("a", null, OPEN_SOURCE);
  link.href = sourceUrl(result);
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const files = el("ul", "kit-files");
  for (const file of result.files || []) files.append(el("li", "mono", file.script ? `${file.path} · Script` : file.path));
  more.append(link, el("div", "kit-label", "Files"), files, el("pre", "diff", result.content || ""));
  if (result.content_cut) more.append(el("p", "muted", CUT));
  box.append(more);
  return box;
}

// The references of the ticked rows, as the comparison gives them, under Technical details. A
// skill the file carries has none.
export const refsBlock = (rows) => technical(rows.filter((row) => !row.has_files).map((row) => ({ title: row.name, path: row.repo, key: row.commit, summary: row.path })));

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
export function fileInput(onFile) {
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

// The Kits page's client pill, on `client`: `pick(id)` hears a press on another client, and
// `take(id)` says it is in force now. The choice in force has the focus key `focus`; each other one
// has its own. While another project is read a press does nothing, so the mark stays too.
export function clientPill({ client, key, focus, pick }) {
  const here = clientsHere();
  const pill = kindPill(here.map((id) => [id, CLIENT_NAMES[id] || id]), (id) => { if (id !== client) pick(id); }, { start: client, key });
  const take = (id) => {
    client = id;
    pill.node.querySelectorAll("button").forEach((choice, at) => {
      choice.dataset.focus = here[at] === client ? focus : `${focus}:${here[at]}`;
    });
  };
  take(client);
  pill.node.addEventListener("click", (event) => { if (pageWaits()) event.stopPropagation(); }, true);
  pill.node.setAttribute("role", "group");
  pill.node.setAttribute("aria-label", "Client");
  return { node: pill.node, place: pill.place, take };
}

// The entry in the add panel: a quiet "Open a Kit…" that opens the file picker. A picked file opens
// the Kit panel (`open`) in the panel's place, unless a newer pick came, or the Add panel closed or
// was opened again, while it was read. A closed drawer keeps its nodes: the mark tells.
// "Open a Kit link…" opens it with an empty link field; not in the demo.
let entryPicks = 0;
export function kitEntry({ open: openFile = openKit } = {}) {
  const input = fileInput(async (file) => {
    const mine = ++entryPicks;
    const shown = panelState.current;
    const result = await readKitFile(file);
    if (mine === entryPicks && open.isConnected && isPanelOpen() && panelState.current === shown) openFile(result);
  });
  const open = button(OPEN_KIT, () => input.click(), "btn ghost small add-more");
  open.dataset.focus = "kit:open";
  if (data.demo) return [open, input];
  const byLink = button(OPEN_LINK, () => openKitLink(""), "btn ghost small add-more");
  byLink.dataset.focus = "kit:open-link";
  return [open, byLink, input];
}

// The Kit panel with the link field holding `link`; nothing is read until Open.
export const openKitLink = (link) => openKit(null, { link });

// The project menu (the top bar's, with ids from `prefix` and no All projects row) and the client
// pill of a Kit panel. `onProject(id)` and `onClient(id)` hear a change; `place()` seats the pill
// once it is in the panel. Open a Kit… uses it.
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

// A missing skill's tick: a check box after the status, named by the skill.
function tickBox(row, press) {
  const node = el("button", "kit-tick");
  node.type = "button";
  node.setAttribute("role", "checkbox");
  node.setAttribute("aria-checked", "false");
  node.setAttribute("aria-label", row.name);
  node.dataset.focus = `kit:tick:${row.ordinal}`;
  const box = el("span", "chk");
  box.append(icon("check", 12));
  node.append(box);
  node.addEventListener("click", () => press(row.ordinal));
  return node;
}

// The Kit panel for a read file (`result` from readKitFile): the project (the page's when one is
// picked, else none yet) and the client pill over the rows, the source check under them, and
// "Replace file…" last. With `link` (a string), the Kit link's field and Open come first.
export function openKit(result, { link = null } = {}) {
  if (!result && link === null) return;
  const project = startProject();
  const clients = clientsHere();
  const client = clients[0] || "";
  const body = el("div", "body add-body kit-body");
  // The Kit's name under the title, when the file has one.
  const subtitle = el("p", "muted");
  subtitle.hidden = true;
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
  const replaceInput = fileInput((file) => {
    subtitle.textContent = "";
    subtitle.hidden = true;
    if (linkInput) linkInput.value = ""; // the file is the source now, not the link
    return session.pick(readKitFile(file));
  });
  const replace = button(REPLACE, () => replaceInput.click(), "btn ghost small add-more");
  let linkForm = null;
  let linkInput = null;
  if (link !== null) {
    linkForm = el("form", "form kit-link");
    const field = el("label", "field grow");
    const input = el("input");
    input.type = "text";
    input.inputMode = "url";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.value = link;
    input.dataset.focus = "kit:link";
    field.append(el("span", null, LINK_LABEL), input);
    input.addEventListener("input", () => session.edit());
    const go = el("button", "btn primary small", OPEN);
    go.type = "submit";
    linkForm.append(field, go);
    const out = linkReading();
    if (out) {
      go.disabled = true;
      out.then(() => {
        go.disabled = false;
      });
    }
    linkForm.addEventListener("submit", (event) => {
      event.preventDefault();
      if (go.disabled) return;
      subtitle.textContent = "";
      subtitle.hidden = true;
      go.disabled = true;
      session.link(input.value).catch(reportError).finally(() => {
        go.disabled = false;
      });
    });
    linkInput = input;
  }

  // The source check: its words, the references before the ask, a progress bar while it runs,
  // and its buttons.
  const checkBox = el("div", "kit-check");
  const checkNote = el("p", "muted kit-say");
  checkNote.setAttribute("aria-live", "polite");
  const refs = el("div");
  const checking = el("div", "catalog-progress");
  checking.setAttribute("role", "progressbar");
  checking.setAttribute("aria-label", "Checking sources");
  checking.hidden = true;
  const acts = el("div", "kit-acts");
  const checkButton = button(CHECK, () => session.confirm().catch(reportError), "btn small");
  checkButton.dataset.focus = "kit:check";
  const confirm = button(CONFIRM, () => session.check(), "btn primary small");
  confirm.dataset.focus = "kit:confirm";
  const cancel = button(CANCEL, () => session.cancel(), "btn small");
  cancel.dataset.focus = "kit:cancel";
  const previewButton = button(PREVIEW, () => previewSelected(), "btn primary small");
  previewButton.dataset.focus = "kit:preview";
  acts.append(checkButton, confirm, cancel, previewButton);
  checkBox.append(checkNote, refs, checking, acts);

  // Each drawn row by its ordinal: the node, its status, its tick and its result.
  let drawn = new Map();
  const drawRows = (rows) => {
    drawn = new Map();
    const nodes = rows.map((row) => {
      const node = kitRow(row);
      const part = { row, node, status: node.querySelector(".st"), tick: null, shown: null, block: null };
      if (canTick(row) && !data.demo) {
        part.tick = tickBox(row, (ordinal) => session.toggle(ordinal));
        node.append(part.tick);
      }
      drawn.set(row.ordinal, part);
      return node;
    });
    if (nodes[0]) nodes[0].tabIndex = 0;
    list.replaceChildren(...nodes);
  };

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
      drawRows(view.rows);
      list.dataset.look = view.look;
    } else if (view.state !== "loading" && (!view.stale || asking)) {
      list.replaceChildren();
      drawn = new Map();
      delete list.dataset.look;
    }
    asking = view.state === "loading";
    // The Kit's name, as text, while its rows are the ones shown.
    if (view.state !== "loading" && !view.stale) {
      subtitle.textContent = view.state === "rows" ? view.name || "" : "";
      subtitle.hidden = !subtitle.textContent;
    }
    note.textContent = view.stale ? READ_AGAIN : view.message || "";
    note.hidden = !note.textContent;
    note.classList.toggle("error", ["invalid", "failed"].includes(view.state));
    action.textContent = view.stale ? COMPARE_AGAIN : TRY_AGAIN;
    action.hidden = !(view.stale || (view.state === "failed" && view.again !== false));
    if (had && (action.hidden || !action.isConnected) && !list.contains(document.activeElement)) (list.children[0] || replace).focus();
  };

  // The check's state on the rows and under them. A row checked and passed says Checked (or In
  // preview while its add waits in the tray) and has its Details; a failed one, the server's reason.
  let last = null;
  // While the check runs its button is off, and a browser drops focus from it: when it ends,
  // focus that was there, or went to the page, goes on.
  let wasBusy = false;
  const inPreview = (row) => shownInTray(keyFor(kitBody(row, session.client, session.project)));
  const drawCheck = (view) => {
    last = view;
    const active = document.activeElement;
    const lost = wasBusy && view.step !== "busy" && !view.previewing && (!active || active === document.body);
    wasBusy = view.step === "busy" || view.previewing;
    const had = checkBox.contains(active) ? active : lost ? checkBox : null;
    const results = new Map((view.results || []).map((row) => [row.ordinal, row]));
    for (const part of drawn.values()) {
      const found = results.get(part.row.ordinal) || null;
      if (part.tick) {
        const on = view.picked.includes(part.row.ordinal);
        part.tick.classList.toggle("on", on);
        part.tick.setAttribute("aria-checked", String(on));
        part.tick.disabled = !view.open || view.step === "busy";
      }
      if (found !== part.shown) {
        if (part.block) part.block.remove();
        part.block = found ? resultBlock(found, session.client) : null;
        if (part.block) part.node.append(part.block);
        part.shown = found;
      }
      part.status.textContent = found && found.id ? (inPreview(found) ? IN_PREVIEW : CHECKED) : part.row.status;
    }
    const some = view.open && view.picked.length > 0;
    const blocked = some && view.blocked;
    const asks = ["confirm", "busy"].includes(view.step);
    const done = view.step === "done";
    const waiting = done && view.picked.every((ordinal) => results.get(ordinal) && results.get(ordinal).id && inPreview(results.get(ordinal)));
    const online = refCount(view) > 0;
    const words = checkWords({ ...view, blocked });
    checkNote.textContent = some || view.message ? words.join(" ") : "";
    checkNote.hidden = !checkNote.textContent;
    checkNote.classList.toggle("error", !blocked && !asks && !done && Boolean(view.message));
    refs.replaceChildren(...(some && asks && online ? [refsBlock(view.picked.map((ordinal) => drawn.get(ordinal).row))] : []));
    checking.hidden = view.step !== "busy";
    checkButton.hidden = !(some && !blocked && offersCheck(view));
    confirm.hidden = cancel.hidden = !(some && !blocked && asks && online);
    confirm.disabled = cancel.disabled = view.step === "busy";
    previewButton.hidden = !(some && done && !waiting && !blocked);
    previewButton.disabled = !view.ready || blocked;
    checkBox.hidden = checkNote.hidden && checkButton.hidden && confirm.hidden && previewButton.hidden;
    // Focus on a part that went goes to the next step's button, else to the list.
    if (had && (had === checkBox || had.hidden || !had.isConnected)) {
      const next = [confirm, previewButton, checkButton].find((node) => !node.hidden);
      (next || list.querySelector('[tabindex="0"]') || replace).focus({ preventScroll: true });
    }
  };

  // Preview selected: the adds join the tray; focus goes to its Apply.
  const previewSelected = async () => {
    const joined = await session.preview();
    const apply = document.querySelector('#dock [data-focus="tray:apply"]');
    if (joined && apply && body.isConnected) apply.focus({ preventScroll: true });
  };

  const session = kitSession({ show, check: drawCheck });
  const stopTray = onTray(() => {
    if (last) session.refresh();
  });

  const target = kitTarget({
    prefix: "kit", project, client, clients,
    onProject: (id) => session.target({ project: id }).catch(reportError),
    onClient: (id) => session.target({ client: id }).catch(reportError),
  });
  checkBox.hidden = true;
  body.append(...[linkForm, target.node, note, action, wait, list, checkBox, replace, replaceInput].filter(Boolean));

  const head = header("Library", KIT_TITLE, null);
  head.append(subtitle);
  panelState.current = { type: "kit" };
  openPanel([head, body]);
  target.place();
  const stopReading = onRead((began) => session.read(began));
  whenGone(head, () => {
    session.drop();
    if (linkInput) linkInput.value = ""; // a closed drawer keeps its nodes: the link goes
    stopReading();
    stopTray();
  });
  session.target({ project, client }).catch(reportError);
  if (linkInput) {
    linkInput.focus({ preventScroll: true });
    return Promise.resolve();
  }
  return session.file(result);
}
