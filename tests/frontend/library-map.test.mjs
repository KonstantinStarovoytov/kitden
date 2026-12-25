import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Library's map drawn in a small browser (as in gateway-page.test.mjs): elements, the page's
// fixed parts, and frames and a clock that only the test moves.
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
// What watches the page (library-map.js watches #main): `changed(target)` runs the watchers of it.
const watchers = [];
globalThis.MutationObserver = class { constructor(fn) { this.fn = fn; } observe(target) { watchers.push({ target, fn: this.fn }); } };
const changed = (target) => { for (const w of watchers.filter((one) => one.target === target)) w.fn([]); };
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
    matches: () => false,
    scrollIntoView() {},
    getBoundingClientRect: () => ({ left: 0, right: 100, top: 0, bottom: 20, width: 100, height: 20 }),
    closest: () => null,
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
// The top search box (index.html label.search): its input, where the map puts its filter.
const searchBox = element('LABEL');
searchBox.className = 'search';
searchBox.root = true;
pages['#q'] = element('INPUT');
searchBox.append(pages['#q']);
const hintLine = element('P');
hintLine.hidden = true;
const content = element('DIV');
globalThis.document = {
  hidden: false, activeElement: null, body: element('BODY'),
  createElement: (tag) => element(tag.toUpperCase()), createElementNS: (namespace, tag) => element(tag),
  querySelector: (selector) => pages[selector] ?? null, querySelectorAll: () => [], getElementById: (id) => ({ hint: hintLine, content })[id] || null,
  addEventListener() {}, removeEventListener() {},
  documentElement: { classList: { add() {}, remove() {} }, style: { setProperty() {}, removeProperty() {} } },
};
globalThis.fetch = () => new Promise(() => {});

const { libraryMode, libraryTree, LIBRARY_COLUMNS } = await import('../../src/kitden/web/static/js/library-map.js');
const { renderLibrary } = await import('../../src/kitden/web/static/js/library.js');
const { blockLabel, findChip, layoutTree: layoutAsIs } = await import('../../src/kitden/web/static/js/map.js');
// The tests here look at the cards, so every group is open out of its stack unless a test says
// otherwise with its own `spread`.
const openAll = (tree) => new Set(tree.blocks.filter((b) => b.folds).map((b) => b.id));
const layoutTree = (tree, options = {}) => layoutAsIs(tree, { spread: openAll(tree), ...options });
const { data, hashFor, libraryShows, parseHash, state } = await import('../../src/kitden/web/static/js/store.js');
const { setHint } = await import('../../src/kitden/web/static/js/parts.js');
const { reducedMotion } = await import('../../src/kitden/web/static/js/motion.js');

// The medium sample's answer, cut short (views/library_map.py).
const none = { skills: [], commands: [], agents: [], hooks: [], mcp_servers: [] };
const plugin = (id, name, fields) => ({ id, name, kind: 'plugin', plugin: `${name}@demo-market`, by: {}, through: {}, items: {}, here: {}, source: 'demo-market', technical: {}, ...fields });
const own = (id, name, kind, fields) => ({ id, name, kind, by: {}, through: {}, items: {}, here: {}, source: '', technical: {}, ...fields });
const MEDIUM = {
  clients: [
    { id: 'claude_code', name: 'Claude Code', state: 'on', words: '1 plugin · 3 skills' },
    { id: 'codex', name: 'Codex', state: 'on', words: '1 plugin · 2 skills' },
    { id: 'cursor', name: 'Cursor', state: 'via', words: 'Via Claude Code' },
  ],
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', items: [
      plugin('p1', 'pr-review', { by: { claude_code: 'off', cursor: 'off' }, inside: { ...none, mcp_servers: ['pr-index'] }, count: 1 }),
      plugin('p2', 'superpowers', { by: { claude_code: 'on', cursor: 'on' }, through: { cursor: 'claude_code' }, inside: { ...none, skills: ['brainstorm', 'plan'], commands: ['ship'] }, count: 3 }),
      plugin('p3', 'test-helper', { by: { codex: 'on', cursor: 'via' }, inside: { ...none, skills: ['fixtures'] }, count: 1 }),
    ] },
    { key: 'other', name: 'Other plugins', icon: 'puzzle', kind: 'other', items: [plugin('p4', 'calendar', { by: { codex: 'unknown' } })] },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
      own('s1', 'release-notes', 'skill', { by: { claude_code: 'on', cursor: 'on' }, through: { cursor: 'claude_code' }, here: { claude_code: true, cursor: false } }),
      own('s2', 'ui-polish', 'skill', { by: { cursor: 'on' } }),
    ] },
    { key: 'settings', name: 'Your settings', icon: 'settings', kind: 'settings', items: [own('h1', 'PreToolUse: Bash', 'hook', { by: { claude_code: 'on' } })] },
  ],
};
// The large sample's shape: 30 plugins in one marketplace, the first with twenty skills, and 127 skills.
const LARGE = {
  clients: MEDIUM.clients,
  groups: [
    { key: 'marketplace:bench-market', name: 'bench-market', icon: 'store', kind: 'marketplace', items: Array.from({ length: 30 }, (_, i) => {
      const skills = i === 0 ? Array.from({ length: 20 }, (__, k) => `plugin-00-skill-${String(k + 1).padStart(2, '0')}`) : [`plugin-${i}-skill`];
      return plugin(`b${i}`, `plugin-${String(i).padStart(2, '0')}`, { by: { claude_code: 'on' }, inside: { ...none, skills }, count: skills.length });
    }) },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: Array.from({ length: 127 }, (_, i) => own(`k${i}`, `bench-skill-${String(i).padStart(3, '0')}`, 'skill', { by: { codex: 'on' } })) },
  ],
};

const main = pages['#main'];
const map = () => main.children.find((n) => n.classList.contains('map')) || null;
const node = (box, key) => walk(box).find((n) => n.dataset.focus === key) || null;
const byId = (model) => new Map(model.blocks.map((b) => [b.id, b]));
const texts = (root) => walk(root).map((n) => n.textContent).filter(Boolean);

// Most tests look at the cards: every group opens out of its stack first. With `open` false every
// group folds instead (the groups stay as a test left them while the page module lives).
function spreadAll(box, open = true) {
  const which = open ? /^block:stack:.*:all$/ : /^block:collapse:/;
  for (const n of walk(box).filter((one) => which.test(one.dataset.focus || ''))) n.listeners.click[0]({ target: n });
}
function showMap(sample = MEDIUM, { q = '', open = true } = {}) {
  Object.assign(data, { libraryMap: sample, projects: [] });
  data.scope.libraryMap = '';
  Object.assign(state, { view: 'library', mode: 'map', kind: 'plugin', project: '', q, selected: null });
  main.replaceChildren();
  setHint(''); // as app.js does before each draw
  const found = renderLibrary(main);
  if (map()) spreadAll(map(), open);
  return { box: map(), found };
}

test('the head has an icon to add and Map | List; the map has no lede', () => {
  showMap();
  settle();
  const [head] = main.children;
  assert.equal(head.className, 'page-head');
  assert.equal(head.children[0].textContent, 'Library');
  // The add button and Map | List sit together, so a narrow head wraps them as one.
  const actions = head.children.at(-1);
  assert.equal(actions.className, 'head-actions');
  assert.deepEqual(actions.children.map((n) => n.className), ['btn add icon', 'seg']);
  // "+ Add" opens the catalogs of plugins, skills and servers. It is an icon with no words: its
  // title and spoken name say what it does.
  const [add] = actions.children;
  const words = 'Add plugins, skills or servers from the catalogs';
  assert.deepEqual([add.title, add.getAttribute('aria-label'), add.dataset.focus, add.getAttribute('aria-expanded'), texts(add)], [words, words, 'add:plugins', 'false', []]);
  assert.deepEqual(add.children.map((n) => [n.dataset.icon, n.getAttribute('width')]), [['plus', '16']]);
  const seg = actions.children.at(-1);
  assert.deepEqual(seg.children.filter((n) => n.tagName === 'BUTTON').map((n) => [n.textContent, n.getAttribute('aria-pressed')]), [['Map', 'true'], ['List', 'false']]);
  assert.equal(main.children.some((n) => ['lede', 'lede-line'].includes(n.className)), false);
  // Under All projects no scope line repeats the top bar.
  assert.equal(main.children.some((n) => n.classList.contains('scope-bar')), false);
  assert.ok(map());
  assert.equal(hintLine.hidden, false);
  assert.equal(hintLine.children.at(-1).textContent, 'Point at a link: its × removes a plugin from that client, or turns a skill off there · drag a plugin onto a client to add it there · click anything for its Details');
});

test('in a project the scope bar names it with a folder', () => {
  Object.assign(data, { libraryMap: MEDIUM, projects: [{ id: 'a', path: '/home/work/atlas' }] });
  data.scope.libraryMap = 'a';
  Object.assign(state, { view: 'library', mode: 'map', project: 'a', q: '', selected: null });
  main.replaceChildren();
  renderLibrary(main);
  const scope = main.children[1];
  assert.equal(scope.className, 'scope-bar project');
  assert.ok(texts(scope).includes('Project atlas'));
  state.project = '';
});

test('List keeps the head and the lede, and draws no map', () => {
  Object.assign(state, { view: 'library', mode: 'list', kind: 'plugin', project: '', q: '' });
  main.replaceChildren();
  setHint('');
  assert.equal(renderLibrary(main), null);
  const [head, lede] = main.children;
  assert.equal(head.children[0].textContent, 'Library');
  assert.equal(head.children.at(-1).children.at(-1).children.find((n) => n.textContent === 'List').getAttribute('aria-pressed'), 'true');
  assert.equal(lede.textContent, 'The plugins and skills your agents load, and where each comes from.');
  assert.equal(map(), null);
  assert.equal(hintLine.children.at(-1).textContent, 'One row per item, one column per client. Right opens a plugin, Enter opens Details.');
});

test('the page opens on the map at any size, unless the address says', () => {
  Object.assign(state, { mode: '', project: '' });
  data.scope.libraryMap = '';
  data.libraryMap = MEDIUM;
  assert.equal(libraryMode(), 'map');
  data.libraryMap = LARGE;
  assert.equal(libraryMode(), 'map');
  state.mode = 'list';
  assert.equal(libraryMode(), 'list');
  state.mode = 'map';
});

test('the map draws clients, captions in source order, plugin cards with n items, skill and hook rows', () => {
  const model = libraryTree(MEDIUM);
  assert.deepEqual(LIBRARY_COLUMNS.map((c) => [c.id, c.caption, c.w, c.h]), [['clients', 'Clients', 200, 54], ['plugins', 'Plugins and skills', 180, 60], ['inside', 'Inside', 200, 34]]);
  const groups = model.blocks.filter((b) => b.kind === 'group');
  assert.deepEqual(groups.map((g) => [g.name, g.icon]), [['demo-market', 'store'], ['Other plugins', 'puzzle'], ['Your skills', 'user-round'], ['Your settings', 'settings']]);
  const blocks = byId(model);
  const client = blocks.get('client:cursor');
  assert.deepEqual([client.name, client.meta, client.lamp], ['Cursor', 'Via Claude Code', 'on']);
  const card = blocks.get('item:p2');
  assert.deepEqual([card.kind, card.name, card.meta, card.lamp, card.count], ['plugin', 'superpowers', '3 items', 'on', 3]);
  assert.deepEqual([blocks.get('item:p1').meta, blocks.get('item:p1').lamp], ['1 item', 'off']);
  // A plugin whose state Kitden does not know has an Unknown lamp and no link; with nothing read inside it says its state.
  const unknown = blocks.get('item:p4');
  assert.deepEqual([unknown.lamp, unknown.meta, unknown.count], ['unk', 'Unknown', undefined]);
  assert.ok(!model.links.some((l) => l.to === 'item:p4'));
  const skill = blocks.get('item:s1');
  assert.deepEqual([skill.kind, skill.h, skill.label, skill.tag, skill.lamp], ['skill', 34, { icon: 'sparkles', words: 'Skill' }, 'This project', 'on']);
  const hook = blocks.get('item:h1');
  assert.deepEqual([hook.kind, hook.h, hook.label], ['hook', 34, { icon: 'webhook', words: 'Hook' }]);
  // What a plugin holds is in the Inside column, joined to it; the layout shows it only while it is open.
  assert.ok(!layoutTree(model, { narrow: false }).blocks.some((b) => b.id.startsWith('part:')));
  const open = model;
  const inside = open.blocks.filter((b) => b.column === 'inside' && b.plugin.id === 'p2');
  assert.deepEqual(inside.map((b) => [b.name, b.label.words, b.label.icon]), [['brainstorm', 'Skill', 'sparkles'], ['plan', 'Skill', 'sparkles'], ['ship', 'Command', 'square-terminal']]);
  assert.ok(inside.every((b) => open.links.some((l) => l.from === 'item:p2' && l.to === b.id && l.kind === 'on')));
  assert.ok(inside.every((b) => !b.lamp && !b.state));
  // At the mockup's x: 0, 250 and 500; a group caption, then its first card under it.
  const layout = layoutTree(open, { open: new Set(['item:p2']), narrow: false });
  assert.deepEqual(layout.columns.map((c) => c.x), [0, 300, 550]);
  const at = new Map(layout.blocks.map((b) => [b.id, b]));
  assert.deepEqual(['client:claude_code', 'client:codex', 'client:cursor'].map((id) => at.get(id).y), [140, 212, 284]);
  assert.equal(at.get('group:marketplace:demo-market').y, 37);
  assert.ok(at.get('item:p2').y - at.get('item:p1').y === 64);
});

test('no block says N of M on', () => {
  for (const sample of [MEDIUM, LARGE]) {
    const model = libraryTree(sample);
    for (const block of model.blocks) assert.doesNotMatch(String(block.meta || ''), / of /, block.id);
  }
});

test('a big group and a big plugin page in place and nothing overflows', () => {
  const open = new Set(['item:b0']);
  const model = libraryTree(LARGE);
  const layout = layoutTree(model, { open, spread: new Set(['group:marketplace:bench-market', 'group:skills']), narrow: false });
  const shown = new Map(layout.blocks.map((b) => [b.id, b]));
  // Plugins and skills page five at a time, the Inside column eight at a time, each with a stack of
  // the rest under them.
  assert.equal(layout.blocks.filter((b) => b.kind === 'plugin').length, 5);
  assert.equal(shown.get('stack:group:marketplace:bench-market:after').holds.length, 25);
  assert.equal(shown.get('group:marketplace:bench-market').name, 'bench-market · 1–5 of 30');
  assert.equal(layout.blocks.filter((b) => b.kind === 'skill').length, 5);
  assert.equal(shown.get('stack:group:skills:after').holds.length, 122);
  assert.equal(layout.blocks.filter((b) => b.kind === 'part').length, 8);
  assert.equal(shown.get('stack:inside:item:b0:after').holds.length, 12);
  assert.equal(shown.get('inside:item:b0').name, 'plugin-00 · 1–8 of 20');
  // Every block sits in its column, none on another (Collapse at its right edge), and the Inside
  // stack never starts above 26.
  const of = (b) => model.blocks.find((m) => m.id === (b.group || b.id))?.column || layout.columns.find((c) => c.x === b.x)?.id;
  for (const b of layout.blocks.filter((at) => at.kind !== 'column')) {
    const column = layout.columns.find((c) => c.id === of(b));
    if (b.kind === 'collapse') assert.ok(column && b.x + b.w === column.x + column.w, b.id);
    else assert.ok(column && b.x === column.x && b.w === column.w, b.id);
  }
  for (const column of layout.columns) {
    const mine = layout.blocks.filter((b) => b.kind !== 'column' && of(b) === column.id).sort((a, b) => a.y - b.y);
    for (let i = 1; i < mine.length; i++) assert.ok(mine[i].y >= mine[i - 1].y + mine[i - 1].h, `${mine[i - 1].id} overlaps ${mine[i].id}`);
  }
  assert.ok(layout.blocks.filter((b) => b.kind !== 'column' && of(b) === 'inside').every((b) => b.y >= 26));
});

test('Cursor via Claude Code draws a faint line or none', () => {
  const model = libraryTree(MEDIUM);
  const link = (from, to) => model.links.find((l) => l.from === from && l.to === to);
  assert.equal(link('client:claude_code', 'item:p2').kind, 'on');
  assert.equal(link('client:cursor', 'item:p2').kind, 'faint');
  // "Via Claude Code" but not loaded yet: no line. Off: no line.
  assert.equal(link('client:cursor', 'item:p3'), undefined);
  assert.equal(link('client:codex', 'item:p3').kind, 'on');
  assert.equal(link('client:claude_code', 'item:p1'), undefined);
  // Cursor's own copy is a plain line.
  assert.equal(link('client:cursor', 'item:s2').kind, 'on');
});

test('the entrance rises 22 apart and lands every block', () => {
  const { box } = showMap();
  const blocks = walk(box).filter((n) => n.dataset.focus?.startsWith('block:'));
  assert.ok(blocks.length > 5);
  assert.equal(blocks[0].style.opacity, '0');
  settle();
  assert.ok(walk(box).every((n) => n.style.opacity === undefined || n.style.opacity === ''));
});

test('find dims what does not match', () => {
  const { box, found } = showMap(MEDIUM, { q: 'super' });
  settle();
  assert.deepEqual([...found.matches], ['item:p2']);
  assert.ok(box.classList.contains('finding'));
  assert.match(node(box, 'block:item:p2').className, /\bfound\b/);
  assert.doesNotMatch(node(box, 'block:item:p1').className, /\bfound\b/);
  // A match on another page brings its page.
  const big = showMap(LARGE, { q: 'bench-skill-100' });
  settle();
  assert.ok(node(big.box, 'block:item:k100'));
  state.q = '';
});

test('a click on a plugin opens what it holds and lights its path; a second click folds it', async () => {
  const { box } = showMap();
  settle();
  node(box, 'block:item:p2').listeners.click[0]();
  await flush();
  assert.ok(node(box, 'block:part:p2:skills:brainstorm'));
  assert.match(node(box, 'block:item:p2').className, /\bselected\b/);
  assert.ok(box.classList.contains('focus'));
  assert.equal(node(box, 'block:item:p2').getAttribute('aria-expanded'), 'true');
  // Another plugin opens in its place: one at a time.
  node(box, 'block:item:p1').listeners.click[0]();
  await flush();
  assert.equal(node(box, 'block:part:p2:skills:brainstorm'), null);
  assert.ok(node(box, 'block:part:p1:mcp_servers:pr-index'));
  node(box, 'block:item:p1').listeners.click[0]();
  await flush();
  assert.equal(node(box, 'block:part:p1:mcp_servers:pr-index'), null);
  assert.ok(!box.classList.contains('focus'));
});

