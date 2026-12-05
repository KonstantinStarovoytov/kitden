// Tools of a server in the Kitden gateway: a switch each, for the project picked at the top.
import { postJson } from "./api.js";
import { previewButton, switchNode } from "./details.js";
import { button, el, icon, plural } from "./dom.js";
import { ALL_PROJECTS, flag, folderName } from "./parts.js";
import { dragPick, pickKeys } from "./pick.js";
import { review } from "./review.js";
import { data } from "./store.js";
import { keyFor } from "./tray.js";
import { PICK_BAR } from "./words.js";

// The project's folder name, as the picker at the top shows it.
export function projectLabel(id) {
  const found = (data.projects || []).find((p) => p.id === id);
  return found ? folderName(found.path) : id;
}

// What a tool says it does, as its row says it: from the server's hint, or "may write" by its
// name; nothing when neither says.
const DOES = { reads: "Reads only", writes: "May write", "may write": "May write" };
// The whole server's quiet line: how many of its tools are on where the list is for.
const wholeWords = (on, all) => (on ? `${on} of ${all} tools on` : "Every tool is off");

// The rows of a held server's switches, for the project picked at the top (`where`, its folder
// name) or for all projects (null): the whole server first ("3 of 4 tools on"), then each tool it
// lists ("Read file · Reads only"). A row that differs names what it follows without its own
// setting: the project around it, or all projects. A tool's hint says whether it reads or writes,
// from the server or by its name, and a tool nobody calls says so ("May write · not used").
export function toolRows(answer, where, now = new Date()) {
  const place = where || "all projects";
  const tools = answer.tools || [];
  const row = (key, tool, name, sub, entry) => {
    const on = entry.state !== "off";
    const what = tool === null ? answer.server : `${tool} of ${answer.server}`;
    const follows = entry.follows || "all projects";
    const hint = tool === null ? null : entry.hint || null;
    const hintFrom = tool === null ? null : entry.hint_from || null;
    return { key, tool, name, sub, description: entry.description || null, on, hint, hintFrom, calls: tool === null ? null : callsText(entry.calls), flag: entry.new ? "New" : null, differs: Boolean(entry.differs), follows, label: `Turn ${on ? "off" : "on"} ${what} in ${place}…` };
  };
  const on = tools.filter(isOn).length;
  const unused = new Set(notUsed(answer, now));
  const sub = (t) => {
    const said = [t.title, DOES[t.hint]].filter(Boolean).join(" · ");
    if (!unused.has(t.name)) return said || null;
    return said ? `${said} · not used` : "Not used";
  };
  return [
    row("server", null, "Whole server", tools.length ? wholeWords(on, tools.length) : null, answer),
    ...tools.map((t) => row(`tool:${t.name}`, t.name, t.name, sub(t), t)),
  ];
}

// A tool is on where the answer is for (with a project picked, `effective` holds its rule there).
const isOn = (t) => (t.effective ?? t.state) === "on";

// After how many days of counting a tool nobody called is "not used".
export const NOT_USED_AFTER_DAYS = 14;

// The day the gateway started counting the server's calls (`counted_since`, UTC minutes), when it
// is a date no later than `now`; else not known (null).
function countedSince(answer, now) {
  if (typeof answer.counted_since !== "string") return null;
  const since = new Date(answer.counted_since);
  return since <= now ? since : null;
}

// A tool was called since the start day when its last call is no earlier: a count kept from
// before that day (an older Kitden, or a day that moved) does not say so.
const calledSince = (t, since) => Boolean(t.calls && t.calls.count > 0 && !(new Date(t.calls.last) < since));

// The tools that are on and were called since the start day; none when that day is not known.
export function calledTools(answer, now = new Date()) {
  const since = countedSince(answer, now);
  return since ? (answer.tools || []).filter((t) => isOn(t) && calledSince(t, since)).map((t) => t.name) : [];
}

