// Entry point: the shell (rail, top bar), routing, theme, rescan and live updates.
import { getJson, postJson } from "./api.js";
import { $, $$, busyWhile, el, focusKey, icon, reportError, setSecretsWord } from "./dom.js";
import { glide, rollTo, transition } from "./motion.js";
import { renderAgents } from "./agents.js";
import { renderChanges } from "./changes.js";
import { showChoice } from "./clients-choice.js";
import { renderContext } from "./context.js";
import { drawTray, initDock } from "./dock.js";
import { renderGateway } from "./gateway.js";
import { startGlow } from "./glow.js";
import { addressHandler, addressLinks, SCAN_FAILED, takeKitLink } from "./kits.js";
import { demoKnown, leaveKits, openLink, renderKits } from "./kits-page.js";
import { initLibraryDetails } from "./library-details.js";
import { letGoForAddress } from "./library-map.js";
import { loadLibrary, loadLibraryFor, morphOnNextRender, raceSlow, renderLibrary, settleRows, showSources, snapshotRows } from "./library.js";
import { startLogo } from "./logo.js";
import { afterPress, startPresses } from "./press.js";
import { startTips } from "./tips.js";
import { drawChip } from "./map-page.js";
import { renderOverview } from "./overview.js";
import { closeForProject, closePanel, holding, holdPanel, initPanel, isPanelOpen } from "./panel.js";
import { callout, demoTag, foldShownHints, GONE_PROJECT, projectButton, projectMenu, scanLine, setHint, versionsOpened } from "./parts.js";
import {
  arrival, busy, current, data, followHash, freshness, go, hashFor, isOldAddress, loadContext, loadShared, onIdle, parseHash, projectGone, readForSearch, readLibraryMap, readStarts, reload, scan, searchPlace, setRenderer, setState,
  setSwitcher, state, switchProject, visits,
} from "./store.js";
import { refreshRestarts, startRestarts } from "./restarts.js";
import { detailsAgain } from "./review.js";
import { toast } from "./toast.js";
import { checkTrayStale, leaveWarns, tray } from "./tray.js";
import { startUpdate } from "./update.js";

const PLACES = {
  overview: { title: "Overview", render: renderOverview },
  library: { title: "Library", render: renderLibrary, snapshot: snapshotRows, settle: settleRows },
  kits: { title: "Kits", render: renderKits, leave: leaveKits },
  context: { title: "Context", render: renderContext },
  gateway: { title: "Gateway", render: renderGateway },
  changes: { title: "Changes", render: renderChanges },
  agents: { title: "Agents", render: renderAgents },
};

let shownView = null;
// What a redraw can hand focus back to: controls with a data-focus key, and table rows.
const FOCUSABLE = "[data-focus], tr[data-key]";
// Places that show one project's setup. For a picked project no longer on the list they say so
// instead; Changes and Agents draw as usual.
const PROJECT_PLACES = ["overview", "library", "kits", "context", "gateway"];
// Places where the top search finds on the page itself. On the others it sends the search to the
// Library. A map page's render returns what the search found there.
const MAP_PAGES = ["gateway", "library"];

