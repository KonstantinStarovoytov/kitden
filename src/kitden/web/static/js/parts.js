// Small parts shared by every place: sockets, client marks, flags, loading and error states.
import { $, busyWhile, button, byKeys, el, icon, joinWords, plural, reportError, secretsWord, shortPath } from "./dom.js";
import { animateTo, D, reducedMotion, rise, rollTo } from "./motion.js";
import { gatewayWords, OTHER_FOLDERS, possessive, SKILL_STATE_WORDS, STATE_WORDS, WAITING, waitsAs } from "./words.js";

// The page's words for a state live in words.js; the other modules take them from here too.
export { gatewayWords, possessive, SKILL_STATE_WORDS, STATE_WORDS, WAITING, waitsAs };

// The shared baseline: the picker's first choice, and the scope of what is set for every project.
export const ALL_PROJECTS = "All projects";
// A picked project that left the list: it stays picked, and the place says this instead.
export const GONE_PROJECT = "This project is no longer on the list.";

// A folder's name, the last part of its path, as the picker and Details say it; "/" stays "/".
export const folderName = (path) => (path ? path.split("/").filter(Boolean).pop() || path : "");

// Actions whose title names its place already, or has none: no place words are added.
export const PLACE_IN_TITLE = ["gateway.rule", "gateway.rules", "gateway.strict", "project.align", "setup_server.register", "setup_server.update", "setup_server.enable", "client.disconnect", "gateway.move_out", "gateway.remove", "gateway.keychain", "gateway.add", "gateway.sign_in"];

// Where a change's steps go (`target`, from the server), as a title ends: " in website",
// " for all projects", " for all projects except website" (that project's own definition wins
// there), or "" when they go to several places. `folder`: the project's name.
export function targetWords(target, folder = folderName(target && target.project)) {
  if (!target) return "";
  if (target.scope === "project") return ` in ${folder}`;
  if (target.scope === "others") return ` for all projects except ${folder}`;
  return target.scope === "all" ? " for all projects" : "";
}
// The project menu ---------------------------------------------------------------------------

export const FIND_PROJECT = "Find a project…";

// The menu's rows: "All projects" first and always there, then each project by its folder name
// (no path), narrowed by `text`. A project with something of its own (`own`) is in the top part;
// the rest, and every gone folder, are `other`: the menu draws them under OTHER_FOLDERS. The
// sub line says "Folder missing", "in <parent>" when another row has the same name, or both.
// `count`: "3 own rules" when the project has rules of its own. A picked project that left the
// list stays as a row of its own, at the end of the top part, so the menu never shows All
// projects for it. `all: false` leaves All projects out (a panel that needs one real project).
export function menuItems(projects, picked, text = "", { all: withAll = true } = {}) {
  const find = text.trim().toLowerCase();
  const all = { id: "", name: ALL_PROJECTS, sub: "What applies in every project", count: null, picked: picked === "", other: false };
  const named = projects
    .map((p) => ({
      id: p.id,
      name: folderName(p.path),
      sub: [p.exists ? null : "Folder missing", p.parent ? `in ${p.parent}` : null].filter(Boolean).join(" · ") || null,
      count: p.own_rules ? plural(p.own_rules, "own rule", "own rules") : null,
      picked: p.id === picked,
      other: !p.own || p.exists === false,
    }))
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
  if (picked && !projects.some((p) => p.id === picked)) {
    named.push({ id: picked, name: "No longer on the list", sub: null, count: null, picked: true, other: false });
  }
  const shown = named.filter((item) => item.name.toLowerCase().includes(find));
  return [...(withAll ? [all] : []), ...shown.filter((item) => !item.other), ...shown.filter((item) => item.other)];
}

// The option an arrow, Home or End moves to from option `at` of `count` (-1: none yet), or null
// for any other key. It stops at the ends.
export function optionAfter(key, at, count) {
  if (!count) return null;
  if (key === "ArrowDown") return Math.min(at + 1, count - 1);
  if (key === "ArrowUp") return at < 0 ? count - 1 : Math.max(at - 1, 0);
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}

// The parts of one option row in the project menu: an icon (layers for
// All projects, a folder for a project), the name over its sub line, the count, and a check when
// `check` is set.
function optionParts(item, check = false) {
  const text = el("span", "where-tx");
  text.append(el("span", "where-label", item.name));
  if (item.sub) text.append(el("span", "where-sub", item.sub));
  const parts = [item.id ? icon("folder", 14) : icon("layers", 14), text];
  if (item.count) parts.push(el("span", "where-count", item.count));
  if (check) parts.push(icon("check", 14, "ic where-check"));
  return parts;
}

// The picker's button: a folder icon, "Project", the picked project's name and a chevron. The page
// draws it, switched off, before the project list is read; projectMenu draws it again after.
export function projectButton(label, prefix = "where") {
  const trigger = el("button", "where");
  trigger.id = prefix;
  trigger.type = "button";
  const name = el("span", "where-name", label);
  name.id = `${prefix}-picked`;
  trigger.append(icon("folder", 14), el("span", "where-word", "Project"), name, icon("chevron-down", 13, "ic where-caret"));
  // The label stays "Project"; the picked name is its description, so a screen reader hears both.
  for (const [key, value] of Object.entries({ "aria-label": "Project", "aria-haspopup": "listbox", "aria-expanded": "false", "aria-describedby": name.id })) {
    trigger.setAttribute(key, value);
  }
  return trigger;
}