// The tools that are on, not new, and not called since the start day, once the server has counted
// for NOT_USED_AFTER_DAYS days; none before, or when the start day is not known.
export function notUsed(answer, now = new Date()) {
  const since = countedSince(answer, now);
  if (!since || now - since < NOT_USED_AFTER_DAYS * 86400000) return [];
  return (answer.tools || []).filter((t) => isOn(t) && !t.new && !calledSince(t, since)).map((t) => t.name);
}

// The Calls fact: how many of the tools that are on were called, and since when ("1 of 3 tools ·
// since 2 Oct"). Null when the start day is not known or no tool is on.
export function callsFact(answer, now = new Date()) {
  const since = countedSince(answer, now);
  const on = (answer.tools || []).filter(isOn);
  if (!since || !on.length) return null;
  return { label: "Calls", value: `${calledTools(answer, now).length} of ${on.length} tools · since ${dayText(since)}` };
}

// The head over a server's switches: "Tools · All projects" or "Tools · atlas".
export const toolsHead = (where) => `Tools · ${where || ALL_PROJECTS}`;
export const NO_TOOLS = "Kitden does not know its tools yet. Refresh tools asks the server.";

// Over the switches of a server that is off: its tools keep their own switches, but none is
// offered. With All projects it is off by the shared rule, never "in all projects": the known
// projects whose own rule turns it on are counted (as the map block says "On in 2 projects").
// Null while it is on.
export function offNote(answer, where) {
  if (answer.state !== "off") return null;
  if (where) return el("p", "muted", `${answer.server} is off in ${where}, so none of its tools are offered there.`);
  const others = answer.shared ? (answer.projects || []).filter((p) => p.server && p.server !== answer.shared).length : 0;
  const otherwise = others ? ` ${plural(others, "project decides", "projects decide")} otherwise.` : "";
  return el("p", "muted", `${answer.server} is off by the shared rule, so none of its tools are offered.${otherwise}`);
}

// A server's switches as the mockup lists them (`rows` from toolRows): the whole server first,
// then each tool. A press adds the row's rule for `project` (null: all projects) to the tray, and
// a second press on a pending switch takes it out (switchNode). `back(key)` is the way
// back to its Details after a refusal; `flip` names the switch that has just flipped.
//
// Several tools can be picked and turned off or on in one row of the preview: Cmd (Mac) or Ctrl
// and a press picks one more, Shift a run, and a drag over the rows picks the rows it covers. A
// bar then says how many, with Turn off, Turn on and Clear; Space turns them all off (or on, when
// all are off), and Escape lets them go. The bar stands in `slot`, the line of fixed height over
// the list that holds its head: the bar takes the head's place, so no row moves.
export function switchList(rows, { server, project, back = () => null, flip = null, slot = el("div", "sw-pickslot") }) {
  const list = el("div", "sw-list");
  const tools = rows.filter((row) => row.tool !== null);
  const keys = tools.map((row) => row.tool);
  const nodes = new Map();
  // The pick is shared with the Gateway map (toolPick): this list shows it and changes it.
  const mine = () => (toolPick.server === server ? toolPick.tools : new Set());
  const states = new Map(tools.map((row) => [row.tool, Boolean(row.on)]));
  const pick = (next, from) => setToolPick(server, next, from, { states, project });
  const head = slot.children[0] || null;
  const bar = el("div", "sw-picked");
  bar.hidden = true;
  slot.append(bar);
  const action = (label, tip, run) => {
    const node = button(label, run);
    node.dataset.tip = tip;
    return node;
  };
  // Drawn again on every change of the pick; a list taken off the page stops listening.
  let placed = false;
  const show = () => {
    if (list.isConnected) placed = true;
    else if (placed) return stop();
    const picked = mine();
    for (const [key, node] of nodes) {
      node.classList.toggle("picked", picked.has(key));
      node.setAttribute("aria-selected", String(picked.has(key)));
    }
    // The bar shows only while tools are picked, and stays in view while the panel scrolls. The
    // head is then out of sight, but a screen reader still finds it.
    bar.hidden = !picked.size;
    slot.classList.toggle("has-pick", picked.size > 0);
    if (head) head.classList.toggle("sr-only", picked.size > 0);
    if (!picked.size) return bar.replaceChildren();
    // Only Turn off and Turn on say what the label leaves out: one row for all of them.
    const one = "One row in the preview for all of them. Space does the same, Escape lets them go.";
    bar.replaceChildren(
      el("span", null, PICK_BAR.selected(picked.size)),
      action(PICK_BAR.off, one, () => flipToolPick("off", back(null))),
      action(PICK_BAR.on, one, () => flipToolPick("on", back(null))),
      button(PICK_BAR.clear, () => pick(new Set(), null)),
    );
  };
  for (const row of rows) {
    const rule = (value) => ({ action: "gateway.rule", targets: [], params: { server, tool: row.tool, state: value, project } });
    const node = switchRow(row, rule, back, flip);
    if (row.tool !== null) {
      nodes.set(row.tool, node);
      node.addEventListener("click", (event) => {
        if (event.target.closest?.("button, a, input")) return;
        const next = pickKeys(mine(), keys, row.tool, { add: event.metaKey || event.ctrlKey, range: event.shiftKey, anchor: toolPick.anchor });
        pick(next.picked, next.anchor);
      });
    }
    list.append(node);
  }
  // A drag over the rows (not from a switch or a button) picks the rows it covers; with Cmd or
  // Ctrl, on top of what is picked.
  dragPick(list, { nodes: () => nodes, skip: "button, a, input, summary", current: mine, onHits: (hits, base) => pick(new Set([...base, ...hits]), toolPick.anchor) });
  const stop = onToolPick(show);
  show();
  return list;
}

