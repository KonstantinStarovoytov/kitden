// Context's groups: the skills of a Claude Code or Codex card by where they come from (the server's
// `card.groups`, named with the Library's words), and what each group takes of the skill list the
// page draws. The numbers come from the same result as the bar and the verdict: the last chat's
// fact, the estimate for the setup now, another window's estimate, or the estimate after Apply. A
// group that is off now says so whatever the page can estimate. Pure: context.js draws, and the
// Library's Details say what a plugin or a skill takes (takesLine).

import { waitsAs } from "./words.js";

export const fmt = (n) => n.toLocaleString("en-US");
const CLIENT_WORDS = { claude_code: "Claude Code", codex: "Codex", cursor: "Cursor" };
// What a skill on the second side did, or would do: [in the last chat, in an estimate].
const SHORT = { claude_code: ["showed only a name", "would show only a name"], codex: ["cut short", "would be cut short"] };
// The same for a Codex list of names only (`card.names_only`), which leaves a skill out whole.
const LEFT_OUT = ["left out", "would be left out"];
// More than this many groups start closed.
export const FOLD_ABOVE = 3;

// A skill's side: on the last chat's window, the server's; on an estimate (another window, the setup
// now, or after Apply), from that estimate, also when the last list did not hold it. Claude Code: a
// skill whose description is sent, or one that shows only a name (no room for it, or set to Name
// only). Codex: one with nothing cut off, or one that is cut or left out (on a list of names only:
// one that is listed, or left out). A skill on no side (in no
// list, or Kitden cannot tell) stays apart; one the tray turns on (`back`) has a side in the estimate
// after Apply, and none in the others, which know nothing of the tray. `state`: the tray's state for it.
export function sideOf(card, skill, result, estimate, back = false, planned = false, state = undefined) {
  if (back && estimate && !planned) return null;
  if (!estimate) return skill.side;
  // Codex may send a part of a description: such a skill has a piece sent and a piece over.
  if (card.client === "codex" && skill.key in (result.over || {})) return 1;
  if (skill.key in (result.sent || {})) return 0;
  if (skill.key in (result.over || {})) return 1;
  return (planned ? state || skill.state : skill.state) === "name-only" ? 1 : null;
}

// A skill's key (`skill.key`, from the server) is what makes it one thing on its card: one card
// can list two skills with one name (Claude Code's built-in dataviz and your own). The pick,
// Details, the tray's states (`states`), the page's marks and a result's numbers all go by it.

// An off skill that the tray sets to On or Name only. `states`: skill key -> the tray's state.
export function turnedOn(skill, states) {
  return skill.state === "off" && skill.key in states && states[skill.key] !== "off";
}

const sum = (part, keys) => keys.reduce((n, key) => n + ((part || {})[key] || 0), 0);
const many = (n, one, more) => `${n} ${n === 1 ? one : more}`;

// Each skill of a group as the page draws it: `look` is "sent", "lo" (only a name, or cut), "apart"
// (in no list), "off" (off now) or "going" (the tray turns it off). `view`: { result, base, fact,
// estimate, planned, states } (see groupsOf).
function membersOf(card, group, view) {
  const { result, estimate, planned, states } = view;
  const names = new Set(group.skills);
  // A skill the server put in a group is in that one only: two skills of one name (Claude Code's
  // built-in dataviz and a project's own) can be in two groups.
  return card.skills.filter((s) => (s.group ? s.group === group.key : names.has(s.name))).map((skill) => {
    const asked = states[skill.key];
    const back = turnedOn(skill, states);
    const going = asked === "off" && skill.state !== "off";
    const off = skill.state === "off" && !back;
    const side = going && planned ? null : sideOf(card, skill, result, estimate, back, planned, asked);
    const chosen = (planned ? asked || skill.state : skill.state) === "name-only";
    const look = off ? "off" : going ? "going" : side === 0 ? "sent" : side === 1 ? "lo" : "apart";
    return { skill, side, back, going, off, chosen, look };
  });
}

// What a group takes in the result drawn: its skills on the list (`n`), the characters (Codex:
// tokens) their entries with a description take there, as the bar's pieces (`size`), how many show
// only a name or are cut there, by the limit and not by choice (`short`), and how many are off now
// or go off after Apply (`off`). `base`: the same without the tray's changes, which orders the
// groups so a switch does not move its group. `was`: what an off group took in the last chat.
// `state`: "on", "off" (all off now), "going" (the tray turns all of it off) or "back" (the tray
// turns some of it on).
export function factsOf(card, group, view) {
  const members = membersOf(card, group, view);
  const listed = members.filter((m) => m.side !== null && !m.off && !m.going);
  const factListed = members.filter((m) => m.skill.side !== null && m.skill.side !== undefined);
  const off = members.filter((m) => m.off || m.going).length;
  // A Codex plugin that is off and in no list comes with no skills (`group.off`): it is off too.
  const allOff = members.length > 0 ? members.every((m) => m.off) : Boolean(group.off);
  const going = !allOff && members.some((m) => m.going) && members.every((m) => m.off || m.going);
  const state = allOff ? "off" : going ? "going" : members.some((m) => m.back) ? "back" : "on";
  return {
    group, members, state, off,
    n: listed.length,
    size: sum(view.result.sent, listed.map((m) => m.skill.key)),
    short: listed.filter((m) => m.side === 1 && !m.chosen).length,
    base: sum(view.base.sent, members.filter((m) => !m.off).map((m) => m.skill.key)),
    was: { n: factListed.length, size: sum(view.fact.sent, factListed.map((m) => m.skill.key)) },
  };
}

