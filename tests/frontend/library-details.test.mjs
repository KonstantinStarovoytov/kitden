import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Library map's Details, drawn in a small browser (as in library-map.test.mjs): elements, the
// page's fixed parts, a stand-in server for the tray, and frames and a clock that only the test moves.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;
let now = 0;
let frames = [];
Object.defineProperty(globalThis, 'performance', { value: { now: () => now, mark() {}, measure() {}, getEntriesByName: () => [] }, configurable: true, writable: true });
globalThis.requestAnimationFrame = (fn) => { frames.push(fn); return fn; };
globalThis.cancelAnimationFrame = (fn) => { frames = frames.filter((one) => one !== fn); };
const tick = (ms) => { now += ms; const run = frames; frames = []; for (const fn of run) fn(now); };
const settle = () => { while (frames.length) tick(10000); };
const flush = async () => { settle(); await new Promise((done) => setImmediate(done)); settle(); await new Promise((done) => setImmediate(done)); settle(); };
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
// What hears the drawer's class: the test calls it when Details close.
const watchers = [];
globalThis.MutationObserver = class { constructor(fn) { this.fn = fn; } observe(node) { watchers.push({ node, fn: this.fn }); } };
globalThis.innerWidth = 1440;
globalThis.getComputedStyle = () => ({ strokeDasharray: 'none', strokeOpacity: '1', paddingLeft: '0', paddingRight: '0' });
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.addEventListener = () => {};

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
    get childNodes() { return node.children; },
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
    replaceWith(...nodes) { const parent = node.parentNode; for (const n of nodes) parent.insertBefore(n, node); detach(node); },
    remove() { detach(node); },
    replaceChildren(...nodes) { for (const n of [...node.children]) detach(n); node.append(...nodes); },
    contains(other) { for (let at = other; at; at = at.parentNode) if (at === node) return true; return false; },
    focus() { globalThis.document.activeElement = node; },
    matches: () => false,
    scrollIntoView() {},
    getBoundingClientRect: () => ({ left: 0, right: 100, top: 0, bottom: 20, width: 100, height: 20 }),
    closest: () => null,
    querySelector: (selector) => {
      if (selector === ':scope > .ink') return node.children.find((n) => n.classList.contains('ink')) || null;
      if (selector === ':scope > summary') return node.children.find((n) => n.tagName === 'SUMMARY') || null;
      return null;
    },
    querySelectorAll(selector) {
      const key = selector.match(/^\[data-(\w+)\]$/);
      return key ? walk(node).filter((n) => n.dataset[key[1]]) : [];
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
// The top search box (index.html label.search): its input, where the map puts its filter.
const searchBox = element('LABEL');
searchBox.root = true;
pages['#q'] = element('INPUT');
searchBox.append(pages['#q']);
const hintLine = element('P');
globalThis.document = {
  hidden: false, activeElement: null, body: element('BODY'),
  createElement: (tag) => element(tag.toUpperCase()), createElementNS: (namespace, tag) => element(tag),
  querySelector: (selector) => pages[selector] ?? null, querySelectorAll: () => [], getElementById: (id) => (id === 'hint' ? hintLine : null),
  listeners: {}, addEventListener(type, fn) { (document.listeners[type] ||= []).push(fn); }, removeEventListener() {},
  documentElement: { classList: { add() {}, remove() {} }, style: { setProperty() {}, removeProperty() {} } },
};
// The tray's server: every preview of the tray's rows comes back as one change. /api/commands
// answers what the developer runs for an entry (views/commands.py), and /api/context as the
// server does when it finds no clients.
const sent = [];
const commandsAsked = [];
// What /api/library-list answers: the List's rows, which a skill's Tasks read.
let listAnswer = {};
const COMMANDS = {
  'cc-sp': [{ label: 'Update in Claude Code', command: 'claude plugin update superpowers@demo-market', note: null }],
  'cu-sp': [{ label: 'Use in Cursor', command: null, note: 'Cursor loads Claude Code plugins.' }],
  'cc-dm': [{ label: 'Remove from Claude Code', command: 'claude plugin marketplace remove demo-market', note: null }],
};
globalThis.fetch = (url, init = {}) => {
  const body = init.body ? JSON.parse(init.body) : null;
  if (body) sent.push({ url, body });
  if (url.startsWith('/api/commands')) commandsAsked.push(url);
  const json = url.startsWith('/api/commands') ? { commands: COMMANDS[new URLSearchParams(url.split('?')[1]).get('item')] || [] }
    : url === '/api/batch/preview'
    ? { id: `c${sent.length}`, action: 'batch', state: 'previewed', error: null, target: { scope: 'all' }, undo_note: null, steps: body.requests.map(() => ({ client: 'claude_code', name: 'x' })), rows: body.requests.map((request, index) => ({ id: request.id, kind: request.kind, title: request.title, detail: '', project: null, steps: [index], target: { scope: 'all' }, after: [], undo_note: null })) }
    : url.startsWith('/api/context') ? { project: null, clients: [] }
    : url.startsWith('/api/library-list') ? listAnswer
    : {};
  return Promise.resolve({ ok: true, status: 200, json: async () => json });
};

const { loadLibrary, renderLibrary } = await import('../../src/kitden/web/static/js/library.js');
const details = await import('../../src/kitden/web/static/js/library-details.js');
const { offBodies } = await import('../../src/kitden/web/static/js/library-rules.js');
const { libraryDetails, libraryTree } = await import('../../src/kitden/web/static/js/library-map.js');
const { detailsCard } = await import('../../src/kitden/web/static/js/details.js');
const { closePanel, closeForProject, initPanel, isPanelOpen, panelState } = await import('../../src/kitden/web/static/js/panel.js');
const { arrival, data, freshness, hashFor, state } = await import('../../src/kitden/web/static/js/store.js');
const { setHint } = await import('../../src/kitden/web/static/js/parts.js');
const { reducedMotion } = await import('../../src/kitden/web/static/js/motion.js');
const { addToTray, cancelTray, keyFor, ruleState, tray } = await import('../../src/kitden/web/static/js/tray.js');
// As app.js does: the panel's keys and its tray looks, then the Library's Details.
initPanel();
details.initLibraryDetails();

// The medium sample's answer, cut short (views/library_map.py), with what Details may offer.
const none = { skills: [], commands: [], agents: [], hooks: [], mcp_servers: [] };
const plugin = (id, name, fields) => ({ id, name, kind: 'plugin', plugin: `${name}@demo-market`, by: {}, through: {}, items: {}, here: {}, source: 'demo-market', can: { add: [], off: [] }, technical: {}, ...fields });
const own = (id, name, kind, fields) => ({ id, name, kind, by: {}, through: {}, items: {}, here: {}, source: 'Your skills', can: { off: [] }, technical: {}, ...fields });
const SUPERPOWERS = plugin('p2', 'superpowers', {
  by: { claude_code: 'on', cursor: 'on' }, through: { cursor: 'claude_code' }, items: { claude_code: ['cc-sp'], cursor: ['cu-sp'] },
  inside: { ...none, skills: ['brainstorm', 'plan', 'review'], commands: ['ship'] }, count: 4, can: { add: ['codex'], off: ['claude_code'] },
  technical: { path: '/home/u/.claude/plugins/cache/demo-market/superpowers/1.0.0', marketplace: '/home/u/.claude/plugins/marketplaces/demo-market' },
});
const MEDIUM = {
  clients: [
    { id: 'claude_code', name: 'Claude Code', state: 'on', words: '1 plugin · 3 skills' },
    { id: 'codex', name: 'Codex', state: 'on', words: '1 plugin · 2 skills' },
    { id: 'cursor', name: 'Cursor', state: 'via', words: 'Via Claude Code' },
  ],
  groups: [
    { key: 'marketplace:demo-market', name: 'demo-market', icon: 'store', kind: 'marketplace', items: [
      plugin('p1', 'pr-review', { by: { claude_code: 'off', cursor: 'off' }, items: { claude_code: ['cc-pr'], cursor: ['cu-pr'] }, inside: { ...none, mcp_servers: ['pr-index'] }, count: 1, can: { add: ['codex'], off: [] } }),
      SUPERPOWERS,
    ] },
    { key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items: [
      own('s1', 'release-notes', 'skill', { by: { claude_code: 'on', codex: 'on', cursor: 'on' }, through: { cursor: 'claude_code' }, items: { claude_code: ['cc-rn'], codex: ['cx-rn'], cursor: ['cu-rn'] }, can: { off: ['claude_code', 'codex'], rule: { claude_code: ['on', 'name-only', 'off'], codex: ['on', 'off'] }, now: { claude_code: 'on', codex: 'on' } }, technical: { path: '/home/u/.claude/skills/release-notes/SKILL.md' } }),
    ] },
    { key: 'settings', name: 'Your settings', icon: 'settings', kind: 'settings', items: [own('h1', 'PreToolUse: Bash', 'hook', { source: 'Your settings', by: { claude_code: 'on' }, items: { claude_code: ['cc-h'] }, can: {} })] },
  ],
  skill_rules: { projects: { atlas: 'ok', web: 'ok', site: 'new' } },
};
const PROJECTS = [{ id: 'atlas', path: '/home/u/work/atlas', exists: true }, { id: 'web', path: '/home/u/work/web', exists: true }, { id: 'site', path: '/home/u/work/site', exists: true }];

const main = pages['#main'];
const drawer = pages['#drawer'];
const map = () => main.children.find((n) => n.classList.contains('map')) || null;
const node = (box, key) => walk(box).find((n) => n.dataset.focus === key) || null;
const texts = (root) => walk(root).map((n) => n.textContent).filter(Boolean);
const press = (n) => n.listeners.click.forEach((fn) => fn({ preventDefault() {} }));
const facts = (card) => card.facts.map((f) => [f.label, typeof f.value === 'string' ? f.value : f.text]);
const labels = (card) => card.actions.map((a) => [a.label, Boolean(a.primary)]);
const c = () => details.context(MEDIUM, '', '');

// Most tests look at the cards: every group opens out of its stack first.
function spreadAll(box) {
  for (const n of walk(box).filter((one) => /^block:stack:.*:all$/.test(one.dataset.focus || ''))) n.listeners.click[0]({ target: n });
}
async function showMap(sample = MEDIUM, { project = '' } = {}) {
  Object.assign(data, { libraryMap: sample, projects: PROJECTS });
  data.scope.libraryMap = project;
  Object.assign(state, { view: 'library', mode: 'map', kind: 'plugin', project, q: '', selected: null });
  main.replaceChildren();
  setHint('');
  renderLibrary(main);
  if (map()) spreadAll(map());
  await flush();
  return map();
}

async function reset() {
  if (isPanelOpen()) closePanel({ instant: true, focus: false });
  await cancelTray();
  sent.length = 0;
}

test('a click on a plugin opens its Inside column, lights the path and opens Details', async () => {
  await reset();
  const box = await showMap();
  const card = node(box, 'block:item:p2');
  card.focus();
  press(card);
  await flush();
  assert.ok(node(box, 'block:part:p2:skills:brainstorm'));
  assert.match(card.className, /\bselected\b/);
  assert.ok(box.classList.contains('focus'));
  assert.equal(isPanelOpen(), true);
  assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2' });
  assert.ok(texts(drawer).includes('superpowers'));
  // Focus moved into Details.
  assert.ok(drawer.contains(document.activeElement));
});

test('a second click on the open selected plugin folds it', async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:p2'));
  await flush();
  press(node(box, 'block:item:p2'));
  await flush();
  assert.equal(node(box, 'block:part:p2:skills:brainstorm'), null);
  assert.ok(!box.classList.contains('focus'));
  assert.equal(isPanelOpen(), false);
});

test('the Inside rows grow out of the plugin, 15 apart, and fold back in 160 ms', async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:p2'));
  const rows = ['brainstorm', 'plan', 'review'].map((name) => node(box, `block:part:p2:skills:${name}`));
  // They start small and unseen inside the plugin's right side.
  assert.deepEqual(rows.map((n) => [n.style.opacity, /scale\(0\.3\)/.test(n.style.transform || '')]), [['0', true], ['0', true], ['0', true]]);
  tick(110); // 15 ms past the second one's start
  const seen = rows.map((n) => Number(n.style.opacity));
  assert.ok(seen[0] > seen[1] && seen[1] > seen[2], seen.join(' '));
  await flush();
  assert.ok(rows.every((n) => !n.style.opacity));
  // Folding: they shrink back into it and are gone in 160 ms.
  press(node(box, 'block:item:p2'));
  tick(1);
  tick(150);
  assert.ok(node(box, 'block:part:p2:skills:brainstorm'));
  tick(20);
  assert.equal(node(box, 'block:part:p2:skills:brainstorm'), null);
  await flush();
});

test('under reduced motion the unfold lands at once', async () => {
  await reset();
  reducedMotion.matches = true;
  try {
    const box = await showMap();
    press(node(box, 'block:item:p2'));
    assert.equal(frames.length, 0);
    assert.ok(node(box, 'block:part:p2:skills:brainstorm'));
    assert.ok(walk(box).every((n) => n.style.opacity === undefined || n.style.opacity === ''));
  } finally {
    reducedMotion.matches = false;
    await flush();
  }
});

test("a plugin's id is under Technical details", () => {
  const id = 'app-6a3293e1@openai-curated-remote';
  const card = details.pluginCard({ ...SUPERPOWERS, name: 'Photo Studio', technical: { id } }, c());
  const rows = walk(card.technical).filter((n) => n.classList.contains('tech-row'));
  assert.ok(rows.some((row) => row.children[0].textContent === 'Plugin id' && row.children[1].textContent === id));
  const plain = details.pluginCard({ ...SUPERPOWERS, technical: { path: '/home/u/p' } }, c());
  assert.ok(!texts(plain.technical).includes('Plugin id'));
});

test('plugin Details show the facts and Add to <client>… steps to a checklist; each tick is one row', async () => {
  await reset();
  const card = details.pluginCard(SUPERPOWERS, c());
  assert.deepEqual([card.kind, card.title, card.id], ['Plugin', 'superpowers', 'demo-market']);
  assert.deepEqual(facts(card), [['State', 'On'], ['Inside', '3 skills · 1 command'], ['Clients', 'Claude Code, Cursor'], ['Comes from', 'All projects']]);
  // A plugin that is off where it is installed names those clients: it is there, not "None yet".
  assert.deepEqual(facts(details.pluginCard(MEDIUM.groups[0].items[0], c()))[2], ['Clients', 'Claude Code, Cursor']);
  assert.deepEqual(facts(details.pluginCard({ ...SUPERPOWERS, by: {} }, c()))[2], ['Clients', 'None yet']);
  assert.equal(card.why, 'Claude Code loads it in every project. Cursor gets it through Claude Code.');
  assert.deepEqual(labels(card), [['Add to Codex…', true], ['Turn off for all projects…', false]]);
  // Paths only under Technical details.
  assert.ok(texts(card.technical).some((t) => t.includes('superpowers/1.0.0')));
  assert.ok(![card.why, ...facts(card).flat()].some((t) => String(t).includes('/')));
  const box = await showMap();
  press(node(box, 'block:item:p2'));
  await flush();
  press(node(drawer, 'action:Add to Codex…'));
  await flush();
  assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2', step: 'add' });
  assert.ok(texts(drawer).includes('Add superpowers to the clients you pick'));
  const codex = node(drawer, 'tick:codex');
  assert.equal(document.activeElement, codex);
  assert.deepEqual([codex.disabled, node(drawer, 'tick:claude_code').disabled], [false, true]);
  press(codex);
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.body), [{ action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'superpowers@demo-market' } }]);
  assert.equal(codex.getAttribute('aria-checked'), 'true');
  assert.ok(texts(codex).includes('In preview'));
  assert.equal(codex.getAttribute('aria-label'), 'Codex, In preview');
  // Done steps back, focus on the button that stepped there.
  press(walk(drawer).find((n) => n.textContent === 'Done'));
  await flush();
  assert.equal(panelState.current.step, undefined);
  assert.equal(document.activeElement, node(drawer, 'action:Add to Codex…'));
});

test('a plugin of the Claude account says the app adds it and where its switch is', async () => {
  await reset();
  const note = 'The Claude app adds it from your Claude account. Turned off here, it stays in your account: to remove it there, turn it off in the Claude app or on claude.ai.';
  const garden = { ...SUPERPOWERS, name: 'garden', source: 'From your Claude account', plugin: 'garden@inline', by: { claude_code: 'on' }, through: {}, can: { add: [], off: ['claude_code'], on: [], remove: [] }, note };
  const card = details.pluginCard(garden, c());
  assert.equal(card.id, 'From your Claude account');
  assert.equal(card.why, `Claude Code loads it in every project. ${note}`);
  assert.deepEqual(labels(card), [['Turn off for all projects…', false]]);
});

