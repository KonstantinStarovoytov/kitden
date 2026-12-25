// Kits: the page where a Kit is made from this project's skills. It opens on a shelf: a card for
// each kind of work the picked client has skills for, and New Kit. A press starts the one Kit.
//
// The Kit lives in this module's memory only: not in the address, in storage or in a log; a reload
// ends it. It belongs to one project and one client, so a change of either asks before it goes. Its
// build screen is kits-builder.js. Open a Kit… shows a Kit file that someone sent beside it
// (kits-opened.js), and Open a Kit link… one that a link names: one at a time, dropped when the page
// is left.
//
// While the setup is scanned or read again the Kit's file is not asked for (quietAsk hold), and no
// Kit starts from the rows of before: both wait until the page's own rows are read after it. An answer
// made in a scan or after a failed one lets no file go; the next read of the setup asks again.
import { getJson, query } from "./api.js";
import { $, $$, button, el, icon, pageWaits, plural, reportError, withFocusKey } from "./dom.js";
import { linkPart, linkSession, NO_ITEMS, NOT_LISTED, nameSeed, NO_NAME, shareSession } from "./kit-share.js";
import { KIT_WORDS, roomWords, switchLine } from "./kit-draft.js";
import { buildGroups, quietAsk, shelfCards } from "./kit-build.js";
import { drawBuilder, keptAt, keptKey, NEW_KIT, showLink, showView, updateBuilder } from "./kits-builder.js";
import { closeRow } from "./kits-details.js";
import { comparedAgain, drawOpened, dropOpened, openedKit, readOpened, syncOpened } from "./kits-opened.js";
import { CHOOSE_PROJECT, clientPill, clientsHere, fileInput, OPEN_KIT, OPEN_LINK, readKitFile, startProject, TRY_AGAIN } from "./kits.js";
import { fixedTasks } from "./library-tasks.js";
import { afterDrawn } from "./motion.js";
import { banner } from "./parts.js";
import { afterPress, pressesOnce } from "./press.js";
import { data, freshness, onRead, onReadStart, render, retry, scan, state, switchProject } from "./store.js";
import { say } from "./toast.js";

const TITLE = "Kits";
const FROM_SKILLS = "From your skills";
const KIND_MARKS = { "ui-design": "palette", "code-review": "git-pull-request", testing: "clipboard-check", docs: "book-open", automation: "cog", other: "sparkles" };

// What the page is made from: the Library's rows and map of one project. `at`: the last start heard
// (`lastStart`) when the latest read of them began, `gotAt`: the same for the answer on screen.
// `stale`: the setup was read again since; the old answer stays on screen until the new one is in.
// `turn` drops an answer to an older read.
const place = { project: null, got: null, gotAt: -1, at: -1, failed: false, stale: true, running: null, turn: 0 };
// The last start of a scan or a read of the setup heard (store.js readStarts).
let lastStart = 0;

// The rows on screen are `project`'s and of now: no scan runs, and they were read after the last
// start, which a read of the setup followed.
const fresh = (project) => !scan.asked && !scan.running && place.project === project && Boolean(place.got)
  && place.gotAt === lastStart && freshness.reloadStart === lastStart;

onReadStart((start) => {
  lastStart = start;
  notePlace();
  if (opened) readOpened(opened);
  if (draft) {
    draft.quiet.hold();
    draft.session.read();
    updateBuilder(draft);
  }
  for (const card of $$("#main .kit-card[data-start]")) card.setAttribute("aria-disabled", "true");
});
onRead((start) => {
  if (place.at < start) place.stale = true;
  // A read that a newer start overtook compares nothing: the read of that start does.
  if (opened && start === lastStart) comparedAgain(opened);
  // The page may be drawn later, or not at all when another read failed: the Kit waits for its rows.
  if (state.view === "kits" && startProject() && !kitTrouble()) wantPlace(state.project);
});

// The rows are in: the Kit's file may be asked for again.
function letGo() {
  if (!draft || !draft.quiet.waiting || !fresh(draft.project)) return;
  draft.quiet.release();
  updateBuilder(draft);
}

