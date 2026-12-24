// Context: do the skills fit in what each client sends? (the context screen's prototype,
// design/kitden-context.html). The title, a chip per client with its lamp, a card per context
// window, the verdict, the zoom picture of the skill list, the two sides of skill pills, Details
// with a skill's switch, and "How this is counted". Every sentence and number comes from
// /api/context; the page only places them and names the parts of the picture. A switch only adds
// a `skill.rule` row to the tray, and the limit line on the skill list's bar, dragged or pressed,
// a `skill.limit` row with a place the server offers; the server then answers with the estimate
// after Apply. Several skills can be picked (Cmd or Ctrl and a press, Shift for a run in a group)
// and turned off or on together: that too only adds their rows to the tray, one per skill.
import { getAnswer } from "./api.js";
import { answersPair, canCompare, COMPARE, compareAsker, compareCard, needsTwo, otherChats, unavailableCard } from "./chat-compare.js";
import { detailsCard, followTray, keepFrom } from "./details.js";
import { chooseButton, offLine } from "./clients-choice.js";
import { FOLD_ABOVE, groupLine, groupsOf, sideOf, turnedOn, verdictParts } from "./context-groups.js";
import { button, el, icon, reportError, withFocusKey } from "./dom.js";
import { readyLibrary } from "./library.js";
import { headActions } from "./map-page.js";
import { animateTo, fold, riseHead } from "./motion.js";
import { closePanel, drawQuietly, isPanelOpen, openPanel, panelState, stepTo, whenGone } from "./panel.js";
import { banner, chatMenu, CLIENT_NAMES, folderName, mark, skeleton, STATE_WORDS, WAITING, waitsAs } from "./parts.js";
import { dragPick, pickKeys } from "./pick.js";
import { afterPress } from "./press.js";
import { ALL_PROJECTS_SCOPE, skillRuleBody, skillSwitch } from "./skill-switch.js";
import { context as libraryContext, OFF_ALL, ON_ALL, pluginSwitches, skillDetails } from "./library-details.js";
import { current, currentError, data, dropChat, freshness, go, goTo, libraryChoice, loadChats, loadContext, projectPath, readLibraryMap, render, retry, setContextDraft, setState, state, takeArrival, visits } from "./store.js";
import { addRowsToTray, addToTray, CONTEXT_NOTE, inTray, keyFor, onTray, ruleState, takeOut, tray, trayRow } from "./tray.js";
import { CONTEXT_PICK_TIP, leftOut, PICK_BAR } from "./words.js";

const TITLE = "Do your skills fit?";
const PILL_NUMBERS = "The number beside a skill is the length of its description, in characters.";
// The first words of an estimate stand out; a fact from the last chat has none.
const ESTIMATE = /^(After Apply, estimate:|Estimate:)/;

// The picture's own words; the rest is the server's.
const PICTURE = { window: "Context window", rest: "Rest of the window: not measured (system prompt, MCP tools, instruction files, hooks, the chat)", restTools: "Rest of the window: not measured (system prompt, instruction files, hooks, the chat)", list: "Skill list", now: "Skill list now, estimate", other: "Skill list, estimate", after: "Skill list after Apply, estimate", sent: "Sent", free: "Free" };
const OVER = { claude_code: "Over the limit: not sent", codex: "Over the limit: cut off", names: "Over the limit: left out" };
const HOW = "How this is counted";
// Said under the verdict when an Overview card asked to show a chat's skills and a newer chat
// came in since: the page shows the newer one and lights nothing.
const NEWER = "This is a newer chat than the one Overview counted.";
// After the fix's cost: Kitden writes a new limit in the user's settings only (views/words.py
// LIMIT_NOTE, CODEX_LIMIT_NOTE).
const SCOPE = "For all projects.";
// Codex's "left out" verdict also says that every other description was removed (views/words.py
// CODEX_LEFT_OUT): these words name the skills it cut to nothing (`kept`), as the Overview card
// counts them.
const REMOVED = "removed every description";
// The skill list limit (specs skill-list-limit and limit-line-control): the limit line on the bar is
// its control, and Details explain it. The sentences, the places and their numbers are the server's.
const LIMIT = { kind: "Setting", title: "Skill list limit", now: "Now", offer: "Suggested", cost: "Cost", next: "Next chats", today: "Limit now" };
// What the last Claude Code chat sent for MCP tools: the fact on the window strip and its Details.
// `last`/`picked`: the chat words of the window card's tag (views/words.py LAST_CHAT, CHAT).
const TOOLS = { lead: "MCP tools: ", kind: "MCP tools", search: "Tool search", on: "On", off: "Off in this chat", searchOff: "tool search off", names: "Names", full: "In full", loaded: "Loaded by search", servers: "Servers", unknown: "Not in your settings", last: "Last chat", picked: "Chat" };
// Why a server did not connect, by the server's key.
const TOOLS_WHY = { sign_in: "Needs sign-in", key: "Had its key refused", no_answer: "Did not answer", closed: "Closed the connection", other: "Failed" };
// The tools piece of the window strip, in %: at least TOOLS_LEAST, at most TOOLS_MOST.
const TOOLS_LEAST = 0.5;
const TOOLS_MOST = 40;
// The pointer snaps to the suggested place within SNAP of it, in % of the bar. The places past the
// furthest one the bar is drawn to (`reach`) share the bar's last part, not to scale: each sends
// the same list, and the readout gives their numbers. Each of them has at least PAST_GAP % of the
// bar (about 15 px at 800 px, a little more than the handle is wide), so the twelve places of the
// list stay apart; the bar is drawn wider than `reach` by `roomFor` to make that room.
const SNAP = 2;
const PAST_ROOM = 1.3;
const PAST_MOST = 1.5;
const PAST_GAP = 3;
const PAST_END = 98;
// How far a press on the handle moves before it is a drag: less is a press that opens Details.
const DRAG_START = 4;
// The skill list's slice of the window strip, in %: a drawing, not a measure.
const SLICE = 2;

// The window each client shows, by client id; a client starts on its first window. `client`: the
// client drawn last, kept while the page draws again with no client in the address (Details
// closed). `open`: the skill whose Details show ({ client, key }). `hot`: the skill lit by the
// pointer. `marks`: a skill's key (`skill.key`) -> its pill and pieces. A skill goes by its key, not its
// name, wherever two of one name must stay apart. `draft`: the tray's skill states the last read
// asked with, as JSON. `bar`: where each piece of the picture was, to move it from there. `how`:
// "How this is counted" is open. `line`: where the limit line's parts stood last, to move them from
// there as the bar's pieces move.
// `groups`: per client, the keys of the groups opened (a group opens to its pills); `arrive`: the
// group a link from the Library opens, glows and focuses once ({ client, key }); `shown`: the skills
// a count in the verdict names, which glow and the first of which gets focus once ({ client, keys }).
// `pick`: the skills picked (`keys`, each a `skill.key`) to turn off or on together, for one client and
// the project picked at the top, in the order they were picked (the last one picked last); `anchor`
// is where Shift starts, `left` how many the last press could not pick.
// `pills`: a skill's key -> its pill in a group, the group's key and the skill.
// `reveal`: what an Overview card asked to show (revealSkills), until the read begun after the
// press is in; `newer`: the client whose chat is newer than the one that card counted.
// `pickBar`: the bar that says how many are picked. `lineMoves()`: the limit line is being dragged,
// by pointer or keys. `hints`: per group drawn, where the line on how to pick several would go.
const noPick = () => ({ client: null, project: null, keys: new Set(), anchor: null, left: 0 });
const page = { windows: {}, client: null, open: null, hot: null, marks: new Map(), draft: "{}", bar: { at: "", spots: new Map() }, line: { at: "", lefts: new Map() }, how: false, groups: {}, arrive: null, shown: null, reveal: null, newer: null, heads: new Map(), pick: noPick(), pills: new Map(), pickBar: null, lineMoves: () => false, hints: [], slots: {} };

const fmt = (n) => n.toLocaleString("en-US");

// The client shown: the one in the address; else the one drawn last; else the first with an amber
// lamp (a problem to look at); else Claude Code.
function pickClient(cards) {
  const selected = state.selected;
  const name = selected ? (selected.kind === "client" ? selected.name : null) : page.client;
  const wanted = name ? cards.find((c) => c.client === name) : null;
  return wanted || cards.find((c) => c.lamp === "warn") || cards.find((c) => c.client === "claude_code") || cards[0];
}

const lampClass = (lamp) => (lamp === "ok" ? "lamp on" : lamp === "warn" ? "lamp warn" : "lamp");
// A window's lamp. The last chat's window (the first, when the client has a fact) takes the
// client's own lamp, so "cannot tell" is never green. An estimate is amber when its result has a
// misfit, green when it fits, grey with no limit.
function windowLamp(w, index, card) {
  if (index === 0 && card.fact) return card.lamp;
  return w.result.misfit ? "warn" : w.budget ? "ok" : "none";
}

function lampNode(lamp) {
  const node = el("i", lampClass(lamp));
  node.setAttribute("aria-hidden", "true");
  return node;
}

function chipFor(card, shown) {
  const chip = button("", () => {
    // A chat picked from the menu is the shown client's: another client shows its own default.
    const picked = Boolean(state.chat) && card !== shown;
    setState({ selected: { kind: "client", name: card.client }, ...(picked ? { chat: "" } : {}) });
    // Details of another client's skill go with it.
    if (page.open && page.open.client !== card.client) closePanel({ keepSelection: true, focus: false });
    render();
    if (picked) loadContext().then(() => afterPress(render)).catch(reportError);
  }, "ctx-client");
  chip.setAttribute("aria-label", CLIENT_NAMES[card.client] || card.client);
  chip.setAttribute("aria-pressed", String(card === shown));
  chip.classList.toggle("on", card === shown);
  chip.dataset.focus = `client:${card.client}`;
  chip.append(mark(card.client), el("span", null, CLIENT_NAMES[card.client] || card.client), lampNode(card.lamp));
  return chip;
}

// A window card. The card is no button: a button cannot hold the chat menu's button (`tag`, put
// where the tag is). Its one click target is an empty button over the whole card; only the tag
// sits above it.
function windowCard(w, index, shown, card, tag = null, compare = null) {
  // A card after the first is an estimate: quieter than the chat's, its word beside its number.
  const node = el("div", index ? "ctx-win est" : "ctx-win");
  node.classList.toggle("on", index === shown);
  const hit = button("", () => {
    page.windows[card.client] = index;
    render();
  }, "ctx-win-hit");
  hit.setAttribute("aria-pressed", String(index === shown));
  hit.setAttribute("aria-label", `${w.title}, ${w.tag}`);
  hit.dataset.focus = `window:${card.client}:${index}`;
  const short = el("span", "ctx-short");
  if (index) short.append(el("span", "ctx-est", `${w.tag}:`), " ");
  short.append(w.result.short);
  node.append(hit, lampNode(windowLamp(w, index, card)), el("b", null, w.title));
  if (!index) node.append(tag || el("em", null, w.tag));
  node.append(el("small", null, w.models));
  // Compare with… stands under the chat menu, at the end of the models' line.
  if (compare) node.append(compare);
  node.append(short);
  return node;
}

// The chat menu on the first card, in place of its tag: the client's recent chats, read when it
// opens. A pick shows that chat on Context only, and keeps it in the address.
function chatButton(card, w) {
  const load = () => loadChats(card.client).then((answer) => answer.chats);
  return chatMenu(w.tag, load, card.chat.id, (id, isDefault) => pickChat(card, isDefault ? "" : id), `chat:${card.client}`);
}

