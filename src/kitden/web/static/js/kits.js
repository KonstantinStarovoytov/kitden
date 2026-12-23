// What the Kits page (kits-page.js, kits-opened.js) opens a Kit file or a Kit link with: the file's
// text goes to /api/kits/compare as it is, for one project and one client, read-only, and each row
// comes back with the server's name, kind, status and reason, in file order; its `key` only tells
// the states apart. Missing skill rows can be picked; one request checks them (/api/kits/resolve): a
// public reference on GitHub, after a notice; a skill the file carries at once, offline. A preview
// adds the checked ones to the tray as ordinary skill adds. Nothing about the Kit is stored or put
// in the address: its text lives in the session (kitSession) and goes when the Kit is left. The
// file's name is never read. The one file a gist link names is read by the server (/api/kits/fetch)
// on Open, and its text is then held as a chosen file's.
import { kindPill } from "./add-panel.js";
import { notPrepared, postJson } from "./api.js";
import { el, joinWords, pageWaits, reportError, shortPath } from "./dom.js";
import { technical } from "./panel.js";
import { CLIENT_NAMES, shownClients } from "./parts.js";
import { data, state } from "./store.js";
import { addRowsToTray, keyFor, tray, writing } from "./tray.js";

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
// one link at a time, so the page sends no second one meanwhile, also from a Kit opened anew.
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

// Picking missing skills and checking their sources. The two labels are the plan's.
export const CHECK = "Check selected sources";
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
  // While the tray is being written there is nothing to apply or cancel.
  if (view.blocked) return writing() ? [] : [OCCUPIED];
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
    const view = { state: "rows", rows: answer.data.rows, ...scanFacts(answer.data) };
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
// One read at a time on the page, across opened Kits: a `link()` while one is out does nothing.
// `ask()` for the same source, project and client keeps the last rows on screen: the "loading"
// view carries them, and they can be ticked meanwhile, as stale ones can.
// The source check of the ticked rows: `check(view)` hears its state, { open (a check or a preview
// may go), can (rows can be ticked), tickable, picked (ordinals), count, step ("idle", "confirm",
// "busy" or "done"), results (the resolve rows), message, blocked (the tray holds other rows),
// ready (every tick passed), previewing (a preview is out) }. `occupied(keys)` says the tray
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
    // once; the read counts only while no newer source or close came. `taken()` hears that its text is
    // the source now, not that it could not be read.
    async pick(reading, taken = () => {}) {
      const mine = startRead();
      say({ state: "loading" });
      const result = await reading;
      if (mine !== reads) return;
      if (!result.error) taken();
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
    // One skill add per passed row joins the tray, unless it holds other rows.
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

// The project a Kit starts on: the page's, when one is picked and known; else none yet.
export const startProject = () => (state.project && (data.projects || []).some((p) => p.id === state.project) ? state.project : "");
