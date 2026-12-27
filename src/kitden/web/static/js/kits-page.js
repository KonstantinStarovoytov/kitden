// Kits: the page where a Kit is made from this project's skills. It opens on a shelf: the Kits you
// shared, once Show was pressed (kit-list.js), a card for each kind of work the picked client has
// skills for, and New Kit. A press on a card starts the one Kit, or opens a shared one.
//
// The Kit lives in this module's memory only: not in the address, in storage or in a log; a reload
// ends it. It belongs to one project and one client, so a change of either asks before it goes. Its
// build screen is kits-builder.js. Open a Kit… shows a Kit file that someone sent beside it
// (kits-opened.js), and Open a Kit link… one that a link names: one at a time, dropped when the page
// is left.
//
// While the setup is scanned or read again the Kit's file is not asked for (quietAsk hold), and no
// Kit starts from the rows of before: both wait until the page's own rows are read after it. An answer
// made in a scan or after a failed one lets no file go; the next read of the setup asks again. The same
// while a press that reaches GitHub is out (kit-saved.js `paused`).
//
// A shared Kit stays, also with no items, until the person clears it. While it has nothing that GitHub
// lacks, it goes with no question.
import { getJson, query } from "./api.js";
import { $, $$, button, el, icon, pageWaits, plural, reportError, withFocusKey } from "./dom.js";
import { NO_ITEMS, NOT_LISTED, nameSeed, NO_NAME, OPEN_GITHUB, shareSession } from "./kit-share.js";
import { askLine, KIT_WORDS, roomWords, switchLine } from "./kit-draft.js";
import { buildGroups, current, quietAsk, shelfCards } from "./kit-build.js";
import { kitList, listNodes } from "./kit-list.js";
import { BUSY, canDelete, CHANGES_LOST, compareKept, hasUnsent, kitDate, LOAD, running, savedKit } from "./kit-saved.js";
import { away, drawBuilder, NEW_KIT, showView, updateBuilder, writeButton } from "./kits-builder.js";
import { closeCatalog, closeRow } from "./kits-details.js";
import { comparedAgain, drawOpened, dropOpened, openedKit, readOpened, syncOpened } from "./kits-opened.js";
import { CHOOSE_PROJECT, clientPill, clientsHere, fileInput, OPEN_KIT, OPEN_LINK, readKitFile, startProject, TRY_AGAIN } from "./kits.js";
import { fixedTasks } from "./library-tasks.js";
import { afterDrawn } from "./motion.js";
import { banner } from "./parts.js";
import { afterPress, pressesOnce } from "./press.js";
import { data, freshness, onRead, onReadStart, render, retry, scan, state, switchProject } from "./store.js";
import { say, toast } from "./toast.js";

const TITLE = "Kits";
const START = "Start a Kit";
const NOT_SENT = "Changes not sent";
const KIND_MARKS = { "ui-design": "palette", "code-review": "git-pull-request", testing: "clipboard-check", docs: "book-open", automation: "cog", other: "sparkles" };

// What the page is made from: the Library's rows and map of one project. `at`: the last start heard
// (`lastStart`) when the latest read of them began, `gotAt`: the same for the answer on screen.
// `stale`: the setup was read again since; the old answer stays on screen until the new one is in.
// `turn` drops an answer to an older read. `owed`: it is in, and the draw that brings it (wantPlace)
// waits for a press: any other draw keeps the rows on screen, as the focus moves with that one.
const place = { project: null, got: null, gotAt: -1, at: -1, failed: false, stale: true, running: null, turn: 0, owed: false };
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
    draft.comparing = null;
    updateBuilder(draft);
  }
  for (const card of $$("#main .kit-card[data-start]")) card.setAttribute("aria-disabled", "true");
});
onRead((start) => {
  if (place.at < start) place.stale = true;
  // A read that a newer start overtook compares nothing: the read of that start does.
  if (opened && start === lastStart) comparedAgain(opened);
  if (draft && start === lastStart) markKept(draft);
  // The page may be drawn later, or not at all when another read failed: the Kit waits for its rows.
  if (state.view === "kits" && startProject() && !kitTrouble()) wantPlace(state.project);
});

