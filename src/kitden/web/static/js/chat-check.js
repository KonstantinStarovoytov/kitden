// Check a new chat (plan F) in a change's Details on Changes: how the skills an applied change
// named appeared in one later chat the person picks, read from GET /api/changes/{id}/chat only
// after the pick. It is evidence from one chat log, apart from the change's own state (Applied and
// checked), which it never changes. Nothing is kept: no storage, no address, nothing after Details
// close. The chat menu, the rows and the guard that drops an answer the page no longer waits for are
// the comparison's (chat-compare.js, parts.js chatMenu); changes.js places the control and the area.
import { getAnswer, query } from "./api.js";
import { button, byKeys, el, reportError } from "./dom.js";
import { compareAsker, headRow, sideLine, skillRow } from "./chat-compare.js";
import { isPanelOpen, panelState } from "./panel.js";
import { chatMenu, CLIENT_NAMES, folderName, mark } from "./parts.js";
import { busy, data, freshness, loadChats, onBusy, state } from "./store.js";
import { onTray } from "./tray.js";

export const CHECK = {
  button: "Check a new chat",
  project: "Choose a project",
  clients: "Clients",
  projects: "Projects",
  again: "Start a new chat in this project, then check again.",
  // The comparison's word for a list that may not hold every skill (views/words.py
  // UNKNOWN_LIST_INCOMPLETE).
  incomplete: "List may be incomplete",
};
// The server's 409 sentences about the change itself (views/words.py CHECK_*): the change is not
// what the page shows any more. Every other 409 is about the chat.
export const ABOUT_CHANGE = [
  "Change not in place",
  "No chat check for this change",
  "Change does not reach this client",
  "Change does not reach this project",
  "Change made in another project",
];
// The one 409 about the chat that a new chat can answer (views/words.py CHECK_NO_NEW_LIST).
export const NO_NEW_LIST = "No skill list since the change";
// The five words of a list, in the comparison's order (views/words.py SEEN_*).
const SEEN = ["Full description", "Name only", "Shortened", "Not listed", "Unknown"];

// The one request: the change, then the client, the project id and the chat id, nothing else.
export function checkUrl(id, { client, project, chat }) {
  return `/api/changes/${encodeURIComponent(id)}/chat${query({ client, project, chat })}`;
}

// A limit change's counts as the server gives them, in the five words' order: the list's lines,
// so never "all skills".
export function countsLine(counts) {
  const rank = (word) => (SEEN.includes(word) ? SEEN.indexOf(word) : SEEN.length);
  return Object.keys(counts).sort((a, b) => rank(a) - rank(b)).map((word) => `${word}: ${counts[word]}`).join(" · ");
}

// The answer's nodes: the chat as a side says it, "List may be incomplete" when the list may not
// hold every skill, the counts of a limit change, and one row per named skill.
export function answerNodes(answer) {
  const nodes = [el("p", "chatcheck-head", `${CLIENT_NAMES[answer.client] || answer.client} · ${sideLine(answer.chat)}`)];
  if (!answer.complete) nodes.push(el("p", "cmp-note", CHECK.incomplete));
  if (answer.counts && Object.keys(answer.counts).length) nodes.push(el("p", "cmp-counts", countsLine(answer.counts)));
  if (answer.rows.length) {
    const sides = [{ key: "seen", name: answer.chat.date }];
    const table = el("div", "cmp-table");
    table.setAttribute("role", "table");
    table.setAttribute("aria-label", CHECK.button);
    table.append(headRow(sides), ...answer.rows.map((row) => skillRow({ ...row, result: "seen" }, sides)));
    nodes.push(table);
  }
  return nodes;
}

// A 409 about the chat: the server's sentence, and the way to get a list when there is none since
// the change.
export function sayNodes(detail) {
  const nodes = [el("p", "chatcheck-say", detail)];
  if (detail === NO_NEW_LIST) nodes.push(el("p", "why", CHECK.again));
  return nodes;
}

