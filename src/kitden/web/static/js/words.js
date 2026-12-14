// The words of a state, the same on every tab: the twin of views/words.py (STATE_WORDS,
// SKILL_STATE_WORDS). One word for one state: tests/unit/test_page_words.py fails on a second
// spelling. Pure, so pure modules (context-groups.js) take their words from here too.

// The twin of views/words.py STATE_WORDS.
export const STATE_WORDS = {
  on: "On", off: "Off", unk: "Unknown", review: "Needs review", gw: "Via gateway",
  missing: "Not installed", none: "—", via: "Via Claude Code", done: "Has its skills",
  unread: "Could not read",
};
// The one mark of a change that waits in the tray, on every row, card, block and group: "in preview"
// ("Off · in preview" where the state it waits for is said too, `waitsAs`).
export const WAITING = "in preview";
export const waitsAs = (state) => `${STATE_WORDS[state]} · ${WAITING}`;
// A client's words for the Kitden gateway: Connected, Not connected, or Not installed for a client
// that is not on this computer (`missing`), which has nothing to connect.
export const gatewayWords = (on, missing = false) => (missing ? STATE_WORDS.missing : on ? "Connected" : "Not connected");
// A name with its 's: "Codex's", but "superpowers'" for a name that ends in s (views/words.py
// possessive).
export const possessive = (name) => (String(name).endsWith("s") ? `${name}'` : `${name}'s`);
// The twin of views/words.py SKILL_STATE_WORDS: a skill's own state beyond On and Off.
export const SKILL_STATE_WORDS = { "name-only": "Name only", "user-invocable-only": "Only when you ask", "only-asked": "Only when you ask" };
// The Project menu's label over the folders with nothing of their own, and gone folders: the
// twin of views/words.py OTHER_FOLDERS.
export const OTHER_FOLDERS = "Other folders";
// The bar over a pick of several (Gateway tools, Context skills): how many, then what to do.
export const PICK_BAR = { selected: (n) => `${n} selected`, off: "Turn off", on: "Turn on", clear: "Clear" };
// On Context: the picked skills that cannot be turned off from the page.
export const leftOut = (n) => `${n} can't be picked: ${n === 1 ? "its Details say" : "their Details say"} why`;
export const CONTEXT_PICK_TIP = "One row in the preview for each skill, applied together. Escape lets them go.";
// The Library's Task menu: each task's id, as views/tasks.py sends it on a skill, and its label.
// The labels live here only.
export const TASKS = [["ui-design", "UI & design"], ["code-review", "Code review"], ["testing", "Testing"], ["docs", "Docs"], ["automation", "Automation"]];