// Compare with…, beside the chat menu: the same rows less the chat shown, read when it opens, of
// the one project the chat shown belongs to (`chat_project`, also in All projects). A pick asks
// for one comparison of that chat (left) and the chat shown (right), and shows it in Details; the
// chat shown and the address stay. With no other chat the menu says what is needed.
function compareButton(card) {
  const right = card.chat.id;
  const project = card.chat_project;
  const load = () => loadChats(card.client, project).then((answer) => otherChats(answer.chats, right));
  const words = { id: "compare", name: COMPARE.list, empty: needsTwo(card.client), className: "cmp-tag" };
  const box = chatMenu(COMPARE.button, load, null, (left) => askCompare({ client: card.client, project, left, right }), `compare:${card.client}`, words);
  box.classList.add("cmp-box");
  page.compareMenu = box;
  // The list's time too: a rescan that shows the same chat with a new list is another chat shown.
  page.compareAt = `${card.client}|${project}|${right}|${(card.fact && card.fact.date) || ""}|${card.chat.listed || ""}`;
  paintCompareBusy();
  return box;
}

// The answer is drawn only while Context still shows the client, project and chat it was asked
// for and the panel shows what it showed then (a close or other Details drop it); a newer ask or
// a new visit drops it too, also one that came back to the same pick before the answer did
// (`visits`). A reload begun meanwhile (a rescan, Retry, an Apply) asks once more.
const comparing = compareAsker({
  read: getAnswer,
  place: () => [visits.n, state.view, page.client, state.project, state.chat, page.compareAt, panelState.current ? JSON.stringify(panelState.current) : ""],
  reload: () => freshness.reloadStartedAt,
  show: showCompare,
});

// While the comparison is read (after a short wait, so quick work never flickers), Compare with…
// shows busy: aria-disabled and not disabled, so it keeps the focus for Details to give back.
// A redraw meanwhile (a rescan) shows the new control busy too.
function askCompare(pair) {
  const work = comparing.ask(pair);
  const timer = setTimeout(() => {
    page.compareBusy = pair.client;
    paintCompareBusy();
  }, 300);
  const done = () => {
    clearTimeout(timer);
    page.compareBusy = null;
    paintCompareBusy();
  };
  work.then(done, done);
  work.catch(reportError);
}

function paintCompareBusy() {
  const node = page.compareMenu && page.compareMenu.children[0]; // its button
  if (!node) return;
  const on = Boolean(page.compareBusy) && node.dataset.focus === `compare:${page.compareBusy}`;
  node.classList.toggle("busy", on);
  for (const name of ["aria-busy", "aria-disabled"]) {
    if (on) node.setAttribute(name, "true");
    else node.removeAttribute(name);
  }
}

// A comparison in Details goes when the page shows another client or chat, or none (a pick, a
// rescan, Back): it keeps the client, project and chat it was asked for. Called once Compare
// with… is drawn, or is known not to be.
function closeOtherComparison() {
  const shown = panelState.current;
  if (shown && shown.type === "context-compare" && shown.at !== page.compareAt) closePanel({ keepSelection: true, focus: false });
}

// 200: the comparison of the client and the two chats asked for; 409: the server's reason and
// Compare with… again. Any other answer is a request the page should not have sent: reported as a
// failed read.
function showCompare(got, pair) {
  let card = null;
  if (got.ok && got.data && answersPair(got.data, pair)) card = compareCard(got.data);
  else if (got.status === 409 && got.data && got.data.detail) card = unavailableCard(got.data, pair.client, compareAgain);
  if (!card) {
    reportError(new Error(`/api/context/compare: ${got.status}`));
    return;
  }
  openPanel(detailsCard(card));
  panelState.current = { type: "context-compare", client: pair.client, at: page.compareAt };
}

// The panel closes (focus goes back to Compare with…; the address keeps the client, so the page
// is not drawn again) and the menu opens with its rows read again.
function compareAgain() {
  closePanel({ keepSelection: true });
  const menu = page.compareMenu;
  if (menu && menu.isConnected) menu.openMenu(true);
}

// Show this chat ("" is the default) and read the page again; focus goes back to the chat menu.
// The client goes in the address too: the chat is that client's, also when the page picked the
// client by itself (an amber lamp), so a reload shows the same client.
function pickChat(card, id) {
  setState({ chat: id, selected: { kind: "client", name: card.client } });
  loadContext()
    .then(() => {
      render();
      const again = withFocusKey(document.querySelector("#main"), `chat:${card.client}`);
      if (again) again.focus();
    })
    .catch(reportError);
}

// Under the cards on a chat picked from the menu: it is not the default, and the way back.
function otherLine(card) {
  const line = el("p", "ctx-other");
  line.append(el("span", null, card.chat.say), button(card.chat.back, () => pickChat(card, ""), "btn small"));
  return line;
}

// A sentence of the verdict, its "Estimate:" start marked. Its counting words (`links`, the
// server's) are a link to the skills they count, on the card's groups.
function sentence(say, className, links = null, card = null) {
  const node = el("p", className);
  const lead = say.match(ESTIMATE);
  if (lead) node.append(el("span", "ctx-est", lead[0]));
  const parts = verdictParts(lead ? say.slice(lead[0].length) : say, links, card ? card.skills : []);
  parts.forEach((part, i) => node.append(part.keys ? countLink(card, part, i) : part.text));
  return node;
}

// The verdict's links: the server's, and for a Codex chat that left skills out, the words that say
// every other description was removed, naming the skills cut to nothing. The server's own list
// stays as it is (its first link is the count an Overview card reads).
function verdictLinks(card, result) {
  const kept = Object.keys(result.kept || {});
  const out = card.client === "codex" && result.misfit && result.misfit.kind === "out";
  return out && kept.length ? [{ words: REMOVED, skills: kept }, ...(result.links || [])] : result.links;
}

function countLink(card, part, i) {
  const link = button(part.text, () => showSkills(card, part.keys), "ctx-count");
  link.dataset.focus = `count:${card.client}:${i}`;
  return link;
}

// The skills a count names: their groups open, the skills glow for a moment, as a link's group
// does, and the first gets focus, scrolled into view at once.
function showSkills(card, keys) {
  const opened = (page.groups[card.client] ||= new Set());
  for (const skill of card.skills) if (keys.includes(skill.key) && skill.group) opened.add(skill.group);
  page.shown = { client: card.client, keys, until: performance.now() + ARRIVE_MS, focused: false };
  render();
}

// An Overview card's "See 4 skills": Context on that client, and, once a read begun after the
// press is in, the skills that client's last chat cut, as a press on the verdict's count shows
// them. Only the client, the project and the chat the card counted are kept, in memory.
export function revealSkills(client, chat) {
  page.reveal = { client, project: state.project, chat: chat ?? null, at: Date.now(), first: true, error: data.errors.context || null };
  go("context", { selected: { kind: "client", name: client } });
}

// What an Overview card asked to show and has not shown yet, or null.
export function askedReveal() {
  const ask = page.reveal;
  return ask && { client: ask.client, project: ask.project, chat: ask.chat };
}

// The skills a last chat cut, by key, each once (views/overview.py `_affected`): those its
// count names (the first link of a result with a misfit) and those Codex cut short (`kept`).
function cutKeys(result) {
  if (!result || !result.misfit || !(result.links || []).length) return [];
  const named = [...new Set(result.links[0].skills)];
  if (named.length !== result.misfit.n) return [];
  return [...new Set([...named, ...Object.keys(result.kept || {})])];
}

// An Overview card's ask, met once its read is in: for the client, project and chat it counted.
// Another client, project or chat picked meanwhile drops it; a newer chat is shown as it is, with
// a line that says so. It is used up before anything draws, so a redraw never shows it again.
function takeReveal(card) {
  const ask = page.reveal;
  if (!ask) return;
  if (ask.project !== state.project || state.chat || card.client !== ask.client) {
    page.reveal = null;
    return;
  }
  const read = data.scope.context === ask.project && data.contextChat === "" && (data.readAt.context || 0) >= ask.at;
  if (!read) return;
  page.reveal = null;
  // No chat Kitden can read now (an unreadable log, or none): nothing to show, and no chat to
  // call newer.
  if (!card.windows.length || !card.fact) return;
  page.windows[card.client] = 0;
  if ((card.chat ? card.chat.id : null) !== ask.chat) {
    page.newer = { client: card.client, project: ask.project };
    return;
  }
  const keys = cutKeys(card.windows[0].result);
  if (keys.length) page.shown = { client: card.client, keys, until: performance.now() + ARRIVE_MS, focused: false };
}