test('the count of a plugin card opens and folds it and nothing else; its words say items', async () => {
  const { box } = showMap();
  settle();
  const count = node(box, 'count:item:p2');
  assert.deepEqual([count.tagName, count.textContent, count.getAttribute('aria-label'), count.title, count.getAttribute('aria-expanded')], ['BUTTON', '3', 'Show 3 items', 'Show 3 items', 'false']);
  assert.equal(node(box, 'count:item:p1').getAttribute('aria-label'), 'Show 1 item');
  // A card with nothing read, a skill and a hook have no count.
  assert.deepEqual(['p4', 's1', 'h1'].map((id) => node(box, `count:item:${id}`)), [null, null, null]);
  count.focus();
  count.listeners.click[0]();
  await flush();
  assert.ok(node(box, 'block:part:p2:skills:brainstorm'));
  assert.deepEqual([count.getAttribute('aria-label'), count.getAttribute('aria-expanded'), node(box, 'count:item:p2') === count, document.activeElement === count], ['Hide items', 'true', true, true]);
  // Nothing is selected and nothing is lit.
  assert.ok(!walk(box).some((n) => /\bselected\b/.test(n.className)));
  assert.ok(!box.classList.contains('focus'));
  // Another plugin's count opens it in place of this one; the same count folds it.
  node(box, 'count:item:p1').listeners.click[0]();
  await flush();
  assert.deepEqual([node(box, 'block:part:p2:skills:brainstorm'), count.getAttribute('aria-label')], [null, 'Show 3 items']);
  assert.ok(node(box, 'block:part:p1:mcp_servers:pr-index'));
  node(box, 'count:item:p1').listeners.click[0]();
  await flush();
  assert.equal(node(box, 'block:part:p1:mcp_servers:pr-index'), null);
  // The card itself still opens and selects.
  node(box, 'block:item:p2').listeners.click[0]();
  await flush();
  assert.match(node(box, 'block:item:p2').className, /\bselected\b/);
});

test('folding the plugin that holds the selection lets the selection go', async () => {
  const { box } = showMap();
  settle();
  node(box, 'block:item:p2').listeners.click[0]();
  await flush();
  node(box, 'block:part:p2:skills:brainstorm').listeners.click[0]();
  await flush();
  assert.match(node(box, 'block:part:p2:skills:brainstorm').className, /\bselected\b/);
  node(box, 'count:item:p2').listeners.click[0]();
  await flush();
  assert.ok(!walk(box).some((n) => /\bselected\b/.test(n.className)));
});

test('under reduced motion it lands at once', () => {
  reducedMotion.matches = true;
  try {
    const { box } = showMap();
    assert.equal(frames.length, 0);
    assert.ok(walk(box).every((n) => n.style.opacity === undefined || n.style.opacity === ''));
  } finally {
    reducedMotion.matches = false;
  }
});

test('the address the page writes reads back as the same view', () => {
  for (const mode of ['', 'map', 'list']) {
    const back = parseHash(hashFor({ ...state, view: 'library', kind: 'plugin', mode, project: '', q: '', selected: null }));
    assert.deepEqual([back.view, back.kind, back.mode], ['library', 'plugin', mode], mode);
  }
  // After a draw with no Map or List choice, the page notes that it drew the map.
  showMap();
  state.mode = '';
  assert.equal(libraryShows.mode, 'map');
  libraryShows.mode = '';
});

test('find matches what a folded plugin holds and lights that plugin, without opening it', () => {
  const { box, found } = showMap(MEDIUM, { q: 'brainstorm' });
  settle();
  // The chip counts the plugin card that lights.
  assert.deepEqual([...found.matches], ['item:p2']);
  assert.match(node(box, 'block:item:p2').className, /\bfound\b/);
  assert.doesNotMatch(node(box, 'block:item:p1').className, /\bfound\b/);
  assert.equal(node(box, 'block:part:p2:skills:brainstorm'), null);
  assert.equal(node(box, 'block:item:p2').getAttribute('aria-expanded'), 'false');
  // In the large sample the plugin's page comes, and only one plugin is ever open.
  const big = showMap(LARGE, { q: 'plugin-29-skill' });
  settle();
  assert.match(node(big.box, 'block:item:b29').className, /\bfound\b/);
  state.q = '';
});

test('the find chip counts what lights: a plugin card once, however many of its parts match', () => {
  // plugin-00 and its 20 skills match; one card lights.
  const { found } = showMap(LARGE, { q: 'plugin-00' });
  settle();
  assert.equal(findChip(found), '1 match');
  // A skill on its own and a plugin each count.
  assert.equal(findChip(showMap(MEDIUM, { q: 'brainstorm' }).found), '1 match');
  assert.equal(findChip(showMap(LARGE, { q: 'zzz' }).found), 'No matches');
  state.q = '';
});

test('the chip counts every match, on any page, and the stacks say theirs', () => {
  const chip = () => pages['#find-chip'].textContent;
  const stackAt = (box, group, role) => node(box, `block:stack:group:${group}:${role}`);
  const pillOf = (n) => walk(n).filter((one) => one.classList.contains('stack-pill')).map((one) => one.textContent).join('');
  const isFound = (n) => n.classList.contains('found');
  const litCards = (box) => walk(box).filter((n) => /^block:item:/.test(n.dataset.focus || '') && isFound(n)).map((n) => n.dataset.focus.slice('block:item:'.length)).sort();
  const market = 'marketplace:bench-market';
  // Thirty plugins match "plugin-": five on the page, the rest in the stack below.
  const { found, box } = showMap(LARGE, { q: 'plugin-' });
  settle();
  assert.equal(findChip(found), '30 matches');
  assert.equal(chip(), '30 matches');
  assert.equal(litCards(box).length, 5);
  assert.ok(isFound(stackAt(box, market, 'after')));
  assert.equal(pillOf(stackAt(box, market, 'after')), '25 matches');
  // "plugin-0": ten match. A page that turns changes the stacks and the cards, not the chip.
  const ten = showMap(LARGE, { q: 'plugin-0' }).box;
  const turn = () => { const n = stackAt(ten, market, 'after'); n.listeners.click[0]({ target: n }); settle(); };
  settle();
  assert.equal(chip(), '10 matches');
  turn();
  assert.equal(chip(), '10 matches');
  assert.deepEqual(litCards(ten), ['b5', 'b6', 'b7', 'b8', 'b9']);
  assert.equal(pillOf(stackAt(ten, market, 'before')), '5 matches');
  for (let i = 0; i < 4; i++) turn();
  assert.equal(stackAt(ten, market, 'after'), null);
  assert.equal(chip(), '10 matches');
  assert.deepEqual(litCards(ten), []);
  assert.equal(pillOf(stackAt(ten, market, 'before')), '10 matches');
  // One match: its page comes, and no stack holds one.
  const one = showMap(LARGE, { q: 'plugin-29' });
  settle();
  assert.equal(findChip(one.found), '1 match');
  assert.deepEqual(litCards(one.box), ['b29']);
  assert.ok(!walk(one.box).some((n) => n.classList.contains('stack') && isFound(n)));
  // The skills count the same way.
  const skills = showMap(LARGE, { q: 'bench-skill' });
  settle();
  assert.equal(findChip(skills.found), '127 matches');
  assert.equal(litCards(skills.box).length, 5);
  assert.equal(pillOf(stackAt(skills.box, 'skills', 'after')), '122 matches');
  // A plugin that is open counts once, and the stack of its parts does not say it holds matches.
  const open = showMap(LARGE, { q: 'plugin-00' }).box;
  const card = node(open, 'block:item:b0');
  card.listeners.click[0]({ target: card });
  settle();
  const parts = walk(open).filter((n) => n.classList.contains('stack') && /^block:stack:(?!group:(marketplace|skills))/.test(n.dataset.focus || ''));
  assert.ok(parts.length > 0);
  assert.ok(!parts.some(isFound));
  assert.equal(chip(), '1 match');
  state.q = '';
});

test('a client that is off is not in the answer, so the map draws no block for it', () => {
  const answer = { ...MEDIUM, clients: MEDIUM.clients.filter((c) => c.id !== 'codex') };
  answer.groups = MEDIUM.groups.map((g) => ({ ...g, items: g.items.map((i) => ({ ...i, by: Object.fromEntries(Object.entries(i.by).filter(([c]) => c !== 'codex')) })) }));
  const model = libraryTree(answer);
  assert.deepEqual(model.blocks.filter((b) => b.kind === 'client').map((b) => b.id), ['client:claude_code', 'client:cursor']);
  assert.equal(model.links.filter((l) => l.from === 'client:codex').length, 0);
});

test('a map with no clients, or one Kitden could not read, draws no links from it', () => {
  const none = libraryTree({ ...MEDIUM, clients: [] });
  assert.equal(none.links.filter((l) => l.from.startsWith('client:')).length, 0);
  assert.ok(none.blocks.some((b) => b.id === 'item:p2'));
  const unread = { ...MEDIUM, clients: [...MEDIUM.clients.slice(0, 2), { id: 'cursor', name: 'Cursor', state: 'unreadable', words: 'Could not read' }] };
  unread.groups = MEDIUM.groups.map((g) => ({ ...g, items: g.items.map((i) => ({ ...i, by: Object.fromEntries(Object.entries(i.by).filter(([c]) => c !== 'cursor')) })) }));
  const model = libraryTree(unread);
  const cursor = model.blocks.find((b) => b.id === 'client:cursor');
  assert.deepEqual([cursor.meta, cursor.lamp, cursor.state], ['Could not read', null, 'unk']);
  assert.ok(!model.links.some((l) => l.from === 'client:cursor'));
  const { box } = showMap({ ...MEDIUM, clients: [] });
  settle();
  assert.ok(node(box, 'block:item:p2'));
});

// Codex, whose config.toml could not be read (views/library_map.py `unread`).
const UNREAD = { ...MEDIUM, clients: MEDIUM.clients.map((c) => (c.id === 'codex' ? { ...c, unread: { words: 'Could not read config.toml', why: 'Could not read config.toml.' } } : c)) };

test('a client with a file that could not be read says so, with the amber lamp', () => {
  const model = libraryTree(UNREAD);
  const codex = model.blocks.find((b) => b.id === 'client:codex');
  assert.deepEqual([codex.meta, codex.lamp, codex.state], ['Could not read config.toml', 'warn', 'on']);
  assert.equal(blockLabel(codex), 'Codex, Could not read config.toml');
  // The others are as they were, and so are its links.
  const plain = libraryTree(MEDIUM);
  assert.deepEqual(model.blocks.filter((b) => b !== codex), plain.blocks.filter((b) => b.id !== 'client:codex'));
  assert.deepEqual(model.links, plain.links);
});

test('long names end in "…" inside the map', () => {
  const long = 'a-very-long-plugin-name-that-goes-on';
  const sample = { ...LARGE, groups: [{ ...LARGE.groups[0], items: [{ ...LARGE.groups[0].items[0], name: long }] }] };
  const open = new Set(['item:b0']);
  const layout = layoutTree(libraryTree(sample), { open, narrow: false });
  const caption = layout.blocks.find((b) => b.id === 'inside:item:b0');
  assert.equal(caption.name, 'a-very-long-p… · 1–8 of 20');
  // 11 px semibold, at most about 6.5 px a letter, with its 13 px icon and gap: it fits in its 200 px column.
  assert.ok(caption.name.length * 6.5 + 19 <= 200);
});

// Drags on the Library map (library-notes §4, decisions "Drag a plugin or skill onto a client").
const { DRAGS, addBody, withWaiting } = await import('../../src/kitden/web/static/js/library-map.js');
const { previewFor } = await import('../../src/kitden/web/static/js/library.js');
const { addToTray, cancelTray, tray } = await import('../../src/kitden/web/static/js/tray.js');
globalThis.window ||= { addEventListener() {}, removeEventListener() {} };

// The medium sample with what Details may offer: superpowers can go to Codex, pr-review nowhere;
// brandkit is a skill Claude Code has, with a route to Codex and to Cursor.
const withCan = (item, can) => ({ ...item, can });
const DRAG_SAMPLE = {
  ...MEDIUM,
  groups: MEDIUM.groups.map((g) => {
    if (g.key === 'marketplace:demo-market') return { ...g, items: g.items.map((i) => withCan(i, i.id === 'p2' ? { add: ['codex'], off: ['claude_code'] } : { add: [], off: [] })) };
    if (g.key === 'skills') return { ...g, items: [...g.items.map((i) => withCan(i, { off: [] })), own('s3', 'brandkit', 'skill', { by: { claude_code: 'on' }, skill: 'brandkit@skills', can: { add: ['codex', 'cursor'], off: ['claude_code'] } })] };
    return g;
  }),
};

// The map drawn, with the document and the window hearing the pointer. The map's area is at the
// window's top left, so a map point is a window point. Details and the dock cover what `covers`
// says (window rects by selector), else nothing.
function libraryDrag(sample = DRAG_SAMPLE, { covers = {} } = {}) {
  const heard = {};
  const doc = globalThis.document;
  const saved = { add: doc.addEventListener, remove: doc.removeEventListener, query: doc.querySelector };
  doc.addEventListener = (type, fn) => { (heard[type] ||= []).push(fn); };
  doc.removeEventListener = (type, fn) => { heard[type] = (heard[type] || []).filter((f) => f !== fn); };
  doc.querySelector = (selector) => {
    if (covers[selector]) return { getBoundingClientRect: () => covers[selector] };
    return ['#drawer.open', '#dock'].includes(selector) ? null : saved.query(selector);
  };
  const { box } = showMap(sample);
  settle();
  walk(box).find((n) => n.classList.contains('map-area')).getBoundingClientRect = () => ({ left: 0, top: 0 });
  const layout = layoutTree(libraryTree(sample), { open: new Set(), narrow: false });
  const at = (id) => layout.blocks.find((b) => b.id === id);
  const drag = {
    box, heard, at,
    // A press 10 px into the block (or on its count, `count: true`).
    press(id, { count = false } = {}) {
      const block = node(box, `block:${id}`);
      const home = at(id);
      block.getBoundingClientRect = () => ({ left: home.x, top: home.y, width: home.w, height: home.h });
      block.setPointerCapture = () => {};
      const pressed = count ? node(box, `count:${id}`) : block;
      pressed.setPointerCapture = () => {};
      const event = { button: 0, pointerId: 1, target: { closest: () => pressed }, clientX: home.x + 10, clientY: home.y + 10 };
      for (const fn of box.listeners.pointerdown || []) fn(event);
      drag.move(home.x + 16, home.y + 10);
    },
    move: (x, y) => { for (const fn of [...(heard.pointermove || [])]) fn({ clientX: x, clientY: y }); },
    up: (x, y) => { for (const fn of [...(heard.pointerup || [])]) fn({ type: 'pointerup', clientX: x, clientY: y }); },
    onto: (id) => [at(id).x + 10, at(id).y + 10],
    tip: () => walk(box).find((n) => n.className.split(' ').includes('dragtip')) || null,
    restore: () => Object.assign(doc, { addEventListener: saved.add, removeEventListener: saved.remove, querySelector: saved.query }),
  };
  return drag;
}
const looks = (box, id) => node(box, `block:${id}`).className.split(' ');
// The links the map draws, by the focus key of their hits.
const linkKeys = (box) => walk(box).map((n) => n.dataset.focus).filter((key) => key && key.startsWith('link:')).sort();
const shook = (box, id) => node(box, `block:${id}`).animations.some((a) => JSON.stringify(a.keyframes).includes('-7px'));

test('a plugin dragged onto Codex adds one plugin.install row for Codex', async () => {
  const map = libraryDrag();
  try {
    // A hook, a client and a thing inside a plugin do not drag.
    for (const id of ['item:h1', 'client:codex']) {
      map.press(id);
      assert.equal(map.tip(), null, id);
      map.up(0, 0);
    }
    assert.ok(DRAGS.item && looks(map.box, 'item:p2').includes('drags') && looks(map.box, 'item:s1').includes('drags'));
    assert.ok(!looks(map.box, 'item:h1').includes('drags'));
    map.press('item:p2');
    assert.equal(map.tip().textContent, 'Drop on a client');
    assert.ok(looks(map.box, 'item:p2').includes('dragging'));
    map.move(...map.onto('client:codex'));
    assert.deepEqual([map.tip().textContent, map.tip().className], ['Add to Codex', 'dragtip on']);
    assert.ok(looks(map.box, 'client:codex').includes('drop'));
    assert.ok(walk(map.box).some((n) => n.className === 'link preview lit'), 'a dashed wire runs from the client');
    map.up(...map.onto('client:codex'));
    assert.deepEqual(tray.rows.map((r) => r.body), [{ action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'superpowers@demo-market' } }]);
    // The same body as a cell's add.
    assert.deepEqual(addBody(DRAG_SAMPLE.groups[0].items[1], 'codex'), previewFor({ action: 'plugin.install', plugin: 'superpowers@demo-market' }, 'codex'));
    assert.equal(map.tip(), null);
    await flush();
    // The block always comes home.
    assert.ok(!looks(map.box, 'item:p2').includes('dragging'));
    assert.ok(!looks(map.box, 'client:codex').includes('drop'));
  } finally {
    map.restore();
    await cancelTray();
  }
});

test('a plugin over Cursor says Cursor gets plugins through Claude Code and Cursor shakes on release', async () => {
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(...map.onto('client:cursor'));
    assert.deepEqual([map.tip().textContent, map.tip().className], ['Cursor gets plugins through Claude Code', 'dragtip']);
    assert.ok(!looks(map.box, 'client:cursor').includes('drop'));
    assert.ok(!walk(map.box).some((n) => n.className === 'link preview lit'));
    map.up(...map.onto('client:cursor'));
    assert.ok(shook(map.box, 'client:cursor'));
    assert.equal(tray.rows.length, 0);
    await flush();
    assert.ok(!looks(map.box, 'item:p2').includes('dragging'));
  } finally {
    map.restore();
    await cancelTray();
  }
});

test('a client that has it says Already in <Client>; a waiting add says Already in preview', async () => {
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(...map.onto('client:claude_code'));
    assert.equal(map.tip().textContent, 'Already in Claude Code');
    map.move(...map.onto('client:codex'));
    map.up(...map.onto('client:codex'));
    await flush();
    map.press('item:p2');
    map.move(...map.onto('client:codex'));
    assert.equal(map.tip().textContent, 'Already in preview');
    map.up(...map.onto('client:codex'));
    assert.equal(tray.rows.length, 1);
    await flush();
    // No route: the client cannot get it.
    map.press('item:p1');
    map.move(...map.onto('client:codex'));
    assert.equal(map.tip().textContent, 'Codex cannot get pr-review');
    map.up(...map.onto('client:codex'));
    assert.ok(shook(map.box, 'client:codex'));
    assert.equal(tray.rows.length, 1);
  } finally {
    map.restore();
    await cancelTray();
  }
});

// Review Focus
test('a drop over Details, the dock or nothing leaves the tray as it was', async () => {
  const probe = libraryDrag();
  const [x, y] = probe.onto('client:codex');
  probe.restore();
  const over = { left: x - 50, top: y - 50, right: x + 50, bottom: y + 50, width: 100, height: 100 };
  const cases = [
    ['over Details', { '#drawer.open': over }, [x, y]],
    ['over the dock', { '#dock': over }, [x, y]],
    ['on nothing', {}, [1200, 10]],
  ];
  for (const [name, covers, [dropX, dropY]] of cases) {
    const map = libraryDrag(DRAG_SAMPLE, { covers });
    try {
      const links = linkKeys(map.box);
      map.press('item:p2');
      map.move(dropX, dropY);
      assert.ok(!looks(map.box, 'client:codex').includes('drop'), name);
      map.up(dropX, dropY);
      await flush();
      assert.equal(tray.rows.length, 0, name);
      assert.ok(!looks(map.box, 'item:p2').includes('dragging'), name);
      // The map's links are as they were: no preview link, no wire.
      assert.deepEqual(linkKeys(map.box), links, name);
      assert.ok(!walk(map.box).some((n) => n.className === 'link preview' || n.className === 'link preview lit'), name);
    } finally {
      map.restore();
    }
  }
  // Escape does the same.
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(x, y);
    const escape = { key: 'Escape', preventDefault() {}, stopImmediatePropagation() {} };
    for (const fn of [...map.heard.keydown]) fn(escape);
    await flush();
    assert.equal(tray.rows.length, 0);
    assert.ok(!looks(map.box, 'item:p2').includes('dragging'));
  } finally {
    map.restore();
    await cancelTray();
  }
});