// The project picker: its button and a menu under it with a find box and the options. Focus stays
// in the find box; the arrows move the active option, which `aria-activedescendant` names.
// `onPick(id)` hears the choice ("" is All projects). `from`: the name the button showed before a
// pick, so the new name rolls in from it. A second menu on the page (the List's Kit chooser) gives its own
// id `prefix`, and `all: false` to offer real projects only; with none picked its name is "—".
export function projectMenu(projects, picked, onPick, from = null, { prefix = "where", all = true } = {}) {
  const root = el("div", "where-pick");
  root.fading = null; // a promise while the menu fades out, so the page can draw the picker after
  const label = menuItems(projects, picked, "", { all }).find((item) => item.picked)?.name || STATE_WORDS.none;
  const trigger = projectButton(label, prefix);
  if (from && from !== label && !reducedMotion.matches) {
    const name = trigger.querySelector(".where-name");
    name.classList.add("roll");
    name.replaceChildren(el("span", null, from));
    rollTo(name, label);
  }

  const menu = el("div", "where-menu");
  menu.hidden = true;
  const list = el("div", "where-list");
  list.id = `${prefix}-list`;
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "Projects");
  const find = el("input", "where-find");
  find.type = "text";
  find.autocomplete = "off";
  find.spellcheck = false;
  for (const [key, value] of Object.entries({
    placeholder: FIND_PROJECT, "aria-label": FIND_PROJECT, role: "combobox", "aria-autocomplete": "list", "aria-controls": list.id, "aria-expanded": "true",
  })) find.setAttribute(key, value);
  menu.append(find, list);
  root.append(trigger, menu);

  let shown = [];
  let options = []; // the option nodes, in the order of `shown`: the heading is not one
  let active = -1;
  let isOpen = false;
  const row = (item, at) => {
    const node = el("div", "where-option");
    node.id = `${prefix}-option-${at}`;
    node.setAttribute("role", "option");
    node.setAttribute("aria-selected", String(item.picked));
    node.append(...optionParts(item, item.picked));
    node.addEventListener("click", () => pick(item));
    return node;
  };
  function mark(at) {
    active = at;
    options.forEach((node, i) => node.classList.toggle("active", i === at));
    const node = options[at];
    if (node) {
      find.setAttribute("aria-activedescendant", node.id);
      node.scrollIntoView({ block: "nearest" });
    } else {
      find.removeAttribute("aria-activedescendant");
    }
  }
  // Typed text makes the first match active (All projects stays first but is not a match), and
  // Enter has nothing to pick when none matches. With no text, the picked project is active.
  // OTHER_FOLDERS stands over the first other row: a label, not an option, so the keys and
  // `aria-activedescendant` pass it by.
  function draw() {
    shown = menuItems(projects, picked, find.value, { all });
    options = shown.map(row);
    const nodes = [...options];
    const first = shown.findIndex((item) => item.other);
    if (first >= 0) {
      const group = el("div", "where-group", OTHER_FOLDERS);
      group.setAttribute("role", "presentation");
      nodes.splice(first, 0, group);
    }
    list.replaceChildren(...nodes);
    const match = all ? 1 : 0; // All projects is first but is not a match
    mark(find.value.trim() ? (shown.length > match ? match : -1) : shown.findIndex((item) => item.picked));
  }
  // The menu shows first: a hidden list cannot scroll the picked project into view. The active
  // option has a ring only for a keyboard (`.keys`): opened by a key, or after an arrow.
  function open(keyed) {
    find.value = "";
    isOpen = true;
    menu.hidden = false;
    menu.classList.toggle("keys", keyed);
    // A fade-out that is still running ends here.
    for (const move of menu.getAnimations()) move.cancel();
    draw();
    trigger.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", outside);
    animateTo(menu, [{ opacity: 0, transform: "translateY(-8px) scale(.96)" }, { opacity: 1, transform: "none" }], { dur: 180 });
    // Its items rise together as it grows (mockup M6).
    rise([...list.children]);
    find.focus();
  }
  function close(back) {
    if (!isOpen) return;
    isOpen = false;
    trigger.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", outside);
    if (back) trigger.focus();
    fadeOut();
  }
  // The menu hides by time, not by the animation's end: a hidden tab may never finish one, and an
  // open in between cancels it. Only the latest fade hides the menu, and only if it is still closed.
  function fadeOut() {
    if (!D(140)) {
      menu.hidden = true;
      return;
    }
    animateTo(menu, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-4px) scale(.98)" }], { dur: 140, ease: "ease-in", fill: "forwards" });
    const fade = new Promise((resolve) => {
      setTimeout(() => {
        if (root.fading === fade) {
          root.fading = null;
          if (!isOpen) menu.hidden = true;
        }
        resolve();
      }, D(140));
    });
    root.fading = fade;
  }
  function outside(event) {
    if (!root.contains(event.target)) close(false);
  }
  function pick(item) {
    if (!isOpen) return;
    close(true);
    onPick(item.id);
  }

  // Enter or Space on the button is a click after a key (`byKeys`).
  trigger.addEventListener("click", () => (isOpen ? close(true) : open(byKeys())));
  trigger.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowDown") return;
    event.preventDefault();
    if (!isOpen) open(true);
  });
  find.addEventListener("input", draw);
  find.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      // Only the menu closes: Escape does not reach the page's own handler for Details.
      event.preventDefault();
      event.stopPropagation();
      close(true);
    } else if (event.key === "Tab") {
      close(false);
    } else if (event.key === "Enter") {
      event.preventDefault();
      event.stopPropagation();
      if (shown[active]) pick(shown[active]);
    } else {
      const to = optionAfter(event.key, active, shown.length);
      if (to === null) return;
      event.preventDefault();
      menu.classList.add("keys");
      mark(to);
    }
  });
  // A press on the list must not take focus from the find box, or the menu would close first.
  list.addEventListener("mousedown", (event) => event.preventDefault());
  return root;
}

// The chat menu -------------------------------------------------------------------------------

// How long the chat menu's read may take before its button shows it is busy: a quick read (a
// chat Kitden read before) never blinks; a first read on a home with many logs can take seconds.
const CHATS_BUSY = 300;

// A chat's icon in the menu, by who started it.
const CHAT_ICONS = { you: "message-square", agent: "bot", scheduled: "clock", sdk: "terminal", script: "terminal", project: "folder" };

