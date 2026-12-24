import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

// The Library's add panel beside its map, in a small browser (as in library-map.test.mjs):
// elements with parents, the page's fixed parts, a narrow window (Details are the drawer, with no
// skeleton), frames and a clock that only the test moves, and a stand-in server.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;
let now = 0;
let frames = [];
Object.defineProperty(globalThis, 'performance', { value: { now: () => now, mark() {}, measure() {}, getEntriesByName: () => [] }, configurable: true, writable: true });
globalThis.requestAnimationFrame = (fn) => frames.push(fn);
const tick = (ms) => { now += ms; const run = frames; frames = []; for (const fn of run) fn(now); };
const settle = () => { while (frames.length) tick(10000); };
const flush = async () => { settle(); await new Promise((done) => setImmediate(done)); settle(); };
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
globalThis.MutationObserver = class { observe() {} };
globalThis.innerWidth = 1440;
globalThis.getComputedStyle = () => ({ strokeDasharray: 'none', strokeOpacity: '1', paddingLeft: '0', paddingRight: '0' });
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.addEventListener = () => {};
globalThis.window = { addEventListener() {}, removeEventListener() {} };

const walk = (root) => root.children.flatMap((n) => [n, ...walk(n)]);
function detach(node) {
  const parent = node.parentNode;
  if (!parent) return;
  parent.children.splice(parent.children.indexOf(node), 1);
  node.parentNode = null;
}
const NO_BOX = { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
function element(tagName) {
  let names = [];
  const attributes = new Map();
  const style = { setProperty(name, value) { style[name] = value; }, removeProperty(name) { delete style[name]; } };
  const node = {
    tagName, style, dataset: {}, children: [], parentNode: null, textContent: '', value: '', listeners: {}, animations: [], hidden: false, offsetLeft: 0, offsetTop: 0, offsetWidth: 0, offsetHeight: 0,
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
    append(...nodes) { for (const n of nodes) node.insertBefore(typeof n === 'string' ? Object.assign(element('#text'), { textContent: n }) : n, null); },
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
    matches: () => false,
    closest: () => null,
    querySelector(selector) {
      if (selector === ':scope > .ink') return node.children.find((n) => n.classList.contains('ink')) || null;
      return selector === 'button[type="submit"]' ? walk(node).find((n) => n.tagName === 'BUTTON' && n.type === 'submit') || null : null;
    },
    querySelectorAll(selector) {
      const key = selector.match(/^\[data-(\w+)\]$/);
      return key ? walk(node).filter((n) => n.dataset[key[1]] !== undefined) : [];
    },
    getBoundingClientRect: () => NO_BOX,
    getClientRects: () => [],
    setPointerCapture() {},
    cloneNode(deep) {
      const copy = element(tagName);
      copy.className = node.className;
      Object.assign(copy.dataset, node.dataset);
      for (const [name, value] of attributes) copy.setAttribute(name, value);
      copy.textContent = node.textContent;
      if (deep) copy.append(...node.children.map((n) => n.cloneNode(true)));
      return copy;
    },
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
for (const id of ['#main', '#drawer', '#scrim', '.shell', '#dock', '#find-chip', '#said', '#content', '#topbar']) {
  pages[id] = element('DIV');
  pages[id].root = true;
}
const hintLine = element('P');
const docHeard = {};
globalThis.document = {
  hidden: false, activeElement: null, body: element('BODY'),
  createElement: (tag) => element(tag.toUpperCase()), createElementNS: (namespace, tag) => element(tag),
  querySelector: (selector) => pages[selector] ?? null, querySelectorAll: () => [], getElementById: (id) => (id === 'hint' ? hintLine : null),
  addEventListener(type, fn) { (docHeard[type] ||= []).push(fn); },
  removeEventListener(type, fn) { docHeard[type] = (docHeard[type] || []).filter((f) => f !== fn); },
  documentElement: { classList: { add() {}, remove() {} }, style: { setProperty() {}, removeProperty() {} } },
};
document.body.root = true;

// The stand-in server: the offers, and a batch preview with one row per request.
const sent = [];
let offers = null;
globalThis.fetch = async (url, init = {}) => {
  const body = init.body ? JSON.parse(init.body) : null;
  sent.push({ url, body });
  if (url === '/api/discovery/sources') return { ok: true, json: async () => ({ sources: [{ id: 'skills.sh', name: 'skills.sh', kind: 'skills' }, { id: 'anthropics/claude-plugins-official', name: 'Claude plugins', kind: 'github' }] }) };
  if (url === '/api/discovery/search') return { ok: true, json: async () => ({ results: [], clients: [] }) };
  if (url === '/api/library-offers') {
    if (!offers) return { ok: false, status: 500, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => ({ offers }) };
  }
  if (url === '/api/batch/preview') {
    const rows = body.requests.map((r, at) => ({ id: r.id, kind: r.kind, title: r.title, detail: '', project: null, steps: [at], after: [] }));
    const json = { id: `c${sent.length}`, action: 'batch', state: 'previewed', error: null, undo_note: null, steps: body.requests.map(() => ({ client: 'claude_code', name: 'x' })), rows };
    return { ok: true, status: 200, json: async () => json };
  }
  if (/^\/api\/changes\/[^/]+\/apply$/.test(url)) return { ok: true, status: 200, json: async () => ({ id: url.split('/')[3], state: 'verified', error: null }) };
  return { ok: true, status: 200, json: async () => ({}) };
};

const { allBody, libraryRowWords, openLocalLibraryAdd: openLibraryAdd } = await import('../../src/kitden/web/static/js/library-add.js');
const { initLibraryDetails } = await import('../../src/kitden/web/static/js/library-details.js');
const { libraryTree, withWaiting } = await import('../../src/kitden/web/static/js/library-map.js');
const { renderLibrary } = await import('../../src/kitden/web/static/js/library.js');
const { layoutTree: layoutAsIs } = await import('../../src/kitden/web/static/js/map.js');
// The tests here look at the cards, so every group is open out of its stack.
const layoutTree = (tree, options = {}) => layoutAsIs(tree, { spread: new Set(tree.blocks.filter((b) => b.folds).map((b) => b.id)), ...options });
const { closePanel, initPanel, isPanelOpen, panelState } = await import('../../src/kitden/web/static/js/panel.js');
const { reducedMotion } = await import('../../src/kitden/web/static/js/motion.js');
const { data, state } = await import('../../src/kitden/web/static/js/store.js');
const { setHint } = await import('../../src/kitden/web/static/js/parts.js');
const { addToTray, applyTray, cancelTray, endApplied, inTray, keyFor, tray } = await import('../../src/kitden/web/static/js/tray.js');
initPanel();
// Library Details open what the map selects, and the map's "+ Add" opens the panel.
initLibraryDetails();

// The map's answer: superpowers is on in Claude Code and can go to Codex; pr-review is in both.
const none = { skills: [], commands: [], agents: [], hooks: [], mcp_servers: [] };
const plugin = (id, name, fields) => ({ id, name, kind: 'plugin', plugin: `${name}@demo-market`, by: {}, through: {}, items: {}, here: {}, source: 'demo-market', technical: {}, can: { add: [], off: [] }, ...fields });
const MAP = {
  clients: [
    { id: 'claude_code', name: 'Claude Code', state: 'on', words: '1 plugin · 3 skills' },
    { id: 'codex', name: 'Codex', state: 'on', words: '1 plugin · 2 skills' },
    { id: 'cursor', name: 'Cursor', state: 'via', words: 'Via Claude Code' },
  ],
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', items: [
      plugin('p1', 'pr-review', { by: { claude_code: 'on', codex: 'on' }, inside: { ...none, mcp_servers: ['pr-index'] }, count: 1 }),
      plugin('p2', 'superpowers', { by: { claude_code: 'on' }, inside: { ...none, skills: ['planning', 'brainstorming'] }, count: 2, can: { add: ['codex'], off: [] } }),
    ] },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
      { id: 's1', name: 'release-notes', kind: 'skill', by: { claude_code: 'on' }, through: {}, items: {}, here: {}, source: '', technical: {}, skill: 'release-notes@skills', can: { add: ['codex'], off: [] } },
    ] },
  ],
};
// The offers (/api/library-offers): by marketplace, then name.
const NEEDS = 'This skill needs the rest of its plugin. Add the plugin instead.';
const OFFERS = [
  { id: 'db-tools@demo-market', kind: 'plugin', name: 'db-tools', marketplace: 'demo-market', count: 1, unit: 'item', routes: { claude_code: 'ready', codex: 'ready' }, installed: [], refusal: null },
  { id: 'planning@superpowers@demo-market', kind: 'skill', name: 'planning', marketplace: 'demo-market', routes: { codex: 'ready' }, installed: ['claude_code', 'cursor'], refusal: null },
  { id: 'pr-review@demo-market', kind: 'plugin', name: 'pr-review', marketplace: 'demo-market', count: 1, unit: 'item', routes: { claude_code: 'ready', codex: 'ready' }, installed: ['claude_code', 'codex'], refusal: null },
  { id: 'superpowers@demo-market', kind: 'plugin', name: 'superpowers', marketplace: 'demo-market', count: 2, unit: 'skill', routes: { claude_code: 'ready', codex: 'ready' }, installed: ['claude_code'], refusal: null },
  { id: 'rooted@toolbox@team-market', kind: 'skill', name: 'rooted', marketplace: 'team-market', routes: {}, installed: [], refusal: NEEDS },
  { id: 'toolbox@team-market', kind: 'plugin', name: 'toolbox', marketplace: 'team-market', routes: { claude_code: 'ready' }, installed: [], refusal: null },
];

