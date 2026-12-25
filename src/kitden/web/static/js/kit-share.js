// A Kit's file, for the Kits page (kits-page.js, kits-builder.js, kits-details.js).
// /api/kits/export builds the document for the picked items of one project and one client, and says
// what is left out and why. With Include files on, the person's own skills go in as text files, and
// the page shows each file's exact text before the download. The page downloads the server's exact
// text, in the browser: the file is not sent anywhere, and the server writes no file. The request
// holds ids, the switch, the Kit's name and, for items kept as they were shared, the text they were
// shared in. Any change of the items, project, client or switch, or a read of the setup after the ask,
// drops the document. Nothing about it is stored or put in the address.
import { notPrepared, postJson } from "./api.js";
import { openDiscovery } from "./discovery.js";
import { button, el } from "./dom.js";
import { KIT_LINK } from "./kits.js";

export const DOWNLOAD = "Download";
export const CHOOSE_COPY = "Choose a public copy…";
export const PICK_TITLE = "Choose a public copy";
export const GITHUB = "Kitden will contact GitHub to download the public copy.";
export const GITHUB_MANY = "Kitden will contact GitHub to download the public copies.";
// The notice for `count` copies to download: one yes covers them all.
export const githubNotice = (count) => (count > 1 ? GITHUB_MANY : GITHUB);
export const FROM_GITHUB = "Download from GitHub";
// A reference in the file, when the server has no words of its own for it.
export const PUBLIC_SOURCE = "Public source";
export const LEFT_OUT = "Left out";
// What Details add for an item whose source is unknown; the second for a skill, Include files off.
export const NOT_MATCHED = "Kitden hasn't matched this item to a public source.";
export const FILES_CAN = "Include files can add eligible skills as text.";
export const NO_ITEMS = "No plugins or skills here.";
export const NOT_LISTED = "Could not read the items.";
export const NOT_MADE = "Could not make the Kit.";
export const KIT_FILE = "kitden-kit.json";
export const NAME_LABEL = "Name";
export const INCLUDE_FILES = "Include files";
// The same switch while the Kit holds shared files: it does not change those.
export const INCLUDE_NEW = "Include files for new picks";
export const FILES_IN = "Files included";
export const FILE_NAME = "File name";
export const fileCount = (n) => (n === 1 ? "1 file" : `${n} files`);
export const sizeWords = (b) => (b < 1024 ? `${b} B` : `${(b / 1024).toFixed(1)} KB`);