// Context's chat menu, on the first window card: the card's tag ("Last chat · Nov 29 · in kitden")
// is its button, and the list of the client's recent chats opens under it, with the look of the
// project menu and no find box. Its name is the words it shows. `load()` gives the rows
// (/api/chats) and runs on each open: the menu opens once they are in. A read slow enough to
// notice (CHATS_BUSY) shows the button busy meanwhile; a read that fails leaves the menu shut and
// is reported as the page's other reads are. Focus sits on the list; the arrows, Home and End move the active row, which
// `aria-activedescendant` names; Enter or Space picks it. `onPick(id, isDefault)` hears the choice.
// `focus`: the button's `data-focus`, so the page can put focus back on it after a redraw. Compare
// with… is a second menu of the same kind: `id` keeps its list's ids apart, `name` names its list,
// `empty` is said in the menu when it lists no row, `className` is its button's look. The box's
// `openMenu(keyed)` opens it as a press does. `before()`, when given, runs first on each open; false
// keeps the menu shut (Check a new chat asks for a client or project first). A row with `icon: null`
// has none (Library's Task menu), and one with `count` says it at its end; a row with `line` has a
// line before it. `iconOnly`, an icon's name, makes the button that icon alone (14 px), with `label`
// as its title and spoken name, and the rows show no check (the Library map's filter).
export function chatMenu(label, load, picked, onPick, focus = null, { id = "chat", name = "Chats", empty = null, className = "chat-tag", before = null, iconOnly = null } = {}) {
  const root = el("span", "ctx-tagbox");
  const trigger = el("button", className);
  trigger.type = "button";
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");
  if (focus) trigger.dataset.focus = focus;
  if (iconOnly) {
    trigger.append(icon(iconOnly, 14));
    trigger.title = label;
    trigger.setAttribute("aria-label", label);
  } else {
    const words = el("span", null, label);
    trigger.append(words, icon("chevron-down", 12));
    // A label cut to "…" says the whole of it on hover.
    trigger.addEventListener("mouseenter", () => {
      if (words.scrollWidth > words.clientWidth) trigger.title = label;
      else trigger.removeAttribute("title");
    });
  }
  const menu = el("div", "where-menu no-find");
  menu.hidden = true;
  const list = el("div", "where-list");
  list.id = `${id}-list`;
  for (const [key, value] of Object.entries({ role: "listbox", "aria-label": name, tabindex: "-1" })) list.setAttribute(key, value);
  const note = empty ? el("p", "where-empty", empty) : null;
  if (note) {
    note.id = `${id}-empty`;
    note.hidden = true;
    menu.append(note);
  }
  menu.append(list);
  root.append(trigger, menu);

  let rows = [];
  let options = [];
  let active = -1;
  let isOpen = false;
  let loading = false;
  const row = (item, at) => {
    const node = el("div", "where-option");
    node.id = `${id}-option-${at}`;
    node.setAttribute("role", "option");
    node.setAttribute("aria-selected", String(item.id === picked));
    const text = el("span", "where-tx");
    text.append(el("span", "where-label", item.label));
    if (item.sub) text.append(el("span", "where-sub", item.sub));
    if (item.icon !== null) node.append(icon(CHAT_ICONS[item.kind] || "message-square", 14));
    node.append(text);
    if (item.count !== undefined) node.append(el("span", "where-count", String(item.count)));
    if (item.id === picked && !iconOnly) node.append(icon("check", 14, "ic where-check"));
    node.addEventListener("click", () => pick(item));
    return node;
  };
  // The rows, with a line before each row that asks for one: not an option, so the keys pass it by.
  const withLines = () => options.flatMap((node, at) => {
    if (!rows[at].line) return [node];
    const line = el("div", "where-line");
    line.setAttribute("role", "presentation");
    return [line, node];
  });
  function mark(at) {
    active = at;
    options.forEach((node, i) => node.classList.toggle("active", i === at));
    const node = options[at];
    if (node) {
      list.setAttribute("aria-activedescendant", node.id);
      node.scrollIntoView({ block: "nearest" });
    } else {
      list.removeAttribute("aria-activedescendant");
    }
  }
  // The rows are read first; a press while they are read does nothing more. A `load` that answers
  // null read rows for a choice that is no longer the current one: they are read again.
  async function open(keyed) {
    // A button busy with its own work (aria-disabled, so it keeps the focus) opens nothing.
    if (isOpen || loading || trigger.getAttribute("aria-disabled") === "true") return;
    if (before && !before()) return;
    loading = true;
    let got;
    try {
      got = await busyWhile(trigger, load(), CHATS_BUSY);
    } catch (error) {
      reportError(error);
      return;
    } finally {
      loading = false;
    }
    if (got === null) {
      open(keyed);
      return;
    }
    rows = got;
    isOpen = true;
    menu.hidden = false;
    menu.classList.toggle("keys", keyed);
    for (const move of menu.getAnimations()) move.cancel();
    options = rows.map(row);
    list.replaceChildren(...withLines());
    if (note) {
      note.hidden = rows.length > 0;
      if (note.hidden) list.removeAttribute("aria-describedby");
      else list.setAttribute("aria-describedby", note.id);
    }
    trigger.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", outside);
    animateTo(menu, [{ opacity: 0, transform: "translateY(-8px) scale(.96)" }, { opacity: 1, transform: "none" }], { dur: 180 });
    rise([...list.children]);
    list.focus();
    // With nothing picked (Compare with…) the first row is the active one.
    mark(picked === null ? 0 : rows.findIndex((item) => item.id === picked));
  }
  function close(back) {
    if (!isOpen) return;
    isOpen = false;
    trigger.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", outside);
    if (back) trigger.focus();
    if (!D(140)) {
      menu.hidden = true;
      return;
    }
    animateTo(menu, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-4px) scale(.98)" }], { dur: 140, ease: "ease-in", fill: "forwards" });
    setTimeout(() => { if (!isOpen) menu.hidden = true; }, D(140));
  }
  function outside(event) {
    if (!root.contains(event.target)) close(false);
  }
  function pick(item) {
    if (!isOpen) return;
    close(true);
    onPick(item.id, Boolean(item.default));
  }
  // Enter or Space on the button is a click after a key (`byKeys`).
  trigger.addEventListener("click", () => (isOpen ? close(true) : open(byKeys())));
  trigger.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowDown") return;
    event.preventDefault();
    open(true);
  });
  list.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      // Only the menu closes: Escape does not reach the page's own handler for Details.
      event.preventDefault();
      event.stopPropagation();
      close(true);
    } else if (event.key === "Tab") {
      close(false);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      event.stopPropagation();
      if (rows[active]) pick(rows[active]);
    } else {
      const to = optionAfter(event.key, active, rows.length);
      if (to === null) return;
      event.preventDefault();
      menu.classList.add("keys");
      mark(to);
    }
  });
  root.openMenu = open;
  return root;
}