test('Cursor is never a choice for a plugin', async () => {
  await reset();
  const both = { ...SUPERPOWERS, items: {}, by: {}, can: { add: ['claude_code', 'codex'], off: [] } };
  assert.equal(details.addLabel(both.can.add), 'Add to Claude Code or Codex…');
  const nodes = details.addNodes(both, () => {});
  const ticks = walk(nodes[1]).filter((n) => n.dataset.focus?.startsWith('tick:')).map((n) => n.dataset.focus);
  assert.deepEqual(ticks, ['tick:claude_code', 'tick:codex']);
  const card = details.pluginCard({ ...SUPERPOWERS, can: { add: [], off: [] } }, c());
  assert.ok(!labels(card).some(([label]) => label.startsWith('Add to')));
});

test("an inside item follows its plugin and offers the plugin's own switches, as Context does", async () => {
  await reset();
  const model = libraryTree(MEDIUM);
  const part = model.blocks.find((b) => b.id === 'part:p2:skills:brainstorm');
  const card = details.partCard(part, c());
  assert.deepEqual([card.kind, card.title, card.why], ['Skill', 'brainstorm', "Follows its plugin. Its switch is superpowers's, for the whole plugin."]);
  assert.deepEqual(facts(card), [['Plugin', 'superpowers'], ['Kind', 'Skill'], ['Source', 'demo-market'], ['Clients', '2 clients']]);
  assert.deepEqual(card.actions.map((a) => a.label), ['Turn off for all projects…']);
  // In a project Claude Code can take a rule in: the plugin's switch there too.
  const here = details.partCard(part, details.context(MEDIUM, 'atlas', 'atlas'));
  assert.deepEqual(here.actions.map((a) => a.label), ['Turn off for all projects…', 'Turn off in this project…']);
});

test("a skill with its own state says it as its State, not On", async () => {
  await reset();
  const skill = MEDIUM.groups[1].items[0];
  const said = (now) => facts(details.skillCard({ ...skill, can: { ...skill.can, now } }, c()))[1];
  assert.deepEqual(said({ claude_code: 'name-only', codex: 'on' }), ['State', 'On in Codex, Cursor · Name only in Claude Code']);
  assert.deepEqual(said({ claude_code: 'name-only' }), ['State', 'On in Codex, Cursor · Name only in Claude Code']);
  const alone = { ...skill, by: { claude_code: 'on' }, can: { ...skill.can, now: { claude_code: 'name-only' } } };
  assert.deepEqual(facts(details.skillCard(alone, c()))[1], ['State', 'Name only']);
  assert.ok(!facts(details.skillCard(alone, c())).some(([label]) => label === 'Loads'));
});

test("with All projects, a project whose own settings turn it off is named in State and in one sentence", async () => {
  await reset();
  const skill = { ...MEDIUM.groups[1].items[0], by: { claude_code: 'on' }, through: {}, off_folders: { claude_code: ['atlas'] } };
  const card = details.skillCard(skill, c());
  assert.deepEqual(facts(card)[1], ['State', 'On · Off in atlas']);
  assert.match(card.why, /^Claude Code loads this skill in every project except atlas: atlas's own settings turn it off there\./);
  assert.doesNotMatch(card.why, /in every project\./);
});

test("a skill's switch for all projects is Context's: one per client that can, a press adds one skill.rule row", async () => {
  await reset();
  const skill = MEDIUM.groups[1].items[0];
  const card = details.skillCard(skill, c());
  assert.deepEqual(facts(card), [['Plugin', 'None, a skill on its own'], ['State', 'On'], ['Source', 'Your skills'], ['Clients', '3 clients']]);
  assert.deepEqual(labels(card), [['Turn off in some projects…', false]]);
  assert.match(card.why, /Codex has no switch for one project; turn it off for all projects\. Cursor has no switch to turn off one skill\. To keep its description out of the list, add disable-model-invocation: true to its SKILL\.md; then the agent uses it only when you ask\.$/);
  assert.match(texts(card.list).join(' '), /Claude Code · all projects On Name only Off Codex · all projects On Off Codex has no Name only setting\./);
  // The map × still turns it off with the same row.
  assert.deepEqual(offBodies(skill), [
    { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-rn' }], params: { scope: 'all', off: true } },
    { action: 'skill.rule', targets: [{ client: 'codex', item: 'cx-rn' }], params: { scope: 'all', off: true } },
  ]);
  const box = await showMap();
  press(node(box, 'block:item:s1'));
  await flush();
  press(node(drawer, 'state:claude_code:off'));
  await flush();
  press(node(drawer, 'state:codex:off'));
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.key), ['skill:claude_code:cc-rn@', 'skill:codex:cx-rn@']);
  assert.equal(node(drawer, 'state:claude_code:off').getAttribute('aria-pressed'), 'true');
  await cancelTray();
  // A plugin turns off with its own switch, one row per client that has it on.
  assert.deepEqual(offBodies(SUPERPOWERS), [{ action: 'plugin.disable', targets: [{ item: 'cc-sp' }], params: {} }]);
});

test('a skill that is off can be turned on and set to Name only in the Library, as on Context', async () => {
  await reset();
  const off = { ...MEDIUM.groups[1].items[0], by: { claude_code: 'off', cursor: 'on' }, can: { rule: { claude_code: ['on', 'name-only', 'off'] }, now: { claude_code: 'off' } } };
  const card = details.skillCard(off, c());
  const pressed = walk(card.list).filter((n) => n.dataset && n.dataset.state).map((n) => [[n, ...walk(n)].map((m) => m.textContent).join(''), n.getAttribute('aria-pressed')]);
  assert.deepEqual(pressed, [['On', 'false'], ['Name only', 'false'], ['Off', 'true']]);
  assert.deepEqual(facts(card)[1], ['State', 'On in Cursor · Off in Claude Code']);
});

test("a plugin's row from the Library says what goes with it, as Context's does", async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:p2'));
  await flush();
  press(node(drawer, 'action:Turn off for all projects…'));
  await flush();
  assert.equal(tray.rows.at(-1).goes, 'Turns off all of superpowers: 3 skills and 1 command.');
});

test('Turn off in some projects… uses the project checklist', async () => {
  await reset();
  const skill = MEDIUM.groups[1].items[0];
  // Offered only while some project can take the rule.
  assert.equal(details.offersSome(skill, details.context({ ...MEDIUM, skill_rules: { projects: { site: 'new' } } })), false);
  const box = await showMap();
  press(node(box, 'block:item:s1'));
  await flush();
  press(node(drawer, 'action:Turn off in some projects…'));
  await flush();
  assert.ok(texts(drawer).includes('Turn off release-notes in the projects you pick'));
  assert.equal(document.activeElement, node(drawer, 'find'));
  const rows = ['atlas', 'site', 'web'].map((id) => node(drawer, `tick:${id}`));
  assert.deepEqual(rows.map((n) => n.disabled), [false, true, false]);
  assert.ok(texts(rows[1]).includes('No .claude folder yet; Kitden makes none'));
  press(rows[0]);
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.body), [{ action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-rn' }], params: { scope: 'project', project: 'atlas', off: true } }]);
  assert.ok(texts(drawer).includes('1 project in preview. Apply them from the tray.'));
  press(rows[0]);
  await flush();
  assert.equal(tray.rows.length, 0);
});

test('a hook, a client, a link and a marketplace have their own Details', async () => {
  await reset();
  const hook = details.hookCard(MEDIUM.groups[2].items[0], c());
  assert.deepEqual([hook.kind, facts(hook), hook.actions], ['Hook', [['State', 'On'], ['Source', 'Your settings'], ['Clients', '1 client']], undefined]);
  // It has no action, and says so.
  assert.equal(hook.why, 'Kitden only shows hooks; it does not add or turn them off. Edit it in the settings file under Technical details.');
  const client = details.clientCard('claude_code', c());
  assert.deepEqual([client.kind, client.title, client.id], ['Client', 'Claude Code', '1 plugin · 3 skills']);
  assert.deepEqual(texts(client.list).filter((t) => !t.includes('<')), ['Loads in every project', 'superpowers', 'Plugin · 4 items', 'release-notes', 'Skill', 'PreToolUse: Bash', 'Hook']);
  const model = libraryTree(MEDIUM);
  const byId = new Map(model.blocks.map((b) => [b.id, b]));
  const link = details.connectionCard({ from: byId.get('client:cursor'), to: byId.get('item:p2') }, c());
  assert.deepEqual([link.kind, link.id, facts(link), link.why], ['Connection', 'Through Claude Code', [['From', 'Cursor'], ['To', 'superpowers'], ['State', 'On'], ['Written in', "Claude Code's settings"]], "Cursor loads superpowers through Claude Code's folder."]);
  const market = details.marketplaceCard(MEDIUM.groups[0]);
  assert.deepEqual([market.kind, market.title, texts(market.list)], ['Marketplace', 'demo-market', ['Plugins on the map', 'pr-review', 'Plugin · 1 item', 'superpowers', 'Plugin · 4 items']]);
  // On the map: a link and the caption open their Details.
  const box = await showMap();
  const caption = node(box, 'block:group:marketplace:demo-market');
  assert.equal(caption.tagName, 'BUTTON');
  press(caption);
  await flush();
  assert.ok(texts(drawer).includes('Plugins on the map'));
  const hit = node(box, 'link:client:claude_code>item:p2');
  press(hit);
  await flush();
  assert.deepEqual(panelState.current, { type: 'library', id: 'client:claude_code>item:p2' });
  assert.ok(texts(drawer).includes('Claude Code loads superpowers in every project.'));
});

// A client's Details with these fields of the client in the answer, and the sections of its list:
// each one's head (null with none) and its other words.
const clientWith = (id, fields, { groups = MEDIUM.groups, project = '', folder = '' } = {}) => details.clientCard(id, details.context({ ...MEDIUM, clients: MEDIUM.clients.map((one) => (one.id === id ? { ...one, ...fields } : one)), groups }, project, folder));
const sections = (card) => (card.list ? card.list.children : []).map((section) => {
  assert.equal(section.className, 'tool-list');
  const head = section.children.find((n) => n.tagName === 'H2');
  return [head ? head.textContent : null, texts(section).filter((words) => !words.includes('<') && !(head && words === head.textContent))];
});
const UNREAD = { words: 'Could not read settings.json', why: 'Could not read settings.json.' };
const ACCOUNT = [{ name: 'Mail', line: 'Unknown · Stored in your Claude account.' }, { name: 'Drive', line: 'Unknown · Stored in your Claude account.' }];

test('a client with a file that could not be read says so, and claims nothing of what it loads', () => {
  // Nothing on: no list, no "Nothing yet".
  const empty = clientWith('claude_code', { words: 'Nothing loaded', unread: UNREAD }, { groups: [] });
  assert.deepEqual([empty.warning, empty.id, empty.list], [UNREAD.why, null, null]);
  // Cursor's rows stay, since the map draws them, with no head; the same in a project.
  for (const where of [{}, { project: 'atlas', folder: 'atlas' }]) {
    const cursor = clientWith('cursor', { words: 'On: 3 plugins · 7 skills', unread: UNREAD }, where);
    assert.deepEqual([cursor.warning, cursor.id], [UNREAD.why, null]);
    assert.deepEqual(sections(cursor), [[null, ['superpowers', 'Plugin · 4 items', 'release-notes', 'Skill']]]);
  }
  // Every file read: the counts and the list as before.
  const read = clientWith('cursor', {});
  assert.deepEqual([read.warning, read.id, sections(read)[0][0]], [null, 'Via Claude Code', 'Loads in every project']);
  assert.deepEqual(sections(clientWith('cursor', {}, { groups: [] })), [['Loads in every project', ['Nothing yet']]]);
});

test("Claude Code's Details list what the Claude account keeps", () => {
  const rows = ACCOUNT.flatMap(({ name, line }) => [name, line]);
  const both = sections(clientWith('claude_code', { account: ACCOUNT }));
  assert.deepEqual(both.map(([head]) => head), ['Loads in every project', 'From your Claude account']);
  assert.deepEqual(both[1][1], rows);
  assert.equal(sections(clientWith('claude_code', {})).length, 1);
  // A file could not be read and nothing is on: the account's rows alone.
  const alone = clientWith('claude_code', { words: 'Nothing loaded', unread: UNREAD, account: ACCOUNT.slice(0, 1) }, { groups: [] });
  assert.deepEqual(sections(alone), [['From your Claude account', rows.slice(0, 2)]]);
});

test("a Cursor plugin's link has no ×, and its Details say where to remove it", () => {
  const ui = plugin('p9', 'ui-kit', { by: { cursor: 'on' }, items: { cursor: ['cu-ui'] }, can: { add: [], off: [], remove: [] } });
  const cursor = { id: 'client:cursor', kind: 'client', client: 'cursor', name: 'Cursor' };
  const link = details.connectionCard({ from: cursor, to: { id: 'item:p9', kind: 'plugin', name: 'ui-kit', item: ui } }, c());
  assert.equal(link.why, 'Cursor loads ui-kit in every project. Cursor keeps its plugins in its own database. Remove it in Cursor: Customize → Plugins.');
  // A plugin Claude Code removes has no such line.
  const claude = { id: 'client:claude_code', kind: 'client', client: 'claude_code', name: 'Claude Code' };
  const other = details.connectionCard({ from: claude, to: { id: 'item:p2', kind: 'plugin', name: 'superpowers', item: SUPERPOWERS } }, c());
  assert.equal(other.why, 'Claude Code loads superpowers in every project.');
});

test('a project switch keeps an open plugin and its Details, or lets go when it is gone', async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:p2'));
  await flush();
  // Another project: Details stay while it is read, and follow the same plugin, drawn for it.
  state.project = 'atlas';
  closeForProject();
  assert.equal(isPanelOpen(), true);
  const atlas = { ...MEDIUM, groups: MEDIUM.groups.map((g) => ({ ...g, items: g.items.map((i) => (i.id === 'p2' ? { ...i, by: { claude_code: 'off', cursor: 'off' }, here: { claude_code: true, cursor: false } } : i)) })) };
  Object.assign(data, { libraryMap: atlas });
  data.scope.libraryMap = 'atlas';
  main.replaceChildren();
  renderLibrary(main, { again: true });
  await flush();
  assert.equal(map(), box);
  assert.ok(node(box, 'block:part:p2:skills:brainstorm'), 'still open');
  assert.equal(isPanelOpen(), true);
  assert.ok(texts(drawer).includes('Off'));
  assert.ok(texts(drawer).includes('This project · atlas'));
  // A project without it: the map lets go and Details close.
  state.project = 'web';
  closeForProject();
  const web = { ...MEDIUM, groups: MEDIUM.groups.map((g) => ({ ...g, items: g.items.filter((i) => i.id !== 'p2') })) };
  Object.assign(data, { libraryMap: web });
  data.scope.libraryMap = 'web';
  main.replaceChildren();
  renderLibrary(main, { again: true });
  await flush();
  assert.equal(isPanelOpen(), false);
  assert.ok(!walk(box).some((n) => /\bselected\b/.test(n.className)));
  state.project = '';
});

// The answer with some items changed (`changes`, by id) and more skills under Your skills.
const answerWith = (changes, ...more) => ({ ...MEDIUM, groups: MEDIUM.groups.map((g) => ({ ...g, items: [...g.items.map((i) => ({ ...i, ...changes[i.id] })), ...(g.key === 'skills' ? more : [])] })) });
const brandkit = (can) => own('s5', 'brandkit', 'skill', { skill: 'brandkit@skills', by: { claude_code: 'on' }, items: { claude_code: ['cc-bk'] }, can: { add: [], not_here: {}, off: [], ...can } });
const CODEX_PLUGINS = 'Codex plugins are for all projects.';
const CODEX_TRUST = 'To add it to web, trust web in Codex first.';
const NO_CODEX = { p2: { can: { add: [], not_here: { codex: CODEX_PLUGINS }, off: ['claude_code'] } } };

test('with a project picked a tick adds into that project', async () => {
  const sample = answerWith({}, brandkit({ add: ['codex'] }));
  for (const [project, params, note] of [['atlas', { skill: 'brandkit@skills', project: 'atlas' }, 'Adds to atlas only.'], ['', { skill: 'brandkit@skills' }, null]]) {
    await reset();
    const box = await showMap(sample, { project });
    press(node(box, 'block:item:s5'));
    await flush();
    press(node(drawer, 'action:Add to Codex…'));
    await flush();
    press(node(drawer, 'tick:codex'));
    await flush();
    assert.deepEqual(tray.rows.map((r) => [r.body, r.note]), [[{ action: 'skill.install', targets: [{ client: 'codex' }], params }, note]]);
  }
  state.project = '';
  await reset();
});