// The rows and map of `project`, read once until the setup is read again: { rows, map }. Null when
// the read failed (`place.failed`), or when another read took its place.
function readPlace(project) {
  if (place.project !== project) Object.assign(place, { project, got: null, stale: true });
  if (!place.stale) return place.running || Promise.resolve(place.got);
  const turn = ++place.turn;
  const began = lastStart;
  const done = (got) => {
    if (turn !== place.turn) return null;
    Object.assign(place, { got, gotAt: began, failed: !got, running: null });
    letGo();
    return got;
  };
  const list = getJson(`/api/library-list${query({ project, kind: "plugin", show: "mine" })}`);
  const map = getJson(`/api/library-map${query({ project })}`);
  const running = Promise.all([list, map]).then(([rows, found]) => done({ rows, map: found }), () => done(null));
  Object.assign(place, { at: began, failed: false, stale: false, running });
  return running;
}

// Read `project` when its answer is missing or old, and draw the page with it once.
function wantPlace(project) {
  if (place.project === project && !place.stale) return;
  readPlace(project).then(() => afterPress(() => {
    if (state.view === "kits" && state.project === project) drawAgain();
  })).catch(reportError);
}

// The one Kit: { project, client } with what kits-builder.js names, or null; and the
// screen shown, "shelf", "build" or "open".
let draft = null;
let screen = "shelf";
let client = "";
// The Kit someone sent, on screen (kits-opened.js), or null.
let opened = null;
// Counts each time the shelf is left: for another screen, Kitden page, project or client.
let shelfTurn = 0;
let shelfPlace = null;
function notePlace() {
  const now = JSON.stringify([state.project, client]);
  if (now !== shelfPlace) shelfTurn += 1;
  shelfPlace = now;
}
function showScreen(next) {
  screen = next;
  shelfTurn += 1;
}
// What a press waits to do while Clear this Kit and switch? shows, or null.
let waiting = null;
// The page asked by itself (another project was picked), and said so once.
let asked = false;

const hasPicks = () => Boolean(draft) && draft.session.picked.length > 0;

function focusOn(...keys) {
  const node = keys.map((key) => withFocusKey($("#main"), key)).find(Boolean);
  if (node) node.focus({ preventScroll: true });
}

function dropKit() {
  if (draft) {
    closeRow(draft);
    draft.linker.drop();
    draft.quiet.cancel();
    draft.session.drop();
  }
  draft = null;
  screen = "shelf";
}

// Draw the page again when kept items may have another place. The focus on a kept item that is in goes
// with it, also when its old row still stands for this computer's copy. A control that went, such as a
// group's button with nothing left for it, gives its focus to the way back.
function drawAgain() {
  const kit = draft;
  const active = document.activeElement;
  if (!kit?.session.kept.size || opened || screen !== "build" || !$("#main").contains(active)) return render();
  const at = keptAt(kit, active.dataset.focus);
  const follows = at && kit.session.items.includes(at.item);
  render();
  const lost = document.activeElement === document.body;
  if (at && (lost || follows)) focusOn(keptKey(kit, at));
  if (document.activeElement === document.body) focusOn("kits:back");
}

// Items of `kit` may have another place.
function drawMoved(kit) {
  afterPress(() => {
    if (draft === kit && state.view === "kits") drawAgain();
  });
}