// The scope line under a page head: the shared setup, or a project and how many of its rules
// differ from it. `folder` is the project's folder name, "" with All projects. `count` is the
// project's own rules on this page, null when Kitden could not read them. Kitden counts only
// the rules this page has, so none is "no rules of its own": the rest of the project's setup
// may still differ. A page that counts no rules (the Library's map) names only the project.
export function scopeText(folder, count) {
  if (!folder) return ALL_PROJECTS;
  if (count === undefined) return `Project ${folder}`;
  if (count === null) return `Project ${folder} · rules not known`;
  if (count > 0) return `Project ${folder} · ${plural(count, "rule differs", "rules differ")} from the shared setup`;
  return `Project ${folder} · no rules of its own`;
}

// The line under a page's lede when a project is picked: its folder and, on the Gateway, its own
// rules. Under All projects it would only repeat the top bar's project button: null.
export function scopeBar(folder, count) {
  if (!folder) return null;
  const bar = el("p", "scope-bar project");
  bar.append(icon("folder", 14), el("span", null, scopeText(folder, count)));
  return bar;
}

// The line at the bottom of the page (`.hint-line`, found by its id): an info icon and a few
// words. The words change at once; empty words hide the line. A hint shows its words the first
// time a place draws it (drawn again there it stays open), then stays behind its "i"
// (`folded`): a button whose hover and focus show the words, and whose name is the words for a
// screen reader. This browser keeps the hints seen.
const SEEN_HINTS = "kitden-hints-seen";
const openNow = new Set();
function seenHints() {
  try {
    const seen = JSON.parse(localStorage.getItem(SEEN_HINTS) || "[]");
    return Array.isArray(seen) ? seen : [];
  } catch {
    return [];
  }
}
function foldsNow(text) {
  if (openNow.has(text)) return false;
  const seen = seenHints();
  if (seen.includes(text)) return true;
  openNow.add(text);
  try { localStorage.setItem(SEEN_HINTS, JSON.stringify([...seen, text].slice(-40))); } catch { /* private window */ }
  return false;
}
// Another place opens: the hints shown open so far fold from now on (app.js, on a place change).
export function foldShownHints() {
  openNow.clear();
}
export function setHint(text, actions = []) {
  const line = document.getElementById("hint");
  line.replaceChildren();
  line.hidden = !text;
  // A hint with buttons (picked tools: "2 tools picked", Turn off, Clear) is about what you do
  // now: it never folds, and is not kept as seen.
  const folded = Boolean(text) && !actions.length && foldsNow(text);
  line.classList.toggle("folded", folded);
  if (folded) {
    const info = el("button", "hint-i");
    info.type = "button";
    info.setAttribute("aria-label", text);
    info.append(icon("info", 13));
    line.append(info, el("span", "hint-words", text));
  } else if (text) line.append(icon("info", 13), el("span", null, text));
  // Buttons the hint offers (picked tools: Turn off, Turn on, Clear) come after its words.
  if (text && actions.length) {
    const acts = el("span", "hint-acts");
    acts.append(...actions);
    line.append(acts);
  }
}

// A reason from the engine may name a file by its full path ("/Users/me/.cursor/mcp.json", or one
// under "~/"). The bar, the tool list and their spoken words name the file only ("mcp.json"); the
// full words stay on Changes. A folder in the path may hold a space or two ("Application
// Support"), a file name may not. A lone "/command" with no dot ("/mcp") is a command, not a path.
const PATH_IN_TEXT = /(^|[\s"'(`])(~?(?:\/[^/\s"'`)]+(?: [^/\s"'`).,;:~]+){0,2}(?=\/))*\/[^\s/"'`)]+)/g;
export function baseNames(text) {
  return String(text).replace(PATH_IN_TEXT, (whole, lead, path) => {
    if (/^\/[^/.~]+$/.test(path)) return whole;
    return lead + (path.split("/").filter(Boolean).at(-1) || path);
  });
}

// The twin of views/words.py ORIGIN_WORDS: the tag of a cell in a project view. "This project":
// the project's own settings decide the cell. "Only this project": only that project has the item.
export const ORIGIN_WORDS = { override: "This project", project: "Only this project" };
// Where a Kitden gateway rule's state comes from, as a tool's or a server's Details says it:
// the rule for all projects, the default, or a strict server's new tool that waits. A project's
// own rule and a parent folder's name the folder (originText).
export const TOOL_ORIGIN_WORDS = { global: ALL_PROJECTS, default: "On by default", strict: "New · waits" };

// The "Comes from" words of a rule (`origin`, and `origin_from` for a parent folder). `folder` is
// the picked project's folder name. Null for an origin Kitden does not name.
export function originText({ origin, origin_from }, folder) {
  if (origin === "project") return `This project · ${folder}`;
  if (origin === "parent") return `From ${origin_from}`;
  return TOOL_ORIGIN_WORDS[origin] || null;
}
// The twin of views/words.py ROUTE_WORDS: how a client gets an item, said in Details and hover
// text. "{}" is the client whose folder it is.
export const ROUTE_WORDS = {
  desktop: "from the Desktop app", kitden: "through the Kitden gateway", plugin: "from a plugin",
  folder: "through {}'s folder",
};
// The first scan's line: what is still read, and how much of the work is done (0 to 1). Before
// the page has its data it names the clients it reads; then the slow answers still checked.
export function scanLine(view) {
  if (!view || !view.steps || !view.steps.length) return null;
  const open = view.steps.filter((step) => !step.done);
  if (!open.length) return null;
  const share = (view.steps.length - open.length) / view.steps.length;
  const named = open.filter((step) => Boolean(step.later) === Boolean(view.ready)).map((step) => step.name);
  const words = named.length ? named : open.map((step) => step.name);
  return { text: `${view.ready ? "Still checking" : "Reading"} ${joinWords(words)}…`, share };
}

