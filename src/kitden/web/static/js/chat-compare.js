// Compare with… on Context (plan E): the chat shown and another chat of the same client and project,
// skill by skill, read from GET /api/context/compare only when a chat is picked for it. Nothing is
// kept: no storage, no address, nothing after the panel closes. Every word from the server goes in
// as text. context.js places the control and the panel; this file holds what they show and the
// guard that drops an answer the page no longer waits for.
import { query } from "./api.js";
import { el, gridCell } from "./dom.js";

export const COMPARE = {
  button: "Compare with…",
  list: "Chats to compare",
  kind: "Compare",
  earlier: "Earlier",
  later: "Later",
  skill: "Skill",
  showAll: "Show all",
  same: "The same skills appeared in the same form.",
  none: "No confirmed changes",
  models: "Models differ.",
  windows: "Windows differ.",
  both: "Models and windows differ.",
};
// Who started a chat, as the chat menu says it (views/words.py CHAT_KIND_SUB); a chat of the
// user's says nothing.
const STARTED = { agent: "started by an agent", scheduled: "a scheduled task", sdk: "run by a script", script: "run by a script" };
const NAMES = { claude_code: "Claude Code", codex: "Codex" };

// What one chat alone cannot give: a fact, said in the menu when it lists no other chat.
export const needsTwo = (client) => `Needs two ${NAMES[client] || client} chats in this project.`;
export const changedCount = (n) => `${n} changed`;
export const unknownCount = (n) => `${n} unknown`;

// The control shows only where a comparison can work: a client whose chats Kitden reads, a chat
// shown, and the one known project that chat belongs to (`chat_project`, the server's, also in
// All projects; none for another folder's chat shown for a picked project).
export function canCompare(card) {
  return Boolean(NAMES[card.client] && card.chat && card.chat.id && card.chat_project && !card.elsewhere);
}

// The chats to compare with: the chat menu's rows (/api/chats), less the chat shown.
export function otherChats(rows, right) {
  return (rows || []).filter((row) => row.id !== right);
}

// The one request: the page's client, the project id and the two chat ids, nothing else.
export function compareUrl({ client, project, left, right }) {
  return `/api/context/compare${query({ client, project, left, right })}`;
}

// The answer is about the client and the two chats asked for (`pair`), else it is not drawn.
export function answersPair(answer, pair) {
  const side = (key) => Boolean(answer[key]) && answer[key].chat === pair[key];
  return answer.client === pair.client && side("left") && side("right");
}

// The two sides in the order to show them: the earlier one first when the server knows it, named
// Earlier and Later; else as asked (the picked chat, then the chat shown), named by their dates.
// No window number: the one in a Codex log is not the one its Context card shows.
export function sidesOf(answer) {
  const order = answer.earlier === "right" ? ["right", "left"] : ["left", "right"];
  const known = answer.earlier === "left" || answer.earlier === "right";
  return order.map((key, i) => {
    const side = answer[key];
    return { key, name: known ? [COMPARE.earlier, COMPARE.later][i] : side.date, line: sideLine(side) };
  });
}

// One chat as a side says it: its date, model and who started it (no window number).
export function sideLine(side) {
  return [side.date, side.model, STARTED[side.started_by]].filter(Boolean).join(" · ");
}

// The note when the two chats ran on other models or windows; null when neither differs.
export function differNote(answer) {
  if (answer.model_differs && answer.window_differs) return COMPARE.both;
  if (answer.model_differs) return COMPARE.models;
  if (answer.window_differs) return COMPARE.windows;
  return null;
}

// The sentence over the rows: none while something changed. Never the same form when a row is
// unknown or a list lost lines Kitden could not read (`lost`).
export function verdictOf(answer) {
  if (answer.changed) return null;
  return answer.unknown || answer.lost ? COMPARE.none : COMPARE.same;
}

// The rows shown: the changed ones; the unknown ones too when asked (`unknown`), or when nothing
// changed; every row with Show all (`all`). In the server's order.
export function shownRows(answer, { all = false, unknown = false } = {}) {
  const withUnknown = unknown || !answer.changed;
  return answer.rows.filter((row) => all || row.result === "changed" || (withUnknown && row.result === "unknown"));
}