// The groups of a card, largest first by what they take without the tray's changes, built-in ones
// after the rest, those off now last (by what they took in the last chat); the server's order
// breaks ties.
export function groupsOf(card, view) {
  const all = (card.groups || []).map((group) => factsOf(card, group, view));
  // The groups you can turn off come first, the biggest first; the client's built-in skills,
  // which have no switch for all of them, after them; groups that are off last.
  const key = (f) => (f.state === "off" ? [2, -f.was.size] : f.group.kind === "built_in" ? [1, -f.base] : [0, -f.base]);
  return all.map((f, i) => [key(f), i, f]).sort(([a, i], [b, j]) => a[0] - b[0] || a[1] - b[1] || i - j).map(([, , f]) => f);
}

// The header's line after the name: "12 skills · 6,450 characters · 3 showed only a name · 1 off";
// "Off · was 9 skills, 3,435 characters in your last chat" ("in this chat" on a chat picked from
// the chat menu); "Off · in preview · frees about 2,291 characters"; "On · in preview · …". In an
// estimate, "would show only a name".
export function groupLine(card, facts, estimate) {
  const unit = card.unit || "characters";
  if (facts.state === "off") {
    if (!facts.members.length) return ["Off"];
    const { n, size } = facts.was;
    const chat = card.chat && card.chat.picked ? "this chat" : "your last chat";
    const was = n ? `was ${many(n, "skill", "skills")}, ${fmt(size)} ${unit} in ${chat}` : many(facts.members.length, "skill", "skills");
    return ["Off", was];
  }
  // A Codex plugin that is on and that the last list did not hold: no skills to count yet.
  if (!facts.members.length) return ["On"];
  if (facts.state === "going") return [waitsAs("off"), ...(facts.base ? [`frees about ${fmt(facts.base)} ${unit}`] : [])];
  const parts = facts.state === "back" ? [waitsAs("on")] : [];
  parts.push(many(facts.n, "skill", "skills"));
  if (facts.size) parts.push(`${fmt(facts.size)} ${unit}`);
  if (facts.short) parts.push(`${facts.short} ${(card.names_only ? LEFT_OUT : SHORT[card.client])[estimate ? 1 : 0]}`);
  if (facts.off) parts.push(`${facts.off} off`);
  return parts;
}

// The Library's line for a plugin or a skill on a card, in the words Context draws it with: a
// plugin's group line, a skill's look in its group. Read from the same result as the page (the
// estimate for the setup now, else the last chat); null when the card has no list to read (Cursor,
// a project with no chat), does not hold it, or holds nothing of it (a Codex plugin the last list
// did not hold). `match`: { plugin } (a plugin's id, "superpowers@market"), { plugin, skill } (a
// skill inside that plugin, by its own name) or { items } (a skill's item ids).
export function takesLine(card, match) {
  const fact = card.windows && card.windows[0] && card.windows[0].result;
  const base = card.now || fact;
  if (!base) return null;
  const view = { result: base, base, fact: fact || { sent: {} }, estimate: Boolean(card.now), planned: false, states: {} };
  const groups = card.groups || [];
  const client = CLIENT_WORDS[card.client] || card.client;
  if (match.plugin && !match.skill) {
    const group = groups.find((g) => g.lookup === match.plugin);
    const facts = group && factsOf(card, group, view);
    if (!facts || !facts.members.length) return null;
    return { group: group.key, client: card.client, say: `In ${client}'s skill list: ${groupLine(card, facts, view.estimate).join(" · ")}.` };
  }
  let skill = null;
  if (match.plugin) {
    const group = groups.find((g) => g.lookup === match.plugin);
    skill = group && card.skills.find((s) => s.group === group.key && s.shown === match.skill);
  } else {
    const ids = new Set(match.items || []);
    skill = card.skills.find((s) => s.item && ids.has(s.item));
  }
  const group = skill && groups.find((g) => g.key === skill.group);
  const member = group && factsOf(card, group, view).members.find((m) => m.skill === skill);
  const say = member && LOOK_WORDS[member.look] && LOOK_WORDS[member.look](client, card, skill);
  return say ? { group: group.key, client: card.client, say } : null;
}

// One skill's look on Context, in words: its description sent (the size its pill and Details give),
// only its name, cut short or left out, or off. A skill in no list says nothing.
const nameOnly = (client) => `Shows only its name in ${client}'s skill list.`;
const LOOK_WORDS = {
  sent: (client, card, skill) => (card.names_only ? nameOnly(client) : skill.size ? `Sends its description (${fmt(skill.size)} characters) in ${client}'s skill list.` : `Sends its description in ${client}'s skill list.`),
  lo: (client, card) => (card.names_only ? `Left out of ${client}'s skill list.` : card.client === "codex" ? `Cut short in ${client}'s skill list.` : nameOnly(client)),
  off: (client) => `Off now: not in ${client}'s next skill list.`,
};

// The verdict in parts: plain words ({ text }), and the counting words the server marks (`links`:
// { words, skills }) with the keys of the skills they count that a group on the page shows
// ({ text, keys }). A count of skills in no group stays plain words: there is nothing to show.
export function verdictParts(say, links = [], skills = []) {
  const grouped = new Set(skills.filter((s) => s.group).map((s) => s.key));
  const parts = [];
  let at = 0;
  for (const link of links || []) {
    const found = say.indexOf(link.words, at);
    const keys = link.skills.filter((key) => grouped.has(key));
    if (found < 0 || !keys.length) continue;
    if (found > at) parts.push({ text: say.slice(at, found) });
    parts.push({ text: link.words, keys });
    at = found + link.words.length;
  }
  if (at < say.length || !parts.length) parts.push({ text: say.slice(at) });
  return parts;
}
