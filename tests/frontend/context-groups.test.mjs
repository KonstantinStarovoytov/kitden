import assert from 'node:assert/strict';
import { test } from 'node:test';

// Context's groups as numbers and words (context-groups.js): what each group takes of the list the
// page draws, in which order, and what its header says; and the Library's line for a plugin.
const { FOLD_ABOVE, factsOf, groupLine, groupsOf, sideOf, takesLine, verdictParts } = await import('../../src/kitden/web/static/js/context-groups.js');

// A skill as the server gives it: `key` is its name, unless the card has two of that name.
const skill = (name, group, side, extra = {}) => ({ name, key: name, shown: name.split(':').at(-1), plugin: name.includes(':') ? name.split(':')[0] : null, group, side, size: 100, state: 'on', item: `i-${name}`, ...extra });
// The last chat: a and b sent, c only a name, p:x sent and p:y only a name; q:z (off now) was sent.
const FACT = { sent: { a: 300, b: 200, 'p:x': 600, 'q:z': 400 }, over: { c: 120, 'p:y': 90 }, used: 1500 };
const CARD = {
  client: 'claude_code', unit: 'characters', now: null,
  windows: [{ result: FACT }],
  skills: [skill('a', 'own', 0), skill('b', 'own', 0), skill('c', 'own', 1), skill('p:x', 'plugin:p@m', 0), skill('p:y', 'plugin:p@m', 1), skill('q:z', 'plugin:q@m', 0, { state: 'off' })],
  groups: [
    { key: 'own', kind: 'own', name: 'Your skills', skills: ['a', 'b', 'c'], lookup: null },
    { key: 'plugin:p@m', kind: 'plugin', name: 'p', from: 'm', skills: ['p:x', 'p:y'], lookup: 'p@m', switch: { item: 'pp', action: 'plugin.disable', label: 'Turn off p' } },
    { key: 'plugin:q@m', kind: 'plugin', name: 'q', from: 'm', skills: ['q:z'], lookup: 'q@m', switch: { item: 'qq', action: 'plugin.enable', label: 'Turn on q' } },
  ],
};
// `states`: a skill's key -> the tray's state for it.
const factView = (states = {}) => ({ result: FACT, base: FACT, fact: FACT, estimate: false, planned: false, states });
const keys = (all) => all.map((f) => f.group.key);

test('a group takes what its pieces take on the bar, and says how many showed only a name', () => {
  const [p, own, q] = groupsOf(CARD, factView());
  assert.deepEqual([own.n, own.size, own.short, own.state], [3, 500, 1, 'on']);
  assert.deepEqual(groupLine(CARD, own, false), ['3 skills', '500 characters', '1 showed only a name']);
  assert.deepEqual([p.n, p.size, p.short], [2, 600, 1]);
  // In an estimate it says "would".
  assert.deepEqual(groupLine(CARD, p, true), ['2 skills', '600 characters', '1 would show only a name']);
  // Off now, also on the last chat's list, which still held it: said as off, with what it took.
  assert.equal(q.state, 'off');
  assert.deepEqual(groupLine(CARD, q, false), ['Off', 'was 1 skill, 400 characters in your last chat']);
  // On a chat picked from the chat menu: "this chat".
  const picked = { ...CARD, chat: { id: 'c', picked: true, say: 'x', back: 'y' } };
  assert.deepEqual(groupLine(picked, q, false), ['Off', 'was 1 skill, 400 characters in this chat']);
});

test('the groups go largest first, those off now last; the size without the tray orders them', () => {
  assert.deepEqual(keys(groupsOf(CARD, factView())), ['plugin:p@m', 'own', 'plugin:q@m']);
  // The plugin's switch waits: the group keeps its place and says what Apply frees.
  const after = { sent: { a: 300, b: 200, c: 130 }, over: {}, used: 700 };
  const view = { result: after, base: FACT, fact: FACT, estimate: true, planned: true, states: { 'p:x': 'off', 'p:y': 'off' } };
  const all = groupsOf(CARD, view);
  assert.deepEqual(keys(all), ['plugin:p@m', 'own', 'plugin:q@m']);
  assert.equal(all[0].state, 'going');
  assert.deepEqual(groupLine(CARD, all[0], true), ['Off · in preview', 'frees about 600 characters']);
  // c gets its description after Apply: none of Your skills would show only a name.
  assert.deepEqual(groupLine(CARD, all[1], true), ['3 skills', '630 characters']);
});

test('a group the tray turns on again says so and counts in the estimate after Apply', () => {
  const after = { sent: { a: 300, b: 200, 'p:x': 500, 'q:z': 400 }, over: { c: 120, 'p:y': 90 }, used: 1900 };
  const view = { result: after, base: FACT, fact: FACT, estimate: true, planned: true, states: { 'q:z': 'on' } };
  const q = factsOf(CARD, CARD.groups[2], view);
  assert.equal(q.state, 'back');
  assert.deepEqual(groupLine(CARD, q, true), ['On · in preview', '1 skill', '400 characters']);
});

