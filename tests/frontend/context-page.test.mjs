import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// The Context page drawn in a small browser: the title, the lede, the client chips with their
// lamps, the window cards and the verdict, all from /api/context as the server writes it.
let reduced = true;
globalThis.matchMedia = (query) => ({ get matches() { return /reduced-motion/.test(query) ? reduced : true; }, addEventListener() {} });
delete globalThis.navigator;
let frames = [];
globalThis.requestAnimationFrame = (fn) => frames.push(fn);
globalThis.ResizeObserver = class { observe() {} disconnect() {} };
globalThis.MutationObserver = class { observe() {} };
globalThis.innerWidth = 1440;
globalThis.getComputedStyle = (node) => ({ backgroundColor: node.className.includes('on') ? 'green' : 'grey', getPropertyValue: () => '' });

const walk = (root) => root.children.flatMap((n) => [n, ...walk(n)]);
const text = (root) => (root.children.length ? root.children.map(text).join('') : root.textContent);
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
    tagName, style, dataset: {}, children: [], parentNode: null, textContent: '', listeners: {}, animations: [], hidden: false, offsetLeft: 900,
    // A height only where a test gives one (`globalThis.heightOf`); else none, as before.
    get offsetHeight() { return globalThis.heightOf ? globalThis.heightOf(node) : 0; },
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
    getBoundingClientRect: () => ({ top: 0, right: 1200, bottom: 66, left: 0 }),
    scrollIntoView() {},
    matches: () => false,
    closest: () => null,
    get childNodes() { return node.children; },
    querySelector: (selector) => (selector === ':scope > summary' ? node.children.find((n) => n.tagName === 'SUMMARY') || null : null),
    querySelectorAll(selector) {
      const key = selector.match(/^\[data-(\w+)\]$/);
      return key ? walk(node).filter((n) => n.dataset[key[1]] !== undefined) : [];
    },
    addEventListener(type, fn) { (node.listeners[type] ||= []).push(fn); },
    animate(keyframes, options) {
      const animation = { keyframes, options, cancelled: false, finished: Promise.resolve(), cancel() { animation.cancelled = true; }, pause() {}, play() {} };
      node.animations.push(animation);
      return animation;
    },
    getAnimations: () => node.animations.filter((a) => !a.cancelled),
  };
  return node;
}
const fire = (node, type, event = {}) => Promise.all((node.listeners[type] || []).map((fn) => fn({ target: node, preventDefault() {}, ...event })));
const pages = {};
for (const id of ['#main', '#drawer', '#scrim', '.shell', '#dock', '#find-chip', '#said', '#topbar']) {
  pages[id] = element('DIV');
  pages[id].root = true;
}
const hintLine = element('P');
hintLine.hidden = true;
const content = element('DIV');
// The keys heard on the whole page (the pick's Escape), in the order they were added.
const pageKeys = [];
globalThis.document = {
  hidden: false, activeElement: null, body: element('BODY'),
  createElement: (tag) => element(tag.toUpperCase()), createElementNS: (namespace, tag) => element(tag),
  querySelector: (selector) => pages[selector] ?? null, querySelectorAll: () => [],
  getElementById: (id) => (id === 'hint' ? hintLine : id === 'content' ? content : null),
  addEventListener(type, fn) { if (type === 'keydown') pageKeys.push(fn); }, removeEventListener() {},
  documentElement: { classList: { add() {}, remove() {} }, style: { setProperty() {}, removeProperty() {} } },
};
try { globalThis.history = { pushState() {}, replaceState() {} }; } catch { /* read only */ }

// A stand-in server: each URL answers from its queue, or with {}; a context read with nothing
// queued answers as the server does when it finds no clients.
const replies = new Map();
const asked = [];
globalThis.fetch = (url, init = {}) => {
  const body = init.body ? JSON.parse(init.body) : null;
  asked.push({ url, method: init.method || 'GET', body });
  const waiting = replies.get(url) || [];
  const next = waiting.length ? waiting.shift() : { status: 200, json: url.startsWith('/api/context') ? { project: null, clients: [] } : {} };
  const reply = typeof next === 'function' ? next(body) : next;
  return Promise.resolve(reply).then((made) => ({ ok: made.status < 400, status: made.status, json: async () => made.json }));
};
const queue = (url, ...items) => replies.set(url, [...(replies.get(url) || []), ...items]);
const flush = async () => { for (let i = 0; i < 8; i += 1) await new Promise((done) => setTimeout(done, 0)); };
const quietly = async (fn) => {
  const log = console.error;
  console.error = () => {};
  try { return await fn(); } finally { console.error = log; }
};

const contextJs = await import('../../src/kitden/web/static/js/context.js');
const { controlOf, placesOf, renderContext, roomFor, stepAt, toolsCard, toolsWords } = contextJs;
const { arrival, data, loadContext, reload, setRenderer, state } = await import('../../src/kitden/web/static/js/store.js');
const { addToTray, cancelTray, CONTEXT_NOTE, tray } = await import('../../src/kitden/web/static/js/tray.js');
const { closePanel, isPanelOpen } = await import('../../src/kitden/web/static/js/panel.js');
const { syncTray } = await import('../../src/kitden/web/static/js/details.js');
const { barWords } = await import('../../src/kitden/web/static/js/dock.js');

const STATIC = new URL('../../src/kitden/web/static/', import.meta.url);
const LEDE = 'Every chat starts with a list of your skills. The agent reads it to choose the right skill.';
const NO_CHECK = 'Two limits give the list of your last chat, so Kitden shows no estimate.';

// A window card as the server gives it (views/context_view.py).
function window(title, models, tag, short, say, { budget = 30000, misfit = null, room = null } = {}) {
  return { title, models, tag, budget, result: { short, say, sent: {}, over: {}, used: 100, size: 100, room, misfit } };
}
const CLAUDE = {
  client: 'claude_code', lamp: 'ok', lede: LEDE, message: null, unit: 'characters', checked: true,
  fact: { date: 'Nov 6', surface: 'in the Claude app', folder: '/work/a', version: '2.1.311' },
  windows: [
    window('1M window', 'Opus 5.5 · in the Claude app', 'Last chat · Nov 6', 'All 3 sent', 'In your last chat on Nov 6, all 3 skills were sent with their descriptions.', { room: 'Estimate: about 3,116 characters left before the limit.' }),
    window('200K window', 'Older models', 'Estimate', 'All 3 would be sent', 'Estimate: On a 200K window, every skill would keep its description.', { budget: 8000 }),
  ],
  sides: ['Description sent', 'Name only'], skills: [], after: null, how: [],
};
const CODEX = {
  client: 'codex', lamp: 'warn', lede: LEDE, message: null, unit: 'tokens', checked: true,
  fact: { date: 'Oct 30', surface: null, folder: '/work/a', version: '0.163.0' },
  windows: [
    window('272K window', 'gpt-6-astra', 'Last chat · Oct 30', '3 cut short', 'In your last chat on Oct 30, Codex cut 3 of 9 descriptions short.', { budget: 5440, misfit: { kind: 'cut', n: 3 } }),
  ],
  sides: ['Full description', 'Cut short'], skills: [], after: null, how: [],
};
// Codex when the files of the skills it sent cannot be found: the server cannot tell.
const UNKNOWN = {
  ...CODEX, lamp: 'none', checked: false,
  windows: [window('272K window', 'gpt-6-astra', 'Last chat · Oct 29', '58 sent', 'In your last chat on Oct 29, 56 of 58 skills were sent in full. Kitden cannot tell for the other 2: their files are gone or changed.', { budget: 5440 })],
};
const CURSOR = {
  client: 'cursor', lamp: 'none', lede: `${LEDE} Cursor does not publish a limit for this list.`,
  message: 'Kitden cannot see what Cursor sends, so it cannot tell if your skills fit.', unit: 'characters', checked: false, fact: null,
  windows: [], sides: ['The agent can pick it', 'Only when you ask'], skills: [], after: null, how: [],
};
const answer = (...clients) => ({ project: null, clients: structuredClone(clients) });

const main = pages['#main'];
// The page as app.js draws it: the main box emptied, then Context drawn into it.
let shownAt = null;
function show(context = answer(CLAUDE, CODEX, CURSOR), { again = false } = {}) {
  data.context = context;
  data.scope.context = state.project;
  delete data.errors.context;
  state.view = 'context';
  shownAt = 'context';
  main.replaceChildren();
  renderContext(main, { again });
}
setRenderer(() => { if (state.view === 'context') show(data.context, { again: shownAt === 'context' }); });

const byClass = (root, name) => walk(root).filter((n) => n.classList.contains(name));
const chips = () => byClass(main, 'ctx-client');
const cards = () => byClass(main, 'ctx-win');
// Each card's one click target, which says whether it is picked.
const hits = () => byClass(main, 'ctx-win-hit');
const verdict = () => byClass(main, 'ctx-verdict')[0];
// The estimate after Apply: a line under the verdict, never in its place.
const afterLine = () => byClass(main, 'ctx-room').find((n) => text(n).startsWith('After Apply'));
const chipFor = (name) => chips().find((n) => text(n).startsWith(name));
const lampOf = (node) => byClass(node, 'lamp')[0];

async function fresh() {
  reduced = true;
  // The tray empties while another page shows, so the page reads nothing for it.
  state.view = 'overview';
  await cancelTray();
  closePanel({ instant: true });
  replies.clear();
  asked.length = 0;
  state.view = 'context';
  state.project = '';
  state.selected = null;
  state.chat = '';
  arrival.pending = false;
  data.context = null;
  data.errors = {};
  data.scope = {};
  shownAt = null;
}

test('the rail has Context after Kits, drawn with the gauge', () => {
  const html = readFileSync(new URL('index.html', STATIC), 'utf8');
  const links = [...html.matchAll(/<a href="#(\w+)" data-view="(\w+)"><span class="label">(\w+)<\/span>/g)].map((m) => m[3]);
  assert.deepEqual(links.slice(0, 5), ['Overview', 'Library', 'Kits', 'Context', 'Gateway']);
  assert.match(html, /<a href="#context" data-view="context"><span class="label">Context<\/span><\/a>/);
  const app = readFileSync(new URL('js/app.js', STATIC), 'utf8');
  assert.match(app, /\.nav \[data-view="context"\]'\)\.prepend\(icon\("gauge"\)\)/);
  assert.match(app, /context: \{ title: "Context", render: renderContext \}/);
  assert.match(app.split('const PROJECT_PLACES')[1].split('\n')[0], /"context"/);
});

test('the page draws the title, the lede, the clients, the windows and the verdict', async () => {
  await fresh();
  show();
  assert.equal(main.children[0].className, 'page-head');
  assert.equal(main.children[0].children[0].tagName, 'H1');
  assert.equal(text(main.children[0].children[0]), 'Do your skills fit?');
  assert.deepEqual(byClass(main.children[0], 'head-actions')[0].children.map((n) => text(n)), []);
  // Codex is the first client whose lamp is amber, so it shows.
  assert.equal(text(byClass(main, 'lede')[0]), CODEX.lede);
  assert.deepEqual(chips().map((n) => text(n)), ['Claude Code', 'Codex', 'Cursor']);
  assert.deepEqual(chips().map((n) => lampOf(n).className), ['lamp on', 'lamp warn', 'lamp']);
  assert.deepEqual(chips().map((n) => n.getAttribute('aria-pressed')), ['false', 'true', 'false']);
  assert.deepEqual(chips().map((n) => byClass(n, 'client-mark').length), [1, 1, 1]);
  assert.equal(cards().length, 1);
  const card = cards()[0];
  assert.deepEqual(['b', 'em', 'small'].map((tag) => text(walk(card).find((n) => n.tagName === tag.toUpperCase()))), ['272K window', 'Last chat · Oct 30', 'gpt-6-astra']);
  assert.equal(text(byClass(card, 'ctx-short')[0]), '3 cut short');
  assert.equal(lampOf(card).className, 'lamp warn');
  assert.equal(text(verdict()), 'In your last chat on Oct 30, Codex cut 3 of 9 descriptions short.');
});

test('the address picks the client; with nothing amber it is Claude Code', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  assert.equal(chipFor('Claude Code').getAttribute('aria-pressed'), 'true');
  assert.equal(text(byClass(main, 'lede')[0]), CLAUDE.lede);
  assert.deepEqual(cards().map((n) => text(byClass(n, 'ctx-short')[0])), ['All 3 sent', 'Estimate: All 3 would be sent']);
  assert.deepEqual(cards().map((n) => lampOf(n).className), ['lamp on', 'lamp on']);
  assert.equal(text(verdict()), 'In your last chat on Nov 6, all 3 skills were sent with their descriptions.');
  // A name that is no client falls back to the default.
  await fresh();
  state.selected = { kind: 'client', name: 'nobody' };
  show();
  assert.equal(chipFor('Codex').getAttribute('aria-pressed'), 'true');
  await fresh();
  show(answer(CLAUDE, { ...CODEX, lamp: 'ok' }, CURSOR));
  assert.equal(chipFor('Claude Code').getAttribute('aria-pressed'), 'true');
});

test('a client chip shows that client and writes it in the address', async () => {
  await fresh();
  show();
  await fire(chipFor('Cursor'), 'click');
  assert.deepEqual(state.selected, { kind: 'client', name: 'cursor' });
  assert.equal(chipFor('Cursor').getAttribute('aria-pressed'), 'true');
  assert.equal(text(byClass(main, 'lede')[0]), CURSOR.lede);
});

test('a client with no windows says its message as the verdict', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'cursor' };
  show();
  assert.equal(cards().length, 0);
  assert.equal(text(verdict()), CURSOR.message);
  assert.equal(byClass(main, 'ctx-note').length, 0);
});

test('a window card shows its own result and keeps the choice across a redraw', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  assert.deepEqual(hits().map((n) => n.getAttribute('aria-pressed')), ['true', 'false']);
  await fire(hits()[1], 'click');
  assert.deepEqual(hits().map((n) => n.getAttribute('aria-pressed')), ['false', 'true']);
  // The verdict stays the chat's; the estimate is a line under it.
  assert.equal(text(verdict()), CLAUDE.windows[0].result.say);
  assert.equal(text(byClass(main, 'ctx-room')[0]), 'Estimate: On a 200K window, every skill would keep its description.');
  assert.equal(text(byClass(byClass(main, 'ctx-room')[0], 'ctx-est')[0]), 'Estimate:');
  show(data.context, { again: true });
  assert.equal(hits()[1].getAttribute('aria-pressed'), 'true');
  // Another client starts on its first window.
  await fire(chipFor('Codex'), 'click');
  assert.equal(hits()[0].getAttribute('aria-pressed'), 'true');
});

test('no button holds a button', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  const buttons = walk(main).filter((n) => n.tagName === 'BUTTON');
  assert.ok(buttons.length);
  for (const node of buttons) assert.equal(walk(node).filter((n) => n.tagName === 'BUTTON').length, 0);
  // The card is no button: its one click target is, and it is empty, named by the card's title and tag.
  assert.ok(cards().every((n) => n.tagName === 'DIV'));
  assert.deepEqual(hits().map((n) => [n.children.length, n.getAttribute('aria-label')]), [
    [0, `${CLAUDE.windows[0].title}, ${CLAUDE.windows[0].tag}`],
    [0, `${CLAUDE.windows[1].title}, ${CLAUDE.windows[1].tag}`],
  ]);
  assert.equal(hits()[0].dataset.focus, 'window:claude_code:0');
});

// The chat menu (chat-choice step 2): the first card's tag is its button; on a picked chat a line
// says so, with the way back.
const DEFAULT_CHAT = { id: 'd', picked: false, say: null, back: null };
const PICKED_CHAT = { id: 'p', picked: true, say: 'Another chat, not your last one.', back: 'Back to your last chat' };
const tagButtons = () => byClass(main, 'chat-tag');
const otherLine = () => byClass(main, 'ctx-other')[0];

test('the label is the chat button on the first card', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...CLAUDE, chat: DEFAULT_CHAT }, CODEX, CURSOR));
  assert.equal(tagButtons().length, 1);
  const [box] = byClass(cards()[0], 'ctx-tagbox');
  assert.ok(box);
  assert.equal(text(tagButtons()[0]), 'Last chat · Nov 6');
  assert.equal(tagButtons()[0].dataset.focus, 'chat:claude_code');
  assert.equal(walk(cards()[0]).filter((n) => n.tagName === 'EM').length, 0);
  // The estimate's card says it beside its number, not in the tag's place.
  assert.equal(walk(cards()[1]).filter((n) => n.tagName === 'EM').length, 0);
  assert.equal(text(byClass(cards()[1], 'ctx-est')[0]), 'Estimate:');
  assert.equal(otherLine(), undefined);
  // The menu reads its rows only when it opens.
  assert.equal(asked.filter((a) => a.url.startsWith('/api/chats')).length, 0);
});

test('the line and its button show only on a picked chat; the button goes back', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.chat = 'p';
  const picked = { ...CLAUDE, chat: PICKED_CHAT, windows: [{ ...CLAUDE.windows[0], tag: 'Chat · Nov 5 · started by an agent' }, CLAUDE.windows[1]] };
  show(answer(picked, CODEX, CURSOR));
  assert.equal(text(tagButtons()[0]), 'Chat · Nov 5 · started by an agent');
  const line = otherLine();
  assert.equal(text(line), 'Another chat, not your last one.Back to your last chat');
  // The line comes right under the chat's card, before the verdict.
  const box = byClass(main, 'ctx-says')[0];
  assert.equal(box.children[0], line);
  assert.equal(box.children[1], verdict());
  asked.length = 0;
  queue('/api/context', { status: 200, json: answer({ ...CLAUDE, chat: DEFAULT_CHAT }, CODEX, CURSOR) });
  await fire(walk(line).find((n) => n.tagName === 'BUTTON'), 'click');
  await flush();
  assert.equal(state.chat, '');
  assert.deepEqual(asked.map((a) => a.url), ['/api/context']);
  assert.equal(otherLine(), undefined);
  assert.equal(globalThis.document.activeElement, tagButtons()[0]);
});

test('a chat in the address that the server did not show leaves the address', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // Back or Forward to a pick draws at once from the answer for the chat before it: the pick
  // stays while its own read runs.
  state.chat = 'gone';
  data.contextChat = '';
  show(answer({ ...CLAUDE, chat: DEFAULT_CHAT }, CODEX, CURSOR));
  assert.equal(state.chat, 'gone');
  // The answer for that chat shows the default: the address lets the chat go.
  data.contextChat = 'gone';
  show(answer({ ...CLAUDE, chat: DEFAULT_CHAT }, CODEX, CURSOR));
  assert.equal(state.chat, '');
  assert.equal(otherLine(), undefined);
});

test('Codex has the button and Cursor does not', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(CLAUDE, { ...CODEX, chat: { ...DEFAULT_CHAT, id: 'rollout-x' } }, CURSOR));
  assert.equal(text(tagButtons()[0]), 'Last chat · Oct 30');
  assert.equal(tagButtons()[0].dataset.focus, 'chat:codex');
  await fire(chipFor('Cursor'), 'click');
  assert.equal(tagButtons().length, 0);
  // A card the server gives no chat (no list to read) has the plain tag.
  await fire(chipFor('Claude Code'), 'click');
  assert.equal(tagButtons().length, 0);
});

test('a pick from the menu writes its client in the address too', async () => {
  // Codex shows because its lamp is amber, with no client in the address: after a reload with
  // the pick, the page must still show Codex, whose chat it is.
  await fresh();
  reduced = true;
  show(answer({ ...CLAUDE, chat: DEFAULT_CHAT }, { ...CODEX, chat: { ...DEFAULT_CHAT, id: 'rollout-x' } }, CURSOR));
  assert.equal(state.selected, null);
  queue('/api/chats?client=codex', { status: 200, json: { chats: [
    { id: 'rollout-x', label: 'Oct 30 · gpt-6-astra · a', sub: 'you wrote here last', kind: 'you', default: true },
    { id: 'rollout-y', label: 'Oct 29 · gpt-6-astra · a', sub: 'run by a script', kind: 'script', default: false },
  ] } });
  await fire(tagButtons()[0], 'click');
  await flush();
  const options = byClass(main, 'where-option');
  assert.equal(options.length, 2);
  await fire(options[1], 'click');
  await flush();
  assert.equal(state.chat, 'rollout-y');
  assert.deepEqual(state.selected, { kind: 'client', name: 'codex' });
});

test('another client drops a picked chat and reads the page again', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.chat = 'p';
  show(answer({ ...CLAUDE, chat: PICKED_CHAT }, { ...CODEX, chat: { ...DEFAULT_CHAT, id: 'rollout-x' } }, CURSOR));
  asked.length = 0;
  await fire(chipFor('Codex'), 'click');
  await flush();
  assert.equal(state.chat, '');
  assert.deepEqual(asked.map((a) => a.url), ['/api/context']);
});

test('a press on a window card picks it', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  await fire(hits()[1], 'click');
  assert.deepEqual(hits().map((n) => n.getAttribute('aria-pressed')), ['false', 'true']);
  assert.deepEqual(cards().map((n) => n.classList.contains('on')), [false, true]);
  await fire(hits()[0], 'click');
  assert.deepEqual(hits().map((n) => n.getAttribute('aria-pressed')), ['true', 'false']);
});

test('a message beside windows is a quiet note under the verdict', async () => {
  await fresh();
  const unchecked = { ...CLAUDE, checked: false, message: NO_CHECK, windows: [CLAUDE.windows[0]] };
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(unchecked, CODEX, CURSOR));
  assert.equal(cards().length, 1);
  assert.equal(text(verdict()), CLAUDE.windows[0].result.say);
  assert.equal(text(byClass(main, 'ctx-note')[0]), NO_CHECK);
});

test('the page waits with a skeleton, says when the read failed, and uses up the arrival', async () => {
  await fresh();
  arrival.pending = true;
  state.selected = { kind: 'client', name: 'codex' };
  main.replaceChildren();
  renderContext(main);
  assert.equal(text(main.children[0].children[0]), 'Do your skills fit?');
  assert.equal(main.children[0].children.length, 2);
  assert.equal(byClass(main, 'skeleton').length > 0, true);
  assert.equal(arrival.pending, false);
  data.errors.context = new Error('down');
  data.errorScope.context = '';
  main.replaceChildren();
  renderContext(main);
  assert.match(text(byClass(main, 'banner')[0]), /^Could not load the skill check\./);
  assert.equal(byClass(main, 'skeleton').length, 0);
});

test('loadContext reads the picked project, and a reload reads it only while Context shows', async () => {
  await fresh();
  queue('/api/context', { status: 200, json: answer(CLAUDE) });
  await loadContext();
  assert.deepEqual(asked.map((a) => a.url), ['/api/context']);
  assert.equal(data.context.clients[0].client, 'claude_code');
  state.project = 'p1';
  queue('/api/context?project=p1', { status: 200, json: answer(CODEX) });
  await loadContext();
  assert.equal(data.context.clients[0].client, 'codex');
  assert.equal(data.scope.context, 'p1');
  state.project = '';
  asked.length = 0;
  state.view = 'overview';
  await reload();
  assert.equal(asked.some((a) => a.url.startsWith('/api/context')), false);
  state.view = 'context';
  await reload();
  assert.equal(asked.some((a) => a.url.startsWith('/api/context')), true);
});

test('the last chat\'s window takes the client\'s lamp, so "cannot tell" is never green', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(CLAUDE, UNKNOWN, CURSOR));
  assert.equal(lampOf(chipFor('Codex')).className, 'lamp');
  assert.equal(lampOf(cards()[0]).className, 'lamp');
  // An estimate keeps its own lamp.
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...CLAUDE, lamp: 'warn' }, UNKNOWN, CURSOR));
  assert.deepEqual(cards().map((n) => lampOf(n).className), ['lamp warn', 'lamp on']);
});