export function renderContext(main, { again = false } = {}) {
  // A new visit starts with the groups as they start (groupsFor); a link's group opens.
  // A new visit starts with nothing picked.
  if (!again) Object.assign(page, { client: null, bar: { at: "", spots: new Map() }, line: { at: "", lefts: new Map() }, groups: {}, pick: noPick(), newer: null, slots: {} });
  // A new visit drops a comparison still on its way.
  if (!again) comparing.drop();
  page.compareMenu = null;
  page.compareAt = null;
  // An Overview card's ask lasts for the visit it opened: its first draw keeps it, any later visit
  // (Back, a rail link) drops it, so it never takes the focus there.
  if (!again && page.reveal) {
    if (page.reveal.first) page.reveal.first = false;
    else page.reveal = null;
  }
  page.marks = new Map();
  page.pills = new Map();
  page.pickBar = null;
  page.lineMoves = () => false;
  // The title, with "Choose clients…" at its right, as the Library's head.
  const head = el("div", "page-head");
  head.append(el("h1", null, TITLE), headActions(chooseButton()));
  main.append(head);
  // Nothing here opens Details; the arrival of a link that picked a client is used up.
  takeArrival();
  const model = current("context");
  // A read that failed after the press drops an Overview card's ask.
  const failed = currentError("context");
  if (page.reveal && failed && failed !== page.reveal.error) page.reveal = null;
  if (!model) {
    main.append(currentError("context") ? banner("the skill check", retry) : skeleton("card", 2));
    riseHead(head, null, null, { again });
    closeOtherComparison();
    return;
  }
  const cards = model.clients;
  if (!cards.length) {
    main.append(el("p", "lede", "Kitden found no clients to check."));
    riseHead(head, null, null, { again });
    closeOtherComparison();
    return;
  }
  const card = pickClient(cards);
  page.client = card.client;
  takeReveal(card);
  // A chat in the address that the server did not show (deleted, or no chat): the address lets it
  // go, with no new history entry. An answer read for another chat says nothing of it: Back or
  // Forward draws at once, and the chat's own read follows (app.js).
  if (state.chat && data.contextChat === state.chat && card.chat && !card.chat.picked) dropChat();
  // Another client, or another project picked at the top, lets the pick go.
  if (page.pick.client !== card.client || page.pick.project !== state.project) page.pick = noPick();
  const lede = el("p", "lede", card.lede);
  const clients = el("div", "ctx-clients");
  clients.setAttribute("role", "group");
  clients.setAttribute("aria-label", "Client");
  clients.append(...cards.map((c) => chipFor(c, card)));
  main.append(lede);
  const off = offLine(data.clients);
  if (off) main.append(off);
  main.append(clients);
  riseHead(head, lede, clients, { again });
  // With the check failed there is no estimate of another window: only the last chat's.
  const windows = card.checked ? card.windows : card.windows.slice(0, 1);
  const index = Math.min(page.windows[card.client] || 0, Math.max(0, windows.length - 1));
  const shown = windows[index];
  // What the chat shows first, the evidence: the chat's card, then (`says`) its verdict, the fix and
  // the notes; an estimate's card comes last. Wide, it stands beside the chat's card (style.css).
  const says = el("div", "ctx-says");
  if (windows.length) {
    const wins = el("div", "ctx-wins");
    const first = (i) => i === 0 && card.chat;
    const cards = windows.map((w, i) => windowCard(w, i, index, card, first(i) ? chatButton(card, w) : null, first(i) && canCompare(card) ? compareButton(card) : null));
    wins.append(cards[0], says, ...cards.slice(1));
    main.append(wins);
    if (card.chat && card.chat.picked) says.append(otherLine(card));
  } else main.append(says);
  closeOtherComparison();
  // A picked project with no chat of its own: the chat shown is another folder's (app.py).
  if (windows.length && card.elsewhere) says.append(el("p", "ctx-other", card.elsewhere));
  // The estimate after Apply is for the last chat's window, the first. With the check failed the
  // server may still count what all descriptions need (`limit.counted`).
  const counted = Boolean(card.limit && card.limit.counted && card.limit.counted.length);
  const after = (card.checked || counted) && index === 0 && shown ? card.after : null;
  // The verdict is the last chat's own result, or the client's message when it has no window. An
  // estimate never takes its place: another window's, or the one after Apply, is a line under it.
  const fact = windows.length ? windows[0].result : null;
  says.append(sentence(fact ? fact.say : card.message || "", "ctx-verdict", fact && verdictLinks(card, fact), card));
  // The limit or the skills changed after the last chat: said under its verdict, with what Kitden
  // expects now. The picture and the sides show that estimate; the verdict and the card stay the
  // chat's fact.
  // These estimate lines stand in a slot kept for them while a fix or the limit handle shows, so
  // neither moves under the pointer when the first change in the preview adds a line, or Cancel
  // takes it away. The slot keeps the most it has held for this client and project at this width.
  const fix = index === 0 ? fixFor(card) : null;
  const kept = index === 0 && Boolean(fix || controlOf(card));
  const slot = kept ? el("div", "ctx-estslot") : says;
  if (index === 0 && !after) for (const line of card.changed || []) slot.append(sentence(line, "ctx-room"));
  if (index > 0) says.append(sentence(shown.result.say, "ctx-room", shown.result.links, card));
  if (after) slot.append(sentence(after.say, "ctx-room", after.links, card));
  // The estimate after Apply next to the same estimate for the setup as it is, when the count
  // does not rebuild the chat: estimate with estimate, not with the chat's own number.
  if (after && after.before) slot.append(sentence(after.before, "ctx-room"));
  if (kept) says.append(slot);
  // The cheapest fix where the problem is named: the suggested limit with its cost, or why there
  // is none (the same words leave "How this is counted").
  if (fix) says.append(fix);
  // Why no share fits everything, when the built-in skills fill most of the list.
  if (index === 0 && card.limit && card.limit.cause) says.append(sentence(card.limit.cause, "ctx-room"));
  const now = index === 0 && !after && shown ? card.now || null : null;
  const room = shown && !after ? (now || shown.result).room : null;
  if (room) says.append(sentence(room, "ctx-room"));
  // A message beside windows (the estimate could not be checked) is a note under the verdict.
  if (windows.length && card.message) says.append(el("p", "ctx-note", card.message));
  if (page.newer && page.newer.project !== state.project) page.newer = null;
  if (index === 0 && page.newer && page.newer.client === card.client && !state.chat) says.append(el("p", "ctx-note", NEWER));
  // A count that does not fit everything cannot say which skills do: no result of its own, so the
  // picture and the sides stay the last chat's.
  const planned = after ? after.result : null;
  const result = shown ? planned || now || shown.result : null;
  const estimate = Boolean(planned || now) || index > 0;
  const heat = heatOf(card, result, estimate, Boolean(planned));
  // The chat's own limit line stays where it is; a new limit shows as a second line (limitControl).
  const name = planned ? PICTURE.after : now ? PICTURE.now : index > 0 ? PICTURE.other : PICTURE.list;
  const look = { name, room: planned ? after.budget : now ? now.budget : null, fact: !estimate, chat: index === 0 };
  if (shown) main.append(zoom(card, shown, result, `${card.client}:${index}`, heat, index === 0 ? controlOf(card) : null, look));
  // Claude Code and Codex: the skills by where they come from. Cursor (and a card with no list to
  // read): the two sides.
  const grouped = shown && (card.groups || []).length;
  if (grouped) {
    const states = statesOf(card);
    const view = { result, base: now || shown.result, fact: card.windows[0].result, estimate, planned: Boolean(planned), states };
    main.append(groupsFor(card, view, after, heat));
  } else if (card.skills.length) main.append(sidesFor(card, result, after, estimate, heat));
  const adds = addsShelf(card);
  if (adds) main.append(adds);
  const how = fix && card.limit.why ? card.how.filter((line) => line !== card.limit.why) : card.how;
  if (how.length) main.append(howFor(how));
  if (kept) keepSlot(slot, `${card.client}:${state.project}:${innerWidth}`);
  markAll();
  // The pick keeps only the pills drawn now that can still be picked.
  setPick(page.pick.keys, page.pick.anchor, page.pick.left);
  followDraft();
}

// The estimate slot grows to the most it has held, and shrinks back only on a new visit.
function keepSlot(slot, key) {
  const high = Math.max(page.slots[key] || 0, slot.offsetHeight || 0);
  page.slots[key] = high;
  if (high) slot.style.minHeight = `${high}px`;
}

// The zoom picture -----------------------------------------------------------------------------

// The context window as a thin strip whose small slice opens into the skill list's bar: a piece
// per skill as wide as what was sent, the names' characters as one piece, then past the limit
// line, hatched, what was not sent (Codex: cut off). The scale is the limit (or what was sent,
// when it is larger) plus what did not fit. A sent piece takes its skill's heat.
// `name`: what the bar shows; `room`: the limit an estimate on the chat's window goes by; `fact`: the
// bar is the last chat's, so a skill off now has a piece there, drawn faded; `chat`: the bar is on
// the last chat's window, so it shows the MCP tools that chat sent, also under an estimate.
function zoom(card, w, r, at, heat, control = null, { name = PICTURE.list, room = null, fact = false, chat = false } = {}) {
  const sent = r.sent || {};
  const over = r.over || {};
  const total = (part) => Object.values(part).reduce((sum, n) => sum + n, 0);
  const limit = w.budget || r.used;
  // What did not fit starts past the limit, or past the one the estimate goes by, lower or higher.
  const top = Math.max(room || limit, r.used);
  // With the limit control, the bar also has room for the place that fits everything and for the
  // new limit, so the line can be dragged there; a place further right is past the bar's end.
  const reach = control ? control.reach : 0;
  const scale = Math.max(top + total(over), limit, reach * roomFor(control ? control.beyond : 0)) || 1;
  const pct = (n) => (n / scale) * 100;
  const spots = new Map();
  const place = (node, key, from, size) => {
    const spot = { left: `${pct(from)}%`, width: `${pct(size)}%` };
    Object.assign(node.style, spot);
    spots.set(key, { node, spot });
  };

  const box = el("div", "ctx-zoom");
  const strip = el("div", "ctx-window");
  const slice = el("i", "ctx-slice");
  slice.style.width = `${SLICE}%`;
  const label = (text) => { const node = el("div", "ctx-zl"); node.append(el("span", null, text)); return node; };
  const head = label(PICTURE.window);
  // The last chat's MCP tools (Claude Code): a second piece after the skills piece, and the fact
  // beside the label, which opens their Details. Nothing measured, or another window's estimate:
  // the strip as without them. Both amber when the chat had tool search off.
  const tools = chat && card.tools && card.tools.chars ? card.tools : null;
  if (tools) {
    const width = toolsWidth(tools, w.budget);
    const warn = tools.search === "off" ? " warn" : "";
    const piece = el("i", `ctx-slice mcp${warn}`);
    Object.assign(piece.style, { left: `calc(${SLICE}% + 1px)`, width: `${width}%` });
    const words = el("p", null, PICTURE.restTools);
    words.style.paddingLeft = `calc(${SLICE + width}% + 13px)`;
    strip.append(slice, piece, words);
    const open = button(null, () => openTools(card.client), `ctx-fact${warn}`);
    const square = el("i");
    square.setAttribute("aria-hidden", "true");
    open.append(square, toolsWords(tools));
    open.dataset.focus = `tools:${card.client}`;
    head.append(open);
  } else strip.append(slice, el("p", null, PICTURE.rest));
  box.append(head, strip, link(pct(limit)), label(name));

  const hold = el("div", "ctx-hold");
  const bar = el("div", "ctx-bar");
  let used = 0;
  let past = top;
  for (const skill of card.skills) {
    const key = skill.key;
    for (const [kind, part] of [["sent", sent], ["over", over]]) {
      const size = part[key];
      if (!size) continue;
      const piece = el("div", `ctx-seg ${kind}`);
      piece.dataset.skill = skill.name;
      place(piece, `${kind}:${key}`, kind === "sent" ? used : past, size);
      if (kind === "sent") used += size;
      else past += size;
      if (kind === "sent" && heat.has(key)) piece.style.setProperty("--heat", heat.get(key));
      if (fact && skill.state === "off") piece.classList.add("gone");
      lights(piece, key);
      piece.addEventListener("click", () => openSkill(card.client, key));
      bar.append(piece);
    }
  }
  const names = r.used - total(sent);
  if (names > 0) {
    const piece = el("div", "ctx-seg names");
    place(piece, "names", used, names);
    bar.append(piece);
  }
  bar.setAttribute("aria-hidden", "true");
  hold.append(bar);
  if (w.budget) {
    const line = el("i", "ctx-limit");
    line.style.left = `${pct(limit)}%`;
    // The limit and its share of the window, said here only (the lede leaves them out).
    const flag = el("span", "ctx-flag", `Limit: ${fmt(w.budget)} ${card.unit}${w.share ? ` · ${w.share}` : ""}`);
    if (pct(limit) > 70) flag.style.right = "0";
    else flag.style.left = `calc(${pct(limit)}% + 8px)`;
    const chip = (word, middle) => {
      const node = el("span", "ctx-chip", word);
      node.style.left = `${middle}%`;
      return node;
    };
    const chips = [chip(PICTURE.sent, pct(Math.min(r.used, limit)) / 2)];
    if (total(over)) {
      // Past the limit line, clear of the handle: with the control, right after the hatched part
      // (the bar has room there); else in the middle of what is past the line.
      const node = chip(OVER[card.names_only ? "names" : card.client] || OVER.claude_code, (pct(top) + 100) / 2);
      if (control && pct(top + total(over)) < 70) {
        node.style.left = `calc(${pct(top + total(over))}% + 8px)`;
        node.classList.add("after");
      }
      chips.push(node);
    }
    // Room left gets its word when there is room for the word.
    else if (limit - r.used > limit * 0.08) chips.push(chip(PICTURE.free, (pct(r.used) + 100) / 2));
    hold.append(line, ...chips, flag);
    if (control) limitControl(card, control, { hold, pct, flag, chatLimit: limit, chatLine: line, at });
  } else if (control) {
    // No limit line for the chat (its limit is not known): the control stands at today's limit.
    limitControl(card, control, { hold, pct, flag: null, chatLimit: null, chatLine: null, at });
  }
  box.append(hold);
  moveFrom(at, spots);
  return box;
}

// The slice of the window strip widening into the skill list's bar up to its limit line.
function link(limitAt) {
  const SVG = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("class", "ctx-link");
  svg.setAttribute("viewBox", "0 0 100 44");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("aria-hidden", "true");
  const shape = document.createElementNS(SVG, "polygon");
  shape.setAttribute("points", `0,0 ${SLICE},0 ${limitAt},44 0,44`);
  svg.append(shape);
  return svg;
}