test('a tick of an add carries the warning of its own client only', async () => {
  const warn = { claude_code: 'Claude Code already has ui-kit from other-market. It will load skills from both.' };
  const notes = async (item, label, clients) => {
    await openOn(withPlugin(item), 'item:p9');
    press(node(drawer, `action:${label}`));
    await flush();
    for (const client of clients) {
      press(node(drawer, `tick:${client}`));
      await flush();
    }
    return tray.rows.map((r) => [r.body.action, r.body.targets[0].client, r.note]);
  };
  const both = ['claude_code', 'codex'];
  assert.deepEqual(await notes(uiKit({ warn }), ADD_SKILLS, both), [['plugin.skills', 'claude_code', warn.claude_code], ['plugin.skills', 'codex', null]]);
  const whole = { ...uiKit(), skills: undefined, can: { add: both, not_here: {}, off: [], warn } };
  assert.deepEqual(await notes(whole, 'Add to Claude Code or Codex…', both), [['plugin.install', 'claude_code', warn.claude_code], ['plugin.install', 'codex', null]]);
  await reset();
});

test("a project's own skill adds into its project", async () => {
  await reset();
  const style = own('s6', 'api-style', 'skill', { skill: 'project/api-style', source: 'This project', by: { codex: 'on' }, items: { codex: ['cx-as'] }, can: { add: ['claude_code'], not_here: {}, off: [] } });
  const box = await showMap(answerWith({}, style), { project: 'atlas' });
  press(node(box, 'block:item:s6'));
  await flush();
  press(node(drawer, 'action:Add to Claude Code…'));
  await flush();
  press(node(drawer, 'tick:claude_code'));
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.body), [{ action: 'skill.install', targets: [{ client: 'claude_code' }], params: { skill: 'project/api-style', project: 'atlas' } }]);
  state.project = '';
  await reset();
});

test('where the project cannot take it the fact stands in place of the add', () => {
  const plug = details.pluginCard({ ...SUPERPOWERS, ...NO_CODEX.p2 }, details.context(MEDIUM, 'atlas', 'atlas'));
  const skill = details.skillCard(brandkit({ not_here: { codex: CODEX_TRUST } }), details.context(MEDIUM, 'web', 'web'));
  for (const [card, says] of [[plug, CODEX_PLUGINS], [skill, CODEX_TRUST]]) {
    assert.ok(!labels(card).some(([label]) => label.startsWith('Add to')));
    assert.ok(card.why.endsWith(` ${says}`), card.why);
  }
});

test("a plugin's card promises it to Cursor, in a project too", () => {
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  const promised = { ...SUPERPOWERS, by: { codex: 'on', cursor: 'via' }, through: {} };
  const promise = 'Cursor gets it once Claude Code adds it.';
  assert.ok(details.pluginCard(promised, atlas).why.includes(promise));
  assert.ok(details.pluginCard(promised, c()).why.includes(promise));
  assert.ok(details.pluginCard(SUPERPOWERS, atlas).why.includes('Cursor gets it through Claude Code.'));
});

test('Cursor is said to load a plugin from the project only while it is on there', () => {
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  const line = (cursor) => details.pluginCard({ ...SUPERPOWERS, by: { claude_code: cursor, cursor }, through: {}, can: { ...SUPERPOWERS.can, project: ['cursor'] } }, atlas).after?.textContent || '';
  assert.ok(line('on').includes('Cursor loads this from atlas.'));
  for (const other of ['off', 'unknown']) assert.ok(!line(other).includes('Cursor loads this'), other);
});

// The map with Details of `id` open; a plugin opens before a thing inside it.
async function openOn(sample, id, project = '') {
  await reset();
  const box = await showMap(sample, { project });
  const inside = id.match(/^part:([^:]+):/);
  for (const one of inside ? [`item:${inside[1]}`, id] : [id]) {
    press(node(box, `block:${one}`));
    await flush();
  }
}
// Details of `id` with the add step open and Codex ticked, then `project` picked, its map not read
// yet: the step is gone, its card is back, and its add opens nothing.
async function stepThenProject(sample, from, project, id, label = 'Add to Codex…') {
  await openOn(sample, id, from);
  press(node(drawer, `action:${label}`));
  await flush();
  press(node(drawer, 'tick:codex'));
  await flush();
  const before = tray.rows.map((r) => r.body);
  assert.equal(before.length, 1);
  const picker = element('BUTTON');
  picker.focus();
  state.project = project;
  closeForProject();
  assert.equal(isPanelOpen(), true);
  assert.ok(!node(drawer, 'tick:codex'), 'the ticks are gone at once');
  assert.equal(document.activeElement === picker, true, 'focus stays on the project picker');
  assert.deepEqual(panelState.current, { type: 'library', id });
  press(node(drawer, `action:${label}`));
  await flush();
  assert.ok(!node(drawer, 'tick:codex'), 'no add before the new map is read');
  assert.equal(isPanelOpen(), true);
  assert.deepEqual(tray.rows.map((r) => r.body), before);
}
async function mapComes(answer) {
  data.libraryMap = answer;
  data.scope.libraryMap = state.project;
  main.replaceChildren();
  renderLibrary(main, { again: true });
  await flush();
}

test('an open add step closes at once when the project changes', async () => {
  const adds = answerWith({}, brandkit({ add: ['codex'] }));
  const refused = answerWith(NO_CODEX, brandkit({ not_here: { codex: CODEX_TRUST } }));
  // All projects, then atlas: Codex cannot take superpowers there.
  await stepThenProject(adds, '', 'atlas', 'item:p2');
  await mapComes(refused);
  assert.ok(!node(drawer, 'action:Add to Codex…'));
  assert.ok(texts(drawer).some((t) => t.endsWith(CODEX_PLUGINS)));
  // atlas, then website: Codex does not trust it.
  await stepThenProject(adds, 'atlas', 'web', 'item:s5');
  await mapComes(refused);
  assert.ok(!node(drawer, 'action:Add to Codex…'));
  assert.ok(texts(drawer).some((t) => t.endsWith(CODEX_TRUST)));
  // atlas, then All projects: the add is for all projects.
  await stepThenProject(adds, 'atlas', '', 'item:s5');
  await mapComes(adds);
  press(node(drawer, 'action:Add to Codex…'));
  await flush();
  assert.equal(node(drawer, 'tick:codex').getAttribute('aria-checked'), 'false');
  // A project without it: Details close.
  await stepThenProject(adds, 'atlas', 'web', 'item:s5');
  await mapComes(MEDIUM);
  assert.equal(isPanelOpen(), false);
  state.project = '';
  await reset();
});

// A plugin only Cursor can install, with one skill that works alone (library_map.py `_plugin_skills`).
const UI_PART = { skill: 'ui-components@ui-kit@cursor-public', add: ['claude_code', 'codex'], not_here: {}, has: ['cursor'] };
const uiKit = ({ part = {}, ...skills } = {}) => plugin('p9', 'ui-kit', {
  plugin: 'ui-kit@cursor-public', source: 'cursor-public', by: { cursor: 'on' }, items: { cursor: ['cu-uk'] },
  inside: { ...none, skills: ['ui-components'], commands: ['ui-components'], hooks: ['Stop'] }, count: 3, can: { add: [], not_here: {}, off: [] },
  skills: { add: ['claude_code', 'codex'], not_here: {}, parts: { 'ui-components': { ...UI_PART, ...part } }, ...skills },
});
const withPlugin = (item) => ({ ...MEDIUM, groups: [{ ...MEDIUM.groups[0], items: [...MEDIUM.groups[0].items, item] }, ...MEDIUM.groups.slice(1)] });
const ticks = (box) => walk(box).filter((n) => (n.dataset.focus || '').startsWith('tick:')).map((n) => [n.dataset.focus.slice(5), n.disabled, n.getAttribute('aria-label').split(', ')[1]]);
const partOf = (item, key, name) => libraryTree(withPlugin(item)).blocks.find((b) => b.id === `part:${item.id}:${key}:${name}`);
const ADD_SKILLS = 'Add skills to Claude Code or Codex…';
const UI_ID = 'part:p9:skills:ui-components';

test("a plugin's Details add its skills where the plugin cannot go", async () => {
  await openOn(withPlugin(uiKit()), 'item:p9');
  assert.deepEqual(labels(details.pluginCard(uiKit(), c())), [[ADD_SKILLS, true]]);
  press(node(drawer, `action:${ADD_SKILLS}`));
  await flush();
  assert.deepEqual(panelState.current, { type: 'library', id: 'item:p9', step: 'skills' });
  assert.ok(texts(drawer).includes('Plugin · ui-kit'));
  assert.ok(texts(drawer).includes('Add skills from ui-kit to the clients you pick'));
  assert.deepEqual(ticks(drawer), [['claude_code', false, 'Not added'], ['codex', false, 'Not added']]);
  assert.equal(document.activeElement, node(drawer, 'tick:claude_code'));
  for (const client of ['claude_code', 'codex']) {
    press(node(drawer, `tick:${client}`));
    await flush();
  }
  assert.deepEqual(tray.rows.map((r) => [r.body, r.note]), ['claude_code', 'codex'].map((client) => [{ action: 'plugin.skills', targets: [{ client }], params: { plugin: 'ui-kit@cursor-public' } }, null]));
  assert.deepEqual(ticks(drawer).map((row) => row[2]), ['In preview', 'In preview']);
  // The clients will not have the plugin: its card says nothing of the add.
  assert.ok(!texts(node(map(), 'block:item:p9')).some((t) => t.includes('Preview')));
  assert.ok(!walk(map()).some((n) => n.classList.contains('link') && n.classList.contains('preview')), 'no waiting link');
  press(walk(drawer).find((n) => n.textContent === 'Done'));
  await flush();
  assert.equal(panelState.current.step, undefined);
  assert.equal(document.activeElement, node(drawer, `action:${ADD_SKILLS}`));
  await reset();
  const nodes = details.addNodes(details.skillsOf(uiKit({ add: ['codex', 'cursor'] })), () => {});
  assert.deepEqual(ticks(nodes[1]), [['codex', false, 'Not added'], ['cursor', false, 'Not added']]);
});

test('a plugin that one client can take whole and another only by its skills has both buttons', () => {
  const card = details.pluginCard({ ...uiKit({ add: ['codex'] }), can: { add: ['claude_code'], not_here: {}, off: [] } }, c());
  assert.deepEqual(labels(card), [['Add to Claude Code…', true], ['Add skills to Codex…', false]]);
});

test('a skill inside a plugin adds on its own', async () => {
  for (const [project, extra, note] of [['', {}, null], ['atlas', { project: 'atlas' }, 'Adds to atlas only.']]) {
    await openOn(withPlugin(uiKit()), UI_ID, project);
    press(node(drawer, 'action:Add to Claude Code or Codex…'));
    await flush();
    assert.deepEqual(panelState.current, { type: 'library', id: UI_ID, step: 'add' });
    assert.ok(texts(drawer).includes('Skill · ui-components'));
    assert.ok(texts(drawer).includes('Add ui-components to the clients you pick'));
    press(node(drawer, 'tick:codex'));
    await flush();
    assert.deepEqual(tray.rows.map((r) => [r.body, r.note]), [[{ action: 'skill.install', targets: [{ client: 'codex' }], params: { skill: UI_PART.skill, ...extra } }, note]]);
    // The add has its preview card on the map, in the plugin's marketplace.
    assert.ok(node(map(), `block:item:new:skill:${UI_PART.skill}`));
  }
  const card = details.partCard(partOf(uiKit(), 'skills', 'ui-components'), c());
  assert.deepEqual(labels(card), [['Add to Claude Code or Codex…', true]]);
  assert.equal(card.why, 'Follows its plugin.');
  const refused = details.partCard(partOf(uiKit({ part: { add: ['claude_code'], not_here: { codex: CODEX_TRUST } } }), 'skills', 'ui-components'), c());
  assert.equal(refused.why, `Follows its plugin. ${CODEX_TRUST}`);
  // With a switch of its plugin: the add is first, and the switch words stay.
  const on = { ...uiKit(), by: { claude_code: 'on' }, items: { claude_code: ['cc-uk'] }, can: { add: [], off: ['claude_code'] } };
  const both = details.partCard(partOf(on, 'skills', 'ui-components'), c());
  assert.deepEqual(labels(both), [['Add to Claude Code or Codex…', true], ['Turn off for all projects…', false]]);
  assert.equal(both.why, "Follows its plugin. Its switch is ui-kit's, for the whole plugin.");
  state.project = '';
  await reset();
});

test('a command or a hook inside a plugin has no add', () => {
  for (const [key, name] of [['commands', 'ui-components'], ['hooks', 'Stop']]) {
    const part = partOf(uiKit(), key, name);
    assert.equal(details.partItem(part), null);
    assert.deepEqual(labels(details.partCard(part, c())), []);
  }
});

test('a skill named as a built-in of JavaScript, with no entry of its own, has no add', async () => {
  const kit = { ...uiKit(), inside: { ...none, skills: ['ui-components', 'constructor'] } };
  await openOn(withPlugin(kit), 'part:p9:skills:constructor');
  assert.deepEqual(panelState.current, { type: 'library', id: 'part:p9:skills:constructor' });
  assert.ok(texts(drawer).includes('constructor'));
  assert.ok(!walk(drawer).some((n) => (n.dataset.focus || '').startsWith('action:Add')));
  await reset();
});

test('a client that can take a part has a usable tick', async () => {
  const off = { ...SUPERPOWERS, id: 'p9', by: { claude_code: 'off', cursor: 'off' }, inside: { ...none, skills: ['brainstorming'] }, can: { add: [], off: [], on: ['claude_code'] },
    skills: { add: [], not_here: {}, parts: { brainstorming: { skill: 'brainstorming@superpowers@demo-market', add: ['codex', 'cursor'], not_here: {}, has: ['claude_code'] } } } };
  await openOn(withPlugin(off), 'part:p9:skills:brainstorming');
  press(node(drawer, 'action:Add to Codex or Cursor…'));
  await flush();
  assert.deepEqual(ticks(drawer), [['claude_code', true, 'Has it already'], ['codex', false, 'Not added'], ['cursor', false, 'Not added']]);
  for (const client of ['codex', 'cursor']) {
    press(node(drawer, `tick:${client}`));
    await flush();
  }
  assert.deepEqual(tray.rows.map((r) => [r.body.action, r.body.targets[0].client]), [['skill.install', 'codex'], ['skill.install', 'cursor']]);
  const rows = (item) => ticks(details.addNodes(details.partItem(partOf(item, 'skills', 'ui-components')), () => {})[1]);
  await reset();
  assert.deepEqual(rows(uiKit()), [['claude_code', false, 'Not added'], ['codex', false, 'Not added'], ['cursor', true, 'Has it already']]);
  assert.deepEqual(rows(uiKit({ part: { add: ['claude_code'], has: ['codex', 'cursor'] } })), [['claude_code', false, 'Not added'], ['codex', true, 'Has it already'], ['cursor', true, 'Has it already']]);
});

test("a part's add step closes when the project changes", async () => {
  for (const [id, label] of [[UI_ID, 'Add to Claude Code or Codex…'], ['item:p9', ADD_SKILLS]]) {
    await stepThenProject(withPlugin(uiKit()), '', 'web', id, label);
    // The new project's answer draws the card for that project; the row in the tray stays.
    await mapComes(withPlugin(uiKit({ add: ['claude_code'], not_here: { codex: CODEX_TRUST }, part: { add: ['claude_code'], not_here: { codex: CODEX_TRUST } } })));
    assert.deepEqual(panelState.current, { type: 'library', id });
    assert.ok(!node(drawer, `action:${label}`));
    assert.ok(node(drawer, `action:${label.replace(' or Codex', '')}`));
    assert.ok(texts(drawer).some((t) => t.endsWith(CODEX_TRUST)));
    assert.equal(tray.rows.length, 1);
  }
  state.project = '';
  await reset();
});

test("with a project picked a plugin's skills go into it", async () => {
  await openOn(withPlugin(uiKit()), 'item:p9', 'atlas');
  press(node(drawer, `action:${ADD_SKILLS}`));
  await flush();
  press(node(drawer, 'tick:codex'));
  await flush();
  assert.deepEqual(tray.rows.map((r) => [r.body, r.note]), [[{ action: 'plugin.skills', targets: [{ client: 'codex' }], params: { plugin: 'ui-kit@cursor-public', project: 'atlas' } }, 'Adds to atlas only.']]);
  const web = details.context(MEDIUM, 'web', 'web');
  const refused = { ...uiKit({ add: ['claude_code'], not_here: { codex: CODEX_TRUST } }), can: { add: [], not_here: { codex: CODEX_TRUST }, off: [] } };
  const card = details.pluginCard(refused, web);
  assert.deepEqual(labels(card), [['Add skills to Claude Code…', true]]);
  assert.equal(card.why.split(CODEX_TRUST).length, 2, card.why);
  assert.deepEqual(labels(details.pluginCard(uiKit({ add: [] }), web)), []);
  state.project = '';
  await reset();
});

