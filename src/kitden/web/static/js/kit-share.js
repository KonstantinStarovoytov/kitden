// Share setup… (the Library's head): a Kit file of items from one project and one client. The
// sender ticks items (none at first) and asks; /api/kits/export builds the document and says what
// is left out and why. With Include files on, the person's own skills go in as text files, and the
// page shows each file's exact text before the download. The page downloads the server's exact
// text, in the browser: the file is not sent anywhere, and the server writes no file. The request
// holds ids, the switch and the Kit's name only. Any change of the items, project, client or
// switch, or a read of the setup after the ask, drops the document. Nothing about it is stored or
// put in the address; closing drops it.
import { getJson, notPrepared, postJson, query } from "./api.js";
import { openDiscovery } from "./discovery.js";
import { button, el, icon, reportError } from "./dom.js";
import { switchNode, technical } from "./details.js";
import { CHOOSE_PROJECT, clientsHere, KIND_ICONS, KIND_WORDS, KIT_LINK, kitTarget, READ_AGAIN, startProject, TRY_AGAIN } from "./kits.js";
import { header, openPanel, panelState, projectLabel, stepTo, whenGone } from "./panel.js";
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
export const NAME_LABEL = "Name";
export const INCLUDE_FILES = "Include files";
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
function likelySecret(text) {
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

// The name a review starts with: the task's label, else a known project's folder name, else none.
// One the rule refuses starts empty.
export function nameSeed(task, project) {
  const known = (data.projects || []).some((p) => p.id === project);
  const seed = task || (known ? projectLabel(project) : "");
  return nameProblem(seed) ? "" : seed;
}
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
    return { state: "doc", kit: got.kit, shared: got.shared || [], excluded: got.excluded || [], packed: got.packed || [], package: got.package === true };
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
// picks with `addMany`, `remove` and `clear`: each is one update, never a request. `files` (Include
// files, off on each new review) and `name` go in the request only while the switch is on; a
// switch drops the document, and so does a rename of a Kit with files.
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
  let files = false;
  let name = "";
  let edited = false;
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
    // A name the page refuses is not sent: the Kit then has no name.
    if (files) Object.assign(body, { with_files: true, name: nameProblem(name) ? "" : name });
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
  // The catalog result chosen for a picked item. True when it was taken: the document goes.
  const take = (id, result) => {
    if (!picked.has(id)) return false;
    chosen.set(id, result);
    turn += 1;
    last = null;
    return true;
  };
  return {
    // Another project or client: the name starts again from its seed.
    target(next) {
      const was = [project, client];
      ({ project = project, client = client } = next);
      if (was[0] !== project || was[1] !== client) {
        name = "";
        edited = false;
      }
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
    choose: (id, result) => (take(id, result) ? ask(false) : Promise.resolve()),
    // The same with no ask: the Kits page asks once its wait ends.
    take,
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
    get files() {
      return files;
    },
    // Include files on or off: the document goes; the review asks again.
    setFiles(on) {
      files = Boolean(on);
      turn += 1;
      last = null;
    },
    // A new review starts with the switch off, and asks nothing.
    resetFiles() {
      files = false;
    },
    get name() {
      return name;
    },
    // The person's name. True when a Kit with files was shown or refused: it goes, and the review asks again.
    setName(text) {
      name = text;
      edited = true;
      if (!files || !last || !((last.state === "doc" && last.package) || last.state === "loading" || last.state === "failed")) return false;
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
      return last && last.state === "doc" && !last.stale ? last.kit : null;
    },
    get items() {
      return items || [];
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

// Share link: the person's own gh puts the document shown into a secret gist (kit_link.py), and
// the page copies its address. Only the server's fixed words and help come back, never gh's.
export const SHARE_LINK = "Share link";
export const LINK_FACT = "Saves to your GitHub account. Anyone with the link can read it.";
export const LINK_COPIED = "Link copied";
// A link with no revision: gh could not tell it, and the link shows the gist's newest version.
export const LINK_COPIED_LATEST = "Link copied · latest version";
export const NOT_COPIED = "Could not copy";
export const COPY_AGAIN = "Copy again";
export const OPEN_GITHUB = "Open on GitHub";
export const LINK_STALE = "A link was made for an earlier version of this Kit.";
// The server's words for an outcome that does not prove nothing was saved (kit_link GH_UNSURE).
const LINK_UNSURE = "Could not tell whether the link was made. Check your GitHub gists before trying again.";
const LINK = "/api/kits/link";
// A gist's address, pinned to a revision or not (kits.js KIT_LINK). Anything else is not used.
export const gistLink = (value) => (typeof value === "string" && KIT_LINK.test(value) ? value : null);

// The state an answer of the link route gives: the link, or the server's words with its fixed help.
// An answer that is lost or says nothing may follow a gist that was made: LINK_UNSURE.
export function linkState(answer) {
  const got = (answer && answer.data) || {};
  const link = answer && answer.ok ? gistLink(got.link) : null;
  if (link) return { state: "made", link };
  const message = answer && !answer.ok && typeof got.detail === "string" ? got.detail : LINK_UNSURE;
  return { state: "failed", message, help: typeof got.help === "string" ? got.help : null };
}
const pinned = (link) => /\/[0-9a-f]{40}$/.test(link);

// One Share link press at a time, for the document shown: `kit()` is it (null when none), `post` is
// postJson, `copy(text)` writes the clipboard. `show(view)` hears "asking", "made" (with Link copied
// or Could not copy, once the copy has ended), "failed", "stale" and "idle". `reset()` runs for each
// new view of the review: an answer or a copy for an earlier one then copies and shows nothing but
// LINK_STALE. `drop()` runs when the review closes: an answer or a copy still out then copies and
// says nothing. One press at a time on the page, across reviews: `linkSharing()` is the one still
// out (null when none), and a press while it is out does nothing.
let sharing = null;
export const linkSharing = () => sharing;
export function linkSession({ show, kit, post = postJson, copy = (text) => navigator.clipboard.writeText(text) }) {
  let turn = 0;
  let dropped = 0;
  let asking = false;
  let link = null;
  const copied = async (mine) => {
    let ok = false;
    try {
      await copy(link);
      ok = true;
    } catch {
      ok = false;
    }
    if (mine === turn && mine > dropped) show({ state: "made", link, message: ok ? (pinned(link) ? LINK_COPIED : LINK_COPIED_LATEST) : NOT_COPIED });
  };
  return {
    async press() {
      const text = kit();
      if (sharing || text === null) return;
      const mine = ++turn;
      asking = true;
      link = null;
      const sent = (async () => {
        try {
          return await post(LINK, { text });
        } catch {
          return null;
        }
      })().finally(() => {
        sharing = null;
      });
      sharing = sent;
      show({ state: "asking" });
      const answer = await sent;
      asking = false;
      if (mine <= dropped) return;
      const view = linkState(answer);
      if (mine !== turn || kit() !== text) {
        // A failure is still true of that press; a link is not for the document shown now.
        show(view.state === "made" ? { state: "stale", message: LINK_STALE } : view);
        return;
      }
      if (view.state !== "made") return show(view);
      link = view.link;
      return copied(mine);
    },
    again() {
      return link && !asking ? copied(turn) : Promise.resolve();
    },
    reset() {
      turn += 1;
      link = null;
      if (!asking) show({ state: "idle" });
    },
    drop() {
      turn += 1;
      dropped = turn;
      link = null;
      show({ state: "idle" });
    },
    get asking() {
      return asking;
    },
  };
}

// The fields the file holds for each item, under Technical details: repository, commit and folder,
// or the registry name. The server's text read for showing only; the download is the text itself.
export function kitFields(text) {
  let items = [];
  try {
    const doc = JSON.parse(text);
    // A Kit with files holds its references in `kit`, or none.
    items = doc && "format" in doc ? (doc.kit || {}).items : doc.items;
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
// a focused part only once it leaves the scroller, not when the foot covers it. WebKit's
// scrollIntoView leaves out the scroller's scroll-padding (checked 2026-12-21, WebKit 27.2), so
// what the foot still covers, and the gap above it (--foot-pad), is scrolled by hand.
function clearFoot(body) {
  body.addEventListener("focusin", (event) => {
    const part = event.target;
    if (!part.matches(":focus-visible") || part.closest(".share-foot")) return;
    part.scrollIntoView({ block: "nearest" });
    const foot = body.querySelector(".share-foot");
    if (!foot || !foot.offsetHeight) return;
    const gap = parseFloat(getComputedStyle(foot).getPropertyValue("--foot-pad")) || 0;
    const under = part.getBoundingClientRect().bottom - (foot.getBoundingClientRect().top - gap);
    if (under > 0) scrollerOf(part).scrollBy(0, under);
  });
}

// The nearest box that scrolls part: the floating Details, or the docked panel's body.
function scrollerOf(part) {
  for (let box = part.parentElement; box; box = box.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(box).overflowY)) return box;
  }
  return document.scrollingElement;
}

function rowList(label) {
  const list = el("div", "add-list kit-list");
  list.setAttribute("role", "list");
  list.setAttribute("aria-label", label);
  return list;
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
// and the address, or the command that helps, behind Details. The link is put in only once it has
// a gist address's shape.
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
    const made = view.state === "made" && Boolean(gistLink(view.link));
    note.textContent = view.message || "";
    note.classList.toggle("error", ["failed", "stale"].includes(view.state));
    note.hidden = !note.textContent;
    acts.hidden = !made;
    if (made) open.href = view.link;
    else open.removeAttribute("href");
    where.textContent = made ? view.link : view.help || "";
    more.hidden = !where.textContent;
    more.open = false;
    node.hidden = note.hidden && acts.hidden && more.hidden;
  };
  return { node, show };
}

// Choose a public copy…: the catalog search for `item` ({ id, kind, name }) in the panel's place.
// `back(took)` draws the caller's own panel again: with `took`, a result was chosen for an item
// still picked, and `session.choose` follows.
export function pickCopy({ item, session, back }) {
  const use = (row) => {
    const took = session.picked.includes(item.id);
    const shown = back(took);
    return took ? session.choose(item.id, row.id) : shown;
  };
  const pick = { label: `Use for ${item.name}`, use, back: () => back(false) };
  return openDiscovery(item.kind, { pick, title: PICK_TITLE, query: item.name });
}

// A Kit's review in the panel, for both ways in: Share setup…'s step after its ticks, and the
// Library's Review Kit (kit-draft.js). `session` is a shareSession whose review views come to
// `show`; Include files starts off. It shows the server's count line, the Name and the switch,
// what is left out with each reason, the skills that go as files (each file's text behind
// Details), then the references in the file (left out first, so it is seen without scrolling), the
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
  // The Kit's name: it names the download, and a Kit with files carries it.
  const nameField = el("label", "field");
  const nameInput = el("input");
  nameInput.type = "text";
  nameInput.autocomplete = "off";
  nameInput.spellcheck = false;
  nameField.append(el("span", null, NAME_LABEL), nameInput);
  // The name a file can take: one the rule refuses names no file.
  const usable = () => (nameProblem(session.name) ? "" : session.name);
  const filesSwitch = switchNode(false, () => {
    session.setFiles(!session.files);
    return ask();
  }, null, INCLUDE_FILES);
  const filesWords = el("div", "sw-tx");
  filesWords.append(el("b", null, INCLUDE_FILES));
  const filesRow = el("div", "sw-row");
  filesRow.append(filesWords, filesSwitch);
  const filesBox = el("div", "sw-list");
  filesBox.append(filesRow);
  // Files included: drawn only when the answer has some.
  const packedPart = el("div", "kit-packed");
  const foot = el("div", "share-foot");
  const download = button(DOWNLOAD, () => {
    if (session.kit !== null) saveKit(session.kit, usable());
  }, "btn primary");
  const leave = button(back[0], back[1], "btn");
  // Share link, for the document shown: its outcome (linkPart) above the foot.
  const linker = linkSession({ show: (view) => showLink(view), kit: () => session.kit });
  const shareLink = button(SHARE_LINK, () => linker.press(), "btn");
  const linkFact = el("span", "kit-label", LINK_FACT);
  foot.append(download, shareLink, leave, linkFact);
  const outcome = linkPart(linker);
  const showLink = (view) => {
    outcome.show(view);
    shareLink.disabled = view.state === "asking" || sharingOut();
  };
  // While a press is out on the page (this review's or a closed one's), Share link is off; when
  // it ends, only that comes back.
  const sharingOut = () => {
    const out = linkSharing();
    if (out) out.then(() => { shareLink.disabled = Boolean(linkSharing()) || linker.asking; });
    return Boolean(out);
  };
  showLink({ state: "idle" });

  // What the server said of each item, by id: the items are the page's own Library rows. A row
  // the server marks `pick` can take a catalog result, again after a wrong one.
  const named = (id) => session.items.find((item) => item.id === id) || { id, kind: "", name: id };
  const offers = (row) => !data.demo && row.pick === true;
  const leftRow = (row) => {
    const item = named(row.item);
    return shareRow(item, row.reason, offers(row) ? button(CHOOSE_COPY, () => choose(item), "btn small") : null);
  };
  // A skill that goes as files: its file count, and under Details each file's name, size and text.
  const packedRow = (row) => {
    const more = el("details", "kit-more");
    more.append(el("summary", null, "Details"), filesBlock(row.files));
    return shareRow(named(row.item), fileCount(row.files.length), more);
  };
  // Technical details: the fields the file holds and the download's name.
  const drawFields = (view) => {
    const doc = view.state === "doc" && !view.stale;
    fields.replaceChildren(...(doc ? [technical([...kitFields(view.kit), { title: FILE_NAME, key: kitFileName(usable()) }])] : []));
  };
  // The download's name in Technical details, without closing them.
  const nameFile = () => {
    const rows = fields.querySelectorAll(".tech-row .mono");
    if (rows.length) rows[rows.length - 1].textContent = kitFileName(usable());
  };
  // A name edit, once done: a shown Kit with files goes and is asked again with it (never with the
  // yes to download); otherwise only the file's name changes.
  nameInput.addEventListener("change", () => {
    if (session.setName(nameInput.value)) {
      download.hidden = shareLink.hidden = linkFact.hidden = true;
      ask();
    } else nameFile();
  });
  // An answer that came stale shows no rows: the ones on screen were asked before it.
  let asking = false;
  // The last view that was not a wait.
  let shown = null;
  const show = (view) => {
    if (document.activeElement !== nameInput) nameInput.value = session.name;
    filesSwitch.setAttribute("aria-checked", String(session.files));
    const loading = view.state === "loading";
    // An ask again over a review on screen: its count and buttons stay in place, off, so nothing
    // jumps. A review that is not on screen starts anew: nothing of the Kit before shows.
    const held = loading && body.isConnected && Boolean(shown && !shown.stale && ["doc", "none"].includes(shown.state));
    if (!loading) shown = view;
    for (const list of [shared, left, ...packedPart.querySelectorAll(".kit-list")]) {
      list.classList.toggle("kit-wait", loading);
      list.classList.toggle("kit-stale", Boolean(view.stale));
      list.setAttribute("aria-busy", String(loading));
    }
    let count = "";
    if (!loading && (!view.stale || asking)) {
      const fresh = !view.stale;
      const sharing = fresh && view.state === "doc" ? view.shared : [];
      const leaving = fresh && ["doc", "none"].includes(view.state) ? view.excluded : [];
      const packing = fresh && view.state === "doc" ? view.packed || [] : [];
      shared.replaceChildren(...sharing.map((row) => shareRow(named(row.item), row.label)));
      left.replaceChildren(...leaving.map(leftRow));
      if (packing.length) {
        const list = rowList(FILES_IN);
        list.append(...packing.map(packedRow));
        packedPart.replaceChildren(el("div", "add-group", `${FILES_IN} · ${packing.length}`), list);
      } else packedPart.replaceChildren();
      sharedHead.textContent = `${IN_FILE} · ${sharing.length}`;
      leftHead.textContent = `${LEFT_OUT} · ${leaving.length}`;
      drawFields(view);
      const fetching = leaving.filter((row) => row.download).length;
      github.textContent = githubNotice(fetching);
      github.hidden = getCopy.hidden = !fetching;
      if (fresh && view.state === "doc") count = readyWords(sharing.length + packing.length, leaving.length);
    }
    asking = loading;
    // While an ask loads, its buttons cannot ask again.
    getCopy.disabled = loading;
    for (const choice of left.querySelectorAll("button")) choice.disabled = loading;
    wait.hidden = !(loading && !shared.children.length && !left.children.length && !packedPart.children.length);
    sharedHead.hidden = shared.hidden = !shared.children.length;
    leftHead.hidden = left.hidden = !left.children.length;
    if (!held) {
      note.textContent = view.stale ? READ_AGAIN : view.message || count;
      note.hidden = !note.textContent;
      note.classList.toggle("error", view.state === "failed");
    }
    const gonePlace = Boolean(lost && view.state === "failed" && (view.lost || view.again === false));
    action.textContent = view.stale ? remake : TRY_AGAIN;
    action.hidden = !(view.stale || (view.state === "failed" && view.again !== false && !gonePlace));
    if (!held) download.hidden = !(view.state === "doc" && !view.stale);
    download.disabled = loading;
    shareLink.hidden = download.hidden || Boolean(data.demo);
    linkFact.hidden = shareLink.hidden;
    // A new view: what Share link said was for the one before.
    linker.reset();
    if (loading) shareLink.disabled = true;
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
    return pickCopy({ item, session, back: (took) => cameBack(item, took) });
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
      linker.drop(); // before the draft can be reviewed again: no late copy
      if (!away) gone();
    });
  };
  const cameBack = async (item, took) => {
    away = false;
    openPanel([head, body]);
    listen();
    // A pick that left the Kit meanwhile takes no copy: the picks there are now are asked.
    if (took) return;
    await ask();
    const again = left.querySelector(`[data-item="${item.id}"] button`);
    if (body.isConnected) (again || leave).focus({ preventScroll: true });
  };

  body.append(note, action, wait, nameField, filesBox, leftHead, left, github, getCopy, packedPart, sharedHead, shared, fields, outcome.node, foot);
  clearFoot(body);
  // Each review starts with the switch off, from either way in.
  session.resetFiles();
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
    // Each review starts with the switch off, also after Back.
    session.resetFiles();
    session.seedName(nameSeed("", place.project));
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
