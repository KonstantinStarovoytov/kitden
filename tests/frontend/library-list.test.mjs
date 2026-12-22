import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Library's List drawn in a small browser (as in library-map.test.mjs): elements, the page's
// fixed parts, and frames and a clock that only the test moves. Reads answer from `answers`.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;
let now = 0;
let frames = [];
Object.defineProperty(globalThis, 'performance', { value: { now: () => now, mark() {}, measure() {}, getEntriesByName: () => [] }, configurable: true, writable: true });
globalThis.requestAnimationFrame = (fn) => frames.push(fn);
const tick = (ms) => { now += ms; const run = frames; frames = []; for (const fn of run) fn(now); };
const settle = () => { while (frames.length) tick(10000); };
// Every motion ends, then what waits for its end runs, and its motions end too.
const flush = async () => { settle(); await new Promise((done) => setImmediate(done)); settle(); };
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
globalThis.MutationObserver = class { observe() {} };
globalThis.innerWidth = 1440;
globalThis.getComputedStyle = () => ({ strokeDasharray: 'none', strokeOpacity: '1', paddingLeft: '0', paddingRight: '0' });
globalThis.localStorage = { getItem: () => null, setItem() {} };

const walk = (root) => root.children.flatMap((n) => [n, ...walk(n)]);
function detach(node) {
  const parent = node.parentNode;
  if (!parent) return;
  parent.children.splice(parent.children.indexOf(node), 1);
  node.parentNode = null;
}
function element(tagName) {
  let names = [];
  const attributes = new Map();
  const style = { setProperty(name, value) { style[name] = value; }, removeProperty(name) { delete style[name]; } };
  const node = {
    tagName, style, dataset: {}, children: [], parentNode: null, textContent: '', listeners: {}, animations: [], offsetLeft: 0, offsetTop: 0, offsetWidth: 0, offsetHeight: 0,
    get className() { return names.join(' '); },
    set className(value) { names = String(value).split(' ').filter(Boolean); },
    classList: {
      add: (...add) => { for (const name of add) if (!names.includes(name)) names.push(name); },
      remove: (...gone) => { names = names.filter((name) => !gone.includes(name)); },
      toggle: (name, force = !names.includes(name)) => { node.classList[force ? 'add' : 'remove'](name); return force; },
      contains: (name) => names.includes(name),
    },
    get isConnected() { let at = node; while (at.parentNode) at = at.parentNode; return Boolean(at.root); },
    setAttribute(name, value) { if (name === 'class') node.className = value; else attributes.set(name, String(value)); },
    getAttribute: (name) => (name === 'class' ? node.className : attributes.has(name) ? attributes.get(name) : null),
    removeAttribute(name) { attributes.delete(name); },
    get firstElementChild() { return node.children[0] || null; },
    get lastElementChild() { return node.children.at(-1) || null; },
    append(...nodes) { for (const n of nodes) node.insertBefore(typeof n === 'string' ? element('#text') : n, null); },
    prepend(...nodes) { const first = node.children[0] || null; for (const n of nodes) node.insertBefore(n, first); },
    insertBefore(n, ref) {
      detach(n);
      node.children.splice(ref ? node.children.indexOf(ref) : node.children.length, 0, n);
      n.parentNode = node;
      return n;
    },
    remove() { detach(node); },
    replaceChildren(...nodes) { for (const n of [...node.children]) detach(n); node.append(...nodes); },
    contains(other) { for (let at = other; at; at = at.parentNode) if (at === node) return true; return false; },
    focus() { globalThis.document.activeElement = node; },
    scrollIntoView() {},
    matches: () => false,
    closest(selector) {
      for (let at = node; at; at = at.parentNode) {
        if (selector === 'button' ? at.tagName === 'BUTTON' : at.classList && at.classList.contains(selector.slice(1))) return at;
      }
      return null;
    },
    // Technical details fold their rows under the summary (motion.js fold).
    get childNodes() { return node.children; },
    querySelector: (selector) => (selector === ':scope > .ink' ? node.children.find((n) => n.classList.contains('ink')) || null
      : selector === ':scope > summary' ? node.children.find((n) => n.tagName === 'SUMMARY') || null : null),
    querySelectorAll: () => [],
    addEventListener(type, fn) { (node.listeners[type] ||= []).push(fn); },
    animate(keyframes, options) {
      const animation = { keyframes, options, cancelled: false, finished: Promise.resolve(), cancel() { animation.cancelled = true; } };
      node.animations.push(animation);
      return animation;
    },
    getAnimations: () => node.animations.filter((a) => !a.cancelled),
  };
  return node;
}
const pages = {};
for (const id of ['#main', '#drawer', '#scrim', '.shell', '#dock', '#find-chip', '#said']) {
  pages[id] = element('DIV');
  pages[id].root = true;
}
const hintLine = element('P');
hintLine.hidden = true;
globalThis.document = {
  hidden: false, activeElement: null, body: element('BODY'),
  createElement: (tag) => element(tag.toUpperCase()), createElementNS: (namespace, tag) => element(tag),
  querySelector: (selector) => pages[selector] ?? null, querySelectorAll: () => [], getElementById: (id) => (id === 'hint' ? hintLine : id === 'content' ? pages['#main'] : null),
  addEventListener() {}, removeEventListener() {},
  documentElement: { classList: { add() {}, remove() {} }, style: { setProperty() {}, removeProperty() {} } },
};
// What each read answers, by its path; a test sets them. `asked` keeps every URL read.
const answers = {};
const asked = [];
globalThis.fetch = (url) => {
  asked.push(url);
  const path = String(url).split('?')[0];
  if (!(path in answers)) return new Promise(() => {});
  return Promise.resolve({ ok: true, status: 200, json: async () => answers[path] });
};

const { hiddenClients, listRows, loadLibrary, loadLibraryFor, renderLibrary, setHidden } = await import('../../src/kitden/web/static/js/library.js');
const { libraryThing, onLibrarySelect } = await import('../../src/kitden/web/static/js/library-map.js');
const { data, freshness, go, hashFor, parseHash, setRenderer, state } = await import('../../src/kitden/web/static/js/store.js');
const { setHint } = await import('../../src/kitden/web/static/js/parts.js');

// The medium sample, cut short: the List's answer (views/library.py library_list) and the map's
// (views/library_map.py), which Details read.
const cell = (state, fields = {}) => ({ state, where: null, origin: null, route: null, stale_at: null, items: [], word: null, add: null, reason: null, ...fields });
const add = (fields) => ({ action: 'plugin.install', label: '+ Add', plugin: null, skill: null, marketplace: null, item: null, warn: null, project_place: false, project_hint: null, project_only: false, ...fields });
const COLUMNS = [
  { id: 'claude_code', name: 'Claude Code', mark: 'claude', hidden: false, note: null },
  { id: 'codex', name: 'Codex', mark: 'codex', hidden: false, note: null },
  { id: 'cursor', name: 'Cursor', mark: 'cursor', hidden: false, note: null },
];
const item = (id, kind, name, cells, fields = {}) => ({ id, kind, name, source: 'demo-market', same_name: false, lookup: name, flags: [], count: null, cells, ...fields });
const LIST = {
  columns: COLUMNS,
  attention: 1,
  notes: [],
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', items: [
      item('p2', 'plugin', 'superpowers', { claude_code: cell('on'), codex: cell('none', { add: add({ plugin: 'superpowers@demo-market' }) }), cursor: cell('on') }, {
        lookup: 'superpowers@demo-market', count: 3, flags: [{ text: 'Loads twice', level: 'warning' }],
        parts: [
          { key: 'skills', kind: 'skill', name: 'brainstorm', source: 'superpowers@demo-market', same_name: false, cells: { claude_code: cell('on'), codex: cell('none', { add: add({ action: 'skill.install', skill: 'brainstorm@superpowers@demo-market' }) }), cursor: cell('on') } },
          { key: 'skills', kind: 'skill', name: 'plan', source: 'superpowers@demo-market', same_name: false, lookup: 'plan', flags: [{ text: 'Same name, another source.', level: 'warning' }], cells: { claude_code: cell('on'), codex: cell('none'), cursor: cell('on') } },
          { key: 'commands', kind: 'command', name: 'ship', source: 'demo-market', same_name: false, cells: { claude_code: cell('on'), codex: cell('none'), cursor: cell('on') } },
        ] }),
      item('p1', 'plugin', 'pr-review', { claude_code: cell('off'), codex: cell('none'), cursor: cell('via', { word: 'Via Claude Code' }) }, { lookup: 'pr-review@demo-market', count: 0, parts: [] }),
    ] },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
      item('s1', 'skill', 'release-notes', { claude_code: cell('on'), codex: cell('none', { reason: 'Codex has its own copy.' }), cursor: cell('on') }, { source: 'Claude Code' }),
    ] },
    { key: 'settings', name: 'Your settings', icon: 'settings', kind: 'settings', items: [
      item('h1', 'hook', 'PreToolUse: Bash', { claude_code: cell('on'), codex: cell('none'), cursor: cell('none') }, { source: null }),
    ] },
  ],
};
const none = { skills: [], commands: [], agents: [], hooks: [], mcp_servers: [] };
const MAP = {
  clients: [
    { id: 'claude_code', name: 'Claude Code', state: 'on', words: '1 plugin · 3 skills' },
    { id: 'codex', name: 'Codex', state: 'on', words: '1 plugin · 2 skills' },
    { id: 'cursor', name: 'Cursor', state: 'via', words: 'Via Claude Code' },
  ],
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', items: [
      { id: 'p2', name: 'superpowers', kind: 'plugin', plugin: 'superpowers@demo-market', by: { claude_code: 'on', cursor: 'on' }, through: { cursor: 'claude_code' }, items: {}, here: {}, source: 'demo-market', technical: {}, can: { add: ['codex'], off: [], remove: [] }, inside: { ...none, skills: ['brainstorm', 'plan'], commands: ['ship'] }, count: 3 },
    ] },
    { key: 'settings', name: 'Your settings', icon: 'settings', kind: 'settings', items: [
      { id: 'h1', name: 'PreToolUse: Bash', kind: 'hook', by: { claude_code: 'on' }, through: {}, items: {}, here: {}, source: 'Your settings', technical: {} },
    ] },
  ],
};
const main = pages['#main'];
const node = (box, key) => walk(box).find((n) => n.dataset.focus === key) || null;
// What a row or cell shows; words only a screen reader hears are left out.
const texts = (root) => walk(root).filter((n) => !walk(root).some((o) => o.classList.contains('sr-only') && o.contains(n))).map((n) => n.textContent).filter(Boolean);
const grid = () => walk(main).find((n) => n.getAttribute('role') === 'treegrid') || null;
const rowNodes = () => grid().children.filter((n) => n.dataset.row);
const rowIds = () => rowNodes().map((n) => n.dataset.row);
const rowOf = (id) => rowNodes().find((n) => n.dataset.row === id);
const selected = [];
const hows = [];
onLibrarySelect((id, how) => { selected.push(id); hows.push(how); });

// Draw the List once its rows are read.
async function showList({ show = 'mine', attention = false, q = '', project = '', list = LIST, projects = [{ id: 'a', path: '/home/work/atlas' }] } = {}) {
  answers['/api/library-list'] = list;
  Object.assign(data, { libraryMap: MAP, projects });
  data.scope.libraryMap = project;
  Object.assign(state, { view: 'library', mode: 'list', kind: 'plugin', show, attention, q, project, selected: null, category: '' });
  freshness.reloadStartedAt = performance.now();
  await loadLibrary();
  main.replaceChildren();
  setHint('');
  renderLibrary(main);
  return grid();
}
const keyOn = (id, key) => {
  const target = rowOf(id);
  const event = { key, target, preventDefault() { event.prevented = true; } };
  for (const fn of grid().listeners.keydown) fn(event);
  return event;
};

test('the List has its head, the lede and one column per client', async () => {
  const box = await showList();
  const [head, lede] = main.children;
  assert.equal(head.children[0].textContent, 'Library');
  assert.equal(head.children.at(-1).children.at(-1).children.find((n) => n.textContent === 'List').getAttribute('aria-pressed'), 'true');
  assert.equal(lede.textContent, 'The plugins and skills your agents load, and where each comes from.');
  // Under All projects no scope line repeats the top bar.
  assert.equal(main.children.some((n) => n.classList.contains('scope-bar')), false);
  // Name, then one column per client, each with its tile and a quiet "−".
  const columns = box.children[0];
  assert.equal(columns.getAttribute('role'), 'row');
  assert.equal(columns.children[0].textContent, 'Name');
  assert.deepEqual(columns.children.slice(1).map((c) => walk(c).find((n) => n.tagName === 'SPAN' && n.parentNode.classList.contains('who') && !n.classList.contains('client-mark'))?.textContent), ['Claude Code', 'Codex', 'Cursor']);
  assert.ok(node(columns, 'hide:codex'));
  assert.equal(box.style['--tg-cols'], 'minmax(0, 1fr) repeat(3, 150px)');
  // One group row per source, then its items; no MCP servers.
  assert.deepEqual(rowIds(), ['group:marketplace:demo-market', 'item:p2', 'item:p1', 'group:skills', 'item:s1', 'group:settings', 'item:h1']);
  assert.equal(hintLine.children.at(-1).textContent, 'One row per item, one column per client. Right opens a plugin, Enter opens Details.');
  // No paths on the page, and none of the old tabs or filters.
  assert.ok(!texts(main).some((t) => t.includes('/home/')));
  for (const gone of ['MCP servers', 'Marketplaces', 'New', 'All', 'All categories', 'Add a marketplace…']) assert.ok(!texts(main).includes(gone), gone);
});

test('the List has "Choose clients…" in its head, and says which clients are off once, as text only', async () => {
  const was = data.clients;
  try {
    data.clients = [];
    await showList();
    const actions = main.children[0].children.at(-1);
    assert.deepEqual(actions.children.slice(0, 1).map((n) => n.getAttribute('aria-label')), ['Add plugins, skills or servers from the catalogs']);
    assert.equal(main.children.filter((n) => n.classList.contains('scope-note')).length, 0);
    data.clients = [{ id: 'codex', status: 'off' }];
    main.replaceChildren();
    renderLibrary(main);
    const lines = main.children.filter((n) => n.classList.contains('scope-note'));
    assert.deepEqual(lines.map((n) => [n.textContent, n.children.length]), [['Codex is turned off in Kitden.', 0]]);
  } finally {
    data.clients = was;
  }
});

test('a plugin row says Plugin · n items and folds its parts', async () => {
  await showList();
  const plugin = rowOf('item:p2');
  assert.ok(texts(plugin).includes('superpowers'));
  assert.ok(texts(plugin).includes('Plugin · 3 items'));
  assert.equal(plugin.getAttribute('aria-expanded'), 'false');
  // A plugin Kitden read nothing in has no fold, and says only "Plugin".
  assert.equal(rowOf('item:p1').getAttribute('aria-expanded'), null);
  assert.ok(texts(rowOf('item:p1')).includes('Plugin'));
  assert.ok(!texts(rowOf('item:p1')).some((t) => t.startsWith('Plugin · ')));
  assert.ok(texts(rowOf('item:s1')).includes('Skill'));
  assert.ok(texts(rowOf('item:h1')).includes('Hook'));
  // A press on its fold mark opens it: its parts come in under it with their kind word.
  const caret = walk(plugin).find((n) => n.classList.contains('caret'));
  plugin.listeners.click[0]({ target: caret });
  renderLibrary((main.replaceChildren(), main));
  assert.deepEqual(rowIds().slice(1, 6), ['item:p2', 'part:p2:skills:brainstorm', 'part:p2:skills:plan', 'part:p2:commands:ship', 'item:p1']);
  assert.equal(rowOf('item:p2').getAttribute('aria-expanded'), 'true');
  assert.ok(texts(rowOf('part:p2:skills:plan')).includes('Skill'));
  assert.ok(texts(rowOf('part:p2:commands:ship')).includes('Command'));
  assert.equal(rowOf('part:p2:skills:plan').getAttribute('aria-level'), '3');
  // A press there again folds it.
  rowOf('item:p2').listeners.click[0]({ target: walk(rowOf('item:p2')).find((n) => n.classList.contains('caret')) });
  renderLibrary((main.replaceChildren(), main));
  assert.ok(!rowIds().includes('part:p2:skills:plan'));
});

// Drawn here, not in library.test.mjs: only this file's small browser draws the whole page.
test('the Library has no tab strip; the List says the new lede and the Map none', async () => {
  const LEDE = 'The plugins and skills your agents load, and where each comes from.';
  const look = () => {
    assert.equal(walk(main).some((n) => n.classList.contains('map-tabs')), false);
    assert.equal(walk(main).some((n) => n.tagName === 'BUTTON' && n.textContent === 'Instructions'), false);
  };
  await showList();
  look();
  assert.equal(walk(main).find((n) => n.classList.contains('lede')).textContent, LEDE);
  state.mode = 'map';
  main.replaceChildren();
  renderLibrary(main);
  assert.ok(walk(main).some((n) => n.classList.contains('map')), 'the map is drawn');
  look();
  assert.equal(walk(main).some((n) => n.classList.contains('lede')), false);
  state.mode = 'list';
});

