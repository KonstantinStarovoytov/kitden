// The Kits page's build screen: the client's plugins and skills on the left, the Kit on the right,
// drawn as the Library's comparison (library-mirror.js). A plus puts its item in the Kit, a second
// press takes it out; a group's button and Select all do it for their rows. The server is asked for
// the Kit's file after each change (kit-build.js quietAsk): a picked row then says what goes in, and
// Download saves the file.
//
// The page (kits-page.js) owns the Kit and gives it here:
// `kit`: { client, session (kit-share.js shareSession), quiet (quietAsk), groups (kit-build.js
//   Group[], or null while they are read), said (what the foot says of the last press), leave()
//   (back to the shelf), clear() (drop the Kit), view (the session's last view; null once a change
//   made it old), last (the last answer; it stays on screen, its buttons off, while a new one is
//   out), drawn, built }.
// `drawn` and `built` are this file's own: the groups on screen, and the nodes, made once and put
// back at each draw. The rows are made again only for other rows, so a pick, an answer or a redraw
// loses no focus and stops no arrow on its way.
import { button, el, icon } from "./dom.js";
import {
  DOWNLOAD, FROM_GITHUB, githubNotice, INCLUDE_FILES, NAME_LABEL, nameProblem, nameWords, NO_ITEMS, saveKit,
} from "./kit-share.js";
import { KIT_WORDS, rowButton } from "./kit-draft.js";
import { buildLine, bulkPress, fullWords, keepCopies, rowPicks, rowView } from "./kit-build.js";
import { stackCue, stackMark } from "./kit-stack.js";
import { switchNode } from "./details.js";
import { KIND_ICONS, TRY_AGAIN } from "./kits.js";
import { arrow, cell } from "./library-mirror.js";
import { CLIENT_NAMES, mark } from "./parts.js";
import { STATE_WORDS } from "./words.js";

export const NEW_KIT = "New Kit";

// A control that takes no press now. Never :disabled: it would lose the focus.
const turnOff = (node, off) => (off ? node.setAttribute("aria-disabled", "true") : node.removeAttribute("aria-disabled"));
const write = (node, words) => { if (node.textContent !== words) node.textContent = words; };

