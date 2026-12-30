// What the Kits page's files share about a Kit's rows: which skills of a client can go in, each by
// the exact copy, or why not (`kitRows`, `kitCopy`), the words about the room left, a group's
// button, the question before a Kit goes, and the pace of its motion. It asks the server nothing.
import { button, el, icon } from "./dom.js";
import { KIT_ITEMS } from "./kit-share.js";
import { CLIENT_NAMES } from "./parts.js";
import { pressesOnce } from "./press.js";

export const KIT_WORDS = {
  clear: "Clear Kit",
  switch: "Clear this Kit and switch?",
  clearSwitch: "Clear and switch",
  cancel: "Cancel",
  lost: "Its project or client is not here any more.",
};
// Why a skill row cannot go in. The server says it for a copy it knows (library_map.py KIT_WHY);
// these are what only the page knows.
export const KIT_WHY = {
  missing: (client) => `Not in ${CLIENT_NAMES[client] || client}`,
  same: "Another source has a skill with this name",
  unresolved: "Kitden cannot tell which copy loads here",
};

// Each skill of the Library's rows (`answer`), once, in their order, joined with the map's entry of
// the same row key: { entry, id } with the exact inventory id for `client`, or { entry, why }. A
// skill another source has by name too is left out of a group's press; `alone` is its copy when it
// is known, which its own plus may add.
export function kitRows(answer, map, client) {
  const mapped = new Map(((map && map.groups) || []).flatMap((group) => group.items || []).map((item) => [item.id, item]));
  const seen = new Set();
  const rows = [];
  for (const group of (answer && answer.groups) || []) {
    for (const entry of group.items) {
      if (entry.kind !== "skill" || seen.has(entry.id)) continue;
      seen.add(entry.id);
      rows.push({ entry, ...kitCopy(entry, mapped.get(entry.id), client) });
    }
  }
  return rows;
}

export function kitCopy(entry, mapped, client) {
  const cell = (entry.cells || {})[client];
  const copies = mapped && mapped.kit;
  const kit = copies ? copies[client] : null;
  if (!cell || cell.state === "none" || (copies && !kit)) return { why: KIT_WHY.missing(client) };
  if (!kit) return { why: KIT_WHY.unresolved };
  if (kit.why) return { why: kit.why };
  // Needs review is about another client's copy: this client's own is known.
  if (cell.state !== "on" && cell.state !== "review") return { why: KIT_WHY.unresolved };
  if (entry.same_name) return { why: KIT_WHY.same, alone: kit.id };
  return { id: kit.id };
}

export const roomWords = (count, limit = KIT_ITEMS) => (count < limit ? `${count} selected. Choose up to ${limit - count} more.` : `${count} selected, the most a Kit holds.`);

// A quiet plus over two layers that adds `name`, and a tick under it: both are drawn, and the class
// `on`, which the caller sets, shows the tick in place of the plus.
export function rowButton(name, press) {
  const node = button("", press, "btn ghost small kit-pick");
  node.append(icon("stack-add", 14, "ic kit-glyph-add"), icon("check", 14, "ic kit-glyph-on"));
  node.setAttribute("aria-label", `Add ${name} to Kit`);
  return node;
}

// The pace of the Kit's motion (docs/design.md, Kit add): every time is a base time divided by
// KIT_PACE. The owner chose a third of the base speed. Tune it here only.
export const KIT_PACE = 0.33;
export const kitMs = (ms) => ms / KIT_PACE;

// A question in the page's place: its words and the buttons that answer it.
export function askLine(words, buttons) {
  const line = el("div", "kit-line kit-ask");
  line.setAttribute("role", "group");
  line.setAttribute("aria-label", "Kit");
  line.append(el("strong", null, words), ...buttons);
  return line;
}

// The question before a change that would drop the picks: Clear and switch, or Cancel. The first has
// the focus: Enter still held on what asked must not press it.
export function switchLine(yes, no) {
  const clear = button(KIT_WORDS.clearSwitch, yes, "btn small");
  clear.dataset.focus = "kit:switch";
  pressesOnce(clear);
  const cancel = button(KIT_WORDS.cancel, no, "btn ghost small");
  cancel.dataset.focus = "kit:cancel";
  return askLine(KIT_WORDS.switch, [clear, cancel]);
}