test('a switch step stays when the project changes', async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:s1'));
  await flush();
  press(node(drawer, 'action:Turn off in some projects…'));
  await flush();
  const rows = node(drawer, 'tick:web');
  state.project = 'atlas';
  closeForProject();
  await mapComes(MEDIUM);
  assert.deepEqual(panelState.current, { type: 'library', id: 'item:s1', step: 'some' });
  assert.equal(node(drawer, 'tick:web'), rows);
  state.project = '';
  await reset();
});

test('Enter opens, Escape closes and focus returns', async () => {
  await reset();
  const box = await showMap();
  // A block is a real button: the browser presses it on Enter or Space. Nothing on the map takes
  // the key first.
  const block = node(box, 'block:item:s1');
  assert.deepEqual([block.tagName, block.type], ['BUTTON', 'button']);
  block.focus();
  let kept = false;
  const enter = { key: 'Enter', target: block, preventDefault() { kept = true; }, stopPropagation() {} };
  for (const fn of [...(block.listeners.keydown || []), ...(box.listeners.keydown || [])]) fn(enter);
  assert.equal(kept, false);
  press(block);
  await flush();
  assert.equal(isPanelOpen(), true);
  assert.ok(drawer.contains(document.activeElement));
  // Escape in Details, by panel.js's own key: the panel closes, focus goes back to the block and
  // the map lets go once the drawer has closed.
  const escape = { key: 'Escape', preventDefault() {}, shiftKey: false };
  for (const fn of document.listeners.keydown) fn(escape);
  assert.equal(isPanelOpen(), false);
  for (const { node: watched, fn } of watchers) if (watched === drawer) fn();
  await flush();
  assert.equal(document.activeElement, block);
  assert.ok(!walk(box).some((n) => /\bselected\b/.test(n.className)));
  // Escape on the map lets go of the selection and closes Details; focus stays on the map.
  press(block);
  await flush();
  block.focus();
  box.listeners.keydown.forEach((fn) => fn({ key: 'Escape' }));
  await flush();
  assert.equal(isPanelOpen(), false);
  assert.equal(document.activeElement, block);
});

test('the tray rows keep their keys', () => {
  const skill = MEDIUM.groups[1].items[0];
  assert.equal(keyFor(details.projectBody(skill, 'atlas')), 'skill:claude_code:cc-rn@atlas');
  assert.equal(details.hereBody(SUPERPOWERS, details.context(MEDIUM, 'site', 'site')), null);
  assert.deepEqual(details.hereBody(SUPERPOWERS, details.context(MEDIUM, 'atlas', 'atlas')), { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-sp' }], params: { scope: 'project', project: 'atlas', off: true } });
});

test('the tray takes a skill rule for all projects and one for a project in Claude Code', async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:s1'));
  await flush();
  press(node(drawer, 'state:claude_code:off'));
  await flush();
  press(node(drawer, 'state:codex:off'));
  await flush();
  press(node(drawer, 'action:Turn off in some projects…'));
  await flush();
  press(node(drawer, 'tick:atlas'));
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.key), ['skill:claude_code:cc-rn@', 'skill:codex:cx-rn@', 'skill:claude_code:cc-rn@atlas']);
  await cancelTray();
});

