// The Kits page's build screen: the client's plugins and skills on the left, the Kit on the right,
// drawn as the Library's comparison (library-mirror.js). A plus puts its item in the Kit, a second
// press takes it out; a group's button and Select all do it for their rows. The server is asked for
// the Kit's file after each change (kit-build.js quietAsk): a picked row then says what goes in, and
// Download saves the file, Share link puts it in a gist, and Update then changes that gist
// (kit-saved.js). A picked row's words open its Details
// (kits-details.js); one left out because its source is unknown has Choose a public copy… too.
// An item kept as it was shared stands on the row of its name, or under Kept from this Kit
// (kit-build.js placeKept); a press on it takes out that item only.
//
// The page (kits-page.js) owns the Kit and gives it here:
// `kit`: { number (its own on this page), client, session (kit-share.js shareSession), saver
//   (kit-saved.js savedKit), quiet (quietAsk), groups (kit-build.js
//   Group[], or null while they are read), said (what the foot says of the last press), leave()
//   (back to the shelf), clear() (drop the Kit), openAgain() (read it from GitHub again, after a
//   question when something here is not sent), view (the session's last view; null once a change
//   made it old), last (the last answer; it stays on screen, its buttons off, while a new one is
//   out), shown (the Details open, or null), moved (the items that are other ones since the rows were
//   drawn: before -> now), marks (each item's mark, by its id: kit-build.js rowMark), differs
//   (how this computer's copy differs from a kept item, by its id: kit-build.js differsWords), drawn,
//   built }.
// The page also sets `local`: the groups of the last read of this computer's rows. `asked`: a question,
// or Clear Kit alone, stands in the place of the rows, and the head's buttons are off. `by`: the focus key of the press whose run is out, or was last: only that button shows busy.
// `drawn` and `built` are this file's own: the groups on screen, and the nodes, made once and put
// back at each draw. The rows are made again only for other rows, so a pick, an answer or a redraw
// loses no focus and stops no arrow on its way. While the saver is `paused` the rows and what else
// changes the items take no press.
import { $, button, el, icon, reportError, withFocusKey } from "./dom.js";
import {
  CHOOSE_COPY, clearFoot, COPY_AGAIN, DOWNLOAD, FROM_GITHUB, gistLink, githubNotice, INCLUDE_FILES, INCLUDE_NEW, LINK_FACT, NAME_LABEL, nameWords,
  NO_ITEMS, NO_NAME, OPEN_GITHUB, saveKit, SHARE_LINK, usableName,
} from "./kit-share.js";
import {
  ACCOUNT_NOW, canCheck, canOpenAgain, canShareNew, canUpdate, CHECK, COPY_COMMAND, COPY_LINK, footWords, HISTORY, KEEP_EDITING, knownAccount,
  OPEN_AGAIN, running, SHARE_NEW, TRY_AGAIN as READ_AGAIN, UPDATE, viewOf as savedView,
} from "./kit-saved.js";
import { KIT_WORDS, rowButton } from "./kit-draft.js";
import { buildLine, bulkPress, bulkRows, current, fullWords, isKept, keepCopies, keptView, noFile, offersCopy, placeKept, rowMark, rowPicks, rowView, waits } from "./kit-build.js";
import { stackCue, stackMark } from "./kit-stack.js";
import { chooseCopy, closeRow, openRow, updateRow } from "./kits-details.js";
import { switchNode } from "./details.js";
import { KIND_ICONS, SCAN_FAILED, TRY_AGAIN } from "./kits.js";
import { arrow, cell } from "./library-mirror.js";
import { chatMenu, CLIENT_NAMES, mark } from "./parts.js";
import { actOnce } from "./press.js";
import { data } from "./store.js";
import { say as sayAloud } from "./toast.js";

export const NEW_KIT = "New Kit";

// A control that takes no press now. Never :disabled: it would lose the focus.
const turnOff = (node, off) => (off ? node.setAttribute("aria-disabled", "true") : node.removeAttribute("aria-disabled"));
const write = (node, words) => { if (node.textContent !== words) node.textContent = words; };

// Ids for what a control's words are tied to.
let ids = 0;
const named = (node) => {
  node.id ||= `kits-words-${++ids}`;
  return node.id;
};

// A change the file on screen does not hold: ask again soon. What the foot said of an earlier press
// goes.
function askAgain(kit) {
  kit.said = "";
  kit.view = null;
  kit.quiet.touch();
  kit.saver.changed(); // draws the Kit too
}