test('a plugin still folds over its skills, commands, agents and hooks', async () => {
  const part = (key, kind, name) => ({ key, kind, name, source: 'superpowers@demo-market', same_name: false, cells: { claude_code: cell('on'), codex: cell('none'), cursor: cell('on') } });
  const parts = [part('skills', 'skill', 'brainstorm'), part('commands', 'command', 'ship'), part('agents', 'agent', 'reviewer'), part('hooks', 'hook', 'Stop')];
  const [market, ...rest] = LIST.groups;
  const list = { ...LIST, groups: [{ ...market, items: [{ ...market.items[0], parts }, ...market.items.slice(1)] }, ...rest] };
  tick(5); // a new read: the List's answer changed
  await showList({ list });
  const plugin = rowOf('item:p2');
  plugin.listeners.click[0]({ target: walk(plugin).find((n) => n.classList.contains('caret')) });
  renderLibrary((main.replaceChildren(), main));
  const words = rowNodes().filter((n) => n.dataset.row.startsWith('part:p2:')).map((n) => walk(n).find((m) => m.classList.contains('meta')).textContent);
  assert.deepEqual(words, ['Skill', 'Command', 'Agent', 'Hook']);
  // Folded again, for the tests after this one.
  rowOf('item:p2').listeners.click[0]({ target: walk(rowOf('item:p2')).find((n) => n.classList.contains('caret')) });
  tick(5);
});

test('cells say On, Off, Via Claude Code, + Add or nothing', async () => {
  await showList();
  const words = (id) => rowOf(id).children.slice(1).map((c) => texts(c).filter((t) => !t.startsWith('Add ')).join(' '));
  assert.deepEqual(words('item:p2'), ['On', '+', 'On']);
  assert.deepEqual(words('item:p1'), ['Off', '', 'Via Claude Code']);
  // Nothing to do: the cell is empty, and its hover says why.
  const empty = rowOf('item:s1').children[2];
  assert.equal(texts(empty).filter((t) => t !== '—').length <= 1, true);
  assert.ok(!texts(empty).includes('—'));
  assert.equal(walk(empty).find((n) => n.classList.contains('socket')).title, 'Codex has its own copy.');
  // "+" is today's add: one client, here for all projects.
  const button = walk(rowOf('item:p2')).find((n) => n.tagName === 'BUTTON' && n.textContent === '+');
  assert.equal(button.getAttribute('aria-label'), 'Add superpowers to Codex');
});

test('hooks sit under Your settings; a marketplace row opens its Details', async () => {
  await showList();
  const settings = rowOf('group:settings');
  assert.ok(texts(settings).includes('Your settings'));
  assert.equal(rowNodes()[rowIds().indexOf('group:settings') + 1].dataset.row, 'item:h1');
  // A press on a marketplace's row opens its caption's Details; a press on another group folds it.
  selected.length = 0;
  const market = rowOf('group:marketplace:demo-market');
  market.listeners.click[0]({ target: market });
  assert.deepEqual(selected, ['group:marketplace:demo-market']);
  assert.equal(libraryThing('group:marketplace:demo-market').block.group.name, 'demo-market');
  settings.listeners.click[0]({ target: settings });
  assert.deepEqual(selected, ['group:marketplace:demo-market']);
  renderLibrary((main.replaceChildren(), main));
  assert.ok(!rowIds().includes('item:h1'));
  assert.equal(rowOf('group:settings').getAttribute('aria-expanded'), 'false');
  rowOf('group:settings').listeners.click[0]({ target: rowOf('group:settings') });
  renderLibrary((main.replaceChildren(), main));
  assert.ok(rowIds().includes('item:h1'));
  // A plugin, a hook and a part open the same Details as the map.
  rowOf('item:h1').listeners.click[0]({ target: rowOf('item:h1') });
  assert.equal(selected.at(-1), 'item:h1');
  assert.equal(libraryThing('item:h1').block.kind, 'hook');
  assert.deepEqual(state.selected, { kind: 'hook', name: 'PreToolUse: Bash' });
});

test('Up, Down, Right, Left and Enter work', async () => {
  await showList();
  selected.length = 0;
  keyOn('group:marketplace:demo-market', 'ArrowDown');
  assert.equal(document.activeElement, rowOf('item:p2'));
  assert.equal(rowOf('item:p2').tabIndex, 0);
  assert.equal(rowOf('group:marketplace:demo-market').tabIndex, -1);
  keyOn('item:p2', 'ArrowDown');
  assert.equal(document.activeElement, rowOf('item:p1'));
  keyOn('item:p1', 'ArrowUp');
  assert.equal(document.activeElement, rowOf('item:p2'));
  // Right opens a plugin, then goes into it; Left goes back to it, then folds it.
  keyOn('item:p2', 'ArrowRight');
  renderLibrary((main.replaceChildren(), main));
  assert.ok(rowIds().includes('part:p2:skills:brainstorm'));
  keyOn('item:p2', 'ArrowRight');
  assert.equal(document.activeElement, rowOf('part:p2:skills:brainstorm'));
  keyOn('part:p2:skills:brainstorm', 'ArrowLeft');
  assert.equal(document.activeElement, rowOf('item:p2'));
  keyOn('item:p2', 'ArrowLeft');
  renderLibrary((main.replaceChildren(), main));
  assert.ok(!rowIds().includes('part:p2:skills:brainstorm'));
  // Enter opens Details; on a marketplace's row too.
  const enter = keyOn('item:p2', 'Enter');
  assert.ok(enter.prevented);
  keyOn('group:marketplace:demo-market', 'Enter');
  assert.deepEqual(selected, ['item:p2', 'group:marketplace:demo-market']);
  // A key with a modifier is the browser's.
  const back = { key: 'ArrowLeft', altKey: true, target: rowOf('item:p2'), preventDefault() { back.prevented = true; } };
  for (const fn of grid().listeners.keydown) fn(back);
  assert.equal(back.prevented, undefined);
});

test('Installed | Differences reads show=diff, and an empty Differences says so', async () => {
  await showList();
  const seg = walk(main).find((n) => n.getAttribute('aria-label') === 'Show' && n.classList.contains('seg'));
  assert.deepEqual(seg.children.filter((n) => n.tagName === 'BUTTON').map((n) => [n.textContent, n.getAttribute('aria-pressed')]), [['Installed', 'true'], ['Differences', 'false']]);
  asked.length = 0;
  answers['/api/library-list'] = { ...LIST, groups: [] };
  seg.children.find((n) => n.textContent === 'Differences').listeners.click[0]();
  await new Promise((done) => setTimeout(done, 5));
  assert.ok(asked.some((url) => url.includes('show=diff')));
  assert.equal(state.show, 'diff');
  assert.equal(hashFor(state), '#library?kind=plugin&show=diff&view=list');
  main.replaceChildren();
  renderLibrary(main);
  const empty = walk(main).find((n) => n.classList.contains('empty'));
  assert.ok(texts(empty).includes('No differences between your clients'));
  const back = walk(empty).find((n) => n.textContent === 'Show installed');
  back.listeners.click[0]();
  await new Promise((done) => setTimeout(done, 5));
  assert.equal(state.show, 'mine');
});

test('Needs attention still filters', async () => {
  await showList();
  const toggle = node(main, 'filter:attention');
  // No number: it counted rows, the Overview's lede counts cards (round 4, B3).
  assert.equal(toggle.textContent, 'Needs attention');
  assert.equal(toggle.getAttribute('aria-pressed'), 'false');
  asked.length = 0;
  toggle.listeners.click[0]();
  await new Promise((done) => setTimeout(done, 5));
  assert.ok(asked.some((url) => url.includes('attention=1')));
  assert.equal(state.attention, true);
  // Its flag shows on the row.
  assert.ok(texts(rowOf('item:p2')).includes('Loads twice'));
});

test('Add missing plugins and skills… is on the List in a project and in All projects', async () => {
  const sent = [];
  const before = globalThis.fetch;
  const asks = async (project) => {
    await showList({ project, list: { ...LIST, missing: true } });
    const missing = node(main, 'add:missing');
    assert.equal(missing.textContent, 'Add missing plugins and skills…');
    globalThis.fetch = (url, init = {}) => { sent.push([url, JSON.parse(init.body)]); return new Promise(() => {}); };
    try {
      missing.listeners.click[0]({});
      await new Promise((done) => setImmediate(done));
    } finally {
      globalThis.fetch = before;
    }
  };
  // In a project it asks for that project; under All projects for none: what one client has for
  // all projects and another lacks.
  await asks('a');
  await asks('');
  assert.deepEqual(sent.map(([url, body]) => [url, body.action, body.params]), [
    ['/api/changes/preview', 'project.align', { project: 'a', chosen: null }],
    ['/api/changes/preview', 'project.align', { project: null, chosen: null }],
  ]);
  // With nothing to add (one client, or every client has it all) the button is not there: its
  // review would only say "Nothing is missing."
  tick(5); // a new read: the List's answer changed
  await showList({ list: { ...LIST, missing: false } });
  assert.equal(node(main, 'add:missing'), null);
});

test('old show=new and kind=marketplace links land in their new place', () => {
  assert.deepEqual([parseHash('#library?kind=skill&show=new&view=list').kind, parseHash('#library?kind=skill&show=new&view=list').show], ['plugin', 'mine']);
  assert.equal(parseHash('#library?kind=plugin&show=all&view=list').show, 'mine');
  assert.equal(parseHash('#library?kind=plugin&show=diff&view=list').show, 'diff');
  const market = parseHash('#library?kind=marketplace');
  assert.deepEqual([market.view, market.kind], ['library', 'plugin']);
  const hook = parseHash('#library?kind=hook&sel=hook%3APreToolUse%3A%20Bash');
  assert.deepEqual([hook.view, hook.kind, hook.selected], ['library', 'plugin', { kind: 'hook', name: 'PreToolUse: Bash' }]);
  assert.equal(parseHash('#library').kind, 'plugin');
  const server = parseHash('#library?kind=mcp_server&sel=mcp_server%3Agithub');
  assert.deepEqual([server.view, server.mode, server.selected], ['gateway', 'list', { kind: 'mcp_server', name: 'github' }]);
  // A page that still goes to the Library's MCP servers lands on the Gateway's List.
  go('library', { kind: 'mcp_server', show: 'mine', mode: 'list' });
  assert.deepEqual([state.view, state.mode], ['gateway', 'list']);
  go('library', { kind: 'skill', mode: 'list' });
  assert.deepEqual([state.view, state.kind], ['library', 'plugin']);
});

test('an arrival opens its row and its Details', async () => {
  const { arrival } = await import('../../src/kitden/web/static/js/store.js');
  selected.length = 0;
  answers['/api/library-list'] = LIST;
  Object.assign(state, { view: 'library', mode: 'list', kind: 'plugin', show: 'mine', attention: false, q: '', project: '' });
  await loadLibrary();
  state.selected = { kind: 'plugin', name: 'superpowers@demo-market' };
  arrival.pending = true;
  main.replaceChildren();
  renderLibrary(main);
  assert.deepEqual(selected, ['item:p2']);
  assert.equal(rowOf('item:p2').getAttribute('aria-selected'), 'true');
  assert.ok(rowOf('item:p2').classList.contains('arrive'));
});

test('a search opens a plugin whose part it found', async () => {
  await showList({ q: 'plan' });
  assert.ok(rowIds().includes('part:p2:skills:plan'));
  await showList();
  assert.ok(!rowIds().includes('part:p2:skills:plan'));
});

test('listRows is the grid in order, with depth, folds and Details', () => {
  const rows = listRows(LIST, new Set(['item:p2']), new Set(['group:settings']));
  assert.deepEqual(rows.map((r) => [r.id, r.depth, r.expanded]), [
    ['group:marketplace:demo-market', 0, true], ['item:p2', 1, true],
    ['part:p2:skills:brainstorm', 2, undefined], ['part:p2:skills:plan', 2, undefined], ['part:p2:commands:ship', 2, undefined],
    ['item:p1', 1, undefined], ['group:skills', 0, true], ['item:s1', 1, undefined], ['group:settings', 0, false],
  ]);
  // A marketplace's row opens Details on Enter; another group folds.
  assert.equal(rows[0].group, false);
  assert.equal(rows.find((r) => r.id === 'group:skills').group, true);
});

test('Details a row opened follow another project, and close when it is gone there', async () => {
  await showList();
  selected.length = 0;
  hows.length = 0;
  rowOf('item:p2').listeners.click[0]({ target: rowOf('item:p2') });
  assert.deepEqual(selected, ['item:p2']);
  // Its Details show (library-details.js draws them).
  const { panelState } = await import('../../src/kitden/web/static/js/panel.js');
  pages['#drawer'].classList.add('open');
  panelState.current = { type: 'library', id: 'item:p2' };
  // Another project with the same plugin: the same Details, drawn for it.
  data.projects = [{ id: 'a', path: '/home/work/atlas' }, { id: 'b', path: '/home/work/bare' }];
  Object.assign(state, { project: 'a' });
  data.scope.libraryMap = 'a';
  await loadLibrary();
  main.replaceChildren();
  renderLibrary(main);
  assert.deepEqual([selected.at(-1), hows.at(-1)], ['item:p2', { follow: true }]);
  // Drawn again for the same project: nothing more.
  main.replaceChildren();
  renderLibrary(main);
  assert.equal(selected.length, 2);
  // A project whose map has no superpowers: Details let go.
  Object.assign(state, { project: 'b' });
  data.libraryMap = { ...MAP, groups: MAP.groups.slice(1) };
  data.scope.libraryMap = 'b';
  await loadLibrary();
  main.replaceChildren();
  renderLibrary(main);
  assert.deepEqual([selected.at(-1), hows.at(-1)], [null, { follow: true }]);
  Object.assign(state, { project: '' });
  data.libraryMap = MAP;
  data.scope.libraryMap = '';
  pages['#drawer'].classList.remove('open');
  panelState.current = null;
});

test('an arrival for a skill inside a plugin opens the plugin at its row, which shows its flag', async () => {
  const { arrival } = await import('../../src/kitden/web/static/js/store.js');
  selected.length = 0;
  answers['/api/library-list'] = LIST;
  Object.assign(state, { view: 'library', mode: 'list', kind: 'plugin', show: 'mine', attention: false, q: '', project: '' });
  await loadLibrary();
  state.selected = { kind: 'skill', name: 'plan' };
  arrival.pending = true;
  main.replaceChildren();
  renderLibrary(main);
  assert.deepEqual(selected, ['part:p2:skills:plan']);
  assert.equal(rowOf('item:p2').getAttribute('aria-expanded'), 'true');
  assert.ok(rowOf('part:p2:skills:plan').classList.contains('arrive'));
  assert.ok(texts(rowOf('part:p2:skills:plan')).includes('Same name, another source.'));
});

test('a part the map does not draw opens its plugin, an account row opens its own card', async () => {
  // documents: Kitden read nothing inside it, so the map has no part blocks; the List has its
  // skills from the skill rows. "Claude account plugins and connectors" is not on the map at all.
  const documents = item('p9', 'plugin', 'documents', { claude_code: cell('none'), codex: cell('on'), cursor: cell('none') }, {
    lookup: 'documents@openai-curated', count: null,
    parts: [{ key: 'skills', kind: 'skill', name: 'docx', source: 'documents@openai-curated', same_name: false, lookup: 'docx', flags: [], cells: { claude_code: cell('none'), codex: cell('on'), cursor: cell('none') } }],
  });
  const account = { ...item('acc', 'plugin', 'Claude account plugins and connectors', { claude_code: cell('unk'), codex: cell('none'), cursor: cell('none') }), parts: [], account: true, reason: 'Stored in your Claude account. Change it in the Claude app or on claude.ai.' };
  const list = { ...LIST, groups: [...LIST.groups, { key: 'other', name: 'Other plugins', icon: 'puzzle', kind: 'other', items: [documents, account] }] };
  const mapAnswer = { ...MAP, groups: [...MAP.groups, { key: 'other', name: 'Other plugins', icon: 'puzzle', kind: 'other', items: [{ id: 'p9', name: 'documents', kind: 'plugin', plugin: 'documents@openai-curated', by: { codex: 'on' }, through: {}, items: { codex: ['cx-doc'] }, here: {}, source: 'Other plugins', technical: {}, can: { add: [], off: [], on: [], remove: [], project: [] } }] }] };
  tick(5); // a new read: the List's answer changed
  await showList({ list });
  data.libraryMap = mapAnswer;
  selected.length = 0;
  rowOf('item:p9').listeners.click[0]({ target: walk(rowOf('item:p9')).find((n) => n.classList.contains('caret')) });
  main.replaceChildren();
  renderLibrary(main);
  rowOf('part:p9:skills:docx').listeners.click[0]({ target: rowOf('part:p9:skills:docx') });
  assert.deepEqual(selected, ['item:p9']);
  rowOf('item:acc').listeners.click[0]({ target: rowOf('item:acc') });
  assert.equal(selected.at(-1), 'item:acc');
  const thing = libraryThing('item:acc');
  assert.deepEqual([thing.block.kind, thing.block.name, thing.block.item.by], ['account', 'Claude account plugins and connectors', { claude_code: 'unknown' }]);
  assert.equal(thing.block.reason, 'Stored in your Claude account. Change it in the Claude app or on claude.ai.');
  // An Overview arrival for docx opens documents' Details too.
  const { arrival } = await import('../../src/kitden/web/static/js/store.js');
  selected.length = 0;
  state.selected = { kind: 'skill', name: 'docx' };
  arrival.pending = true;
  main.replaceChildren();
  renderLibrary(main);
  assert.deepEqual(selected, ['item:p9']);
  data.libraryMap = MAP;
  tick(5);
  // Final fix wave: the List drawn again without the account row leaves no card for it.
  await showList();
  assert.equal(libraryThing('item:acc'), null);
});