test('a skill rule is queued for its own state only', async () => {
  const rule = (params) => ({ action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-rn' }], params: { scope: 'project', project: 'atlas', ...params } });
  assert.equal(ruleState({ off: true }), 'off');
  assert.equal(ruleState({ off: false }), 'on');
  assert.equal(ruleState({ state: 'name-only', off: true }), 'name-only');
  try {
    await addToTray(rule({ state: 'name-only' }));
    assert.equal(details.queued(rule({ state: 'name-only' })), true);
    assert.equal(details.queued(rule({ state: 'off' })), false);
    assert.equal(details.queued(rule({ off: true })), false);
    assert.equal(details.queued(rule({ off: false })), false);
  } finally {
    await cancelTray();
  }
});

test('the no-switch notes say only what applies', () => {
  const skill = MEDIUM.groups[1].items[0];
  // Codex has it (a skill of all projects): its note; Cursor only through Claude Code but on: its note.
  assert.match(details.skillCard(skill, c()).why, /Codex has no switch for one project; turn it off for all projects\. Cursor has no switch to turn off one skill\. To keep its description out of the list, add disable-model-invocation: true to its SKILL\.md; then the agent uses it only when you ask\.$/);
  // Even when no project can take the rule, Codex still has no switch for one.
  const closed = details.context({ ...MEDIUM, skill_rules: { projects: {} } });
  assert.match(details.skillCard(skill, closed).why, /Codex has no switch for one project; turn it off for all projects\./);
  // Cursor off, no Codex: no notes.
  const quiet = { ...skill, by: { claude_code: 'on', cursor: 'off' }, through: {} };
  assert.doesNotMatch(details.skillCard(quiet, c()).why, /no switch/);
  // Off in Codex: no Codex note either.
  const codexOff = { ...skill, by: { claude_code: 'on', codex: 'off', cursor: 'off' }, through: {} };
  assert.doesNotMatch(details.skillCard(codexOff, c()).why, /no switch/);
});

test("an Off skill's Details say why it is off, as a plugin's do", () => {
  const reason = "Off: your organization's settings.";
  const locked = { ...MEDIUM.groups[1].items[0], by: { claude_code: 'off' }, through: {}, note: reason };
  assert.ok(details.skillCard(locked, c()).why.includes(reason));
});

test('where the project decides, only Turn off in this project… is offered', async () => {
  await reset();
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  // A plugin the project's shared settings turn on: no switch for all projects (library_map.py).
  const decided = { ...SUPERPOWERS, here: { claude_code: true }, can: { add: [], off: [] } };
  assert.deepEqual(labels(details.pluginCard(decided, atlas)), [['Turn off in this project…', false]]);
  // A project's own skill: a rule in this project, never the user's file.
  const mine = own('s9', 'site-notes', 'skill', { source: 'Only this project', by: { claude_code: 'on' }, items: { claude_code: ['cc-sn'] } });
  const card = details.skillCard(mine, atlas);
  assert.deepEqual(labels(card), [['Turn off in this project…', false]]);
  assert.deepEqual(details.skillHereBody(mine, atlas), { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-sn' }], params: { scope: 'project', project: 'atlas', off: true } });
  // Not where the project cannot take the rule, nor with no project picked.
  assert.equal(details.skillHereBody(mine, details.context(MEDIUM, 'site', 'site')), null);
  assert.equal(details.skillHereBody(mine, c()), null);
  // A skill of all projects that the project does not decide keeps its usual actions.
  assert.equal(details.skillHereBody(MEDIUM.groups[1].items[0], atlas), null);
  // Its button adds the one row.
  const button = card.actions[0].node;
  press(button);
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.key), ['skill:claude_code:cc-sn@atlas']);
  await cancelTray();
});

test('a plugin turns on again and a plugin or skill is removed, as the old Details and the × did', async () => {
  const { linkRemoval } = await import('../../src/kitden/web/static/js/library-rules.js');
  // pr-review is off in Claude Code: "Turn on for all projects…" is one plugin.enable row, the
  // switch that says its scope as "Turn off for all projects…" does.
  const off = { ...MEDIUM.groups[0].items[0], can: { add: ['codex'], off: [], on: ['claude_code'], remove: ['claude_code'] } };
  const card = details.pluginCard(off, c());
  assert.ok(card.actions.some((a) => a.label === 'Turn on for all projects…'));
  const on = details.pluginSwitches(off, c()).find((a) => a.label === 'Turn on for all projects…');
  assert.deepEqual(on.bodies, [{ action: 'plugin.enable', targets: [{ item: 'cc-pr' }], params: {} }]);
  // Under More: "Remove from Claude Code…", the same tray row as the link's ×, then "Commands…".
  assert.deepEqual(card.more.map((a) => a.label), ['Remove from Claude Code…', 'Commands…']);
  const remove = card.more[0].body;
  assert.deepEqual(remove, { action: 'plugin.remove', targets: [{ item: 'cc-pr' }], params: {} });
  const spX = linkRemoval({ ...SUPERPOWERS, can: { ...SUPERPOWERS.can, remove: ['claude_code'] } }, 'claude_code');
  const spCard = details.pluginCard({ ...SUPERPOWERS, can: { ...SUPERPOWERS.can, remove: ['claude_code'] } }, c());
  assert.equal(keyFor(spCard.more[0].body), keyFor(spX.body));
  // A plugin with nothing off and nothing to remove offers neither: only its commands.
  assert.deepEqual(details.pluginCard(SUPERPOWERS, c()).more.map((a) => a.label), ['Commands…']);
  assert.ok(!details.pluginCard(SUPERPOWERS, c()).actions.some((a) => a.label.startsWith('Turn on')));
  // A skill: Remove from the client whose own folder holds it (Cursor's ui-polish).
  const skill = own('s2', 'ui-polish', 'skill', { by: { cursor: 'on' }, items: { cursor: ['cu-ui'] }, can: { add: [], off: [], remove: ['cursor'] } });
  const skillCard = details.skillCard(skill, c());
  assert.deepEqual(skillCard.more.map((a) => [a.label, a.body.action]), [['Remove from Cursor…', 'skill.remove']]);
  assert.equal(keyFor(skillCard.more[0].body), keyFor(linkRemoval(skill, 'cursor').body));
});

test("where a project's own settings decide, Details say so and offer no Turn on or Remove", () => {
  // website's settings turn superpowers off for Claude Code (can.project, views/library_map.py).
  const decided = { ...SUPERPOWERS, by: { claude_code: 'off', cursor: 'off' }, can: { add: ['codex'], off: [], on: [], remove: [], project: ['claude_code'] } };
  const card = details.pluginCard(decided, details.context(MEDIUM, 'w', 'website'));
  assert.equal(card.after.textContent, "Claude Code's setting for this comes from website's own settings.");
  assert.ok(!card.actions.some((a) => a.label.startsWith('Turn on')));
  assert.deepEqual(card.more.map((a) => a.label), ['Commands…']);
  // A skill too; with All projects there is no such line.
  const skill = own('s9', 'api-style', 'skill', { by: { codex: 'on', cursor: 'on' }, items: { codex: ['cx'], cursor: ['cu'] }, can: { add: [], off: [], remove: [], project: ['codex', 'cursor'] } });
  // No settings file sets the skill there: it is atlas's own copy (round 5, P4).
  assert.equal(details.skillCard(skill, details.context(MEDIUM, 'a', 'atlas')).after.textContent, "Codex loads a copy from atlas. Cursor loads this from atlas.");
  assert.equal(details.pluginCard({ ...decided, can: { ...decided.can, project: [] } }, c()).after, null);
});

test('the account card says what Claude Code keeps in the account, and that it is not known', () => {
  const card = details.accountCard({ id: 'item:acc', kind: 'account', name: 'Claude account plugins and connectors', reason: 'Stored in your Claude account. Change it in the Claude app or on claude.ai.', item: { by: { claude_code: 'unknown' } } });
  assert.equal(card.title, 'Claude account plugins and connectors');
  assert.deepEqual(facts(card), [['State', 'Unknown']]);
  assert.equal(card.why, 'Stored in your Claude account. Change it in the Claude app or on claude.ai.');
  assert.equal(card.actions, undefined);
});

test("Follow all projects… takes the project's local key out, for a skill and a plugin", async () => {
  await reset();
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  // The project's local settings turn superpowers off for Claude Code (can.local, library_map.py).
  const plugin = { ...SUPERPOWERS, by: { claude_code: 'off', cursor: 'off' }, here: { claude_code: true }, can: { add: [], off: [], on: [], remove: [], project: ['claude_code'], local: ['claude_code'], shared: [] } };
  const card = details.pluginCard(plugin, atlas);
  assert.deepEqual(labels(card), [['Follow all projects…', false]]);
  assert.equal(card.after.textContent, "Claude Code's setting for this comes from atlas's local settings.");
  // Final fix wave: a rule in the repository root's file names the root's folder, not the project.
  const web = details.context(MEDIUM, 'web', 'web');
  const rooted = { ...plugin, can: { ...plugin.can, local_in: { claude_code: 'atlas' } } };
  assert.equal(details.pluginCard(rooted, web).after.textContent, "Claude Code's setting for this comes from atlas's local settings.");
  assert.deepEqual(details.sharedBody(plugin, atlas), { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-sp' }], params: { scope: 'project', project: 'atlas', off: false } });
  // Drawn: its press adds the one row and it says "In preview"; "Turn off in this project…" for
  // the same key (on and off share it) is another row, so it does not.
  const sample = { ...MEDIUM, groups: MEDIUM.groups.map((g) => ({ ...g, items: g.items.map((i) => (i.id === 'p2' ? plugin : i)) })) };
  const box = await showMap(sample, { project: 'atlas' });
  press(node(box, 'block:item:p2'));
  await flush();
  await addToTray(details.projectBody(plugin, 'atlas'));
  await flush();
  const back = node(drawer, 'action:Follow all projects…');
  assert.ok(!texts(back).includes('In preview'));
  press(back);
  await flush();
  assert.deepEqual(tray.rows.map((r) => [r.key, r.body.params.off]), [['skill:claude_code:cc-sp@atlas', false]]);
  assert.ok(texts(back).includes('In preview'));
  await reset();
  // A skill too.
  const skill = { ...MEDIUM.groups[1].items[0], by: { claude_code: 'off', codex: 'on', cursor: 'off' }, here: { claude_code: true }, can: { off: ['codex'], project: ['claude_code'], local: ['claude_code'], shared: [] } };
  assert.ok(labels(details.skillCard(skill, atlas)).some(([label]) => label === 'Follow all projects…'));
  // The project's shared, committed settings: the line says so, and nothing changes that file.
  const committed = { ...plugin, can: { ...plugin.can, local: [], shared: ['claude_code'] } };
  const shared = details.pluginCard(committed, details.context(MEDIUM, 'w', 'website'));
  assert.equal(shared.after.textContent, "Claude Code's setting for this comes from website's shared settings.");
  assert.deepEqual(labels(shared), []);
  // With All projects there is none.
  assert.equal(details.sharedBody(plugin, c()), null);
});

test('a project that already turns the skill off is Already off there and cannot be ticked', async () => {
  await reset();
  const skill = { ...MEDIUM.groups[1].items[0], off_in: ['atlas'] };
  const nodes = details.someNodes(skill, details.context(MEDIUM, '', ''), () => {});
  drawer.replaceChildren(...nodes);
  const atlas = node(drawer, 'tick:atlas');
  assert.equal(atlas.disabled, true);
  assert.ok(texts(atlas).includes('Already off there'));
  drawer.replaceChildren();
});

test('a Codex skill in one project gets Turn off this copy in Codex…', async () => {
  await reset();
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  const mine = own('s7', 'api-style', 'skill', { source: 'Only this project', by: { codex: 'on' }, items: { codex: ['cx-api'] }, can: { off: [], project: ['codex'], local: [], shared: [], copy: ['codex'] } });
  const card = details.skillCard(mine, atlas);
  assert.deepEqual(labels(card), [['Turn off this copy in Codex…', false]]);
  assert.doesNotMatch(card.why, /no switch for one project/);
  press(card.actions[0].node);
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.body), [{ action: 'skill.rule', targets: [{ client: 'codex', item: 'cx-api' }], params: { scope: 'all', off: true } }]);
  await cancelTray();
});

test("another client's project copy does not offer Turn off in this project… for Claude Code", () => {
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  // atlas has its own Codex copy; Claude Code loads the user's copy there (here is per client).
  const skill = { ...MEDIUM.groups[1].items[0], here: { claude_code: false, codex: true, cursor: false } };
  assert.equal(details.skillHereBody(skill, atlas), null);
  assert.ok(!labels(details.skillCard(skill, atlas)).some(([label]) => label === 'Turn off in this project…'));
  // Still "This project" in its one Source row: a client's state there comes from the project.
  assert.deepEqual(facts(details.skillCard(skill, atlas))[2], ['Source', 'Your skills · This project · atlas']);
  // Claude Code decided there: offered.
  const decided = { ...skill, here: { claude_code: true } };
  assert.ok(details.skillHereBody(decided, atlas));
});

test("the part card's button and the checklist's tick tell a rule's on and off apart", async () => {
  await reset();
  const atlas = details.context(MEDIUM, 'atlas', 'atlas');
  // "Follow all projects…" for superpowers waits: the same key, but off is false.
  await addToTray({ ...details.projectBody(SUPERPOWERS, 'atlas'), params: { scope: 'project', project: 'atlas', off: false } });
  const part = libraryTree(MEDIUM).blocks.find((b) => b.id === 'part:p2:skills:brainstorm');
  const button = details.partCard(part, atlas).actions.find((a) => a.label === 'Turn off in this project…').node;
  drawer.replaceChildren(button);
  await flush();
  assert.ok(!texts(button).includes('In preview'));
  press(button);
  await flush();
  assert.deepEqual(tray.rows.map((r) => r.body.params.off), [true]);
  assert.ok(texts(button).includes('In preview'));
  await cancelTray();
  // A project row is ticked only by its own off rule.
  const skill = MEDIUM.groups[1].items[0];
  await addToTray({ ...details.projectBody(skill, 'atlas'), params: { scope: 'project', project: 'atlas', off: false } });
  drawer.replaceChildren(...details.someNodes(skill, c(), () => {}));
  await flush();
  assert.equal(node(drawer, 'tick:atlas').getAttribute('aria-checked'), 'false');
  drawer.replaceChildren();
  await reset();
});

test("a project whose rule file Kitden does not write says so and offers no rule there", async () => {
  await reset();
  const answer = { ...MEDIUM, skill_rules: { projects: { atlas: 'outside', web: 'ok' }, outside: { atlas: 'repo' } } };
  const words = "Claude Code keeps this project's local settings in repo, where Kitden does not write.";
  const atlas = details.context(answer, 'atlas', 'atlas');
  // A plugin and a skill: the quiet line, and no "Turn off in this project…".
  const plugin = details.pluginCard(SUPERPOWERS, atlas);
  assert.equal(plugin.after.textContent, words);
  assert.ok(!labels(plugin).some(([label]) => label === 'Turn off in this project…'));
  const mine = own('s9', 'site-notes', 'skill', { source: 'Only this project', by: { claude_code: 'on' }, items: { claude_code: ['cc-sn'] }, can: { off: [], project: ['claude_code'], local: [], shared: [] } });
  const skill = details.skillCard(mine, atlas);
  assert.deepEqual(labels(skill), []);
  // Final fix wave: the outside line only, not also "… comes from atlas's own settings.".
  assert.equal(skill.after.textContent, words);
  // Another client whose setting the project decides keeps its own line.
  const both = { ...mine, by: { claude_code: 'on', codex: 'on' }, items: { claude_code: ['cc-sn'], codex: ['cx-sn'] }, can: { ...mine.can, project: ['claude_code', 'codex'] } };
  assert.deepEqual(details.skillCard(both, atlas).after.children.map((n) => n.textContent), ["Codex loads a copy from atlas.", words]);
  // Not in another project.
  assert.equal(details.pluginCard(SUPERPOWERS, details.context(answer, 'web', 'web')).after, null);
  // The checklist row cannot be ticked and says why.
  drawer.replaceChildren(...details.someNodes(MEDIUM.groups[1].items[0], details.context(answer, '', ''), () => {}));
  await flush();
  const row = node(drawer, 'tick:atlas');
  assert.equal(row.disabled, true);
  assert.ok(texts(row).includes(words));
  drawer.replaceChildren();
});

// Final fix wave (FR-029): "Commands…" with the other actions on a plugin and on a marketplace's caption shows
// what the developer runs, each with a Copy button; the page never runs them.
test('Commands… shows the commands to run yourself, each with Copy, and Done goes back', async () => {
  await reset();
  const copied = [];
  Object.defineProperty(globalThis, 'navigator', { value: { clipboard: { writeText: async (text) => { copied.push(text); } } }, configurable: true, writable: true });
  try {
    const box = await showMap();
    press(node(box, 'block:item:p2'));
    await flush();
    // Its only other action stands in the footer: no More to press first.
    assert.equal(node(drawer, 'more'), null);
    drawer.scrollTop = 120;
    press(node(drawer, 'action:Commands…'));
    await flush();
    // The step shows from its top, though Done, which takes focus, is at its foot.
    assert.equal(drawer.scrollTop, 0);
    assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2', step: 'commands' });
    assert.deepEqual(commandsAsked.splice(0), ['/api/commands?item=cc-sp', '/api/commands?item=cu-sp']);
    for (const words of ['Plugin · superpowers', 'Commands', 'You run these yourself. This page never runs them.', 'Claude Code', 'Cursor', 'Update in Claude Code', 'claude plugin update superpowers@demo-market', 'Cursor loads Claude Code plugins.']) assert.ok(texts(drawer).includes(words), words);
    const copy = walk(drawer).find((n) => n.tagName === 'BUTTON' && n.textContent === 'Copy');
    assert.equal(copy.getAttribute('aria-label'), 'Copy Update in Claude Code');
    press(copy);
    await flush();
    assert.deepEqual(copied, ['claude plugin update superpowers@demo-market']);
    assert.equal(copy.textContent, 'Copied');
    // Nothing went to the tray, and Done goes back to the card.
    assert.equal(tray.rows.length, 0);
    press(node(drawer, 'commands:done'));
    await flush();
    assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2' });
    // A marketplace's caption has it too, for each client's entry.
    const market = { ...MEDIUM, groups: [{ ...MEDIUM.groups[0], entries: { claude_code: 'cc-dm' } }, ...MEDIUM.groups.slice(1)] };
    const card = details.marketplaceCard(market.groups[0]);
    assert.deepEqual(card.more.map((a) => a.label), ['Commands…']);
    assert.deepEqual(details.marketplaceCard(MEDIUM.groups[0]).more, []);
    // A skill has none: Kitden knows no command for it.
    assert.equal(details.skillCard(MEDIUM.groups[1].items[0], c()).more.some((a) => a.label === 'Commands…'), false);
  } finally {
    delete globalThis.navigator;
    await reset();
  }
});

for (const outcome of ['copied', 'rejected', 'unavailable']) {
  test(`Copy announces ${outcome}, including a repeated attempt`, async (t) => {
    await reset();
    const copied = [];
    Object.defineProperty(globalThis, 'navigator', {
      value: outcome === 'unavailable' ? {} : { clipboard: { writeText: async (text) => {
        copied.push(text);
        if (outcome === 'rejected') throw new Error('Clipboard denied');
      } } }, configurable: true, writable: true,
    });
    try {
      const box = await showMap();
      press(node(box, 'block:item:p2'));
      await flush();
      press(node(drawer, 'action:Commands…'));
      await flush();
      commandsAsked.length = 0;
      const copy = walk(drawer).find((n) => n.tagName === 'BUTTON' && n.textContent === 'Copy');
      const words = outcome === 'copied' ? 'Copied' : 'Could not copy';
      t.mock.timers.enable({ apis: ['setTimeout'] });
      pages['#said'].textContent = '';
      copy.focus();
      for (let attempt = 0; attempt < 2; attempt++) {
        press(copy);
        await flush();
        assert.equal(copy.textContent, words);
        assert.equal(pages['#said'].textContent, '');
        t.mock.timers.tick(1);
        assert.equal(pages['#said'].textContent, words);
        assert.equal(document.activeElement, copy);
        assert.equal(copy.getAttribute('aria-label'), 'Copy Update in Claude Code');
      }
      assert.deepEqual(copied, outcome === 'unavailable' ? [] : Array(2).fill('claude plugin update superpowers@demo-market'));
      assert.equal(tray.rows.length, 0);
      assert.deepEqual(sent, []);
    } finally {
      t.mock.timers.reset();
      delete globalThis.navigator;
      await reset();
    }
  });
}

test('a skill offers Add to the clients that lack it, Cursor too, as a drag and the List do', () => {
  const skill = own('s5', 'brandkit', 'skill', { skill: 'brandkit@skills', by: { claude_code: 'on' }, items: { claude_code: ['cc-bk'] }, can: { add: ['codex', 'cursor'], off: ['claude_code'], rule: { claude_code: ['on', 'name-only', 'off'] }, now: { claude_code: 'on' } } });
  const card = details.skillCard(skill, c());
  assert.deepEqual(card.actions[0].label, 'Add to Codex or Cursor…');
  const nodes = details.addNodes(skill, () => {});
  assert.deepEqual(walk(nodes[1]).filter((n) => n.dataset && n.dataset.focus && n.dataset.focus.startsWith('tick:')).map((n) => n.dataset.focus), ['tick:claude_code', 'tick:codex', 'tick:cursor']);
});

test('a skill the organization locks offers no Turn off in some projects…, an unlocked one still does', () => {
  // The lock leaves no Claude Code rule that reaches it: no `can.rule` (library_map.py `_ruled`).
  const locked = own('s8', 'brandkit', 'skill', { skill: 'brandkit@skills', by: { claude_code: 'off' }, items: { claude_code: ['cc-bk'] }, note: "Off: your organization's settings.", can: { add: ['codex'], off: [], on: [], rule: {}, remove: [], now: { claude_code: 'off' } } });
  const offered = (item, ctx) => labels(details.skillCard(item, ctx)).map(([label]) => label);
  assert.deepEqual(offered(locked, c()), ['Add to Codex…']);
  assert.equal(details.offersSome(locked, c()), false);
  // A project picked: still nothing for Claude Code.
  assert.deepEqual(offered(locked, details.context(MEDIUM, 'atlas', 'atlas')), ['Add to Codex…']);
  const unlocked = { ...locked, by: { claude_code: 'on' }, note: undefined, can: { ...locked.can, off: ['claude_code'], rule: { claude_code: ['on', 'name-only', 'off'] }, now: { claude_code: 'on' } } };
  assert.ok(offered(unlocked, c()).includes('Turn off in some projects…'));
  // One the picked project's own settings decide keeps it too (no `can.rule` there).
  const decided = { ...unlocked, here: { claude_code: true }, can: { ...unlocked.can, off: [], rule: {}, project: ['claude_code'] } };
  assert.ok(offered(decided, details.context(MEDIUM, 'atlas', 'atlas')).includes('Turn off in some projects…'));
});

test("Cursor's own plugin says where it is turned off or removed, on its own Details", () => {
  const ui = plugin('p9', 'ui-kit', { by: { cursor: 'on' }, items: { cursor: ['cu-ui'] }, can: { add: [], off: [], remove: [] } });
  assert.match(details.pluginCard(ui, c()).why, /Remove it in Cursor: Customize → Plugins\.$/);
});

test('Keep this one… shows only where the server offers it, and a copy with none says why', () => {
  const copies = { cursor: { say: 'Cursor loads it twice:', list: [
    { where: '~/.cursor/skills', owner: 'cursor', remove: 'cu-duo', also: [], keep: null },
    { where: '~/.claude/skills', owner: 'claude_code', remove: 'cc-duo', also: ['claude_code'], keep: ['cu-duo'] },
  ] } };
  const duo = own('s6', 'duo', 'skill', { by: { claude_code: 'on', cursor: 'on' }, items: { claude_code: ['cc-duo'], cursor: ['cu-duo'] }, copies });
  const list = details.skillCard(duo, c()).copies;
  assert.deepEqual(walk(list).filter((n) => /^keep:/.test(n.dataset.focus || '')).map((n) => n.dataset.focus), ['keep:cursor:1']);
  const trio = own('s7', 'trio', 'skill', { by: { cursor: 'on' }, items: { cursor: ['cu-trio'] }, copies: { cursor: { ...copies.cursor, list: copies.cursor.list.map((one) => ({ ...one, keep: null })), why: 'Cursor also reads them.' } } });
  const box = details.skillCard(trio, c()).copies;
  assert.equal(walk(box).filter((n) => /^keep:/.test(n.dataset.focus || '')).length, 0);
  assert.ok(texts(box).includes('Cursor also reads them.'));
  // A plugin's copy says so; with no keep, no button and no reason line.
  const bs = own('s8', 'brainstorming', 'skill', { by: { claude_code: 'on' }, items: { claude_code: ['cc-bs'] }, copies: { claude_code: { say: 'Claude Code loads it twice:', list: [
    { where: '~/.claude/plugins/cache/m/superpowers/7.0.0/skills', owner: 'plugin', remove: null, also: [], keep: null },
    { where: '~/.claude/skills', owner: 'claude_code', remove: 'cc-bs', also: ['cursor'], keep: null },
  ] } } });
  const plain = details.skillCard(bs, c()).copies;
  assert.equal(walk(plain).filter((n) => /^keep:/.test(n.dataset.focus || '')).length, 0);
  assert.ok(texts(plain).includes("~/.claude/plugins/cache/m/superpowers/7.0.0/skills · a plugin's"));
  assert.ok(texts(plain).includes("~/.claude/skills · Claude Code's own"));
});

test("with a project picked, a project's copy is named as that project's, and one line says where to remove the shared copy", () => {
  // px: Codex loads ~/.agents/skills and atlas's own copy; atlas picked offers no Remove (round 4, N7).
  const list = [
    { where: '~/.agents/skills', owner: 'codex', project: null, remove: 'cx-user', also: ['cursor'], keep: null },
    { where: '~/work/atlas/.agents/skills', owner: 'codex', project: 'atlas', remove: 'cx-atlas', also: ['cursor'], keep: null },
  ];
  const px = own('s10', 'px', 'skill', { by: { codex: 'on' }, items: { codex: ['cx-user', 'cx-atlas'] }, can: { off: [], remove: [], project: ['codex'] }, copies: { codex: { say: 'Codex loads it twice:', list } } });
  const box = details.skillCard(px, details.context(MEDIUM, 'a', 'atlas')).copies;
  assert.ok(texts(box).includes("~/work/atlas/.agents/skills · atlas's own"));
  assert.ok(texts(box).includes(details.PICK_ALL_TO_REMOVE));
  // With All projects, or where Details offer a Remove, the line is not said.
  assert.ok(!texts(details.skillCard(px, c()).copies).includes(details.PICK_ALL_TO_REMOVE));
  const removable = { ...px, can: { ...px.can, remove: ['codex'] } };
  assert.ok(!texts(details.skillCard(removable, details.context(MEDIUM, 'a', 'atlas')).copies).includes(details.PICK_ALL_TO_REMOVE));
});

// What a card warns about: s1 loads three times in Cursor, s2 needs a review in Codex.
const THREE = { say: 'Cursor loads it 3 times:', list: [{ where: '~/.cursor/skills', owner: 'cursor' }, { where: '~/.claude/skills', owner: 'claude_code' }, { where: '~/.agents/skills', owner: 'codex' }] };
const NOT_SAME = 'Same name, another source.';
const COPIED_SKILL = own('s1', 'release-notes', 'skill', { by: { cursor: 'on' }, items: { cursor: ['cu-rn'] }, copies: { cursor: THREE } });
const REVIEWED = own('s2', 'ui-polish', 'skill', { by: { cursor: 'on', codex: 'on' }, items: { cursor: ['cu-ui'], codex: ['cx-ui'] }, review: { codex: NOT_SAME } });

test('a card says what it warns about in one callout, with its copies right under it', () => {
  const warning = (fields) => details.skillCard({ ...COPIED_SKILL, copies: undefined, ...fields }, c()).warning;
  assert.equal(details.skillCard(COPIED_SKILL, c()).warning, 'Cursor loads it 3 times');
  assert.equal(details.skillCard(REVIEWED, c()).warning, NOT_SAME);
  assert.equal(warning({ copies: { cursor: THREE }, review: { codex: NOT_SAME } }), `Cursor loads it 3 times. ${NOT_SAME}`);
  // One reason in two clients is said once.
  assert.equal(warning({ review: { codex: NOT_SAME, cursor: NOT_SAME } }), NOT_SAME);
  assert.equal(warning({}), null);
  assert.equal(details.pluginCard(SUPERPOWERS, c()).warning, null);
  assert.equal(details.pluginCard({ ...SUPERPOWERS, copies: { cursor: THREE } }, c()).warning, 'Cursor loads it 3 times');

  const body = detailsCard(details.skillCard(COPIED_SKILL, c()))[1];
  assert.deepEqual(body.children.slice(0, 3).map((n) => n.className), ['callout', 'copies', 'facts']);
  // One client's copies need no head: the callout says it. Two clients' lists each have theirs.
  assert.ok(!texts(body).includes('Cursor loads it 3 times:'));
  const two = texts(details.skillCard({ ...COPIED_SKILL, copies: { cursor: THREE, claude_code: { say: 'Claude Code loads it twice:', list: THREE.list.slice(0, 2) } } }, c()).copies);
  assert.ok(two.includes('Cursor loads it 3 times:') && two.includes('Claude Code loads it twice:'));
});

test('State names the client that needs a review, with the amber lamp', () => {
  const stateOf = (item) => { const row = details.skillCard(item, c()).facts.find((f) => f.label === 'State'); return [row.text, row.value.children[0].className]; };
  assert.deepEqual(stateOf(REVIEWED), ['On in Cursor · Needs review in Codex', 'lamp warn']);
  assert.deepEqual(stateOf({ ...REVIEWED, review: { codex: NOT_SAME, cursor: NOT_SAME } }), ['Needs review in Codex, Cursor', 'lamp warn']);
  // Copies alone leave State as it is.
  assert.deepEqual(stateOf(COPIED_SKILL), ['On', 'lamp on']);
});

test('a client that only needs a review is in the review words and nowhere else', () => {
  const aaa = { ...REVIEWED, name: 'aaa', review: { claude_code: NOT_SAME }, can: { off: ['codex'], rule: { codex: ['on', 'off'] }, now: { codex: 'on' } } };
  const card = details.skillCard(aaa, c());
  assert.equal(card.facts.find((f) => f.label === 'State').text, 'On in Codex, Cursor · Needs review in Claude Code');
  const clients = card.facts.find((f) => f.label === 'Clients');
  assert.equal(clients.text, '2 clients');
  assert.deepEqual(walk(clients.value).map((n) => n.title).filter(Boolean), ['Codex', 'Cursor']);
  // One switch, Codex's.
  assert.deepEqual([card.list.className, card.list.children.length], ['skill-switches', 1]);
  assert.match(texts(card.list).join(' '), /Codex · all projects/);
  // On the map: a line from Codex and one from Cursor.
  const model = libraryTree({ ...MEDIUM, groups: [{ ...MEDIUM.groups[1], items: [aaa] }] });
  assert.deepEqual(model.links.map((l) => l.from).sort(), ['client:codex', 'client:cursor']);
});

// Tasks in a skill's Details ---------------------------------------------------------------------

const { fixedTasks, taskFixes, TASK_FIXES_KEY } = await import('../../src/kitden/web/static/js/library-tasks.js');

// The List's rows (views/library.py library_list): a skill's id is the server's row key, a hash.
const ID = { plan: '0a1b2c3d4e5f6071', creator: '0a1b2c3d4e5f6072', twin: '0a1b2c3d4e5f6073', other: '0a1b2c3d4e5f6074' };
const listCell = (state) => ({ state, where: null, origin: null, route: null, stale_at: null, items: [], word: null, add: null, reason: null });
const entry = (id, name, tasks, fields = {}) => ({ id, kind: 'skill', name, source: 'Your skills', same_name: false, lookup: name, flags: [], count: null, cells: { claude_code: listCell('on') }, tasks, ...fields });
const listOf = (...items) => ({ columns: [{ id: 'claude_code', name: 'Claude Code', mark: 'claude', hidden: false, note: null }], attention: 0, notes: [], groups: [{ key: 'skills', name: 'Your skills', icon: 'user-round', kind: 'skills', items }] });
const TASKS_LIST = listOf(entry(ID.plan, 'test-plan', ['testing']), entry(ID.creator, 'skill-creator', []));
// A browser's storage, kept in a Map; `denied` throws on every write, as a blocked one does.
function storage(text = null, { denied = false } = {}) {
  const kept = new Map(text === null ? [] : [[TASK_FIXES_KEY, text]]);
  return { kept, getItem: (key) => (kept.has(key) ? kept.get(key) : null), setItem: (key, value) => { if (denied) throw new Error('denied'); kept.set(key, String(value)); } };
}
const pageStorage = globalThis.localStorage;
// The List read for All projects, as the Library page has it before Details open.
async function readList(list = TASKS_LIST, kept = storage(), project = '') {
  globalThis.localStorage = kept;
  listAnswer = list;
  Object.assign(state, { view: 'library', mode: 'list', kind: 'plugin', show: 'mine', attention: false, q: '', project, selected: null });
  now += 5;
  freshness.reloadStartedAt = performance.now();
  await loadLibrary();
  return kept;
}
const taskButtons = (box) => walk(box).filter((n) => n.tagName === 'BUTTON');
const pressed = (box) => taskButtons(box).filter((n) => n.getAttribute('aria-pressed') === 'true').map((n) => n.textContent);
const useAutomatic = (box) => taskButtons(box).find((n) => n.textContent === 'Use automatic');
async function tap(box, label) {
  press(taskButtons(box).find((n) => n.textContent === label));
  await flush();
}
const stored = (kept) => JSON.parse(kept.kept.get(TASK_FIXES_KEY)).skills;

test("a skill's Tasks show the automatic result: its tasks, or Other with none", async () => {
  try {
    await readList();
    const box = details.tasksNode(`item:${ID.plan}`);
    assert.equal(walk(box).find((n) => n.getAttribute('role') === 'group').getAttribute('aria-label'), 'Tasks');
    assert.deepEqual(taskButtons(box).map((n) => n.textContent), ['UI & design', 'Code review', 'Testing', 'Docs', 'Automation', 'Other', 'Use automatic']);
    assert.deepEqual(pressed(box), ['Testing']);
    assert.equal(useAutomatic(box).hidden, true);
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.creator}`)), ['Other']);
    // Not a skill of the List: no Tasks.
    assert.equal(details.tasksNode('item:p2'), null);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

test("a skill's Details have Tasks; a plugin's have none", async () => {
  try {
    await readList();
    const sample = { ...MEDIUM, groups: [MEDIUM.groups[0], { ...MEDIUM.groups[1], items: [own(ID.plan, 'test-plan', 'skill', { by: { claude_code: 'on' }, items: { claude_code: ['cc-tp'] } })] }] };
    await showMap(sample);
    state.mode = 'list';
    libraryDetails(`item:${ID.plan}`);
    await flush();
    assert.ok(walk(drawer).some((n) => n.getAttribute('aria-label') === 'Tasks'));
    libraryDetails('item:p2');
    await flush();
    assert.ok(!walk(drawer).some((n) => n.getAttribute('aria-label') === 'Tasks'));
  } finally {
    await reset();
    globalThis.localStorage = pageStorage;
  }
});

// On the Map a skill's Details have Tasks too, from the List's plain rows the map's filter reads,
// so a correction works without the List. The Kit stays the List's.
test("a skill's Details on the Map have Tasks, and no Kit", async () => {
  try {
    await readList();
    const sample = { ...MEDIUM, groups: [MEDIUM.groups[0], { ...MEDIUM.groups[1], items: [own(ID.plan, 'test-plan', 'skill', { by: { claude_code: 'on' }, items: { claude_code: ['cc-tp'] } })] }] };
    await showMap(sample);
    assert.equal(state.mode, 'map');
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.plan}`)), ['Testing']);
    libraryDetails(`item:${ID.plan}`);
    await flush();
    assert.ok(walk(drawer).some((n) => n.textContent === 'test-plan'));
    assert.ok(walk(drawer).some((n) => n.getAttribute('aria-label') === 'Tasks'));
    assert.ok(!texts(drawer).includes('Kit'));
  } finally {
    await reset();
    globalThis.localStorage = pageStorage;
  }
});

