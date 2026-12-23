// The Kits page's screen for a Kit file that someone sent: the Kit on the left, the client on the
// right, drawn as the Library's comparison (library-mirror.js). Each row says what the server says
// of it (kits.js rowLook), in file order. A Missing skill has a plus: a press picks it, and the foot
// checks the picked ones, after a notice when that asks GitHub, and hands the checked ones to the
// preview tray, whose Apply writes them. The session (kits.js kitSession)
// holds the file's text, the picks and the results, and asks; nothing about the Kit is stored, and
// the file's own name is not read. A Kit opened by its link has the link's field and Open over the
// rows: the server reads the link from GitHub on Open, never before.
//
// The page (kits-page.js) owns the opened Kit and tells it of each read of the setup: its rows are old
// (faded) from the start of one until a comparison asked after it is in. It is { session, client (its
// own, not the shelf's), compared (the session's last comparison), view (its last check view),
// scanFailed (the last answer was made after a failed scan), awaits (a read of the setup began, and
// nothing was asked since), linked (the link's field shows), stop (hear the tray no more), nodes }.
// The nodes are made once and put back at each draw. A row is made again only when it differs
// (`nodes.parts`: the rows on screen).
import { IN_PREVIEW } from "./details.js";
import { $, button, el, icon, pageWaits, reportError, withFocusKey } from "./dom.js";
import { clearFoot } from "./kit-share.js";
import {
  CANCEL, canTick, CHECK, CHECKED, checkWords, clientPill, clientsHere, COMPARE_AGAIN, CONFIRM, fileInput, GITHUB_READ, kitBody, KIND_ICONS, KIND_WORDS, KIT_TITLE,
  kitSession, LINK_LABEL, linkReading, offersCheck, OPEN, readKitFile, refCount, refsBlock, REPLACE, resultBlock, rowLook, SCAN_FAILED, startProject,
} from "./kits.js";
import { arrow, cell } from "./library-mirror.js";
import { CLIENT_NAMES, mark } from "./parts.js";
import { afterPress, atPressStart, pressesOnce } from "./press.js";
import { data } from "./store.js";
import { keyFor, onTray, shownInTray } from "./tray.js";

// A control that takes no press now. Never :disabled: it would lose the focus.
const turnOff = (node, off) => (off ? node.setAttribute("aria-disabled", "true") : node.removeAttribute("aria-disabled"));
const write = (node, words) => { if (node.textContent !== words) node.textContent = words; };

// A Kit to show, with no file yet: `session.file(result)` gives it one, or, with `link` (a string, the
// field's first text), Open does. `leave()`: back to the shelf.
export function openedKit({ client, leave, link = null }) {
  const opened = { client, compared: null, view: null, scanFailed: false, awaits: false, linked: link !== null, stop: null, nodes: null };
  // What the session says is kept at once; a press under way delays only the drawing, which shows the
  // latest. The session gives `check` its view right after each comparison, so that one draws.
  const show = (compared) => {
    opened.compared = compared;
    const asks = compared.state === "loading";
    if (asks) opened.awaits = false;
    // A Kit that is compared again is still of the setup from before.
    if (!(asks && opened.session.held)) opened.scanFailed = Boolean(compared.scanFailed);
  };
  const check = (view) => {
    opened.view = view;
    draw(opened);
  };
  opened.session = kitSession({ show, check });
  opened.nodes = makeNodes(opened, leave, link);
  opened.stop = onTray(() => opened.session.refresh());
  opened.session.target({ project: startProject(), client }).catch(reportError);
  if (opened.linked) opened.session.edit(); // draws the screen with no Kit yet
  return opened;
}

const draw = (opened) => afterPress(() => update(opened));

// A button of the foot that acts on what is on screen. Its press counts only when nothing changed
// between its start and its click: a read, an answer or the tray may have put another state under
// it, unseen. A click with no start heard (a screen reader's) goes by the state it finds. A held key
// presses once, and so does a double click: the next step's button may stand in the same place.
// `act`'s promise is not given to button(), which would turn a slow one :disabled.
export function stepButton(opened, label, can, act, className) {
  const { session } = opened;
  const works = () => session.held && node.isConnected && !pageWaits() && session.project === startProject()
    && Boolean(opened.view) && can();
  const node = button(label, (event) => {
    const began = startedOn();
    if (event.detail > 1 || !works() || (began !== undefined && began !== opened.view)) return;
    Promise.resolve(act()).catch(reportError);
  }, className);
  const startedOn = atPressStart(node, () => (works() ? opened.view : null)); // null: it was off
  pressesOnce(node);
  return node;
}