// A change the file on screen does not hold: ask again soon.
function askAgain(kit) {
  kit.view = null;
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
  name.placeholder = NEW_KIT;
  name.setAttribute("aria-label", NAME_LABEL);
  name.dataset.focus = "kits:name";
  const fit = () => { name.size = Math.max(8, name.value.length + 1); };
  name.addEventListener("input", fit);
  name.addEventListener("change", () => {
    if (session.setName(name.value)) askAgain(kit);
    else updateBuilder(kit);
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
// copy, or for none that can go in (`held`: the row says why), stays on that row, under the pick's
// key: it keeps the focus. One with no row (gone since `before`, the groups on screen) stays in its
// old place: `gone`.
function withPicks(found, before, picked) {
  const groups = keepCopies(found, before).map((group) => ({ ...group, rows: group.rows.map((row) => {
    const picks = rowPicks(row, picked);
    return !picks.length || picks.includes(row.id) ? row : { ...row, key: `${group.id}:${picks[0]}`, held: !row.id };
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
      for (const lost of gone(row)) {
        group.rows.splice(place, 0, { ...row, key: `${id}:${lost}`, id: lost, copies: [], why: null, bulk: false, held: false, gone: true });
      }
    });
  });
  return out;
}

// One row of the grid: { nodes, set, say }. `set(on, animate)` shows whether its item is in the
// Kit; null for a row that cannot go in. `say(rowView)` writes what the answer says of it, in a line
// that is always there, so nothing under it moves. A `held` row keeps its own why there, and once
// its pick is out nothing can go in: it has no cell in the Kit.
function mirrorRow({ key, id, kind, name, why, gone, held }, on, press) {
  const item = { name };
  const note = why ? el("p", "note mirror-note", why) : null;
  const source = gone ? el("span") : cell(item, KIND_ICONS[kind]);
  if (!id && !held) return { nodes: [source, el("span"), el("span"), ...(note ? [note] : [])], set: null };
  const link = gone ? null : arrow(true);
  const target = cell(item, KIND_ICONS[kind], "button");
  target.type = "button";
  target.dataset.focus = `kits:row:${key}`;
  target.setAttribute("aria-label", `Add ${name} to Kit`);
  target.append(icon("plus", 15, "mirror-plus"));
  target.addEventListener("click", press);
  const words = el("span", "kit-row-words");
  words.dataset.focus = `kits:more:${key}`;
  const under = el("div", "kit-row-note");
  under.append(...(note ? [note] : []), words);
  const set = (now, animate) => {
    if (held && !now) {
      link.node.replaceWith(el("span"));
      target.replaceWith(el("span"));
      return;
    }
    target.setAttribute("aria-pressed", String(now));
    if (note && !held) note.classList.toggle("off", now);
    if (link) link.set(now, animate);
  };
  const say = (view) => {
    if (held) return;
    const now = gone ? { state: "left", words: STATE_WORDS.missing } : view;
    words.dataset.state = now.state;
    if (words.textContent === now.words) return;
    words.textContent = now.words;
    words.title = now.words;
  };
  set(on, false);
  return { nodes: [source, link ? link.node : el("span"), target, under], set, say };
}

// The foot: what an answer needs from the person (the server's words with Try again or Clear Kit,
// the download from GitHub), then `all`, the count line, Include files and Download.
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
  const filesLabel = el("label", "kit-files-switch");
  filesLabel.append(files, INCLUDE_FILES);
  const ready = () => session.kit !== null && !quiet.waiting;
  const download = button(DOWNLOAD, () => {
    // A name the rule refuses names no file.
    if (ready()) saveKit(session.kit, nameProblem(session.name) ? "" : session.name);
  }, "btn primary");
  download.prepend(icon("download", 14));
  download.dataset.focus = "kits:download";
  const row = el("div", "kit-foot-row");
  row.append(all, line, filesLabel, download);
  const node = el("div", "kit-build-foot");
  node.append(asks, row);

  const update = () => {
    const picked = session.picked;
    const shown = picked.length ? kit.last : null;
    const failed = Boolean(shown) && shown.state === "failed";
    // The project or client may be gone (404, 409): asking again cannot help.
    const lost = failed && Boolean(shown.lost || shown.again === false);
    const copies = ((shown && shown.excluded) || []).filter((left) => left.download && picked.includes(left.item)).length;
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
    files.setAttribute("aria-checked", String(session.files));
    write(line, kit.said || buildLine(kit.view));
    // A button that did its work and went leaves the focus in the foot.
    if (node.contains(had) && had.closest("[hidden]")) (lost ? clear : download).focus({ preventScroll: true });
  };
  return { node, update };
}

// The grid and the foot for the Kit's groups, and `update()`: what changed in the picks or in the
// answer, shown.
function bodyNodes(kit) {
  const { client, drawn: groups, session } = kit;
  let shown = new Set(session.picked);
  const stack = stackMark(shown.size);

  const one = (row) => {
    const { id, kind, name } = row;
    const picks = rowPicks(row, session.picked);
    if (picks.length) for (const pick of picks) session.remove(pick);
    else if (!session.addMany([{ id, kind, name }])) {
      kit.said = fullWords(session.picked) || "";
      return updateBuilder(kit);
    }
    kit.said = "";
    return askAgain(kit);
  };
  const many = (rows) => {
    const { add, remove, room } = bulkPress(rows, session.picked);
    kit.said = room || "";
    if (room) return updateBuilder(kit);
    if (add.length) session.addMany(add);
    for (const id of remove) session.remove(id);
    return askAgain(kit);
  };
  const canBulk = (rows) => rows.some((row) => row.bulk);
  const allIn = (rows) => {
    const { add, room } = bulkPress(rows, [...shown]);
    return !add.length && !room;
  };

  const grid = el("div", "mirror kit-mirror");
  grid.append(...columnHeads(client, stack));
  // An item in two groups has a row in each.
  const drawnRows = [];
  const inKit = (row, picked) => rowPicks(row, [...picked]).length > 0;
  // What says whether all of some rows are in: the group buttons and Select all.
  const names = [];
  for (const group of groups) {
    const head = el("div", "mirror-group");
    head.append(el("h2", null, group.label));
    if (canBulk(group.rows)) {
      const press = rowButton(group.label, false, false, () => many(group.rows));
      press.dataset.focus = `kits:group:${group.id}`;
      names.push(() => {
        const on = allIn(group.rows);
        press.classList.toggle("on", on);
        press.setAttribute("aria-pressed", String(on));
        press.setAttribute("aria-label", `${on ? "Remove" : "Add"} ${group.label} ${on ? "from" : "to"} Kit`);
      });
      head.append(press);
    }
    grid.append(head);
    for (const row of group.rows) {
      const made = mirrorRow(row, inKit(row, shown), () => one(row));
      grid.append(...made.nodes);
      if (made.set) drawnRows.push({ row, ...made });
    }
  }

  const every = groups.flatMap((group) => group.rows);
  // Clear selection takes every pick out, also one no bulk press adds.
  const clears = () => shown.size > 0 && allIn(every);
  const all = button("", () => {
    if (!clears()) return many(every);
    kit.said = "";
    session.clear();
    return askAgain(kit);
  }, "btn ghost small");
  all.dataset.focus = "kits:all";
  names.push(() => {
    write(all, clears() ? "Clear selection" : "Select all");
    all.hidden = !canBulk(every) && !shown.size;
  });
  const foot = footNodes(kit, all);

  const update = () => {
    const was = shown;
    const picked = session.picked;
    shown = new Set(picked);
    const buttons = [...grid.querySelectorAll("button")];
    const at = buttons.indexOf(document.activeElement);
    for (const { row, set, say } of drawnRows) {
      const picks = rowPicks(row, picked);
      const now = picks.length > 0;
      if (inKit(row, was) !== now) set(now, true);
      // The server's words are for the copy that is in the Kit.
      say(rowView(now && !picks.includes(row.id) ? picks[0] : row.id, picked, kit.view));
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
  return { body: groups.length ? [grid, foot.node] : [el("p", "muted", NO_ITEMS)], update };
}

// Draw the build screen of `kit` in `main`; `instead`: nodes that stand in the place of the rows
// (a question, or why there are none).
export function drawBuilder(main, kit, instead = null) {
  if (!kit.built) kit.built = { head: headNodes(kit), rows: null, body: null, update: null };
  const { built } = kit;
  main.append(...built.head.nodes);
  if (instead) main.append(...instead);
  else if (!kit.groups) main.append(emptyRows());
  else {
    kit.drawn = withPicks(kit.groups, kit.drawn, kit.session.picked);
    const rows = JSON.stringify(kit.drawn);
    if (rows !== built.rows) Object.assign(built, { rows, ...bodyNodes(kit) });
    main.append(...built.body);
  }
}

// The picks, the answer or a wait changed: show it on the nodes that are there.
export function updateBuilder(kit) {
  if (!kit.built) return;
  kit.built.head.update();
  if (kit.built.update) kit.built.update();
}

// The session's view (kit-share.js shareSession `show`), kept and shown.
export function showView(kit, view) {
  kit.view = view;
  if (["doc", "none", "failed"].includes(view.state)) kit.last = view;
  updateBuilder(kit);
}