// What a press would do now, for actOnce: `what` it is, for which Kit, account and gist, and the name
// and the file that would go. Null while it is off. `account`: the one the request names.
export function standing(kit, what, on, account = kit.saver.saved ? kit.saver.saved.account : knownAccount()) {
  if (!on) return null;
  const { number, session, saver: { saved } } = kit;
  return JSON.stringify([what, number, account, saved?.id, saved?.revision, saved?.description, session.named, session.kit]);
}

// The same for a press that sends nothing or only reads: another name or file changes nothing for it.
function standingLink(kit, what, on) {
  const { number, saver: { saved } } = kit;
  return on ? JSON.stringify([what, number, saved?.account, saved?.id]) : null;
}

// A button that acts once a press (press.js actOnce). It is never :disabled: it keeps the focus.
export function onceButton(label, key, className, stands, act) {
  const node = button(label, null, className);
  node.dataset.focus = key;
  actOnce(node, stands, () => { (async () => act())().catch(reportError); });
  return node;
}

// Whether the run that is out came from `press`.
const runs = (kit, press) => kit.saver.busy !== null && kit.by === press.dataset.focus;
const works = (press, now) => {
  press.classList.toggle("busy", now);
  press.setAttribute("aria-busy", String(now));
};
// The start of a run by the button `press`. Safari gives it no focus on a press: a question gives the
// focus back to here.
const begins = (kit, press) => {
  kit.by = press.dataset.focus;
  press.focus({ preventScroll: true });
};

// The Kit's file is there and may go.
const ready = (kit) => kit.session.kit !== null && !waits(kit);