// The bar drawn again for the same window (a tray change, a new read): each piece moves from where
// it was, in 240 ms. A new piece fades in.
function moveFrom(at, spots) {
  const before = page.bar.at === at ? page.bar.spots : null;
  page.bar = { at, spots: new Map([...spots].map(([key, { spot }]) => [key, spot])) };
  if (!before) return;
  for (const [key, { node, spot }] of spots) {
    const was = before.get(key);
    if (!was) animateTo(node, [{ opacity: 0 }, { opacity: 1 }], { dur: 240 });
    else if (was.left !== spot.left || was.width !== spot.width) animateTo(node, [was, spot], { dur: 240 });
  }
}

// "1 name", "41 names", with the page's number words.
const count = (n, one, many) => `${fmt(n)} ${n === 1 ? one : many}`;

// The fact beside "Context window": "MCP tools: 369 names · 33 in full · 63,700 characters", and
// " · tool search off" when the chat had it off. A part that is zero or not recorded is left out.
export function toolsWords(tools) {
  const parts = [];
  if (tools.names && tools.names.n) parts.push(count(tools.names.n, "name", "names"));
  if (tools.full && tools.full.n) parts.push(`${fmt(tools.full.n)} in full`);
  parts.push(`${fmt(tools.chars)} characters`);
  if (tools.search === "off") parts.push(TOOLS.searchOff);
  return TOOLS.lead + parts.join(" · ");
}

// The tools piece's width in %, at the skills piece's scale: SLICE stands for the skill list's
// limit (`budget`). 1 when the limit is not known.
export function toolsWidth(tools, budget) {
  if (!budget) return 1;
  return Math.min(TOOLS_MOST, Math.max(TOOLS_LEAST, (SLICE * tools.chars) / budget));
}

// The two sides --------------------------------------------------------------------------------

// A skill's side: sideOf (context-groups.js).

// How warm each skill on the first side is, grey to orange: its size against the largest there,
// "0.00" to "1.00", by the skill's key. The sizes to weigh at a glance; the other side stays grey.
function heatOf(card, result, estimate, planned) {
  const states = statesOf(card);
  const first = card.skills.filter((s) => {
    const asked = states[s.key];
    return asked !== "off" && sideOf(card, s, result, estimate, turnedOn(s, states), planned, asked) === 0;
  });
  const top = Math.max(0, ...first.map((s) => s.size));
  return new Map(first.map((s) => [s.key, (top ? s.size / top : 0).toFixed(2)]));
}

function sidesFor(card, result, after, estimate, heat) {
  const states = statesOf(card);
  const box = el("div", "ctx-sides");
  const clouds = card.sides.map((name, i) => {
    const side = el("section", i ? "ctx-side lo" : "ctx-side");
    if (card.client === "cursor") side.classList.add("calm");
    const head = el("h3");
    head.append(el("i"), el("span", null, name));
    const cloud = el("div", "ctx-cloud");
    side.append(head, cloud);
    box.append(side);
    return cloud;
  });
  const apart = el("div", "ctx-cloud ctx-apart");
  const off = [];
  const going = [];
  for (const skill of card.skills) {
    // A skill the tray turns off leaves the list: it waits under "Off · in preview", with the rest of
    // its plugin when its plugin's switch turns it off.
    const asked = states[skill.key];
    if (asked === "off") {
      if (skill.state !== "off") going.push(skill);
      continue;
    }
    const back = turnedOn(skill, states);
    const side = sideOf(card, skill, result, estimate, back, Boolean(after && after.result), asked);
    // Off now: it waits under Turned off, so it can come back, also where the page shows the last
    // chat's list, which still held it. The verdict and the bar keep that chat's fact.
    const out = skill.state === "off" && !back;
    if (out) off.push(skill);
    else (clouds[side] || apart).append(pillFor(card, skill, states, after, heat, result));
  }
  const wrap = el("div");
  // What the number on a pill is: the same for every client (the Codex limit is in tokens, a pill's
  // number is always the description's characters).
  if (card.skills.some((s) => s.size)) wrap.append(el("p", "ctx-pillnote", PILL_NUMBERS));
  wrap.append(box);
  if (apart.children.length) wrap.append(apart);
  if (going.length) wrap.append(shelfFor(card, OFF_SHELVES.going, going, states, after, heat, result));
  if (off.length) wrap.append(shelfFor(card, OFF_SHELVES.off, off, states, after, heat, result));
  return wrap;
}

// The shelves under the two sides: what the tray turns off, and what is off now.
const OFF_SHELVES = { going: { head: waitsAs("off"), look: "ctx-off ctx-going" }, off: { head: STATE_WORDS.off, look: "ctx-off" } };

// A shelf of skills that go off, or are off: those of one plugin together, on a line that names the
// plugin, how many skills go with it and its one switch (the way back, or the row that waits); the
// others as pills.
function shelfFor(card, { head, look }, skills, states, after, heat, result) {
  if (head === OFF_SHELVES.off.head) head = offWord(card, skills);
  const shelf = el("section", `${look} ctx-apart`);
  shelf.setAttribute("aria-label", head);
  shelf.append(el("p", "ctx-off-head", head));
  const plugins = new Map();
  const alone = el("div", "ctx-cloud");
  for (const skill of skills) {
    const offer = skill.plugin_switch;
    if (offer) plugins.set(offer.item, [...(plugins.get(offer.item) || []), skill]);
    else alone.append(pillFor(card, skill, states, after, heat, result));
  }
  for (const members of plugins.values()) {
    const offer = members[0].plugin_switch;
    const row = el("div", "ctx-offplug");
    const name = members[0].plugin || pluginName(offer);
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", name);
    const line = el("p", "ctx-offline");
    line.append(el("b", null, name), ` · ${members.length} ${members.length === 1 ? "skill" : "skills"}`);
    const cloud = el("div", "ctx-cloud");
    cloud.append(...members.map((skill) => pillFor(card, skill, states, after, heat, result)));
    row.append(line, pluginButton(offer), cloud);
    shelf.append(row);
  }
  if (alone.children.length) shelf.append(alone);
  return shelf;
}

// What the tray adds to this client (a skill, or a plugin's skills): one quiet shelf,
// "Added · in preview", with their names, so an add waits here as an off does. The estimate counts
// them only after Apply, when the client lists them.
const ADDED = `Added · ${WAITING}`;
const INSTALLS = ["skill.install", "plugin.install"];
function addsOf(client) {
  const rows = tray.phase === "applied" ? [] : tray.rows;
  // The client it is added to, or one that reads the folder it lands in (its step's `reaches`:
  // Cursor reads ~/.agents/skills, where a Codex skill goes).
  const reaches = (row) => (row.body.targets || []).some((t) => t.client === client) || ((row.part || {}).steps || []).some((step) => (step.reaches || []).includes(client));
  const named = rows.filter((row) => INSTALLS.includes(row.body.action) && reaches(row));
  return named.flatMap(({ body }) => {
    const params = body.params || {};
    if (params.skill) return [String(params.skill).split("@")[0]];
    return pluginSkills(String(params.plugin || ""));
  }).filter(Boolean);
}
// The skills a plugin brings, as Context names them ("kit:draw"), from what the Library read
// inside it; its own name when Kitden read nothing there.
function pluginSkills(id) {
  const name = id.split("@")[0];
  const entry = libraryEntry(id);
  const skills = (entry && entry.inside && entry.inside.skills) || [];
  return skills.length ? skills.map((skill) => `${name}:${skill}`) : [name];
}
function addsShelf(card) {
  const names = addsOf(card.client);
  if (!names.length) return null;
  const shelf = el("section", "ctx-off ctx-going ctx-apart");
  shelf.setAttribute("aria-label", ADDED);
  const cloud = el("div", "ctx-cloud");
  cloud.append(...names.map((name) => el("span", "ctx-pill chg", name)));
  shelf.append(el("p", "ctx-off-head", ADDED), cloud);
  return shelf;
}

// The plugin's switch as one small button: the same row as its skills' Details, saying what goes
// with it. `words`: its text, when shorter than its name ("Turn off" on a group's header).
function pluginButton(offer, { words = offer.label, className = "btn small", focus = "offplug" } = {}) {
  const body = { action: offer.action, targets: [{ item: offer.item }], params: {} };
  const key = keyFor(body);
  const node = button(words, () => (trayRow(key) ? takeOut(key) : addToTray(body, { note: CONTEXT_NOTE, goes: offer.goes || null })), className);
  if (words !== offer.label) node.setAttribute("aria-label", offer.label);
  node.dataset.focus = `${focus}:${offer.item}`;
  followTray(node, key, () => {
    const waits = Boolean(trayRow(key));
    node.setAttribute("aria-pressed", String(waits));
    node.classList.toggle("pending", waits);
  });
  return node;
}

// The groups -----------------------------------------------------------------------------------

// The words of a group's parts, and of a pill's state inside it.
const GROUP = { library: "Details in the Library", show: "Show the skills of", hide: "Hide the skills of", off: STATE_WORDS.off, going: waitsAs("off") };

// The skills by where they come from: a group per source, largest first (groupsOf), each with its
// header (the name, what it takes, its switch) and its pills. More than a few start closed; the
// ones a person opened stay open across a redraw.
function groupsFor(card, view, after, heat) {
  const wrap = el("div", "ctx-grouped");
  // One slot of fixed height over the groups: the line on what a pill's number is, or, while skills
  // are picked, the bar in its place, so no pill moves when the pick starts or goes.
  const caption = card.skills.some((s) => s.size) ? el("p", "ctx-pillnote", PILL_NUMBERS) : null;
  page.pickBar = pickBarFor(caption);
  wrap.append(page.pickBar.slot);
  const all = groupsOf(card, view);
  if (!(card.client in page.groups)) page.groups[card.client] = new Set(all.length <= FOLD_ABOVE ? all.map((f) => f.group.key) : []);
  const opened = page.groups[card.client];
  // The skills an Overview card asked to show: their groups open with them.
  const shown = page.shown && !page.shown.focused && page.shown.client === card.client ? page.shown : null;
  if (shown) for (const skill of card.skills) if (shown.keys.includes(skill.key) && skill.group) opened.add(skill.group);
  // A link's group: opened and lit for the draws of its first moments (the page reads again as it
  // arrives), focused once.
  const link = page.arrive && page.arrive.client === card.client && performance.now() < page.arrive.until ? page.arrive : null;
  const arrive = link ? link.key : null;
  if (arrive) opened.add(arrive);
  const focus = Boolean(link && !link.focused);
  if (link) link.focused = true;
  const list = el("div", "ctx-groups");
  page.heads = new Map();
  all.forEach((facts, i) => list.append(groupNode(card, facts, view, after, heat, opened, `ctx-g-${card.client}-${i}`, facts.group.key === arrive, focus)));
  focusShown(card);
  // A drag across the pills of open groups (from a pill too, not from a header, a button or a line
  // of words, whose text stays for the mouse to select) picks the ones it crosses; with Cmd or Ctrl,
  // on top of what is picked.
  const open = () => [...page.pills].filter(([, pill]) => opened.has(pill.group)).map(([key, pill]) => [key, pill.node]);
  dragPick(list, {
    nodes: open,
    skip: "button:not(.ctx-pill), a, input, summary, .ctx-ghead, .ctx-gwhy",
    current: () => page.pick.keys,
    onHits: (hits, base) => setPick(new Set([...base, ...hits]), page.pick.anchor, [...hits].filter((key) => !pickable(page.pills.get(key).skill)).length),
  });
  wrap.append(list);
  return wrap;
}