// The map's filter by kind of work, with Details and a narrow window.
const { setRenderer } = await import('../../src/kitden/web/static/js/store.js');
const cards = (box) => walk(box).map((n) => n.dataset.focus || '').filter((key) => key.startsWith('block:item:')).map((key) => key.slice(6)).sort();
// The funnel in the search box, its menu's rows ("Testing 1"), and the chip of the kind on.
const funnel = () => node(searchBox, 'filter:kind');
const chipWords = () => { const chip = walk(searchBox).find((n) => n.classList.contains('filter-chip')); return chip ? chip.children[0].textContent : ''; };
const menuList = () => funnel().parentNode.children.at(-1).children.at(-1);
const rowWords = (option) => walk(option).filter((n) => ['where-label', 'where-count'].some((c) => n.classList.contains(c))).map((n) => n.textContent).join(' ');
async function openFunnel() {
  if (funnel().getAttribute('aria-expanded') !== 'true') press(funnel());
  await flush();
  return menuList().children.filter((n) => n.getAttribute('role') === 'option');
}
async function kinds() {
  if (!funnel()) return [];
  const rows = (await openFunnel()).map(rowWords);
  for (const fn of menuList().listeners.keydown) fn({ key: 'Escape', preventDefault() {}, stopPropagation() {} });
  await flush();
  return rows;
}
async function pressKind(label) {
  const option = (await openFunnel()).find((n) => rowWords(n).startsWith(`${label} `));
  press(option);
  await flush();
}
const TWO_SKILLS = { ...MEDIUM, groups: [MEDIUM.groups[0], { ...MEDIUM.groups[1], items: [
  own(ID.plan, 'test-plan', 'skill', { by: { claude_code: 'on' }, items: { claude_code: ['cc-tp'] } }),
  own(ID.creator, 'skill-creator', 'skill', { by: { claude_code: 'on' }, items: { claude_code: ['cc-sc'] } }),
] }] };

// Review Focus 2.
test('on the Map a correction in Tasks moves a card in or out of the filter and redraws the row', async () => {
  setRenderer(() => { main.replaceChildren(); renderLibrary(main, { again: true }); });
  try {
    await readList();
    await showMap(TWO_SKILLS);
    assert.deepEqual(await kinds(), ['Testing 1', 'Other 1']);
    await pressKind('Testing');
    assert.deepEqual(cards(map()), [`item:${ID.plan}`]);
    // skill-creator is in Other: Testing moves its card in, Docs gives the menu its row.
    const box = details.tasksNode(`item:${ID.creator}`);
    await tap(box, 'Testing');
    assert.deepEqual(cards(map()), [`item:${ID.creator}`, `item:${ID.plan}`].sort());
    await tap(box, 'Docs');
    assert.deepEqual(await kinds(), ['Testing 2', 'Docs 1']);
    assert.equal(chipWords(), 'Testing');
    // Use automatic takes it out again, and the Docs row goes.
    await tap(box, 'Use automatic');
    assert.deepEqual(cards(map()), [`item:${ID.plan}`]);
    assert.deepEqual(await kinds(), ['Testing 1', 'Other 1']);
  } finally {
    setRenderer(() => {});
    state.task = '';
    await reset();
    globalThis.localStorage = pageStorage;
  }
});

test('a card open in Details that a correction takes out of the filter is let go and Details close', async () => {
  setRenderer(() => { main.replaceChildren(); renderLibrary(main, { again: true }); });
  try {
    await readList(listOf(entry(ID.plan, 'test-plan', ['testing']), entry(ID.creator, 'skill-creator', ['testing'])));
    await showMap(TWO_SKILLS);
    await pressKind('Testing');
    press(node(map(), `block:item:${ID.creator}`));
    await flush();
    assert.deepEqual(panelState.current, { type: 'library', id: `item:${ID.creator}` });
    await tap(walk(drawer).find((n) => n.getAttribute('aria-label') === 'Tasks'), 'Other');
    assert.deepEqual(cards(map()), [`item:${ID.plan}`]);
    assert.equal(isPanelOpen(), false);
    assert.equal(state.task, 'testing');
    // Focus does not fall to the page: it goes to the funnel.
    assert.equal(document.activeElement, funnel());
  } finally {
    setRenderer(() => {});
    state.task = '';
    await reset();
    globalThis.localStorage = pageStorage;
  }
});

test('Map | List: the List keeps its own Task menu, the address loses task=, and the Map comes back with no filter', async () => {
  try {
    await readList();
    const box = await showMap(TWO_SKILLS);
    await pressKind('Testing');
    assert.ok(hashFor(state).includes('task=testing'));
    await switchToList(box);
    assert.equal(state.task, '');
    assert.ok(!hashFor(state).includes('task='));
    // The List's Task menu is on its own choice, All items: its button says Task.
    assert.ok(texts(node(main, 'filter:task')).includes('Task'));
    assert.equal(funnel(), null);
    press(node(main, 'view:map'));
    await flush();
    assert.equal(state.mode, 'map');
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.deepEqual(await kinds(), ['Testing 1', 'Other 1']);
    assert.equal(chipWords(), '');
    assert.equal(funnel().classList.contains('chosen'), false);
    assert.deepEqual(cards(map()), [`item:${ID.plan}`, `item:${ID.creator}`, 'item:p1', 'item:p2']);
  } finally {
    state.task = '';
    await reset();
    globalThis.localStorage = pageStorage;
  }
});

test('a choice replaces the automatic tasks, and Other is exclusive both ways', async () => {
  try {
    const kept = await readList();
    const box = details.tasksNode(`item:${ID.plan}`);
    await tap(box, 'Docs');
    assert.deepEqual(pressed(box), ['Testing', 'Docs']);
    assert.deepEqual(stored(kept), { [ID.plan]: ['testing', 'docs'] });
    assert.equal(useAutomatic(box).hidden, false);
    // Other clears the tasks; a task clears Other.
    await tap(box, 'Other');
    assert.deepEqual(pressed(box), ['Other']);
    assert.deepEqual(stored(kept), { [ID.plan]: [] });
    await tap(box, 'Automation');
    assert.deepEqual(pressed(box), ['Automation']);
    // The last task taken off leaves Other.
    await tap(box, 'Automation');
    assert.deepEqual(pressed(box), ['Other']);
    // The List's filter takes the choice over the server's tasks.
    const tasksOf = fixedTasks(TASKS_LIST);
    assert.deepEqual(tasksOf(TASKS_LIST.groups[0].items[0]), []);
    assert.deepEqual(tasksOf(TASKS_LIST.groups[0].items[1]), []);
    // Drawn again, the Details show the choice.
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.plan}`)), ['Other']);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

test('Use automatic brings the automatic tasks back and takes the entry out of storage', async () => {
  try {
    const kept = await readList(TASKS_LIST, storage(JSON.stringify({ v: 1, skills: { [ID.plan]: ['docs'], [ID.other]: ['testing'] } })));
    const box = details.tasksNode(`item:${ID.plan}`);
    assert.deepEqual(pressed(box), ['Docs']);
    await tap(box, 'Use automatic');
    assert.deepEqual(pressed(box), ['Testing']);
    assert.equal(useAutomatic(box).hidden, true);
    // Another skill's correction stays.
    assert.deepEqual(stored(kept), { [ID.other]: ['testing'] });
    // Focus goes to the first task, as Use automatic hides.
    assert.equal(document.activeElement, taskButtons(box)[0]);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

test('storage that refuses a write keeps the correction for this tab', async () => {
  try {
    const kept = await readList(TASKS_LIST, storage(null, { denied: true }));
    await tap(details.tasksNode(`item:${ID.plan}`), 'Docs');
    assert.equal(kept.kept.size, 0);
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.plan}`)), ['Testing', 'Docs']);
    assert.deepEqual(taskFixes(kept), { [ID.plan]: ['testing', 'docs'] });
    // A page with no storage at all keeps it the same way.
    await readList(TASKS_LIST, null);
    await tap(details.tasksNode(`item:${ID.creator}`), 'Docs');
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.creator}`)), ['Docs']);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

test('a damaged value, another version and unknown task ids are left out, never thrown on', () => {
  const read = (text) => taskFixes(storage(text));
  assert.deepEqual(read(null), {});
  assert.deepEqual(read('not json'), {});
  assert.deepEqual(read('[]'), {});
  assert.deepEqual(read('null'), {});
  assert.deepEqual(read(JSON.stringify({ v: 2, skills: { [ID.plan]: ['docs'] } })), {});
  assert.deepEqual(read(JSON.stringify({ skills: { [ID.plan]: ['docs'] } })), {});
  assert.deepEqual(read(JSON.stringify({ v: 1, skills: [] })), {});
  assert.deepEqual(read(JSON.stringify({ v: 1, skills: { [ID.plan]: 'docs' } })), {});
  // Unknown ids go; a list of only unknown ids says nothing; a key that is not a row key goes.
  const mixed = { [ID.plan]: ['docs', 'nope', 7], [ID.creator]: ['nope'], [ID.other]: [], 'test-plan': ['docs'], '/home/u/.claude/skills/x': ['docs'] };
  assert.deepEqual(read(JSON.stringify({ v: 1, skills: mixed })), { [ID.plan]: ['docs'], [ID.other]: [] });
  // A store that throws on reading is an empty one.
  assert.deepEqual(taskFixes({ getItem() { throw new Error('denied'); }, setItem() {} }), {});
});

test("a skill Kitden cannot tell from another of its name keeps its automatic tasks and says why", async () => {
  try {
    const unsure = listOf(
      entry(ID.plan, 'test-plan', ['testing'], { same_name: true }),
      entry(ID.creator, 'skill-creator', [], { cells: { claude_code: listCell('review') } }),
      entry(ID.twin, 'webapp-testing', ['testing']),
    );
    unsure.groups.push({ key: 'project', name: 'Only this project', icon: 'folder', kind: 'project', items: [entry(ID.twin, 'webapp-testing', ['testing'])] });
    const kept = await readList(unsure, storage(JSON.stringify({ v: 1, skills: { [ID.plan]: ['docs'], [ID.creator]: ['docs'], [ID.twin]: ['docs'] } })));
    for (const [id, shown] of [[ID.plan, 'Testing'], [ID.creator, 'Other'], [ID.twin, 'Testing']]) {
      const box = details.tasksNode(`item:${id}`);
      assert.deepEqual(taskButtons(box), []);
      assert.deepEqual(texts(box), ['Tasks', shown, 'Automatic: another skill has this name.']);
    }
    // The stored correction is not used for them.
    const tasksOf = fixedTasks(unsure);
    assert.deepEqual(unsure.groups.flatMap((g) => g.items).map(tasksOf), [['testing'], [], ['testing'], ['testing']]);
    assert.ok(kept.kept.get(TASK_FIXES_KEY).includes(ID.plan));
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

test("storage holds only the skill's row key and task ids, never its name or a path", async () => {
  try {
    const kept = await readList(listOf(entry(ID.plan, 'test-plan', ['testing']), entry('test-plan-by-name', 'test-plan-by-name', ['testing'])));
    await tap(details.tasksNode(`item:${ID.plan}`), 'Docs');
    assert.equal(kept.kept.get(TASK_FIXES_KEY), `{"v":1,"skills":{"${ID.plan}":["testing","docs"]}}`);
    // An id that is not the server's row key is never stored: no correction there.
    assert.deepEqual(taskButtons(details.tasksNode('item:test-plan-by-name')), []);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

// A project's own skill (the group "Only this project", views/library_map.py PROJECT): the same
// row key as another project's skill of that name, or the user's.
const projectList = (...items) => ({ ...listOf(), groups: [{ key: 'project', name: 'Only this project', icon: 'folder', kind: 'project', items }] });
const DEPLOY = projectList(entry(ID.plan, 'test-plan', ['testing']));

test("a personal skill's correction does not move a project's own skill of that name", async () => {
  try {
    const kept = storage(JSON.stringify({ v: 1, skills: { [ID.plan]: ['docs'] } }));
    await readList(DEPLOY, kept, 'atlas');
    const box = details.tasksNode(`item:${ID.plan}`);
    assert.deepEqual(pressed(box), ['Testing']);
    assert.equal(useAutomatic(box).hidden, true);
    assert.deepEqual(DEPLOY.groups[0].items.map(fixedTasks(DEPLOY, 'atlas')), [['testing']]);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

test("a project's own skill keeps its correction in that project only, after a redraw and a reload", async () => {
  try {
    const kept = await readList(DEPLOY, storage(), 'atlas');
    await tap(details.tasksNode(`item:${ID.plan}`), 'Docs');
    const text = kept.kept.get(TASK_FIXES_KEY);
    // A key of the project and the skill together, made in the browser: no name, path, project
    // id or the row key itself.
    for (const word of ['test-plan', '/', 'atlas', ID.plan]) assert.ok(!text.includes(word), word);
    assert.match(text, /^\{"v":1,"skills":\{"[0-9a-f]{16}":\["testing","docs"\]\}\}$/);
    // Another project's own skill of that name: automatic, nothing to undo.
    await readList(DEPLOY, kept, 'web');
    const there = details.tasksNode(`item:${ID.plan}`);
    assert.deepEqual(pressed(there), ['Testing']);
    assert.equal(useAutomatic(there).hidden, true);
    assert.deepEqual(DEPLOY.groups[0].items.map(fixedTasks(DEPLOY, 'web')), [['testing']]);
    // Back in atlas, drawn again, and with the value read afresh from storage.
    await readList(DEPLOY, kept, 'atlas');
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.plan}`)), ['Testing', 'Docs']);
    await readList(DEPLOY, storage(text), 'atlas');
    assert.deepEqual(pressed(details.tasksNode(`item:${ID.plan}`)), ['Testing', 'Docs']);
    assert.deepEqual(DEPLOY.groups[0].items.map(fixedTasks(DEPLOY, 'atlas')), [['testing', 'docs']]);
    // The user's own skill of that name stays as the server says.
    assert.deepEqual(TASKS_LIST.groups[0].items.map(fixedTasks(TASKS_LIST, '')), [['testing'], []]);
  } finally {
    globalThis.localStorage = pageStorage;
  }
});