test('a skill turned off in a group of its own counts as off there, and Name only by choice is no misfit', () => {
  const card = { ...CARD, skills: CARD.skills.map((s) => (s.name === 'c' ? { ...s, state: 'name-only' } : s.name === 'b' ? { ...s, state: 'off' } : s)) };
  const now = { sent: { a: 300, 'p:x': 500 }, over: { 'p:y': 90 }, used: 900 };
  const own = factsOf(card, card.groups[0], { result: now, base: now, fact: FACT, estimate: true, planned: false, states: {} });
  assert.deepEqual(groupLine(card, own, true), ['2 skills', '300 characters', '1 off']);
});

test('Codex says cut short, in tokens', () => {
  const card = { ...CARD, client: 'codex', unit: 'tokens' };
  const p = factsOf(card, card.groups[1], factView());
  assert.deepEqual(groupLine(card, p, false), ['2 skills', '600 tokens', '1 cut short']);
});

test('a Codex list of names only says left out and by name, never cut or a description sent', () => {
  const card = { ...CARD, client: 'codex', unit: 'tokens', names_only: true };
  const p = factsOf(card, card.groups[1], factView());
  assert.deepEqual(groupLine(card, p, false), ['2 skills', '600 tokens', '1 left out']);
  assert.deepEqual(groupLine(card, p, true), ['2 skills', '600 tokens', '1 would be left out']);
  assert.equal(takesLine(card, { items: ['i-a'] }).say, "Shows only its name in Codex's skill list.");
  assert.equal(takesLine(card, { items: ['i-c'] }).say, "Left out of Codex's skill list.");
});

test('more than a few groups start closed', () => {
  assert.equal(FOLD_ABOVE, 3);
});

test("the Library's line says what Context says of a plugin or a skill, and which group it opens", () => {
  // A plugin: its group's line on Context.
  assert.deepEqual(takesLine(CARD, { plugin: 'p@m' }), { group: 'plugin:p@m', client: 'claude_code', say: "In Claude Code's skill list: 2 skills · 600 characters · 1 showed only a name." });
  assert.deepEqual(takesLine(CARD, { plugin: 'q@m' }), { group: 'plugin:q@m', client: 'claude_code', say: "In Claude Code's skill list: Off · was 1 skill, 400 characters in your last chat." });
  assert.equal(takesLine(CARD, { plugin: 'r@m' }), null);
  // A skill: its look in its group, with the size its pill and Details give.
  assert.equal(takesLine(CARD, { items: ['i-a'] }).say, "Sends its description (100 characters) in Claude Code's skill list.");
  assert.equal(takesLine(CARD, { items: ['i-c'] }).say, "Shows only its name in Claude Code's skill list.");
  assert.equal(takesLine(CARD, { items: ['i-q:z'] }).say, "Off now: not in Claude Code's next skill list.");
  // A skill inside a plugin, by its plugin and its own name.
  assert.deepEqual(takesLine(CARD, { plugin: 'p@m', skill: 'x' }), { group: 'plugin:p@m', client: 'claude_code', say: "Sends its description (100 characters) in Claude Code's skill list." });
  assert.equal(takesLine(CARD, { plugin: 'p@m', skill: 'y' }).say, "Shows only its name in Claude Code's skill list.");
  assert.equal(takesLine(CARD, { plugin: 'p@m', skill: 'zz' }), null);
  // The estimate for the setup now wins over the last chat.
  const now = { sent: { a: 310, 'p:x': 520 }, over: {} };
  assert.equal(takesLine({ ...CARD, now }, { plugin: 'p@m' }).say, "In Claude Code's skill list: 1 skill · 520 characters.");
  // Codex: cut short.
  assert.equal(takesLine({ ...CARD, client: 'codex', unit: 'tokens' }, { items: ['i-c'] }).say, "Cut short in Codex's skill list.");
});

test("the Library says nothing of a list Context cannot read: no chat, or Cursor", () => {
  const none = { ...CARD, windows: [], now: null };
  assert.equal(takesLine(none, { plugin: 'p@m' }), null);
  assert.equal(takesLine(none, { items: ['i-a'] }), null);
  assert.equal(takesLine({ ...none, client: 'cursor', groups: [] }, { items: ['i-a'] }), null);
});

test('a Codex plugin that is on and in no list says On, and the Library says nothing of it', () => {
  const card = { ...CARD, client: 'codex', unit: 'tokens', groups: [...CARD.groups, { key: 'plugin:r@m', kind: 'plugin', name: 'r', skills: [], lookup: 'r@m', off: false }] };
  const r = factsOf(card, card.groups.at(-1), factView());
  assert.deepEqual(groupLine(card, r, false), ['On']);
  assert.equal(takesLine(card, { plugin: 'r@m' }), null);
});

