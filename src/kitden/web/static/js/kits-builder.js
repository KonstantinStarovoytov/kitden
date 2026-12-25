// The Kits page's build screen: the client's plugins and skills on the left, the Kit on the right,
// drawn as the Library's comparison (library-mirror.js). A plus puts its item in the Kit, a second
// press takes it out; a group's button and Select all do it for their rows. The server is asked for
// the Kit's file after each change (kit-build.js quietAsk): a picked row then says what goes in, and
// Download saves the file, Share link puts it in a gist. A picked row's words open its Details
// (kits-details.js); one left out because its source is unknown has Choose a public copy… too.
// An item kept as it was shared stands on the row of its name, or under Kept from this Kit
// (kit-build.js placeKept); a press on it takes out that item only.
//
// The page (kits-page.js) owns the Kit and gives it here:
// `kit`: { client, session (kit-share.js shareSession), quiet (quietAsk), groups (kit-build.js
//   Group[], or null while they are read), said (what the foot says of the last press), leave()
//   (back to the shelf), clear() (drop the Kit), view (the session's last view; null once a change
//   made it old), last (the last answer; it stays on screen, its buttons off, while a new one is
//   out), linker (kit-share.js linkSession, for the file on screen), outcome (its linkPart), shown
//   (the Details open, or null), marks (each item's mark, by its id: kit-build.js rowMark), differs
//   (how this computer's copy differs from a kept item, by its id: kit-build.js differsWords), drawn,
//   built }.
// `drawn` and `built` are this file's own: the groups on screen, and the nodes, made once and put
// back at each draw. The rows are made again only for other rows, so a pick, an answer or a redraw
// loses no focus and stops no arrow on its way.
import { $, button, el, icon, reportError, withFocusKey } from "./dom.js";
import {
  CHOOSE_COPY, clearFoot, DOWNLOAD, FROM_GITHUB, githubNotice, INCLUDE_FILES, INCLUDE_NEW, LINK_FACT, linkSharing, NAME_LABEL, nameWords, NO_ITEMS,
  NO_NAME, saveKit, SHARE_LINK, usableName,
} from "./kit-share.js";
import { KIT_WORDS, rowButton } from "./kit-draft.js";
import { buildLine, bulkPress, bulkRows, current, fullWords, isKept, keepCopies, keptView, noFile, offersCopy, placeKept, rowMark, rowPicks, rowView } from "./kit-build.js";
import { stackCue, stackMark } from "./kit-stack.js";
import { chooseCopy, closeRow, openRow, updateRow } from "./kits-details.js";
import { switchNode } from "./details.js";
import { KIND_ICONS, SCAN_FAILED, TRY_AGAIN } from "./kits.js";
import { arrow, cell } from "./library-mirror.js";
import { CLIENT_NAMES, mark } from "./parts.js";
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
  kit.linker.reset();
  kit.quiet.touch();
  updateBuilder(kit);
}