// Two clients compared on the map (library-compare.js): Details show the pair, with up to three
// counts, while no card is open.
const { differing } = await import('../../src/kitden/web/static/js/library-compare.js');
const textOf = (title) => title.map((part) => part.textContent || texts(part).at(-1)).join('');
const pairCell = (s) => ({ state: s });
// A pair's answer from the cells of each item: [id, Claude Code's state, Codex's state, more fields].
const pairAnswer = (rows) => ({ groups: [{ items: rows.map(([id, cc, cx, more]) => ({ id, cells: { claude_code: pairCell(cc), codex: pairCell(cx) }, ...more })) }] });
const PAIR_IDS = ['client:claude_code', 'client:codex'];
function pairOf(rows) {
  const model = { blocks: rows.map(([id]) => ({ id: `item:${id}`, item: { id } })), links: [] };
  return { pair: PAIR_IDS, diff: differing(pairAnswer(rows), PAIR_IDS), model };
}
// Claude Code and Codex; 3 only in the first, 2 only in the second, 1 other.
const PAIR = pairOf([['a', 'on', 'none'], ['b', 'on', 'none'], ['c', 'on', 'via'], ['d', 'none', 'on'], ['e', 'none', 'on'], ['f', 'off', 'none']]);
const factPairs = (card) => card.facts.map((f) => [f.label, f.value]);

test('two compared clients have one card with up to three counts', () => {
  const card = details.pairCard(PAIR);
  assert.equal(card.kind, 'Comparison');
  assert.equal(textOf(card.title), 'Claude Code ↔ Codex');
  assert.equal(card.title[1].className, 'arrow');
  assert.deepEqual(card.facts.map((f) => [f.label, f.value]), [['Only in Claude Code', '3'], ['Only in Codex', '2'], ['Other differences', '1']]);
  assert.deepEqual(card.actions, []);
  assert.deepEqual([card.more, card.why], [undefined, null]);
  assert.equal(card.title[0].className, 'mirror-client');
  assert.equal(card.title[2].className, 'mirror-client');
});

test('a count of 0 is left out, all 0 says Nothing differs, and no answer yet has no counts', () => {
  assert.deepEqual(factPairs(details.pairCard(pairOf([['a', 'none', 'on'], ['b', 'unknown', 'on']]))), [['Only in Codex', '1'], ['Other differences', '1']]);
  const nothing = details.pairCard(pairOf([]));
  assert.deepEqual([nothing.facts, nothing.why], [[], 'Nothing differs.']);
  const reading = details.pairCard({ ...PAIR, diff: null });
  assert.equal(textOf(reading.title), 'Claude Code ↔ Codex');
  assert.deepEqual([reading.facts, reading.why], [[], null]);
});

// The map with the clients read; the pair's answer waits until the test gives it. `compare`: the
// address names a pair from the start.
async function comparingMap(fn, { sample = MEDIUM, project = '', compare = '' } = {}) {
  const plain = globalThis.fetch;
  const waiting = [];
  const was = data.clients;
  globalThis.fetch = (url, init) => (url.startsWith('/api/library-list') ? new Promise((done) => waiting.push(done)) : plain(url, init));
  data.clients = MEDIUM.clients;
  now += 5;
  freshness.reloadStartedAt = performance.now();
  try {
    await reset();
    state.compare = compare;
    const box = await showMap(sample, { project });
    const pressOn = async (id) => { press(node(box, `block:${id}`)); await flush(); };
    const answer = async (rows) => { waiting.shift()({ ok: true, status: 200, json: async () => pairAnswer(rows) }); await flush(); };
    const fail = async () => { waiting.shift()({ ok: false, status: 500, json: async () => ({}) }); await flush(); };
    // A key on the map goes on to the page, as the browser sends it, unless the map stops it.
    const escapeOnMap = async () => {
      let stopped = false;
      const event = { key: 'Escape', shiftKey: false, preventDefault() {}, stopPropagation() { stopped = true; } };
      for (const fn of box.listeners.keydown) fn(event);
      if (!stopped) for (const fn of document.listeners.keydown) fn(event);
      await flush();
    };
    const closed = async () => { for (const { node: watched, fn } of watchers) if (watched === drawer) fn(); await flush(); };
    const close = async () => { press(walk(drawer).find((n) => n.tagName === 'BUTTON' && n.textContent === 'Close')); await flush(); await closed(); };
    await fn({ box, pressOn, answer, fail, escapeOnMap, close });
  } finally {
    globalThis.fetch = plain;
    data.clients = was;
    // Closing the pair's Details lets the pair go, and the map draws again with motion: the flush
    // ends that motion here. Without it the motion waits on the test's clock and the run never ends.
    if (isPanelOpen()) closePanel({ instant: true, focus: false });
    await flush();
    delete data.errors.libraryMap;
    delete data.errorScope.libraryMap;
    data.scope.libraryMap = '';
    Object.assign(state, { project: '', compare: '', selected: null });
  }
}
const drawerFacts = () => walk(drawer).filter((n) => n.tagName === 'DT' || n.tagName === 'DD').map((n) => n.textContent);
const PAIR_ROWS = [['p2', 'on', 'none'], ['p1', 'off', 'none']];

test('a second client pressed opens the pair in Details, and its counts once the answer comes', async () => {
  await comparingMap(async ({ pressOn, answer, escapeOnMap }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    assert.ok(texts(drawer).includes('Comparison'));
    assert.ok(texts(drawer).includes(' ↔ '));
    assert.deepEqual(drawerFacts(), []);
    const status = () => walk(drawer).find((n) => n.getAttribute('role') === 'status');
    assert.ok(texts(status()).includes('Comparing plugins and skills…'));
    assert.equal(walk(drawer).filter((n) => n.className === 'sk').length, 6);
    await answer(PAIR_ROWS);
    assert.equal(status(), undefined);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    assert.deepEqual(drawerFacts(), ['Only in Claude Code', '1', 'Other differences', '1']);
    // The pair let go: nothing is selected, and Details close.
    await escapeOnMap();
    assert.deepEqual([isPanelOpen(), state.compare], [false, '']);
    assert.equal(state.selected, null);
  });
});

test('one Escape is one step back: the card inside a pair, then the pair', async () => {
  await comparingMap(async ({ pressOn, answer, escapeOnMap }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    await pressOn('item:p2');
    assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2' });
    await escapeOnMap();
    assert.equal(isPanelOpen(), true);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    assert.equal(state.compare, 'claude_code,codex');
    // "pair" is never a selection, nor in the address.
    assert.notEqual(state.selected, 'pair');
    assert.ok(!hashFor(state).includes('pair'));
    await escapeOnMap();
    assert.deepEqual([isPanelOpen(), state.compare], [false, '']);
  });
});

test("Close on a card inside a pair shows the pair's card again; Close on the pair's card lets the pair go", async () => {
  await comparingMap(async ({ pressOn, answer, close }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    await pressOn('item:p2');
    await close();
    assert.equal(isPanelOpen(), true);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    assert.equal(state.compare, 'claude_code,codex');
    await close();
    assert.deepEqual([isPanelOpen(), state.compare], [false, '']);
  });
});

test("another project keeps the pair's Details: no counts while its answer is read, then its own", async () => {
  await comparingMap(async ({ pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    try {
      state.project = 'atlas';
      closeForProject();
      data.scope.libraryMap = 'atlas';
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
      assert.deepEqual(drawerFacts(), []);
      await answer([['p2', 'on', 'none']]);
      assert.deepEqual(drawerFacts(), ['Only in Claude Code', '1']);
    } finally {
      state.project = '';
      data.scope.libraryMap = '';
    }
  });
});

// What a pair's Details offer: its gaps' plus buttons, and Preview.
const gapKeys = () => walk(drawer).map((n) => n.dataset.focus || '').filter((key) => key.startsWith('mirror:')).map((key) => key.slice(7));
const previewIn = (box) => walk(box).find((n) => n.tagName === 'BUTTON' && /^Preview/.test(n.textContent)) || null;
const COMPARING = 'Comparing plugins and skills…';
const MAP_UNREAD = 'Could not load the library map.';
const mirrorTo = (to, key) => ({ mirror: { key, to } });
const BOTH = [{ client: 'claude_code' }, { client: 'codex' }];
// superpowers goes to Codex for all projects only; atlas takes brandkit, and web a skill for Claude Code.
const GAP_MAP = answerWith({}, brandkit({}), own('s6', 'docker-expert', 'skill', { by: { codex: 'on' }, items: { codex: ['cx-de'] } }));
const GAPS = {
  '': [['p2', 'on', 'none', mirrorTo('codex', 'sp:codex')]],
  atlas: [['p2', 'on', 'none', { mirror_held: CODEX_PLUGINS }], ['s5', 'on', 'none', mirrorTo('codex', 'bk:codex')]],
  web: [['p2', 'on', 'none', { mirror_held: CODEX_PLUGINS }], ['s6', 'none', 'on', mirrorTo('claude_code', 'de:claude_code')]],
};
const alignsSent = () => sent.flatMap(({ body }) => body.requests || []).filter((r) => r.kind === 'project.align').map(({ targets, params }) => ({ targets, params }));
// The page is drawn again with what was read; `failed`: the read of the project picked failed.
async function drawAgain({ failed = false } = {}) {
  if (failed) {
    data.errors.libraryMap = new Error('no answer');
    data.errorScope.libraryMap = state.project;
  }
  main.replaceChildren();
  renderLibrary(main, { again: true });
  await flush();
}
// Retry worked: the map of the project picked is read.
async function mapRead(answer) {
  delete data.errors.libraryMap;
  delete data.errorScope.libraryMap;
  await mapComes(answer);
}

test('a pair in a project says why a gap has no plus', () => {
  const held = { mirror_held: CODEX_PLUGINS };
  const cardFor = (rows) => {
    const shown = pairOf(rows);
    for (const { item } of shown.model.blocks) Object.assign(item, { name: item.id, kind: 'plugin' });
    return details.pairCard(shown);
  };
  const card = cardFor([['a', 'on', 'none', held], ['b', 'on', 'none', held], ['c', 'none', 'on']]);
  assert.deepEqual(factPairs(card), [['Only in Claude Code', '2'], ['Only in Codex', '1']]);
  assert.equal(card.why, CODEX_PLUGINS);
  assert.ok(!detailsCard(card).some((part) => previewIn(part)));
  // Two reasons stand one after the other, also beside a gap that can be filled.
  const both = cardFor([['a', 'on', 'none', held], ['b', 'on', 'none', { mirror_held: CODEX_TRUST }], ['c', 'on', 'none', mirrorTo('codex', 'c:codex')]]);
  assert.equal(both.why, `${CODEX_PLUGINS} ${CODEX_TRUST}`);
  assert.ok(detailsCard(both).some((part) => previewIn(part)));
  state.task = 'testing';
  try {
    assert.equal(cardFor([['a', 'on', 'none', held]]).why, null);
  } finally {
    state.task = '';
  }
});

test('a pair acts only for the project it was read for', async () => {
  const rule = { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'cc-rn' }], params: { scope: 'user', state: 'off' } };
  for (const [from, to] of [['', 'atlas'], ['atlas', 'web']]) {
    for (const failed of [false, true]) {
      await comparingMap(async ({ box, pressOn, answer }) => {
        await addToTray(rule);
        await pressOn('client:claude_code');
        await pressOn('client:codex');
        await answer(GAPS[from]);
        const [gap] = gapKeys();
        assert.equal(gap, from ? 's5' : 'p2');
        const plus = node(drawer, `mirror:${gap}`);
        const preview = previewIn(drawer);
        press(plus);
        await flush();
        assert.equal(preview.textContent, 'Preview (1)');
        const asked = sent.length;
        const lets = async (words) => {
          assert.deepEqual([gapKeys(), Boolean(previewIn(drawer))], [[], false]);
          assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
          assert.equal(state.compare, 'claude_code,codex');
          assert.deepEqual(selectedOn(box), ['block:client:claude_code', 'block:client:codex']);
          for (const one of [COMPARING, MAP_UNREAD]) assert.equal(texts(drawer).includes(one), one === words, one);
          press(plus);
          press(preview);
          await flush();
          assert.equal(sent.length, asked);
          assert.deepEqual(tray.rows.map((row) => row.body), [rule]);
        };

        // At once, before anything is read; then while the read is slow, or once it failed.
        state.project = to;
        closeForProject();
        await lets(COMPARING);
        await drawAgain({ failed });
        await lets(failed ? MAP_UNREAD : COMPARING);

        await mapRead(GAP_MAP);
        await lets(COMPARING);
        await answer(GAPS[to]);
        assert.deepEqual(gapKeys(), [to === 'atlas' ? 's5' : 's6']);
        assert.ok(texts(drawer).includes(CODEX_PLUGINS));
        assert.equal(previewIn(drawer).disabled, true);
        press(node(drawer, `mirror:${gapKeys()[0]}`));
        press(previewIn(drawer));
        await flush();
        const chosen = [to === 'atlas' ? 'bk:codex' : 'de:claude_code'];
        assert.deepEqual(alignsSent(), [{ targets: BOTH, params: { project: to, chosen } }]);
        assert.deepEqual(tray.rows[0].body, rule);
      }, { sample: GAP_MAP, project: from });
    }
  }
  await reset();
});