const wait = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms));
const text = (node) => (node.children.length ? node.children.map(text).join(' ') : node.textContent).trim();
const main = pages['#main'];
const drawer = pages['#drawer'];
const map = () => main.children.find((n) => n.classList.contains('map')) || null;
const node = (box, key) => walk(box).find((n) => n.dataset.focus === key) || null;
const find = (fn) => walk(drawer).filter(fn);
const search = () => find((n) => n.tagName === 'INPUT')[0];
const rows = () => find((n) => n.className.split(' ').includes('res'));
const shown = () => rows().filter((n) => !n.hidden);
const row = (name) => rows().find((r) => text(r.children[2].children[0]) === name);
const captions = () => find((n) => n.className === 'add-group');
const pill = () => find((n) => n.className === 'seg sm')[0].children.filter((n) => n.tagName === 'BUTTON');
const rowWords = (r) => [text(r.children[2].children[0]), r.children[2].children[1].textContent, r.children[3].textContent];
const fire = (target, type, event = {}) => { for (const fn of target.listeners[type] || []) fn({ preventDefault() {}, stopPropagation() {}, target, ...event }); };
const press = async (target) => { fire(target, 'click'); await wait(); await wait(); };
const pointer = (type, x, y) => { for (const fn of [...(docHeard[type] || [])]) fn({ type, clientX: x, clientY: y }); };
const bodies = () => tray.rows.map((r) => r.body);

// Most tests look at the cards: every group opens out of its stack first.
function spreadAll(box) {
  for (const n of walk(box).filter((one) => /^block:stack:.*:all$/.test(one.dataset.focus || ''))) n.listeners.click[0]({ target: n });
}
function showMap(sample = MAP) {
  Object.assign(data, { libraryMap: sample, projects: [] });
  data.scope.libraryMap = '';
  Object.assign(state, { view: 'library', mode: 'map', project: '', q: '', selected: null });
  main.replaceChildren();
  setHint('');
  renderLibrary(main);
  if (map()) spreadAll(map());
  settle();
  return map();
}

// The map drawn, then "+ Add plugins" in the page header pressed, and the offers read.
async function open(sample = MAP, rows = OFFERS) {
  offers = rows;
  const box = showMap(sample);
  const add = node(main.children[0], 'add:plugins');
  await press(add);
  await wait(10);
  assert.equal(panelState.current.type, 'discovery', '+ Add opens catalogs first');
  assert.equal(find((n) => n.tagName === 'SELECT').length, 0, 'catalog choices use buttons');
  await press(find((n) => n.tagName === 'BUTTON' && text(n) === 'On this computer')[0]);
  await wait(10);
  return { box, add };
}

async function done() {
  await cancelTray();
  closePanel({ instant: true, focus: false });
  reducedMotion.matches = false;
  await flush();
}

test('the map hint says the decided words', () => {
  showMap();
  assert.equal(hintLine.children.at(-1).textContent, 'Point at a link: its × removes a plugin from that client, or turns a skill off there · drag a plugin onto a client to add it there · click anything for its Details');
});

test('+ Add opens Add a plugin or skill; the pill filters Plugins and Skills', async () => {
  const { add } = await open();
  try {
    assert.equal(isPanelOpen(), true);
    assert.deepEqual(panelState.current, { type: 'library-add' });
    const [head, body, foot] = drawer.children;
    assert.deepEqual([text(head.children[0]), text(head.children[1])], ['Library Close', 'Add a plugin or skill']);
    assert.equal(document.activeElement, search());
    assert.deepEqual([search().placeholder, search().getAttribute('aria-label')], ['Search the marketplaces…', 'Search the marketplaces']);
    assert.deepEqual(pill().map((b) => [b.textContent, b.getAttribute('aria-pressed')]), [['All', 'true'], ['Plugins', 'false'], ['Skills', 'false']]);
    assert.deepEqual(text(foot), 'Click to preview · drag onto a client');
    assert.deepEqual([add.className, add.getAttribute('aria-expanded')], ['btn add icon', 'true']);
    // One group per marketplace, in name order, each with the store icon.
    assert.deepEqual(captions().map(text), ['demo-market', 'team-market']);
    assert.ok(captions().every((c) => c.children[0].dataset.icon === 'store'));
    assert.deepEqual(rows().map((r) => rowWords(r).slice(0, 2)), [
      ['db-tools', 'Plugin · 1 item'], ['planning', 'Skill'], ['pr-review', 'Plugin · 1 item'], ['superpowers', 'Plugin · 2 skills'], ['rooted', NEEDS], ['toolbox', 'Plugin'],
    ]);
    assert.deepEqual(rows().map((r) => r.children[1].children[0].dataset.icon), ['puzzle', 'sparkles', 'puzzle', 'puzzle', 'sparkles', 'puzzle']);
    // A quiet "Add a marketplace…" ends the list.
    const more = body.children.at(-1);
    assert.deepEqual([more.textContent, more.className], ['Add a marketplace…', 'btn ghost small add-more']);
    await press(pill()[1]);
    assert.deepEqual(shown().map((r) => rowWords(r)[0]), ['db-tools', 'pr-review', 'superpowers', 'toolbox']);
    await press(pill()[2]);
    assert.deepEqual(shown().map((r) => rowWords(r)[0]), ['planning', 'rooted']);
    search().value = 'ROOT';
    fire(search(), 'input');
    assert.deepEqual(shown().map((r) => rowWords(r)[0]), ['rooted']);
    assert.deepEqual(captions().map((c) => c.hidden), [true, false]);
    // Only the offers were read: nothing is written, and the tray is empty.
    assert.deepEqual(tray.rows, []);
  } finally {
    await done();
  }
});

test('a row says Added, In every client, its refusal or In preview', () => {
  const [db, planning, pr, superpowers, rooted] = OFFERS;
  assert.deepEqual(libraryRowWords(db), { status: '', off: false, line: 'Plugin · 1 item' });
  assert.deepEqual(libraryRowWords(superpowers, { inTray: true }), { status: 'In preview', off: false, line: 'Plugin · 2 skills' });
  assert.deepEqual(libraryRowWords(pr), { status: 'In every client', off: true, line: 'Plugin · 1 item' });
  assert.deepEqual(libraryRowWords(rooted), { status: '', off: true, line: NEEDS });
  assert.deepEqual(libraryRowWords(planning, { added: new Map([[`|${planning.id}`, ['codex']]]) }), { status: 'Added', off: true, line: 'Skill' });
});