test('the skills Kitden cannot tell for are a link in the verdict', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  const said = UNKNOWN.windows[0].result.say;
  const result = { ...UNKNOWN.windows[0].result, links: [{ words: 'the other 2', skills: ['east', 'west'] }] };
  const skills = ['north', 'east', 'west'].map((name) => ({ name, key: name, shown: name, item: `id-${name}`, group: 'own', side: null, size: 80, state: 'on', switch: ['on', 'off'] }));
  const groups = [{ key: 'own', kind: 'own', name: 'Your skills', skills: ['north', 'east', 'west'], lookup: null }];
  show(answer(CLAUDE, { ...UNKNOWN, windows: [{ ...UNKNOWN.windows[0], result }], skills, groups }, CURSOR));
  const verdict = byClass(main, 'ctx-verdict')[0];
  assert.equal(text(verdict), said);
  assert.deepEqual(byClass(verdict, 'ctx-count').map(text), ['the other 2']);
});

test('the room left shows under the verdict with the Estimate start marked', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  await fire(hits()[0], 'click'); // the page keeps the window picked in an earlier test
  const room = byClass(main, 'ctx-room')[0];
  assert.equal(text(room), 'Estimate: about 3,116 characters left before the limit.');
  assert.equal(text(byClass(room, 'ctx-est')[0]), 'Estimate:');
  const order = byClass(main, 'ctx-says')[0].children.filter((n) => n.classList.contains('ctx-verdict') || n.classList.contains('ctx-room'));
  assert.deepEqual(order.map((n) => n.className), ['ctx-verdict', 'ctx-room']);
  // The other window has no room sentence: its one line under the verdict is its estimate.
  await fire(hits()[1], 'click');
  assert.deepEqual(byClass(main, 'ctx-room').map(text), [CLAUDE.windows[1].result.say]);
});

test('the chips and the window cards are real buttons, named and pressed by click', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  // A window card's button is its click target (see 'no button holds a button').
  for (const node of [...chips(), ...hits()]) {
    assert.equal(node.tagName, 'BUTTON');
    assert.equal(node.type, 'button');
  }
  assert.deepEqual(chips().map((n) => n.getAttribute('aria-label')), ['Claude Code', 'Codex', 'Cursor']);
  // A button answers Enter and Space with a click; one click picks.
  await fire(chipFor('Codex'), 'click');
  assert.equal(chipFor('Codex').getAttribute('aria-pressed'), 'true');
  assert.equal(chipFor('Claude Code').getAttribute('aria-pressed'), 'false');
});


// The picture, the switches and the estimate after Apply ------------------------------------

// A skill as the server gives it (views/context_view.py `_skill`). `key` is its name, unless the
// card has two of that name (`_keys`).
const skill = (name, size, side, extra = {}) => ({
  name, key: name, shown: name, item: `id-${name}`, project: null, source: 'Your skills', size, side, state: 'on',
  switch: ['on', 'name-only', 'off'], note: 'Name only frees 2 characters. The agent no longer sees when to use it.', ...extra,
});
// Claude Code on a 200K window: alpha and beta sent, gamma only a name.
const TIGHT = {
  ...CLAUDE, lamp: 'warn',
  windows: [{
    title: '200K window', models: 'Sonnet 4.6 · in the terminal', tag: 'Last chat · Nov 7', budget: 8000,
    result: {
      short: '1 of 3 showed only a name', say: 'In your last chat on Nov 7, 1 of 3 skills showed only a name. The agent may not have used them.',
      sent: { alpha: 4000, beta: 2000 }, over: { gamma: 3000 }, used: 6100, size: 9100, room: null, misfit: { kind: 'name', n: 1 },
    },
  }],
  skills: [skill('alpha', 3990, 0), skill('beta', 1990, 0), skill('gamma', 2998, 1)],
  how: ['Last chat: the list Claude Code 2.1.311 sent on Nov 7 in the terminal, read from its chat log.', 'The rest of the window (system prompt, tools, MCP, the chat) is not measured.'],
};
// After Apply with gamma set to Name only (a made-up answer: the page only places it).
const AFTER = {
  say: 'After Apply, estimate: On a 200K window, 1 of 3 skills would show only a name. The agent may not use them. beta loses its description.',
  gets: [], loses: ['beta'],
  result: { short: '', say: '', sent: { alpha: 4000 }, over: { beta: 1992 }, used: 4200, size: 6192, room: null },
};
const DRAFT_URL = `/api/context?draft=${encodeURIComponent(JSON.stringify({ claude_code: { gamma: 'name-only' } }))}`;
const PREVIEW = '/api/batch/preview';
const previewed = (id) => (sent) => ({
  status: 200,
  json: { id, action: 'skill.rule', state: 'previewed', steps: [], after: [], target: {}, rows: sent.requests.map((r) => ({ id: r.id, kind: r.kind, steps: [], target: {}, after: [] })) },
});

const pieces = (kind) => byClass(main, 'ctx-seg').filter((n) => n.classList.contains(kind));
const pieceOf = (name, kind = 'sent') => pieces(kind).find((n) => n.dataset.skill === name);
const sides = () => byClass(main, 'ctx-side');
const pills = (root = main) => byClass(root, 'ctx-pill');
const pillOf = (name) => pills().find((n) => n.dataset.skill === name);
const width = (node) => parseFloat(node.style.width);
const drawer = pages['#drawer'];
const buttonIn = (root, label) => walk(root).find((n) => n.tagName === 'BUTTON' && text(n) === label);

test('the zoom bar has a piece per skill as wide as what was sent, the limit and the hatched rest', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(TIGHT, CODEX, CURSOR));
  // The scale is the limit plus what did not fit: 8,000 + 3,000.
  assert.equal(width(pieceOf('alpha')).toFixed(3), (4000 / 11000 * 100).toFixed(3));
  assert.equal((width(pieceOf('alpha')) / width(pieceOf('beta'))).toFixed(3), '2.000');
  assert.equal(pieceOf('gamma'), undefined);
  // The names (the list's other characters) are one piece: 6,100 - 6,000.
  assert.equal(width(pieces('names')[0]).toFixed(3), (100 / 11000 * 100).toFixed(3));
  const over = pieceOf('gamma', 'over');
  assert.equal(parseFloat(over.style.left).toFixed(3), (8000 / 11000 * 100).toFixed(3));
  const limit = byClass(main, 'ctx-limit')[0];
  assert.equal(parseFloat(limit.style.left).toFixed(3), (8000 / 11000 * 100).toFixed(3));
  assert.equal(text(byClass(main, 'ctx-flag')[0]), 'Limit: 8,000 characters');
  assert.deepEqual(byClass(main, 'ctx-chip').map(text), ['Sent', 'Over the limit: not sent']);
  // The share the limit is of the window stands beside it, where the person looks at the limit.
  show(answer({ ...TIGHT, windows: [{ ...TIGHT.windows[0], share: '1%' }] }, CODEX, CURSOR));
  assert.equal(text(byClass(main, 'ctx-flag')[0]), 'Limit: 8,000 characters · 1%');
  // Codex cuts the rest off; a list that fits has room left.
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(TIGHT, { ...CODEX, windows: [{ ...CODEX.windows[0], result: { ...CODEX.windows[0].result, sent: { a: 100 }, over: { a: 40 }, used: 300 } }] }, CURSOR));
  assert.equal(text(byClass(main, 'ctx-flag')[0]), 'Limit: 5,440 tokens');
  assert.deepEqual(byClass(main, 'ctx-chip').map(text), ['Sent', 'Over the limit: cut off']);
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  assert.deepEqual(byClass(main, 'ctx-chip').map(text), ['Sent', 'Free']);
  assert.equal(pieces('over').length, 0);
});

test('a Codex list of names only says left out past the limit, on the bar and in the group', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  const result = { ...CODEX.windows[0].result, sent: { a: 100 }, over: { b: 40 }, used: 300 };
  const skills = [skill('a', 300, 0, { group: 'own' }), skill('b', 200, 1, { group: 'own' })];
  show(answer(CLAUDE, { ...CODEX, names_only: true, skills, groups: [ownGroup(['a', 'b'])], windows: [{ ...CODEX.windows[0], result }] }, CURSOR));
  assert.deepEqual(byClass(main, 'ctx-chip').map(text), ['Sent', 'Over the limit: left out']);
  assert.deepEqual(byClass(main, 'ctx-gshort').map(text), ['1 left out']);
});

test('a client with no window shows no picture, only its two sides', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'cursor' };
  show(answer(CLAUDE, CODEX, { ...CURSOR, skills: [skill('pdf', 300, 0, { switch: [] }), skill('xlsx', 200, 1, { switch: [] })] }));
  assert.equal(byClass(main, 'ctx-zoom').length, 0);
  assert.deepEqual(sides().map((n) => text(n.children[0])), ['The agent can pick it', 'Only when you ask']);
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['pdf'], ['xlsx']]);
});

test('the two sides list the pills by side, and hovering one lights its piece and the other way', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(TIGHT, CODEX, CURSOR));
  assert.deepEqual(sides().map((n) => text(n.children[0])), ['Description sent', 'Name only']);
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha', 'beta'], ['gamma']]);
  assert.equal(text(pillOf('alpha')), 'alpha3,990');
  await fire(pillOf('beta'), 'mouseenter');
  assert.equal(pieceOf('beta').classList.contains('hot'), true);
  assert.equal(pillOf('beta').classList.contains('hot'), true);
  await fire(pillOf('beta'), 'mouseleave');
  assert.equal(pieceOf('beta').classList.contains('hot'), false);
  await fire(pieceOf('gamma', 'over'), 'mouseenter');
  assert.equal(pillOf('gamma').classList.contains('hot'), true);
  // One lit at a time.
  await fire(pieceOf('alpha'), 'mouseenter');
  assert.deepEqual(pills().filter((p) => p.classList.contains('hot')).map((p) => p.dataset.skill), ['alpha']);
});

test('the sides say what a pill number is, and a plugin skill shows its plugin first', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const plugged = skill('venture:review', 464, 0, { shown: 'review', plugin: 'venture' });
  show(answer({ ...TIGHT, skills: [skill('alpha', 3990, 0), plugged, skill('gamma', 0, 1)] }, CODEX, CURSOR));
  const note = byClass(main, 'ctx-pillnote')[0];
  assert.equal(text(note), 'The number beside a skill is the length of its description, in characters.');
  // The line sits right above the two panels.
  assert.equal(note.parentNode.children.indexOf(note) + 1, note.parentNode.children.indexOf(byClass(main, 'ctx-sides')[0]));
  // The plugin is its own quiet part before the name; both are in the pill's words and its hover text.
  const pill = pillOf('venture:review');
  assert.equal(text(pill), 'venture:review464');
  assert.deepEqual(pill.children.slice(0, 2).map((n) => [n.className, n.textContent]), [['ctx-plug', 'venture:'], ['', 'review']]);
  assert.equal(pill.getAttribute('title'), 'venture:review');
  // A skill with no plugin is unchanged.
  assert.equal(text(pillOf('alpha')), 'alpha3,990');
  assert.equal(pillOf('alpha').getAttribute('title'), null);
  assert.equal(byClass(pillOf('alpha'), 'ctx-plug').length, 0);
  // No pill with a number: no line.
  show(answer({ ...TIGHT, skills: [skill('gamma', 0, 1)] }, CODEX, CURSOR));
  assert.equal(byClass(main, 'ctx-pillnote').length, 0);
});

test('a skill on the first side warms with its size against the largest there, pill and piece alike', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(TIGHT, CODEX, CURSOR));
  const heat = (node) => node.style['--heat'];
  assert.deepEqual(['alpha', 'beta'].map((name) => [heat(pillOf(name)), heat(pieceOf(name))]), [['1.00', '1.00'], ['0.50', '0.50']]);
  // Name only stays grey: its pill and its piece past the limit.
  assert.equal(heat(pillOf('gamma')), undefined);
  assert.equal(heat(pieceOf('gamma', 'over')), undefined);
  // On a window where gamma is sent too, it warms against alpha.
  const wide = { ...TIGHT.windows[0], tag: 'Estimate', result: { ...TIGHT.windows[0].result, sent: { alpha: 4000, beta: 2000, gamma: 3000 }, over: {}, misfit: null } };
  show(answer({ ...TIGHT, windows: [TIGHT.windows[0], wide] }, CODEX, CURSOR));
  await fire(hits()[1], 'click');
  assert.equal(heat(pillOf('gamma')), '0.75');
  assert.equal(heat(pieceOf('gamma')), '0.75');
  await fire(hits()[0], 'click');
});

test('Details shows no size for a skill whose description Kitden could not read', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const skills = [...TIGHT.skills.slice(0, 2), skill('gamma', 0, 1)];
  show(answer({ ...TIGHT, skills }, CODEX, CURSOR));
  await fire(pillOf('gamma'), 'click');
  assert.match(text(drawer), /SourceYour skills/);
  assert.doesNotMatch(text(drawer), /Size/);
});

test('a pill opens Details with the size, the source and the switch; Name only joins the tray', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(TIGHT, CODEX, CURSOR));
  await fire(pillOf('gamma'), 'click');
  assert.match(text(drawer), /Size2,998 characters/);
  assert.match(text(drawer), /SourceYour skills/);
  assert.match(text(drawer), /Name only frees 2 characters\./);
  const switches = walk(drawer).filter((n) => n.dataset && n.dataset.state);
  assert.deepEqual(switches.map(text), ['On', 'Name only', 'Off']);
  assert.deepEqual(switches.map((n) => n.getAttribute('aria-pressed')), ['true', 'false', 'false']);
  assert.equal(pillOf('gamma').classList.contains('sel'), true);
  queue(PREVIEW, previewed('c1'));
  queue(DRAFT_URL, { status: 200, json: answer({ ...TIGHT, after: AFTER }, CODEX, CURSOR) });
  state.view = 'context';
  await fire(buttonIn(drawer, 'Name only'), 'click');
  await flush();
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual([sent.kind, sent.targets, sent.params], ['skill.rule', [{ client: 'claude_code', item: 'id-gamma' }], { scope: 'all', state: 'name-only' }]);
  assert.equal(tray.rows[0].note, CONTEXT_NOTE);
  // The tray change asks for the estimate after Apply, and the page shows it.
  assert.equal(asked.some((a) => a.url === DRAFT_URL), true);
  assert.equal(text(afterLine()), AFTER.say);
  assert.equal(text(byClass(afterLine(), 'ctx-est')[0]), 'After Apply, estimate:');
  assert.equal(pillOf('beta').classList.contains('lost'), true);
  assert.equal(pillOf('gamma').classList.contains('chg'), true);
  // The bar and the sides follow the estimate: beta is now past the limit, gamma only a name.
  assert.equal(pieceOf('beta'), undefined);
  assert.notEqual(pieceOf('beta', 'over'), undefined);
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha'], ['beta', 'gamma']]);
  // The switch shows the state waiting in the tray (the panel syncs it on each tray change).
  syncTray();
  const now = walk(drawer).filter((n) => n.dataset && n.dataset.state);
  assert.deepEqual(now.map((n) => n.getAttribute('aria-pressed')), ['false', 'true', 'false']);
});

// The skill list limit as the server offers it for TIGHT (specs skill-list-limit and
// limit-line-control): the places the limit line can go, today's first, with the server's words.
const steps = (from, ...more) => [from, ...more];
const STEPS = steps(
  { value: 0.01, limit: 8000, short: 1, say: '1% now · 1 of 3 show only a name', now: true },
  { value: 0.015, limit: 12000, short: 0, say: '1.5% · all 3 fit · about 3,000 more characters per chat' },
  { value: 0.02, limit: 16000, short: 0, say: '2% · all 3 fit · about 3,000 more characters per chat' },
  { value: 0.025, limit: 20000, short: 0, say: '2.5% · all 3 fit · about 3,000 more characters per chat' },
);
const LIMIT = {
  now: 'The default',
  offer: { fraction: 0.015, label: 'Set to 1.5%', say: '1.5%: all 3 skills fit', cost: 'About 3,000 more characters in every chat (about 750 tokens)' },
  back: null,
  note: 'Kitden writes it in your Claude Code user settings, for all projects. Start a new chat to see the new list.',
  why: null,
  param: 'fraction',
  steps: STEPS,
};
const LIMIT_URL = `/api/context?draft=${encodeURIComponent(JSON.stringify({ limits: { claude_code: 0.015 } }))}`;
const LIMIT_AFTER = { ...AFTER, say: 'After Apply, estimate: On a 200K window, every skill would keep its description. gamma gets a description.', gets: ['gamma'], loses: [], budget: 12000 };
const EMPTY_URL = `/api/context?draft=${encodeURIComponent('{}')}`;
const grip = () => byClass(main, 'ctx-grip')[0];
const readout = () => byClass(main, 'ctx-readout')[0];
const nextLine = () => byClass(main, 'ctx-next')[0];
// The bar is 1200 px wide from x 0 (the stand-in's box): a pointer at `pct` % of it.
const at = (pct) => ({ button: 0, pointerId: 1, clientX: (pct / 100) * 1200 });
// The scale of TIGHT with the control: 12,000 (the suggested place) and room for the places past it,
// which share the rest of the bar up to 98%: 2% and 2.5% there.
const SCALE = 12000 * 1.3;
const spotOf = (limit) => (limit / SCALE) * 100;
const PAST = [spotOf(12000) + (98 - spotOf(12000)) / 2, 98];
async function drag(...points) {
  const node = grip();
  await fire(node, 'pointerdown', at(spotOf(8000)));
  for (const point of points) await fire(node, 'pointermove', at(point));
  return node;
}

test('the limit line is the control: a handle, a flag that opens Details, no button under the verdict', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // Nothing to change: the line is only a picture.
  show(answer({ ...TIGHT, limit: { ...LIMIT, offer: null, steps: [] } }, CODEX, CURSOR));
  assert.equal(grip(), undefined);
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  assert.equal(walk(main).some((n) => n.tagName === 'BUTTON' && /limit/i.test(text(n))), false);
  const handle = grip();
  assert.equal(handle.getAttribute('role'), 'slider');
  assert.equal(handle.getAttribute('tabindex'), '0');
  assert.equal(handle.getAttribute('aria-label'), 'Skill list limit');
  assert.equal(handle.getAttribute('aria-valuetext'), '1% now · 1 of 3 show only a name');
  assert.equal(handle.style.left, `${spotOf(8000)}%`);
  assert.equal(nextLine().hidden, true);
  // A press with no move opens Details; so does the flag.
  await fire(handle, 'pointerdown', at(spotOf(8000)));
  await fire(handle, 'pointerup', { ...at(spotOf(8000)), type: 'pointerup' });
  assert.match(text(drawer), /Skill list limit/);
  assert.match(text(drawer), /Suggested1\.5%: all 3 skills fit/);
  assert.match(text(drawer), /CostAbout 3,000 more characters in every chat \(about 750 tokens\)/);
  closePanel({ instant: true });
  const flag = byClass(main, 'ctx-flag')[0];
  assert.equal(flag.classList.contains('act'), true);
  await fire(flag, 'click');
  assert.match(text(drawer), /NowThe default/);
});

test('a drag moves a next-chats line place by place with the server words, snaps, and a release adds the row', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  const handle = await drag(spotOf(8000) + 0.2);
  // Under DRAG_START px: still a press, nothing moves.
  assert.equal(readout().hidden, true);
  await fire(handle, 'pointermove', at(spotOf(12000) - 2.5));
  // Within SNAP of the suggested place: it snaps there; the mark shows where it is.
  assert.equal(text(readout()), '1.5% · all 3 fit · about 3,000 more characters per chat');
  assert.equal(nextLine().hidden, false);
  assert.equal(nextLine().style.left, `${spotOf(12000)}%`);
  assert.equal(byClass(main, 'ctx-mark')[0].hidden, false);
  // The chat's own line stays where it was.
  assert.equal(byClass(main, 'ctx-limit')[0].style.left, `${spotOf(8000)}%`);
  // Past the suggested place the others share the bar's last part: 2%, then 2.5%.
  await fire(handle, 'pointermove', at(PAST[0]));
  assert.equal(text(readout()), '2% · all 3 fit · about 3,000 more characters per chat');
  await fire(handle, 'pointermove', at(PAST[1]));
  assert.equal(text(readout()), '2.5% · all 3 fit · about 3,000 more characters per chat');
  await fire(handle, 'pointermove', at(spotOf(12000) + 1));
  queue(PREVIEW, previewed('c1'));
  queue(LIMIT_URL, { status: 200, json: answer({ ...TIGHT, limit: LIMIT, after: LIMIT_AFTER }, CODEX, CURSOR) });
  state.view = 'context';
  await fire(handle, 'pointerup', { ...at(spotOf(12000) + 1), type: 'pointerup' });
  await flush();
  await flush();
  // The same row as Details' "Set to 1.5%", and no request while it moved.
  const previews = asked.filter((a) => a.url === PREVIEW);
  assert.equal(previews.length, 1);
  assert.deepEqual([previews[0].body.requests[0].kind, previews[0].body.requests[0].params], ['skill.limit', { fraction: 0.015 }]);
  assert.equal(tray.rows[0].note, CONTEXT_NOTE);
  // Drawn again from the tray: the next-chats line waits at 12,000, the chat's line at 8,000.
  assert.equal(nextLine().hidden, false);
  assert.equal(nextLine().style.left, `${spotOf(12000)}%`);
  assert.equal(text(byClass(main, 'ctx-next-tag')[0]), 'Next chats: 12,000 characters');
  assert.equal(grip().style.left, `${spotOf(12000)}%`);
  assert.equal(byClass(main, 'ctx-limit')[0].style.left, `${spotOf(8000)}%`);
  // Dragged back to today's place, the row is taken out.
  const again = grip();
  await fire(again, 'pointerdown', at(spotOf(12000)));
  await fire(again, 'pointermove', at(spotOf(8000)));
  assert.equal(text(readout()), '1% now · 1 of 3 show only a name');
  queue(EMPTY_URL, { status: 200, json: answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR) });
  await fire(again, 'pointerup', { ...at(spotOf(8000)), type: 'pointerup' });
  await flush();
  assert.equal(tray.rows.length, 0);
});

test('Esc during a drag, or a release where it started, changes nothing', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  const handle = await drag(spotOf(12000));
  await fire(handle, 'keydown', { key: 'Escape', stopPropagation() {} });
  assert.equal(readout().hidden, true);
  assert.equal(nextLine().hidden, true);
  assert.equal(handle.style.left, `${spotOf(8000)}%`);
  await fire(handle, 'pointerup', { ...at(spotOf(12000)), type: 'pointerup' });
  const back = await drag(spotOf(12000), spotOf(8000));
  await fire(back, 'pointerup', { ...at(spotOf(8000)), type: 'pointerup' });
  await flush();
  assert.equal(asked.some((a) => a.url === PREVIEW), false);
  assert.equal(tray.rows.length, 0);
});

test('keys move the handle place by place; Enter commits, Esc cancels, Enter with no move opens Details', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  const handle = grip();
  await fire(handle, 'keydown', { key: 'Enter' });
  assert.match(text(drawer), /Skill list limit/);
  closePanel({ instant: true });
  await fire(handle, 'keydown', { key: 'ArrowRight' });
  await fire(handle, 'keydown', { key: 'ArrowRight' });
  assert.equal(text(readout()), '2% · all 3 fit · about 3,000 more characters per chat');
  assert.equal(handle.getAttribute('aria-valuenow'), '16000');
  assert.equal(handle.getAttribute('aria-valuetext'), '2% · all 3 fit · about 3,000 more characters per chat');
  await fire(handle, 'keydown', { key: 'Escape', stopPropagation() {} });
  assert.equal(handle.getAttribute('aria-valuenow'), '8000');
  assert.equal(readout().hidden, true);
  // Home and End go to the first and the last place, as on any slider (04-F12).
  const max = handle.getAttribute('aria-valuemax');
  await fire(handle, 'keydown', { key: 'End' });
  assert.equal(handle.getAttribute('aria-valuenow'), max);
  await fire(handle, 'keydown', { key: 'Home' });
  assert.equal(handle.getAttribute('aria-valuenow'), handle.getAttribute('aria-valuemin'));
  await fire(handle, 'keydown', { key: 'Escape', stopPropagation() {} });
  assert.equal(handle.getAttribute('aria-valuenow'), '8000');
  await fire(handle, 'keydown', { key: 'ArrowRight' });
  queue(PREVIEW, previewed('c1'));
  queue(LIMIT_URL, { status: 200, json: answer({ ...TIGHT, limit: LIMIT, after: LIMIT_AFTER }, CODEX, CURSOR) });
  await fire(handle, 'keydown', { key: 'Enter' });
  await flush();
  assert.deepEqual(asked.find((a) => a.url === PREVIEW).body.requests[0].params, { fraction: 0.015 });
});

