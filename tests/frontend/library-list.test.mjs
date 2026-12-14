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
    querySelector: (selector) => (selector === ':scope > .ink' ? node.children.find((n) => n.classList.contains('ink')) || null : null),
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

const { listRows, loadLibrary, loadLibraryFor, renderLibrary } = await import('../../src/kitden/web/static/js/library.js');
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
    assert.deepEqual(actions.children.slice(0, 2).map((n) => n.textContent), ['Share setup…', '+ Add']);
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
test('the Library has no tab strip and says the new lede', async () => {
  const LEDE = 'The plugins and skills your agents load, and where each comes from.';
  const look = () => {
    assert.equal(walk(main).some((n) => n.classList.contains('map-tabs')), false);
    assert.equal(walk(main).some((n) => n.tagName === 'BUTTON' && n.textContent === 'Instructions'), false);
    assert.equal(walk(main).find((n) => n.classList.contains('lede')).textContent, LEDE);
  };
  await showList();
  look();
  state.mode = 'map';
  main.replaceChildren();
  renderLibrary(main);
  assert.ok(walk(main).some((n) => n.classList.contains('map')), 'the map is drawn');
  look();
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
    assert.ok(main.children[0].children.at(-1).children.some((n) => n.textContent === 'Share setup…'));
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