// "…" by Copy link: the ways to the Kit's gist. An uncertain update has only its own ways out
// (kit-saved.js viewOf). Gives the box and `turn(off)`.
function moreMenu(kit) {
  const { saver } = kit;
  const opens = () => canOpenAgain(kit) && saver.pending?.kind !== "update";
  const rows = () => [{ id: "github", label: OPEN_GITHUB, icon: null }, ...(opens() ? [{ id: "open", label: OPEN_AGAIN, icon: null }] : [])];
  const pick = (id) => {
    if (kit.asked) return;
    if (id === "github") window.open(gistLink(saver.saved.link), "_blank", "noopener,noreferrer");
    else if (opens()) {
      kit.by = "kits:more";
      kit.openAgain();
    }
  };
  const menu = chatMenu("More", rows, null, pick, "kits:more", { id: "kit-more", name: "Kit", iconOnly: "ellipsis" });
  // Enter held on "…" would go on to the first row, and open it again and again.
  menu.addEventListener("keydown", (event) => {
    if (!event.repeat || !["Enter", " "].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
  }, true);
  return { box: menu, turn: (off) => turnOff(menu.firstElementChild, off) };
}

// The way back, the title, the Kit's name, edited in place, with why it cannot be used under it, and
// Copy link and "…" beside it for a shared Kit.
function headNodes(kit) {
  const { session } = kit;
  const back = button("Kits", () => kit.leave(), "btn ghost small kits-back");
  back.prepend(icon("arrow-left", 14));
  back.dataset.focus = "kits:back";
  const name = el("input");
  name.type = "text";
  name.autocomplete = "off";
  name.spellcheck = false;
  name.placeholder = NO_NAME;
  name.setAttribute("aria-label", NAME_LABEL);
  name.dataset.focus = "kits:name";
  const fit = () => { name.size = Math.max(8, name.value.length + 1); };
  // At each letter, not on `change`: that comes after the press on another control went down.
  name.addEventListener("input", () => {
    const was = session.named;
    if (session.setName(name.value)) return askAgain(kit);
    // An ask that waits goes on waiting while the person types.
    if (kit.quiet.waiting) kit.quiet.touch();
    // The file may stand, but what the last press said was of the old name.
    return session.named !== was ? kit.saver.changed() : updateBuilder(kit);
  });
  const title = el("h1");
  title.append(name);
  const head = el("div", "page-head kits-head kits-name");
  const copy = onceButton(COPY_LINK, "kits:copy", "btn small", () => standingLink(kit, "copy", kit.saver.saved && !kit.asked), () => kit.saver.copyLink());
  const more = moreMenu(kit);
  const links = el("div", "kits-links");
  links.append(copy, more.box);
  head.append(title, links);
  const why = el("p", "kits-name-why");
  why.setAttribute("aria-live", "polite");
  const update = () => {
    // The two differ only when the page set the name: each letter typed goes to the session.
    if (name.value !== session.name) name.value = session.name;
    fit();
    name.readOnly = kit.saver.busy === "open";
    links.hidden = !kit.saver.saved;
    // Its buttons end over the Kit's column; a name with none has the page's width.
    head.classList.toggle("shared", !links.hidden);
    turnOff(copy, kit.asked);
    more.turn(kit.asked);
    write(why, nameWords(session.name));
  };
  update();
  return { nodes: [back, head, why], update };
}

// The empty places of three rows, while the items are read.
function emptyRows() {
  const grid = el("div", "mirror kit-mirror");
  for (let row = 0; row < 3; row++) grid.append(el("span", "sk"), el("span"), el("span", "sk"));
  grid.setAttribute("aria-busy", "true");
  grid.setAttribute("aria-label", "Loading");
  return grid;
}

function columnHeads(client, stack) {
  const from = el("span", "mirror-client");
  from.append(mark(client), CLIENT_NAMES[client] || client);
  const to = el("span", "mirror-client");
  to.append("Kit", stack);
  return [from, el("span"), to];
}

// `groups` with every pick in a row that can take it out. A pick whose row now stands for another
// copy, or for none that can go in (`held`: the row says why), stays on that row. One with no row
// (gone since `before`, the groups on screen) stays in its old place: `gone`.
function withPicks(found, before, picked) {
  const groups = keepCopies(found, before).map((group) => ({ ...group, rows: group.rows.map((row) => {
    const picks = rowPicks(row, picked);
    return !picks.length || picks.includes(row.id) ? row : { ...row, held: !row.id };
  }) }));
  const here = new Set(groups.flatMap((group) => group.rows.flatMap((row) => [row.id, ...row.copies])));
  const gone = (row) => rowPicks(row, picked).filter((id) => !here.has(id));
  if (!before || !before.some((group) => group.rows.some((row) => gone(row).length))) return groups;
  const out = groups.map((group) => ({ ...group, rows: [...group.rows] }));
  before.forEach(({ id, label, rows }, at) => {
    if (!rows.some((row) => gone(row).length)) return;
    let group = out.find((one) => one.id === id);
    if (!group) out.splice(at, 0, group = { id, label, rows: [] });
    rows.forEach((row, place) => {
      for (const [n, lost] of gone(row).entries()) {
        group.rows.splice(place, 0, { ...row, key: n ? `${row.key}:${lost}` : row.key, id: lost, copies: [], why: null, bulk: false, held: false, gone: true });
      }
    });
  });
  return out;
}

// `row` with the items it holds as they are now (`moved`): one that went to its shared form, or got a
// new number, before the rows are drawn again is still its own.
function nowRow({ moved }, row) {
  if (!moved.size) return row;
  const now = (id) => (moved.has(id) ? now(moved.get(id)) : id);
  return { ...row, copies: [...row.copies, ...[row.id, ...row.copies].map(now)] };
}

// What `view` says of `item`, with the Kit as it is now: keptView for a kept item that is in, else
// rowView. A pick that a write refused has that reason, until it is left out for another.
function viewOf(kit, item, view = kit.view) {
  const { items, kept, blocked } = kit.session;
  if (!isKept(item) || !items.includes(item)) {
    const now = rowView(item, items, view);
    return blocked.has(item) && now.state !== "left" ? { ...now, state: "left", words: blocked.get(item) } : now;
  }
  return keptView({ ...kept.get(item), blocked: blocked.get(item) }, kit.differs.get(item));
}

// The mark of `item`. A kept item has words with no answer; its check waits for one, as a pick's.
function markOf(kit, item) {
  const { state } = viewOf(kit, item);
  return rowMark(state === "kept" && !current(kit.view) ? "in" : state, noFile(kit.view), kit.marks?.get(item));
}

// The id a row's Kit cell stands for: the picked copy or the kept item, or the row's own.
function heldId(row, items) {
  const picks = rowPicks(row, items);
  return picks.length && !picks.includes(row.id) ? picks[0] : row.id;
}

// The kept item, as it is now, that the control with the focus key `key` is for: { item, part, row },
// `part` "row" or "more"; null when it is for none. And the focus key of that control where the item stands now: on
// the same row, when it is still there.
export function keptAt(kit, key) {
  const [, part, row] = /^kits:(row|more):(.+)$/.exec(key || "") || [];
  const held = (kit.drawn || []).flatMap((group) => group.rows).find((one) => one.key === row);
  const item = held && [held.id, ...nowRow(kit, held).copies].filter(isKept).at(-1);
  return item ? { item, part, row } : null;
}
export function keptKey(kit, { item, part, row }) {
  const rows = kit.drawn.flatMap((group) => group.rows).filter((one) => one.id === item || one.copies.includes(item));
  const to = rows.find((one) => one.key === row) || rows[0];
  return to ? `kits:${part}:${to.key}` : null;
}

// One row of the grid: { nodes, set, sign, say, pause }. `pause(on)`: it takes no press. `set(on)` shows whether its item is in the Kit;
// null for a row that cannot go in. `sign(rowMark)` draws the mark between the cells; a row with no
// left cell has the warning only. `say(rowView)` writes what the answer says of it, in a line
// that is always there, so nothing under it moves; while it has words, they are the button that
// opens Details (`more`). It is never :disabled or hidden while its item is in: Details give the
// focus back to it. Its spoken name starts with the item's: many rows have the same words. A `held`
// row keeps its own why there, beside the server's words. Once the pick of a `held` or `gone` row is
// out nothing can go in: it has no cell in the Kit. A row of a kept item has no left cell, as it is not
// this computer's, and `heading`, its group's, is read with it. `pick`: Choose a public copy…, beside the words
// or where a narrow window keeps its place (style.css); the focus on it goes to the row's cell
// before it goes.
function mirrorRow({ key, id, kind, name, why, gone, held }, on, { press, more, pick, heading }) {
  const item = { name };
  const note = why ? el("p", "note mirror-note", why) : null;
  const alone = gone || isKept(id);
  const source = alone ? el("span") : cell(item, KIND_ICONS[kind]);
  if (!id && !held) return { nodes: [source, el("span"), el("span"), ...(note ? [note] : [])], set: null };
  const link = alone ? null : arrow(true);
  const warning = el("span", "kit-sign warn");
  warning.append(icon("triangle-alert", 16));
  const none = el("span");
  let middle = link ? link.node : none;
  const put = (node) => {
    if (node === middle) return;
    middle.replaceWith(node);
    middle = node;
  };
  const target = cell(item, KIND_ICONS[kind], "button");
  target.type = "button";
  target.classList.toggle("kit-kept", isKept(id));
  target.dataset.focus = `kits:row:${key}`;
  target.setAttribute("aria-label", `Add ${name} to Kit`);
  target.append(icon("plus", 15, "mirror-plus"));
  target.addEventListener("click", press);
  const words = el("button", "kit-row-words");
  words.type = "button";
  words.dataset.focus = `kits:more:${key}`;
  words.dataset.state = "out";
  words.setAttribute("aria-label", name);
  const text = el("span");
  words.append(text);
  // A mouse press that went down on shown words opens Details also when a read takes the words away
  // meanwhile: the button keeps its width, so the release is still on it.
  let down = false;
  words.addEventListener("pointerdown", () => {
    down = words.tabIndex >= 0;
    if (down) words.style.minWidth = `${words.offsetWidth}px`;
  });
  words.addEventListener("click", (event) => {
    words.style.minWidth = "";
    if (words.tabIndex < 0 && !(event.detail && down)) return;
    words.focus({ preventScroll: true }); // Safari does not on a press: the way back is to here
    more();
  });
  const before = isKept(id) ? heading : held && note;
  target.setAttribute("aria-describedby", before ? `${named(before)} ${named(text)}` : named(text));
  const choose = button(CHOOSE_COPY, () => {
    choose.focus({ preventScroll: true }); // as the words
    pick();
  }, "btn ghost small kit-row-choose");
  choose.dataset.focus = `kits:choose:${key}`;
  choose.setAttribute("aria-label", `${CHOOSE_COPY} for ${name}`);
  choose.hidden = true;
  const said = el("div", "kit-row-said");
  said.append(words, choose);
  const under = el("div", held ? "kit-row-note held" : "kit-row-note");
  under.append(...(note ? [note] : []), said);
  const set = (now) => {
    if ((held || gone) && !now) {
      put(none);
      target.replaceWith(el("span"));
      return;
    }
    target.setAttribute("aria-pressed", String(now));
    if (note && !held) note.classList.toggle("off", now);
  };
  let drawn = null;
  const sign = (now) => {
    if (now === drawn || ((held || gone) && now === "out")) return;
    const animate = drawn !== null;
    drawn = now;
    if (now === "left") put(warning);
    else put(link ? link.node : none);
    if (link) link.set(now === "in", animate && now !== "left");
  };
  const say = (view) => {
    words.dataset.state = view.state;
    const opens = Boolean(view.words) && view.state !== "out";
    words.tabIndex = opens ? 0 : -1;
    turnOff(words, !opens);
    const offers = offersCopy(view);
    if (!offers && document.activeElement === choose) target.focus({ preventScroll: true });
    choose.hidden = !offers;
    if (text.textContent === view.words) return;
    if (view.words) words.style.minWidth = "";
    text.textContent = view.words;
    words.title = view.words;
    words.setAttribute("aria-label", view.words ? `${name}: ${view.words}` : name);
  };
  const pause = (now) => { for (const press of [target, choose]) turnOff(press, now); };
  set(on);
  return { nodes: [source, middle, target, under], set, sign, say, pause };
}

// What the last press that reaches GitHub said (kit-saved.js viewOf) and the buttons for it, then one
// Details: the sign-in command, and a shared Kit's address. Made once for a Kit, so Details stay as
// the person left them.
const GH_HELP = "https://cli.github.com";
function saidNodes(kit) {
  const { saver } = kit;
  const words = el("p", "muted kit-say");
  words.setAttribute("aria-live", "polite");
  const away = (label, key) => {
    const node = el("a", "btn small", label);
    node.target = "_blank";
    node.rel = "noopener noreferrer";
    node.dataset.focus = key;
    return node;
  };
  const get = away("cli.github.com", "kits:gh");
  get.href = GH_HELP;
  const open = away(OPEN_GITHUB, "kits:open-gist");
  const check = onceButton(CHECK, "kits:ask-github", "btn small", () => standingLink(kit, "check", canCheck(kit)), () => {
    begins(kit, check);
    return saver.check();
  });
  const command = onceButton(COPY_COMMAND, "kits:command", "btn small", () => standingLink(kit, "command", savedView(saver).help), async () => {
    if (!await saver.copyCommand()) more.open = true;
  });
  // A failed Open again is asked about as the first time: more may have been typed since.
  const again = onceButton(READ_AGAIN, "kits:read-again", "btn small", () => standing(kit, "again", !running()), () => {
    begins(kit, again);
    return saver.said.failed?.kind === "open" ? kit.openAgain() : saver.tryAgain();
  });
  const copyAgain = onceButton(COPY_AGAIN, "kits:copy-again", "btn small", () => standingLink(kit, "copy", saver.saved), () => saver.copyLink());
  const keep = onceButton(KEEP_EDITING, "kits:keep", "btn small", () => standingLink(kit, "keep", saver.pending?.kind === "update" && saver.checkFailed), () => saver.keepEditing());
  const reopen = onceButton(OPEN_AGAIN, "kits:open-again", "btn small", () => standing(kit, "open", canOpenAgain(kit)), () => {
    begins(kit, reopen);
    return kit.openAgain();
  });
  const canFresh = () => ready(kit) && canShareNew(kit);
  const fresh = onceButton(SHARE_NEW, "kits:share-new", "btn small", () => standing(kit, "share as new", canFresh(), saver.now ?? knownAccount()), () => {
    begins(kit, fresh);
    return saver.shareAsNew();
  });
  // Where that press goes, when it is to another account.
  const account = el("span", "muted");
  fresh.setAttribute("aria-describedby", named(account));
  // In this order, by the act's name in viewOf.
  const buttons = new Map([[CHECK, check], [KEEP_EDITING, keep], [COPY_COMMAND, command], [OPEN_GITHUB, open], [READ_AGAIN, again], [COPY_AGAIN, copyAgain], [OPEN_AGAIN, reopen], [SHARE_NEW, fresh]]);
  const acts = el("div", "kit-acts");
  acts.append(get, ...[...buttons.values()].flatMap((press) => (press === fresh ? [account, press] : [press])));
  const line = el("div", "mono");
  const where = el("div", "mono");
  const history = el("p", "muted", HISTORY);
  const more = el("details", "kit-more");
  const summary = el("summary", null, "Details");
  summary.dataset.focus = "kits:details";
  more.append(summary, line, where, history);
  const node = el("div", "kit-check");
  node.append(words, acts, more);
  // Gives what is said.
  const update = () => {
    const { saved } = saver;
    const view = savedView(saver);
    write(words, view.message);
    words.classList.toggle("error", view.error);
    words.hidden = !view.message;
    get.hidden = view.help !== GH_HELP;
    // The button of a run that is out stays where it was pressed.
    const empty = saved && !kit.session.items.length;
    for (const [act, press] of buttons) {
      press.hidden = !(view.acts.includes(act) || (act === OPEN_AGAIN && empty) || (runs(kit, press) && !press.hidden));
    }
    for (const press of [check, again, reopen, fresh]) works(press, runs(kit, press));
    write(account, saver.now === null || fresh.hidden ? "" : ACCOUNT_NOW);
    account.hidden = !account.textContent;
    turnOff(reopen, !canOpenAgain(kit));
    turnOff(fresh, !canFresh());
    acts.hidden = get.hidden && [...buttons.values()].every((press) => press.hidden);
    if (gistLink(saver.openLink)) open.href = gistLink(saver.openLink);
    else open.removeAttribute("href");
    turnOff(check, !canCheck(kit));
    turnOff(again, Boolean(running()));
    write(line, view.help && get.hidden ? view.help : "");
    write(where, saved ? saved.link : "");
    line.hidden = !line.textContent;
    where.hidden = history.hidden = !saved;
    more.hidden = line.hidden && !saved;
    node.hidden = words.hidden && acts.hidden && more.hidden;
    return view.message;
  };
  // Where the focus on `had` goes when it went; null: to the foot's main button.
  const next = (had) => (had === keep && !reopen.hidden ? reopen : null);
  return { node, update, next };
}

// The foot: what an answer needs from the person (the server's words with Try again or Clear Kit,
// the download from GitHub), what the last press said (saidNodes), then `all`, the count line with the
// Kit's state on GitHub, Include files, Share link and Download; for a shared Kit Download and Update.
function footNodes(kit, all) {
  const { session, quiet } = kit;
  const { saver } = kit;
  // The last answer speaks for the Kit as it is now, and another may be asked for.
  const live = () => Boolean(kit.last) && kit.view === kit.last && !kit.last.stale && !quiet.waiting && !saver.paused;
  const words = el("p", "muted kit-say");
  words.setAttribute("aria-live", "polite");
  const again = button(TRY_AGAIN, () => { if (live()) session.ask(); }, "btn small");
  again.dataset.focus = "kits:again";
  const clear = button(KIT_WORDS.clear, () => kit.clear(), "btn small");
  clear.dataset.focus = "kits:clear";
  const github = el("p", "muted kit-say");
  const getCopy = button(FROM_GITHUB, () => { if (live()) session.fetch(); }, "btn small");
  getCopy.dataset.focus = "kits:github";
  const asks = el("div", "kit-foot-asks");
  asks.append(words, again, clear, github, getCopy);

  const line = el("p", "muted kit-room-line");
  line.setAttribute("aria-live", "polite");
  const files = switchNode(false, () => {
    if (saver.paused) return;
    session.setFiles(!session.files);
    askAgain(kit);
  }, null, INCLUDE_FILES);
  files.dataset.focus = "kits:files";
  const filesWords = el("span", null, INCLUDE_FILES);
  const filesLabel = el("label", "kit-files-switch");
  filesLabel.append(files, filesWords);
  // A name the rule refuses names no file.
  const download = onceButton(DOWNLOAD, "kits:download", "btn", () => standing(kit, "download", ready(kit)), () => saveKit(session.kit, usableName(session.name)));
  download.prepend(icon("download", 14));
  const canShare = () => !saver.saved && ready(kit) && canShareNew(kit);
  const link = onceButton(SHARE_LINK, "kits:link", "btn", () => standing(kit, "share", canShare()), () => {
    begins(kit, link);
    return saver.share();
  });
  const canSend = () => ready(kit) && canUpdate(kit);
  // With no known revision this press reads first (kit-saved.js update).
  const reads = () => saver.pending !== null || saver.saved?.revision === null;
  const change = onceButton(UPDATE, "kits:update", "btn primary", () => standing(kit, reads() ? "check" : "update", canSend()), () => {
    begins(kit, change);
    return saver.update();
  });
  const fact = el("p", "kit-label kit-link-fact", LINK_FACT);
  link.setAttribute("aria-describedby", named(fact));
  const row = el("div", "kit-foot-row");
  row.append(all, line, filesLabel, link, download, change, fact);
  const node = el("div", "kit-build-foot");
  node.append(asks, kit.built.said.node, row);

  // Every press that reaches GitHub is off while one is out on the page, also one of a Kit that went
  // (kit-saved.js running): when it ends they come back.
  let out = null;
  const follow = () => {
    const now = running();
    if (now && now !== out) now.then(() => updateBuilder(kit));
    out = now;
  };

  const update = () => {
    const { items } = session;
    const { saved, paused } = saver;
    const shown = items.length ? kit.last : null;
    const failed = Boolean(shown) && shown.state === "failed";
    // The project or client may be gone (404, 409): asking again cannot help.
    const lost = failed && Boolean(shown.lost || shown.again === false);
    const copies = ((shown && shown.excluded) || []).filter((left) => left.download && items.includes(left.item)).length;
    const had = document.activeElement;
    write(words, (shown && shown.message) || "");
    words.classList.toggle("error", failed);
    words.hidden = !words.textContent;
    again.hidden = !failed || lost;
    clear.hidden = !lost;
    github.hidden = getCopy.hidden = !copies;
    if (copies) write(github, githubNotice(copies));
    asks.hidden = words.hidden && !copies;
    row.hidden = lost;
    for (const press of [again, getCopy]) turnOff(press, !live());
    const said = kit.built.said.update();
    turnOff(download, !ready(kit));
    download.classList.toggle("primary", !saved);
    link.hidden = fact.hidden = data.demo !== false || Boolean(saved);
    change.hidden = !saved;
    turnOff(link, !canShare());
    turnOff(change, !canSend());
    for (const press of [link, change]) works(press, runs(kit, press));
    follow();
    turnOff(files, paused);
    files.setAttribute("aria-checked", String(session.files));
    const label = session.sharesFiles ? INCLUDE_NEW : INCLUDE_FILES;
    files.setAttribute("aria-label", label);
    write(filesWords, label);
    // An empty new Kit says nothing; what the server has just refused is said once.
    const state = saved || items.length ? footWords(kit, saver.done) : "";
    const count = [buildLine(kit.view, items), said.includes(state) ? "" : state].filter(Boolean).join(" · ");
    write(line, kit.said || (kit.view?.scanFailed ? SCAN_FAILED : count));
    // A button that did its work and went leaves the focus in the foot: Share link to Update, which
    // takes its place.
    if (node.contains(had) && had.closest("[hidden]")) {
      const main = saved ? change : link;
      const next = had === link || kit.built.said.node.contains(had) ? main : download;
      (lost ? clear : kit.built.said.next(had) || (next.hidden ? download : next)).focus({ preventScroll: true });
    }
  };
  return { node, update };
}

// The grid and the foot for the Kit's groups, and `update()`: what changed in the items or in the
// answer, shown.
function bodyNodes(kit) {
  const { client, drawn: groups, session } = kit;
  let shown = new Set(session.items);
  const stack = stackMark(shown.size);

  // A press that adds nothing: the foot says why. The same words again change nothing on the page, so
  // they are said aloud.
  const refuse = (words) => {
    if (kit.said === words) sayAloud(words);
    kit.said = words;
    updateBuilder(kit);
  };
  const one = (row) => {
    if (kit.saver.paused) return undefined;
    const { id, kind, name } = row;
    const picks = rowPicks(nowRow(kit, row), session.items);
    if (picks.length) for (const pick of picks) session.remove(pick);
    else if (!session.addMany([{ id, kind, name }])) return refuse(fullWords(session.items) || "");
    return askAgain(kit);
  };
  const many = (rows) => {
    if (kit.saver.paused) return undefined;
    const { add, remove, room } = bulkPress(rows.map((row) => nowRow(kit, row)), session.items);
    if (room) return refuse(room);
    if (add.length) session.addMany(add);
    for (const id of remove) session.remove(id);
    return askAgain(kit);
  };
  const choose = (id, result) => {
    if (session.take(id, result)) askAgain(kit);
  };
  const more = (row) => {
    const id = heldId(nowRow(kit, row), session.items);
    if (!session.items.includes(id)) return;
    // A kept item has its own name: the row's may differ in case.
    const { kind, name } = session.kept.get(id) || row;
    openRow(kit, { id, kind, name, plugin: row.plugin, market: row.market, from: `kits:more:${row.key}` }, { choose, look: (view) => viewOf(kit, id, view) });
  };
  // The row's own way to the catalog, for the copy its words are about now.
  const pick = (row) => {
    const id = heldId(nowRow(kit, row), session.items);
    if (kit.saver.paused || kit.quiet.waiting || !offersCopy(viewOf(kit, id))) return;
    // A read may give the row another copy while the catalog shows: the pick is then not its own.
    const stands = () => kit.drawn.some((group) => group.rows.some((one) => (one.id ? one.id === id : rowPicks(one, [id]).length > 0)));
    // The answer may be out as the catalog goes, and the button with it. A control on the page
    // whose press closes the catalog keeps the focus; a focus that is nowhere goes to the row.
    const closed = () => {
      const at = document.activeElement;
      if (at && at !== document.body && !at.closest("#drawer")) return;
      if (withFocusKey($("#main"), `kits:choose:${row.key}`)?.hidden) withFocusKey($("#main"), `kits:row:${row.key}`)?.focus({ preventScroll: true });
    };
    chooseCopy(kit, { id, kind: row.kind, name: row.name }, { choose, stands, closed });
  };
  const canBulk = (rows) => bulkRows(rows.map((row) => nowRow(kit, row)), [...shown]).length > 0;
  const allIn = (rows) => {
    const { add, room } = bulkPress(rows.map((row) => nowRow(kit, row)), [...shown]);
    return !add.length && !room;
  };

  const grid = el("div", "mirror kit-mirror");
  grid.append(...columnHeads(client, stack));
  // An item in two groups has a row in each.
  const drawnRows = [];
  const inKit = (row, items) => rowPicks(nowRow(kit, row), [...items]).length > 0;
  // What says whether all of some rows are in: the group buttons and Select all.
  const names = [];
  for (const group of groups) {
    const head = el("div", "mirror-group");
    const heading = el("h2", null, group.label);
    head.append(heading);
    if (group.rows.some((row) => row.bulk)) {
      const press = rowButton(group.label, () => many(group.rows));
      press.dataset.focus = `kits:group:${group.id}`;
      names.push(() => {
        const on = allIn(group.rows);
        press.hidden = !canBulk(group.rows);
        turnOff(press, kit.saver.paused);
        press.classList.toggle("on", on);
        press.setAttribute("aria-label", `${on ? "Remove" : "Add"} ${group.label} ${on ? "from" : "to"} Kit`);
      });
      head.append(press);
    }
    grid.append(head);
    for (const row of group.rows) {
      const made = mirrorRow(row, inKit(row, shown), { press: () => one(row), more: () => more(row), pick: () => pick(row), heading });
      grid.append(...made.nodes);
      if (made.set) drawnRows.push({ row, on: inKit(row, shown), ...made });
    }
  }

  const every = groups.flatMap((group) => group.rows);
  // Clear selection takes every pick out, also one no bulk press adds. Kept items stay.
  const picks = () => [...shown].filter((id) => !isKept(id)).length;
  const clears = () => picks() > 0 && allIn(every);
  const all = button("", () => {
    if (kit.saver.paused) return undefined;
    if (!clears()) return many(every);
    session.clear();
    return askAgain(kit);
  }, "btn ghost small");
  all.dataset.focus = "kits:all";
  names.push(() => {
    const clear = picks() < shown.size ? "Clear local picks" : "Clear selection";
    write(all, clears() ? clear : "Select all");
    all.hidden = !canBulk(every) && !picks();
    turnOff(all, kit.saver.paused);
  });
  const foot = footNodes(kit, all);
  // How much of the window's end the foot covers: a row reached by Tab stops above it (style.css).
  new ResizeObserver(() => grid.style.setProperty("--kit-foot", `${foot.node.offsetHeight}px`)).observe(foot.node);
  clearFoot(grid);

  const update = () => {
    const was = shown;
    const { items } = session;
    shown = new Set(items);
    const buttons = [...grid.querySelectorAll("button:not(.kit-row-words, .kit-row-choose)")];
    const at = buttons.indexOf(document.activeElement);
    // Kept on the Kit: rows made again after a read still know what was left out.
    kit.marks = new Map(items.map((id) => [id, markOf(kit, id)]));
    for (const drawn of drawnRows) {
      const { row, set, sign, say, pause } = drawn;
      const now = inKit(row, items);
      if (drawn.on !== now) set(now);
      drawn.on = now;
      pause(kit.saver.paused);
      // The words are for the copy that is in the Kit.
      const id = heldId(nowRow(kit, row), items);
      sign(kit.marks.get(id) || "out");
      say(viewOf(kit, id));
    }
    // The cell that had the focus went: on to the next one.
    if (at >= 0 && !grid.contains(buttons[at])) {
      const next = [...buttons.slice(at), ...buttons.slice(0, at).reverse()].find((node) => grid.contains(node));
      (next || all).focus({ preventScroll: true });
    }
    stackCue(stack, was.size, shown.size);
    names.forEach((fn) => fn());
    foot.update();
  };
  update();
  return { grid, foot: foot.node, update };
}

// Draw the build screen of `kit` in `main`; `instead`: nodes that stand in the place of the rows
// (a question, or why there are none). A shared Kit keeps its foot with no rows too, and so does one with a
// line about another gist, but not under a question (`asks`).
export function drawBuilder(main, kit, instead = null, asks = false) {
  if (!kit.built) kit.built = { head: headNodes(kit), said: saidNodes(kit), rows: null, grid: null, foot: null, update: null };
  const { built } = kit;
  built.head.update();
  main.append(...built.head.nodes);
  if (instead) {
    closeRow(kit);
    main.append(...instead);
  } else if (!kit.groups) main.append(emptyRows());
  else {
    const { kept, picked } = kit.session;
    kit.drawn = placeKept(withPicks(kit.groups, kit.drawn, picked), kept, picked);
    const rows = JSON.stringify(kit.drawn);
    if (rows !== built.rows) Object.assign(built, { rows, ...bodyNodes(kit) });
    if (kit.drawn.length) main.append(built.grid, built.foot);
    else main.append(el("p", "muted", NO_ITEMS));
  }
  if ((kit.saver.saved || kit.saver.said.stray) && built.foot && !asks) main.append(built.foot);
}

// The items, the answer or a wait changed: show it on the nodes that are there.
export function updateBuilder(kit) {
  if (!kit.built) return;
  kit.built.head.update();
  if (kit.built.update) kit.built.update();
  updateRow(kit);
}

// The session's view (kit-share.js shareSession `show`), kept and shown.
export function showView(kit, view) {
  kit.view = view;
  if (["doc", "none", "failed"].includes(view.state)) kit.last = view;
  updateBuilder(kit);
}