// The real list of shares (CLAUDE_SHARES in kitden.context.tables) on TIGHT's window: 1% is 8,000
// characters, so a share is its percent times 800,000.
const SHARES = [0.01, 0.011, 0.012, 0.013, 0.014, 0.015, 0.017, 0.02, 0.025, 0.03, 0.035, 0.04];
const SAY = (share, n) => `${Number((share * 100).toFixed(2))}%`;
const LIST_STEPS = SHARES.map((value, i) => ({
  value,
  limit: Math.round(value * 800000),
  short: i === 0 ? 1 : 0,
  say: i === 0 ? '1% now · 1 of 3 show only a name' : `${SAY(value)} · all 3 fit · about 3,000 more characters per chat`,
  ...(i === 0 ? { now: true } : {}),
}));
const LIST_LIMIT = { ...LIMIT, offer: { ...LIMIT.offer, fraction: 0.011, label: 'Set to 1.1%', say: '1.1%: all 3 skills fit' }, steps: LIST_STEPS };
// The bar of TIGHT with this list: the suggested place is 1.1% (8,800), ten places lie past it.
const LIST_SCALE = Math.max(11000, 8800 * roomFor(10));
const listSpots = () => placesOf(controlOf({ client: 'claude_code', limit: LIST_LIMIT }), (n) => (n / LIST_SCALE) * 100);

test('the twelve places of the list are read out in order, 1.1% and 1.7% among them', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIST_LIMIT }, CODEX, CURSOR));
  const handle = grip();
  const said = [];
  for (let n = 0; n < 11; n += 1) {
    await fire(handle, 'keydown', { key: 'ArrowRight' });
    said.push(text(readout()));
  }
  assert.deepEqual(said.map((say) => say.split(' ')[0]), ['1.1%', '1.2%', '1.3%', '1.4%', '1.5%', '1.7%', '2%', '2.5%', '3%', '3.5%', '4%']);
  assert.equal(said[0], '1.1% · all 3 fit · about 3,000 more characters per chat');
  assert.equal(said[5], '1.7% · all 3 fit · about 3,000 more characters per chat');
  assert.equal(handle.getAttribute('aria-valuenow'), '32000');
  // The last place is the end of the list: another key moves nothing.
  await fire(handle, 'keydown', { key: 'ArrowRight' });
  assert.equal(handle.getAttribute('aria-valuenow'), '32000');
  await fire(handle, 'keydown', { key: 'Escape', stopPropagation() {} });
});

test('a drag goes through the first three places and releases on the third; one on 1.7% adds that row', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIST_LIMIT }, CODEX, CURSOR));
  const spots = listSpots();
  const handle = grip();
  await fire(handle, 'pointerdown', at(spots[0]));
  const said = [];
  for (const spot of [spots[0] + 2, spots[1], spots[2]]) {
    await fire(handle, 'pointermove', at(spot));
    said.push(text(readout()).split(' · ')[0]);
  }
  assert.deepEqual(said, ['1% now', '1.1%', '1.2%']);
  // Further, to the place of 1.7%.
  await fire(handle, 'pointermove', at(spots[6]));
  assert.equal(text(readout()), '1.7% · all 3 fit · about 3,000 more characters per chat');
  queue(PREVIEW, previewed('c1'));
  queue(`/api/context?draft=${encodeURIComponent(JSON.stringify({ limits: { claude_code: 0.017 } }))}`, { status: 200, json: answer({ ...TIGHT, limit: LIST_LIMIT, after: LIMIT_AFTER }, CODEX, CURSOR) });
  await fire(handle, 'pointerup', { ...at(spots[6]), type: 'pointerup' });
  await flush();
  assert.deepEqual(asked.find((a) => a.url === PREVIEW).body.requests[0].params, { fraction: 0.017 });
  assert.equal(text(byClass(main, 'ctx-next-tag')[0]), 'Next chats: 13,600 characters');
});

test('the places stay apart on the bar whichever place is suggested, and the snap keeps the suggested one', () => {
  // A 600 px bar: 2.3 % is 14 px, wider than the handle (12 px).
  for (const offered of [1, 4, 11]) {
    const reach = LIST_STEPS[offered].limit;
    const beyond = LIST_STEPS.filter((step) => step.limit > reach).length;
    const scale = Math.max(11000, reach * roomFor(beyond));
    const control = { steps: LIST_STEPS, here: 0, at: 0, offered, reach, beyond };
    const spots = placesOf(control, (n) => (n / scale) * 100);
    const gaps = spots.slice(1).map((spot, i) => spot - spots[i]);
    assert.ok(Math.min(...gaps) >= 2.3, `offered ${offered}: ${gaps.map((gap) => gap.toFixed(2))}`);
    assert.ok(spots.at(-1) <= 98 + 1e-9 && spots[0] > 0);
    // At the suggested place's own spot and within SNAP of it, the suggested place.
    assert.equal(stepAt(control, spots[offered], (n) => (n / scale) * 100), offered);
    assert.equal(stepAt(control, spots[offered] + 1.9, (n) => (n / scale) * 100), offered);
    // The places on both sides can be had with the pointer.
    for (const i of [offered - 1, offered + 1].filter((n) => n >= 0 && n < 12)) {
      assert.equal(stepAt(control, spots[i], (n) => (n / scale) * 100), i);
    }
  }
});

test('with a share above the default, the line drags back to 1% and adds the Back row; a changed limit is said under the verdict', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const changed = ['The limit was changed after this chat: it is 1.5% now. Start a new chat to see the new list.', 'Estimate: On a 200K window, every skill would keep its description.'];
  const backOnly = {
    ...LIMIT, now: 'Set in Claude Code settings', offer: null, back: { fraction: 'default', label: 'Back to 1%' }, note: null,
    why: null,
    steps: [
      { value: 'default', limit: 8000, short: 1, say: '1%, the default · 1 of 3 show only a name · about 3,000 fewer characters per chat' },
      { value: 0.015, limit: 12000, short: 0, say: '1.5% now · all 3 fit', now: true },
    ],
  };
  // The chat was sent at 1%: its line is at 8,000; today's limit, 12,000, is the next-chats line.
  // Nothing lies past 12,000, so the bar is drawn to 12,000 and a little more.
  const spotOf = (limit) => (limit / (12000 * 1.04)) * 100;
  show(answer({ ...TIGHT, limit: backOnly, changed }, CODEX, CURSOR));
  assert.deepEqual(byClass(main, 'ctx-room').map(text), changed);
  assert.equal(text(byClass(byClass(main, 'ctx-room')[1], 'ctx-est')[0]), 'Estimate:');
  assert.equal(nextLine().hidden, false);
  assert.equal(grip().style.left, `${spotOf(12000)}%`);
  // Details, from the flag, show only Now and Back to 1%.
  await fire(byClass(main, 'ctx-flag')[0], 'click');
  assert.match(text(drawer), /NowSet in Claude Code settings/);
  assert.doesNotMatch(text(drawer), /Suggested|Cost/);
  assert.notEqual(buttonIn(drawer, 'Back to 1%'), undefined);
  closePanel({ instant: true });
  const handle = grip();
  await fire(handle, 'pointerdown', at(spotOf(12000)));
  await fire(handle, 'pointermove', at(spotOf(8000)));
  assert.equal(text(readout()), '1%, the default · 1 of 3 show only a name · about 3,000 fewer characters per chat');
  queue(PREVIEW, previewed('c1'));
  const backUrl = `/api/context?draft=${encodeURIComponent(JSON.stringify({ limits: { claude_code: 'default' } }))}`;
  queue(backUrl, { status: 200, json: answer({ ...TIGHT, limit: backOnly, changed }, CODEX, CURSOR) });
  await fire(handle, 'pointerup', { ...at(spotOf(8000)), type: 'pointerup' });
  await flush();
  assert.deepEqual(asked.find((a) => a.url === PREVIEW).body.requests[0].params, { fraction: 'default' });
});

// Today 1.3% of the 200K window (10,400 characters), as the chat had it; the line also goes down to
// 1.2%, 1.1% and the default. Nothing is suggested: only Back.
const LOWER = {
  ...LIMIT, now: 'Set in Claude Code settings', offer: null, back: { fraction: 'default', label: 'Back to 1%' }, note: null,
  why: null,
  steps: [
    { value: 'default', limit: 8000, short: 1, say: '1%, the default · 1 of 3 show only a name · about 3,000 fewer characters per chat' },
    { value: 0.011, limit: 8800, short: 1, say: '1.1% · 1 of 3 show only a name · about 3,000 fewer characters per chat' },
    { value: 0.012, limit: 9600, short: 0, say: '1.2% · all 3 fit' },
    { value: 0.013, limit: 10400, short: 0, say: '1.3% now · all 3 fit', now: true },
  ],
};
const LOWER_CARD = { ...TIGHT, windows: [{ ...TIGHT.windows[0], budget: 10400 }], limit: LOWER };

test('the places below today\'s limit are to scale, and stay so while a lower place waits in the tray', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // The chat's limit (10,400) plus what was cut (3,000): the bar's scale, all to scale.
  const spotOf = (limit) => (limit / 13400) * 100;
  const pct = (n) => (n / 13400) * 100;
  show(answer(LOWER_CARD, CODEX, CURSOR));
  const control = controlOf(LOWER_CARD);
  assert.deepEqual([control.here, control.at, control.offered, control.reach, control.beyond], [3, 3, -1, 10400, 0]);
  assert.deepEqual(placesOf(control, pct), [8000, 8800, 9600, 10400].map(spotOf));
  // The pointer on a lower place gives that place.
  for (const i of [0, 1, 2, 3]) assert.equal(stepAt(control, spotOf(LOWER.steps[i].limit), pct), i);
  assert.equal(grip().style.left, `${spotOf(10400)}%`);
  // Keys down to 1.1%, then Enter: its row goes to the tray.
  const handle = grip();
  await fire(handle, 'keydown', { key: 'ArrowLeft' });
  await fire(handle, 'keydown', { key: 'ArrowLeft' });
  assert.equal(text(readout()), '1.1% · 1 of 3 show only a name · about 3,000 fewer characters per chat');
  assert.equal(handle.style.left, `${spotOf(8800)}%`);
  queue(PREVIEW, previewed('c1'));
  queue(`/api/context?draft=${encodeURIComponent(JSON.stringify({ limits: { claude_code: 0.011 } }))}`, { status: 200, json: answer(LOWER_CARD, CODEX, CURSOR) });
  await fire(handle, 'keydown', { key: 'Enter' });
  await flush();
  assert.deepEqual(asked.find((a) => a.url === PREVIEW).body.requests[0].params, { fraction: 0.011 });
  // With 1.1% waiting and nothing suggested, the bar still has room up to today's limit: today's
  // place is on the chat's own line, and every place up to it is to scale.
  const waiting = controlOf(LOWER_CARD);
  assert.deepEqual([waiting.at, waiting.reach, waiting.beyond, waiting.waits], [1, 10400, 0, true]);
  assert.deepEqual(placesOf(waiting, pct), [8000, 8800, 9600, 10400].map(spotOf));
  assert.equal(byClass(main, 'ctx-limit')[0].style.left, `${spotOf(10400)}%`);
  assert.equal(grip().style.left, `${spotOf(8800)}%`);
  assert.equal(nextLine().style.left, `${spotOf(8800)}%`);
  assert.equal(text(byClass(main, 'ctx-next-tag')[0]), 'Next chats: 8,800 characters');
});

test('reach is never below the chat\'s own limit line, even when today\'s limit is lower', () => {
  // The chat was sent at 1.5% (12,000); today is 1.3%. The places up to 12,000 are to scale.
  const card = { ...LOWER_CARD, windows: [{ ...TIGHT.windows[0], budget: 12000 }] };
  const control = controlOf(card);
  assert.equal(control.reach, 12000);
  assert.equal(control.beyond, 0);
  const pct = (n) => n / 150;
  assert.deepEqual(placesOf(control, pct), [8000, 8800, 9600, 10400].map(pct));
});

test('the limit line\'s parts move with the bar when it is drawn again, and not on its first draw', async () => {
  await fresh();
  reduced = false;
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  // The first draw: in place at once.
  assert.equal(grip().animations.length, 0);
  assert.equal(byClass(main, 'ctx-limit')[0].animations.length, 0);
  const was = grip().style.left;
  // Drawn again for the same window with a bar of another scale (no place past the suggested one
  // now): the handle and the chat's line move from where they stood, in 240 ms.
  const narrower = { ...LIMIT, steps: LIMIT.steps.slice(0, 2) };
  show(answer({ ...TIGHT, limit: narrower }, CODEX, CURSOR), { again: true });
  const moved = grip().animations;
  assert.equal(moved.length, 1);
  assert.deepEqual(moved[0].keyframes, [{ left: was }, { left: grip().style.left }]);
  assert.equal(moved[0].options.duration, 240);
  assert.equal(byClass(main, 'ctx-limit')[0].animations.length, 1);
  // The next-chats line was hidden and stays hidden: it does not move.
  assert.equal(nextLine().animations.length, 0);
  // A key cuts the carry short, so the handle follows at once.
  await fire(grip(), 'keydown', { key: 'ArrowRight' });
  assert.equal(moved[0].cancelled, true);
  await fire(grip(), 'keydown', { key: 'Escape', stopPropagation() {} });
  reduced = true;
});

test('with no limit line for the chat, the control stands at today\'s limit; Details still work', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const windows = [{ ...TIGHT.windows[0], budget: null }];
  show(answer({ ...TIGHT, windows, limit: LIMIT }, CODEX, CURSOR));
  const flag = byClass(main, 'ctx-flag')[0];
  assert.equal(text(flag), 'Limit now: 8,000 characters');
  assert.notEqual(grip(), undefined);
  await fire(flag, 'click');
  assert.match(text(drawer), /Skill list limit/);
});

// The check failed, so the server counts what all descriptions need: it cannot say how many a limit
// that does not fit them all would still cut (`short` is null).
const COUNTED = {
  ...LIMIT,
  offer: { fraction: 0.02, label: 'Set to 2%', say: '2%: all 3 skills fit', cost: 'About 3,000 more characters in every chat (about 750 tokens)' },
  counted: [
    "Kitden could not rebuild this chat's list exactly, so it counts what all descriptions need.",
    '1 skill has no description Kitden can find; it is counted at the longest, 1,536 characters.',
  ],
  steps: steps(
    { value: 0.01, limit: 8000, short: null, say: '1% now · not all fit', now: true },
    { value: 0.015, limit: 12000, short: null, say: '1.5% · not all fit' },
    { value: 0.02, limit: 16000, short: 0, say: '2% · all 3 fit · about 3,000 more characters per chat' },
  ),
};
const UNCHECKED = { ...TIGHT, checked: false, limit: COUNTED };

test('a place whose count of cut skills is not known says so in the readout and to a screen reader', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(UNCHECKED, CODEX, CURSOR));
  const handle = grip();
  assert.equal(handle.getAttribute('aria-valuetext'), '1% now · not all fit');
  await fire(handle, 'keydown', { key: 'ArrowRight' });
  assert.equal(text(readout()), '1.5% · not all fit');
  assert.equal(handle.getAttribute('aria-valuetext'), '1.5% · not all fit');
  assert.equal(handle.getAttribute('aria-valuenow'), '12000');
  await fire(handle, 'keydown', { key: 'ArrowRight' });
  assert.equal(handle.getAttribute('aria-valuetext'), '2% · all 3 fit · about 3,000 more characters per chat');
  await fire(handle, 'keydown', { key: 'Escape', stopPropagation() {} });
  // Details say it is a count, one quiet line each.
  await fire(byClass(main, 'ctx-flag')[0], 'click');
  assert.deepEqual(byClass(drawer, 'ctx-counted').map(text), COUNTED.counted);
  closePanel({ instant: true });
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  await fire(byClass(main, 'ctx-flag')[0], 'click');
  assert.equal(byClass(drawer, 'ctx-counted').length, 0);
});

test('After Apply by a count: where all fit the picture follows it, else only its sentence shows', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const fits = {
    say: 'After Apply, estimate: On a 200K window, every skill would keep its description. gamma gets a description.',
    gets: ['gamma'], loses: [], budget: 16000,
    result: { short: '', say: '', sent: { alpha: 4000, beta: 2000, gamma: 3000 }, over: {}, used: 9100, size: 9100, room: null, misfit: null },
  };
  show(answer({ ...UNCHECKED, after: fits }, CODEX, CURSOR));
  assert.equal(text(afterLine()), fits.say);
  assert.equal(text(byClass(afterLine(), 'ctx-est')[0]), 'After Apply, estimate:');
  assert.equal(pillOf('gamma').classList.contains('back'), true);
  assert.notEqual(pieceOf('gamma'), undefined);
  const not = { say: 'After Apply, estimate: On a 200K window, about 2 of 10 skills would show only a name. Kitden counted them and cannot tell which.', gets: [], loses: [], budget: 12000, result: null };
  show(answer({ ...UNCHECKED, after: not }, CODEX, CURSOR));
  assert.equal(text(afterLine()), not.say);
  // No claim about which skills fit: the picture and the sides stay the last chat's.
  assert.equal(pieceOf('gamma'), undefined);
  assert.notEqual(pieceOf('gamma', 'over'), undefined);
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha', 'beta'], ['gamma']]);
});

// Codex's limit, in tokens: today's 5,440 (2% of a 272K window), 5,500 fits all, 6,000 more.
const CODEX_LIMIT = {
  now: 'The default',
  offer: { tokens: 5500, label: 'Set to 5,500 tokens', say: '5,500 tokens: no description is cut and no skill is left out', cost: 'About 60 more tokens in every chat' },
  back: null,
  note: 'Kitden writes it in your Codex settings, for all projects. Start a new chat to see the new list.',
  why: null,
  param: 'tokens',
  steps: [
    { value: 5440, limit: 5440, short: 3, say: '5,440 tokens now · 3 of 9 cut short or left out', now: true },
    { value: 5500, limit: 5500, short: 0, say: '5,500 tokens · all 9 fit · about 60 more tokens per chat' },
    { value: 6000, limit: 6000, short: 0, say: '6,000 tokens · all 9 fit · about 60 more tokens per chat' },
  ],
};

test("Codex's limit line works the same, in tokens: drag, snap, release adds a tokens row", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(CLAUDE, { ...CODEX, limit: CODEX_LIMIT }, CURSOR));
  const scale = 5500 * 1.3;
  const spot = (limit) => (limit / scale) * 100;
  const handle = grip();
  assert.equal(handle.getAttribute('aria-valuetext'), '5,440 tokens now · 3 of 9 cut short or left out');
  assert.equal(text(byClass(main, 'ctx-flag')[0]), 'Limit: 5,440 tokens');
  await fire(handle, 'pointerdown', at(spot(5440)));
  await fire(handle, 'pointermove', at(spot(5440) - 1));
  // Today's place stays reachable, though the suggested place is within SNAP of it.
  assert.equal(text(readout()), '5,440 tokens now · 3 of 9 cut short or left out');
  await fire(handle, 'pointermove', at(spot(5500) + 1.5));
  assert.equal(text(readout()), '5,500 tokens · all 9 fit · about 60 more tokens per chat');
  await fire(handle, 'pointermove', at(98));
  assert.equal(text(readout()), '6,000 tokens · all 9 fit · about 60 more tokens per chat');
  await fire(handle, 'pointermove', at(spot(5500) + 1.9));
  queue(PREVIEW, previewed('c1'));
  const url = `/api/context?draft=${encodeURIComponent(JSON.stringify({ limits: { codex: 5500 } }))}`;
  queue(url, { status: 200, json: answer(CLAUDE, { ...CODEX, limit: CODEX_LIMIT }, CURSOR) });
  state.view = 'context';
  await fire(handle, 'pointerup', { ...at(spot(5500) + 1.9), type: 'pointerup' });
  await flush();
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual([sent.kind, sent.targets, sent.params], ['skill.limit', [{ client: 'codex' }], { tokens: 5500 }]);
  assert.equal(asked.some((a) => a.url === url), true);
  // Details from the flag: in tokens, with Set to 5,500 tokens.
  await fire(byClass(main, 'ctx-flag')[0], 'click');
  assert.match(text(drawer), /NowThe default/);
  assert.notEqual(buttonIn(drawer, 'Set to 5,500 tokens'), undefined);
});

test('Details keep Set to 1.5%, which makes the same row and shows pressed', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  await fire(byClass(main, 'ctx-flag')[0], 'click');
  queue(PREVIEW, previewed('c1'));
  queue(LIMIT_URL, { status: 200, json: answer({ ...TIGHT, limit: LIMIT, after: LIMIT_AFTER }, CODEX, CURSOR) });
  await fire(buttonIn(drawer, 'Set to 1.5%'), 'click');
  await flush();
  await flush();
  assert.deepEqual(asked.find((a) => a.url === PREVIEW).body.requests[0].params, { fraction: 0.015 });
  assert.equal(text(afterLine()).startsWith(LIMIT_AFTER.say), true);
  syncTray();
  assert.equal(buttonIn(drawer, 'Set to 1.5%').getAttribute('aria-pressed'), 'true');
  queue(EMPTY_URL, { status: 200, json: answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR) });
  await fire(buttonIn(drawer, 'Set to 1.5%'), 'click');
  await flush();
  assert.equal(tray.rows.length, 0);
});

test('a project\'s own skill asks for a rule in its project', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, skills: [skill('alpha', 3990, 0, { project: 'p9', source: 'Project a' }), skill('beta', 1990, 0), skill('gamma', 2998, 1)] }, CODEX, CURSOR));
  await fire(pillOf('alpha'), 'click');
  assert.match(text(drawer), /SourceProject a/);
  const shown = answer({ ...TIGHT, skills: [skill('alpha', 3990, 0, { project: 'p9' }), skill('beta', 1990, 0), skill('gamma', 2998, 1)] }, CODEX, CURSOR);
  queue(PREVIEW, previewed('c2'));
  queue(`/api/context?draft=${encodeURIComponent(JSON.stringify({ claude_code: { alpha: 'off' } }))}`, { status: 200, json: shown });
  state.view = 'context';
  await fire(buttonIn(drawer, 'Off'), 'click');
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual(sent.params, { scope: 'project', project: 'p9', state: 'off' });
  // The state it has now takes the row out again.
  queue('/api/context', { status: 200, json: shown });
  await fire(buttonIn(drawer, 'On'), 'click');
  await flush();
  assert.equal(tray.rows.length, 0);
});

test('How this is counted is folded, with the lines the server wrote', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(TIGHT, CODEX, CURSOR));
  const how = walk(main).find((n) => n.tagName === 'DETAILS');
  assert.equal(text(how.children[0]), 'How this is counted');
  assert.deepEqual(walk(how).filter((n) => n.tagName === 'LI').map(text), TIGHT.how);
  show(answer({ ...TIGHT, how: [] }, CODEX, CURSOR));
  assert.equal(walk(main).some((n) => n.tagName === 'DETAILS'), false);
});