// The one check open: it closes when a change starts being written (an Undo, an Apply) or the
// tray changes (Redo…).
let live = null;
onBusy(() => {
  if (busy.change && live) live.close();
});
let trayKeys = "";
onTray((tray) => {
  const keys = tray.rows.map((row) => row.key).join("|");
  if (keys === trayKeys) return;
  trayKeys = keys;
  if (live) live.close();
});

// The picks of the check in Details, so the same Details drawn again (a rescan) keep it: the change's
// id, state and time, and the client, project and chat. In the page's memory only.
let kept = null;

// The control and its area for one entry, or null when the server offers no check. `changeGone(
// detail)`: a 409 about the change. `answered()`: an answer was drawn (the entry is read again).
// `again`: the same Details drawn again; the check picked for the same change, in the same state
// and with the same time, is carried over and asked once more.
export function checkControl(entry, { changeGone, answered, again = false }) {
  const offer = entry.chat_check;
  if (!offer) return null;
  const key = `${entry.id}|${entry.state}|${offer.since}`;
  const carried = again && kept && kept.key === key ? kept : null;
  kept = carried;
  const pick = { client: offer.clients.length === 1 ? offer.clients[0] : null, project: offer.project, chat: null };
  const area = el("div", "chatcheck");
  area.hidden = true;
  const picks = el("div", "chatcheck-pick");
  const answer = el("div", "chatcheck-answer cmp");
  answer.setAttribute("tabindex", "-1");
  answer.setAttribute("role", "group");
  answer.setAttribute("aria-label", CHECK.button);
  area.append(picks, answer);
  const ready = () => Boolean(pick.client && pick.project);
  // The chat list and its pick belong to the client and project it was read for: a list read for
  // an earlier choice is read again, and a pick from it is not asked.
  const choice = () => `${pick.client}|${pick.project}`;
  let listFor = null;
  const load = async () => {
    const asked = choice();
    const got = await loadChats(pick.client, pick.project);
    if (asked !== choice()) return null;
    listFor = asked;
    return got.chats;
  };
  const words = { id: "check", empty: CHECK.again, className: "btn", before };
  const onChat = (chat) => {
    if (listFor === choice()) ask(chat);
  };
  const menu = chatMenu(CHECK.button, load, null, onChat, `check:${entry.id}`, words);
  menu.classList.add("chatcheck-box");
  const trigger = menu.children[0];
  const me = { close };

  // Before the chat menu opens: the client and the project it needs, asked in the area.
  function before() {
    live = me;
    if (ready()) return true;
    drawPicks(true);
    return false;
  }

  function drawPicks(focus) {
    const parts = [];
    if (offer.clients.length > 1) {
      const group = el("div", "chatcheck-clients");
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", CHECK.clients);
      for (const client of offer.clients) {
        const chip = button(null, () => pickClient(client), "btn small chatcheck-client");
        const tile = mark(client);
        tile.setAttribute("aria-hidden", "true");
        chip.append(tile, el("span", null, CLIENT_NAMES[client] || client));
        chip.setAttribute("aria-pressed", String(pick.client === client));
        chip.dataset.focus = `check-client:${client}`;
        group.append(chip);
      }
      parts.push(group);
    }
    if (!offer.project) parts.push(projectMenu());
    picks.replaceChildren(...parts);
    area.hidden = false;
    if (!focus) return;
    const first = pick.client ? projectTrigger : clientChip(0);
    if (first) first.focus();
  }

  // The known projects, less the one the change does not reach: the page's own list.
  let projectTrigger = null;
  function projectMenu() {
    // Two projects of one folder name say their parent folder, as the page's project menu does.
    const rows = (data.projects || []).filter((p) => p.id !== offer.not_in).map((p) => ({ id: p.id, label: folderName(p.path), sub: p.parent ? `in ${p.parent}` : null, kind: "project" }));
    const shown = rows.find((row) => row.id === pick.project);
    const box = chatMenu(shown ? shown.label : CHECK.project, async () => rows, pick.project, pickProject, "check-project", { id: "check-project", name: CHECK.projects });
    box.classList.add("chatcheck-box", "chatcheck-project");
    projectTrigger = box.children[0];
    return box;
  }
  const clientChip = (i) => picks.children[0] && picks.children[0].children[i];

  function pickClient(client) {
    if (pick.client !== client) forget();
    pick.client = client;
    remember();
    afterPick();
  }

  function pickProject(id) {
    if (pick.project !== id) forget();
    pick.project = id;
    remember();
    afterPick();
  }

  const remember = () => { kept = { key, ...pick }; };

  // With the client and the project known, the chat menu opens at once; else the next pick has focus.
  function afterPick() {
    drawPicks(!ready());
    if (ready()) menu.openMenu(byKeys());
  }

  // A new pick: the answer and any check on its way go.
  function forget() {
    asker.drop();
    pick.chat = null;
    answer.replaceChildren();
    paintBusy(false);
  }

  function close() {
    forget();
    area.hidden = true;
    if (live === me) live = null;
    if (kept && kept.key === key) kept = null;
  }

  // An answer is drawn only while Details show this change, in the same state, and the pick is the
  // one asked; a close, Undo, Redo… or a newer pick drops it.
  const now = () => {
    const found = (data.changes || []).find((e) => e.id === entry.id);
    return found ? `${found.state}|${found.chat_check ? found.chat_check.since : ""}` : "";
  };
  const asker = compareAsker({
    read: getAnswer,
    url: (asked) => checkUrl(entry.id, asked),
    place: () => [state.view, String(isPanelOpen()), JSON.stringify(panelState.current), String(area.isConnected), now(), pick.client, pick.project, pick.chat],
    reload: () => freshness.reloadStartedAt,
    show,
  });

  // While the answer is read (after a short wait, so a quick one never flickers) the button shows
  // busy: aria-disabled and not disabled, so it keeps the focus.
  let timer = null;
  function paintBusy(on) {
    clearTimeout(timer);
    for (const name of ["aria-busy", "aria-disabled"]) {
      if (on) trigger.setAttribute(name, "true");
      else trigger.removeAttribute(name);
    }
    trigger.classList.toggle("busy", on);
  }

  // Only the latest check ends the busy state.
  let latest = 0;
  function ask(chat) {
    live = me;
    pick.chat = chat;
    remember();
    answer.replaceChildren();
    area.hidden = false;
    const work = asker.ask({ client: pick.client, project: pick.project, chat });
    clearTimeout(timer);
    timer = setTimeout(() => paintBusy(true), 300);
    const mine = ++latest;
    const done = () => {
      if (mine === latest) paintBusy(false);
    };
    work.then(done, done);
    work.catch(reportError);
  }

  // 200: the rows; a 409 about the chat: its sentence; a 409 about the change: changes.js reads
  // the entries again. Any other answer is a failed read.
  function show(got, asked) {
    const detail = got.status === 409 && got.data && got.data.detail;
    // An answer about another client or chat than the one asked is no answer to it.
    const other = got.ok && got.data && (got.data.client !== asked.client || !got.data.chat || got.data.chat.chat !== asked.chat);
    if (other) {
      reportError(new Error("/api/changes/chat: another chat"));
      return;
    }
    if (detail && ABOUT_CHANGE.includes(detail)) {
      close();
      changeGone(detail);
      return;
    }
    if (got.ok && got.data) answer.replaceChildren(...answerNodes(got.data));
    else if (detail) answer.replaceChildren(...sayNodes(detail));
    else {
      reportError(new Error(`/api/changes/chat: ${got.status}`));
      return;
    }
    const active = document.activeElement;
    if (!active || active === document.body || active === trigger || area.contains(active)) answer.focus();
    answered();
  }

  // The same Details drawn again: the picks as they were, and the chat asked once more once the
  // area is on the page.
  if (carried) {
    live = me;
    if (offer.clients.includes(carried.client)) pick.client = carried.client;
    if (!offer.project && carried.project !== offer.not_in) pick.project = carried.project;
    if (offer.clients.length > 1 || !offer.project) drawPicks(false);
    if (carried.chat && ready()) {
      pick.chat = carried.chat;
      area.hidden = false;
      setTimeout(() => { if (area.isConnected && live === me) ask(carried.chat); }, 0);
    }
  }

  return { menu, area };
}
