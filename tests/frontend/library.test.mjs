import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// library.js needs only these from a browser to load. The stub element knows classes,
// attributes, children and listeners; the tests read what a cell draws.
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;
function element(tag) {
  const node = {
    tag, className: '', textContent: '', title: '', children: [], attributes: {}, dataset: {},
    classList: {
      contains: (name) => node.className.split(' ').includes(name),
      add: (name) => { if (!node.classList.contains(name)) node.className = `${node.className} ${name}`.trim(); },
      remove: (name) => { node.className = node.className.split(' ').filter((c) => c !== name).join(' '); },
    },
    append(...nodes) { node.children.push(...nodes); },
    setAttribute(name, value) { node.attributes[name] = value; },
    getAttribute: (name) => node.attributes[name] ?? null,
    listeners: {},
    addEventListener(type, fn) { (node.listeners[type] ||= []).push(fn); },
  };
  return node;
}
// `drawn` is what a test says is on the page: selector → node, for focus.
const drawn = {};
globalThis.document = { createElement: element, querySelector: (selector) => drawn[selector] || null, querySelectorAll: () => [] };
// This browser's store: a test swaps `store.broken` on to make every read and write throw.
const store = { broken: false, items: {} };
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: {
    getItem(key) { if (store.broken) throw new Error('blocked'); return key in store.items ? store.items[key] : null; },
    setItem(key, value) { if (store.broken) throw new Error('blocked'); store.items[key] = String(value); },
  },
});
// Each request waits until the test answers it, so a test decides which answer comes first.
const requests = [];
globalThis.fetch = (url) => new Promise((resolve) => {
  requests.push({ url, answer: (body) => resolve({ ok: true, status: 200, json: async () => body }) });
});
const { addChoiceButtons, addChoices, addName, scopeLine, cellHint, cellNode, emptyState, hiddenClients, hiddenLine, hideButton, loadLibrary, loadLibraryFor, noClients, noteFor, showSources, previewFor, setHidden, startAdd } = await import('../../src/kitden/web/static/js/library.js');
const { data, freshness, hashFor, loadShared, parseHash, state, visits } = await import('../../src/kitden/web/static/js/store.js');
const { addToTray, cancelTray, keyFor, onTray, takeOut, tray } = await import('../../src/kitden/web/static/js/tray.js');
const { syncTray } = await import('../../src/kitden/web/static/js/details.js');
const later = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const cell = (fields) => ({ state: 'none', where: null, items: [], word: null, add: null, reason: null, ...fields });
const add = (fields) => ({ action: 'plugin.install', label: '+ Add', plugin: null, skill: null, marketplace: null, item: null, warn: null, project_place: false, project_hint: null, ...fields });
const row = (cells, fields = {}) => ({ key: 'plugin:1', kind: 'plugin', name: 'figma', source: 'openai-curated', same_name: false, cells, ...fields });

test('a cell with an add shows "+" alone; its hover, focus tip and spoken name say the sentence', () => {
  const plugin = cellNode(row({ codex: cell({ add: add({ plugin: 'figma@openai-curated' }) }) }), 'codex');
  assert.equal(plugin.tag, 'button');
  assert.equal(plugin.textContent, '+');
  assert.equal(plugin.title, 'Add figma to Codex');
  assert.deepEqual(plugin.children, []);
  // A screen reader hears the button's words first, then what and where; twin rows name their source.
  assert.equal(plugin.attributes['aria-label'], 'Add figma to Codex');
  const twin = cellNode(row({ codex: cell({ add: add({ plugin: 'figma@openai-curated' }) }) }, { same_name: true }), 'codex');
  assert.equal(twin.attributes['aria-label'], 'Add figma (openai-curated) to Codex');

  const skills = cellNode(row({ claude_code: cell({ add: add({ action: 'plugin.skills', label: '+ Add skills', plugin: 'figma@openai-curated' }) }) }), 'claude_code');
  assert.equal(skills.textContent, '+');
  assert.equal(skills.title, 'Add skills from figma to Claude Code');
  assert.deepEqual(skills.children, []);
  assert.equal(skills.attributes['aria-label'], 'Add skills from figma to Claude Code');

  const plugin2 = cellNode(row({ cursor: cell({ add: add({ label: '+ Add the plugin', plugin: 'glean@cursor-public' }) }) }, { kind: 'skill', name: 'find-owner' }), 'cursor');
  assert.equal(plugin2.textContent, '+');
  assert.equal(plugin2.attributes['aria-label'], 'Add the plugin with find-owner to Cursor');
  // The Differences view keeps the words: there the cells are what you read.
  const was = state.show;
  state.show = 'diff';
  try {
    const worded = cellNode(row({ claude_code: cell({ add: add({ action: 'plugin.skills', label: '+ Add skills', plugin: 'figma@openai-curated' }) }) }), 'claude_code');
    assert.equal(worded.textContent, '+ Add skills');
  } finally {
    state.show = was;
  }
});