// The rows are in, or a pause ended: the Kit's file may be asked for again.
function letGo() {
  if (!draft || draft.saver.paused || !draft.quiet.waiting || !fresh(draft.project)) return;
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
    Object.assign(place, { got, gotAt: began, failed: !got, running: null, owed: true });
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
    place.owed = false;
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
// Counts each time the shelf is left: for another screen, Kitden page, project or client. Also each
// answer to the question on it.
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
// A question about the Kit in work, in the place of its rows (askInPlace), or null.
let asking = null;
let askedOf = null; // what was saved of the Kit then (kit-saved.js `saved`)
// The page asked by itself (another project was picked), and said so once.
let asked = false;

// Whether something would be lost with the Kit: it asks first. Also the answer of a press that is out,
// and what a share or a delete left to say (kit-saved.js `unseen`).
const asks = () => Boolean(draft) && (hasUnsent(draft) || draft.saver.busy !== null || draft.saver.unseen);
// Whether the Kit is more than an empty new one: only that goes silently, whatever was pressed.
const alive = () => asks() || Boolean(draft?.saver.saved);

function focusOn(...keys) {
  const node = keys.map((key) => withFocusKey($("#main"), key)).find(Boolean);
  if (node) node.focus({ preventScroll: true });
}

function dropKit() {
  if (draft) {
    closeRow(draft);
    draft.saver.drop();
    draft.quiet.cancel();
    draft.session.drop();
  }
  draft = null;
  screen = "shelf";
}

// Draw the page again. The focus stays on a node that is still there, also one with no key of its own,
// such as the list of an open "…". In a Kit with kept items a control may have gone, such as the row of
// a pick that went back: its focus goes to the way back.
function drawAgain() {
  const active = document.activeElement;
  const had = Boolean($("#main")?.contains(active));
  const lost = () => had && document.activeElement === document.body;
  render();
  if (lost() && active.isConnected) active.focus({ preventScroll: true });
  if (lost() && draft?.session.kept.size && !opened && screen === "build") focusOn("kits:back");
}

// How this computer's copies differ from the kept items, on their rows.
function markKept(kit) {
  compareKept(kit).then((marked) => { if (marked) updateBuilder(kit); }).catch(reportError);
}

// There is a new base, or a pick went back (kit-share.js `rows`): the kept items are compared again.
function drawMoved(kit) {
  kit.differs.clear();
  markKept(kit);
  afterPress(() => {
    if (draft !== kit || state.view !== "kits") return;
    drawAgain();
    updateBuilder(kit); // the same rows are not made again, and may say something else now
  });
}

// What the saver of `kit` says may have changed. A pause begins with it: no file is asked for.
function showSaved(kit) {
  if (kit.saver.paused) {
    kit.quiet.hold();
    closeCatalog(kit);
  }
  updateBuilder(kit);
  showNote(kit);
}

// A press of `kit` is over. The file goes with a new base: it is asked for once.
function runEnded(kit) {
  if (kit !== draft) return;
  if (kit.session.kit === null && current(kit.view)) kit.view = null;
  if (asking && askedOf !== kit.saver.saved) asking = null; // it asked about another state
  letGo();
  updateBuilder(kit);
  afterPress(() => {
    if (kit !== draft || state.view !== "kits") return;
    showNote(kit);
    // The rows of a scan during the pause. A question on screen is drawn again only for what a share
    // left to say.
    if (waiting || kitTrouble() ? kit.saver.unseen : screen === "build") drawAgain();
  });
}

// The one Kit's own object, with nothing in it: for `project` and the shelf's client.
function newKit(project) {
  const kit = { project, client, groups: null, leave: leaveToShelf, clear: clearKit, load: loadKit, remove: deleteKit, asked: false, by: null, comparing: null, view: null, last: null, shown: null, differs: new Set(), drawn: null, built: null, said: "" };
  const show = (view) => {
    showView(kit, view);
    showNote(kit);
  };
  const session = shareSession({ show, rows: () => drawMoved(kit) });
  const saver = savedKit({ session, show: () => showSaved(kit), ended: () => runEnded(kit), heard: myKits.heard, account: seenAccount });
  saver.expect(myKits.account); // the first list may be read and not drawn yet
  // A pause may end with the file still there: it is not made again.
  const quiet = quietAsk({ ask: () => { if (session.items.length && session.kit === null) session.ask(); } });
  session.hold({ project, client });
  session.resetFiles();
  return Object.assign(kit, { session, saver, quiet });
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
  const kit = newKit(project);
  const { session, quiet } = kit;
  session.seedName(nameSeed(card ? card.label : ""));
  if (card) session.addMany(card.items);
  // A card that holds more than a Kit does has no items: the foot says at once how many fit.
  if (card && !card.items.length) kit.said = roomWords(0);
  draft = kit;
  if (session.items.length) quiet.touch();
  showScreen("build");
  render();
  focusOn("kits:back");
}

// Your Kits: the list, and its place on the shelf. What it says may change at any time; its nodes are
// made again after a press under way. The focus in it stays there.
const mineBox = el("div", "kits-mine");
const myKits = kitList({ show: () => {
  if (draft) {
    draft.saver.expect(myKits.account); // a list read may be the first to name an account
    updateBuilder(draft); // its GitHub buttons are off while a read is out
  }
  afterPress(() => { if (withFocusKey($("#main"), "kits:mine:read")) drawMine(); });
} });
// The account of the list as last drawn on the page, or null: a new Kit goes there. Set only as the list
// is drawn on the shelf: a newer answer may wait for a press to end, or for the shelf.
let seenAccount = null;
function drawMine() {
  seenAccount = myKits.account;
  const at = document.activeElement;
  const had = mineBox.contains(at);
  mineBox.replaceChildren(...listNodes(myKits, { hidden: draft?.saver.saved?.id ?? null, card: shelfCard, open: openMine }));
  if (had) focusOn(at.dataset.focus, "kits:mine:read");
}

// A press on a Kit of the list. The Kit in work asks first only when something would be lost, and also
// after the yes it stays until the other one was read.
function openMine(row) {
  if (!fresh(state.project) || pageWaits()) return;
  if (running()) myKits.ended({ refused: { state: "busy", message: BUSY } });
  else if (!asks()) readMine(row).catch(reportError);
  else {
    clearFirst(() => {
      render();
      focusOn(`kits:mine:${row.id}`);
      readMine(row).catch(reportError);
    }, { keep: true });
  }
}

// Read the Kit of `row`, then decide once, after a press under way: it opens in place of the Kit in
// work only on the shelf it was pressed on. When that was left, nothing opens and nothing is said.
async function readMine(row) {
  const from = shelfTurn;
  const { kit: got, refused } = await myKits.open(row);
  await afterPress(() => {
    notePlace(); // another project may be picked, and its page not drawn yet
    if (from !== shelfTurn || waiting || state.view !== "kits") return myKits.ended();
    if (refused) return myKits.ended({ refused });
    const { project } = state;
    dropKit();
    const kit = newKit(project);
    kit.saver.start(got);
    draft = kit;
    // In a scan the file waits for the rows after it (letGo).
    if (fresh(project)) kit.quiet.touch();
    else kit.quiet.hold();
    showScreen("build");
    render();
    focusOn("kits:back");
    return myKits.ended({ kit: got });
  });
}

// Back to the shelf. A new Kit with nothing in it goes.
function leaveToShelf() {
  if (!alive()) dropKit();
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
  if (!draft) return;
  draft.saver.leave();
  updateBuilder(draft);
}

// Do `next`, which needs the Kit gone: at once when nothing would be lost, else after the question.
// `keep`: the yes leaves the Kit in work, and `next` drops it once it may go (readMine).
function clearFirst(next, { keep = false } = {}) {
  if (pageWaits()) return;
  const go = () => {
    if (!keep) dropKit();
    next();
  };
  if (!asks()) {
    go();
    return;
  }
  waiting = go;
  render();
  focusOn("kit:switch");
}

// Ask `words` in the place of the rows. `confirm(back)` makes the button that says yes; `back` shows the
// Kit again, the focus on what asked, as Cancel does. Cancel has the focus: a held Enter must not say
// yes.
function askInPlace(words, confirm) {
  const from = document.activeElement?.dataset?.focus;
  const back = () => {
    asking = null;
    render();
    focusOn(from);
    if (document.activeElement === document.body) focusOn("kits:more");
  };
  const cancel = button(KIT_WORDS.cancel, back, "btn ghost small");
  cancel.dataset.focus = "kit:cancel";
  pressesOnce(cancel);
  asking = askLine(words, [confirm(back), cancel]);
  askedOf = draft.saver.saved;
  render();
  cancel.focus({ preventScroll: true });
}

// Load from GitHub: what is there takes the place of what is here, once it was read. It asks first only
// when something here is not sent.
function loadKit() {
  const kit = draft;
  const read = () => {
    kit.said = "";
    kit.saver.load().catch(reportError);
  };
  if (!hasUnsent(kit)) return read();
  return askInPlace(CHANGES_LOST, (back) => {
    const yes = button(LOAD, (event) => {
      if (event.detail > 1) return; // of a double click on what asked
      back();
      read();
    });
    yes.dataset.focus = "kit:load";
    return yes;
  });
}

// Delete…: the gist goes after a yes, and the Kit with it. Any other end keeps the Kit.
function deleteKit() {
  const kit = draft;
  const lost = hasUnsent(kit) ? ` ${CHANGES_LOST}` : "";
  askInPlace(`Delete “${kit.saver.saved.name || NO_NAME}” from GitHub? This cannot be undone.${lost}`, (back) => (
    writeButton(kit, "Delete", "kit:delete", "btn small", () => canDelete(kit), async () => {
      back();
      if (await kit.saver.remove()) afterPress(() => dropDeleted(kit));
    })
  ));
}

function dropDeleted(kit) {
  if (kit !== draft) return;
  waiting = null; // another press may have asked about this Kit meanwhile
  dropKit();
  if (state.view === "kits" && !opened) render();
  toast("Deleted", null, { ok: true });
  focusOn("kits:new");
}

// Why the Kit cannot go on here: "lost" (its project or client is not listed any more), "project"
// (the page shows another project), or null.
function kitTrouble() {
  if (!draft) return null;
  if (!(data.projects || []).some((p) => p.id === draft.project) || !clientsHere().includes(draft.client)) return "lost";
  return draft.project === state.project ? null : "project";
}

const afterClear = () => focusOn("kits:client", "kits:new");

// A warning that came during the press that would end the Kit, and was not on screen (`told`): it is
// shown first, and only a fresh press clears.
function warnsFirst(told) {
  if (told || !draft?.saver.unseen) return false;
  render();
  return true;
}

function clearKit(told = false) {
  if (warnsFirst(told)) return;
  dropKit();
  render();
  afterClear();
}

// What a share or a delete left to say and nobody saw, over a question that ends the Kit.
function unseenLines({ saver }) {
  if (!saver.unseen) return [];
  const { message, link } = saver.said.failed;
  const line = el("div", "kit-line");
  line.setAttribute("role", "alert");
  line.append(el("span", "kit-say error", message), ...(link ? [away(OPEN_GITHUB, "kit:open-gist", link)] : []));
  return [line];
}

// The question in the page's place: `trouble` "project", or a press that waits.
function question(trouble) {
  const next = waiting;
  const told = draft.saver.unseen; // over this question
  const yes = (event) => {
    if (event.detail > 1) return; // of a double click on what asked
    if (warnsFirst(told)) return;
    waiting = null;
    shelfTurn += 1; // a card still being read opens nothing after this press
    if (trouble) return clearKit(told);
    if (told) draft.saver.seen(); // the Kit may stay
    return next();
  };
  const no = async () => {
    waiting = null;
    shelfTurn += 1; // the Kit stays: a card still being read opens nothing in its place
    if (told) draft.saver.seen();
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
  const told = draft.saver.unseen; // over this line
  const clear = button(KIT_WORDS.clear, () => clearKit(told), "btn small");
  clear.dataset.focus = "kits:clear";
  line.append(el("span", "muted", KIT_WORDS.lost), clear);
  return line;
}

function shelfCard({ key, mark, label, note = "", title = "", dash = false, starts = false, press }) {
  const node = button("", press, dash ? "kit-card dash" : "kit-card");
  node.dataset.focus = key;
  if (title) node.title = title;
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

// What the card of the Kit in work says under its name.
export function cardNote(kit) {
  const { session, saver: { saved } } = kit;
  if (!saved) return plural(session.items.length, "item", "items");
  return hasUnsent(kit) ? NOT_SENT : kitDate(saved.updated);
}

function resumeCard(kit) {
  const card = shelfCard({
    key: "kits:resume", mark: "layers", label: kit.session.name.trim() || NO_NAME, note: cardNote(kit),
    press: ({ detail }) => {
      if (detail > 1) return; // of a double click on Clear and switch, which stood here
      showScreen("build");
      render();
      focusOn("kits:back");
    },
  });
  pressesOnce(card); // it has the focus after Back
  return card;
}

// The same on the card that is there: its focus and a press on it stay.
function showNote(kit) {
  if (kit !== draft || screen !== "shelf" || state.view !== "kits") return;
  withFocusKey($("#main"), "kits:resume")?.replaceChildren(...resumeCard(kit).children);
}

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
function groupsNow(project, of = client) {
  const { rows, map } = place.got;
  return buildGroups(rows, map, of, fixedTasks(rows, project));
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
    const had = alive();
    clearFirst(() => {
      client = id;
      notePlace();
      if (had) {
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
    else main.append(el("h2", null, START), emptyShelf());
    return;
  }
  const { project } = state;
  wantPlace(project);
  const box = el("div", "kit-shelf-box");
  const pill = shelfPill(box, project);
  const some = clientsHere().length > 0;
  if (some) head.append(pill.node);
  if (alive()) main.append(shelfGrid(resumeCard(draft)));
  if (some && data.demo === false) {
    drawMine();
    main.append(mineBox);
  }
  box.append(...shelfNodes(project));
  main.append(el("h2", null, START), box);
  // They start nothing from the rows, so they wait for no read.
  if (some) main.append(shelfGrid(fileCard(), ...(data.demo === false ? [linkCard()] : [])), input);
  pill.place();
}

// The one Kit's build screen, with the rows of the answer on screen.
function drawBuild(main) {
  wantPlace(draft.project);
  // The rows of a scan wait while the Kit is paused.
  if (!draft.groups || !(draft.saver.paused || place.owed)) draft.groups = place.got ? groupsNow(draft.project) : null;
  drawBuilder(main, draft, !draft.groups && place.failed ? failedNodes() : null);
}

export function renderKits(main, { again = false } = {}) {
  // What follows is about the Kit being built: it waits for the shelf.
  if (opened) {
    waiting = asking = null;
    syncOpened(opened);
    drawOpened(main, opened);
    return null;
  }
  let trouble = kitTrouble();
  if (trouble && !(trouble === "project" ? asks() : alive())) {
    dropKit();
    trouble = null;
  }
  // A press waits only while its question shows: a visit elsewhere or another project drops it.
  if (!again || trouble) waiting = asking = null;
  if (screen !== "build") asking = null;
  const here = clientsHere();
  if (draft) client = draft.client;
  else if (!here.includes(client)) client = here[0] || "";
  notePlace();

  if (trouble === "project" && !asked) say(KIT_WORDS.switch);
  asked = trouble === "project";
  // What stands in the page's place: the lost line or the question.
  let instead = null;
  if (trouble === "lost") instead = [...unseenLines(draft), lostLine()];
  else if (trouble || waiting) instead = [...unseenLines(draft), question(trouble)];
  else if (asking) instead = [asking];
  if (draft) draft.asked = Boolean(instead);
  if (screen === "build") {
    if (instead) drawBuilder(main, draft, instead, true);
    else drawBuild(main);
    return null;
  }
  const head = el("div", "page-head kits-head");
  head.append(el("h1", null, TITLE));
  main.append(head);
  if (instead) main.append(...instead);
  else drawShelf(main, head);
  return null;
}