// The way back, and the title: the Kit's name, edited in place, with why it cannot be used under it.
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
    // The file may stand, but a link made for it has the old name.
    if (session.named !== was) kit.linker.reset();
    // An ask that waits goes on waiting while the person types.
    if (kit.quiet.waiting) kit.quiet.touch();
    return updateBuilder(kit);
  });
  const title = el("h1");
  title.append(name);
  const head = el("div", "page-head kits-head kits-name");
  head.append(title);
  const why = el("p", "kits-name-why");
  why.setAttribute("aria-live", "polite");
  const update = () => {
    if (document.activeElement !== name && name.value !== session.name) name.value = session.name;
    fit();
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

// What `view` says of `item`, with the Kit as it is now: keptView for a kept item that is in, else
// rowView.
function viewOf(kit, item, view = kit.view) {
  const { items, kept, blocked } = kit.session;
  if (!isKept(item) || !items.includes(item)) return rowView(item, items, view);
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

// The kept item that the control with the focus key `key` is for: { item, part, row }, `part` "row" or
// "more"; null when it is for none. And the focus key of that control where the item stands now: on
// the same row, when it is still there.
export function keptAt(kit, key) {
  const [, part, row] = /^kits:(row|more):(.+)$/.exec(key || "") || [];
  const held = (kit.drawn || []).flatMap((group) => group.rows).find((one) => one.key === row);
  const item = held && [held.id, ...held.copies].find(isKept);
  return item ? { item, part, row } : null;
}
export function keptKey(kit, { item, part, row }) {
  const rows = kit.drawn.flatMap((group) => group.rows).filter((one) => one.id === item || one.copies.includes(item));
  const to = rows.find((one) => one.key === row) || rows[0];
  return to ? `kits:${part}:${to.key}` : null;
}

// One row of the grid: { nodes, set, sign, say }. `set(on)` shows whether its item is in the Kit;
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
  set(on);
  return { nodes: [source, middle, target, under], set, sign, say };
}

// The foot: what an answer needs from the person (the server's words with Try again or Clear Kit,
// the download from GitHub), what Share link said, then `all`, the count line, Include files, Share
// link and Download.
function footNodes(kit, all) {
  const { session, quiet } = kit;
  // The last answer speaks for the Kit as it is now.
  const live = () => Boolean(kit.last) && kit.view === kit.last && !kit.last.stale && !quiet.waiting;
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
    session.setFiles(!session.files);
    askAgain(kit);
  }, null, INCLUDE_FILES);
  files.dataset.focus = "kits:files";
  const filesWords = el("span", null, INCLUDE_FILES);
  const filesLabel = el("label", "kit-files-switch");
  filesLabel.append(files, filesWords);
  const ready = () => session.kit !== null && !quiet.waiting;
  const canShare = () => ready() && session.nameOk;
  // A button that acts on the file. A mouse press takes only the file and the name that were there when
  // the button went down: others came under the press, unseen. A press by keys has no `detail`.
  const fileButton = (label, act, className, can = ready) => {
    let down = null;
    const node = button(label, (event) => {
      if (can() && (!event.detail || (down && session.kit === down.kit && session.named === down.name))) act();
    }, className);
    node.addEventListener("pointerdown", () => { down = can() ? { kit: session.kit, name: session.named } : null; });
    return node;
  };
  // A name the rule refuses names no file.
  const download = fileButton(DOWNLOAD, () => saveKit(session.kit, usableName(session.name)), "btn primary");
  download.prepend(icon("download", 14));
  download.dataset.focus = "kits:download";
  // Not a promise: a button that waits is :disabled, and would lose the focus.
  const link = fileButton(SHARE_LINK, () => {
    if (!linkSharing()) kit.linker.press().catch(reportError);
  }, "btn", canShare);
  link.dataset.focus = "kits:link";
  const fact = el("p", "kit-label kit-link-fact", LINK_FACT);
  link.setAttribute("aria-describedby", named(fact));
  const row = el("div", "kit-foot-row");
  row.append(all, line, filesLabel, link, download, fact);
  const node = el("div", "kit-build-foot");
  node.append(asks, kit.outcome.node, row);

  // Share link is on as Download is, but not with a refused name. It is off while a press is out on
  // the page (linkSharing), also one of a Kit that went; when that ends it comes back.
  let out = null;
  const share = () => {
    const now = linkSharing();
    if (now && now !== out) now.then(share);
    out = now;
    link.hidden = fact.hidden = data.demo !== false;
    turnOff(link, !canShare() || Boolean(now));
    const works = Boolean(now) && kit.linker.asking;
    link.classList.toggle("busy", works);
    link.setAttribute("aria-busy", String(works));
  };

  const update = () => {
    const { items } = session;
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
    turnOff(download, !ready());
    share();
    files.setAttribute("aria-checked", String(session.files));
    const label = session.sharesFiles ? INCLUDE_NEW : INCLUDE_FILES;
    files.setAttribute("aria-label", label);
    write(filesWords, label);
    write(line, kit.said || (kit.view?.scanFailed ? SCAN_FAILED : buildLine(kit.view, items)));
    // A button that did its work and went leaves the focus in the foot.
    if (node.contains(had) && had.closest("[hidden]")) (lost ? clear : download).focus({ preventScroll: true });
  };
  return { node, update, share };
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
    const { id, kind, name } = row;
    const picks = rowPicks(row, session.items);
    if (picks.length) for (const pick of picks) session.remove(pick);
    else if (!session.addMany([{ id, kind, name }])) return refuse(fullWords(session.items) || "");
    return askAgain(kit);
  };
  const many = (rows) => {
    const { add, remove, room } = bulkPress(rows, session.items);
    if (room) return refuse(room);
    if (add.length) session.addMany(add);
    for (const id of remove) session.remove(id);
    return askAgain(kit);
  };
  const choose = (id, result) => {
    if (session.take(id, result)) askAgain(kit);
  };
  const more = (row) => {
    const id = heldId(row, session.items);
    if (!session.items.includes(id)) return;
    // A kept item has its own name: the row's may differ in case.
    const { kind, name } = session.kept.get(id) || row;
    openRow(kit, { id, kind, name, plugin: row.plugin, market: row.market }, { choose, look: (view) => viewOf(kit, id, view) });
  };
  // The row's own way to the catalog, for the copy its words are about now.
  const pick = (row) => {
    const id = heldId(row, session.items);
    if (kit.quiet.waiting || !offersCopy(viewOf(kit, id))) return;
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
  const canBulk = (rows) => bulkRows(rows, [...shown]).length > 0;
  const allIn = (rows) => {
    const { add, room } = bulkPress(rows, [...shown]);
    return !add.length && !room;
  };

  const grid = el("div", "mirror kit-mirror");
  grid.append(...columnHeads(client, stack));
  // An item in two groups has a row in each.
  const drawnRows = [];
  const inKit = (row, items) => rowPicks(row, [...items]).length > 0;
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
        press.classList.toggle("on", on);
        press.setAttribute("aria-label", `${on ? "Remove" : "Add"} ${group.label} ${on ? "from" : "to"} Kit`);
      });
      head.append(press);
    }
    grid.append(head);
    for (const row of group.rows) {
      const made = mirrorRow(row, inKit(row, shown), { press: () => one(row), more: () => more(row), pick: () => pick(row), heading });
      grid.append(...made.nodes);
      if (made.set) drawnRows.push({ row, ...made });
    }
  }

  const every = groups.flatMap((group) => group.rows);
  // Clear selection takes every pick out, also one no bulk press adds. Kept items stay.
  const picks = () => [...shown].filter((id) => !isKept(id)).length;
  const clears = () => picks() > 0 && allIn(every);
  const all = button("", () => {
    if (!clears()) return many(every);
    session.clear();
    return askAgain(kit);
  }, "btn ghost small");
  all.dataset.focus = "kits:all";
  names.push(() => {
    const clear = picks() < shown.size ? "Clear local picks" : "Clear selection";
    write(all, clears() ? clear : "Select all");
    all.hidden = !canBulk(every) && !picks();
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
    for (const { row, set, sign, say } of drawnRows) {
      const now = inKit(row, items);
      if (inKit(row, was) !== now) set(now);
      // The words are for the copy that is in the Kit.
      const id = heldId(row, items);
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
  return { body: groups.length ? [grid, foot.node] : [el("p", "muted", NO_ITEMS)], update, share: foot.share };
}

// Draw the build screen of `kit` in `main`; `instead`: nodes that stand in the place of the rows
// (a question, or why there are none).
export function drawBuilder(main, kit, instead = null) {
  if (!kit.built) kit.built = { head: headNodes(kit), rows: null, body: null, update: null, share: null };
  const { built } = kit;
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
    main.append(...built.body);
  }
}

// The items, the answer or a wait changed: show it on the nodes that are there.
export function updateBuilder(kit) {
  if (!kit.built) return;
  kit.built.head.update();
  if (kit.built.update) kit.built.update();
  updateRow(kit);
}

// What Share link says (kit-share.js linkSession `show`).
export function showLink(kit, view) {
  kit.outcome.show(view);
  if (kit.built && kit.built.share) kit.built.share();
}

// The session's view (kit-share.js shareSession `show`), kept and shown. A link made for the view
// before is not copied any more.
export function showView(kit, view) {
  kit.view = view;
  kit.linker.reset();
  if (["doc", "none", "failed"].includes(view.state)) kit.last = view;
  updateBuilder(kit);
}