test('a waiting add draws a dashed link and Preview · <Client>; a press takes it out', async () => {
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(...map.onto('client:codex'));
    map.up(...map.onto('client:codex'));
    await flush();
    const link = node(map.box, 'link:client:codex>item:p2');
    assert.ok(link, 'the preview link takes the pointer');
    assert.ok(walk(map.box).some((n) => n.className === 'link preview'));
    const card = node(map.box, 'block:item:p2');
    assert.equal(card.getAttribute('aria-label'), 'superpowers, Preview · Codex');
    assert.equal(card.title, 'Preview · Codex. Click to take it out.');
    // A press on the card takes the row out, and opens nothing.
    card.listeners.click[0]();
    await flush();
    assert.equal(tray.rows.length, 0);
    assert.equal(node(map.box, 'block:part:p2:skills:brainstorm'), null);
    assert.equal(node(map.box, 'block:item:p2').getAttribute('aria-label'), 'superpowers, 3 items, On');
    assert.equal(node(map.box, 'link:client:codex>item:p2'), null);
    // A press on the link does too.
    map.press('item:p2');
    map.move(...map.onto('client:codex'));
    map.up(...map.onto('client:codex'));
    await flush();
    node(map.box, 'link:client:codex>item:p2').listeners.click[0]();
    await flush();
    assert.equal(tray.rows.length, 0);
  } finally {
    map.restore();
    await cancelTray();
  }
});

test('a skill may drop on Cursor when it has a route', async () => {
  const map = libraryDrag();
  try {
    map.press('item:s3');
    map.move(...map.onto('client:cursor'));
    assert.deepEqual([map.tip().textContent, map.tip().className], ['Add to Cursor', 'dragtip on']);
    map.up(...map.onto('client:cursor'));
    assert.deepEqual(tray.rows.map((r) => r.body), [{ action: 'skill.install', targets: [{ client: 'cursor' }], params: { skill: 'brandkit@skills' } }]);
    assert.deepEqual(addBody(DRAG_SAMPLE.groups[2].items[2], 'cursor'), previewFor({ action: 'skill.install', skill: 'brandkit@skills' }, 'cursor'));
    await flush();
    assert.equal(node(map.box, 'block:item:s3').getAttribute('aria-label'), 'brandkit, Skill, Preview · Cursor');
    // A skill with no route there cannot go.
    map.press('item:s2');
    map.move(...map.onto('client:codex'));
    assert.equal(map.tip().textContent, 'Codex cannot get ui-polish');
    map.up(...map.onto('client:codex'));
    assert.equal(tray.rows.length, 1);
  } finally {
    map.restore();
    await cancelTray();
  }
});

test('under reduced motion a drag lands at once', async () => {
  reducedMotion.matches = true;
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(...map.onto('client:codex'));
    map.up(...map.onto('client:codex'));
    const home = map.at('item:p2');
    const card = node(map.box, 'block:item:p2');
    assert.equal(card.style.translate, `${home.x}px ${home.y}px`);
    assert.ok(!looks(map.box, 'item:p2').includes('dragging'));
    assert.equal(tray.rows.length, 1);
    assert.ok(walk(map.box).every((n) => n.style.opacity === undefined || n.style.opacity === '' || n.style.opacity === '1'));
  } finally {
    reducedMotion.matches = false;
    map.restore();
    await cancelTray();
  }
});

test('a waiting add for two clients, or for one project, says Already in preview and adds nothing', async () => {
  const plugin = 'superpowers@demo-market';
  const both = { action: 'plugin.install', targets: [{ client: 'codex' }, { client: 'claude_code' }], params: { plugin } };
  const one = { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin, project: '/work/atlas' } };
  for (const [name, body] of [['two clients', both], ['one project', one]]) {
    addToTray(body);
    const map = libraryDrag();
    try {
      map.press('item:p2');
      map.move(...map.onto('client:codex'));
      assert.equal(map.tip().textContent, 'Already in preview', name);
      assert.ok(!looks(map.box, 'client:codex').includes('drop'), name);
      map.up(...map.onto('client:codex'));
      assert.ok(shook(map.box, 'client:codex'), name);
      assert.deepEqual(tray.rows.map((r) => r.body), [body], name);
    } finally {
      map.restore();
      await cancelTray();
    }
  }
  // A project's add draws only while that project is picked; the two-client one draws for both,
  // and says it adds for all projects (decisions, the add panel).
  const rows = [{ key: 'k1', body: one }];
  const card = (model) => model.blocks.find((b) => b.id === 'item:p2');
  const all = withWaiting(libraryTree(DRAG_SAMPLE), rows, '');
  assert.equal(card(all).meta, '3 items');
  assert.ok(!all.links.some((l) => l.kind === 'preview'));
  const atlas = withWaiting(libraryTree(DRAG_SAMPLE), rows, '/work/atlas');
  assert.deepEqual([card(atlas).meta, card(atlas).rows], ['Preview · Codex', ['k1']]);
  const two = withWaiting(libraryTree(DRAG_SAMPLE), [{ key: 'k2', body: both }], '');
  assert.equal(card(two).meta, 'Preview · all projects');
  assert.deepEqual(two.links.filter((l) => l.kind === 'preview').map((l) => l.from), ['client:codex', 'client:claude_code']);
});

// The same item waits for all projects and for one: each view draws its own add only.
const BRANDKIT_ADD = { action: 'skill.install', targets: [{ client: 'codex' }], params: { skill: 'brandkit@skills' } };
const inProject = (project) => ({ ...BRANDKIT_ADD, params: { ...BRANDKIT_ADD.params, project } });

// The map drawn again with `project` picked, before a drag; `backToAll` puts All projects back.
function pickOnMap(id, sample = DRAG_SAMPLE) {
  Object.assign(data, { libraryMap: sample, projects: [{ id, path: `/work/${id}` }] });
  data.scope.libraryMap = id;
  state.project = id;
  main.replaceChildren();
  renderLibrary(main, { again: true });
  settle();
}
function backToAll() {
  state.project = '';
  data.scope.libraryMap = '';
  data.projects = [];
}

test('a waiting add draws only in the view it was asked in', async () => {
  const rows = [{ key: 'all', body: BRANDKIT_ADD }, { key: 'atlas', body: inProject('atlas') }];
  const drawn = (project) => {
    const model = withWaiting(libraryTree(DRAG_SAMPLE), rows, project);
    const links = model.links.filter((l) => l.kind === 'preview').map((l) => l.row);
    assert.deepEqual(model.blocks.find((b) => b.id === 'item:s3').rows || [], links);
    return links;
  };
  assert.deepEqual([drawn(''), drawn('atlas'), drawn('website')], [['all'], ['atlas'], []]);
  // A skill the map does not hold: its preview card follows the same rule.
  const without = { ...DRAG_SAMPLE, groups: DRAG_SAMPLE.groups.map((g) => ({ ...g, items: g.items.filter((i) => i.id !== 'p2') })) };
  const plugin = { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'superpowers@demo-market' } };
  const cards = (project) => withWaiting(libraryTree(without), [{ key: 'k', body: plugin }], project).blocks.filter((b) => b.id.startsWith('item:new:')).length;
  assert.deepEqual([cards(''), cards('atlas')], [1, 0]);
  // A press on the card in atlas takes out atlas's add only.
  const map = libraryDrag();
  try {
    addToTray(BRANDKIT_ADD);
    addToTray(inProject('atlas'));
    pickOnMap('atlas');
    await flush();
    node(map.box, 'block:item:s3').listeners.click[0]();
    await flush();
    assert.deepEqual(tray.rows.map((r) => r.body), [BRANDKIT_ADD]);
  } finally {
    map.restore();
    backToAll();
    await cancelTray();
  }
});

test("a drop in a project ignores another view's add", async () => {
  const map = libraryDrag();
  try {
    addToTray(BRANDKIT_ADD);
    addToTray(inProject('atlas'));
    pickOnMap('api');
    await flush();
    map.press('item:s3');
    map.move(...map.onto('client:codex'));
    assert.equal(map.tip().textContent, 'Add to Codex');
    map.up(...map.onto('client:codex'));
    assert.deepEqual(tray.rows.map((r) => r.body), [BRANDKIT_ADD, inProject('atlas'), inProject('api')]);
  } finally {
    map.restore();
    backToAll();
    await cancelTray();
  }
});

test('a drop with a project picked adds into it', async () => {
  const map = libraryDrag();
  try {
    pickOnMap('atlas');
    await flush();
    map.press('item:s3');
    map.move(...map.onto('client:codex'));
    map.up(...map.onto('client:codex'));
    assert.deepEqual(tray.rows.map((r) => [r.body, r.note]), [[inProject('atlas'), 'Adds to atlas only.']]);
  } finally {
    map.restore();
    backToAll();
    await cancelTray();
  }
});

test('a drop says the second source before the project', async () => {
  const warn = 'Codex already has superpowers from other-market. It will load both.';
  const twice = { ...DRAG_SAMPLE, groups: DRAG_SAMPLE.groups.map((g) => ({ ...g, items: g.items.map((i) => (i.id === 'p2' ? withCan(i, { ...i.can, warn: { codex: warn } }) : i)) })) };
  for (const [sample, project, note] of [[twice, 'atlas', `${warn} Adds to atlas only.`], [twice, '', warn], [DRAG_SAMPLE, 'atlas', 'Adds to atlas only.'], [DRAG_SAMPLE, '', null]]) {
    const map = libraryDrag(sample);
    try {
      if (project) pickOnMap(project, sample);
      await flush();
      map.press('item:p2');
      map.move(...map.onto('client:codex'));
      map.up(...map.onto('client:codex'));
      assert.deepEqual(tray.rows.map((r) => r.note), [note]);
    } finally {
      map.restore();
      backToAll();
      await cancelTray();
    }
  }
});

test('a drop the project cannot take says why', async () => {
  const codex = 'Codex plugins are for all projects.';
  const cursor = 'To add a plugin to one project in Cursor: Customize → Plugins, Install, then choose the project scope.';
  // Cursor lacks superpowers in this project.
  const sample = { ...DRAG_SAMPLE, groups: DRAG_SAMPLE.groups.map((g) => ({ ...g, items: g.items.map((i) => (i.id === 'p2' ? { ...i, by: { claude_code: 'on' }, through: {}, can: { add: [], off: [], not_here: { codex, cursor } } } : i)) })) };
  const map = libraryDrag(sample);
  try {
    map.press('item:p2');
    map.move(...map.onto('client:cursor'));
    assert.equal(map.tip().textContent, 'Cursor gets plugins through Claude Code');
    map.up(0, 0);
    pickOnMap('atlas', sample);
    await flush();
    for (const [client, says] of [['codex', codex], ['cursor', 'Cursor gets plugins through Claude Code']]) {
      map.press('item:p2');
      map.move(...map.onto(`client:${client}`));
      assert.equal(map.tip().textContent, says);
      map.up(...map.onto(`client:${client}`));
      await flush();
    }
    assert.equal(tray.rows.length, 0);
  } finally {
    map.restore();
    backToAll();
    await cancelTray();
  }
});

test('a drop on a client that already has it shakes the client and leaves the tray as it was', async () => {
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(...map.onto('client:claude_code'));
    map.up(...map.onto('client:claude_code'));
    assert.ok(shook(map.box, 'client:claude_code'));
    assert.equal(tray.rows.length, 0);
    await flush();
    assert.ok(!looks(map.box, 'item:p2').includes('dragging'));
  } finally {
    map.restore();
    await cancelTray();
  }
});

test("a press on a plugin card's count, then a 5 px move, drags the card", async () => {
  const map = libraryDrag();
  try {
    map.press('item:p2', { count: true });
    assert.equal(map.tip().textContent, 'Drop on a client');
    assert.ok(looks(map.box, 'item:p2').includes('dragging'));
    map.move(...map.onto('client:codex'));
    map.up(...map.onto('client:codex'));
    assert.equal(tray.rows.length, 1);
  } finally {
    map.restore();
    await cancelTray();
  }
});

test('a redraw in the middle of a drag keeps the block with the pointer', async () => {
  const map = libraryDrag();
  try {
    map.press('item:p2');
    map.move(600, 300);
    const card = node(map.box, 'block:item:p2');
    // The press was 10 px into the block.
    assert.equal(card.style.translate, '590px 290px');
    // Another change joins the tray: the map draws again in place.
    addToTray({ action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'pr-review@demo-market' } });
    await flush();
    assert.equal(card.style.translate, '590px 290px');
    assert.ok(looks(map.box, 'item:p2').includes('dragging'));
    assert.equal(map.tip().textContent, 'Drop on a client');
    map.move(610, 300);
    assert.equal(card.style.translate, '600px 290px');
    map.up(610, 300);
    await flush();
    assert.ok(!looks(map.box, 'item:p2').includes('dragging'));
  } finally {
    map.restore();
    await cancelTray();
  }
});


// The × of a link (library-notes §5, decisions "Link ×"). It only adds a row to the tray.
const { setBusy } = await import('../../src/kitden/web/static/js/store.js');
const { linkRemoval } = await import('../../src/kitden/web/static/js/library-rules.js');

// Superpowers: Claude Code removes its own entry, Cursor reads it through Claude Code (faint).
// browser: Codex's own. ui-kit: Cursor's own plugin. release-notes: a skill Claude Code and Codex
// load on their own. ui-polish: a skill in Cursor's own folder. calendar: Codex is not sure.
const X_SAMPLE = {
  ...MEDIUM,
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', items: [
      plugin('p2', 'superpowers', { by: { claude_code: 'on', cursor: 'on' }, through: { cursor: 'claude_code' }, items: { claude_code: ['cc-sp'], cursor: ['cu-sp'] }, inside: { ...none, skills: ['brainstorm'] }, count: 1, can: { add: ['codex'], off: ['claude_code'], remove: ['claude_code'] } }),
      plugin('p5', 'browser', { by: { codex: 'on' }, items: { codex: ['cx-br'] }, can: { add: [], off: ['codex'], remove: ['codex'] } }),
      plugin('p6', 'ui-kit', { by: { cursor: 'on' }, items: { cursor: ['cu-ui'] }, can: { add: [], off: [], remove: [] } }),
    ] },
    { key: 'other', name: 'Other plugins', icon: 'puzzle', kind: 'other', items: [plugin('p4', 'calendar', { by: { codex: 'unknown' }, items: { codex: ['cx-cal'] }, can: { add: [], off: [], remove: [] } })] },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
      own('s1', 'release-notes', 'skill', { by: { claude_code: 'on', codex: 'on' }, items: { claude_code: ['cc-rn'], codex: ['cx-rn'] }, can: { add: [], off: ['claude_code', 'codex'], remove: ['claude_code', 'codex'] } }),
      own('s2', 'ui-polish', 'skill', { by: { cursor: 'on' }, items: { cursor: ['cu-pol'] }, can: { add: [], off: [], remove: ['cursor'] } }),
    ] },
    { key: 'settings', name: 'Your settings', icon: 'settings', kind: 'settings', items: [own('h1', 'PreToolUse: Bash', 'hook', { by: { claude_code: 'on' }, items: { claude_code: ['cc-h'] }, can: {} })] },
  ],
};

// Pointing at a link, as the page hears it: its hit takes the pointer, and the × shows. Delete is
// the key the hit hears.
function linkX(sample = X_SAMPLE) {
  const { box } = showMap(sample);
  settle();
  const crossOf = () => walk(box).find((n) => n.classList.contains('link-x'));
  const x = {
    box,
    hit: (id) => node(box, `link:${id}`),
    // The words the × would say, and whether there is one at all.
    tip: (id) => x.hit(id).getAttribute('aria-description'),
    point(id) {
      x.hit(id).listeners.pointerover[0]();
      return crossOf();
    },
    press(id) {
      const cross = x.point(id);
      assert.equal(cross.hidden, false, `${id} shows a ×`);
      cross.listeners.click[0]();
    },
    del(id, extra = {}) {
      const event = { key: 'Delete', repeat: false, altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...extra };
      x.hit(id).listeners.keydown[0](event);
      return event;
    },
    leaving: () => walk(box).filter((n) => /^link /.test(n.className) && n.classList.contains('leaving')).length,
  };
  return x;
}
const bodies = () => tray.rows.map((r) => r.body);

test("a client→plugin link's × adds plugin.remove for that client", async () => {
  const x = linkX();
  try {
    assert.equal(x.tip('client:claude_code>item:p2'), 'Remove superpowers from Claude Code');
    assert.equal(x.hit('client:claude_code>item:p2').getAttribute('aria-keyshortcuts'), 'Delete');
    assert.equal(x.point('client:claude_code>item:p2').getAttribute('aria-label'), 'Remove superpowers from Claude Code');
    assert.equal(x.tip('client:codex>item:p5'), 'Remove browser from Codex');
    x.press('client:claude_code>item:p2');
    assert.deepEqual(bodies(), [{ action: 'plugin.remove', targets: [{ item: 'cc-sp' }], params: {} }]);
    assert.equal(tray.rows[0].icon, 'x');
    // Nothing is written: the row waits in the tray, and its link is drawn leaving. Cursor's faint
    // line through Claude Code goes with it (final fix wave), and has no × of its own.
    await flush();
    assert.equal(x.leaving(), 2);
    assert.ok(walk(x.box).some((n) => /^link /.test(n.className) && n.classList.contains('faint') && n.classList.contains('leaving')));
    assert.equal(x.tip('client:cursor>item:p2'), null);
    assert.equal(x.tip('client:claude_code>item:p2'), 'Take it out of the preview');
    // The × again takes the row out, and the link is whole again.
    x.press('client:claude_code>item:p2');
    await flush();
    assert.equal(tray.rows.length, 0);
    assert.equal(x.leaving(), 0);
    assert.equal(x.tip('client:claude_code>item:p2'), 'Remove superpowers from Claude Code');
  } finally {
    await cancelTray();
  }
});

test("a client→skill link's × turns it off in Claude Code or Codex, and removes Cursor's own copy", async () => {
  const x = linkX();
  try {
    assert.equal(x.tip('client:claude_code>item:s1'), 'Turn off release-notes in Claude Code');
    assert.equal(x.tip('client:codex>item:s1'), 'Turn off release-notes in Codex');
    assert.equal(x.tip('client:cursor>item:s2'), 'Remove ui-polish from Cursor');
    x.press('client:codex>item:s1');
    x.press('client:cursor>item:s2');
    assert.deepEqual(bodies(), [
      { action: 'skill.rule', targets: [{ client: 'codex', item: 'cx-rn' }], params: { scope: 'all', off: true } },
      { action: 'skill.remove', targets: [{ item: 'cu-pol' }], params: {} },
    ]);
    // The same rows as Details' "Turn off for all projects…".
    const { offBodies } = await import('../../src/kitden/web/static/js/library-rules.js');
    assert.deepEqual(bodies()[0], offBodies(X_SAMPLE.groups[2].items[0])[1]);
    await flush();
    // The row of Details is the same row: the × says so.
    assert.equal(x.tip('client:codex>item:s1'), 'Take it out of the preview');
  } finally {
    await cancelTray();
  }
});