test('with the check failed there is no estimate card and no After Apply', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const unchecked = { ...TIGHT, checked: false, message: NO_CHECK, windows: [TIGHT.windows[0], CLAUDE.windows[1]], after: AFTER };
  show(answer(unchecked, CODEX, CURSOR));
  assert.equal(cards().length, 1);
  assert.equal(text(main).includes('After Apply'), false);
  assert.equal(text(verdict()), TIGHT.windows[0].result.say);
  assert.equal(pillOf('beta').classList.contains('lost'), false);
});

test('on an estimate window the pills follow that estimate, not the last chat', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const other = {
    title: '1M window', models: 'Opus 5.5', tag: 'Estimate', budget: 30000,
    result: { short: 'All 3 would fit', say: 'Estimate: On a 1M window, every skill would keep its description.', sent: { alpha: 4000, beta: 2000, gamma: 3000 }, over: {}, used: 9100, size: 9100, room: null, misfit: null },
  };
  show(answer({ ...TIGHT, windows: [TIGHT.windows[0], other] }, CODEX, CURSOR));
  await fire(hits()[0], 'click');
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha', 'beta'], ['gamma']]);
  await fire(hits()[1], 'click');
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha', 'beta', 'gamma'], []]);
  await fire(hits()[0], 'click');
});

test('a Codex skill that is off shows Off and offers On, and says it has no Name only', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(CLAUDE, { ...CODEX, skills: [skill('lint', 300, 0, { state: 'off', switch: ['on', 'off'] }), skill('fmt', 200, 0, { switch: ['on', 'off'] })] }, CURSOR));
  await fire(pillOf('lint'), 'click');
  let switches = walk(drawer).filter((n) => n.dataset && n.dataset.state);
  assert.deepEqual(switches.map((n) => [text(n), n.getAttribute('aria-pressed')]), [['On', 'false'], ['Off', 'true']]);
  assert.ok(text(drawer).includes('Codex · all projects'));
  assert.ok(text(drawer).includes('Codex has no Name only setting.'));
  // A copy only one project has: its switch names that copy, never all projects.
  show(answer(CLAUDE, { ...CODEX, skills: [skill('api', 300, 0, { copy_in: 'atlas', switch: ['on', 'off'] })] }, CURSOR));
  await fire(pillOf('api'), 'click');
  assert.ok(text(drawer).includes('Codex · this copy in atlas'));
  assert.ok(!text(drawer).includes('Codex · all projects'));
  show(answer(CLAUDE, { ...CODEX, skills: [skill('lint', 300, 0, { state: 'off', switch: ['on', 'off'] }), skill('fmt', 200, 0, { switch: ['on', 'off'] })] }, CURSOR));
  await fire(pillOf('fmt'), 'click');
  switches = walk(drawer).filter((n) => n.dataset && n.dataset.state);
  assert.deepEqual(switches.map(text), ['On', 'Off']);
});

test('a cut pill says how much of its description was sent', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  const result = { ...CODEX.windows[0].result, sent: { a: 100, b: 90 }, over: { b: 60 }, kept: { b: 342 } };
  const cut = { ...CODEX, windows: [{ ...CODEX.windows[0], result }], skills: [skill('a', 200, 0), skill('b', 570, 1)] };
  show(answer(CLAUDE, cut, CURSOR));
  const [whole, short] = sides().map((n) => pills(n));
  assert.equal(text(whole[0]), 'a200');
  assert.equal(text(short[0]), 'b342 of 570');
  assert.equal(short[0].children[1].getAttribute('title'), '342 of 570 characters sent');
});

test('Details shows the description, the part the agent did not get in grey', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const cut = skill('gamma', 12, 1, { description: 'Makes plans. Long tail.', seen: 12 });
  show(answer({ ...TIGHT, skills: [...TIGHT.skills.slice(0, 2), cut] }, CODEX, CURSOR));
  await fire(pillOf('gamma'), 'click');
  const [box] = byClass(drawer, 'ctx-desc');
  assert.match(text(box), /^DescriptionMakes plans\. Long tail\./);
  assert.deepEqual(byClass(box, 'ctx-cut').map(text), [' Long tail.']);
  assert.match(text(box), /Grey: the part the agent did not get\.$/);
});

test('Details shows a description the agent got whole with nothing grey', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const whole = skill('gamma', 12, 0, { description: 'Makes plans.', seen: null });
  show(answer({ ...TIGHT, skills: [...TIGHT.skills.slice(0, 2), whole] }, CODEX, CURSOR));
  await fire(pillOf('gamma'), 'click');
  const [box] = byClass(drawer, 'ctx-desc');
  assert.equal(text(box), 'DescriptionMakes plans.');
  assert.deepEqual(byClass(box, 'ctx-cut'), []);
});

test('Details counts characters as Python does, so an emoji does not move the grey part', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const cut = skill('gamma', 4, 1, { description: '😀abc', seen: 2 });
  show(answer({ ...TIGHT, skills: [...TIGHT.skills.slice(0, 2), cut] }, CODEX, CURSOR));
  await fire(pillOf('gamma'), 'click');
  const [box] = byClass(drawer, 'ctx-desc');
  assert.deepEqual(byClass(box, 'ctx-cut').map(text), ['bc']);
});

const draftUrl = (states) => `/api/context?draft=${encodeURIComponent(JSON.stringify({ claude_code: states }))}`;
const BUILT_IN = { item: null, source: 'Built into Claude Code', built_in: true };

test('a built-in skill says so on its pill', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, skills: [...TIGHT.skills, skill('dataviz', 1436, 0, BUILT_IN)] }, CODEX, CURSOR));
  const pill = pillOf('dataviz');
  assert.equal(text(pill), 'datavizbuilt-in1,436');
  assert.equal(pill.classList.contains('builtin'), true);
  assert.equal(pill.getAttribute('title'), 'Built into Claude Code');
  assert.equal(pillOf('alpha').classList.contains('builtin'), false);
  assert.equal(pillOf('alpha').getAttribute('title'), null);
});

test('a built-in skill is switched by its name, and the tray change asks for the estimate', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const skills = [...TIGHT.skills, skill('dataviz', 1436, 0, BUILT_IN), skill('loop', 336, 0, BUILT_IN)];
  show(answer({ ...TIGHT, skills }, CODEX, CURSOR));
  await fire(pillOf('dataviz'), 'click');
  queue(PREVIEW, previewed('c1'), previewed('c2'));
  const reply = { status: 200, json: answer({ ...TIGHT, skills }, CODEX, CURSOR) };
  queue(draftUrl({ dataviz: 'off' }), reply);
  queue(draftUrl({ dataviz: 'off', loop: 'name-only' }), reply);
  state.view = 'context';
  await fire(buttonIn(drawer, 'Off'), 'click');
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual([sent.kind, sent.targets, sent.params], ['skill.rule', [{ client: 'claude_code', built_in: 'dataviz' }], { scope: 'all', state: 'off' }]);
  // The draft names the skill, so the server's estimate leaves it out.
  assert.equal(asked.some((a) => a.url === draftUrl({ dataviz: 'off' })), true);
  // Another built-in skill has a row of its own.
  await fire(pillOf('loop'), 'click');
  await fire(buttonIn(drawer, 'Name only'), 'click');
  await flush();
  assert.equal(tray.rows.length, 2);
});

test('a skill that is off stands under Turned off, and its Details turn it on again', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // One kept out of the last list; one turned off after it, which that list still had.
  const gone = skill('dataviz', 0, null, { ...BUILT_IN, state: 'off', note: 'Off: your next chat does not list it.' });
  const late = skill('beta', 1990, 0, { state: 'off' });
  show(answer({ ...TIGHT, skills: [TIGHT.skills[0], late, TIGHT.skills[2], gone] }, CODEX, CURSOR));
  const [off] = byClass(main, 'ctx-off');
  // The user's file turned them off, for all projects: plain Off, though the last chat was in a
  // (round 4, B2; it read "Off in a", as if only there).
  assert.equal(text(byClass(off, 'ctx-off-head')[0]), 'Off');
  // Off now goes there also where the page shows the last chat's list, which still held beta.
  assert.deepEqual(pills(off).map((p) => p.dataset.skill), ['beta', 'dataviz']);
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha'], ['gamma']]);
  await fire(pillOf('dataviz'), 'click');
  assert.match(text(drawer), /Off: your next chat does not list it\./);
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ dataviz: 'on' }), { status: 200, json: answer(TIGHT, CODEX, CURSOR) });
  await fire(buttonIn(drawer, 'On'), 'click');
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual(sent.params, { scope: 'all', state: 'on' });
});

test('nothing turned off draws no Turned off', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(TIGHT, CODEX, CURSOR));
  assert.equal(byClass(main, 'ctx-off').length, 0);
});

const PLUG = { item: 'p1', action: 'plugin.disable', label: 'Turn off plug', say: 'Turns off all of plug: 2 skills and 1 command. About 59 fewer characters in the list.' };

test("a plugin's skill turns its plugin off from Details, and a second press takes the row out", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const tool = skill('plug:tool', 10, 0, { plugin: 'plug', shown: 'tool', switch: [], source: 'Plugin plug', plugin_switch: PLUG });
  show(answer({ ...TIGHT, skills: [...TIGHT.skills, tool] }, CODEX, CURSOR));
  await fire(pillOf('plug:tool'), 'click');
  assert.match(text(drawer), /Turns off all of plug: 2 skills and 1 command\. About 59 fewer characters in the list\./);
  assert.deepEqual(walk(drawer).filter((n) => n.dataset && n.dataset.state), []);
  queue(PREVIEW, previewed('c1'));
  await fire(buttonIn(drawer, 'Turn off plug'), 'click');
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual([sent.kind, sent.targets, sent.params], ['plugin.disable', [{ item: 'p1' }], {}]);
  assert.equal(tray.rows[0].note, CONTEXT_NOTE);
  syncTray();
  assert.equal(buttonIn(drawer, 'Turn off plug').getAttribute('aria-pressed'), 'true');
  assert.equal(buttonIn(drawer, 'Turn off plug').classList.contains('pending'), true);
  await fire(buttonIn(drawer, 'Turn off plug'), 'click');
  await flush();
  assert.equal(tray.rows.length, 0);
});

test("a plugin's switch waiting in the tray asks for the estimate with each of its skills off, from Context or the Library", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const tool = skill('plug:tool', 10, 0, { plugin: 'plug', shown: 'tool', switch: [], plugin_switch: PLUG });
  const start = skill('plug:start', 7, 1, { plugin: 'plug', shown: 'start', switch: [], plugin_switch: PLUG });
  const card = { ...TIGHT, skills: [...TIGHT.skills, tool, start] };
  show(answer(card, CODEX, CURSOR));
  const off = draftUrl({ 'plug:tool': 'off', 'plug:start': 'off' });
  queue(PREVIEW, previewed('c1'));
  queue(off, { status: 200, json: answer({ ...card, after: AFTER }, CODEX, CURSOR) });
  // The Library's row for the plugin is the same row as the one its Details add here.
  await addToTray({ action: 'plugin.disable', targets: [{ item: 'p1' }], params: {} }, {});
  await flush();
  await flush();
  assert.ok(asked.some((a) => a.url === off));
  assert.equal(text(afterLine()), AFTER.say);
});

test('a skill with no plugin switch draws no plugin button', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, skills: [...TIGHT.skills, skill('venture:review', 588, 0, { plugin: 'venture', shown: 'review', switch: [], source: 'venture', plugin_switch: null })] }, CODEX, CURSOR));
  await fire(pillOf('venture:review'), 'click');
  assert.deepEqual(byClass(drawer, 'ctx-plugin'), []);
});

test('on an estimate a skill turned off since the chat stands under Turned off', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // The estimate leaves it out; the last chat's window still lists it.
  const other = window('1M window', '', 'Estimate', 'All 2 would be sent', 'Estimate: On a 1M window, every skill would keep its description.', { budget: 30000 });
  other.result.sent = { alpha: 4000, gamma: 3000 };
  const skills = [TIGHT.skills[0], skill('beta', 1990, 0, { state: 'off' }), TIGHT.skills[2]];
  show(answer({ ...TIGHT, windows: [...TIGHT.windows, other], skills }, CODEX, CURSOR));
  // On the last chat's window too: off now is off, whatever the page can estimate.
  assert.deepEqual(pills(byClass(main, 'ctx-off')[0]).map((p) => p.dataset.skill), ['beta']);
  await fire(hits()[1], 'click');
  assert.deepEqual(sides().map((n) => pills(n).map((p) => p.dataset.skill)), [['alpha', 'gamma'], []]);
  assert.deepEqual(pills(byClass(main, 'ctx-off')[0]).map((p) => p.dataset.skill), ['beta']);
  await fire(hits()[0], 'click');
});

// dataviz is off and in no list; the tray turns it on (`to`), and the server answers with `after`.
async function turnOn(to, after, extra = {}) {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const card = { ...TIGHT, skills: [...TIGHT.skills, skill('dataviz', 0, null, { ...BUILT_IN, state: 'off' })], ...extra };
  show(answer(card, CODEX, CURSOR));
  await fire(pillOf('dataviz'), 'click');
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ dataviz: to }), { status: 200, json: answer({ ...card, after }, CODEX, CURSOR) });
  state.view = 'context';
  await fire(buttonIn(drawer, to === 'on' ? 'On' : 'Name only'), 'click');
  await flush();
  await flush();
}
// The pills on no side, outside Turned off.
const apart = () => byClass(main, 'ctx-apart').filter((n) => !n.classList.contains('ctx-off')).flatMap((n) => pills(n).map((p) => p.dataset.skill));
const placed = () => sides().map((n) => pills(n).map((p) => p.dataset.skill));
const BACK = { ...AFTER, loses: [], result: { ...AFTER.result, sent: { alpha: 4000, beta: 2000, dataviz: 900 }, over: { gamma: 3000 } } };

test('a skill the tray turns on leaves Turned off for its side in the estimate', async () => {
  await turnOn('on', BACK);
  assert.equal(byClass(main, 'ctx-off').length, 0);
  assert.deepEqual(placed(), [['alpha', 'beta', 'dataviz'], ['gamma']]);
  assert.equal(pillOf('dataviz').classList.contains('chg'), true);
});

test('a skill the tray sets to Name only leaves Turned off for that side', async () => {
  const { dataviz, ...sent } = BACK.result.sent;
  await turnOn('name-only', { ...BACK, result: { ...BACK.result, sent } });
  assert.equal(byClass(main, 'ctx-off').length, 0);
  assert.deepEqual(placed(), [['alpha', 'beta'], ['gamma', 'dataviz']]);
});

test('with no estimate a skill the tray turns on stands apart, not under Turned off', async () => {
  await turnOn('on', null);
  assert.equal(byClass(main, 'ctx-off').length, 0);
  assert.deepEqual(placed(), [['alpha', 'beta'], ['gamma']]);
  assert.deepEqual(apart(), ['dataviz']);
  assert.equal(byClass(main, 'ctx-off').length, 0);
  assert.equal(pillOf('dataviz').classList.contains('chg'), true);
});

test("another window's estimate knows nothing of the tray: the skill stands apart there", async () => {
  const other = window('1M window', '', 'Estimate', 'All 3 would be sent', 'Estimate: On a 1M window, every skill would keep its description.', { budget: 30000 });
  other.result.sent = { alpha: 4000, beta: 2000, gamma: 3000 };
  await turnOn('on', BACK, { windows: [...TIGHT.windows, other] });
  await fire(hits()[1], 'click');
  assert.deepEqual(placed(), [['alpha', 'beta', 'gamma'], []]);
  assert.deepEqual(apart(), ['dataviz']);
  assert.equal(byClass(main, 'ctx-off').length, 0);
  await fire(hits()[0], 'click');
});

// The setup changed after the chat: delta was added, so the server expects beta to lose its place and
// alpha and delta to be sent (`now`).
const NOW_LINES = ['Your skills changed after this list was sent. Start a new chat to see the new list.', 'Estimate: On a 200K window, 2 of 4 skills would show only a name. The agent may not use them.'];
const NOW = {
  short: '', say: '', sent: { alpha: 4000, delta: 2500 }, over: { beta: 1992, gamma: 3000 }, used: 6600, size: 11592, room: null, misfit: { kind: 'name', n: 2 }, budget: 8000,
};
const DELTA = skill('delta', 2490, null);
const CHANGED = { ...TIGHT, skills: [...TIGHT.skills, DELTA], changed: NOW_LINES, now: NOW };
const zoomNames = () => byClass(main, 'ctx-zl').map(text);

test('skills changed after the chat: the verdict stays the fact, the picture and the sides show the estimate for now', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(CHANGED, CODEX, CURSOR));
  // The fact: the verdict, the card and its lamp.
  assert.equal(text(verdict()), TIGHT.windows[0].result.say);
  assert.equal(byClass(verdict(), 'ctx-est').length, 0);
  assert.match(text(cards()[0]), /Last chat · Nov 7.*1 of 3 showed only a name/);
  // The estimate, in the place and the style of a changed limit.
  assert.deepEqual(byClass(main, 'ctx-room').map(text), NOW_LINES);
  assert.equal(text(byClass(byClass(main, 'ctx-room')[1], 'ctx-est')[0]), 'Estimate:');
  // The picture says it is one, and it and the sides count what the sentence counts.
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list now, estimate']);
  assert.deepEqual(pieces('over').map((n) => n.dataset.skill), ['beta', 'gamma']);
  assert.deepEqual(pieces('sent').map((n) => n.dataset.skill), ['alpha', 'delta']);
  assert.deepEqual(placed(), [['alpha', 'delta'], ['beta', 'gamma']]);
  assert.deepEqual(apart(), []);
  // With nothing changed, the last chat's own picture.
  show(answer({ ...CHANGED, changed: [], now: null }, CODEX, CURSOR));
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list']);
  assert.deepEqual(placed(), [['alpha', 'beta'], ['gamma']]);
  assert.deepEqual(apart(), ['delta']);
});

test('the estimate for now gives the room left, in place of the chat\'s', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const now = { ...NOW, sent: { alpha: 4000, beta: 2000, delta: 1200 }, over: {}, used: 7300, size: 7300, misfit: null, room: 'Estimate: about 700 characters left before the limit.' };
  const fact = { ...TIGHT.windows[0], result: { ...TIGHT.windows[0].result, room: 'Estimate: about 9 characters left before the limit.' } };
  show(answer({ ...CHANGED, windows: [fact], now }, CODEX, CURSOR));
  assert.deepEqual(byClass(main, 'ctx-room').map(text), [...NOW_LINES, now.room]);
});

test('a skill turned off or set to Name only after the chat is where the estimate for now has it', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const skills = [skill('alpha', 3990, 0, { state: 'off' }), skill('beta', 1990, 0, { state: 'name-only' }), TIGHT.skills[2], skill('asked', 10, 0, { state: 'user-invocable-only' })];
  const now = { ...NOW, sent: { gamma: 3000 }, over: {}, used: 3100, size: 3100, misfit: null };
  show(answer({ ...CHANGED, skills, now }, CODEX, CURSOR));
  assert.deepEqual(placed(), [['gamma'], ['beta']]);
  assert.deepEqual(pills(byClass(main, 'ctx-off')[0]).map((p) => p.dataset.skill), ['alpha']);
  // Asked for only: in no list, so on no side.
  assert.deepEqual(apart(), ['asked']);
});

// Codex: lint was added after the chat and would be cut, note was added and fits, gone was turned off
// and link's line is not known to the server.
const CODEX_NOW = {
  short: '', say: '', sent: { a: 100, b: 90, lint: 80, note: 20 }, over: { b: 60, lint: 70 }, kept: { b: 342, lint: 340 }, used: 300, size: 430, room: null, misfit: { kind: 'cut', n: 2 }, budget: 5440,
};
const CODEX_CHANGED = {
  ...CODEX,
  skills: [skill('a', 200, 0), skill('b', 570, 1), skill('gone', 90, 0, { state: 'off', switch: [] }), skill('lint', 560, null), skill('note', 40, null), skill('link', 60, null)],
  changed: NOW_LINES, now: CODEX_NOW,
};

test('Codex skills added or turned off after the chat are where the estimate for now has them', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(CLAUDE, CODEX_CHANGED, CURSOR));
  assert.equal(text(verdict()), CODEX.windows[0].result.say);
  assert.deepEqual(byClass(main, 'ctx-room').map(text), NOW_LINES);
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list now, estimate']);
  assert.deepEqual(placed(), [['a', 'note'], ['b', 'lint']]);
  assert.deepEqual(pieces('over').map((n) => n.dataset.skill), ['b', 'lint']);
  assert.equal(text(pillOf('lint')), 'lint340 of 560');
  assert.deepEqual(pills(byClass(main, 'ctx-off')[0]).map((p) => p.dataset.skill), ['gone']);
  assert.deepEqual(apart(), ['link']);
  // With no estimate, the last chat's own picture; what is off now is still under Turned off.
  show(answer(CLAUDE, { ...CODEX_CHANGED, changed: [], now: null }, CURSOR));
  assert.deepEqual(placed(), [['a'], ['b']]);
  assert.deepEqual(pills(byClass(main, 'ctx-off')[0]).map((p) => p.dataset.skill), ['gone']);
  assert.deepEqual(apart(), ['lint', 'note', 'link']);
});

test('changes in the preview take the place of the estimate for now', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const after = { ...AFTER, loses: [], result: { ...AFTER.result, sent: { alpha: 4000, beta: 2000, delta: 1200 }, over: { gamma: 3000 } } };
  show(answer({ ...CHANGED, after }, CODEX, CURSOR));
  assert.equal(text(afterLine()), AFTER.say);
  assert.deepEqual(byClass(main, 'ctx-room').map(text), [AFTER.say]);
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list after Apply, estimate']);
  // delta, not in the last list, has its side in the estimate after Apply too.
  assert.deepEqual(placed(), [['alpha', 'beta', 'delta'], ['gamma']]);
});

test("another window's estimate places a skill the last list did not hold", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const other = window('1M window', '', 'Estimate', 'All 4 would fit', 'Estimate: On a 1M window, every skill would keep its description.', { budget: 30000 });
  other.result.sent = { alpha: 4000, beta: 2000, gamma: 3000, delta: 2500 };
  show(answer({ ...CHANGED, windows: [...TIGHT.windows, other] }, CODEX, CURSOR));
  await fire(hits()[1], 'click');
  assert.deepEqual(placed(), [['alpha', 'beta', 'gamma', 'delta'], []]);
  assert.deepEqual(byClass(main, 'ctx-room').map(text), [other.result.say]);
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list, estimate']);
  await fire(hits()[0], 'click');
});

test('what does not fit a lower limit starts past that limit, not past the chat\'s', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const card = { ...CHANGED, windows: [{ ...TIGHT.windows[0], budget: 16000 }], now: { ...NOW, used: 7900 } };
  show(answer(card, CODEX, CURSOR));
  // The bar is drawn to the chat's 16,000; the estimate goes by 8,000.
  assert.equal(parseFloat(pieceOf('beta', 'over').style.left).toFixed(3), (8000 / 16000 * 100).toFixed(3));
});

test('what does not fit a raised limit starts past that limit, for the setup now and after Apply', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // The chat's limit is 8,000. 12,000 is the limit now, or the one waiting: 11,000 of it are used, and
  // gamma's 3,000 have no room in the rest.
  const result = { ...NOW, sent: { alpha: 8000, beta: 2900 }, over: { gamma: 3000 }, used: 11000, size: 14000, misfit: { kind: 'name', n: 1 } };
  const start = (12000 / 15000 * 100).toFixed(3);
  show(answer({ ...CHANGED, now: { ...result, budget: 12000 } }, CODEX, CURSOR));
  assert.equal(parseFloat(pieceOf('gamma', 'over').style.left).toFixed(3), start);
  show(answer({ ...CHANGED, now: null, changed: [], after: { ...AFTER, result, budget: 12000 } }, CODEX, CURSOR));
  assert.equal(parseFloat(pieceOf('gamma', 'over').style.left).toFixed(3), start);
});