// The tools picked now, all of one server, shared by its Details list and the Gateway map, and
// the last one picked (`anchor`, where Shift starts).
// `states` says which of its tools are on, and `project` is where a rule for them goes (null:
// all projects).
export const toolPick = { server: null, tools: new Set(), anchor: null, states: new Map(), project: null };
const pickWatchers = new Set();

// Pick `tools` of `server` (none: nothing is picked); every watcher hears it.
export function setToolPick(server, tools, anchor = null, { states = toolPick.states, project = toolPick.project } = {}) {
  const any = tools.size > 0;
  Object.assign(toolPick, { server: any ? server : null, tools: new Set(tools), anchor: any ? anchor : null, states: any ? states : new Map(), project: any ? project : null });
  if (any) listenKeys();
  for (const watch of [...pickWatchers]) watch();
}

// Turn the picked tools off or on: one row of the preview, and the pick is let go. `back` is the
// way back to Details after a refusal, if any.
export function flipToolPick(state, back = null) {
  const { server, project } = toolPick;
  const body = pickedBody(server, project, [...toolPick.tools], state);
  setToolPick(null, new Set());
  return review(body, { back });
}

// While tools are picked, Escape and Space are heard on the whole page first, wherever focus is
// (a block on the map, a row in Details): Escape lets them go before it closes Details, and Space
// turns them off (on, when all are off) instead of scrolling or pressing what has focus. Space in
// a field, on a switch or on a button of the picked bar stays theirs.
let keysOn = false;
function listenKeys() {
  if (keysOn || typeof document === "undefined" || !document.addEventListener) return;
  keysOn = true;
  document.addEventListener("keydown", (event) => {
    if (!toolPick.tools.size) return;
    if (event.key === "Escape") {
      event.stopPropagation();
      setToolPick(null, new Set());
    } else if (event.key === " " && !event.target.closest?.("input, textarea, select, [contenteditable], [role=switch], .sw-picked, .hint-acts, #dock")) {
      event.preventDefault();
      event.stopPropagation();
      const anyOn = [...toolPick.tools].some((name) => toolPick.states.get(name));
      Promise.resolve(flipToolPick(anyOn ? "off" : "on")).catch(() => {});
    }
  }, true);
}