// Start the Kit from the shelf's card `id`, or an empty one (null). With no rows of now (a read began
// while the question showed) the shelf shows, and its cards wait for them.
function startKit(id) {
  const { project } = state;
  const card = id && fresh(project) ? shelfCards(groupsNow(project)).find((one) => one.id === id) : null;
  if (!fresh(project) || (id && !card)) {
    render();
    afterClear();
    return;
  }
  const kit = { project, client, groups: null, leave: leaveToShelf, clear: clearKit, view: null, last: null, shown: null, differs: new Map(), drawn: null, built: null };
  const session = shareSession({ show: (view) => showView(kit, view), rows: () => drawMoved(kit) });
  const linker = linkSession({ show: (view) => showLink(kit, view), kit: () => session.kit, name: () => session.named });
  Object.assign(kit, { linker, outcome: linkPart(linker) });
  linker.reset();
  const quiet = quietAsk({ ask: () => { if (session.items.length) session.ask(); } });
  session.hold({ project, client });
  session.resetFiles();
  session.seedName(nameSeed(card ? card.label : ""));
  if (card) session.addMany(card.items);
  // A card that holds more than a Kit does has no items: the foot says at once how many fit.
  const said = card && !card.items.length ? roomWords(0) : "";
  draft = Object.assign(kit, { session, quiet, said });
  if (session.items.length) quiet.touch();
  showScreen("build");
  render();
  focusOn("kits:back");
}

// Back to the shelf. A Kit with nothing in it goes.
function leaveToShelf() {
  if (!hasPicks()) dropKit();
  else closeRow(draft);
  screen = "shelf";
  render();
  focusOn("kits:resume", "kits:new");
}

// Another place opens (app.js): a link still on its way is then not copied, and nothing is said. An
// opened Kit goes, and so does a file still read.
export function leaveKits() {
  shelfTurn += 1;
  dropOpen();
  if (draft) draft.linker.drop();
}

// Do `next`, which needs the Kit gone: at once when it holds nothing, else after the question.
function clearFirst(next) {
  if (pageWaits()) return;
  if (!hasPicks()) {
    dropKit();
    next();
    return;
  }
  waiting = next;
  render();
  focusOn("kit:switch");
}

// Why the Kit cannot go on here: "lost" (its project or client is not listed any more), "project"
// (the page shows another project), or null.
function kitTrouble() {
  if (!draft) return null;
  if (!(data.projects || []).some((p) => p.id === draft.project) || !clientsHere().includes(draft.client)) return "lost";
  return draft.project === state.project ? null : "project";
}

const afterClear = () => focusOn("kits:client", "kits:new");

function clearKit() {
  dropKit();
  render();
  afterClear();
}

// The question in the page's place: `trouble` "project", or a press that waits.
function question(trouble) {
  const next = waiting;
  const yes = () => {
    waiting = null;
    if (trouble) return clearKit();
    dropKit();
    return next();
  };
  const no = async () => {
    waiting = null;
    const back = () => focusOn("kits:resume", "kits:back");
    if (trouble) {
      await switchProject(draft.project);
      // The page of the project cross-fades in: it is drawn after the switch ends.
      afterDrawn(back);
    } else {
      render();
      back();
    }
  };
  return switchLine(yes, no);
}

function lostLine() {
  const line = el("div", "kit-line");
  line.setAttribute("role", "group");
  line.setAttribute("aria-label", "Kit");
  const clear = button(KIT_WORDS.clear, clearKit, "btn small");
  clear.dataset.focus = "kits:clear";
  line.append(el("span", "muted", KIT_WORDS.lost), clear);
  return line;
}

function shelfCard({ key, mark, label, note = "", dash = false, starts = false, press }) {
  const node = button("", press, dash ? "kit-card dash" : "kit-card");
  node.dataset.focus = key;
  // A card that starts a Kit waits while its rows may be old.
  if (starts) {
    node.dataset.start = "1";
    if (!fresh(state.project)) node.setAttribute("aria-disabled", "true");
  }
  const tile = el("span", "kit-tile");
  tile.append(icon(mark, 18));
  const words = el("span", "kit-words");
  words.append(el("b", null, label));
  if (note) words.append(el("small", null, note));
  node.append(tile, words);
  return node;
}

const shelfGrid = (...cards) => {
  const grid = el("div", "kit-shelf");
  grid.append(...cards);
  return grid;
};

// The empty places of three cards, while the setup is read.
function emptyShelf() {
  const grid = shelfGrid(...[0, 1, 2].map(() => el("span", "sk")));
  grid.setAttribute("aria-busy", "true");
  grid.setAttribute("aria-label", "Loading");
  return grid;
}