test("Claude Code's skill × stays beside a skill rule of a project in the tray", async () => {
  const x = linkX();
  try {
    addToTray({ action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-rn' }], params: { scope: 'project', project: 'atlas', off: true } });
    await flush();
    assert.equal(x.tip('client:claude_code>item:s1'), 'Turn off release-notes in Claude Code');
    assert.equal(x.tip('client:codex>item:s1'), 'Turn off release-notes in Codex');
  } finally {
    await cancelTray();
  }
});

test("a preview link's × takes the row out", async () => {
  const x = linkX();
  try {
    addToTray(addBody(X_SAMPLE.groups[0].items[0], 'codex'));
    await flush();
    assert.equal(x.tip('client:codex>item:p2'), 'Take it out of the preview');
    x.press('client:codex>item:p2');
    await flush();
    assert.equal(tray.rows.length, 0);
    assert.equal(node(x.box, 'link:client:codex>item:p2'), null);
  } finally {
    await cancelTray();
  }
});

test('plugin→inside, Cursor plugin, faint, Unknown and hook links have no ×', async () => {
  const x = linkX();
  try {
    // The Unknown client has no link; a Cursor plugin, a faint line and a hook link have no ×.
    assert.equal(node(x.box, 'link:client:codex>item:p4'), null);
    for (const id of ['client:cursor>item:p6', 'client:cursor>item:p2', 'client:claude_code>item:h1']) {
      assert.ok(x.hit(id), id);
      assert.equal(x.tip(id), null, id);
      assert.equal(x.hit(id).getAttribute('aria-keyshortcuts'), null, id);
      x.hit(id).listeners.pointerover[0]();
      assert.ok(walk(x.box).filter((n) => n.classList.contains('link-x')).every((n) => n.hidden), id);
    }
    // A plugin's inside link: the plugin opens, its link takes the pointer and says nothing.
    node(x.box, 'block:item:p2').listeners.click[0]();
    await flush();
    const inside = 'item:p2>part:p2:skills:brainstorm';
    assert.ok(x.hit(inside));
    assert.equal(x.tip(inside), null);
    // Delete on a link with no × is left to the page.
    assert.equal(x.del('client:cursor>item:p6').defaultPrevented, false);
    assert.equal(tray.rows.length, 0);
    // None of them can be removed from the helper either.
    assert.equal(linkRemoval(X_SAMPLE.groups[0].items[2], 'cursor'), null);
    assert.equal(linkRemoval(X_SAMPLE.groups[0].items[0], 'cursor'), null);
  } finally {
    await cancelTray();
  }
});

test('Delete on a focused link does what its × does', async () => {
  const x = linkX();
  try {
    // A held key or a key with a modifier is not a press.
    for (const extra of [{ repeat: true }, { metaKey: true }]) {
      x.del('client:codex>item:p5', extra);
      assert.equal(tray.rows.length, 0);
    }
    const event = x.del('client:codex>item:p5');
    assert.equal(event.defaultPrevented, true);
    assert.deepEqual(bodies(), [{ action: 'plugin.remove', targets: [{ item: 'cx-br' }], params: {} }]);
    await flush();
    // Delete again takes the row out.
    x.del('client:codex>item:p5');
    await flush();
    assert.equal(tray.rows.length, 0);
  } finally {
    await cancelTray();
  }
});

test('while a change is written the × waits and removes nothing', async () => {
  const x = linkX();
  try {
    setBusy(true);
    const cross = x.point('client:codex>item:p5');
    assert.equal(cross.getAttribute('aria-disabled'), 'true');
    assert.equal(cross.title, 'Another change is being written.');
    cross.listeners.click[0]();
    x.del('client:codex>item:p5');
    assert.equal(tray.rows.length, 0);
    setBusy(false);
    assert.equal(x.point('client:codex>item:p5').getAttribute('aria-disabled'), null);
  } finally {
    setBusy(false);
    await cancelTray();
  }
});

test('the Map says which clients are off, as text only, once', () => {
  const was = data.clients;
  try {
    Object.assign(data, { libraryMap: MEDIUM, projects: [], clients: [{ id: 'codex', status: 'off' }] });
    data.scope.libraryMap = '';
    Object.assign(state, { view: 'library', mode: 'map', kind: 'plugin', project: '', q: '', selected: null });
    main.replaceChildren();
    renderLibrary(main);
    settle();
    const lines = walk(main).filter((n) => n.classList.contains('scope-note') && n.textContent === 'Codex is turned off in Kitden.');
    assert.equal(lines.length, 1);
    assert.equal(lines[0].children.length, 0);
    data.clients = [{ id: 'codex', status: 'found' }];
    main.replaceChildren();
    renderLibrary(main);
    settle();
    assert.equal(walk(main).filter((n) => n.classList.contains('scope-note')).length, 0);
  } finally {
    data.clients = was;
  }
});

test('an online drag keeps the discovery identity and chooses only the drop client', () => {
  const item = { kind: 'skill', name: 'frontend-design', skill: 'frontend-design', discovery: 'catalog-id' };
  assert.deepEqual(addBody(item, 'codex'), {
    action: 'skill.install', targets: [{ client: 'codex' }],
    params: { skill: 'frontend-design', discovery: 'catalog-id' },
  });
});

test('a plugin that shows its own name is still added, turned off and removed by its id', async () => {
  const { offBodies, removeBodies } = await import('../../src/kitden/web/static/js/library-rules.js');
  const item = { kind: 'plugin', name: 'Photo Studio', plugin: 'app-6a3293e1@remote', items: { codex: ['cx-app'] }, can: { add: ['claude_code'], off: ['codex'], remove: ['codex'] } };
  assert.deepEqual(addBody(item, 'claude_code').params, { plugin: 'app-6a3293e1@remote' });
  assert.deepEqual(offBodies(item)[0].targets, [{ item: 'cx-app' }]);
  assert.deepEqual(removeBodies(item)[0].body.targets, [{ item: 'cx-app' }]);
  assert.ok(!JSON.stringify([addBody(item, 'claude_code'), offBodies(item), removeBodies(item)]).includes('Photo Studio'));
});

test('the Library map starts with every source folded; Inside does not fold', () => {
  const { box } = showMap(MEDIUM, { open: false });
  settle();
  for (const g of ['group:marketplace:demo-market', 'group:skills']) assert.ok(node(box, `block:stack:${g}:all`), g);
  assert.equal(node(box, 'block:item:p1'), null);
  // A group of one card never folds.
  assert.ok(node(box, 'block:item:p4') && node(box, 'block:item:h1'));
  // A plugin's Inside opens as before, eight a page with a stack below, and has no Collapse.
  const inside = layoutTree(libraryTree(LARGE), { open: new Set(['item:b0']), spread: new Set(['group:marketplace:bench-market']), narrow: false });
  assert.equal(inside.blocks.filter((b) => b.kind === 'part').length, 8);
  assert.ok(!inside.blocks.some((b) => b.id === 'collapse:inside:item:b0'));
  assert.equal(inside.blocks.find((b) => b.id === 'stack:inside:item:b0:after').holds.length, 12);
  spreadAll(box);
  settle();
});

test('a marketplace caption opens its Details and leaves its group folded', () => {
  const { box } = showMap(MEDIUM, { open: false });
  settle();
  const caption = node(box, 'block:group:marketplace:demo-market');
  caption.listeners.click[0]({ target: caption });
  settle();
  assert.match(node(box, 'block:group:marketplace:demo-market').className, /\bselected\b/);
  assert.ok(node(box, 'block:stack:group:marketplace:demo-market:all'));
  spreadAll(box);
  settle();
});

test('Collapse folds a source back, and focus goes to its stack', () => {
  const { box } = showMap(MEDIUM);
  settle();
  assert.ok(node(box, 'block:item:p1'));
  const collapse = node(box, 'block:collapse:group:marketplace:demo-market');
  collapse.listeners.click[0]({ target: collapse });
  settle();
  assert.equal(node(box, 'block:item:p1'), null);
  assert.equal(document.activeElement?.dataset?.focus, 'block:stack:group:marketplace:demo-market:all');
  assert.equal(document.activeElement, node(box, 'block:stack:group:marketplace:demo-market:all'));
  spreadAll(box);
  settle();
});

// Two clients compared (library-compare.js): a press on one client, then another, asks the List's
// Differences for the two and keeps only what they do not have the same.
const { libraryPair, onLibrarySelect } = await import('../../src/kitden/web/static/js/library-map.js');
const { freshness, loadCompare } = await import('../../src/kitden/web/static/js/store.js');
const cell = (s) => ({ state: s });
const PAIR_URL = '/api/library-list?show=diff&hidden=cursor&pair=1';
// What Claude Code and Codex of the medium sample do not have the same.
const PAIR_LIST = { groups: [{ items: [
  { id: 'p1', cells: { claude_code: cell('none'), codex: cell('off') } },
  { id: 'p2', cells: { claude_code: cell('on'), codex: cell('none') } },
  { id: 'p3', cells: { claude_code: cell('none'), codex: cell('on') } },
  { id: 's1', cells: { claude_code: cell('on'), codex: cell('none') } },
] }] };
const lists = (asked) => asked.filter((url) => url.startsWith('/api/library-list'));
const litBlocks = (box) => walk(box).filter((n) => (n.dataset.focus || '').startsWith('block:') && n.className.split(' ').includes('lit')).map((n) => n.dataset.focus).sort();

// The store keeps one answer for a pair: a read for another project puts it away, so a test starts
// with none.
async function forgetPair() {
  const plain = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ groups: [] }) });
  Object.assign(state, { project: 'forget', compare: 'codex,cursor' });
  await loadCompare();
  Object.assign(state, { project: '', compare: '' });
  globalThis.fetch = plain;
}

// The map drawn with the clients read; the server holds each answer until the test gives it.
async function comparing(fn, { sample = MEDIUM, open = true, q = '' } = {}) {
  const heard = [];
  const asked = [];
  const waiting = [];
  const was = data.clients;
  onLibrarySelect((id) => heard.push(id));
  globalThis.fetch = (url) => {
    asked.push(url);
    return new Promise((done) => waiting.push({ url, done }));
  };
  data.clients = sample.clients;
  now += 1;
  freshness.reloadStartedAt = now;
  try {
    const { box } = showMap(sample, { open, q });
    settle();
    const press = async (id) => { node(box, `block:${id}`).listeners.click[0]({ target: node(box, `block:${id}`) }); await flush(); };
    const escape = async () => { for (const fn of box.listeners.keydown) fn({ key: 'Escape', preventDefault() {}, stopPropagation() {} }); await flush(); };
    // The pair's answer; `reply` answers another read by its address.
    const reply = async (url, body, ok = true) => { const at = waiting.findIndex((w) => w.url.startsWith(url)); waiting.splice(at, 1)[0].done({ ok, status: ok ? 200 : 500, json: async () => body }); await flush(); };
    const answer = (body, ok = true) => reply('/api/library-list?show=diff', body, ok);
    await fn({ box, heard, asked, press, escape, answer, reply });
  } finally {
    onLibrarySelect(null);
    Object.assign(state, { compare: '', selected: null, q: '' });
    await forgetPair();
    globalThis.fetch = () => new Promise(() => {});
    data.clients = was;
  }
}

test('a press on Claude Code, then Codex, compares the two and asks for them once', async () => {
  await comparing(async ({ box, asked, press }) => {
    await press('client:claude_code');
    assert.deepEqual(lists(asked), []);
    await press('client:codex');
    assert.ok(looks(box, 'client:claude_code').includes('selected') && looks(box, 'client:codex').includes('selected'));
    assert.equal(state.compare, 'claude_code,codex');
    assert.deepEqual(lists(asked), [PAIR_URL]);
  });
});

test('a client with a file that could not be read still joins a comparison', async () => {
  await comparing(async ({ press }) => {
    await press('client:claude_code');
    await press('client:codex');
    assert.equal(state.compare, 'claude_code,codex');
  }, { sample: UNREAD });
});