function groupNode(card, facts, view, after, heat, opened, id, arrived, focus) {
  const { group } = facts;
  const open = opened.has(group.key);
  const box = el("section", `ctx-group ${facts.state}`);
  box.dataset.group = group.key;
  box.setAttribute("aria-label", group.name);
  // The header: the toggle, the name (the Library's Details of a plugin), the marketplace, what the
  // group takes, and the group's switch. A press anywhere else on it opens or closes the group too.
  const head = el("div", "ctx-ghead");
  const line = groupLine(card, facts, view.estimate);
  const toggle = button("", () => setOpen(!opened.has(group.key)), "ctx-gtoggle");
  toggle.dataset.focus = `group:${card.client}:${group.key}`;
  page.heads.set(group.key, toggle);
  toggle.setAttribute("aria-controls", id);
  toggle.append(icon("chevron-right", 14));
  const name = group.lookup ? button(group.name, () => openInLibrary(group), "ctx-gname act") : el("span", "ctx-gname", group.name);
  if (group.lookup) {
    name.setAttribute("title", GROUP.library);
    name.setAttribute("aria-label", `${group.name}: ${GROUP.library}`);
    name.dataset.focus = `library:${card.client}:${group.key}`;
  }
  const meta = el("span", "ctx-gmeta");
  line.forEach((part, i) => {
    const tag = i === 0 && (facts.state === "off" || facts.state === "going" || facts.state === "back");
    const short = Boolean(facts.short) && /only a name|cut short|left out/.test(part);
    meta.append(el("span", tag ? "ctx-gstate" : short ? "ctx-gshort" : null, part));
  });
  head.append(toggle, name);
  if (group.from) head.append(el("span", "ctx-gfrom", group.from));
  head.append(meta);
  // The plugin's switches are the Library's own (pluginSwitches), for this client; Context's own
  // offer only for a plugin the Library does not show.
  const switches = librarySwitches(card, libraryEntry(group.lookup));
  if (switches) head.append(...switches.map(switchButton));
  else if (group.switch) head.append(groupSwitch(group.switch));
  head.addEventListener("click", (event) => { if (!event.target || !event.target.closest || !event.target.closest("button")) setOpen(!opened.has(group.key)); });
  // The pills: sent first, then only a name or cut, then in no list, then off.
  const body = el("div", "fold ctx-gbody");
  body.id = id;
  const inner = el("div", "fold-in");
  if (group.why && !(switches && switches.length)) inner.append(el("p", "ctx-gwhy", group.why));
  const cloud = el("div", "ctx-cloud");
  const order = { sent: 0, lo: 1, apart: 2, going: 3, off: 4 };
  const members = [...facts.members].sort((a, b) => order[a.look] - order[b.look]);
  // A pill says Off, or "Off · in preview", where its header does not say it for the whole group.
  const whole = facts.state === "off" || facts.state === "going";
  cloud.append(...members.map((m) => pillFor(card, m.skill, view.states, after, heat, view.result, m.look, whole, group.key)));
  inner.append(cloud);
  body.append(inner);
  box.append(head, body);
  // Lights the group's pieces on the bar while the pointer or the focus is on its header.
  const mine = facts.members.map((m) => m.skill.key);
  for (const node of [toggle, head]) {
    node.addEventListener("mouseenter", () => light(mine));
    node.addEventListener("mouseleave", () => light(null));
  }
  toggle.addEventListener("focus", () => light(mine));
  toggle.addEventListener("blur", () => light(null));
  const show = (now) => {
    toggle.setAttribute("aria-expanded", String(now));
    toggle.setAttribute("aria-label", `${now ? GROUP.hide : GROUP.show} ${group.name}: ${line.join(", ")}`);
    box.classList.toggle("open", now);
    body.classList.toggle("open", now);
    inner.inert = !now;
  };
  function setOpen(now) {
    if (now) opened.add(group.key);
    else opened.delete(group.key);
    show(now);
    // Nothing hidden gets changed: a closed group's picked pills are let go.
    if (!now) setPick([...page.pick.keys].filter((key) => page.pills.get(key).group !== group.key), page.pick.anchor);
  }
  show(open);
  if (arrived) box.classList.add("arrive");
  if (arrived && focus) {
    requestAnimationFrame(() => {
      if (box.scrollIntoView) box.scrollIntoView({ block: "nearest" });
      // The header drawn last: the page may have been drawn again meanwhile.
      (page.heads.get(facts.group.key) || toggle).focus();
    });
  }
  return box;
}

// The group's switch on its header: the plugin's own, the same row as its Details and the Library
// add (one row, `switch:<item>`); a second press takes it out.
function groupSwitch(offer) {
  const words = offer.action === "plugin.disable" ? OFF_ALL : ON_ALL;
  return pluginButton(offer, { words, className: "btn small ctx-gswitch", focus: "gswitch" });
}

// The Library's entry for a group's plugin (`lookup`, its id), from the Library's map that Context
// reads too (store.js); null while it is not read or the Library does not show the plugin.
function libraryEntry(lookup, item = null, kind = "plugin") {
  const map = current("libraryMap");
  if (!map || !(lookup || item)) return null;
  const mine = (entry) => entry.kind === kind && (lookup ? entry.plugin === lookup : Object.values(entry.items || {}).some((ids) => ids.includes(item)));
  for (const group of map.groups || []) {
    const found = (group.items || []).find(mine);
    if (found) return found;
  }
  return null;
}

// The Library's switches for a plugin in this card's client, where the card shows the scope the
// Library shows: not for a last chat in another folder than the picked one (All projects with a
// chat in atlas), where the group's own words say why.
function librarySwitches(card, entry) {
  if (!entry || !sameScope(card)) return null;
  return pluginSwitches(entry, libraryContext(current("libraryMap")), card.client);
}

// "Off", or "Off in atlas" when All projects is picked, the card's chat is in atlas and atlas's
// own settings turned these skills off (`held`), not the user's file (round 4, B2). With a project
// picked, the states are that project's own, as in the Library: plain "Off" (round 5, N1).
function offWord(card, skills) {
  const theirs = !state.project && !sameScope(card) && skills.length > 0 && skills.every((s) => s.held);
  return theirs ? `${GROUP.off} in ${folderName(card.fact.folder)}` : GROUP.off;
}

// The card's chat is in the picked scope (no chat in another folder than the picked one).
function sameScope(card) {
  const folder = card.fact && card.fact.folder;
  if (!folder) return true;
  return Array.isArray(data.projects) && folder === projectPath();
}

// One of the Library's switches on a group's header: a press adds its rows (a second press takes
// them out), each saying what goes with it.
function switchButton({ label, bodies, goes }) {
  const keys = bodies.map(keyFor);
  const node = button(label, async () => {
    if (keys.every((key) => trayRow(key))) {
      for (const key of keys) takeOut(key);
      return;
    }
    for (const body of bodies) if (!trayRow(keyFor(body))) await addToTray(body, { note: CONTEXT_NOTE, goes });
  }, "btn small ctx-gswitch");
  node.dataset.focus = `gswitch:${label}`;
  followTray(node, keys[0], () => {
    const waits = keys.every((key) => trayRow(key));
    node.setAttribute("aria-pressed", String(waits));
    node.classList.toggle("pending", waits);
  });
  return node;
}

// The Library's map with the group's plugin selected: it opens the same Details as there. Back
// returns.
async function openInLibrary(group) {
  const selected = { kind: "plugin", name: group.lookup };
  closePanel({ keepSelection: true, focus: false });
  if (await readyLibrary(libraryChoice(selected))) await goTo("library", selected);
}

// The first skill a count names gets focus once, its group scrolled into view.
function focusShown(card) {
  const shown = page.shown;
  if (!shown || shown.focused || shown.client !== card.client) return;
  shown.focused = true;
  requestAnimationFrame(() => {
    const first = [...page.pills].find(([key, pill]) => shown.keys.includes(key) && pill.node.isConnected);
    if (!first) return;
    const box = first[1].node.closest(".ctx-group");
    if (box && box.scrollIntoView) box.scrollIntoView({ block: "nearest" });
    first[1].node.focus();
  });
}

// Context on a client's group, opened, lit and focused: the Library's link to it.
// The time it stays lit, as the Library's own arrival glows.
const ARRIVE_MS = 1200;
export function openContextGroup(client, key) {
  page.arrive = { client, key, until: performance.now() + ARRIVE_MS, focused: false };
  go("context", { selected: { kind: "client", name: client } });
}

// A skill's pill: its name and size, warmed by its heat on the first side; a cut one says how much
// of its description was sent. A dashed line while the tray changes it; after Apply, a skill that
// gets its description is filled, one that loses it is lit amber. In a group (`group`, its key) a
// skill with a switch of its own can be picked: Cmd or Ctrl and a press, Shift and a press, or
// Shift+Space. A press with one of those keys never opens Details, except on a card with nothing to pick.
function pillFor(card, skill, states, after, heat, result, look = null, whole = false, group = null) {
  // On a card with nothing to pick (Cursor), the keys change nothing: the press opens Details.
  const keys = (event) => held(event) && canPick(card);
  const key = skill.key;
  const node = button("", (event) => { if (!keys(event)) openSkill(card.client, key); }, "ctx-pill");
  if (group) page.pills.set(key, { node, group, skill, said: null });
  const named = page.shown && page.shown.client === card.client && performance.now() < page.shown.until;
  if (group && named && page.shown.keys.includes(key)) node.classList.add("arrive");
  const picks = Boolean(group) && pickable(skill);
  // The browser's own Shift-click (a text selection) and Cmd-click do not happen either.
  node.addEventListener("mousedown", (event) => { if (keys(event)) event.preventDefault(); });
  node.addEventListener("click", (event) => {
    if (!keys(event)) return;
    event.preventDefault();
    if (picks) pressPick(key, event.shiftKey);
  });
  // Shift+Space picks or lets go; its Space is not the pill's press, even if Shift is let go first.
  let spaced = false;
  node.addEventListener("keydown", (event) => {
    if (event.key !== " " || !event.shiftKey || !canPick(card)) return;
    event.preventDefault();
    spaced = true;
    if (picks && !event.repeat) pressPick(key, false);
  });
  node.addEventListener("keyup", (event) => {
    if (event.key !== " " || !spaced) return;
    event.preventDefault();
    spaced = false;
  });
  // In a group (`look`): only a name (or cut), in no list, off now, or going off after Apply.
  if (look && look !== "sent") node.classList.add(look);
  node.dataset.skill = skill.name;
  if (heat.has(key)) node.style.setProperty("--heat", heat.get(key));
  node.dataset.focus = `skill:${card.client}:${key}`;
  // A plugin's skill shows its plugin before its name, quieter ("venture:" and "review"), unless
  // its group says it; the hover words and the name a screen reader hears carry both.
  if (skill.plugin) {
    if (!look) node.append(el("span", "ctx-plug", `${skill.plugin}:`));
    node.setAttribute("title", skill.name);
  }
  node.append(el("span", null, skill.shown));
  // Built into Claude Code: no file, so no Library item. Said on the pill.
  if (skill.built_in) {
    node.classList.add("builtin");
    node.setAttribute("title", skill.source || "Built into Claude Code");
    node.append(el("i", "ctx-tag", "built-in"));
  }
  const kept = result && result.kept ? result.kept[key] : undefined;
  if (skill.size && kept !== undefined) {
    const part = `${fmt(kept)} of ${fmt(skill.size)}`;
    const size = el("u", null, part);
    size.setAttribute("title", `${part} characters sent`);
    node.append(size);
  } else if (skill.size) node.append(el("u", null, fmt(skill.size)));
  // Claude Code has no record of its use: a quiet mark, so the ones to turn off are seen at once.
  if (skill.unused && pickable(skill) && (states[key] || skill.state) !== "off") {
    const mark = el("i", "ctx-tag", NOT_USED);
    mark.setAttribute("title", skill.used);
    node.append(mark);
  }
  if ((look === "off" || look === "going") && !whole) node.append(el("i", "ctx-tag", look === "off" ? offWord(card, [skill]) : GROUP.going));
  const changed = key in states && states[key] !== skill.state;
  node.classList.toggle("chg", changed);
  node.classList.toggle("back", Boolean(after && after.gets.includes(key)));
  node.classList.toggle("lost", Boolean(after && after.loses.includes(key)));
  lights(node, key);
  return node;
}