test('a cell with nothing to do shows nothing and says why', () => {
  const reason = "Cursor can't install this plugin, and it has no skills to copy.";
  const node = cellNode(row({ cursor: cell({ reason }) }), 'cursor');
  // A screen reader hears it; the hover says it too, and a small mark shows there is a reason.
  assert.deepEqual(node.children[0].className, 'sr-only');
  assert.equal(node.children[0].textContent, reason);
  assert.equal(node.children.length, 1);
  assert.match(node.className, /has-why/);
  assert.equal(node.title, reason);
  // A client that just does not have it keeps the plain words.
  const plain = cellNode(row({ cursor: cell({}) }), 'cursor');
  assert.equal(plain.title, '');
  assert.deepEqual(plain.children.map((c) => c.textContent), ['Not added']);
});

test('a state cell says the state, and why when the server says', () => {
  const via = cellNode(row({ cursor: cell({ state: 'via', word: 'Via Claude Code', reason: "Cursor loads Claude Code's plugins. Add it to Claude Code." }) }), 'cursor');
  assert.equal(via.className, 'socket s-via');
  assert.equal(via.children[1].textContent, 'Via Claude Code');
  assert.equal(via.title, "Cursor loads Claude Code's plugins. Add it to Claude Code.");
  const done = cellNode(row({ codex: cell({ state: 'done', word: 'Has its skills' }) }), 'codex');
  assert.equal(done.className, 'socket s-done');
  assert.equal(done.children[1].textContent, 'Has its skills');
  const on = cellNode(row({ codex: cell({ state: 'on', where: 'Only this project' }) }), 'codex');
  assert.deepEqual(on.children.map((c) => c.textContent), ['', 'On', 'Only this project']);
  assert.equal(on.children[2].className, 'tag');
});

test("a cell's route is in its hover text, not beside the state", () => {
  const node = cellNode(row({ cursor: cell({ state: 'on', route: "through Claude Code's folder" }) }), 'cursor');
  assert.deepEqual(node.children.map((c) => c.textContent), ['', 'On']);
  assert.equal(node.title, "Through Claude Code's folder");
  assert.equal(cellHint({ where: 'This project', route: "through Codex's folder", reason: 'Could not read Codex.' }), "This project. Through Codex's folder. Could not read Codex.");
  assert.equal(cellHint({ route: 'from a plugin', reason: 'From the last good read at 14:02' }), 'From a plugin. From the last good read at 14:02');
  assert.equal(cellHint({ reason: 'Could not read Codex.' }), 'Could not read Codex.');
  assert.equal(cellHint({}), '');
});

test('one word for a cell that has it, for every kind', () => {
  const word = (kind) => cellNode({ key: 'k', kind, name: 'x', cells: { codex: cell({ state: 'on' }) } }, 'codex').children[1].textContent;
  assert.equal(word('skill'), 'On');
  assert.equal(word('mcp_server'), 'On');
});

test('a cell add asks for a review of that one client', () => {
  assert.deepEqual(previewFor(add({ plugin: 'figma@openai-curated' }), 'codex'),
    { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'figma@openai-curated' } });
  assert.deepEqual(previewFor(add({ action: 'plugin.skills', label: '+ Add skills', plugin: 'documents@openai-curated' }), 'claude_code'),
    { action: 'plugin.skills', targets: [{ client: 'claude_code' }], params: { plugin: 'documents@openai-curated' } });
  assert.deepEqual(previewFor(add({ action: 'skill.install', skill: 'tidy@toolbox@x' }), 'cursor'),
    { action: 'skill.install', targets: [{ client: 'cursor' }], params: { skill: 'tidy@toolbox@x' } });
  assert.deepEqual(previewFor(add({ action: 'mcp.add', item: 'item-1' }), 'codex'),
    { action: 'mcp.add', targets: [{ client: 'codex' }], params: { item: 'item-1' } });
});

test('a server add names the server and the client', () => {
  assert.equal(addName({ kind: 'mcp_server', name: 'github' }, 'codex', add({ action: 'mcp.add', item: 'item-1' }), null), 'Add github to Codex');
});

test('the review note warns about a twin and says a project add is for every project', () => {
  const warn = 'Codex already has figma from claude-plugins-official. It will load both.';
  assert.equal(noteFor(add({}), ''), null);
  assert.equal(noteFor(add({ warn }), ''), warn);
  assert.equal(noteFor(add({}), 'p1'), 'Adds for all projects.');
  assert.equal(noteFor(add({ warn }), 'p1'), `${warn} Adds for all projects.`);
});

test('old map and discover addresses open the Library', () => {
  const library = (fields) => ({ view: 'library', kind: 'plugin', show: 'mine', category: '', attention: false, mode: '', project: '', q: '', selected: null, chat: '', compare: '', task: '', ...fields });
  assert.deepEqual(parseHash('#map'), library({}));
  // The Load map's "Needs attention" filter carries over.
  assert.deepEqual(parseHash('#map?kind=plugin&only=problems&project=p1&q=git'), library({ kind: 'plugin', attention: true, project: 'p1', q: 'git' }));
  assert.equal(parseHash('#map?only=diff').attention, false);
  // Discover's New gives way to the add panel: it opens on what is installed.
  assert.deepEqual(parseHash('#discover'), library({}));
  assert.deepEqual(parseHash('#discover?kind=skill&q=pdf'), library({ q: 'pdf' }));
  assert.deepEqual(parseHash('#discover?kind=hook'), library({}));
  // The Library's own address keeps every choice, and writes back the same.
  const hash = '#library?kind=plugin&show=diff&attention=1&view=list&project=p1&q=pdf';
  const parsed = parseHash(hash);
  assert.deepEqual(parsed, library({ show: 'diff', attention: true, mode: 'list', project: 'p1', q: 'pdf' }));
  assert.equal(hashFor(parsed), hash);
  assert.equal(hashFor(library({})), '#library');
  assert.equal(hashFor(library({ mode: 'list' })), '#library?kind=plugin&view=list');
  assert.equal(parseHash('#library?show=nope').show, 'mine');
  assert.equal(parseHash('#nowhere').view, 'overview');
});