// The Kit link's field, Open and by it the words that Open contacts GitHub. Open is off only while a
// link is read, also one that was dropped: one is read at a time.
function linkNodes({ session }, link) {
  const field = el("input");
  field.type = "text";
  field.inputMode = "url";
  field.autocomplete = "off";
  field.spellcheck = false;
  field.value = link;
  field.dataset.focus = "kits:link-field";
  field.addEventListener("input", () => session.edit());
  const label = el("label", "field grow");
  label.append(el("span", null, LINK_LABEL), field);
  const open = el("button", "btn primary", OPEN);
  open.type = "submit";
  open.dataset.focus = "kits:link-open";
  const notice = el("p", "muted", GITHUB_READ);
  notice.id = "kits-link-notice";
  open.setAttribute("aria-describedby", notice.id);
  const node = el("form", "form kits-link");
  node.append(label, open, notice);
  // A double click reads a link once, also when the first answer came between the clicks. A press that
  // began while Open was off reads nothing. Enter in the field clicks Open too: it is no part of an
  // earlier press on Open that ended elsewhere.
  const startedOn = atPressStart(open, () => open.getAttribute("aria-disabled") !== "true");
  field.addEventListener("keydown", () => { startedOn(); });
  open.addEventListener("click", (event) => { if (startedOn() === false || event.detail > 1) event.preventDefault(); });
  const showReading = () => {
    const out = linkReading();
    turnOff(open, Boolean(out));
    if (out) out.then(() => afterPress(showReading)).catch(reportError);
  };
  node.addEventListener("submit", (event) => {
    event.preventDefault();
    if (linkReading()) return;
    session.link(field.value).catch(reportError);
    showReading();
  });
  // Enter in the field and a press on Open: a held key reads a link once.
  pressesOnce(node);
  showReading();
  return { node, field };
}

// The Kit's client among those Kitden reads now (`here`).
function openedPill(opened) {
  const pill = clientPill({ client: opened.client, key: "kits-opened-client", focus: "kits:opened-client", pick: (id) => {
    opened.client = id;
    pill.take(id);
    opened.session.target({ client: id }).catch(reportError);
  } });
  return { ...pill, here: String(clientsHere()) };
}

// A client was turned on or off in Kitden: the choice lists the ones there are now. The Kit's own
// client stays, also when it went: the server says so, and the person picks another.
function followClients(opened) {
  const old = opened.nodes.pill;
  if (old.here === String(clientsHere())) return;
  const at = old.node.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
  const pill = openedPill(opened);
  opened.nodes.pill = pill;
  old.node.replaceWith(pill.node);
  pill.place();
  if (at) (withFocusKey(pill.node, at) || opened.nodes.replace).focus({ preventScroll: true });
}

function makeNodes(opened, leave, link) {
  const back = button("Kits", leave, "btn ghost small kits-back");
  back.prepend(icon("arrow-left", 14));
  back.dataset.focus = "kits:back";
  const title = el("h1", null, KIT_TITLE);
  const pill = openedPill(opened);
  // Once a file is read it is the source, not the link: the hidden field forgets it.
  const input = fileInput((file) => opened.session.pick(readKitFile(file), () => {
    opened.linked = false;
    if (byLink) byLink.field.value = "";
  }));
  // Not given ask's promise, which would turn the button off (dom.js button).
  const compare = button(COMPARE_AGAIN, () => { opened.session.ask().catch(reportError); }, "btn ghost small");
  compare.dataset.focus = "kits:compare";
  pressesOnce(compare);
  const replace = button(REPLACE, () => { input.click(); }, "btn ghost small");
  replace.dataset.focus = "kits:replace";
  pressesOnce(replace);
  const acts = el("div", "kits-opened-acts");
  acts.append(compare, replace, input, pill.node);
  const head = el("div", "page-head kits-head kits-opened-head");
  head.append(title, acts);
  const byLink = opened.linked ? linkNodes(opened, link) : null;
  const say = el("p", "muted kit-say kits-opened-say");
  say.setAttribute("aria-live", "polite");
  const kit = el("span", "mirror-client");
  kit.append(icon("layers"), "Kit");
  const theirs = el("span", "mirror-client");
  const heads = [kit, el("span"), theirs];
  const list = el("div", "kit-items");
  list.setAttribute("role", "list");
  list.setAttribute("aria-label", "Kit items");
  const grid = el("div", "mirror kit-mirror");
  const foot = footNodes(opened);
  // How much of the window's end the foot covers: a row reached by Tab stops above it (style.css).
  new ResizeObserver(() => grid.style.setProperty("--kit-foot", `${foot.node.offsetHeight}px`)).observe(foot.node);
  clearFoot(grid);
  return { back, head, title, compare, replace, pill, byLink, say, heads, theirs, list, grid, foot, client: null, parts: [], body: null };
}