// Final fix wave: a project switch to an empty List (Differences shows nothing there) still moves
// the Details a row opened on: they let go when the new project's map has no such item.
test('Details follow a project switch when the new List is empty', async () => {
  await showList({ show: 'diff' });
  selected.length = 0;
  hows.length = 0;
  rowOf('item:p2').listeners.click[0]({ target: rowOf('item:p2') });
  const { panelState } = await import('../../src/kitden/web/static/js/panel.js');
  pages['#drawer'].classList.add('open');
  panelState.current = { type: 'library', id: 'item:p2' };
  data.projects = [{ id: 'a', path: '/home/work/atlas' }, { id: 'b', path: '/home/work/bare' }];
  Object.assign(state, { project: 'b' });
  answers['/api/library-list'] = { ...LIST, groups: [] };
  data.libraryMap = { ...MAP, groups: MAP.groups.slice(1) };
  data.scope.libraryMap = 'b';
  await loadLibrary();
  main.replaceChildren();
  renderLibrary(main);
  assert.ok(texts(main).includes('No differences between your clients'));
  assert.deepEqual([selected.at(-1), hows.at(-1)], [null, { follow: true }]);
  Object.assign(state, { project: '', show: 'mine' });
  answers['/api/library-list'] = LIST;
  data.libraryMap = MAP;
  data.scope.libraryMap = '';
  pages['#drawer'].classList.remove('open');
  panelState.current = null;
});

// A place change waits 300 ms for the List's rows (app.js goTo), then draws without them. Rows that
// come in later are still drawn: the List waits on that read, it does not ask again.
test('rows read before the List shows are drawn when they come in late', async () => {
  const before = globalThis.fetch;
  let answer = null;
  globalThis.fetch = (url) => {
    if (!String(url).startsWith('/api/library-list')) return before(url);
    return new Promise((done) => { answer = () => done({ ok: true, status: 200, json: async () => LIST }); });
  };
  setRenderer(() => { main.replaceChildren(); renderLibrary(main); });
  try {
    Object.assign(data, { libraryMap: MAP, projects: [{ id: 'a', path: '/home/work/atlas' }] });
    data.scope.libraryMap = '';
    Object.assign(state, { view: 'overview', mode: 'list', kind: 'plugin', show: 'mine', attention: false, q: 'superpowers', project: '', selected: null, category: '' });
    // A reload has started, as after the page's first scan (the test clock may still be at 0).
    tick(1);
    freshness.reloadStartedAt = performance.now();
    const read = loadLibraryFor({});
    // The 300 ms are over: the Library is drawn while its rows are still on the way.
    state.view = 'library';
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(grid(), null);
    answer();
    await read;
    await flush();
    assert.ok(grid(), 'the rows are drawn once they come in');
  } finally {
    globalThis.fetch = before;
    setRenderer(() => {});
    state.q = '';
  }
});

test('a marketplace row says its note in the quiet words beside its name', async () => {
  const REMOTE = 'On/off is stored in your ChatGPT account. Change it in Codex: Plugins.';
  await showList({ list: {
    ...LIST,
    groups: [
      { key: 'marketplace:remote', kind: 'marketplace', name: 'remote', icon: 'store', note: REMOTE, items: [
        item('g1', 'plugin', 'gmail', { claude_code: cell('none'), codex: cell('unk', { reason: REMOTE }), cursor: cell('none') }),
      ] },
      { ...LIST.groups[0], note: null },
    ],
  } });
  const meta = (id) => walk(rowOf(id)).find((n) => n.classList.contains('meta') && n.parentNode.parentNode === rowOf(id));
  assert.equal(meta('group:marketplace:remote').textContent, REMOTE);
  assert.equal(meta('group:marketplace:remote').title, REMOTE);
  assert.equal(meta('group:marketplace:demo-market'), undefined);
});

test("a plugin's name with markup is drawn as text", async () => {
  tick(1);  // the List read before is older now
  await showList({ list: { ...LIST, groups: [
    { key: 'marketplace:apps', kind: 'marketplace', name: 'apps', icon: 'store', note: null, items: [
      item('m1', 'plugin', '<b>x</b>', { claude_code: cell('none'), codex: cell('on'), cursor: cell('none') }, { lookup: 'app-6a3293e1@remote', parts: [] }),
    ] },
  ] } });
  const name = walk(rowOf('item:m1')).find((n) => n.classList.contains('name'));
  assert.equal(name.textContent, '<b>x</b>');
  assert.ok(!walk(rowOf('item:m1')).some((n) => n.tagName === 'b' || n.tagName === 'B'));
});

// The Task menu ----------------------------------------------------------------------------------

const { filterByTask, taskMenuRows } = await import('../../src/kitden/web/static/js/library-tasks.js');

// Skills with the tasks the server gave them (views/tasks.py), a plugin with a skill inside, a
// built-in and a hook. a11y-check is in two tasks; skill-creator and imagegen in none.
const on3 = () => ({ claude_code: cell('on'), codex: cell('on'), cursor: cell('none') });
const skill = (id, name, tasks, fields = {}) => item(id, 'skill', name, on3(), { source: 'Claude Code', tasks, ...fields });
const TASK_LIST = {
  columns: COLUMNS,
  attention: 0,
  missing: true,
  notes: [],
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', note: 'A note about the marketplace.', items: [LIST.groups[0].items[0]] },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
      skill('fd', 'frontend-design', ['ui-design']),
      skill('a11y', 'a11y-check', ['ui-design', 'testing']),
      skill('tp', 'test-plan', ['testing']),
      skill('wd', 'write-docs', ['docs']),
      skill('sc', 'skill-creator', []),
    ] },
    { key: 'built_in_codex', name: 'Built into Codex', icon: 'package-open', kind: 'built_in', items: [
      skill('img', 'imagegen', [], { source: 'Built into Codex' }),
    ] },
    LIST.groups[2],
  ],
};
const ids = (answer) => answer.groups.flatMap((g) => g.items.map((i) => i.id));

test('filterByTask keeps the skills of one task and counts every choice before it', () => {
  const before = JSON.stringify(TASK_LIST);
  const { answer, counts } = filterByTask(TASK_LIST, 'testing');
  // Overlapping tasks: a11y-check is in UI & design and in Testing.
  assert.deepEqual(ids(answer), ['a11y', 'tp']);
  assert.deepEqual(counts, { all: 8, skills: 6, 'ui-design': 2, 'code-review': 0, testing: 2, docs: 1, automation: 0, other: 2 });
  assert.deepEqual(ids(filterByTask(TASK_LIST, 'ui-design').answer), ['fd', 'a11y']);
  // Other: the skills with no task, the built-in too. All skills: every top-level skill, no
  // plugin, part or hook.
  assert.deepEqual(ids(filterByTask(TASK_LIST, 'other').answer), ['sc', 'img']);
  assert.deepEqual(ids(filterByTask(TASK_LIST, 'skills').answer), ['fd', 'a11y', 'tp', 'wd', 'sc', 'img']);
  // Empty groups go, and a kept group's note too; each kept group says how many it holds.
  assert.deepEqual(answer.groups.map((g) => [g.key, g.note ?? null, g.matches]), [['skills', null, 2]]);
  // All items is the answer itself; the original is never changed.
  assert.equal(filterByTask(TASK_LIST, 'all').answer, TASK_LIST);
  assert.equal(JSON.stringify(TASK_LIST), before);
});

test('filterByTask counts distinct rows and takes the tasks from tasksOf', () => {
  // The same row in two groups counts once.
  const twice = { ...TASK_LIST, groups: [...TASK_LIST.groups, { key: 'project', name: 'Only this project', icon: 'folder', kind: 'project', items: [skill('a11y', 'a11y-check', ['ui-design', 'testing'])] }] };
  const { counts } = filterByTask(twice, 'testing');
  assert.equal(counts.testing, 2);
  assert.equal(counts.skills, 6);
  // A caller's own tasks win over the server's (corrections in Details use this).
  const mine = filterByTask(TASK_LIST, 'docs', (entry) => (entry.id === 'sc' ? ['docs'] : entry.tasks));
  assert.deepEqual(ids(mine.answer), ['wd', 'sc']);
  assert.equal(mine.counts.other, 1);
});

test('taskMenuRows hides empty choices but the active one and All items', () => {
  const { counts } = filterByTask(TASK_LIST, 'all');
  const rows = (choice, c = counts) => taskMenuRows(c, choice).map((r) => `${r.label} ${r.count}`);
  assert.deepEqual(rows('all'), ['All items 8', 'All skills 6', 'UI & design 2', 'Testing 2', 'Docs 1', 'Other 2']);
  assert.deepEqual(rows('automation'), ['All items 8', 'All skills 6', 'UI & design 2', 'Testing 2', 'Docs 1', 'Automation 0', 'Other 2']);
  const none = { all: 1, skills: 0, 'ui-design': 0, 'code-review': 0, testing: 0, docs: 0, automation: 0, other: 0 };
  assert.deepEqual(rows('all', none), ['All items 1']);
  assert.deepEqual(rows('other', none), ['All items 1', 'Other 0']);
});

// The menu on the page: open it, and the options it shows.
const taskButton = () => node(main, 'filter:task');
const taskWords = () => texts(taskButton()).join(' ');
async function openTasks() {
  if (taskButton().getAttribute('aria-expanded') !== 'true') taskButton().listeners.click[0]();
  await flush();
  const menu = taskButton().parentNode.children.at(-1);
  return menu.children.at(-1).children;
}
const optionWords = (option) => walk(option).filter((n) => ['where-label', 'where-count'].some((c) => n.classList.contains(c))).map((n) => n.textContent).join(' ');
async function pickTask(label) {
  const option = (await openTasks()).find((n) => optionWords(n).startsWith(`${label} `));
  option.listeners.click[0]();
  await flush();
}
async function showTasks(options = {}) {
  setRenderer(() => { main.replaceChildren(); renderLibrary(main); });
  tick(5); // a new read: the List's answer changed
  return showList({ list: TASK_LIST, ...options });
}

test('the Task menu narrows Installed with no request, and All items brings the list back', async () => {
  try {
    await showTasks();
    assert.equal(taskWords(), 'Task');
    assert.equal(taskButton().getAttribute('aria-haspopup'), 'listbox');
    assert.ok(node(main, 'add:missing'));
    assert.deepEqual((await openTasks()).map(optionWords), ['All items 8', 'All skills 6', 'UI & design 2', 'Testing 2', 'Docs 1', 'Other 2']);
    const hash = hashFor(state);
    asked.length = 0;
    await pickTask('Testing');
    // No request, no new address: the choice lives in this tab only.
    assert.deepEqual(asked, []);
    assert.equal(hashFor(state), hash);
    assert.deepEqual(rowIds(), ['group:skills', 'item:a11y', 'item:tp']);
    // The group says how many it holds; the button shows the task, pressed.
    assert.equal(walk(rowOf('group:skills')).find((n) => n.classList.contains('meta')).textContent, '2 skills');
    assert.equal(taskWords(), 'Testing');
    assert.ok(taskButton().classList.contains('chosen'));
    // The project-wide add is hidden while a task is on: it is not about the results.
    assert.equal(node(main, 'add:missing'), null);
    // With a task on and no Kit place (All projects), the Kit's action after Task asks for one.
    const bar = taskButton().parentNode.parentNode;
    assert.equal(bar.children[bar.children.indexOf(taskButton().parentNode) + 1].textContent, 'Choose project and client…');
    await pickTask('All items');
    assert.deepEqual(asked, []);
    assert.equal(taskWords(), 'Task');
    assert.ok(rowIds().includes('item:p2'));
    assert.ok(node(main, 'add:missing'));
  } finally {
    setRenderer(() => {});
  }
});

test('a folded group still counts, and says its count while folded', async () => {
  try {
    await showTasks();
    await pickTask('UI & design');
    rowOf('group:skills').listeners.click[0]({ target: rowOf('group:skills') });
    renderLibrary((main.replaceChildren(), main));
    assert.deepEqual(rowIds(), ['group:skills']);
    assert.equal(walk(rowOf('group:skills')).find((n) => n.classList.contains('meta')).textContent, '2 skills');
    assert.ok((await openTasks()).map(optionWords).includes('UI & design 2'));
    rowOf('group:skills').listeners.click[0]({ target: rowOf('group:skills') });
    await pickTask('All items');
  } finally {
    setRenderer(() => {});
  }
});

test('counts follow the search, Needs attention and hidden clients, and the task stays', async () => {
  try {
    await showTasks();
    await pickTask('Docs');
    // A search the server answered: write-docs is gone, so Docs has nothing. It stays in the
    // menu as the active choice, and Clear task keeps the search.
    const found = { ...TASK_LIST, groups: [TASK_LIST.groups[1]].map((g) => ({ ...g, items: g.items.filter((i) => i.name.includes('test')) })) };
    await showTasks({ list: found, q: 'test' });
    assert.deepEqual((await openTasks()).map(optionWords), ['All items 1', 'All skills 1', 'Testing 1', 'Docs 0']);
    const empty = walk(main).find((n) => n.classList.contains('empty'));
    assert.ok(texts(empty).includes('No skills to show'));
    asked.length = 0;
    walk(empty).find((n) => n.textContent === 'Clear task').listeners.click[0]();
    await flush();
    assert.deepEqual(asked, []);
    assert.equal(state.q, 'test');
    assert.deepEqual(rowIds(), ['group:skills', 'item:tp']);
    // Needs attention, as the server answered it: only a11y-check has a warning.
    const warned = { ...TASK_LIST, groups: [{ ...TASK_LIST.groups[1], items: [TASK_LIST.groups[1].items[1]] }] };
    await showTasks({ list: warned, attention: true });
    assert.deepEqual((await openTasks()).map(optionWords), ['All items 1', 'All skills 1', 'UI & design 1', 'Testing 1']);
    await showTasks();
    // A hidden client asks again (the server leaves out what only it has); the task stays and
    // its counts follow the new answer.
    await pickTask('Testing');
    answers['/api/library-list'] = { ...TASK_LIST, columns: COLUMNS.map((c) => ({ ...c, hidden: c.id === 'cursor' })), groups: TASK_LIST.groups.map((g) => ({ ...g, items: g.items.filter((i) => i.id !== 'tp') })) };
    asked.length = 0;
    // A store that keeps the choice, as a browser's does.
    const kept = new Map();
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    node(main, 'hide:cursor').listeners.click[0]();
    await flush();
    assert.ok(asked.some((url) => url.includes('hidden=cursor')));
    assert.equal(taskWords(), 'Testing');
    assert.deepEqual(rowIds(), ['group:skills', 'item:a11y']);
    assert.ok((await openTasks()).map(optionWords).includes('Testing 1'));
    await pickTask('All items');
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    state.q = '';
    setRenderer(() => {});
  }
});

test('counts follow a project switch, and the task stays', async () => {
  try {
    await showTasks();
    await pickTask('Testing');
    // Another project's answer: a11y-check is not there.
    const atlas = { ...TASK_LIST, groups: TASK_LIST.groups.map((g) => ({ ...g, items: g.items.filter((i) => i.id !== 'a11y') })) };
    await showTasks({ list: atlas, project: 'a' });
    assert.equal(taskWords(), 'Testing');
    assert.deepEqual(rowIds(), ['group:skills', 'item:tp']);
    assert.deepEqual((await openTasks()).map(optionWords), ['All items 7', 'All skills 5', 'UI & design 1', 'Testing 1', 'Docs 1', 'Other 2']);
    await pickTask('All items');
  } finally {
    setRenderer(() => {});
  }
});

test('a search that finds nothing at all says so with Clear search, also with a task on', async () => {
  try {
    await showTasks();
    await pickTask('Docs');
    // Clearing the task would bring no row back: the page's usual words stay.
    await showTasks({ list: { ...TASK_LIST, groups: [] }, q: 'zzz' });
    const empty = walk(main).find((n) => n.classList.contains('empty'));
    assert.deepEqual(texts(empty), ['Nothing matches “zzz”', 'Clear search']);
    assert.equal(taskWords(), 'Docs');
    await showTasks();
    await pickTask('All items');
  } finally {
    state.q = '';
    setRenderer(() => {});
  }
});