test('while changes wait the handle stays with nothing to suggest', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const waiting = STEPS.map((s) => ({ ...s, short: 0, say: s.now ? '1% now · all 2 fit' : `${s.say.split(' ')[0]} · all 2 fit` }));
  show(answer({ ...TIGHT, limit: { ...LIMIT, offer: null, steps: waiting } }, CODEX, CURSOR));
  assert.equal(grip().getAttribute('aria-valuetext'), '1% now · all 2 fit');
  await fire(byClass(main, 'ctx-flag')[0], 'click');
  assert.match(text(drawer), /NowThe default/);
  assert.doesNotMatch(text(drawer), /Suggested|Cost|Set to/);
  closePanel({ instant: true });
});

// A plugin goes off as a whole (spec context-by-source, the owner's words of 2026-11-26): its
// skills go together, the row says what goes with it, and its skill's Details name the plugin.
const WHOLE = { item: 'p1', action: 'plugin.disable', label: 'Turn off plug', goes: 'Turns off all of plug: 2 skills and 1 command.', say: 'Turns off all of plug: 2 skills and 1 command. About 59 fewer characters in the list.' };
const BACK_ON = { item: 'p2', action: 'plugin.enable', label: 'Turn on plug2', goes: 'Turns on all of plug2: 1 skill.', say: 'Turns on all of plug2: 1 skill.' };
const plugged = () => {
  const tool = skill('plug:tool', 1990, 0, { plugin: 'plug', shown: 'tool', switch: [], source: 'Plugin plug', plugin_switch: WHOLE, note: "A plugin's skill follows its plugin: it has no switch of its own." });
  const start = skill('plug:start', 790, 1, { plugin: 'plug', shown: 'start', switch: [], source: 'Plugin plug', plugin_switch: WHOLE });
  const old = skill('plug2:old', 490, 0, { plugin: 'plug2', shown: 'old', switch: [], source: 'Plugin plug2', plugin_switch: BACK_ON, state: 'off' });
  return { ...TIGHT, skills: [...TIGHT.skills, tool, start, old] };
};
const shelf = (name) => byClass(main, 'ctx-off').find((n) => n.getAttribute('aria-label') === name);

test("a plugin skill's Details name the plugin first and say the switch is the plugin's", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(plugged(), CODEX, CURSOR));
  await fire(pillOf('plug:tool'), 'click');
  const facts = walk(drawer).filter((n) => n.tagName === 'DT').map(text);
  assert.equal(facts[0], 'Plugin');
  assert.match(text(drawer), /The switch is plug's: it turns the whole plugin off, not one skill\./);
  assert.doesNotMatch(text(drawer), /it has no switch of its own/);
});

test('a skill Claude Code has no record of using says "not used" on its pill, quietly', async () => {
  // Round 4, B4 (J-02): the use was only in each skill's Details, thirteen clicks to find ten.
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const unused = { unused: true, used: 'Claude Code has no record of its use' };
  const off = skill('delta', 900, 0, { ...unused, state: 'off' });
  const fixed = skill('eps', 700, 0, { ...unused, switch: [] });
  show(answer({ ...TIGHT, skills: [TIGHT.skills[0], skill('beta', 1990, 0, unused), TIGHT.skills[2], off, fixed] }, CODEX, CURSOR));
  const tags = (name) => byClass(pillOf(name), 'ctx-tag').map(text);
  assert.deepEqual(tags('beta'), ['not used']);
  assert.equal(byClass(pillOf('beta'), 'ctx-tag')[0].getAttribute('title'), 'Claude Code has no record of its use');
  assert.deepEqual(tags('alpha'), []);
  // Off already, or with no switch to pick: no mark.
  assert.ok(!tags('delta').includes('not used'));
  assert.deepEqual(tags('eps'), []);
});

test('a skill that project a\'s own settings turn off reads Off in a, with All projects picked', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const held = skill('beta', 1990, 0, { state: 'off', held: true });
  show(answer({ ...TIGHT, skills: [TIGHT.skills[0], held, TIGHT.skills[2]] }, CODEX, CURSOR));
  const [off] = byClass(main, 'ctx-off');
  assert.equal(text(byClass(off, 'ctx-off-head')[0]), 'Off in a');
  // With one turned off for all projects beside it, the shelf says plain Off.
  const mine = skill('delta', 900, 0, { state: 'off' });
  show(answer({ ...TIGHT, skills: [TIGHT.skills[0], held, mine, TIGHT.skills[2]] }, CODEX, CURSOR));
  assert.equal(text(byClass(byClass(main, 'ctx-off')[0], 'ctx-off-head')[0]), 'Off');
});

test('with a project picked that has no chat of its own, its own settings read plain Off', async () => {
  // The chat was in a; b is picked, so each state is b's (round 5, N1): not "Off in a".
  await fresh();
  const projects = data.projects;
  data.projects = [{ id: 'p2', path: '/work/b' }];
  try {
    state.project = 'p2';
    state.selected = { kind: 'client', name: 'claude_code' };
    const held = skill('beta', 1990, 0, { state: 'off', held: true });
    show(answer({ ...TIGHT, skills: [TIGHT.skills[0], held, TIGHT.skills[2]] }, CODEX, CURSOR));
    const [off] = byClass(main, 'ctx-off');
    assert.equal(text(byClass(off, 'ctx-off-head')[0]), 'Off');
  } finally {
    data.projects = projects;
    state.project = '';
  }
});

test('while the plugin\'s switch waits, all of its skills go off together, and its row says what goes', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const card = plugged();
  show(answer(card, CODEX, CURSOR));
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ 'plug:tool': 'off', 'plug:start': 'off', }), { status: 200, json: answer(card, CODEX, CURSOR) });
  await fire(pillOf('plug:tool'), 'click');
  await fire(buttonIn(drawer, 'Turn off plug'), 'click');
  await flush();
  await flush();
  assert.equal(tray.rows[0].goes, WHOLE.goes);
  const going = shelf('Off · in preview');
  const row = byClass(going, 'ctx-offplug')[0];
  assert.equal(text(byClass(row, 'ctx-offline')[0]), 'plug · 2 skills');
  assert.deepEqual(pills(row).map((p) => p.dataset.skill), ['plug:tool', 'plug:start']);
  syncTray();
  assert.equal(buttonIn(row, 'Turn off plug').getAttribute('aria-pressed'), 'true');
  // An off plugin waits in one place too, with one way back.
  const off = byClass(shelf('Off'), 'ctx-offplug')[0];
  assert.equal(text(byClass(off, 'ctx-offline')[0]), 'plug2 · 1 skill');
  assert.ok(buttonIn(off, 'Turn on plug2'));
});

// The skills by where they come from (spec context-by-source): Claude Code on TIGHT, with alpha and
// gamma in Your skills and the plugin plug's two skills, one sent, one only a name; and plug2, off.
const P1 = { item: 'p1', action: 'plugin.disable', label: 'Turn off plug', say: null };
const P2 = { item: 'p2', action: 'plugin.enable', label: 'Turn on plug2', say: null };
const GROUPED = {
  ...TIGHT,
  windows: [{ ...TIGHT.windows[0], result: { ...TIGHT.windows[0].result, sent: { alpha: 4000, 'plug:tool': 2000, 'plug2:old': 500 }, over: { gamma: 3000, 'plug:start': 800 } } }],
  skills: [
    skill('alpha', 3990, 0, { group: 'own' }), skill('gamma', 2998, 1, { group: 'own' }),
    skill('plug:tool', 1990, 0, { group: 'plugin:plug@m', plugin: 'plug', shown: 'tool', switch: [], plugin_switch: P1 }),
    skill('plug:start', 790, 1, { group: 'plugin:plug@m', plugin: 'plug', shown: 'start', switch: [], plugin_switch: P1 }),
    skill('plug2:old', 490, 0, { group: 'plugin:plug2@m', plugin: 'plug2', shown: 'old', switch: [], plugin_switch: P2, state: 'off' }),
  ],
  groups: [
    { key: 'own', kind: 'own', name: 'Your skills', from: null, lookup: null, switch: null, why: null, skills: ['alpha', 'gamma'] },
    { key: 'plugin:plug@m', kind: 'plugin', name: 'plug', from: 'm', lookup: 'plug@m', switch: P1, why: null, skills: ['plug:tool', 'plug:start'] },
    { key: 'plugin:plug2@m', kind: 'plugin', name: 'plug2', from: 'm', lookup: 'plug2@m', switch: P2, why: null, skills: ['plug2:old'] },
  ],
};
const groupBoxes = () => byClass(main, 'ctx-group');
const headOf = (key) => groupBoxes().find((n) => n.dataset.group === key);
const toggleOf = (key) => byClass(headOf(key), 'ctx-gtoggle')[0];

test('the skills are grouped by source, largest first, each header saying what it takes; the two boxes are gone', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(GROUPED, CODEX, CURSOR));
  assert.equal(byClass(main, 'ctx-side').length, 0);
  assert.deepEqual(groupBoxes().map((n) => n.dataset.group), ['own', 'plugin:plug@m', 'plugin:plug2@m']);
  assert.equal(text(byClass(headOf('own'), 'ctx-gmeta')[0]), '2 skills4,000 characters1 showed only a name');
  assert.equal(text(byClass(headOf('plugin:plug@m'), 'ctx-gfrom')[0]), 'm');
  // Off now, also where the page shows the last chat's list: the header says Off, the pills too.
  assert.equal(headOf('plugin:plug2@m').classList.contains('off'), true);
  assert.equal(text(byClass(headOf('plugin:plug2@m'), 'ctx-gmeta')[0]), 'Offwas 1 skill, 500 characters in your last chat');
  assert.equal(pillOf('plug2:old').classList.contains('off'), true);
  assert.equal(pillOf('gamma').classList.contains('lo'), true);
  // In its group a plugin's skill shows its own name only.
  assert.equal(text(pillOf('plug:tool')), 'tool1,990');
  // Three groups: open. The header is a button that opens and closes its group.
  const toggle = toggleOf('own');
  assert.equal(toggle.getAttribute('aria-expanded'), 'true');
  assert.match(toggle.getAttribute('aria-label'), /^Hide the skills of Your skills: 2 skills, 4,000 characters, 1 showed only a name$/);
  await fire(toggle, 'click');
  assert.equal(toggle.getAttribute('aria-expanded'), 'false');
  // It stays closed across a redraw.
  show(answer(GROUPED, CODEX, CURSOR), { again: true });
  assert.equal(toggleOf('own').getAttribute('aria-expanded'), 'false');
  assert.equal(toggleOf('plugin:plug@m').getAttribute('aria-expanded'), 'true');
});

test('more than three groups start closed', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const extra = [1, 2].map((n) => ({ key: `x${n}`, kind: 'own', name: `X${n}`, from: null, lookup: null, switch: null, why: null, skills: [] }));
  show(answer({ ...GROUPED, groups: [...GROUPED.groups, ...extra] }, CODEX, CURSOR));
  assert.deepEqual(groupBoxes().map((n) => byClass(n, 'ctx-gtoggle')[0].getAttribute('aria-expanded')), ['false', 'false', 'false', 'false', 'false']);
});

test("a group's switch is its plugin's own: the same tray row as its skill's Details, and it counts in the estimate", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(GROUPED, CODEX, CURSOR));
  const press = () => byClass(headOf('plugin:plug@m'), 'ctx-gswitch')[0];
  assert.equal(press().getAttribute('aria-label'), 'Turn off plug');
  // The Library's words: the switch says its scope.
  assert.equal(text(press()), 'Turn off for all projects…');
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ 'plug:tool': 'off', 'plug:start': 'off' }), { status: 200, json: answer({ ...GROUPED, after: AFTER }, CODEX, CURSOR) });
  await fire(press(), 'click');
  await flush();
  await flush();
  const sent = asked.find((a) => a.url === PREVIEW).body.requests[0];
  assert.deepEqual([sent.kind, sent.targets, sent.params], ['plugin.disable', [{ item: 'p1' }], {}]);
  assert.equal(tray.rows.length, 1);
  assert.equal(text(afterLine()), AFTER.say);
  syncTray();
  assert.equal(press().getAttribute('aria-pressed'), 'true');
  assert.equal(headOf('plugin:plug@m').classList.contains('going'), true);
  // The Details of its skill show the same row pressed.
  await fire(pillOf('plug:tool'), 'click');
  syncTray();
  assert.equal(buttonIn(drawer, 'Turn off plug').getAttribute('aria-pressed'), 'true');
  await fire(press(), 'click');
  await flush();
  assert.equal(tray.rows.length, 0);
});

test("a plugin group's name opens the Library with that plugin, whose Details open there", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(GROUPED, CODEX, CURSOR));
  const name = byClass(headOf('plugin:plug@m'), 'ctx-gname')[0];
  assert.equal(name.getAttribute('aria-label'), 'plug: Details in the Library');
  assert.equal(byClass(headOf('own'), 'ctx-gname')[0].tagName, 'SPAN');
  await fire(name, 'click');
  await flush();
  assert.deepEqual([state.view, state.mode], ['library', '']);
  assert.deepEqual(state.selected, { kind: 'plugin', name: 'plug@m' });
  assert.equal(arrival.pending, true);
});

test("the Library's link opens Context on the group, opened and focused", async () => {
  await fresh();
  const { openContextGroup } = await import('../../src/kitden/web/static/js/context.js');
  const extra = [1, 2].map((n) => ({ key: `x${n}`, kind: 'own', name: `X${n}`, from: null, lookup: null, switch: null, why: null, skills: [] }));
  const read = answer({ ...GROUPED, groups: [...GROUPED.groups, ...extra] }, CODEX, CURSOR);
  data.context = read;
  data.scope.context = state.project;
  queue('/api/context', { status: 200, json: read });
  state.view = 'overview';
  openContextGroup('claude_code', 'plugin:plug@m');
  assert.equal(state.view, 'context');
  // The place change draws the page; a draw again keeps the group open.
  if (!groupBoxes().length) show(data.context);
  await flush();
  frames.splice(0).forEach((fn) => fn());
  assert.equal(toggleOf('plugin:plug@m').getAttribute('aria-expanded'), 'true');
  assert.equal(toggleOf('own').getAttribute('aria-expanded'), 'false');
  assert.equal(headOf('plugin:plug@m').classList.contains('arrive'), true);
  assert.equal(globalThis.document.activeElement, toggleOf('plugin:plug@m'));
});

test('a plugin the preview adds to a client shows its skills under Added · in preview', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  const plugin = { kind: 'plugin', name: 'kit', plugin: 'kit@m', items: {}, inside: { skills: ['draw', 'plan'] } };
  Object.assign(data, { libraryMap: { groups: [{ items: [plugin] }] } });
  data.scope.libraryMap = state.project;
  tray.rows = [{ key: 'add-kit', body: { action: 'plugin.install', targets: [{ client: 'codex' }], params: { plugin: 'kit@m' } }, part: {} }];
  try {
    show(answer(CLAUDE, CODEX, CURSOR));
    const added = byClass(main, 'ctx-off').find((n) => n.getAttribute('aria-label') === 'Added · in preview');
    assert.deepEqual(byClass(added, 'ctx-pill').map(text), ['kit:draw', 'kit:plan']);
  } finally {
    tray.rows = [];
    data.libraryMap = null;
  }
});

test("a skill added to a folder another client reads shows under that client's Added too", async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'cursor' };
  const steps = [{ client: 'codex', reaches: ['codex', 'cursor'] }];
  tray.rows = [{ key: 'add-tidy', body: { action: 'skill.install', targets: [{ client: 'codex' }], params: { skill: 'tidy@m' } }, part: { steps } }];
  try {
    show(answer(CLAUDE, CODEX, CURSOR));
    const added = byClass(main, 'ctx-off').find((n) => n.getAttribute('aria-label') === 'Added · in preview');
    assert.deepEqual(byClass(added, 'ctx-pill').map(text), ['tidy']);
  } finally {
    tray.rows = [];
  }
});

// Picking several skills (spec part 5): Your skills with alpha, held (no switch of its own) and
// gamma sent, beta only a name; a project's group with delta and epsilon; and plug, whose skills
// have no switch of their own.
const { CONTEXT_PICK_TIP } = await import('../../src/kitden/web/static/js/words.js');
const HELD = { switch: [], source: 'Held by a policy' };
const PICKS = {
  ...GROUPED,
  windows: [{ ...GROUPED.windows[0], result: { ...GROUPED.windows[0].result, sent: { alpha: 4000, held: 500, gamma: 3000, delta: 300, epsilon: 200, 'plug:tool': 2000 }, over: { beta: 2000, 'plug:start': 800 } } }],
  skills: [
    skill('alpha', 3990, 0, { group: 'own' }), skill('held', 490, 0, { group: 'own', ...HELD }), skill('gamma', 2998, 0, { group: 'own' }), skill('beta', 1990, 1, { group: 'own' }),
    skill('delta', 290, 0, { group: 'mine' }), skill('epsilon', 190, 0, { group: 'mine' }),
    ...GROUPED.skills.filter((s) => s.group === 'plugin:plug@m'),
  ],
  groups: [
    { ...GROUPED.groups[0], skills: ['alpha', 'held', 'gamma', 'beta'] },
    { key: 'mine', kind: 'own', name: 'Project a', from: null, lookup: null, switch: null, why: null, skills: ['delta', 'epsilon'] },
    GROUPED.groups[1],
  ],
};
const ownGroup = (skills) => ({ key: 'own', kind: 'own', name: 'Your skills', from: null, lookup: null, switch: null, why: null, skills });
const CODEX_PICKS = {
  ...CODEX,
  skills: [skill('lint', 300, 0, { state: 'off', switch: ['on', 'off'], group: 'own' }), skill('tidy', 200, 0, { switch: ['on', 'off'], group: 'own' })],
  groups: [ownGroup(['lint', 'tidy'])],
};
const codexDraft = (states) => `/api/context?draft=${encodeURIComponent(JSON.stringify({ codex: states }))}`;
const pickBar = () => byClass(main, 'ctx-picked').find((n) => !n.hidden);
const barText = () => text(pickBar().children[0]);
const pickedNames = () => pills().filter((n) => n.classList.contains('picked')).map((n) => n.dataset.skill);
const press = (name, keys = {}) => fire(pillOf(name), 'click', keys);
const showPicks = (card = PICKS, opts = {}) => show(answer(card, CODEX, CURSOR), opts);
// A key heard on the whole page, as the browser hands it to each listener until one stops it.
function pageKey(key) {
  let stopped = false;
  const event = { key, target: globalThis.document.body, preventDefault() {}, stopPropagation() { stopped = true; } };
  for (const fn of pageKeys) {
    fn(event);
    if (stopped) break;
  }
  return stopped;
}
async function onClaude() {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
}

test('Cmd-click picks a pill without opening Details; a plain click still opens them', async () => {
  await onClaude();
  showPicks();
  let prevented = 0;
  const held = { metaKey: true, preventDefault() { prevented += 1; } };
  await fire(pillOf('alpha'), 'mousedown', held);
  await press('alpha', held);
  assert.deepEqual(pickedNames(), ['alpha']);
  assert.equal(prevented, 2);
  assert.equal(isPanelOpen(), false);
  assert.equal(barText(), '1 selected');
  const buttons = walk(pickBar()).filter((n) => n.tagName === 'BUTTON');
  assert.deepEqual(buttons.map(text), ['Turn off', 'Turn on', 'Clear']);
  assert.deepEqual(buttons.map((n) => n.dataset.tip), [CONTEXT_PICK_TIP, CONTEXT_PICK_TIP, undefined]);
  // A screen reader hears that the pill is picked; the eye sees a check over its corner.
  assert.deepEqual(byClass(pillOf('alpha'), 'sr-only').map(text), [', selected']);
  assert.equal(byClass(pillOf('alpha'), 'ctx-pickmark')[0].getAttribute('aria-hidden'), 'true');
  assert.equal(byClass(pillOf('gamma'), 'ctx-pickmark').length, 0);
  assert.deepEqual(byClass(pillOf('gamma'), 'sr-only').map(text), []);
  await press('beta');
  assert.equal(isPanelOpen(), true);
  assert.match(text(drawer), /beta/);
  assert.deepEqual(pickedNames(), ['alpha']);
  closePanel({ instant: true });
  // Ctrl works the same, and a second press lets the pill go.
  await press('gamma', { ctrlKey: true });
  assert.deepEqual(pickedNames(), ['alpha', 'gamma']);
  await press('alpha', { ctrlKey: true });
  assert.deepEqual(pickedNames(), ['gamma']);
  assert.equal(isPanelOpen(), false);
  await fire(buttonIn(pickBar(), 'Clear'), 'click');
  assert.deepEqual(pickedNames(), []);
  assert.equal(pickBar(), undefined);
  // A plain press on a pill, with nothing held, does not stop its default.
  let plain = 0;
  await fire(pillOf('alpha'), 'mousedown', { preventDefault() { plain += 1; } });
  assert.equal(plain, 0);
});

test('a pill with no switch of its own cannot be picked', async () => {
  await onClaude();
  showPicks();
  await press('plug:tool', { metaKey: true });
  await press('held', { shiftKey: true });
  assert.deepEqual(pickedNames(), []);
  assert.equal(pickBar(), undefined);
  assert.equal(isPanelOpen(), false);
  await press('alpha', { metaKey: true });
  await press('gamma', { shiftKey: true });
  assert.deepEqual(pickedNames(), ['alpha', 'gamma']);
  assert.equal(barText(), "2 selected · 1 can't be picked: its Details say why");
  assert.equal(isPanelOpen(), false);
});

test('shift-click in another group picks only that pill', async () => {
  await onClaude();
  showPicks();
  // With nothing picked, Shift-click picks just that pill: no run from the group's first.
  await press('gamma', { shiftKey: true });
  assert.deepEqual(pickedNames(), ['gamma']);
  await press('gamma', { metaKey: true });
  await press('alpha', { metaKey: true });
  await press('epsilon', { shiftKey: true });
  assert.deepEqual(pickedNames(), ['alpha', 'epsilon']);
  // Now the anchor is in that group: a run there.
  await press('delta', { shiftKey: true });
  assert.deepEqual(pickedNames(), ['alpha', 'delta', 'epsilon']);
});

test('Shift+Space picks a focused pill and opens no Details; Space and Enter are left to the pill', async () => {
  await onClaude();
  showPicks();
  let prevented = 0;
  const shiftSpace = { key: ' ', shiftKey: true, preventDefault() { prevented += 1; } };
  await fire(pillOf('alpha'), 'keydown', shiftSpace);
  await fire(pillOf('alpha'), 'keyup', shiftSpace);
  assert.deepEqual(pickedNames(), ['alpha']);
  assert.equal(prevented, 2);
  assert.equal(isPanelOpen(), false);
  // Shift let go before Space: the press is still the pick's, not a click.
  await fire(pillOf('gamma'), 'keydown', shiftSpace);
  await fire(pillOf('gamma'), 'keyup', { key: ' ', shiftKey: false, preventDefault() { prevented += 1; } });
  assert.equal(prevented, 4);
  assert.deepEqual(pickedNames(), ['alpha', 'gamma']);
  await fire(pillOf('alpha'), 'keydown', shiftSpace);
  assert.deepEqual(pickedNames(), ['gamma']);
  // A pill with no switch of its own: nothing.
  await fire(pillOf('held'), 'keydown', shiftSpace);
  assert.deepEqual(pickedNames(), ['gamma']);
  let plain = 0;
  for (const key of [' ', 'Enter']) {
    await fire(pillOf('beta'), 'keydown', { key, preventDefault() { plain += 1; } });
    await fire(pillOf('beta'), 'keyup', { key, preventDefault() { plain += 1; } });
  }
  assert.equal(plain, 0);
  assert.deepEqual(pickedNames(), ['gamma']);
});