// The first scan's later steps that change what a Library tab shows, with the line that tab
// shows above its table while the step runs. The top bar says "Still checking …"; this line
// says what it means here, in other words. Only Codex's plugin list changes a tab (the
// marketplaces step only reads ahead).
const SOURCE_LINES = {
  "Codex plugins": { kind: "plugin", text: "Codex plugins are still being read, so Codex's column may change." },
};
export function sourceLines(progress, kind) {
  const steps = (progress && progress.steps) || [];
  return steps
    .filter((step) => step.later && !step.done && SOURCE_LINES[step.name] && SOURCE_LINES[step.name].kind === kind)
    .map((step) => SOURCE_LINES[step.name].text);
}

// With no client found: each client Kitden looks for (not one that is off) and the folder it checks,
// in client order.
export function lookFor(clients) {
  return shownClients(clients).map((id) => (clients || []).find((c) => c.id === id)).filter(Boolean)
    .map((c) => ({ name: c.display_name, where: shortPath((c.config_roots || [])[0]) }));
}

// A client's version, or what is known of it: while the versions are still read in the
// background, a found client says "Checking the version…", never a false "version unknown".
// A client that is not installed keeps its own word.
export function versionsOpen(progress) {
  const step = ((progress && progress.steps) || []).find((s) => s.name === "client versions");
  return Boolean(step && !step.done);
}
export function versionWords(version, progress, found) {
  if (version) return version;
  return found && versionsOpen(progress) ? "Checking the version…" : "version unknown";
}
// The versions step shows open for the first time, so a card drawn before it knew should say so.
export function versionsOpened(before, after) {
  return !versionsOpen(before) && versionsOpen(after);
}

// "kitden" is the Kitden gateway's settings file.
const CLIENT_MARKS = {
  claude_code: "CC", codex: "CX", cursor: "CU", claude_desktop_code_tab: "CD", kitden: "GW",
};
// Icon file names under /static/brand/clients. Codex and Cursor also ship a "-dark" version.
const CLIENT_ICONS = {
  claude_code: "claude", claude_desktop_code_tab: "claude", codex: "codex", cursor: "cursor",
};
const DARK_ICONS = new Set(["codex", "cursor"]);
export const CLIENT_ORDER = ["claude_code", "claude_desktop_code_tab", "codex", "cursor"];
// Sorts client ids in client order.
export const byClientOrder = (a, b) => CLIENT_ORDER.indexOf(a) - CLIENT_ORDER.indexOf(b);
// The clients Kitden writes and the Kitden gateway reaches, in client order.
export const WRITABLE = ["claude_code", "codex", "cursor"];
// The clients that are not off in Kitden (`clients`: the scan's list), in client order. A client
// that is only not installed stays; without the list all three stay.
export const shownClients = (clients) => WRITABLE.filter((id) => !(clients || []).some((c) => c.id === id && c.status === "off"));
// Clients whose own command line installs plugins. Cursor keeps its plugins in the account,
// and it loads Claude Code's plugins by itself when "Include Third-Party Plugins" is on.
export const INSTALLERS = ["claude_code", "codex"];
export const CLIENT_NAMES = {
  claude_code: "Claude Code", codex: "Codex", cursor: "Cursor",
  claude_desktop_code_tab: "Claude Desktop (Code tab)", kitden: "Kitden gateway",
};
// A checkbox: the real input, which keeps the keys and the screen reader, and the box drawn after
// it (.chk, with a check that springs in). CSS ticks the box from the input; both go in a label.
export function checkBox() {
  const input = el("input");
  input.type = "checkbox";
  const box = el("span", "chk");
  box.append(icon("check", 12));
  return [input, box];
}

// One client's checkbox in an Add form. Its name is the client's name (and the note after it),
// so a screen reader never says "on"; its value is the client id. `onChange` hears the new state.
export function clientCheck(client, checked, note, onChange) {
  const label = el("label");
  const [box, tick] = checkBox();
  box.value = client;
  box.checked = checked;
  box.setAttribute("aria-label", note ? `${CLIENT_NAMES[client]} · ${note}` : CLIENT_NAMES[client]);
  box.addEventListener("change", () => { if (onChange) onChange(box.checked); });
  label.append(box, tick, el("span", null, CLIENT_NAMES[client]));
  if (note) label.append(el("span", "muted", ` · ${note}`));
  return label;
}

// A move's steps that take an entry out of a client. The Kitden gateway's own steps and the
// kitden entry a move adds to a client are not servers.
const leavesClient = (s) => s.client !== "kitden" && s.name !== "kitden";

// The servers a move takes, each once.
export function movedNames(steps) {
  return [...new Set(steps.filter(leavesClient).map((s) => s.name))];
}

// A direct server, when no gateway here can take it: the Gateway page and Details say the same.
export const GATEWAY_NOTE = "Add the server in the gateway first, then remove its direct entry here.";