test('a correction in Details changes the counts and rows at once, and Use automatic brings them back, with no request', async () => {
  const { tasksNode } = await import('../../src/kitden/web/static/js/library-details.js');
  // Skills by the server's row keys (a hash), as a correction is kept by.
  const TP = '0a1b2c3d4e5f6071';
  const SC = '0a1b2c3d4e5f6072';
  const list = { ...TASK_LIST, groups: [{ ...TASK_LIST.groups[1], items: [skill(TP, 'test-plan', ['testing']), skill(SC, 'skill-creator', [])] }] };
  const kept = new Map();
  try {
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    await showTasks({ list });
    await pickTask('Testing');
    assert.deepEqual(rowIds(), ['group:skills', `item:${TP}`]);
    asked.length = 0;
    const box = tasksNode(`item:${SC}`);
    const tap = async (label) => { walk(box).find((n) => n.tagName === 'BUTTON' && n.textContent === label).listeners.click[0](); await flush(); };
    await tap('Testing');
    assert.deepEqual(rowIds(), ['group:skills', `item:${TP}`, `item:${SC}`]);
    assert.equal(walk(rowOf('group:skills')).find((n) => n.classList.contains('meta')).textContent, '2 skills');
    assert.deepEqual((await openTasks()).map(optionWords), ['All items 2', 'All skills 2', 'Testing 2']);
    await tap('Use automatic');
    assert.deepEqual(rowIds(), ['group:skills', `item:${TP}`]);
    assert.deepEqual((await openTasks()).map(optionWords), ['All items 2', 'All skills 2', 'Testing 1', 'Other 1']);
    assert.deepEqual(asked, []);
    await pickTask('All items');
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    setRenderer(() => {});
  }
});

test("a correction for one project's own skill moves no other project's counts", async () => {
  const { tasksNode } = await import('../../src/kitden/web/static/js/library-details.js');
  const TP = '0a1b2c3d4e5f6071';
  // test-plan is each project's own skill: the same row key in atlas and web.
  const own = { ...TASK_LIST, groups: [{ key: 'project', name: 'Only this project', icon: 'folder', kind: 'project', items: [skill(TP, 'test-plan', ['testing'])] }] };
  const kept = new Map();
  const menu = async () => (await openTasks()).map(optionWords);
  const projects = [{ id: 'a', path: '/home/work/atlas' }, { id: 'b', path: '/home/work/web' }];
  try {
    // A correction for the user's test-plan does not reach a project's own one.
    kept.set('kitden-skill-tasks', JSON.stringify({ v: 1, skills: { [TP]: ['docs'] } }));
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    await showTasks({ list: own, project: 'a', projects });
    assert.deepEqual(await menu(), ['All items 1', 'All skills 1', 'Testing 1']);
    const box = tasksNode(`item:${TP}`);
    walk(box).find((n) => n.tagName === 'BUTTON' && n.textContent === 'Docs').listeners.click[0]();
    await flush();
    assert.deepEqual(await menu(), ['All items 1', 'All skills 1', 'Testing 1', 'Docs 1']);
    await showTasks({ list: own, project: 'b', projects });
    assert.deepEqual(await menu(), ['All items 1', 'All skills 1', 'Testing 1']);
    await showTasks({ list: own, project: 'a', projects });
    assert.deepEqual(await menu(), ['All items 1', 'All skills 1', 'Testing 1', 'Docs 1']);
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    setRenderer(() => {});
  }
});

test('Differences and the Map leave the task out, and Installed brings it back', async () => {
  try {
    await showTasks();
    await pickTask('Testing');
    await showTasks({ show: 'diff' });
    assert.equal(taskButton(), null);
    assert.ok(rowIds().includes('item:p2'));
    state.mode = 'map';
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(taskButton(), null);
    state.mode = 'list';
    await showTasks();
    assert.equal(taskWords(), 'Testing');
    assert.deepEqual(rowIds(), ['group:skills', 'item:a11y', 'item:tp']);
    await pickTask('All items');
  } finally {
    setRenderer(() => {});
  }
});

test('a link to a row the task hides clears the task, so the row opens', async () => {
  const { arrival } = await import('../../src/kitden/web/static/js/store.js');
  try {
    await showTasks();
    await pickTask('Docs');
    selected.length = 0;
    state.selected = { kind: 'plugin', name: 'superpowers@demo-market' };
    arrival.pending = true;
    main.replaceChildren();
    renderLibrary(main);
    assert.deepEqual(selected, ['item:p2']);
    assert.equal(taskWords(), 'Task');
    // A link to a row the task shows keeps it.
    await pickTask('Docs');
    state.selected = { kind: 'skill', name: 'write-docs' };
    arrival.pending = true;
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(selected.at(-1), 'item:wd');
    assert.equal(taskWords(), 'Docs');
    await pickTask('All items');
  } finally {
    state.selected = null;
    setRenderer(() => {});
  }
});

// After Back or Forward across a project change, the new project's map can be in before its rows.
// A skill's open Details follow once both are in, so they are drawn with its Tasks.
test("a skill's Details follow a project change once its rows are in, so they keep Tasks", async () => {
  const { listSkill } = await import('../../src/kitden/web/static/js/library.js');
  const { panelState } = await import('../../src/kitden/web/static/js/panel.js');
  const skills = { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
    { id: 'tp', name: 'test-plan', kind: 'skill', by: { claude_code: 'on' }, through: {}, items: {}, here: {}, source: 'Your skills', technical: {} },
  ] };
  const map = { ...MAP, groups: [...MAP.groups, skills] };
  const before = globalThis.fetch;
  // What the List could draw Tasks from at each Details draw.
  const drawn = [];
  onLibrarySelect((id, how) => { selected.push(id); hows.push(how); drawn.push(Boolean(listSkill(id))); });
  try {
    await showTasks();
    data.libraryMap = map;
    selected.length = 0;
    hows.length = 0;
    rowOf('item:tp').listeners.click[0]({ target: rowOf('item:tp') });
    pages['#drawer'].classList.add('open');
    panelState.current = { type: 'library', id: 'item:tp' };
    drawn.length = 0;
    // Project atlas: its map is in at once, its rows come later.
    let answer = null;
    globalThis.fetch = (url) => {
      if (!String(url).startsWith('/api/library-list')) return before(url);
      return new Promise((done) => { answer = () => done({ ok: true, status: 200, json: async () => TASK_LIST }); });
    };
    Object.assign(state, { project: 'a' });
    data.scope.libraryMap = 'a';
    main.replaceChildren();
    renderLibrary(main);
    assert.deepEqual(drawn, [], 'Details wait for the rows');
    answer();
    await flush();
    assert.deepEqual([selected.at(-1), hows.at(-1)], ['item:tp', { follow: true }]);
    assert.deepEqual(drawn, [true]);
  } finally {
    globalThis.fetch = before;
    onLibrarySelect((id, how) => { selected.push(id); hows.push(how); });
    Object.assign(state, { project: '' });
    data.libraryMap = MAP;
    data.scope.libraryMap = '';
    pages['#drawer'].classList.remove('open');
    panelState.current = null;
    setRenderer(() => {});
  }
});

// The Kit draft in the List (kit-draft.js): the plan's ten example skills in project a, Codex the
// only client shown. Each skill's map entry names Codex's copy; skill-creator is built in.
const { draftOf, draftPicks, dropDraft, holdDraft, KIT_PACE, KIT_ROW_MS, kitMs, stackDrops } = await import('../../src/kitden/web/static/js/kit-draft.js');
const { loadLibraryMap } = await import('../../src/kitden/web/static/js/store.js');
const EXAMPLE = [
  ['frontend-design', ['ui-design']], ['a11y-check', ['ui-design', 'testing']], ['ui-review', ['ui-design', 'code-review']],
  ['design-tokens', ['ui-design']], ['pr-review', ['code-review']], ['test-plan', ['testing']], ['webapp-testing', ['testing']],
  ['write-docs', ['docs']], ['changelog', ['docs', 'automation']],
];
const CODEX_ONLY = [{ id: 'codex', name: 'Codex', mark: 'codex', hidden: false, note: null }];
const kitSkill = (name, tasks, fields = {}) => item(`r-${name}`, 'skill', name, { claude_code: cell('none'), codex: cell('on'), cursor: cell('none') }, { source: 'Your skills', tasks, ...fields });
function kitList({ columns = CODEX_ONLY, more = [] } = {}) {
  return {
    columns, attention: 0, missing: true, notes: [],
    groups: [
      { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [...EXAMPLE.map(([name, tasks]) => kitSkill(name, tasks)), ...more] },
      { key: 'built_in_codex', name: 'Built into Codex', icon: 'package-open', kind: 'built_in', items: [kitSkill('skill-creator', [], { source: 'Built into Codex' })] },
    ],
  };
}
const mapped = (id, name, kit) => ({ id, name, kind: 'skill', by: { codex: 'on' }, through: {}, items: { codex: [`c-${name}`] }, here: {}, source: 'Your skills', technical: {}, kit });
// `why`: a skill's copy the server no longer lets go in, with its reason (still in `items`).
function kitMap({ without = [], more = [], why = {} } = {}) {
  const items = EXAMPLE.filter(([name]) => !without.includes(name)).map(([name]) => mapped(`r-${name}`, name, { codex: why[name] ? { why: why[name] } : { id: `c-${name}` } }));
  return { clients: MAP.clients, skill_rules: {}, groups: [
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [...items, ...more] },
    { key: 'built_in_codex', name: 'Built into Codex', icon: 'package-open', kind: 'built_in', items: [mapped('r-skill-creator', 'skill-creator', { codex: { why: 'Built into Codex' } })] },
  ] };
}
let renders = 0;
async function showKit({ list = kitList(), map = kitMap(), project = 'a' } = {}) {
  setRenderer(() => { renders += 1; main.replaceChildren(); renderLibrary(main); });
  tick(5);
  await showList({ list, project });
  answers['/api/library-map'] = map;
  await loadLibraryMap();
  main.replaceChildren();
  renderLibrary(main);
  asked.length = 0;
}
// The Kit's action, in the toolbar with a task on; else none.
const slot = () => walk(main).find((n) => ['kit:add', 'kit:choose'].includes(n.dataset.focus));
const kitButton = (name) => walk(main).find((n) => n.classList.contains('kit-pick') && n.parentNode === walk(rowOf(`item:r-${name}`)).find((m) => m.classList.contains('tg-name')));
const press = async (n) => { n.listeners.click[0]({ target: n }); await flush(); };
const kitLineNode = () => walk(main).find((n) => n.classList.contains('kit-line')) || null;
// Kit · N as it reads: the words, then the number (a number rolling out is hidden from a reader).
const kitCount = () => {
  const toggle = node(main, 'kit:line');
  return toggle ? walk(toggle).filter((n) => n.getAttribute('aria-hidden') !== 'true').map((n) => n.textContent).join('') : null;
};
// The icons a node draws, by name.
const icons = (n) => walk(n).filter((m) => m.tagName === 'svg').map((m) => m.dataset.icon);
const picked = () => draftPicks().map((pick) => pick.name);
async function endKit() {
  dropDraft();
  await showKit();
  await pickTask('All items');
  setRenderer(() => {});
}
// The page's focus lookup by `data-focus` (focusKit), on the fake DOM; the returned function puts
// the plain one back.
function lookUpFocus() {
  const find = document.querySelector;
  document.querySelector = (selector) => {
    const key = /data-focus="([^"]+)"/.exec(selector)?.[1];
    return key ? walk(main).find((n) => n.dataset.focus === key) || null : find(selector);
  };
  return () => { document.querySelector = find; };
}
const focusedKey = () => document.activeElement && document.activeElement.dataset.focus;

test('the idle List shows nothing of the Kit: no action and no row has a Kit button', async () => {
  try {
    await showKit();
    assert.equal(slot(), undefined);
    assert.equal(walk(main).some((n) => n.classList.contains('kit-pick')), false);
    assert.equal(kitLineNode(), null);
  } finally {
    await endKit();
  }
});

test('with a task on the bulk action stands right after Task; the head stays as it is', async () => {
  const head = () => main.children[0].children.at(-1);
  const keys = () => walk(head()).map((n) => n.dataset.focus).filter(Boolean);
  const after = () => {
    const bar = walk(main).find((n) => n.classList.contains('toolbar'));
    return bar.children[bar.children.findIndex((n) => n.classList.contains('task-pick')) + 1] || null;
  };
  try {
    await showKit();
    const was = keys();
    assert.ok(was.includes('add:plugins'));
    await pickTask('UI & design');
    assert.equal(after().dataset.focus, 'kit:add');
    assert.equal(after().textContent, 'Add 4 to Kit');
    assert.deepEqual(keys(), was);
    // Several clients and none chosen: Choose project and client… stands there.
    dropDraft();
    await showKit({ list: kitList({ columns: COLUMNS }) });
    await pickTask('Testing');
    assert.deepEqual([after().dataset.focus, after().textContent], ['kit:choose', 'Choose project and client…']);
    // No task: no action, the head as it always was.
    await pickTask('All items');
    assert.equal(slot(), undefined);
    assert.deepEqual(keys(), was);
  } finally {
    await endKit();
  }
});

test('the plan example: UI & design adds 4, Testing adds 2 more, again adds nothing; no request', async () => {
  try {
    await showKit();
    await pickTask('UI & design');
    assert.equal(slot().textContent, 'Add 4 to Kit');
    assert.deepEqual(texts(kitLineNode()), ['From atlas · Codex']);
    assert.equal(kitButton('a11y-check').getAttribute('aria-label'), 'Add a11y-check to Kit');
    renders = 0;
    await press(slot());
    // One update and no request: nothing is installed, applied or exported.
    assert.equal(renders, 1);
    assert.deepEqual(asked, []);
    assert.deepEqual(picked(), ['frontend-design', 'a11y-check', 'ui-review', 'design-tokens']);
    assert.equal(slot().textContent, 'All added');
    assert.equal(kitCount(), 'Kit · 4');
    assert.ok(texts(kitLineNode()).some((t) => t.includes('Codex')));
    await pickTask('Testing');
    assert.deepEqual(rowIds(), ['group:skills', 'item:r-a11y-check', 'item:r-test-plan', 'item:r-webapp-testing']);
    assert.equal(kitButton('a11y-check').getAttribute('aria-label'), 'Remove a11y-check from Kit');
    assert.equal(kitButton('a11y-check').getAttribute('aria-pressed'), 'true');
    assert.equal(slot().textContent, 'Add 2 more');
    await press(slot());
    assert.equal(picked().length, 6);
    assert.equal(slot().textContent, 'All added');
    await press(slot());
    assert.equal(picked().length, 6);
    assert.deepEqual(asked, []);
    // A task with only the built-in: nothing to add, and the skipped row says why.
    await pickTask('Other');
    assert.equal(slot().textContent, 'No skills to add');
    const skipped = walk(main).find((n) => n.classList.contains('kit-skipped'));
    assert.deepEqual(texts(skipped), ['1 skipped', 'skill-creator · Built into Codex']);
  } finally {
    await endKit();
  }
});

test('with a task on and a known place the Kit line stands before the first pick, saying only where from', async () => {
  try {
    await showKit();
    await pickTask('Testing');
    assert.deepEqual(texts(kitLineNode()), ['From atlas · Codex']);
    assert.equal(node(main, 'kit:line'), null);
    assert.equal(node(main, 'kit:review'), null);
    await press(kitButton('test-plan'));
    assert.deepEqual(texts(kitLineNode()), ['Kit · ', '1', 'atlas · Codex', 'Review Kit']);
    // The last removal brings the place back, in the same line.
    await press(kitButton('test-plan'));
    assert.deepEqual(texts(kitLineNode()), ['From atlas · Codex']);
    // No task: no line.
    await pickTask('All items');
    assert.equal(kitLineNode(), null);
    // Several clients and none chosen: the place is not known, no line.
    dropDraft();
    await showKit({ list: kitList({ columns: COLUMNS }) });
    await pickTask('Testing');
    assert.equal(kitLineNode(), null);
  } finally {
    await endKit();
  }
});

test('the Kit builder draws no folder: a stack of layers beside Kit · N, a plus over two layers to add', async () => {
  const stack = () => walk(node(main, 'kit:line')).find((n) => n.dataset.icon === 'layers');
  // Every icon of the Kit builder: its action, its line, the rows' buttons and the client's mark.
  const kitIcons = () => walk(main).filter((n) => n === slot() || n.classList.contains('kit-line') || n.classList.contains('kit-pick') || n.dataset.focus === 'kit:client').flatMap(icons);
  try {
    await showKit();
    await pickTask('Testing');
    assert.deepEqual(icons(slot()), ['stack-add']);
    assert.deepEqual(icons(kitButton('test-plan')), ['stack-add', 'check']);
    await press(kitButton('test-plan'));
    // Picked, the row's button shows the tick (the add glyph stays, hidden, for the motion).
    assert.ok(kitButton('test-plan').classList.contains('on'));
    assert.deepEqual(icons(kitButton('test-plan')), ['stack-add', 'check']);
    assert.deepEqual(icons(node(main, 'kit:line')), ['layers', 'chevron-down']);
    // The layers above the count are dim: one pick lights the top one, two two, three all.
    assert.equal(stack().dataset.n, '1');
    await press(kitButton('webapp-testing'));
    assert.equal(stack().dataset.n, '2');
    await press(slot());
    assert.equal(kitCount(), 'Kit · 3');
    assert.equal(stack().dataset.n, '3');
    assert.equal(kitIcons().some((name) => name.startsWith('folder')), false);
    // The Kit's client in a List of several clients carries the stack too.
    dropDraft();
    await showKit({ list: kitList({ columns: COLUMNS }) });
    holdDraft('a', 'codex');
    await pickTask('Testing');
    assert.equal(icons(node(grid().children[0], 'kit:client')).at(-1), 'layers');
    assert.equal(kitIcons().some((name) => name.startsWith('folder')), false);
  } finally {
    await endKit();
  }
});