test('a click adds for all projects to every client with a route that lacks it, and a second click takes it out', async () => {
  await open();
  try {
    const db = row('db-tools');
    await press(db);
    await flush();
    assert.deepEqual(bodies(), [{ action: 'plugin.install', targets: [{ client: 'claude_code' }, { client: 'codex' }], params: { plugin: 'db-tools@demo-market' } }]);
    assert.deepEqual(rowWords(db), ['db-tools', 'Plugin · 1 item', 'In preview']);
    assert.ok(db.classList.contains('on'));
    await press(db);
    await flush();
    assert.deepEqual(tray.rows, []);
    assert.deepEqual([rowWords(db)[2], db.classList.contains('on')], ['', false]);
    // superpowers lacks only Codex; a skill goes to the clients it can be copied to.
    await press(row('superpowers'));
    await press(row('planning'));
    await flush();
    assert.deepEqual(bodies(), [
      { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'superpowers@demo-market' } },
      { action: 'skill.install', targets: [{ client: 'codex' }], params: { skill: 'planning@superpowers@demo-market' } },
    ]);
    // A greyed row adds nothing.
    await cancelTray();
    for (const name of ['pr-review', 'rooted']) await press(row(name));
    assert.deepEqual(tray.rows, []);
    // Enter does what a click does.
    fire(row('toolbox'), 'keydown', { key: 'Enter' });
    await flush();
    assert.deepEqual(bodies(), [{ action: 'plugin.install', targets: [{ client: 'claude_code' }], params: { plugin: 'toolbox@team-market' } }]);
  } finally {
    await done();
  }
});

test('after Apply a row says Added, and an Undo frees it', async () => {
  await open();
  try {
    await press(row('db-tools'));
    await flush();
    await applyTray();
    assert.equal(tray.phase, 'applied');
    // The page reads the result, then the tray empties: the panel reads the offers again.
    offers = OFFERS.map((o) => (o.name === 'db-tools' ? { ...o, installed: ['claude_code', 'codex'] } : o));
    const before = sent.filter((s) => s.url === '/api/library-offers').length;
    endApplied();
    await wait(10);
    assert.equal(sent.filter((s) => s.url === '/api/library-offers').length, before + 1);
    assert.deepEqual(rowWords(row('db-tools'))[2], 'Added');
    assert.ok(row('db-tools').classList.contains('done') && row('db-tools').classList.contains('off'));
    // Opened again after an Undo, the read frees it.
    closePanel({ instant: true, focus: false });
    offers = OFFERS;
    await openLibraryAdd();
    await wait(10);
    assert.deepEqual(rowWords(row('db-tools'))[2], '');
  } finally {
    offers = OFFERS;
    await done();
  }
});

test('a plugin no client has shows as a preview card with dashed links while it waits', async () => {
  const { box } = await open();
  try {
    await press(row('db-tools'));
    await flush();
    const id = 'item:new:plugin:db-tools@demo-market';
    const card = node(box, `block:${id}`);
    assert.ok(card, 'a new card');
    assert.equal(card.getAttribute('aria-label'), 'db-tools, Preview · all projects');
    // A meta too long for the card ends in "…"; its title says it whole.
    assert.equal(card.title, 'Preview · all projects. Click to take it out.');
    assert.equal(card.dataset.state, 'preview');
    assert.ok(node(box, `link:client:claude_code>${id}`) && node(box, `link:client:codex>${id}`));
    // It sits in its marketplace's group, after the plugins the map had.
    const model = withWaiting(libraryTree(MAP), tray.rows, '');
    const block = model.blocks.find((b) => b.id === id);
    assert.equal(block.parent, 'group:marketplace:demo-market');
    assert.deepEqual(model.links.filter((l) => l.to === id).map((l) => [l.from, l.kind]), [['client:claude_code', 'preview'], ['client:codex', 'preview']]);
    // A press on the card takes it out, and the card goes.
    card.listeners.click[0]();
    await flush();
    assert.deepEqual(tray.rows, []);
    assert.equal(node(box, `block:${id}`), null);
    // A marketplace the map has no group for gets one, before Your skills; one client says its name.
    await press(row('toolbox'));
    await flush();
    const team = withWaiting(libraryTree(MAP), tray.rows, '');
    const groups = team.blocks.filter((b) => b.kind === 'group' && b.column === 'plugins' && !b.parent).map((b) => b.id);
    assert.deepEqual(groups, ['group:marketplace:demo-market', 'group:marketplace:team-market', 'group:skills']);
    assert.equal(node(box, 'block:item:new:plugin:toolbox@team-market').getAttribute('aria-label'), 'toolbox, Preview · Claude Code');
    // An add for one project draws nothing under another, not even its group.
    const elsewhere = withWaiting(libraryTree(MAP), [{ key: 'k1', body: { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'toolbox@team-market', project: '/work/atlas' } } }], '');
    assert.ok(!elsewhere.blocks.some((b) => b.id === 'group:marketplace:team-market'));
    // A skill inside a plugin is a skill row of its own.
    await press(row('planning'));
    await flush();
    const skill = withWaiting(libraryTree(MAP), tray.rows, '').blocks.find((b) => b.id === 'item:new:skill:planning@superpowers@demo-market');
    assert.deepEqual([skill.kind, skill.h, skill.meta, skill.parent], ['skill', 34, 'Preview · Codex', 'group:marketplace:demo-market']);
    // One the map shows already waits on its own card.
    await press(row('superpowers'));
    await flush();
    assert.equal(node(box, 'block:item:p2').getAttribute('aria-label'), 'superpowers, Preview · Codex');
  } finally {
    await done();
  }
});

// A press on a panel row and moves of the pointer: the map's area is at the window's top left,
// so a map point is a window point.
function layoutOf() {
  return layoutTree(libraryTree(MAP), { open: new Set(), narrow: false });
}
const onto = (id) => { const at = layoutOf().blocks.find((b) => b.id === id); return [at.x + 10, at.y + 10]; };
const tip = (box) => walk(box).find((n) => n.className.split(' ').includes('dragtip')) || null;
const ghost = () => walk(document.body).find((n) => n.className.split(' ').includes('ghost')) || null;