// Hear every change of the tool pick; returns the way to stop.
export function onToolPick(watch) {
  pickWatchers.add(watch);
  return () => pickWatchers.delete(watch);
}

// One row of the preview that turns the picked tools off or on.
export function pickedBody(server, project, tools, state) {
  return { action: "gateway.rules", targets: [], params: { server, tools, state, project } };
}

// One row: the name (a tool's in mono, with its "New" flag), its quiet line, its description in two
// lines at most (so it reads without a pointer; the whole of it in hover text), and under a project
// with its own rule "Differs from all projects · Use all projects"; then its switch. Its calls
// wait in hover text.
function switchRow(row, rule, back, flip) {
  const node = el("div", row.tool === null ? "sw-row whole" : "sw-row");
  const text = el("div", "sw-tx");
  const name = el("span", "sw-name");
  name.append(el(row.tool === null ? "b" : "code", null, row.name));
  if (row.flag) name.append(flag({ text: row.flag, level: "info" }));
  text.append(name);
  if (row.calls) text.title = row.calls;
  if (row.sub) {
    const sub = el("small", null, row.sub);
    if (row.hintFrom) sub.title = HINT_FROM[row.hintFrom];
    text.append(sub);
  }
  if (row.description) {
    const about = el("small", "about", row.description);
    about.title = row.description;
    text.append(about);
  }
  if (row.differs) text.append(differsLine(row, rule(null), back));
  const toggle = switchNode(row.on, () => review(rule(row.on ? "off" : "on"), { back: back(row.key) }), keyFor(rule(null)), row.label);
  toggle.dataset.focus = row.key;
  // Drawn in its new state after Apply all; the thumb slides there once (the resting style is the truth).
  if (flip === row.key) toggle.classList.add("flipped");
  node.append(text, toggle);
  return node;
}

// A rule of the picked project's own, and the way back to what it follows. The link adds the
// same row as the switch, so both show it waits.
function differsLine(row, body, back) {
  const line = el("small", "differs");
  const use = previewButton(`Use ${row.follows}`, body, { look: "lnk", back: back(`follow:${row.key}`) });
  use.dataset.focus = `follow:${row.key}`;
  line.append(icon("folder", 11), `Differs from ${row.follows} · `, use);
  return line;
}

// How often the gateway forwarded a call to a tool and when last: "12 calls · last today 14:02",
// as a tool's Details and the tool row's hover text say it. The file keeps UTC minutes; the time
// shown is the browser's.
export function callsText(calls, now = new Date()) {
  if (!calls || !calls.count) return null;
  const last = new Date(calls.last);
  const pad = (n) => String(n).padStart(2, "0");
  const time = `${pad(last.getHours())}:${pad(last.getMinutes())}`;
  const today = last.toDateString() === now.toDateString();
  const day = today ? "today" : dayText(last);
  return `${plural(calls.count, "call", "calls")} · last ${day} ${time}`;
}

// A day as the page writes it: "2 Oct".
const dayText = (date) => `${date.getDate()} ${date.toLocaleString("en-GB", { month: "short" })}`;

// The tools the batch switch turns off: those that are on and write, or may write by their name.
export function writingToolsOn(tools) {
  return tools.filter((t) => t.state === "on" && (t.hint === "writes" || t.hint === "may write")).map((t) => t.name);
}

const HINT_FROM = { server: "The server says so.", name: "A guess from its name: the server says nothing." };

// Asks every held server for its tools again. The server says when it is done; without the
// event stream, stop waiting after a minute. Ends when the refresh does, with why it could not
// start (null when it ran), so a server's Details on the Gateway can read its tools again.
export async function refreshTools() {
  const ended = new Promise((resolve) => {
    document.addEventListener("kitden:tools", () => resolve(), { once: true });
    setTimeout(resolve, 60000);
  });
  const result = await postJson("/api/gateway/tools/refresh");
  if (!result.ok) return (result.data && result.data.detail) || `Could not refresh the tools (${result.status}).`;
  await ended;
  return null;
}