// The Kitden gateway reaches a client through the client's `kitden` entry, when that entry is
// on (`linked`); an entry that is there but off is `off`. A client without the entry is offered
// to set it up; an old entry is updated. `entries` is the answer of /api/setup-server; without
// it (`known` false) the card says nothing about who connects. The Gateway card, Overview and
// the Affects line of a move use it.
export function kitdenClients(entries) {
  const linked = [];
  const off = [];
  const setup = [];
  for (const entry of entries || []) {
    if (!WRITABLE.includes(entry.client)) continue;
    if (entry.state === "added") (entry.enabled === false ? off : linked).push(entry.client);
    const label = `Set up in ${CLIENT_NAMES[entry.client]}…`;
    if (entry.state === "missing") {
      setup.push({ client: entry.client, label, body: { action: "setup_server.register", targets: [{ client: entry.client }], params: {} } });
    } else if (entry.state === "old") {
      setup.push({ client: entry.client, label, body: { action: "setup_server.update", targets: [{ item: entry.item }], params: {} } });
    }
  }
  return { linked, setup, off, known: Boolean(entries) };
}

// `label` is what a screen reader hears for a dash: why nothing can be done, when known.
export function socket({ state, where, word, label, stale = false }) {
  // `stale`: kept from the last good read, drawn with a dashed dot.
  const node = el("span", stale ? `socket s-${state} stale` : `socket s-${state}`);
  if (state === "none") {
    node.append(el("span", "word faint", "—"));
    node.setAttribute("aria-label", label || "Not set up");
    return node;
  }
  const dot = el("span", "dot");
  dot.setAttribute("aria-hidden", "true");
  node.append(dot, el("span", "word", word || STATE_WORDS[state] || state));
  if (where) node.append(el("span", "tag", where));
  return node;
}

// Morph a socket to a new state: the words fade out, the new socket fades in, one ping.
// The socket is rebuilt, so "not set up" (no dot) and the other states swap cleanly.
// `next` takes what socket() takes, so a word or a dash's reason stays. With reduced motion the
// new words show at once.
export function morphSocket(node, next) {
  const still = reducedMotion.matches;
  const swap = () => {
    const fresh = socket(next);
    node.className = still ? fresh.className : `${fresh.className} pulse`;
    if (fresh.hasAttribute("aria-label")) node.setAttribute("aria-label", fresh.getAttribute("aria-label"));
    else node.removeAttribute("aria-label");
    // Keep the old dot when both have one, so its fill drains or fills instead of jumping.
    const oldDot = node.querySelector(".dot");
    const newDot = fresh.querySelector(".dot");
    if (oldDot && newDot) newDot.replaceWith(oldDot);
    const parts = [...fresh.childNodes];
    if (!still) parts.filter((p) => p.matches(".word, .tag")).forEach((p) => p.classList.add("swap"));
    node.replaceChildren(...parts);
    if (!still) requestAnimationFrame(() => node.querySelectorAll(".swap").forEach((t) => t.classList.remove("swap")));
  };
  if (still) { swap(); return; }
  node.querySelectorAll(".word, .tag").forEach((t) => t.classList.add("swap"));
  setTimeout(swap, 160);
}

// The Kitden house, the Kitden gateway's own mark (it keeps its colours). `look` is its class.
export function kitdenHouse(look = null) {
  const house = el("img", look);
  house.src = "/static/brand/kitden.svg";
  house.alt = "";
  return house;
}

export function mark(clientId) {
  const node = el("span", "mono-mark", CLIENT_MARKS[clientId] || "?");
  node.title = CLIENT_NAMES[clientId] || clientId;
  // The Kitden gateway's tile holds its house, as its block on the map does.
  if (clientId === "kitden") {
    node.className = "client-mark";
    node.dataset.icon = "kitden";
    node.replaceChildren(kitdenHouse());
    return node;
  }
  const icon = CLIENT_ICONS[clientId];
  if (icon) {
    // One rounded tile for every client; the vendor icon keeps its own colors.
    // Where the vendor offers a dark version, both are in the tile and CSS shows one.
    node.className = "client-mark";
    node.dataset.icon = icon;
    const image = (suffix, kind) => {
      const img = el("img", kind);
      img.src = `/static/brand/clients/${icon}${suffix}.png`;
      img.alt = "";
      img.width = 24;
      img.height = 24;
      img.addEventListener("error", () => {
        node.className = "mono-mark";
        node.textContent = CLIENT_MARKS[clientId] || "?";
      }, { once: true });
      return img;
    };
    node.replaceChildren(image("", "icon-light"));
    if (DARK_ICONS.has(icon)) {
      node.classList.add("has-dark");
      node.append(image("-dark", "icon-dark"));
    }
  }
  node.setAttribute("aria-hidden", "true");
  return node;
}

// "Applying 2 of 5" while a change with several steps runs; one step just says the verb.
export function stepText(verb, done, total) {
  return total > 1 ? `${verb} ${done} of ${total}` : `${verb}…`;
}

// The words of stepText cut around the step number ("Applying ", "2", " of 5"), so the number can
// roll on its own; null for words with no step number ("Applying…").
export function stepParts(text) {
  const found = /^(.* )(\d+)( of \d+)$/.exec(text);
  return found ? found.slice(1) : null;
}

export function flag({ text, level }) {
  return el("span", level === "warning" ? "flag" : "flag info", text);
}

// In `kitden demo`, a quiet flag after the wordmark; its hover text says what the sample is.
export function demoTag(about) {
  if (!about?.demo) return null;
  const tag = el("span", "flag info", "Demo");
  tag.setAttribute("title", "A sample setup in a temporary folder. Your own settings are not read or changed.");
  return tag;
}

// The end of a row that opens Details: a chevron for the eye, words for a screen reader.
export function opens() {
  const node = el("span", "opens");
  const chevron = el("span", null, "›");
  chevron.setAttribute("aria-hidden", "true");
  node.append(chevron, el("span", "sr-only", "Open details"));
  return node;
}

export function skeleton(kind = "card", count = 3) {
  const box = el("div");
  box.setAttribute("aria-busy", "true");
  box.setAttribute("aria-label", "Loading");
  for (let i = 0; i < count; i += 1) box.append(el("div", `skeleton ${kind}`));
  return box;
}

const CONTROLS = "button:not([disabled]), a[href], select, input, textarea, summary, [tabindex]:not([tabindex='-1'])";