test('a panel row dragged onto Codex adds for Codex only', async () => {
  const { box } = await open();
  try {
    const db = row('db-tools');
    fire(db, 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
    pointer('pointermove', 890, 300);
    assert.ok(db.classList.contains('dragging') && ghost());
    pointer('pointermove', ...onto('client:codex'));
    assert.deepEqual([tip(box).textContent, tip(box).className], ['Add to Codex', 'dragtip on']);
    assert.ok(ghost().classList.contains('over'));
    assert.ok(node(box, 'block:client:codex').className.split(' ').includes('drop'));
    // Cursor gets plugins through Claude Code; Claude Code lacks it too, but only Codex is asked.
    pointer('pointermove', ...onto('client:cursor'));
    assert.equal(tip(box).textContent, 'Cursor gets plugins through Claude Code');
    assert.ok(!ghost().classList.contains('over'));
    pointer('pointermove', ...onto('client:codex'));
    pointer('pointerup', ...onto('client:codex'));
    await flush();
    assert.deepEqual(bodies(), [{ action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'db-tools@demo-market' } }]);
    // The ghost flies back onto its row; the row says In preview and no longer drags.
    assert.equal(ghost(), null);
    assert.ok(!db.classList.contains('dragging'));
    assert.equal(rowWords(db)[2], 'In preview');
    assert.equal(node(box, 'block:item:new:plugin:db-tools@demo-market').getAttribute('aria-label'), 'db-tools, Preview · Codex');
    fire(db, 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
    pointer('pointermove', 880, 300);
    assert.equal(ghost(), null);
    pointer('pointerup', 880, 300);
    // A row that has it everywhere does not drag; a refused drop shakes the client.
    fire(row('pr-review'), 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
    pointer('pointermove', 880, 300);
    assert.equal(ghost(), null);
    pointer('pointerup', 880, 300);
    fire(row('superpowers'), 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
    pointer('pointermove', ...onto('client:claude_code'));
    assert.equal(tip(box).textContent, 'Already in Claude Code');
    pointer('pointerup', ...onto('client:claude_code'));
    await flush();
    assert.ok(node(box, 'block:client:claude_code').animations.some((a) => JSON.stringify(a.keyframes).includes('-7px')));
    assert.equal(bodies().length, 1);
  } finally {
    await done();
  }
});

// A marketplace with seven plugins pages five at a time; the last, zeta, is on in Claude Code and
// can go to Codex.
const BIG = {
  ...MAP,
  groups: [{ ...MAP.groups[0], items: [...MAP.groups[0].items, ...['alpha', 'beta', 'gamma', 'delta'].map((name, at) => plugin(`q${at}`, name, { by: { claude_code: 'on' } })), plugin('p7', 'zeta', { by: { claude_code: 'on' }, can: { add: ['codex'], off: [] } })] }, MAP.groups[1]],
};
const ZETA = { id: 'zeta@demo-market', kind: 'plugin', name: 'zeta', marketplace: 'demo-market', routes: { claude_code: 'ready', codex: 'ready' }, installed: ['claude_code'], refusal: null };
const shownOn = (box, id) => Boolean(node(box, `block:${id}`));

test('in a group that pages, a new card stays in view and an item on another page comes to it', async () => {
  const { box } = await open(BIG, [...OFFERS, ZETA]);
  try {
    assert.ok(shownOn(box, 'stack:group:marketplace:demo-market:after'), 'the group pages');
    await press(row('db-tools'));
    await flush();
    // The new card is never in a stack, and the group pages as it did.
    const id = 'item:new:plugin:db-tools@demo-market';
    assert.ok(shownOn(box, id), 'the new card shows');
    const layout = layoutTree(withWaiting(libraryTree(BIG), tray.rows, ''), { open: new Set(), narrow: false });
    assert.ok(layout.blocks.some((b) => b.id === id));
    assert.equal(layout.blocks.find((b) => b.id === 'stack:group:marketplace:demo-market:after').holds.length, 2);
    // zeta is on the second page: its add brings that page.
    assert.equal(shownOn(box, 'item:p7'), false);
    await press(row('zeta'));
    await flush();
    assert.ok(shownOn(box, 'item:p7'), 'zeta shows');
    assert.equal(node(box, 'block:item:p7').getAttribute('aria-label'), 'zeta, Preview · Codex');
    assert.ok(shownOn(box, id), 'the new card still shows');
  } finally {
    await done();
  }
});

test('two new marketplace groups keep name order, and a new caption opens its Details', async () => {
  const add = (plugin, key) => ({ key, body: { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin } } });
  const model = withWaiting(libraryTree(MAP), [add('toolbox@team-market', 'k1'), add('kit@zz-market', 'k2'), add('kit@alpha-market', 'k3')], '');
  const groups = model.blocks.filter((b) => b.kind === 'group' && b.column === 'plugins' && !b.parent).map((b) => b.id);
  assert.deepEqual(groups, ['group:marketplace:alpha-market', 'group:marketplace:demo-market', 'group:marketplace:team-market', 'group:marketplace:zz-market', 'group:skills']);
  const caption = model.blocks.find((b) => b.id === 'group:marketplace:team-market');
  assert.deepEqual([caption.details, caption.group.kind, caption.group.name], [true, 'marketplace', 'team-market']);
  const { box } = await open();
  try {
    await press(row('toolbox'));
    await flush();
    const shown = node(box, 'block:group:marketplace:team-market');
    assert.ok(shown, 'the caption is a button');
    shown.listeners.click[0]();
    await flush();
    await wait(10);
    const [head] = drawer.children;
    assert.deepEqual([text(head.children[0]), text(head.children[1])].map((t) => t.split(' ')[0]), ['Marketplace', 'team-market']);
  } finally {
    await done();
  }
});

test('an add for the same clients in another order is the same tray row', async () => {
  const body = (...clients) => ({ action: 'plugin.install', targets: clients.map((client) => ({ client })), params: { plugin: 'db-tools@demo-market' } });
  assert.equal(keyFor(body('codex', 'claude_code')), keyFor(body('claude_code', 'codex')));
  assert.equal(keyFor({ ...body('cursor', 'codex'), action: 'skill.install' }), keyFor({ ...body('codex', 'cursor'), action: 'skill.install' }));
  // Other changes keep their order.
  assert.notEqual(keyFor({ ...body('codex', 'claude_code'), action: 'marketplace.add' }), keyFor({ ...body('claude_code', 'codex'), action: 'marketplace.add' }));
  // The List's form picked Codex first: the panel's click finds the same row and takes it out.
  await open();
  try {
    addToTray(body('codex', 'claude_code'));
    await flush();
    assert.ok(inTray(keyFor(allBody(OFFERS[0]))));
    assert.equal(rowWords(row('db-tools'))[2], 'In preview');
    await press(row('db-tools'));
    await flush();
    assert.deepEqual(tray.rows, []);
  } finally {
    await done();
  }
});

test("a new card gives way to the real card after the read that follows Apply", async () => {
  const { box } = await open();
  try {
    await press(row('db-tools'));
    await flush();
    assert.ok(shownOn(box, 'item:new:plugin:db-tools@demo-market'));
    await applyTray();
    // The page reads again: db-tools is on in both clients now, and the tray empties.
    const read = { ...MAP, groups: [{ ...MAP.groups[0], items: [plugin('p0', 'db-tools', { by: { claude_code: 'on', codex: 'on' }, inside: { ...none, mcp_servers: ['db-query'] }, count: 1 }), ...MAP.groups[0].items] }, MAP.groups[1]] };
    data.libraryMap = read;
    main.replaceChildren();
    renderLibrary(main);
    endApplied();
    await flush();
    const now = map();
    assert.equal(shownOn(now, 'item:new:plugin:db-tools@demo-market'), false);
    assert.equal(node(now, 'block:item:p0').getAttribute('aria-label'), 'db-tools, 1 item, On');
  } finally {
    await done();
  }
});

test('Add a marketplace… opens the marketplace form', async () => {
  await open();
  try {
    await press(drawer.children[1].children.at(-1));
    const [head] = drawer.children;
    assert.deepEqual([text(head.children[0]), text(head.children[1])], ['Add marketplace Close', 'From a link']);
    assert.ok(find((n) => n.tagName === 'INPUT').some((n) => n.placeholder === 'owner/repo, a github.com address, or a folder'));
  } finally {
    await done();
  }
});

test('under reduced motion it lands at once', async () => {
  reducedMotion.matches = true;
  const { box } = await open();
  try {
    const motions = () => [drawer, box, document.body].flatMap((root) => walk(root)).flatMap((n) => n.animations).length;
    const before = motions();
    await press(pill()[1]);
    search().value = 'x';
    fire(search(), 'input');
    search().value = '';
    fire(search(), 'input');
    await press(row('db-tools'));
    await flush();
    fire(row('superpowers'), 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
    pointer('pointermove', 880, 300);
    pointer('pointerup', 880, 300);
    await flush();
    // The ghost is gone, the card is in place, and nothing moved.
    assert.equal(ghost(), null);
    assert.ok(node(box, 'block:item:new:plugin:db-tools@demo-market'));
    assert.equal(motions(), before);
    // Nothing stays at opacity 0.
    assert.ok([drawer, box].flatMap((root) => walk(root)).every((n) => n.style.opacity !== '0' || n.className === 'ink'));
  } finally {
    await done();
  }
});

test('the panels show no path, address or command, and use no inline style or markup', () => {
  for (const name of ['add-panel.js', 'library-add.js', 'gateway-add.js']) {
    const code = readFileSync(new URL(`../../src/kitden/web/static/js/${name}`, import.meta.url), 'utf8');
    assert.doesNotMatch(code, /innerHTML|cssText|style\s*=|\.style\./, name);
    for (const field of ['url', 'command', 'args', 'path']) assert.doesNotMatch(code, new RegExp(`row\\.${field}\\b`), name);
  }
});

test('catalog folder choices stay inline and a failed read stops progress', async () => {
  const original = globalThis.fetch;
  const { openDiscovery } = await import('../../src/kitden/web/static/js/discovery.js');
  const calls = [];
  let success = false;
  let dragged;
  globalThis.fetch = async (url, init = {}) => {
    const request = init.body ? JSON.parse(init.body) : {};
    if (url === '/api/discovery/search') return { ok: true, json: async () => ({ clients: ['codex'], results: [{ id: 'ambiguous', name: 'tidy', kind: 'skill', repo: 'acme/skills', installed: [] }] }) };
    if (url === '/api/discovery/details') {
      calls.push(request.id);
      return request.id === 'ambiguous'
        ? { ok: true, json: async () => ({ choices: [{ id: 'exact', name: 'tidy', kind: 'skill', path: 'one/tidy' }] }) }
        : success
          ? { ok: true, json: async () => ({ id: 'exact', name: 'tidy', kind: 'skill', path: 'one/tidy', refusal: 'Read only fixture.' }) }
          : { ok: false, status: 400, json: async () => ({ detail: 'Source unavailable.' }) };
    }
    return original(url, init);
  };
  try {
    await openDiscovery("mcp", { drag: (_event, row) => { dragged = { ...row }; } });
    await flush();
    const result = find((n) => n.classList.contains('res') && text(n).includes('tidy'))[0];
    assert.ok(result);
    await press(result);
    await flush();
    assert.ok(find((n) => n.tagName === 'H2' && text(n) === 'Choose a skill').length);
    await press(find((n) => n.tagName === 'BUTTON' && text(n) === 'tidy')[0]);
    await flush();
    assert.deepEqual(calls, ['ambiguous', 'exact']);
    assert.ok(find((n) => n.getAttribute('role') === 'alert' && text(n) === 'Source unavailable.').length);
    assert.equal(find((n) => n.getAttribute('role') === 'progressbar').length, 0);
    assert.equal(find((n) => n.classList.contains('catalog-loading') || n.classList.contains('catalog-progress')).length, 0);
    success = true;
    await press(result);
    await flush();
    await press(find((n) => n.tagName === 'BUTTON' && text(n) === 'tidy')[0]);
    await flush();
    for (const listener of result.listeners.pointerdown) listener({});
    assert.equal(dragged.id, 'exact', 'drag uses the folder selected in details');
    assert.equal(dragged.path, 'one/tidy');

  } finally {
    globalThis.fetch = original;
    await done();
  }
});

test('Read more shows a long description once, and a short one has no Read more', async () => {
  const original = globalThis.fetch;
  const { openDiscovery } = await import('../../src/kitden/web/static/js/discovery.js');
  const long = `Draws a spread ${'and reads the next card '.repeat(12)}to the end.`;
  const about = { wordy: long, brief: 'Draws a spread.' };
  globalThis.fetch = async (url, init = {}) => {
    const request = init.body ? JSON.parse(init.body) : {};
    if (url === '/api/discovery/search') return { ok: true, json: async () => ({ clients: ['codex'], results: Object.keys(about).map((id) => ({ id, name: id, kind: 'skill', repo: 'acme/skills', installed: [] })) }) };
    if (url === '/api/discovery/details') return { ok: true, json: async () => ({ id: request.id, name: request.id, kind: 'skill', description: about[request.id], refusal: 'Read only fixture.' }) };
    return original(url, init);
  };
  const copies = () => find((n) => n.tagName === 'P' && n.textContent.startsWith('Draws a spread'));
  const toggle = () => find((n) => n.tagName === 'DETAILS' && text(n.children[0]) === 'Read more');
  const open = async (name) => {
    await press(find((n) => n.classList.contains('res') && text(n).includes(name))[0]);
    await flush();
  };
  try {
    await openDiscovery('all');
    await flush();
    for (const listener of find((n) => n.tagName === 'FORM')[0].listeners.submit) listener({ preventDefault() {} });
    await flush();
    await open('wordy');
    assert.equal(toggle().length, 1);
    assert.equal(copies().length, 1);
    assert.ok(copies()[0].textContent.endsWith('…'), 'closed, the text is cut');
    toggle()[0].open = true;
    fire(toggle()[0], 'toggle');
    assert.deepEqual(copies().map((n) => n.textContent), [long], 'open, the full text is there once');
    toggle()[0].open = false;
    fire(toggle()[0], 'toggle');
    assert.equal(copies().length, 1);
    assert.ok(copies()[0].textContent.endsWith('…'), 'closed again, the text is cut');
    await open('brief');
    assert.deepEqual(copies().map((n) => n.textContent), ['Draws a spread.']);
    assert.equal(toggle().length, 0);
  } finally {
    globalThis.fetch = original;
    await done();
  }
});

test('catalog search says when results are cut and shows the next page', async () => {
  const original = globalThis.fetch;
  const { openDiscovery } = await import('../../src/kitden/web/static/js/discovery.js');
  const offsets = [];
  const row = (n) => ({ id: `r${n}`, name: `skill-${n}`, kind: 'skill', repo: 'acme/skills', installed: [] });
  globalThis.fetch = async (url, init = {}) => {
    if (url === '/api/discovery/search') {
      const offset = JSON.parse(init.body).offset || 0; offsets.push(offset);
      const results = Array.from({ length: offset ? 10 : 60 }, (_, i) => row(offset + i));
      return { ok: true, json: async () => ({ clients: [], results, total: 70 }) };
    }
    return original(url, init);
  };
  try {
    await openDiscovery('all');
    await flush();
    // An earlier test left a saved answer for this window; search again.
    for (const listener of find((n) => n.tagName === 'FORM')[0].listeners.submit) listener({ preventDefault() {} });
    await flush();
    assert.ok(find((n) => text(n) === 'Showing 60 of 70 results').length);
    await press(find((n) => n.tagName === 'BUTTON' && text(n) === 'Show 10 more')[0]);
    await flush();
    assert.deepEqual(offsets.slice(-2), [0, 60]);
    assert.ok(find((n) => text(n) === '70 results').length);
    assert.equal(find((n) => n.classList.contains('res')).length, 70);
    assert.equal(find((n) => n.tagName === 'BUTTON' && text(n).startsWith('Show ')).length, 0);
  } finally {
    globalThis.fetch = original;
    await done();
  }
});

test('a pick search sends nothing until Search: the name only fills the box; Back, no source block', async () => {
  const { openDiscovery } = await import('../../src/kitden/web/static/js/discovery.js');
  const NAME = 'zqx-private-skill-4417';
  const backs = [];
  const asked = () => sent.filter((s) => s.url !== '/api/discovery/sources');
  try {
    sent.length = 0;
    await openDiscovery('skill', { pick: { label: `Use for ${NAME}`, use() {}, back: () => backs.push(1) }, title: 'Choose a public copy', query: NAME });
    await flush();
    assert.equal(search().value, NAME);
    // A filter, a source button and typing in the box send nothing either.
    for (const label of ['Plugins', 'All', 'Skills', 'Claude plugins', 'skills.sh']) {
      await press(find((n) => n.tagName === 'BUTTON' && text(n) === label)[0]);
    }
    fire(search(), 'input');
    await wait(400);
    await flush();
    assert.deepEqual(asked(), []);
    assert.ok(!sent.some((s) => JSON.stringify(s).includes(NAME)));
    // No source management while picking.
    assert.equal(find((n) => n.tagName === 'DETAILS').length, 0);
    assert.equal(find((n) => n.tagName === 'BUTTON' && text(n) === 'Sources').length, 0);
    // Search: exactly the search asked.
    for (const listener of find((n) => n.tagName === 'FORM')[0].listeners.submit) listener({ preventDefault() {} });
    await flush();
    assert.deepEqual(asked(), [{ url: '/api/discovery/search', body: { source: 'skills.sh', query: NAME, kind: 'skill' } }]);
    // Back hands the panel back.
    await press(find((n) => n.tagName === 'BUTTON' && text(n) === 'Back')[0]);
    assert.equal(backs.length, 1);
  } finally {
    await done();
  }
});

test('MCP sources exclude the built-in plugin catalog but keep personal GitHub sources', async () => {
  const { sourceFitsPage } = await import('../../src/kitden/web/static/js/discovery.js');
  const plugins = { id: 'anthropics/claude-plugins-official', kind: 'github' };
  assert.equal(sourceFitsPage(plugins, 'mcp'), false);
  assert.equal(sourceFitsPage(plugins, 'all'), true);
  assert.equal(sourceFitsPage({ id: 'mcp-registry', kind: 'mcp' }, 'mcp'), true);
  assert.equal(sourceFitsPage({ id: 'skills.sh', kind: 'skills' }, 'mcp'), false);
  assert.equal(sourceFitsPage({ id: 'owner/servers', kind: 'github' }, 'mcp'), true);
});

test('the map has no Add a plugin card: "+ Add" in the head is the one door to the catalog', () => {
  offers = OFFERS;
  const box = showMap();
  assert.equal(node(box, 'block:addslot:plugins'), null);
  assert.equal(walk(box).some((n) => n.className && String(n.className).includes('addslot')), false);
});

test('Library discovery keeps its plugin and skill filters', async () => {
  const original = globalThis.fetch;
  const { openDiscovery } = await import('../../src/kitden/web/static/js/discovery.js');

  try {
    await openDiscovery('all');
    await flush();

    const filters = find((n) =>
      n.classList.contains('discovery-filters')
    );

    assert.equal(filters.length, 1);
  } finally {
    globalThis.fetch = original;
    await done();
  }
});
// With a project picked. What atlas, website and All projects answer for the map, by project; a
// project with no answer here fails its read. `held`: each map read waits for it.
const { loadLibraryMap, setBusy, setRenderer } = await import('../../src/kitden/web/static/js/store.js');
const { openLibraryAdd: openCatalogs } = await import('../../src/kitden/web/static/js/library-add.js');
const PROJECTS = [{ id: 'atlas', path: '/home/u/work/atlas', exists: true }, { id: 'website', path: '/home/u/work/website', exists: true }];
const CODEX_PLUGIN = 'Codex plugins are for all projects.';
const CURSOR_PLUGIN = 'To add a plugin to one project in Cursor: Customize → Plugins, Install, then choose the project scope.';
const TRUST = 'To add it to website, trust website in Codex first.';
const PLUGINS_HERE = { codex: CODEX_PLUGIN, cursor: CURSOR_PLUGIN };
const TRUSTED = { ...MAP, not_here: { plugin: PLUGINS_HERE, skill: {} } };
const UNTRUSTED = { ...MAP, not_here: { plugin: PLUGINS_HERE, skill: { codex: TRUST } } };
const UNREAD = 'Could not load the library map.';
const NOTE = 'Adds to atlas only.';
const own = (name, by, fields = {}) => ({ id: `own-${name}`, name, kind: 'skill', by, through: {}, items: {}, here: {}, source: '', technical: {}, skill: `project/${name}`, can: { add: [], off: [], not_here: {} }, ...fields });
const withOwn = (sample, ...items) => ({ ...sample, groups: [...sample.groups, { key: 'project', name: 'Only this project', icon: 'folder', kind: 'project', items }] });
const EVERYWHERE = { claude_code: 'ready', codex: 'ready', cursor: 'ready' };
const FREE = { ...OFFERS[1], routes: EVERYWHERE, installed: [] };
const changed = (id, fields) => OFFERS.map((o) => (o.id === id ? { ...o, ...fields } : o));

const maps = {};
let held = null;
const plainFetch = globalThis.fetch;
globalThis.fetch = async (url, init) => {
  if (!url.startsWith('/api/library-map')) return plainFetch(url, init);
  sent.push({ url, body: null });
  if (held) await held;
  const answer = maps[new URL(url, 'http://localhost').searchParams.get('project') || ''];
  return answer ? { ok: true, status: 200, json: async () => answer } : { ok: false, status: 500, json: async () => ({}) };
};
const mapReads = () => sent.filter((s) => s.url.startsWith('/api/library-map')).length;
const offerReads = () => sent.filter((s) => s.url === '/api/library-offers').length;

// Pick a project ("" for all) and read its map; the page draws it when it was read.
async function pick(project, sample = TRUSTED) {
  closePanel({ instant: true, focus: false });
  showMap(MAP);
  data.projects = PROJECTS;
  state.project = project;
  maps[project] = sample;
  await loadLibraryMap();
  if (!sample) return null;
  main.replaceChildren();
  renderLibrary(main);
  spreadAll(map());
  settle();
  return map();
}
async function openLocal(project, sample = TRUSTED, rows = OFFERS) {
  offers = rows;
  const box = await pick(project, sample);
  await openLibraryAdd();
  await wait(10);
  return box;
}
async function leaveProject() {
  held = null;
  await done();
  for (const key of Object.keys(maps)) delete maps[key];
  state.project = '';
  data.projects = [];
  offers = OFFERS;
}
const lastRow = () => tray.rows.at(-1);
const targetsOf = (body) => body.targets.map((t) => t.client);

test('in a project a click adds only where the project can take it', async () => {
  try {
    await openLocal('atlas');
    await press(row('db-tools'));
    await flush();
    assert.deepEqual(bodies(), [{ action: 'plugin.install', targets: [{ client: 'claude_code' }], params: { plugin: 'db-tools@demo-market', project: 'atlas' } }]);
    assert.equal(lastRow().note, NOTE);
    assert.equal(rowWords(row('db-tools'))[2], 'In preview');
    await cancelTray();
    // A drag says the same: Codex cannot take a plugin here, and Claude Code can.
    const box = map();
    fire(row('db-tools'), 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
    pointer('pointermove', 890, 300);
    pointer('pointermove', ...onto('client:codex'));
    assert.equal(tip(box).textContent, CODEX_PLUGIN);
    pointer('pointermove', ...onto('client:claude_code'));
    assert.equal(tip(box).textContent, 'Add to Claude Code');
    pointer('pointerup', 880, 300);
    await flush();
    assert.deepEqual(bodies(), []);
    // A project Codex does not trust: the skill goes to the other two.
    await openLocal('website', UNTRUSTED, [FREE]);
    await press(row('planning'));
    await flush();
    assert.deepEqual(bodies(), [{ action: 'skill.install', targets: [{ client: 'claude_code' }, { client: 'cursor' }], params: { skill: FREE.id, project: 'website' } }]);
  } finally {
    await leaveProject();
  }
});

test('a row the project cannot take is greyed and says why', async () => {
  try {
    await openLocal('atlas');
    const superpowers = row('superpowers');
    assert.deepEqual(rowWords(superpowers), ['superpowers', CODEX_PLUGIN, '']);
    assert.ok(superpowers.classList.contains('off'));
    await press(superpowers);
    await flush();
    assert.deepEqual(tray.rows, []);
    // The server's own refusal of a row comes first.
    assert.equal(rowWords(row('rooted'))[1], NEEDS);
  } finally {
    await leaveProject();
  }
});

test('the reason is of a client that was taken out', async () => {
  try {
    const every = { ...FREE, installed: ['claude_code', 'codex', 'cursor'] };
    const noRoute = { ...FREE, id: 'tidy@x', name: 'tidy', routes: { claude_code: 'ready' }, installed: ['claude_code'] };
    await openLocal('website', UNTRUSTED, [every, noRoute]);
    assert.deepEqual(rowWords(row('planning')), ['planning', 'Skill', 'In every client']);
    assert.deepEqual(rowWords(row('tidy')), ['tidy', 'Skill', 'In every client']);
  } finally {
    await leaveProject();
  }
});

test('a skill this project already has is not offered to the client that has it', async () => {
  const clicked = async (sample) => {
    await openLocal('atlas', sample, [FREE]);
    await press(row('planning'));
    await flush();
    const targets = targetsOf(bodies()[0]);
    await cancelTray();
    return targets;
  };
  try {
    assert.deepEqual(await clicked(withOwn(TRUSTED, own('planning', { claude_code: 'on' }))), ['codex', 'cursor']);
    // One that comes only through another client is not there itself.
    assert.deepEqual(await clicked(withOwn(TRUSTED, own('planning', { claude_code: 'on', cursor: 'via' }))), ['codex', 'cursor']);
    const [market, skills] = TRUSTED.groups;
    const parts = { planning: { skill: FREE.id, add: [], not_here: {}, has: ['claude_code'] } };
    const inPlugin = { ...TRUSTED, groups: [{ ...market, items: market.items.map((i) => (i.name === 'superpowers' ? { ...i, skills: { add: [], not_here: {}, parts } } : i)) }, skills] };
    assert.deepEqual(await clicked(inPlugin), ['codex', 'cursor']);
    // Codex's own skill of that name is another skill.
    const builtIn = { ...TRUSTED, groups: [...TRUSTED.groups, { key: 'built_in_codex', name: 'Built into Codex', icon: 'box', kind: 'built_in', items: [own('planning', { codex: 'on' })] }] };
    assert.deepEqual(await clicked(builtIn), ['claude_code', 'codex', 'cursor']);
  } finally {
    await leaveProject();
  }
});

test('Added belongs to the project it was added in', async () => {
  const has = withOwn(TRUSTED, own('planning', { claude_code: 'on', codex: 'on', cursor: 'on' }));
  try {
    await openLocal('atlas', TRUSTED, [FREE]);
    await press(row('planning'));
    await flush();
    await applyTray();
    maps.atlas = has;
    await loadLibraryMap();
    endApplied();
    await wait(10);
    assert.equal(rowWords(row('planning'))[2], 'Added');
    // All projects: it is free there.
    await openLocal('', MAP, [FREE]);
    assert.equal(rowWords(row('planning'))[2], '');
    assert.equal(row('planning').classList.contains('off'), false);
    await openLocal('atlas', has, [FREE]);
    assert.equal(rowWords(row('planning'))[2], 'Added');
    // After an Undo and a read it is free again in atlas.
    maps.atlas = TRUSTED;
    await loadLibraryMap();
    setBusy(false);
    await wait(10);
    assert.equal(rowWords(row('planning'))[2], '');
  } finally {
    await leaveProject();
  }
});

test("a press in one project leaves another project's add", async () => {
  const TIDY = { ...FREE, id: 'tidy@superpowers@demo-market', name: 'tidy' };
  const projects = () => bodies().map((b) => b.params.project || '');
  try {
    for (const first of ['atlas', '']) {
      await openLocal(first, first ? TRUSTED : MAP, [TIDY]);
      await press(row('tidy'));
      await flush();
      await openLocal('website', TRUSTED, [TIDY]);
      assert.equal(rowWords(row('tidy'))[2], '');
      await press(row('tidy'));
      await flush();
      assert.deepEqual(projects(), [first, 'website']);
      assert.ok(bodies().every((b) => b.params.skill === TIDY.id && b.targets.length === 3));
      await press(row('tidy'));
      await flush();
      assert.deepEqual(projects(), [first]);
      await cancelTray();
    }
  } finally {
    await leaveProject();
  }
});

test('a waiting add for one client is in preview in its own view', async () => {
  try {
    await openLocal('atlas', TRUSTED, [FREE]);
    await addToTray({ action: 'skill.install', targets: [{ client: 'claude_code' }], params: { skill: FREE.id, project: 'atlas' } });
    await flush();
    assert.equal(rowWords(row('planning'))[2], 'In preview');
    await press(row('planning'));
    await flush();
    assert.deepEqual(tray.rows, []);
  } finally {
    await leaveProject();
  }
});

// A wide window: Details float, and a panel that loads shows its skeleton.
async function wide(run) {
  const was = globalThis.matchMedia;
  globalThis.matchMedia = (query) => ({ matches: query.includes('min-width'), addEventListener() {} });
  try {
    await run();
  } finally {
    globalThis.matchMedia = was;
  }
}
const said = (words) => find((n) => n.tagName === 'P' && n.textContent === words).length;
const buttonOf = (label) => find((n) => n.tagName === 'BUTTON' && text(n) === label)[0];

test('with a project picked the panel waits for its map', () => wide(async () => {
  const drawn = [];
  setRenderer(() => drawn.push(state.project));
  try {
    for (const mode of ['map', 'list']) {
      offers = OFFERS;
      await pick('atlas', null);
      state.mode = mode;
      drawn.length = 0;
      let letGo;
      held = new Promise((resolve) => { letGo = resolve; });
      const opened = openLibraryAdd();
      await wait(200);
      assert.equal(panelState.current.type, 'loading');
      assert.equal(find((n) => n.className === 'sk').length > 0, true, 'the skeleton');
      assert.equal(rows().length, 0);
      letGo();
      held = null;
      await opened;
      await wait(200);
      assert.equal(said(UNREAD), 1);
      assert.equal(rows().length, 0);
      const before = [mapReads(), offerReads()];
      maps.atlas = TRUSTED;
      await press(buttonOf('Try again'));
      await wait(200);
      assert.deepEqual([mapReads(), offerReads()], before.map((n) => n + 1), 'both are read again');
      assert.equal(said(UNREAD), 0);
      assert.equal(rows().length, OFFERS.length);
      // The page had no map either: it draws the one that came.
      assert.deepEqual(drawn, ['atlas']);
      // A later read that fails leaves the rows, by the last good answer.
      maps.atlas = null;
      await loadLibraryMap();
      setBusy(false);
      await wait(10);
      assert.equal(rows().length, OFFERS.length);
      assert.equal(rowWords(row('superpowers'))[1], CODEX_PLUGIN);
    }
    // All projects needs no map, as before.
    await pick('website', TRUSTED);
    await pick('', null);
    await openLibraryAdd();
    await wait(200);
    assert.equal(rows().length, OFFERS.length);
    // Offers that cannot be read keep their own words.
    await pick('atlas', TRUSTED);
    offers = null;
    await openLibraryAdd();
    await wait(200);
    assert.equal(said('Could not read the marketplaces.'), 1);
  } finally {
    setRenderer(() => {});
    await leaveProject();
  }
}));

test('the foot says how Cursor gets plugins, in a project too', async () => {
  const foot = () => text(drawer.children[2]);
  data.clients = [{ id: 'cursor', status: 'found' }];
  try {
    await openLocal('', MAP);
    assert.equal(foot(), 'Click to preview · drag onto a client · Cursor gets plugins through Claude Code');
    await openLocal('atlas');
    assert.equal(foot(), 'Click to preview · drag onto a client · Cursor gets plugins through Claude Code');
  } finally {
    data.clients = null;
    await leaveProject();
  }
});

// The catalogs with these results; `details[id]` is what a result's details answer (its own fields
// unless said).
const RESULT = { id: 'o1', name: 'canvas', kind: 'skill', repo: 'acme/skills', installed: [] };
async function catalogs(results, run, { details = {}, clients = ['claude_code', 'codex', 'cursor'] } = {}) {
  const before = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    const request = init.body ? JSON.parse(init.body) : {};
    if (url === '/api/discovery/search') return { ok: true, json: async () => ({ clients, results: results.map((r) => ({ ...r })) }) };
    if (url === '/api/discovery/details') {
      const found = results.find((r) => r.id === request.id);
      return { ok: true, json: async () => ({ id: found.id, name: found.name, kind: found.kind, description: 'Draws.', ...details[found.id] }) };
    }
    return before(url, init);
  };
  try {
    await run();
  } finally {
    globalThis.fetch = before;
    await leaveProject();
  }
}
// Open the catalogs and search again: an earlier search is kept for the window.
async function openAndSearch() {
  await openCatalogs();
  await flush();
  for (const listener of find((n) => n.tagName === 'FORM')[0].listeners.submit) listener({ preventDefault() {} });
  await flush();
}
const result = (name) => find((n) => n.classList.contains('res') && text(n).includes(name))[0];
const statusOf = (name) => walk(result(name)).find((n) => n.classList.contains('st')).textContent;
const drags = (name) => [result(name).classList.contains('drags'), walk(result(name)).some((n) => n.classList.contains('grip'))];
const boxes = () => find((n) => n.tagName === 'INPUT' && n.type === 'checkbox').map((n) => n.value);
const look = async (name) => { await press(result(name)); await flush(); };
function dragOnto(name, client) {
  fire(result(name), 'pointerdown', { button: 0, pointerId: 1, clientX: 900, clientY: 300 });
  pointer('pointermove', 890, 300);
  const lifted = Boolean(ghost());
  pointer('pointermove', ...onto(`client:${client}`));
  const says = lifted ? tip(map()).textContent : null;
  pointer('pointerup', 880, 300);
  return says;
}

test('the catalogs wait for the map of the project picked', () => catalogs([RESULT], async () => {
  await pick('atlas', null);
  let letGo;
  held = new Promise((resolve) => { letGo = resolve; });
  const opened = openCatalogs();
  await flush();
  assert.equal(find((n) => n.getAttribute('aria-label') === 'Loading catalogs').length, 1);
  assert.equal(result('canvas'), undefined);
  letGo();
  held = null;
  await opened;
  await flush();
  assert.equal(said(UNREAD), 1);
  assert.equal(result('canvas'), undefined);
  const sources = () => sent.filter((s) => s.url === '/api/discovery/sources').length;
  const before = [mapReads(), sources()];
  maps.atlas = TRUSTED;
  await press(buttonOf('Try again'));
  await flush();
  assert.deepEqual([mapReads(), sources()], before.map((n) => n + 1), 'both are read again');
  assert.equal(said(UNREAD), 0);
  assert.equal(search().getAttribute('aria-label'), 'Search catalogs');
  // All projects needs no map.
  await pick('website', TRUSTED);
  await pick('', null);
  await openAndSearch();
  assert.ok(result('canvas'));
}));

test('the catalog has no box for the project', () => {
  const PLUGIN = { id: 'o2', name: 'linter', kind: 'plugin', repo: 'acme/plugins', installed: [] };
  return catalogs([RESULT, PLUGIN], async () => {
    await pick('atlas');
    await openAndSearch();
    await look('canvas');
    assert.ok(!text(drawer).includes('Only this project'));
    assert.deepEqual(boxes(), ['claude_code', 'codex', 'cursor']);
    const box = find((n) => n.tagName === 'INPUT' && n.value === 'codex')[0];
    box.checked = true;
    fire(box, 'change');
    for (const listener of find((n) => n.tagName === 'FORM' && n.className === 'form').at(-1).listeners.submit) listener({ preventDefault() {} });
    await flush();
    assert.deepEqual(bodies(), [{ action: 'skill.install', targets: [{ client: 'codex' }], params: { discovery: 'o1', skill: 'canvas', project: 'atlas' } }]);
    assert.equal(lastRow().note, NOTE);
    await cancelTray();
    await look('linter');
    assert.deepEqual(boxes(), ['claude_code']);
    assert.equal(said(CODEX_PLUGIN), 1);
    assert.equal(said(CURSOR_PLUGIN), 1);
    assert.equal(dragOnto('linter', 'codex'), CODEX_PLUGIN);
    assert.equal(dragOnto('linter', 'claude_code'), 'Add to Claude Code');
    // All projects: both clients that take a plugin, no line, and a body with no project.
    await pick('');
    await openAndSearch();
    await look('linter');
    assert.deepEqual(boxes(), ['claude_code', 'codex']);
    assert.equal(said(CODEX_PLUGIN) + said(CURSOR_PLUGIN), 0);
    assert.equal(dragOnto('linter', 'codex'), 'Add to Codex');
  });
});

test('a catalog plugin that no client can take here says why and does not drag', () => {
  const PLUGIN = { id: 'o2', name: 'linter', kind: 'plugin', repo: 'acme/plugins', installed: [] };
  return catalogs([PLUGIN], async () => {
    await pick('atlas');
    await openAndSearch();
    assert.deepEqual(drags('linter'), [false, false]);
    await look('linter');
    assert.deepEqual(boxes(), []);
    assert.equal(said(CODEX_PLUGIN), 1);
    // Cursor is not found: nothing is said of it.
    assert.equal(said(CURSOR_PLUGIN), 0);
    assert.equal(said('Already installed, or no supported client is available.'), 0);
  }, { clients: ['codex'] });
});

const HAS = withOwn(TRUSTED, own('canvas', { codex: 'on', cursor: 'on' }));

test('an online skill of another project is free here', () => catalogs([{ ...RESULT, installed: ['codex', 'cursor'] }], async () => {
  await pick('website');
  await openAndSearch();
  const freeHere = () => {
    assert.equal(statusOf('canvas'), '');
    assert.deepEqual(drags('canvas'), [true, true]);
    assert.equal(dragOnto('canvas', 'codex'), 'Add to Codex');
  };
  freeHere();
  await look('canvas');
  assert.deepEqual(boxes(), ['claude_code', 'codex', 'cursor']);
  freeHere();
  await pick('atlas', HAS);
  await openAndSearch();
  const heldHere = () => {
    assert.equal(statusOf('canvas'), 'Installed');
    assert.deepEqual(drags('canvas'), [false, false]);
    assert.equal(dragOnto('canvas', 'claude_code'), null);
  };
  heldHere();
  await look('canvas');
  assert.deepEqual(boxes(), ['claude_code']);
  heldHere();
}));

test('a result resolved to another name is asked again', () => catalogs([{ ...RESULT, id: 'o1', name: 'drawing' }, { ...RESULT, id: 'o2', name: 'canvas', installed: ['codex'] }], async () => {
  await pick('atlas', HAS);
  await openAndSearch();
  // The rows keep the words they were drawn with.
  assert.deepEqual([statusOf('drawing'), statusOf('canvas')], ['', 'Installed']);
  assert.deepEqual(drags('drawing'), [true, true]);
  await look('drawing');
  assert.equal(statusOf('drawing'), 'Installed');
  assert.deepEqual(drags('drawing'), [false, false]);
  assert.equal(dragOnto('drawing', 'claude_code'), null);
  assert.deepEqual(boxes(), ['claude_code']);
  // The other way: a held one is another skill, and is free.
  await look('canvas');
  assert.equal(statusOf('canvas'), '');
  assert.deepEqual(drags('canvas'), [true, true]);
  assert.equal(dragOnto('canvas', 'codex'), 'Add to Codex');
  assert.deepEqual(boxes(), ['claude_code', 'codex', 'cursor']);
  // All projects, from the same search: what the search gave.
  await pick('', MAP);
  await openCatalogs();
  await flush();
  const states = find((n) => n.classList.contains('res')).map((n) => walk(n).find((one) => one.classList.contains('st')).textContent);
  assert.deepEqual(states, ['', 'Installed']);
}, { details: { o1: { name: 'canvas' }, o2: { name: 'sketch' } } }));