// The items could not be read.
function failedNodes() {
  const again = button(TRY_AGAIN, () => { place.stale = true; render(); }, "btn small");
  again.dataset.focus = "kits:read";
  return [el("p", "muted", NOT_LISTED), again];
}

// The client's groups in the answer on screen.
function groupsNow(project) {
  const { rows, map } = place.got;
  return buildGroups(rows, map, client, fixedTasks(rows, project));
}

// Under the heading: the cards for the client, the empty places, or why there is none.
function shelfNodes(project) {
  if (!place.got) return place.failed ? failedNodes() : [emptyShelf()];
  const groups = groupsNow(project);
  const cards = shelfCards(groups);
  if (!groups.length) return [el("p", "muted", NO_ITEMS)];
  const start = (id) => () => { if (fresh(project)) clearFirst(() => startKit(id)); };
  return [shelfGrid(
    ...cards.map((card) => shelfCard({ key: `kits:card:${card.id}`, mark: KIND_MARKS[card.id], label: card.label, note: plural(card.count, "skill", "skills"), starts: true, press: start(card.id) })),
    shelfCard({ key: "kits:new", mark: "plus", label: NEW_KIT, dash: true, starts: true, press: start(null) }),
  )];
}

// The shelf's client pill. Another client changes the cards under it in place, so its mark can glide.
function shelfPill(box, project) {
  const pill = clientPill({ client, key: "kits-client", focus: "kits:client", pick: (id) => {
    const asks = hasPicks();
    clearFirst(() => {
      client = id;
      notePlace();
      if (asks) {
        render();
        afterClear();
      } else {
        pill.take(id);
        box.replaceChildren(...shelfNodes(project));
      }
    });
  } });
  return pill;
}

// Open a Kit…: the file input, made once and put back at each draw. A pick remembers the shelf its
// press was made on (`shelfTurn`), and opens only while that is still so and no newer one came.
let picks = 0;
let pressedAt = -1;
const input = fileInput(async (file) => {
  const mine = ++picks;
  const from = pressedAt;
  const result = await readKitFile(file);
  // Asked again once a press under way is over: it may start a Kit. Clear this Kit and switch? waits
  // for its answer: the file is dropped.
  const wanted = () => mine === picks && from === shelfTurn && !waiting;
  if (wanted()) await afterPress(() => { if (wanted()) openFile(result); });
});
function chooseFile() {
  if (pageWaits()) return;
  pressedAt = shelfTurn;
  input.click();
}

// A new opened Kit in place of an earlier one; the Kit being built stays, but its open Details close.
// `card`: the focus key of the shelf's card that opens it. `link`: what its link field holds, or null
// for none. Its client is the shelf's, or the first when no shelf was drawn yet.
function openNew(card, link = null) {
  dropOpen();
  if (draft) closeRow(draft);
  const here = clientsHere();
  opened = openedKit({ client: here.includes(client) ? client : here[0] || "", link, leave: () => leaveOpened(card) });
  showScreen("open");
}

// Show the Kit of a read file (readKitFile).
function openFile(result) {
  openNew("kits:open");
  opened.session.file(result).catch(reportError);
  render();
  focusOn("kits:back");
}

// The link field, holding `link`; the Kits page shows. Nothing is read before Open. The focus goes to
// the field. A link from the address may open late: it takes the focus only from `had`, which had it
// when the link came, or from nothing, so an Enter meant for another control never presses Open.
export function openLink(link, had = null) {
  const main = $("#main");
  const at = document.activeElement;
  const free = !had || !at || [had, document.body, main].includes(at);
  openNew("kits:open-link", link);
  render();
  if (free) focusOn("kits:link-field");
  // What had the focus went with the shelf: the page itself has it.
  else if (!at.isConnected) main.focus({ preventScroll: true });
}

// Enter held on Kits over an opened Kit goes on to these two cards: a repeat opens nothing.
function fileCard() {
  const card = shelfCard({ key: "kits:open", mark: "package-open", label: OPEN_KIT, dash: true, press: chooseFile });
  pressesOnce(card);
  return card;
}