// One skill lit at a time: its pill and its pieces, by the pointer or the keyboard; the one whose
// Details show is marked too. `key`: the skill's key.
function lights(node, key) {
  page.marks.set(key, [...(page.marks.get(key) || []), node]);
  const on = () => light(key);
  const off = () => light(null);
  node.addEventListener("mouseenter", on);
  node.addEventListener("mouseleave", off);
  node.addEventListener("focus", on);
  node.addEventListener("blur", off);
}

// `key`: one skill's key, the keys of a group's skills, or null.
function light(key) {
  page.hot = key;
  markAll();
}

function markAll() {
  const open = page.open && page.open.client === page.client ? page.open.key : null;
  for (const [key, nodes] of page.marks) {
    for (const node of nodes) {
      node.classList.toggle("hot", Array.isArray(page.hot) ? page.hot.includes(key) : key === page.hot);
      node.classList.toggle("sel", key === open);
    }
  }
}

// Details and the switch -----------------------------------------------------------------------

// A skill's Details. A skill of its own (one the Library lists) has the Library's Details, the same
// card, actions and steps (library-details.js skillDetails), with Context's facts added: its size,
// its use and its description. A built-in skill or a plugin's: its facts, its switch (or its
// plugin's) and the server's sentence on it. Drawn from the page's latest read, so they follow an
// Apply; the Library's map is read when it is out of date, and the Details drawn again once.
// `key`: the skill's key (`skill.key`), so of two skills with one name each opens its own.
function openSkill(client, key, { step = null, again = false } = {}) {
  const model = current("context");
  const card = ((model && model.clients) || []).find((c) => c.client === client);
  const skill = card && (card.skills || []).find((s) => s.key === key);
  if (!skill) return;
  // A skill of its own: not built in, not a plugin's.
  const own = Boolean(skill.item && !skill.plugin && !skill.plugin_switch);
  // No size when Kitden could not read the description: 0 would be a claim.
  const ours = [];
  if (skill.size) ours.push({ label: "Size", value: `${fmt(skill.size)} characters` });
  // Claude Code's own count of its use: what to turn off.
  if (skill.used) ours.push({ label: "Used", value: skill.used });
  const shown = { type: "context-skill", client, name: skill.name, key };
  const where = { shown, find: () => ownEntry(skill), show: (opts) => openSkill(client, key, opts) };
  const content = (own && skillDetails(where, (one) => {
    one.facts.push(...ours);
    one.text = describe(skill);
    // Context's sentence on the last chat (a cut description, its fix). A skill with no switch on
    // Context gets its reason from the Library's words instead, which say where it holds.
    if (skill.note && skill.switch.length) one.why = `${skill.note} ${one.why || ""}`.trim();
  })) || otherSkill(card, skill, ours);
  if (step) stepTo(content, step);
  else openPanel(content);
  panelState.current = shown;
  keepFrom(() => openSkill(client, key), content);
  page.open = { client, key };
  whenGone(content[0], () => {
    page.open = null;
    markAll();
  });
  markAll();
  const read = own && !again ? readLibraryMap() : null;
  if (read) {
    read.then(() => {
      const now = panelState.current;
      if (isPanelOpen() && now && now.type === shown.type && now.client === client && now.key === key && !now.step) drawQuietly(() => openSkill(client, key, { again: true }));
    }).catch(() => {});
  }
}

// The Library's entry of a skill of its own, as skillDetails takes it; null with none.
function ownEntry(skill) {
  const entry = libraryEntry(null, skill.item, "skill");
  return entry ? { block: { kind: "skill", item: entry }, answer: current("libraryMap") } : null;
}

// A built-in skill, a plugin's, or one the Library's map does not hold yet: its facts, its switch
// (a plugin's skill: its plugin's) and the server's sentence on it.
function otherSkill(card, skill, ours) {
  const facts = [];
  // A plugin's skill names its plugin first: its switch is the plugin's, not the skill's.
  const plugin = !skill.switch.length && skill.plugin_switch ? skill.plugin || pluginName(skill.plugin_switch) : null;
  if (plugin) facts.push({ label: "Plugin", value: plugin });
  facts.push(...ours.filter((one) => one.label === "Size"));
  if (skill.source) facts.push({ label: "Source", value: skill.source });
  facts.push(...ours.filter((one) => one.label !== "Size"));
  const list = skill.switch.length ? switchFor(card, skill) : skill.plugin_switch ? pluginSwitch(card, skill.plugin_switch, plugin) : null;
  return detailsCard({ kind: "Skill", title: skill.shown, facts, list, why: plugin ? null : skill.note, text: describe(skill) });
}

// The skill's description from its file, the part the agent did not get in grey (`seen`: how
// many characters it got; null when it got all of it). None when Kitden could not read it.
function describe(skill) {
  if (!skill.description) return null;
  // By code point, as the server counts: an emoji is one character, not two.
  const chars = Array.from(skill.description);
  const box = el("section", "ctx-desc");
  box.setAttribute("aria-label", "Description");
  const shown = el("p", "ctx-desc-text");
  const cut = skill.seen != null && skill.seen < chars.length;
  shown.append(el("span", "", (cut ? chars.slice(0, skill.seen) : chars).join("")));
  if (cut) shown.append(el("span", "ctx-cut", chars.slice(skill.seen).join("")));
  box.append(el("p", "ctx-desc-head", "Description"), shown);
  if (cut) box.append(el("p", "ctx-desc-note", "Grey: the part the agent did not get."));
  return box;
}

// The plugin's name from its switch's label ("Turn off plug").
const pluginName = (offer) => offer.label.replace(/^Turn (off|on) /, "");

// A plugin skill's plugin: whose switch it is, the server's sentence on what goes with it, and one
// button that adds the Library's own row for the plugin (a second press takes it out). The row says
// what goes with it too. `plugin`: the plugin's name, for the line that says the switch is its.
function pluginSwitch(card, offer, plugin = null) {
  const box = el("div", "ctx-plugin");
  const body = { action: offer.action, targets: [{ item: offer.item }], params: {} };
  const key = keyFor(body);
  const node = button(offer.label, () => (trayRow(key) ? takeOut(key) : addToTray(body, { note: CONTEXT_NOTE, goes: offer.goes || null })), "btn");
  node.dataset.focus = `plugin:${offer.item}`;
  followTray(node, key, () => {
    const waits = Boolean(trayRow(key));
    node.setAttribute("aria-pressed", String(waits));
    node.classList.toggle("pending", waits);
  });
  if (plugin) box.append(el("p", "why", `The switch is ${plugin}'s: it turns the whole plugin ${offer.action === "plugin.disable" ? "off" : "on"}, not one skill.`));
  if (offer.say) box.append(el("p", "why", offer.say));
  // The Library's own switches for the plugin, in this client, where the Library shows it.
  const switches = librarySwitches(card, libraryEntry(null, offer.item));
  if (switches && switches.length) box.append(...switches.map(switchButton));
  else box.append(node);
  return box;
}

// The skill's switch, the Library's own (skill-switch.js): for all projects, or for a project's own
// skill in its project (Claude Code takes it only there). It builds its row as ruleBody does.
function switchFor(card, skill) {
  const target = ruleTarget(skill);
  const own = skill.project && Array.isArray(data.projects) ? data.projects.find((p) => p.id === skill.project) : null;
  // A Codex copy only one project has: its rule names that copy, so the switch says so.
  const scope = own ? `in ${folderName(own.path)}` : skill.copy_in ? `this copy in ${skill.copy_in}` : ALL_PROJECTS_SCOPE;
  return skillSwitch({ client: card.client, target, states: skill.switch, now: skill.state, project: skill.project, scope, note: CONTEXT_NOTE });
}

// What a skill's rule is for: a built-in skill by its name (it has no item), else its item.
const ruleTarget = (skill) => (skill.built_in ? { built_in: skill.name } : { item: skill.item });

// The row a skill's switch adds for `value`, the same from its Details (switchFor, through
// skillSwitch) and from the pick: in its own project for a project's own skill, whatever project is
// picked at the top.
function ruleBody(card, skill, value) {
  return skillRuleBody(card.client, ruleTarget(skill), value, skill.project);
}

// Picking several skills ------------------------------------------------------------------------

// Only a skill with a switch of its own can be picked: not a plugin's, an app's or an account's,
// nor one a policy holds (the server gives those no switch).
export const pickable = (skill) => skill.switch.length > 0;
const NOT_USED = "not used";

const held = (event) => Boolean(event && (event.metaKey || event.ctrlKey || event.shiftKey));

// A card drawn in groups (it has a window shown and groups, as renderContext decides) that hold a
// skill that can be picked. Cursor draws no groups, so it has none.
const canPick = (card) => Boolean(card.windows.length && (card.groups || []).length) && card.skills.some(pickable);

// The rows Turn off or Turn on adds for the picked skills (`keys`, each a `skill.key`): one per skill not
// already at `value`, as its Details switch would; `out`, the keys of rows to take out for skills
// already at `value` (a row waits for them), as a press on that switch's own state does.
export function pickRows(card, keys, value) {
  const bodies = [];
  const out = [];
  for (const key of keys) {
    const skill = card.skills.find((s) => s.key === key);
    if (!skill || !pickable(skill)) continue;
    const body = ruleBody(card, skill, value);
    if (skill.state !== value) bodies.push(body);
    else if (inTray(keyFor(body))) out.push(keyFor(body));
  }
  return { bodies, out };
}

// A press with Cmd or Ctrl (one more, or one less), or with Shift (a run from the anchor). A run
// stays in one group: with the anchor in another group, or none, Shift picks just this pill.
function pressPick(key, range) {
  const { group } = page.pills.get(key);
  const run = [...page.pills].filter(([, pill]) => pill.group === group).map(([one]) => one);
  const { keys, anchor } = page.pick;
  const from = anchor && page.pills.get(anchor)?.group === group ? anchor : null;
  const next = range && !from ? { picked: new Set([...keys, key]), anchor: key } : pickKeys(keys, run, key, { add: !range, range, anchor: from });
  // The pill pressed is the one picked last, wherever a run goes.
  if (next.picked.delete(key)) next.picked.add(key);
  const left = [...next.picked].filter((key) => !pickable(page.pills.get(key).skill)).length;
  setPick(next.picked, next.anchor, left);
}

// Pick the skills of `keys` (only those drawn that can be picked), with `left` that could not be.
function setPick(keys, anchor, left = 0) {
  const keep = [...keys].filter((key) => page.pills.has(key) && pickable(page.pills.get(key).skill));
  page.pick = { client: page.client, project: state.project, keys: new Set(keep), anchor: keep.length ? anchor : null, left };
  listenEscape();
  showPick();
}

const dropPick = () => setPick([], null);

// The pick drawn on the pills and the bar, with nothing else drawn again: focus, an open Details and
// the page's motion stay as they are.
function showPick() {
  const { keys, left } = page.pick;
  for (const [key, pill] of page.pills) {
    const on = keys.has(key);
    pill.node.classList.toggle("picked", on);
    // A check over its corner, for the eye; ", selected" for a screen reader.
    if (on && !pill.said) {
      const check = el("i", "ctx-pickmark");
      check.setAttribute("aria-hidden", "true");
      check.append(icon("check", 10));
      pill.said = [check, el("span", "sr-only", ", selected")];
      pill.node.append(...pill.said);
    }
    if (!on && pill.said) {
      for (const node of pill.said) node.remove();
      pill.said = null;
    }
  }
  const bar = page.pickBar;
  if (!bar) return;
  const shown = Boolean(keys.size || left);
  bar.slot.classList.toggle("has-pick", shown);
  bar.node.hidden = !shown;
  if (bar.caption) bar.caption.hidden = shown;
  const words = shown ? [keys.size ? PICK_BAR.selected(keys.size) : null, left ? leftOut(left) : null].filter(Boolean).join(" · ") : "";
  bar.said.textContent = words;
  if (!shown) return;
  bar.words.textContent = words;
  for (const act of bar.acts) act.hidden = !keys.size;
}