test('the Kit\'s stack drops a sheet only on an add that went in, never under reduced motion', () => {
  // An add from a row, by keys or from Details, and a bulk add of several: one drop.
  assert.equal(stackDrops([], ['a'], false), true);
  assert.equal(stackDrops(['a'], ['a', 'b'], false), true);
  assert.equal(stackDrops(['a'], ['a', 'b', 'c', 'd', 'e'], false), true);
  // A removal, Clear Kit, a redraw and a refused add (the picks as they were): none.
  assert.equal(stackDrops(['a', 'b'], ['a'], false), false);
  assert.equal(stackDrops(['a', 'b'], [], false), false);
  assert.equal(stackDrops(['a', 'b'], ['a', 'b'], false), false);
  // Reduced motion: none.
  assert.equal(stackDrops(['a'], ['a', 'b'], true), false);
  assert.equal(stackDrops([], ['a', 'b'], true), false);
  // The pace: every time of the stack's cue is its base time divided by one constant.
  assert.equal(KIT_PACE, 0.33);
  assert.equal(Math.round(kitMs(320)), 970);
  // The rows' ticks are not paced: all start at the press and are drawn within 200 ms.
  assert.equal(KIT_ROW_MS, 200);
});

test('the note on where an Add goes shows only with a "+" in sight', async () => {
  const notes = () => walk(main).filter((n) => n.classList.contains('group-note')).map((n) => n.textContent);
  try {
    await showKit();
    assert.deepEqual(notes(), []);
    // One "+" in a shown cell brings it back.
    const plus = cell('none', { add: add({ action: 'skill.install', skill: 'fresh' }) });
    const more = [kitSkill('fresh', ['testing'], { cells: { claude_code: cell('none'), codex: plus, cursor: cell('none') } })];
    await showKit({ list: kitList({ more }) });
    assert.deepEqual(notes(), ['Adding puts an item in all projects.']);
  } finally {
    await endKit();
  }
});

test('no scope line while a Kit is built', async () => {
  const notes = () => walk(main).filter((n) => n.classList.contains('group-note')).map((n) => n.textContent);
  const plus = cell('none', { add: add({ action: 'skill.install', skill: 'fresh' }) });
  const more = [kitSkill('fresh', ['testing'], { cells: { claude_code: cell('none'), codex: plus, cursor: cell('none') } })];
  try {
    await showKit({ list: kitList({ more }) });
    assert.deepEqual(notes(), ['Adding puts an item in all projects.']);
    await pickTask('Testing');
    assert.deepEqual(notes(), []);
    await pickTask('All skills');
    assert.deepEqual(notes(), []);
    await pickTask('Testing');
    await press(kitButton('test-plan'));
    await pickTask('All items');
    assert.equal(kitCount(), 'Kit · 1');
    assert.deepEqual(notes(), []);
  } finally {
    await endKit();
  }
});

// Use {Client}: the task's skills are on in another client only.
const { kitOffers } = await import('../../src/kitden/web/static/js/kit-draft.js');
const ALL3 = ['claude_code', 'codex', 'cursor'];
const onIn = (name, on, tasks = ['ui-design'], fields = {}) => item(`r-${name}`, 'skill', name, Object.fromEntries(ALL3.map((id) => [id, cell(on.includes(id) ? 'on' : 'none')])), { source: 'Your skills', tasks, ...fields });
const mappedIn = (name, on) => mapped(`r-${name}`, name, Object.fromEntries(on.map((id) => [id, { id: `${id}-${name}` }])));
const offerList = (items, columns = COLUMNS) => ({ columns, attention: 0, missing: true, notes: [], groups: [{ key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items }] });
const offerMap = (items) => ({ clients: MAP.clients, skill_rules: {}, groups: [{ key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items }] });

test('kitOffers names the other clients that have a skill to add', () => {
  const offers = (rows) => kitOffers(offerList(rows.map(([name, on, fields]) => onIn(name, on, ['ui-design'], fields))), offerMap(rows.map(([name, on]) => mappedIn(name, on))), ALL3, 'claude_code');
  assert.deepEqual(offers([['ui-polish', ['cursor']]]), ['cursor']);
  assert.deepEqual(offers([['code-review', ['codex', 'cursor']]]), ['codex', 'cursor']);
  assert.deepEqual(offers([['mine', ['claude_code']]]), []);
  assert.deepEqual(offers([['twin', ['cursor'], { same_name: true }]]), []);
  // Past the Kit's limit it is still an offer.
  assert.deepEqual(offers(Array.from({ length: 51 }, (_, at) => [`many-${at}`, ['cursor']])), ['cursor']);
});

test('the place line offers Use Cursor only before the first pick', async () => {
  const uses = () => walk(main).filter((n) => (n.dataset.focus || '').startsWith('kit:use:'));
  const show = async (on, columns = COLUMNS) => {
    holdDraft('a', 'claude_code');
    await showKit({ list: offerList([onIn('ui-polish', on)], columns), map: offerMap([mappedIn('ui-polish', on)]) });
    await pickTask('UI & design');
  };
  try {
    await show(['cursor']);
    assert.equal(slot().textContent, 'No skills to add');
    assert.deepEqual(uses().map((n) => [n.textContent, n.dataset.focus]), [['Use Cursor', 'kit:use:cursor']]);
    assert.ok(kitLineNode().contains(uses()[0]));
    assert.deepEqual(texts(kitLineNode()), ['From atlas · Claude Code', 'Use Cursor']);
    // One pick in the draft: none.
    draftOf().session.addMany([{ id: 'claude_code-other', kind: 'skill', name: 'other' }]);
    await flush();
    assert.deepEqual(uses(), []);
    draftOf().session.clear();
    await flush();
    assert.equal(uses().length, 1);
    // Cursor's column hidden: none.
    dropDraft();
    await show(['cursor'], COLUMNS.map((c) => (c.id === 'cursor' ? { ...c, hidden: true } : c)));
    assert.deepEqual(uses(), []);
    // The task's skill on in Claude Code too: none.
    dropDraft();
    await show(['claude_code', 'cursor']);
    assert.equal(slot().textContent, 'Add 1 to Kit');
    assert.deepEqual(uses(), []);
  } finally {
    await endKit();
  }
});

test('Use Cursor says the place, and the limit when the task holds more than a Kit', async () => {
  const names = Array.from({ length: 51 }, (_, at) => `many-${at}`);
  const wait = () => new Promise((done) => setTimeout(done, 5));
  try {
    holdDraft('a', 'claude_code');
    await showKit({ list: offerList(names.map((name) => onIn(name, ['cursor']))), map: offerMap(names.map((name) => mappedIn(name, ['cursor']))) });
    await pickTask('UI & design');
    pages['#said'].textContent = '';
    await press(node(main, 'kit:use:cursor'));
    await flush();
    await wait();
    assert.equal(draftOf().client, 'cursor');
    assert.equal(slot().getAttribute('aria-disabled'), 'true');
    assert.equal(pages['#said'].textContent, 'From atlas · Cursor. 0 selected. Choose up to 50 more.');
  } finally {
    pages['#said'].textContent = '';
    await endKit();
  }
});

test('All skills adds 9 of 10: the built-in is left out and said in the skipped summary', async () => {
  try {
    await showKit();
    await pickTask('All skills');
    assert.equal(slot().textContent, 'Add 9 to Kit');
    assert.equal(kitButton('skill-creator'), undefined);
    assert.ok(texts(walk(main).find((n) => n.classList.contains('kit-skipped'))).includes('1 skipped'));
    await press(slot());
    assert.equal(picked().length, 9);
    assert.ok(!picked().includes('skill-creator'));
  } finally {
    await endKit();
  }
});

test('mixed rows: only an exact, eligible copy gets a button; a same-name skill and an off one are skipped', async () => {
  const more = [
    kitSkill('twin', ['testing'], { same_name: true }),
    kitSkill('sleepy', ['testing'], { cells: { claude_code: cell('none'), codex: cell('off'), cursor: cell('none') } }),
  ];
  const map = kitMap({ more: [mapped('r-twin', 'twin', { codex: { id: 'c-twin' } }), mapped('r-sleepy', 'sleepy', { codex: { why: 'Turned off here' } })] });
  try {
    await showKit({ list: kitList({ more }), map });
    await pickTask('Testing');
    assert.equal(slot().textContent, 'Add 3 to Kit');
    assert.equal(kitButton('twin'), undefined);
    assert.equal(kitButton('sleepy'), undefined);
    const skipped = walk(main).find((n) => n.classList.contains('kit-skipped'));
    assert.deepEqual(texts(skipped), ['2 skipped', 'twin · Another source has a skill with this name', 'sleepy · Turned off here']);
    await press(slot());
    assert.deepEqual(picked(), ['a11y-check', 'test-plan', 'webapp-testing']);
  } finally {
    await endKit();
  }
});

test('a folded group still counts: its skills are added', async () => {
  try {
    await showKit();
    await pickTask('UI & design');
    rowOf('group:skills').listeners.click[0]({ target: rowOf('group:skills') });
    main.replaceChildren();
    renderLibrary(main);
    assert.deepEqual(rowIds(), ['group:skills']);
    assert.equal(slot().textContent, 'Add 4 to Kit');
    await press(slot());
    assert.equal(picked().length, 4);
    rowOf('group:skills').listeners.click[0]({ target: rowOf('group:skills') });
  } finally {
    await endKit();
  }
});

test('a row button toggles its own id only; a double click picks and unpicks it', async () => {
  try {
    await showKit();
    await pickTask('Testing');
    await press(kitButton('test-plan'));
    assert.deepEqual(picked(), ['test-plan']);
    assert.equal(kitButton('test-plan').getAttribute('aria-label'), 'Remove test-plan from Kit');
    await press(kitButton('webapp-testing'));
    await press(kitButton('test-plan'));
    await press(kitButton('test-plan'));
    assert.deepEqual(picked(), ['webapp-testing', 'test-plan']);
    assert.deepEqual(asked, []);
  } finally {
    await endKit();
  }
});

test('the 50 limit: exactly 50 is taken; 48 + 3 adds none and says the room; a row add at 50 does nothing', async () => {
  const many = (n) => Array.from({ length: n }, (_, at) => kitSkill(`extra-${at}`, ['automation']));
  const manyMapped = (n) => Array.from({ length: n }, (_, at) => mapped(`r-extra-${at}`, `extra-${at}`, { codex: { id: `c-extra-${at}` } }));
  const removeFromLine = async (id) => {
    if (node(main, 'kit:line').getAttribute('aria-expanded') !== 'true') await press(node(main, 'kit:line'));
    await press(node(main, `kit:remove:${id}`));
  };
  try {
    await showKit({ list: kitList({ more: many(49) }), map: kitMap({ more: manyMapped(49) }) });
    // Automation: changelog and the 49 extras, exactly 50.
    await pickTask('Automation');
    assert.equal(slot().textContent, 'Add 50 to Kit');
    await press(slot());
    assert.equal(picked().length, 50);
    // The room words come with the add that brings them, said once.
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(pages['#said'].textContent, '50 skills added to the Kit. 50 selected, the most a Kit holds.');
    pages['#said'].textContent = '';
    await pickTask('Testing');
    // The room left is said in the Kit line's own row, so no row moves for it.
    assert.ok(texts(kitLineNode()).includes('50 selected, the most a Kit holds.'));
    assert.equal(walk(main).filter((n) => n.classList.contains('kit-room')).length, 1);
    // The room words come first, where the place stood, so their start always shows; the title
    // holds them and the place in full. They are said once as they appear.
    const place = walk(kitLineNode()).find((n) => n.classList.contains('kit-place'));
    assert.ok(place.children[0].classList.contains('kit-room'));
    assert.equal(place.title, `50 selected, the most a Kit holds. ${place.children[1].textContent}`);
    assert.ok(place.children[1].textContent.includes('Codex'));
    main.replaceChildren();
    renderLibrary(main);
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(pages['#said'].textContent, '');
    assert.equal(kitButton('test-plan').getAttribute('aria-disabled'), 'true');
    await press(kitButton('test-plan'));
    assert.equal(picked().length, 50);
    // Removals work at the limit; then one row add fits.
    await removeFromLine('c-extra-0');
    await press(kitButton('test-plan'));
    assert.equal(picked().length, 50);
    await removeFromLine('c-test-plan');
    await removeFromLine('c-extra-1');
    assert.equal(picked().length, 48);
    // 48 + 3 is past the limit: none is added, and the room is said.
    assert.equal(slot().textContent, 'Add 3 to Kit');
    assert.ok(texts(kitLineNode()).includes('48 selected. Choose up to 2 more.'));
    await press(slot());
    assert.equal(picked().length, 48);
    await press(kitButton('a11y-check'));
    await removeFromLine('c-extra-2');
    // 48 + 2: exactly 50.
    assert.equal(slot().textContent, 'Add 2 more');
    await press(slot());
    assert.equal(picked().length, 50);
  } finally {
    await endKit();
  }
});

test('an add while a search is pending does nothing; it works once the List of that search is in', async () => {
  try {
    await showKit();
    await pickTask('Testing');
    const stale = slot();
    const row = kitButton('test-plan');
    // The person typed: the List on screen is the last search's.
    state.q = 'web';
    await press(stale);
    await press(row);
    assert.deepEqual(picked(), []);
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(slot().getAttribute('aria-disabled'), 'true');
    assert.equal(kitButton('test-plan').getAttribute('aria-disabled'), 'true');
    // Its rows come in: adds work again.
    const found = kitList();
    found.groups = [{ ...found.groups[0], items: found.groups[0].items.filter((i) => i.name.includes('web')) }];
    answers['/api/library-list'] = found;
    await loadLibrary();
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(slot().textContent, 'Add 1 to Kit');
    await press(slot());
    assert.deepEqual(picked(), ['webapp-testing']);
  } finally {
    state.q = '';
    await endKit();
  }
});

test('the Kit line lists every pick, removes one, Clear Kit keeps the task, the last remove hides it', async () => {
  const plain = lookUpFocus();
  try {
    await showKit();
    await pickTask('UI & design');
    await press(slot());
    await pickTask('Testing');
    await press(node(main, 'kit:line'));
    assert.equal(node(main, 'kit:line').getAttribute('aria-expanded'), 'true');
    // All picks, those the task hides too, each with its spoken remove.
    const chips = () => walk(kitLineNode()).filter((n) => n.classList.contains('kit-chip')).map((n) => texts(n)[0]);
    assert.deepEqual(chips(), ['frontend-design', 'a11y-check', 'ui-review', 'design-tokens']);
    assert.equal(node(main, 'kit:remove:c-ui-review').getAttribute('aria-label'), 'Remove ui-review from Kit');
    await press(node(main, 'kit:remove:c-ui-review'));
    assert.deepEqual(chips(), ['frontend-design', 'a11y-check', 'design-tokens']);
    assert.equal(kitCount(), 'Kit · 3');
    // Escape on the line closes the list, from Kit · N too; with the list shut it does nothing.
    const escape = () => kitLineNode().listeners.keydown[0]({ key: 'Escape', preventDefault() {} });
    escape();
    await flush();
    assert.equal(node(main, 'kit:line').getAttribute('aria-expanded'), 'false');
    escape();
    await flush();
    assert.equal(node(main, 'kit:line').getAttribute('aria-expanded'), 'false');
    await press(node(main, 'kit:line'));
    await press(node(main, 'kit:clear'));
    assert.deepEqual(picked(), []);
    assert.deepEqual(texts(kitLineNode()), ['From atlas · Codex']);
    assert.equal(taskWords(), 'Testing');
    // Clearing the task keeps the picks; the line stays in the mixed List.
    await press(kitButton('test-plan'));
    await pickTask('All items');
    assert.deepEqual(picked(), ['test-plan']);
    assert.equal(kitCount(), 'Kit · 1');
    await press(node(main, 'kit:line'));
    await press(node(main, 'kit:remove:c-test-plan'));
    assert.equal(kitLineNode(), null);
    // No Kit action with no task on: focus goes to the Task menu.
    assert.equal(focusedKey(), 'filter:task');
  } finally {
    plain();
    await endKit();
  }
});

test('the bulk change is said once', async () => {
  const said = pages['#said'];
  try {
    await showKit();
    await pickTask('UI & design');
    said.textContent = '';
    await press(slot());
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(said.textContent, '4 skills added to the Kit');
  } finally {
    await endKit();
  }
});

test('Details, Differences and the Map keep the draft; the line comes back on Installed', async () => {
  try {
    await showKit();
    await pickTask('UI & design');
    await press(slot());
    rowOf('item:r-ui-review').listeners.click[0]({ target: rowOf('item:r-ui-review') });
    await showKit({ list: { ...kitList(), groups: kitList().groups } });
    assert.equal(picked().length, 4);
    await showList({ show: 'diff', list: kitList(), project: 'a' });
    assert.equal(kitLineNode(), null);
    state.mode = 'map';
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(kitLineNode(), null);
    assert.equal(slot(), undefined);
    state.mode = 'list';
    await showKit();
    assert.equal(kitCount(), 'Kit · 4');
  } finally {
    state.mode = 'list';
    await endKit();
  }
});