// An icon that says something: `name` is its words for a screen reader and on hover.
function namedIcon(glyph, name, className, size) {
  const node = el("span", className);
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", name);
  node.title = name;
  node.append(icon(glyph, size));
  return node;
}

// The sign between two cells, or the warning mark in one: the server's status is its name.
const signNode = (glyph, status, warn) => namedIcon(glyph, status, warn ? "kit-sign warn" : "kit-sign");

// The Kit's own cell: its icon names the item's kind.
function kitCell(row, glyph) {
  const node = cell(row, glyph);
  node.firstChild.replaceWith(namedIcon(glyph, KIND_WORDS[row.kind] || row.kind, "kit-kind", 14));
  return node;
}

// One row: { key (what it was made from), row, node, plus, set }. `plus`: the button in the client's
// place, for a Missing skill; `set(on)` shows whether it is picked. Else both are null.
function rowPart({ session }, row, key) {
  const look = rowLook(row, data.demo === false);
  const warn = look.client === "warn" || look.sign === "equal-not";
  const glyph = KIND_ICONS[row.kind] || "file-text";
  const node = el("div", "kit-item");
  node.setAttribute("role", "listitem");
  node.dataset.kit = row.key;
  const part = { key, row, node, plus: null, set: null, on: false, found: null, state: null, block: null };
  if (look.client === "plus") {
    const link = arrow(true);
    const plus = cell(row, glyph, "button");
    plus.type = "button";
    plus.dataset.focus = `kits:want:${row.ordinal}`;
    plus.setAttribute("aria-label", `Add ${row.name} to ${CLIENT_NAMES[session.client] || session.client}`);
    plus.setAttribute("aria-pressed", "false");
    plus.append(icon("plus", 15, "mirror-plus"));
    // A read may cross the press: a pick only marks the row, and the session takes it while the
    // skill is Missing. The second click of a double click may be meant for the tray that stood here.
    const press = () => session.toggle(row.ordinal);
    plus.addEventListener("click", (event) => { if (event.detail < 2) press(); });
    pressesOnce(plus);
    // A browser forgets a held Space when the page is drawn again meanwhile, though the focus comes
    // back to this node: Space presses here by itself.
    let held = false;
    plus.addEventListener("keydown", (event) => {
      if (event.key !== " ") return;
      event.preventDefault();
      if (!event.repeat) held = true;
    });
    plus.addEventListener("keyup", (event) => {
      if (event.key !== " ") return;
      event.preventDefault();
      if (held) press();
      held = false;
    });
    node.append(kitCell(row, glyph), link.node, plus);
    const set = (on) => {
      plus.setAttribute("aria-pressed", String(on));
      link.set(on, true);
    };
    return Object.assign(part, { plus, set });
  }
  node.append(kitCell(row, glyph), look.sign ? signNode(look.sign, row.status, warn) : el("span"));
  if (look.client === "flat") {
    node.append(el("span", "kit-flat", look.words));
    return part;
  }
  const theirs = cell(row, glyph);
  if (look.client === "warn") theirs.append(signNode("triangle-alert", row.status, true));
  node.append(theirs);
  if (look.words) node.append(el("p", warn ? "note mirror-note warn" : "note mirror-note", look.words));
  return part;
}

// The rows of a comparison, on the nodes of the rows that did not change.
function drawRows(opened, rows) {
  const { list, parts } = opened.nodes;
  opened.nodes.parts = rows.map((row, at) => {
    const key = JSON.stringify([opened.session.client, data.demo, row]);
    const old = parts[at];
    if (old && old.key === key) return old;
    const part = rowPart(opened, row, key);
    if (old) old.node.replaceWith(part.node);
    else list.append(part.node);
    return part;
  });
  for (const old of parts.slice(rows.length)) old.node.remove();
}

// Whether the add of a checked row waits in the tray.
const waits = (session, found) => shownInTray(keyFor(kitBody(found, session.client, session.project)));