test('once the answer comes the map keeps what differs, opens its groups and dims the other client', async () => {
  await comparing(async ({ box, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    // Before the answer every card is still there, in its folded group.
    assert.ok(node(box, 'block:stack:group:skills:all'));
    assert.ok(!box.classList.contains('focus'));
    await answer(PAIR_LIST);
    for (const id of ['p1', 'p2', 'p3', 's1']) assert.ok(node(box, `block:item:${id}`), id);
    for (const id of ['p4', 's2', 'h1']) assert.equal(node(box, `block:item:${id}`), null, id);
    // A group with nothing left is not drawn.
    assert.equal(node(box, 'block:group:settings'), null);
    assert.ok(!walk(box).some((n) => n.textContent === 'Your settings'));
    assert.ok(box.classList.contains('focus'));
    assert.ok(!looks(box, 'client:cursor').includes('lit'));
    assert.ok(looks(box, 'client:claude_code').includes('lit') && looks(box, 'item:p3').includes('lit'));
    assert.ok(!linkKeys(box).some((key) => key.startsWith('link:client:cursor>')));
    assert.ok(linkKeys(box).includes('link:client:codex>item:p3'));
    const shown = libraryPair();
    assert.deepEqual([shown.pair, [...shown.diff.keys()].sort()], [['client:claude_code', 'client:codex'], ['p1', 'p2', 'p3', 's1']]);
  }, { open: false });
});

test('a card the lines cannot explain says why in its meta', async () => {
  await comparing(async ({ box, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    assert.ok(texts(node(box, 'block:item:p1')).includes('Off in Codex'));
    assert.ok(!texts(node(box, 'block:item:p2')).some((t) => t.includes(' in ')));
  });
});

test('a card opens inside the pair; Escape lets the card go, then the pair, and the map is back', async () => {
  await comparing(async ({ box, heard, press, escape, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    // Once more when the answer comes, so the pair's Details draw their counts.
    assert.deepEqual(heard, ['client:claude_code', 'pair', 'pair']);
    await press('item:s1');
    assert.equal(heard.at(-1), 'item:s1');
    assert.ok(looks(box, 'item:s1').includes('selected'));
    assert.equal(state.compare, 'claude_code,codex');
    assert.ok(looks(box, 'client:codex').includes('selected'));
    await escape();
    assert.equal(heard.at(-1), 'pair');
    assert.ok(!looks(box, 'item:s1').includes('selected'));
    assert.equal(state.compare, 'claude_code,codex');
    await escape();
    assert.equal(heard.at(-1), null);
    assert.equal(state.compare, '');
    // The groups are folded again, as they were before the pair.
    assert.equal(node(box, 'block:item:p1'), null);
    assert.ok(node(box, 'block:stack:group:skills:all'));
    assert.equal(libraryPair(), null);
  }, { open: false });
  // The page a group showed comes back too.
  const LARGE_LIST = { groups: [{ items: [
    ...['b0', 'b1', 'b2'].map((id) => ({ id, cells: { claude_code: cell('on'), codex: cell('none') } })),
    { id: 'k0', cells: { claude_code: cell('none'), codex: cell('on') } },
  ] }] };
  await comparing(async ({ box, press, escape, answer }) => {
    const after = node(box, 'block:stack:group:marketplace:bench-market:after');
    after.listeners.click[0]({ target: after });
    settle();
    assert.ok(node(box, 'block:item:b5') && !node(box, 'block:item:b0'));
    await press('client:claude_code');
    await press('client:codex');
    await answer(LARGE_LIST);
    assert.ok(node(box, 'block:item:b0') && !node(box, 'block:item:b5'));
    await escape();
    assert.ok(node(box, 'block:item:b5') && !node(box, 'block:item:b0'));
  }, { sample: LARGE });
});

test('a press on empty map lets the card go, then the pair', async () => {
  await comparing(async ({ box, heard, press, answer }) => {
    const area = walk(box).find((n) => n.classList.contains('map-area'));
    const empty = async () => { for (const fn of box.listeners.click) fn({ target: area }); await flush(); };
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await press('item:s1');
    await empty();
    assert.deepEqual([heard.at(-1), state.compare], ['pair', 'claude_code,codex']);
    await empty();
    assert.deepEqual([heard.at(-1), state.compare], [null, '']);
    assert.ok(node(box, 'block:item:s2'));
  });
});

test('a press on one of the two leaves the other selected alone', async () => {
  await comparing(async ({ box, heard, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await press('client:claude_code');
    assert.equal(state.compare, '');
    assert.equal(heard.at(-1), 'client:codex');
    assert.ok(looks(box, 'client:codex').includes('selected'));
    assert.ok(!looks(box, 'client:claude_code').includes('selected'));
    // As a single selection today: the client lights what it loads.
    assert.ok(looks(box, 'item:p3').includes('lit') && !looks(box, 'item:p2').includes('lit'));
    assert.ok(node(box, 'block:item:s2'));
  });
});

test('a third client takes the place of the one picked first', async () => {
  await comparing(async ({ box, asked, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await press('client:cursor');
    assert.equal(state.compare, 'codex,cursor');
    assert.deepEqual(lists(asked), [PAIR_URL, '/api/library-list?show=diff&hidden=claude_code&pair=1']);
    assert.ok(looks(box, 'client:cursor').includes('selected') && !looks(box, 'client:claude_code').includes('selected'));
  });
});

test('pointing at a client lights nothing while a pair is on', async () => {
  await comparing(async ({ box, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    const lit = litBlocks(box);
    for (const fn of box.listeners.pointerover) fn({ target: node(box, 'block:client:cursor') });
    assert.deepEqual(litBlocks(box), lit);
    for (const fn of box.listeners.pointerleave) fn({});
  });
});

test('a drag that starts while a card is open in a pair lets the card go and keeps the pair', async () => {
  await comparing(async ({ heard, answer }) => {
    const drag = libraryDrag();
    try {
      // libraryDrag drew the map again: the pair starts on it.
      const on = async (id) => { node(drag.box, `block:${id}`).listeners.click[0]({}); await flush(); };
      await on('client:claude_code');
      await on('client:codex');
      await answer(PAIR_LIST);
      await on('item:s1');
      assert.equal(heard.at(-1), 'item:s1');
      drag.press('item:p2');
      assert.deepEqual([heard.at(-1), state.compare], ['pair', 'claude_code,codex']);
      drag.up(0, 0);
      await flush();
      assert.ok(looks(drag.box, 'client:codex').includes('selected'));
    } finally {
      drag.restore();
    }
  }, { sample: DRAG_SAMPLE });
});

// Review Focus
test('a new map answer after a reload asks for the pair again and draws from the new answer', async () => {
  await comparing(async ({ box, asked, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    assert.ok(node(box, 'block:item:p3'));
    now += 1;
    freshness.reloadStartedAt = now;
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.deepEqual(lists(asked), [PAIR_URL, PAIR_URL]);
    // Until it comes the old answer stays; then test-helper, now the same, leaves.
    assert.ok(node(box, 'block:item:p3'));
    await answer({ groups: [{ items: PAIR_LIST.groups[0].items.filter((i) => i.id !== 'p3') }] });
    assert.equal(node(box, 'block:item:p3'), null);
    assert.ok(node(box, 'block:item:p2'));
  });
});

test('a failed answer lets the pair go and reports the error', async () => {
  const said = [];
  const plain = console.error;
  console.error = (error) => said.push(String(error));
  try {
    await comparing(async ({ box, heard, press, answer }) => {
      await press('client:claude_code');
      await press('client:codex');
      await answer({}, false);
      assert.equal(state.compare, '');
      assert.equal(heard.at(-1), null);
      assert.deepEqual(said, [`Error: ${PAIR_URL}: 500`]);
      assert.ok(node(box, 'block:item:s2'));
      assert.ok(!looks(box, 'client:codex').includes('selected'));
    });
  } finally {
    console.error = plain;
  }
});

test('a pair whose client is not on the map is dropped and the map shows as today', async () => {
  const noCodex = { ...MEDIUM, clients: MEDIUM.clients.filter((c) => c.id !== 'codex') };
  const one = { ...MEDIUM, clients: MEDIUM.clients.filter((c) => c.id === 'claude_code') };
  for (const [sample, address] of [[noCodex, '#library?compare=claude_code,codex'], [one, '#library?compare=claude_code,cursor']]) {
    await comparing(async ({ asked }) => {
      state.compare = parseHash(address).compare;
      main.replaceChildren();
      renderLibrary(main);
      await flush();
      assert.equal(state.compare, '', address);
      assert.deepEqual(lists(asked), [], address);
      assert.equal(libraryPair(), null, address);
    }, { sample });
  }
});

test('a card whose change waits in the tray stays while a pair is on', async () => {
  try {
    await comparing(async ({ box, press, answer }) => {
      addToTray(addBody(DRAG_SAMPLE.groups[2].items.at(-1), 'cursor'));
      await flush();
      await press('client:claude_code');
      await press('client:codex');
      await answer(PAIR_LIST);
      assert.ok(node(box, 'block:item:s3'));
      assert.equal(node(box, 'block:item:s2'), null);
    }, { sample: DRAG_SAMPLE });
  } finally {
    await cancelTray();
  }
});

test('with a search the chip counts the matches among the cards the pair keeps', async () => {
  await comparing(async ({ press, answer }) => {
    // pr-review, test-helper (its "fixtures"), release-notes and the hook; the pair keeps no hook.
    assert.equal(pages['#find-chip'].textContent, '4 matches');
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    assert.equal(pages['#find-chip'].textContent, '3 matches');
  }, { q: 're' });
});

test('when nothing differs the map shows the clients and says so', async () => {
  await comparing(async ({ box, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer({ groups: [] });
    for (const id of ['claude_code', 'codex', 'cursor']) assert.ok(node(box, `block:client:${id}`), id);
    assert.ok(!walk(box).some((n) => (n.dataset.focus || '').startsWith('block:item:')));
    assert.ok(texts(box).includes('Nothing differs'));
  });
});

test('another project picked keeps the pair and asks for it there', async () => {
  const projects = data.projects;
  try {
    await comparing(async ({ box, asked, press, answer }) => {
      await press('client:claude_code');
      await press('client:codex');
      await answer(PAIR_LIST);
      Object.assign(data, { projects: [{ id: 'a', path: '/home/work/atlas' }] });
      data.scope.libraryMap = 'a';
      state.project = 'a';
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      assert.equal(state.compare, 'claude_code,codex');
      assert.equal(lists(asked).at(-1), '/api/library-list?show=diff&project=a&hidden=cursor&pair=1');
      await answer({ groups: [{ items: PAIR_LIST.groups[0].items.filter((i) => i.id === 'p2') }] });
      assert.ok(node(box, 'block:item:p2'));
      assert.equal(node(box, 'block:item:p1'), null);
    });
  } finally {
    data.projects = projects;
    data.scope.libraryMap = '';
    state.project = '';
  }
});

test('an address with a pair draws the pair once its answer comes, and asks only once the clients are read', async () => {
  await comparing(async ({ asked, answer }) => {
    // The clients are not read yet: nothing is asked, the map shows as it is.
    data.clients = null;
    state.compare = parseHash('#library?compare=claude_code,codex').compare;
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.deepEqual(lists(asked), []);
    assert.ok(looks(map(), 'client:codex').includes('selected'));
    // They come and the page draws again.
    data.clients = MEDIUM.clients;
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.deepEqual(lists(asked), [PAIR_URL]);
    await answer(PAIR_LIST);
    assert.ok(looks(map(), 'client:claude_code').includes('selected') && looks(map(), 'client:codex').includes('selected'));
    assert.equal(node(map(), 'block:item:s2'), null);
    assert.ok(node(map(), 'block:item:p3'));
  });
});

test('a card open while the pair is read, and not kept by its answer, goes and Details hear "pair"', async () => {
  await comparing(async ({ box, heard, press, escape, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await press('item:s2');
    assert.equal(heard.at(-1), 'item:s2');
    await answer(PAIR_LIST);
    assert.equal(node(box, 'block:item:s2'), null);
    assert.equal(heard.at(-1), 'pair');
    assert.ok(!walk(box).some((n) => (n.dataset.focus || '').startsWith('block:item:') && looks(box, n.dataset.focus.slice(6)).includes('selected')));
    // The next Escape lets the pair go: no card was open.
    await escape();
    assert.deepEqual([heard.at(-1), state.compare], [null, '']);
  });
});

test('a card open in a pair that a rescan makes the same goes, and Details hear "pair"', async () => {
  await comparing(async ({ box, heard, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await press('item:s1');
    assert.equal(heard.at(-1), 'item:s1');
    now += 1;
    freshness.reloadStartedAt = now;
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.equal(heard.at(-1), 'item:s1');
    await answer({ groups: [{ items: PAIR_LIST.groups[0].items.filter((i) => i.id !== 's1') }] });
    assert.equal(node(box, 'block:item:s1'), null);
    assert.deepEqual([heard.at(-1), state.compare], ['pair', 'claude_code,codex']);
  });
});

test('"Nothing differs" is words, not a block: a press on it is a press on empty map', async () => {
  await comparing(async ({ box, heard, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer({ groups: [] });
    const words = walk(box).find((n) => n.tagName === 'DIV' && n.className.split(' ').includes('caption') && n.textContent === 'Nothing differs');
    assert.ok(words);
    assert.equal(words.listeners.click, undefined);
    for (const fn of box.listeners.click) fn({ target: words });
    await flush();
    assert.ok(!heard.includes('nothing'));
    assert.notEqual(state.selected, 'nothing');
    assert.deepEqual([heard.at(-1), state.compare], [null, '']);
  });
});

test('a client pressed while a card is open in a pair', async () => {
  // [pressed, what Details hear, the pair after, the client selected alone]
  const cases = [
    ['client:claude_code', 'client:codex', '', 'client:codex'],
    ['client:codex', 'client:claude_code', '', 'client:claude_code'],
    ['client:cursor', 'pair', 'codex,cursor', null],
  ];
  for (const [pressed, hears, pair, alone] of cases) {
    await comparing(async ({ box, heard, press, answer }) => {
      await press('client:claude_code');
      await press('client:codex');
      await answer(PAIR_LIST);
      await press('item:s1');
      await press(pressed);
      assert.equal(heard.at(-1), hears, pressed);
      assert.equal(state.compare, pair, pressed);
      // The client left alone is named in the address; a pair has no name there.
      assert.equal(selFor(state.selected), alone || '', pressed);
      assert.ok(!looks(box, 'item:s1').includes('selected'), pressed);
      const selected = ['claude_code', 'codex', 'cursor'].map((id) => `client:${id}`).filter((id) => looks(box, id).includes('selected'));
      assert.deepEqual(selected, alone ? [alone] : ['client:codex', 'client:cursor'], pressed);
    });
  }
});

test('a client not installed or not read is selected alone and never joins a pair', async () => {
  // The map answer lists them too (views/library_map.py map_clients).
  const sample = { ...MEDIUM, clients: [
    MEDIUM.clients[0],
    { id: 'codex', name: 'Codex', state: 'missing', words: 'Not installed' },
    { id: 'cursor', name: 'Cursor', state: 'unreadable', words: 'Could not read' },
  ] };
  await comparing(async ({ box, heard, asked, press }) => {
    await press('client:claude_code');
    await press('client:codex');
    assert.deepEqual([state.compare, heard.at(-1)], ['', 'client:codex']);
    assert.ok(looks(box, 'client:codex').includes('selected') && !looks(box, 'client:claude_code').includes('selected'));
    await press('client:cursor');
    assert.deepEqual([state.compare, heard.at(-1)], ['', 'client:cursor']);
    await press('client:claude_code');
    assert.deepEqual([state.compare, heard.at(-1)], ['', 'client:claude_code']);
    // An address that names one goes quietly.
    for (const address of ['#library?compare=claude_code,codex', '#library?compare=cursor,claude_code']) {
      state.compare = parseHash(address).compare;
      main.replaceChildren();
      renderLibrary(main);
      await flush();
      assert.equal(state.compare, '', address);
      assert.equal(libraryPair(), null, address);
    }
    assert.deepEqual(lists(asked), []);
  }, { sample });
});

test('a client pressed while a link is selected selects the client', async () => {
  await comparing(async ({ box, heard, asked, press }) => {
    node(box, 'link:client:claude_code>item:p2').listeners.click[0]();
    await flush();
    assert.equal(heard.at(-1), 'client:claude_code>item:p2');
    await press('client:codex');
    assert.deepEqual([heard.at(-1), state.compare], ['client:codex', '']);
    assert.ok(looks(box, 'client:codex').includes('selected'));
    assert.deepEqual(lists(asked), []);
  });
});

test('back on the Library by the rail after a pair, the groups are folded as before it', async () => {
  await comparing(async ({ press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    assert.ok(node(map(), 'block:item:p1'));
    // Another page drops the pair (store.js place); the rail then draws a new map.
    Object.assign(state, { view: 'overview', compare: '' });
    main.replaceChildren();
    state.view = 'library';
    renderLibrary(main);
    await flush();
    assert.equal(node(map(), 'block:item:p1'), null);
    assert.ok(node(map(), 'block:stack:group:skills:all'));
  }, { open: false });
});

test("a third client keeps the map drawn last until the new pair's answer comes", async () => {
  await comparing(async ({ box, press, answer }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await press('client:cursor');
    // The clients' look changes at once; the cards stay as they were.
    assert.ok(looks(box, 'client:cursor').includes('selected') && !looks(box, 'client:claude_code').includes('selected'));
    assert.equal(node(box, 'block:item:s2'), null);
    assert.ok(node(box, 'block:item:p1'));
    await answer({ groups: [{ items: [{ id: 's2', cells: { codex: cell('none'), cursor: cell('on') } }] }] });
    assert.ok(node(box, 'block:item:s2'));
    assert.equal(node(box, 'block:item:p1'), null);
  });
});

// With no Details opened (a narrow window, library-details.js), the map alone keeps the pair: the
// client pressed keeps focus, and one Escape is one step back.
test('with no Details opened a client keeps focus and the pair stays until Escape', async () => {
  await comparing(async ({ box, heard, press, escape, answer }) => {
    for (const id of ['client:claude_code', 'client:codex']) {
      node(box, `block:${id}`).focus();
      await press(id);
      assert.equal(document.activeElement, node(box, `block:${id}`));
    }
    await answer(PAIR_LIST);
    assert.equal(document.activeElement, node(box, 'block:client:codex'));
    assert.deepEqual([heard.at(-1), state.compare], ['pair', 'claude_code,codex']);
    await press('item:s1');
    await escape();
    assert.deepEqual([heard.at(-1), state.compare], ['pair', 'claude_code,codex']);
    await escape();
    assert.deepEqual([heard.at(-1), state.compare], [null, '']);
  });
});

// The filter by kind of work (library-tasks.js): a funnel at the end of the top search box opens a
// menu of the kinds with their counts; the kind on shows as a chip before the search text. The
// List's plain rows say which skills each kind keeps.
const { loadLibrary, loadLibraryFor } = await import('../../src/kitden/web/static/js/library.js');
const { keepTree } = await import('../../src/kitden/web/static/js/library-compare.js');
const { skillCard } = await import('../../src/kitden/web/static/js/library-details.js');
const { fixedTasks, kindLabel, taskItems } = await import('../../src/kitden/web/static/js/library-tasks.js');
const { setRenderer } = await import('../../src/kitden/web/static/js/store.js');
const PLAIN_URL = '/api/library-list?kind=plugin&show=mine';
// A row of the List (views/library.py library_list), with the task ids the server gives it.
const listEntry = (id, kind, tasks) => ({ id, kind, name: id, source: '', same_name: false, lookup: id, flags: [], count: null, cells: {}, tasks });
const rowsOf = (...items) => ({ columns: [{ id: 'claude_code', name: 'Claude Code', mark: 'claude', hidden: false, note: null }], attention: 0, notes: [], groups: [{ key: 'all', name: 'All', icon: 'store', kind: 'skills', items }] });
// release-notes is docs and automation, ui-polish is UI & design; a plugin is in no task.
const ROWS = rowsOf(listEntry('p2', 'plugin', []), listEntry('s1', 'skill', ['docs', 'automation']), listEntry('s2', 'skill', ['ui-design']));
const cards = (box) => walk(box).map((n) => n.dataset.focus || '').filter((key) => key.startsWith('block:item:')).map((key) => key.slice(6)).sort();
const stacks = (box) => walk(box).some((n) => (n.dataset.focus || '').startsWith('block:stack:'));
// The funnel and the chip, in the search box.
const funnel = () => walk(searchBox).find((n) => n.dataset.focus === 'filter:kind') || null;
const chip = () => walk(searchBox).find((n) => n.classList.contains('filter-chip')) || null;
// The kind the search box says is on: the chip's words, "" for none. The funnel looks pressed
// exactly while the chip shows.
function kindShown() {
  const words = chip() ? chip().children[0].textContent : '';
  assert.equal(Boolean(funnel() && funnel().classList.contains('chosen')), Boolean(words));
  return words;
}
// The funnel's menu: its list holds the rows and the line before Other.
const menuList = () => funnel().parentNode.children.at(-1).children.at(-1);
const rowWords = (option) => walk(option).filter((n) => ['where-label', 'where-count'].some((c) => n.classList.contains(c))).map((n) => n.textContent).join(' ');
async function openFunnel() {
  if (funnel().getAttribute('aria-expanded') !== 'true') funnel().listeners.click[0]();
  await flush();
  return menuList().children.filter((n) => n.getAttribute('role') === 'option');
}
async function escapeMenu() {
  for (const fn of menuList().listeners.keydown) fn({ key: 'Escape', preventDefault() {}, stopPropagation() {} });
  await flush();
}
// The menu's rows as words ("UI & design 1"); the menu closes again.
async function kindRowsShown() {
  const rows = (await openFunnel()).map(rowWords);
  await escapeMenu();
  return rows;
}
// A press on a kind's row in the menu.
async function pressKind(id) {
  const option = (await openFunnel()).find((n) => rowWords(n).startsWith(`${kindLabel(id)} `));
  option.listeners.click[0]();
  await flush();
}
async function removeFilter() {
  walk(chip()).find((n) => n.tagName === 'BUTTON').listeners.click[0]({});
  await flush();
}

// The List's rows read as the Library reads them when it opens (app.js), for the state as it is
// with `choice` over it.
async function readRows(rows = ROWS, choice = {}) {
  const was = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => rows });
  Object.assign(state, { view: 'library', mode: 'map', show: 'mine', attention: false, q: '', project: '', ...choice });
  now += 1;
  freshness.reloadStartedAt = now;
  try {
    await loadLibrary();
  } finally {
    globalThis.fetch = was;
  }
}

// The rows as the List itself can draw them: each has its cell.
const listRows = () => ({ ...ROWS, groups: ROWS.groups.map((group) => ({ ...group, items: group.items.map((entry) => ({ ...entry, cells: { claude_code: cell('on') } })) })) });

// The map drawn as comparing draws it, with the List's rows read first. A redraw of the page
// (store.js render) draws the Library again in place.
async function filtering(fn, { rows = ROWS, choice = {}, ...options } = {}) {
  await readRows(rows, choice);
  setRenderer(() => { main.replaceChildren(); renderLibrary(main, { again: true }); });
  try {
    await comparing(async (tools) => {
      await fn({ ...tools, pressKind });
    }, options);
  } finally {
    setRenderer(() => {});
    Object.assign(state, { task: '', attention: false });
  }
}

test('the funnel stands at the end of the search box once the rows are read, with no words', async () => {
  await filtering(async () => {
    const button = funnel();
    assert.equal(searchBox.children.at(-1), button.parentNode);
    assert.equal(button.tagName, 'BUTTON');
    assert.deepEqual([button.title, button.getAttribute('aria-label'), button.getAttribute('aria-haspopup'), button.getAttribute('aria-expanded')], ['Filter', 'Filter', 'listbox', 'false']);
    assert.deepEqual(button.children.map((n) => [n.tagName, n.dataset.icon, n.getAttribute('width')]), [['svg', 'funnel', '14']]);
    assert.deepEqual(texts(button), []);
    assert.equal(kindShown(), '');
    assert.equal(chip(), null);
    assert.equal(button.getAttribute('aria-describedby'), null);
    // The row of icons is gone, and the map has no lede.
    assert.equal(walk(main).some((n) => n.getAttribute('role') === 'group' && n.getAttribute('aria-label') === 'Filter'), false);
    assert.equal(walk(main).some((n) => ['lede', 'lede-line'].includes(n.className)), false);
  });
  // Only skills with no kind: the menu has Other alone.
  await filtering(async () => {
    assert.deepEqual(await kindRowsShown(), ['Other 1']);
  }, { rows: rowsOf(listEntry('p2', 'plugin', []), listEntry('s1', 'skill', [])) });
  // No kind and no Other here: no funnel.
  await filtering(async () => {
    assert.equal(funnel(), null);
  }, { rows: rowsOf(listEntry('p2', 'plugin', [])) });
});

// The map shows every client: a column hidden in the List leaves out what only that client has,
// so the map asks once for the rows of every client, and the filter keeps Cursor's only skill.
test('with a column hidden in the List the map asks once for the rows of every client', async () => {
  const storage = globalThis.localStorage;
  globalThis.localStorage = { getItem: (key) => (key === 'kitden-hidden-clients' ? '["cursor"]' : null), setItem() {} };
  try {
    await filtering(async ({ asked, reply, pressKind }) => {
      assert.equal(funnel(), null);
      assert.deepEqual(lists(asked), [PLAIN_URL]);
      await reply(PLAIN_URL, ROWS);
      assert.deepEqual(await kindRowsShown(), ['UI & design 1', 'Docs 1', 'Automation 1']);
      await pressKind('ui-design');
      assert.deepEqual(cards(map()), ['item:s2']);
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      assert.deepEqual(lists(asked), [PLAIN_URL]);
    }, { rows: rowsOf(listEntry('p2', 'plugin', []), listEntry('s1', 'skill', ['docs', 'automation'])) });
  } finally {
    globalThis.localStorage = storage;
  }
});

test('a plain opening of the map asks only what it asked before', async () => {
  const asked = [];
  globalThis.fetch = async (url) => { asked.push(url); return { ok: true, status: 200, json: async () => (url.startsWith('/api/library-list') ? ROWS : {}) }; };
  try {
    now += 1;
    freshness.reloadStartedAt = now;
    Object.assign(state, { view: 'library', mode: 'map', show: 'mine', attention: false, q: '', project: '' });
    // As a rail link does (app.js openPlace): the List's rows, then the page.
    const rows = loadLibraryFor({});
    showMap();
    await rows;
    await flush();
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.ok(funnel());
    // Opening the menu reads nothing either.
    await kindRowsShown();
    assert.deepEqual(asked, [PLAIN_URL]);
  } finally {
    globalThis.fetch = () => new Promise(() => {});
  }
});

test('the menu lists each kind with its count, then Other under a line, with no icons', async () => {
  const rows = rowsOf(listEntry('p2', 'plugin', []), listEntry('s1', 'skill', ['docs', 'automation']), listEntry('s2', 'skill', ['ui-design']), listEntry('s9', 'skill', []));
  await filtering(async ({ pressKind }) => {
    // The search box shows the search text, as app.js sets it.
    pages['#q'].value = 're';
    const options = await openFunnel();
    assert.equal(funnel().getAttribute('aria-expanded'), 'true');
    assert.deepEqual(options.map(rowWords), ['UI & design 1', 'Docs 1', 'Automation 1', 'Other 1']);
    for (const option of options) assert.equal(walk(option).some((n) => n.tagName === 'svg'), false, rowWords(option));
    const list = menuList().children;
    assert.deepEqual(list.filter((n) => n.getAttribute('role') !== 'option').map((n) => [n.className, list.indexOf(n)]), [['where-line', list.indexOf(options.at(-1)) - 1]]);
    assert.deepEqual(options.map((n) => n.getAttribute('aria-selected')), ['false', 'false', 'false', 'false']);
    // Opening it changes no search text.
    assert.deepEqual([state.q, pages['#q'].value], ['re', 're']);
    pages['#q'].value = '';
    await escapeMenu();
    // The row of the kind on is marked.
    await pressKind('docs');
    assert.deepEqual((await openFunnel()).map((n) => n.getAttribute('aria-selected')), ['false', 'true', 'false', 'false']);
    await escapeMenu();
  }, { rows, q: 're' });
});

test('a row keeps only its kind with the groups open; the row on again brings the map back', async () => {
  await filtering(async ({ box, pressKind }) => {
    assert.ok(stacks(box));
    await pressKind('docs');
    assert.equal(state.task, 'docs');
    // The menu closes, focus is on the funnel, which looks pressed, and the chip says the kind.
    assert.equal(funnel().getAttribute('aria-expanded'), 'false');
    assert.equal(document.activeElement, funnel());
    assert.equal(kindShown(), 'Docs');
    assert.ok(hashFor(state).includes('task=docs'));
    // A screen reader hears the kind after "Filter": the chip's name describes the funnel.
    assert.deepEqual([funnel().getAttribute('aria-describedby'), chip().children[0].id], ['filter-kind', 'filter-kind']);
    const kept = keepTree(libraryTree(MEDIUM), taskItems(ROWS, 'docs', fixedTasks(ROWS, '')));
    assert.deepEqual(cards(box), kept.blocks.filter((b) => b.id.startsWith('item:')).map((b) => b.id).sort());
    assert.deepEqual(cards(box), ['item:s1']);
    for (const id of ['claude_code', 'codex', 'cursor']) assert.ok(node(box, `block:client:${id}`), id);
    assert.equal(stacks(box), false);
    await pressKind('docs');
    assert.equal(state.task, '');
    assert.equal(kindShown(), '');
    assert.equal(document.activeElement, funnel());
    // The groups are folded again, as they were.
    assert.ok(node(box, 'block:stack:group:skills:all'));
  }, { open: false });
  // The page a group showed comes back too.
  await filtering(async ({ box, pressKind }) => {
    const after = node(box, 'block:stack:group:marketplace:bench-market:after');
    after.listeners.click[0]({ target: after });
    settle();
    assert.ok(node(box, 'block:item:b5') && !node(box, 'block:item:b0'));
    await pressKind('testing');
    assert.deepEqual(cards(box), ['item:k0']);
    await pressKind('testing');
    assert.ok(node(box, 'block:item:b5') && !node(box, 'block:item:b0'));
  }, { sample: LARGE, rows: rowsOf(listEntry('k0', 'skill', ['testing']), listEntry('k1', 'skill', [])) });
});

test('the chip stands before the search text, and its × turns the filter off', async () => {
  await filtering(async ({ box, pressKind }) => {
    await pressKind('ui-design');
    assert.equal(searchBox.children.indexOf(chip()), searchBox.children.indexOf(pages['#q']) - 1);
    const x = walk(chip()).find((n) => n.tagName === 'BUTTON');
    assert.deepEqual([x.getAttribute('aria-label'), texts(x), x.children.map((n) => n.dataset.icon)], ['Remove filter', [], ['x']]);
    await removeFilter();
    assert.equal(state.task, '');
    assert.equal(chip(), null);
    assert.equal(kindShown(), '');
    assert.equal(funnel().getAttribute('aria-describedby'), null);
    assert.ok(!hashFor(state).includes('task='));
    assert.equal(document.activeElement, funnel());
    // Every card is back, in its folded group.
    assert.ok(node(box, 'block:stack:group:skills:all'));
  }, { open: false });
  await filtering(async ({ box, pressKind }) => {
    const all = cards(box);
    await pressKind('ui-design');
    await removeFilter();
    assert.deepEqual(cards(box), all);
  });
});

test('Escape in the open menu closes it and keeps the search text and the filter', async () => {
  await filtering(async ({ pressKind }) => {
    await pressKind('docs');
    await openFunnel();
    await escapeMenu();
    assert.equal(funnel().getAttribute('aria-expanded'), 'false');
    assert.equal(document.activeElement, funnel());
    assert.deepEqual([state.task, state.q, kindShown()], ['docs', 're', 'Docs']);
  }, { q: 're' });
});

test('Other keeps the skills with no kind', async () => {
  await filtering(async ({ box, pressKind }) => {
    await pressKind('other');
    assert.equal(state.task, 'other');
    assert.equal(kindShown(), 'Other');
    assert.ok(hashFor(state).includes('task=other'));
    assert.deepEqual(cards(box), ['item:s2']);
  }, { rows: rowsOf(listEntry('p2', 'plugin', []), listEntry('s1', 'skill', ['docs']), listEntry('s2', 'skill', [])) });
});

test('the funnel and the chip leave with the map: the List and other pages have none', async () => {
  const rows = listRows();
  await filtering(async ({ pressKind }) => {
    await pressKind('docs');
    // The List.
    state.mode = 'list';
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.deepEqual([funnel(), chip()], [null, null]);
    assert.deepEqual(searchBox.children, [pages['#q']]);
    // Back on the map they come back.
    Object.assign(state, { mode: 'map', task: 'docs' });
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.equal(kindShown(), 'Docs');
    // Another page draws in its place (app.js renderPlace).
    state.view = 'gateway';
    main.replaceChildren();
    changed(main);
    assert.deepEqual(searchBox.children, [pages['#q']]);
    // The Library map drawing again does not take them out.
    state.view = 'library';
    main.replaceChildren();
    renderLibrary(main, { again: true });
    changed(main);
    assert.equal(kindShown(), 'Docs');
  }, { rows });
});

// The page is drawn before the List is read: on the page's first reload, and on Back or Forward to
// another project. The reload that follows reads the List (app.js refresh); a task in the address
// asks nothing more than no task does. With a column hidden the map reads every client's rows
// once, after the List.
test('a reload or Back to another project with a task asks for the List once, as with no task', async () => {
  const asked = [];
  globalThis.fetch = async (url) => { asked.push(url); return { ok: true, status: 200, json: async () => ROWS }; };
  const storage = globalThis.localStorage;
  let n = 0;
  setRenderer(() => { main.replaceChildren(); renderLibrary(main, { again: true }); });
  try {
    for (const [first, hidden] of [[true, false], [false, false], [true, true]]) {
      for (const task of ['', 'docs']) {
        const project = `fresh-${(n += 1)}`;
        asked.length = 0;
        globalThis.localStorage = { getItem: (key) => (hidden && key === 'kitden-hidden-clients' ? '["cursor"]' : null), setItem() {} };
        Object.assign(data, { projects: [{ id: project, path: `/home/work/${project}` }], libraryMap: MEDIUM });
        data.scope.libraryMap = '';
        if (first) freshness.reloadStartedAt = 0;
        Object.assign(state, { view: 'library', mode: 'map', show: 'mine', attention: false, q: '', project, task });
        main.replaceChildren();
        renderLibrary(main);
        await flush();
        // The reload: the List and the map of the project shown, then the page.
        now += 1;
        freshness.reloadStartedAt = now;
        await loadLibrary();
        data.scope.libraryMap = project;
        main.replaceChildren();
        renderLibrary(main, { again: true });
        await flush();
        const where = JSON.stringify({ first, hidden, task });
        const plainUrl = `/api/library-list?project=${project}&kind=plugin&show=mine`;
        assert.deepEqual(lists(asked), hidden ? [`${plainUrl}&hidden=cursor`, plainUrl] : [plainUrl], where);
        assert.equal(kindShown(), task ? kindLabel(task) : '', where);
      }
    }
  } finally {
    setRenderer(() => {});
    globalThis.fetch = () => new Promise(() => {});
    globalThis.localStorage = storage;
    Object.assign(state, { project: '', task: '' });
    data.projects = [];
  }
});

test('a press on another row changes the filter; one kind is on at a time', async () => {
  await filtering(async ({ box, pressKind }) => {
    await pressKind('docs');
    await pressKind('ui-design');
    assert.equal(state.task, 'ui-design');
    assert.equal(kindShown(), 'UI & design');
    assert.deepEqual((await openFunnel()).map((n) => n.getAttribute('aria-selected')), ['true', 'false', 'false']);
    await escapeMenu();
    assert.deepEqual(cards(box), ['item:s2']);
  });
});

test('with a pair on the map keeps what both keep; with nothing left it says Nothing differs', async () => {
  await filtering(async ({ box, heard, press, answer, pressKind }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await pressKind('docs');
    assert.deepEqual(cards(box), ['item:s1']);
    // The pair stays as it was: its clients, its lines, the other client dimmed, its Details.
    assert.equal(state.compare, 'claude_code,codex');
    assert.equal(heard.at(-1), 'pair');
    assert.deepEqual(libraryPair().pair, ['client:claude_code', 'client:codex']);
    assert.ok(box.classList.contains('focus') && !looks(box, 'client:cursor').includes('lit'));
    assert.ok(linkKeys(box).includes('link:client:claude_code>item:s1'));
    assert.ok(!linkKeys(box).some((key) => key.startsWith('link:client:cursor>')));
    // ui-polish is the same in the two: nothing is left.
    await pressKind('ui-design');
    assert.deepEqual(cards(box), []);
    assert.ok(texts(box).includes('Nothing differs'));
  });
});

test('the pair and the filter go one at a time; the folds come back once both are off', async () => {
  await filtering(async ({ box, press, escape, answer, pressKind }) => {
    await press('client:claude_code');
    await press('client:codex');
    await answer(PAIR_LIST);
    await pressKind('docs');
    // The filter goes while the pair is on: the pair's cards, all open.
    await pressKind('docs');
    assert.deepEqual(cards(box), ['item:p1', 'item:p2', 'item:p3', 'item:s1']);
    assert.equal(stacks(box), false);
    // The pair goes while the filter is on: the filter's cards, all open.
    await pressKind('ui-design');
    await escape();
    assert.equal(state.compare, '');
    assert.deepEqual(cards(box), ['item:s2']);
    assert.equal(stacks(box), false);
    await removeFilter();
    assert.ok(node(box, 'block:stack:group:skills:all'));
    assert.equal(node(box, 'block:item:s1'), null);
  }, { open: false });
});

test('Escape and a press on empty map leave the filter on', async () => {
  await filtering(async ({ box, press, escape, pressKind }) => {
    const area = walk(box).find((n) => n.classList.contains('map-area'));
    await pressKind('docs');
    await press('item:s1');
    await escape();
    await escape();
    for (const fn of box.listeners.click) fn({ target: area });
    await flush();
    assert.equal(state.task, 'docs');
    assert.equal(kindShown(), 'Docs');
    assert.deepEqual(cards(box), ['item:s1']);
  });
});

test('a card the filter hides is let go and Details hear it; a card a change waits for stays', async () => {
  try {
    await filtering(async ({ box, heard, press, pressKind }) => {
      addToTray(addBody(DRAG_SAMPLE.groups[2].items.at(-1), 'cursor'));
      await flush();
      await press('item:s2');
      assert.equal(heard.at(-1), 'item:s2');
      await pressKind('docs');
      assert.equal(heard.at(-1), null);
      assert.deepEqual(cards(box), ['item:s1', 'item:s3']);
      // The next press on it opens nothing: it is gone.
      assert.equal(node(box, 'block:item:s2'), null);
    }, { sample: DRAG_SAMPLE });
  } finally {
    await cancelTray();
  }
});

test('a search counts its matches among the cards the filter keeps', async () => {
  await filtering(async ({ pressKind }) => {
    assert.equal(pages['#find-chip'].textContent, '4 matches');
    await pressKind('docs');
    assert.equal(pages['#find-chip'].textContent, '1 match');
    await pressKind('ui-design');
    assert.equal(pages['#find-chip'].textContent, 'No matches');
    // The search box keeps its input with the chip and the funnel.
    assert.ok(searchBox.children.includes(pages['#q']));
    assert.equal(state.q, 're');
  }, { q: 're' });
});

// Review Focus 1: the rows the Library read for a search or Needs attention hold fewer skills; the
// map asks once for the plain ones, and a task keeps all its skills.
test('with a search or Needs attention on, the map asks once for the plain rows and a task keeps all its skills', async () => {
  const fewer = rowsOf(listEntry('s1', 'skill', ['docs', 'automation']));
  for (const choice of [{ q: 're' }, { attention: true }]) {
    await filtering(async ({ asked, reply, pressKind }) => {
      assert.deepEqual(lists(asked), [PLAIN_URL], JSON.stringify(choice));
      await reply(PLAIN_URL, ROWS);
      assert.deepEqual(await kindRowsShown(), ['UI & design 1', 'Docs 1', 'Automation 1']);
      await pressKind('ui-design');
      assert.deepEqual(cards(map()), ['item:s2'], JSON.stringify(choice));
      // Drawn again, the map asks nothing more.
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      assert.deepEqual(lists(asked), [PLAIN_URL]);
    }, { rows: fewer, choice, q: choice.q || '' });
  }
});

// Review Focus 2 and 3.
test('new rows with no skill for the kind on take its row and the chip away and turn the filter off', async () => {
  await filtering(async ({ box, pressKind }) => {
    await pressKind('docs');
    await readRows(rowsOf(listEntry('s1', 'skill', ['automation']), listEntry('s2', 'skill', ['ui-design'])));
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.equal(state.task, '');
    assert.deepEqual([chip(), kindShown()], [null, '']);
    assert.deepEqual(await kindRowsShown(), ['UI & design 1', 'Automation 1']);
    assert.deepEqual(cards(box), ['item:p1', 'item:p2', 'item:p3', 'item:p4', 'item:s1', 'item:s2', 'item:h1'].sort());
  });
  // Focus on the chip's × stays in the search box: on the new × while the kind keeps a skill, on
  // the funnel once the chip goes.
  await filtering(async ({ pressKind }) => {
    await pressKind('docs');
    const x = () => walk(chip()).find((n) => n.tagName === 'BUTTON');
    for (const [rows, kind] of [[rowsOf(listEntry('s1', 'skill', ['docs']), listEntry('s3', 'skill', ['docs'])), 'Docs'], [rowsOf(listEntry('s2', 'skill', ['ui-design'])), '']]) {
      if (chip()) x().focus();
      await readRows(rows);
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      assert.equal(kindShown(), kind);
      assert.equal(document.activeElement, kind ? x() : funnel(), kind || 'no kind');
    }
  });
  // An address with a task that keeps no skill here, or one Kitden does not know: no filter.
  await filtering(async () => {
    for (const address of ['#library?task=testing', '#library?task=nope']) {
      state.task = parseHash(address).task;
      main.replaceChildren();
      renderLibrary(main);
      await flush();
      assert.equal(state.task, '', address);
      assert.equal(kindShown(), '', address);
      assert.ok(!hashFor(state).includes('task='), address);
    }
  });
});

test('an address with a task draws the map filtered once the rows are read', async () => {
  await filtering(async () => {
    state.task = parseHash('#library?task=ui-design').task;
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.equal(kindShown(), 'UI & design');
    assert.deepEqual(cards(map()), ['item:s2']);
    assert.equal(stacks(map()), false);
  });
});

test('Back from List Differences restores the filter from the installed skills', async () => {
  await filtering(async ({ pressKind, asked }) => {
    await pressKind('ui-design');
    await readRows(PAIR_LIST, { mode: 'list', show: 'diff', task: '' });
    Object.assign(state, parseHash('#library?task=ui-design'));
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.equal(kindShown(), 'UI & design');
    assert.deepEqual(cards(map()), ['item:s2']);
    assert.deepEqual(lists(asked), []);
  });
});

test('clearing the filter closes Details when the card folds back into a stack', async () => {
  await filtering(async ({ box, pressKind, press, heard }) => {
    await pressKind('ui-design');
    await press('item:s2');
    assert.equal(heard.at(-1), 'item:s2');
    await pressKind('ui-design');
    assert.equal(node(box, 'block:item:s2'), null);
    assert.equal(heard.at(-1), null);
  }, { open: false });
});

test('a filtered pair keeps a removal waiting for the third client', async () => {
  try {
    await filtering(async ({ box, press, answer, pressKind }) => {
      addToTray(linkRemoval(X_SAMPLE.groups[0].items[1], 'codex').body);
      await flush();
      await press('client:claude_code');
      await press('client:cursor');
      await answer({ groups: [] });
      await pressKind('docs');
      assert.deepEqual(cards(box), ['item:p5']);
      assert.ok(!linkKeys(box).includes('link:client:codex>item:p5'));
    }, { sample: X_SAMPLE });
  } finally {
    await cancelTray();
    await flush();
  }
});

// A filter that comes turns every page back, and a card it keeps on another page stays selected:
// its page is brought, alone and with a pair.
test('a card the filter keeps keeps its Details, on the page that shows it', async () => {
  const twenty = Array.from({ length: 20 }, (_, i) => `k${i}`);
  const rows = rowsOf(...twenty.map((id) => listEntry(id, 'skill', ['testing'])));
  const differ = { groups: [{ items: twenty.map((id) => ({ id, cells: { claude_code: cell('none'), codex: cell('on') } })) }] };
  for (const paired of [false, true]) {
    await filtering(async ({ box, heard, press, answer, pressKind }) => {
      if (paired) {
        await press('client:claude_code');
        await press('client:codex');
        await answer(differ);
      }
      const after = walk(box).find((n) => /^block:stack:group:skills.*:after$/.test(n.dataset.focus || ''));
      after.listeners.click[0]({ target: after });
      settle();
      const card = cards(box).find((id) => twenty.includes(id.slice(5)) && !['item:k0', 'item:k1'].includes(id));
      assert.ok(card, `paired ${paired}`);
      await press(card);
      assert.equal(heard.at(-1), card);
      await pressKind('testing');
      assert.equal(heard.at(-1), card, `paired ${paired}`);
      assert.ok(node(box, `block:${card}`), `paired ${paired}`);
      assert.equal(Boolean(libraryPair()), paired);
    }, { sample: LARGE, rows });
  }
});

// Back across a project switch with a search on: the new project's plain rows are read apart, and
// until they are in, the old project's say nothing here; a failed read leaves the map whole.
test("another project's rows neither clear a task nor filter this project's map", async () => {
  for (const ok of [true, false]) {
    const project = ok ? 'atlas' : 'zephyr';
    try {
      await filtering(async ({ reply }) => {
        const all = cards(map());
        assert.ok(funnel());
        Object.assign(data, { projects: [{ id: project, path: `/home/work/${project}` }], libraryMap: MEDIUM });
        data.scope.libraryMap = project;
        Object.assign(state, { project, task: 'testing', q: 're' });
        main.replaceChildren();
        renderLibrary(main, { again: true });
        await flush();
        assert.deepEqual([state.task, funnel(), chip()], ['testing', null, null]);
        state.q = '';
        main.replaceChildren();
        renderLibrary(main, { again: true });
        await flush();
        assert.deepEqual(cards(map()), all);
        await reply(`/api/library-list?project=${project}&kind=plugin&show=mine`, rowsOf(listEntry('s1', 'skill', ['testing'])), ok);
        assert.equal(state.task, 'testing');
        assert.equal(funnel() ? kindShown() : '', ok ? 'Testing' : '');
        assert.deepEqual(cards(map()), ok ? ['item:s1'] : all);
      });
    } finally {
      Object.assign(state, { project: '', task: '' });
      data.projects = [];
    }
  }
});

// The open item in the address: `sel=<kind>:<name>`, one name for each card.
const { itemAt, letGoLibraryMap, nameOf } = await import('../../src/kitden/web/static/js/library-map.js');
const { arrival, followHash, loadLibraryMap, parseSel, render, selFor, setState } = await import('../../src/kitden/web/static/js/store.js');
const selIn = (address) => new URLSearchParams(address.split('?')[1] || '').get('sel');

// `fn(entries)` with an address bar that keeps what the page pushes and replaces.
async function withAddress(fn) {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  try {
    await fn(entries);
  } finally {
    delete globalThis.history;
  }
}

test('each card has one name in the address, and the name finds it', () => {
  const model = libraryTree(MEDIUM);
  for (const [id, sel] of [['client:codex', 'client:codex'], ['item:p2', 'plugin:superpowers@demo-market'],
    ['item:s1', 'skill:release-notes'], ['item:h1', 'hook:PreToolUse: Bash'], ['group:marketplace:demo-market', 'marketplace:demo-market'],
    ['part:p2:commands:ship', 'part:superpowers@demo-market/commands/ship']]) {
    assert.equal(selFor(nameOf(model, id)), sel);
    assert.equal(itemAt(model, parseSel(sel)), id);
  }
  // A line, the pair, nothing and a caption with no Details have no name.
  for (const id of ['client:claude_code>item:p2', 'pair', null, 'group:skills']) assert.equal(nameOf(model, id), null, id);
  assert.equal(itemAt(model, null), null);
});

test('a skill built into Codex keeps its name when your own skill of that name comes', () => {
  const builtIn = { key: 'built_in_codex', name: 'Built into Codex', icon: 'package-open', kind: 'built_in', items: [own('s9', 'release-notes', 'skill', { by: { codex: 'on' } })] };
  const mine = { ...MEDIUM.groups[2], items: [MEDIUM.groups[2].items[0]] };
  const before = libraryTree({ clients: MEDIUM.clients, groups: [builtIn] });
  // The order of the groups says nothing.
  const after = [[builtIn, mine], [mine, builtIn]].map((groups) => libraryTree({ clients: MEDIUM.clients, groups }));
  for (const model of [before, ...after]) {
    assert.equal(selFor(nameOf(model, 'item:s9')), 'built_in:release-notes');
    assert.equal(itemAt(model, parseSel('built_in:release-notes')), 'item:s9');
  }
  assert.equal(itemAt(before, parseSel('skill:release-notes')), 'item:s9');
  for (const model of after) assert.equal(itemAt(model, parseSel('skill:release-notes')), 'item:s1');
});

test("a plugin's skill with no lookup is found by its part's name only, never by its folder's", () => {
  const model = libraryTree(MEDIUM);
  assert.equal(itemAt(model, parseSel('skill:plan')), null);
  assert.equal(itemAt(model, parseSel('skill:gone')), null);
  assert.equal(itemAt(model, parseSel('part:superpowers@demo-market/skills/plan')), 'part:p2:skills:plan');
});

// MEDIUM with other fields on some items, by id.
const withFields = (fields) => ({ ...MEDIUM, groups: MEDIUM.groups.map((g) => ({ ...g, items: g.items.map((i) => ({ ...i, ...fields[i.id] })) })) });
// Two plugins with a folder `plan`: only the second one's is the skill `plan`.
const TWO_PLANS = withFields({ p1: { inside: { ...none, skills: ['plan'] }, count: 1 }, p2: { lookups: { plan: 'plan' } } });

test("a part with no card opens its plugin", () => {
  const documents = plugin('p9', 'documents', { by: { codex: 'on' }, lookups: { docx: 'docx' } });
  const sample = { ...MEDIUM, groups: [{ ...MEDIUM.groups[0], items: [...MEDIUM.groups[0].items, documents] }] };
  assert.equal(itemAt(libraryTree(sample), parseSel('skill:docx')), 'item:p9');
});

test("a skill of its own wins over a plugin's skill of the same name", () => {
  const model = libraryTree(withFields({ p2: { lookups: { plan: 'release-notes' } } }));
  assert.equal(itemAt(model, parseSel('skill:release-notes')), 'item:s1');
  // Only a skill's name goes into plugins.
  assert.equal(itemAt(libraryTree(TWO_PLANS), parseSel('hook:plan')), null);
});

test("a press writes the card's name in place of the entry", async () => {
  await withAddress(async (entries) => {
    await comparing(async ({ box, press, escape }) => {
      const written = () => { assert.equal(entries.at(-1)[0], 'replace'); return selIn(entries.at(-1)[1]); };
      await press('item:s1');
      assert.equal(written(), 'skill:release-notes');
      await press('item:p2');
      assert.equal(written(), 'plugin:superpowers@demo-market');
      await escape();
      assert.equal(written(), null);
      // A line has no name: the card's goes.
      await press('item:s1');
      assert.equal(written(), 'skill:release-notes');
      node(box, 'link:client:claude_code>item:p2').listeners.click[0]();
      await flush();
      assert.equal(written(), null);
      assert.deepEqual(entries.filter(([how]) => how === 'push'), []);
    });
  });
});

test('Details that close as a card is pressed do not take its name', async () => {
  await withAddress(async (entries) => {
    await comparing(async ({ press }) => {
      // In a narrow window a client closes the Details open, and that clears the selection
      // (panel.js closePanel).
      onLibrarySelect(() => setState({ selected: null }));
      await press('client:codex');
      assert.equal(selIn(entries.at(-1)[1]), 'client:codex');
    });
  });
});

test('another project drawn in place names the item it carried along', async () => {
  await withAddress(async (entries) => {
    try {
      await comparing(async ({ press }) => {
        await press('item:s1');
        data.projects = [{ id: 'a', path: '/home/work/atlas' }];
        data.scope.libraryMap = 'a';
        // The project picker (store.js switchProject).
        setState({ project: 'a', selected: null });
        assert.equal(selIn(entries.at(-1)[1]), null);
        main.replaceChildren();
        renderLibrary(main, { again: true });
        await flush();
        assert.equal(entries.at(-1)[0], 'replace');
        assert.equal(selIn(entries.at(-1)[1]), 'skill:release-notes');
      });
    } finally {
      data.projects = [];
      data.scope.libraryMap = '';
      state.project = '';
    }
  });
});

test('a pair or a task takes the name out', async () => {
  await withAddress(async (entries) => {
    const last = () => entries.at(-1)[1];
    await filtering(async ({ heard, press, pressKind }) => {
      await press('item:s1');
      assert.equal(selIn(last()), 'skill:release-notes');
      await pressKind('docs');
      assert.ok(last().includes('task=docs'));
      assert.equal(selIn(last()), null);
      // Details stay: nothing told them to go.
      assert.equal(heard.at(-1), 'item:s1');
      await removeFilter();
      assert.ok(!last().includes('task='));
      assert.equal(selIn(last()), 'skill:release-notes');
      assert.equal(heard.at(-1), 'item:s1');
    });
    await comparing(async ({ press, answer }) => {
      await press('client:claude_code');
      assert.equal(selIn(last()), 'client:claude_code');
      await press('client:codex');
      assert.ok(last().includes('compare=claude_code,codex'));
      assert.equal(selIn(last()), null);
      await answer(PAIR_LIST);
      await press('item:s1');
      assert.ok(last().includes('compare=claude_code,codex'));
      assert.equal(selIn(last()), null);
    });
    assert.deepEqual(entries.filter(([how]) => how === 'push'), []);
  });
});

test('Map | List drops a name that waits', async () => {
  const query = main.querySelector;
  const { errors, errorScope } = data;
  await readRows(listRows());
  // What shows while the map is read: the old map, the skeleton, or the banner of a failed read.
  for (const shows of ['map', 'skeleton', 'banner']) {
    await withAddress(async (entries) => {
      setRenderer(() => { main.replaceChildren(); renderLibrary(main, { again: true }); });
      try {
        await comparing(async ({ heard, reply }) => {
          if (shows !== 'map') {
            data.libraryMap = null;
            if (shows === 'banner') Object.assign(data, { errors: { libraryMap: new Error('offline') }, errorScope: { libraryMap: '' } });
            main.replaceChildren();
            renderLibrary(main);
            assert.equal(map(), null);
          }
          // The map that shows goes out with a motion, which ends when the test says.
          let land = () => {};
          main.querySelector = (selector) => (selector === ':scope > div.map' ? map() : null);
          if (map()) map().animate = () => ({ finished: new Promise((done) => { land = done; }), cancel() {} });
          followHash('#library?view=map&sel=skill:release-notes');
          const read = loadLibraryMap().then(render);
          assert.equal(arrival.pending, true, shows);
          assert.equal(selFor(state.selected), 'skill:release-notes', shows);
          entries.length = 0;
          node(main, 'view:list').listeners.click[0]();
          await flush();
          assert.equal(entries[0][0], 'replace', shows);
          assert.equal(selIn(entries[0][1]), null, shows);
          assert.deepEqual([state.selected, arrival.pending], [null, false], shows);
          // With a map on screen the read ends while the pill still moves.
          if (shows === 'map') assert.equal(state.mode, 'map');
          await reply('/api/library-map', MEDIUM);
          await read;
          if (shows === 'map') assert.equal(state.mode, 'map');
          land();
          await flush();
          assert.equal(state.mode, 'list', shows);
          assert.deepEqual(heard.filter(Boolean), [], shows);
          const pushed = entries.filter(([how]) => how === 'push');
          assert.equal(pushed.length, 1, shows);
          assert.ok(pushed[0][1].includes('view=list'), shows);
          assert.ok(entries.every(([, address]) => selIn(address) === null), shows);
        });
      } finally {
        main.querySelector = query;
        setRenderer(() => {});
        Object.assign(data, { errors, errorScope });
        Object.assign(state, { mode: 'map', selected: null });
        arrival.pending = false;
      }
    });
  }
  // A name that waits on the List, or on the Gateway, is not the map's to drop.
  for (const place of [{ view: 'library', mode: 'list' }, { view: 'gateway', mode: '' }]) {
    try {
      Object.assign(state, place, { selected: { kind: 'skill', name: 'release-notes' } });
      arrival.pending = true;
      letGoLibraryMap({ pair: true });
      assert.deepEqual([selFor(state.selected), arrival.pending], ['skill:release-notes', true], place.view);
    } finally {
      Object.assign(state, { view: 'library', mode: 'map', selected: null });
      arrival.pending = false;
    }
  }
});

// Another address is followed (Back, Forward, an edited one): app.js gives followHash
// letGoForAddress.
const { letGoForAddress } = await import('../../src/kitden/web/static/js/library-map.js');
const follow = (address) => followHash(address, { before: letGoForAddress });
const LET_GO = [null, { keep: true }];

// `fn({ told, entries, ...tools })` on the map with the List's rows read: `told` is what Details
// hear, with how. The page redraws in place, as app.js does.
async function following(fn) {
  await withAddress(async (entries) => {
    try {
      await filtering(async (tools) => {
        const told = [];
        onLibrarySelect((id, how) => told.push([id, how]));
        state.kind = 'plugin';
        await fn({ ...tools, told, entries });
      }, { rows: listRows() });
    } finally {
      data.projects = [];
      Object.assign(state, { project: '', mode: 'map', kind: 'plugin', show: 'mine' });
      arrival.pending = false;
    }
  });
}

test('another address lets the open item go before it is drawn, and stays as it is', async () => {
  for (const address of ['#library?view=map&sel=client:codex', '#library?view=map&project=a&sel=skill:release-notes', '#library?view=map&project=a', '#library?view=map', '#library?kind=plugin&view=list']) {
    await following(async ({ box, press, told, entries }) => {
      data.projects = [{ id: 'a', path: '/home/work/atlas' }];
      await press('item:s1');
      told.length = 0;
      entries.length = 0;
      let selectedThen;
      onLibrarySelect((id, how) => { told.push([id, how]); selectedThen = selFor(state.selected); });
      follow(address);
      await flush();
      assert.deepEqual(told, [LET_GO], address);
      assert.equal(selectedThen, 'skill:release-notes', address); // before the state changed
      const next = parseHash(address);
      assert.deepEqual([state.project, state.mode, state.selected], [next.project, next.mode, next.selected], address);
      assert.ok(entries.every(([how, hash]) => how === 'replace' && hash === hashFor(next)), `${address}: ${entries}`);
      if (map()) assert.ok(!looks(box, 'item:s1').includes('selected'), address);
    });
  }
  // "+ Add" is open, and nothing is selected.
  await following(async ({ told }) => {
    follow('#library?view=map&attention=1');
    assert.deepEqual(told, [LET_GO]);
  });
});

test('the same item with other search words, or with the Map written out, stays open', async () => {
  for (const address of ['#library?q=plan&sel=skill:release-notes', '#library?view=map&sel=skill:release-notes']) {
    await following(async ({ box, press, told }) => {
      state.mode = '';
      await press('item:s1');
      told.length = 0;
      follow(address);
      await flush();
      assert.deepEqual(told, [], address);
      assert.ok(looks(box, 'item:s1').includes('selected'), address);
    });
  }
});

test('from the List to the map lets go; from List to List does not', async () => {
  await following(async ({ told }) => {
    Object.assign(state, { mode: 'list', selected: { kind: 'skill', name: 'release-notes' } });
    follow('#library?kind=plugin&view=list&sel=skill:ui-polish');
    assert.deepEqual(told.filter(([, how]) => how && how.keep), []);
    follow('#library?view=map&sel=skill:ui-polish');
    assert.deepEqual(told.filter(([, how]) => how && how.keep), [LET_GO]);
  });
  // Another page's address is not the map's to answer.
  await following(async ({ press, told }) => {
    await press('item:s1');
    told.length = 0;
    letGoForAddress(parseHash('#context'));
    assert.deepEqual(told, []);
  });
});

test('a card open under a filter or a pair does not follow to another entry', async () => {
  for (const under of ['task=docs', 'compare=claude_code,codex']) {
    await following(async ({ box, press, answer, told, entries }) => {
      follow('#library');
      follow(`#library?${under}`);
      await flush();
      if (under.startsWith('compare')) await answer(PAIR_LIST);
      await press('item:s1');
      assert.deepEqual(told.at(-1).slice(0, 1), ['item:s1'], under);
      told.length = 0;
      follow('#library');
      await flush();
      assert.deepEqual(told, [LET_GO], under);
      assert.equal(state.selected, null, under);
      assert.ok(!looks(box, 'item:s1').includes('selected'), under);
      assert.ok(entries.every(([how, hash]) => how === 'replace' && selIn(hash) === null), under);
      assert.ok(!hashFor(state).includes('compare='), under);
    });
  }
  // The filter's own × keeps the card, and it gets its name.
  await following(async ({ box, press, entries }) => {
    follow('#library');
    follow('#library?task=docs');
    await flush();
    await press('item:s1');
    await removeFilter();
    assert.ok(looks(box, 'item:s1').includes('selected'));
    assert.equal(selIn(entries.at(-1)[1]), 'skill:release-notes');
  });
});

test('a drawer that closes lets go of its own item only', async () => {
  const drawer = pages['#drawer'];
  await following(async ({ box, press }) => {
    // A narrow window: a card opens the drawer, a client closes it.
    onLibrarySelect((id) => drawer.classList.toggle('open', id === 'item:s1'));
    try {
      await press('item:s1');
      follow('#library?view=map&sel=client:codex');
      await press('client:codex');
      // The browser tells of the drawer's class once the press has run.
      changed(drawer);
      await flush();
      assert.ok(looks(box, 'client:codex').includes('selected'));
      assert.equal(selFor(state.selected), 'client:codex');
      // The drawer of the open card closes: the card goes.
      await press('item:s1');
      drawer.classList.remove('open');
      changed(drawer);
      await flush();
      assert.ok(!looks(box, 'item:s1').includes('selected'));
    } finally {
      drawer.classList.remove('open');
    }
  });
});

test("a row's review that closes over a selected client leaves the client its name", async () => {
  const drawer = pages['#drawer'];
  await following(async ({ box, press, entries }) => {
    // A narrow window: a client opens no drawer. A tray row's review opens it, and its Close clears
    // the selection in the address (panel.js closePanel).
    await press('client:codex');
    drawer.classList.add('open');
    changed(drawer);
    drawer.classList.remove('open');
    setState({ selected: null });
    assert.equal(selIn(entries.at(-1)[1]), null);
    changed(drawer);
    await flush();
    assert.ok(looks(box, 'client:codex').includes('selected'));
    assert.equal(entries.at(-1)[0], 'replace');
    assert.equal(selIn(entries.at(-1)[1]), 'client:codex');
  });
});

// The map opens the item its address names, once its read is in.
const { go } = await import('../../src/kitden/web/static/js/store.js');
const pushes = (entries) => entries.filter(([how]) => how === 'push');
const isSelected = (id) => looks(map(), id).includes('selected');

// `fn({ told, entries, answer })` with `address` followed from the Overview, every group folded and
// the map's read held: `answer(sample, ok)` ends the read that waits. The page draws as app.js does.
async function arriving(address, fn, { sample = MEDIUM } = {}) {
  const was = { ...data, errors: { ...data.errors }, errorScope: { ...data.errorScope } };
  const reads = { '/api/clients': sample.clients, '/api/projects': [], '/api/changes': [] };
  const waiting = [];
  const told = [];
  let shown = 'overview';
  await withAddress(async (entries) => {
    showMap(sample, { open: false });
    settle();
    main.replaceChildren();
    data.libraryMap = null;
    Object.assign(state, { view: 'overview', mode: '', selected: null });
    now += 1;
    freshness.reloadStartedAt = now;
    globalThis.fetch = (url) => {
      if (url.startsWith('/api/library-map')) return new Promise((done) => waiting.push(done));
      if (url.startsWith('/api/library-list')) return new Promise(() => {});
      return Promise.resolve({ ok: true, status: 200, json: async () => reads[url] ?? {} });
    };
    onLibrarySelect((id, how) => told.push([id, how]));
    setRenderer(() => {
      main.replaceChildren();
      if (state.view === 'library') renderLibrary(main, { again: shown === state.view });
      shown = state.view;
    });
    const answer = async (body = sample, ok = true) => { waiting.shift()({ ok, status: ok ? 200 : 500, json: async () => body }); await flush(); };
    try {
      follow(address);
      await flush();
      await fn({ told, entries, answer, waiting });
    } finally {
      setRenderer(() => {});
      onLibrarySelect(null);
      globalThis.fetch = () => new Promise(() => {});
      Object.assign(data, was);
      Object.assign(state, { view: 'library', mode: 'map', selected: null, q: '', project: '' });
      arrival.pending = false;
    }
  });
}

test('an address opens its item once', async () => {
  await arriving('#library?view=map&sel=skill:release-notes', async ({ told, entries, answer }) => {
    assert.equal(map(), null);
    assert.deepEqual([told, arrival.pending], [[], true]);
    await answer();
    assert.deepEqual(told, [['item:s1', { arrived: true }]]);
    assert.ok(isSelected('item:s1'));
    // Its card had the focus as Details heard of it; another group stays a stack.
    assert.equal(document.activeElement.dataset.focus, 'block:item:s1');
    assert.ok(node(map(), 'block:stack:group:marketplace:demo-market:all'));
    render();
    await flush();
    assert.equal(told.length, 1);
    assert.equal(selFor(state.selected), 'skill:release-notes');
    assert.deepEqual(pushes(entries), []);
  });
});

test('an item past the first five turns its page', async () => {
  await arriving('#library?view=map&sel=skill:bench-skill-050', async ({ told, answer }) => {
    await answer();
    assert.deepEqual(told, [['item:k50', { arrived: true }]]);
    assert.ok(isSelected('item:k50'));
  }, { sample: LARGE });
  // Its page wins over the page of a match.
  await arriving('#library?view=map&q=bench-skill-00&sel=skill:bench-skill-050', async ({ told, answer }) => {
    await answer();
    assert.deepEqual(told, [['item:k50', { arrived: true }]]);
    assert.ok(isSelected('item:k50'));
  }, { sample: LARGE });
});

test('a part unfolds its plugin', async () => {
  await arriving('#library?view=map&sel=part:superpowers@demo-market/commands/ship', async ({ told, answer }) => {
    await answer();
    assert.deepEqual(told, [['part:p2:commands:ship', { arrived: true }]]);
    assert.ok(isSelected('part:p2:commands:ship'));
    assert.ok(node(map(), 'block:part:p2:skills:plan'));
  });
});

test("a skill's name opens the plugin's part", async () => {
  await arriving('#library?view=map&sel=skill:plan', async ({ told, entries, answer }) => {
    entries.length = 0;
    await answer();
    assert.deepEqual(told, [['part:p2:skills:plan', { arrived: true }]]);
    assert.ok(isSelected('part:p2:skills:plan'));
    // Its plugin is unfolded, and the part's own name takes the place of the skill's, once.
    assert.ok(node(map(), 'block:part:p2:commands:ship'));
    assert.deepEqual(entries.map(([how, hash]) => [how, selIn(hash)]), [['replace', 'part:superpowers@demo-market/skills/plan']]);
  }, { sample: TWO_PLANS });
});

test("an account plugin's name opens Claude Code", async () => {
  const account = [{ name: 'old', lookup: 'old@synced', line: 'On · Stored in your Claude account.' }];
  const sample = { ...MEDIUM, clients: MEDIUM.clients.map((c) => (c.id === 'claude_code' ? { ...c, account } : c)) };
  await arriving('#library?view=map&sel=plugin:old@synced', async ({ told, entries, answer }) => {
    await answer();
    assert.deepEqual(told, [['client:claude_code', { arrived: true, account: true }]]);
    assert.ok(isSelected('client:claude_code'));
    assert.equal(selIn(entries.at(-1)[1]), 'client:claude_code');
    assert.deepEqual(pushes(entries), []);
  }, { sample });
  // A plugin nobody has, and the shown name with another lookup.
  for (const name of ['plugin:gone@synced', 'plugin:old', 'skill:old@synced']) {
    await arriving(`#library?view=map&sel=${name}`, async ({ told, entries, answer }) => {
      await answer();
      assert.deepEqual([told, state.selected], [[], null], name);
      assert.equal(selIn(entries.at(-1)[1]), null, name);
    }, { sample });
  }
});

test('a name the map does not have leaves the address', async () => {
  // `plan` is the folder of a part with no lookup: a folder's name is never used.
  for (const name of ['skill:gone', 'skill:plan']) {
    await arriving(`#library?view=map&sel=${name}`, async ({ told, entries, answer }) => {
      await answer();
      assert.deepEqual(told, [], name);
      assert.deepEqual([state.selected, arrival.pending], [null, false], name);
      assert.equal(entries.at(-1)[0], 'replace', name);
      assert.ok(entries.every(([how, hash]) => how === 'replace' && [name, null].includes(selIn(hash))), name);
      assert.equal(selIn(entries.at(-1)[1]), null, name);
    });
  }
});

// A read of everything began, and the map is read again; it is drawn when the read ends.
function readAgain() {
  now += 1;
  freshness.reloadStartedAt = now;
  return loadLibraryMap().then(render);
}

test('an ordinary redraw keeps the open card', async () => {
  await following(async ({ press, told, entries, reply }) => {
    await press('item:s1');
    assert.equal(told.length, 1);
    const kept = (why) => {
      assert.ok(isSelected('item:s1'), why);
      assert.equal(told.length, 1, why);
      assert.equal(selIn(entries.at(-1)[1]), 'skill:release-notes', why);
    };
    readAgain();
    await reply('/api/library-map', { ...MEDIUM, clients: [...MEDIUM.clients] });
    kept('a rescan');
    render();
    await flush();
    kept('a bare draw');
    go('library', { q: 'plan' });
    await flush();
    kept('search words');
    go('library', { q: '' });
    // The project picker (store.js switchProject).
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    setState({ project: 'a', selected: null });
    readAgain();
    await reply('/api/library-map', MEDIUM);
    assert.deepEqual(told.slice(1), [['item:s1', { follow: true }]]);
    assert.equal(selIn(entries.at(-1)[1]), 'skill:release-notes');
  });
});

test('the item open already, with other search words, is not opened again', async () => {
  await following(async ({ press, told, reply }) => {
    await press('item:s1');
    told.length = 0;
    readAgain();
    follow('#library?view=map&q=plan&sel=skill:release-notes');
    await flush();
    assert.ok(isSelected('item:s1'));
    await reply('/api/library-map', MEDIUM);
    assert.deepEqual(told, []);
    assert.ok(isSelected('item:s1'));
    assert.equal(selFor(state.selected), 'skill:release-notes');
    // Another project is picked while the same address waits: Details follow it.
    readAgain();
    follow('#library?view=map&sel=skill:release-notes');
    assert.equal(arrival.pending, true);
    data.projects = [{ id: 'a', path: '/home/work/atlas' }];
    setState({ project: 'a', selected: null });
    readAgain();
    await reply('/api/library-map?project=a', MEDIUM);
    assert.deepEqual(told, [['item:s1', { follow: true }]]);
  });
});

test('what the person does while an item waits stays', async () => {
  const link = 'client:claude_code>item:p2';
  const acts = [
    ['a card', ({ press }) => press('item:p2'), 'item:p2', 'plugin:superpowers@demo-market'],
    ['a client', ({ press }) => press('client:codex'), 'client:codex', 'client:codex'],
    ['a line', async ({ box }) => { node(box, `link:${link}`).listeners.click[0](); await flush(); }, link, null],
    ['a kind', ({ pressKind }) => pressKind('docs'), null, null],
    ['Escape', ({ escape }) => escape(), null, null],
  ];
  for (const [why, act, opened, name] of acts) {
    await following(async (tools) => {
      const { told, entries, reply } = tools;
      readAgain();
      follow('#library?view=map&sel=skill:release-notes');
      await flush();
      // It waits: nothing is selected for it, and its name stays.
      assert.ok(!isSelected('item:s1'), why);
      assert.deepEqual([told.filter(([id]) => id), selFor(state.selected), arrival.pending], [[], 'skill:release-notes', true], why);
      told.length = 0;
      await act(tools);
      assert.equal(selIn(entries.at(-1)[1]), name, why);
      await reply('/api/library-map', MEDIUM);
      assert.deepEqual(told.filter(([id]) => id).map(([id]) => id), opened ? [opened] : [], why);
      assert.equal(selIn(entries.at(-1)[1]), name, why);
      assert.deepEqual(pushes(entries), [], why);
    });
  }
  // A fold is not a choice of an item: the address's one still opens.
  await following(async ({ press, told, reply }) => {
    readAgain();
    follow('#library?view=map&sel=skill:release-notes');
    await press('collapse:group:skills');
    told.length = 0;
    await reply('/api/library-map', MEDIUM);
    assert.deepEqual(told, [['item:s1', { arrived: true }]]);
  });
});

test('a failed first read keeps the name', async () => {
  await arriving('#library?view=map&sel=skill:release-notes', async ({ told, entries, answer }) => {
    await answer({ error: 'offline' }, false);
    assert.deepEqual([told, selFor(state.selected), arrival.pending], [[], 'skill:release-notes', true]);
    walk(main).find((n) => n.tagName === 'BUTTON' && texts(n).concat(n.textContent).includes('Retry')).listeners.click[0]({});
    await flush();
    await answer();
    await flush();
    assert.deepEqual(told, [['item:s1', { arrived: true }]]);
    assert.ok(isSelected('item:s1'));
    assert.deepEqual(pushes(entries), []);
  });
});

test('when Details close the map scrolls home and gives up the room beside them', async () => {
  const drawer = pages['#drawer'];
  await following(async ({ box }) => {
    const homes = [];
    box.scrollTo = (options) => homes.push(options.left);
    // A small window scrolls the map by itself: that place stays.
    box.scrollLeft = 200;
    changed(drawer);
    assert.deepEqual(homes, []);
    box.classList.add('beside');
    changed(drawer);
    assert.deepEqual(homes, [0]);
    box.scrollLeft = 0;
    for (const fn of box.listeners.scroll) fn({});
    assert.ok(!box.classList.contains('beside'));
  });
});

// What a card warns about ------------------------------------------------------------------------

const { compareTree } = await import('../../src/kitden/web/static/js/library-compare.js');
const OTHER = 'Same name, another source.';
const THREE_TIMES = { cursor: { say: 'Cursor loads it 3 times:', list: [] } };
// The medium sample with other fields on some of its items, by id.
const changedItems = (fields, sample = MEDIUM) => ({ ...sample, groups: sample.groups.map((g) => ({ ...g, items: g.items.map((i) => ({ ...i, ...fields[i.id] })) })) });
const WARNED = changedItems({ s1: { copies: THREE_TIMES }, s2: { by: { cursor: 'on', codex: 'on' }, review: { codex: OTHER } } });

test('a card a client loads twice, or that needs a review, has the amber lamp', () => {
  const model = libraryTree(WARNED);
  const [s1, s2, h1] = ['s1', 's2', 'h1'].map((id) => byId(model).get(`item:${id}`));
  assert.deepEqual([s1.lamp, s1.state, s1.warns], ['warn', 'on', ['Cursor loads it 3 times']]);
  assert.deepEqual([s2.lamp, s2.state, s2.warns], ['warn', 'on', ['Needs review in Codex']]);
  assert.deepEqual([h1.lamp, 'warns' in h1], ['on', false]);
  // Both on one card: the copies first.
  const both = byId(libraryTree(changedItems({ s1: { copies: THREE_TIMES, review: { codex: OTHER } } }))).get('item:s1');
  assert.deepEqual(both.warns, ['Cursor loads it 3 times', 'Needs review in Codex']);
  // A plugin with nothing read inside still says its state.
  const plain = byId(libraryTree(changedItems({ p4: { by: { cursor: 'on' }, copies: THREE_TIMES } }))).get('item:p4');
  assert.deepEqual([plain.lamp, plain.meta], ['warn', 'On']);
  // A change that waits draws its own lamp; the card keeps its words.
  const waits = changedItems({ s1: { items: { claude_code: ['cc-rn'] } } }, WARNED);
  const rule = { key: 'r', body: { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-rn' }], params: { scope: 'user', state: 'off' } } };
  const waiting = byId(withWaiting(libraryTree(waits), [rule], '')).get('item:s1');
  assert.deepEqual([waiting.lamp, waiting.warns], ['preview', ['Cursor loads it 3 times']]);
});

test('a card that needs a review says so alone, under a task and in a pair', () => {
  const model = libraryTree(WARNED);
  const look = (tree) => { const { lamp, warns } = byId(tree).get('item:s2'); return [lamp, warns]; };
  const said = ['warn', ['Needs review in Codex']];
  assert.deepEqual(look(model), said);
  assert.deepEqual(look(keepTree(model, new Set(['s2']))), said);
  const diff = new Map([['s2', { cells: { claude_code: cell('none'), codex: cell('review') }, inside: false }]]);
  const pair = compareTree(model, ['client:claude_code', 'client:codex'], diff);
  assert.deepEqual(look(pair), said);
  assert.equal(byId(pair).get('item:s2').meta, 'Needs review in Codex');
  assert.equal(blockLabel(byId(pair).get('item:s2')), 'ui-polish, Needs review in Codex, On');
  // Its lines are those of a card with no review.
  const links = (tree) => tree.links.filter((l) => l.to === 'item:s2');
  assert.deepEqual(links(model), links(libraryTree(changedItems({ s2: { review: undefined } }, WARNED))));
});

const EVERYWHERE = { claude_code: 'on', codex: 'on', cursor: 'on' };
const s1With = (fields) => changedItems({ s1: { by: EVERYWHERE, here: { claude_code: true }, ...fields } });
const REVIEW_CODEX = s1With({ review: { codex: OTHER } });
const s1Cells = (claude, codex) => ({ groups: [{ items: [...PAIR_LIST.groups[0].items.slice(0, 3), { id: 's1', cells: { claude_code: cell(claude), codex: cell(codex) } }] }] });
const NO_S1 = { groups: [{ items: PAIR_LIST.groups[0].items.slice(0, 3) }] };

// The pair drawn from its first reply, then a new map answer (`next`) while the second is held.
async function heldPair(first, next, fn, { sample = REVIEW_CODEX, project = '' } = {}) {
  const projects = data.projects;
  try {
    await comparing(async ({ box, press, answer }) => {
      await press('client:claude_code');
      await press('client:codex');
      await answer(first);
      const shows = () => {
        const block = node(box, 'block:item:s1');
        const meta = walk(block).find((n) => n.classList.contains('block-meta'));
        const lamp = walk(block).find((n) => n.classList.contains('lamp') || n.classList.contains('mark'));
        const item = data.libraryMap.groups.flatMap((g) => g.items).find((i) => i.id === 's1');
        const card = skillCard({ can: {}, ...item }, { project, folder: 'atlas', rules: { projects: {}, outside: {} } });
        return {
          line: meta ? texts(meta).join('') : null,
          lamp: lamp.className.split(' ')[1],
          said: block.getAttribute('aria-label'),
          state: card.facts.find((f) => f.label === 'State').text,
          lines: linkKeys(box).filter((key) => key.endsWith('>item:s1')),
        };
      };
      const start = shows();
      now += 1;
      freshness.reloadStartedAt = now;
      data.libraryMap = next;
      if (project) {
        Object.assign(data, { projects: [{ id: project, path: '/home/work/atlas' }] });
        data.scope.libraryMap = project;
        state.project = project;
      }
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      await fn({ box, start, shows, answer });
    }, { sample });
  } finally {
    data.projects = projects;
    data.scope.libraryMap = '';
    state.project = '';
  }
}

test('a held comparison says only what the card says now', async () => {
  const IN_REVIEW = { line: 'Needs review in Codex', lamp: 'warn', said: 'release-notes, Needs review in Codex, This project, On', state: 'On in Claude Code, Cursor · Needs review in Codex' };
  const both = ['link:client:claude_code>item:s1', 'link:client:codex>item:s1'];
  // The review is gone, after a rescan and in another project.
  for (const project of ['', 'a']) {
    await heldPair(s1Cells('on', 'review'), s1With({}), async ({ box, start, shows, answer }) => {
      assert.deepEqual(start, { ...IN_REVIEW, lines: both });
      assert.deepEqual(shows(), { line: null, lamp: 'on', said: 'release-notes, Skill, This project, On', state: 'On', lines: both });
      await answer(NO_S1);
      assert.equal(node(box, 'block:item:s1'), null);
    }, { project });
  }
  // The review moves to Claude Code: nothing says Codex any more, before the reply or after.
  await heldPair(s1Cells('on', 'review'), s1With({ review: { claude_code: OTHER } }), async ({ shows, answer }) => {
    const moved = { line: 'Needs review in Claude Code', lamp: 'warn', said: 'release-notes, Needs review in Claude Code, This project, On', state: 'On in Codex, Cursor · Needs review in Claude Code', lines: both };
    assert.deepEqual(shows(), moved);
    await answer(s1Cells('review', 'on'));
    assert.deepEqual(shows(), moved);
  });
  // The Codex copy was off and is on now, with other text: the old reply's Off is not said.
  const off = s1With({ by: { ...EVERYWHERE, codex: 'off' } });
  await heldPair(s1Cells('on', 'off'), REVIEW_CODEX, async ({ start, shows, answer }) => {
    assert.equal(start.line, 'Off in Codex');
    assert.deepEqual(shows(), { ...IN_REVIEW, lines: both });
    await answer(s1Cells('on', 'review'));
    assert.deepEqual(shows(), { ...IN_REVIEW, lines: both });
  }, { sample: off });
});

test("a plugin's name with markup is drawn as text", async () => {
  const { detailsCard } = await import('../../src/kitden/web/static/js/details.js');
  const { context, pluginCard } = await import('../../src/kitden/web/static/js/library-details.js');
  const item = plugin('m1', '<b>x</b>', { plugin: 'app-6a3293e1@remote', by: { codex: 'on' }, inside: none, count: 0 });
  const sample = { clients: MEDIUM.clients, groups: [{ key: 'marketplace:apps', name: 'apps', icon: 'store', kind: 'marketplace', items: [item] }] };
  const { box } = showMap(sample);
  settle();
  const panel = element('DIV');
  panel.append(...detailsCard(pluginCard(item, context(sample, '', ''))));
  for (const [place, root] of [['card', node(box, 'block:item:m1')], ['Details', panel]]) {
    assert.ok(texts(root).includes('<b>x</b>'), place);
    assert.ok(!walk(root).some((n) => n.tagName.toLowerCase() === 'b'), place);
  }
});