test('a scan that drops a picked skill keeps the pick and flags it', async () => {
  try {
    await showKit();
    await pickTask('Testing');
    await press(slot());
    await showKit({ map: kitMap({ without: ['test-plan'] }) });
    assert.equal(picked().length, 3);
    await press(node(main, 'kit:line'));
    const gone = walk(kitLineNode()).filter((n) => n.classList.contains('gone')).map((n) => texts(n));
    assert.deepEqual(gone, [['test-plan', 'Not installed']]);
  } finally {
    await endKit();
  }
});

test('a pick a scan turned off stays on the line with its reason, and Review Kit waits until it is removed', async () => {
  const chips = () => walk(kitLineNode()).filter((n) => n.classList.contains('kit-chip')).map((n) => texts(n));
  try {
    await showKit();
    await pickTask('Testing');
    await press(slot());
    assert.equal(node(main, 'kit:review').textContent, 'Review Kit');
    // The same copy, read again, is turned off: kept, said, and not sent.
    await showKit({ map: kitMap({ why: { 'test-plan': 'Turned off here' } }) });
    assert.equal(picked().length, 3);
    assert.equal(Boolean(node(main, 'kit:review')), false, 'no Review Kit');
    await press(node(main, 'kit:line'));
    assert.deepEqual(chips(), [['a11y-check'], ['test-plan', 'Turned off here'], ['webapp-testing']]);
    await press(node(main, 'kit:remove:c-test-plan'));
    assert.deepEqual(picked(), ['a11y-check', 'webapp-testing']);
    assert.equal(node(main, 'kit:review').textContent, 'Review Kit');
  } finally {
    await endKit();
  }
});

test('a pick that no longer fits is named on the line where Review Kit stood, said once, with the list shut', async () => {
  const said = pages['#said'];
  const out = () => walk(kitLineNode()).find((n) => n.classList.contains('kit-out')) || null;
  try {
    await showKit();
    await pickTask('Testing');
    await press(slot());
    assert.equal(out(), null);
    said.textContent = '';
    await showKit({ map: kitMap({ why: { 'test-plan': 'Turned off here' } }) });
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(node(main, 'kit:line').getAttribute('aria-expanded'), 'false');
    assert.equal(out().textContent, 'test-plan · Turned off here');
    assert.equal(out().parentNode, kitLineNode());
    assert.equal(said.textContent, 'test-plan · Turned off here');
    // Drawn again with the same pick out: not said again.
    said.textContent = '';
    main.replaceChildren();
    renderLibrary(main);
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(said.textContent, '');
    // Drawn while a read runs (no map yet): the pick stays named and is not said again.
    tick(5);
    freshness.reloadStartedAt = performance.now();
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.equal(out().textContent, 'test-plan · Turned off here');
    assert.equal(node(main, 'kit:review'), null);
    await loadLibraryMap();
    main.replaceChildren();
    renderLibrary(main);
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(said.textContent, '');
    // Several: the first, and how many more.
    await showKit({ map: kitMap({ why: { 'test-plan': 'Turned off here', 'webapp-testing': 'Turned off here' }, without: ['a11y-check'] }) });
    assert.equal(out().textContent, 'a11y-check · Not installed and 2 more');
    // All fit again: Review Kit is back in its place.
    await showKit();
    assert.equal(out(), null);
    assert.equal(node(main, 'kit:review').textContent, 'Review Kit');
  } finally {
    await endKit();
  }
});

test('a same-name skill added from its Details is not counted as skipped', async () => {
  const { kitDetails } = await import('../../src/kitden/web/static/js/library.js');
  const more = [kitSkill('twin', ['testing'], { same_name: true })];
  const map = kitMap({ more: [mapped('r-twin', 'twin', { codex: { id: 'c-twin' } })] });
  const skipped = () => texts(walk(main).find((n) => n.classList.contains('kit-skipped')) || element('DIV'));
  try {
    await showKit({ list: kitList({ more }), map });
    await pickTask('Testing');
    assert.deepEqual(skipped(), ['1 skipped', 'twin · Another source has a skill with this name']);
    await press(walk(kitDetails('item:r-twin')).find((n) => n.tagName === 'BUTTON'));
    assert.deepEqual(picked(), ['twin']);
    assert.deepEqual(skipped(), []);
  } finally {
    await endKit();
  }
});

test('several clients: the slot asks for the client only; Cancel changes nothing; the choice is marked', async () => {
  const list = kitList({ columns: COLUMNS });
  const drawer = pages['#drawer'];
  const plain = lookUpFocus();
  try {
    await showKit({ list });
    await pickTask('UI & design');
    assert.equal(slot().textContent, 'Choose project and client…');
    assert.equal(walk(main).some((n) => n.classList.contains('kit-pick')), false);
    await press(slot());
    // The project is picked already: only the client is asked.
    assert.equal(walk(drawer).some((n) => n.dataset.focus === 'kit-where'), false);
    const choice = (label) => walk(drawer).find((n) => n.tagName === 'BUTTON' && n.textContent === label);
    assert.ok(choice('Claude Code') && choice('Codex') && choice('Cursor'));
    await press(choice('Cancel'));
    assert.equal(slot().textContent, 'Choose project and client…');
    await press(slot());
    // Choose waits until a client is picked.
    assert.equal(choice('Choose').getAttribute('aria-disabled'), 'true');
    await press(choice('Choose'));
    assert.equal(slot().textContent, 'Choose project and client…');
    await press(choice('Codex'));
    await press(choice('Choose'));
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(slot().textContent, 'Add 4 to Kit');
    // The chosen client's column says so, and changes it.
    const head = grid().children[0];
    const mark = node(head, 'kit:client');
    assert.ok(mark && head.children[2].contains(mark));
    assert.equal(mark.getAttribute('aria-label'), "Change the Kit's client");
    await press(slot());
    // Another client with picks: the question first; Cancel keeps all.
    await press(mark);
    await press(choice('Cursor'));
    await press(choice('Choose'));
    assert.ok(texts(kitLineNode()).includes('Clear this Kit and switch?'));
    await press(node(main, 'kit:cancel'));
    assert.equal(picked().length, 4);
    assert.equal(focusedKey(), 'kit:line');
    await press(node(grid().children[0], 'kit:client'));
    await press(choice('Cursor'));
    await press(choice('Choose'));
    await press(node(main, 'kit:switch'));
    assert.deepEqual(picked(), []);
    assert.ok(node(grid().children[0].children[3], 'kit:client'));
    assert.equal(document.activeElement, slot());
  } finally {
    plain();
    drawer.replaceChildren();
    await endKit();
  }
});

test("hiding the Kit's client asks first; Cancel keeps the column and the picks", async () => {
  const list = kitList({ columns: COLUMNS });
  const plain = lookUpFocus();
  try {
    // A store that keeps the choice, as a browser's does.
    const kept = new Map();
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    await showKit({ list });
    await pickTask('UI & design');
    await press(slot());
    await press(walk(pages['#drawer']).find((n) => n.tagName === 'BUTTON' && n.textContent === 'Codex'));
    await press(walk(pages['#drawer']).find((n) => n.tagName === 'BUTTON' && n.textContent === 'Choose'));
    main.replaceChildren();
    renderLibrary(main);
    await press(slot());
    asked.length = 0;
    await press(node(main, 'hide:codex'));
    assert.ok(texts(kitLineNode()).includes('Clear this Kit and switch?'));
    assert.deepEqual(asked, []);
    await press(node(main, 'kit:cancel'));
    assert.equal(picked().length, 4);
    assert.equal(focusedKey(), 'kit:line');
    await press(node(main, 'hide:codex'));
    await press(node(main, 'kit:switch'));
    assert.deepEqual(picked(), []);
    assert.ok(asked.some((url) => url.startsWith('/api/library-list')));
    assert.equal(document.activeElement, slot());
  } finally {
    plain();
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    pages['#drawer'].replaceChildren();
    await endKit();
  }
});

test('Choose project and client… shows the client again when the List hides it', async () => {
  const drawer = pages['#drawer'];
  const choice = (label) => walk(drawer).find((n) => n.tagName === 'BUTTON' && n.textContent === label);
  const kept = new Map();
  try {
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    setHidden(['claude_code']);
    await showKit({ list: kitList({ columns: COLUMNS.map((c) => ({ ...c, hidden: c.id === 'claude_code' })) }) });
    await pickTask('UI & design');
    await press(slot());
    await press(choice('Claude Code'));
    await press(choice('Choose'));
    assert.deepEqual(hiddenClients(), []);
    assert.equal(draftOf().client, 'claude_code');
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    drawer.replaceChildren();
    await endKit();
  }
});

test('another project with picks asks first; Cancel goes back to the old one', async () => {
  const projects = [{ id: 'a', path: '/home/work/atlas' }, { id: 'b', path: '/home/work/web' }];
  const plain = lookUpFocus();
  const { setSwitcher } = await import('../../src/kitden/web/static/js/store.js');
  // As the page's own switch does (app.js refresh): the new project's List is read first.
  setSwitcher(() => loadLibrary());
  try {
    await showKit();
    await pickTask('UI & design');
    await press(slot());
    data.projects = projects;
    Object.assign(state, { project: 'b' });
    await loadLibrary();
    main.replaceChildren();
    renderLibrary(main);
    assert.ok(texts(kitLineNode()).includes('Clear this Kit and switch?'));
    // No add for the old picks in the new place.
    assert.equal(walk(main).some((n) => n.classList.contains('kit-pick')), false);
    await press(node(main, 'kit:cancel'));
    assert.equal(state.project, 'a');
    assert.equal(picked().length, 4);
    assert.equal(focusedKey(), 'kit:line');
    Object.assign(state, { project: 'b' });
    await loadLibrary();
    main.replaceChildren();
    renderLibrary(main);
    await press(node(main, 'kit:switch'));
    assert.deepEqual(picked(), []);
    assert.equal(state.project, 'b');
    assert.equal(document.activeElement, slot());
  } finally {
    plain();
    setSwitcher(async () => {});
    Object.assign(state, { project: 'a' });
    await endKit();
  }
});

test("back in the Kit's project, the question the page asked goes: the Kit line, Review Kit and the picks are there", async () => {
  const projects = [{ id: 'a', path: '/home/work/atlas' }, { id: 'b', path: '/home/work/web' }];
  const redraw = async (project) => {
    Object.assign(state, { project });
    await loadLibrary();
    main.replaceChildren();
    renderLibrary(main);
  };
  try {
    await showKit();
    await pickTask('UI & design');
    await press(slot());
    data.projects = projects;
    await redraw('b');
    assert.ok(texts(kitLineNode()).includes('Clear this Kit and switch?'));
    // Back, as the browser's Back or the top bar does it: nothing is switched any more.
    await redraw('a');
    assert.equal(texts(main).includes('Clear this Kit and switch?'), false);
    assert.equal(kitCount(), 'Kit · 4');
    assert.equal(node(main, 'kit:review').textContent, 'Review Kit');
    assert.equal(picked().length, 4);
  } finally {
    Object.assign(state, { project: 'a' });
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    await endKit();
  }
});

test('the question the page raises itself is said once', async () => {
  const projects = [{ id: 'a', path: '/home/work/atlas' }, { id: 'b', path: '/home/work/web' }];
  const said = pages['#said'];
  const redraw = async (project) => {
    Object.assign(state, { project });
    await loadLibrary();
    main.replaceChildren();
    renderLibrary(main);
    await new Promise((done) => setTimeout(done, 5));
  };
  try {
    await showKit();
    await pickTask('UI & design');
    await press(slot());
    data.projects = projects;
    said.textContent = '';
    await redraw('b');
    assert.equal(said.textContent, 'Clear this Kit and switch?');
    // Drawn again while it waits: not said again.
    said.textContent = '';
    main.replaceChildren();
    renderLibrary(main);
    await new Promise((done) => setTimeout(done, 5));
    assert.equal(said.textContent, '');
  } finally {
    Object.assign(state, { project: 'a' });
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    await endKit();
  }
});

test("Details say why a skill cannot go in, and add a same-name skill's known copy on its own", async () => {
  const { kitDetails } = await import('../../src/kitden/web/static/js/library.js');
  const more = [kitSkill('twin', ['testing'], { same_name: true })];
  const map = kitMap({ more: [mapped('r-twin', 'twin', { codex: { id: 'c-twin' } })] });
  try {
    await showKit({ list: kitList({ more }), map });
    // No task and no picks: nothing about the Kit.
    assert.equal(kitDetails('item:r-skill-creator'), null);
    await pickTask('All skills');
    assert.deepEqual(texts(kitDetails('item:r-skill-creator')), ['Kit', 'Built into Codex']);
    const box = kitDetails('item:r-twin');
    assert.deepEqual(texts(box), ['Kit', 'Another source has a skill with this name', 'Add to Kit']);
    const add = walk(box).find((n) => n.tagName === 'BUTTON');
    assert.equal(add.getAttribute('aria-label'), 'Add twin to Kit');
    await press(add);
    assert.deepEqual(picked(), ['twin']);
    assert.equal(add.textContent, 'Remove from Kit');
    // The bulk action still leaves it out.
    assert.equal(slot().textContent, 'Add 9 to Kit');
    await press(add);
    assert.deepEqual(picked(), []);
  } finally {
    await endKit();
  }
});

test('Details add and remove any skill whose row has the Kit button, at every width; no task, no add', async () => {
  const { kitDetails } = await import('../../src/kitden/web/static/js/library.js');
  const toggleOf = (id) => walk(kitDetails(id) || element('DIV')).find((n) => n.tagName === 'BUTTON') || null;
  try {
    await showKit();
    // No task and no picks: nothing about the Kit.
    assert.equal(kitDetails('item:r-test-plan'), null);
    await pickTask('Testing');
    assert.deepEqual(texts(kitDetails('item:r-test-plan')), ['Kit', 'Add to Kit']);
    const add = toggleOf('item:r-test-plan');
    assert.equal(add.getAttribute('aria-label'), 'Add test-plan to Kit');
    await press(add);
    assert.deepEqual(picked(), ['test-plan']);
    assert.equal(add.textContent, 'Remove from Kit');
    assert.equal(add.getAttribute('aria-label'), 'Remove test-plan from Kit');
    assert.equal(kitButton('test-plan').getAttribute('aria-pressed'), 'true');
    await press(add);
    assert.deepEqual(picked(), []);
    // A skill the task hides has no row button here: no add in its Details either.
    assert.equal(kitDetails('item:r-write-docs'), null);
  } finally {
    await endKit();
  }
});

test('at 48 picks with 3 matching, Details add two one by one; at 50 every add waits and a removal works', async () => {
  const { kitDetails } = await import('../../src/kitden/web/static/js/library.js');
  const many = (n) => Array.from({ length: n }, (_, at) => kitSkill(`extra-${at}`, ['automation']));
  const manyMapped = (n) => Array.from({ length: n }, (_, at) => mapped(`r-extra-${at}`, `extra-${at}`, { codex: { id: `c-extra-${at}` } }));
  const toggleOf = (name) => walk(kitDetails(`item:r-${name}`)).find((n) => n.tagName === 'BUTTON');
  try {
    await showKit({ list: kitList({ more: many(47) }), map: kitMap({ more: manyMapped(47) }) });
    // Automation: changelog and the 47 extras.
    await pickTask('Automation');
    await press(slot());
    assert.equal(picked().length, 48);
    await pickTask('Testing');
    assert.equal(slot().textContent, 'Add 3 to Kit');
    await press(toggleOf('test-plan'));
    await press(toggleOf('a11y-check'));
    assert.equal(picked().length, 50);
    // At 50: no add anywhere, each says it waits; removal still works.
    const third = toggleOf('webapp-testing');
    assert.equal(third.getAttribute('aria-disabled'), 'true');
    await press(third);
    assert.equal(kitButton('webapp-testing').getAttribute('aria-disabled'), 'true');
    await press(kitButton('webapp-testing'));
    await press(slot());
    assert.equal(picked().length, 50);
    assert.equal(picked().includes('webapp-testing'), false);
    await press(toggleOf('test-plan'));
    assert.equal(picked().length, 49);
    assert.equal(picked().includes('test-plan'), false);
  } finally {
    await endKit();
  }
});