// The comparison as Details content (details.js detailsCard's fields): the two sides as facts,
// then the note, the sentence, the counts with their toggles and the rows. The toggles draw the
// rows again in place; nothing else changes.
export function compareCard(answer) {
  const sides = sidesOf(answer);
  const facts = sides.map((side) => ({ label: side.name, value: side.line }));
  const box = el("section", "cmp");
  const note = differNote(answer);
  if (note) box.append(el("p", "cmp-note", note));
  const verdict = verdictOf(answer);
  if (verdict) box.append(el("p", "cmp-verdict", verdict));
  const view = { all: false, unknown: false };
  const table = el("div", "cmp-table");
  table.setAttribute("role", "table");
  table.setAttribute("aria-label", COMPARE.kind);
  table.id = "compare-rows";
  const counts = el("p", "cmp-counts");
  counts.append(el("span", null, changedCount(answer.changed)));
  let unknownButton = null;
  // The unknown rows are reached from their count, unless they show already (nothing changed).
  if (answer.unknown && answer.changed) {
    unknownButton = el("button", "cmp-link", unknownCount(answer.unknown));
    unknownButton.type = "button";
    unknownButton.setAttribute("aria-expanded", "false");
    unknownButton.setAttribute("aria-controls", table.id);
    unknownButton.addEventListener("click", () => {
      view.unknown = !view.unknown;
      draw();
    });
    counts.append(" · ", unknownButton);
  } else if (answer.unknown) {
    counts.append(" · ", el("span", null, unknownCount(answer.unknown)));
  }
  const showAll = el("button", "btn small", COMPARE.showAll);
  showAll.type = "button";
  showAll.setAttribute("aria-pressed", "false");
  showAll.addEventListener("click", () => {
    view.all = !view.all;
    draw();
  });
  const bar = el("div", "cmp-bar");
  bar.append(counts);
  if (answer.unchanged) bar.append(showAll);
  box.append(bar, table);
  function draw() {
    showAll.setAttribute("aria-pressed", String(view.all));
    if (unknownButton) unknownButton.setAttribute("aria-expanded", String(view.unknown || view.all));
    const rows = shownRows(answer, view);
    table.hidden = !rows.length;
    table.replaceChildren(...(rows.length ? [headRow(sides), ...rows.map((row) => skillRow(row, sides))] : []));
  }
  draw();
  return { kind: COMPARE.kind, title: NAMES[answer.client] || answer.client, facts, list: box };
}

export function headRow(sides) {
  const row = el("div", "cmp-row cmp-head");
  row.setAttribute("role", "row");
  row.append(gridCell("columnheader", "sr-only", COMPARE.skill), ...sides.map((side) => gridCell("columnheader", null, side.name)));
  return row;
}

// A skill's row: its name, then what each chat showed, in the order of the sides. An Unknown says
// its reason under it. Narrow, each cell says its side's name too (style.css), so a row reads as a
// stacked pair.
export function skillRow(row, sides) {
  const node = el("div", `cmp-row ${row.result}`);
  node.setAttribute("role", "row");
  node.append(gridCell("rowheader", "cmp-name", row.name));
  for (const side of sides) {
    const seen = row[side.key];
    const cell = gridCell("cell", "cmp-cell");
    cell.append(el("span", "cmp-side", `${side.name}: `), el("span", "cmp-word", seen.word));
    if (seen.reason) cell.append(el("small", "cmp-why", seen.reason));
    node.append(cell);
  }
  return node;
}

// A pair the server cannot compare (409): its reason is the title, and Compare with… again.
export function unavailableCard(answer, client, again) {
  return { kind: COMPARE.kind, title: answer.detail, id: NAMES[client] || client, actions: [{ label: COMPARE.button, run: again }] };
}

// One comparison asked at a time; its answer is shown only while the page is still where it was
// asked (`place()`: client, project, chat, what the panel shows) and no newer one was asked. An
// answer asked before a rescan (`reload()` moved) is never shown: the same pair is asked once
// more, and a second rescan meanwhile drops it. `read(url)` gives { ok, status, data };
// `show(answer, pair)` draws it. `url(pair)` is the address asked (Check a new chat asks its own).
export function compareAsker({ read, place, reload, show, url = compareUrl }) {
  let turn = 0;
  const same = (a, b) => a.length === b.length && a.every((part, i) => part === b[i]);
  return {
    async ask(pair) {
      const mine = ++turn;
      const at = place();
      let since = reload();
      for (let again = false; ; again = true) {
        const answer = await read(url(pair));
        if (mine !== turn || !same(at, place())) return false;
        if (reload() === since) {
          show(answer, pair);
          return true;
        }
        if (again) return false;
        since = reload();
      }
    },
    // Close, or a new visit: an answer on its way is not shown.
    drop() { turn += 1; },
  };
}