test('no clients: the Library says what Kitden looks for, the folders and the demo behind Details', () => {
  const words = (box) => box.children.map((c) => c.textContent);
  assert.deepEqual(words(noClients()), ['Kitden found no AI coding clients.', 'It looks for Claude Code, Codex and Cursor.', 'Details', 'Choose clients…', 'Open Overview']);
  // On the Overview itself, no link to it.
  assert.deepEqual(words(noClients({ overview: false })), ['Kitden found no AI coding clients.', 'It looks for Claude Code, Codex and Cursor.', 'Details', 'Choose clients…']);
  assert.equal(noClients().className, 'empty');
});

test('a source line shows with the top bar line, and fades in place when it goes', () => {
  const LINE = "Codex plugins are still being read, so Codex's column may change.";
  const progress = (done) => ({ ready: true, steps: [{ name: 'Codex plugins', done, later: true }] });
  const saved = { view: state.view, kind: state.kind };
  const box = element('div');
  let drawnBox = null;
  box.replaceWith = (node) => { drawnBox = node; };
  drawn['#main .source-lines'] = box;
  try {
    Object.assign(state, { view: 'library', kind: 'plugin' });
    // app.js hands the progress over once the top bar shows its line: the line comes then.
    assert.equal(showSources(progress(false)), true);
    assert.deepEqual(drawnBox.children.map((c) => [c.className, c.textContent]), [['note', LINE]]);
    // The same lines: nothing is drawn again.
    drawnBox = null;
    assert.equal(showSources(progress(false)), false);
    assert.equal(drawnBox, null);
    // The source ends: the line fades and keeps its place until the page draws again.
    assert.equal(showSources(progress(true)), true);
    assert.equal(drawnBox, null);
    assert.ok(box.classList.contains('gone'));
  } finally {
    showSources(null);
    Object.assign(state, saved);
    delete drawn['#main .source-lines'];
  }
});

test('an empty Library names what it shows, and an empty search or filter says how to go back', () => {
  const words = (asked) => emptyState({ kind: 'plugin', show: 'mine', q: '', attention: false, ...asked }).children.map((c) => c.textContent);
  assert.deepEqual(words({}), ['No plugins or skills in any client', 'Plugins and skills you add in Claude Code, Codex or Cursor will show up here.']);
  assert.deepEqual(words({ q: 'figma' }), ['Nothing matches “figma”', 'Clear search']);
  assert.deepEqual(words({ attention: true }), ['Nothing to show with this filter', 'Show all']);
  assert.deepEqual(words({ show: 'diff' }), ['No differences between your clients', 'Show installed']);
});

test('an older answer never replaces a newer one for the same list', async () => {
  Object.assign(state, { view: 'library', kind: 'plugin', show: 'mine', category: '', attention: false, project: '', q: '' });
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const older = loadLibrary();
  await later(2);
  // A rescan: the first request is now old, so the page asks again.
  freshness.reloadStartedAt = performance.now();
  const newer = loadLibrary();
  assert.equal(requests.length, 2);
  requests[1].answer({ rows: ['new'] });
  await newer;
  requests[0].answer({ rows: ['old'] });
  await older;
  // The newer answer is still the one kept: nothing more to ask (a request starts at once).
  loadLibrary();
  assert.equal(requests.length, 2);
});

test('a list read before the Library shows is kept for it', async () => {
  Object.assign(state, { view: 'overview', kind: 'mcp_server', show: 'new', category: 'Design', attention: true, project: '', q: 'x' });
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const read = loadLibraryFor({ kind: 'skill', show: 'mine', category: '', attention: false, q: '' });
  assert.equal(requests.length, 1);
  assert.match(requests[0].url, /^\/api\/library-list\?kind=plugin&show=mine$/);
  requests[0].answer({ rows: [] });
  await read;
  // Reading it again, or showing the Library, asks nothing new (a request starts at once).
  loadLibraryFor({ kind: 'skill', show: 'mine', category: '', attention: false, q: '' });
  Object.assign(state, { view: 'library', kind: 'skill', show: 'mine', category: '', attention: false, q: '' });
  loadLibrary();
  assert.equal(requests.length, 1);
});

// The shared read (clients, projects, changes) answers with `projects`; a refresh starts the
// Library's read before that answer.
async function libraryReadsAfterShared(projects) {
  Object.assign(state, { view: 'library', kind: 'skill', show: 'mine', category: '', attention: false, project: 'gone', q: '' });
  data.projects = [{ id: 'gone', path: '/w/gone' }];
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const shared = loadShared();
  const rows = loadLibrary();
  assert.equal(requests.length, 3);
  for (const request of requests.slice()) request.answer(request.url === '/api/projects' ? projects : []);
  await shared;
  await later(2);
  const asked = requests.filter((r) => r.url.startsWith('/api/library')).map((r) => r.url);
  for (const request of requests.slice(3)) request.answer({ rows: [], columns: [], counts: {}, notes: [] });
  await rows;
  Object.assign(state, { view: 'overview', project: '' });
  Object.assign(data, { projects: null, clients: null, changes: null });
  return asked;
}

