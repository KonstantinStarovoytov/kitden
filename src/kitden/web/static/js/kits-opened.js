// The Kits page's screen for a Kit file that someone sent: the Kit on the left, the client on the
// right, drawn as the Library's comparison (library-mirror.js). Each row says what the server says
// of it (kits.js rowLook), in file order. The session (kits.js kitSession) holds the file's text and
// asks; nothing about the Kit is stored, and the file's own name is not read.
//
// The page (kits-page.js) owns the opened Kit and tells it of each read of the setup: its rows are old
// (faded) from the start of one until a comparison asked after it is in. It is { session, client (its
// own, not the shelf's), view (the session's last), name (the Kit's, "" when it has none), scanFailed
// (the last answer was made after a failed scan), nodes }. The nodes are made once and
// put back at each draw; the rows are made again only when they differ (`nodes.rows`, `nodes.body` and
// `nodes.client` say what is drawn).
import { el, button, icon, reportError } from "./dom.js";
import { clientPill, COMPARE_AGAIN, fileInput, KIND_ICONS, KIT_TITLE, kitSession, readKitFile, REPLACE, rowLook, SCAN_FAILED, startProject } from "./kits.js";
import { cell } from "./library-mirror.js";
import { CLIENT_NAMES, mark } from "./parts.js";
import { afterPress } from "./press.js";

const write = (node, words) => { if (node.textContent !== words) node.textContent = words; };

// A Kit to show, with no file yet: `session.file(result)` gives it one. `leave()`: back to the shelf.
export function openedKit({ client, leave }) {
  const opened = { client, view: null, name: "", scanFailed: false, nodes: null };
  // The state is kept at once; a press under way delays only its drawing, which shows the latest.
  const show = (view) => {
    opened.view = view;
    if (view.state === "rows") opened.name = view.name || "";
    else if (["invalid", "idle"].includes(view.state)) opened.name = "";
    // The rows kept while they are compared again are still of the setup from before.
    if (!(view.state === "loading" && view.rows)) opened.scanFailed = Boolean(view.scanFailed);
    afterPress(() => update(opened));
  };
  opened.session = kitSession({ show });
  opened.nodes = makeNodes(opened, leave);
  opened.session.target({ project: startProject(), client }).catch(reportError);
  return opened;
}

function makeNodes(opened, leave) {
  const back = button("Kits", leave, "btn ghost small kits-back");
  back.prepend(icon("arrow-left", 14));
  back.dataset.focus = "kits:back";
  const title = el("h1", null, KIT_TITLE);
  const pill = clientPill({ client: opened.client, key: "kits-opened-client", focus: "kits:opened-client", pick: (id) => {
    opened.client = id;
    pill.take(id);
    opened.session.target({ client: id }).catch(reportError);
  } });
  const input = fileInput((file) => {
    opened.name = "";
    return opened.session.pick(readKitFile(file));
  });
  // Not given ask's promise, which would turn the button off (dom.js button).
  const compare = button(COMPARE_AGAIN, () => { opened.session.ask().catch(reportError); }, "btn ghost small");
  compare.dataset.focus = "kits:compare";
  const replace = button(REPLACE, () => { input.click(); }, "btn ghost small");
  replace.dataset.focus = "kits:replace";
  const acts = el("div", "kits-opened-acts");
  acts.append(compare, replace, input, pill.node);
  const head = el("div", "page-head kits-head kits-opened-head");
  head.append(title, acts);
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
  return { back, head, title, compare, replace, pill, say, heads, theirs, list, grid, client: null, rows: null, body: null };
}

// The sign between two cells, or the warning mark in one: the server's status is its name.
function signNode(glyph, status, warn) {
  const node = el("span", warn ? "kit-sign warn" : "kit-sign");
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", status);
  node.title = status;
  node.append(icon(glyph));
  return node;
}

function rowNode(row) {
  const look = rowLook(row, false);
  const warn = look.client === "warn" || look.sign === "equal-not";
  const glyph = KIND_ICONS[row.kind] || "file-text";
  const node = el("div", "kit-item");
  node.setAttribute("role", "listitem");
  node.dataset.kit = row.key;
  node.append(cell(row, glyph), look.sign ? signNode(look.sign, row.status, warn) : el("span"));
  if (look.client === "flat") {
    node.append(el("span", "kit-flat", look.words));
    return node;
  }
  const theirs = cell(row, glyph);
  if (look.client === "warn") theirs.append(signNode("triangle-alert", row.status, true));
  node.append(theirs);
  if (look.words) node.append(el("p", warn ? "note mirror-note warn" : "note mirror-note", look.words));
  return node;
}

// The empty places of three rows, while a first answer is out.
const emptyPlaces = () => [0, 1, 2].flatMap(() => [el("span", "sk"), el("span"), el("span", "sk")]);

// Show the latest view on the nodes that are there.
function update({ session, client, view, name, scanFailed, nodes }) {
  const waits = view.state === "loading";
  write(nodes.title, name || KIT_TITLE);
  write(nodes.say, scanFailed ? SCAN_FAILED : view.message || "");
  nodes.say.classList.toggle("error", ["invalid", "failed"].includes(view.state));
  const again = session.held && Boolean(session.project);
  if (!again && document.activeElement === nodes.compare) nodes.replace.focus({ preventScroll: true });
  nodes.compare.hidden = !again;
  if (nodes.client !== client) nodes.theirs.replaceChildren(mark(client), CLIENT_NAMES[client] || client);
  nodes.client = client;
  if (view.rows) {
    const rows = JSON.stringify(view.rows);
    if (rows !== nodes.rows) nodes.list.replaceChildren(...view.rows.map(rowNode));
    nodes.rows = rows;
  }
  const body = view.rows ? "rows" : waits ? "empty" : "none";
  if (body !== nodes.body) nodes.grid.replaceChildren(...nodes.heads, ...(body === "rows" ? [nodes.list] : body === "empty" ? emptyPlaces() : []));
  nodes.body = body;
  nodes.grid.hidden = body === "none";
  // After a failed scan nothing is on its way: the rows only fade.
  nodes.grid.classList.toggle("kit-old", body === "rows" && (waits || Boolean(view.stale)));
  nodes.grid.setAttribute("aria-busy", String(waits || Boolean(view.stale && !scanFailed)));
}

// Compare the opened Kit with the top bar's project, when that is another one now.
export function syncOpened({ session }) {
  const project = startProject();
  if (session.project !== project) session.target({ project }).catch(reportError);
}

// Draw the opened Kit in `main`.
export function drawOpened(main, { nodes }) {
  main.append(nodes.back, nodes.head, nodes.say, nodes.grid);
  nodes.pill.place();
}

// The Kit goes: its text is forgotten, and no answer comes after it.
export function dropOpened({ session }) {
  session.drop();
}