test('Turn off adds one skill.rule row per skill, as its Details switch would', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('beta', { metaKey: true });
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ alpha: 'off', beta: 'off' }), { status: 200, json: answer(PICKS, CODEX, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn off'), 'click');
  await flush();
  const asks = asked.filter((a) => a.url === PREVIEW);
  assert.equal(asks.length, 1);
  assert.deepEqual(asks[0].body.requests.map((r) => [r.kind, r.targets, r.params]), [
    ['skill.rule', [{ client: 'claude_code', item: 'id-alpha' }], { scope: 'all', state: 'off' }],
    ['skill.rule', [{ client: 'claude_code', item: 'id-beta' }], { scope: 'all', state: 'off' }],
  ]);
  assert.equal(pickBar(), undefined);
  assert.deepEqual(pickedNames(), []);
  assert.ok(tray.rows.every((row) => row.note === CONTEXT_NOTE));
  syncTray();
  await press('alpha');
  syncTray();
  const off = walk(drawer).find((n) => n.dataset && n.dataset.state === 'off');
  assert.equal(off.getAttribute('aria-pressed'), 'true');
  assert.equal(off.classList.contains('pending'), true);
  assert.equal(barWords(tray).apply, 'Apply all');
});

test('Turn on means On, and a skill already there adds nothing', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(CLAUDE, CODEX_PICKS, CURSOR));
  await press('lint', { metaKey: true });
  await press('tidy', { metaKey: true });
  // tidy, on now, waits to go off: Turn on takes that row out.
  await press('tidy');
  queue(PREVIEW, previewed('c1'));
  queue(codexDraft({ tidy: 'off' }), { status: 200, json: answer(CLAUDE, CODEX_PICKS, CURSOR) });
  await fire(buttonIn(drawer, 'Off'), 'click');
  await flush();
  assert.equal(tray.rows.length, 1);
  assert.deepEqual(pickedNames(), ['tidy', 'lint']);
  queue('/api/context', { status: 200, json: answer(CLAUDE, CODEX_PICKS, CURSOR) });
  queue(PREVIEW, previewed('c2'));
  queue(codexDraft({ lint: 'on' }), { status: 200, json: answer(CLAUDE, CODEX_PICKS, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn on'), 'click');
  await flush();
  const last = asked.filter((a) => a.url === PREVIEW).at(-1);
  assert.deepEqual(last.body.requests.map((r) => [r.targets, r.params]), [[[{ client: 'codex', item: 'id-lint' }], { scope: 'all', state: 'on' }]]);
  assert.deepEqual(tray.rows.map((row) => row.body.targets[0].item), ['id-lint']);
});

test('a row added elsewhere for a picked skill is replaced, not doubled', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('beta', { metaKey: true });
  await press('alpha');
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ alpha: 'name-only' }), { status: 200, json: answer(PICKS, CODEX, CURSOR) });
  await fire(buttonIn(drawer, 'Name only'), 'click');
  await flush();
  assert.equal(tray.rows.length, 1);
  assert.deepEqual(pickedNames(), ['alpha', 'beta']);
  // Cancel all keeps the pick.
  queue('/api/context', { status: 200, json: answer(PICKS, CODEX, CURSOR) });
  await cancelTray();
  await flush();
  assert.deepEqual(pickedNames(), ['alpha', 'beta']);
  queue(PREVIEW, previewed('c2'));
  queue(draftUrl({ alpha: 'name-only' }), { status: 200, json: answer(PICKS, CODEX, CURSOR) });
  await fire(buttonIn(drawer, 'Name only'), 'click');
  await flush();
  queue(PREVIEW, previewed('c3'));
  queue(draftUrl({ alpha: 'off', beta: 'off' }), { status: 200, json: answer(PICKS, CODEX, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn off'), 'click');
  await flush();
  assert.deepEqual(tray.rows.map((row) => [row.body.targets[0].item, row.body.params.state]), [['id-alpha', 'off'], ['id-beta', 'off']]);
});

test('closing a group lets its picked pills go', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('delta', { metaKey: true });
  assert.equal(barText(), '2 selected');
  await fire(toggleOf('own'), 'click');
  assert.equal(toggleOf('own').getAttribute('aria-expanded'), 'false');
  assert.deepEqual(pickedNames(), ['delta']);
  assert.equal(barText(), '1 selected');
  // The anchor (delta) is in another group: a Shift-click picks only the pill.
  await fire(toggleOf('own'), 'click');
  await press('gamma', { shiftKey: true });
  assert.deepEqual(pickedNames(), ['gamma', 'delta']);
});

test("a project's own skill is turned off in its project, and another project lets the pick go", async () => {
  await onClaude();
  const local = { ...PICKS, skills: PICKS.skills.map((s) => (s.name === 'alpha' ? { ...s, project: 'p9' } : s)) };
  showPicks(local);
  await press('alpha', { metaKey: true });
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ alpha: 'off' }), { status: 200, json: answer(local, CODEX, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn off'), 'click');
  await flush();
  assert.deepEqual(asked.find((a) => a.url === PREVIEW).body.requests[0].params, { scope: 'project', project: 'p9', state: 'off' });
  // With a project picked at the top, its row still names its own project.
  const card = data.context.clients.find((c) => c.client === 'claude_code');
  state.project = 'p1';
  assert.deepEqual(contextJs.pickRows(card, ['alpha'], 'off').bodies[0].params, { scope: 'project', project: 'p9', state: 'off' });
  state.project = '';
  // The tray empties while another page shows, so the page reads nothing for it.
  state.view = 'overview';
  await cancelTray();
  state.view = 'context';
  await press('gamma', { metaKey: true });
  assert.deepEqual(pickedNames(), ['gamma']);
  const projects = data.projects;
  data.projects = [{ id: 'p1', path: '/work/p1' }];
  try {
    state.project = 'p1';
    show(data.context, { again: true });
    assert.equal(pickBar(), undefined);
    assert.deepEqual(pickedNames(), []);
  } finally {
    data.projects = projects;
    state.project = '';
  }
});

test('Escape lets the pick go before it closes Details', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('beta');
  assert.match(text(drawer), /beta/);
  assert.equal(pageKey('Escape'), true);
  assert.deepEqual(pickedNames(), []);
  assert.equal(pickBar(), undefined);
  assert.match(text(drawer), /beta/);
  // The second Escape is the panel's.
  assert.equal(pageKey('Escape'), false);
  // Another key, or Escape on another page, is not the pick's.
  await press('alpha', { metaKey: true });
  assert.equal(pageKey('a'), false);
  state.view = 'library';
  assert.equal(pageKey('Escape'), false);
  state.view = 'context';
  assert.deepEqual(pickedNames(), ['alpha']);
});

test('the pick survives a redraw and goes on a new visit', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('gamma', { metaKey: true });
  showPicks(PICKS, { again: true });
  assert.deepEqual(pickedNames(), ['alpha', 'gamma']);
  assert.equal(barText(), '2 selected');
  // A skill that can no longer be picked leaves the pick.
  showPicks({ ...PICKS, skills: PICKS.skills.map((s) => (s.name === 'gamma' ? { ...s, switch: [] } : s)) }, { again: true });
  assert.deepEqual(pickedNames(), ['alpha']);
  // Another client chip lets it go.
  await fire(chipFor('Codex'), 'click');
  await fire(chipFor('Claude Code'), 'click');
  assert.deepEqual(pickedNames(), []);
  await press('alpha', { metaKey: true });
  showPicks(PICKS, { again: false });
  assert.deepEqual(pickedNames(), []);
  assert.equal(pickBar(), undefined);
});

test('64 picked skills are previewed in one request', async () => {
  await onClaude();
  const names = Array.from({ length: 64 }, (_, i) => `s${i}`);
  const many = { ...PICKS, skills: names.map((name) => skill(name, 100, 0, { group: 'own' })), groups: [ownGroup(names)] };
  showPicks(many);
  await press('s0', { metaKey: true });
  await press('s63', { shiftKey: true });
  assert.equal(barText(), '64 selected');
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl(Object.fromEntries(names.map((name) => [name, 'off']))), { status: 200, json: answer(many, CODEX, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn off'), 'click');
  await flush();
  const asks = asked.filter((a) => a.url === PREVIEW);
  assert.equal(asks.length, 1);
  assert.equal(asks[0].body.requests.length, 64);
});

test('the pick builds the same row as the Details switch, for each kind of skill', async () => {
  const kinds = [
    ['claude_code', 'alpha', {}],
    ['claude_code', 'dataviz', BUILT_IN],
    ['claude_code', 'local', { project: 'p9' }],
    ['codex', 'tidy', { switch: ['on', 'off'] }],
  ];
  for (const [client, name, extra] of kinds) {
    await fresh();
    state.selected = { kind: 'client', name: client };
    const own = skill(name, 300, 0, { group: 'own', ...extra });
    const card = client === 'codex' ? { ...CODEX, skills: [own], groups: [ownGroup([name])] } : { ...PICKS, skills: [own], groups: [ownGroup([name])] };
    show(client === 'codex' ? answer(CLAUDE, card, CURSOR) : answer(card, CODEX, CURSOR));
    await press(name);
    // Read nothing after the press: only the row it adds counts here.
    state.view = 'overview';
    queue(PREVIEW, previewed('c1'));
    await fire(buttonIn(drawer, 'Off'), 'click');
    await flush();
    const drawn = data.context.clients.find((c) => c.client === client);
    assert.deepEqual(contextJs.pickRows(drawn, [drawn.skills[0].key], 'off'), { bodies: [tray.rows[0].body], out: [] }, name);
  }
});

test('pickable and pickRows: a skill with no switch is never picked; one at the value adds nothing', async () => {
  await fresh();
  assert.equal(contextJs.pickable(skill('a', 1, 0)), true);
  assert.equal(contextJs.pickable(skill('b', 1, 0, { switch: [] })), false);
  const card = { client: 'claude_code', skills: [skill('a', 1, 0), skill('b', 1, 0, { state: 'off' }), skill('c', 1, 0, { switch: [] })] };
  // b is off already, and a row for it waits: the row goes out.
  tray.rows = [{ key: 'skill:claude_code:id-b@', body: { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'id-b' }], params: { scope: 'all', state: 'on' } } }];
  try {
    const rows = contextJs.pickRows(card, ['a', 'b', 'c'], 'off');
    assert.deepEqual(rows.bodies.map((b) => b.targets[0].item), ['id-a']);
    assert.deepEqual(rows.out, ['skill:claude_code:id-b@']);
    assert.deepEqual(contextJs.pickRows(card, ['b'], 'on'), { bodies: [{ action: 'skill.rule', targets: [{ client: 'claude_code', item: 'id-b' }], params: { scope: 'all', state: 'on' } }], out: [] });
  } finally {
    tray.rows = [];
  }
});

// Two skills with one name on one card: Claude Code's built-in dataviz, listed first, and a
// project's own dataviz, in two groups. The server gives the second one a key of its own.
const TWINS = {
  ...PICKS,
  skills: [
    skill('dataviz', 1436, 0, { ...BUILT_IN, group: 'built_in' }),
    skill('dataviz', 900, 0, { key: 'dataviz#2', group: 'mine', project: 'p9' }),
    skill('alpha', 3990, 0, { group: 'own' }),
  ],
  groups: [
    ownGroup(['alpha']),
    { key: 'mine', kind: 'own', name: 'Project a', from: null, lookup: null, switch: null, why: null, skills: ['dataviz'] },
    { key: 'built_in', kind: 'built_in', name: 'Built into Claude Code', from: null, lookup: null, switch: null, why: null, skills: ['dataviz'] },
  ],
};
const pillIn = (group, name) => pills(headOf(group)).find((n) => n.dataset.skill === name);
const OWN_DATAVIZ = ['skill.rule', [{ client: 'claude_code', item: 'id-dataviz' }], { scope: 'project', project: 'p9', state: 'off' }];
const BUILT_IN_DATAVIZ = ['skill.rule', [{ client: 'claude_code', built_in: 'dataviz' }], { scope: 'all', state: 'off' }];
const previewAsked = () => asked.filter((a) => a.url === PREVIEW).map((a) => a.body.requests.map((r) => [r.kind, r.targets, r.params]));

// The draft the page asks the estimate with names each of the two by its own key.
const TWIN_KEYS = { mine: 'dataviz#2', built_in: 'dataviz' };

test('two skills with one name are picked apart', async () => {
  for (const [group, request] of [['mine', OWN_DATAVIZ], ['built_in', BUILT_IN_DATAVIZ]]) {
    await onClaude();
    showPicks(TWINS);
    await fire(pillIn(group, 'dataviz'), 'click', { metaKey: true });
    assert.deepEqual([pillIn('mine', 'dataviz'), pillIn('built_in', 'dataviz')].map((n) => n.classList.contains('picked')), [group === 'mine', group === 'built_in'], group);
    assert.equal(barText(), '1 selected');
    queue(PREVIEW, previewed('c1'));
    const draft = draftUrl({ [TWIN_KEYS[group]]: 'off' });
    queue(draft, { status: 200, json: answer(TWINS, CODEX, CURSOR) });
    await fire(buttonIn(pickBar(), 'Turn off'), 'click');
    await flush();
    assert.deepEqual(previewAsked(), [[request]], group);
    assert.ok(asked.some((a) => a.url === draft), group);
  }
});

test('picking both skills of one name adds two rows', async () => {
  await onClaude();
  showPicks(TWINS);
  await fire(pillIn('mine', 'dataviz'), 'click', { metaKey: true });
  await fire(pillIn('built_in', 'dataviz'), 'click', { metaKey: true });
  assert.equal(barText(), '2 selected');
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ 'dataviz#2': 'off', dataviz: 'off' }), { status: 200, json: answer(TWINS, CODEX, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn off'), 'click');
  await flush();
  assert.deepEqual(previewAsked(), [[OWN_DATAVIZ, BUILT_IN_DATAVIZ]]);
});

test('pickRows finds a skill by its key, not by its name', async () => {
  await fresh();
  const card = { client: 'claude_code', skills: structuredClone(TWINS.skills) };
  const [request] = contextJs.pickRows(card, ['dataviz#2'], 'off').bodies;
  assert.deepEqual([request.action, request.targets, request.params], OWN_DATAVIZ);
  assert.deepEqual(contextJs.pickRows(card, ['dataviz'], 'off').bodies.map((b) => b.targets), [BUILT_IN_DATAVIZ[1]]);
});

const twinPills = () => [pillIn('mine', 'dataviz'), pillIn('built_in', 'dataviz')];
// The bar's pieces of the two, in the pills' order: the project's own, then the built-in one.
const twinPieces = () => pieces('sent').filter((n) => n.dataset.skill === 'dataviz').reverse();
// The last chat sent both, each with its own entry: 1,447 characters and 911.
const TWIN_RESULT = { ...TWINS.windows[0].result, sent: { ...TWINS.windows[0].result.sent, dataviz: 1447, 'dataviz#2': 911 } };
const TWINS_SENT = { ...TWINS, windows: [{ ...TWINS.windows[0], result: TWIN_RESULT }] };
const SIZES = { mine: /Size900 characters/, built_in: /Size1,436 characters/ };

test('each of two skills with one name opens its own Details, and its switch adds its own row', async () => {
  for (const [group, request] of [['mine', OWN_DATAVIZ], ['built_in', BUILT_IN_DATAVIZ]]) {
    const mine = [group === 'mine', group === 'built_in'];
    await onClaude();
    showPicks(TWINS);
    await fire(pillIn(group, 'dataviz'), 'click');
    assert.match(text(drawer), SIZES[group], group);
    // Only its own pill is marked as the one whose Details show.
    assert.deepEqual(twinPills().map((n) => n.classList.contains('sel')), mine, group);
    queue(PREVIEW, previewed('c1'));
    queue(draftUrl({ [TWIN_KEYS[group]]: 'off' }), { status: 200, json: answer(TWINS, CODEX, CURSOR) });
    await fire(buttonIn(drawer, 'Off'), 'click');
    await flush();
    assert.deepEqual(previewAsked(), [[request]], group);
    // "In preview" shows on its own pill, and only its own group goes off.
    assert.deepEqual(twinPills().map((n) => n.classList.contains('chg')), mine, group);
    assert.deepEqual(['mine', 'built_in'].map((key) => headOf(key).classList.contains('going')), mine, group);
    // Details drawn again after the press are still that skill's.
    assert.match(text(drawer), SIZES[group], group);
  }
});

test('each of two skills with one name has its own heat, light and focus key', async () => {
  await onClaude();
  // Both were sent, so both have a piece on the bar: the built-in skill's first.
  showPicks(TWINS_SENT);
  const heat = (node) => node.style['--heat'];
  // Each warms with its own size against alpha, the largest.
  assert.deepEqual(twinPills().map(heat), ['0.23', '0.36']);
  assert.deepEqual(twinPieces().map(heat), ['0.23', '0.36']);
  const hot = (nodes) => nodes.map((n) => n.classList.contains('hot'));
  await fire(pillIn('mine', 'dataviz'), 'mouseenter');
  assert.deepEqual([hot(twinPills()), hot(twinPieces())], [[true, false], [true, false]]);
  await fire(pillIn('mine', 'dataviz'), 'mouseleave');
  // A group's header lights its own skill, not the other of that name.
  await fire(toggleOf('built_in'), 'mouseenter');
  assert.deepEqual([hot(twinPills()), hot(twinPieces())], [[false, true], [false, true]]);
  await fire(toggleOf('built_in'), 'mouseleave');
  // Focus goes back to the pill it was on when the page is drawn again.
  const [own, builtIn] = twinPills().map((n) => n.dataset.focus);
  assert.notEqual(own, builtIn);
  // A piece on the bar opens its own skill's Details.
  await fire(twinPieces()[0], 'click');
  assert.match(text(drawer), SIZES.mine);
  await fire(twinPieces()[1], 'click');
  assert.match(text(drawer), SIZES.built_in);
});

test('each of two skills with one name has a piece as wide as its own entry', async () => {
  await onClaude();
  showPicks(TWINS_SENT);
  const [own, builtIn] = twinPieces().map((n) => parseFloat(n.style.width));
  assert.equal((own / builtIn).toFixed(3), (911 / 1447).toFixed(3));
});

test('the estimate after Apply leaves out only the one of two skills with one name that the tray turns off', async () => {
  for (const [group, other] of [['mine', 'built_in'], ['built_in', 'mine']]) {
    await onClaude();
    showPicks(TWINS_SENT);
    const left = TWIN_KEYS[other];
    // What the server answers for that draft: the other dataviz keeps its entry.
    const sent = { alpha: 4000, [left]: TWIN_RESULT.sent[left] };
    const after = { ...AFTER, loses: [], result: { ...AFTER.result, sent, over: {}, used: 4000 + sent[left] + 1 } };
    const draft = draftUrl({ [TWIN_KEYS[group]]: 'off' });
    queue(PREVIEW, previewed('c1'));
    queue(draft, { status: 200, json: answer({ ...TWINS_SENT, after }, CODEX, CURSOR) });
    await fire(pillIn(group, 'dataviz'), 'click');
    await fire(buttonIn(drawer, 'Off'), 'click');
    await flush();
    await flush();
    assert.ok(asked.some((a) => a.url === draft), group);
    assert.equal(text(afterLine()), after.say, group);
    // The one turned off waits as going; the other is still sent, not "in no list".
    const looks = (node) => ['going', 'apart', 'lo', 'off'].filter((look) => node.classList.contains(look));
    assert.deepEqual([looks(pillIn(group, 'dataviz')), looks(pillIn(other, 'dataviz'))], [['going'], []], group);
    assert.deepEqual(['mine', 'built_in'].map((key) => headOf(key).classList.contains('going')), [group === 'mine', group === 'built_in'], group);
    // One dataviz piece is left on the bar, and it is the other skill's.
    const left_pieces = pieces('sent').filter((n) => n.dataset.skill === 'dataviz');
    assert.equal(left_pieces.length, 1, group);
    await fire(left_pieces[0], 'click');
    assert.match(text(drawer), SIZES[other], group);
    closePanel({ instant: true });
  }
});

test('of two skills with one name, the one that gains or loses its description after Apply is marked', async () => {
  await onClaude();
  const marks = () => twinPills().map((n) => ['back', 'lost'].filter((mark) => n.classList.contains(mark)));
  const result = { ...AFTER.result, sent: { alpha: 4000, 'dataviz#2': 911 }, over: { dataviz: 1438 } };
  showPicks({ ...TWINS_SENT, after: { ...AFTER, gets: ['dataviz#2'], loses: ['dataviz'], result } });
  // The pills' order: the project's own, then the built-in one.
  assert.deepEqual(marks(), [['back'], ['lost']]);
  // The built-in one's piece is past the limit now; the project's own is on the list.
  assert.deepEqual(pieces('sent').filter((n) => n.dataset.skill === 'dataviz').length, 1);
  assert.deepEqual(pieces('over').filter((n) => n.dataset.skill === 'dataviz').length, 1);
  showPicks({ ...TWINS_SENT, after: { ...AFTER, gets: ['dataviz'], loses: [], result: TWIN_RESULT } });
  assert.deepEqual(marks(), [[], ['back']]);
});

test('the bar takes the place of the pill-number line, in one slot that is always there', async () => {
  await onClaude();
  showPicks();
  const slot = () => byClass(main, 'ctx-pickslot')[0];
  const caption = () => byClass(slot(), 'ctx-pillnote')[0];
  const bar = () => byClass(slot(), 'ctx-picked')[0];
  assert.equal(byClass(main, 'ctx-grouped')[0].children[0], slot());
  assert.deepEqual([caption().hidden, bar().hidden, slot().classList.contains('has-pick')], [false, true, false]);
  await press('alpha', { metaKey: true });
  assert.deepEqual([caption().hidden, bar().hidden, slot().classList.contains('has-pick')], [true, false, true]);
  await press('alpha', { metaKey: true });
  assert.deepEqual([caption().hidden, bar().hidden, slot().classList.contains('has-pick')], [false, true, false]);
  // No pill has a size, so no line: the slot is still there.
  showPicks({ ...PICKS, skills: PICKS.skills.map((s) => ({ ...s, size: 0 })) }, { again: true });
  assert.equal(byClass(main, 'ctx-grouped')[0].children[0], slot());
  assert.equal(caption(), undefined);
  await press('alpha', { metaKey: true });
  assert.equal(bar().hidden, false);
  assert.equal(byClass(pillOf('alpha'), 'ctx-pickmark').length, 1);
  await press('alpha', { metaKey: true });
  assert.equal(byClass(pillOf('alpha'), 'ctx-pickmark').length, 0);
});

test('after Clear or Turn off focus goes to the pill picked last', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('gamma', { metaKey: true });
  globalThis.document.activeElement = buttonIn(pickBar(), 'Clear');
  await fire(buttonIn(pickBar(), 'Clear'), 'click');
  assert.equal(globalThis.document.activeElement, pillOf('gamma'));
  await press('beta', { metaKey: true });
  await press('alpha', { metaKey: true });
  queue(PREVIEW, previewed('c1'));
  queue(draftUrl({ beta: 'off', alpha: 'off' }), { status: 200, json: answer(PICKS, CODEX, CURSOR) });
  await fire(buttonIn(pickBar(), 'Turn off'), 'click');
  await flush();
  assert.equal(globalThis.document.activeElement.dataset.skill, 'alpha');
});

test('Escape during a drag of the limit line is the drag\'s, not the pick\'s', async () => {
  await onClaude();
  showPicks({ ...PICKS, limit: LIMIT });
  await press('alpha', { metaKey: true });
  await fire(grip(), 'keydown', { key: 'ArrowRight', preventDefault() {} });
  assert.equal(pageKey('Escape'), false);
  assert.deepEqual(pickedNames(), ['alpha']);
  await fire(grip(), 'keydown', { key: 'Escape', preventDefault() {}, stopPropagation() {} });
  assert.equal(readout().hidden, true);
  // The drag is over: Escape is the pick's again.
  assert.equal(pageKey('Escape'), true);
  assert.deepEqual(pickedNames(), []);
});