test('a Codex plugin that is off and in no list is an off group with no skills', () => {
  const card = { ...CARD, client: 'codex', unit: 'tokens', groups: [...CARD.groups, { key: 'plugin:r@m', kind: 'plugin', name: 'r', skills: [], lookup: 'r@m', off: true, switch: { item: 'rr', action: 'plugin.enable', label: 'Turn on r' } }] };
  const all = groupsOf(card, factView());
  const r = all.at(-1);
  assert.equal(r.group.key, 'plugin:r@m');
  assert.equal(r.state, 'off');
  assert.deepEqual(groupLine(card, r, false), ['Off']);
});

// Two skills with one name on one card, each in its own group: the server gives the second
// one a key of its own.
const TWINS = [skill('dataviz', 'built_in', 0, { item: null, built_in: true }), skill('dataviz', 'mine', 0, { key: 'dataviz#2' })];
const TWIN_CARD = {
  ...CARD, skills: TWINS,
  groups: [{ key: 'built_in', kind: 'built_in', name: 'Built in', skills: ['dataviz'], lookup: null }, { key: 'mine', kind: 'own', name: 'Project a', skills: ['dataviz'], lookup: null }],
};
const TWIN_FACT = { sent: { dataviz: 300, 'dataviz#2': 200 }, over: {}, used: 501 };
const twinFacts = (view) => TWIN_CARD.groups.map((group) => factsOf(TWIN_CARD, group, view));

test('of two skills with one name in two groups, the tray turns off only the one it names', () => {
  const view = (states) => ({ result: TWIN_FACT, base: TWIN_FACT, fact: TWIN_FACT, estimate: false, planned: false, states });
  const looks = (states) => twinFacts(view(states)).map((facts) => facts.members.map((m) => m.look));
  assert.deepEqual(looks({ 'dataviz#2': 'off' }), [['sent'], ['going']]);
  assert.deepEqual(looks({ dataviz: 'off' }), [['going'], ['sent']]);
});

test('each of two skills with one name takes its own size, by its key', () => {
  const view = { result: TWIN_FACT, base: TWIN_FACT, fact: TWIN_FACT, estimate: false, planned: false, states: {} };
  assert.deepEqual(twinFacts(view).map((facts) => [facts.n, facts.size]), [[1, 300], [1, 200]]);
});

test('the estimate after Apply leaves out only the one of two skills with one name that the tray turns off', () => {
  for (const [off, left, sizes] of [['dataviz#2', 'dataviz', [300, 0]], ['dataviz', 'dataviz#2', [0, 200]]]) {
    const after = { sent: { [left]: TWIN_FACT.sent[left] }, over: {}, used: TWIN_FACT.sent[left] };
    const view = { result: after, base: TWIN_FACT, fact: TWIN_FACT, estimate: true, planned: true, states: { [off]: 'off' } };
    const facts = twinFacts(view);
    // The one left keeps its description; it is not "in no list".
    assert.deepEqual(facts.map((f) => f.members[0].look).sort(), ['going', 'sent'], off);
    assert.deepEqual(facts.map((f) => f.size), sizes, off);
    assert.equal(facts.find((f) => f.members[0].skill.key === left).state, 'on', off);
  }
});

test("a skill's side on an estimate is read by its key", () => {
  const [builtIn, mine] = TWINS;
  const estimate = { sent: { dataviz: 300 }, over: { 'dataviz#2': 202 } };
  assert.deepEqual([sideOf(TWIN_CARD, builtIn, estimate, true), sideOf(TWIN_CARD, mine, estimate, true)], [0, 1]);
});

// The verdict in parts: counting words become a link to the skills they count that are in a group.
test('counting words become a link to the skills they count', () => {
  const say = 'In your last chat, 1 of 6 skills showed only a name. The agent may not have used it. 1 more showed only a name, as you chose.';
  const links = [{ words: '1 of 6 skills showed only a name', skills: ['c'] }, { words: '1 more showed only a name', skills: ['p:y'] }];
  assert.deepEqual(verdictParts(say, links, CARD.skills), [
    { text: 'In your last chat, ' },
    { text: '1 of 6 skills showed only a name', keys: ['c'] },
    { text: '. The agent may not have used it. ' },
    { text: '1 more showed only a name', keys: ['p:y'] },
    { text: ', as you chose.' },
  ]);
});

test('a count of skills in no group is plain words, and a link keeps only the skills in a group', () => {
  const say = 'In your last chat, 2 of 6 skills showed only a name.';
  const nowhere = [{ words: '2 of 6 skills showed only a name', skills: ['gone', 'lost'] }];
  assert.deepEqual(verdictParts(say, nowhere, CARD.skills), [{ text: say }]);
  const some = [{ words: '2 of 6 skills showed only a name', skills: ['gone', 'c'] }];
  assert.deepEqual(verdictParts(say, some, CARD.skills)[1], { text: '2 of 6 skills showed only a name', keys: ['c'] });
});

test('a verdict without links, or with words it does not hold, is one plain part', () => {
  assert.deepEqual(verdictParts('All sent.', undefined, CARD.skills), [{ text: 'All sent.' }]);
  assert.deepEqual(verdictParts('All sent.', [{ words: 'nope', skills: ['a'] }], CARD.skills), [{ text: 'All sent.' }]);
});