test('the Library reads nothing for a project that left the list', async () => {
  assert.deepEqual(await libraryReadsAfterShared([{ id: 'a', path: '/w/a' }]), []);
  assert.deepEqual(await libraryReadsAfterShared([{ id: 'gone', path: '/w/gone' }]), ['/api/library-list?project=gone&kind=plugin&show=mine']);
});

const COLUMNS = [
  { id: 'claude_code', name: 'Claude Code', hidden: false },
  { id: 'codex', name: 'Codex', hidden: false },
  { id: 'cursor', name: 'Cursor', hidden: false },
];
const hiding = (...ids) => COLUMNS.map((c) => ({ ...c, hidden: ids.includes(c.id) }));

test('hidden clients survive a broken store', () => {
  store.items = {};
  setHidden(['codex', 'cursor']);
  assert.deepEqual(hiddenClients(), ['codex', 'cursor']);
  // Anything that is not a list of ids reads as nothing hidden.
  for (const junk of ['not json', '{"a":1}', 'null', '[1,{"x":2}]']) {
    store.items['kitden-hidden-clients'] = junk;
    assert.deepEqual(hiddenClients(), [], junk);
  }
  // A store that throws on every read: nothing hidden, and no error.
  store.broken = true;
  assert.deepEqual(hiddenClients(), []);
  // One that cannot be written: the choice still holds while this page is open.
  setHidden(['cursor']);
  assert.deepEqual(hiddenClients(), ['cursor']);
  store.broken = false;
  assert.deepEqual(hiddenClients(), ['cursor']);
  // Once the store takes a choice again, the store counts.
  setHidden([]);
  assert.equal(store.items['kitden-hidden-clients'], '[]');
  store.items['kitden-hidden-clients'] = '["codex"]';
  assert.deepEqual(hiddenClients(), ['codex']);
  store.items = {};
});

test('a hide works while the store cannot be written', async () => {
  Object.assign(state, { view: 'library', kind: 'plugin', show: 'mine', category: '', attention: false, project: '', q: '' });
  store.items = {};
  store.broken = true;
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  hideButton(COLUMNS[1], COLUMNS).listeners.click[0]({});
  await later(2);
  assert.match(requests[0].url, /hidden=codex$/);
  requests[0].answer({ rows: [] });
  await later(2);
  store.broken = false;
  setHidden([]);
  assert.deepEqual(hiddenClients(), []);
});

test('the last column has no hide button', () => {
  const button = hideButton(COLUMNS[1], COLUMNS);
  assert.equal(button.tag, 'button');
  assert.equal(button.textContent, '−');
  assert.equal(button.attributes['aria-label'], 'Hide Codex');
  assert.equal(button.dataset.focus, 'hide:codex');
  assert.equal(hideButton(COLUMNS[1], COLUMNS.slice(0, 2)).attributes['aria-label'], 'Hide Codex');
  assert.equal(hideButton(COLUMNS[1], [COLUMNS[1]]), null);
});

test('the hidden line names every hidden client', () => {
  assert.equal(hiddenLine(hiding()), null);
  const one = hiddenLine(hiding('cursor'));
  const [words, show] = one.children;
  assert.equal(one.className, 'more');
  assert.equal(words.textContent, 'Hidden: Cursor · ');
  assert.equal(show.textContent, 'Show');
  assert.equal(show.dataset.focus, 'hidden:show');
  assert.equal(hiddenLine(hiding('codex', 'cursor')).children[0].textContent, 'Hidden: Codex, Cursor · ');
});

test('the hidden choice is part of the question, so a change asks again', async () => {
  Object.assign(state, { view: 'library', kind: 'skill', show: 'mine', category: '', attention: false, project: '', q: '' });
  store.items = {};
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const all = loadLibrary();
  assert.equal(requests.length, 1);
  assert.doesNotMatch(requests[0].url, /hidden/);
  requests[0].answer({ rows: [] });
  await all;
  // The order they were hidden in does not matter: the server gets one sorted list.
  setHidden(['cursor', 'codex']);
  const fewer = loadLibrary();
  assert.equal(requests.length, 2);
  assert.match(requests[1].url, /^\/api\/library-list\?kind=plugin&show=mine&hidden=codex%2Ccursor$/);
  requests[1].answer({ rows: [] });
  await fewer;
  setHidden(['codex', 'cursor']);
  loadLibrary();
  assert.equal(requests.length, 2);
});