// The slot over the groups with `caption` (or nothing) and the bar: "2 selected", then Turn off,
// Turn on and Clear. The bar shows only while something is picked.
function pickBarFor(caption) {
  const slot = el("div", "ctx-pickslot");
  const node = el("div", "sw-picked ctx-picked");
  node.hidden = true;
  const words = el("span");
  // Said to a screen reader when the pick changes, without taking focus. It stands in the slot, not
  // in the bar, which is hidden until a pick: a live region that appears may not be spoken.
  const said = el("span", "sr-only");
  said.setAttribute("role", "status");
  const act = (label, value) => {
    const one = button(label, () => flipPick(value));
    one.dataset.tip = CONTEXT_PICK_TIP;
    return one;
  };
  const acts = [act(PICK_BAR.off, "off"), act(PICK_BAR.on, "on")];
  node.append(words, ...acts, button(PICK_BAR.clear, () => letGo()));
  if (caption) slot.append(caption);
  slot.append(node, said);
  return { slot, node, words, said, acts, caption };
}

// The pick goes from a press on the bar, whose button then leaves: focus goes to the pill picked
// last that is still on the page in an open group, else to the first one picked, else nowhere.
function letGo() {
  const opened = page.groups[page.client] || new Set();
  const keys = [...page.pick.keys];
  const shown = (key) => page.pills.get(key)?.node.isConnected && opened.has(page.pills.get(key).group);
  const to = keys.findLast(shown) ?? keys[0];
  dropPick();
  if (to && page.pills.get(to).node.isConnected) page.pills.get(to).node.focus();
}

// Turn the picked skills off or on: their rows join the tray in one preview, and the pick is let
// go at the press. Nothing is written before Apply.
async function flipPick(value) {
  const model = current("context");
  const card = ((model && model.clients) || []).find((c) => c.client === page.pick.client);
  const { bodies, out } = card ? pickRows(card, page.pick.keys, value) : { bodies: [], out: [] };
  letGo();
  if (out.length) await takeOut(out);
  return addRowsToTray(bodies, { note: CONTEXT_NOTE });
}

// A text field: the search box, a find box, any input, text area or editable text.
const typing = (node) => Boolean(node && (/^(INPUT|TEXTAREA|SELECT)$/.test(node.tagName) || node.isContentEditable));

// While skills are picked on Context, Escape is heard on the whole page first: it lets them go
// before it closes Details.
let escapeOn = false;
function listenEscape() {
  if (escapeOn || typeof document === "undefined" || !document.addEventListener) return;
  escapeOn = true;
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || state.view !== "context" || !(page.pick.keys.size || page.pick.left)) return;
    // A drag of the limit line, or a text field, takes its own Escape.
    if (page.lineMoves() || typing(event.target)) return;
    event.stopPropagation();
    dropPick();
  }, true);
}

// The skill list limit ---------------------------------------------------------------------------

// The row a place adds: a value the server offered (a share, or "default", which takes the key out).
// `param` names it as the server's `limit.param` does.
export function limitBody(client, value, param = "fraction") {
  return { action: "skill.limit", targets: [{ client }], params: { [param]: value } };
}

// The value a row asks for, or undefined.
const rowValue = (row, param) => (row ? (row.body.params || {})[param] : undefined);

// One row per client, whatever its value: a press adds it (or puts this value in place of the
// other); a second press of the same value takes it out.
export function pickLimit(body, param = "fraction") {
  const key = keyFor(body);
  const row = trayRow(key);
  if (row && rowValue(row, param) === body.params[param]) return takeOut(key);
  return addToTray(body, { note: CONTEXT_NOTE });
}

function limitButton(client, choice, primary, param) {
  const body = limitBody(client, choice[param], param);
  const key = keyFor(body);
  const node = button(choice.label, () => pickLimit(body, param), primary ? "btn primary" : "btn");
  node.dataset.focus = `limit:${choice[param]}`;
  followTray(node, key, () => {
    const on = rowValue(trayRow(key), param) === choice[param];
    node.setAttribute("aria-pressed", String(on));
    node.classList.toggle("pending", on);
  });
  return node;
}

// What the limit control of a card works with, or null when the server offers nothing to change and
// gives no places (the line then is only a picture; while changes wait it can have places with
// nothing to suggest). `steps`: the places, left to right; `at`: the place the new
// limit has now (the tray's row, else today's); `reach`: the limit the bar must have room for, never
// less than today's limit and the chat's own, so every place up to them is to scale.
export function controlOf(card) {
  const limit = card.limit;
  if (!limit || !(limit.offer || limit.back || (limit.steps || []).length)) return null;
  const param = limit.param || "fraction";
  const steps = limit.steps || [];
  const here = Math.max(0, steps.findIndex((s) => s.now));
  const row = trayRow(keyFor(limitBody(card.client, null, param)));
  const asked = steps.findIndex((s) => s.value === rowValue(row, param));
  const at = asked >= 0 ? asked : here;
  const offered = limit.offer ? steps.findIndex((s) => s.value === limit.offer[param]) : -1;
  const chat = (card.windows && card.windows[0] && card.windows[0].budget) || 0;
  const limits = [at, offered, here].map((i) => (steps[i] ? steps[i].limit : 0));
  const reach = Math.max(chat, ...limits);
  const beyond = steps.filter((s) => s.limit > reach).length;
  return { client: card.client, param, steps, here, at, offered, reach, beyond, waits: Boolean(row) };
}

// The place a pointer leads to. `x`: the pointer in % of the bar. Within SNAP of the suggested place,
// the suggested place, unless today's place (or the default) is nearer: those can always be had.
export function stepAt(control, x, pct) {
  const spots = placesOf(control, pct);
  let best = 0;
  for (let i = 1; i < spots.length; i += 1) if (Math.abs(spots[i] - x) < Math.abs(spots[best] - x)) best = i;
  const fixed = control.steps[best] && (control.steps[best].now || control.steps[best].value === "default");
  if (!fixed && control.offered >= 0 && Math.abs(spots[control.offered] - x) <= SNAP) return control.offered;
  return best;
}

// How much wider than `reach` the bar is drawn, with `beyond` places past it: 4% more for a picture
// of the place itself, else PAST_ROOM, or more to give each place past it PAST_GAP % of the bar
// (up to PAST_MOST: Codex's twenty places keep most of the bar to scale).
export function roomFor(beyond) {
  if (!beyond) return 1.04;
  return Math.min(PAST_MOST, Math.max(PAST_ROOM, 100 / (PAST_END - PAST_GAP * beyond)));
}

// Where each place is, in % of the bar: to scale up to `reach`, then spread evenly up to 98%.
export function placesOf(control, pct) {
  const from = pct(control.reach);
  const room = Math.max(0, PAST_END - from);
  let past = 0;
  return control.steps.map((s) => (s.limit <= control.reach ? pct(s.limit) : from + (room * ++past) / control.beyond));
}

// The limit line as a control: a handle on the line where the new limit is (on the chat's own line
// until there is a new one), the flag beside it that opens Details, and while it moves a second line,
// "next chats", with the server's words for that place. Pointer and keys move it place by place; a
// release or Enter adds the row (or takes it out at today's limit); Esc puts it back. Nothing is read
// from the server meanwhile and the page is not drawn again: only these parts change. While it
// moves, the handle, the line, its tag and the readout glide to each place (style.css); when the bar
// is drawn again for the same window, they and the chat's line move from where they stood, in 240 ms
// as the bar's pieces do. `chatLine`: the chat's own limit line; `at`: the window drawn.
function limitControl(card, control, { hold, pct, flag, chatLimit, chatLine, at }) {
  const { steps } = control;
  const spot = (i) => (steps[i] ? Math.min(placesOf(control, pct)[i], 100) : 100);
  const grip = el("span", "ctx-grip");
  grip.setAttribute("role", "slider");
  grip.setAttribute("tabindex", "0");
  grip.setAttribute("aria-label", LIMIT.title);
  grip.dataset.tip = "";
  grip.dataset.focus = `limit:${card.client}`;
  if (steps.length) {
    grip.setAttribute("aria-valuemin", String(steps[0].limit));
    grip.setAttribute("aria-valuemax", String(steps.at(-1).limit));
  }
  const next = el("i", "ctx-next");
  const tag = el("span", "ctx-next-tag");
  const readout = el("span", "ctx-readout");
  readout.setAttribute("aria-hidden", "true");
  const mark = el("i", "ctx-mark");
  if (control.offered >= 0) mark.style.left = `${spot(control.offered)}%`;
  // Without a line of the chat's own, the flag says today's limit and goes where it is.
  if (!flag) {
    const today = steps[control.here];
    flag = el("span", "ctx-flag", today ? `${LIMIT.today}: ${fmt(today.limit)} ${card.unit}` : LIMIT.title);
    flag.style.left = `calc(${spot(control.here)}% + 8px)`;
    if (spot(control.here) > 70) Object.assign(flag.style, { left: "", right: "0" });
    hold.append(flag);
  }
  flag.classList.add("act");
  flag.addEventListener("click", () => openLimit(card.client));
  hold.classList.add("ctl");
  hold.append(next, tag, mark, readout, grip);

  // `shown`: the place drawn now; `moving`: a drag or keys moved it since the last commit.
  let shown = control.at;
  let moving = false;
  page.lineMoves = () => moving || Boolean(press);
  // Where each part stands, for the next time the bar is drawn; a hidden part, or the flag at the
  // bar's right end, stands nowhere and just shows then. `carried`: a carry from the last draw runs.
  const parts = { grip, next, tag, readout, ...(chatLine ? { line: chatLine } : {}), ...(flag && !flag.style.right ? { flag } : {}) };
  const before = page.line.at === at ? page.line.lefts : new Map();
  const lefts = new Map();
  page.line = { at, lefts };
  const note = () => {
    for (const [key, node] of Object.entries(parts)) {
      if (node.hidden) lefts.delete(key);
      else lefts.set(key, node.style.left);
    }
  };
  let carried = false;
  const differs = (i) => steps[i] && (chatLimit === null || steps[i].limit !== chatLimit);
  const draw = (i, live) => {
    const started = performance.now();
    shown = i;
    const left = `${spot(i)}%`;
    grip.style.left = left;
    const line = differs(i);
    next.hidden = !line;
    next.style.left = left;
    tag.hidden = !line || live;
    if (line) tag.textContent = `${LIMIT.next}: ${fmt(steps[i].limit)} ${card.unit}`;
    tag.style.left = left;
    tag.classList.toggle("end", spot(i) > 60);
    readout.hidden = !live || !steps[i];
    if (steps[i]) {
      readout.textContent = steps[i].say;
      readout.style.left = left;
      readout.classList.toggle("end", spot(i) > 60);
      grip.setAttribute("aria-valuenow", String(steps[i].limit));
      grip.setAttribute("aria-valuetext", steps[i].say);
    }
    mark.hidden = !live || control.offered < 0;
    next.classList.toggle("pending", control.waits && !live);
    if (live && carried) {
      // A move cuts the carry short, so the handle follows the pointer at once. A CSS transition
      // (the glide) has a transitionProperty; the carry does not.
      carried = false;
      for (const node of Object.values(parts)) for (const move of node.getAnimations?.() || []) if (!move.transitionProperty) move.cancel();
    }
    note();
    if (live) performance.measure("kitden:limit-step", { start: started, end: performance.now() });
  };
  draw(control.at, false);
  for (const [key, node] of Object.entries(parts)) {
    const was = before.get(key);
    const now = node.style.left;
    if (node.hidden || was === undefined || was === now) continue;
    animateTo(node, [{ left: was }, { left: now }], { dur: 240 });
    carried = true;
  }

  // A release or Enter on place `i`: today's place takes the row out (or leaves it out), another
  // place adds its row unless that row waits already.
  const commit = (i) => {
    moving = false;
    const step = steps[i];
    draw(i, false);
    const key = keyFor(limitBody(card.client, null, control.param));
    if (!step || step.now) return trayRow(key) ? takeOut(key) : null;
    if (rowValue(trayRow(key), control.param) === step.value) return null;
    return addToTray(limitBody(card.client, step.value, control.param), { note: CONTEXT_NOTE });
  };
  const cancel = () => {
    moving = false;
    draw(control.at, false);
  };

  let press = null;
  grip.addEventListener("pointerdown", (event) => {
    if (event.button !== undefined && event.button !== 0) return;
    event.preventDefault();
    grip.focus();
    try { grip.setPointerCapture(event.pointerId); } catch { /* a pointer that is gone */ }
    press = { x: event.clientX, dragging: false };
  });
  grip.addEventListener("pointermove", (event) => {
    if (!press || !steps.length) return;
    if (!press.dragging && Math.abs(event.clientX - press.x) < DRAG_START) return;
    if (!press.dragging) {
      document.documentElement.classList.add("grabbing");
      // The tag takes the place under the handle where its hover words were: they stay off until
      // the pointer has left the handle and come back (tips.js).
      grip.dispatchEvent?.(new Event("quiettip", { bubbles: true }));
    }
    press.dragging = true;
    moving = true;
    const box = hold.getBoundingClientRect();
    const x = ((event.clientX - box.left) / (box.right - box.left)) * 100;
    const i = stepAt(control, x, pct);
    if (i !== shown || readout.hidden) draw(i, true);
  });
  const release = (event) => {
    if (!press) return;
    const was = press;
    press = null;
    document.documentElement.classList.remove("grabbing");
    if (event.type !== "pointerup") return cancel();
    if (!was.dragging) return openLimit(card.client);
    if (moving) commit(shown);
  };
  grip.addEventListener("pointerup", release);
  grip.addEventListener("pointercancel", release);
  grip.addEventListener("keydown", (event) => {
    const move = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
    // Home and End go to the first and the last place, as on any slider.
    const end = { Home: 0, End: steps.length - 1 }[event.key];
    if ((move || end !== undefined) && steps.length) {
      event.preventDefault();
      // The readout takes the place under the handle where its hover words were: they stay off, as
      // for a drag.
      if (!moving) grip.dispatchEvent?.(new Event("quiettip", { bubbles: true }));
      const i = end !== undefined ? end : Math.min(steps.length - 1, Math.max(0, shown + move));
      moving = moving || i !== control.at;
      draw(i, true);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (moving && shown !== control.at) commit(shown);
      else if (!moving) openLimit(card.client);
      else cancel();
    } else if (event.key === "Escape" && (moving || press)) {
      event.preventDefault();
      event.stopPropagation();
      press = null;
      document.documentElement.classList.remove("grabbing");
      cancel();
    }
  });
  grip.addEventListener("blur", () => { if (moving && !press) cancel(); });
}