// The Kit name rule (kit_files.py name_problem): "control", "length" or "secret", or null when the
// name can be used. The server judges again; the secret check is a guess there too.
const HIDDEN = /[\u061C\u200E\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/u;
const NOT_IN_NAME = /[\p{Cc}\p{Zl}\p{Zp}\p{Cs}\p{Co}\p{Cn}]/u;
export function nameProblem(text) {
  if (NOT_IN_NAME.test(text) || HIDDEN.test(text)) return "control";
  const name = text.trim().normalize("NFC");
  const length = [...name].length;
  if (length < 1 || length > 60 || !/[\p{L}\p{Nd}]/u.test(name)) return "length";
  return likelySecret(name) ? "secret" : null;
}
// The Kit's name as each request, its file and the file's name take it, the same as the server's
// clean_name: trimmed and composed, or "" when it is empty or the rule refuses it.
export const usableName = (name) => (nameProblem(name) ? "" : name.trim().normalize("NFC"));
// What a Kit with no name is called on the page. Never its name, never sent.
export const NO_NAME = "Kitden Kit";
export const NAME_REFUSED = "This name cannot be used.";
export const NAME_SECRET = "This name may hold a secret.";
// Why `text` names no Kit, in words; "" when it can, or when it is empty (a Kit may have no name).
export function nameWords(text) {
  const problem = text.trim() ? nameProblem(text) : null;
  if (!problem) return "";
  return problem === "secret" ? NAME_SECRET : NAME_REFUSED;
}

// redact.py likely_secret for one line: a token shape that starts a word, a URL's user:password,
// a private key block, or a secret-named field whose own value holds a secret word. A value runs
// to a genuine next field after it (NEXT), else to the end; a quoted value first to its closing
// quote. The patterns are the server's; tests/fixtures/kits/name-rule.json checks both agree.
const SECRET_SHAPES = [
  /(?<![A-Za-z0-9_-])(sk-|sk_|ghp_|gho_|ghu_|ghs_|github_pat_|xox[baprs]-|glpat-|AKIA)[A-Za-z0-9_-]{16,}/u,
  /(?<![A-Za-z0-9_-])eyJ[\p{L}\p{N}_-]+\.[\p{L}\p{N}_-]+\.[\p{L}\p{N}_-]+/u,
  /(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}/u,
  /[A-Za-z][A-Za-z0-9+.-]{0,31}:\/\/[^\s/@:]+:[^\s/@]+@/u,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/u,
];
const FIELD = /(?<![A-Za-z0-9_-])([A-Za-z0-9_-]+)["']?[ \t]*[:=]/gu;
const NEXT = /(?:^|(?<=[,{[\s]))["'][A-Za-z0-9_-]+["'][ \t]*:|(?<=[,{[])[ \t]*[A-Za-z0-9_-]+[ \t]*:(?=[\s"']|$)|(?:^|(?<=[\s,;]))[A-Za-z0-9_-]+=(?=[^\s="'])/gu;
const FIELD_WORD = /password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|authorization/iu;
// A word of a value: never across a space, quote, `,`, `;`, `:` or `=`.
const WORD = /[^\s"'`,;:=]+/gu;
const REFERENCE_START = ["$", "<", "{", "process.env", "os.environ", "env."];
// Python's isdigit: a decimal digit, or a digit such as "²" or "①".
const DIGIT = /[\p{Nd}\u{B2}-\u{B3}\u{B9}\u{1369}-\u{1371}\u{19DA}\u{2070}\u{2074}-\u{2079}\u{2080}-\u{2089}\u{2460}-\u{2468}\u{2474}-\u{247C}\u{2488}-\u{2490}\u{24EA}\u{24F5}-\u{24FD}\u{24FF}\u{2776}-\u{277E}\u{2780}-\u{2788}\u{278A}-\u{2792}\u{10A40}-\u{10A43}\u{10E60}-\u{10E68}\u{11052}-\u{1105A}\u{1F100}-\u{1F10A}]/u;
const secretWord = (word) => [...word].length >= 8 && /\p{L}/u.test(word) && DIGIT.test(word) && !REFERENCE_START.some((start) => word.startsWith(start));
export function likelySecret(text) {
  if (SECRET_SHAPES.some((shape) => shape.test(text))) return true;
  const cuts = [...text.matchAll(NEXT)].map((m) => m.index);
  const secretWords = [...text.matchAll(WORD)].filter((m) => secretWord(m[0])).map((m) => m.index);
  for (const m of text.matchAll(FIELD)) {
    if (!FIELD_WORD.test(m[1])) continue;
    const start = m.index + m[0].length;
    let after = start;
    while (after < text.length && " \t".includes(text[after])) after += 1;
    if (after < text.length && `"'`.includes(text[after])) {
      const close = text.indexOf(text[after], after + 1);
      after = close < 0 ? text.length : close;
    }
    const end = cuts.find((cut) => cut > after) ?? text.length;
    if (secretWords.some((at) => at >= start && at < end)) return true;
  }
  return false;
}

// The download's name: kitden-kit-<the name in lower-case letters (with their marks) and digits, 40 at most>.json.
export function kitFileName(name) {
  const slug = [...(name || "").normalize("NFC").toLowerCase().replace(/[^\p{L}\p{M}\p{Nd}]+/gu, "-").replace(/^-+|-+$/g, "")].slice(0, 40).join("").replace(/-+$/, "");
  return slug ? `kitden-kit-${slug}.json` : KIT_FILE;
}

// The name a Kit starts with: the kind of work, or none. Never the project's folder: its name can
// be private, and a Kit's name goes where the Kit goes.
export const nameSeed = (task) => usableName(task);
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

// A kept row's item: its base and its row there. So an id from an earlier base finds nothing.
const keptItem = (base, row) => `kept:${base}:${row}`;
let bases = 0; // the bases taken on this page, across Kits

// The state an answer of the export route gives: the document with what is shared and left out;
// none can be shared (422, with the left-out rows); or a failure in the server's words, which may be
// tried again, except for a place the route cannot use (409). A 404 is `lost`: like a 409, the project
// or client may be gone. Each kept row has its `item` in the base numbered `base`.
export function shareState(answer, base = 0) {
  const got = answer && answer.data;
  const kept = ((got && got.kept) || []).map((row) => ({ ...row, item: keptItem(base, row.row) }));
  const said = got && typeof got.detail === "string" ? got.detail : null;
  if (answer && answer.ok && got && typeof got.kit === "string") {
    return { state: "doc", kit: got.kit, shared: got.shared || [], excluded: got.excluded || [], packed: got.packed || [], kept, package: got.package === true };
  }
  if (!answer || answer.status === 0) return { state: "failed", message: notPrepared(0) };
  if (answer.status === 422 && got && Array.isArray(got.excluded)) return { state: "none", message: said || NOT_MADE, excluded: got.excluded, kept };
  if (answer.status === 409) return { state: "failed", message: said || NOT_MADE, again: false };
  if (answer.status === 404) return { state: "failed", message: said || NOT_MADE, lost: true };
  return { state: "failed", message: said || NOT_MADE };
}

// One Kit's items and its document. The items are the picks (inventory ids of the project and the
// client), with the catalog results chosen for some of them, and the kept rows of its base: the text
// last read from GitHub or put there. A kept row goes in every file as it was shared; a pick follows
// the disk. `show(view)` hears each state, `rows()` that the places of the items may have changed;
// `post` is postJson.
//
// `hold` sets the place, and `addMany`, `remove` and `clear` change the items: each is one update,
// never a request. A change of the items or a newer ask drops the document, and an answer to an older
// ask is dropped. `read()`: a read of the setup begins now. The document is stale, and so is one
// still being asked when it comes: it cannot be downloaded then. It goes by the order of the calls, as
// in kits.js. The server makes one stale too, when it made the answer while a scan ran or after one
// that failed (`scanFailed`). `name` goes in every request, as usableName gives it; `files` (Include
// files, off on each new Kit) only while it is on. A switch drops the document, and so does a rename
// when the file can hold the name.
//
// A pick that was shared has a stored row, `{ row, files, data }`: its row in the base, whether it went
// as files, and that row's content. It goes back to that row, as a kept item, when a current answer
// leaves it out or has it in the other form, and when Include files goes off. The file is then asked
// for again, and one without it is never offered. Only the person makes a pick of it again.
export function shareSession({ show, rows = () => {}, post = postJson }) {
  let project = "";
  let client = "";
  const picked = new Map(); // id -> { serial, name, stored: a stored row or null }, in the order added
  const chosen = new Map();
  let base = null; // { n, text, rows: how many }
  let kept = new Map(); // item -> { row, kind, name, fields?, files?, blocked?, why?, in }
  const refused = new Map(); // item -> why a write refused it
  let serials = 0;
  let frozen = false;
  let nameFrozen = false;
  let turn = 0;
  let late = false;
  let last = null;
  let files = false;
  let name = "";
  let edited = false;
  const say = (view) => {
    last = view;
    show(view);
  };
  // Those that were shared first, by row, then the others: room in the file goes in this order.
  const picks = () => {
    const all = [...picked];
    const shared = all.filter(([, { stored }]) => stored).sort(([, a], [, b]) => a.stored.row - b.stored.row);
    return [...shared, ...all.filter(([, { stored }]) => !stored)].map(([id]) => id);
  };
  const keptIn = () => [...kept].filter(([, row]) => row.in).sort(([, a], [, b]) => a.row - b.row);
  const items = () => [...keptIn().map(([item]) => item), ...picks()];
  const current = () => (last && last.state === "doc" && !last.stale ? last.kit : null);
  const named = () => (nameWords(name) ? null : usableName(name));
  const isIn = (item) => picked.has(item) || Boolean(kept.get(item)?.in);
  const unpick = (id) => {
    picked.delete(id);
    chosen.delete(id);
    refused.delete(id);
  };
  // The person changed the items. A pick may stand where a kept item had its place, or leave it.
  const changed = () => {
    turn += 1;
    say({ state: "pick", picked: picks() });
    if (kept.size) rows();
  };
  const empty = () => {
    turn += 1;
    last = null;
    picked.clear();
    chosen.clear();
    refused.clear();
    base = null;
    kept = new Map();
  };
  // `text` is on GitHub now.
  const rebase = (text, count) => {
    base = { n: ++bases, text, rows: count };
    refused.clear();
    turn += 1;
    last = null;
  };
  // The shared picks `back` ([id, why]) are kept items from now on.
  const goBack = (back) => {
    for (const [id, why] of back) {
      const { row, data } = picked.get(id).stored;
      unpick(id);
      kept.set(keptItem(base.n, row), { ...data, ...(why ? { why } : {}), in: true });
    }
    if (back.length) rows();
  };
  // The shared picks that a current answer leaves out, or has in the other form than they went in.
  const lost = (view) => {
    const of = (list, test) => (list || []).filter(({ item }) => picked.get(item)?.stored && test(picked.get(item).stored));
    return [
      ...of(view.excluded, () => true).map(({ item, reason }) => [item, reason]),
      ...[...of(view.packed, (stored) => !stored.files), ...of(view.shared, (stored) => stored.files)].map(({ item }) => [item, null]),
    ];
  };
  async function ask(download) {
    const mine = ++turn;
    if (!project || !items().length) return;
    late = false;
    say({ state: "loading" });
    const body = { project, client, items: picks(), name: usableName(name) };
    const keep = keptIn().map(([, { row }]) => row);
    if (keep.length) Object.assign(body, { base: base.text, keep });
    if (chosen.size) body.chosen = Object.fromEntries(chosen);
    if (download) body.download = true;
    if (files) body.with_files = true;
    let answer = null;
    try {
      answer = await post(EXPORT, body);
    } catch {
      answer = null;
    }
    if (mine !== turn) return;
    const view = shareState(answer, base ? base.n : 0);
    if (view.state === "failed") return say(view);
    const { rescanning, scan_failed: scanFailed } = answer.data;
    let stale = Boolean(late || rescanning || scanFailed);
    const back = stale ? [] : lost(view);
    if (back.length && !frozen) {
      goBack(back);
      // Never a download: that needs a press.
      return ask(false);
    }
    // While frozen nothing goes back; the file without it is not offered all the same.
    if (back.length) stale = true;
    say({ ...view, ...(stale ? { stale: true } : {}), ...(scanFailed ? { scanFailed: true } : {}) });
  }
  // The catalog result chosen for a pick that was not shared yet: a shared one keeps its form. True
  // when it was taken: the document goes, and the page asks again once its wait ends.
  const take = (id, result) => {
    if (frozen || !picked.has(id) || picked.get(id).stored) return false;
    chosen.set(id, result);
    turn += 1;
    last = null;
    return true;
  };
  return {
    // A place for the Kit: every item goes, and nothing is read.
    hold(next) {
      empty();
      ({ project, client } = next);
    },
    // Add the items (`{ id, kind, name }`) not in yet, in order, all or none: none when the Kit would
    // pass KIT_ITEMS. A kept item that was taken out goes back in. True when some were added.
    addMany(list) {
      const known = ({ id }) => !id.startsWith("kept:") || kept.has(id);
      const fresh = new Map(list.filter((item) => known(item) && !isIn(item.id)).map((item) => [item.id, item.name]));
      if (frozen || !fresh.size || items().length + fresh.size > KIT_ITEMS) return false;
      for (const [id, called] of fresh) {
        if (kept.has(id)) kept.set(id, { ...kept.get(id), in: true });
        else picked.set(id, { serial: ++serials, name: called, stored: null });
      }
      changed();
      return true;
    },
    // Take an item out. A kept one can be put back until the next base. True when it was in.
    remove(item) {
      if (frozen || !isIn(item)) return false;
      if (picked.has(item)) unpick(item);
      else {
        kept.set(item, { ...kept.get(item), in: false });
        refused.delete(item);
      }
      changed();
      return true;
    },
    // Take every pick out. Kept items stay.
    clear() {
      if (frozen || !picked.size) return false;
      for (const id of [...picked.keys()]) unpick(id);
      changed();
      return true;
    },
    // The picks alone, as they are sent.
    get picked() {
      return picks();
    },
    // All that is in: kept items by row, then the picks.
    get items() {
      return items();
    },
    // The rows of the base that are kept, or that were and are out now (`in` false).
    get kept() {
      return new Map(kept);
    },
    // The name of an item that is in or was kept; "" for another.
    nameOf: (item) => (kept.get(item) || picked.get(item))?.name || "",
    // Every row of the base is in as a kept item, and nothing else is.
    get asShared() {
      return Boolean(base) && !picked.size && keptIn().length === base.rows;
    },
    // A kept item or a shared pick has files.
    get sharesFiles() {
      return keptIn().some(([, row]) => row.files) || [...picked.values()].some(({ stored }) => stored && stored.files);
    },
    // Why an item that is in may not be sent: its row's own reason, or what the write said (`block`).
    get blocked() {
      const why = (item) => refused.get(item) || kept.get(item)?.blocked;
      return new Map(items().filter(why).map((item) => [item, why(item)]));
    },
    block(item, reason) {
      if (isIn(item)) refused.set(item, reason);
    },
    // While on, the items, the switch and the file stay as they are; the name can change, but not
    // with `nameToo`.
    freeze(on, nameToo = false) {
      frozen = Boolean(on);
      nameFrozen = frozen && nameToo;
    },
    // A text read from GitHub, with its rows: a new base, every row kept, and nothing else.
    adopt({ text, rows: found, name: saved }) {
      rebase(text, found.length);
      picked.clear();
      chosen.clear();
      kept = new Map(found.map((row) => [keptItem(base.n, row.row), { ...row, in: true }]));
      files = false;
      name = saved;
      edited = true;
      rows();
    },
    // What a press sends: the document shown, its name (as `named`), and each item in it with its row
    // there. `serial` tells a pick from the same one added again; null for a kept item. Null with no
    // document.
    attempt() {
      if (current() === null) return null;
      const at = new Map(last.kept.map((row) => [row.item, { row: row.at, serial: null }]));
      for (const { item, at: row } of [...last.shared, ...last.packed]) at.set(item, { row, serial: picked.get(item).serial });
      return { text: last.kit, name: named(), at };
    },
    // The attempt's text is on GitHub, with the rows `found`: the new base. What was kept in it is kept
    // at its new row, and a pick still the same one has its stored row there. The session must be frozen
    // since the attempt: a shared pick that went back meanwhile would be lost here. False, and nothing
    // changed, when `found` lacks a row of the attempt.
    settle({ text, at }, found) {
      const byRow = new Map(found.map((row) => [row.row, row]));
      if ([...at.values()].some(({ row }) => !byRow.has(row))) return false;
      const still = [];
      const stored = new Map();
      for (const [item, { row, serial }] of at) {
        const data = byRow.get(row);
        if (serial === null) still.push(data);
        else if (picked.get(item)?.serial === serial) stored.set(item, { row, files: Boolean(data.files), data });
      }
      rebase(text, found.length);
      kept = new Map(still.map((data) => [keptItem(base.n, data.row), { ...data, in: true }]));
      for (const [id, one] of picked) one.stored = stored.get(id) || null;
      rows();
      return true;
    },
    ask: () => !frozen && ask(false),
    // The yes after the page said Kitden will contact GitHub.
    fetch: () => !frozen && ask(true),
    take,
    read() {
      // Why a pick went back was true of the setup before.
      kept = new Map([...kept].map(([item, { why, ...row }]) => [item, row]));
      if (!last) return;
      if (last.state === "loading") late = true;
      else if (["doc", "none"].includes(last.state) && !last.stale) say({ ...last, stale: true });
    },
    drop() {
      empty();
      project = "";
    },
    get files() {
      return files;
    },
    // Include files on or off: the document goes; the page asks again. Off, the picks shared as files
    // go back first.
    setFiles(on) {
      if (frozen) return false;
      files = Boolean(on);
      turn += 1;
      last = null;
      if (!files) goBack([...picked].filter(([, { stored }]) => stored && stored.files).map(([id]) => [id, null]));
      return true;
    },
    // A new Kit starts with the switch off, and asks nothing.
    resetFiles() {
      files = false;
    },
    get name() {
      return name;
    },
    // False for a name the rule refuses: the Kit is not shared then. An empty one is fine.
    get nameOk() {
      return !nameWords(name);
    },
    // The name a link is made with: "" for none, null for one that the rule refuses, which has no link.
    get named() {
      return named();
    },
    // The person's name. True when the document goes and the page asks again: it holds files, so the
    // name too, or it is being made, or there is none and the name may be why. One of references
    // only stays, and so does any when the name to send is the same.
    setName(text) {
      if (nameFrozen) return false;
      const same = usableName(text) === usableName(name);
      name = text;
      edited = true;
      if (same || !last || !(last.package || ["loading", "failed", "none"].includes(last.state))) return false;
      turn += 1;
      last = null;
      return true;
    },
    // The starting name, until the person edits it.
    seedName(text) {
      if (!edited) name = text;
    },
    // The document as the server made it, while it is the one shown and not stale.
    get kit() {
      return current();
    },
  };
}

// The file as the browser saves it: the server's text, byte for byte, as UTF-8.
export const kitBlob = (text) => new Blob([text], { type: "application/json" });

// Save `text` in the browser, named from the Kit's `name`.
export function saveKit(text, name = "") {
  const url = URL.createObjectURL(kitBlob(text));
  const link = el("a");
  link.href = url;
  link.download = kitFileName(name);
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Share link: the person's own gh puts the document shown into a secret gist named for the Kit
// (kit_link.py), and the page copies its address, which shows the gist's newest version. The server
// answers with the saved Kit and its rows, or with fixed words and help, never gh's.
export const SHARE_LINK = "Share link";
export const LINK_FACT = "Sends the Kit name and contents to GitHub. Anyone with the link can read them.";
export const LINK_COPIED = "Link copied";
export const NOT_COPIED = "Could not copy";
export const COPY_AGAIN = "Copy again";
export const OPEN_GITHUB = "Open on GitHub";
export const LINK_STALE = "A link was made for an earlier version of this Kit.";
// The server's words for an outcome that does not prove nothing was saved (kit_link GH_UNSURE).
const LINK_UNSURE = "Could not tell whether the link was made. Check your GitHub gists before sharing again.";
const LINK = "/api/kits/link";
// A gist's address, pinned to a revision or not (kits.js KIT_LINK). Anything else is not used.
export const gistLink = (value) => (typeof value === "string" && KIT_LINK.test(value) ? value : null);

// The state an answer of the link route gives: the link and the saved Kit, or the server's words with
// its fixed help. A refusal with a link: a gist was made, but not as it should be; it is only to be
// opened. An answer that is lost or says nothing may follow a gist that was made: LINK_UNSURE.
export function linkState(answer) {
  const got = (answer && answer.data) || {};
  const link = gistLink(got.link);
  if (link && answer.ok) return { state: "made", link, saved: got };
  const message = answer && !answer.ok && typeof got.detail === "string" ? got.detail : LINK_UNSURE;
  return { state: "failed", message, help: typeof got.help === "string" ? got.help : null, ...(link ? { link } : {}) };
}

// One Share link press at a time, for the document shown: `kit()` is it (null when none), `name()`
// the Kit's name (shareSession `named`; null: no press), `post` is postJson, `copy(text)` writes the
// clipboard. `show(view)` hears "asking", "made" (`saved`, with Link copied or Could not copy, once the copy has
// ended), "failed", "stale" and "idle". `reset()` runs for each new view of the Kit and each other
// name: an answer or a copy for an earlier one then copies and shows nothing but LINK_STALE, which
// stays until the next press or `drop()`: that gist is in the person's account. For the same reason
// a failure with a link, and LINK_UNSURE, stay until a new link is made or `drop()`; another failure
// shows over them until the next reset. One with a link wins: its gist may be public.
// `drop()` runs when the Kits page is left or the Kit goes: an answer or a copy still out then
// copies and says nothing.
// One press at a time on the page, across Kits: `linkSharing()` is the one still out (null when
// none), and a press while it is out does nothing.
let sharing = null;
export const linkSharing = () => sharing;
export function linkSession({ show, kit, name, post = postJson, copy = (text) => navigator.clipboard.writeText(text) }) {
  let turn = 0;
  let dropped = 0;
  let asking = false;
  let kept = null; // the view that a reset does not take away
  let shown = null;
  let link = null;
  let saved = null;
  const say = (view) => {
    shown = view;
    show(view);
  };
  const copied = async (mine) => {
    let ok = false;
    try {
      await copy(link);
      ok = true;
    } catch {
      ok = false;
    }
    if (mine === turn && mine > dropped) say({ state: "made", link, saved, message: ok ? LINK_COPIED : NOT_COPIED });
  };
  return {
    async press() {
      const text = kit();
      const called = name();
      if (sharing || text === null || called === null) return;
      const mine = ++turn;
      asking = true;
      if (kept && kept.state === "stale") kept = null;
      link = null;
      const sent = (async () => {
        try {
          return await post(LINK, { text, name: called });
        } catch {
          return null;
        }
      })().finally(() => {
        sharing = null;
      });
      sharing = sent;
      say({ state: "asking" });
      const answer = await sent;
      asking = false;
      if (mine <= dropped) return;
      const view = linkState(answer);
      if (view.state !== "made") {
        // True of that press, whatever the Kit is now.
        if (view.link || (view.message === LINK_UNSURE && !(kept && kept.link))) kept = view;
        return say(view);
      }
      if (mine !== turn || kit() !== text || name() !== called) {
        // The link is not for the document shown now.
        kept = { state: "stale", message: LINK_STALE };
        return say(kept);
      }
      kept = null;
      ({ link, saved } = view);
      return copied(mine);
    },
    again() {
      return link && !asking ? copied(turn) : Promise.resolve();
    },
    reset() {
      turn += 1;
      link = null;
      if (!asking && !(kept && shown === kept)) say(kept || { state: "idle" });
    },
    drop() {
      turn += 1;
      dropped = turn;
      kept = null;
      link = null;
      say({ state: "idle" });
    },
    get asking() {
      return asking;
    },
  };
}

// The fields the file holds for one item, under Technical details: repository, commit and folder,
// or the registry name.
export const fieldRow = (item) => ({ title: item.name || item.registry || "", path: item.repo || null, key: item.commit || null, summary: item.path || null });

// These for each item of the file. The server's text read for showing only; the download is the text itself.
export function kitFields(text) {
  let items = [];
  try {
    const doc = JSON.parse(text);
    // A Kit with files holds its references in `kit`, or none.
    items = doc && "format" in doc ? (doc.kit || {}).items : doc.items;
  } catch {
    return [];
  }
  return (Array.isArray(items) ? items : []).map(fieldRow);
}

// Whether Tab is down now: the focus that moves is moved by the person, not by the page.
let tabDown = false;
const seeTab = (event) => { tabDown = event.type === "keydown" && event.key === "Tab"; };

// A part of `body` reached by Tab comes out from under the top bar and the foot, which its rows'
// scroll margin keeps clear (style.css). Firefox scrolls a focused part only once it leaves the
// scroller, not when a bar covers it. The Kits page is drawn again after each read and gives the
// focus back: only Tab scrolls.
export function clearFoot(body) {
  // The same listener again is not added twice.
  globalThis.window?.addEventListener?.("keydown", seeTab, true);
  globalThis.window?.addEventListener?.("keyup", seeTab, true);
  globalThis.window?.addEventListener?.("blur", seeTab);
  body.addEventListener("focusin", (event) => {
    if (tabDown && event.target.matches(":focus-visible")) event.target.scrollIntoView({ block: "nearest" });
  });
}

export function progress(label) {
  const node = el("div", "catalog-progress");
  node.setAttribute("role", "progressbar");
  node.setAttribute("aria-label", label);
  node.hidden = true;
  return node;
}

// The files a skill goes with: each one's name, size and exact text.
export function filesBlock(files) {
  const box = el("div", "kit-texts");
  for (const file of files) box.append(el("div", "kit-label mono", `${file.path} · ${sizeWords(file.size)}`), el("pre", "diff", file.text));
  return box;
}

// What Share link said (`show(view)`, a linkSession view): the line, Copy again and Open on GitHub,
// and the address, or the command that helps, behind Details. A failure with a link has no Copy
// again. The link is put in only once it has a gist address's shape.
export function linkPart(linker) {
  const note = el("p", "muted kit-say");
  note.setAttribute("aria-live", "polite");
  const copyAgain = button(COPY_AGAIN, () => linker.again(), "btn small");
  const open = el("a", "btn small", OPEN_GITHUB);
  open.target = "_blank";
  open.rel = "noopener noreferrer";
  const acts = el("div", "kit-acts");
  acts.append(copyAgain, open);
  const where = el("div", "mono");
  const more = el("details", "kit-more");
  more.append(el("summary", null, "Details"), where);
  const node = el("div", "kit-check");
  node.append(note, acts, more);
  const show = (view) => {
    const link = gistLink(view.link);
    note.textContent = view.message || "";
    note.classList.toggle("error", ["failed", "stale"].includes(view.state));
    note.hidden = !note.textContent;
    acts.hidden = !link;
    copyAgain.hidden = view.state !== "made";
    if (link) open.href = link;
    else open.removeAttribute("href");
    where.textContent = link || view.help || "";
    more.hidden = !where.textContent;
    more.open = false;
    node.hidden = note.hidden && acts.hidden && more.hidden;
  };
  return { node, show };
}

// Choose a public copy…: the catalog search for `item` ({ id, kind, name }) in the panel's place,
// beside the page as Details are.
// `back(took)` draws the caller's own panel again: with `took`, a result was chosen for an item
// still picked, and `session.choose` follows.
export function pickCopy({ item, session, back }) {
  const use = (row) => {
    const took = session.picked.includes(item.id);
    const shown = back(took);
    return took ? session.choose(item.id, row.id) : shown;
  };
  const pick = { label: `Use for ${item.name}`, use, back: () => back(false) };
  return openDiscovery(item.kind, { pick, title: PICK_TITLE, query: item.name, float: true });
}