test('a hide button saves the choice, asks again, then focuses the next column or Show', async () => {
  Object.assign(state, { view: 'library', kind: 'plugin', show: 'mine', category: '', attention: false, project: '', q: '' });
  store.items = {};
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const focused = [];
  const focusable = (key) => { drawn[`#main [data-focus="${key}"]`] = { focus: () => focused.push(key) }; };
  focusable('hide:cursor');
  focusable('hidden:show');

  // Hiding Codex: the next column is Cursor.
  hideButton(COLUMNS[1], COLUMNS).listeners.click[0]({});
  await later(2);
  assert.deepEqual(hiddenClients(), ['codex']);
  assert.equal(requests.length, 1);
  assert.match(requests[0].url, /hidden=codex$/);
  requests[0].answer({ rows: [] });
  await later(2);
  assert.deepEqual(focused, ['hide:cursor']);

  // Hiding the last of the shown columns has no next one: focus goes to Show.
  hideButton(COLUMNS[2], [COLUMNS[0], COLUMNS[2]]).listeners.click[0]({});
  await later(2);
  assert.deepEqual(hiddenClients(), ['codex', 'cursor']);
  requests[1].answer({ rows: [] });
  await later(2);
  assert.deepEqual(focused, ['hide:cursor', 'hidden:show']);

  // Show brings every column back, and focus goes to the first one that came back.
  focusable('hide:codex');
  hiddenLine(hiding('codex', 'cursor')).children[1].listeners.click[0]({});
  await later(2);
  assert.deepEqual(hiddenClients(), []);
  assert.doesNotMatch(requests[2].url, /hidden/);
  requests[2].answer({ rows: [] });
  await later(2);
  assert.deepEqual(focused, ['hide:cursor', 'hidden:show', 'hide:codex']);
});

// Smooth changes: rows that stay slide from where they were, new rows rise in.
const { linkPress, raceSlow, readyLibrary, rowMoves } = await import('../../src/kitden/web/static/js/library.js');

test('rows that stay move from their old place; new rows are the ones that rise in', () => {
  const before = new Map([['a', 100], ['b', 140], ['c', 180]]);
  const after = new Map([['b', 100], ['d', 140], ['c', 180.4]]);
  assert.deepEqual(rowMoves(before, after), { moved: [['b', 40]], entered: ['d'] });
  assert.deepEqual(rowMoves(new Map(), after), { moved: [], entered: ['b', 'd', 'c'] });
});

test('a quick answer is waited for; a slow one is not', async () => {
  assert.equal(await raceSlow(new Promise((done) => setTimeout(done, 5)), 100), true);
  assert.equal(await raceSlow(new Promise((done) => setTimeout(done, 200)), 20), false);
  assert.equal(await raceSlow(Promise.reject(new Error('no')), 100), true); // an error is an answer too
});

test('a link that waits is dropped when the person moves on', async () => {
  Object.assign(state, { view: 'overview', kind: 'plugin', show: 'mine', category: '', attention: false, project: '', q: '', selected: null });
  // Every read is held: nothing answers before the link's 300 ms.
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const choice = { kind: 'skill', show: 'mine', category: '', attention: false, q: '' };
  const began = performance.now();
  assert.equal(await readyLibrary(choice), true); // a slow read alone opens the page
  assert.ok(performance.now() - began >= 290);
  assert.ok(requests.some((r) => r.url.startsWith('/api/library-list')));
  assert.ok(requests.some((r) => r.url.startsWith('/api/library-map')));
  // Another page, also when they are back before the read ends.
  const away = readyLibrary(choice);
  visits.n += 1;
  assert.equal(await away, false);
  // Another project on the same page.
  const switched = readyLibrary(choice);
  state.project = 'b';
  assert.equal(await switched, false);
  state.project = '';
  // Another such link: only the newer one opens.
  assert.deepEqual(await Promise.all([readyLibrary(choice), readyLibrary(choice)]), [false, true]);
  // A press that waits for something else first counts from the press.
  const still = linkPress();
  visits.n += 1;
  assert.equal(await readyLibrary(choice, still), false);
  const older = linkPress();
  assert.deepEqual(await Promise.all([readyLibrary(choice), readyLibrary(choice, older)]), [true, false]);
});