test('on a card with nothing to pick a press with Cmd, Ctrl or Shift opens Details', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'cursor' };
  show(answer(CLAUDE, CODEX, { ...CURSOR, skills: [skill('tidy', 100, 0, { switch: [] })] }));
  let prevented = 0;
  const keys = { metaKey: true, preventDefault() { prevented += 1; } };
  await fire(pillOf('tidy'), 'mousedown', keys);
  await press('tidy', keys);
  assert.equal(isPanelOpen(), true);
  assert.equal(prevented, 0);
  await fire(pillOf('tidy'), 'keydown', { key: ' ', shiftKey: true, preventDefault() { prevented += 1; } });
  assert.equal(prevented, 0);
  closePanel({ instant: true });
  await press('tidy', { shiftKey: true });
  assert.equal(isPanelOpen(), true);
  // Where there is something to pick, a pill that cannot be picked does nothing (a pill with no switch).
  closePanel({ instant: true });
  state.selected = { kind: 'client', name: 'claude_code' };
  showPicks();
  await press('held', { ctrlKey: true });
  assert.equal(isPanelOpen(), false);
});

test('no group says how to pick several: the page carries no lines on how to use it', async () => {
  await onClaude();
  showPicks();
  // The owner, 2026-12-03: how to pick is the guide's, not a line in a card.
  assert.ok(groupBoxes().length > 1);
  assert.doesNotMatch(text(main), /Cmd|Ctrl|Shift-click|drag across|in its Details/);
});

// A drag across the groups, as dragPick hears it: a press on `target`, then a move far enough to
// draw the band. The stand-in page gives every pill the same box, so the band crosses each one in
// an open group. `closest` matches a node's own tag and classes, and its parents'.
function closestBy(node) {
  return (selector) => {
    const parts = selector.split(',').map((part) => part.trim());
    const hits = (at) => parts.some((part) => (part.startsWith('.') ? at.classList.contains(part.slice(1)) : at.tagName === part.toUpperCase()));
    for (let at = node; at && at.classList; at = at.parentNode) if (hits(at)) return at;
    return null;
  };
}
function dragFrom(target) {
  const heard = {};
  globalThis.addEventListener = (type, fn) => { (heard[type] ||= []).push(fn); };
  globalThis.removeEventListener = (type, fn) => { heard[type] = (heard[type] || []).filter((f) => f !== fn); };
  try {
    const list = byClass(main, 'ctx-groups')[0];
    for (const fn of list.listeners.pointerdown) fn({ button: 0, clientX: 0, clientY: 0, target: { closest: closestBy(target) } });
    const started = Boolean((heard.pointermove || []).length);
    for (const fn of heard.pointermove || []) fn({ clientX: 300, clientY: 60 });
    for (const fn of [...(heard.pointerup || [])]) fn({});
    return started;
  } finally {
    delete globalThis.addEventListener;
    delete globalThis.removeEventListener;
  }
}
const letGoBy = async (label) => {
  globalThis.document.activeElement = buttonIn(pickBar(), label);
  await fire(buttonIn(pickBar(), label), 'click');
  // Where focus is, by its words: a pill's name, or a button's label.
  const at = globalThis.document.activeElement;
  return at ? at.dataset.skill || text(at) : null;
};

test('after a drag, Clear gives focus to the pill the drag picked last', async () => {
  await onClaude();
  showPicks();
  assert.equal(dragFrom(pillOf('alpha')), true);
  assert.deepEqual(pickedNames(), ['alpha', 'gamma', 'beta', 'delta', 'epsilon']);
  assert.equal(await letGoBy('Clear'), 'epsilon');
});

test('a pill let go by Cmd-click is not where focus goes; the one picked before it is', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('gamma', { metaKey: true });
  await press('gamma', { metaKey: true });
  assert.equal(await letGoBy('Clear'), 'alpha');
  // A Shift run: the pill pressed is the one picked last, wherever the run goes.
  await press('beta', { metaKey: true });
  await press('alpha', { shiftKey: true });
  assert.deepEqual(pickedNames(), ['alpha', 'gamma', 'beta']);
  assert.equal(await letGoBy('Clear'), 'alpha');
});

test('focus never goes to a pill in a closed group', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  await press('delta', { metaKey: true });
  await fire(toggleOf('mine'), 'click');
  assert.equal(await letGoBy('Clear'), 'alpha');
});

test('a card drawn as the two sides has nothing to pick: Cmd, Ctrl or Shift and a press opens Details', async () => {
  await onClaude();
  // No window: the pills are drawn on the two sides, not in groups.
  showPicks({ ...PICKS, windows: [] });
  assert.equal(byClass(main, 'ctx-groups').length, 0);
  for (const keys of [{ metaKey: true }, { ctrlKey: true }, { shiftKey: true }]) {
    await press('alpha', keys);
    assert.equal(isPanelOpen(), true);
    assert.deepEqual(pickedNames(), []);
    closePanel({ instant: true });
  }
});

test('the count is a polite status in the slot, there before the bar shows, said when the pick changes', async () => {
  await onClaude();
  showPicks();
  const slot = byClass(main, 'ctx-pickslot')[0];
  const status = walk(slot).find((n) => n.getAttribute('role') === 'status');
  assert.ok(status, 'the slot holds a status');
  const hiddenBar = byClass(slot, 'ctx-picked')[0];
  assert.equal(hiddenBar.hidden, true);
  assert.equal(walk(hiddenBar).includes(status), false, 'the status is not inside the hidden bar');
  assert.equal(text(status), '');
  const before = globalThis.document.activeElement;
  await press('alpha', { metaKey: true });
  assert.equal(text(status), '1 selected');
  assert.equal(pickBar().children[0].getAttribute('role'), null, 'the visible words have no role');
  await press('held', { metaKey: true });
  await press('gamma', { shiftKey: true });
  assert.equal(text(status), "2 selected · 1 can't be picked: its Details say why");
  assert.ok(globalThis.document.activeElement === before, 'focus stays where it was');
  await letGoBy('Clear');
  assert.equal(text(status), '');
});

test("a press on a group's why line starts no drag, so the text can be selected", async () => {
  await onClaude();
  const why = { ...PICKS, groups: PICKS.groups.map((g) => (g.key === 'own' ? { ...g, why: 'Your own folder.' } : g)) };
  showPicks(why);
  const line = byClass(headOf('own'), 'ctx-gwhy')[0];
  assert.equal(dragFrom(line), false);
  assert.deepEqual(pickedNames(), []);
  // A press on a pill still starts one.
  assert.equal(dragFrom(pillOf('alpha')), true);
});

test('Escape in a text field is the field\'s, not the pick\'s', async () => {
  await onClaude();
  showPicks();
  await press('alpha', { metaKey: true });
  const editable = Object.assign(element('DIV'), { isContentEditable: true });
  for (const target of [element('INPUT'), element('TEXTAREA'), editable]) {
    let stopped = false;
    for (const fn of pageKeys) fn({ key: 'Escape', target, preventDefault() {}, stopPropagation() { stopped = true; } });
    assert.equal(stopped, false, target.tagName);
    assert.deepEqual(pickedNames(), ['alpha']);
  }
  assert.equal(pageKey('Escape'), true);
  assert.deepEqual(pickedNames(), []);
});

// What the last Claude Code chat sent for MCP tools (the card's `tools`) ---------------------------

const SERVERS = {
  names: { n: 2, chars: 43 }, full: { n: 2, chars: 159, start: 1, loaded: 1 }, chars: 202, search: 'on',
  servers: [
    { name: 'linear', names: 0, full: 0, chars: 0, known: true, why: 'sign_in' },
    { name: 'postgres', names: 0, full: 0, chars: 0, known: false, why: 'no_answer' },
    { name: 'browser', names: 0, full: 1, chars: 91, known: false, why: null },
    { name: 'sentry', names: 1, full: 1, chars: 86, known: true, why: null },
    { name: 'github', names: 1, full: 0, chars: 25, known: true, why: null },
  ],
  failed: [{ name: 'linear', why: 'sign_in' }, { name: 'postgres', why: 'no_answer' }],
};
const BIG = { names: { n: 369, chars: 12400 }, full: { n: 33, chars: 51300, start: 33, loaded: 0 }, chars: 63700, search: 'on', servers: [], failed: [] };
const WITH_TOOLS = { ...CLAUDE, fact: { ...CLAUDE.fact, date: 'Oct 1', folder: '/work/atlas' }, tools: BIG };
const REST = 'Rest of the window: not measured (system prompt, MCP tools, instruction files, hooks, the chat)';
const stripLabel = () => text(byClass(main, 'ctx-window')[0].children.find((n) => n.tagName === 'P'));
const toolPieces = () => byClass(main, 'ctx-slice').filter((n) => n.classList.contains('mcp'));
const facts = () => byClass(main, 'ctx-fact');

test('the last chat\'s strip has a piece and a fact for its MCP tools, and the label leaves them out', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer(WITH_TOOLS, CODEX, CURSOR));
  const [piece] = toolPieces();
  // 2% for the skills piece × 63,700 ÷ the 30,000 limit.
  assert.equal(width(piece).toFixed(2), '4.25');
  assert.equal(piece.style.left, 'calc(2% + 1px)');
  assert.equal(stripLabel(), 'Rest of the window: not measured (system prompt, instruction files, hooks, the chat)');
  const [fact] = facts();
  assert.equal(fact.tagName, 'BUTTON');
  assert.equal(fact.children[0].tagName, 'I');
  assert.equal(text(fact), 'MCP tools: 369 names · 33 in full · 63,700 characters');
  assert.equal(fact.parentNode, byClass(main, 'ctx-zl')[0]);
});

test('an estimate window, a chat with no record, nothing measured and Codex keep today\'s strip', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const today = (label) => {
    assert.equal(toolPieces().length, 0, label);
    assert.equal(facts().length, 0, label);
    assert.equal(stripLabel(), REST, label);
  };
  show(answer(WITH_TOOLS, CODEX, CURSOR));
  await fire(hits()[1], 'click');
  today('the estimate window');
  await fire(hits()[0], 'click');
  assert.equal(facts().length, 1);
  show(answer({ ...WITH_TOOLS, tools: null }, CODEX, CURSOR));
  today('no record');
  show(answer({ ...WITH_TOOLS, tools: { ...BIG, names: null, full: { n: 0, chars: 0, start: 0, loaded: 0 }, chars: 0 } }, CODEX, CURSOR));
  today('nothing measured');
  state.selected = { kind: 'client', name: 'codex' };
  show(answer(WITH_TOOLS, { ...CODEX, tools: null }, CURSOR));
  today('Codex');
});

test('skills changed after the chat: the strip still has the MCP tools that chat sent', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...WITH_TOOLS, changed: NOW_LINES, now: { ...NOW, budget: 30000 } }, CODEX, CURSOR));
  assert.equal(byClass(main, 'ctx-zl').map(text)[1], 'Skill list now, estimate');
  assert.equal(toolPieces().length, 1);
  assert.equal(text(facts()[0]), 'MCP tools: 369 names · 33 in full · 63,700 characters');
  assert.equal(stripLabel(), 'Rest of the window: not measured (system prompt, instruction files, hooks, the chat)');
});

const rowsOf = (root) => byClass(root, 'sw-row').map((row) => {
  const small = walk(row).find((n) => n.tagName === 'SMALL');
  return [text(walk(row).find((n) => n.tagName === 'B')), small ? text(small) : null, small ? small.classList.contains('warn') : false];
});
// Each head with the rows of the list right after it: [["Servers", rows], ...].
const groupsOf = (root) => byClass(root, 'sw-head').map((head) => {
  const list = head.parentNode.children[head.parentNode.children.indexOf(head) + 1];
  return [text(head), list && list.classList.contains('sw-list') ? rowsOf(list) : []];
});
const factsOf = (root) => {
  const list = walk(root).find((n) => n.tagName === 'DL');
  const out = [];
  for (let i = 0; list && i < list.children.length; i += 2) out.push(`${text(list.children[i])}: ${text(list.children[i + 1])}`);
  return out;
};

test('Details of the MCP tools: the totals, then each server, those that did not connect first', () => {
  const content = toolsCard({ ...WITH_TOOLS, tools: SERVERS });
  const box = element('DIV');
  box.append(...content);
  assert.equal(text(byClass(box, 'kicker')[0]), 'MCP tools');
  assert.equal(text(walk(box).find((n) => n.tagName === 'H1')), 'Last chat · Oct 1');
  assert.equal(text(byClass(box, 'muted')[0]), 'Claude Code · in atlas');
  assert.deepEqual(factsOf(box), ['Tool search: On', 'Names: 2 · 43 characters', 'In full: 2 tools · 159 characters', 'Loaded by search: 1 tool']);
  assert.deepEqual(groupsOf(box), [
    ['Servers', [
      ['linear', 'Needs sign-in', true],
      ['sentry', '1 name · 1 in full · 86 characters', false],
      ['github', '1 name · 25 characters', false],
    ]],
    ['Not in your settings', [
      ['postgres', 'Did not answer', true],
      ['browser', '1 in full · 91 characters', false],
    ]],
  ]);
  assert.equal(byClass(box, 'sw-row').filter((row) => text(row).includes('not in your settings')).length, 0);
  // Every server known: no second head. None known: no "Servers" head.
  const heads = (servers) => {
    const one = element('DIV');
    one.append(...toolsCard({ ...WITH_TOOLS, tools: { ...SERVERS, servers } }));
    return groupsOf(one).map(([head, rows]) => [head, rows.length]);
  };
  assert.deepEqual(heads(SERVERS.servers.map((s) => ({ ...s, known: true }))), [['Servers', 5]]);
  assert.deepEqual(heads(SERVERS.servers.map((s) => ({ ...s, known: false }))), [['Not in your settings', 5]]);
  // No switch in any row.
  assert.equal(walk(box).filter((n) => n.tagName === 'BUTTON' && text(n) !== 'Close').length, 0);
  // A chat with no word on tool search, or no record of the tools sent in full.
  const quiet = element('DIV');
  quiet.append(...toolsCard({ ...WITH_TOOLS, tools: { ...SERVERS, search: null, full: null } }));
  assert.deepEqual(factsOf(quiet), ['Names: 2 · 43 characters']);
  // Many: plural words.
  const many = element('DIV');
  many.append(...toolsCard({ ...WITH_TOOLS, tools: { ...BIG, full: { ...BIG.full, loaded: 7 } } }));
  assert.deepEqual(factsOf(many), ['Tool search: On', 'Names: 369 · 12,400 characters', 'In full: 33 tools · 51,300 characters', 'Loaded by search: 7 tools']);
});

test('a chat with tool search off: the piece, the fact and its Details fact are amber', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const off = { ...BIG, names: null, search: 'off' };
  show(answer({ ...WITH_TOOLS, tools: off }, CODEX, CURSOR));
  assert.equal(toolPieces()[0].classList.contains('warn'), true);
  assert.equal(facts()[0].classList.contains('warn'), true);
  assert.equal(text(facts()[0]), 'MCP tools: 33 in full · 63,700 characters · tool search off');
  const box = element('DIV');
  box.append(...toolsCard({ ...WITH_TOOLS, tools: off }));
  assert.deepEqual(factsOf(box), ['Tool search: Off in this chat', 'In full: 33 tools · 51,300 characters']);
  const dd = walk(box).filter((n) => n.tagName === 'DD');
  assert.equal(dd[0].classList.contains('warn'), true);
  assert.equal(dd[1].classList.contains('warn'), false);
  // On, or no word on it: nothing amber.
  for (const search of ['on', null]) {
    show(answer({ ...WITH_TOOLS, tools: { ...BIG, search } }, CODEX, CURSOR));
    assert.equal(toolPieces()[0].classList.contains('warn'), false, String(search));
    assert.equal(facts()[0].classList.contains('warn'), false, String(search));
    const one = element('DIV');
    one.append(...toolsCard({ ...WITH_TOOLS, tools: { ...BIG, search } }));
    assert.equal(walk(one).filter((n) => n.tagName === 'DD' && n.classList.contains('warn')).length, 0, String(search));
  }
});

test('a chat with no names and tools in full: the fact and Details leave out names and search loads', () => {
  const tools = { names: { n: 0, chars: 0 }, full: { n: 3, chars: 900, start: 3, loaded: 0 }, chars: 900, search: 'on', servers: [], failed: [] };
  assert.equal(toolsWords(tools), 'MCP tools: 3 in full · 900 characters');
  const box = element('DIV');
  box.append(...toolsCard({ ...WITH_TOOLS, tools }));
  assert.deepEqual(factsOf(box), ['Tool search: On', 'In full: 3 tools · 900 characters']);
});

test('the fact opens the Details of the MCP tools; Close puts focus back on it', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...WITH_TOOLS, tools: SERVERS }, CODEX, CURSOR));
  const [fact] = facts();
  fact.focus();
  await fire(fact, 'click');
  assert.equal(isPanelOpen(), true);
  assert.equal(text(byClass(drawer, 'kicker')[0]), 'MCP tools');
  assert.equal(byClass(drawer, 'sw-row').length, 5);
  closePanel();
  await flush();
  assert.equal(globalThis.document.activeElement, fact);
});

// An Overview card's "See 2 skills" (views/overview.py `skill_list_page_cards`): Context on the
// client, and once a read begun after the press is in, the skills its last chat cut. Two of five
// showed only a name, in two of five groups (so they start closed), and the count's link names them.
const { askedReveal, revealSkills } = contextJs;
const { followHash, go } = await import('../../src/kitden/web/static/js/store.js');
const SEEN = (() => {
  const extra = [1, 2].map((n) => ({ key: `x${n}`, kind: 'own', name: `X${n}`, from: null, lookup: null, switch: null, why: null, skills: [] }));
  const links = [{ words: '2 of 5 skills showed only a name', skills: ['gamma', 'plug:start'] }];
  const result = { ...GROUPED.windows[0].result, misfit: { kind: 'name', n: 2 }, links };
  return { ...GROUPED, chat: { id: 'c1', picked: false, say: null, back: null }, windows: [{ ...GROUPED.windows[0], result }], groups: [...GROUPED.groups, ...extra] };
})();
const GROUP_KEYS = ['own', 'plugin:plug@m', 'plugin:plug2@m', 'x1', 'x2'];
const opened = () => GROUP_KEYS.map((key) => toggleOf(key).getAttribute('aria-expanded'));
const lit = () => pills().filter((n) => n.classList.contains('arrive')).map((n) => n.dataset.skill).sort();
const runFrames = () => frames.splice(0).forEach((fn) => fn());
const NEWER = 'This is a newer chat than the one Overview counted.';

// Context shows an older read when the press comes; its own read answers with `read`.
function pressSee(read, { client = 'claude_code', chat = 'c1', url = '/api/context' } = {}) {
  data.context = answer(SEEN, CODEX, CURSOR);
  data.scope.context = state.project;
  data.readAt.context = Date.now() - 60000;
  data.contextChat = '';
  if (read) queue(url, read);
  state.view = 'overview';
  globalThis.document.activeElement = null;
  revealSkills(client, chat);
}

test("See on an Overview card opens Context; once its own read is in, the groups open and the first skill gets focus, once", async () => {
  await fresh();
  pressSee({ status: 200, json: answer(SEEN, CODEX, CURSOR) });
  assert.equal(state.view, 'context');
  assert.deepEqual(state.selected, { kind: 'client', name: 'claude_code' });
  // The older read shows at once, and nothing in it opens, glows or takes focus.
  if (!groupBoxes().length) show(data.context);
  runFrames();
  assert.equal(opened()[0], 'false');
  assert.deepEqual(lit(), []);
  assert.equal(globalThis.document.activeElement, null);
  await flush();
  runFrames();
  assert.deepEqual(opened().slice(0, 2), ['true', 'true']);
  assert.deepEqual(opened().slice(3), ['false', 'false']);
  assert.deepEqual(lit(), ['gamma', 'plug:start']);
  assert.equal(globalThis.document.activeElement, pillOf('gamma'));
  // Nothing was asked to change: no POST, nothing in the preview.
  assert.deepEqual(asked.filter((a) => a.method !== 'GET'), []);
  assert.equal(tray.rows.length, 0);
  // A rescan draws again: nothing takes focus again.
  globalThis.document.activeElement = null;
  queue('/api/context', { status: 200, json: answer(SEEN, CODEX, CURSOR) });
  await loadContext();
  show(data.context, { again: true });
  runFrames();
  assert.equal(globalThis.document.activeElement, null);
});

test('another client picked before the read is in drops the ask', async () => {
  await fresh();
  pressSee({ status: 200, json: answer(SEEN, CODEX, CURSOR) });
  if (!groupBoxes().length) show(data.context);
  await fire(chipFor('Codex'), 'click');
  await flush();
  await fire(chipFor('Claude Code'), 'click');
  runFrames();
  assert.equal(opened()[0], 'false');
  assert.equal(globalThis.document.activeElement, null);
});

test('another project picked before the read is in drops the ask', async () => {
  await fresh();
  pressSee(null);
  if (!groupBoxes().length) show(data.context);
  data.projects = null;
  state.project = 'p2';
  data.readAt.context = Date.now() + 1;
  show(answer(SEEN, CODEX, CURSOR), { again: true });
  state.project = '';
  show(answer(SEEN, CODEX, CURSOR), { again: true });
  runFrames();
  assert.equal(opened()[0], 'false');
  assert.equal(globalThis.document.activeElement, null);
});

test('a newer chat than the one Overview counted shows as it is, says so and lights nothing', async () => {
  await fresh();
  const newer = { ...SEEN, chat: { ...SEEN.chat, id: 'c2' } };
  pressSee({ status: 200, json: answer(newer, CODEX, CURSOR) });
  await flush();
  runFrames();
  assert.equal(opened()[0], 'false');
  assert.equal(globalThis.document.activeElement, null);
  assert.equal(byClass(main, 'ctx-note').map(text).includes(NEWER), true);
  // A new visit lets the note go.
  show(data.context);
  assert.equal(byClass(main, 'ctx-note').map(text).includes(NEWER), false);
});

test('a read that failed drops the ask: a later read lights nothing', async () => {
  await fresh();
  // The page as app.js draws it, keeping the failed read's error (show() clears it).
  setRenderer(() => { if (state.view === 'context') { main.replaceChildren(); renderContext(main, { again: true }); } });
  try {
    pressSee({ status: 500, json: { error: 'down' } });
    await quietly(flush);
  } finally {
    setRenderer(() => { if (state.view === 'context') show(data.context, { again: shownAt === 'context' }); });
  }
  assert.equal(askedReveal(), null);
  queue('/api/context', { status: 200, json: answer(SEEN, CODEX, CURSOR) });
  await loadContext();
  show(data.context, { again: true });
  runFrames();
  assert.equal(opened()[0], 'false');
  assert.equal(globalThis.document.activeElement, null);
});

test('leaving before the read is in, then an ordinary visit or Back, takes no focus', async () => {
  await fresh();
  pressSee({ status: 200, json: answer(SEEN, CODEX, CURSOR) });
  if (!groupBoxes().length) show(data.context);
  go('overview');
  await flush();
  shownAt = 'overview';
  queue('/api/context', { status: 200, json: answer(SEEN, CODEX, CURSOR) });
  go('context');
  if (shownAt !== 'context') show(data.context);
  await flush();
  runFrames();
  assert.equal(opened()[0], 'false');
  assert.equal(globalThis.document.activeElement, null);
  // Back to Context after a reveal does not reveal again either.
  pressSee({ status: 200, json: answer(SEEN, CODEX, CURSOR) });
  if (shownAt !== 'context') show(data.context);
  await flush();
  runFrames();
  assert.equal(globalThis.document.activeElement, pillOf('gamma'));
  globalThis.document.activeElement = null;
  shownAt = 'overview';
  state.view = 'overview';
  queue('/api/context', { status: 200, json: answer(SEEN, CODEX, CURSOR) });
  followHash('#context?sel=client%3Aclaude_code');
  await flush();
  runFrames();
  assert.equal(globalThis.document.activeElement, null);
});