// The page is drawn again after a Retry, so this button is gone. Focus goes to the new Retry
// when the read failed again, otherwise to the first control on the page.
export function banner(what, onRetry) {
  const node = el("div", "banner");
  node.setAttribute("role", "alert");
  node.append(el("span", null, `Could not load ${what}.`), button("Retry", async () => {
    await onRetry();
    const main = $("#main");
    if (!main || main.contains(document.activeElement)) return;
    (main.querySelector(".banner button") || main.querySelector(CONTROLS) || main).focus();
  }));
  return node;
}

// A quiet note in the page, or an error that stays until the next action.
export function callout(text, level = "warn") {
  const box = el("div", level === "error" ? "callout error" : "callout");
  box.setAttribute("role", level === "error" ? "alert" : "note");
  const icon = el("span", null, "⚠");
  icon.setAttribute("aria-hidden", "true");
  box.append(icon, el("span", null, text));
  return box;
}

// Above a page whose latest read failed: the page still shows the read from that time.
export function staleNote(time) {
  const clock = new Date(time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const node = el("div", "callout stale");
  node.setAttribute("role", "note");
  const icon = el("span", null, "⚠");
  icon.setAttribute("aria-hidden", "true");
  node.append(icon, el("span", null, `Could not refresh. Showing what Kitden read at ${clock}.`));
  return node;
}

const ACTION_WORDS = {
  "gateway.connect": "Added gateway",
  "gateway.switch": "Switched the gateway",
  "plugin.install": "Added",
  "marketplace.add": "Added marketplace",
  "skill.install": "Added skill",
  "plugin.skills": "Added",
  "mcp.remove_direct": "Removed",
  "plugin.enable": "Turned on",
  "plugin.disable": "Turned off",
  "plugin.remove": "Removed",
  "skill.remove": "Removed",
  "setup_server.register": "Connected to the gateway",
  "client.disconnect": "Disconnected from the gateway",
  "setup_server.update": "Updated Kitden",
  "setup_server.enable": "Turned on the kitden entry",
  "gateway.rule": "Changed the rule for",
  "gateway.strict": "Changed strict mode for",
  "gateway.rules": "Changed the rules for",
  "gateway.remove": "Removed",
  "gateway.put_back": "Put back",
  "gateway.move_out": "Moved out of the gateway",
  "mcp.add": "Added",
  "project.align": "Added missing items",
  "gateway.add": "Added",
  "skill.rule": "Changed how",
  "skill.limit": "Changed the skill list limit of",
};

// A Kitden gateway rule in words: "slow of echo in website", as the review's after line says
// it. `where` is the project's folder name, or null for all projects; `state` null removes the
// project's own rule. The review's title and the line after a change (the toast, the Changes page).
export function ruleText({ server, tool, state }, where) {
  const what = tool ? `${tool} of ${server}` : server;
  const place = where || "all projects";
  if (state === "on" || state === "off") return { title: `Turn ${state} ${what} in ${place}`, done: `Turned ${state} ${what} in ${place}` };
  // A removed rule: what the project then follows is in the review, not known when a line is read.
  return { title: `Remove the own setting for ${what} in ${place}`, done: `${what} in ${place}: own setting removed` };
}

// The batch switch in words: "Turn off 3 tools of github in website".
export function rulesText({ server, tools, state }, where) {
  const count = `${tools.length} ${tools.length === 1 ? "tool" : "tools"}`;
  const what = `${state} ${count} of ${server} in ${where || "all projects"}`;
  return { title: `Turn ${what}`, done: `Turned ${what}` };
}

// The strict switch in words: the review's title and the line after the change. It has no
// project rule, so it says it is for all projects, also in a project view.
export function strictText({ server, state }) {
  return { title: `Turn strict mode ${state} for ${server} in all projects`, done: `Turned strict mode ${state} for ${server} in all projects` };
}

// The clients a skill removal takes the skill from: those that read the folder and load no
// other copy. When every one of them keeps another copy, the words say "one copy" instead.
export function skillRemoval(steps) {
  const reached = [...new Set(steps.flatMap((s) => s.reaches || [s.client]))];
  const keeps = new Set(steps.flatMap((s) => s.keeps || []));
  const lose = reached.filter((c) => !keeps.has(c));
  const clients = (lose.length ? lose : reached).sort(byClientOrder);
  return { clients, oneCopy: !lose.length };
}

// The engine's error of a change that did not check out ends with this sentence only when
// everything was put back as it was.
export function allPutBack(error) {
  return (error || "").endsWith("The original settings were restored.");
}

// The badge of a change that did not check out.
export function failedWord(error) {
  return allPutBack(error) ? "Failed, put back" : "Failed";
}

// One line for a change log entry: what, which entries, which clients. Plugins go by their
// short name ("superpowers"); the review named the exact entry before Apply.
// A change whose backup or record keeps a secret says so on the Changes page.
export function backupNote(entry) {
  return entry.holds_secret ? "Its backup holds a secret. The backup stays on this computer." : null;
}

// A server moved out of the gateway: the server, then the client that got its entry (the other
// steps are the gateway's own settings).
function moveOutTitle(entry) {
  const into = entry.steps.filter((s) => s.client !== "kitden").map((s) => CLIENT_NAMES[s.client] || s.client);
  return `${ACTION_WORDS[entry.action]} · ${entry.steps[0].name} · ${into.join(", ")}`;
}

// A tray row's title is kept as it was written at Apply, in the imperative ("Turn off auth0 in
// Codex"). Changes says what was done, so the leading verb goes to the past ("Turned off auth0 in
// Codex"). The words are the verbs the titles start with (review.js, parts.js); a title that
// starts with another word (one that is in the past already) stays as it is, so old records read
// right too and no stored record is changed.
const PAST = [
  ["Turn off", "Turned off"], ["Turn on", "Turned on"], ["Sign out of", "Signed out of"], ["Sign in to", "Signed in to"],
  ["Disconnect", "Disconnected"], ["Connect", "Connected"], ["Update", "Updated"], ["Move", "Moved"], ["Remove", "Removed"],
  ["Replace", "Replaced"], ["Add", "Added"], ["Use", "Used"], ["Switch", "Switched"], ["Put", "Put"], ["Set", "Set"],
];
export function pastTitle(title) {
  const text = String(title || "");
  const [then, was] = PAST.find(([now]) => text.startsWith(`${now} `)) || [];
  return then ? `${was}${text.slice(then.length)}` : text;
}

export function changeTitle(entry) {
  // A change of several tray rows: the first row's title, in the past, and how many more (Details list each).
  if (entry.rows && entry.rows.length > 1) return `${pastTitle(entry.rows[0].title)} and ${entry.rows.length - 1} more`;
  // A tool rule names its tool, server, project and new state (the server adds them).
  if (entry.action === "gateway.rule" && entry.rule) return ruleText(entry.rule, entry.rule.project).done;
  // The strict switch: its first step is the server's mode; the others are its tools.
  if (entry.action === "gateway.strict" && entry.steps.length) return `${ACTION_WORDS[entry.action]} ${entry.steps[0].name} in all projects · Kitden gateway`;
  // The batch switch: its steps are the tools it changed.
  if (entry.action === "gateway.rules") return `${ACTION_WORDS[entry.action]} ${entry.steps.map((s) => s.name).join(", ")} · Kitden gateway`;
  if (entry.action === "gateway.move_out" && entry.steps.length) return moveOutTitle(entry);
  if (entry.action === "gateway.remove" && entry.steps.length) return `${ACTION_WORDS[entry.action]} ${entry.steps[0].name} from the Kitden gateway`;
  if (entry.action === "gateway.keychain" && entry.steps.length) return `Moved the secrets of ${entry.steps[0].name} to the ${secretsWord()}`;
  if (entry.action === "gateway.sign_in" && entry.steps.length) return `Signed in to ${entry.steps[0].name} again`;
  if (entry.action === "gateway.access" && entry.steps.length) return `Changed the access of ${entry.steps[0].name}`;
  // The skill list limit: the row's title says the share, in the past; a line without one names
  // the client.
  if (entry.action === "skill.limit") {
    const title = entry.rows && entry.rows.length ? entry.rows[0].title : "";
    return title ? pastTitle(title) : `${ACTION_WORDS[entry.action]} ${entry.steps.map((s) => CLIENT_NAMES[s.client] || s.client).join(", ")}`;
  }
  // An add's first step is the server's entry; a PATH step and Codex's timeouts may follow.
  if (entry.action === "gateway.add" && entry.steps.length) return `${ACTION_WORDS[entry.action]} ${entry.steps[0].name} to the Kitden gateway`;
  const move = entry.action === "gateway.move";
  const verb = move ? "Moved" : ACTION_WORDS[entry.action] || entry.action;
  const plugin = ["plugin.enable", "plugin.disable", "plugin.install", "plugin.remove", "skill.rule"].includes(entry.action);
  // The gateway's own step is not a client: the line names the clients the entry left. An
  // install's marketplace steps only make the plugin reachable: the line names the plugin.
  const steps = move
    ? entry.steps.filter(leavesClient)
    : entry.steps.filter((s) => entry.action !== "plugin.install" || s.name.includes("@"));
  const names = [...new Set(steps.map((s) => (plugin ? s.name.split("@")[0] : s.name)))];
  // A copied skill folder reaches every client that reads that folder.
  const reached = [...new Set(steps.flatMap((s) => s.reaches || [s.client]))];
  reached.sort(byClientOrder);
  const clients = reached.map((c) => CLIENT_NAMES[c] || c);
  // Where it went, as the review's title said it; a line from before Kitden kept it says none.
  const place = PLACE_IN_TITLE.includes(entry.action) ? "" : targetWords(entry.target);
  if (entry.action === "skill.remove") {
    const { clients: lose, oneCopy } = skillRemoval(steps);
    return `${verb}${oneCopy ? " one copy of" : ""} ${names.join(", ")}${place} · ${lose.map((c) => CLIENT_NAMES[c] || c).join(", ")}`;
  }
  // A skill rule turns a skill or a plugin off, or takes a project's own rule out.
  // Its tray row, when kept, says which way it went ("Turned off deploy for all projects").
  if (entry.action === "skill.rule" && entry.rows && entry.rows.length === 1 && pastTitle(entry.rows[0].title) !== entry.rows[0].title) return `${pastTitle(entry.rows[0].title)} · ${clients.join(", ")}`;
  if (entry.action === "skill.rule") return `${verb} ${names.join(", ")} loads${place} · ${clients.join(", ")}`;
  // A plugin's skills can be many; the line counts them, the change lists them.
  if (entry.action === "plugin.skills") return `${verb} ${plural(names.length, "skill", "skills")}${place} · ${clients.join(", ")}`;
  const whole = ["gateway.connect", "gateway.switch", "setup_server.register", "setup_server.update", "setup_server.enable", "client.disconnect", "project.align"].includes(entry.action);
  const what = whole ? "" : ` ${names.join(", ")}`;
  if (move) return `${verb}${what} into the Kitden gateway${place} · ${clients.join(", ")}`;
  return `${verb}${what}${place} · ${clients.join(", ")}`;
}

// How many lines a diff adds and removes: the summary says so before the diff is opened.
export function diffCounts(text) {
  let added = 0;
  let removed = 0;
  for (const line of String(text || "").split("\n")) {
    if (line.startsWith("+++") || line.startsWith("---")) continue;
    if (line.startsWith("+")) added += 1;
    else if (line.startsWith("-")) removed += 1;
  }
  return { added, removed };
}

// The restart notes of a change's steps, each once, under a heading. Null when none.
export function notesSection(heading, steps) {
  const notes = [...new Set(steps.map((s) => s.restart_note).filter(Boolean))];
  if (!notes.length) return null;
  const section = el("section");
  const list = el("ul", "checklist");
  for (const note of notes) list.append(el("li", null, note));
  section.append(el("h2", null, heading), list);
  return section;
}