test('an Add names its scope when a project is picked', () => {
  const row = { name: 'brandkit', kind: 'skill' };
  assert.ok(addName(row, 'codex', { label: '+ Add' }, 'p1').endsWith(' for all projects'));
  assert.ok(!addName(row, 'codex', { label: '+ Add' }, null).endsWith(' for all projects'));
});
test('in a project an add with a project place asks where it goes', () => {
  assert.deepEqual(addChoices(add({ project_place: true }), 'website').map((c) => [c.label, c.scope, c.look]), [
    ['Add to this project…', 'project', 'btn primary'], ['Add for all projects…', 'all', 'btn'],
  ]);
  state.project = 'p1';
  assert.deepEqual(previewFor(add({ action: 'skill.install', skill: 'tidy@toolbox@x', project_place: true }), 'codex', 'project'),
    { action: 'skill.install', targets: [{ client: 'codex' }], params: { skill: 'tidy@toolbox@x', project: 'p1' } });
  assert.deepEqual(previewFor(add({ action: 'skill.install', skill: 'tidy@toolbox@x', project_place: true }), 'codex', 'all').params, { skill: 'tidy@toolbox@x' });
  state.project = '';
});
test('the add choice says In preview while its row waits and goes back after', async () => {
  // Details that hold the two buttons, and a stand-in server that answers a batch preview.
  const controls = [];
  const page = globalThis.document;
  const node = (tag) => {
    const made = element(tag);
    made.removeAttribute = (name) => { delete made.attributes[name]; };
    return made;
  };
  const drawer = { querySelectorAll: (selector) => (selector === '[data-tray]' ? controls.filter((c) => c.dataset.tray) : []) };
  globalThis.document = { createElement: node, querySelector: (selector) => (selector === '#drawer' ? drawer : null), querySelectorAll: () => [] };
  const asked = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    const { requests } = JSON.parse(options.body);
    return { ok: true, status: 200, json: async () => ({
      id: 'c1', action: 'batch', state: 'previewed', error: null, undo_note: null, steps: requests.map(() => ({ client: 'codex', name: 'x' })),
      rows: requests.map((r, at) => ({ id: r.id, kind: r.kind, title: r.title, detail: '', project: null, steps: [at], after: [] })),
    }) };
  };
  const stop = onTray(syncTray);
  try {
    state.project = 'p1';
    data.projects = [{ id: 'p1', path: '/w/atlas' }];
    const tidy = add({ action: 'skill.install', skill: 'tidy@toolbox', project_place: true });
    const [here, everywhere] = addChoiceButtons(tidy, 'codex');
    controls.push(here, everywhere);
    const words = (b) => b.children.map((n) => n.textContent).join('');
    assert.deepEqual([words(here), words(everywhere), here.className], ['Add to this project…', 'Add for all projects…', 'btn primary']);
    here.listeners.click[0]({});
    await later(5);
    const body = previewFor(tidy, 'codex', 'project');
    assert.deepEqual(tray.rows.map((r) => [r.key, r.note]), [[keyFor(body), 'Adds to atlas only.']]);
    // Only the choice whose row waits says so, and it takes no press.
    assert.deepEqual([words(here), here.attributes['aria-disabled'], words(everywhere)], ['In preview', 'true', 'Add for all projects…']);
    await takeOut(keyFor(body));
    assert.deepEqual([words(here), here.attributes['aria-disabled']], ['Add to this project…', undefined]);
  } finally {
    await cancelTray();
    stop();
    globalThis.document = page;
    globalThis.fetch = asked;
    state.project = '';
    data.projects = null;
  }
});
test('the review note says the project, or where a client has no project place', () => {
  data.projects = [{ id: 'p1', path: '/Users/me/work/website' }];
  assert.equal(noteFor(add({ project_place: true }), 'p1', 'project'), 'Adds to website only.');
  assert.equal(noteFor(add({ project_place: true }), 'p1', 'all'), 'Adds for all projects.');
  // A twin it would load as well is still said for a project add.
  const warn = 'Claude Code already has tidy from toolbox. It will load both.';
  assert.equal(noteFor(add({ project_place: true, warn }), 'p1', 'project'), `${warn} Adds to website only.`);
  assert.equal(noteFor(add({ project_hint: 'Codex plugins are for all projects.' }), 'p1'), 'Codex plugins are for all projects.');
  // Without a project the hint is not said: every add is for all projects then.
  assert.equal(noteFor(add({ project_hint: 'Codex plugins are for all projects.' }), ''), null);
  data.projects = null;
});
test('the scope line and the button name follow the project place', () => {
  const row = { name: 'tidy', kind: 'skill', same_name: false };
  assert.ok(addName(row, 'codex', add({ project_place: true }), 'p1').endsWith('…'));
  assert.ok(addName(row, 'codex', add({}), 'p1').endsWith(' for all projects'));
  assert.equal(addName(row, 'codex', add({ project_place: true }), null), 'Add tidy to Codex');
  assert.equal(scopeLine('p1', [{ cells: { codex: cell({ add: add({ project_place: true }) }) } }]), 'An Add asks: this project, or all projects. Adds without that choice go to all projects.');
  assert.equal(scopeLine('p1', [{ cells: { codex: cell({ add: add({}) }) } }]), 'Adding puts an item in all projects.');
});
test("a project's own skill adds into the project, with no choice", () => {
  state.project = 'p1';
  data.projects = [{ id: 'p1', path: '/w/atlas' }];
  const own = add({ action: 'skill.install', skill: 'project/api-style', project_only: true });
  const style = { kind: 'skill', name: 'api-style' };
  assert.deepEqual(previewFor(own, 'claude_code', 'project').params, { skill: 'project/api-style', project: 'p1' });
  assert.equal(addName(style, 'claude_code', own, 'p1'), 'Add api-style to Claude Code in atlas');
  assert.ok(scopeLine('p1', [{ cells: { claude_code: cell({ add: own }), codex: cell({ add: add({}) }) } }]).endsWith(" This project's own skills add into this project."));
  assert.ok(!scopeLine('p1', [{ cells: { claude_code: cell({ add: add({}) }) } }]).includes("own skills"));
  // When every add goes into the project, the line does not say all projects.
  assert.equal(scopeLine('p1', [{ cells: { claude_code: cell({ add: own }), codex: cell() } }]), "This project's own skills add into this project.");
  state.project = '';
  data.projects = null;
});
test("a project's own skill adds its change at once, into the project", async () => {
  const asked = globalThis.fetch;
  const sent = [];
  globalThis.fetch = (url, options) => { sent.push([url, JSON.parse(options.body)]); return new Promise(() => {}); };
  try {
    state.project = 'p1';
    data.projects = [{ id: 'p1', path: '/w/atlas' }];
    const own = add({ action: 'skill.install', skill: 'project/api-style', project_only: true });
    assert.equal(startAdd(own, 'claude_code', { kind: 'skill', name: 'api-style' }) instanceof Promise, true);
    assert.deepEqual(sent.map(([url, body]) => [url, body.requests.map((r) => [r.kind, r.targets, r.params, r.picked])]), [['/api/batch/preview', [
      ['skill.install', [{ client: 'claude_code' }], { skill: 'project/api-style', project: 'p1' }, 'p1'],
    ]]]);
  } finally {
    // The add is still asked (the stand-in never answers): the tray lets it go.
    await cancelTray();
    assert.equal(tray.rows.length, 0);
    globalThis.fetch = asked;
    state.project = '';
    data.projects = null;
  }
});
test('the scope line needs a project and a "+" in sight', () => {
  const plus = [{ cells: { codex: cell({ add: add({}) }) } }];
  assert.equal(scopeLine('p1', plus), 'Adding puts an item in all projects.');
  assert.equal(scopeLine('p1', []), null);
  assert.equal(scopeLine(null, plus), null);
  // No "+" in the List: nothing to say where it goes.
  assert.equal(scopeLine('p1', [{}]), null);
  assert.equal(scopeLine('p1', [{ cells: { codex: cell() } }]), null);
  // A "+" only in a hidden column is not in sight.
  assert.equal(scopeLine('p1', plus, ['claude_code']), null);
  assert.equal(scopeLine('p1', plus, ['codex']), 'Adding puts an item in all projects.');
});