test('a second press asks for its own client only', async () => {
  await fresh();
  const codex = { ...CODEX_PICKS, chat: { id: 'k1', picked: false, say: null, back: null }, windows: [{ ...CODEX_PICKS.windows[0], result: { ...CODEX_PICKS.windows[0].result, misfit: { kind: 'cut', n: 1 }, links: [{ words: '1 of 2', skills: ['tidy'] }], kept: { tidy: 10 } } }] };
  pressSee(null);
  pressSee({ status: 200, json: answer(SEEN, codex, CURSOR) }, { client: 'codex', chat: 'k1' });
  if (!groupBoxes().length) show(data.context);
  await flush();
  runFrames();
  assert.deepEqual(state.selected, { kind: 'client', name: 'codex' });
  assert.equal(globalThis.document.activeElement, pillOf('tidy'));
});

test('a skill with a change waiting in the preview keeps it when it is shown', async () => {
  await fresh();
  const row = { key: 'rule-gamma', body: { action: 'skill.rule', targets: [{ client: 'claude_code', item: 'id-gamma' }], params: { scope: 'all', state: 'name-only' } }, part: {} };
  tray.rows = [row];
  try {
    const reply = { status: 200, json: answer(SEEN, CODEX, CURSOR) };
    queue(draftUrl({ gamma: 'name-only' }), reply, reply);
    pressSee(reply);
    if (!groupBoxes().length) show(data.context);
    await flush();
    runFrames();
    assert.equal(globalThis.document.activeElement, pillOf('gamma'));
    assert.deepEqual(tray.rows, [row]);
  } finally {
    tray.rows = [];
  }
});

test('Codex left one out and cut two short: See lights all three, the first focused', async () => {
  await fresh();
  const result = { ...CODEX_PICKS.windows[0].result, misfit: { kind: 'out', n: 1 }, links: [{ words: '1 of 4 skills', skills: ['a'] }], kept: { b: 10, c: 10 } };
  const three = ['a', 'b', 'c', 'd'].map((name) => skill(name, 100, 0, { switch: ['on', 'off'], group: 'own' }));
  const codex = { ...CODEX_PICKS, chat: { id: 'k1', picked: false, say: null, back: null }, skills: three, groups: [ownGroup(['a', 'b', 'c', 'd'])], windows: [{ ...CODEX_PICKS.windows[0], result }] };
  pressSee({ status: 200, json: answer(SEEN, codex, CURSOR) }, { client: 'codex', chat: 'k1' });
  await flush();
  runFrames();
  assert.deepEqual(lit(), ['a', 'b', 'c']);
  assert.equal(globalThis.document.activeElement, pillOf('a'));
});

test('a reveal for a client whose chat could not be read lights nothing and says nothing of a newer chat', async () => {
  await fresh();
  const unread = { ...SEEN, lamp: 'none', fact: null, chat: null, windows: [], message: 'Kitden cannot read chat logs of Claude Code 2.2.0 yet, so it shows no result and no estimate.' };
  pressSee({ status: 200, json: answer(unread, CODEX, CURSOR) });
  await flush();
  runFrames();
  assert.equal(askedReveal(), null);
  assert.equal(globalThis.document.activeElement, null);
  assert.deepEqual(lit(), []);
  assert.equal(byClass(main, 'ctx-note').map(text).includes(NEWER), false);
});

// Task B3: the order of evidence and estimates (plan 01 B3).
const says = () => byClass(main, 'ctx-says')[0];
const rooms = () => byClass(main, 'ctx-room');

test('the verdict stays the last chat\'s; another window\'s estimate is a line under it', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  await fire(hits()[1], 'click');
  assert.equal(text(verdict()), CLAUDE.windows[0].result.say);
  assert.equal(byClass(verdict(), 'ctx-est').length, 0);
  const line = rooms().find((n) => text(n) === CLAUDE.windows[1].result.say);
  assert.ok(line, 'the estimate is a line under the verdict');
  assert.equal(text(byClass(line, 'ctx-est')[0]), 'Estimate:');
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list, estimate']);
});

test('changes in the preview never take the verdict\'s place: their estimate is a line under it', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, after: AFTER }, CODEX, CURSOR));
  assert.equal(text(verdict()), TIGHT.windows[0].result.say);
  assert.equal(text(rooms()[0]), AFTER.say);
  assert.equal(text(byClass(rooms()[0], 'ctx-est')[0]), 'After Apply, estimate:');
  assert.deepEqual(zoomNames(), ['Context window', 'Skill list after Apply, estimate']);
});

test('an estimate\'s card says Estimate beside its number; the chat\'s card says nothing of it', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show();
  const [chat, other] = cards();
  assert.equal(chat.classList.contains('est'), false);
  assert.equal(other.classList.contains('est'), true);
  assert.equal(byClass(chat, 'ctx-est').length, 0);
  const short = byClass(other, 'ctx-short')[0];
  assert.equal(text(short), 'Estimate: All 3 would be sent');
  assert.equal(text(byClass(short, 'ctx-est')[0]), 'Estimate:');
  assert.equal(walk(other).filter((n) => n.tagName === 'EM').length, 0);
  // Its button is still named by the card's title and tag.
  assert.equal(hits()[1].getAttribute('aria-label'), '200K window, Estimate');
});

test('the evidence comes before the estimates: chat card, its verdict and fix, then the other window', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const two = { ...TIGHT, limit: LIMIT, windows: [TIGHT.windows[0], CLAUDE.windows[1]] };
  show(answer(two, CODEX, CURSOR));
  await fire(hits()[0], 'click');
  const wins = byClass(main, 'ctx-wins')[0];
  assert.deepEqual(wins.children.map((n) => n.className), ['ctx-win on', 'ctx-says', 'ctx-win est']);
  assert.deepEqual(says().children.map((n) => n.className).slice(0, 3), ['ctx-verdict', 'ctx-estslot', 'ctx-fix']);
  // Wide, the estimate stands beside the chat's card; narrow, under the verdict and the fix.
  const css = readFileSync(new URL('style.css', STATIC), 'utf8');
  assert.match(css, /\.ctx-wins > \.ctx-win\.est \{ grid-row: 1; grid-column: 2; \}/);
  assert.match(css, /@media \(max-width: 700px\) \{[^\n]*\.ctx-wins > \.ctx-win\.est \{ grid-row: auto; grid-column: auto; \}/);
  // A client with no window has no cards: the verdict stands alone.
  await fire(chipFor('Cursor'), 'click');
  assert.equal(byClass(main, 'ctx-wins').length, 0);
  assert.equal(text(verdict()), CURSOR.message);
});

test('the fix names its scope: the new limit is for all projects', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  const fix = byClass(main, 'ctx-fix')[0];
  assert.equal(text(fix), '1.5%: all 3 skills fit. About 3,000 more characters in every chat (about 750 tokens). For all projects.Set to 1.5%');
});

test('a picked project with no chat of its own says so before the verdict', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  const said = 'No chat in this project yet. This chat was in atlas.';
  show(answer({ ...TIGHT, elsewhere: said }, CODEX, CURSOR));
  const kids = says().children;
  assert.equal(text(kids[0]), said);
  assert.equal(kids[0].className, 'ctx-other');
  assert.equal(kids[1], verdict());
  show(answer(TIGHT, CODEX, CURSOR));
  assert.equal(byClass(main, 'ctx-other').length, 0);
});

test('Codex left one out and cut the rest to nothing: the verdict names both, as the Overview card counts them', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'codex' };
  const say = 'In your last chat on Oct 30, Codex removed every description and left 1 of 4 skills out of the list. The agent did not see it at all.';
  const result = { ...CODEX_PICKS.windows[0].result, say, misfit: { kind: 'out', n: 1 }, links: [{ words: 'left 1 of 4 skills out of the list', skills: ['a'] }], kept: { b: 0, c: 0 } };
  const four = ['a', 'b', 'c', 'd'].map((name) => skill(name, 100, 0, { switch: ['on', 'off'], group: 'own' }));
  const codex = { ...CODEX_PICKS, skills: four, groups: [ownGroup(['a', 'b', 'c', 'd'])], windows: [{ ...CODEX_PICKS.windows[0], result }] };
  show(answer(CLAUDE, codex, CURSOR));
  const counts = byClass(verdict(), 'ctx-count');
  assert.deepEqual(counts.map(text), ['removed every description', 'left 1 of 4 skills out of the list']);
  assert.equal(text(verdict()), say);
  await fire(counts[0], 'click');
  assert.deepEqual(lit(), ['b', 'c']);
  // The server's own links stay as they are: the reveal still reads its count first.
  assert.deepEqual(result.links.map((l) => l.words), ['left 1 of 4 skills out of the list']);
});

test('the newer-chat note goes with a project switch', async () => {
  await fresh();
  const newer = { ...SEEN, chat: { ...SEEN.chat, id: 'c2' } };
  pressSee({ status: 200, json: answer(newer, CODEX, CURSOR) });
  await flush();
  assert.equal(byClass(main, 'ctx-note').map(text).includes(NEWER), true);
  state.project = 'p2';
  show(answer(newer, CODEX, CURSOR), { again: true });
  assert.equal(byClass(main, 'ctx-note').map(text).includes(NEWER), false);
  state.project = '';
  show(answer(newer, CODEX, CURSOR), { again: true });
  assert.equal(byClass(main, 'ctx-note').map(text).includes(NEWER), false);
});

test('a count whose link does not name every skill it counts lights nothing (as the Overview card)', async () => {
  await fresh();
  const result = { ...SEEN.windows[0].result, misfit: { kind: 'name', n: 3 } };
  const short = { ...SEEN, windows: [{ ...SEEN.windows[0], result }] };
  pressSee({ status: 200, json: answer(short, CODEX, CURSOR) });
  await flush();
  runFrames();
  assert.deepEqual(lit(), []);
  assert.equal(globalThis.document.activeElement, null);
});

test('the estimate after Apply has a place kept under the verdict while a fix or the handle shows', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  // Nothing waits: the place is there, empty, between the verdict and the fix.
  show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
  const slot = () => byClass(main, 'ctx-estslot')[0];
  assert.equal(slot().children.length, 0);
  // A change waits: its line fills the same place; the fix stays under it.
  show(answer({ ...TIGHT, limit: LIMIT, after: AFTER }, CODEX, CURSOR));
  assert.deepEqual(slot().children.map(text), [AFTER.say]);
  assert.deepEqual(says().children.map((n) => n.className).slice(0, 3), ['ctx-verdict', 'ctx-estslot', 'ctx-fix']);
  // No fix and no handle: no place kept.
  show(answer(TIGHT, CODEX, CURSOR));
  assert.equal(byClass(main, 'ctx-estslot').length, 0);
  const css = readFileSync(new URL('style.css', STATIC), 'utf8');
  assert.match(css, /\.ctx-estslot \{[^}]*min-height: 1\.45em;/);
});

test('the kept place starts again on a new visit; within a visit it keeps the most it held', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  globalThis.heightOf = (node) => (node.className === 'ctx-estslot' ? 20 * Math.max(1, node.children.length) : 0);
  try {
    const slot = () => byClass(main, 'ctx-estslot')[0];
    // Two lines wait: the place takes 40 px, and keeps it when the change goes.
    show(answer({ ...TIGHT, limit: LIMIT, after: { ...AFTER, before: 'Estimate: now 3 of 3.' } }, CODEX, CURSOR), { again: true });
    assert.equal(slot().style.minHeight, '40px');
    show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR), { again: true });
    assert.equal(slot().style.minHeight, '40px');
    // A new visit starts from one line again.
    show(answer({ ...TIGHT, limit: LIMIT }, CODEX, CURSOR));
    assert.equal(slot().style.minHeight, '20px');
  } finally {
    delete globalThis.heightOf;
  }
});

// Compare with… (chat-compare.js) on the first card, beside the chat menu.
const compareButtons = () => byClass(main, 'cmp-tag');
const COMPARE_URL = '/api/context/compare?client=claude_code&project=p1&left=old&right=d';
const CHATS_P1 = '/api/chats?project=p1&client=claude_code';
const ROWS_P1 = [
  { id: 'd', label: 'Nov 6, 10:00 · Opus 5.5 · a', sub: 'you wrote here last', kind: 'you', default: true },
  { id: 'old', label: 'Nov 1, 10:00 · Opus 5.5 · a', sub: null, kind: 'you', default: false },
];
const COMPARED = {
  client: 'claude_code',
  left: { chat: 'old', date: 'Nov 1, 10:00', started_by: null, model: 'Opus 5.5', window: null },
  right: { chat: 'd', date: 'Nov 6, 10:00', started_by: null, model: 'Opus 5.5', window: null },
  rows: [{ name: 'tidy', left: { word: 'Full description', reason: null }, right: { word: 'Name only', reason: null }, result: 'changed' }],
  changed: 1, unchanged: 0, unknown: 0, model_differs: false, window_differs: false, earlier: 'left',
};
const drawerText = () => text(pages['#drawer']);
// The shown chat's card, with the one known project it belongs to (the server's chat_project).
const OWN = () => ({ ...CLAUDE, chat: DEFAULT_CHAT, chat_project: 'p1' });

test('Compare with… shows beside the chat menu only where a comparison can work, and page load asks nothing', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  assert.equal(compareButtons().length, 1);
  assert.equal(text(compareButtons()[0]), 'Compare with…');
  assert.equal(compareButtons()[0].dataset.focus, 'compare:claude_code');
  assert.equal(compareButtons()[0].getAttribute('aria-haspopup'), 'listbox');
  assert.ok(cards()[0].contains(compareButtons()[0]));
  assert.equal(asked.filter((a) => a.url.startsWith('/api/context/compare') || a.url.startsWith('/api/chats')).length, 0);
  // Absent, not disabled: a chat in no known project (also in All projects), another folder's
  // chat, no chat, Cursor.
  state.project = '';
  show(answer({ ...CLAUDE, chat: DEFAULT_CHAT }, CODEX, CURSOR));
  assert.equal(compareButtons().length, 0);
  state.project = 'p1';
  show(answer({ ...CLAUDE, chat: DEFAULT_CHAT, elsewhere: 'The last chat here is in another folder.' }, CODEX, CURSOR));
  assert.equal(compareButtons().length, 0);
  show(answer(CLAUDE, CODEX, CURSOR));
  assert.equal(compareButtons().length, 0);
  state.selected = { kind: 'client', name: 'cursor' };
  show(answer(OWN(), CODEX, CURSOR));
  assert.equal(compareButtons().length, 0);
});

test('a chat picked from Compare with… sends one request and opens the comparison', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  queue(COMPARE_URL, { status: 200, json: COMPARED });
  await fire(compareButtons()[0], 'click');
  await flush();
  // The chat shown is not in the list: it is the other side.
  const options = byClass(main, 'where-option');
  assert.deepEqual(options.map(text), ['Nov 1, 10:00 · Opus 5.5 · a']);
  const list = walk(main).find((n) => n.getAttribute('role') === 'listbox' && n.getAttribute('aria-label') === 'Chats to compare');
  assert.ok(list);
  assert.equal(list.id, 'compare-list');
  // Nothing is picked here: the first row is the active one, so Enter picks it.
  assert.equal(list.getAttribute('aria-activedescendant'), 'compare-option-0');
  asked.length = 0;
  await fire(options[0], 'click');
  await flush();
  assert.deepEqual(asked.map((a) => a.url), [COMPARE_URL]);
  assert.equal(isPanelOpen(), true);
  assert.match(drawerText(), /Earlier.*Nov 1, 10:00 · Opus 5.5.*Later.*Nov 6, 10:00 · Opus 5.5/);
  assert.match(drawerText(), /1 changed/);
  assert.match(drawerText(), /tidyEarlier: Full descriptionLater: Name only/);
  // The chat shown and the address stay as they were.
  assert.equal(state.chat, '');
  closePanel({ instant: true });
});

test('with no other chat, the compare menu says what a comparison needs', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1.slice(0, 1) } });
  await fire(compareButtons()[0], 'click');
  await flush();
  assert.equal(byClass(main, 'where-option').length, 0);
  const note = byClass(main, 'where-empty')[0];
  assert.equal(text(note), 'Needs two Claude Code chats in this project.');
  assert.equal(note.hidden, false);
  assert.equal(asked.filter((a) => a.url.startsWith('/api/context/compare')).length, 0);
});

test('a pair that cannot be compared shows the reason and Compare with… again', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  queue(COMPARE_URL, { status: 409, json: { detail: 'Chat not found in this project' } });
  await fire(compareButtons()[0], 'click');
  await flush();
  await fire(byClass(main, 'where-option')[0], 'click');
  await flush();
  assert.equal(isPanelOpen(), true);
  assert.match(drawerText(), /Chat not found in this project/);
  const again = walk(pages['#drawer']).find((n) => n.tagName === 'BUTTON' && text(n) === 'Compare with…');
  assert.ok(again);
  // Compare with… again: the panel closes and the menu reads the chats afresh.
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  asked.length = 0;
  await fire(again, 'click');
  await flush();
  assert.equal(isPanelOpen(), false);
  assert.deepEqual(asked.map((a) => a.url), [CHATS_P1]);
  assert.equal(compareButtons()[0].getAttribute('aria-expanded'), 'true');
});

test('an answer that comes after another client is picked is dropped', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), { ...CODEX, chat: { ...DEFAULT_CHAT, id: 'rollout-x' } }, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  let release = null;
  queue(COMPARE_URL, () => new Promise((done) => { release = () => done({ status: 200, json: COMPARED }); }));
  await fire(compareButtons()[0], 'click');
  await flush();
  await fire(byClass(main, 'where-option')[0], 'click');
  await flush();
  await fire(chipFor('Codex'), 'click');
  await flush();
  release();
  await flush();
  assert.equal(isPanelOpen(), false);
});

test('All projects: Compare with… lists and compares in the shown chat’s own project', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = '';
  show(answer(OWN(), CODEX, CURSOR));
  assert.equal(compareButtons().length, 1);
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  queue(COMPARE_URL, { status: 200, json: COMPARED });
  asked.length = 0;
  await fire(compareButtons()[0], 'click');
  await flush();
  assert.deepEqual(asked.map((a) => a.url), [CHATS_P1]);
  await fire(byClass(main, 'where-option')[0], 'click');
  await flush();
  assert.deepEqual(asked.map((a) => a.url), [CHATS_P1, COMPARE_URL]);
  assert.equal(isPanelOpen(), true);
  assert.equal(state.project, '');
  closePanel({ instant: true });
});

test('while a comparison is read, Compare with… stays focusable: aria-disabled, not disabled', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  let release = null;
  queue(COMPARE_URL, () => new Promise((done) => { release = () => done({ status: 200, json: COMPARED }); }));
  await fire(compareButtons()[0], 'click');
  await flush();
  await fire(byClass(main, 'where-option')[0], 'click');
  await flush();
  await new Promise((done) => setTimeout(done, 350));
  const control = compareButtons()[0];
  assert.equal(control.getAttribute('aria-disabled'), 'true');
  assert.equal(control.getAttribute('aria-busy'), 'true');
  assert.notEqual(control.disabled, true);
  // A press while it is busy opens nothing.
  asked.length = 0;
  await fire(control, 'click');
  await flush();
  assert.deepEqual(asked, []);
  release();
  await flush();
  assert.equal(isPanelOpen(), true);
  assert.equal(compareButtons()[0].getAttribute('aria-disabled'), null);
  assert.equal(compareButtons()[0].getAttribute('aria-busy'), null);
  closePanel({ instant: true });
});

test('a finished comparison closes when another client or another chat is shown', async () => {
  for (const change of ['client', 'chat']) {
    await fresh();
    state.selected = { kind: 'client', name: 'claude_code' };
    state.project = 'p1';
    show(answer(OWN(), { ...CODEX, chat: { ...DEFAULT_CHAT, id: 'rollout-x' } }, CURSOR));
    queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
    queue(COMPARE_URL, { status: 200, json: COMPARED });
    await fire(compareButtons()[0], 'click');
    await flush();
    await fire(byClass(main, 'where-option')[0], 'click');
    await flush();
    assert.equal(isPanelOpen(), true, change);
    if (change === 'client') {
      await fire(chipFor('Codex'), 'click');
    } else {
      queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
      await fire(tagButtons()[0], 'click');
      await flush();
      await fire(byClass(main, 'where-option').find((n) => text(n).startsWith('Nov 1')), 'click');
    }
    await flush();
    assert.equal(isPanelOpen(), false, change);
  }
});

// A comparison is about the chat it was asked for: a redraw that shows another chat closes it,
// one that shows the same chat keeps it.
async function compared() {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  queue(COMPARE_URL, { status: 200, json: COMPARED });
  await fire(compareButtons()[0], 'click');
  await flush();
  await fire(byClass(main, 'where-option')[0], 'click');
  await flush();
  assert.equal(isPanelOpen(), true);
}

test('a rescan that keeps the shown chat keeps the comparison; one that shows another closes it', async () => {
  await compared();
  show(answer(OWN(), CODEX, CURSOR), { again: true });
  assert.equal(isPanelOpen(), true);
  // The rescan found a newer last chat: the card now shows `e`.
  show(answer({ ...OWN(), chat: { ...DEFAULT_CHAT, id: 'e' } }, CODEX, CURSOR), { again: true });
  assert.equal(isPanelOpen(), false);
});

test('Back to another chat on Context closes the comparison', async () => {
  await compared();
  // Back: the address picks `old`, which is read and drawn (app.js fromAddress).
  state.chat = 'old';
  show(answer({ ...OWN(), chat: { ...PICKED_CHAT, id: 'old' } }, CODEX, CURSOR), { again: true });
  assert.equal(isPanelOpen(), false);
});

test('an answer for another client or other chats than were asked is not drawn', async () => {
  for (const wrong of [{ client: 'codex' }, { left: { ...COMPARED.left, chat: 'x' } }, { right: { ...COMPARED.right, chat: 'x' } }]) {
    await fresh();
    state.selected = { kind: 'client', name: 'claude_code' };
    state.project = 'p1';
    show(answer(OWN(), CODEX, CURSOR));
    queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
    queue(COMPARE_URL, { status: 200, json: { ...COMPARED, ...wrong } });
    await fire(compareButtons()[0], 'click');
    await flush();
    await fire(byClass(main, 'where-option')[0], 'click');
    await quietly(flush); // the page reports the answer it will not draw
    assert.equal(isPanelOpen(), false, JSON.stringify(wrong));
  }
});

test('a rescan that shows the same chat with a new list (another date) closes the comparison', async () => {
  await compared();
  show(answer({ ...OWN(), fact: { ...CLAUDE.fact, date: 'Nov 9' } }, CODEX, CURSOR), { again: true });
  assert.equal(isPanelOpen(), false);
});

test('a rescan that shows the same chat with a later list of the same day closes the comparison', async () => {
  await compared();
  show(answer({ ...OWN(), chat: { ...DEFAULT_CHAT, listed: '2026-11-10T15:00:00Z' } }, CODEX, CURSOR), { again: true });
  assert.equal(isPanelOpen(), false);
});

test('leaving Context drops a comparison on its way, also when the person comes back to the same pick', async () => {
  await fresh();
  state.selected = { kind: 'client', name: 'claude_code' };
  state.project = 'p1';
  show(answer(OWN(), CODEX, CURSOR));
  queue(CHATS_P1, { status: 200, json: { chats: ROWS_P1 } });
  let release = null;
  queue(COMPARE_URL, () => new Promise((done) => { release = () => done({ status: 200, json: COMPARED }); }));
  await fire(compareButtons()[0], 'click');
  await flush();
  await fire(byClass(main, 'where-option')[0], 'click');
  await flush();
  // Away and back before the answer comes; Context's own read shows the same chat.
  queue('/api/context?project=p1', { status: 200, json: answer(OWN(), CODEX, CURSOR) });
  go('overview');
  go('context', { selected: { kind: 'client', name: 'claude_code' } });
  await flush();
  release();
  await flush();
  assert.equal(isPanelOpen(), false);
});