// The picks and the results on the rows: a checked row says Checked, or In preview while its add
// waits in the tray, over its Details; one that did not pass, the server's reason.
function drawPicks({ session, view, nodes }) {
  for (const part of nodes.parts) {
    const { ordinal } = part.row;
    const on = view.picked.includes(ordinal);
    if (part.set && on !== part.on) part.set(on);
    part.on = on;
    const found = (view.results || []).find((row) => row.ordinal === ordinal) || null;
    if (found !== part.found) {
      if (part.found) for (const old of [part.state, part.block]) old.remove();
      part.found = found;
      if (found) {
        part.state = el("p", "kit-item-state");
        part.block = resultBlock(found, session.client);
        part.node.append(part.state, part.block);
        part.state.hidden = !found.id;
      }
    }
    if (found && found.id) write(part.state, waits(session, found) ? IN_PREVIEW : CHECKED);
  }
}

// The foot: the references a check asks GitHub for, while its notice shows, then Select all, the
// words and the step that comes next.
function footNodes(opened) {
  const { session } = opened;
  // A press acts on the rows and the picks it began on, or on nothing.
  const choice = () => JSON.stringify([session.project, session.client, opened.view.picked, (opened.compared.rows || []).filter(canTick)]);
  const all = button("Select all", (event) => {
    const began = allStartedOn();
    if (event.detail > 1) return;
    if (began === undefined || began === choice()) session.toggleAll();
  }, "btn ghost small");
  const allStartedOn = atPressStart(all, choice);
  all.dataset.focus = "kits:want-all";
  pressesOnce(all);
  const words = el("p", "muted kit-room-line");
  words.setAttribute("aria-live", "polite");
  const ready = (view) => view.open && view.picked.length > 0 && !view.blocked;
  const canPick = () => ready(opened.view) && offersCheck(opened.view);
  const canCheck = () => ready(opened.view) && opened.view.step === "confirm";
  const check = stepButton(opened, CHECK, canPick, () => session.confirm(), "btn");
  check.dataset.focus = "kits:check";
  const confirm = stepButton(opened, CONFIRM, canCheck, () => session.check(), "btn primary");
  confirm.dataset.focus = "kits:confirm";
  const cancel = stepButton(opened, CANCEL, canCheck, () => session.cancel(), "btn");
  cancel.dataset.focus = "kits:cancel";
  const canPreview = () => ready(opened.view) && opened.view.ready;
  // The checked skills join the tray. The focus goes on to its Apply when they did and their check
  // still stands, but only from Preview, from nothing or from the page itself, where Safari puts it
  // at a click on a button: an Enter meant for another control must not apply. `passedTo`: where
  // update() put the focus as Preview went, right before the answer is said.
  let passedTo = null;
  const toTray = async () => {
    passedTo = null;
    if (!await session.preview()) return;
    const at = document.activeElement;
    if (!at || !at.isConnected || [document.body, $("#main"), preview, passedTo].includes(at)) $('#dock [data-focus="tray:apply"]')?.focus({ preventScroll: true });
  };
  const preview = stepButton(opened, "", canPreview, toTray, "btn primary");
  preview.dataset.focus = "kits:preview";
  const steps = el("div", "kit-steps");
  steps.append(check, confirm, cancel, preview);
  const refs = el("div", "kit-check kit-refs");
  const row = el("div", "kit-foot-row");
  row.append(all, words, steps);
  const node = el("div", "kit-build-foot kits-opened-foot");
  node.append(refs, row);

  // The focus went on from `had`, which went, to `next`.
  const passed = (had, next) => { if (had === preview && inTray) passedTo = next; };

  let drawnRefs = "";
  let inTray = false; // every pick is in the tray
  const update = () => {
    const { view, compared, scanFailed } = opened;
    const { blocked, step } = view;
    const online = ["confirm", "busy"].includes(step) && refCount(view) > 0;
    node.hidden = !view.can;
    write(all, view.picked.length && view.picked.length === view.tickable.length ? "Clear selection" : "Select all");
    turnOff(all, !view.tickable.length);
    write(words, scanFailed ? SCAN_FAILED : checkWords(view).join(" "));
    words.classList.toggle("error", !scanFailed && !blocked && step === "idle" && Boolean(view.message));
    check.hidden = blocked || online || !(offersCheck(view) || step === "busy");
    confirm.hidden = cancel.hidden = blocked || !online;
    turnOff(check, !canPick());
    for (const press of [confirm, cancel]) turnOff(press, !canCheck());
    const adds = (view.results || []).filter((row) => row.id && view.picked.includes(row.ordinal));
    inTray = adds.length > 0 && adds.every((row) => waits(session, row));
    preview.hidden = blocked || inTray || !(view.ready || view.previewing);
    write(preview, `Preview (${view.picked.length})`);
    turnOff(preview, !canPreview());
    confirm.classList.toggle("busy", step === "busy");
    confirm.setAttribute("aria-busy", String(step === "busy"));
    const asked = online && !blocked ? compared.rows.filter((one) => view.picked.includes(one.ordinal)) : [];
    const key = JSON.stringify(asked);
    if (key !== drawnRefs) refs.replaceChildren(...(asked.length ? [refsBlock(asked)] : []));
    drawnRefs = key;
    refs.hidden = !asked.length;
  };
  return { node, all, steps: [confirm, preview, check], passed, update };
}