test('a cell kept from the last good read is marked and says when', () => {
  const words = 'From the last good read at 14:02';
  const node = cellNode({ key: 'k', name: 'github', cells: { codex: cell({ state: 'on', stale_at: '2026-10-22T14:02:00+00:00', reason: words }) } }, 'codex');
  assert.ok(node.classList.contains('stale'));
  assert.equal(node.title, words);
});

test('no hide is offered when hiding would leave no client Kitden could read', () => {
  // The server shows every column again when no readable one would stay, so a "−" would do nothing.
  const unread = { id: 'codex', name: 'Codex', hidden: false, note: 'Could not read' };
  const shown = [COLUMNS[0], unread];
  assert.equal(hideButton(COLUMNS[0], shown), null);
  assert.equal(hideButton(unread, shown).attributes['aria-label'], 'Hide Codex');
});

test('a kept cell asks its socket for the dashed dot, so a morph keeps it', () => {
  const node = cellNode(row({ codex: cell({ state: 'on', stale_at: '2026-10-22T14:02:00+00:00', reason: 'x' }) }), 'codex');
  assert.equal(node.className, 'socket s-on stale');
});

test('an Unknown cell in preview keeps its reason', async () => {
  const REMOTE = 'On/off is stored in your ChatGPT account. Change it in Codex: Plugins.';
  const unknown = row({ codex: cell({ state: 'unk', items: ['i1'], reason: REMOTE }) });
  const node = cellNode(unknown, 'codex');
  assert.equal(node.title, REMOTE);
  assert.deepEqual(node.children.map((c) => c.textContent), ['', 'Unknown']);
  // A stand-in server previews a change to its item; the cell drawn then says "in preview" too.
  const page = globalThis.document;
  globalThis.document = { createElement: element, querySelector: () => null, querySelectorAll: () => [] };
  const asked = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    const { requests } = JSON.parse(options.body);
    return { ok: true, status: 200, json: async () => ({
      id: 'c1', action: 'batch', state: 'previewed', error: null, undo_note: null, steps: requests.map(() => ({ client: 'codex', name: 'x' })),
      rows: requests.map((r, at) => ({ id: r.id, kind: r.kind, title: r.title, detail: '', project: null, steps: [at], after: [] })),
    }) };
  };
  try {
    await addToTray({ action: 'plugin.disable', targets: [{ client: 'codex', item: 'i1' }], params: {} });
    const waiting = cellNode(unknown, 'codex');
    assert.ok(waiting.classList.contains('pv'));
    assert.equal(waiting.children.at(-1).textContent, 'in preview');
    assert.equal(waiting.title, REMOTE);
  } finally {
    await cancelTray();
    globalThis.document = page;
    globalThis.fetch = asked;
  }
});

// The Kit draft's own rules (kit-draft.js), without a page: which rows go in, with which id, and
// the bulk action's words.
const { kitAction, kitCopy, kitRows, roomWords, KIT_WORDS } = await import('../../src/kitden/web/static/js/kit-draft.js');
const kitCell = (state) => ({ state, items: [] });
const kitEntry = (id, name, cells, fields = {}) => ({ id, kind: 'skill', name, same_name: false, cells, ...fields });
const kitMapped = (id, kit) => ({ id, kind: 'skill', kit });