test('an old Preview stays dead when its project comes back', async () => {
  await comparingMap(async ({ pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(GAPS['']);
    press(node(drawer, 'mirror:p2'));
    const old = previewIn(drawer);
    for (const project of ['atlas', '']) {
      state.project = project;
      closeForProject();
    }
    press(old);
    await flush();
    assert.deepEqual(alignsSent(), []);
    assert.equal(previewIn(drawer) === old, false);
    assert.equal(previewIn(drawer).disabled, true);
    press(node(drawer, 'mirror:p2'));
    press(previewIn(drawer));
    await flush();
    assert.deepEqual(alignsSent(), [{ targets: BOTH, params: { project: null, chosen: ['sp:codex'] } }]);
  }, { sample: GAP_MAP });
  await reset();
});

test('a failed second read keeps the comparison', async () => {
  const said = [];
  const plain = console.error;
  console.error = (error) => said.push(error.message);
  try {
    // The pick is previewed as it stands, or made again in Details drawn again.
    for (const again of [false, true]) {
      await comparingMap(async ({ box, pressOn, answer, fail }) => {
        await pressOn('client:claude_code');
        await pressOn('client:codex');
        await answer(GAPS.atlas);
        press(node(drawer, 'mirror:s5'));
        // A reload whose reads both fail: the map's, then the pair's.
        now += 5;
        freshness.reloadStartedAt = performance.now();
        await drawAgain({ failed: true });
        said.length = 0;
        await fail();
        assert.equal(said.length, 1);
        assert.match(said[0], /library-list/);
        assert.deepEqual([isPanelOpen(), state.compare], [true, 'claude_code,codex']);
        assert.deepEqual(selectedOn(box), ['block:client:claude_code', 'block:client:codex']);
        assert.deepEqual(gapKeys(), ['s5']);
        assert.equal(node(drawer, 'mirror:s5').getAttribute('aria-pressed'), 'true');
        assert.equal(previewIn(drawer).textContent, 'Preview (1)');
        assert.ok(!texts(drawer).includes(MAP_UNREAD));
        if (again) {
          libraryDetails('pair', { follow: true });
          await flush();
          assert.deepEqual(gapKeys(), ['s5']);
          assert.ok(!texts(drawer).includes(MAP_UNREAD));
          press(node(drawer, 'mirror:s5'));
        }
        press(previewIn(drawer));
        await flush();
        assert.deepEqual(alignsSent(), [{ targets: BOTH, params: { project: 'atlas', chosen: ['bk:codex'] } }]);
      }, { sample: GAP_MAP, project: 'atlas' });
      await reset();
    }
  } finally {
    console.error = plain;
  }
});

test('a failed read does not open a closed drawer', async () => {
  await comparingMap(async ({ box, answer }) => {
    const stays = () => {
      assert.equal(isPanelOpen(), false);
      assert.equal(state.compare, 'claude_code,codex');
      assert.deepEqual(selectedOn(box), ['block:client:claude_code', 'block:client:codex']);
    };
    await answer(GAPS['']);
    stays();
    state.project = 'atlas';
    closeForProject();
    await drawAgain({ failed: true });
    stays();
    await mapRead(GAP_MAP);
    await answer(GAPS.atlas);
    stays();
  }, { sample: GAP_MAP, compare: 'claude_code,codex' });
});

// Map | List lets the pair go whole, as it lets a selection go: Details close and the address drops
// it, and the List draws.
async function switchToList(box) {
  press(node(main, 'view:list'));
  await flush();
  assert.equal(state.mode, 'list');
  main.replaceChildren();
  renderLibrary(main);
  await flush();
  assert.equal(map(), null);
  assert.equal(box.isConnected, false);
  assert.ok(texts(main).includes('Library'));
}

test('Map | List with a card open inside a pair lets the pair go and closes Details', async () => {
  await comparingMap(async ({ box, pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    await pressOn('item:p2');
    assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2' });
    await switchToList(box);
    assert.deepEqual([isPanelOpen(), state.compare], [false, '']);
    assert.ok(!hashFor(state).includes('compare='));
  });
});

test("Map | List with only the pair's card open lets the pair go and closes Details", async () => {
  await comparingMap(async ({ box, pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    await switchToList(box);
    assert.deepEqual([isPanelOpen(), state.compare], [false, '']);
    assert.ok(!hashFor(state).includes('compare='));
  });
});

test("the pair's card names the two clients for a screen reader", async () => {
  await comparingMap(async ({ pressOn }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    const title = walk(drawer).find((n) => n.tagName === 'H1');
    assert.equal(title.getAttribute('aria-label'), 'Claude Code and Codex');
  });
});

test('leaving the Library with a card open inside a pair opens nothing on the next page', async () => {
  await comparingMap(async ({ pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    await pressOn('item:p2');
    try {
      // The rail: another view drops the pair (store.js place), the page is drawn anew and Details
      // close; the drawer's watch hears it.
      Object.assign(state, { view: 'gateway', compare: '' });
      main.replaceChildren();
      closePanel({ focus: false });
      await flush();
      for (const { node: watched, fn } of watchers) if (watched === drawer) fn();
      await flush();
      assert.equal(isPanelOpen(), false);
    } finally {
      state.view = 'library';
    }
  });
});

test("the pair's Details close when the address lets the pair go", async () => {
  await comparingMap(async ({ pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    // Back to an entry with no pair: the map draws again in place.
    state.compare = '';
    main.replaceChildren();
    renderLibrary(main, { again: true });
    await flush();
    assert.equal(isPanelOpen(), false);
  });
});

// In a narrow window Details are the drawer, over the map: a client alone opens none, so a second
// client can be pressed. The pair and a card open theirs.
async function narrowMap(fn, options) {
  const wide = globalThis.innerWidth;
  globalThis.innerWidth = 1000;
  try {
    await comparingMap(fn, options);
  } finally {
    globalThis.innerWidth = wide;
  }
}
const scrim = pages['#scrim'];
const escapeInDetails = async () => { for (const fn of document.listeners.keydown) fn({ key: 'Escape', shiftKey: false, preventDefault() {} }); await flush(); };
const drawerClosed = async () => { for (const { node: watched, fn } of watchers) if (watched === drawer) fn(); await flush(); };
const selectedOn = (box) => walk(box).filter((n) => (n.dataset.focus || '').startsWith('block:') && /\bselected\b/.test(n.className)).map((n) => n.dataset.focus).sort();
const FROM_LINK = { compare: 'claude_code,codex' };

test("in a narrow window an arrival opens a client's Details, a press does not", async () => {
  await narrowMap(async ({ box, pressOn }) => {
    await pressOn('client:codex');
    assert.equal(isPanelOpen(), false);
    assert.deepEqual(selectedOn(box), ['block:client:codex']);
    await pressOn('client:codex');
    // The address names Claude Code, and the map read counts as new: a new map draws it.
    freshness.reloadStartedAt = -1;
    state.selected = { kind: 'client', name: 'claude_code' };
    arrival.pending = true;
    main.replaceChildren();
    renderLibrary(main);
    await flush();
    assert.equal(isPanelOpen(), true);
    assert.deepEqual(panelState.current, { type: 'library', id: 'client:claude_code' });
  });
});

test('in a narrow window a client opens no Details, and a second one opens the pair', async () => {
  await narrowMap(async ({ box, pressOn, answer }) => {
    // Focus stays on the client pressed, so Tab goes on to the next one.
    node(box, 'block:client:claude_code').focus();
    await pressOn('client:claude_code');
    assert.equal(isPanelOpen(), false);
    assert.equal(document.activeElement.dataset.focus, 'block:client:claude_code');
    assert.deepEqual(selectedOn(box), ['block:client:claude_code']);
    node(box, 'block:client:codex').focus();
    await pressOn('client:codex');
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    assert.equal(isPanelOpen(), true);
    assert.equal(document.activeElement === drawer, true);
    assert.equal(state.compare, 'claude_code,codex');
    assert.deepEqual(selectedOn(box), ['block:client:claude_code', 'block:client:codex']);
    await answer(PAIR_ROWS);
    assert.deepEqual(drawerFacts(), ['Only in Claude Code', '1', 'Other differences', '1']);
  });
});

test("in a narrow window closing a card shows the pair again; Close, Escape or the scrim on the pair's Details let it go", async () => {
  await narrowMap(async ({ box, pressOn, answer, close }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    const ways = [close, async () => { await escapeInDetails(); await drawerClosed(); }, async () => { press(scrim); await flush(); await drawerClosed(); }];
    for (const way of ways) {
      await pressOn('item:p2');
      assert.deepEqual(panelState.current, { type: 'library', id: 'item:p2' });
      await way();
      assert.equal(isPanelOpen(), true);
      assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
      assert.equal(state.compare, 'claude_code,codex');
      assert.deepEqual(selectedOn(box), ['block:client:claude_code', 'block:client:codex']);
      await way();
      assert.deepEqual([isPanelOpen(), state.compare, selectedOn(box)], [false, '', []]);
      // The same pair again: its answer is kept, so it is not asked again.
      await pressOn('client:claude_code');
      await pressOn('client:codex');
    }
  });
});

test('in a narrow window a pair of the address goes by Escape on the map, by one of the two, and by Map | List', async () => {
  await narrowMap(async ({ box, pressOn, answer, escapeOnMap }) => {
    const area = walk(box).find((n) => n.classList.contains('map-area'));
    const empty = async () => { for (const fn of box.listeners.click) fn({ target: area }); await flush(); };
    // The address names the pair, and no Details open over the map.
    const fromLink = async () => {
      state.compare = 'claude_code,codex';
      await drawAgain();
      assert.deepEqual([isPanelOpen(), selectedOn(box)], [false, ['block:client:claude_code', 'block:client:codex']]);
    };
    await answer(PAIR_ROWS);
    await fromLink();
    await escapeOnMap();
    assert.deepEqual([isPanelOpen(), state.compare, selectedOn(box)], [false, '', []]);
    await fromLink();
    await empty();
    assert.deepEqual([isPanelOpen(), state.compare, selectedOn(box)], [false, '', []]);
    await fromLink();
    // One of the two: the other stays selected alone, with no Details.
    await pressOn('client:claude_code');
    assert.deepEqual([isPanelOpen(), state.compare, selectedOn(box)], [false, '', ['block:client:codex']]);
  }, FROM_LINK);
  await narrowMap(async ({ box, answer }) => {
    await answer(PAIR_ROWS);
    assert.deepEqual([isPanelOpen(), state.compare], [false, 'claude_code,codex']);
    await switchToList(box);
    assert.deepEqual([isPanelOpen(), state.compare], [false, '']);
  }, FROM_LINK);
});

test("in a narrow window a card the pair answer does not keep gives way to the pair's Details", async () => {
  await narrowMap(async ({ pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    // Opened while the answer is read; the answer keeps only p2.
    await pressOn('item:p1');
    assert.deepEqual(panelState.current, { type: 'library', id: 'item:p1' });
    await answer([['p2', 'on', 'none']]);
    assert.equal(isPanelOpen(), true);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    assert.deepEqual(drawerFacts(), ['Only in Claude Code', '1']);
    assert.equal(state.compare, 'claude_code,codex');
  });
});

test('in a wide window a client opens its Details, as before', async () => {
  await comparingMap(async ({ pressOn }) => {
    await pressOn('client:claude_code');
    assert.deepEqual(panelState.current, { type: 'library', id: 'client:claude_code' });
  });
});

test("in a narrow window a client's link still opens its Details", async () => {
  await narrowMap(async ({ box }) => {
    press(node(box, 'link:client:claude_code>item:p2'));
    await flush();
    assert.deepEqual(panelState.current, { type: 'library', id: 'client:claude_code>item:p2' });
  });
});

test("in a narrow window the filter is drawn and pressed, and the pair's Details show the counts only", async () => {
  try {
    await readList(listOf(entry('s1', 'release-notes', ['docs'])));
    await narrowMap(async ({ box, pressOn, answer }) => {
      assert.deepEqual(await kinds(), ['Docs 1']);
      funnel().focus();
      await pressKind('Docs');
      assert.equal(state.task, 'docs');
      assert.equal(chipWords(), 'Docs');
      assert.equal(document.activeElement, funnel());
      assert.deepEqual(cards(box), ['item:s1']);
      await pressOn('client:claude_code');
      await pressOn('client:codex');
      assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
      assert.equal(state.compare, 'claude_code,codex');
      await answer(PAIR_ROWS);
      // release-notes is the same in the two: nothing is left.
      assert.deepEqual(cards(box), []);
      assert.ok(texts(box).includes('Nothing differs'));
      assert.ok(texts(drawer).includes('Nothing differs.'));
      // Read again, Codex has it no more: its count, with no plus and no Preview.
      now += 5;
      freshness.reloadStartedAt = performance.now();
      await drawAgain();
      await answer([...PAIR_ROWS, ['s1', 'on', 'none', mirrorTo('codex', 'rn:codex')]]);
      assert.deepEqual(cards(box), ['item:s1']);
      assert.deepEqual(drawerFacts(), ['Only in Claude Code', '1']);
      assert.deepEqual([gapKeys(), Boolean(previewIn(drawer))], [[], false]);
    });
  } finally {
    state.task = '';
    globalThis.localStorage = pageStorage;
  }
});

test('the comparison mirrors only offered items, in either direction, without moving the label', async () => {
  await reset();
  const before = { project: state.project, task: state.task };
  const motion = reducedMotion.matches;
  try {
    Object.assign(state, { project: 'p1', task: '' });
    reducedMotion.matches = true;
    const shown = pairOf([['a', 'on', 'none'], ['b', 'none', 'on'], ['c', 'on', 'off'], ['d', 'on', 'none']]);
    for (const { item } of shown.model.blocks) Object.assign(item, { name: item.id, kind: item.id === 'a' ? 'plugin' : 'skill' });
    shown.diff.get('a').mirror = { key: 'plugin:a@demo:codex', to: 'codex' };
    shown.diff.get('b').mirror = { key: 'skill:b:claude_code', to: 'claude_code', note: 'Cursor would load it twice.' };
    const { list, after } = details.pairCard(shown);
    // Preview acts only while it is in the page.
    drawer.replaceChildren(list, after);
    const cells = walk(list).filter((n) => n.tagName === 'BUTTON');
    assert.deepEqual(cells.map((n) => n.getAttribute('aria-label')), ['Add a to Codex', 'Add b to Claude Code']);
    assert.ok(texts(list).includes('Off'));
    const [all, preview] = after.children;
    assert.equal(preview.disabled, true);
    press(all);
    await flush();
    assert.equal(sent.length, 0);
    assert.deepEqual(cells.map((n) => n.children[0].dataset.icon), ['puzzle', 'sparkles']);
    assert.ok(cells.every((n) => n.getAttribute('aria-pressed') === 'true' && !n.animations.length));
    assert.deepEqual(walk(list).filter((n) => n.classList.contains('checked')).map((n) => n.children[1].getAttribute('d')), ['M19 7L9 17L4 12', 'M4 12L9 17L19 7']);
    press(cells[0]);
    assert.equal(preview.textContent, 'Preview (1)');
    press(preview);
    await flush();
    const [request] = sent.find((r) => r.url === '/api/batch/preview').body.requests;
    assert.equal(request.kind, 'project.align');
    assert.deepEqual(request.targets, [{ client: 'claude_code' }, { client: 'codex' }]);
    assert.deepEqual(request.params, { project: 'p1', chosen: ['skill:b:claude_code'] });
    state.task = 'testing';
    assert.equal(details.pairCard(shown).list, undefined);
  } finally {
    Object.assign(state, before);
    reducedMotion.matches = motion;
    await reset();
  }
});

// Another address is followed (library-map.js letGoForAddress): Details close, whatever they show,
// and the address and the selection stay as they are.
const { letGoForAddress } = await import('../../src/kitden/web/static/js/library-map.js');
const { followHash } = await import('../../src/kitden/web/static/js/store.js');

test('`keep` closes Details with a step open and keeps the selection', async () => {
  await reset();
  const box = await showMap();
  press(node(box, 'block:item:p2'));
  await flush();
  press(node(drawer, 'action:Add to Codex…'));
  await flush();
  assert.equal(panelState.current.step, 'add');
  const selected = { kind: 'skill', name: 'release-notes' };
  state.selected = selected;
  libraryDetails(null, { keep: true });
  assert.equal(isPanelOpen(), false);
  assert.deepEqual(state.selected, selected);
  // A row's review goes too: it was opened over the old address.
  press(node(box, 'block:item:h1'));
  await flush();
  panelState.current = { type: 'row-review' };
  libraryDetails(null, { keep: true });
  assert.equal(isPanelOpen(), false);
  state.selected = null;
  await reset();
});

test("another address closes the pair's Details and writes nothing", async () => {
  await comparingMap(async ({ pressOn, answer }) => {
    await pressOn('client:claude_code');
    await pressOn('client:codex');
    await answer(PAIR_ROWS);
    assert.deepEqual(panelState.current, { type: 'library', id: 'pair' });
    const written = [];
    globalThis.history = { pushState: (_, __, hash) => written.push(hash), replaceState: (_, __, hash) => written.push(hash) };
    try {
      followHash('#library?view=map&attention=1', { before: letGoForAddress });
      assert.equal(isPanelOpen(), false);
      main.replaceChildren();
      renderLibrary(main, { again: true });
      await flush();
      assert.deepEqual([state.compare, state.attention], ['', true]);
      assert.deepEqual(written, []);
    } finally {
      delete globalThis.history;
      state.attention = false;
    }
  });
});