// Review Kit (kit-draft.js reviewDraft, kit-share.js kitReview): the draft's picks go to the
// export route once per press, and the panel shows the server's answer. Each ask waits until the
// test answers it.
const drawer = pages['#drawer'];
function exportRoute() {
  const before = globalThis.fetch;
  const asks = [];
  // The page's shared read (clients, projects, changes) answers with what the page has, or
  // `route.projects` once a test sets it.
  const route = { asks, projects: null, restore: () => { globalThis.fetch = before; } };
  const shared = { '/api/clients': () => data.clients || [], '/api/projects': () => route.projects || data.projects, '/api/changes': () => data.changes || [] };
  globalThis.fetch = (url, init = {}) => {
    const path = String(url).split('?')[0];
    if (shared[path]) { asked.push(url); return Promise.resolve({ ok: true, status: 200, json: async () => shared[path]() }); }
    if (!String(url).startsWith('/api/kits/export')) return before(url, init);
    return new Promise((done) => asks.push({ body: JSON.parse(init.body), answer: (status, json) => done({ ok: status === 200, status, json: async () => json }) }));
  };
  return route;
}
const inDrawer = (label) => walk(drawer).find((n) => n.tagName === 'BUTTON' && n.textContent === label) || null;
const reviewNode = () => node(main, 'kit:review');
const PICKS = ['frontend-design', 'a11y-check', 'ui-review', 'design-tokens', 'test-plan', 'webapp-testing'];
const KIT_TEXT = '{"version": 1, "items": []}\n';
const docAnswer = { kit: KIT_TEXT, shared: PICKS.filter((name) => name !== 'design-tokens').map((name) => ({ item: `c-${name}`, label: null })), excluded: [{ item: 'c-design-tokens', reason: 'Changed since it was added', download: false, pick: false }] };
// The six picks of the plan's run: UI & design, then Testing.
async function sixPicks() {
  await showKit();
  await pickTask('UI & design');
  await press(slot());
  await pickTask('Testing');
  await press(slot());
}
async function endReview(route) {
  route.restore();
  const { closePanel } = await import('../../src/kitden/web/static/js/panel.js');
  closePanel({ focus: false });
  drawer.replaceChildren();
  await endKit();
}

test('Review Kit is on the Kit line only while the draft can be reviewed; picks send nothing', async () => {
  const route = exportRoute();
  try {
    await showKit();
    await pickTask('UI & design');
    assert.equal(reviewNode(), null);
    await press(slot());
    assert.equal(reviewNode().textContent, 'Review Kit');
    assert.ok(kitLineNode().contains(reviewNode()));
    // With no task the line, and Review Kit, stay.
    await pickTask('All items');
    assert.equal(reviewNode().textContent, 'Review Kit');
    // While a read of the setup runs, the ids on screen may be old: it waits and sends nothing.
    tick(5);
    freshness.reloadStartedAt = performance.now();
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.equal(reviewNode().getAttribute('aria-disabled'), 'true');
    await press(reviewNode());
    assert.equal(route.asks.length, 0);
    await loadLibraryMap();
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(reviewNode().getAttribute('aria-disabled'), null);
    // Its project gone: no review, only Clear Kit.
    data.projects = [{ id: 'b', path: '/home/work/web' }];
    main.replaceChildren();
    renderLibrary(main);
    assert.equal(reviewNode(), null);
    assert.ok(texts(kitLineNode()).includes('Its project or client is not here any more.'));
    assert.equal(route.asks.length, 0);
    // Clear Kit is on the line itself, with Kit · N shut.
    assert.equal(node(main, 'kit:line').getAttribute('aria-expanded'), 'false');
    const clear = node(main, 'kit:clear');
    assert.ok(clear && clear.parentNode === kitLineNode(), 'Clear Kit on the lost line');
    await press(node(main, 'kit:line'));
    assert.equal(walk(main).filter((n) => n.dataset.focus === 'kit:clear').length, 1);
    await press(node(main, 'kit:clear'));
    assert.deepEqual(picked(), []);
  } finally {
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    await endReview(route);
  }
});

test('a review made in a scan or after a failed one offers no Download and asks again on a press', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    for (const [fact, words] of [['scan_failed', 'The scan failed. Showing the setup from before.'], ['rescanning', 'Your setup was read again.']]) {
      const asks = route.asks.length;
      route.asks.at(-1).answer(200, { ...docAnswer, [fact]: true });
      await flush();
      assert.ok(texts(drawer).includes(words));
      assert.equal(inDrawer('Download').hidden, true);
      assert.equal(inDrawer('Share link').hidden, true);
      await press(inDrawer('Review Kit'));
      assert.equal(route.asks.length, asks + 1);
    }
    route.asks.at(-1).answer(200, docAnswer);
    await flush();
    assert.equal(inDrawer('Download').hidden, false);
  } finally {
    await endReview(route);
  }
});

test('Review Kit asks once with the place and the picks in order; the answer shows N ready · M left out; Download only on a press', async () => {
  const route = exportRoute();
  const saved = [];
  const realCreate = document.createElement;
  const realURL = globalThis.URL;
  try {
    await sixPicks();
    assert.equal(route.asks.length, 0);
    await press(reviewNode());
    assert.deepEqual(route.asks.map((a) => a.body), [{ project: 'a', client: 'codex', items: PICKS.map((name) => `c-${name}`) }]);
    assert.ok(walk(drawer).some((n) => n.textContent === 'Review Kit'));
    assert.equal(inDrawer('Download').hidden, true);
    route.asks[0].answer(200, docAnswer);
    await flush();
    const words = texts(drawer);
    assert.ok(words.includes('5 ready · 1 left out'), words.join(' | '));
    assert.ok(words.includes('design-tokens') && words.includes('Skill · Changed since it was added'));
    assert.ok(words.includes('webapp-testing'));
    assert.equal(inDrawer('Download').hidden, false);
    assert.ok(inDrawer('Edit Kit'));
    assert.equal(route.asks.length, 1);
    // Download saves the server's text, on the press only; it asks nothing.
    globalThis.URL = { createObjectURL: (blob) => { saved.push(blob); return 'blob:kit'; }, revokeObjectURL: () => {} };
    document.createElement = (tag) => Object.assign(realCreate(tag), { click() { saved.push(this.download); } });
    await press(inDrawer('Download'));
    // The file is named from the Kit's name, which starts as the task's.
    assert.equal(saved[1], 'kitden-kit-testing.json');
    assert.equal(await saved[0].text(), KIT_TEXT);
    assert.equal(route.asks.length, 1);
    // A second press of Review Kit while the review shows asks nothing more.
    await press(reviewNode());
    assert.equal(route.asks.length, 1);
  } finally {
    document.createElement = realCreate;
    globalThis.URL = realURL;
    await endReview(route);
  }
});

test('a Share link answer after Review Kit closed copies nothing, also once the same draft is reviewed again', async () => {
  const route = exportRoute();
  const inner = globalThis.fetch;
  const links = [];
  globalThis.fetch = (url, init = {}) => (String(url).startsWith('/api/kits/link')
    ? new Promise((done) => links.push((status, json) => done({ ok: status === 200, status, json: async () => json })))
    : inner(url, init));
  const copied = [];
  Object.defineProperty(globalThis, 'navigator', { value: { clipboard: { writeText: async (text) => { copied.push(text); } } }, configurable: true, writable: true });
  const { closePanel } = await import('../../src/kitden/web/static/js/panel.js');
  const review = async () => {
    await press(reviewNode());
    route.asks.at(-1).answer(200, docAnswer);
    await flush();
  };
  try {
    await sixPicks();
    // A plain close.
    await review();
    await press(inDrawer('Share link'));
    closePanel({ instant: true, focus: false });
    links[0](200, { link: `https://gist.github.com/someone/0123456789abcdef0123/${'a'.repeat(40)}` });
    await flush();
    assert.deepEqual(copied, []);
    // A close, then the same draft reviewed again with the same text: the old answer comes.
    await review();
    await press(inDrawer('Share link'));
    closePanel({ instant: true, focus: false });
    await review();
    // While the first press is out, the new review's Share link is off and a press sends nothing.
    assert.equal(inDrawer('Share link').disabled, true);
    await press(inDrawer('Share link'));
    assert.equal(links.length, 2);
    links[1](200, { link: `https://gist.github.com/someone/0123456789abcdef0123/${'b'.repeat(40)}` });
    await flush();
    assert.deepEqual(copied, []);
    const words = texts(drawer);
    assert.ok(!words.some((word) => /Link copied|earlier version|gists/.test(word)), words.join(' | '));
    // Once it ended, Share link is on again and a press sends once.
    assert.equal(inDrawer('Share link').disabled, false);
    await press(inDrawer('Share link'));
    await press(inDrawer('Share link'));
    assert.equal(links.length, 3);
    links[2](200, { link: `https://gist.github.com/someone/0123456789abcdef0123/${'c'.repeat(40)}` });
    await flush();
    assert.deepEqual(copied, [`https://gist.github.com/someone/0123456789abcdef0123/${'c'.repeat(40)}`]);
  } finally {
    delete globalThis.navigator;
    await endReview(route);
  }
});

test('Review Kit keeps the word of a link for an earlier Kit, and Share link comes back on', async () => {
  const route = exportRoute();
  const inner = globalThis.fetch;
  const links = [];
  globalThis.fetch = (url, init = {}) => (String(url).startsWith('/api/kits/link')
    ? new Promise((done) => links.push((status, json) => done({ ok: status === 200, status, json: async () => json })))
    : inner(url, init));
  const said = () => texts(drawer).includes('A link was made for an earlier version of this Kit.');
  try {
    await sixPicks();
    await press(reviewNode());
    route.asks[0].answer(200, docAnswer);
    await flush();
    await press(inDrawer('Share link'));
    // A switch asks again; the link comes before the new answer.
    await press(switchOf());
    links[0](200, { link: `https://gist.github.com/someone/0123456789abcdef0123/${'a'.repeat(40)}` });
    await flush();
    assert.ok(said());
    route.asks[1].answer(200, docAnswer);
    await flush();
    assert.ok(said());
    assert.equal(inDrawer('Share link').disabled, false);
    // One more ask: off while it loads, on after it.
    await press(switchOf());
    assert.equal(inDrawer('Share link').disabled, true);
    route.asks[2].answer(200, docAnswer);
    await flush();
    assert.equal(inDrawer('Share link').disabled, false);
    await press(inDrawer('Share link'));
    assert.equal(links.length, 2);
    assert.ok(!said());
    links[1](502, { detail: 'Could not make the link.' });
    await flush();
  } finally {
    await endReview(route);
  }
});

const switchOf = () => walk(drawer).find((n) => n.getAttribute('role') === 'switch') || null;
const nameOf = () => walk(drawer).find((n) => n.tagName === 'INPUT') || null;
const PACKAGE_TEXT = '{"format": "kitden-kit-with-files", "version": 1, "name": "Testing", "kit": null, "skills": []}\n';
const packAnswer = { ...docAnswer, kit: PACKAGE_TEXT, packed: [{ item: 'c-design-tokens', files: [{ path: 'SKILL.md', size: 9, text: '<b>x</b>\n' }] }], package: true, excluded: [] };

test('Include files sends the switch and the name; a rename of a Kit with files asks once, without download', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    assert.equal(nameOf().value, 'Testing');
    assert.equal(switchOf().getAttribute('aria-checked'), 'false');
    assert.equal('with_files' in route.asks[0].body, false);
    route.asks[0].answer(200, docAnswer);
    await flush();
    // A rename of a plain Kit asks nothing: only the file's name changes.
    nameOf().value = 'Front';
    nameOf().listeners.change[0]();
    await flush();
    assert.equal(route.asks.length, 1);
    assert.equal(inDrawer('Download').hidden, false);
    await press(switchOf());
    assert.equal(switchOf().getAttribute('aria-checked'), 'true');
    assert.deepEqual(route.asks[1].body, { ...route.asks[0].body, with_files: true, name: 'Front' });
    // While the switch's ask is out, the count and the buttons stay in place, off: nothing jumps.
    assert.equal(inDrawer('Download').hidden, false);
    assert.equal(inDrawer('Download').disabled, true);
    assert.equal(inDrawer('Share link').hidden, false);
    assert.equal(inDrawer('Share link').disabled, true);
    assert.ok(texts(drawer).some((word) => word.includes('ready')), texts(drawer).join(' | '));
    route.asks[1].answer(200, packAnswer);
    await flush();
    assert.equal(inDrawer('Download').disabled, false);
    assert.equal(inDrawer('Share link').disabled, false);
    const words = texts(drawer);
    assert.ok(words.includes('Files included · 1'), words.join(' | '));
    assert.ok(words.includes('Skill · 1 file'));
    assert.ok(words.includes('SKILL.md · 9 B') && words.includes('<b>x</b>\n'));
    assert.ok(words.includes('6 ready'));
    assert.equal(inDrawer('Download').hidden, false);
    // A rename of a Kit with files: Download goes at once, and one ask follows, without download.
    nameOf().value = 'Front end';
    nameOf().listeners.change[0]();
    assert.equal(inDrawer('Download').hidden, true);
    await flush();
    assert.equal(route.asks.length, 3);
    assert.deepEqual(route.asks[2].body, { ...route.asks[0].body, with_files: true, name: 'Front end' });
    // A name the server refuses: its words, as a note.
    route.asks[2].answer(400, { detail: 'The request is not valid.' });
    await flush();
    assert.ok(texts(drawer).includes('The request is not valid.'));
    // Another name asks again by itself.
    nameOf().value = 'Front 2';
    nameOf().listeners.change[0]();
    await flush();
    assert.equal(route.asks.length, 4);
    assert.equal(route.asks[3].body.name, 'Front 2');
    route.asks[3].answer(200, packAnswer);
    await flush();
    // A new review starts with the switch off; the edited name stays.
    await press(inDrawer('Edit Kit'));
    await press(reviewNode());
    assert.equal(switchOf().getAttribute('aria-checked'), 'false');
    assert.equal('with_files' in route.asks[4].body, false);
    assert.equal(nameOf().value, 'Front 2');
    // A new review shows nothing of the one before while its first ask is out.
    assert.ok(!inDrawer('Download') || inDrawer('Download').hidden, 'Download of the review before');
    assert.ok(!texts(drawer).some((word) => word.includes('ready')), texts(drawer).join(' | '));
  } finally {
    await endReview(route);
  }
});

test('a 422 shows the server words and what is left out, no Download; Edit Kit keeps the picks', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    route.asks[0].answer(422, { detail: 'None of these items can be shared.', excluded: PICKS.map((name) => ({ item: `c-${name}`, reason: 'No public reference', download: false, pick: false })) });
    await flush();
    const words = texts(drawer);
    assert.ok(words.includes('None of these items can be shared.'));
    assert.equal(words.filter((t) => t === 'Skill · No public reference').length, 6);
    assert.equal(inDrawer('Download').hidden, true);
    // The server may refuse the set with no row left out: its words still show.
    await press(inDrawer('Edit Kit'));
    assert.equal(drawer.classList.contains('open'), false);
    assert.equal(picked().length, 6);
    await press(reviewNode());
    route.asks[1].answer(422, { detail: 'These items cannot be shared together.', excluded: [] });
    await flush();
    assert.ok(texts(drawer).includes('These items cannot be shared together.'));
    assert.equal(inDrawer('Download').hidden, true);
    assert.equal(route.asks.length, 2);
  } finally {
    await endReview(route);
  }
});

test('a 409 says the server words with no retry; a failed read can be tried again; the draft stays', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    route.asks[0].answer(409, { detail: 'Choose a project Kitden knows.' });
    await flush();
    assert.ok(texts(drawer).includes('Choose a project Kitden knows.'));
    assert.equal(inDrawer('Try again').hidden, true);
    assert.equal(inDrawer('Download').hidden, true);
    await press(inDrawer('Edit Kit'));
    await press(reviewNode());
    route.asks[1].answer(500, { detail: 'Could not read the setup.' });
    await flush();
    assert.equal(inDrawer('Try again').hidden, false);
    await press(inDrawer('Try again'));
    assert.equal(route.asks.length, 3);
    assert.deepEqual(route.asks[2].body, route.asks[0].body);
    route.asks[2].answer(200, docAnswer);
    await flush();
    assert.equal(inDrawer('Download').hidden, false);
    assert.equal(picked().length, 6);
  } finally {
    await endReview(route);
  }
});

const LOST = 'Its project or client is not here any more.';
const settleReads = async () => { for (let i = 0; i < 6; i += 1) await flush(); };

test('a 409 at review reads the place again: the Kit line says the place is lost; no second export', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    route.projects = [{ id: 'b', path: '/home/work/web' }];
    asked.length = 0;
    route.asks[0].answer(409, { detail: 'Choose a project Kitden knows.' });
    await settleReads();
    assert.ok(asked.some((url) => String(url).startsWith('/api/projects')));
    // Its project is gone, so its List is not read (afterShared).
    assert.equal(asked.some((url) => String(url).startsWith('/api/library-list')), false);
    assert.ok(texts(kitLineNode()).includes(LOST));
    assert.equal(reviewNode(), null);
    assert.equal(inDrawer('Try again').hidden, true);
    assert.equal(route.asks.length, 1);
    assert.equal(picked().length, 6);
  } finally {
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    await endReview(route);
  }
});

test('a 404 at review is a lost place too: no Try again, the read starts, no second export', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    asked.length = 0;
    route.asks[0].answer(404, { detail: 'Not found' });
    await settleReads();
    assert.equal(inDrawer('Try again').hidden, true);
    assert.equal(inDrawer('Download').hidden, true);
    assert.ok(asked.some((url) => String(url).startsWith('/api/projects')));
    assert.equal(route.asks.length, 1);
    assert.equal(picked().length, 6);
  } finally {
    await endReview(route);
  }
});