test('each skill row goes in by the exact id the map names for the client, once, folded groups too', () => {
  const answer = { groups: [
    { key: 'skills', items: [
      kitEntry('r1', 'frontend-design', { codex: kitCell('on'), cursor: kitCell('on') }),
      { id: 'p1', kind: 'plugin', name: 'tools', cells: { codex: kitCell('on') } },
      kitEntry('r2', 'twin', { codex: kitCell('on') }, { same_name: true }),
    ] },
    // The same row in a second group counts once; a folded group's rows are in the answer too.
    { key: 'project', items: [kitEntry('r1', 'frontend-design', { codex: kitCell('on') }), kitEntry('r3', 'only-cursor', { codex: kitCell('none'), cursor: kitCell('on') })] },
  ] };
  const map = { groups: [{ items: [
    kitMapped('r1', { codex: { id: 'codex-copy' }, cursor: { id: 'cursor-copy' } }),
    kitMapped('r2', { codex: { id: 'twin-copy' } }),
    kitMapped('r3', { cursor: { id: 'c3' } }),
  ] }] };
  const rows = kitRows(answer, map, 'codex');
  assert.deepEqual(rows.map((row) => [row.entry.id, row.id || null, row.why || null]), [
    ['r1', 'codex-copy', null],
    ['r2', null, 'Another source has a skill with this name'],
    ['r3', null, 'Not in Codex'],
  ]);
  // A same-name skill's copy is known: Details may add it on its own.
  assert.equal(rows[1].alone, 'twin-copy');
  // Each client's own id: never another client's.
  assert.equal(kitRows(answer, map, 'cursor')[0].id, 'cursor-copy');
});

test('a row the map cannot name, or the List does not show on, gives why', () => {
  const entry = kitEntry('r1', 'x', { codex: kitCell('on') });
  assert.deepEqual(kitCopy(entry, undefined, 'codex'), { why: 'Kitden cannot tell which copy loads here' });
  assert.deepEqual(kitCopy(entry, kitMapped('r1', { codex: { why: 'Built into Codex' } }), 'codex'), { why: 'Built into Codex' });
  const review = kitEntry('r1', 'x', { codex: kitCell('review') });
  assert.deepEqual(kitCopy(review, kitMapped('r1', { codex: { id: 'a' } }), 'codex'), { why: 'Another skill with this name loads here' });
  const unknown = kitEntry('r1', 'x', { codex: kitCell('unk') });
  assert.deepEqual(kitCopy(unknown, kitMapped('r1', { codex: { id: 'a' } }), 'codex'), { why: 'Kitden cannot tell which copy loads here' });
});

test('the bulk action says how many it adds, all added or none to add, and never adds part of a set', () => {
  const rows = ['a', 'b', 'c', 'd'].map((id) => ({ entry: { name: id }, id }));
  const skip = { entry: { name: 'skill-creator' }, why: 'Built into Codex' };
  assert.deepEqual(kitAction([...rows, skip], []).add.map((item) => item.id), ['a', 'b', 'c', 'd']);
  assert.equal(kitAction(rows, []).label, 'Add 4 to Kit');
  assert.equal(kitAction(rows, ['a']).label, 'Add 3 more');
  assert.equal(kitAction(rows, ['a', 'b', 'c', 'd']).label, KIT_WORDS.allAdded);
  assert.equal(kitAction([skip], []).label, KIT_WORDS.none);
  assert.deepEqual(kitAction([...rows, skip], []).skipped, [skip]);
  // The limit counts before export: over it, nothing, and the room left is said.
  const full = Array.from({ length: 48 }, (_, n) => `x${n}`);
  assert.deepEqual(kitAction(rows.slice(0, 3), full), { label: 'Add 3 to Kit', add: [], room: '48 selected. Choose up to 2 more.', skipped: [] });
  assert.equal(kitAction(rows.slice(0, 2), full).add.length, 2);
  assert.equal(roomWords(50), '50 selected, the most a Kit holds.');
});

test('nothing of the draft is kept or logged: no storage, address, history or console', () => {
  const source = readFileSync(new URL('../../src/kitden/web/static/js/kit-draft.js', import.meta.url), 'utf8');
  for (const word of ['localStorage', 'sessionStorage', 'history', 'location', 'setState', 'console', 'innerHTML', 'postJson', 'getJson', 'fetch(']) {
    assert.ok(!source.includes(word), word);
  }
});

// Whether the draft's picks may be sent for review: only for its own place, as the page shows it now.
const { kitBlocked } = await import('../../src/kitden/web/static/js/kit-draft.js');

test('the draft is blocked from review while a question waits, its place is gone or hidden, or a read runs', () => {
  const draft = { project: 'a', client: 'codex' };
  const here = { projects: [{ id: 'a' }, { id: 'b' }], project: 'a', clients: ['codex', 'cursor'], hidden: [], asking: false, current: true };
  assert.equal(kitBlocked(draft, here), null);
  assert.equal(kitBlocked(draft, { ...here, asking: true }), 'ask');
  // Its project is not known any more; its client is neither shown nor hidden (gone, or unread).
  assert.equal(kitBlocked(draft, { ...here, projects: [{ id: 'b' }] }), 'lost');
  assert.equal(kitBlocked(draft, { ...here, clients: ['cursor'] }), 'lost');
  // The page shows another project, or hides its client: the switch question comes first.
  assert.equal(kitBlocked(draft, { ...here, project: 'b' }), 'project');
  assert.equal(kitBlocked(draft, { ...here, clients: ['cursor'], hidden: ['codex'] }), 'hidden');
  // A read of the setup is under way: the ids on screen may be old.
  assert.equal(kitBlocked(draft, { ...here, current: false }), 'reading');
  assert.equal(kitBlocked(null, here), 'lost');
});