function renderPlace() {
  if (shownView !== state.view && isPanelOpen()) closePanel({ instant: true, keepSelection: true, focus: false });
  const samePlace = shownView === state.view;
  if (!samePlace && PLACES[shownView]?.leave) PLACES[shownView].leave();
  shownView = state.view;
  const main = $("#main");
  // The page says which place it shows, for the few rules that differ by place.
  main.dataset.place = state.view;
  // A redraw of the same place keeps keyboard focus on the same row, tab, filter or menu.
  const focused = samePlace && main.contains(document.activeElement) ? document.activeElement.closest(FOCUSABLE) : null;
  const key = focused ? focusKey(focused) : null;
  const place = PLACES[state.view] || PLACES.overview;
  // A redraw of the same place notes where its rows were, so they can move from there.
  const before = samePlace && place.snapshot ? place.snapshot() : null;
  // A redraw of the same place keeps its scroll: an empty page in between would set it to the top.
  const content = document.getElementById("content");
  const scrolled = samePlace && content ? content.scrollTop : 0;
  main.replaceChildren();
  // A page sets its own hint line while it draws; none inherits the last page's. A hint shown on
  // the place left folds behind its "i" from now on.
  if (!samePlace) foldShownHints();
  setHint("");
  let found = null;
  // `again`: the same place draws again, so a page may keep what it drew (the Gateway's map).
  if (PROJECT_PLACES.includes(state.view) && projectGone()) main.append(el("h1", null, place.title), callout(GONE_PROJECT));
  else found = place.render(main, { again: samePlace });
  if (scrolled && content.scrollTop !== scrolled) content.scrollTop = scrolled;
  if (place.settle) place.settle(before);
  // A page that placed the focus itself keeps it.
  if (key && document.activeElement === document.body) {
    const same = $$(FOCUSABLE, main).find((node) => focusKey(node) === key);
    if (same) same.focus({ preventScroll: true });
  }
  document.title = `${place.title} · Kitden`;
  for (const link of $$(".nav a")) {
    if (link.dataset.view === state.view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  glide($(".nav"), $('.nav a[aria-current="page"]'), "nav");
  renderShell();
  drawChip(MAP_PAGES.includes(state.view) ? found : null);
  // The tray's line depends on the place ("Click one on the map to take it out." only on the
  // Gateway's map). A redraw of the page never takes the dock from a toast.
  drawTray(tray, { toastStays: true });
}

// One search box for the whole setup, the same words on every place (index.html has them): a
// search goes where something of that name is (store.js searchPlace).
export const SEARCH_WORDS = "Search skills, plugins, servers and tools";

// The Overview's count in the rail and the Where list follow the data.
function renderShell() {
  const overview = current("overview");
  rollTo($("#nav-attention"), overview && overview.counts.attention ? overview.counts.attention : "");
  // The time of the last reload where every read worked, and a note when the latest one failed.
  const { lastGoodRead, lastReadFailed } = freshness;
  const time = lastGoodRead ? new Date(lastGoodRead).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "…";
  $("#scanned").textContent = `${time}${lastReadFailed ? " · could not refresh" : ""}`;

  drawPicker();
  if ($("#q") !== document.activeElement) $("#q").value = state.q;
}

// The project picker (parts.js projectMenu), drawn again when the list, a count or the pick
// changes. A picked project no longer on the list has a row of its own, so the picker never says
// All projects for it. While the list is unread, a picked project keeps the page's "…". A menu
// still fading out (a pick closes it as the page changes) finishes first. After a pick the new
// name rolls in from the old one.
function drawPicker() {
  const box = $("#where-box");
  const fading = box.firstElementChild && box.firstElementChild.fading;
  if (fading) {
    fading.then(drawPicker);
    return;
  }
  box.classList.toggle("project", Boolean(state.project));
  if (data.projects === null && state.project) return;
  const projects = data.projects || [];
  const signature = JSON.stringify([projects.map(({ id, path, exists, own_rules, own, parent }) => [id, path, exists, own_rules, own, parent]), state.project]);
  if (box.dataset.projects === signature) return;
  box.dataset.projects = signature;
  const name = $("#where-picked");
  const from = name && box.dataset.pick !== undefined && box.dataset.pick !== state.project ? (name.lastElementChild || name).textContent : null;
  box.dataset.pick = state.project;
  const had = box.contains(document.activeElement);
  box.replaceChildren(projectMenu(projects, state.project, (id) => switchProject(id).catch(reportError), from));
  if (had) $("#where").focus({ preventScroll: true });
}

// A scope change cross-fades the page (the Library morphs its cells instead). The Library's
// rows are read beside everything else, so the page draws once with both.
async function refresh({ fade = false } = {}) {
  await Promise.all([reload(), loadLibrary()]);
  await afterPress(() => { if (fade) transition(renderPlace); else renderPlace(); });
}

// Another project is picked (store.js switchProject, or an address on the Gateway): Details close,
// the old page waits faded until the new project is read and cross-fades, and the Library's cells
// turn into their new states. The Gateway changes in place instead (gateway.js): it neither fades
// nor cross-fades, and its Details stay, taking no press until the read ends (holdPanel). The
// Library's map keeps its Details the same way (library-details.js).
function refreshForProject() {
  closeForProject();
  drawPicker();
  // On the Library, each cell turns into its state in the new scope instead of jumping.
  if (state.view === "library") morphOnNextRender();
  const main = $("#main");
  main.classList.add("pending");
  main.setAttribute("aria-busy", "true");
  const read = refresh({ fade: !["library", "gateway"].includes(state.view) });
  return (MAP_PAGES.includes(state.view) ? holdPanel(read) : read).catch(reportError).finally(() => {
    main.classList.remove("pending");
    main.removeAttribute("aria-busy");
  });
}

// The icons of the rail, the project button and the search box. The page holds only their words.
function drawIcons() {
  $('.nav [data-view="overview"]').prepend(icon("house"));
  $('.nav [data-view="library"]').prepend(icon("library"));
  $('.nav [data-view="kits"]').prepend(icon("layers"));
  $('.nav [data-view="context"]').prepend(icon("gauge"));
  $('.nav [data-view="gateway"]').prepend(icon("network"));
  $('.nav [data-view="changes"]').prepend(icon("history"));
  $("#clients").prepend(icon("monitor", 14));
  $("#theme").prepend(icon("sun-moon", 14));
  $(".search").prepend(icon("search", 14));
  // Until the project list is read, the button is switched off; projectMenu draws its own after.
  const waiting = projectButton("…");
  waiting.disabled = true;
  $("#where").replaceWith(waiting);
}

// Theme: follows the system until the switch is used; the new theme spreads in a circle.
const THEME_KEY = "kitden-theme";
const OLD_THEME_KEY = "agentsetup-theme"; // the working name; read once so the choice carries over
function currentTheme() {
  const set = document.documentElement.dataset.theme;
  if (set) return set;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
function applyTheme(theme) {
  if (theme) document.documentElement.dataset.theme = theme;
  // The button always says "Appearance"; its hover text names the theme a press gives.
  $("#theme").title = currentTheme() === "dark" ? "Switch to light theme" : "Switch to dark theme";
}
function switchTheme(event) {
  const next = currentTheme() === "dark" ? "light" : "dark";
  try { localStorage.setItem(THEME_KEY, next); } catch { /* private window */ }
  const t = transition(() => applyTheme(next), "theme-switch");
  if (!t) return;
  const x = event.clientX || innerWidth / 2;
  const y = event.clientY || innerHeight / 2;
  const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  t.ready.then(() => document.documentElement.animate(
    { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
    { duration: 520, easing: "cubic-bezier(0.77, 0, 0.175, 1)", pseudoElement: "::view-transition-new(root)" },
  )).catch(() => {});
}

// Each failed scan is said once. `at` names it: the server's event and the Rescan button's answer
// carry the same one, and a new event stream hears the last one again. An answer with none is said.
let failedAt = 0;
function sayFailed(at) {
  if (at && at <= failedAt) return;
  failedAt = at || failedAt;
  toast(SCAN_FAILED);
}

async function rescan() {
  if ($("#rescan").dataset.working) return;
  scan.asked = true;
  readStarts();
  await busyWhile($("#rescan"), (async () => {
    try {
      const { ok, data: got } = await postJson("/api/rescan").finally(() => { scan.asked = false; });
      // The event that says a scan ended may never come. If another scan runs, the Kit's answer says so.
      if (ok) {
        scan.running = false;
        $("#topbar").classList.remove("scanning");
      } else sayFailed(got?.failed_at);
    } catch (error) {
      // No answer: what waits for the read that follows a scan still gets one.
      await refresh().catch(() => {});
      throw error;
    }
    await refresh();
    refreshRestarts();
  })());
}

// A live rescan redraws the page and open Details (review.js detailsAgain), except while a change
// runs or the panel holds it (panel.js holding): then it waits, and runs once they are done if
// nothing newer was loaded meanwhile. Closing a menu moves focus, which catches up.
let missedAt = 0;

function liveRefresh() {
  if (busy.change || holding()) {
    missedAt = performance.now();
    return;
  }
  missedAt = 0;
  refresh().then(detailsAgain).catch(reportError);
}

function catchUp() {
  if (missedAt && missedAt > freshness.reloadStartedAt) liveRefresh();
  else missedAt = 0;
}

// The first scan says what it still reads, and a bar under the top bar fills as each step ends.
// It shows only when the wait is long enough to notice, so a quick start never blinks; the
// words appear with it (a screen reader hears them then, not before), and at the end the bar
// fills up before it goes.
const SCAN_LINE_DELAY_MS = 1000;
const SCAN_LINE_END_MS = 400;
let scanLineTimer = null;
let scanning = null; // the last line, while the first scan still reads something

// The Library's lines about sources still read show and change with this line (library.js).
function drawScan() {
  const bar = $("#topbar");
  bar.style.setProperty("--scan-done", String(scanning.share));
  $("#scan-status").textContent = scanning.text;
  bar.classList.add("progress");
  showSources(data.progress);
}

function showScan(view) {
  const bar = $("#topbar");
  // The Overview's map may be drawn before the first progress came: its client blocks draw
  // again to say "Checking the version…".
  const opened = versionsOpened(data.progress, view);
  data.progress = view;
  if (opened) document.dispatchEvent(new CustomEvent("kitden:versions"));
  scanning = scanLine(view);
  if (scanning) {
    if (bar.classList.contains("progress")) drawScan();
    else if (!scanLineTimer) {
      scanLineTimer = setTimeout(() => {
        scanLineTimer = null;
        if (scanning) drawScan();
      }, SCAN_LINE_DELAY_MS);
    }
    return;
  }
  clearTimeout(scanLineTimer);
  scanLineTimer = null;
  showSources(view);
  if (!bar.classList.contains("progress")) return;
  bar.style.setProperty("--scan-done", "1");
  setTimeout(() => {
    if (scanning) return;
    bar.classList.remove("progress");
    $("#scan-status").textContent = "";
  }, SCAN_LINE_END_MS);
}

function readScan() {
  getJson("/api/progress").then(showScan).catch(() => {});
}

// A rail link opens its place fresh: the project stays, and no Details opens. The Library's rows
// and its map are read first (up to a moment), so the page changes once, already full, instead of
// a skeleton turning into a table after the change.
async function openPlace(view) {
  // The page may open a moment later: a Kit link that waits goes at the press.
  if (view !== "kits") wantKitLink(null);
  if (view === "library" && state.view !== "library") await raceSlow(Promise.all([loadLibraryFor({}), readLibraryMap()]), 300);
  go(view);
}

// A hidden tab lets its event stream go after a minute: the browser allows only six connections
// to one address, so streams of tabs left open would leave none for a new tab. It checks in
// every minute instead, so the page knows it is open (TAB_SEEN_S in app.py), and on return it
// opens the stream again and reads what changed meanwhile.
const HIDDEN_CLOSE_MS = 60000;
const CHECK_IN_MS = 60000;

function listen() {
  let events = null;
  let closing = 0;
  let checkIn = 0;
  // Whether the page was read before the stream that opens now: a scan may have ended unheard.
  let missed = false;
  const connect = () => {
    events = new EventSource("/api/events");
    // Read where the first scan is on every (re)connect: steps sent while not connected are lost.
    events.addEventListener("open", readScan);
    // So is the end of a scan: open again after a break or a return, the page reads everything, and
    // the Kit's file is old at once, also when that read waits. If a scan still runs, the server
    // queues rescan_started for the new stream (app.py). That may come after the answers of the
    // read: the Kit's own answer says that a scan runs.
    events.addEventListener("open", () => {
      if (missed) {
        scan.running = false;
        readStarts();
        liveRefresh();
      }
      missed = true;
    });
    events.addEventListener("scan_progress", (event) => {
      try { showScan(JSON.parse(event.data)); } catch { /* a broken message changes nothing */ }
    });
    // While the first scan's line runs, it already says that a scan runs: no sweep on top.
    events.addEventListener("rescan_started", () => {
      scan.running = true;
      readStarts();
      if (!scanning) $("#topbar").classList.add("scanning");
    });
    // It comes before rescan_finished, and first on a stream that opens after a failed scan.
    events.addEventListener("scan_failed", (event) => {
      try { sayFailed(JSON.parse(event.data).at); } catch { /* a broken message changes nothing */ }
    });
    // How many steps of a running change are done; the tray's Apply counts them.
    events.addEventListener("change_progress", (event) => {
      let detail = null;
      try { detail = JSON.parse(event.data); } catch { return; }
      document.dispatchEvent(new CustomEvent("kitden:progress", { detail }));
    });
    // A refresh of the Kitden gateway's tool lists ended, also after a failure: an open tool
    // list reads them again, and the page draws again, so a server just applied shows its tools.
    events.addEventListener("gateway_tools", () => { document.dispatchEvent(new CustomEvent("kitden:tools")); liveRefresh(); });
    // The clients' versions were read in the background, also after a failure: the Clients card
    // reads them again.
    events.addEventListener("versions", () => document.dispatchEvent(new CustomEvent("kitden:versions")));
    // The tray asks whether its files changed since the preview (checkTrayStale), also while
    // someone types: only the page's redraw waits. A Kit document made while the scan ran is
    // from the old setup: it goes stale now, not when the deferred read starts.
    events.addEventListener("rescan_finished", () => {
      scan.running = false;
      readStarts();
      $("#topbar").classList.remove("scanning");
      checkTrayStale().catch(reportError);
      liveRefresh();
    });
  };
  connect();
  // A reload or a closed tab would drop the changes in preview: the browser asks first.
  window.addEventListener("beforeunload", (event) => { if (leaveWarns()) event.preventDefault(); });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      clearTimeout(closing);
      closing = setTimeout(() => {
        if (!events) return;
        events.close();
        events = null;
        scan.running = false; // its end is not heard; the return reads everything
        checkIn = setInterval(readScan, CHECK_IN_MS);
      }, HIDDEN_CLOSE_MS);
      return;
    }
    clearTimeout(closing);
    clearInterval(checkIn);
    if (events) return;
    missed = true;
    connect();
    // The stream may open late or never: the page reads now too, and again when it opens. The Kit's
    // file is old now, not when a read that waits starts.
    readStarts();
    checkTrayStale().catch(reportError);
    liveRefresh();
  });
  onIdle(() => setTimeout(catchUp, 800));
  const letGo = () => setTimeout(() => { if (!holding()) catchUp(); }, 0);
  for (const node of [$("#main"), $("#drawer")]) node.addEventListener("focusout", letGo);
  // A step's Back puts the card in the panel (once the step has slid out), and Close closes it.
  new MutationObserver(letGo).observe($("#drawer"), { childList: true, attributeFilter: ["class"] });
}

// A Kit link in the address (#kit=…, from `kitden open <link>` or typed in) leaves it before
// anything reads it: the address says the Kits page, on the same project. Returns the link, or null.
function takeLinkFromAddress() {
  const given = takeKitLink(location.hash);
  if (location.hash.startsWith("#kit=")) history.replaceState(null, "", `${location.pathname}${location.search}${hashFor({ ...state, view: "kits", q: "", selected: null })}`);
  return given;
}

// The start reads (clients, projects, about) a Kit link waits for; the newest address's link
// opens, never in the demo. A person who opened another page meanwhile stays there: the link is
// dropped. `had`: what had the focus when the link came (kits-page.js openLink).
let startReads = Promise.resolve();
const waitingLinks = addressLinks(({ link, visit, had }, newest) => data.demo || afterPress(() => {
  if (newest() && visit === visits.n) openLink(link, had);
}), () => startReads);
const wantKitLink = (link) => waitingLinks(link && { link, visit: visits.n, had: document.activeElement });

// Back, Forward or an edited address. A Kit link is taken out first and, as at the start, waits
// in its field until Open; nothing is read. Any later address drops a link still waiting.
const addressChanged = addressHandler({ take: takeLinkFromAddress, follow: fromAddress, want: wantKitLink, here: () => location.href });

// The address followed (store.js followHash). Unknown places (like the skip link's #main) are
// ignored; another project closes the panel and is read. On the Gateway another project changes
// the page in place, as the picker does. The Library's map lets its open item go first.
function fromAddress() {
  const change = followHash(location.hash, { before: letGoForAddress });
  if (!change) return;
  if (change.inPlace) {
    refreshForProject();
    return;
  }
  closeForProject();
  if (!change.same && change.newProject) refresh().catch(reportError);
  // Back or Forward to another chat on Context: that chat is read, then drawn.
  else if (change.newChat && state.view === "context") loadContext().then(() => afterPress(renderPlace)).catch(reportError);
}

function start() {
  // A Kit link from `kitden open <link>` (#kit=…) leaves the address before anything reads it:
  // the page opens on Kits, and the link waits in its field until Open.
  const kitLinkGiven = takeLinkFromAddress();
  drawIcons();
  let saved = null;
  try { saved = localStorage.getItem(THEME_KEY) || localStorage.getItem(OLD_THEME_KEY); } catch { saved = null; }
  applyTheme(saved);
  Object.assign(state, parseHash(location.hash));
  // A link with a selection opens that item once its place has drawn it.
  arrival.pending = Boolean(state.selected);
  if (isOldAddress(location.hash)) setState({});
  setRenderer(renderPlace);
  setSwitcher(refreshForProject);

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-view]");
    if (!link) return;
    event.preventDefault();
    openPlace(link.dataset.view).catch(reportError);
  });
  window.addEventListener("hashchange", addressChanged);
  window.addEventListener("popstate", addressChanged);
  $(".skip").addEventListener("click", (event) => {
    event.preventDefault();
    $("#main").focus();
  });
  // The search stays on the place: it replaces the address entry and draws again, and the focus
  // stays in the box (only the page is drawn again).
  $("#q").addEventListener("input", (event) => {
    const q = event.target.value.trim();
    // The Library and the Gateway find on themselves; a search goes to the other when only the
    // other has that name, and from any other place to where the name is.
    go(searchPlace(state.view, q), { q });
    // What was not read yet may hold the name: once read, the same search may go there, unless
    // the person has typed on or gone to another place meanwhile.
    const from = state.view;
    readForSearch().then(() => {
      if ($("#q").value.trim() !== q || state.view !== from) return;
      const place = searchPlace(state.view, q);
      if (place !== state.view) go(place, { q });
    });
  });
  // Escape clears a search on a map page. Details stay open: only the next Escape closes them.
  $("#q").addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !MAP_PAGES.includes(state.view) || !state.q) return;
    event.preventDefault();
    event.stopPropagation();
    event.target.value = "";
    go(state.view, { q: "" });
  });
  document.addEventListener("keydown", (event) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
    // Details floating beside the page leave the page usable; only the drawer over it is modal.
    const modal = isPanelOpen() && !$("#drawer").classList.contains("floating");
    if (event.key === "/" && !typing && !modal) {
      event.preventDefault();
      $("#q").focus();
    }
  });
  $("#clients").addEventListener("click", showChoice);
  $("#theme").addEventListener("click", switchTheme);
  $("#rescan").addEventListener("click", () => rescan().catch(reportError));
  initPanel();
  initLibraryDetails();
  initDock();
  startGlow($("#content"));
  startLogo($(".brand"));
  startTips();
  startPresses();
  startUpdate($("#update-spot"));
  startRestarts($("#restarts"));

  // Markers measured before a font arrived sit on the old widths; a resize re-seats them.
  document.fonts?.addEventListener("loadingdone", () => dispatchEvent(new Event("resize")));
  renderPlace();
  // Once per start: whether this is the demo. It answers before the first scan.
  const aboutRead = getJson("/api/about")
    .then((about) => {
      setSecretsWord(about.secrets);
      data.demo = about.demo === true;
      const tag = demoTag(about);
      if (tag) $(".brand").append(tag);
    })
    .catch(() => { data.demo ??= false; }) // not read: taken as no demo
    .then(demoKnown)
    .catch(reportError);
  const shared = loadShared();
  shared.then(refresh).catch(reportError);
  // Once the clients and projects are read; never in the demo.
  startReads = Promise.all([shared, aboutRead]);
  startReads.catch(() => {}); // said where each read is used; a link then does not open
  wantKitLink(kitLinkGiven);
  listen();
}

start();