test("the review's own ask does nothing and the review closes while the draft is blocked", async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    route.asks[0].answer(500, { detail: 'Could not read the setup.' });
    await flush();
    const again = inDrawer('Try again');
    assert.equal(again.hidden, false);
    // Its project is gone from the list the page holds now.
    data.projects = [{ id: 'b', path: '/home/work/web' }];
    await press(again);
    assert.equal(route.asks.length, 1);
    const { isPanelOpen } = await import('../../src/kitden/web/static/js/panel.js');
    assert.equal(isPanelOpen(), false);
    assert.equal(picked().length, 6);
  } finally {
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    await endReview(route);
  }
});

test('the review names what is left out first, then what is in the file', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    route.asks[0].answer(200, docAnswer);
    await flush();
    const groups = walk(drawer).filter((n) => n.classList.contains('add-group') || n.getAttribute('role') === 'list');
    assert.deepEqual(groups.map((n) => n.textContent || n.getAttribute('aria-label')), ['Left out · 1', 'Left out', 'In file · 5', 'In file']);
    assert.ok(texts(drawer).includes('5 ready · 1 left out'));
    // The GitHub line and Download from GitHub stand right under the left-out rows they are for.
    const body = groups[1].parentNode;
    const after = body.children.slice(body.children.indexOf(groups[1]) + 1, body.children.indexOf(groups[1]) + 3);
    assert.deepEqual(after.map((n) => n.textContent), ['Kitden will contact GitHub to download the public copy.', 'Download from GitHub']);
  } finally {
    await endReview(route);
  }
});

// The review's GitHub line and its button, and an answer whose left-out row needs a download or not.
const githubLine = () => walk(drawer).find((n) => n.textContent === 'Kitden will contact GitHub to download the public copy.');
const fromGithub = () => inDrawer('Download from GitHub');
const leftAnswer = (download) => ({ ...docAnswer, excluded: [{ item: 'c-design-tokens', reason: 'Not here yet', download, pick: true }] });

test('the review shows the GitHub line and its button only while a left-out row needs a download', async () => {
  const route = exportRoute();
  const hidden = () => [githubLine().hidden, fromGithub().hidden];
  const askAgain = () => press(walk(drawer).find((n) => n.getAttribute('role') === 'switch'));
  try {
    await sixPicks();
    await press(reviewNode());
    assert.deepEqual(hidden(), [true, true], 'before the first answer');
    for (const [at, download] of [false, true, true, false].entries()) {
      if (at) await askAgain();
      route.asks[at].answer(200, leftAnswer(download));
      await flush();
      assert.deepEqual(hidden(), [!download, !download], `answer ${at + 1}`);
    }
    assert.equal(route.asks.length, 4);
  } finally {
    await endReview(route);
  }
});

test('Review Kit says yes to a download only on the press of Download from GitHub, once while it asks', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    await press(reviewNode());
    route.asks[0].answer(200, leftAnswer(true));
    await flush();
    assert.equal(fromGithub().disabled, false);
    // Shown, and still no yes: nothing more was asked.
    assert.deepEqual(route.asks.map((ask) => 'download' in ask.body), [false]);
    await press(fromGithub());
    assert.deepEqual(route.asks.map((ask) => ask.body.download), [undefined, true]);
    assert.equal(fromGithub().disabled, true);
    route.asks[1].answer(200, leftAnswer(true));
    await flush();
    assert.equal(fromGithub().disabled, false);
    // The page's own next ask carries no yes.
    await press(walk(drawer).find((n) => n.getAttribute('role') === 'switch'));
    assert.equal('download' in route.asks[2].body, false);
  } finally {
    await endReview(route);
  }
});

test('a late review answer after a rescan comes stale: no rows, no Download; Review Kit asks again', async () => {
  const route = exportRoute();
  const { reload } = await import('../../src/kitden/web/static/js/store.js');
  const before = globalThis.fetch;
  const errors = { ...data.errors };
  try {
    await sixPicks();
    await press(reviewNode());
    // A rescan while the answer waits: every other read fails fast here, so the read ends.
    tick(5);
    globalThis.fetch = (url, init) => (String(url).startsWith('/api/kits/export') || ['/api/clients', '/api/projects', '/api/changes'].includes(String(url).split('?')[0]) ? before(url, init) : Promise.reject(new Error('offline')));
    await reload();
    globalThis.fetch = before;
    route.asks[0].answer(200, docAnswer);
    await flush();
    assert.ok(texts(drawer).includes('Your setup was read again.'));
    assert.equal(inDrawer('Download').hidden, true);
    assert.equal(walk(drawer).some((n) => n.classList.contains('kit-row')), false);
    const again = inDrawer('Review Kit');
    assert.ok(again);
  } finally {
    globalThis.fetch = before;
    for (const key of Object.keys(data.errors)) delete data.errors[key];
    Object.assign(data.errors, errors);
    freshness.lastReadFailed = false;
    await endReview(route);
  }
});

test('a late answer after Edit Kit, or after the picks changed, is dropped: Download never comes', async () => {
  const route = exportRoute();
  try {
    await sixPicks();
    const review = reviewNode();
    review.focus();
    await press(review);
    // Edit Kit: the panel closes, the List is as it was, focus is back on Review Kit.
    const rendered = renders;
    await press(inDrawer('Edit Kit'));
    assert.equal(drawer.classList.contains('open'), false);
    assert.equal(renders, rendered);
    assert.equal(document.activeElement, review);
    route.asks[0].answer(200, docAnswer);
    await flush();
    assert.equal(drawer.classList.contains('open'), false);
    const { draftOf } = await import('../../src/kitden/web/static/js/kit-draft.js');
    assert.equal(draftOf().session.kit, null);
    assert.equal(picked().length, 6);
    // A pick removed while the review waits: the review closes, and its answer is dropped.
    await press(reviewNode());
    assert.equal(drawer.classList.contains('open'), true);
    draftOf().session.remove('c-design-tokens');
    await flush();
    assert.equal(drawer.classList.contains('open'), false);
    route.asks[1].answer(200, docAnswer);
    await flush();
    assert.equal(draftOf().session.kit, null);
    assert.equal(picked().length, 5);
    assert.equal(route.asks.length, 2);
  } finally {
    await endReview(route);
  }
});

test('Details add nothing while Clear this Kit and switch? waits or the Kit is lost', async () => {
  const { kitDetails } = await import('../../src/kitden/web/static/js/library.js');
  const more = [kitSkill('twin', ['testing'], { same_name: true })];
  const map = kitMap({ more: [mapped('r-twin', 'twin', { codex: { id: 'c-twin' } })] });
  const list = kitList({ columns: COLUMNS, more });
  const twinAdd = () => walk(kitDetails('item:r-twin')).find((n) => n.tagName === 'BUTTON');
  try {
    const kept = new Map();
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    await showKit({ list, map });
    await pickTask('Testing');
    await press(slot());
    await press(inDrawer('Codex'));
    await press(inDrawer('Choose'));
    main.replaceChildren();
    renderLibrary(main);
    await press(slot());
    assert.equal(picked().length, 3);
    // Hiding the Kit's client asks first: while the question waits, the add does nothing.
    await press(node(main, 'hide:codex'));
    assert.ok(texts(kitLineNode()).includes('Clear this Kit and switch?'));
    await press(twinAdd());
    assert.equal(picked().includes('twin'), false);
    // A skill with a row button has none in its Details while rows have none.
    assert.equal(kitDetails('item:r-test-plan'), null);
    await press(node(main, 'kit:cancel'));
    // Its project gone: the add does nothing either.
    data.projects = [{ id: 'b', path: '/home/work/web' }];
    main.replaceChildren();
    renderLibrary(main);
    assert.ok(texts(kitLineNode()).includes('Its project or client is not here any more.'));
    const lost = twinAdd();
    if (lost) await press(lost);
    assert.equal(picked().includes('twin'), false);
    assert.equal(walk(kitDetails('item:r-test-plan') || element('DIV')).some((n) => n.tagName === 'BUTTON'), false);
    // Back in place, it adds.
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    main.replaceChildren();
    renderLibrary(main);
    await press(twinAdd());
    assert.equal(picked().includes('twin'), true);
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    drawer.replaceChildren();
    await endKit();
  }
});

test('while the question waits or the Kit is lost, Choose project and client… waits and opens nothing', async () => {
  const list = kitList({ columns: COLUMNS });
  try {
    const kept = new Map();
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    await showKit({ list });
    await pickTask('Testing');
    await press(slot());
    await press(inDrawer('Codex'));
    await press(inDrawer('Choose'));
    main.replaceChildren();
    renderLibrary(main);
    await press(slot());
    // Hiding the Kit's client asks first: the slot waits.
    await press(node(main, 'hide:codex'));
    assert.ok(texts(kitLineNode()).includes('Clear this Kit and switch?'));
    assert.equal(slot().textContent, 'Choose project and client…');
    assert.equal(slot().getAttribute('aria-disabled'), 'true');
    drawer.replaceChildren();
    await press(slot());
    assert.equal(inDrawer('Choose'), null);
    await press(node(main, 'kit:cancel'));
    // Its project gone: the same.
    data.projects = [{ id: 'b', path: '/home/work/web' }];
    main.replaceChildren();
    renderLibrary(main);
    assert.ok(texts(kitLineNode()).includes('Its project or client is not here any more.'));
    assert.equal(slot().getAttribute('aria-disabled'), 'true');
    await press(slot());
    assert.equal(inDrawer('Choose'), null);
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    drawer.replaceChildren();
    await endKit();
  }
});

test('an open Details toggle follows the draft: a removal on the Kit line flips it; a dropped draft takes no add', async () => {
  const { kitDetails } = await import('../../src/kitden/web/static/js/library.js');
  const { draftOf } = await import('../../src/kitden/web/static/js/kit-draft.js');
  const more = [kitSkill('twin', ['testing'], { same_name: true })];
  const map = kitMap({ more: [mapped('r-twin', 'twin', { codex: { id: 'c-twin' } })] });
  const toggleIn = (box) => walk(box).find((n) => n.tagName === 'BUTTON');
  const removeOnLine = async (id) => {
    if (node(main, 'kit:line').getAttribute('aria-expanded') !== 'true') await press(node(main, 'kit:line'));
    await press(node(main, `kit:remove:${id}`));
  };
  try {
    const kept = new Map();
    globalThis.localStorage = { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => kept.set(key, value) };
    await showKit({ list: kitList({ columns: COLUMNS, more }), map });
    await pickTask('Testing');
    await press(slot());
    await press(inDrawer('Codex'));
    await press(inDrawer('Choose'));
    main.replaceChildren();
    renderLibrary(main);
    // Each kind of toggle, drawn once, as the one open Details keep it.
    const plain = toggleIn(kitDetails('item:r-test-plan'));
    await press(plain);
    assert.equal(plain.textContent, 'Remove from Kit');
    await removeOnLine('c-test-plan');
    assert.equal(plain.textContent, 'Add to Kit');
    await press(plain);
    const twin = toggleIn(kitDetails('item:r-twin'));
    await press(twin);
    assert.deepEqual(picked(), ['test-plan', 'twin']);
    await removeOnLine('c-twin');
    assert.equal(twin.textContent, 'Add to Kit');
    await press(twin);
    assert.deepEqual(picked(), ['test-plan', 'twin']);
    // Clear and switch drops the draft: the open toggle says so and waits; no toggle drawn for
    // it adds to it.
    await press(node(main, 'hide:codex'));
    await press(node(main, 'kit:switch'));
    assert.equal(draftOf(), null);
    assert.equal(twin.textContent, 'Add to Kit');
    assert.equal(twin.getAttribute('aria-disabled'), 'true');
    for (const toggle of [plain, twin]) {
      await press(toggle);
      assert.equal(toggle.textContent, 'Add to Kit');
    }
    assert.equal(draftOf(), null);
  } finally {
    globalThis.localStorage = { getItem: () => null, setItem() {} };
    drawer.replaceChildren();
    await endKit();
  }
});

test('a pick outside the task on is checked too; an open review closes when a pick stops being eligible', async () => {
  const route = exportRoute();
  try {
    await showKit();
    await pickTask('UI & design');
    await press(slot());
    await pickTask('Testing');
    await press(node(main, 'kit:review'));
    assert.equal(drawer.classList.contains('open'), true);
    // design-tokens, which Testing hides, now loads another copy here.
    await showKit({ map: kitMap({ why: { 'design-tokens': 'Another skill with this name loads here' } }) });
    assert.equal(drawer.classList.contains('open'), false);
    assert.equal(picked().length, 4);
    assert.equal(Boolean(node(main, 'kit:review')), false, 'no Review Kit');
    await press(node(main, 'kit:line'));
    const marked = walk(kitLineNode()).filter((n) => n.classList.contains('gone')).map((n) => texts(n));
    assert.deepEqual(marked, [['design-tokens', 'Another skill with this name loads here']]);
    assert.equal(route.asks.length, 1);
  } finally {
    await endReview(route);
  }
});

// Open a Kit… (kits.js kitEntry) in the real panel: a read opens the Kit only while its pick is the
// newest and the same Add panel is still open. A close keeps the drawer's children mounted.
test('Open a Kit…: only the newest pick opens, and none after the Add panel closed or was opened again', async () => {
  const { kitEntry } = await import('../../src/kitden/web/static/js/kits.js');
  const { closePanel, openPanel, panelState } = await import('../../src/kitden/web/static/js/panel.js');
  // A picked file whose read the test ends later: `give(text)` or `fail()`.
  const slowFile = () => {
    let give;
    let fail;
    const bytes = new Promise((resolve, reject) => { give = resolve; fail = reject; });
    return { file: { size: 10, arrayBuffer: () => bytes }, give: (text) => give(new TextEncoder().encode(text).buffer), fail: () => fail(new Error('gone')) };
  };
  const addPanel = (opened) => {
    const [open, ...rest] = kitEntry({ open: (result) => opened.push(result) });
    const input = rest.at(-1);
    const body = element('DIV');
    body.append(open, input);
    panelState.current = { type: 'library-add' };
    openPanel([body], { instant: true });
    return { open, pick: (one) => { input.files = [one.file]; for (const fn of input.listeners.change) fn(); } };
  };
  try {
    for (const late of ['text', 'error']) {
      // A newer pick wins, whichever way the older read ends.
      const opened = [];
      const panel = addPanel(opened);
      const a = slowFile();
      const b = slowFile();
      panel.pick(a);
      panel.pick(b);
      b.give('B');
      await flush();
      if (late === 'text') a.give('A');
      else a.fail();
      await flush();
      assert.deepEqual(opened, [{ text: 'B' }], late);
      // Closed while read: the button is still in the drawer, and nothing opens.
      const shut = [];
      const again = addPanel(shut);
      const c = slowFile();
      again.pick(c);
      closePanel({ instant: true, focus: false });
      assert.ok(again.open.isConnected, late);
      if (late === 'text') c.give('C');
      else c.fail();
      await flush();
      assert.deepEqual(shut, [], late);
      // Closed and opened again while read: the old read opens nothing.
      const old = [];
      const first = addPanel(old);
      const d = slowFile();
      first.pick(d);
      closePanel({ instant: true, focus: false });
      addPanel([]);
      if (late === 'text') d.give('D');
      else d.fail();
      await flush();
      assert.deepEqual(old, [], late);
      closePanel({ instant: true, focus: false });
    }
  } finally {
    closePanel({ instant: true, focus: false });
    drawer.replaceChildren();
  }
});

// Open a Kit link… (kits.js openKit with a link) in the real panel: the field and the source agree.
test('Open a Kit link: an edit drops what was read, a picked file empties the field, and so does a close', async () => {
  const { openKitLink } = await import('../../src/kitden/web/static/js/kits.js');
  const { closePanel } = await import('../../src/kitden/web/static/js/panel.js');
  const before = globalThis.fetch;
  const sent = [];
  globalThis.fetch = (url, init = {}) => (String(url).startsWith('/api/kits/')
    ? new Promise((done) => sent.push({ path: String(url), body: JSON.parse(init.body), answer: (status, json) => done({ ok: status === 200, status, json: async () => json }) }))
    : before(url, init));
  const A = 'https://gist.github.com/someone/0123456789abcdef0123';
  const fieldOf = () => walk(drawer).find((n) => n.dataset.focus === 'kit:link');
  try {
    openKitLink(A);
    await flush();
    const input = fieldOf();
    const form = walk(drawer).find((n) => n.tagName === 'FORM');
    form.listeners.submit[0]({ preventDefault() {} });
    await flush();
    assert.deepEqual(sent.map((s) => s.path), ['/api/kits/fetch']);
    // The person types another link before the first answers: its text is never compared.
    input.value = `${A}0`;
    for (const fn of input.listeners.input) fn();
    sent[0].answer(200, { text: 'OLD-LINK-TEXT' });
    await flush();
    assert.ok(!sent.some((s) => s.body.text === 'OLD-LINK-TEXT'));
    // A picked file is the source now: the field empties.
    const files = walk(drawer).find((n) => n.tagName === 'INPUT' && n.type === 'file');
    files.files = [new Blob(['{}'])];
    for (const fn of files.listeners.change) fn();
    assert.equal(input.value, '');
    await flush();
    input.value = A;
    closePanel({ instant: true, focus: false });
    assert.equal(input.value, '');
  } finally {
    globalThis.fetch = before;
    closePanel({ instant: true, focus: false });
    drawer.replaceChildren();
  }
});