// Details of the skill list limit: the limit now, the share that fits every description and its
// cost, Set and Back; or why there is no share to offer. Drawn from the latest read, so they
// follow an Apply.
function openLimit(client) {
  const model = current("context");
  const card = model && model.clients.find((c) => c.client === client);
  const limit = card && card.limit;
  if (!limit) return;
  const facts = [];
  if (limit.now) facts.push({ label: LIMIT.now, value: limit.now });
  if (limit.offer) facts.push({ label: LIMIT.offer, value: limit.offer.say }, { label: LIMIT.cost, value: limit.offer.cost });
  const param = limit.param || "fraction";
  const choices = [limit.offer, limit.back].filter(Boolean);
  const actions = choices.map((choice) => ({ node: limitButton(client, choice, choice === limit.offer, param) }));
  // The server's quiet lines: the numbers are a count, not a replay of the chat's list, or skills
  // the chat did not list are counted too.
  let text = null;
  if (limit.counted && limit.counted.length) {
    text = el("section", "ctx-desc");
    text.append(...limit.counted.map((line) => el("p", "ctx-desc-note ctx-counted", line)));
  }
  // With nothing to raise, only the limit now and Back.
  const content = detailsCard({ kind: LIMIT.kind, title: LIMIT.title, facts, why: limit.offer ? limit.note : limit.why, text, actions });
  openPanel(content);
  panelState.current = { type: "context-limit", client };
  keepFrom(() => openLimit(client), content);
}

// Details of what the last chat sent for MCP tools, from the latest read: the totals, then a row
// per server in the server's order (those that did not connect first). No switches.
function openTools(client) {
  const model = current("context");
  const card = model && model.clients.find((c) => c.client === client);
  if (!card || !card.tools) return;
  const content = toolsCard(card);
  openPanel(content);
  panelState.current = { type: "context-tools", client };
  keepFrom(() => openTools(client), content);
}

// The Details content: titled with the window card's chat words ("Last chat · Oct 1"), the client
// and the chat's folder under it.
export function toolsCard(card) {
  const tools = card.tools;
  const { date, folder } = card.fact || {};
  const title = `${card.chat && card.chat.picked ? TOOLS.picked : TOOLS.last}${date ? ` · ${date}` : ""}`;
  const under = `${CLIENT_NAMES[card.client] || card.client}${folder ? ` · in ${folderName(folder)}` : ""}`;
  const facts = [];
  if (tools.search === "on") facts.push({ label: TOOLS.search, value: TOOLS.on });
  if (tools.search === "off") facts.push({ label: TOOLS.search, value: TOOLS.off, warn: true });
  if (tools.names && tools.names.n) facts.push({ label: TOOLS.names, value: `${fmt(tools.names.n)} · ${fmt(tools.names.chars)} characters` });
  if (tools.full && tools.full.n) facts.push({ label: TOOLS.full, value: `${count(tools.full.n, "tool", "tools")} · ${fmt(tools.full.chars)} characters` });
  if (tools.full && tools.full.loaded) facts.push({ label: TOOLS.loaded, value: count(tools.full.loaded, "tool", "tools") });
  let list = null;
  if (tools.servers.length) {
    // Two groups in the server's order: "Servers" (in the client's settings or plugins), then
    // "Not in your settings". A group with no server has no head.
    list = el("section", "tool-list");
    for (const [head, known] of [[TOOLS.servers, true], [TOOLS.unknown, false]]) {
      const servers = tools.servers.filter((server) => Boolean(server.known) === known);
      if (!servers.length) continue;
      const rows = el("div", "sw-list");
      rows.append(...servers.map(serverRow));
      list.append(el("h2", "sw-head", head), rows);
    }
  }
  return detailsCard({ kind: TOOLS.kind, title, id: under, facts, list });
}

// A server's row: its name over "1 name · 1 in full · 86 characters", or, when it did not connect,
// its reason in amber.
function serverRow(server) {
  const parts = [];
  if (server.why) parts.push(TOOLS_WHY[server.why] || TOOLS_WHY.other);
  else {
    if (server.names) parts.push(count(server.names, "name", "names"));
    if (server.full) parts.push(`${fmt(server.full)} in full`);
    if (server.chars) parts.push(`${fmt(server.chars)} characters`);
  }
  const row = el("div", "sw-row");
  const words = el("div", "sw-tx");
  const name = el("span", "sw-name");
  name.append(el("b", null, server.name));
  words.append(name);
  if (parts.length) words.append(el("small", server.why ? "warn" : null, parts.join(" · ")));
  row.append(words);
  return row;
}

// The fix under the verdict: the suggested limit ("1.1%: all 20 skills fit.
// About 650 more characters in every chat (about 160 tokens).") with its Set button, the one the
// limit's Details have; or, when the list did not fit and there is none, why. Null when nothing
// needs fixing.
function fixFor(card) {
  const limit = card.limit;
  if (!limit) return null;
  const box = el("p", "ctx-fix");
  if (limit.offer) {
    box.append(el("span", null, `${limit.offer.say}. ${limit.offer.cost}. ${SCOPE}`), limitButton(card.client, limit.offer, true, limit.param || "fraction"));
  } else if (limit.why && card.lamp === "warn") box.append(el("span", null, limit.why));
  else return null;
  return box;
}

// "How this is counted": folded, with the server's lines; it stays open across a redraw.
function howFor(lines) {
  const box = el("details", "ctx-how");
  const summary = el("summary", null, HOW);
  summary.addEventListener("click", () => { page.how = !box.open; });
  const list = el("ul");
  list.append(...lines.map((line) => el("li", null, line)));
  box.append(summary, list);
  box.open = page.how;
  return fold(box);
}

// The estimate after Apply ---------------------------------------------------------------------

// The tray's skill rules for the clients of `model`: client -> skill key -> state; and its
// skill list limits under `limits`: client -> Claude Code's share or Codex's tokens (or "default").
// A plugin's own switch, from Context or the Library (one row, `switch:<item>`), sets each skill
// that follows that plugin. A skill goes by its key (`skill.key`), for the server and for the
// page's own marks: a row for one of two skills with one name names only that one.
function draftFrom(model) {
  const draft = {};
  for (const { body } of tray.rows) {
    if (body.action === "plugin.disable" || body.action === "plugin.enable") {
      const item = (body.targets || [])[0]?.item;
      const value = body.action === "plugin.disable" ? "off" : "on";
      for (const card of (model && model.clients) || []) {
        for (const skill of card.skills) if (skill.plugin_switch && skill.plugin_switch.item === item) (draft[card.client] ||= {})[skill.key] = value;
      }
      continue;
    }
    if (body.action === "skill.limit") {
      const params = body.params || {};
      const value = "tokens" in params ? params.tokens : params.fraction;
      for (const target of body.targets || []) (draft.limits ||= {})[target.client] = value;
      continue;
    }
    if (body.action !== "skill.rule") continue;
    for (const target of body.targets || []) {
      const card = model && model.clients.find((c) => c.client === target.client);
      const skill = card && card.skills.find((s) => (target.built_in ? s.built_in && s.name === target.built_in : s.item && s.item === target.item));
      if (skill) (draft[target.client] ||= {})[skill.key] = ruleState(body.params);
    }
  }
  return draft;
}

// The tray's states for a card of the page's latest read, skill key -> state: what the pills, the
// groups and the heat go by.
const statesOf = (card) => draftFrom(current("context"))[card.client] || {};

// Each read of the page sends the tray's skill states, so the server answers with the estimate
// after Apply.
setContextDraft(() => {
  const model = current("context");
  if (!model) return null;
  const draft = draftFrom(model);
  page.draft = JSON.stringify(draft);
  return draft;
});

// The tray changed (or the page drew a read made with other rows): while Context shows, it reads
// again with the rows as they are now, and draws the answer.
function followDraft() {
  const model = current("context");
  if (!model) return;
  const draft = JSON.stringify(draftFrom(model));
  // An add changes no estimate: the page is drawn again, not read.
  const adds = JSON.stringify((model.clients || []).map((card) => addsOf(card.client)));
  const drawn = page.adds;
  page.adds = adds;
  if (drawn !== undefined && adds !== drawn && draft === page.draft && state.view === "context") render();
  if (draft === page.draft) return;
  page.draft = draft;
  if (state.view !== "context") return;
  loadContext().then(() => afterPress(() => { if (state.view === "context") render(); })).catch(reportError);
}
onTray(followDraft);