// The empty places of three rows, while a first answer is out.
const emptyPlaces = () => [0, 1, 2].flatMap(() => [el("span", "sk"), el("span"), el("span", "sk")]);

const seen = (node) => Boolean(node) && node.isConnected && !node.closest("[hidden]");

// Show the latest state on the nodes that are there.
function update(opened) {
  const { session, client, compared, view, scanFailed, awaits, nodes } = opened;
  if (!compared || !view) return;
  followClients(opened);
  const had = document.activeElement;
  const inside = [nodes.head, nodes.byLink?.node, nodes.grid, nodes.foot.node].some((node) => node?.contains(had));
  const at = nodes.parts.findIndex((part) => part.node.contains(had));
  const waits = compared.state === "loading";
  write(nodes.title, session.name || KIT_TITLE);
  if (nodes.byLink) nodes.byLink.node.hidden = !opened.linked;
  write(nodes.say, scanFailed ? SCAN_FAILED : compared.message || "");
  nodes.say.classList.toggle("error", ["invalid", "failed"].includes(compared.state));
  nodes.compare.hidden = !(session.held && session.project);
  if (nodes.client !== client) nodes.theirs.replaceChildren(mark(client), CLIENT_NAMES[client] || client);
  nodes.client = client;
  if (compared.rows) drawRows(opened, compared.rows);
  drawPicks(opened);
  const body = compared.rows ? "rows" : waits ? "empty" : "none";
  if (body !== nodes.body) nodes.grid.replaceChildren(...nodes.heads, ...(body === "rows" ? [nodes.list] : body === "empty" ? emptyPlaces() : []));
  nodes.body = body;
  nodes.grid.hidden = body === "none";
  // After a failed scan nothing is on its way until the next read begins: the rows only fade.
  nodes.grid.classList.toggle("kit-old", body === "rows" && (waits || Boolean(compared.stale)));
  nodes.grid.setAttribute("aria-busy", String(waits || awaits || Boolean(compared.stale && !scanFailed)));
  nodes.foot.update();
  // What had the focus went: on to the row's own plus or the next one, the next step, or what is left.
  if (inside && !seen(had)) {
    const near = at < 0 ? [] : [...nodes.parts.slice(at), ...nodes.parts.slice(0, at).reverse()].map((part) => part.plus);
    [...near, ...nodes.foot.steps, nodes.foot.all, nodes.replace].find(seen)?.focus({ preventScroll: true });
    nodes.foot.passed(had, document.activeElement);
  }
}

// A read of the setup begins now: what was asked is of before it, then another project is asked for.
export function readOpened(opened) {
  opened.awaits = true;
  opened.session.read();
  syncOpened(opened);
  draw(opened);
}

// That read ended: its clients may be others, also with no Kit to compare yet.
export function comparedAgain(opened) {
  opened.session.target({ project: startProject() }).catch(reportError);
  draw(opened);
}

// Compare the opened Kit with the top bar's project, when that is another one now.
export function syncOpened({ session }) {
  const project = startProject();
  if (session.project !== project) session.target({ project }).catch(reportError);
}

// Draw the opened Kit in `main`.
export function drawOpened(main, { nodes }) {
  main.append(nodes.back, nodes.head, ...(nodes.byLink ? [nodes.byLink.node] : []), nodes.say, nodes.grid, nodes.foot.node);
  nodes.pill.place();
}

// The Kit goes: its text and its link are forgotten, and no answer comes after it.
export function dropOpened({ session, stop, nodes }) {
  stop();
  session.drop();
  if (nodes.byLink) nodes.byLink.field.value = "";
}