function linkCard() {
  const card = shelfCard({ key: "kits:open-link", mark: "globe", label: OPEN_LINK, dash: true, press: () => { if (!pageWaits() && data.demo === false) openLink(""); } });
  pressesOnce(card);
  return card;
}

function leaveOpened(card) {
  dropOpen();
  render();
  focusOn(card);
  // No such card with All projects: the first control there is, else the page itself. In Safari the
  // page has the focus after a click on a button.
  const main = $("#main");
  const at = document.activeElement;
  if (at === main || !main.contains(at)) ($("button:not(:disabled)", main) || main).focus({ preventScroll: true });
}

function dropOpen() {
  if (!opened) return;
  dropOpened(opened);
  opened = null;
  showScreen("shelf");
}

// Whether this is the demo is known now (app.js): the pluses of an opened Kit, the shelf's Open a Kit
// link…, and Share link in the builder, come when it is not.
export function demoKnown() {
  if (opened) opened.session.refresh();
  afterPress(() => {
    if (draft) updateBuilder(draft);
    if (state.view === "kits" && !opened) render();
  });
}

function drawShelf(main, head) {
  if (!state.project) {
    main.append(el("p", "muted", CHOOSE_PROJECT));
    return;
  }
  // The projects and clients are not read yet, or could not be.
  if (!startProject() || !data.clients) {
    if (data.errors.projects || data.errors.clients) main.append(banner("your projects", retry));
    else main.append(el("h2", null, FROM_SKILLS), emptyShelf());
    return;
  }
  const { project } = state;
  wantPlace(project);
  const box = el("div", "kit-shelf-box");
  const pill = shelfPill(box, project);
  const some = clientsHere().length > 0;
  if (some) head.append(pill.node);
  if (hasPicks()) {
    const { session } = draft;
    main.append(shelfGrid(shelfCard({
      key: "kits:resume", mark: "layers", label: session.name.trim() || NO_NAME, note: plural(session.picked.length, "item", "items"),
      press: () => { showScreen("build"); render(); focusOn("kits:back"); },
    })));
  }
  box.append(...shelfNodes(project));
  main.append(el("h2", null, FROM_SKILLS), box);
  // They start nothing from the rows, so they wait for no read.
  if (some) main.append(shelfGrid(fileCard(), ...(data.demo === false ? [linkCard()] : [])), input);
  pill.place();
}

// The one Kit's build screen, with the rows of the answer on screen.
function drawBuild(main) {
  wantPlace(draft.project);
  draft.groups = place.got ? groupsNow(draft.project) : null;
  drawBuilder(main, draft, !place.got && place.failed ? failedNodes() : null);
}

export function renderKits(main, { again = false } = {}) {
  // What follows is about the Kit being built: it waits for the shelf.
  if (opened) {
    waiting = null;
    syncOpened(opened);
    drawOpened(main, opened);
    return null;
  }
  let trouble = kitTrouble();
  if (trouble && !hasPicks()) {
    dropKit();
    trouble = null;
  }
  // A press waits only while its question shows: a visit elsewhere or another project drops it.
  if (!again || trouble) waiting = null;
  const here = clientsHere();
  if (draft) client = draft.client;
  else if (!here.includes(client)) client = here[0] || "";
  notePlace();

  if (trouble === "project" && !asked) say(KIT_WORDS.switch);
  asked = trouble === "project";
  // What stands in the page's place: the lost line or the question.
  let instead = null;
  if (trouble === "lost") instead = lostLine();
  else if (trouble || waiting) instead = question(trouble);
  if (screen === "build") {
    if (instead) drawBuilder(main, draft, [instead]);
    else drawBuild(main);
    return null;
  }
  const head = el("div", "page-head kits-head");
  head.append(el("h1", null, TITLE));
  main.append(head);
  if (instead) main.append(instead);
  else drawShelf(main, head);
  return null;
}
